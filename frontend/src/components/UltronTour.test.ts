import { afterEach, describe, expect, it, vi } from 'vitest';
import { loadVoice } from './UltronTour';

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const reply = (status: number, body: unknown) => ({ ok: status < 400, status, json: async () => body });

describe('loadVoice', () => {
  it('reports why it waits and asks again until the server answers (#219)', async () => {
    vi.useFakeTimers();
    vi.stubGlobal('window', globalThis);
    const voice = { lines: ['a', 'b', 'c'], enrolled: false };
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(reply(403, { detail: 'Host not allowed' }))
      .mockResolvedValueOnce(reply(200, voice));
    vi.stubGlobal('fetch', fetch);
    const ok = vi.fn();
    const err = vi.fn();

    loadVoice(ok, err, 2000);
    await vi.advanceTimersByTimeAsync(0);
    expect(err).toHaveBeenLastCalledWith('Failed to fetch');
    await vi.advanceTimersByTimeAsync(2000);
    expect(err).toHaveBeenLastCalledWith('Host not allowed');
    await vi.advanceTimersByTimeAsync(2000);
    expect(ok).toHaveBeenCalledWith(voice);
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it('stops asking once the tour is closed', async () => {
    vi.useFakeTimers();
    vi.stubGlobal('window', globalThis);
    const fetch = vi.fn().mockResolvedValue(reply(500, {}));
    vi.stubGlobal('fetch', fetch);
    const err = vi.fn();

    const stop = loadVoice(vi.fn(), err, 2000);
    await vi.advanceTimersByTimeAsync(0);
    expect(err).toHaveBeenCalledWith('error 500');
    stop();
    await vi.advanceTimersByTimeAsync(10000);
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
