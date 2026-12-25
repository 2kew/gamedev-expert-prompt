// Takes for web games. Playable options inside the running game. No dependencies.
//
//   import { takes } from './takes.js';                     // before the rest of the game, or <script type="module">
//   const feel = takes.dials({
//     hitstop_ms: { value: 0, min: 0, max: 250 },           // the value the game has today, and its limits
//     hit_sound: { value: 'tick', choices: ['tick', 'thud'] },
//     trail: false, tint: '#ffcc00',
//   });
//   feel.hitstop_ms                                         // read it where it is used, every time
//   takes.bind('speed', player, 'speed', { min: 0, max: 20 });   // or something that exists, also 'weapon.damage' or a three.js color
//                                                           // call it again wherever the game makes that object anew
//   takes.moment(() => restartTheFight());                  // optional restart point, so each take gets a fair try
//   takes.pause(on => { paused = on; });                    // optional, called while the panel has the keyboard
//   if (takes.busy) return;                                 // before reading a gamepad or other polled input
//   takes.config({ dock: 'bl', keys: { next: 'KeyP' }, relay: 'http://127.0.0.1:5000', enabled: false });
//
// It runs on localhost, 127.0.0.1, [::1] and .localhost names. Anywhere else the game gets its own values back and
// nothing else happens, unless config({ enabled: true }) says so. An app that is packaged to run from localhost
// counts as local, so take Takes out before shipping one. PROTOCOL.md describes how it talks to the agent.

const STEPS = [0.4, 0.7, 1, 1.4, 1.8];
const DEFAULT_RELAY = 'http://127.0.0.1:4747';
const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\]|.+\.localhost)$/i;
const ID = /^[a-z0-9][a-z0-9_-]{0,39}$/,
  DIAL = /^[A-Za-z_][A-Za-z0-9_.]{0,63}$/,
  COLOR = /^#[0-9a-f]{6}$/i;
const MIX = '*'; // their own mix in a blind test. No take can have this id.
// Math.random belongs to the game. One extra call would shift a comparison that seeds it.
const chance = () => (globalThis.crypto ? crypto.getRandomValues(new Uint32Array(1))[0] / 2 ** 32 : (Date.now() % 9973) / 9973);
const has = (o, key) => Object.hasOwn(o, key);
const plain = o => !!o && typeof o === 'object' && !Array.isArray(o);
const show = v => JSON.stringify(v) ?? 'nothing';
const eq = (a, b) =>
  typeof a === 'number' && typeof b === 'number'
    ? Math.abs(a - b) < 1e-6
    : a === b || (COLOR.test(a) && COLOR.test(b) && a.toLowerCase() === b.toLowerCase());

// A fault in here must never reach the game. Each one is reported once.
const told = new Set();
function oops(e) {
  const text = String(e?.stack || e);
  if (!told.has(text)) {
    told.add(text);
    console.error('Takes:', e);
  }
}
const safe = fn =>
  function (...args) {
    try {
      return fn.apply(this, args);
    } catch (e) {
      oops(e);
    }
  };

/* ---------- Logic: rounds, switching, keeping, amounts, blind, answers. No page and no network. ---------- */

export class TakesLogic {
  constructor({ random = chance, now = Date.now } = {}) {
    this.random = random;
    this.now = now;
    this.listeners = [];
    this.session = chance().toString(36).slice(2, 10);
    this.defs = Object.create(null); // dial -> { type, original, min, max, choices }
    this.broken = Object.create(null); // dial -> why it could not be registered
    this.live = {}; // what the game reads. One object for ever, changed in place.
    this.wrote = () => {}; // called with the name of every dial that changed
    this.look = () => {}; // reads the bound properties. Those no take is changing come in through own()
    this.real = () => ({}); // what the game made of a property while a take was on it
    this.frame = () => {};
    this.dialAt = -Infinity;
    this.offline = false;
    this.unsent = []; // answers the relay refused for good: { reply, refused, copied }
    this.clear();
  }
  clear() {
    this.round = this.base = this.error = this.sent = this.last = null;
    this.waiting = null; // a round that needs code this page has not loaded
    this.cur = 'original'; // the slot last switched to
    this.keep = {}; // part -> { from, amount }
    this.fresh = false; // a round has landed and nobody has switched yet
    this.held = null; // exact values from before it landed, when no slot matches them
    this.blind = this.reveal = null;
    this.seconds = {};
    this.apply();
  }
  on(fn) {
    this.listeners.push(fn);
  }
  emit(what, data) {
    for (const fn of this.listeners) safe(fn)(what, data);
  }

  /* dials */
  // Returns why this cannot be a dial, or null. The game gets its own value either way.
  register(name, spec) {
    const why = DIAL.test(name) ? misfit(spec) : 'Its name needs letters, digits, _ and . only, at most 64.';
    if (why) {
      this.broken[name] = why;
      if (!this.defs[name]) this.live[name] = spec.original;
      return why;
    }
    delete this.broken[name];
    if (this.defs[name] && JSON.stringify(this.defs[name]) === JSON.stringify(spec)) return null;
    this.defs[name] = spec;
    this.dialAt = performance.now(); // the latest wins, so an edited original counts after a hot reload
    if (!has(this.live, name)) this.live[name] = spec.original;
    if (this.held && this.problem(name, this.held[name])) delete this.held[name];
    this.apply();
    this.emit('dials');
    return null;
  }
  // The game changed a property itself, so that is its original now, also when it is outside the limits.
  own(name, v) {
    const d = this.defs[name],
      was = d.original;
    if (eq(v, was) || typeof v !== typeof was || (typeof v === 'number' && !Number.isFinite(v))) return;
    this.defs[name] = { ...d, original: v };
    if (this.base && eq(this.base[name], was)) this.base[name] = v; // they had it as it was
    if (!eq(this.live[name], was)) return; // a take is on it
    this.live[name] = v;
    if (this.held && has(this.held, name)) this.held[name] = v;
  }
  // Why a value does not fit a dial, or null. A dial that does not exist yet has no opinion.
  problem(name, v) {
    const d = this.defs[name];
    if (!d) return null;
    if (d.type === 'number') return !Number.isFinite(v) ? 'It needs a number.' : inside(d, v) ? null : `The game allows ${range(d)}.`;
    if (d.type === 'boolean') return typeof v === 'boolean' ? null : 'It needs true or false.';
    if (d.type === 'color') return typeof v === 'string' && COLOR.test(v) ? null : 'It needs a color such as #ffcc00.';
    return d.choices.includes(v) ? null : `The game has ${d.choices.join(', ')}.`;
  }

  /* what is there */
  slots() {
    const s = (this.round?.takes || []).map((t, i) => ({ id: t.id, ch: 'ABCD'[i], name: t.name, say: t.say || '' }));
    s.push({ id: 'original', ch: 'O', name: 'Original', say: 'The game exactly as it was.' });
    if (this.base) s.push({ id: 'yours', ch: 'Y', name: 'Yours', say: 'What you had when you last answered.' });
    return s;
  }
  info(id) {
    return this.slots().find(s => s.id === id);
  }
  here() {
    return this.held ? { id: 'held', ch: '', name: 'As you left it', say: 'What you were playing when these arrived.' } : this.info(this.cur);
  }
  take(id) {
    return this.round?.takes.find(t => t.id === id);
  }
  part(id) {
    return this.round?.parts.find(p => p.id === id);
  }
  touches(take, part) {
    return part.dials.some(d => has(take.set, d));
  }
  settled(part) {
    return !this.round.takes.some(t => this.touches(t, part));
  }
  get kept() {
    return Object.keys(this.keep);
  }
  get untouched() {
    return this.cur === 'original' && !this.held && !this.blind;
  }
  get aside() {
    return this.untouched && this.kept.length > 0;
  } // keeps wait while the original plays
  // Where a part really comes from. A take that leaves a part alone does not own it.
  source(part) {
    let id = this.keep[part.id]?.from ?? this.cur;
    if (this.held && !this.keep[part.id]) {
      const now = this.answerValues();
      id = ['original', 'yours'].find(x => part.dials.every(d => eq(now[d], this.raw(x, d)))) ?? id;
    }
    const t = this.take(id);
    return t && !this.touches(t, part) ? (this.base ? 'yours' : 'original') : id;
  }
  playing(part) {
    return this.untouched ? 'original' : this.source(part);
  }

  /* values */
  originals() {
    return Object.fromEntries(Object.entries(this.defs).map(([name, d]) => [name, d.original]));
  }
  raw(id, name) {
    const { original } = this.defs[name],
      set = this.take(id)?.set;
    if (id === 'original') return original;
    const v = set && has(set, name) ? set[name] : this.base && has(this.base, name) ? this.base[name] : original;
    return eq(v, original) || this.problem(name, v) ? original : v; // the limits may have changed since the round came
  }
  scaled(id, name, amount) {
    const d = this.defs[name],
      v = this.raw(id, name);
    if (d.type !== 'number' || amount === 1) return v;
    const moved = +(d.original + (v - d.original) * amount).toPrecision(12);
    return Math.min(d.max ?? Infinity, Math.max(d.min ?? -Infinity, moved));
  }
  mixed(cur, keep) {
    const out = {};
    for (const name in this.defs) out[name] = this.raw(cur === 'original' ? 'original' : 'yours', name);
    for (const p of this.round?.parts || [])
      for (const name of p.dials) out[name] = this.scaled(keep[p.id]?.from ?? cur, name, keep[p.id]?.amount ?? 1);
    return out;
  }
  // What an answer carries. On the original that is the original plus whatever they kept.
  answerValues() {
    return { ...this.mixed(this.cur, this.keep), ...this.held };
  }
  // What the game plays now. The original is always the untouched game.
  values() {
    if (this.blind) return this.hidden(this.blind.list[this.blind.i].id);
    return this.untouched ? this.originals() : this.answerValues();
  }
  // What one entry of a blind test plays.
  hidden(id) {
    return id === 'original' ? this.originals() : id === MIX ? this.answerValues() : this.mixed(id, {});
  }
  apply() {
    this.look();
    const now = this.values();
    for (const name in this.defs)
      if (this.live[name] !== now[name]) {
        this.live[name] = now[name];
        this.wrote(name);
      }
  }
  same(a, b) {
    return Object.keys(this.defs).every(name => eq(a[name], b[name]));
  }

