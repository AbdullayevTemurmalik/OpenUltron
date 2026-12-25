import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@tauri-apps/api/core', () => ({
  Channel: class {
    onmessage = (_: unknown) => {};
  },
  invoke: async () => ({ state: 'none', done: 0, lowMemory: false }),
}));
vi.mock('./PhoneVision', () => ({ CAM_CSS: '', openCam: vi.fn() }));

import { loadLink } from '../lib/phone';
import { PhoneLinkSettings, validateManualLink } from './PhoneLink';
import { PhoneSetup } from './PhoneSetup';

beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null,
    setItem: (k: string, v: string) => kept.set(k, v),
    removeItem: (k: string) => kept.delete(k),
  });
});

afterEach(() => vi.unstubAllGlobals());

describe('Phone security UI', () => {
  it('rejects insecure or non-tailnet manually typed PC addresses like QR scanning does', () => {
    expect(validateManualLink('http://my-pc.tail1.ts.net', 'pair-key-1234')).toEqual({
      error: 'Use the https://…ts.net address shown on your PC.',
    });
    expect(validateManualLink('https://evil.example.com', 'pair-key-1234')).toEqual({
      error: 'Use the https://…ts.net address shown on your PC.',
    });
    expect(validateManualLink('https://my-pc.tail1.ts.net/', '  ')).toEqual({
      error: 'Enter the pairing key shown on your PC.',
    });
    expect(validateManualLink('HTTPS://MY-PC.TAIL1.TS.NET/', ' pair-key-1234 ')).toEqual({
      address: 'https://my-pc.tail1.ts.net',
      key: 'pair-key-1234',
    });
  });

  it('only shows copied-PC-keys hint when actual keys (not just paid_available) are stored', () => {
    const base = { ...loadLink(), nvidia: 'nvapi-' + 'a'.repeat(40) };
    localStorage.setItem('ultron.phone.pckeys', JSON.stringify({ paid_available: ['claude'] }));
    const withoutCopied = renderToStaticMarkup(
      <PhoneLinkSettings link={base} linked={false} onChange={vi.fn()} onSave={vi.fn()} onScan={vi.fn()} onForget={vi.fn()} />,
    );
    expect(withoutCopied).toContain('Without the PC: NVIDIA.');
    expect(withoutCopied).not.toContain('keys copied from your PC');

    localStorage.setItem('ultron.phone.pckeys', JSON.stringify({ nvidia: 'pc-nv', paid_available: ['claude'] }));
    const withCopied = renderToStaticMarkup(
      <PhoneLinkSettings link={base} linked={false} onChange={vi.fn()} onSave={vi.fn()} onScan={vi.fn()} onForget={vi.fn()} />,
    );
    expect(withCopied).toContain('keys copied from your PC');
  });

  it('offers uncopied PC paid providers as Key on your PC, off without copying their secret yet', () => {
    localStorage.setItem('ultron.phone.pckeys', JSON.stringify({ paid_available: ['claude'] }));
    const html = renderToStaticMarkup(
      <PhoneSetup link={loadLink()} step="key" onStep={vi.fn()} onSave={vi.fn()} onScan={vi.fn()} onClose={vi.fn()} />,
    );
    expect(html).toContain('Key on your PC, off');
    expect(html).not.toContain('Key from your PC');
  });
});
