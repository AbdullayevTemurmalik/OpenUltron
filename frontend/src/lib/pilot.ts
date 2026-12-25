/** Pilot on the phone: PilotService.kt reads the screen and taps; this hands it the request and the AIs to ask. */
import { invoke } from '@tauri-apps/api/core';
import { errorText, pcKeys, routes } from './brain';
import type { PhoneLink } from './phone';

/** old: Android 10 or earlier. off: not allowed yet in Android's Accessibility settings. */
export const pilotState = (): Promise<'old' | 'off' | 'ready'> =>
  invoke<{ state: 'old' | 'off' | 'ready' }>('plugin:ultronpilot|state').then((r) => r.state, () => 'old');
export const allowPilot = () => invoke('plugin:ultronpilot|allow').catch(() => undefined);

/** The clouds that may drive, in your order. Gemma is too slow for it, so it never does. */
export const pilotRoutes = (link: PhoneLink, pc = pcKeys()) =>
  routes(link, pc, [], null, false, { temperature: 0, max_tokens: 400 }, true).flatMap((r) =>
    'url' in r ? [{ url: r.url, key: r.key, body: JSON.stringify(r.body) }] : [],
  );

/** Does the request; resolves to what Ultron says at the end. */
export async function fly(request: string, link: PhoneLink, signal: AbortSignal): Promise<string> {
  const ways = pilotRoutes(link);
  if (!ways.length) return 'Pilot needs an AI key. Add a free one in Settings.';
  const halt = () => void invoke('plugin:ultronpilot|halt').catch(() => undefined);
  signal.addEventListener('abort', halt);
  try {
    return (await invoke<{ said: string }>('plugin:ultronpilot|fly', { request, routes: ways })).said;
  } catch (e) {
    return errorText(e) === 'off' ? 'Pilot is switched off in Android’s Accessibility settings.' : 'Pilot couldn’t start. Check your AI key in Settings.';
  } finally {
    signal.removeEventListener('abort', halt);
  }
}