  /* rounds */
  // Returns why the round cannot be played, or null. Dials nobody registered yet are added to missing.
  check(r, missing = []) {
    if (r?.version !== 1) return 'This game reads version 1 of the round format.';
    if (!ID.test(r.id)) return 'The round has no usable id.';
    const list = (items, most, kind) => {
      if (!Array.isArray(items) || !items.length || items.length > most) return `A round needs 1 to ${most} ${kind}s.`;
      const ids = new Set(['original', 'yours']),
        names = new Set();
      for (const x of items) {
        if (!plain(x) || !ID.test(x.id)) return `A ${kind} has no usable id.`;
        if (ids.has(x.id)) return `A ${kind} cannot be called ${x.id}. That id is taken.`;
        if (typeof x.name !== 'string' || !x.name.trim() || x.name.length > 24) return `The ${kind} ${x.id} needs a name of 1 to 24 characters.`;
        if (names.has(x.name.trim().toLowerCase())) return `Two ${kind}s are called ${x.name}.`;
        ids.add(x.id);
        names.add(x.name.trim().toLowerCase());
      }
    };
    const need = name => {
      if (this.broken[name] && !this.defs[name]) return `The game could not register ${name}. ${this.broken[name]}`;
      if (!this.defs[name] && !missing.includes(name)) missing.push(name);
    };
    let why = list(r.parts, 6, 'part') || list(r.takes, 4, 'take');
    if (why) return why;
    const owner = new Map();
    for (const p of r.parts) {
      if (!Array.isArray(p.dials) || !p.dials.length) return `${p.name} lists no dials.`;
      for (const name of p.dials) {
        if (owner.has(name)) return `${owner.get(name)} and ${p.name} both use ${name}. A dial belongs to one part.`;
        owner.set(name, p.name);
        if ((why = need(name))) return why;
      }
    }
    for (const t of r.takes) {
      if (!plain(t.set) || !Object.keys(t.set).length) return `${t.name} changes nothing.`;
      for (const [name, v] of Object.entries(t.set)) {
        if (!owner.has(name)) return `${t.name} sets ${name}, which is in no part.`;
        if ((why = this.problem(name, v))) return `${t.name} sets ${name} to ${show(v)}. ${why}`;
      }
    }
    if (r.base != null && !plain(r.base)) return 'The base must map dials to values.';
    for (const [name, v] of Object.entries(r.base || {})) {
      if ((why = need(name))) return why;
      if ((why = this.problem(name, v))) return `The base sets ${name} to ${show(v)}. ${why}`;
    }
    if (r.start && !r.takes.some(t => t.id === r.start)) return `The round starts on ${r.start}, which is not in it.`;
    return null;
  }
  // The feel does not change here. It changes on the first switch.
  // place: where they were in this same round before a reload. restarted: the game started with this round waiting.
  push(r, place, restarted) {
    const missing = [],
      why = this.check(r, missing) || (missing.length ? `The game has not registered ${missing.join(', ')}.` : null);
    if (why) {
      this.refuse(r?.id, why);
      return false;
    }
    this.look();
    const before = { ...this.live },
      base = r.base && Object.keys(r.base).length ? { ...r.base } : null;
    Object.assign(this, {
      round: r,
      base,
      cur: base ? 'yours' : 'original',
      keep: {},
      held: null,
      blind: null,
      reveal: null,
      error: null,
      waiting: null,
      sent: null,
      seconds: {},
      fresh: true,
    });
    if (place) this.restore(place);
    else if (!(restarted && base)) {
      const fits = [this.cur, 'original'].find(id => this.same(before, this.mixed(id, {})));
      if (fits) this.cur = fits;
      else {
        // Only what their experiment moved. Every other dial stays the game's.
        const landed = this.mixed(this.cur, {}),
          moved = ([name, v]) => this.defs[name] && !(eq(v, this.defs[name].original) && eq(v, landed[name]));
        this.held = Object.fromEntries(Object.entries(before).filter(moved));
      }
    }
    this.apply();
    this.emit(place ? 'restored' : 'round');
    return true;
  }
  // The round uses dials from new code. The current one goes on until they reload.
  hold(r) {
    if (this.waiting?.id === r.id) return;
    this.waiting = r;
    this.error = null;
    this.emit('waiting');
  }
  // Reloading now would lose a blind test, and without a connection it might not come back.
  get reload() {
    return !!this.waiting && !this.blind && !this.offline;
  }
  refuse(round, reason) {
    this.waiting = null;
    if (this.error?.round === round && this.error.reason === reason) return;
    this.error = { round: round ?? null, reason };
    this.emit('refused');
  }
  restore(p) {
    if (!this.info(p.cur)) return;
    this.cur = p.cur;
    this.fresh = !!p.fresh;
    this.seconds = p.seconds || {};
    this.sent = p.sent || null;
    for (const [id, k] of Object.entries(p.keep || {}))
      if (this.part(id) && this.info(k.from) && STEPS.includes(k.amount)) this.keep[id] = { from: k.from, amount: k.amount };
    // A dial that registers later finds its value here too.
    if (p.held) this.held = Object.fromEntries(Object.entries(p.held).filter(([name, v]) => !this.problem(name, v)));
  }

  /* what the player does */
  step(by) {
    if (this.blind) {
      const n = this.blind.list.length;
      return this.go((this.blind.i + by + n) % n);
    }
    if (!this.round) return this.emit('empty');
    const s = this.slots();
    this.go(this.fresh ? this.round.start || s[0].id : s[(s.findIndex(x => x.id === this.cur) + by + s.length) % s.length].id);
  }
  go(id) {
    if (this.blind) this.blind.i = +id;
    else if (this.info(id)) {
      this.cur = id;
      this.fresh = false;
      this.held = this.reveal = null;
    } else return;
    this.apply();
    this.emit('switch');
  }
  toggleKeep(id) {
    const p = this.part(id),
      was = this.keep[id];
    if (!p || this.blind || this.held || (this.settled(p) && !was)) return;
    const from = was ? was.from : this.source(p);
    if (was) delete this.keep[id];
    else this.keep[id] = { from, amount: 1 };
    this.reveal = null;
    this.apply();
    this.emit('keep', { part: p, kept: !was, from: this.info(from) });
  }
  canScale(p) {
    // there is nothing to feel on the original, so nothing to turn
    if (this.blind || this.held || this.cur === 'original') return false;
    const from = this.source(p);
    return p.dials.some(name => this.defs[name].type === 'number' && this.raw(from, name) !== this.defs[name].original);
  }
  nudge(id, by) {
    const p = this.part(id);
    if (!p || !this.canScale(p)) return;
    const k = this.keep[id] || { from: this.source(p), amount: 1 },
      step = Math.min(4, Math.max(0, STEPS.indexOf(k.amount) + by));
    this.keep[id] = { from: k.from, amount: STEPS[step] };
    this.reveal = null;
    this.apply();
    this.emit('amount', { part: p, step, from: this.info(k.from) });
  }
  time(s) {
    if (!this.round) return;
    const b = this.blind?.list[this.blind.i].id,
      own = !b || b === MIX;
    if (own && this.held) return; // no version of this round
    const id = own ? this.cur : b;
    this.seconds[id] = (this.seconds[id] || 0) + s;
  }

  /* blind */
  // Offered once there is something to compare: two takes played for two seconds each.
  get canBlind() {
    return !!this.round && !this.blind && this.round.takes.filter(t => this.seconds[t.id] >= 2).length >= Math.min(2, this.round.takes.length);
  }
  startBlind() {
    if (!this.round || this.blind) return;
    this.look();
    const out = [],
      list = [{ id: 'original', name: 'Original' }],
      played = id => this.seconds[id] || 0;
    if (this.held || this.cur === 'yours' || (this.cur !== 'original' && this.kept.length))
      list.push({ id: MIX, name: this.kept.length ? 'Your mix' : this.here().name });
    const takes = this.round.takes.map(t => ({ id: t.id, name: t.name }));
    for (const e of takes.sort((a, b) => (b.id === this.cur) - (a.id === this.cur) || played(b.id) - played(a.id))) {
      const twin = list.find(x => this.same(this.hidden(x.id), this.hidden(e.id)));
      if (!twin && list.length < 4) list.push(e);
      else out.push({ name: e.name, twin: twin?.name });
    }
    for (let i = list.length - 1; i > 0; i--) {
      const j = Math.floor(this.random() * (i + 1));
      [list[i], list[j]] = [list[j], list[i]];
    }
    this.blind = { list, i: 0, out, before: { ...this.seconds } };
    this.reveal = null;
    this.fresh = false;
    this.apply();
    this.emit('blind');
  }
  stopBlind() {
    this.blind = null;
    this.apply();
    this.emit('unblind');
  }
  pick() {
    const b = this.blind;
    if (!b) return;
    const picked = b.list[b.i],
      [top, played] = Object.entries(b.before).sort((x, y) => y[1] - x[1])[0] || [];
    let freed = 0;
    this.blind = null;
    if (picked.id !== MIX) {
      freed = this.kept.length;
      this.cur = picked.id;
      this.keep = {};
      this.held = null;
    }
    this.reveal = { picked, i: b.i, list: b.list, freed, top: played > 5 && top !== picked.id ? this.info(top) : null };
    this.apply();
    this.emit('pick');
  }

  /* answers */
  state() {
    const mix = {},
      amount = {};
    for (const p of this.round?.parts || []) {
      mix[p.id] = this.source(p);
      const a = this.keep[p.id]?.amount ?? 1;
      if (a !== 1) amount[p.id] = a;
    }
    return { mix, kept: this.kept, amount };
  }
  answer(action, note = '') {
    note = note.trim().slice(0, 500);
    if (this.blind || (!this.round && (action !== 'more' || !note))) return null;
    if (action === 'use' && this.untouched) action = 'none';
    this.look();
    const none = action === 'none',
      values = {},
      originals = {},
      state = this.state();
    // The kept parts are remembered here, so a change of mind costs nothing. The answer says original throughout.
    if (none) {
      this.cur = 'original';
      this.held = null;
      this.fresh = false;
      this.apply();
      for (const id in state.mix) state.mix[id] = 'original';
    }
    const now = none ? this.originals() : this.untouched ? this.answerValues() : { ...this.live, ...this.real() };
    for (const name of [...(this.round?.parts || []).flatMap(p => p.dials), ...Object.keys(this.base || {})]) {
      values[name] = now[name];
      originals[name] = this.defs[name].original;
    }
    const at = this.now(),
      seconds = Object.fromEntries(Object.entries(this.seconds).map(([id, s]) => [id, Math.round(s)]));
    this.last = {
      version: 1,
      session: this.session,
      at,
      round: this.round?.id ?? null,
      action,
      mix: state.mix,
      kept: none ? [] : state.kept,
      amount: none ? {} : state.amount,
      values,
      originals,
      note,
      seconds,
      blind: !!this.reveal,
    };
    this.sent = { action, at, seq: 0, read: false }; // seq is 0 until the relay has it
    this.emit('reply', this.last);
    return this.last;
  }
}

const inside = (d, v) => v >= (d.min ?? -Infinity) && v <= (d.max ?? Infinity);
const range = d => (d.max === undefined ? `${d.min} or more` : d.min === undefined ? `${d.max} or less` : `${d.min} to ${d.max}`);
// What the game wrote, { value, min, max, choices } or a bare value, in the words of the protocol.
function toSpec(given) {
  const { value, min, max, choices } = plain(given) ? given : { value: given };
  const spec = { type: choices ? 'choice' : typeof value === 'string' ? (COLOR.test(value) ? 'color' : 'choice') : typeof value, original: value };
  if (choices) spec.choices = Array.isArray(choices) ? [...choices] : [];
  if (min !== undefined) spec.min = min;
  if (max !== undefined) spec.max = max;
  return spec;
}
function misfit(d) {
  if (d.type === 'number') {
    if (![d.original, d.min ?? 0, d.max ?? 0].every(Number.isFinite)) return 'Its value, min and max must be numbers.';
    return inside(d, d.original) ? null : `Its value ${d.original} is not ${range(d)}.`;
  }
  if (d.type === 'boolean' || d.type === 'color') return null;
  if (d.type !== 'choice')
    return 'It needs { value: ... } with a number, true or false, a color such as #ffcc00, or text with choices. For a vector, bind one axis such as position.x.';
  if (!d.choices?.every(c => typeof c === 'string')) return 'Text needs a list of choices, or a color such as #ffcc00.';
  return d.choices.includes(d.original) ? null : `Its value ${show(d.original)} is not one of its choices.`;
}

