// Root Cause. A gardener with a spade and a row of angry turnips. The spec calls the rules here the same in every take:
// only the values in feel change. It touches Takes through takes.dials, takes.moment, takes.pause and takes.busy.
import { takes } from '../web/takes.js';

const INK = '#1C2321',
  BONE = '#F4E9CF',
  GOLD = '#F2A922',
  BEET = '#C8305F',
  LEAF = '#7FB23E',
  HEDGE = '#0E4A47',
  SKIN = '#E8B189',
  STEEL = '#A9C3BC',
  SOIL = '#2C1B24',
  CLOD = '#6B4450';
const SOUNDS = ['tick', 'thud', 'crack', 'clang', 'boom'];
const feel = takes.dials({
  hitstop_ms: { value: 0, min: 0, max: 250 },
  kick_px: { value: 0, min: 0, max: 24 },
  kick_ms: { value: 0, min: 0, max: 400 },
  punch_zoom: { value: 0, min: 0, max: 0.12 },
  knock_px: { value: 14, min: 0, max: 700 },
  lift_px: { value: 0, min: 0, max: 320 },
  flash_ms: { value: 0, min: 0, max: 160 },
  squash: { value: 0, min: 0, max: 0.8 },
  stun_ms: { value: 120, min: 0, max: 1200 },
  debris: { value: 0, min: 0, max: 40 },
  hit_sound: { value: 'tick', choices: SOUNDS },
  hit_gain: { value: 0.35, min: 0, max: 1.2 },
  windup_ms: { value: 120, min: 20, max: 400 },
  recover_ms: { value: 260, min: 60, max: 600 },
  lunge_px: { value: 0, min: 0, max: 90 },
});
// With reduced motion the camera stays still, whatever the round says.
export const STILL = matchMedia('(prefers-reduced-motion:reduce)').matches;
const STAND = 94,
  GAP = 76; // turnips wait here, inside the spade's reach and outside the gardener's space

const snd = {
  ctx: null,
  on: true,
  out: null,
  wake() {
    if (!this.ctx) {
      const A = window.AudioContext || window.webkitAudioContext;
      if (!A) return;
      this.ctx = new A();
      const c = this.ctx.createDynamicsCompressor();
      c.threshold.value = -12;
      c.ratio.value = 6;
      this.out = this.ctx.createGain();
      this.out.gain.value = 0.8;
      this.out.connect(c);
      c.connect(this.ctx.destination);
      const n = this.ctx.createBuffer(1, this.ctx.sampleRate * 0.6, this.ctx.sampleRate),
        d = n.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      this.nz = n;
    }
    if (this.ctx.state === 'suspended') this.ctx.resume();
  },
  env(g, t, peak, dur) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0002, peak), t + 0.002);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  },
  tone(type, f0, f1, dur, peak) {
    const c = this.ctx,
      t = c.currentTime,
      o = c.createOscillator(),
      g = c.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f0, t);
    o.frequency.exponentialRampToValueAtTime(f1, t + dur * 0.8);
    this.env(g, t, peak, dur);
    o.connect(g).connect(this.out);
    o.start(t);
    o.stop(t + dur + 0.02);
  },
  noise(type, f, q, dur, peak, f1) {
    const c = this.ctx,
      t = c.currentTime,
      s = c.createBufferSource(),
      b = c.createBiquadFilter(),
      g = c.createGain();
    s.buffer = this.nz;
    b.type = type;
    b.frequency.setValueAtTime(f, t);
    if (f1) b.frequency.exponentialRampToValueAtTime(f1, t + dur);
    b.Q.value = q;
    this.env(g, t, peak, dur);
    s.connect(b).connect(g).connect(this.out);
    s.start(t, Math.random() * 0.1);
    s.stop(t + dur + 0.02);
  },
  hit(name, g, fin) {
    if (!this.ctx || !this.on) return;
    const k = fin ? 0.88 : 1;
    if (name === 'tick') this.tone('square', 1500, 1200, 0.022, 0.12 * g);
    if (name === 'thud') {
      this.tone('sine', 118 * k, 40, 0.2, 0.95 * g);
      this.tone('triangle', 210 * k, 70, 0.07, 0.5 * g);
      this.noise('lowpass', 520, 0.7, 0.075, 0.8 * g);
    }
    if (name === 'crack') {
      this.noise('bandpass', 2900, 0.9, 0.04, 1.0 * g);
      this.noise('highpass', 5200, 0.7, 0.016, 0.5 * g);
      this.tone('triangle', 980 * k, 240, 0.035, 0.5 * g);
    }
    if (name === 'clang') {
      [
        [587, 0.62, 0.34],
        [1318, 0.5, 0.24],
        [1870, 0.36, 0.17],
        [2793, 0.22, 0.11],
        [592.5, 0.62, 0.2],
      ].forEach(([f, d, p]) => this.tone('sine', f * k, f * k * 0.995, d, p * g));
      this.noise('bandpass', 3400, 1.2, 0.02, 0.6 * g);
      this.tone('sine', 150, 60, 0.09, 0.55 * g);
    }
    if (name === 'boom') {
      this.tone('sine', 84 * k, 27, 0.5, 1.1 * g);
      this.tone('triangle', 56 * k, 30, 0.34, 0.55 * g);
      this.noise('lowpass', 190, 0.8, 0.24, 1.0 * g);
      this.noise('lowpass', 900, 0.6, 0.03, 0.35 * g);
    }
  },
  whoosh(ms) {
    if (!this.ctx || !this.on) return;
    this.noise('bandpass', 500, 0.8, 0.12, 0.07 + Math.min(0.09, ms / 3000), 1700);
  },
  pop() {
    if (!this.ctx || !this.on) return;
    this.tone('sine', 190, 420, 0.07, 0.1);
  },
  bonk() {
    if (!this.ctx || !this.on) return;
    this.tone('triangle', 330, 180, 0.08, 0.3);
  },
};

const cv = document.getElementById('game'),
  cx = cv.getContext('2d');
