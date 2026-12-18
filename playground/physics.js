// Metres, seconds, +Y up. The scene, preview and exported measurements all step this model.
const Motion = (() => {
  'use strict';
  const dt = 1 / 120;
  const platforms = [
    [-1, 12.8, 0], [15, 21, 1], [22.7, 27, 2.3], [28, 37, 0],
    [39, 45, 1.2], [46.5, 55, 0], [51, 54, 2], [34.5, 36.5, 2.5]
  ];
  const targets = [[9.9,0], [18,1], [31,0], [49,0]];
  const mainCount = 6;
  // Each slider specifies its unit, inclusive range, step, default and player-facing hint.
  const groups = {
    Jump: {
      lift: ['Jump speed', 'm/s', 6, 14, 0.5, 11, 'How fast you leave the ground.'],
      gravity: ['Gravity', 'm/s²', 16, 50, 1, 26, 'Higher values pull you down sooner.'],
      fall: ['Fall speed', '×', 1, 3, 0.1, 1.8, 'Extra gravity on the way down.'],
      cut: ['Short hop', '%', 0, 85, 5, 25, 'Upward speed lost when you release jump.'],
      hang: ['Apex hang', '%', 0, 80, 5, 10, 'Less gravity near the top of the arc.'],
      coyote: ['Coyote time', 'ms', 0, 240, 10, 90, 'Time to jump after leaving a ledge.'],
      buffer: ['Jump buffer', 'ms', 0, 240, 10, 100, 'Remember a tap just before touchdown.']
    },
    Move: {
      speed: ['Run speed', 'm/s', 3, 10, 0.5, 7, 'Maximum speed on level ground.'],
      accel: ['Acceleration', 'm/s²', 10, 100, 5, 55, 'How quickly you reach full speed.'],
      brake: ['Stopping power', 'm/s²', 5, 100, 5, 65, 'Higher values mean less sliding.'],
      air: ['Air control', '%', 0, 100, 5, 65, 'Steering strength while airborne.']
    },
    Land: {
      slow: ['Slow jump braking', 'm/s²', 0, 20, 1, 4, 'Below 5 m/s at takeoff. Zero keeps speed.'],
      fast: ['Fast jump braking', 'm/s²', 0, 20, 1, 10, 'At or above 5 m/s at takeoff.'],
      low: ['Low jump recovery', 'ms', 0, 300, 10, 80, 'Applies below 1.5 m of rise.'],
      high: ['High jump recovery', 'ms', 0, 400, 10, 160, 'Applies from 1.5 m of rise.'],
      bend: ['Knee bend', '%', 0, 55, 5, 35, 'Pose depth. No change to velocity.'],
      blend: ['Blend time', 'ms', 0, 150, 5, 70, 'Ease into the landing pose.']
    },
    Camera: {
      follow: ['Follow lag', 'ms', 0, 600, 20, 160, 'Ease into forward camera movement.'],
      look: ['Lookahead', 'm', 0, 4, 0.25, 2, 'Show more ground in front of you.'],
      vertical: ['Vertical follow', '%', 0, 100, 5, 50, 'How much the view rises with a jump.'],
      shake: ['Impact shake', 'px', 0, 8, 1, 2, 'A quick jolt on a confirmed strike.']
    },
    Hit: {
      reach: ['Sword reach', 'm', 1, 3.5, 0.1, 2, 'How close you need to be.'],
      startup: ['Wind-up', 'ms', 0, 300, 10, 60, 'Delay before a swing can connect.'],
      stop: ['Hitstop', 'ms', 0, 200, 10, 70, 'Freeze motion on contact. Misses stay smooth.'],
      push: ['Knockback', 'm', 0, 2, 0.1, 0.8, 'How far the dummy recoils.'],
      cooldown: ['Recovery', 'ms', 0, 500, 10, 180, 'Wait after the swing before striking again.']
    }
  };
  const fields = Object.assign({}, ...Object.values(groups));
  const defaults = Object.fromEntries(Object.entries(fields).map(([k, s]) => [k, s[5]]));
  const presets = [
    {name:'Heavy', hint:'Strong gravity', color:'#ffb47e', values:{lift:11, gravity:42, fall:1, cut:0, hang:0}},
    {name:'Quick fall', hint:'Snappy descent', color:'#bea5ff', values:{lift:11, gravity:26, fall:1.8, cut:25, hang:10}},
    {name:'Short hop', hint:'Tap low, hold high', color:'#72e2c3', values:{lift:11, gravity:26, fall:1.3, cut:75, hang:0}},
    {name:'Floaty', hint:'Hang at the top', color:'#8ecbff', values:{lift:11, gravity:22, fall:1, cut:0, hang:75}}
  ];
  function sanitize(raw) {
    const c = {...defaults};
    for (const [key, [, , min, max, step]] of Object.entries(fields)) {
      const n = raw?.[key];
      if (Number.isFinite(n) && n >= min && n <= max)
        c[key] = +((min + Math.round((n - min) / step) * step).toFixed(2));
    }
    return c;
  }
  function initial() {
    return {active:'A', A:{...defaults}, B:{...defaults, ...presets[3].values}, trail:true};
  }
  function restore(raw) {
    const start = initial();
    if (!raw || typeof raw !== 'object') return start;
    for (const slot of ['A','B']) if (raw[slot]) start[slot] = sanitize(raw[slot]);
    start.active = raw.active === 'B' ? 'B' : 'A';
    start.trail = raw.trail !== false;
    return start;
  }
  function create() {
    return {x:4.25, y:0, vx:0, vy:0, face:1, floor:0, grace:0, queue:0, jump:null,
      landing:null, strike:null, freeze:0, hit:null, time:0, camera:0, cameraY:0,
      events:[], stride:0, stats:null};
  }
  const approach = (x, goal, amount) => x + Math.sign(goal - x) * Math.min(Math.abs(goal - x), amount);
  function launch(p, c, time) {
    p.jump = {speed:Math.abs(p.vx), y:p.y, peak:0, time, cut:false};
    p.vy = c.lift;
    p.floor = null;
    p.queue = p.grace = 0;
    p.landing = null;
    p.events.push('jump');
  }
  function recovery(c, speed, height) {
    const high = height >= 1.5;
    return {duration:(high ? c.high : c.low) / 1000, rate:speed >= 5 ? c.fast : c.slow,
      high, fast:speed >= 5, elapsed:0};
  }
  function pose(p, c) {
    const a = p.landing;
    if (!a || !a.duration) return 0;
    const blend = Math.min(c.blend / 1000, a.duration * .75);
    const weight = a.elapsed < blend ? a.elapsed / blend : (a.duration - a.elapsed) / (a.duration - blend);
    return Math.max(0, weight) * c.bend / 100 * (a.high ? 1 : .55);
  }
  function attack(p, c, input) {
    if (input.strike && !p.strike)
      p.strike = {age:0, facing:p.face, hit:false};
    const a = p.strike;
    if (!a) return;
    const active = a.age - c.startup / 1000;
    if (active >= 0 && active < .125 && !a.hit) {
      const index = targets.findIndex(([x, y], i) => {
        const distance = (x + offset(p, i) - p.x) * a.facing;
        return distance >= -.15 && distance <= c.reach && Math.abs(p.y - y) < 1.2;
      });
      if (index !== -1) {
        a.hit = true;
        p.freeze = Math.ceil(c.stop / (1000 * dt));
        p.hit = {index, age:0, dir:a.facing, push:c.push};
        p.events.push('hit');
      }
    }
    a.age += dt;
    if (active >= .125 + c.cooldown / 1000) p.strike = null;
  }
  function offset(p, i) {
    const h = p.hit;
    return h?.index === i ? h.dir * h.push * Math.sin(Math.PI * Math.min(1, h.age / .5) ** .6) : 0;
  }
  function step(p, c, input = {}, ground = platforms) {
    p.events.length = 0;
    if (input.press) p.queue = c.buffer / 1000;
    if (p.freeze > 0) {
      p.freeze--;
      return;
    }
    if (p.hit && (p.hit.age += dt) > .5) p.hit = null;
    const dir = input.dir || 0;
    if (dir) p.face = dir;
    attack(p, c, input);
    if (p.freeze > 0) {
      p.freeze--; // Contact itself counts as the first frozen frame.
      return;
    }
    if ((input.press || p.queue > 1e-9) && (p.floor !== null || p.grace > 1e-9)) {
      launch(p, c, p.time);
    }
    p.time += dt;
    const target = dir * c.speed;
    const landing = p.landing;
    if (landing && landing.rate > 0) {
      const loss = landing.rate * Math.min(dt, landing.duration - landing.elapsed);
      p.vx = approach(p.vx, 0, loss);
      if (dir && p.vx * dir < 0) p.vx = -p.vx;
    } else if (p.floor !== null || dir) {
      const drive = (dir ? c.accel : c.brake) * (p.floor !== null ? 1 : c.air / 100);
      p.vx = approach(p.vx, target, drive * dt);
    }
    if (landing && (landing.elapsed += dt) >= landing.duration - 1e-9) {
      p.landing = null;
      p.stats.exit = Math.abs(p.vx);
      p.events.push('recovered');
    }
    if (p.jump && !input.held && !p.jump.cut && p.vy > 0) {
      p.vy *= 1 - c.cut / 100;
      p.jump.cut = true;
    }
    p.x += p.vx * dt;
    if (ground === platforms && (p.x < .45 || p.x > 54.55)) {
      p.x = Math.max(.45, Math.min(54.55, p.x));
      p.vx = 0;
    }
    if (p.floor !== null) {
      const [left, right] = ground[p.floor];
      if (p.x < left || p.x > right) {
        p.floor = null;
        p.landing = null;
        p.grace = c.coyote / 1000;
      } else p.stride += p.vx * dt;
    }
    if (p.floor === null) {
      const g = c.gravity * (p.vy < 0 ? c.fall : 1) * (Math.abs(p.vy) < 2 ? 1 - c.hang / 100 : 1);
      p.vy -= g * dt;
      const nextY = p.y + p.vy * dt;
      if (p.jump) p.jump.peak = Math.max(p.jump.peak, nextY - p.jump.y);
      let floor = null;
      if (p.vy <= 0) ground.forEach(([left, right, y], i) => {
        if (p.x >= left && p.x <= right && p.y >= y && nextY <= y &&
          (floor === null || y > ground[floor][2])) floor = i;
      });
      if (floor === null) p.y = nextY;
      else {
        p.y = ground[floor][2];
        p.floor = floor;
        p.vy = p.grace = 0;
        const jump = p.jump;
        p.jump = null;
        if (!jump) p.stats = null;
        if (jump) {
          p.stats = {peak:jump.peak, time:p.time - jump.time, speed:jump.speed,
            contact:Math.abs(p.vx), exit:Math.abs(p.vx), buffered:p.queue>1e-9};
          if (p.queue <= 1e-9) {
            const r = recovery(c, jump.speed, jump.peak);
            p.landing = r.duration ? r : null;
          }
        }
        p.events.push('land');
        if (p.queue > 1e-9) {
          launch(p, c, p.time);
        }
      }
    }
    p.grace = Math.max(0, p.grace - dt);
    p.queue = Math.max(0, p.queue - dt);
    // A long follow lag or abrupt turn must never carry the player out of view.
    const aim = Math.max(0, Math.min(35, p.x - 9 + p.face * c.look));
    const factor = c.follow ? 1 - Math.exp(-dt * 1000 / c.follow) : 1;
    p.camera += (aim - p.camera) * factor;
    p.camera = Math.min(Math.max(0,p.x - 1.5), Math.max(p.x - 18.5, p.camera));
    p.cameraY += (Math.max(0, p.y - .4) * c.vertical / 100 - p.cameraY) * factor;
    p.cameraY = Math.min(Math.max(0,p.y + 1.5), Math.max(p.y - 6, p.cameraY));
    if (p.y < -4) {
      Object.assign(p, create());
      p.events.push('respawn');
    }
  }
  // Flat runway for fair comparisons. Both players start at their configured run speed.
  function trace(c, tap = false) {
    const p = create(), runway = [[-100, 100, 0]], frames = [];
    p.x = 0;
    p.vx = c.speed;
    let contact = null;
    for (let i = 0; i < 600; i++) {
      frames.push({x:p.x, y:p.y, vx:p.vx, vy:p.vy, stride:p.stride, bend:pose(p,c)});
      if (contact !== null && !p.landing) break;
      step(p, c, {press:i === 0, held:!tap || i < 12, dir:1}, runway);
      if (p.stats && contact === null) contact = p.x;
    }
    return {...p.stats, frames, distance:contact, exit:Math.abs(p.vx)};
  }
  return {dt, groups, fields, defaults, presets, sanitize, initial, restore, create, step, trace,
    recovery, pose, offset, platforms, targets, mainCount};
})();
if (typeof module !== 'undefined') module.exports = Motion;