/* ---------- Overlay: draws the pill and the panel, owns the keys. Only solid rectangles and text. ---------- */

const CSS = `
/* Important rules in here win over important rules on the page. */
:host{all:initial!important;direction:ltr!important;display:block!important;position:fixed!important;top:0!important;left:0!important;width:0!important;height:0!important;overflow:visible!important;z-index:2147483647!important}
*{box-sizing:border-box;margin:0}
.root{position:fixed;font:400 13px/1.35 system-ui,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;color:#fff;width:0;height:0}
button,input{font:inherit;color:inherit;border-radius:0}
button{cursor:pointer;background:none;border:0;padding:0;text-align:left;touch-action:manipulation}
.box{position:fixed;background:#14181A;border:1px solid #6B7679;outline:1px solid #000}
.tr{top:16px;right:16px}.tl{top:16px;left:16px}.br{bottom:16px;right:16px}.bl{bottom:16px;left:16px}
kbd{font:600 11px/16px system-ui,"Segoe UI",sans-serif;display:inline-block;min-width:18px;text-align:center;border:1px solid #98A3A6;padding:0 4px;color:#fff;background:#14181A}
.chip{display:inline-flex;align-items:center;justify-content:center;flex:none;font-weight:800;color:#14181A;background:var(--takes,#fff);min-width:22px;height:22px;font-size:13px;padding:0 3px;line-height:1}
.A{--takes:#FFC53D}.B{--takes:#5CC8FF}.C{--takes:#FF8F7A}.D{--takes:#8EE07A}.Y{--takes:#fff}
.chip.O{background:#14181A;color:#fff;box-shadow:inset 0 0 0 2px #BCC4C6}

/* pill */
.pill{max-width:320px}
.row1{display:flex}
.bar{display:flex;align-items:center;height:32px;padding:0 8px;gap:8px;flex:1;min-width:0}
.nm{font-weight:600;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stat{font-size:12px;font-weight:600;white-space:nowrap;padding-left:8px;border-left:1px solid #6B7679;margin-left:auto;font-variant-numeric:tabular-nums}
.step{display:flex;width:28px;height:32px;align-items:center;justify-content:center;font-size:16px;font-weight:700;flex:none;border:solid #3A4346;border-width:0 1px 0 0}
.step:last-child{border-width:0 0 0 1px}
.step:hover,.bar:hover{background:#2B3437}
.step.hot{background:#fff;color:#14181A}
.big{width:320px}
.big .bar,.big .step{height:44px}
.big .step{width:36px}
.big .chip.main{min-width:30px;height:30px;font-size:18px}
.big .nm{font-size:16px;font-weight:700}
.more{padding:9px 12px 10px;border-top:1px solid #3A4346}
.more p{overflow:hidden;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3}
.more p+p{color:#BCC4C6;margin-top:2px}
.hints{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:8px;font-size:13px}
.touch .step,.touch .big .step{width:44px;height:44px}.touch .bar{height:44px}.touch .hints{display:none}

/* panel */
.panel{width:360px;max-height:calc(100vh - 32px);display:flex;flex-direction:column;padding:12px 0}
.fix{margin:0 12px;flex:none}
.mid{flex:0 1 auto;min-height:44px;overflow:auto;padding:0 12px 2px;scrollbar-width:thin;scrollbar-color:#6B7679 #14181A;border-top:1px solid #3A4346}
.head{display:flex;gap:8px;align-items:flex-start;font-size:12px;color:#BCC4C6;min-height:20px}
.head .ask{flex:1;overflow-wrap:anywhere}
.head button{white-space:nowrap;color:#fff}
.tabs{display:flex;gap:4px;margin-top:8px}
.tab{flex:1;height:36px;display:flex;align-items:center;justify-content:center;border:1px solid #6B7679;border-bottom:4px solid var(--takes,#6B7679);font-weight:800;font-size:16px}
.tab.on{color:#14181A;background:var(--takes);border-color:transparent}
.tab.on.O{background:#fff;box-shadow:inset 0 0 0 3px #14181A;border:1px solid #fff;border-bottom-width:4px}
.now{margin-top:10px}
.now b{font-size:18px;line-height:1.25;display:block}
.now p{color:#BCC4C6}
.help{min-height:36px;margin:8px 0;line-height:18px}
.part{display:flex;align-items:center;height:42px;border-bottom:1px solid #3A4346;gap:8px;position:relative}
.part .num{width:12px;color:#BCC4C6;font-size:12px;text-align:right;flex:none}
.part .txt{flex:1;min-width:0;line-height:17px}
.txt b,.txt span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}
.txt b{font-weight:600;font-size:14px}
.txt span{color:#BCC4C6}
.nudge{display:flex;align-items:center;flex:none}
.nudge button{width:26px;height:36px;text-align:center;font-weight:700;font-size:18px;visibility:hidden}
.src{position:relative}
.src .chip{min-width:32px}
.ticks{position:absolute;left:0;top:25px;display:flex;gap:3px;visibility:hidden}
.ticks i{width:4px;height:4px;background:#566164}
.ticks i.at{background:#fff}
.part.can:is(.kept,:focus,:focus-within,:hover) :is(.nudge button,.ticks){visibility:visible}
.keep{flex:none;width:50px;height:28px;text-align:center;border:1px solid #98A3A6;font-weight:600;font-size:13px;line-height:26px}
.kept .keep{background:#fff;color:#14181A;border-color:#fff}
.kept::before{content:"";position:absolute;left:-10px;top:0;bottom:0;width:4px;background:#fff}
.wait .keep{background:none;color:#BCC4C6;border-color:#6B7679}
.wait::before{background:#6B7679}
.keep.set{border-color:transparent;color:#BCC4C6}
.tools,.ans{display:flex;gap:6px;margin-top:8px}
.btn{flex:1;min-height:34px;border:1px solid #98A3A6;text-align:center;font-weight:600;padding:4px 6px;white-space:nowrap}
.btn kbd{margin-left:4px}
.btn.go{background:#fff;color:#14181A;border-color:#fff}
.say{position:relative;margin-top:10px}
.say kbd{position:absolute;right:9px;top:9px;background:#fff;color:#14181A}
.say:focus-within kbd{display:none}
.note{width:100%;height:36px;background:#fff;color:#14181A;border:0;padding:0 10px;font-size:14px;display:block}
.note::placeholder{color:#596467;opacity:1}
.foot{margin-top:8px;font-size:12px;color:#BCC4C6}
.foot b{color:#fff}
[data-f]:focus{outline:2px solid #fff;outline-offset:1px}
.part:focus{outline:1px solid #98A3A6;outline-offset:-1px;background:#2B3437}
.btn.go:focus,.note:focus{outline-offset:2px}
.idle [data-f]:focus{outline:none}
.list{margin-top:8px;border-top:1px solid #3A4346}
.list div{display:flex;gap:8px;align-items:center;min-height:30px;border-bottom:1px solid #3A4346;padding:3px 0}
.word{font-weight:600}
.list .r{margin-left:auto;text-align:right;color:#BCC4C6;font-size:12px}
.list .r.yes{color:#fff;font-weight:700}
.warn .btn{display:block;margin-top:6px;min-width:88px}
.warn{border-left:4px solid #fff;padding-left:8px;margin-top:8px}
.touch .part{height:48px;padding-left:8px}.touch .keep{height:42px;width:54px;line-height:40px}.touch .nudge button{width:34px;height:44px}.touch .btn{min-height:44px}.touch .tab{height:44px}.touch .note{height:44px;font-size:16px}
.touch .head button{min-height:44px;margin:-12px -12px -8px 0;padding:0 12px}
.touch .part .num,.touch .btn kbd,.touch .head kbd,.touch .say kbd{display:none}
.live{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
@media (max-width:520px){
  .panel{left:0!important;right:0!important;top:auto!important;bottom:0!important;width:auto;max-height:64vh;border-width:1px 0 0}
  .pill.tr,.pill.tl{top:10px}.pill.tr{right:10px}.pill.tl{left:10px}
  .pill{max-width:calc(100vw - 20px)}
  .pill:not(.big) .nm{max-width:92px}
  .panel .foot{display:none}
}
@media (max-width:520px) and (max-height:620px){.panel{max-height:84vh}.now p{display:none}}
@media (max-height:480px) and (min-width:521px){.panel{max-height:calc(100vh - 8px);top:4px!important;bottom:auto;padding:8px 0}.now p,.panel .foot{display:none}.now{margin-top:6px}.help{margin:2px 0 6px}.part{height:36px}.part .txt{line-height:16px}.touch .part{height:46px}}
@media (max-height:320px){.panel{display:block;overflow:auto}.mid{overflow:visible}}
@media (max-width:360px){.say kbd{display:none}}
`;

const NAMES = { BracketRight: ']', BracketLeft: '[', Backslash: '\\', Backspace: 'Bksp' };
const PRINTED = { ']': 'BracketRight', '[': 'BracketLeft', '\\': 'Backslash' };
// None of this is the game's business when it happens on the overlay. Moves and releases pass, so nothing sticks.
const PRIVATE = [
  'keypress',
  'beforeinput',
  'input',
  'change',
  'textInput',
  'compositionstart',
  'compositionupdate',
  'compositionend',
  'copy',
  'cut',
  'paste',
  'pointerdown',
  'mousedown',
  'touchstart',
  'click',
  'auxclick',
  'dblclick',
  'contextmenu',
  'wheel',
];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
// Pages that require Trusted Types take markup only through a policy. Everything in it is escaped above or written here.
let policy;
const html = s => (globalThis.trustedTypes ? (policy ||= trustedTypes.createPolicy('takes', { createHTML: x => x })).createHTML(s) : s);

