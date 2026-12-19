"""Arcade aircraft, space, boating and navigation rules.

Game approximations only. Use finite values at game scale, nonnegative whole
counts and durations (seconds unless named), flags 0 or 1 and fractions in
[0, 1]. Feed state outputs back each step. Cases end in expected results.
"""

from ._rounding import boundary

RULES = [
    # Aircraft
    ("aircraft", "banked-turn-flight", "bank_rad lift_mps2 speed_mps",
     "lateral = lift_mps2 * sin(bank_rad); lateral / speed_mps if speed_mps > 0 else 0",
     "Heading change rad/s from tilted lift with nonnegative lift acceleration and airspeed, "
     "zero while parked.",
     "Raise lift budget for tighter turns.",
     [(0, 10, 5, 0), (1.570796327, 10, 5, 2), (-1.570796327, 10, 0, 0)]),
    ("aircraft", "aerodynamic-stall", "attack_rad critical_rad decay_rad",
     "angle = abs(attack_rad); excess = max(0, angle - critical_rad); exp(-excess / decay_rad) "
     "if decay_rad > 0 else (1 if excess == 0 else 0)",
     "Lift retained fraction for nonnegative critical angle and decay span, zero span gives "
     "abrupt stall.",
     "Increase span for forgiving recovery.",
     [(0.5, 0.5, 0, 1), (1, 0.5, 0.5, 0.3678794412), (1, 0.5, 0, 0)]),
    ("aircraft", "flight-assist", "roll_rad roll_rate stick level_gain damping",
     "correction = roll_rad * level_gain + roll_rate * damping; max(-1, min(1, stick - "
     "correction * (1 - stick * stick)))",
     "Roll command in [-1,1] for stick in that range, signed rad/s and nonnegative leveling "
     "per radian and damping per rad/s.",
     "Raise damping to reduce rocking.",
     [(1, 0, 0, 0.5, 1, -0.5), (1, 1, 1, 2, 2, 1), (0, -2, 0, 1, 1, 1)]),
    ("aircraft", "hover-physics", "gap_m goal_m climb_mps gravity spring damping max_lift",
     "lift = gravity + (goal_m - gap_m) * spring - climb_mps * damping; min(max_lift, max(0, "
     "lift)) - gravity",
     "Net vertical m/s squared for nonnegative gaps, gravity and lift cap in m/s squared, "
     "spring per second squared and damping per second.",
     "Add lift headroom to recover from dips.",
     [(2, 2, 0, 10, 2, 1, 12, 0), (0, 2, 0, 10, 2, 1, 12, 2), (2, 2, 12, 10, 2, 1, 12, -10)]),
    ("aircraft", "angle-of-attack", "pitch_rad forward_mps climb_mps",
     "path = atan2(climb_mps, forward_mps) if forward_mps > 0 or abs(climb_mps) > 0 else "
     "pitch_rad; pitch_rad - path",
     "Incidence radians for nonnegative forward airspeed and nose up positive pitch within "
     "quarter turn of level, zero at rest.",
     "Add wing incidence to pitch for cambered craft.",
     [(0, 2, 2, -0.7853981634), (0.5, 0, 0, 0), (0.5, 4, 0, 0.5)]),
    ("aircraft", "wing-lift", "density speed_mps area_m2 coefficient",
     "pressure = 0.5 * density * speed_mps * speed_mps; pressure * area_m2 * coefficient",
     "Signed lift N at nonnegative density kg per cubic meter, airspeed and area using a "
     "supplied lift coefficient.",
     "Reduce area for heavier handling.",
     [(1, 4, 2, 1, 16), (1, 4, 2, -0.5, -8), (0, 4, 2, 1, 0)]),
    ("aircraft", "induced-drag", "lift_n pressure_pa span_m efficiency",
     "scale = 3.141592653589793 * pressure_pa * span_m * span_m * efficiency; lift_n * lift_n "
     "/ scale if scale > 0 else 0",
     "Approximate induced drag N for nonnegative dynamic pressure, span and positive "
     "efficiency fraction, zero scale disables.",
     "Increase span for efficient gliders.",
     [(3.141592654, 1, 1, 1, 3.141592654), (0, 1, 2, 1, 0), (2, 0, 1, 1, 0)]),
    ("aircraft", "air-density", "altitude_m sea_density scale_m",
     "sea_density * exp(-max(0, altitude_m) / scale_m) if scale_m > 0 else sea_density",
     "Density kg per cubic meter with nonnegative reference density and scale height, clamped "
     "below sea level and uniform at zero scale.",
     "Reduce scale for a lower flight ceiling.",
     [(-1, 1, 10, 1), (10, 1, 10, 0.3678794412), (5, 2, 0, 2)]),
    ("aircraft", "ground-effect", "clearance_m span_m",
     "ratio = 4 * clearance_m / span_m if span_m > 0 else 0; ratio * ratio / (1 + ratio * "
     "ratio) if span_m > 0 else 1",
     "Arcade induced drag multiplier for nonnegative wing clearance and span, zero span "
     "disables.",
     "Increase effective span for longer landing float.",
     [(0, 4, 0), (1, 4, 0.5), (2, 0, 1)]),
    ("aircraft", "flap-deployment", "setting target speed_mps limit_mps extend_s retract_s dt",
     "goal = target if speed_mps <= limit_mps else 0; duration = extend_s if goal > setting "
     "else retract_s; step = min(1, dt / duration) if duration > 0 else 1; max(setting - step, "
     "min(setting + step, goal))",
     "Next flap fraction for target fraction and nonnegative speeds and full stroke times, "
     "immediate at zero duration.",
     "Lengthen extension to reward early setup.",
     [(0, 1, 5, 5, 4, 1, 1, 0.25), (1, 1, 6, 5, 4, 2, 1, 0.5), (0, 1, 0, 5, 0, 1, 0, 1)]),
    ("aircraft", "control-authority", "speed_mps reference_mps propwash",
     "ratio = min(1, speed_mps / reference_mps) if reference_mps > 0 else 1; propwash + (1 - "
     "propwash) * ratio * ratio",
     "Control effectiveness fraction for nonnegative speeds and propwash floor fraction, zero "
     "reference gives full authority.",
     "Raise floor for low speed tricks.",
     [(0, 10, 0.25, 0.25), (5, 10, 0, 0.25), (10, 10, 0, 1)]),
    ("aircraft", "elevator-trim", "elevator trim gain_rad limit_rad",
     "command = elevator + trim * (1 - abs(elevator)); max(-limit_rad, min(limit_rad, command "
     "* gain_rad))",
     "Elevator radians for input and trim in [-1,1] and nonnegative throw and stop angles.",
     "Reduce throw to simplify fine pitch adjustments.",
     [(0, 0.5, 1, 1, 0.5), (-1, 1, 1, 1, -1), (1, 0, 2, 1, 1)]),
    ("aircraft", "adverse-yaw", "left_drag_n right_drag_n span_m rudder_nm",
     "imbalance = right_drag_n - left_drag_n; rudder_nm + imbalance * span_m * 0.25",
     "Right positive yaw torque Nm assuming nonnegative half wing drag forces at quarter span "
     "and nonnegative full span.",
     "Increase rudder torque for quicker coordination.",
     [(2, 4, 8, 0, 4), (4, 2, 8, 1, -3), (2, 2, 4, 0, 0)]),
    ("aircraft", "glide-range", "height_m reserve_m air_mps sink_mps headwind_mps",
     "time = max(0, height_m - reserve_m) / sink_mps if sink_mps > 0 else 0; time * max(0, "
     "air_mps - headwind_mps)",
     "Horizontal glide m for nonnegative clearance, reserve, forward airspeed and sink, signed "
     "headwind and zero for no descent.",
     "Add reserve for conservative NPC approach cues.",
     [(10, 2, 5, 2, 1, 16), (10, 2, 5, 0, 1, 0), (10, 2, 5, 2, -1, 24)]),
    ("aircraft", "thermal-column", "offset_m radius_m peak_mps rim_sink_mps",
     "u = abs(offset_m) / radius_m if radius_m > 0 else 2; peak_mps * (1 - u * u) if u <= 1 "
     "else -rim_sink_mps * max(0, 1 - abs(2 * u - 3))",
     "Vertical air m/s for nonnegative radius, updraft and sink magnitudes, downdraft ring "
     "extends to double radius.",
     "Widen column for easier soaring.",
     [(0, 4, 8, 2, 8), (4, 4, 8, 2, 0), (6, 4, 8, 2, -2)]),
    ("aircraft", "rotor-lift", "rpm nominal_rpm collective max_n",
     "ratio = min(1, rpm / nominal_rpm) if nominal_rpm > 0 else 0; max_n * collective * ratio "
     "* ratio",
     "Rotor lift N at collective fraction and nonnegative RPM and lift limit, zero nominal RPM "
     "disables.",
     "Lower max lift for slower climbs.",
     [(0, 4, 1, 8, 0), (2, 4, 1, 8, 2), (5, 4, 0.5, 8, 4)]),
    ("aircraft", "autorotation", "rpm descent_mps collective gain loss_per_s dt",
     "drive = max(0, descent_mps) * gain * (1 - collective); max(0, rpm + (drive - loss_per_s "
     "* (1 + collective)) * dt)",
     "Next nonnegative rotor RPM from positive downward speed, nonnegative RPM, gain RPM per "
     "meter, loss and collective fraction.",
     "Raise loss to shorten unpowered recovery time.",
     [(10, 4, 0, 2, 1, 1, 17), (10, 4, 1, 2, 1, 1, 8), (0, -2, 0, 1, 1, 1, 0)]),
    ("aircraft", "rotor-disc-tilt", "forward side limit_rad",
     "length = sqrt(forward * forward + side * side); limit_rad * forward / max(1, length)",
     "Pitch radians from cyclic axes in [-1,1] sharing a nonnegative tilt limit.",
     "Lower limit to keep more vertical lift.",
     [(0, 0, 1, 0), (1, 1, 1, 0.7071067812), (-0.5, 0, 1, -0.5)]),
    ("aircraft", "translational-lift", "speed_mps onset_mps full_mps bonus",
     "span = full_mps - onset_mps; u = min(1, max(0, (speed_mps - onset_mps) / span)) if span "
     "> 0 else (1 if speed_mps >= full_mps else 0); 1 + bonus * u * (2 - u)",
     "Rotor thrust multiplier with nonnegative speeds, ordered onset and full speeds and bonus "
     "fraction, equal thresholds give a step.",
     "Move onset higher to prolong hover handling.",
     [(2, 2, 6, 1, 1), (4, 2, 6, 1, 1.75), (6, 2, 6, 1, 2)]),
    ("aircraft", "jet-spool", "rpm_fraction throttle idle_fraction response_s dt",
     "goal = idle_fraction + throttle * (1 - idle_fraction); (rpm_fraction * response_s + goal "
     "* dt) / (response_s + dt) if response_s + dt > 0 else rpm_fraction",
     "Next engine speed fraction with throttle fraction and nonnegative lag seconds using an "
     "implicit response step.",
     "Increase lag for heavier engines.",
     [(0, 1, 0, 2, 2, 0.5), (1, 0, 0.25, 0, 1, 0.25), (1, 0, 0, 0, 0, 1)]),
    ("aircraft", "afterburner", "heat throttle threshold fuel_s dt heat_rate",
     "burn = min(dt, fuel_s); available = (1 - heat) / heat_rate if heat_rate > 0 else burn; "
     "min(burn, available) if throttle >= threshold else 0",
     "Boost seconds allowed for heat, throttle and threshold fractions, nonnegative reserve "
     "and heat fraction per second.",
     "Raise heat rate for shorter bursts.",
     [(0, 1, 1, 3, 5, 0, 3), (0.5, 1, 1, 4, 2, 0.5, 1), (0, 0, 1, 4, 2, 0, 0)]),
    ("aircraft", "mach-buffet", "mach center width amplitude",
     "delta = abs(mach - center); u = delta / width if width > 0 else 1; amplitude * max(0, 1 "
     "- u * u) if u < 1 else 0",
     "Shake amplitude fraction inside a nonnegative Mach band with nonnegative Mach number and "
     "center and fractional peak, zero width disables.",
     "Narrow band for a brief transition cue.",
     [(1, 1, 0.5, 1, 1), (1.25, 1, 0.5, 1, 0.75), (1.5, 1, 0.5, 1, 0)]),
    ("aircraft", "wing-icing", "ice cloud temperature_c freeze_c accumulation melt dt",
     "rate = cloud * accumulation if temperature_c < freeze_c else -melt * (temperature_c - "
     "freeze_c); min(1, max(0, ice + rate * dt))",
     "Next ice fraction for cloud fraction, nonnegative accumulation per second and melt per "
     "degree second.",
     "Raise melt to speed recovery in warmer zones.",
     [(0, 0.5, -1, 0, 0.5, 1, 2, 0.5), (1, 0, 2, 0, 1, 1, 1, 0), (1, 1, 0, 0, 1, 1, 1, 1)]),
    ("aircraft", "load-factor", "lift_n mass_kg gravity",
     "weight = mass_kg * gravity; lift_n / weight if weight > 0 else 0",
     "Signed apparent load in g from wing force with nonnegative mass and gravity m/s squared, "
     "zero for weightless mode.",
     "Use a lower warning threshold for delicate cargo.",
     [(20, 1, 10, 2), (-10, 1, 10, -1), (10, 0, 10, 0)]),
    ("aircraft", "aerobatic-loop", "accumulated_rad delta_rad direction gate",
     "progress = max(0, accumulated_rad + direction * delta_rad); min(progress, "
     "6.283185307179586) if gate == 1 else 0",
     "Loop progress radians for nonnegative prior progress, unwrapped step, direction +1 or -1 "
     "and alignment flag.",
     "Narrow alignment gate for precision loops.",
     [(1, -2, 1, 1, 0), (5, -2, -1, 1, 6.2831853072), (1, 2, 1, 1, 3)]),
    ("aircraft", "runway-alignment", "cross_m heading_rad distance_m half_width_m",
     "offset = cross_m * cos(heading_rad) + distance_m * sin(heading_rad); half_width_m * "
     "cos(heading_rad) - abs(offset)",
     "Projected runway margin m normal to travel with right positive displacement and heading "
     "within quarter turn, nonnegative range and width.",
     "Shrink width to require accurate approaches.",
     [(1, 0, 10, 4, 3), (4, 0, 10, 4, 0), (0, 1.570796327, 10, 4, -10)]),
    ("aircraft", "flare-cue", "height_m sink_mps response_s cushion_m",
     "1 if sink_mps > 0 and height_m <= cushion_m + sink_mps * response_s else 0",
     "Landing cue flag for nonnegative altitude, cushion and delay with downward positive "
     "sink.",
     "Increase delay allowance for novice prompts.",
     [(5, 2, 2, 1, 1), (6, 2, 2, 1, 0), (0, 0, 2, 1, 0)]),
    ("aircraft", "touchdown-score", "sink_mps side_mps sink_scale side_scale",
     "vertical = max(0, sink_mps) / sink_scale if sink_scale > 0 else 0; lateral = side_mps / "
     "side_scale if side_scale > 0 else 0; 100 / (1 + vertical * vertical + lateral * lateral)",
     "Landing points for downward positive speed and signed lateral m/s with nonnegative speed "
     "scales, zero ignores that axis.",
     "Lower side scale to reward straight landings.",
     [(0, 0, 1, 1, 100), (2, 0, 2, 1, 50), (0, -2, 1, 1, 20)]),
    ("aircraft", "propeller-advance", "pitch_m rpm forward_mps slip",
     "ideal = pitch_m * rpm / 60; ideal * (1 - slip) - forward_mps",
     "Signed excess propeller advance m/s for nonnegative pitch per revolution, RPM and slip "
     "fraction.",
     "Increase pitch for a higher nominal cruise speed.",
     [(2, 60, 1, 0, 1), (2, 60, 1, 0.5, 0), (2, 0, 2, 0, -2)]),
    ("aircraft", "airbrake-extension", "command pressure_pa area_m2 actuator_n",
     "load = pressure_pa * area_m2; min(command, actuator_n / load) if load > 0 else command",
     "Allowed extension fraction at command fraction with nonnegative pressure, panel area and "
     "actuator force.",
     "Raise actuator force to permit full extension during fast dives.",
     [(1, 4, 2, 4, 0.5), (0.5, 0, 2, 1, 0.5), (1, 5, 2, 0, 0), (1, 4, 1, 4, 1)]),
    # Spaceflight
    ("spaceflight", "six-degrees-of-freedom", "forward right up row_x row_y row_z",
     "norm = sqrt(forward * forward + right * right + up * up); (forward * row_x + right * "
     "row_y + up * row_z) / max(1, norm)",
     "World thrust component fraction for local inputs in [-1,1] and one unit row of the craft "
     "rotation matrix.",
     "Sample each row after updating yaw, pitch and roll.",
     [(1, 0, 0, 1, 0, 0, 1), (1, 1, 0, 0, 1, 0, 0.7071067812), (0, 0, -0.5, 0, 0, 1, -0.5)]),
    ("spaceflight", "inertial-dampers", "velocity target max_mps2 dt override",
     "error = target - velocity; cap = max_mps2 * dt * (1 - abs(override)); max(-cap, min(cap, "
     "error))",
     "Assist velocity increment m/s for signed axis speeds, nonnegative acceleration and "
     "manual input in [-1,1].",
     "Reduce acceleration for longer unpowered drift.",
     [(5, 0, 2, 1, 0, -2), (2, 0, 4, 1, 1, 0), (0, 1, 4, 1, 0, 1)]),
    ("spaceflight", "thruster-mix", "translation rotation turn_priority",
     "reserved = abs(rotation) * turn_priority; linear = max(-1 + reserved, min(1 - reserved, "
     "translation)); max(-1, min(1, linear + rotation))",
     "One opposed jet command in [-1,1] for translation and turn in that range with priority "
     "fraction.",
     "Negate rotation for the paired jet and raise priority to preserve steering.",
     [(1, -1, 1, -1), (1, -1, 0, 0), (1, 0.5, 1, 1)]),
    ("spaceflight", "thruster-duty", "demand period_ms minimum_ms cooling_ms",
     "requested = demand * period_ms; "
     f"on_time = {boundary('requested', 'floor')}; "
     "room = max(0, period_ms - cooling_ms); "
     "min(on_time, room) if min(on_time, room) >= minimum_ms else 0",
     "Jet firing ms per cycle for demand fraction and integer ms counts, suppress pulses below "
     "minimum after reserving cooling time.",
     "Shorten minimum pulse to permit finer docking inputs.",
     [(0.25, 8, 3, 1, 0), (0.5, 8, 3, 1, 4), (1, 8, 3, 2, 6),
      (0.29, 100, 29, 1, 29), (0.2899, 100, 29, 1, 0), (1, 8, 3, 6, 0)]),
    ("spaceflight", "orbital-speed", "gravity_parameter radius_m",
     "sqrt(gravity_parameter / radius_m) if radius_m > 0 else 0",
     "Circular orbit m/s for nonnegative gravity parameter in cubic m per second squared and "
     "radius, zero at center.",
     "Increase gravity parameter for faster orbits.",
     [(16, 4, 2), (9, 1, 3), (4, 0, 0)]),
    ("spaceflight", "orbital-energy", "speed_mps gravity_parameter radius_m",
     "kinetic = speed_mps * speed_mps * 0.5; kinetic - gravity_parameter / radius_m if "
     "radius_m > 0 else kinetic",
     "Specific energy in squared m/s for nonnegative speed, gravity parameter in cubic m per "
     "second squared and radius, center omits potential.",
     "Color positive energy paths as escaping.",
     [(2, 8, 4, 0), (2, 4, 4, 1), (0, 8, 4, -2)]),
    ("spaceflight", "orbital-period", "semi_major_m gravity_parameter",
     "6.283185307179586 * semi_major_m * sqrt(semi_major_m / gravity_parameter) if "
     "gravity_parameter > 0 and semi_major_m > 0 else -1",
     "Bound orbit duration seconds for positive semi major axis and gravity parameter in cubic "
     "m per second squared or -1 otherwise.",
     "Increase orbit size for longer rendezvous windows.",
     [(1, 1, 6.2831853072), (4, 4, 25.132741229), (0, 1, -1)]),
    ("spaceflight", "orbital-eccentricity", "peri_m apo_m",
     "total = apo_m + peri_m; (apo_m - peri_m) / total if total > 0 else 0",
     "Eccentricity for ordered nonnegative nearest and farthest center distances, zero for "
     "both zero.",
     "Keep values small for evenly paced patrols.",
     [(2, 2, 0), (1, 3, 0.5), (0, 4, 1)]),
    ("spaceflight", "orbital-radius", "semi_major_m eccentricity anomaly_rad",
     "scale = 1 + eccentricity * cos(anomaly_rad); semi_major_m * (1 - eccentricity * "
     "eccentricity) / scale if scale > 0 else 0",
     "Orbital radius m for nonnegative semi major axis, eccentricity in [0,1) and true anomaly "
     "radians.",
     "Advance anomaly faster near the closest approach.",
     [(4, 0.5, 0, 2), (4, 0.5, 3.141592654, 6), (4, 0, 1, 4)]),
    ("spaceflight", "gravity-well", "offset_m distance_m core_m gravity_parameter",
     "r = max(distance_m, core_m); -gravity_parameter * offset_m / (r * r * r) if r > 0 else 0",
     "One acceleration component m/s squared for signed offset within nonnegative radius, "
     "nonnegative core and gravity parameter in cubic m per second squared, center is neutral.",
     "Widen core to soften close passes.",
     [(2, 2, 0, 8, -2), (-1, 1, 2, 8, 1), (0, 0, 0, 8, 0)]),
    ("spaceflight", "sphere-of-influence", "separation_m body_mass parent_mass",
     "ratio = body_mass / parent_mass if parent_mass > 0 else 0; separation_m * pow(ratio, "
     "0.4) if ratio > 0 else 0",
     "Approximate gravity handover radius m with nonnegative masses in same units and "
     "distance, zero parent disables.",
     "Blend controllers around the boundary to hide switches.",
     [(8, 1, 32, 2), (8, 1, 1, 8), (8, 0, 1, 0)]),
    ("spaceflight", "orbit-plane-change", "speed_mps angle_rad",
     "2 * speed_mps * abs(sin(angle_rad * 0.5))",
     "Instant velocity change cost m/s to rotate a nonnegative speed vector through signed "
     "radians.",
     "Offer plane changes on slower orbit segments.",
     [(4, 0, 0), (4, 3.141592654, 8), (2, 1.047197551, 2)]),
    ("spaceflight", "kepler-step", "estimate_rad mean_rad eccentricity",
     "error = estimate_rad - eccentricity * sin(estimate_rad) - mean_rad; slope = 1 - "
     "eccentricity * cos(estimate_rad); estimate_rad - error / slope if slope > 0 else "
     "estimate_rad",
     "One Newton update of eccentric anomaly radians for mean anomaly and eccentricity in "
     "[0,1), use moderate eccentricity and nearby seed.",
     "Limit iterations per frame and retain the last estimate.",
     [(0, 1, 0.5, 2), (1, 2, 0, 2), (0, 0, 0.5, 0)]),
    ("spaceflight", "transfer-burn", "radius_m target_m circular_mps",
     "total = radius_m + target_m; circular_mps * (sqrt(2 * target_m / total) - 1) if total > "
     "0 else 0",
     "Signed first tangential burn m/s for ideal two impulse transfer between positive "
     "circular radii with nonnegative local circular speed.",
     "Price inward trips using the magnitude of the negative burn.",
     [(2, 2, 4, 0), (7, 1, 4, -2), (1, 7, 4, 1.291502622)]),
    ("spaceflight", "rendezvous-wait", "phase_rad relative_rad_s",
     "remaining = phase_rad if relative_rad_s > 0 else 6.283185307179586 - phase_rad; "
     "remaining / abs(relative_rad_s) if phase_rad > 0 and relative_rad_s != 0 else (0 if "
     "phase_rad == 0 else -1)",
     "Seconds until angular alignment for target lead in [0,2 pi) and signed pursuer rate "
     "minus target rate or -1 when unreachable.",
     "Use a phase tolerance for short launch windows.",
     [(2, 1, 2), (0, 0, 0), (2, 0, -1)]),
    ("spaceflight", "orbital-decay", "altitude_m scale_m drag_mps dt",
     "loss = drag_mps * dt * exp(-altitude_m / scale_m) if scale_m > 0 else 0; max(0, "
     "altitude_m - loss)",
     "Next arcade altitude m with nonnegative height, atmospheric scale and surface decay "
     "speed, zero scale disables.",
     "Increase scale to make more orbits require maintenance.",
     [(0, 2, 4, 1, 0), (2, 2, 1, 1, 1.6321205588), (4, 0, 2, 1, 4)]),
    ("spaceflight", "solar-sail", "pressure area_m2 incidence_rad reflectivity",
     "facing = max(0, cos(incidence_rad)); pressure * area_m2 * facing * facing * (1 + "
     "reflectivity)",
     "Idealized normal force N for nonnegative pressure in Pa and area, reflectivity fraction "
     "and light angle from panel normal.",
     "Increase area to reward sustained sunward orientation.",
     [(2, 4, 0, 1, 16), (2, 4, 3.141592654, 1, 0), (2, 4, 0, 0, 8)]),
    ("spaceflight", "eclipse-depth", "separation_rad star_rad blocker_rad",
     "inner = max(0, blocker_rad - star_rad); span = star_rad + blocker_rad - inner; peak = "
     "min(1, blocker_rad / star_rad) if star_rad > 0 else 0; peak * peak * max(0, 1 - max(0, "
     "separation_rad - inner) / span) if span > 0 else 0",
     "Arcade obscured fraction with linear edge fade from nonnegative angular separation and "
     "apparent radii, zero star disables.",
     "Widen blocker to lengthen power outages.",
     [(0, 1, 2, 1), (2, 1, 2, 0.5), (3, 1, 2, 0)]),
    ("spaceflight", "warp-charge", "charge power disrupt dt rate",
     "gain = power * power * rate * dt; min(1, charge + gain) if disrupt == 0 else charge * "
     "max(0, 1 - rate * dt)",
     "Next warp fraction from charge and power fractions with disruption flag and nonnegative "
     "rate per second.",
     "Increase rate for faster escapes and interruptions.",
     [(0, 0.5, 0, 1, 1, 0.25), (1, 1, 1, 2, 1, 0), (0.5, 1, 0, 1, 1, 1)]),
    ("spaceflight", "jump-range", "energy startup cost_per_ly2 mass_factor",
     "available = max(0, energy - startup); sqrt(available / (cost_per_ly2 * mass_factor)) if "
     "cost_per_ly2 > 0 and mass_factor > 0 else 0",
     "Jump light years for nonnegative energy, startup, cost per squared light year and mass "
     "multiplier, zero cost or mass disables.",
     "Increase mass multiplier for loaded ships.",
     [(10, 2, 2, 1, 2), (2, 2, 2, 1, 0), (20, 2, 1, 2, 3)]),
    ("spaceflight", "docking-capture", "gap_m lateral_m closing_mps radius_m speed_limit",
     "inside = gap_m * gap_m + lateral_m * lateral_m; "
     "1 if inside <= radius_m * radius_m and closing_mps > 0 and closing_mps <= speed_limit else 0",
     "Latch flag for nonnegative axial gap, radius and m/s limit with signed offset and "
     "positive approach speed.",
     "Increase radius for assisted docking.",
     [(3, 4, 1, 5, 1, 1), (3, 4, -1, 5, 1, 0), (4, 4, 1, 5, 1, 0),
      (3, 4, 0, 5, 1, 0)]),
    ("spaceflight", "docking-velocity", "mass_a mass_b speed_a speed_b",
     "total = mass_a + mass_b; (mass_a * speed_a + mass_b * speed_b) / total if total > 0 else "
     "0",
     "Shared axis velocity m/s after locking craft of nonnegative kg masses with signed m/s "
     "velocities, zero for massless pair.",
     "Increase station mass to reduce docking recoil.",
     [(1, 3, 4, 0, 1), (1, 1, -2, 2, 0), (0, 2, 1, -3, -3)]),
    ("spaceflight", "tractor-beam", "gap_m rest_m range_m strength_n",
     "stretch = max(0, gap_m - rest_m); span = range_m - rest_m; strength_n * "
     "sin(3.141592653589793 * stretch / span) if gap_m < range_m and span > 0 else 0",
     "Arcade pull N with nonnegative lengths and strength, empty working span gives no pull.",
     "Move rest distance outward to prevent contact.",
     [(1, 1, 5, 8, 0), (3, 1, 5, 8, 8), (5, 1, 5, 8, 0)]),
    ("spaceflight", "spin-habitat", "radius_m rpm floor_gravity",
     "omega = rpm * 0.10471975511965977; max(floor_gravity, radius_m * omega * omega)",
     "Effective radial gravity m/s squared on a rotating deck with nonnegative radius and "
     "gravity floor and signed RPM.",
     "Raise floor for easier movement near the hub.",
     [(0, 5, 1, 1), (1, 60, 0, 39.478417604), (2, 0, 0, 0)]),
    # Boating
    ("boating", "buoyancy", "submerged_m depth_m volume_m3 density gravity",
     "fraction = min(1, max(0, submerged_m / depth_m)) if depth_m > 0 else 0; density * "
     "gravity * volume_m3 * fraction",
     "Upward N for box hull with signed immersion and nonnegative depth, volume, density kg "
     "per cubic meter and gravity m/s squared, zero depth disables.",
     "Raise volume to increase freeboard.",
     [(1, 2, 3, 2, 10, 30), (-1, 2, 3, 2, 10, 0), (4, 2, 3, 2, 10, 60)]),
    ("boating", "hull-draft", "mass_kg waterplane_m2 density max_depth_m",
     "support = waterplane_m2 * density; draft = mass_kg / support if support > 0 else -1; "
     "draft if draft <= max_depth_m else -1",
     "Equilibrium draft m for box hull or -1 if unsupported or overloaded, nonnegative mass, "
     "area, water density kg per cubic meter and depth.",
     "Increase waterplane area to carry more cargo.",
     [(8, 2, 2, 2, 2), (9, 2, 2, 2, -1), (0, 2, 2, 2, 0)]),
    ("boating", "pontoon-roll", "left_n right_n beam_m roll_rad",
     "(left_n - right_n) * beam_m * cos(roll_rad) * 0.5",
     "Rightward roll torque Nm from nonnegative vertical forces and pontoon separation.",
     "Widen pontoons for stronger roll response.",
     [(4, 2, 3, 0, 3), (2, 4, 3, 0, -3), (2, 2, 3, 1, 0)]),
    ("boating", "righting-moment", "weight_n arm_m heel_rad capsize_rad",
     "stable = max(0, 1 - abs(heel_rad) / capsize_rad) if capsize_rad > 0 else 0; -weight_n * "
     "arm_m * sin(heel_rad) * stable",
     "Restoring Nm fading to zero at nonnegative capsize angle up to pi, nonnegative weight "
     "and lever arm.",
     "Reduce capsize angle for tender vessels.",
     [(4, 2, 0, 3, 0), (4, 2, 1.5707963267948966, 3.141592653589793, -4), (4, 2, 2, 1, 0)]),
    ("boating", "bilge-flooding", "liters leak_rate depth_m pump_rate capacity_l dt",
     "inflow = leak_rate * sqrt(max(0, depth_m)); min(capacity_l, max(0, liters + (inflow - "
     "pump_rate) * dt))",
     "Next bilge liters with signed leak depth, nonnegative volume, capacity, inflow L/s at "
     "one meter and pump L/s.",
     "Scale leak rate by damaged panels.",
     [(0, 2, 4, 1, 10, 2, 6), (4, 2, -1, 3, 10, 2, 0), (9, 2, 4, 1, 10, 1, 10)]),
    ("boating", "ballast-trim", "bow_l stern_l capacity_l command rate_lps dt",
     "transfer = command * rate_lps * dt; min(transfer, min(stern_l, capacity_l - bow_l)) if "
     "transfer >= 0 else max(transfer, -min(bow_l, capacity_l - stern_l))",
     "Liters moved stern to bow for command in [-1,1], nonnegative pump rate and equal "
     "nonnegative tank capacities with fills within capacity.",
     "Lower pump rate to slow trim changes.",
     [(8, 6, 10, 1, 4, 1, 2), (2, 8, 10, -1, 4, 1, -2), (1, 0, 10, 1, 4, 1, 0)]),
    ("boating", "planing-hull", "speed_mps weight_n planing_gain max_fraction",
     "lift = min(weight_n * max_fraction, planing_gain * speed_mps * speed_mps); weight_n - "
     "lift",
     "Remaining displacement support N for nonnegative forward speed, weight and lift gain N "
     "per squared m/s with fractional lift cap.",
     "Raise gain to plane at lower speeds.",
     [(0, 10, 2, 0.8, 10), (2, 10, 1, 0.8, 6), (4, 10, 2, 0.8, 2)]),
    ("boating", "hull-resistance", "speed_mps linear quadratic hump_mps hump_n",
     "speed = abs(speed_mps); u = speed / hump_mps if hump_mps > 0 else 0; load = speed * "
     "(linear + quadratic * speed) + hump_n * max(0, 1 - abs(u - 1)); -load if speed_mps > 0 "
     "else load",
     "Signed drag N for nonnegative linear and quadratic force coefficients per speed and "
     "squared speed, hump peak and speed, zero peak speed disables hump.",
     "Raise hump force for a harder transition to planing.",
     [(0, 1, 1, 2, 4, 0), (2, 1, 1, 2, 4, -10), (-4, 1, 1, 2, 4, 20)]),
    ("boating", "rudder-force", "flow_mps rudder_rad coefficient",
     "dynamic = flow_mps * abs(flow_mps); coefficient * dynamic * sin(2 * rudder_rad)",
     "Signed lateral N with reversing inflow, rudder angles within quarter turn and "
     "nonnegative coefficient N per squared m/s.",
     "Limit rudder to pi over four for monotone response.",
     [(2, 0, 2, 0), (2, 0.7853981634, 2, 8), (-2, 0.7853981634, 2, -8)]),
    ("boating", "propeller-wash", "thrust_n area_m2 density speed_mps",
     "load = area_m2 * density; boosted = sqrt(speed_mps * speed_mps + 2 * thrust_n / load) if "
     "load > 0 else speed_mps; boosted - speed_mps",
     "Added rudder inflow m/s with nonnegative forward thrust, disk area, density kg per cubic "
     "meter and incoming speed, zero load disables.",
     "Reduce area to emphasize steering at rest.",
     [(8, 1, 1, 0, 4), (8, 1, 1, 3, 2), (0, 1, 1, 3, 0)]),
    ("boating", "cavitation", "tip_mps onset_mps depth_m relief",
     "threshold = onset_mps + depth_m * relief; ratio = threshold / tip_mps if tip_mps > 0 "
     "else 1; min(1, ratio * ratio)",
     "Thrust retained fraction for nonnegative tip and onset speeds, submergence and extra "
     "onset speed per meter.",
     "Lower onset to discourage full throttle in shallows.",
     [(0, 2, 0, 1, 1), (4, 2, 0, 1, 0.25), (4, 2, 2, 1, 1)]),
    ("boating", "wake-width", "aft_m beam_m spread_rad lifetime_m",
     "half = beam_m * 0.5; half + aft_m * sin(spread_rad) / cos(spread_rad) if aft_m >= 0 and "
     "aft_m <= lifetime_m else -1",
     "Wake half width m or -1 outside trail for signed distance aft, nonnegative beam and "
     "trail length and spread from 0 to 1.5 radians.",
     "Increase spread for wider wakes.",
     [(0, 4, 0, 8, 2), (3, 4, 0.7853981634, 8, 5), (9, 4, 0, 8, -1)]),
    ("boating", "wake-encounter", "speed_mps heading_rad wave_mps wavelength_m",
     "relative = speed_mps * cos(heading_rad) - wave_mps; abs(relative) / wavelength_m if "
     "wavelength_m > 0 else 0",
     "Crest encounters per second with heading relative to wave travel and nonnegative speeds "
     "and wavelength, zero wavelength disables.",
     "Shorten wavelength for choppier rides.",
     [(4, 0, 4, 2, 0), (4, 3.141592654, 4, 2, 4), (4, 0, 2, 2, 1)]),
    ("boating", "wave-pitch", "bow_m stern_m length_m",
     "rise = bow_m - stern_m; atan2(rise, length_m) if length_m > 0 else 0",
     "Pitch radians from signed wave heights at samples with nonnegative horizontal "
     "separation, coincident samples stay level.",
     "Spread samples farther apart to smooth short waves.",
     [(2, 1, 1, 0.7853981634), (0, 1, 1, -0.7853981634), (2, 2, 0, 0)]),
    ("boating", "sail-trim", "wind_rad boom_limit_rad no_go_rad",
     "target = max(0, abs(wind_rad) - no_go_rad) * 0.5; min(boom_limit_rad, target) * (-1 if "
     "wind_rad > 0 else 1)",
     "Arcade boom angle radians opposite signed apparent wind source in [-pi,pi] with "
     "nonnegative limit and no sail zone.",
     "Lower boom limit to keep sheets tight.",
     [(0, 1, 0.5, 0), (1.5, 1, 0.5, -0.5), (-3, 1, 0.5, 1)]),
    ("boating", "sailing-polar", "wind_rad no_go_rad reach_rad downwind",
     "angle = abs(wind_rad); rise = (angle - no_go_rad) / (reach_rad - no_go_rad) if reach_rad "
     "> no_go_rad else 1; fall = (angle - reach_rad) / (3.141592653589793 - reach_rad) if "
     "reach_rad < 3.141592653589793 else 0; max(0, rise) if angle < reach_rad else 1 - fall * "
     "(1 - downwind)",
     "Speed fraction from wind source in [-pi,pi] with 0 <= no go < reach < pi and downwind "
     "fraction.",
     "Lower downwind fraction to reward zigzag courses.",
     [(0.5, 0.5, 1.5, 0.5, 0), (1.5, 0.5, 1.5, 0.5, 1), (3.141592653589793, 0.5, 1.5, 0.5, 0.5)]),
    ("boating", "tack-selection", "tack cross_m corridor_m locked",
     "tack if locked == 1 else (-1 if cross_m > corridor_m else (1 if cross_m < -corridor_m "
     "else tack))",
     "Next tack +1 right or -1 left from signed rightward track error, nonnegative half "
     "corridor and lock flag.",
     "Widen corridor to reduce maneuvers.",
     [(1, 4, 3, 0, -1), (-1, -4, 3, 0, 1), (1, 4, 3, 1, 1)]),
    ("boating", "reefing", "full_area_m2 foot_m reef_m battens",
     "height = 2 * full_area_m2 / foot_m if foot_m > 0 else 0; remaining = max(0, height - "
     "reef_m * battens); full_area_m2 * (remaining / height) * (remaining / height) if height "
     "> 0 else 0",
     "Exposed triangular sail area in square meters after lowering by a count of battens with "
     "nonnegative dimensions and reef spacing, zero foot gives no sail.",
     "Increase spacing to shed more area at each reef.",
     [(8, 4, 1, 0, 8), (8, 4, 1, 2, 2), (8, 4, 1, 4, 0)]),
    ("boating", "anchor-scope", "chain_m depth_m bow_m",
     "height = depth_m + bow_m; sqrt(max(0, chain_m * chain_m - height * height)) if chain_m "
     ">= height else -1",
     "Maximum horizontal reach m of taut anchor line or -1 if short, nonnegative lengths.",
     "Pay out more chain to widen swing radius.",
     [(5, 2, 1, 4), (3, 2, 1, 0), (2, 2, 1, -1)]),
    ("boating", "mooring-drift", "offset_m current_mps dt radius_m restitution",
     "free = offset_m + current_mps * dt; excess = max(0, abs(free) - radius_m); rebound = "
     "min(radius_m, excess * restitution); free if excess == 0 else ((radius_m - rebound) if "
     "free > 0 else (rebound - radius_m))",
     "Next signed offset m on one axis with nonnegative reach and fractional rebound, one "
     "bounce capped at center.",
     "Lower rebound for heavy vessels.",
     [(0, 2, 1, 3, 1, 2), (2, 3, 1, 3, 0.5, 2), (-2, -3, 1, 3, 1, -1)]),
    ("boating", "keel-clearance", "chart_m tide_m draft_m squat_gain speed_mps",
     "squat = squat_gain * speed_mps * speed_mps; chart_m + tide_m - draft_m - squat",
     "Signed bottom clearance m for nonnegative chart depth, draft and squat gain m per "
     "squared m/s with signed tide and speed.",
     "Increase squat to reward slow channel entries.",
     [(5, -1, 3, 0, 4, 1), (5, 0, 3, 0.5, 2, 0), (4, 0, 3, 0.5, 2, -1)]),
    ("boating", "rowing-stroke", "phase catch release impulse_ns cycle_s",
     "span = release - catch; u = (phase - catch) / span if span > 0 else 0; 6 * impulse_ns * "
     "u * (1 - u) / (span * cycle_s) if span > 0 and cycle_s > 0 and u > 0 and u < 1 else 0",
     "Parabolic paddle force N for ordered catch and release fractions, phase fraction and "
     "nonnegative impulse and duration, empty stroke gives zero.",
     "Shorten drive phase for sharper acceleration.",
     [(0, 0, 0.5, 2, 2, 0), (0.25, 0, 0.5, 2, 2, 3), (0.5, 0, 0.5, 2, 2, 0)]),
    ("boating", "rowing-sync", "left_phase right_phase tolerance",
     "delta = abs(left_phase - right_phase); lag = min(delta, 1 - delta); max(0, 1 - lag / "
     "tolerance) if tolerance > 0 else (1 if lag == 0 else 0)",
     "Coordination fraction for cyclic oar phases in [0,1] and lag tolerance in [0,0.5], zero "
     "requires simultaneous strokes.",
     "Widen tolerance for novice crews.",
     [(0, 1, 0, 1), (0.125, 0.875, 0.5, 0.5), (0, 0.5, 0.25, 0)]),
    ("boating", "leeway", "lateral_n keel_gain speed_mps",
     "resist = keel_gain * speed_mps * speed_mps; atan2(lateral_n, resist) if abs(lateral_n) + "
     "resist > 0 else 0",
     "Side drift radians from signed wind load and nonnegative keel resistance N per squared "
     "m/s and forward speed.",
     "Raise keel gain to improve upwind tracking.",
     [(4, 1, 2, 0.7853981634), (-1, 1, 0, -1.5707963268), (0, 1, 0, 0)]),
    ("boating", "waterjet-steering", "throttle reverse_bucket steering limit_rad",
     "flow = throttle * (1 - 2 * reverse_bucket); flow * sin(steering * limit_rad)",
     "Lateral thrust fraction for throttle and bucket fractions, steering in [-1,1] and "
     "nonnegative limit up to pi over two.",
     "Lower limit for gentler high power steering.",
     [(1, 0, 1, 1.5707963268, 1), (1, 0.5, 1, 1.5707963268, 0), (1, 1, 1, 1.5707963268, -1)]),
    # Navigation
    ("navigation", "compass-bearing", "east_m north_m last_rad",
     "angle = atan2(east_m, north_m) if abs(east_m) + abs(north_m) > 0 else last_rad; "
     "turn = 6.283185307179586; "
     "wrapped = angle + turn if angle < 0 else angle; "
     "0 if wrapped >= turn else wrapped",
     "Clockwise radians from north for signed displacements, retain previous bearing in [0,2 "
     "pi) at destination.",
     "Hold previous bearing within a small arrival radius.",
     [(-1, 0, 0, 4.7123889804), (0, 1, 0, 0), (0, 0, 1, 1),
      (-1e-17, 1, 0, 0), (0, 0, 6.283185307179586, 0)]),
    ("navigation", "heading-error", "target_rad current_rad",
     "delta = target_rad - current_rad; delta - 6.283185307179586 * floor((delta + "
     "3.141592653589793) / 6.283185307179586)",
     "Shortest signed turn in [-pi,pi) between headings in radians, negative for ties.",
     "Apply a small dead band to prevent hunting.",
     [(0, 0, 0), (1, 6, 1.2831853072), (6, 1, -1.2831853072)]),
    ("navigation", "heading-bug", "heading_rad target_rad turn_rad_s dt",
     "delta = target_rad - heading_rad; step = turn_rad_s * dt; heading_rad + max(-step, "
     "min(step, delta))",
     "Next unwrapped heading radians toward an unwrapped target with nonnegative turn rate, "
     "supports commanded multi turn arcs.",
     "Add a full turn to target for holding circles.",
     [(0, 5, 1, 2, 2), (4, 3, 2, 1, 3), (4, 8, 0, 1, 4)]),
    ("navigation", "course-correction", "cross_m lookahead_m max_rad",
     "angle = atan2(-cross_m, lookahead_m) if lookahead_m > 0 or cross_m != 0 else 0; "
     "max(-max_rad, min(max_rad, angle))",
     "Right positive intercept radians from signed rightward offset and nonnegative lookahead "
     "and turn limit.",
     "Increase lookahead to merge more gradually.",
     [(1, 1, 1, -0.7853981634), (-2, 0, 0.5, 0.5), (0, 0, 1, 0)]),
    ("navigation", "cross-track-error", "east_m north_m leg_east_m leg_north_m",
     "length = sqrt(leg_east_m * leg_east_m + leg_north_m * leg_north_m); (east_m * "
     "leg_north_m - north_m * leg_east_m) / length if length > 0 else 0",
     "Signed meters right of infinite route line from local displacements relative to start, "
     "zero for collapsed leg.",
     "Penalize absolute error outside a chosen corridor.",
     [(3, 4, 0, 5, 3), (3, 4, 5, 0, -4), (3, 4, 0, 0, 0)]),
    ("navigation", "route-projection", "x_m y_m dx_m dy_m",
     "square = dx_m * dx_m + dy_m * dy_m; dot = x_m * dx_m + y_m * dy_m; min(1, max(0, dot / "
     "square)) if square > 0 else 0",
     "Nearest fraction along segment with signed point and endpoint relative to start, zero "
     "for empty segment.",
     "Clamp progress against the previous value to prevent reversal.",
     [(2, 4, 4, 0, 0.5), (-1, 1, 4, 0, 0), (6, 0, 4, 0, 1)]),
    ("navigation", "waypoint-pass", "before_m after_m lateral_m radius_m",
     "nearest = 0 if min(before_m, after_m) <= 0 and max(before_m, after_m) >= 0 else min(abs(before_m), abs(after_m)); "
     "1 if nearest * nearest + lateral_m * lateral_m <= radius_m * radius_m else 0",
     "Reached flag for signed along offsets relative to waypoint and constant cross offset "
     "over step with nonnegative radius.",
     "Widen radius on fast routes.",
     [(-5, 5, 2, 2, 1), (-5, 5, 3, 2, 0), (-2, -1, 0, 1, 1),
      (5, -5, 2, 2, 1), (5, -5, 3, 2, 0), (1, 5, 0, 2, 1)]),
    ("navigation", "wind-triangle", "air_mps cross_mps tail_mps",
     "forward_sq = air_mps * air_mps - cross_mps * cross_mps; ground = sqrt(max(0, "
     "forward_sq)) + tail_mps; ground if forward_sq >= 0 and ground > 0 else -1",
     "Forward ground m/s while cancelling signed crosswind with nonnegative airspeed and "
     "signed tailwind or -1 if no progress.",
     "Boost airspeed on difficult weather routes.",
     [(5, 3, 1, 5), (5, 6, 2, -1), (5, 5, 2, 2)]),
    ("navigation", "crab-angle", "air_mps cross_mps",
     "across = max(-air_mps, min(air_mps, cross_mps)); forward = sqrt(max(0, air_mps * air_mps "
     "- across * across)); atan2(-across, forward) if air_mps > 0 else 0",
     "Right positive heading offset radians against rightward wind, nonnegative airspeed with "
     "saturation and zero when stopped.",
     "Cap displayed angle to discourage severe banking.",
     [(1, 2, -1.5707963268), (2, -1, 0.5235987756), (0, 1, 0)]),
    ("navigation", "course-made-good", "speed_mps bearing_error_rad current_mps",
     "speed_mps * cos(bearing_error_rad) + current_mps",
     "Signed speed toward goal m/s for nonnegative through medium speed, heading error and "
     "signed along route current.",
     "Prefer headings maximizing this value when tacking.",
     [(4, 0, 1, 5), (4, 3.141592654, 1, -3), (2, 1.5707963267948966, 0, 0)]),
    ("navigation", "closest-approach", "x_m y_m vx_mps vy_mps horizon_s",
     "speed_sq = vx_mps * vx_mps + vy_mps * vy_mps; dot = x_m * vx_mps + y_m * vy_mps; "
     "min(horizon_s, max(0, -dot / speed_sq)) if speed_sq > 0 else 0",
     "Time s to nearest pass under constant signed relative position and velocity over "
     "nonnegative horizon, zero for matching motion.",
     "Extend horizon for larger craft.",
     [(4, 3, -2, 0, 5, 2), (4, 3, 0, 0, 5, 0), (4, 3, -1, 0, 2, 2)]),
    ("navigation", "miss-distance", "x_m y_m vx_mps vy_mps radius_m",
     "cross = x_m * vy_mps - y_m * vx_mps; speed = sqrt(vx_mps * vx_mps + vy_mps * vy_mps); "
     "closing = x_m * vx_mps + y_m * vy_mps; distance = abs(cross) / speed if speed > 0 and "
     "closing < 0 else sqrt(x_m * x_m + y_m * y_m); distance - radius_m",
     "Predicted minimum clearance m for signed relative motion continuing indefinitely and "
     "nonnegative combined radius.",
     "Increase radius for earlier avoidance.",
     [(3, 4, -1, 0, 2, 2), (3, 4, 1, 0, 2, 3), (3, 4, -3, -4, 1, -1)]),
    ("navigation", "turn-anticipation", "angle_rad radius_m remaining_m",
     "half = abs(angle_rad) * 0.5; lead = radius_m * sin(half) / cos(half) if half < "
     "1.5707963267948966 else remaining_m; min(remaining_m, lead)",
     "Lead distance m to tangent turn for heading change in [-pi,pi] and nonnegative radius "
     "and available leg length, reversal uses full leg.",
     "Increase radius to start turns earlier.",
     [(0, 4, 10, 0), (1.5707963268, 4, 10, 4), (3, 4, 5, 5)]),
    ("navigation", "holding-pattern", "straights_m radius_m speed_mps laps",
     "distance = 2 * straights_m + 6.283185307179586 * radius_m; distance * laps / speed_mps "
     "if speed_mps > 0 else (0 if laps == 0 or distance == 0 else -1)",
     "Racetrack hold duration s for two equal straights and semicircles per lap with "
     "nonnegative lengths and speed or -1 if stranded.",
     "Stretch straight legs to fill schedule gaps.",
     [(5, 0, 2, 2, 10), (0, 1, 1, 1, 6.2831853072), (1, 1, 0, 1, -1)]),
    ("navigation", "orbit-guidance", "distance_m desired_m gain turn_sign",
     "error = distance_m - desired_m; turn_sign * atan2(1, error * gain)",
     "Heading offset radians from inward bearing with nonnegative ranges and gain per meter "
     "and turn sign +1 or -1.",
     "Raise gain to converge more sharply to the ring.",
     [(5, 5, 1, 1, 1.5707963268), (6, 5, 1, 1, 0.7853981634), (4, 5, 1, -1, -2.3561944902)]),
    ("navigation", "beacon-horizon", "radius_m height_m beacon_m",
     "a = sqrt(height_m * (2 * radius_m + height_m)); b = sqrt(beacon_m * (2 * radius_m + "
     "beacon_m)); a + b",
     "Maximum tangent line distance m between observer and beacon above a sphere with "
     "nonnegative radius and heights.",
     "Raise beacons to reveal routes sooner.",
     [(4, 1, 1, 6), (4, 1, 0, 3), (4, 0, 0, 0)]),
    ("navigation", "great-circle-range", "lat_a lat_b delta_lon radius_m",
     "dy = sin((lat_b - lat_a) * 0.5); dx = sin(delta_lon * 0.5); h = min(1, max(0, dy * dy + "
     "cos(lat_a) * cos(lat_b) * dx * dx)); 2 * radius_m * atan2(sqrt(h), sqrt(1 - h))",
     "Sphere surface m for latitudes in radians within quarter turn of equator, signed "
     "longitude difference radians and nonnegative radius.",
     "Use a smaller world radius to shorten journeys.",
     [(0, 0, 0, 1, 0), (0, 0, 3.141592653589793, 2, 6.2831853072), (0, 1.5707963267948966, 0, 1, 1.5707963268)]),
    ("navigation", "chart-wrap", "delta_m width_m",
     "distance = abs(delta_m); turns = floor(distance / width_m) if width_m > 0 else 0; tail = "
     "distance - turns * width_m; min(tail, width_m - tail) if width_m > 0 else distance",
     "Shortest unsigned horizontal map separation m for signed difference and nonnegative "
     "circumference, zero disables wrapping.",
     "Use wrapped range for seam crossing markers.",
     [(9, 10, 1), (-15, 10, 5), (4, 0, 4)]),
    ("navigation", "beacon-fix", "baseline_m range_a_m range_b_m",
     "total = range_a_m + range_b_m; (baseline_m * baseline_m + (range_a_m - range_b_m) * "
     "total) / (2 * baseline_m) if baseline_m > 0 and total >= baseline_m and abs(range_a_m - "
     "range_b_m) <= baseline_m else 0",
     "Signed position m from A along baseline toward B for nonnegative distances, invalid "
     "circles return zero so validate ranges separately.",
     "Separate beacons farther to reduce sensitivity.",
     [(6, 5, 5, 3), (3, 1, 4, -1), (0, 2, 2, 0)]),
    ("navigation", "dead-reckoning", "prior_m speed_mps heading_rad yaw_rad_s dt",
     "sweep = yaw_rad_s * dt; scale = sin(sweep * 0.5) / (sweep * 0.5) if abs(sweep) > "
     "0.000001 else 1; prior_m + speed_mps * dt * scale * cos(heading_rad + sweep * 0.5)",
     "Next north coordinate m for clockwise heading from north, constant signed speed and turn "
     "rate, midpoint approximation for tiny turns.",
     "Use shorter steps when yaw changes rapidly.",
     [(2, 4, 0, 0, 1, 6), (0, 1, 0, 1, 1.5707963268, 1), (2, 4, 0, 1, 0, 2)]),
    ("navigation", "navigation-drift", "sigma_m speed_error_mps heading_error_rad speed_mps dt",
     "along = speed_error_mps * dt; cross = speed_mps * dt * heading_error_rad; sqrt(sigma_m * "
     "sigma_m + along * along + cross * cross)",
     "Position uncertainty m combining independent nonnegative prior spread and speed and "
     "small heading errors at nonnegative speed.",
     "Raise heading uncertainty during storms.",
     [(3, 4, 0, 1, 1, 5), (0, 0, 0.1, 10, 2, 2), (0, 0, 0, 0, 0, 0)]),
    ("navigation", "beacon-correction", "estimate_m measurement_m prior_var sensor_var",
     "total = prior_var + sensor_var; estimate_m + (measurement_m - estimate_m) * prior_var / "
     "total if total > 0 else measurement_m",
     "Updated signed position m using nonnegative independent variances in square meters, "
     "exact measurement wins ties.",
     "Increase sensor variance for jittery beacons.",
     [(2, 6, 1, 1, 4), (2, 6, 0, 1, 2), (2, 6, 0, 0, 6)]),
    ("navigation", "return-reserve", "fuel_l outbound_lps home_lps outbound_mps home_mps reserve_l",
     "available = max(0, fuel_l - reserve_l); rate = outbound_lps + home_lps * outbound_mps / "
     "home_mps if home_mps > 0 else 0; available / rate if rate > 0 else -1",
     "Maximum outbound seconds for mirrored distance and nonnegative fuel, rates and speeds, "
     "-1 for zero home speed or unbounded time.",
     "Increase reserve for detours.",
     [(12, 1, 1, 4, 2, 3, 3), (3, 1, 1, 4, 2, 3, 0), (12, 1, 1, 4, 0, 3, -1)]),
    ("navigation", "arrival-speed", "distance_m deadline_s now_s max_mps",
     "time = deadline_s - now_s; needed = distance_m / time if time > 0 else -1; 0 if "
     "distance_m == 0 else (needed if needed <= max_mps else -1)",
     "Required average m/s or -1 for missed or unreachable deadline with nonnegative distance, "
     "timestamps and speed cap.",
     "Add time slack before selecting routes.",
     [(8, 5, 1, 2, 2), (9, 5, 1, 2, -1), (0, 1, 2, 2, 0)]),
    ("navigation", "navigation-leg", "leg legs reached looped",
     "candidate = leg + reached; candidate if candidate < legs else (0 if looped == 1 and legs "
     "> 0 else -1)",
     "Next zero based leg or -1 on completion for current index in route and arrival and "
     "looping flags, empty route uses index zero.",
     "Enable looping for persistent patrol flights.",
     [(1, 3, 1, 0, 2), (2, 3, 1, 0, -1), (2, 3, 1, 1, 0)]),
]
