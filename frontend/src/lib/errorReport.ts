/**
 * Error details + one-click issue reporting for Ultron's UI errors.
 *
 * Captures the last browser console errors/warnings on the page, builds a
 * markdown report (error, model, backend, diagnostics, console), and offers
 * copy / GitHub issue. Everything that goes into either one is redacted first:
 * a report is meant to be pasted into a public issue. Browser console errors are NEVER auto-sent: the user
 * explicitly ticks "include console errors" before they are added to the report.
 *
 * Manual extraction (when the page can't help):
 *   1. Open DevTools (F12) -> Console tab; errors are in red.
 *   2. Or run in the Console: window.__ultronConsole.get()
 *   3. Or paste `window.__ultronConsole.issue()` to get the full markdown report.
 */

export type ConsoleEntry = {
  level: 'error' | 'warn';
  text: string;
  at: string;
  stack?: string;
};

export type ErrorReportInput = {
  message: string;
  cause?: string;
  steps?: string[];
  model?: string;
  backend?: string;
  provider?: string;
  diagnostics?: Record<string, unknown>;
  error?: string;
};

const MAX_ENTRIES = 100;
const entries: ConsoleEntry[] = [];
let installed = false;

function push(level: 'error' | 'warn', args: unknown[], stack?: string) {
  let text = '';
  try {
    text = args
      .map((a) => (a instanceof Error ? `${a.name}: ${a.message}` : typeof a === 'string' ? a : JSON.stringify(a)))
      .join(' ');
  } catch {
    text = String(args[0]);
  }
  entries.push({ level, text: text.slice(0, 2000), at: new Date().toISOString(), stack: stack?.slice(0, 4000) });
  if (entries.length > MAX_ENTRIES) entries.splice(0, entries.length - MAX_ENTRIES);
}

/** Install global console/error capture once (idempotent). */
export function installConsoleCapture(): void {
  if (installed) return;
  installed = true;
  const origError = console.error.bind(console);
  const origWarn = console.warn.bind(console);
  console.error = (...args: unknown[]) => {
    const err = args.find((a) => a instanceof Error) as Error | undefined;
    push('error', args, err?.stack);
    origError(...args);
  };
  console.warn = (...args: unknown[]) => {
    const err = args.find((a) => a instanceof Error) as Error | undefined;
    push('warn', args, err?.stack);
    origWarn(...args);
  };
  if (typeof window !== 'undefined') {
    window.addEventListener('error', (e) => {
      push('error', [e.message || `${e.error}`], e.error?.stack);
    });
    window.addEventListener('unhandledrejection', (e) => {
      const err = e.reason instanceof Error ? e.reason : null;
      const reason = err ? `${err.name}: ${err.message}` : String(e.reason);
      push('error', [`Unhandled rejection: ${reason}`], err?.stack);
    });
  }
  const target = typeof window !== 'undefined' ? window : globalThis;
  Object.assign(target, {
    __ultronConsole: {
      get: () => [...entries],
      clear: () => {
        entries.length = 0;
      },
      issue: () => buildIssueBody({ message: 'Manual report from window.__ultronConsole.issue()' }),
    },
  });
}

export function getConsoleEntries(): ConsoleEntry[] {
  return [...entries];
}

export function clearConsoleEntries(): void {
  entries.length = 0;
}

export function formatConsoleEntries(list: ConsoleEntry[]): string {
  if (!list.length) return '(none captured)';
  return list
    .map((e) => `[${e.at}] ${e.level.toUpperCase()}: ${e.text}${e.stack ? `\n${e.stack}` : ''}`)
    .join('\n');
}

/**
 * Every credential shape and personal identifier, replaced before it is shown or
 * sent.
 *
 * The report is pasted into a public issue, so this covers every provider the app
 * can be pointed at, a `?key=` in a URL, an email address, and the Windows/UNIX
 * account name inside a path (a stack trace usually carries both). A `custom`
 * provider can be anything, so provider keys are matched by prefix wherever they
 * appear and by name inside JSON. It over-redacts on purpose: a lost detail costs a
 * question, a leaked key is permanent.
 */