class Overlay {
  constructor(logic, options) {
    this.logic = logic;
    this.o = options;
    this.open = this.captured = this.padHeld = this.lesson = this.composing = false;
    this.view = 'mix';
    this.at = this.back = this.flash = this.msg = null;
    this.did = { switch: 0, panel: 0, replay: 0, keep: 0, mix: 0 }; // a hint goes away once its key has been used
    this.eaten = new Set(); // keys, and below gamepad buttons, pressed for the panel. They stay its own until released.
    this.padEaten = new Set();
    this.axes = [];
    this.active = performance.now(); // the last sign of somebody playing
    this.pads = {};
    this.map = new Map();

    this.host = document.createElement('div');
    this.host.id = 'takes-overlay';
    this.host.setAttribute('popover', 'manual');
    this.shadow = this.host.attachShadow({ mode: 'open' });
    this.shadow.innerHTML = html(`<div class="root idle"><div class="live" aria-live="polite"></div><div id="p"></div></div>`);
    this.dress();
    this.root = this.shadow.querySelector('.root');
    this.slot = this.shadow.querySelector('#p');
    this.voice = this.shadow.querySelector('.live');
    this.root.classList.toggle('touch', matchMedia('(pointer:coarse)').matches);
    this.note = document.createElement('input');
    Object.assign(this.note, { className: 'note', type: 'text', maxLength: 500, autocomplete: 'off', spellcheck: false });
    this.note.setAttribute('aria-label', 'What should change?');
    this.note.dataset.f = 'note';

    this.off = new AbortController();
    const on = (type, fn, at = window) =>
      at.addEventListener(type, safe(fn), { capture: true, passive: type === 'wheel' || type === 'touchstart', signal: this.off.signal });
    for (const type of ['keydown', 'pointerdown', 'pointermove', 'wheel']) on(type, () => (this.active = performance.now()));
    on('keydown', e => this.keydown(e));
    on('keyup', e => {
      if (this.eaten.delete(e.code)) e.stopImmediatePropagation();
    });
    on('blur', e => {
      if (e.target === window) this.eaten.clear();
    });
    for (const type of PRIVATE) on(type, e => this.pointer(e));
    on(
      'fullscreenchange',
      () => {
        this.attach();
        if (this.captured) this.focus(this.at);
      },
      document,
    );
    on(
      'focusin',
      e => {
        const f = e.target.dataset?.f;
        if (f && this.open) {
          if (f !== this.at) this.lesson = false;
          this.at = f;
          this.capture(true);
          this.help();
        }
      },
      this.slot,
    );
    navigator.keyboard
      ?.getLayoutMap?.()
      .then(m => {
        this.map = m;
        this.render();
      })
      .catch(() => {});

    logic.on((what, data) => {
      if (!this.off.signal.aborted) this.heard(what, data);
    });
    let last = performance.now();
    const beat = safe(now => {
      if (this.off.signal.aborted) return;
      requestAnimationFrame(beat);
      this.beat(Math.min(100, now - last) / 1000);
      last = now;
    });
    requestAnimationFrame(beat);
    this.attach();
    this.render();
  }
  // A Content-Security-Policy that stops <style> lets a constructed sheet through. Older browsers cannot make one.
  dress() {
    try {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(CSS);
      this.shadow.adoptedStyleSheets = [sheet];
    } catch {
      this.shadow.prepend(Object.assign(document.createElement('style'), { textContent: CSS }));
    }
  }
  // On <html>, so it works before there is a body and survives a game that empties it. Browsers switch off everything
  // outside a fullscreen element, so it moves inside when the element can show it. A canvas cannot.
  attach() {
    const full = document.fullscreenElement,
      home = full && !full.matches('canvas,video,img,iframe') ? full : document.documentElement;
    if (this.host.parentNode !== home) home.append(this.host);
    // The top layer sits above a fullscreen canvas and outside any transform on the page. Older browsers go without.
    try {
      if (this.host.matches(':popover-open')) this.host.hidePopover();
      this.host.showPopover();
    } catch {
      /* z-index has to do */
    }
  }
  destroy() {
    if (this.open) this.close();
    this.capture(false);
    this.off.abort();
    this.host.remove();
  }
  get touch() {
    return this.root.classList.contains('touch');
  }
  label(action) {
    const code = this.o.keys[action],
      printed = this.map.get(code);
    // A bracket or backslash from another key would mislead, because the printed character counts first.
    return printed && !(NAMES[code] && PRINTED[printed])
      ? /^[a-z]$/.test(printed)
        ? printed.toUpperCase()
        : printed
      : NAMES[code] || code.replace(/^(Key|Digit|Arrow)/, '');
  }

  /* what the logic says, in words */
  heard(what, d) {
    const L = this.logic,
      now = performance.now();
    if (what === 'round') {
      const n = L.round.takes.length,
        title = n === 1 ? '1 version to try' : `${n} versions to try`;
      this.view = 'mix';
      this.at = null;
      this.flash = { title, text: this.why(), sub: 'Your game is the same until you switch.', until: now + 9000 };
      this.voice.textContent = `${title}. ${this.why()}. Press ${this.label('next')} to try the first.`;
    }
    if (what === 'waiting') this.say('New versions are ready', this.whyReload(), 9000);
    if (what === 'refused') this.say('Those did not fit', `${this.still()} Your agent has been told why.`, 7000);
    if (what === 'empty')
      this.say('Nothing to switch yet', `${this.touch ? 'Tap here' : `Press ${this.label('panel')}`} and say what feels wrong.`, 3500);
    if (what === 'switch') {
      this.did.switch++;
      if (L.kept.length && L.cur !== 'original') this.did.mix++;
      this.view = 'mix';
      this.msg = null;
      this.lesson = !this.did.keep;
      if (L.blind) {
        this.flash = { until: now + 1800 };
        this.voice.textContent = `Mystery ${L.blind.i + 1}`;
      } else {
        const s = L.here(),
          k = L.kept.length;
        const text = L.aside
          ? `The game exactly as it was. Your kept ${k === 1 ? 'part comes' : 'parts come'} back when you switch.`
          : k === L.round.parts.length
            ? 'Every part is kept, so nothing changes. Release one first.'
            : s.say;
        this.flash = { text, until: now + (this.did.panel ? 1800 : 3600) };
        this.voice.textContent = s.name;
      }
    }
    if (what === 'keep') {
      this.did.keep++;
      this.lesson = false;
      const word = d.part.term ? ` The word for this is ${d.part.term}.` : '';
      const next =
        this.did.mix || L.cur === 'original'
          ? ''
          : this.touch
            ? ' Now pick another letter to change the rest.'
            : ` Now press ${this.label('next')} to change the rest.`;
      this.tell(d.part.id, d.kept ? `Kept from ${d.from.name}.${word}${next}` : `Released. ${d.part.name} changes with the version again.`);
    }
    if (what === 'amount') {
      this.did.keep++;
      this.lesson = false;
      const how = this.touch ? (this.o.moment ? 'Tap Replay' : 'Close this') : `Press ${this.label(this.o.moment ? 'replay' : 'panel')}`;
      this.tell(
        d.part.id,
        `${['Much less', 'A bit less', 'Back to how it came', 'A bit more', 'Much more'][d.step]}, kept from ${d.from.name}. ${how} to feel it.`,
      );
    }
    if (what === 'blind') {
      this.flash = { text: 'The names are hidden. One of these is the original.', sub: this.leftOut(), until: now + 7000 };
      this.voice.textContent = `Mystery 1 of ${L.blind.list.length}`;
      this.at = null;
      return this.close();
    }
    if (what === 'pick') {
      this.view = 'reveal';
      this.voice.textContent = `You picked ${L.reveal.picked.name}`;
      this.render();
      return this.focus('first');
    }
    if (what === 'unsent')
      this.say('Not sent', `${this.touch ? 'Tap here' : `Press ${this.label('panel')}`} and copy your answer for your agent.`, 9000);
    if (what === 'reply') {
      this.flash = null;
      this.note.value = '';
      this.voice.textContent = 'Sent';
      if (d.action === 'more') {
        this.view = 'mix';
        return this.close();
      }
      this.view = 'receipt';
      this.render();
      return this.focus('first');
    }
    this.render();
  }
  still() {
    return this.logic.round ? 'You are still on what you had.' : 'The game is as it was.';
  }
  whyReload() {
    return `They need a reload.${this.logic.waiting.base ? ' You come back to your own mix.' : ''}`;
  }
  why() {
    const r = this.logic.round,
      w = this.o.words.round;
    return `${w ? `${w}. ` : ''}${r.ask ? `For: ${r.ask}` : ''}`;
  }
  leftOut() {
    const out = this.logic.blind.out,
      full = out.filter(x => !x.twin).map(x => x.name),
      twins = out.filter(x => x.twin).map(x => `${x.name}, the same as ${x.twin === 'Your mix' ? 'your mix' : x.twin}`);
    return [full.length && `Left out: ${full.join(' and ')}. Four is the most.`, twins.length && `Left out: ${twins.join('. ')}.`]
      .filter(Boolean)
      .join(' ');
  }
  tell(id, text) {
    this.at = `part:${id}`;
    this.msg = { f: this.at, text };
    this.voice.textContent = text;
  }
  say(title, text, ms) {
    this.flash = { title, text, until: performance.now() + ms };
    this.voice.textContent = `${title}. ${text}`;
    this.render();
  }

  /* actions */
  act(name, arg) {
    const L = this.logic,
      send = action => () => {
        if (!L.answer(action, this.note.value)) this.focus('note');
      };
    ({
      next: () => (L.reload ? location.reload() : L.step(1)),
      reload: () => location.reload(),
      prev: () => L.step(-1),
      go: () => L.go(arg),
      panel: () => (this.open ? this.close() : this.show()),
      close: () => this.close(),
      keep: () => L.toggleKeep(arg),
      less: () => L.nudge(arg, -1),
      more: () => L.nudge(arg, 1),
      replay: () => {
        if (!this.o.moment) return;
        this.did.replay++;
        safe(this.o.moment)();
        this.close();
      },
      blind: () => L.startBlind(),
      pick: () => L.pick(),
      stopblind: () => {
        L.stopBlind();
        this.focus();
      },
      write: () => {
        this.view = 'mix';
        this.render();
        this.focus('note');
      },
      send: send('more'),
      use: send('use'),
      none: send('none'),
      play: () => {
        this.view = 'mix';
        this.close();
      },
      copy: () =>
        this.copy(
          'copy',
          L.unsent.filter(x => x.reply.at === L.last.at),
          L.last,
        ),
      unsent: () => this.copy('unsent', L.unsent, L.unsent.length > 1 ? L.unsent.map(x => x.reply) : L.unsent[0].reply),
    })[name]?.();
  }
  copy(f, items, what) {
    const done = text => {
      this.msg = { f, text };
      this.render();
    };
    Promise.resolve()
      .then(() => navigator.clipboard.writeText(JSON.stringify(what, null, 2)))
      .then(
        () => {
          for (const x of items) x.copied = true;
          done('Copied. Paste it to your agent.');
        },
        () => done('The browser did not allow copying.'),
      );
  }
  show() {
    if (document.activeElement !== this.host) this.back = document.activeElement;
    this.did.panel++;
    this.open = true;
    this.msg = this.flash = null;
    this.lesson = !this.did.keep;
    if (this.view === 'receipt') this.view = 'mix';
    this.render();
    this.capture(true);
    this.focus(this.at);
  }
  close() {
    this.open = this.composing = false;
    this.capture(false);
    this.render();
    if (this.back?.isConnected) this.back.focus({ preventScroll: true });
    this.back = null;
  }
  capture(on) {
    if (this.captured === on) return;
    // The note cannot be typed in while a canvas is fullscreen.
    if (on && document.fullscreenElement?.contains(this.host) === false) document.exitFullscreen().catch(() => {});
    this.captured = on;
    this.root.classList.toggle('idle', !on);
    if (!on) this.shadow.activeElement?.blur();
    if (this.o.pause) safe(this.o.pause)(on);
  }
  items() {
    return [...this.slot.querySelectorAll('[data-f]')];
  }
  focus(key) {
    const all = this.items(),
      el = all.find(x => x.dataset.f === key) || all.find(x => !x.closest('.warn'));
    if (el) {
      this.at = el.dataset.f;
      el.focus();
    }
  }
  move(by) {
    const all = this.items(),
      from = this.shadow.activeElement?.dataset.f ?? this.at; // leaving fullscreen drops the focus for a moment
    all[(all.findIndex(x => x.dataset.f === from) + by + all.length) % all.length]?.focus();
  }

