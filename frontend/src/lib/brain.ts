/**
 * What answers when the phone works without the PC: cloud keys, free and paid (yours, or
 * the PC's, copied when you link), and Google's Gemma running on the phone itself.
 * One that fails hands over to the next, which on the PC is OmniRoute's job.
 */
import { Channel, invoke } from '@tauri-apps/api/core';
import { withImage, type PhoneLink } from './phone';
import { clearVaultPcKeys, readVaultPcKeys, writeVaultPcKeys, type VaultPcKeys } from './vault';

type Msg = { role: string; content: string };
type Other = { base: string; key: string; model: string };
export type Provider = 'nvidia' | 'openrouter' | 'google' | 'claude' | 'openai';
/** The ones that cost you money. They answer only after you switch one on; 'other' is any AI you or the PC set up by address. */
export type Paid = 'claude' | 'openai' | 'other';
export const FREE: Provider[] = ['nvidia', 'openrouter', 'google'];
export type AiKeys = VaultPcKeys;
export type Route = { name: string; url: string; key: string; body: Record<string, unknown> } | { name: 'Gemma' };

// Checked 2026-12-21. The free ones are tried in this order. `sees`: the ones for pictures.
// reasoning_effort none: answer now instead of thinking silently first.
// `drives`: the ones that find their way around a phone for Pilot (tested 2026-12-22; the light ones tap at random).
const CLOUDS: Record<Provider, { name: string; base: string; text: string[]; sees: string[]; drives?: string[]; more: object }> = {
  nvidia: {
    name: 'NVIDIA',
    base: 'https://integrate.api.nvidia.com/v1',
    text: ['nvidia/nemotron-3.5-lightning-30b-a3b'],
    sees: ['nvidia/nemotron-3-nano-omni-30b-a3b-reasoning', 'nvidia/nemotron-3.5-super-vl-120b-a12b'],
    drives: ['nvidia/nemotron-3.5-super-vl-120b-a12b'],
    more: { reasoning_effort: 'none' },
  },
  openrouter: {
    name: 'OpenRouter',
    base: 'https://openrouter.ai/api/v1',
    text: ['nvidia/nemotron-3.5-lightning:free', 'z-ai/glm-5.3:free'],
    sees: ['google/gemma-4-26b-a4b-it:free', 'google/gemma-4-31b-it:free', 'nvidia/nemotron-3.5-super-vl:free'],
    drives: ['nvidia/nemotron-3.5-super-vl:free', 'z-ai/glm-5.3:free'],
    more: { reasoning_effort: 'none' },
  },
  google: {
    name: 'Google',
    base: 'https://generativelanguage.googleapis.com/v1beta/openai',
    text: ['gemini-3.5-flash-lite', 'gemini-3.8-flash'],
    sees: ['gemini-3.5-flash-lite', 'gemini-3.8-flash'],
    drives: ['gemini-3.8-flash'],
    more: { reasoning_effort: 'low', max_tokens: 2000 }, // it can't stop thinking, and that counts as length
  },
  claude: {
    name: 'Claude',
    base: 'https://api.anthropic.com/v1',
    text: ['claude-haiku-5-5'],
    sees: ['claude-haiku-5-5'],
    more: {},
  },
  openai: {
    name: 'OpenAI',
    base: 'https://api.openai.com/v1',
    text: ['gpt-6-luna'],
    sees: ['gpt-6-luna'],
    more: { reasoning_effort: 'none' },
  },
};

// ----------------------------------------------------- the PC's keys on the phone
export function pcKeys(): AiKeys {
  return readVaultPcKeys();
}

export const forgetPcKeys = (): void => {
  void clearVaultPcKeys();
};

export const forgetPaidPcKeys = (): void => {
  const next = { ...readVaultPcKeys() };
  delete next.claude;
  delete next.openai;
  delete next.other;
  void writeVaultPcKeys(next);
};

/** Copy the PC's AI keys, each time the phone links. Paid keys stay on the PC unless requested. */
export async function copyPcKeys(address: string, key: string, includePaid = false): Promise<boolean> {
  try {
    const query = includePaid ? '?paid=1' : '';
    const r = await fetch(`${address}/v1/ultron/phone/keys${query}`, {
      headers: { 'X-Ultron-Phone': key },
      signal: AbortSignal.timeout(5000),
    });
    if (!r.ok) return false;
    const data = (await r.json()) as AiKeys;
    if (includePaid) {
      await writeVaultPcKeys(data);
      return true;
    }
    const next: AiKeys = { ...data };
    const paidAvail = new Set<string>(next.paid_available ?? []);
    for (const p of ['claude', 'openai', 'other'] as const) {
      if (next[p]) paidAvail.add(p);
      delete next[p];
    }
    if (paidAvail.size) next.paid_available = [...paidAvail];
    await writeVaultPcKeys(next);
    return true;
  } catch {
    return false;
  }
}

