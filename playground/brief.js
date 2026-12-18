function buildBrief(config, name) {
  const model = typeof module !== 'undefined' ? require('./physics.js') : Motion;
  const c = config;
  const measure = tap => {
    const t = model.trace(c, tap);
    return `${tap ? 'Tap for 100 ms' : 'Hold jump'}: peak ${t.peak.toFixed(2)} m, airtime ${t.time.toFixed(3)} s, travel ${t.distance.toFixed(2)} m, speed after recovery ${t.exit.toFixed(2)} m/s.`;
  };
  const lines = [
    '# Motion Lab · ' + name, '',
    'Use these settings as a design target. Check the existing controller, animation, input and camera before editing. Adapt units to the engine. Keep unrelated actions, health and damage unchanged.',
    '', '## Selected tuning'
  ];
  for (const [group, fields] of Object.entries(model.groups)) {
    lines.push('', '### ' + group);
    for (const [k, [label,unit]] of Object.entries(fields)) lines.push('- ' + label + ': ' + c[k] + ' ' + unit);
  }
  lines.push('','## Rules and exceptions',
    '- Ground movement accelerates toward run speed. Use stopping power when released. In air, steer at acceleration times air control and coast without input.',
    '- Set upward speed at takeoff. Releasing jump removes the short hop percentage of remaining upward speed once. Multiply downward gravity by the fall speed factor. Within 2 m/s of the apex, reduce gravity on both sides by the apex hang percentage.',
    '- Allow a late ledge jump within coyote time. Consume an early press once on landing within the jump buffer, even if released. Buffered jumps skip recovery.',
    '- For ordinary jumps, choose slow or fast braking using horizontal takeoff speed (fast from 5 m/s). Choose low or high duration using peak rise (high from 1.5 m). Ignore walk-off falls. Do not add penalties to special moves.',
    '- During nonzero braking replace ground drive, reduce current horizontal speed by rate × elapsed seconds and clamp at zero. Keep steering and new jumps available. Zero rate leaves normal drive intact. Cancel on jumping, losing support or respawning.',
    '- Blend into an in-place knee bend over the lesser of blend time and 75% of recovery, then ease out. Low jumps use 55% of the chosen bend. Never apply the brake twice.',
    '- Camera uses exponential follow lag, facing-based lookahead and vertical follow above 0.4 m. Shake is in 480 × 270 reference pixels, on contact only. Respect reduced motion.',
    '- After wind-up, check a forward strike for 125 ms. Hit once per swing. Only a hit triggers hitstop and dummy knockback. Recovery delays the next swing.',
    '', '## Reference checks',
    'Simulated on a flat runway at full run speed, holding forward, with a 120 Hz fixed step. These are playground measurements, not results from the target project.',
    '- ' + measure(false), '- ' + measure(true),
    '- Check just below and at both landing thresholds. Test early jump priority and an ordinary walk off a ledge. A missed swing should cause no freeze or shake.',
    '', '## Game Dev Translator lookup IDs',
    'air-control, variable-jump-height, apex-gravity, coyote-time, jump-buffering, landing-recovery, animation-blending, camera-damping, camera-lookahead, hitstop, knockback'
  );
  return lines.join('\n');
}
if (typeof module !== 'undefined') module.exports = buildBrief;