  /* keys and pointer. The printed character counts first, then the place on the keyboard. */
  action(e) {
    const of = code => Object.keys(this.o.keys).find(a => this.o.keys[a] === code),
      code = PRINTED[e.key];
    const bare = !e.ctrlKey && !e.metaKey && !e.altKey,
      altgr = !e.metaKey && (e.getModifierState('AltGraph') || (e.altKey && (e.ctrlKey || e.code !== code)));
    return (code && (bare || altgr) && of(code)) || (bare ? of(e.code) : undefined);
  }
  keydown(e) {
    const path = e.composedPath(),
      t = path[0],
      L = this.logic,
      k = e.code,
      enter = k === 'Enter' || k === 'NumpadEnter',
      fkey = /^F\d+$/.test(k); // F5 and F12 belong to the browser
    if (!e.repeat) this.eaten.delete(k);
    if (!path.includes(this.host) && t instanceof Element && (t.isContentEditable || t.matches('input,textarea,select'))) return;
    // The game does not see the release of a key either, unless it saw the press.
    const eat = (stop = true) => {
      if (!e.repeat) this.eaten.add(k);
      e.stopImmediatePropagation();
      if (stop) e.preventDefault();
    };
    if (e.repeat && !this.captured && this.eaten.has(k)) return eat(); // still held from when the panel closed
    if (t === this.note && !fkey) {
      // in the note every character is text
      if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return eat(false);
      if (enter) {
        eat();
        if (!e.repeat && (this.note.value.trim() || L.round)) this.act('send');
        return;
      }
      if (k === 'Escape') {
        eat();
        return this.close();
      }
      if (k === 'ArrowUp' || (k === 'Tab' && e.shiftKey)) {
        eat();
        return this.move(-1);
      }
      if (k === 'ArrowDown' || k === 'Tab') {
        eat();
        return this.move(1);
      }
      return eat(false);
    }
    const a = this.action(e);
    if (!this.captured) {
      if (!a || (a === 'replay' && !this.o.moment)) return;
      eat();
      if (e.repeat) return;
      if (a === 'panel' && this.open) {
        this.capture(true);
        return this.focus(this.at);
      }
      return this.act(a);
    }
    if (!a && (fkey || e.ctrlKey || e.metaKey || e.altKey)) return eat(false);
    eat(); // the panel owns the keyboard while it is open
    if (a === 'panel' || k === 'Escape') {
      if (!e.repeat) this.close();
      return;
    }
    if (a) {
      if (!e.repeat) this.act(a);
      return;
    }
    const el = this.shadow.activeElement,
      part = this.partOf(el);
    const letter = /^[a-z]$/i.test(e.key) ? e.key.toUpperCase() : /^Key([A-Z])$/.exec(k)?.[1],
      tab = !L.blind && letter && L.slots().find(s => s.ch === letter);
    if (tab) return L.go(tab.id);
    const n = /^(?:Digit|Numpad)([1-6])$/.exec(k)?.[1] - 1;
    if (n >= 0) {
      const id = L.round?.parts[n]?.id;
      if (L.blind) {
        if (L.blind.list[n]) L.go(n);
      } else if (this.view === 'mix' && id) {
        L.toggleKeep(id);
        this.focus(`part:${id}`);
      }
      return;
    }
    if (k === 'ArrowDown' || (k === 'Tab' && !e.shiftKey)) return this.move(1);
    if (k === 'ArrowUp' || k === 'Tab') return this.move(-1);
    if (k === 'ArrowLeft') return part ? L.nudge(part, -1) : this.move(-1);
    if (k === 'ArrowRight') return part ? L.nudge(part, 1) : this.move(1);
    if (e.repeat) return;
    if (k === 'Space' && part) return L.toggleKeep(part);
    if (enter && part) return this.focus('note');
    if ((enter || k === 'Space') && el?.dataset.act) this.act(el.dataset.act, el.dataset.arg);
  }
  partOf(el) {
    const f = el?.dataset.f || '';
    return f.startsWith('part:') ? f.slice(5) : null;
  }
  pointer(e) {
    const path = e.composedPath();
    if (e.type === 'pointerdown' && e.pointerType === 'touch' && !this.touch) {
      this.root.classList.add('touch');
      this.render();
    }
    if (!path.includes(this.host)) {
      // the game takes the keyboard back
      if (e.type === 'pointerdown' && this.open) {
        if (innerWidth <= 520) this.close();
        else this.capture(false);
      }
      return;
    }
    e.stopImmediatePropagation();
    if (e.type === 'mousedown' && !this.open) e.preventDefault(); // the pill never takes focus from the game
    if (e.type === 'input') this.markGo();
    if (e.type === 'compositionstart') this.composing = true;
    if (e.type === 'compositionend') {
      this.composing = false;
      if (this.stale) setTimeout(safe(() => this.render()));
    }
    const button = e.type === 'click' && path[0].closest?.('[data-act]');
    if (button) this.act(button.dataset.act, button.dataset.arg);
  }
  // Hold View, then the d-pad. In the panel the d-pad works alone.
  pad() {
    const g = [...(navigator.getGamepads?.() || [])].find(Boolean);
    if (!g) {
      this.padHeld = false;
      this.padEaten.clear();
      return;
    }
    const down = i => !!g.buttons[i]?.pressed,
      hit = i => down(i) && !this.pads[i],
      L = this.logic;
    const view = down(this.o.pad);
    for (let i = 0; i < g.buttons.length; i++) {
      if (down(i)) this.active = performance.now();
      if (!down(i)) this.padEaten.delete(i);
      else if (this.captured || (view && i > 11 && i < 16)) this.padEaten.add(i);
    }
    if (g.axes.some((v, i) => Math.abs(v - (this.axes[i] ?? 0)) > 0.1)) {
      this.axes = [...g.axes];
      this.active = performance.now();
    }
    this.padHeld = view || this.padEaten.size > 0;
    if (view) {
      if (hit(15)) this.act('next');
      if (hit(14)) this.act('prev');
      if (hit(13)) this.act('panel');
      if (hit(12)) this.act('replay');
    } else if (this.captured) {
      const el = this.shadow.activeElement,
        part = this.partOf(el),
        turn = by => (part ? L.nudge(part, by) : this.move(by));
      if (hit(13)) this.move(1);
      if (hit(12)) this.move(-1);
      if (hit(14)) turn(-1);
      if (hit(15)) turn(1);
      if (hit(0)) {
        if (part) L.toggleKeep(part);
        else if (el?.dataset.act) this.act(el.dataset.act, el.dataset.arg);
      }
      if (hit(1)) this.close();
    }
    for (let i = 0; i < 16; i++) this.pads[i] = down(i);
  }
  beat(s) {
    this.logic.frame();
    if (!this.host.isConnected) this.attach();
    // A game over screen or an empty chair says nothing about a take.
    if (!this.captured && !document.hidden && performance.now() - this.active < 20000) this.logic.time(s);
    const late = this.late;
    if (this.flash && performance.now() > this.flash.until) {
      this.flash = null;
      this.render();
    } else if (late !== this.wasLate) this.render();
    this.wasLate = late;
    if (this.logic.sent) {
      const c = this.clock();
      for (const n of this.shadow.querySelectorAll('.t')) if (n.textContent !== c) n.textContent = c;
    }
    this.pad();
  }
  clock() {
    const s = Math.max(0, Math.floor((this.logic.now() - this.logic.sent.at) / 1000));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }
  // The relay has it, but nobody has asked for it.
  get late() {
    const { sent, offline, now } = this.logic;
    return !!sent && sent.action === 'more' && !sent.read && !sent.refused && !offline && now() - sent.at > 20000;
  }
  get saved() {
    const { sent, offline } = this.logic;
    return offline && !!sent && !sent.seq && !sent.refused;
  }

