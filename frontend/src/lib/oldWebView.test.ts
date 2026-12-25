import html from '../../index.html?raw';
import { expect, it } from 'vitest';

const code = html.match(/<script>([\s\S]*?)<\/script>/)![1];

/** What the page shows once the 10 seconds are over. */
function after10s(children: number, userAgent: string, inset = true): string {
  const root = { childNodes: { length: children }, style: {}, textContent: '' };
  new Function('document', 'navigator', 'setTimeout', 'CSS', code)({ getElementById: () => root }, { userAgent }, (f: () => void) => f(), { supports: () => inset });
  return root.textContent;
}

it('says what to update when the app never appears on an old phone', () => {
  expect(after10s(0, 'Android 11; Chrome/83')).toContain('Android System WebView');
  expect(after10s(3, 'Android 11; Chrome/83', false)).toContain('Android System WebView'); // it runs, but nothing can be seen
  expect(after10s(1, 'Android 14; Chrome/140')).toBe('');
  expect(after10s(0, 'Windows NT 10.0')).toBe('');
});
