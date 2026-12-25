// Two rounds that were written by hand, for visitors without an agent. They have the format an agent sends.
import { STILL } from './scene.js';

const PARTS = [
  { id: 'freeze', name: 'Freeze on hit', term: 'hitstop', notice: 'The game holds still for a blink when the spade lands.', dials: ['hitstop_ms'] },
  {
    id: 'camera',
    name: 'Camera kick',
    term: 'screen shake',
    notice: 'The whole view jolts away from the hit.',
    dials: ['kick_px', 'kick_ms', 'punch_zoom'],
  },
  {
    id: 'shove',
    name: 'Where they go',
    term: 'knockback',
    notice: 'How far and how high a turnip travels after the hit.',
    dials: ['knock_px', 'lift_px'],
  },
  {
    id: 'react',
    name: 'How they take it',
    term: 'hit reaction',
    notice: 'The flash, the squash, the dirt, and how long they stay dazed.',
    dials: ['flash_ms', 'squash', 'stun_ms', 'debris'],
  },
  { id: 'sound', name: 'Hit sound', term: 'impact sound', notice: 'The noise the spade makes when it lands.', dials: ['hit_sound', 'hit_gain'] },
  {
    id: 'swing',
    name: 'Swing',
    term: 'wind-up and recovery',
    notice: 'How long the spade takes to come round and back. This one changes how soon you hit.',
    dials: ['windup_ms', 'recover_ms', 'lunge_px'],
  },
];
const ROUND1 = {
  version: 1,
  id: 'r1',
  ask: 'hits feel weak',
  parts: PARTS,
  takes: [
    {
      id: 'heavy',
      name: 'Heavy',
      say: 'You hammer them into the ground. The hit lives in the pause.',
      set: {
        hitstop_ms: 130,
        kick_px: 13,
        kick_ms: 240,
        punch_zoom: 0.02,
        knock_px: 22,
        lift_px: 0,
        flash_ms: 50,
        squash: 0.62,
        stun_ms: 620,
        debris: 14,
        hit_sound: 'thud',
        hit_gain: 1,
        windup_ms: 210,
        recover_ms: 300,
        lunge_px: 12,
      },
    },
    {
      id: 'quick',
      name: 'Quick',
      say: 'The spade is already there. You never wait for it.',
      set: {
        hitstop_ms: 22,
        kick_px: 0,
        kick_ms: 0,
        punch_zoom: 0,
        knock_px: 34,
        lift_px: 0,
        flash_ms: 75,
        squash: 0.2,
        stun_ms: 300,
        debris: 3,
        hit_sound: 'crack',
        hit_gain: 0.8,
        windup_ms: 40,
        recover_ms: 110,
        lunge_px: 52,
      },
    },
    {
      id: 'launch',
      name: 'Launch',
      say: 'One hit clears the row. Watch where they land.',
      set: {
        hitstop_ms: 55,
        kick_px: 3,
        kick_ms: 110,
        punch_zoom: 0.05,
        knock_px: 400,
        lift_px: 170,
        flash_ms: 0,
        squash: 0.36,
        stun_ms: 900,
        debris: 18,
        hit_sound: 'clang',
        hit_gain: 0.85,
        windup_ms: 130,
        recover_ms: 220,
        lunge_px: 20,
      },
    },
  ],
};
const ROUND2 = {
  version: 1,
  id: 'r2',
  from: 'r1',
  ask: 'heavier, less shake',
  parts: PARTS,
  takes: [
    {
      id: 'arm',
      name: 'Slow arm',
      say: 'The weight is in the lift. You feel it coming.',
      set: { windup_ms: 300, recover_ms: 360, lunge_px: 18, kick_px: 0, kick_ms: 0, punch_zoom: 0 },
    },
    {
      id: 'peg',
      name: 'Tent peg',
      say: 'The turnip shows the weight. It goes in deeper every time.',
      set: { squash: 0.8, stun_ms: 800, debris: 28, flash_ms: 0, knock_px: 4, lift_px: 0, kick_px: 2, kick_ms: 90, punch_zoom: 0 },
    },
    {
      id: 'low',
      name: 'Low end',
      say: 'You hear the weight. The view leans in and does not shake.',
      set: { hit_sound: 'boom', hit_gain: 1.15, kick_px: 0, kick_ms: 0, punch_zoom: 0.075 },
    },
  ],
};
if (STILL) PARTS[1].notice = 'Held at zero here, because your system asks for less motion.';

// One reasonable way to use an answer: start from it, and leave kept parts alone unless the note names them.
// This note is known to ask for less shake, so the camera may change. A take that ends up equal to their mix is dropped.
function respect(round, reply) {
  const kept = new Set(reply.kept.filter(id => id !== 'camera').flatMap(id => PARTS.find(p => p.id === id).dials)),
    base = reply.values;
  const takes = round.takes
    .map(t => ({ ...t, set: Object.fromEntries(Object.entries(t.set).filter(([d]) => !kept.has(d))) }))
    .filter(t => Object.entries(t.set).some(([d, v]) => base[d] !== v));
  return { ...round, base, takes: takes.length ? takes : round.takes };
}

// A transport like the relay in takes.js, but it answers by itself and says so. A reload starts the demo over.
export const prepared = (link, landing, turned) => {
  try {
    sessionStorage.removeItem('takes');
  } catch {
    /* no storage, nothing to forget */
  }
  let last = null;
  const land = round => {
    last = round.id;
    landing(round, link.label('next'));
    link.round(round);
  };
  const later = (title, text, ms, round) => {
    link.say(title, text, round ? ms : 7000);
    if (round) setTimeout(() => land(round), ms);
  };
  link.online();
  return {
    start() {
      if (!last) land(ROUND1);
    },
    changed() {
      turned(link.live());
    },
    async send(reply) {
      if (reply.action !== 'more') return null;
      const note = 'Your note stays on this page. Loading versions we made earlier.';
      if (!last) later('No agent here', note, 1800, ROUND1);
      else if (last === 'r1') later('No agent here', note, 2400, respect(ROUND2, reply));
      else
        later(
          'No more versions here',
          'Both rounds on this page were prepared. With your own agent this keeps going. Your note was not sent anywhere.',
        );
      return null;
    },
  };
};