  /* drawing */
  chip(s, cls = '') {
    return s.ch ? `<span class="chip ${cls} ${s.ch}">${s.ch}</span>` : '';
  }
  key(action) {
    return `<kbd>${esc(this.label(action))}</kbd>`;
  }
  hints() {
    const h = [],
      L = this.logic;
    if (L.blind) h.push(`${this.key('next')} next`, `${this.key('panel')} pick this one`);
    else if (L.reload) h.push(`${this.key('next')} reload`);
    else if (L.fresh) h.push(`${this.key('next')} try the first`);
    else {
      if (this.did.switch < 3) h.push(`${this.key('next')} next`);
      if (!this.did.panel) h.push(`${this.key('panel')} keep or answer`);
      else if (!this.did.replay && this.o.moment) h.push(`${this.key('replay')} same moment again`);
    }
    return h.length ? `<div class="hints">${h.map(x => `<span>${x}</span>`).join('')}</div>` : '';
  }
  render() {
    this.stale = this.composing; // a redraw would end the word they are composing
    if (this.stale) return;
    const focused = this.shadow.activeElement?.dataset.f,
      caret = this.note.selectionStart,
      top = this.slot.querySelector('.mid')?.scrollTop || 0;
    this.slot.innerHTML = html(this.open ? this.panel() : this.pill());
    if (!this.open) return;
    const mid = this.slot.querySelector('.mid');
    this.slot.querySelector('#note')?.replaceWith(this.note);
    this.note.placeholder = `What should change? ${this.logic.round ? 'Heavier, less shake' : 'Hits feel weak'}`;
    this.markGo();
    if (mid) mid.scrollTop = top;
    if (this.captured) {
      this.focus(this.msg?.f || focused || this.at);
      if (focused === 'note') this.note.setSelectionRange(caret, caret);
    }
    this.help();
  }
  status() {
    const L = this.logic,
      k = L.kept.length;
    if (L.sent?.refused) return 'Not sent';
    if (L.offline) return 'Not connected';
    if (L.reload) return this.touch ? 'Reload' : `${this.key('next')} reload`;
    if (L.sent) return L.sent.action === 'more' ? `${L.sent.read ? 'Working' : 'Sent'} <span class="t">${this.clock()}</span>` : 'Sent';
    if (L.blind) return '';
    if (L.fresh) return this.touch ? '' : `${this.key('next')} try the first`;
    if (L.error) return 'Did not fit';
    if (!L.round) return this.touch ? 'Ask for changes' : `${this.key('panel')} ask for changes`;
    if (k) return L.aside ? `${k} set aside` : `${k} kept`;
    return !this.did.panel && this.did.switch > 1 ? (this.touch ? 'Tap to answer' : `${this.key('panel')} keep or answer`) : '';
  }
  pill() {
    const L = this.logic,
      f = this.flash,
      b = L.blind,
      s = L.here(),
      title = esc(f?.title || (b ? `Mystery ${b.i + 1} of ${b.list.length}` : s.name));
    const stat = f && (f.title || !L.kept.length) ? '' : this.status();
    const words = f
      ? [f.text, f.sub]
          .filter(Boolean)
          .map(x => `<p>${esc(x)}</p>`)
          .join('') + (L.round || L.reload ? this.hints() : '')
      : '';
    const step = (a, ch, name) =>
      L.round || (L.reload && a === 'next')
        ? `<button class="step ${a === 'next' && (L.fresh || L.reload) ? 'hot' : ''}" data-act="${a}" aria-label="${name}" title="${name} (${esc(this.label(a))})">${ch}</button>`
        : '';
    return `<div class="box pill ${this.o.dock} ${f ? 'big' : ''}"><div class="row1">${step('prev', '&lt;', 'Previous version')}
      <button class="bar" data-act="panel" aria-label="${title}. Open Takes">${b ? '<span class="chip main">?</span>' : this.chip(s, 'main')}<span class="nm">${title}</span>${stat && `<span class="stat">${stat}</span>`}</button>
      ${step('next', '&gt;', L.reload ? 'Reload' : 'Next version')}</div>${words && `<div class="more">${words}</div>`}</div>`;
  }
  btn(act, f, text, cls = '', key = '') {
    return `<button class="btn ${cls}" data-act="${act}" data-f="${f}">${text}${key && ` ${this.key(key)}`}</button>`;
  }
  tabs() {
    const L = this.logic,
      tab = (on, id, name, ch, color) =>
        `<button class="tab ${on ? 'on' : ''} ${color}" data-act="go" data-arg="${id}" aria-pressed="${on}" aria-label="${esc(name)}" title="${esc(name)}" tabindex="-1">${ch}</button>`;
    const all = L.blind
      ? L.blind.list.map((e, i) => tab(i === L.blind.i, i, `Mystery ${i + 1}`, i + 1, 'Y'))
      : L.slots().map(s => tab(s.id === L.cur && !L.held, s.id, s.name, s.ch, s.ch));
    return `<div class="tabs" role="group" aria-label="Versions">${all.join('')}</div>`;
  }
  panel() {
    const L = this.logic,
      r = L.round,
      fix = x => `<div class="fix">${x}</div>`,
      foot = this.o.words.foot ? `<div class="foot">${esc(this.o.words.foot)}</div>` : '';
    const wrap = body => `<div class="box panel ${this.o.dock}" role="dialog" aria-label="Takes">
      ${fix(`<div class="head"><span class="ask">${esc(r ? this.why() : 'Takes')}</span><button data-act="close" tabindex="-1">Close ${this.key('panel')}</button></div>${this.warnings()}`)}${body}</div>`;
    const replay = this.o.moment ? this.btn('replay', 'replay', 'Replay', '', 'replay') : '';
    if (this.view === 'receipt' && L.last) return wrap(fix(this.receipt()));
    if (this.view === 'reveal' && L.reveal) return wrap(fix(this.revealed()));
    if (L.blind)
      return wrap(
        fix(`${this.tabs()}
      <div class="now"><b>Mystery ${L.blind.i + 1} of ${L.blind.list.length}</b>One of these is the original. Play each one, then pick the one you want to keep playing.${L.blind.out.length ? `<p>${esc(this.leftOut())}</p>` : ''}</div>
      <div class="ans">${this.btn('pick', 'pick', `Pick mystery ${L.blind.i + 1}`, 'go')}</div><div class="tools">${replay}${this.btn('stopblind', 'stop', 'Show the names')}</div>`),
      );
    const waiting =
      L.sent?.action !== 'more' || L.sent.refused
        ? foot
        : `<div class="foot"><b>${L.sent.read ? 'Your agent is on it.' : this.saved ? 'Saved.' : 'Sent.'} <span class="t">${this.clock()}</span></b> Keep playing. New versions land right here.</div>`;
    if (!r)
      return wrap(
        fix(`<div class="now"><b>What feels wrong?</b>Say it in your own words. Your agent sends back versions you can play right here.</div>
      <div class="say"><span id="note"></span></div><div class="ans"><button class="btn go" data-act="send" data-f="send">Send <kbd>Enter</kbd></button></div>${waiting}`),
      );
    const tools = replay + (L.canBlind ? this.btn('blind', 'blind', 'Test me blind') : '');
    return wrap(`${fix(`${this.tabs()}<div class="now"><b>${esc(L.here().name)}</b><p>${esc(L.here().say)}</p></div><div class="help"></div>`)}
      <div class="mid">${r.parts.map((p, i) => this.row(p, i)).join('')}${tools && `<div class="tools">${tools}</div>`}</div>
      ${fix(`<div class="say"><span id="note"></span><kbd>Enter</kbd></div>
      <div class="ans">${this.btn('send', 'send', 'Get new versions')}${L.untouched ? this.btn('none', 'none', 'Leave it as it was') : this.btn('use', 'use', 'Use this')}</div>${waiting}`)}`);
  }
  row(p, i) {
    const L = this.logic,
      k = L.keep[p.id],
      from = L.info(L.playing(p)),
      at = STEPS.indexOf(k?.amount ?? 1),
      name = esc(p.name),
      term = esc(p.term),
      fixed = L.held || (L.settled(p) && !k);
    const turn = (act, ch, word) => `<button data-act="${act}" data-arg="${p.id}" tabindex="-1" aria-label="${word} ${name}">${ch}</button>`;
    return `<div class="part ${k ? 'kept' : ''} ${k && L.aside ? 'wait' : ''} ${L.canScale(p) ? 'can' : ''}" tabindex="-1" role="group" data-f="part:${p.id}"
        aria-label="${name}${term && `, ${term}`}${L.held ? '' : `, from ${esc(from.name)}`}${k ? (L.aside ? ', kept, set aside' : ', kept') : ''}">
      <span class="num">${i + 1}</span><span class="txt"><b>${name}</b><span>${term}</span></span>
      <span class="nudge">${turn('less', '-', 'Less')}<span class="src">${L.held ? '' : this.chip(from)}<span class="ticks">${STEPS.map((_, j) => `<i class="${j === at ? 'at' : ''}"></i>`).join('')}</span></span>${turn('more', '+', 'More')}</span>
      ${fixed ? `<span class="keep set">${L.held ? '' : 'Same'}</span>` : `<button class="keep" data-act="keep" data-arg="${p.id}" tabindex="-1" aria-pressed="${!!k}">${k ? 'Kept' : 'Keep'}</button>`}</div>`;
  }
  warnings() {
    const L = this.logic,
      no = L.unsent,
      warn = (title, text, button = '') => `<div class="warn"><b>${title}</b> ${esc(text)}${button}</div>`;
    return (
      (no.length && !(this.view === 'receipt' && L.last?.action === 'use' && L.sent?.refused)
        ? warn(
            no.length > 1 ? `${no.length} answers were not sent.` : 'Not sent.',
            `${no.at(-1).refused} Copy it and paste it to your agent.`,
            this.btn('unsent', 'unsent', no.every(x => x.copied) ? 'Copied' : 'Copy'),
          )
        : '') +
      (L.offline
        ? warn(
            'Not connected to your agent.',
            `${L.round ? 'You can still switch and keep.' : 'It needs takes.mjs serve to be running.'} ${this.saved ? 'Saved' : 'Your answer is saved'} in this tab. Keep it open until the connection is back.`,
          )
        : '') +
      (L.waiting ? warn('New versions are ready.', this.whyReload(), this.btn('reload', 'reload', 'Reload', '', L.reload ? 'next' : '')) : '') +
      (L.error ? warn('The last versions did not fit this game.', `${L.error.reason} ${this.still()}`) : '') +
      (this.late ? warn('Nobody has read this yet.', 'It is saved. Tell your agent: read my answer in Takes.') : '')
    );
  }
  revealed() {
    const v = this.logic.reveal,
      orig = v.picked.id === 'original';
    const text = orig
      ? 'The game as it was beat every version. Good to know before anybody builds one. Leave it alone, or say what is still missing.'
      : `${v.top ? `With names on, you spent the most time on ${esc(v.top.name)}. ` : ''}You chose this without knowing what it was.`;
    return `<div class="now"><b>You picked ${esc(v.picked.name)}.</b>${text}${v.freed ? '<p>The parts you had kept are released.</p>' : ''}</div>
      <div class="list">${v.list.map((e, i) => `<div><span class="chip">${i + 1}</span><span>${esc(e.name)}</span>${i === v.i ? '<span class="r yes">Your pick</span>' : ''}</div>`).join('')}</div>
      <div class="ans">${orig ? this.btn('none', 'first', 'Leave it as it was', 'go') + this.btn('write', 'write', 'Say what is missing') : this.btn('use', 'first', 'Use this', 'go') + this.btn('write', 'write', 'Get new versions')}</div>
      <div class="ans">${this.btn('play', 'play', 'Keep playing')}</div>`;
  }
  receipt() {
    const L = this.logic,
      w = this.o.words,
      { action, values, originals } = L.last,
      play = this.btn('play', 'first', 'Keep playing', 'go'),
      no = L.sent?.refused && L.unsent.at(-1)?.refused,
      later = this.saved ? 'Saved in this tab. Keep it open until the connection is back.' : no ? 'Your agent has not heard this.' : '';
    if (action === 'none')
      return `<div class="now"><b>Left as it was.</b>${esc(w.none || later || 'Your agent will not change this.')}${L.kept.length ? '<p>Changed your mind? Switch, and the parts you kept are still here.</p>' : ''}</div><div class="ans">${play}</div>`;
    const value = d =>
      esc(`${typeof values[d] === 'number' ? +values[d].toFixed(2) : values[d]}${/_ms$/.test(d) ? ' ms' : /_px$/.test(d) ? ' px' : ''}`);
    return `<div class="now"><b>${esc(w.useTitle || (no ? 'Not sent.' : later ? 'Saved in this tab.' : 'Sent.'))}</b>${esc(w.use || (no ? `${no} Copy it and paste it to your agent.` : later ? 'Keep it open until the connection is back.' : 'Your agent is building this in. You can keep playing.'))}</div>
      <div class="list">${L.round.parts
        .map(
          p =>
            `<div>${L.held ? '' : this.chip(L.info(L.source(p)))}<span class="word">${esc(p.term || p.name)}</span><span class="r">${
              p.dials.every(d => eq(values[d], originals[d]))
                ? 'as it was'
                : p.dials
                    .filter(d => values[d] !== 0 && values[d] !== false)
                    .map(value)
                    .join(', ') || 'off'
            }</span></div>`,
        )
        .join('')}</div>
      <div class="ans">${play}${this.btn('copy', 'copy', 'Copy')}</div><div class="help"></div>`;
  }
  markGo() {
    this.slot.querySelector('[data-act=send]')?.classList.toggle('go', !!this.note.value.trim() || !this.logic.round);
  }
  // One line, always in the same place above the parts. What just happened wins, then what they need to know, then what the focused thing is.
  help() {
    const h = this.slot.querySelector('.help'),
      L = this.logic;
    if (!h) return;
    if (this.view === 'receipt') {
      h.textContent = this.msg?.text || '';
      return;
    }
    const f = (this.captured && this.shadow.activeElement?.dataset.f) || this.at || '',
      p = f.startsWith('part:') && L.part(f.slice(5)),
      n = L.kept.length;
    if (this.msg && this.msg.f !== f) this.msg = null;
    const words = {
      replay: 'The same moment again, so each version gets a fair try.',
      blind: 'Hides the names and slips the original in. Find out what you like, not what sounds good.',
      note: 'Enter sends it. You go straight back to the game.',
      send: L.aside
        ? `New versions, starting from the original plus ${n === 1 ? 'the part' : `the ${n} parts`} you kept.`
        : 'New versions, starting from what you have now.',
      use: 'Your agent builds exactly this into the game.',
      none: 'Nothing gets built. Your agent is told the game was fine.',
    };
    const lesson = L.fresh
      ? `${this.touch ? 'Pick a letter to try one' : `Press ${this.label('next')} to try the first`}. Nothing has changed yet.`
      : 'Keep what you like, then switch. Kept parts stay put.';
    h.textContent =
      this.msg?.text ||
      words[f] ||
      (L.aside
        ? `This is the untouched game. Your ${n === 1 ? 'kept part is set aside and comes' : `${n} kept parts are set aside and come`} back when you switch.`
        : this.lesson || !p
          ? lesson
          : L.settled(p) && !L.keep[p.id]
            ? 'The same in every version this round.'
            : p.notice || '');
  }
}

