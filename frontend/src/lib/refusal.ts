// A server that is down answers every poll with a gateway error, and polling harder makes
// it worse: the HUD backs off after a run of them and says so once, instead of filling the
// console with the same failure (#236, "consecutive-502 backoff + one honest banner").
// Kept out of the page so the counting is testable without a browser.

/** Consecutive gateway failures before the banner appears. Two is a blip, not a dead server. */
export const DEAD_AFTER = 3;

/** The pause added to the poll interval once the server is known to be gone, capped at the
 *  last step so a server that comes back is still noticed within one step. */
const STEPS = [5000, 10000, 20000] as const;

export const MAX_BACKOFF_MS = STEPS[STEPS.length - 1];

export type Refusal = { count: number; status: number };

/** Statuses that mean "nothing answered": the proxy's 502/503, a timeout, or no socket at
 *  all (0 — a HUD built into the server sees the connection drop, not a gateway error). */
const GATEWAY = new Set([0, 502, 503, 504]);

/**
 * The refusal run after a reply, or null when the server answered.
 *
 * An application error (500, 404, …) means the server is alive and has a bug, so it clears
 * the run: a banner saying the server is not answering would be a lie.
 */
export function afterReply(prev: Refusal | null, status: number): Refusal | null {
  if (status >= 200 && status < 300) return null;
  if (!GATEWAY.has(status)) return null;
  return { count: (prev?.count ?? 0) + 1, status };
}

export const isDown = (r: Refusal | null): boolean => (r?.count ?? 0) >= DEAD_AFTER;

/**
 * Extra wait before the next poll. Nothing until the server is known to be gone: the two
 * refusals it takes to decide cost one ordinary interval each, so a blip is invisible.
 */
export function backoff(r: Refusal | null): number {
  if (!r || r.count < DEAD_AFTER) return 0;
  return STEPS[Math.min(r.count - DEAD_AFTER, STEPS.length - 1)];
}

/** What the banner says. No port number: the built HUD talks to its own origin, so the
 *  only thing we know for certain is which door to knock on next. */
export const BANNER = {
  title: 'Ultron’s server isn’t answering.',
  hint: 'Check the tray icon, or run',
  command: 'ultron doctor',
};
