import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDown, Check, X } from 'lucide-react';
import { errorText } from '../lib/brain';
import { onPhone } from '../lib/phone';
import { checkIsDue, download, findUpdate, install, lastFound, later, mayAsk, phoneApp, type Update } from '../lib/update';

type Step = 'none' | 'checking' | 'newest' | 'found' | 'loading' | 'ready' | 'failed';

/** Looks for a new version when Ultron opens or comes back to the front, and when you ask in Settings. */
export function useUpdate(free: boolean) {
  const [mine, setMine] = useState('');
  const [update, setUpdate] = useState<Update | null>(null);
  const [step, setStep] = useState<Step>('none');
  const [percent, setPercent] = useState(0);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false); // found one: the pop-up waits for a quiet moment
  const busy = useRef(false);

  const check = useCallback(async (byHand: boolean) => {
    if (!onPhone() || busy.current) return;
    busy.current = true;
    if (byHand) (setStep('checking'), setError(''));
    try {
      const phone = await phoneApp();
      setMine(phone.version);
      const u = byHand || checkIsDue() ? await findUpdate(phone) : lastFound(phone);
      setUpdate(u);
      const now = u ? (phone.ready.split('-')[0] === u.version ? 'ready' : 'found') : byHand ? 'newest' : 'none';
      setStep((was) => (was === 'failed' && now === 'found' && !byHand ? was : now)); // back in Ultron: still say what went wrong
      if (u) byHand ? setOpen(true) : setAsking(mayAsk(u.version));
    } catch {
      // by itself: silent, it tries again next time
      if (byHand) (setStep('none'), setError('Couldn’t reach GitHub. Check your internet and try again.'));
    } finally {
      busy.current = false;
    }
  }, []);

  useEffect(() => {
    void check(false);
    const back = () => document.visibilityState === 'visible' && void check(false);
    document.addEventListener('visibilitychange', back);
    return () => document.removeEventListener('visibilitychange', back);
  }, [check]);

  useEffect(() => {
    if (!asking || !free) return;
    const t = setTimeout(() => (setAsking(false), setOpen(true)), 2500);
    return () => clearTimeout(t);
  }, [asking, free]);

  const go = async () => {
    if (!update || busy.current) return;
    busy.current = true;
    setError('');
    try {
      if (step !== 'ready') {
        setPercent(0);
        setStep('loading');
        await download(update, setPercent);
        setStep('ready');
      }
      await install();
    } catch (e) {
      setStep('failed');
      setError(errorText(e));
    } finally {
      busy.current = false;
    }
  };
  /** Later, the cross, a tap outside or the back button. A running download goes on. */
  const close = () => {
    if (update && step !== 'loading') later(update.version);
    setOpen(false);
  };
  return { mine, update, step, percent, error, open, close, go, show: () => setOpen(true), check: () => void check(true) };
}
export type UpdateState = ReturnType<typeof useUpdate>;

/** The pop-up: Ultron's own ring fills up as the new version comes in. */
export function UpdateSheet({ s }: { s: UpdateState }) {
  if (!s.open || !s.update) return null;
  const { step, percent } = s;
  const loading = step === 'loading';
  return (
    <div className="ph-scrim up-over" onClick={s.close}>
      <style>{CSS}</style>
      <section className="ph-sheet ph-pilot up" role="dialog" aria-modal="true" aria-labelledby="up-title" onClick={(e) => e.stopPropagation()}>
        <button className="ph-ico up-x" onClick={s.close} aria-label={loading ? 'Close, the download goes on' : 'Close'}><X size={22} /></button>
        <div className="up-ring" role={loading ? 'progressbar' : undefined} aria-label={loading ? 'Download' : undefined} aria-valuenow={loading ? percent : undefined} aria-hidden={!loading}>
          <svg viewBox="0 0 120 120" aria-hidden>
            <circle cx="60" cy="60" r="54" />
            <circle cx="60" cy="60" r="54" className="on" pathLength={100} strokeDasharray={`${loading ? percent : step === 'ready' ? 100 : 0} 100`} />
          </svg>
          {loading ? <b>{percent}%</b> : step === 'ready' ? <Check size={34} aria-hidden /> : <ArrowDown size={34} aria-hidden />}
        </div>
        <h2 id="up-title">Ultron {s.update.version} is here</h2>
        <p className="ph-fine">You have {s.mine.split('-')[0]}. The download is {s.update.mb} MB.</p>
        {s.update.news.length > 0 && <ul>{s.update.news.map((n) => <li key={n}>{n}</li>)}</ul>}
        {step === 'failed' ? (
          <p className="up-error" role="alert">{s.error}</p>
        ) : (
          <p className="ph-fine">{step === 'ready' ? 'Downloaded. Android asks you to confirm.' : 'Your settings, keys and memory stay. The first time, Android asks you to allow installs from Ultron.'}</p>
        )}
        <div className="up-do">
          <button className="ph-start" disabled={loading} onClick={() => void s.go()}>
            {loading ? 'Downloading' : step === 'ready' ? 'Install' : step === 'failed' ? 'Try again' : 'Install now'}
          </button>
          <button className="up-later" autoFocus onClick={s.close}>{loading ? 'Hide' : 'Later'}</button>
        </div>
      </section>
    </div>
  );
}