const rng = s => () => {
  s |= 0;
  s = (s + 0x6d2b79f5) | 0;
  let t = Math.imul(s ^ (s >>> 15), 1 | s);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const lerp = (a, b, t) => a + (b - a) * t,
  clamp = (v, a, b) => (v < a ? a : v > b ? b : v),
  ease = t => 1 - (1 - t) * (1 - t);

export const G = {
  W: 960,
  H: 540,
  GY: 421,
  k: 1,
  rand: rng(7),
  freeze: 0,
  frozenFor: 0,
  cam: { t: 1e9, px: 0, ms: 1, dir: 1, zt: 1e9, z: 0, ix: 480, iy: 360, fz: 0 },
  parts: [],
  bursts: [],
  turnips: [],
  picked: 0,
  hits: 0,
  spawnT: 900,
  time: 0,
  keys: {},
  ptr: null,
  p: { x: 400, face: 1, st: 'idle', t: 0, wind: 0, rec: 0, lunge: 0, done: 0, struck: false, buf: 0, walk: 0, alt: false, vx: 0 },

  resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2),
      w = innerWidth,
      h = innerHeight,
      s = Math.min(h / 540, w / 500);
    this.k = s * dpr;
    this.W = w / s;
    this.H = h / s;
    this.GY = this.W / this.H > 1 ? this.H * 0.78 : this.H * 0.5;
    cv.width = w * dpr;
    cv.height = h * dpr;
    this.p.x = clamp(this.p.x, 60, this.W - 60);
    this.paint();
  },

  // Printed backdrop: four flat inks, drawn once.
  paint() {
    const M = 48,
      mk = () => {
        const c = document.createElement('canvas');
        c.width = Math.ceil((this.W + M * 2) * this.k);
        c.height = Math.ceil((this.H + M * 2) * this.k);
        const g = c.getContext('2d');
        g.setTransform(this.k, 0, 0, this.k, M * this.k, M * this.k);
        return [c, g];
      };
    const W = this.W,
      H = this.H,
      GY = this.GY,
      r = rng(41);
    let [c, g] = mk();
    g.fillStyle = GOLD;
    g.fillRect(-M, -M, W + M * 2, H + M * 2);
    const sx = W * 0.36,
      sy = GY - 228;
    g.fillStyle = '#F9CB62';
    for (let ring = 0; ring < 7; ring++) {
      const rad = 124 + ring * 17,
        n = Math.round(rad * 0.42),
        dot = 5.2 - ring * 0.68;
      for (let i = 0; i < n; i++) {
        const a = ((i + (ring % 2) / 2) / n) * Math.PI * 2;
        g.beginPath();
        g.arc(sx + Math.cos(a) * rad, sy + Math.sin(a) * rad, dot, 0, 7);
        g.fill();
      }
    }
    g.fillStyle = BONE;
    g.beginPath();
    g.arc(sx, sy, 106, 0, 7);
    g.fill();
    const cloud = (x, y, s) => {
      g.beginPath();
      g.roundRect(x, y, 150 * s, 17 * s, 9 * s);
      g.roundRect(x + 28 * s, y - 14 * s, 84 * s, 18 * s, 9 * s);
      g.roundRect(x + 52 * s, y + 14 * s, 118 * s, 14 * s, 7 * s);
      g.fill();
    };
    cloud(W * 0.6, GY - 330, 1);
    cloud(W * 0.05, GY - 300, 0.8);
    if (H > 700) {
      cloud(W * 0.45, GY - 440, 1.1);
    }
    // far field with ploughed lines
    const hill = (y, a, f, ph, col) => {
      g.beginPath();
      g.moveTo(-M, GY);
      for (let x = -M; x <= W + M; x += 12) g.lineTo(x, y + Math.sin(x * f + ph) * a);
      g.lineTo(W + M, GY);
      g.closePath();
      g.fillStyle = col;
    };
    hill(GY - 205, 16, 0.0072, 1.4, '#3F8F6D');
    g.fill();
    g.save();
    g.clip();
    g.strokeStyle = '#32795D';
    g.lineWidth = 5;
    for (let i = -14; i < 26; i++) {
      g.beginPath();
      g.moveTo(W * 0.68 + i * 9, GY - 240);
      g.lineTo(W * 0.68 + i * 78, GY);
      g.stroke();
    }
    g.restore();
    // cottage
    const hx = W * 0.79,
      hy = GY - 205 + Math.sin((W * 0.79 + 23) * 0.0072 + 1.4) * 16 + 2;
    g.lineWidth = 3;
    g.strokeStyle = INK;
    g.fillStyle = BONE;
    g.fillRect(hx + 2, hy - 24 - 2, 46, 34);
    g.strokeRect(hx, hy - 24, 46, 34);
    g.fillStyle = BEET;
    g.beginPath();
    g.moveTo(hx - 8, hy - 26);
    g.lineTo(hx + 12, hy - 48);
    g.lineTo(hx + 42, hy - 48);
    g.lineTo(hx + 55, hy - 26);
    g.closePath();
    g.fill();
    g.stroke();
    g.fillStyle = INK;
    g.fillRect(hx + 9, hy - 14, 9, 10);
    g.fillRect(hx + 27, hy - 14, 10, 22);
    g.fillRect(hx + 34, hy - 60, 7, 13);
    // hedge: the dark band the fight reads against
    g.fillStyle = HEDGE;
    g.beginPath();
    for (let x = -M - 20; x < W + M + 30; x += 24) {
      const y = GY - 166 + Math.sin(x * 0.021) * 7 + r() * 8;
      g.moveTo(x + 24, y);
      g.arc(x, y, 24 + r() * 5, 0, 7);
    }
    g.fill();
    g.fillRect(-M, GY - 166, W + M * 2, 184);
    g.fillStyle = '#15605A';
    for (let i = 0; i < W / 5; i++) {
      const x = -M + r() * (W + M * 2),
        y = GY - 172 + r() * r() * 130,
        s = 3 + r() * 4;
      g.save();
      g.translate(x, y);
      g.rotate(r() * 3);
      g.beginPath();
      g.ellipse(0, 0, s * 1.7, s * 0.7, 0, 0, 7);
      g.fill();
      g.restore();
    }
    for (let i = 0; i < 9; i++) {
      const x = W * (0.04 + i * 0.118) + r() * 20,
        y = GY - 150 + r() * 70;
      g.fillStyle = BONE;
      for (let k = 0; k < 5; k++) {
        g.beginPath();
        g.arc(x + Math.cos(k * 1.257) * 4, y + Math.sin(k * 1.257) * 4, 2.6, 0, 7);
        g.fill();
      }
      g.fillStyle = GOLD;
      g.beginPath();
      g.arc(x, y, 2.1, 0, 7);
      g.fill();
    }
    this.bg = c;
    this.M = M;
    // soil, on its own layer so turnips can be driven into it
    [c, g] = mk();
    g.fillStyle = CLOD;
    g.beginPath();
    g.moveTo(-M, GY);
    for (let x = -M; x <= W + M; x += 9) g.lineTo(x, GY + 2 + Math.sin(x * 0.4) * 1.2 + r() * 3);
    g.lineTo(W + M, H + M);
    g.lineTo(-M, H + M);
    g.fill();
    g.fillStyle = SOIL;
    g.beginPath();
    g.moveTo(-M, GY + 13);
    for (let x = -M; x <= W + M; x += 16) g.lineTo(x, GY + 12 + r() * 4);
    g.lineTo(W + M, H + M);
    g.lineTo(-M, H + M);
    g.fill();
    for (let row = 0, y = GY + 34; y < H + M; row++, y += 24 + row * 7) {
      g.strokeStyle = '#47303A';
      g.lineWidth = 5 + row * 2;
      g.beginPath();
      for (let x = -M; x <= W + M; x += 20) g[x === -M ? 'moveTo' : 'lineTo'](x, y + Math.sin(x * 0.05 + row) * 2.5);
      g.stroke();
      const s = 0.62 + row * 0.2;
      for (let x = -M + row * 31; x < W + M; x += 92 + row * 22)
        this.tuft(g, x + r() * 22, y - 2, s * (0.8 + r() * 0.4), row % 2 ? '#4F8A3A' : LEAF, r() * 0.4 - 0.2);
    }
    g.fillStyle = BONE;
    for (let i = 0; i < W * 0.35; i++) {
      g.globalAlpha = 0.05 + r() * 0.13;
      g.fillRect(-M + r() * (W + M * 2), GY + 14 + r() * (H - GY + M), 1.4, 1.4);
    }
    g.globalAlpha = 1;
    this.soil = c;
  },
  tuft(g, x, y, s, col, lean) {
    g.save();
    g.translate(x, y);
    g.scale(s, s);
    g.fillStyle = col;
    for (const a of [-0.7, 0, 0.7]) {
      g.save();
      g.rotate(a + lean);
      g.beginPath();
      g.moveTo(0, 0);
      g.bezierCurveTo(-9, -10, -7, -25, 0, -31);
      g.bezierCurveTo(7, -25, 9, -10, 0, 0);
      g.fill();
      g.restore();
    }
    g.restore();
  },

  /* ---------- rules. Same in every take. ---------- */
  spawn(x, opt = {}) {
    const t = {
      x,
      z: -62,
      vx: 0,
      vz: 0,
      hp: 3,
      st: 'emerge',
      t: 0,
      sq: 0,
      sqv: 0,
      flash: 0,
      rot: 0,
      vr: 0,
      sink: 0,
      drive: 0,
      stun: 0,
      wait: 0,
      lean: 0,
      air: false,
      dead: 0,
      fin: null,
      id: (this.nid = (this.nid || 0) + 1),
      ...opt,
    };
    this.turnips.push(t);
    return t;
  },
  moment() {
    this.rand = rng(7);
    this.turnips = [];
    this.parts = [];
    this.bursts = [];
    this.freeze = 0;
    this.cam.t = this.cam.zt = 1e9;
    Object.assign(this.p, { x: this.W * 0.4, face: 1, st: 'idle', t: 0, buf: 0, vx: 0, alt: false });
    for (const [i, d] of [96, 190, 284].entries()) this.spawn(this.W * 0.4 + d, { z: 0, st: 'hop', t: -500 - i * 260 });
    this.spawnT = 3200;
  },
  swing(dir) {
    const p = this.p;
    if (dir) p.want = dir;
    if (p.st !== 'idle') {
      p.buf = 220;
      return;
    }
    p.face = p.want || p.face;
    p.want = 0;
    p.st = 'wind';
    p.t = 0;
    p.wind = feel.windup_ms;
    p.rec = feel.recover_ms;
    p.lunge = feel.lunge_px;
    p.done = 0;
    p.struck = false;
    p.alt = p.wind < 90 && !p.alt;
    snd.whoosh(p.wind);
  },
  strike() {
    const p = this.p;
    for (const t of this.turnips) {
      if (t.dead || (t.st === 'emerge' && t.z < -30)) continue;
      const d = (t.x - p.x) * p.face;
      if (d > -14 && d < 122 && t.z < 90) this.hurt(t, p.face);
    }
  },
  hurt(t, dir) {
    const v = feel;
    t.hp--;
    this.hits++;
    const fin = t.hp <= 0;
    if (fin) {
      this.picked++;
      document.getElementById('count').textContent = this.picked;
    }
    t.st = 'hurt';
    t.t = 0;
    t.stun = v.stun_ms;
    t.flash = v.flash_ms;
    t.sq = v.squash;
    t.sqv = 0;
    t.dir = dir;
    if (v.squash > 0.42) t.drive = v.lift_px > 40 ? 0 : Math.min(44, t.sink + (v.squash - 0.34) * 60);
    t.sink = Math.min(t.sink, 6); // hard squash with no lift: the freeze holds the flat face above ground, then it goes under
    if (v.lift_px > 0) {
      const vz = Math.sqrt(2 * 1500 * v.lift_px);
      t.vz = vz;
      t.vx = (dir * (v.knock_px * (fin ? 1.3 : 1))) / ((2 * vz) / 1500);
      t.air = true;
      t.sink = t.drive = 0;
      t.z = Math.max(t.z, 2);
      t.vr = dir * (4 + v.knock_px / 55);
    } else t.vx = dir * v.knock_px * 9;
    if (fin) t.fin = v.lift_px > 90 ? 'fly' : v.squash > 0.42 ? 'bury' : 'drop';
    if (fin && t.fin === 'fly') {
      t.vz *= 1.25;
      t.vx *= 1.5;
    }
    const fz = v.hitstop_ms * (fin ? 1.3 : 1);
    this.freeze = Math.max(this.freeze, fz);
    this.frozenFor = 0;
    const ix = t.x + dir * 2,
      iy = this.GY - 46 - t.z;
    if (!STILL) {
      if (v.kick_px > 0) Object.assign(this.cam, { t: 0, px: v.kick_px * (fin ? 1.25 : 1), ms: v.kick_ms, dir });
      if (v.punch_zoom > 0) Object.assign(this.cam, { zt: 0, z: v.punch_zoom, ix, iy, fz });
    }
    const n = Math.round(v.debris * (fin ? 1.5 : 1));
    if (n > 2) this.bursts.push({ x: ix, y: iy, t: 0, r: 30 + n * 2.1, a: this.rand() * 6 });
    for (let i = 0; i < n; i++) {
      const up = this.rand(),
        kind = this.rand();
      this.parts.push({
        x: ix + (this.rand() - 0.5) * 54,
        y: kind < 0.6 ? this.GY - 2 - this.rand() * 10 : iy - this.rand() * 20,
        vx: dir * (40 + this.rand() * 260) * (kind < 0.6 ? 0.8 : 1) - dir * 60,
        vy: -(120 + up * 380),
        g: 1300,
        r: this.rand() * 6,
        vr: (this.rand() - 0.5) * 20,
        s: 3 + this.rand() * (kind < 0.6 ? 7 : 5),
        c: kind < 0.6 ? CLOD : kind < 0.8 ? LEAF : kind < 0.9 ? BONE : BEET,
        t: 0,
        life: 500 + this.rand() * 400,
        wait: fz,
      });
    }
    snd.hit(v.hit_sound, v.hit_gain, fin);
    this.onhit && this.onhit();
  },
  update(real) {
    const cam = this.cam;
    cam.t += real;
    cam.zt += real;
    this.time += real;
    for (const t of this.turnips) t.flash -= real;
    for (const b of this.bursts) b.t += real;
    this.bursts = this.bursts.filter(b => b.t < 90 + this.freeze);
    let dt = real;
    if (this.freeze > 0) {
      const used = Math.min(this.freeze, real);
      this.freeze -= used;
      this.frozenFor += used;
      dt = real - used;
    }
    const slow = (dt + (real - dt) * 0.1) / 1000;
    for (const q of this.parts) {
      if (q.wait > 0) {
        q.wait -= real;
        continue;
      }
      q.t += slow * 1000;
      q.vy += q.g * slow;
      q.x += q.vx * slow;
      q.y += q.vy * slow;
      q.r += q.vr * slow;
      if (q.y > this.GY + 6 && q.vy > 0) {
        q.vy *= -0.25;
        q.vx *= 0.5;
        q.vr *= 0.4;
        q.y = this.GY + 6;
      }
    }
    this.parts = this.parts.filter(q => q.t < q.life);
    if (dt <= 0) return;
    const s = dt / 1000,
      p = this.p;
    // player
    p.buf -= dt;
    let mv = 0;
    const k = this.keys;
    if (k.left) mv--;
    if (k.right) mv++;
    if (this.ptr && performance.now() - this.ptr.at > 190) mv = Math.sign(this.ptr.x - p.x) * (Math.abs(this.ptr.x - p.x) > 16);
    if (this.padMove) mv = this.padMove;
    p.t += dt;
    if (p.st === 'idle') {
      if (mv) p.face = Math.sign(mv);
      if (p.buf > 0) {
        p.buf = 0;
        this.swing();
      }
    }
    if (p.st === 'wind' || p.st === 'hit') {
      const tot = p.wind + 40,
        pr = ease(clamp((p.st === 'wind' ? p.t : p.wind + p.t) / tot, 0, 1)),
        want = p.lunge * pr - p.done;
      if (want > 0 && !this.turnips.some(t => !t.dead && (t.x - p.x) * p.face > 0 && (t.x - p.x) * p.face < 64)) {
        p.x += want * p.face;
      }
      p.done += Math.max(0, want);
    }
    if (p.st === 'wind' && p.t >= p.wind) {
      p.st = 'hit';
      p.t -= p.wind;
    }
    if (p.st === 'hit' && !p.struck && p.t >= 36) {
      p.struck = true;
      this.strike();
    }
    if (p.st === 'hit' && p.t >= 76) {
      p.st = 'rec';
      p.t = 0;
    }
    if (p.st === 'rec' && p.t >= p.rec) {
      p.st = 'idle';
      p.t = 0;
      p.alt = p.alt && p.buf > 0;
    }
    const sp = p.st === 'idle' ? 230 : p.st === 'rec' ? 70 : 40;
    p.vx = lerp(p.vx, mv * sp, 1 - Math.exp(-14 * s));
    p.x = clamp(p.x + p.vx * s, 46, this.W - 46);
    p.walk += Math.abs(p.vx) * s * 0.055;
    if (this.freeze > 0) return; // hold from the very frame of contact
    // turnips
    for (const t of this.turnips) {
      t.t += dt;
      const acc = -t.sq * 420 - t.sqv * 17;
      t.sqv += acc * s;
      t.sq += t.sqv * s;
      t.lean = lerp(t.lean, clamp(-t.vx / 900, -0.8, 0.8), 1 - Math.exp(-12 * s));
      if (t.air) {
        t.vz -= 1500 * s;
        t.z += t.vz * s;
        t.x += t.vx * s;
        t.rot += t.vr * s;
        if (t.z <= 0 && t.vz < 0 && t.fin !== 'fly') {
          t.z = 0;
          if (t.vz < -260) {
            t.vz *= -0.42;
            t.vx *= 0.55;
            t.vr *= 0.5;
            t.sq = 0.3;
            for (let i = 0; i < 4; i++)
              this.parts.push({
                x: t.x,
                y: this.GY,
                vx: (this.rand() - 0.5) * 180,
                vy: -90 - this.rand() * 110,
                g: 1100,
                r: 0,
                vr: 8,
                s: 4,
                c: CLOD,
                t: 0,
                life: 380,
              });
          } else {
            t.air = false;
            t.vx = 0;
            t.rot = 0;
            t.vr = 0;
            t.sq = 0.12;
            if (t.st === 'hurt') t.t = Math.max(t.t, t.stun - 260);
          }
        }
        for (const o of this.turnips)
          if (o !== t && !o.dead && !o.air && Math.abs(t.vx) > 240 && Math.abs(o.x - t.x) < 48 && t.z < 60 && o.st !== 'emerge') {
            o.vx = t.vx * 1.1;
            o.st = 'hurt';
            o.t = 0;
            o.stun = 520;
            o.sq = 0.32;
            o.sqv = 0;
            t.vx *= 0.72;
            snd.bonk();
          }
      } else {
        t.x += t.vx * s;
        t.vx *= Math.exp(-9 * s);
      }
      if (t.fin === 'fly') {
        if (t.z < -200 || t.x < -120 || t.x > this.W + 120) t.dead = 9e9;
        if (t.z <= 0 && t.vz < 0) t.dead = 9e9;
        continue;
      }
      if (t.fin === 'bury') {
        t.sink = lerp(t.sink, 54, 1 - Math.exp(-14 * s));
        t.sq *= 0.9;
        if (t.t > 900) t.dead = 9e9;
        continue;
      }
      if (t.fin === 'drop') {
        t.rot = lerp(t.rot, 1.5 * (t.dir || 1), 1 - Math.exp(-10 * s));
        if (t.t > 620) t.dead = 9e9;
        continue;
      }
      if (!t.air) t.x = clamp(t.x, 40, this.W - 40);
      if (t.st === 'emerge') {
        t.z = Math.min(0, -62 + t.t * 0.2);
        if (t.z >= 0) {
          t.st = 'hop';
          t.t = -220;
          t.sq = 0.2;
        }
      } else if (t.st === 'hurt') {
        if (t.drive > t.sink) t.sink = Math.min(t.drive, t.sink + s * 420);
        if (t.t > t.stun && !t.air) {
          t.drive = 0;
          t.sink = Math.max(0, t.sink - s * 150);
          if (t.sink <= 0) {
            t.st = 'hop';
            t.t = -160;
          }
        }
      } else if (t.st === 'hop') {
        const d = p.x - t.x,
          dir = Math.sign(d) || 1,
          stay = Math.abs(d) <= STAND || this.turnips.some(o => o !== t && !o.dead && (o.x - t.x) * dir > 0 && Math.abs(o.x - t.x) < GAP);
        if (t.t < 0) t.z = 0;
        else if (stay && t.t < 30) {
          t.t = 0;
          t.z = 0;
          t.wait += dt;
          if (t.wait > 1300 + (t.id % 4) * 420) {
            t.wait = 0;
            t.st = 'dare';
          }
        } // near enough: wait, and glare
        else {
          const c = t.t / 430;
          t.z = Math.sin(Math.min(1, c) * Math.PI) * 22;
          if (c < 1) {
            if (!stay) t.x += dir * s * 118;
          } else {
            t.z = 0;
            t.t = -150 - this.rand() * 130;
            t.sq = 0.13;
          }
        }
      } else if (t.st === 'dare') {
        t.sq = t.t < 220 ? lerp(t.sq, 0.2, 1 - Math.exp(-12 * s)) : t.sq;
        t.z = Math.sin(clamp((t.t - 220) / 240, 0, 1) * Math.PI) * 16;
        if (t.t > 460) {
          t.st = 'hop';
          t.z = 0;
          t.t = -300;
          t.sq = 0.12;
        }
      }
    }
    const L = this.turnips.filter(t => !t.fin && !t.air && t.st !== 'emerge');
    for (const t of L) {
      for (const o of L)
        if (o.id > t.id) {
          const d = o.x - t.x || 1,
            g = 62 - Math.abs(d);
          if (g > 0) {
            const m = Math.min(g / 2, s * 160) * Math.sign(d);
            o.x += m;
            t.x -= m;
          }
        }
      const d = t.x - p.x || 1,
        g = 56 - Math.abs(d);
      if (g > 0) t.x += Math.min(g, s * 260) * Math.sign(d);
    }
    this.turnips = this.turnips.filter(t => t.dead < 8e9);
    this.spawnT -= dt;
    if (this.spawnT <= 0 && this.turnips.filter(t => !t.fin).length < (this.W < 620 ? 2 : 3)) {
      const side = this.rand() < 0.62 ? p.face : -p.face;
      let x = p.x + side * (170 + this.rand() * 170);
      if (x < 60 || x > this.W - 60) x = p.x - side * (170 + this.rand() * 150);
      if (this.turnips.some(t => Math.abs(t.x - x) < 64)) {
        this.spawnT = 250;
        return;
      }
      this.spawn(clamp(x, 60, this.W - 60));
      snd.pop();
      this.spawnT = 650 + this.rand() * 800;
    }
  },

  /* ---------- drawing ---------- */
  ink(fill, path, ox = 1.8, oy = -1.8, lw = 3) {
    if (fill) {
      cx.save();
      cx.translate(ox, oy);
      cx.beginPath();
      path();
      cx.fillStyle = fill;
      cx.fill();
      cx.restore();
    }
    if (lw) {
      cx.beginPath();
      path();
      cx.lineWidth = lw;
      cx.strokeStyle = INK;
      cx.stroke();
    }
  },
  drawTurnip(t) {
    const fz = this.freeze > 0 && t.st === 'hurt' && t.t < 1,
      jit = fz ? (Math.floor(this.frozenFor / 24) % 2 ? 2.6 : -2.6) : 0,
      w = t.flash > 0;
    cx.save();
    cx.translate(t.x + jit, this.GY + 4 - t.z + t.sink * (1 - clamp(t.sq, 0, 0.8) * 0.82));
    if (t.air || t.fin === 'fly') {
      cx.translate(0, -30);
      cx.rotate(t.rot);
      cx.translate(0, 30);
    } else if (t.fin === 'drop') {
      cx.rotate(t.rot);
    }
    const q = clamp(t.sq, -0.35, 0.8);
    cx.scale(1 + q * 0.62, 1 - q * 0.82);
    const A = w ? '#fff' : null,
      bulb = () => {
        cx.moveTo(0, -56);
        cx.bezierCurveTo(31, -61, 43, -35, 30, -17);
        cx.bezierCurveTo(23, -6, 8, -4, 0, 5);
        cx.bezierCurveTo(-8, -4, -23, -6, -30, -17);
        cx.bezierCurveTo(-43, -35, -31, -61, 0, -56);
        cx.closePath();
      };
    cx.lineJoin = cx.lineCap = 'round';
    for (const [a, l] of [
      [-0.62, 34],
      [0.62, 34],
      [0, 42],
    ]) {
      cx.save();
      cx.translate(0, -54);
      cx.rotate(a + t.lean * 1.5 + Math.sin(this.time * 0.004 + t.id + a) * 0.05);
      this.ink(A || LEAF, () => {
        cx.moveTo(-2, 0);
        cx.bezierCurveTo(-13, -l * 0.35, -9, -l * 0.85, 0, -l);
        cx.bezierCurveTo(9, -l * 0.85, 13, -l * 0.35, 2, 0);
        cx.closePath();
      });
      cx.restore();
    }
    if (!t.fin || t.fin !== 'bury') {
      const ph = t.st === 'hop' && t.t > 0 ? Math.sin(t.t * 0.02) * 4 : 0;
      cx.strokeStyle = INK;
      cx.lineWidth = 5;
      cx.beginPath();
      cx.moveTo(-12, -8);
      cx.lineTo(-15 - ph, 2);
      cx.moveTo(12, -8);
      cx.lineTo(15 + ph, 2);
      cx.stroke();
    }
    this.ink(A || BONE, bulb, 1.8, -1.8, 0);
    cx.save();
    cx.translate(1.8, -1.8);
    cx.beginPath();
    bulb();
    cx.clip();
    if (!w) {
      cx.fillStyle = BEET;
      cx.beginPath();
      cx.moveTo(-50, -70);
      cx.lineTo(50, -70);
      cx.lineTo(50, -39);
      cx.quadraticCurveTo(25, -31, 10, -37);
      cx.quadraticCurveTo(-12, -43, -24, -35);
      cx.lineTo(-50, -39);
      cx.fill();
    }
    cx.restore();
    this.ink(null, bulb);
    const f = Math.sign(this.p.x - t.x) || 1,
      dz = (t.st === 'hurt' && (t.stun > 200 || fz)) || t.fin;
    cx.strokeStyle = INK;
    cx.fillStyle = INK;
    cx.lineWidth = 3;
    if (!w) {
      if (q > 0.3) {
        cx.translate(0, -22);
        cx.scale(1, Math.min(1.75, 0.75 / (1 - q * 0.82)));
        cx.translate(0, 22);
      }
      if (dz) {
        for (const ex of [-9, 9]) {
          cx.beginPath();
          cx.moveTo(ex - 4 + f * 3, -30);
          cx.lineTo(ex + 4 + f * 3, -22);
          cx.moveTo(ex + 4 + f * 3, -30);
          cx.lineTo(ex - 4 + f * 3, -22);
          cx.stroke();
        }
        cx.beginPath();
        cx.ellipse(f * 3, -14, 4, 5, 0, 0, 7);
        cx.fill();
      } else {
        for (const ex of [-9, 9]) {
          cx.beginPath();
          cx.arc(ex + f * 4, -25, 3, 0, 7);
          cx.fill();
          cx.beginPath();
          cx.moveTo(ex * 1.7 + f * 4, -35);
          cx.lineTo(ex * 0.35 + f * 4, -30);
          cx.stroke();
        }
        cx.beginPath();
        cx.moveTo(-6 + f * 4, -13);
        cx.quadraticCurveTo(f * 4, -17, 6 + f * 4, -13);
        cx.stroke();
      }
    }
    cx.restore();
  },
  drawPlayer() {
    const p = this.p,
      amp = clamp(p.wind / 200, 0.42, 1),
      R = Math.PI / 180;
    let a = -38,
      lean = 0,
      sy = 1,
      off = 0;
    const alt = p.alt,
      back = alt ? 128 : -60 - 62 * amp,
      press = clamp(feel.squash / 0.6, 0, 1) * 24,
      con = alt ? 106 : 100 + press,
      end = alt ? -28 : 112 + press * 0.7;
    if (p.st === 'wind') {
      const u = ease(clamp(p.t / Math.max(1, p.wind), 0, 1));
      a = lerp(alt ? 100 : -38, back, u);
      lean = -11 * amp * u;
      sy = 1 + 0.04 * u * amp;
    } else if (p.st === 'hit') {
      const u = clamp(p.t / 36, 0, 1);
      if (!p.struck) {
        a = lerp(back, con, u * u);
        lean = lerp(-11 * amp, 14, u);
      } else {
        const w = clamp((p.t - 36) / 40, 0, 1);
        a = lerp(con, end, w);
        lean = 15;
        sy = 0.94;
      }
    } else if (p.st === 'rec') {
      const u = clamp(p.t / p.rec, 0, 1),
        e = u < 0.35 ? 0 : ease((u - 0.35) / 0.65);
      a = lerp(end, -38, e);
      lean = lerp(15, 0, e);
      sy = lerp(0.95, 1, e);
    }
    const wk = Math.sin(p.walk * 2.4) * (Math.abs(p.vx) > 20 && p.st === 'idle' ? 1 : 0),
      bob = Math.abs(wk) * 2.5 + Math.sin(this.time * 0.004) * 0.8;
    cx.save();
    cx.translate(p.x + off, this.GY + 4);
    cx.scale(p.face, 1);
    cx.lineJoin = cx.lineCap = 'round';
    // boots
    for (const s of [-1, 1]) {
      const fx = s * 13 + wk * s * 11 + (p.st === 'hit' || p.st === 'rec' ? s * 8 : p.st === 'wind' ? s * 5 : 0),
        fy = wk * s > 0 ? -Math.abs(wk) * 5 : 0;
      this.ink(
        BONE,
        () => {
          cx.moveTo(fx - 8, fy - 32);
          cx.lineTo(fx + 8, fy - 32);
          cx.lineTo(fx + 8, fy - 13);
          cx.quadraticCurveTo(fx + 20, fy - 12, fx + 20, fy);
          cx.lineTo(fx - 8, fy);
          cx.closePath();
        },
        1,
        -1,
        3,
      );
      cx.fillStyle = INK;
      cx.fillRect(fx - 9, fy - 4, 30, 5);
    }
    cx.translate(0, -20 - bob);
    cx.rotate(lean * R);
    cx.scale(1 / Math.sqrt(sy), sy);
    cx.translate(0, 20);
    // coat
    const coat = () => {
      cx.moveTo(-15, -92);
      cx.quadraticCurveTo(0, -98, 15, -92);
      cx.bezierCurveTo(24, -70, 29, -44, 35, -24);
      cx.quadraticCurveTo(0, -14, -35, -24);
      cx.bezierCurveTo(-31, -46, -24, -72, -15, -92);
      cx.closePath();
    };
    this.ink(GOLD, coat, 2.2, -2);
    cx.save();
    cx.beginPath();
    coat();
    cx.clip();
    cx.fillStyle = '#D98A12';
    for (let y = -88; y < -16; y += 9)
      for (let x = -36 + (y % 2 ? 4 : 0); x < -6; x += 9) {
        cx.beginPath();
        cx.arc(x, y, 2.5 * clamp(-x / 30, 0.2, 1), 0, 7);
        cx.fill();
      }
    cx.restore();
    cx.fillStyle = INK;
    for (const y of [-76, -60, -44]) {
      cx.beginPath();
      cx.arc(13 + (y + 76) * 0.13, y, 2.6, 0, 7);
      cx.fill();
    }
    cx.lineWidth = 2.5;
    cx.strokeStyle = INK;
    cx.strokeRect(-14, -52, 15, 13);
    // head and scarf
    const ty = Math.sin(this.time * 0.006) * 2 - p.vx * 0.02 * p.face;
    this.ink(BONE, () => {
      cx.moveTo(-14, -101);
      cx.lineTo(-37 + ty, -96 - ty);
      cx.lineTo(-33 + ty, -85);
      cx.closePath();
    });
    this.ink(SKIN, () => cx.arc(6, -109, 18, 0, 7));
    this.ink(SKIN, () => cx.ellipse(25, -106, 8, 6.5, 0.15, 0, 7));
    cx.fillStyle = BEET;
    cx.globalAlpha = 0.75;
    cx.beginPath();
    cx.arc(11, -100, 4.6, 0, 7);
    cx.fill();
    cx.globalAlpha = 1;
    cx.fillStyle = INK;
    const wince = this.freeze > 0 || p.st === 'hit';
    cx.lineWidth = 3;
    if (wince) {
      cx.beginPath();
      cx.moveTo(11, -116);
      cx.lineTo(17, -112);
      cx.lineTo(11, -109);
      cx.stroke();
    } else {
      cx.beginPath();
      cx.arc(14, -112, 2.7, 0, 7);
      cx.fill();
    }
    cx.beginPath();
    cx.moveTo(9, -121);
    cx.lineTo(20, -117.5);
    cx.stroke();
    cx.beginPath();
    cx.moveTo(15, -97);
    cx.lineTo(21, -98.5);
    cx.stroke();
    const scarf = () => {
      cx.moveTo(17, -125);
      cx.bezierCurveTo(0, -138, -23, -126, -19, -103);
      cx.bezierCurveTo(-17, -92, -6, -87, 3, -89);
      cx.bezierCurveTo(-5, -98, -3, -114, 17, -125);
      cx.closePath();
    };
    this.ink(BONE, scarf);
    cx.save();
    cx.beginPath();
    scarf();
    cx.clip();
    cx.fillStyle = BEET;
    for (const [x, y] of [
      [-11, -118],
      [-1, -125],
      [9, -127],
      [-13, -105],
      [-5, -109],
      [-6, -95],
      [2, -116],
    ]) {
      cx.beginPath();
      cx.arc(x, y, 2.7, 0, 7);
      cx.fill();
    }
    cx.restore();
    // spade and arms
    const th = a * R,
      sx = 4,
      syy = -78,
      hl = lerp(20, 31, clamp((a + 40) / 120, 0, 1)),
      ha = lerp(a, 70, 0.45) * R,
      hx = sx + Math.sin(ha) * hl,
      hy = syy - Math.cos(ha) * hl,
      dx = Math.sin(th),
      dy = -Math.cos(th);
    const arm = (ox, oy, tx, ty2) => {
      cx.strokeStyle = INK;
      cx.lineWidth = 16;
      cx.beginPath();
      cx.moveTo(ox, oy);
      cx.lineTo(tx, ty2);
      cx.stroke();
      cx.strokeStyle = GOLD;
      cx.lineWidth = 10.5;
      cx.stroke();
    };
    arm(-8, -80, hx - dx * 13, hy - dy * 13);
    cx.save();
    cx.translate(hx, hy);
    cx.rotate(th);
    this.ink('#D9A05B', () => cx.roundRect(-3.2, -52, 6.4, 84, 3), 1.2, -1.2, 2.6);
    this.ink('#D9A05B', () => cx.roundRect(-10, 27, 20, 7, 3), 1.2, -1.2, 2.6);
    this.ink(STEEL, () => {
      cx.moveTo(-15, -50);
      cx.lineTo(15, -50);
      cx.lineTo(15.5, -70);
      cx.quadraticCurveTo(12, -88, 0, -94);
      cx.quadraticCurveTo(-12, -88, -15.5, -70);
      cx.closePath();
    });
    cx.strokeStyle = INK;
    cx.lineWidth = 2;
    cx.beginPath();
    cx.moveTo(0, -54);
    cx.lineTo(0, -78);
    cx.stroke();
    cx.restore();
    arm(sx, syy, hx + dx * 9, hy + dy * 9);
    for (const m of [9, -13]) this.ink(SKIN, () => cx.arc(hx + dx * m, hy + dy * m, 6.5, 0, 7), 0.6, -0.6, 2.4);
    // smear
    if (p.st === 'hit') {
      const from = (alt ? lerp(back, a, 0.35) : lerp(back, a, 0.45)) * R,
        to = th;
      cx.globalAlpha = 0.9;
      cx.fillStyle = BONE;
      cx.beginPath();
      const N = 10;
      for (let i = 0; i <= N; i++) {
        const b = lerp(from, to, i / N);
        cx.lineTo(hx * 0.9 + Math.sin(b) * 96, hy - Math.cos(b) * 96);
      }
      for (let i = N; i >= 0; i--) {
        const b = lerp(from, to, i / N),
          rr = 96 - 26 * (i / N);
        cx.lineTo(hx * 0.9 + Math.sin(b) * rr, hy - Math.cos(b) * rr);
      }
      cx.fill();
      cx.globalAlpha = 1;
    }
    cx.restore();
  },
  draw() {
    const k = this.k,
      c = this.cam;
    cx.setTransform(k, 0, 0, k, 0, 0);
    let ox = 0,
      oy = 0,
      rot = 0,
      z = 1;
    if (c.t < c.ms) {
      const u = c.t / c.ms,
        e = (1 - u) * (1 - u),
        w = Math.cos((c.t / 1000) * Math.PI * 2 * 13);
      ox = c.dir * c.px * e * w;
      oy = c.px * 0.62 * e * Math.cos((c.t / 1000) * Math.PI * 2 * 17);
      rot = c.dir * c.px * 0.0011 * e * w;
    }
    if (c.zt < 900) z = 1 + c.z * (c.zt <= c.fz ? 1 : Math.exp(-(c.zt - c.fz) / 110));
    if (z !== 1 || ox || oy) {
      cx.translate(c.ix + ox, c.iy + oy);
      cx.scale(z, z);
      cx.rotate(rot);
      cx.translate(-c.ix, -c.iy);
    }
    const M = this.M;
    cx.drawImage(this.bg, -M, -M, this.W + M * 2, this.H + M * 2);
    cx.fillStyle = 'rgba(5,28,30,.5)';
    for (const t of [...this.turnips, this.p]) {
      const h = t.z || 0;
      if (h < -20 || t.sink > 10) continue;
      const w = (t === this.p ? 40 : 32) * clamp(1 - h / 420, 0.4, 1);
      cx.beginPath();
      cx.ellipse(t.x, this.GY + 2, w, 5, 0, 0, 7);
      cx.fill();
    }
    for (const b of this.bursts) {
      cx.save();
      cx.translate(b.x, b.y);
      cx.rotate(b.a);
      const u = clamp(b.t / 40, 0, 1),
        r = b.r * lerp(0.6, 1, u);
      const star = R => {
        for (let i = 0; i < 18; i++) {
          const q = (i / 18) * Math.PI * 2,
            l = i % 2 ? R * 0.52 : R * (i % 4 ? 1 : 1.3);
          cx.lineTo(Math.cos(q) * l, Math.sin(q) * l);
        }
        cx.closePath();
      };
      this.ink('#fff', () => star(r), 0, 0, 3.5);
      this.ink(GOLD, () => star(r * 0.5), 0, 0, 0);
      cx.restore();
    }
    const front = t => t.air || (this.freeze > 0 && t.st === 'hurt' && t.t < 1); // while the hit is frozen, the face is the picture
    for (const t of this.turnips) if (!front(t)) this.drawTurnip(t);
    this.drawPlayer();
    for (const t of this.turnips) if (front(t)) this.drawTurnip(t);
    for (const q of this.parts) {
      if (q.wait > 0) continue;
      cx.save();
      cx.translate(q.x, q.y);
      cx.rotate(q.r);
      cx.fillStyle = q.c;
      const s = q.s * clamp((q.life - q.t) / 180, 0, 1);
      cx.beginPath();
      cx.moveTo(-s, -s * 0.6);
      cx.lineTo(s * 0.8, -s);
      cx.lineTo(s, s * 0.7);
      cx.lineTo(-s * 0.5, s);
      cx.closePath();
      cx.fill();
      cx.lineWidth = 1.4;
      cx.strokeStyle = INK;
      cx.stroke();
      cx.restore();
    }
    cx.drawImage(this.soil, -M, -M, this.W + M * 2, this.H + M * 2);
  },
};

