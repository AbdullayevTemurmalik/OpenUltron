import { beforeEach, expect, it, vi } from 'vitest';

const phone = vi.hoisted(() => ({ ran: [] as { action: string; text?: string }[] }));
vi.mock('@tauri-apps/api/core', () => ({
  invoke: async (_: string, c: { action: string; text?: string }) => {
    phone.ran.push(c);
    return c.text === 'Netflix' ? {} : { said: `${c.action}.` };
  },
}));

import { routineCommand, splitSteps } from './routines';

let kept: Map<string, string>;
beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v) });
  phone.ran = [];
});
const routines = () => JSON.parse(kept.get('ultron.phone.routines') ?? '[]');
const actions = () => phone.ran.map((c) => c.action);

it.each([
  ['volume 40, turn off the flashlight and open Netflix', ['volume 40', 'turn off the flashlight', 'open Netflix']],
  ['open spotify volume 20', ['open spotify', 'volume 20']],
  ['open google maps', ['open google maps']],
  ['remind me in 20 minutes to buy milk and eggs then mute', ['remind me in 20 minutes to buy milk and eggs', 'mute']],
  ['set an alarm for 7 30 am and open the camera app', ['set an alarm for 7 30 am', 'open the camera app']],
  ['turn the volume up pause the music', ['turn the volume up', 'pause the music']],
])('finds the commands in "%s"', (text, steps) => expect(splitSteps(text)).toEqual(steps));

it.each(['', 'make me a coffee', 'volume 40 and make me a coffee', 'and then'])('finds none in "%s"', (text) => expect(splitSteps(text)).toBeNull());

it.each([
  ['When I say movie time, volume 40, turn off the flashlight and open YouTube.', 'movie time', ['volume 40', 'turn off the flashlight', 'open YouTube']],
  ['hey Ultron, when I say movie time volume 40 and open YouTube', 'movie time', ['volume 40', 'open YouTube']], // as speech arrives
  ['whenever I say “gym time”: play music and volume 80', 'gym time', ['play music', 'volume 80']],
  ['mute and set an alarm for 6 am when I say good night', 'good night', ['mute', 'set an alarm for 6 am']],
  ['create a routine called focus mute and set a timer for 25 minutes', 'focus', ['mute', 'set a timer for 25 minutes']],
  ['when I get home, turn on the flashlight and play music', "I'm home", ['turn on the flashlight', 'play music']],
  ['when I go to bed mute and wake me up at 7', 'good night', ['mute', 'wake me up at 7']],
  ['when I’m home, volume 60', "I'm home", ['volume 60']],
])('saves "%s"', async (text, say, steps) => {
  expect(await routineCommand(text)).toMatch(/^Saved\./);
  expect(routines()).toEqual([{ say, steps }]);
  expect(phone.ran).toEqual([]); // saving does nothing yet
});

it('does the steps in order when you say the phrase, however it is written', async () => {
  await routineCommand('when I get home, volume 60, turn on the flashlight and open Maps');
  expect(await routineCommand('Ultron, I am home!')).toBe('volume. torch. open.');
  expect(actions()).toEqual(['volume', 'torch', 'open']);
  expect(await routineCommand('I am home now, what should I cook?')).toBeNull();
});

it('opens the app last, and only one', async () => {
  expect(await routineCommand('when I say drive, open Maps and volume 80')).toContain('volume 80 and open Maps');
  expect(await routineCommand('when I say two, open Maps and open Spotify')).toMatch(/one app/);
  expect(routines()).toHaveLength(1);
});

it('says which step failed and does the others', async () => {
  await routineCommand('when I say movie time, open Netflix and mute');
  expect(await routineCommand('movie time')).toBe('volume. I couldn’t do this: open Netflix.');
});

it('stops when you speak again', async () => {
  await routineCommand('when I say go, mute, pause and turn on the flashlight');
  await routineCommand('go', () => phone.ran.length < 1);
  expect(actions()).toEqual(['volume']);
});

it('lists, explains, changes and deletes them', async () => {
  expect(await routineCommand('what are my routines?')).toMatch(/no routines yet/);
  await routineCommand('when I say movie time, mute');
  expect(await routineCommand('when I say Movie time, volume 30')).toMatch(/^Changed\./);
  await routineCommand('when I say good night, mute');
  expect(await routineCommand('show my routines')).toBe('You have 2 routines: “Movie time”, “good night”.');
  expect(await routineCommand('what does movie time do?')).toBe('“Movie time” does this: volume 30.');
  expect(await routineCommand('delete the party routine')).toMatch(/no routine called “party”/);
  expect(await routineCommand('delete the movie time routine')).toBe('Deleted the routine “Movie time”.');
  expect(await routineCommand('delete all my routines')).toMatch(/gone/);
  expect(routines()).toEqual([]);
});

it('says which part is no instant command', async () => {
  expect(await routineCommand('when I say morning, volume 40 and make coffee')).toContain('“make coffee”');
  expect(await routineCommand('when I say mute, volume 40')).toMatch(/already a command/);
  expect(routines()).toEqual([]);
});

it.each([
  'when I say hello in Spanish, what is it?', 'when I get home I want to cook pasta', 'when I was young, open doors were normal', 'when should I open a savings account',
  'what does photosynthesis do', 'open Maps', 'make a workout routine for my legs', 'forget where I parked', 'good night', '',
])('leaves "%s" alone', async (text) => {
  expect(await routineCommand(text)).toBeNull();
  expect(routines()).toEqual([]);
});

it('starts empty when what was kept is broken', async () => {
  kept.set('ultron.phone.routines', '{oops');
  expect(await routineCommand('my routines')).toMatch(/no routines yet/);
  kept.set('ultron.phone.routines', '[{"say":"x"},5,null]');
  expect(await routineCommand('my routines')).toMatch(/no routines yet/);
});
