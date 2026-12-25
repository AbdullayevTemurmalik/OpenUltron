import { useEffect, useRef, useState, type RefObject } from 'react';
import { X } from 'lucide-react';
import { isBlack, type Cam } from '../lib/phone';
import { visionFrame } from './VisionMode';

/**
 * The phone's camera screen: back, front, or both at once (one in a corner; tap it to
 * swap). A question sends that moment's picture, never a video, and nothing is saved.
 * ponytail: no hand gestures here (the tracker is a big download); you tap or talk instead.
 */
type Side = 'back' | 'front';
const ASKS: [string, string][] = [
  ['What is this?', 'What is this?'],
  ['Translate', 'Translate the text you see into my language, and say which language it was.'],
  ['Calories', 'Estimate the calories in this food, item by item, with a total.'],
  ['Fix my plant', 'Look at this plant. Which pest, disease or problem do you see, and how do I fix it?'],
];
const BOTH_FAILED = 'This phone can’t run both cameras at once, so I’m using the back one.';

const halt = (s: MediaStream) => s.getTracks().forEach((t) => t.stop());
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function openCam(side: Side): Promise<MediaStream> {
  const get = () =>
    navigator.mediaDevices.getUserMedia({
      video: { facingMode: { exact: side === 'back' ? 'environment' : 'user' }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
  try {
    return await get();
  } catch (e) {
    // The camera we just closed can take a moment to let go.
    if ((e as Error).name !== 'NotReadableError') throw e;
    await wait(500);
    return get();
  }
}

const WARM_UP = 8000;

function stillBlack(v: HTMLVideoElement): boolean {
  const c = document.createElement('canvas');
  c.width = c.height = 16;
  const g = c.getContext('2d');
  if (!g) return false;
  g.drawImage(v, 0, 0, 16, 16);
  return isBlack(g.getImageData(0, 0, 16, 16).data);
}

/** One JPEG of what is on screen. Both cameras go side by side with a label, so the brain needs no change. */
function snapshot(shots: [Side, HTMLVideoElement][]): string | null {
  const live = shots.filter(([, v]) => v.videoWidth);
  if (!live.length) return null;
  const h = Math.min(1280, ...live.map(([, v]) => v.videoHeight));
  const w = live.map(([, v]) => Math.round((v.videoWidth * h) / v.videoHeight));
  const c = document.createElement('canvas');
  c.height = h;
  c.width = w.reduce((a, b) => a + b, 0);
  const g = c.getContext('2d');
  if (!g) return null;
  let x = 0;
  live.forEach(([side, v], i) => {
    g.drawImage(v, x, 0, w[i], h); // never mirrored, so text reads right
    if (live.length > 1) {
      g.font = '600 26px sans-serif';
      g.fillStyle = '#000';
      g.fillRect(x, 0, 200, 40);
      g.fillStyle = '#fff';
      g.fillText(side === 'back' ? 'Back camera' : 'Front camera', x + 10, 29);
    }
    x += w[i];
  });
  return c.toDataURL('image/jpeg', 0.8);
}

export function PhoneVision({ cam, onCam, onExit, onAsk }: { cam: Cam; onCam: (c: Cam) => void; onExit: () => void; onAsk: (q: string) => void }) {
  const back = useRef<HTMLVideoElement>(null);
  const front = useRef<HTMLVideoElement>(null);
  const [big, setBig] = useState<Side>('back');
  const [note, setNote] = useState('');
  const [shown, setShown] = useState(!document.hidden);
  const opened = useRef(0);
  const camRef = useRef(onCam);
  camRef.current = onCam;

  // Leaving the app turns the cameras off; coming back turns them on again.
  useEffect(() => {
    const f = () => setShown(!document.hidden);
    document.addEventListener('visibilitychange', f);
    return () => document.removeEventListener('visibilitychange', f);
  }, []);

  useEffect(() => {
    if (!shown) return;
    let dead = false;
    opened.current = Date.now();
    const mine: MediaStream[] = [];
    const noBoth = () => {
      if (dead) return;
      setNote(BOTH_FAILED);
      camRef.current('back');
    };
    const start = async (side: Side, ref: RefObject<HTMLVideoElement | null>) => {
      const s = await openCam(side);
      if (dead) return halt(s);
      mine.push(s);
      if (cam === 'both') s.getVideoTracks()[0].addEventListener('ended', noBoth);
      if (ref.current) {
        ref.current.srcObject = s;
        await ref.current.play().catch(() => undefined);
      }
    };
    void (async () => {
      try {
        if (cam !== 'front') await start('back', back);
        if (cam !== 'back' && !dead) await start('front', front);
        if (cam !== 'both') return;
        await wait(3000); // some phones accept the second camera, then never send a picture
        if (!back.current?.videoWidth || !front.current?.videoWidth) noBoth();
      } catch (e) {
        if (dead) return;
        if (cam === 'both' && mine.length) return noBoth();
        const name = (e as Error).name;
        setNote(
          name === 'NotAllowedError'
            ? 'Ultron needs the camera. Allow it in Android Settings, Apps, Ultron, Permissions.'
            : name === 'OverconstrainedError' || name === 'NotFoundError'
              ? `This phone has no ${cam === 'front' ? 'front' : 'back'} camera.`
              : 'The camera didn’t start. Close other camera apps and try again.',
        );
      }
    })();
    return () => {
      dead = true;
      mine.forEach(halt);
      // Drop the last picture too, so a camera that is off can never be sent.
      for (const v of [back.current, front.current]) if (v) v.srcObject = null;
    };
  }, [cam, shown]);

  useEffect(() => {
    visionFrame.grab = () => {
      const shots: [Side, HTMLVideoElement][] = [];
      if (cam !== 'front' && back.current) shots.push(['back', back.current]);
      if (cam !== 'back' && front.current) shots.push(['front', front.current]);
      // Not yet, rather than a black picture. A dark room gets its answer after the warm-up.
      if (Date.now() - opened.current < WARM_UP && shots.some(([, v]) => !v.videoWidth || stillBlack(v))) return null;
      return snapshot(shots);
    };
    return () => {
      visionFrame.grab = () => null;
    };
  }, [cam]);

  const pick = (c: Cam) => {
    setNote('');
    setBig('back');
    onCam(c);
  };
  const cls = (s: Side) => `pv-cam pv-${s} ${cam === 'both' ? (big === s ? '' : 'pv-small') : cam === s ? '' : 'pv-off'}`;

  return (
    <div className="pv" role="region" aria-label="Camera">
      <style>{CAM_CSS}</style>
      {(['back', 'front'] as const).map((s) => (
        <video
          key={s}
          ref={s === 'back' ? back : front}
          className={cls(s)}
          onClick={() => cam === 'both' && big !== s && setBig(s)}
          aria-label={`${s} camera`}
          muted
          playsInline
        />
      ))}
      <div className="pv-frame" aria-hidden><i /><i /><i /><i /></div>
      <header className="pv-top">
        <button className="ph-ico" onClick={onExit} aria-label="Close the camera"><X size={24} /></button>
        <div className="ph-tabs" role="group" aria-label="Which camera">
          {(['back', 'front', 'both'] as const).map((c) => (
            <button key={c} aria-pressed={cam === c} onClick={() => pick(c)}>{{ back: 'Back', front: 'Front', both: 'Both' }[c]}</button>
          ))}
        </div>
      </header>
      {note && <p className="pv-note" role="status">{note}</p>}
      <div className="pv-asks">
        {ASKS.map(([label, q]) => <button key={label} onClick={() => onAsk(q)}>{label}</button>)}
      </div>
    </div>
  );
}

export const CAM_CSS = `
.pv{position:absolute;inset:0;z-index:0;overflow:hidden;background:#000}
.pv::after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(rgba(0,0,0,.55),transparent 18%,transparent 68%,rgba(0,0,0,.7))}
.pv-cam{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#120606}
.pv-front{transform:scaleX(-1)}
.pv-off{display:none}
.pv-small{inset:calc(max(env(safe-area-inset-top),36px) + 72px) 16px auto auto;z-index:2;width:31vw;max-width:170px;height:auto;aspect-ratio:3/4;border-radius:24px;box-shadow:0 0 0 1.5px rgba(255,255,255,.55),0 10px 30px rgba(0,0,0,.5)}
.pv-top{position:absolute;inset:max(env(safe-area-inset-top),36px) 0 auto;z-index:3;display:flex;align-items:center;justify-content:center;padding:4px 12px}
.pv-top>.ph-ico{position:absolute;left:12px;background:rgba(14,4,4,.6)}
.pv-top .ph-tabs{background:rgba(14,4,4,.66)}
.pv-top .ph-tabs button{color:#fff}.pv-top .ph-tabs button[aria-pressed=true]{color:#1a0505}
.pv-note{position:absolute;top:calc(max(env(safe-area-inset-top),36px) + 72px);left:16px;z-index:3;max-width:min(300px,calc(100% - 32px));margin:0;padding:12px 16px;border-radius:18px;background:rgba(14,4,4,.82);font-size:15px;line-height:1.4}
.pv-frame{position:absolute;inset:27% 13% 33%;z-index:1;pointer-events:none;transition:inset .5s cubic-bezier(.2,.9,.25,1.15)}
.pv-frame i{position:absolute;width:30px;height:30px;border:solid rgba(255,255,255,.85);border-width:3px 0 0 3px;border-radius:14px 0 0 0}
.pv-frame i:nth-child(2){right:0;transform:rotate(90deg)}.pv-frame i:nth-child(3){right:0;bottom:0;transform:rotate(180deg)}.pv-frame i:nth-child(4){bottom:0;transform:rotate(-90deg)}
.jv-thinking .pv-frame{inset:31% 20% 37%}
.jv-thinking .pv-frame::after{content:"";position:absolute;inset:0 4px;border-top:2px solid var(--acc);background:linear-gradient(color-mix(in srgb,var(--acc) 32%,transparent),transparent 40%);animation:pv-scan 1.5s ease-in-out infinite alternate}
@keyframes pv-scan{from{transform:translateY(0)}to{transform:translateY(96%)}}
.pv-asks{position:absolute;left:0;right:0;bottom:calc(max(env(safe-area-inset-bottom),20px) + 88px);z-index:3;display:flex;gap:8px;overflow-x:auto;padding:0 14px;scrollbar-width:none}
.pv-asks button{background:rgba(14,4,4,.72)}
@media (prefers-reduced-motion:reduce){.pv *,.pv *::after{animation:none!important;transition:none!important}}
`;