export function redactSecrets(text: string): string {
  return (
    text
      .replace(/(Bearer\s+)[A-Za-z0-9._\-]{10,}/gi, '$1<redacted>')
      .replace(/\b(sk|ghp|gho|ghs|xoxb|xoxp|AKIA)[A-Za-z0-9_\-]{12,}\b/g, '<redacted>')
      // Provider-prefixed keys: Google, NVIDIA, Groq, Anthropic, OpenRouter, Stripe,
      // GitHub fine-grained PAT, Hugging Face, xAI, Cerebras, Perplexity.
      .replace(/\bAIza[0-9A-Za-z_\-]{20,}/g, '<redacted>')
      .replace(/\bnvapi-[0-9A-Za-z_\-]{20,}/g, '<redacted>')
      .replace(/\bgsk_[0-9A-Za-z]{20,}/g, '<redacted>')
      .replace(/\bsk-ant-[0-9A-Za-z_\-]{20,}/g, '<redacted>')
      .replace(/\bsk-or-v1-[0-9a-f]{20,}/g, '<redacted>')
      .replace(/\b(rk|pk)_(live|test)_[0-9A-Za-z]{16,}/g, '<redacted>')
      .replace(/\bgithub_pat_[0-9A-Za-z_]{20,}/g, '<redacted>')
      .replace(/\bhf_[0-9A-Za-z]{20,}/g, '<redacted>')
      .replace(/\bxai-[0-9A-Za-z_\-]{20,}/g, '<redacted>')
      .replace(/\bcsk-[0-9A-Za-z]{20,}/g, '<redacted>')
      .replace(/\bpplx-[0-9A-Za-z]{20,}/g, '<redacted>')
      // Telegram bot token: the bot id, a colon, then the secret.
      .replace(/\b\d{6,12}:[A-Za-z0-9_\-]{30,}/g, '<redacted>')
      // `?key=`, `&api_key=`, `?token=` and their friends, inside any URL.
      .replace(/([?&](?:key|api[_-]?key|access[_-]?token|token|sig|signature)=)[^&\s"']{4,}/gi, '$1<redacted>')
      // JSON (`"api_key": "…"`): the quote after the name would stop the `[=:]` rule
      // below, and a `custom` provider can name its key anything.
      .replace(
        /("(?:api[_-]?key|key|access[_-]?token|refresh[_-]?token|auth[_-]?token|token|password|passwd|secret|client[_-]?secret|private[_-]?key|credential|authorization|signature)"\s*:\s*")(?:[^"\\]|\\.)*"/gi,
        '$1<redacted>"',
      )
      .replace(/((?:api[_-]?key|token|password|secret|passwd)\s*[=:]\s*)[^\s"']{6,}/gi, '$1<redacted>')
      // A URL's user:password (https://user:pw@host) keeps the host, drops the login.
      .replace(/(\/\/)[^/\s:@]+:[^/\s@]+@/g, '$1<redacted>@')
      // C:\Users\<name> and /home/<name>: the account name is personal data.
      .replace(/([A-Za-z]:\\Users\\|\/home\/|\/Users\/)[^\\/\s"']+/g, '$1<user>')
      // An email address is an account name with a domain; `<redacted>@` from the
      // rule above is left alone so the host still reads.
      .replace(/(^|[^A-Za-z0-9._%+\-<>])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}/g, '$1<email>')
  );
}

/**
 * A diagnostics object with every string put through redactSecrets, before
 * `JSON.stringify` escapes it. Stringifying first doubles every backslash, so
 * `C:\Users\Name` arrives as `C:\\Users\\Name` and the path rule no longer sees a
 * path; redacting the values keeps the rule on the text it was written for.
 */
function redactValues(value: unknown, depth = 0): unknown {
  if (typeof value === 'string') return redactSecrets(value);
  if (depth > 8) return typeof value === 'object' ? '<nested>' : value;
  if (Array.isArray(value)) return value.map((v) => redactValues(v, depth + 1));
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) out[k] = redactValues(v, depth + 1);
    return out;
  }
  return value;
}

export function buildIssueBody(
  input: ErrorReportInput,
  opts: { consoleEntries?: ConsoleEntry[]; includeConsole?: boolean } = {},
): string {
  const lines: string[] = [];
  lines.push('### What happened');
  lines.push('');
  // Every field goes through redactSecrets, not just the raw error: a `message` is
  // built from exception text often enough to carry a key or an account name.
  lines.push(redactSecrets(input.message || '(no message)'));
  if (input.cause) lines.push('', `**Cause:** ${redactSecrets(input.cause)}`);
  if (input.steps?.length) {
    lines.push('', '**What to try:**');
    for (const s of input.steps) lines.push(`- ${redactSecrets(s)}`);
  }
  lines.push('', '### Environment');
  lines.push('');
  lines.push(`- Model: ${input.model || '(unknown)'}`);
  const who = [input.backend, input.provider].filter(Boolean).join(' / ') || '(unknown)';
  lines.push(`- Backend/provider: ${who}`);
  lines.push(`- User agent: ${typeof navigator !== 'undefined' ? navigator.userAgent : '(unknown)'}`);
  if (input.error) {
    lines.push('', '### Error');
    lines.push('```');
    lines.push(redactSecrets(input.error.slice(0, 4000)));
    lines.push('```');
  }
  if (input.diagnostics) {
    lines.push('', '### Diagnostics');
    lines.push('```json');
    lines.push(redactSecrets(JSON.stringify(redactValues(input.diagnostics), null, 2).slice(0, 6000)));
    lines.push('```');
  }
  if (opts.includeConsole) {
    lines.push('', '### Browser console (last errors/warnings)');
    lines.push('```');
    lines.push(redactSecrets(formatConsoleEntries(opts.consoleEntries || getConsoleEntries()).slice(0, 12000)));
    lines.push('```');
  }
  lines.push('', '---', '_Reported from the Ultron HUD error panel._');
  return lines.join('\n');
}

export const ISSUE_NEW_URL = 'https://github.com/codeWithNitish01/OpenUltron/issues/new';

/** GitHub stops accepting a prefilled body well before this (a long URL 414s). */
export const ISSUE_URL_BUDGET = 6000;

/**
 * The report as a link GitHub will accept.
 *
 * A pre-filled issue body travels in the URL, so a long error plus the console box
 * makes one thousands of characters past what GitHub takes and the link opens
 * nothing. The link therefore carries the essentials (what happened, cause, steps,
 * model, provider, the first lines of the error) and says so; the panel's Copy
 * button still hands over the full text.
 */
export function buildIssueLink(
  report: ErrorReportInput,
  opts: { consoleEntries?: ConsoleEntry[]; includeConsole?: boolean } = {},
): { url: string; shortened: boolean } {
  const title = `[UI error] ${redactSecrets(report.message || 'Ultron error').slice(0, 90)}`;
  const full = buildIssueBody(report, opts);
  const url = (body: string) =>
    `${ISSUE_NEW_URL}?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
  if (url(full).length <= ISSUE_URL_BUDGET) return { url: url(full), shortened: false };

  const lines: string[] = ['### What happened', '', redactSecrets(report.message || '(no message)')];
  if (report.cause) lines.push('', `**Cause:** ${redactSecrets(report.cause)}`);
  if (report.steps?.length) {
    lines.push('', '**What to try:**');
    for (const s of report.steps) lines.push(`- ${redactSecrets(s)}`);
  }
  lines.push('', '### Environment', '');
  lines.push(`- Model: ${report.model || '(unknown)'}`);
  const who = [report.backend, report.provider].filter(Boolean).join(' / ') || '(unknown)';
  lines.push(`- Backend/provider: ${who}`);
  if (report.error) {
    lines.push('', '### Error (first lines)', '```');
    lines.push(redactSecrets(report.error.slice(0, 1200)));
    lines.push('```');
  }
  lines.push('', '_The full report, with the console output, is in the app under "Copy details"._');
  const body = lines.join('\n');
  const shortened = url(body);
  // Still too long (a huge message): cut the body itself rather than hand GitHub a
  // link it refuses. The tail that goes is repeated in "Copy details".
  if (shortened.length <= ISSUE_URL_BUDGET) return { url: shortened, shortened: true };
  const room = Math.max(400, Math.floor((ISSUE_URL_BUDGET - url('').length) / 4));
  return { url: url(body.slice(0, room) + '\n\n_(shortened for the link)_'), shortened: true };
}