/** "nvapi-…", "sk-or-…", "AQ.…", "AIza…", "sk-ant-api…", "sk-proj-…": whose key it is, so nobody has to choose. */
export function keyOwner(key: string): Provider | null {
  const k = key.trim();
  if (/^sk-ant-api\S{20,}$/.test(k)) return 'claude';
  if (/^sk-(proj|svcacct)-\S{20,}$/.test(k)) return 'openai';
  return /^nvapi-\S{20,}$/.test(k) ? 'nvidia' : /^sk-or-\S{20,}$/.test(k) ? 'openrouter' : /^(AQ\.|AIza)\S{20,}$/.test(k) ? 'google' : null;
}

/** Names of the clouds the phone can use now. */
export const cloudNames = (link: PhoneLink, pc: AiKeys = pcKeys()): string[] => [...new Set(routes(link, pc, [], null, false).map((r) => r.name))];

/** Everything that may answer, in the order to try it. Your own key wins over the PC's. Never a paid AI you didn't switch on. */
export function routes(link: PhoneLink, pc: AiKeys, messages: Msg[], image: string | null, gemma: boolean, extra: object = {}, pilot = false): Route[] {
  const cloud: Route[] = [];
  const add = (name: string, o: Other, more: object = {}) => {
    const body: Record<string, unknown> = { ...extra, ...more, model: o.model, messages: withImage(messages, image) };
    if (/^https:\/\/api\.(anthropic|openai)\.com\//.test(o.base)) {
      // Their new models refuse a temperature, and count silent thinking as length.
      delete body.temperature;
      delete body.max_tokens;
      body.max_completion_tokens = 2000;
    }
    cloud.push({ name, key: o.key, url: `${o.base.replace(/\/+$/, '')}/chat/completions`, body });
  };
  if (link.paid === 'other') {
    if (link.cloudKey) add('Your AI', { base: link.cloudBase, key: link.cloudKey, model: link.cloudModel });
    else if (pc.other) add('Your PC’s AI', pc.other);
  }
  const free = FREE.filter((p) => !link.off.includes(p));
  for (const p of link.paid && link.paid !== 'other' ? [link.paid, ...free] : free) {
    const key = link[p] || pc[p];
    const models = (pilot && CLOUDS[p].drives) || (image ? CLOUDS[p].sees : CLOUDS[p].text);
    if (key) for (const model of models) add(CLOUDS[p].name, { base: CLOUDS[p].base, key, model }, CLOUDS[p].more);
  }
  if (!gemma) return cloud;
  return link.gemmaFirst ? [{ name: 'Gemma' }, ...cloud] : [...cloud, { name: 'Gemma' }];
}

// --------------------------------------------------------------------- asking
/** One line of a streamed answer: its text, or null for anything else. Throws the service's error. */
export function sseText(line: string): string | null {
  if (!line.startsWith('data:')) return null;
  let j;
  try {
    j = JSON.parse(line.slice(5));
  } catch {
    return null; // [DONE], keepalives
  }
  if (j.error) throw new Error(j.error.message || 'stream error');
  return j.choices?.[0]?.delta?.content || null;
}

/** Text as the app's own code (BrainPlugin.kt) sends it. */
async function* native(command: string, args: object, signal: AbortSignal): AsyncGenerator<string> {
  const got: string[] = [];
  let over = false;
  let failed: unknown = null;
  let wake = () => {};
  const onData = new Channel<{ text?: string; end?: boolean }>();
  onData.onmessage = (m) => {
    if (m.end) over = true;
    else if (m.text) got.push(m.text);
    wake();
  };
  const stop = () => {
    void invoke('plugin:ultronbrain|aistop').catch(() => undefined);
    wake();
  };
  signal.addEventListener('abort', stop);
  invoke(`plugin:ultronbrain|${command}`, { ...args, onData }).catch((e) => {
    failed = e ?? 'failed';
    wake();
  });
  try {
    for (;;) {
      signal.throwIfAborted();
      while (got.length) yield got.shift()!;
      if (failed) throw new Error(errorText(failed));
      if (over) return;
      await new Promise<void>((r) => (wake = r));
    }
  } finally {
    signal.removeEventListener('abort', stop);
    if (!over && !failed && !signal.aborted) stop();
  }
}

const NO_CORS = /^https:\/\/(integrate\.api\.nvidia\.com|api\.anthropic\.com|api\.z\.ai)\//; // refuse web pages

