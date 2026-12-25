import { describe, expect, it } from 'vitest';
import { ecc, linkCode, parseTailnetAddress, qr, QR_MAX, readLinkCode } from './qr';

const KEY = 'abcDEF123_-abcDEF123_-abcDEF1234';

/** Reads our own code back the way a scanner does: unmask, walk the zigzag, check the bytes. */
function read(m: boolean[][]): { text: string; clean: boolean } {
  const N = 37;
  const fixed = (x: number, y: number) =>
    x === 6 || y === 6 || (x < 9 && y < 9) || (x >= N - 8 && y < 9) || (x < 9 && y >= N - 8) || (Math.abs(x - 30) <= 2 && Math.abs(y - 30) <= 2);
  const bits: number[] = [];
  let up = true;
  for (let r = N - 1; r > 0; r -= 2, up = !up) {
    if (r === 6) r--;
    for (let i = 0; i < N; i++)
      for (const x of [r, r - 1]) {
        const y = up ? N - 1 - i : i;
        if (!fixed(x, y)) bits.push(Number(m[y][x] !== ((x + y) % 2 === 0)));
      }
  }
  const byte = (at: number) => parseInt(bits.slice(at, at + 8).join(''), 2);
  const all = Array.from({ length: 134 }, (_, i) => byte(i * 8));
  const text = String.fromCharCode(...Array.from({ length: byte(4) }, (_, i) => byte(12 + i * 8)));
  return { text, clean: ecc(all.slice(0, 108)).join() === all.slice(108).join() };
}

describe('phone link code', () => {
  it('survives the trip from PC to phone', () => {
    const code = linkCode('https://my-pc.tail1234.ts.net', KEY);
    expect(read(qr(code))).toEqual({ text: code, clean: true });
    expect(readLinkCode(code)).toEqual({ address: 'https://my-pc.tail1234.ts.net', key: KEY });
  });

  it.each([
    'https://my-pc.tail1234.ts.net',
    `ultron-link:evil.example.com#${KEY}`,
    `ultron-link:evil.com/x.ts.net#${KEY}`,
    `ultron-link:user@pc.ts.net#${KEY}`,
    `ultron-link:pc.ts.net.evil.com#${KEY}`,
    'ultron-link:pc.tail1.ts.net#short',
  ])('refuses %s', (t) => expect(readLinkCode(t)).toBeNull());

  it('refuses text that does not fit', () => expect(() => qr('x'.repeat(QR_MAX + 1))).toThrow());

  // The worked "HELLO WORLD" check bytes use another length; this pins the maths instead:
  // check bytes of all zeros are zeros, and one changed byte always changes them.
  it('error correction notices a change', () => {
    const zero = new Array<number>(108).fill(0);
    expect(ecc(zero).every((b) => b === 0)).toBe(true);
    expect(ecc([...zero.slice(1), 1]).some((b) => b)).toBe(true);
  });

  it('validates typed PC addresses with the same https + ts.net rule as QR', () => {
    expect(parseTailnetAddress('https://my-pc.tail1234.ts.net')).toBe('https://my-pc.tail1234.ts.net');
    expect(parseTailnetAddress('  HTTPS://My-PC.tail1.ts.net/  ')).toBe('https://my-pc.tail1.ts.net');
    for (const bad of [
      '',
      'http://my-pc.tail1234.ts.net',
      'my-pc.tail1234.ts.net',
      'https://evil.example.com',
      'https://pc.ts.net.evil.com',
      'https://user@pc.tail1.ts.net',
      'https://pc.tail1.ts.net:8443',
      'https://pc.tail1.ts.net/extra',
      'javascript:alert(1)',
    ]) {
      expect(parseTailnetAddress(bad), bad).toBeNull();
    }
  });
});
