/**
 * "Is the owner talking?" for one utterance of the Ultron window.
 *
 * Two ways in, one server call: the browser ears keep raw mic audio in a ring
 * buffer, the local Whisper ears keep the recorded clip. Both POST raw 16-bit
 * mono PCM to /v1/ultron/voice/check, which answers { owner, score, too_short? }.
 *
 * The server decides about short clips too: normally they pass (they can't be
 * judged), but while a send/post/PC action waits for a yes they don't (#81).
 * A broken check fails open: it must never make Ultron deaf.
 */
import { authHeaders } from './api';
import { hub } from './phone';

/** owner: answer it. short: rejected only because it was too short to judge. */
export type Verdict = { owner: boolean; short: boolean };

const OWNER: Verdict = { owner: true, short: false };
// A hung server must not hang the reply: give up and fail open (the check takes ~0.3 s).
const CHECK_TIMEOUT_MS = 2000;

/** Server voice check of raw 16-bit mono PCM at `rate` Hz. */
export async function checkOwnerPcm(pcm: Int16Array<ArrayBuffer>, rate: number): Promise<Verdict> {
  try {
    const r = await fetch(`${hub()}/v1/ultron/voice/check?rate=${rate}&conv=voice`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/octet-stream' }),
      body: pcm,
      signal: AbortSignal.timeout(CHECK_TIMEOUT_MS),
    });
    // A refused clip (e.g. a 192 kHz mic is over the rate cap) isn't a pass: judge it
    // like no audio, so it still can't answer a pending yes (#81).
    if (!r.ok && pcm.length) return checkNoAudio();
    const d = await r.json();
    console.info('[ultron] voice check', d.score);
    return { owner: d.owner !== false, short: d.too_short === true };
  } catch (e) {
    console.warn('[ultron] voice check failed:', e);
    return OWNER;
  }
}

/** No audio for an utterance (no mic buffer, or it couldn't be decoded): an empty
 * clip, which the server lets through unless a yes is pending. */
export const checkNoAudio = (): Promise<Verdict> => checkOwnerPcm(new Int16Array(0), 16000);

/** The same check for a recorded utterance (the local Whisper ears): decode the
 * clip to 16 kHz mono PCM first, since the browser recorded webm/opus. */
export async function isOwnerBlob(blob: Blob): Promise<Verdict> {
  try {
    const audio = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(await blob.arrayBuffer());
    const data = audio.getChannelData(0).subarray(0, 16000 * 25); // server takes at most 30 s
    const pcm = new Int16Array(data.length);
    for (let i = 0; i < data.length; i++) pcm[i] = Math.max(-1, Math.min(1, data[i])) * 32767;
    return await checkOwnerPcm(pcm, 16000);
  } catch (e) {
    console.warn('[ultron] voice check: could not decode the recording:', e);
    return checkNoAudio();
  }
}

/** What the window shows for an utterance it didn't act on. */
export function ignoredNote(said: string, v: Verdict): string {
  return v.short
    ? `Didn't act on “${said}”: too short to tell it's you. Say a bit more, like “yes, please, Ultron” or “no, cancel that”, or type it.`
    : `Ignored “${said}” (not your voice).`;
}

/** Is this system line one of ignoredNote's? The transcript hides other system lines. */
export const isIgnoredNote = (text: string): boolean =>
  text.startsWith('Didn\'t act on “') || text.endsWith('(not your voice).');