/* ---------- Relay: the files of PROTOCOL.md over http, through takes.mjs serve. ---------- */

// A transport is a function that gets a link and returns { send(reply), changed(), wake(), stop() }. Only send is required.
// The link offers online(game), offline(), round(json), read(seq), live(at), say(title, text, ms) and label(key).
// send() resolves with the seq of the stored reply. It throws while the answer has to wait.
// An error with refused set means it will never be stored, and its message says why.
export const relay = base => link => {
  let tag = null,
    wait = 500,
    timer = 0,
    busy = false,
    up = false,
    stopped = false,
    sentLive = 0,
    lastTry = 0,
    told = false,
    changed = true;
  const off = new AbortController();
  const call = async (path, options) => {
    const r = await fetch(base + path, { cache: 'no-store', signal: AbortSignal.timeout(4000), ...options });
    if (!r.headers.has('Takes-Relay')) throw new Error('Something else answers at this address.');
    return r;
  };
  const post = async (path, body, options) => {
    const r = await call(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), ...options });
    if (r.status >= 500) throw new Error('The relay could not store it.');
    if (!r.ok) {
      const why = (await r.json().catch(() => ({}))).error || `The relay answered ${r.status}.`;
      oops(`the relay refused ${path}. ${why}`);
      throw Object.assign(new Error(why), { refused: true });
    }
    return r;
  };
  const look = async () => {
    clearTimeout(timer);
    if (busy || stopped) return;
    busy = true;
    lastTry = performance.now();
    try {
      const r = await call('/takes/round', { headers: tag ? { 'If-None-Match': tag } : {} });
      if (stopped) return;
      if (r.status === 200) {
        const round = await r.json();
        tag = r.headers.get('ETag');
        link.round(round);
      } else if (r.status === 403) throw new Error('The relay does not serve this page.');
      link.online(r.headers.get('Takes-Relay'));
      link.read(Number(r.headers.get('Takes-Read')));
      wait = 500;
      up = true;
      told = false;
      if (stopped) return;
      if (changed || performance.now() - sentLive > 1400) {
        changed = false;
        sentLive = performance.now();
        await post('/takes/live', link.live()).catch(e => {
          if (!e.refused) throw e;
        });
      }
    } catch {
      // The browser prints a line for every failed request, so ask less and less often. Coming back to the page asks at once.
      up = false;
      wait = Math.min(30000, Math.max(1000, wait * 2));
      link.offline();
      if (!told && !stopped) {
        told = true;
        console.info(
          `Takes: no relay at ${base}. Start it with: node takes.mjs serve --game <project folder>. If it runs, a Content-Security-Policy may block it. Add ${base} to its connect-src.`,
        );
      }
    }
    busy = false;
    if (!stopped) timer = setTimeout(look, wait);
  };
  const wake = () => {
    if (wait > 500 && performance.now() - lastTry > 1000) {
      wait = 500;
      look();
    }
  };
  const goodbye = () => post('/takes/live', link.live(0), { keepalive: true }).catch(() => {});
  const on = (type, fn, at = window) => at.addEventListener(type, fn, { signal: off.signal });
  on('focus', wake);
  on(
    'visibilitychange',
    () => {
      if (!document.hidden) wake();
    },
    document,
  );
  on('pagehide', () => {
    stopped = true;
    clearTimeout(timer);
    if (up) goodbye();
  });
  on('pageshow', e => {
    if (e.persisted) {
      stopped = busy = false;
      look();
    }
  });
  look();
  return {
    wake,
    changed: () => {
      changed = true;
    },
    send: async reply => (await (await post('/takes/reply', reply)).json()).seq,
    stop() {
      stopped = true;
      clearTimeout(timer);
      off.abort();
      if (up) goodbye();
    },
  };
};
// Does the relay serve this very page? Every one of its responses says so, and asking for the page itself never logs an error.
export const onRelay = async () => {
  if (!LOCAL.test(location.hostname)) return false;
  try {
    const r = await fetch(location.href, { method: 'HEAD', signal: AbortSignal.timeout(2000) });
    return r.headers.has('Takes-Relay');
  } catch {
    return false;
  }
};

/* ---------- Session: ties the logic, the overlay and the transport together, across reloads. ---------- */

const store = {
  read() {
    try {
      return JSON.parse(sessionStorage.getItem('takes')) || {};
    } catch {
      return {};
    }
  },
  write(v) {
    try {
      sessionStorage.setItem('takes', JSON.stringify(v));
    } catch {
      /* a page without storage forgets */
    }
  },
};

// A bound property, a target: the object that holds it, ref, and its key. The original is a value or a copy of a color.
// moved: a take is on it. wrote: what it then held. young: bound a moment ago, so its own value may still come.
// rest: what it held before the pause hook changed it. due: a take is to go on it once the hook is done.
const walk = (o, steps) => steps.reduce((x, s) => x?.[s], o);
const held = t => {
  const now = t.ref.deref()?.[t.key];
  return now === null ? undefined : now;
};
const bare = v => (v?.isColor ? `#${v.getHexString()}` : v);
const keepsake = v => (v?.isColor ? v.clone() : v); // three.js colors
const fits = (t, v) => t.wrote.some(w => eq(w, bare(v)));
const put = safe((t, v) => {
  const o = t.ref.deref();
  if (!o[t.key]?.isColor) o[t.key] = bare(v);
  else if (typeof v === 'string') o[t.key].set(v);
  else o[t.key].copy(v);
  return true;
});

class Session {
  constructor() {
    this.logic = new TakesLogic();
    this.ui = null;
    this.transport = null;
    this.o = {
      dock: 'tr',
      keys: { next: 'BracketRight', prev: 'BracketLeft', panel: 'Backslash', replay: 'Backspace' },
      pad: 8,
      words: {},
      moment: null,
      pause: null,
      transport: null,
    };
    this.outbox = []; // answers the agent does not have yet: { reply, game, refused, copied }
    this.links = new Map(); // dial -> where the game said to look: { root, steps, key, path, t }
    this.halted = false; // the pause hook has stopped the game
    this.restarting = 0;
    this.told = new Set(); // dials the game has been warned about
    this.o.pause = on => this.halt(on);
    this.logic.wrote = name => {
      for (const t of this.targets(name)) this.write(name, t);
    };
    this.logic.look = () => this.reread();
    this.logic.real = () => this.real();
    this.logic.frame = () => {
      if (this.logic.round && this.links.size) this.logic.apply();
      this.each(t => (t.young = false));
    };
    this.logic.on((what, reply) => {
      if (!this.ui) return;
      this.transport?.changed?.();
      if (what === 'dials') this.consider();
      if (what === 'reply') {
        this.outbox.push({ reply, game: this.game });
        this.transport?.wake?.();
        queueMicrotask(() => {
          this.save();
          this.flush();
        });
      }
      this.save();
    });
  }

  start() {
    if (this.ui) return;
    this.ui = new Overlay(this.logic, this.o);
    this.off = new AbortController();
    this.looked = null;
    this.first = true; // first: nothing has been heard from the agent since the page opened
    addEventListener('pagehide', () => this.save(), { signal: this.off.signal });
    this.connect();
  }
  stop() {
    if (!this.ui) return;
    this.save();
    this.logic.clear();
    this.transport?.stop?.();
    this.off.abort();
    this.ui.destroy();
    this.ui = this.transport = this.loaded = null;
    this.outbox = this.logic.unsent = []; // the tab's storage has them
  }
  // The transport may be a promise. The next microtask leaves the game time for takes.config.
  connect() {
    this.transport?.stop?.();
    this.transport = null;
    const mine = (this.turn = {}),
      L = this.logic;
    Object.assign(this, { game: null, text: null, pending: null });
    Promise.resolve()
      .then(() => this.o.transport || onRelay().then(yes => relay(yes ? location.origin : DEFAULT_RELAY)))
      .then(make => {
        if (this.turn !== mine || !this.ui) return;
        this.transport = make({
          round: safe(r => this.arrive(r)),
          online: safe(game => this.online(game)),
          offline: safe(() => this.offline()),
          read: safe(seq => {
            if (L.sent?.seq && !L.sent.read && seq >= L.sent.seq) {
              L.sent.read = true;
              L.emit('read');
            }
          }),
          say: (title, text, ms) => {
            L.sent = null;
            this.ui.say(title, text, ms);
          },
          label: key => this.ui.label(key),
          live: at => this.live(at),
        });
        if (this.loaded) return;
        const old = (this.loaded = store.read()),
          place = (this.place = old.place || null);
        this.outbox = [...(old.outbox || []), ...this.outbox];
        L.unsent = this.outbox.filter(x => x.refused);
        if (place) {
          L.sent ||= place.sent;
          this.ui.note.value ||= place.note || '';
          Object.assign(this.ui.did, place.did);
        }
        this.ui.render();
      })
      .catch(oops);
  }
  online(game) {
    const L = this.logic;
    this.game = game || null;
    this.looked ??= performance.now();
    this.first = false;
    if (L.offline) {
      L.offline = false;
      L.emit('link');
    }
    this.flush();
  }
  offline() {
    this.first = false;
    if (!this.logic.offline) {
      this.logic.offline = true;
      this.logic.emit('link');
    }
  }

  /* rounds */
  arrive(r) {
    const text = JSON.stringify(r);
    if (text === this.text) return;
    this.text = text;
    this.logic.waiting = null;
    if (text === JSON.stringify(this.logic.round)) return; // a new connection brings the round they are playing
    this.pending = r;
    this.restarted = this.first;
    this.looked ??= performance.now();
    this.consider();
  }
  // A round that only lacks dials may be waiting for something to spawn, so it gets a little time before it is refused.
  // It stays pending after that, also when it was refused for something else, and loads once the dials fit.
  consider() {
    const r = this.pending,
      L = this.logic,
      missing = [],
      now = performance.now();
    clearTimeout(this.again);
    if (!r) return;
    const why = L.check(r, missing);
    if (why || missing.length) this.back();
    if (!why && !missing.length) {
      const place = this.place?.round === this.text ? this.place : null;
      this.pending = this.place = null;
      L.push(r, place, this.restarted && !L.round);
    } else if (!why && (now - this.looked < 3000 || now - L.dialAt < 1000))
      this.again = setTimeout(
        safe(() => this.consider()),
        200,
      );
    else if (!why && r.restart === true && !this.restarted)
      L.hold(r); // a page that opened with it waiting has the newest code there is
    else L.refuse(r.id, why || `The game has not registered ${missing.join(', ')} yet. The round loads as soon as it does.`);
  }
  // A page that opens on a round it cannot play goes back to the one they were on. The new one waits on top of it.
  back() {
    const L = this.logic,
      place = this.place,
      missing = [];
    if (L.round || !place?.round || place.round === this.text) return;
    const old = JSON.parse(place.round);
    if (L.check(old, missing) || missing.length) return;
    this.place = null;
    L.push(old, place);
  }

