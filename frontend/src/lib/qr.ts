/**
 * The phone-link QR code: what it says, how the PC draws it and how the phone checks it.
 *
 * ponytail: one fixed size (version 5, error level L, 106 characters) and one fixed mask,
 * which every reader accepts. That is all a pairing link needs, so no QR library.
 */
const SIZE = 37;
const DATA = 108; // data bytes in a version 5-L code
const ECC = 26; // error correction bytes, one block
const FORMAT = 0b111011111000100; // level L, mask 0
export const QR_MAX = 106;

const PREFIX = 'ultron-link:';
const TAILNET_HOST = /^[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net$/;
const PAIR_KEY = /^[A-Za-z0-9_-]{16,64}$/;

/** What the PC's code says. */
export const linkCode = (address: string, key: string): string => `${PREFIX}${new URL(address).host}#${key}`;

/** Parse and normalize a PC's Tailscale HTTPS address (`https://*.ts.net`), or return null. */
export function parseTailnetAddress(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const u = new URL(trimmed);
    if (u.protocol !== 'https:' || u.username || u.password || u.port) return null;
    if ((u.pathname && u.pathname !== '/') || u.search || u.hash) return null;
    const host = u.hostname.toLowerCase();
    return TAILNET_HOST.test(host) ? `https://${host}` : null;
  } catch {
    return null;
  }
}

/** The link inside a scanned code, or null. Only a PC on a tailnet (https, *.ts.net) counts. */
export function readLinkCode(text: string): { address: string; key: string } | null {
  if (!text.startsWith(PREFIX)) return null;
  const rest = text.slice(PREFIX.length);
  const hash = rest.indexOf('#');
  if (hash <= 0) return null;
  const host = rest.slice(0, hash);
  const key = rest.slice(hash + 1);
  if (!TAILNET_HOST.test(host) || !PAIR_KEY.test(key)) return null;
  return { address: `https://${host}`, key };
}

const gf = (a: number, b: number): number => {
  let r = 0;
  for (; b; b >>= 1, a = (a << 1) ^ (a & 128 ? 0x11d : 0)) if (b & 1) r ^= a;
  return r;
};

/** Reed-Solomon check bytes. */
export function ecc(data: number[]): number[] {
  let gen = [1];
  for (let i = 0, root = 1; i < ECC; i++, root = gf(root, 2)) {
    const next = [...gen, 0];
    gen.forEach((g, j) => (next[j + 1] ^= gf(g, root)));
    gen = next;
  }
  const rem = [...data, ...new Array<number>(ECC).fill(0)];
  for (let i = 0; i < data.length; i++) {
    const f = rem[i];
    if (f) gen.forEach((g, j) => (rem[i + j] ^= gf(g, f)));
  }
  return rem.slice(data.length);
}

/** The code as rows of dark (true) and light squares. */
export function qr(text: string): boolean[][] {
  const bytes = [...new TextEncoder().encode(text)];
  if (bytes.length > QR_MAX) throw new Error('too long for the link code');
  // byte mode (0100), 8-bit length, the text, end marker, then padding
  const bits = [0, 1, 0, 0];
  const put = (v: number) => {
    for (let i = 7; i >= 0; i--) bits.push((v >> i) & 1);
  };
  put(bytes.length);
  bytes.forEach(put);
  bits.push(0, 0, 0, 0);
  const data: number[] = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0xec; data.length < DATA; pad ^= 0xec ^ 0x11) data.push(pad);

  const on = Array.from({ length: SIZE }, () => new Array<boolean>(SIZE).fill(false));
  const fixed = Array.from({ length: SIZE }, () => new Array<boolean>(SIZE).fill(false));
  const set = (x: number, y: number, v: boolean) => {
    if (x < 0 || y < 0 || x >= SIZE || y >= SIZE) return;
    on[y][x] = v;
    fixed[y][x] = true;
  };
  for (let i = 0; i < SIZE; i++) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  const square = (cx: number, cy: number, r: number, light: number[]) => {
    for (let dy = -r; dy <= r; dy++)
      for (let dx = -r; dx <= r; dx++) set(cx + dx, cy + dy, !light.includes(Math.max(Math.abs(dx), Math.abs(dy))));
  };
  square(3, 3, 4, [2, 4]);
  square(SIZE - 4, 3, 4, [2, 4]);
  square(3, SIZE - 4, 4, [2, 4]);
  square(30, 30, 2, [1]);
  for (let i = 0; i < 15; i++) {
    const v = ((FORMAT >> i) & 1) === 1;
    // around the top left corner, then split over the other two
    if (i < 6) set(8, i, v);
    else if (i < 8) set(8, i + 1, v);
    else if (i === 8) set(7, 8, v);
    else set(14 - i, 8, v);
    if (i < 8) set(SIZE - 1 - i, 8, v);
    else set(8, SIZE - 15 + i, v);
  }
  set(8, SIZE - 8, true);

  const all = [...data, ...ecc(data)];
  let n = 0;
  for (let right = SIZE - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let i = 0; i < SIZE; i++)
      for (const x of [right, right - 1]) {
        const y = ((right + 1) & 2) === 0 ? SIZE - 1 - i : i;
        if (fixed[y][x]) continue;
        const bit = n < all.length * 8 && ((all[n >> 3] >> (7 - (n & 7))) & 1) === 1;
        n++;
        on[y][x] = bit !== ((x + y) % 2 === 0);
      }
  }
  return on;
}
