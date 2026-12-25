import { beforeEach, expect, it, vi } from 'vitest';

vi.mock('@tauri-apps/api/core', () => ({ Channel: class {}, invoke: async () => undefined }));
import { checkIsDue, findUpdate, isNewer, lastFound, later, mayAsk, pick, whatsNew, type Release } from './update';

const store = new Map<string, string>();
beforeEach(() => {
  store.clear();
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v) });
});

const file = (name: string, digest: string | null = `sha256:${'a'.repeat(64)}`) => ({ name, size: 38_234_611, digest, browser_download_url: `https://github.com/x/${name}` });
const release = (tag_name: string, ...names: string[]): Release => ({ tag_name, body: '', assets: names.map((n) => file(n)) });
const phone = { version: '1.0.4', abis: ['arm64-v8a', 'armeabi-v7a'] };

it('compares versions as numbers', () => {
  expect(isNewer('1.0.10', '1.0.9')).toBe(true);
  expect(isNewer('1.1.0', '1.0.99')).toBe(true);
  expect(isNewer('1.0.4', '1.0.4')).toBe(false);
  expect(isNewer('1.0.4', '1.0.4-test')).toBe(false);
  expect(isNewer('1.0.3', '1.0.4')).toBe(false);
});

it('takes the newest Android version, whatever the order', () => {
  const list = [release('android-v1.0.5-test', 'U-1.0.5-arm64.apk'), release('v9.0.0', 'U-9-arm64.apk'), release('android-v1.0.10', 'U-1.0.10-arm64.apk'), release('android-v1.0.3-test', 'U-arm64.apk')];
  expect(pick(list, phone)).toMatchObject({ version: '1.0.10', mb: 38 });
});

it('offers nothing older, unfinished, for another chip or without a fingerprint', () => {
  expect(pick([release('android-v1.0.4-test', 'U-arm64.apk')], phone)).toBeNull();
  expect(pick([{ ...release('android-v1.0.5', 'U-arm64.apk'), draft: true }], phone)).toBeNull();
  expect(pick([release('android-v1.0.5', 'U-x86_64.apk')], phone)).toBeNull();
  expect(pick([release('android-v1.0.5')], phone)).toBeNull();
  expect(pick([{ tag_name: 'android-v1.0.5', assets: [file('U-arm64.apk', null)] }], phone)).toBeNull();
  expect(pick([], phone)).toBeNull();
});

it('an unusable newest version does not hide a good one', () => {
  expect(pick([release('android-v1.0.6', 'U-x86_64.apk'), release('android-v1.0.5', 'U-arm64.apk')], phone)?.version).toBe('1.0.5');
});

it('prefers the phone’s own chip', () => {
  const both = [release('android-v1.0.5', 'U-arm64.apk', 'U-x86_64.apk')];
  expect(pick(both, { version: '1.0.4', abis: ['x86_64', 'arm64-v8a'] })?.url).toContain('x86_64');
  expect(pick(both, phone)?.url).toContain('arm64');
});

it('reads what is new as short plain text', () => {
  const body = '**Hello.**\r\n## Install\r\n- Tap it\r\n## New in 1.0.5\r\n- **Your voice.** Male or female, as you chose.\r\n- Say "[orb](https://x.y)" to switch. Really.\r\n## Fixed\r\n- `Replies` in the wrong language\r\n- four\r\n- five\r\n## Known problems\r\n- bad';
  expect(whatsNew(body)).toEqual(['Your voice', 'Say "orb" to switch', 'Replies in the wrong language', 'four']);
  expect(whatsNew(`## New\n- ${'x'.repeat(300)}`)[0].length).toBeLessThan(91);
  expect(whatsNew('')).toEqual([]);
});

it('looks by itself every six hours, and asks again a day after "Later"', () => {
  const hour = 3600_000, now = Date.now();
  expect(checkIsDue()).toBe(true);
  store.set('ultron.update.checked', String(now));
  expect(checkIsDue(now + 5 * hour)).toBe(false);
  expect(checkIsDue(now + 7 * hour)).toBe(true);
  expect(checkIsDue(now - 900 * hour)).toBe(true); // the clock was wrong before
  later('1.0.5', now);
  expect(mayAsk('1.0.5', now + 23 * hour)).toBe(false);
  expect(mayAsk('1.0.5', now + 25 * hour)).toBe(true);
  expect(mayAsk('1.0.6', now + hour)).toBe(true);
  store.set('ultron.update.later', '{broken');
  expect(mayAsk('1.0.5')).toBe(true);
});

it('a failed look is not remembered as done', async () => {
  vi.stubGlobal('fetch', async () => ({ ok: false, status: 403 }));
  await expect(findUpdate({ ...phone, ready: '' })).rejects.toThrow('403');
  expect(checkIsDue()).toBe(true);
  vi.stubGlobal('fetch', async () => ({ ok: true, json: async () => [release('android-v1.0.5', 'U-arm64.apk')] }));
  expect((await findUpdate({ ...phone, ready: '' }))?.version).toBe('1.0.5');
  expect(checkIsDue()).toBe(false);
  expect(lastFound(phone)?.version).toBe('1.0.5'); // after a restart too
  expect(lastFound({ version: '1.0.5-test' })).toBeNull(); // installed
  store.set('ultron.update.found', '{broken');
  expect(lastFound(phone)).toBeNull();
});