  /* answers */
  async flush() {
    const t = this.transport;
    // Another game may have used this address in the same tab. Its answers wait for its own relay.
    const L = this.logic,
      next = () => this.outbox.find(x => !x.refused && (!x.game || !this.game || x.game === this.game));
    if (this.sending || !t || this.logic.offline) return;
    this.sending = true;
    try {
      for (let item; (item = next());) {
        const seq = await Promise.resolve(t.send(item.reply)).catch(e => {
          if (!e?.refused) throw e;
          item.refused = e.message;
        });
        const mine = L.sent?.at === item.reply.at && L.sent;
        if (item.refused) {
          if (mine) mine.refused = true;
        } else {
          this.outbox = this.outbox.filter(x => x !== item && !x.copied);
          if (mine) mine.seq = seq;
        }
        L.unsent = this.outbox.filter(x => x.refused);
        if (item.refused) L.emit('unsent');
        this.save();
      }
    } catch {
      /* it goes out with a later look */
    }
    this.sending = false;
  }
  save() {
    if (!this.loaded) return; // never overwrite what has not been read yet
    const { round, cur, keep, held, fresh, seconds, sent } = this.logic;
    const place = this.place || { round: round && JSON.stringify(round), cur, keep, held, fresh, seconds };
    store.write({ place: { ...place, sent, note: this.ui.note.value, did: this.ui.did }, outbox: this.outbox });
  }
  live(at = Date.now()) {
    const L = this.logic;
    L.look();
    return {
      version: 1,
      engine: 'web',
      game: document.title || location.host,
      at,
      round: L.round?.id ?? null,
      moment: !!this.o.moment,
      take: L.cur,
      ...L.state(),
      dials: L.defs,
      needs_restart: L.waiting?.id ?? null,
      error: L.error,
    };
  }

  /* for the game */
  dial(name, given) {
    const why = this.logic.register(name, toSpec(given));
    if (why) oops(`${name} cannot be a dial. ${why}`);
  }
  // Several objects can share a dial. Each goes back to its own original. Objects that are gone are forgotten.
  // They can also share the property, through one settings object. That has one original, and goes back with its last user.
  // The dial's own original is that of the first one still there.
  bind(name, object, path, limits, again) {
    const steps = String(path).split('.'),
      key = steps.pop(),
      links = this.prune(name),
      holder = walk(object, steps),
      now = holder?.[key];
    if (now === undefined || now === null) {
      if (again) return oops(`${name} has nothing to bind to. There is no ${path}.`);
      return queueMicrotask(safe(() => this.bind(name, object, path, limits, true))); // a constructor may set it next
    }
    let link = links.find(l => l.path === path && l.root.deref() === object);
    const t = this.target(links, holder, key);
    if (!t.moved && t.rest === undefined) t.original = keepsake(now); // bound before, it may hold a take by now
    const known = this.logic.defs[name],
      spec = toSpec({ ...limits, value: bare(t.original) }),
      rules = d => JSON.stringify([d.type, d.min, d.max, d.choices]);
    // The game may have pushed it outside its limits since. That is no mistake in the limits.
    if ((!links.length || links[0].t === t) && !(known && rules(known) === rules(spec))) this.dial(name, { ...limits, value: spec.original });
    if (!this.logic.defs[name]) return;
    if (typeof spec.original !== typeof this.logic.defs[name].original) return oops(`${path} does not fit the dial ${name}.`);
    if (!link) links.push((link = { root: new WeakRef(object), steps, key, path }));
    this.links.set(name, links);
    if (link.t !== t) this.aim(links, link, t);
    this.settle(name);
    if (!t.moved) this.write(name, t);
  }
  target(links, holder, key) {
    const t = links.find(l => l.key === key && l.t.ref.deref() === holder)?.t;
    return t || { ref: new WeakRef(holder), key, original: keepsake(holder[key]), moved: false, wrote: [], young: true };
  }
  aim(links, link, t) {
    const old = link.t;
    link.t = t;
    if (old && !links.some(l => l.t === old)) this.free(old);
  }
  free(t) {
    if (t.moved && held(t) !== undefined) put(t, t.original);
  }
  prune(name) {
    const all = this.links.get(name) || [],
      links = all.filter(l => l.root.deref());
    if (links.length === all.length) return links;
    const used = new Set(links.map(l => l.t));
    for (const t of this.targets(name)) if (!used.has(t)) this.free(t);
    this.links.set(name, links);
    return links;
  }
  targets(name) {
    return new Set((this.links.get(name) || []).map(l => l.t));
  }
  each(act) {
    for (const name of this.links.keys()) for (const t of this.targets(name)) act(t, name);
  }
  // Nothing is written to a property that was never moved, so with everything original the game is untouched.
  write(name, t) {
    const v = this.logic.live[name],
      moved = !eq(v, this.logic.defs[name].original);
    if (moved || t.moved) this.set(t, moved ? v : t.original, moved);
  }
  set(t, v, moved) {
    const rests = t.rest !== undefined;
    if (rests) {
      t.rest = keepsake(v);
      t.due = true;
    } else if (held(t) === undefined || !put(t, v)) return;
    t.moved = moved;
    t.wrote = rests ? [bare(v)] : [bare(v), bare(held(t))]; // the property may round it
    if (!rests) t.seen = keepsake(held(t));
  }
  settle(name) {
    const t = this.links.get(name)[0]?.t;
    if (t && t.original !== undefined) this.logic.own(name, bare(t.original));
  }
  // A property no take is changing belongs to the game. What it holds is the original, so going back never undoes a power-up.
  reread() {
    for (const name of this.links.keys()) {
      const links = this.prune(name);
      for (const link of links)
        safe(() => {
          // Another weapon in the same hand has its own original, and the old one gets its original back. An empty hand waits.
          const holder = walk(link.root.deref(), link.steps);
          if (holder && holder !== link.t.ref.deref()) this.aim(links, link, this.target(links, holder, link.key));
        })();
      for (const t of this.targets(name)) safe(() => this.tend(name, t))();
      this.settle(name);
    }
  }
  tend(name, t) {
    const now = held(t);
    if (now === undefined) return;
    if (this.halted && t.rest === undefined && t.seen !== undefined && !eq(bare(now), bare(t.seen))) t.rest = t.seen;
    if (t.rest !== undefined) return;
    if (!t.moved) {
      t.original = keepsake(now);
      this.write(name, t);
    } else if (!fits(t, now)) {
      // The game wrote it while a take is on it. Its first value, or a reset, gets the take again. Anything else stays.
      if (t.young) t.original = keepsake(now);
      else this.warn(name);
      if (t.young || eq(bare(now), bare(t.original))) this.set(t, this.logic.live[name], true);
    }
  }
  warn(name) {
    if (this.restarting || this.told.has(name)) return;
    this.told.add(name);
    console.warn(`Takes: the game writes ${name} while a version is on it, so the version may not last. Make ${name} a dial the game reads instead.`);
  }
  // What the game plays where that is not what a take wrote.
  real() {
    const out = {};
    for (const [name, [link]] of this.links) {
      const v = link && bare(link.t.rest ?? held(link.t));
      if (link?.t.moved && typeof v === typeof this.logic.live[name] && (typeof v !== 'number' || Number.isFinite(v)) && !fits(link.t, v))
        out[name] = v;
    }
    return out;
  }
  // The pause hook may save bound properties, change them and put them back. Until it has, they count as what they were.
  halt(on) {
    if (on && this.hook) {
      this.logic.look();
      this.each(t => (t.seen = keepsake(held(t))));
      this.halted = true;
    }
    try {
      this.hook?.(on);
    } finally {
      if (on) this.reread();
      else if (this.halted) {
        this.halted = false;
        this.each((t, name) => {
          if (t.rest === undefined) return;
          const again = t.due || (t.moved && fits(t, t.rest));
          t.rest = undefined;
          t.due = false;
          if (again) this.set(t, t.moved ? this.logic.live[name] : t.original, t.moved);
        });
        this.logic.apply();
      }
    }
  }
  // The restart hook may put bound properties back, or take a while. What it sets is the new original, and the take goes on top.
  moment(fn) {
    const run = () => {
      const seen = new Map(),
        note = () => this.each(t => seen.set(t, bare(held(t))));
      const again = safe(() => {
        this.each((t, name) => {
          const now = held(t);
          if (!t.moved || now === undefined || !seen.has(t) || eq(bare(now), seen.get(t))) return;
          t.original = keepsake(now);
          this.set(t, this.logic.live[name], true);
        });
        for (const name of this.links.keys()) this.settle(name);
        this.logic.apply();
        note();
      });
      note();
      let done;
      try {
        done = fn();
      } finally {
        again();
      }
      if (!done?.then) return;
      this.restarting++;
      Promise.resolve(done).finally(() => {
        again();
        this.restarting--;
      });
    };
    this.o.moment = fn && run;
  }
  config(o) {
    let next = o.transport;
    if (o.relay) {
      const url = new URL(o.relay);
      if (LOCAL.test(url.hostname)) next = relay(url.origin);
      else oops(`the relay has to be on this machine, not at ${url.host}.`);
    }
    Object.assign(this.o, { ...o, keys: { ...this.o.keys, ...o.keys }, transport: next || this.o.transport });
    if (o.enabled === false) this.stop();
    else if (o.enabled && typeof document !== 'undefined') this.start();
    if (next && this.ui) this.connect();
    this.ui?.render();
  }
}

/* ---------- All a game ever touches. ---------- */

function create() {
  const s = new Session(),
    changed = () => {
      s.transport?.changed?.();
      s.ui?.render();
    };
  const takes = {
    dials(defs) {
      safe(() => {
        for (const name in defs) s.dial(name, defs[name]);
      })();
      return s.logic.live;
    },
    bind: safe((name, object, path, limits) => s.bind(name, object, path, limits)),
    moment: safe(fn => {
      s.moment(fn);
      changed();
    }),
    pause: safe(fn => {
      s.hook = fn;
    }),
    config: safe(o => s.config(o)),
    get busy() {
      return !!s.ui && (s.ui.captured || s.ui.padHeld);
    },
  };
  if (typeof document !== 'undefined') {
    globalThis.takes = takes;
    if (LOCAL.test(location.hostname)) safe(() => s.start())();
  }
  return takes;
}
// One per page, however often a hot reload or a second script runs this file.
export const takes = (globalThis[Symbol.for('takes.v1')] ??= create());
