import { describe, expect, it } from 'vitest';
import { afterReply, backoff, DEAD_AFTER, isDown, MAX_BACKOFF_MS, type Refusal } from './refusal';

describe('the dead-server banner', () => {
  it('counts a run of gateway refusals and forgets it on the first answer', () => {
    let r: Refusal | null = null;
    for (let i = 0; i < 5; i++) r = afterReply(r, 502);
    expect(r?.count).toBe(5);
    expect(afterReply(r, 200)).toBeNull();
  });

  it('does not treat an application error as a dead server', () => {
    // A 500 from a live server is a bug to read in the log, not a banner
    // saying the server vanished.
    const r = afterReply(afterReply(null, 502), 500);
    expect(r).toBeNull();
    expect(isDown(null)).toBe(false);
  });

  it('says nothing for a blip and speaks once the refusal repeats', () => {
    let r: Refusal | null = null;
    for (let i = 1; i < DEAD_AFTER; i++) {
      r = afterReply(r, 0);
      expect(isDown(r)).toBe(false);
    }
    expect(isDown(afterReply(r, 0))).toBe(true);
  });

  it('keeps its normal pace for a blip, then slows down and stops growing', () => {
    // Undecided refusals cost nothing, so a server back within one interval is never seen.
    expect(backoff({ count: 1, status: 502 })).toBe(0);
    expect(backoff({ count: 2, status: 0 })).toBe(0);
    const waits = [3, 4, 5, 6, 10, 40].map((n) => backoff({ count: n, status: 502 }));
    expect(waits).toEqual([...waits].sort((a, b) => a - b));
    expect(waits[0]).toBeLessThan(waits[waits.length - 1]);
    expect(waits[waits.length - 1]).toBe(MAX_BACKOFF_MS);
    expect(backoff(null)).toBe(0);
  });
});