async function* web(url: string, key: string, body: string, signal: AbortSignal): AsyncGenerator<string> {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}` }, body, signal });
  if (!r.ok || !r.body) throw new Error(String(r.status));
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const lines = (buf + value).split('\n');
    buf = lines.pop() ?? '';
    yield* lines;
  }
}

/** Gemma's request: the rules, the talk so far (its memory is small: the last 8 lines), the question. */
export function gemmaArgs(messages: Msg[], image: string | null) {
  const talk = messages.filter((m) => m.role !== 'system');
  return {
    system: messages.filter((m) => m.role === 'system').map((m) => m.content).join('\n\n'),
    turns: talk.slice(-9, -1).map((m) => ({ role: m.role, text: m.content })),
    ask: talk[talk.length - 1]?.content ?? '',
    image: image ? image.slice(image.indexOf(',') + 1) : '',
  };
}

const PATIENCE = 20_000; // a cloud that says nothing for this long hands over to the next

export async function* answer(route: Route, messages: Msg[], image: string | null, signal: AbortSignal): AsyncGenerator<string> {
  if (!('url' in route)) return yield* native('gemma', gemmaArgs(messages, image), signal);
  const quiet = new AbortController();
  const timer = setTimeout(() => quiet.abort(new Error('slow')), PATIENCE);
  const both = AbortSignal.any([signal, quiet.signal]);
  const body = JSON.stringify({ ...route.body, stream: true });
  try {
    for await (const line of NO_CORS.test(route.url)
      ? native('cloud', { url: route.url, key: route.key, body }, both)
      : web(route.url, route.key, body, both)) {
      const text = sseText(line);
      if (!text) continue;
      clearTimeout(timer);
      yield text;
    }
  } finally {
    clearTimeout(timer);
  }
}

/** An error's own words. Android's plugins reject with an object that isn't an Error: String() of it says nothing. */
export const errorText = (e: unknown): string => String((e as Error)?.message ?? e);

/** Why it didn't answer, in words that say what to do. */
export function why(name: string, e: unknown): string {
  const m = errorText(e);
  if (/^40[13]$/.test(m) || (name === 'Google' && m === '400')) return `${name} didn’t accept the key. Copy it again, or make a new one. A brand-new key can take a minute to start working.`;
  if (/^4(00|29)$/.test(m) && /^(Claude|OpenAI)$/.test(name)) return `${name} refused. Check that you have enough credits there, then try again.`;
  if (m === '402') return `${name} says this key is out of credit.`;
  if (m === '429') return `${name}’s limit is used up for now. Try again later, or add another key.`;
  if (/^4\d\d$/.test(m)) return `${name} didn’t understand the request (${m}).`;
  if (/^5\d\d$|slow|Timeout/i.test(m)) return `${name} is busy right now. Try again in a moment.`;
  if (/fetch|network|UnknownHost|Connect|Socket/i.test(m)) return `${name} can’t be reached. Check your internet.`;
  return m.startsWith(name) ? m : `${name} didn’t answer (${m}).`;
}

/** Try a new key with a tiny question. Returns '' when it works, else what to do. */
export async function tryKey(link: PhoneLink, p: Provider, key: string): Promise<string> {
  const ask = [{ role: 'user', content: 'Say OK.' }];
  const [route] = routes({ ...link, cloudKey: '', nvidia: '', openrouter: '', google: '', claude: '', openai: '', [p]: key, off: [], paid: FREE.includes(p) ? '' : (p as Paid) }, {}, ask, null, false, { max_tokens: 8 });
  try {
    for await (const _ of answer(route, ask, null, AbortSignal.timeout(25_000))) break;
    return '';
  } catch (e) {
    // The free limit or a busy moment: the key itself is fine.
    return /^(429|5\d\d)$/.test((e as Error).message) ? '' : why(CLOUDS[p].name, e);
  }
}

// ---------------------------------------------------------------------- gemma
export type GemmaState = { state: 'none' | 'loading' | 'waiting' | 'checking' | 'ready' | 'failed'; done: number; lowMemory: boolean };
export const gemmaState = (): Promise<GemmaState> =>
  invoke<GemmaState>('plugin:ultronbrain|gemmastatus').catch(() => ({ state: 'none', done: 0, lowMemory: false }) as GemmaState);
/** Load Gemma before you ask, when it is the one that will answer. */
export async function warmGemma(link: PhoneLink): Promise<void> {
  const g = await gemmaState();
  if (g.state !== 'ready' || g.lowMemory) return;
  if (link.gemmaFirst || !navigator.onLine || !cloudNames(link).length) await invoke('plugin:ultronbrain|gemmawarm').catch(() => undefined);
}
export const gemmaGet = (): Promise<void> => invoke('plugin:ultronbrain|gemmaget');
export const gemmaDelete = (): Promise<void> => invoke('plugin:ultronbrain|gemmadelete');
export const openKeyPage = (page: Provider | 'star' | 'problem' | 'releases' | 'privacy' | 'credits'): Promise<void> => invoke('plugin:ultronbrain|open', { page });
export const pasteKey = async (): Promise<string> => (await invoke<{ text?: string }>('plugin:ultronbrain|paste')).text ?? '';
