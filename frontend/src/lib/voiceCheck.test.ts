/**
 * The window answers only its owner's voice — including the short phrases that
 * used to skip the check and the local Whisper ears that never checked (#81).
 *
 * The server side of this (voice_id, MIN_SECONDS, the 0.30 cut-off) is covered
 * by tests/test_voice_id.py; here we cover what the window does with the answer.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { checkNoAudio, checkOwnerPcm, ignoredNote, isIgnoredNote, isOwnerBlob } from './voiceCheck';

const OWNER = { owner: true, short: false };

type FetchArgs = [string, RequestInit];

/** fetch stub that answers `body`, remembering how it was called. */
function stubFetch(body: unknown) {
  const mock = vi.fn(async (..._args: FetchArgs) => ({ ok: true, json: async () => body }));
  vi.stubGlobal('fetch', mock);
  return mock;
}

/** OfflineAudioContext stand-in: decodeAudioData hands back `samples` of audio. */
function stubDecode(samples: number) {
  vi.stubGlobal(
    'OfflineAudioContext',
    class {
      async decodeAudioData() {
        return { getChannelData: () => new Float32Array(samples).fill(0.1) };
      }
    },
  );
}

beforeEach(() => {
  vi.spyOn(console, 'info').mockImplementation(() => {});
  vi.spyOn(console, 'warn').mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('checkOwnerPcm', () => {
  it('posts the PCM and rejects a voice that is not the owner', async () => {
    const fetchMock = stubFetch({ owner: false, score: 0.1 });
    const pcm = new Int16Array(16000);

    expect(await checkOwnerPcm(pcm, 16000)).toEqual({ owner: false, short: false });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/v1/ultron/voice/check?rate=16000&conv=voice');
    expect(init.method).toBe('POST');
    expect(init.body).toBe(pcm);
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/octet-stream');
  });

  it('accepts the owner, and a clip the server was too short to judge', async () => {
    stubFetch({ owner: true, score: 0.42 });
    expect(await checkOwnerPcm(new Int16Array(16000), 16000)).toEqual(OWNER);

    // voice_id.MIN_SECONDS: score is null and the server says owner.
    stubFetch({ owner: true, score: null });
    expect(await checkOwnerPcm(new Int16Array(3200), 16000)).toEqual(OWNER);
  });

  it('rejects a short clip the server refuses while a yes is pending', async () => {
    stubFetch({ owner: false, score: null, too_short: true });
    expect(await checkOwnerPcm(new Int16Array(3200), 16000)).toEqual({ owner: false, short: true });
  });

  it('judges a clip the server refuses (e.g. rate too high) like no audio', async () => {
    const fetchMock = vi.fn(async (_url: string, init: RequestInit) =>
      (init.body as Int16Array).length
        ? { ok: false, json: async () => ({ detail: 'Sample rate must be between 8000 and 96000 Hz' }) }
        : { ok: true, json: async () => ({ owner: false, score: null, too_short: true }) },
    );
    vi.stubGlobal('fetch', fetchMock);
    expect(await checkOwnerPcm(new Int16Array(19200), 192000)).toEqual({ owner: false, short: true });
    expect(fetchMock.mock.calls[1][0]).toBe('/v1/ultron/voice/check?rate=16000&conv=voice');
  });

  it('gives up on a hung server and fails open', async () => {
    // fetch only settles when the timeout aborts it.
    const fetchMock = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          const s = init.signal!;
          if (s.aborted) reject(s.reason);
          else s.addEventListener('abort', () => reject(s.reason));
        }),
    );
    vi.stubGlobal('fetch', fetchMock);
    vi.spyOn(AbortSignal, 'timeout').mockImplementation(() => AbortSignal.abort(new DOMException('timed out', 'TimeoutError')));

    expect(await checkNoAudio()).toEqual(OWNER);
    expect(AbortSignal.timeout).toHaveBeenCalledWith(2000);
  });

  it('fails open when the check itself breaks', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('server unreachable');
      }),
    );
    expect(await checkOwnerPcm(new Int16Array(16000), 16000)).toEqual(OWNER);
  });
});

describe('isOwnerBlob', () => {
  it('decodes a recorded utterance to 16 kHz mono and checks it', async () => {
    const fetchMock = stubFetch({ owner: false, score: 0.05 });
    stubDecode(16000 * 2); // the recorder's clip, as the decoder sees it

    expect(await isOwnerBlob(new Blob([new Uint8Array(4000)]))).toEqual({ owner: false, short: false });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/v1/ultron/voice/check?rate=16000&conv=voice');
    expect((init.body as Int16Array).length).toBe(16000 * 2); // samples, not seconds
  });

  it('sends a short clip to the server, which decides (#81)', async () => {
    // A short "yes" must reach the server: while a yes is pending it refuses it.
    const fetchMock = stubFetch({ owner: false, score: null, too_short: true });
    stubDecode(16000 * 0.5);

    expect(await isOwnerBlob(new Blob([new Uint8Array(4000)]))).toEqual({ owner: false, short: true });
    expect((fetchMock.mock.calls[0][1].body as Int16Array).length).toBe(8000);
  });

  it('lets the server decide when the clip cannot be decoded', async () => {
    // Normally that passes; while a yes is pending the server refuses an empty clip.
    const fetchMock = stubFetch({ owner: false, score: null, too_short: true });
    vi.stubGlobal(
      'OfflineAudioContext',
      class {
        async decodeAudioData() {
          throw new Error('not audio');
        }
      },
    );

    expect(await isOwnerBlob(new Blob([new Uint8Array(4000)]))).toEqual({ owner: false, short: true });
    expect((fetchMock.mock.calls[0][1].body as Int16Array).length).toBe(0);
  });
});

describe('checkNoAudio', () => {
  it('asks the server with an empty clip instead of answering anyone (#81)', async () => {
    // The browser ears heard a sentence but there is no mic audio for it.
    const fetchMock = stubFetch({ owner: false, score: null, too_short: true });
    expect(await checkNoAudio()).toEqual({ owner: false, short: true });
    expect((fetchMock.mock.calls[0][1].body as Int16Array).length).toBe(0);

    stubFetch({ owner: true, score: null }); // nothing pending: it passes
    expect(await checkNoAudio()).toEqual(OWNER);
  });
});

describe('ignoredNote', () => {
  it('asks the owner for a longer answer only when the clip was too short', () => {
    expect(ignoredNote('yes', { owner: false, short: false })).toBe('Ignored “yes” (not your voice).');
    expect(ignoredNote('yes', { owner: false, short: true })).toContain('yes, please, Ultron');
    expect(ignoredNote('yes', { owner: false, short: true })).toContain('type it');
  });

  it('both notes are shown in the transcript, other system lines are not', () => {
    // The transcript hid the "too short" note, so a refused yes gave no feedback.
    expect(isIgnoredNote(ignoredNote('yes', { owner: false, short: true }))).toBe(true);
    expect(isIgnoredNote(ignoredNote('send it', { owner: false, short: false }))).toBe(true);
    expect(isIgnoredNote('Press Space or tap the core to talk.')).toBe(false);
  });
});
