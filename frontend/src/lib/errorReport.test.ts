import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  ISSUE_NEW_URL,
  buildIssueBody,
  buildIssueLink,
  clearConsoleEntries,
  formatConsoleEntries,
  getConsoleEntries,
  installConsoleCapture,
  redactSecrets,
} from './errorReport';

afterEach(() => {
  clearConsoleEntries();
  vi.restoreAllMocks();
});

describe('errorReport', () => {
  it('captures console.error after install', async () => {
    const origError = console.error;
    vi.spyOn(console, 'error').mockImplementation(() => {});
    installConsoleCapture();
    console.error('boom', new Error('bad thing'));
    await Promise.resolve();
    const entries = getConsoleEntries();
    expect(entries.some((e) => e.level === 'error' && e.text.includes('boom'))).toBe(true);
    console.error = origError;
  });

  it('redacts bearer tokens and api keys', () => {
    const out = redactSecrets('Authorization: Bearer sk-abcdefghijklmnop api_key=supersecretvalue123');
    expect(out).not.toContain('sk-abcdefghijklmnop');
    expect(out).not.toContain('supersecretvalue123');
    expect(out).toContain('<redacted>');
  });

  it('builds a report with model/backend/error and console only when included', () => {
    const entries = [{ level: 'error' as const, text: 'console err', at: '2026-01-01T00:00:00Z' }];
    const base = {
      message: 'Model failed',
      cause: 'not-found',
      steps: ['ultron doctor'],
      model: 'local',
      backend: 'ultron brain',
      provider: 'custom',
      error: 'Model not found',
    };
    const withoutConsole = buildIssueBody(base);
    expect(withoutConsole).toContain('Model failed');
    expect(withoutConsole).toContain('ultron doctor');
    expect(withoutConsole).toContain('Model not found');
    expect(withoutConsole).not.toContain('console err');

    const withConsole = buildIssueBody(base, { consoleEntries: entries, includeConsole: true });
    expect(withConsole).toContain('console err');
    expect(formatConsoleEntries(entries)).toContain('ERROR: console err');
  });

  it('exposes __ultronConsole helpers', () => {
    installConsoleCapture();
    const target = typeof window !== 'undefined' ? window : globalThis;
    const api = Object.getOwnPropertyDescriptor(target, '__ultronConsole')?.value;
    expect(api).toBeTruthy();
    expect(typeof api.get).toBe('function');
    expect(typeof api.clear).toBe('function');
    expect(typeof api.issue).toBe('function');
  });
});

describe('redaction of real provider keys', () => {
  it('removes the keys the review listed, and a ?key= in a URL', () => {
    const text = [
      'google AIzaSyD-1234567890abcdefghijklmnop',
      'nvidia nvapi-AbCdEf0123456789GhIjKlMn',
      'groq gsk_abcdefghijklmnopqrstuvwx',
      'anthropic sk-ant-api03-abcdefghijklmnopqrstuv',
      'GET https://api.example.com/v1/chat?key=sk_live_abcdef&top=1',
    ].join('\n');
    const out = redactSecrets(text);
    for (const secret of ['AIzaSyD-1234567890abcdefghijklmnop', 'nvapi-', 'gsk_abcdefghijklmnopqrstuvwx', 'sk-ant-api03', 'sk_live_abcdef']) {
      expect(out).not.toContain(secret);
    }
    expect(out).toContain('top=1'); // the rest of the query survives
  });

  it('removes a Windows or POSIX account name from a path', () => {
    const out = redactSecrets(String.raw`C:\Users\elton\AppData\Local\ultron.log and /home/elton/keys`);
    expect(out).not.toContain('elton');
    expect(out).toContain('<user>');
  });

  it('removes a login from a URL but keeps the host', () => {
    const out = redactSecrets('https://elton:hunter2@example.com/v1');
    expect(out).not.toContain('hunter2');
    expect(out).toContain('example.com');
  });

  // Made-up values in each provider's real shape: a `custom` provider means any of
  // them can end up in an error, so no prefix may be left readable.
  const SHAPES: [string, string][] = [
    ['github_pat_', 'github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz0123456789'],
    ['hf_', 'hf_abcdefghijklmnopqrstuvwxyz0123456789'],
    ['xai-', 'xai-abcdefghijklmnopqrstuvwxyz0123456789'],
    ['csk-', 'csk-abcdefghijklmnopqrstuvwxyz0123456789'],
    ['pplx-', 'pplx-abcdefghijklmnopqrstuvwxyz0123456789'],
    ['telegram', '123456789:AAabcdefghijklmnopqrstuvwxyz0123456'],
  ];
  for (const [name, secret] of SHAPES) {
    it(`redacts a ${name} key`, () => {
      const out = redactSecrets(`provider key ${secret} rejected`);
      expect(out).not.toContain(secret);
      expect(out).toContain('<redacted>');
    });
  }

  it('redacts a key inside JSON, where a quote follows the name', () => {
    // No provider prefix in the value: the quote after `api_key` is the only thing
    // the name-based rule would stop at, so this fails if the JSON rule is missing.
    const out = redactSecrets('{"api_key": "plainmadeupvalue123", "model": "ultron-free"}');
    expect(out).not.toContain('plainmadeupvalue123');
    expect(out).toContain('"model": "ultron-free"'); // the rest of the JSON survives
  });

  it('redacts an email address', () => {
    const out = redactSecrets('login failed for elton.aguiar+ultron@example.co.uk at 12:00');
    expect(out).not.toContain('elton.aguiar');
    expect(out).not.toContain('example.co.uk');
    expect(out).toContain('at 12:00');
  });

  it('redacts a Windows user path inside the stringified diagnostics', () => {
    const body = buildIssueBody({
      message: 'log write failed',
      diagnostics: { logPath: String.raw`C:\Users\elton\AppData\Local\ultron.log`, rows: [String.raw`C:\Users\elton\x`] },
    });
    expect(body).toContain('### Diagnostics');
    expect(body).not.toContain('elton');
    expect(body).toContain(String.raw`C:\\Users\\<user>`);
  });

  it('redacts the message and cause too, not only the raw error', () => {
    const body = buildIssueBody({
      message: 'Failed with key sk-abcdefghijklmnopqrstuvwx',
      cause: 'nvapi-AbCdEf0123456789GhIjKlMn',
    });
    expect(body).not.toContain('sk-abcdefghijklmnopqrstuvwx');
    expect(body).not.toContain('nvapi-AbCdEf0123456789GhIjKlMn');
    expect(body).toContain('Failed with key <redacted>');
  });
});

describe('the GitHub issue link', () => {
  const consoleBox = Array.from({ length: 120 }, (_, i) => ({
    level: 'error' as const,
    text: `line ${i} ${'x'.repeat(180)}`,
    at: '2026-01-01T00:00:00Z',
  }));

  it('stays a link GitHub accepts when the report is long', () => {
    const { url, shortened } = buildIssueLink(
      { message: 'Model failed', error: 'E'.repeat(4000) },
      { consoleEntries: consoleBox, includeConsole: true },
    );
    expect(shortened).toBe(true);
    expect(url.length).toBeLessThanOrEqual(9000);
    expect(url.startsWith(ISSUE_NEW_URL)).toBe(true);
    const body = decodeURIComponent(url.split('&body=')[1]);
    expect(body).toContain('Model failed');
    expect(body).toContain('Copy details');
  });

  it('keeps the whole report in the link when it fits', () => {
    const { url, shortened } = buildIssueLink({ message: 'Model failed', cause: 'auth' });
    expect(shortened).toBe(false);
    expect(decodeURIComponent(url)).toContain('**Cause:** auth');
  });
});