let paused = false;
takes.moment(() => G.moment());
takes.pause(on => {
  paused = on;
  G.keys = {};
  G.ptr = null;
});
G.resize();
G.moment();
addEventListener('resize', () => G.resize());
const MOVE = { KeyA: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right' };
addEventListener('keydown', e => {
  snd.wake();
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (MOVE[e.code]) {
    G.keys[MOVE[e.code]] = true;
    e.preventDefault();
  }
  if ((e.code === 'KeyJ' || e.code === 'Space') && e.target.id !== 'sound') {
    e.preventDefault();
    if (!e.repeat) G.swing(G.keys.left ? -1 : G.keys.right ? 1 : 0);
  }
});
addEventListener('keyup', e => {
  if (MOVE[e.code]) G.keys[MOVE[e.code]] = false;
});
addEventListener('blur', () => {
  G.keys = {};
  G.ptr = null;
});
cv.addEventListener('pointerdown', e => {
  snd.wake();
  const x = (e.clientX / innerWidth) * G.W;
  G.ptr = { x, at: performance.now() };
  G.swing(x < G.p.x ? -1 : 1);
});
cv.addEventListener('pointermove', e => {
  if (G.ptr) G.ptr.x = (e.clientX / innerWidth) * G.W;
});
for (const n of ['pointerup', 'pointercancel'])
  addEventListener(n, () => {
    G.ptr = null;
  });
document.getElementById('sound').onclick = e => {
  snd.wake();
  snd.on = !snd.on;
  e.target.textContent = snd.on ? 'Sound on' : 'Sound off';
  cv.focus();
};
let padHit = false;
function gamePad() {
  const g = [...(navigator.getGamepads?.() || [])].find(Boolean);
  G.padMove = 0;
  if (!g || takes.busy) return;
  const x = g.axes[0] || 0;
  if (Math.abs(x) > 0.3) G.padMove = Math.sign(x);
  const b = g.buttons[2]?.pressed || g.buttons[0]?.pressed;
  if (b && !padHit) {
    snd.wake();
    G.swing(G.padMove);
  }
  padHit = b;
}
let last = performance.now();
function loop(now) {
  const dt = Math.min(40, now - last);
  last = now;
  gamePad();
  if (!paused) G.update(dt);
  G.draw();
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
cv.focus();