/** Settings, About and help: the version you have, and "Check for updates". */
export function UpdateRow({ s }: { s: UpdateState }) {
  const found = !!s.update && s.step !== 'checking';
  const says = s.error && !found ? s.error
    : s.step === 'checking' ? 'Checking…'
    : s.step === 'loading' ? `Downloading ${s.update?.version}, ${s.percent}%`
    : found ? `${s.update?.version} is ready for you`
    : s.step === 'newest' ? 'You have the newest version'
    : 'Ultron looks for updates by itself';
  return (
    <div className={`up-row ${found ? 'on' : ''}`}>
      <style>{CSS}</style>
      <span>
        <b>Ultron {s.mine.split('-')[0]}</b>
        <small role="status">{says}</small>
      </span>
      <button className="jv-reset" disabled={s.step === 'checking'} onClick={found ? s.show : s.check}>{found ? 'Update' : 'Check for updates'}</button>
    </div>
  );
}

const CSS = `
.up-over{position:fixed!important;z-index:12} /* over Settings too */
.up{position:relative;align-items:center;text-align:center;padding-top:28px;padding-bottom:0}
.up-do{position:sticky;bottom:0;z-index:1;flex:none;align-self:stretch;display:flex;flex-direction:column;align-items:center;gap:8px;padding:12px 0 max(env(safe-area-inset-bottom),16px);background:#170808}
.up-x{position:absolute!important;top:14px;right:12px}
.up-ring{position:relative;flex:none;display:grid;place-items:center;width:112px;height:112px;margin-bottom:4px;color:var(--text)}
.up-ring svg:first-child{position:absolute;inset:0;transform:rotate(-90deg);fill:none;stroke:color-mix(in srgb,var(--acc) 38%,#170808);stroke-width:5;stroke-dasharray:1.6 4.05}
.up-ring .on{stroke:color-mix(in srgb,var(--acc) 60%,var(--warm));stroke-width:3;stroke-linecap:round}
.up-ring .on[stroke-dasharray^="0 "]{opacity:0}
.up-ring b{font:300 30px/1 "Geist Variable",sans-serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.up h2{font-size:26px;font-weight:400;letter-spacing:-.02em;padding:0 16px}
.up ul{align-self:stretch;margin:4px 24px;padding:0;list-style:none;text-align:left;font-size:16px;line-height:1.45}
.up li{padding:11px 0;border-top:1px solid var(--edge);overflow-wrap:anywhere}
.up .up-error{color:#ffb4a6}
.up .ph-start{flex:none;align-self:stretch;font-variant-numeric:tabular-nums}
.up .ph-start:disabled{background:rgba(255,255,255,.12);color:var(--text)}
.up-later{flex:none;min-height:48px;min-width:120px;border:0;border-radius:24px;background:none;color:var(--muted);font:500 16px "Geist Variable",sans-serif}
.up-row{display:flex;align-items:center;gap:14px;padding:14px 14px 14px 18px;border:1px solid var(--edge);border-radius:22px;background:#1d0b0b}
.up-row.on{border-color:color-mix(in srgb,var(--acc) 70%,#fff)}
.up-row span{flex:1;min-width:0}.up-row b{display:block;font-size:17px;font-weight:500;color:var(--text)}
.up-row small{display:block;margin-top:3px;font-size:14px;line-height:1.4;color:var(--muted)}
.jv-phone .jv-drawer .up-row .jv-reset{flex:none;height:48px;padding:0 18px;margin:0}
.jv-phone .jv-drawer .up-row.on .jv-reset{border-color:transparent;background:var(--text);color:#1a0505}
@media (max-height:480px){.up-do{flex-direction:row-reverse;padding-inline:8px}.up .ph-start{flex:1;margin:0}}
@media (max-width:359px){.up-row{flex-wrap:wrap}.up-row .jv-reset{width:100%}}
@media (prefers-reduced-motion:reduce){.up-over,.up-over .up{animation:none}}
`;
