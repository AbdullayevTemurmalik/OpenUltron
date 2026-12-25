import { expect, it, vi } from 'vitest';

const native = vi.hoisted(() => ({ calls: [] as [string, unknown][], fail: '' }));
vi.mock('@tauri-apps/api/core', () => ({
  Channel: class {},
  invoke: async (c: string, a: unknown) => {
    native.calls.push([c, a]);
    if (native.fail) throw { message: native.fail };
    return { said: 'Done: send my report.' };
  },
}));

import { parseTask, runTask } from './teach';

const known = ['send my report', 'open youtube and play lonely'];

it('knows when you want to teach it', () => {
  for (const s of ['Let me teach you to send my report', 'Ultron, I’ll show you how to send my report.', 'watch me send my report'])
    expect(parseTask(s, [])).toEqual({ do: 'learn', name: 'send my report' });
  for (const s of ['let me show you my dog', 'I want to teach you my voice', 'teach me French', 'watch this']) expect(parseTask(s, [])).toBeNull();
});

it('repeats only the task you named', () => {
  expect(parseTask('Hey Ultron, send my report please!', known)).toEqual({ do: 'replay', name: 'send my report' });
  expect(parseTask('do Send my report', known)).toEqual({ do: 'replay', name: 'send my report' });
  expect(parseTask('open YouTube and play Lonely', known)).toEqual({ do: 'replay', name: 'open youtube and play lonely' });
  for (const s of ['send my reports', 'send my report to Asha', 'open youtube', 'forget my sister']) expect(parseTask(s, known)).toBeNull();
});

it('lists and forgets', async () => {
  expect(parseTask('what have I taught you?', [])).toEqual({ do: 'list' });
  expect(parseTask('forget how to send my report', known)).toEqual({ do: 'unlearn', name: 'send my report' });
  const signal = new AbortController().signal;
  expect(await runTask({ do: 'list' }, [], signal)).toMatch(/Nothing yet/);
  expect(await runTask({ do: 'list' }, [{ name: 'send my report', steps: [] }], signal)).toBe('You taught me: send my report.');
});

it('hands the task to the phone, and STOP too', async () => {
  native.calls.length = 0;
  const stop = new AbortController();
  const said = runTask({ do: 'replay', name: 'send my report' }, [], stop.signal);
  stop.abort();
  expect(await said).toBe('Done: send my report.');
  expect(native.calls).toEqual([['plugin:ultronpilot|replay', { name: 'send my report' }], ['plugin:ultronpilot|halt', undefined]]);
  native.fail = 'off';
  expect(await runTask({ do: 'replay', name: 'x' }, [], new AbortController().signal)).toContain('switched off');
});
