"""Arcade driving, race, road traffic and rail rules.

Game approximations only. Use finite values at game scale, nonnegative whole
counts and durations (seconds unless named), flags 0 or 1 and fractions in
[0, 1]. Feed state outputs back each step. Cases end in expected results.
"""

from ._rounding import boundary

RULES = [
    # Handling
    ("handling", "understeer", "yaw_request front_slip_rad onset_rad loss",
     "excess = max(0, abs(front_slip_rad) - onset_rad); yaw_request / (1 + excess * loss)",
     "Signed yaw rate in rad/s with nonnegative onset and loss per radian.",
     "Raise loss to widen fast corners.",
     [(2, 0, 0, 1, 2), (2, 1, 0.5, 2, 1), (-3, -1, 0, 2, -1)]),
    ("handling", "oversteer", "yaw_rate rear_slip_rad front_slip_rad gain",
     "delta = max(0, abs(rear_slip_rad) - abs(front_slip_rad)); yaw_rate + delta * gain * (1 "
     "if rear_slip_rad >= 0 else -1)",
     "Yaw rad/s adding rear breakaway in slip direction with nonnegative gain per second.",
     "Reduce gain if transitions spin the car.",
     [(1, 0, 0, 2, 1), (1, 1, 0.5, 2, 2), (0, -1, 0, 3, -3)]),
    ("handling", "countersteering", "steer_rad yaw_error gain limit_rad",
     "max(-limit_rad, min(limit_rad, steer_rad - yaw_error * gain))",
     "Wheel radians correcting signed excess yaw rad/s with nonnegative gain seconds and "
     "limit.",
     "Lower gain to preserve deliberate slides.",
     [(0, 1, 1, 0.5, -0.5), (0.5, 0, 1, 1, 0.5), (0, -1, 0.25, 1, 0.25)]),
    ("handling", "handbrake-turn", "speed_mps steer brake pivot_mps kick",
     "blend = min(1, speed_mps / pivot_mps) if pivot_mps > 0 else 0; steer * brake * blend * "
     "kick",
     "Forward yaw impulse rad/s for steer in [-1,1], brake fraction and nonnegative speed, "
     "kick and pivot speed, zero pivot disables.",
     "Increase pivot speed to suppress parking spins.",
     [(0, 1, 1, 5, 4, 0), (5, -1, 0.5, 5, 4, -2), (2, 1, 1, 4, 2, 1)]),
    ("handling", "tire-grip", "normal_n friction drive_n",
     "capacity = normal_n * friction; sqrt(max(0, capacity * capacity - drive_n * drive_n))",
     "Remaining lateral newtons on a friction circle with nonnegative load and friction.",
     "Lower friction on loose ground.",
     [(5, 1, 3, 4), (5, 1, -5, 0), (8, 0.5, 0, 4)]),
    ("handling", "slip-angle", "forward_mps side_mps dead_mps",
     "along = abs(forward_mps); atan2(side_mps, along) if along * along + side_mps * side_mps "
     "> dead_mps * dead_mps else 0",
     "Signed lateral slip radians folding reverse onto forward with nonnegative dead speed.",
     "Raise dead speed to hide resting jitter.",
     [(0, 0, 0, 0), (-2, 2, 0, 0.7853981634), (0, -2, 1, -1.5707963268)]),
    ("handling", "weight-transfer", "accel_mps2 height_m span_m gravity_mps2",
     "ratio = height_m / span_m if span_m > 0 else 0; max(-0.5, min(0.5, ratio * accel_mps2 / "
     "gravity_mps2)) if gravity_mps2 > 0 else 0",
     "Signed fraction of total load moved between equal axles with nonnegative dimensions and "
     "gravity, zero for degenerate geometry.",
     "Raise center height for stronger launch squat.",
     [(5, 1, 2, 10, 0.25), (-20, 1, 2, 10, -0.5), (5, 1, 0, 10, 0)]),
    ("handling", "downforce", "speed_mps coefficient ground_gap_m fade_m",
     "boost = max(0, 1 - ground_gap_m / fade_m) if fade_m > 0 else 0; coefficient * speed_mps "
     "* speed_mps * (1 + boost)",
     "Arcade aero load N with nonnegative coefficient in N per squared m/s and nonnegative "
     "gaps, zero fade disables ground effect.",
     "Reduce fade distance to reward low rides.",
     [(0, 2, 0, 1, 0), (4, 1, 0.5, 1, 24), (3, 2, 0, 0, 18)]),
    ("handling", "vehicle-suspension", "rest_m length_m closing_mps spring damping",
     "max(0, (rest_m - length_m) * spring + closing_mps * damping) if length_m <= rest_m else "
     "0",
     "Support N from nonnegative lengths, stiffness N/m and damping N per m/s, positive "
     "closing compresses.",
     "Raise damping to settle rebounds.",
     [(2, 1, 2, 10, 3, 16), (2, 1, -4, 10, 3, 0), (2, 3, 4, 10, 3, 0)]),
    ("handling", "speed-sensitive-steering", "speed_mps slow_rad fast_rad scale_mps",
     "blend = scale_mps / (scale_mps + abs(speed_mps)) if scale_mps > 0 else 0; fast_rad + "
     "(slow_rad - fast_rad) * blend",
     "Steering lock radians from nonnegative limits and speed scale, zero selects fast lock.",
     "Increase scale to retain sharp steering longer.",
     [(0, 1, 0.5, 5, 1), (5, 1, 0.5, 5, 0.75), (2, 1, 0, 0, 0)]),
    ("handling", "steering-assist", "stick path_error_rad gain",
     "correction = path_error_rad * gain * (1 - abs(stick)); max(-1, min(1, stick + "
     "correction))",
     "Steering command in [-1,1] for stick in that range and nonnegative gain per radian.",
     "Raise gain for stronger centering near neutral.",
     [(1, -1, 2, 1), (0, -1, 2, -1), (0.5, 0.5, 1, 0.75)]),
    ("handling", "traction-control", "throttle tread_mps road_mps allowance_mps",
     "excess = max(0, tread_mps - road_mps - allowance_mps); throttle * (1 - excess / "
     "tread_mps) if tread_mps > 0 else throttle",
     "Throttle fraction after spin correction on nonnegative forward speeds and allowance.",
     "Increase allowance for loose launches.",
     [(1, 0, 0, 0, 1), (1, 8, 2, 2, 0.5), (0.5, 4, 4, 0, 0.5)]),
    ("handling", "anti-lock-brakes", "pressure pedal locked release build dt",
     "target = pressure - release * dt if locked > 0 else pressure + build * dt; min(pedal, "
     "max(0, target))",
     "Next brake pressure fraction with pedal fraction, lock flag and nonnegative rates per "
     "second.",
     "Increase build rate to shorten release cycles.",
     [(1, 1, 1, 2, 1, 0.25, 0.5), (0, 1, 0, 2, 1, 0.25, 0.25), (1, 0, 0, 1, 1, 0, 0)]),
    ("handling", "ackermann-steering", "radius_m track_m wheelbase_m inside",
     "offset = track_m * (0.5 - inside); run = max(0, radius_m + offset); atan2(wheelbase_m, "
     "run) if wheelbase_m > 0 else 0",
     "Unsigned wheel radians for inside flag and nonnegative dimensions about rear axle "
     "center, capped at quarter turn.",
     "Blend toward parallel steering for arcade turns.",
     [(3, 2, 2, 1, 0.7853981634), (1, 2, 1, 1, 1.5707963268), (3, 2, 0, 0, 0)]),
    ("handling", "anti-roll-bar", "left_m right_m stiffness left_n right_n",
     "max(-left_n, min(right_n, (left_m - right_m) * stiffness))",
     "Newtons added to left and removed from right using nonnegative compression, N/m "
     "stiffness and loads.",
     "Reduce stiffness on uneven trails.",
     [(1, 0, 10, 5, 3, 3), (0, 1, 10, 4, 5, -4), (1, 1, 10, 3, 3, 0)]),
    ("handling", "bump-stop", "travel_m compression_m stiffness",
     "excess = max(0, compression_m - travel_m); stiffness * excess * excess",
     "Extra support N beyond travel for nonnegative lengths and stiffness N per square meter.",
     "Increase stiffness to soften chassis bottoming impacts.",
     [(1, 1, 5, 0), (1, 3, 5, 20), (0, 1, 2, 2)]),
    ("handling", "wheel-spin", "omega torque_nm inertia brake_nm dt",
     "step = dt / inertia if inertia > 0 else 0; free = omega + torque_nm * step; max(0, free "
     "- brake_nm * step) if free > 0 else min(0, free + brake_nm * step)",
     "Next wheel rad/s with nonnegative brake torque and inertia in kg m squared, zero inertia "
     "freezes.",
     "Raise inertia to slow spin up.",
     [(2, 4, 2, 2, 1, 3), (-2, 0, 1, 5, 1, 0), (1, -4, 1, 1, 1, -2)]),
    ("handling", "tire-temperature", "temp_c ambient_c heat_per_s cooling dt",
     "factor = exp(-cooling * dt); ambient_c + (temp_c - ambient_c) * factor + (heat_per_s * "
     "(1 - factor) / cooling if cooling * dt > 0.000001 else heat_per_s * dt)",
     "Next tire Celsius under constant nonnegative heating C/s and cooling per second with "
     "linear heating for tiny steps.",
     "Increase cooling on wet tracks.",
     [(20, 20, 5, 0, 2, 30), (40, 20, 20, 1, 2, 40), (40, 20, 0, 1, 0, 40),
      (40, 20, 0, 1, 1, 27.3575888234)]),
    ("handling", "tire-wear", "worn distance_m base_rate slip_fraction scrub_rate",
     "min(1, worn + distance_m * (base_rate + slip_fraction * slip_fraction * scrub_rate))",
     "Next worn fraction from nonnegative distance and fractional loss rates per meter.",
     "Raise scrub rate to punish sustained drifting.",
     [(0, 10, 0.01, 0, 1, 0.1), (0.5, 2, 0, 0.5, 0.5, 0.75), (1, 1, 1, 1, 1, 1)]),
    ("handling", "contact-patch", "temp_c ideal_c band_c floor_grip",
     "error = abs(temp_c - ideal_c); ratio = error / band_c if band_c > 0 else (0 if error == "
     "0 else 1); max(floor_grip, 1 - ratio * ratio)",
     "Grip fraction for nonnegative temperature band and floor fraction, zero band requires "
     "exact ideal.",
     "Widen band for casual tire management.",
     [(60, 60, 0, 0.5, 1), (70, 60, 20, 0.5, 0.75), (20, 60, 10, 0.5, 0.5)]),
    ("handling", "camber-thrust", "tilt_rad normal_n gain limit_n",
     "force = sin(tilt_rad) * normal_n * gain; min(limit_n, max(-limit_n, force))",
     "Signed lateral N from wheel tilt with nonnegative load, gain and force cap.",
     "Lower cap to prevent excessive corner boost.",
     [(0, 10, 1, 3, 0), (1.570796327, 10, 1, 3, 3), (-1.570796327, 4, 0.5, 3, -2)]),
    ("handling", "differential-lock", "left_rad_s right_rad_s lock_fraction capacity_nm gain",
     "bias = (left_rad_s - right_rad_s) * gain; lock_fraction * max(-capacity_nm, "
     "min(capacity_nm, bias))",
     "Torque Nm moved left to right with nonnegative capacity and gain per rad/s.",
     "Increase lock to resist one wheel spinning.",
     [(5, 5, 1, 10, 2, 0), (10, 2, 0.5, 10, 2, 5), (1, 3, 1, 10, 2, -4)]),
    ("handling", "road-crown", "offset_m half_width_m drop_m",
     "u = min(1, abs(offset_m) / half_width_m) if half_width_m > 0 else 0; -drop_m * u * u",
     "Road height offset m on parabolic crown with nonnegative width and edge drop, zero width "
     "is flat.",
     "Raise drop to emphasize lane edges.",
     [(0, 5, 1, 0), (-2, 4, 1, -0.25), (6, 4, 2, -2)]),
    ("handling", "rumble-strip", "distance_m spacing_m height_m contact",
     "phase = distance_m / spacing_m if spacing_m > 0 else 0; height_m * contact * (1 - "
     "cos(6.283185307179586 * phase)) * 0.5",
     "Wheel bump m at signed station with contact flag and nonnegative height and spacing, "
     "zero spacing is flat.",
     "Shorten spacing for faster vibration.",
     [(0, 4, 2, 1, 0), (2, 4, 2, 1, 2), (1, 4, 2, 1, 1)]),
    ("handling", "curb-trip", "side_mps lip_m radius_m loss",
     "fraction = min(1, lip_m / radius_m) if radius_m > 0 else 1; side_mps * (1 - loss * "
     "fraction)",
     "Remaining lateral m/s after curb strike with loss fraction and nonnegative lip and wheel "
     "radius, zero radius takes full loss.",
     "Lower loss for forgiving apex cuts.",
     [(4, 1, 2, 1, 2), (-4, 0, 1, 1, -4), (3, 1, 0, 1, 0)]),
    # Drivetrain
    ("drivetrain", "torque-curve", "rpm peak_rpm peak_nm redline",
     "rise = rpm / peak_rpm if peak_rpm > 0 else 1; fall = (redline - rpm) / (redline - "
     "peak_rpm) if redline > peak_rpm else 0; peak_nm * max(0, min(rise, fall))",
     "Triangular engine torque Nm for nonnegative RPM and peak torque, invalid redline cuts "
     "power.",
     "Move peak earlier for low speed pull.",
     [(0, 4, 8, 8, 0), (4, 4, 8, 8, 8), (7, 4, 8, 8, 2)]),
    ("drivetrain", "gear-ratio", "engine_nm ratio final_drive efficiency",
     "shaft = engine_nm * ratio; shaft * final_drive * efficiency",
     "Wheel torque Nm for signed gear ratio, nonnegative final drive and efficiency fraction.",
     "Use negative ratios for reverse and zero for neutral.",
     [(50, 0, 4, 1, 0), (50, -2, 4, 0.5, -200), (40, 3, 2, 1, 240)]),
    ("drivetrain", "manual-transmission", "gear change clutch_open top_gear",
     "requested = gear + change; max(-1, min(top_gear, requested)) if clutch_open > 0 else "
     "gear",
     "Next gear from reverse -1 through neutral 0 to top, change is -1, 0 or 1 and clutch flag "
     "enables shifts.",
     "Keep clutch closed during shift cooldown.",
     [(0, -1, 1, 5, -1), (2, 1, 0, 5, 2), (5, 1, 1, 5, 5)]),
    ("drivetrain", "automatic-shift", "rpm low high gear top_gear",
     "gear + 1 if rpm >= high and gear < top_gear else (gear - 1 if rpm < low and gear > 1 "
     "else gear)",
     "Next forward gear in 1 through top for nonnegative RPM and ordered low and high "
     "thresholds.",
     "Separate thresholds to avoid repeated shifting.",
     [(5, 2, 5, 2, 4, 3), (1, 2, 5, 2, 4, 1), (2, 2, 5, 2, 4, 2)]),
    ("drivetrain", "engine-braking", "rpm idle drag_nm throttle clutch",
     "overrun = max(0, rpm - idle); drag_nm * clutch * (1 - throttle) * overrun / rpm if rpm > "
     "0 else 0",
     "Retarding torque magnitude Nm for nonnegative RPM, idle RPM and drag, throttle and "
     "clutch engagement fractions.",
     "Increase drag to slow faster on lift off.",
     [(0, 0, 5, 0, 1, 0), (4, 1, 8, 0, 1, 6), (4, 1, 8, 0.5, 1, 3)]),
    ("drivetrain", "clutch-slip", "engine_rad_s shaft_rad_s stiffness capacity_nm engagement",
     "limit_nm = capacity_nm * engagement; max(-limit_nm, min(limit_nm, stiffness * "
     "(engine_rad_s - shaft_rad_s)))",
     "Transmitted Nm for signed rates, nonnegative stiffness per rad/s and capacity, "
     "engagement fraction.",
     "Lower capacity to prolong launch slip.",
     [(4, 1, 2, 4, 1, 4), (1, 4, 2, 4, 0, 0), (1, 2, 2, 4, 1, -2)]),
    ("drivetrain", "rev-limiter", "rpm ceiling_rpm remaining_ticks hold_ticks",
     "0 if hold_ticks == 0 else hold_ticks if rpm >= ceiling_rpm and remaining_ticks == 0 else max(0, remaining_ticks - 1)",
     "Remaining fuel cut ticks including this tick for nonnegative RPM and positive ceiling, "
     "zero hold disables and one firing tick separates cuts.",
     "Increase hold ticks for longer audible interruptions.",
     [(5, 5, 0, 3, 3), (6, 5, 1, 3, 0), (4, 5, 3, 3, 2), (4, 5, 0, 3, 0),
      (6, 5, 3, 0, 0)]),
    ("drivetrain", "turbo-spool", "pressure throttle rpm full_rpm rise bleed dt",
     "goal = throttle * min(1, rpm / full_rpm) if full_rpm > 0 else throttle; goal + (pressure "
     "- goal) * exp(-dt * (rise if goal > pressure else bleed))",
     "Boost fraction from pressure and throttle fractions with nonnegative RPM and response "
     "rates per second, zero full RPM removes speed gate.",
     "Raise bleed for sharper lift off.",
     [(0, 1, 4, 4, 1, 1, 0, 0), (1, 0, 4, 4, 1, 1, 1, 0.3678794412), (0.5, 1, 2, 4, 1, 1, 1, 0.5)]),
    ("drivetrain", "launch-control", "rpm target_rpm pedal staged",
     "error = max(0, rpm - target_rpm); pedal * max(0, 1 - error / target_rpm) if staged == 1 "
     "and target_rpm > 0 else pedal",
     "Throttle fraction from pedal fraction and staged flag with nonnegative RPM, zero target "
     "disables.",
     "Lower target for slippery starts.",
     [(4, 4, 1, 1, 1), (6, 4, 1, 1, 0.5), (8, 4, 1, 1, 0)]),
    ("drivetrain", "differential", "torque_nm left_cap right_cap",
     "shared = min(left_cap, right_cap); min(abs(torque_nm), 2 * shared) * (1 if torque_nm >= "
     "0 else -1)",
     "Total usable Nm through an open differential with nonnegative wheel limits.",
     "Give loose surfaces smaller wheel limits.",
     [(10, 1, 5, 2), (-4, 4, 4, -4), (6, 0, 2, 0)]),
    ("drivetrain", "regen-braking", "brake_kw motor_kw room_kj dt efficiency",
     "min(room_kj, min(brake_kw, motor_kw) * dt * efficiency)",
     "Recovered kJ for nonnegative braking demand, motor limit and battery room with "
     "efficiency fraction.",
     "Reduce motor limit to reward longer stops.",
     [(10, 6, 10, 2, 0.5, 6), (10, 10, 2, 1, 1, 2), (4, 5, 0, 1, 1, 0)]),
    ("drivetrain", "brake-fade", "temp_c onset_c fade_c residual",
     "hot = max(0, temp_c - onset_c); residual + (1 - residual) * exp(-hot / fade_c) if fade_c "
     "> 0 else (residual if hot > 0 else 1)",
     "Brake strength fraction with residual fraction and nonnegative fade span C, zero span "
     "gives sudden fade.",
     "Raise onset for endurance events.",
     [(50, 50, 10, 0, 1), (60, 50, 10, 0, 0.3678794412), (60, 50, 0, 0.25, 0.25)]),
    ("drivetrain", "brake-bias", "request_n front_fraction front_cap rear_cap",
     "front = min(front_cap, request_n * front_fraction); rear = min(rear_cap, request_n * (1 "
     "- front_fraction)); front + rear",
     "Delivered braking N with fixed split and nonnegative demand and axle limits.",
     "Shift bias toward the axle with spare grip.",
     [(10, 0.5, 3, 6, 8), (10, 1, 3, 6, 3), (0, 0, 3, 6, 0)]),
    ("drivetrain", "fuel-injection", "fuel_ml idle_ml_s power_kw ml_per_kj dt cutoff",
     "burn = (idle_ml_s + power_kw * ml_per_kj) * dt; fuel_ml if cutoff == 1 else max(0, "
     "fuel_ml - burn)",
     "Remaining ml with nonnegative fuel, idle rate, power and fuel intensity plus cutoff "
     "flag.",
     "Increase idle cost to discourage waiting.",
     [(10, 1, 2, 1, 2, 0, 4), (3, 1, 2, 1, 2, 0, 0), (3, 1, 2, 1, 2, 1, 3)]),
    ("drivetrain", "battery-sag", "charge knee max_kw",
     "ratio = min(1, charge / knee) if knee > 0 else 1; max_kw * ratio * (2 - ratio) if charge "
     "> 0 else 0",
     "Available kW for charge and knee fractions and nonnegative peak power, zero knee holds "
     "power until empty.",
     "Raise knee to encourage earlier recharging.",
     [(0, 0, 8, 0), (0.25, 0.5, 8, 6), (1, 0.5, 8, 8)]),
    ("drivetrain", "hill-hold", "slope_n traction_n brake_n enabled",
     "min(brake_n, max(0, slope_n - traction_n)) if enabled == 1 else 0",
     "Brake assist N for enabled flag and nonnegative rollback force, uphill drive and brake "
     "limit.",
     "Limit assist to allow rollback on steep grades.",
     [(8, 2, 4, 1, 4), (4, 5, 2, 1, 0), (4, 2, 4, 1, 2)]),
    ("drivetrain", "rolling-resistance", "speed_mps grade_rad coefficient gravity dt",
     "drop = gravity * coefficient * max(0, cos(grade_rad)) * dt; max(0, speed_mps - drop) if "
     "speed_mps >= 0 else min(0, speed_mps + drop)",
     "Coasting m/s after rolling loss only, nonnegative coefficient and gravity in m/s "
     "squared, grade within quarter turn of flat.",
     "Increase coefficient in sand.",
     [(4, 0, 0.5, 10, 1, 0), (-8, 0, 0.5, 10, 1, -3), (8, 0, 0, 10, 1, 8)]),
    ("drivetrain", "hydroplaning", "depth_mm tread_mm speed_mps onset_mps",
     "film = max(0, depth_mm - tread_mm); risk = film * speed_mps * speed_mps; risk / (risk + "
     "onset_mps * onset_mps) if risk > 0 else 0",
     "Arcade grip loss fraction using nonnegative water and tread depths, speed and half loss "
     "speed at one mm excess.",
     "Raise onset to tame puddles.",
     [(2, 2, 4, 4, 0), (3, 2, 4, 4, 0.5), (5, 2, 4, 4, 0.75)]),
    ("drivetrain", "vehicle-damage-model", "integrity impact_mps threshold_mps loss panel_factor",
     "excess = max(0, impact_mps - threshold_mps); max(0, integrity - loss * excess * excess * "
     "panel_factor)",
     "Remaining integrity fraction for nonnegative normal impact speed, threshold, loss per "
     "squared m/s and panel multiplier.",
     "Increase threshold to forgive parking bumps.",
     [(1, 2, 2, 1, 1, 1), (1, 4, 2, 0.125, 1, 0.5), (0.5, 4, 2, 1, 1, 0)]),
    ("drivetrain", "tow-hitch", "gap_m slack_m separating_mps stiffness damping limit_n",
     "extension = max(0, gap_m - slack_m); min(limit_n, max(0, extension * stiffness + "
     "separating_mps * damping)) if extension > 0 else 0",
     "Tension N with nonnegative lengths, stiffness N/m, damping N per m/s and cap, positive "
     "speed stretches.",
     "Increase slack for delayed trailer pull.",
     [(1, 1, 2, 3, 2, 10, 0), (2, 1, 1, 3, 2, 10, 5), (4, 1, 2, 3, 2, 10, 10)]),
    # Racing
    ("racing", "racing-line", "progress outside_m apex_m apex_fraction",
     "u = progress / apex_fraction if progress < apex_fraction and apex_fraction > 0 else ((1 "
     "- progress) / (1 - apex_fraction) if apex_fraction < 1 else 1); outside_m + (apex_m - "
     "outside_m) * u * u * (3 - 2 * u)",
     "Signed target offset m at corner progress fraction using smooth entry and exit, endpoint "
     "apex skips that leg.",
     "Move apex later for a straighter exit.",
     [(0, 4, -2, 0.5, 4), (0.5, 4, -2, 0.5, -2), (0.75, 4, -2, 0.5, 1)]),
    ("racing", "slipstreaming", "gap_m offset_m reach_m width_m saving",
     "along = max(0, 1 - gap_m / reach_m) if reach_m > 0 else 0; across = max(0, 1 - "
     "abs(offset_m) / width_m) if width_m > 0 else 0; 1 - saving * along * across",
     "Drag multiplier at nonnegative trailing gap and signed offset, saving fraction, zero "
     "reach or half width disables wake.",
     "Widen wake to help overtaking.",
     [(0, 0, 10, 2, 0.5, 0.5), (5, 1, 10, 2, 0.5, 0.875), (10, 0, 10, 2, 1, 1)]),
    ("racing", "nitrous-boost", "reserve_s pressed dt extra_mps2 headroom_mps",
     "min(headroom_mps, extra_mps2 * min(dt, reserve_s)) if pressed == 1 else 0",
     "Speed gain m/s from boost flag with nonnegative reserve, acceleration and speed "
     "headroom, drain used seconds separately.",
     "Reduce acceleration to favor longer straights.",
     [(1, 1, 2, 4, 8, 4), (2, 1, 2, 4, 5, 5), (1, 0, 1, 4, 5, 0)]),
    ("racing", "boost-start", "press_ms early_ms late_ms bonus_mps",
     "window = early_ms if press_ms < 0 else late_ms; bonus_mps * max(0, 1 - abs(press_ms) / "
     "window) if window > 0 else (bonus_mps if press_ms == 0 else 0)",
     "Launch bonus m/s at signed press time relative to green, nonnegative windows and bonus.",
     "Narrow early window to discourage guessing.",
     [(-50, 100, 200, 4, 2), (0, 0, 0, 4, 4), (200, 100, 200, 4, 0)]),
    ("racing", "rubber-banding-racing", "deficit_m dead_m range_m max_bonus",
     "gap = max(0, deficit_m - dead_m); 1 + max_bonus * gap / (range_m + gap) if gap > 0 else "
     "1",
     "Pace multiplier for positive distance behind leader with nonnegative dead zone and half "
     "bonus range and fractional max bonus.",
     "Increase dead zone to protect close duels.",
     [(5, 5, 5, 0.5, 1), (10, 5, 5, 0.5, 1.25), (20, 5, 5, 0.5, 1.375)]),
    ("racing", "ghost-car", "start_m finish_m elapsed_ms interval_ms reset",
     "u = min(1, elapsed_ms / interval_ms) if interval_ms > 0 else 1; start_m if reset == 1 "
     "and u < 1 else start_m + (finish_m - start_m) * u",
     "Replay coordinate m between samples with nonnegative elapsed and interval, reset flag "
     "delays teleport to endpoint.",
     "Mark respawn samples to avoid ghost streaks.",
     [(2, 10, 5, 10, 0, 6), (2, 10, 5, 10, 1, 2), (2, 10, 0, 0, 1, 10)]),
    ("racing", "track-limits", "outside_wheels wheels elapsed_ms grace_ms gained",
     "1 if wheels > 0 and outside_wheels >= wheels and (elapsed_ms > grace_ms or gained == 1) "
     "else 0",
     "Penalty flag for all wheels off course beyond grace or with an advantage, nonnegative "
     "times.",
     "Increase grace to tolerate brief excursions.",
     [(4, 4, 50, 50, 0, 0), (4, 4, 50, 50, 1, 1), (3, 4, 80, 50, 1, 0)]),
    ("racing", "vehicle-reset", "stuck_s timeout_s inverted requested clear",
     "2 if requested == 1 and clear == 1 else (1 if clear == 1 and inverted == 1 and stuck_s "
     ">= timeout_s else 0)",
     "Reset code 2 manual, 1 automatic, 0 wait using flags and nonnegative times.",
     "Extend timeout for self recovery.",
     [(3, 3, 1, 0, 1, 1), (0, 3, 0, 1, 1, 2), (5, 3, 1, 1, 0, 0)]),
    ("racing", "pit-stop", "entry_s fuel_l flow_lps wheels wheel_s parallel",
     "fuel_s = fuel_l / flow_lps if flow_lps > 0 else 0; tire_s = wheels * wheel_s; entry_s + "
     "(max(fuel_s, tire_s) if parallel == 1 else fuel_s + tire_s) if flow_lps > 0 or fuel_l == "
     "0 else -1",
     "Total pit seconds or -1 for impossible refuel, nonnegative volumes, flow and durations "
     "with parallel service flag.",
     "Allow parallel work to encourage tire swaps.",
     [(2, 6, 2, 2, 2, 1, 6), (2, 6, 2, 2, 2, 0, 9), (2, 1, 0, 0, 0, 1, -1)]),
    ("racing", "drifting", "speed_mps slip_rad minimum_mps start_rad spin_rad",
     "span = spin_rad - start_rad; u = (abs(slip_rad) - start_rad) / span if span > 0 else 0; "
     "max(0, 4 * u * (1 - u)) if speed_mps >= minimum_mps else 0",
     "Drift quality fraction peaking midway between nonnegative entry and spin angles, "
     "nonnegative speeds and empty band scores zero.",
     "Raise minimum to exclude donuts.",
     [(5, 0.5, 5, 0, 1, 1), (4, 0.5, 5, 0, 1, 0), (5, 1, 5, 0, 1, 0)]),
    ("racing", "drift-chain", "points quality meters multiplier crashed banked",
     "earned = points + quality * meters * multiplier; "
     f"0 if crashed == 1 else ({boundary('earned', 'floor')} if banked == 1 else earned)",
     "Running points or whole payout on bank flag, crash wipes both, nonnegative points, "
     "travel and points/m with quality fraction.",
     "Pay higher multipliers for linked corners.",
     [(1, 0.5, 3, 1, 0, 0, 2.5), (1, 0.5, 3, 1, 0, 1, 2), (1, 1, 3, 1, 1, 1, 0),
      (0, 0.29, 100, 1, 0, 1, 29), (0, 0.2899, 100, 1, 0, 1, 28)]),
    ("racing", "lap-crossing", "before_m after_m dt_ms valid",
     "travel = after_m - before_m; dt_ms * (-before_m / travel) if before_m < 0 and after_m >= "
     "0 and travel > 0 and valid == 1 else -1",
     "Milliseconds into nonnegative step at valid forward finish crossing from signed plane "
     "distances or -1 if none.",
     "Clear valid flag until all sectors pass.",
     [(-1, 3, 20, 1, 5), (-1, 0, 20, 1, 20), (0, 1, 20, 1, -1)]),
    ("racing", "race-progress", "laps station_m lap_m checkpoint_m lookahead_m",
     "allowed = min(lap_m, checkpoint_m + lookahead_m); laps * lap_m + min(allowed, max(0, "
     "station_m))",
     "Rank distance m capped beyond last checkpoint for signed station and nonnegative lap, "
     "checkpoint and lookahead lengths.",
     "Shorten lookahead near shortcuts.",
     [(2, 50, 100, 20, 10, 230), (1, -1, 100, 0, 10, 100), (0, 99, 100, 90, 20, 99)]),
    ("racing", "time-trial", "best_ms run_ms penalties_ms valid",
     "total = run_ms + penalties_ms; total if valid == 1 and (best_ms == 0 or total < best_ms) "
     "else best_ms",
     "Best time ms with zero for unset, positive runs and nonnegative best and penalties, "
     "validity flag.",
     "Use fixed penalties to keep imperfect runs competitive.",
     [(0, 50, 5, 1, 55), (60, 58, 5, 1, 60), (60, 40, 0, 0, 60)]),
    ("racing", "elimination-race", "racers rank cut_count at_cut",
     "survivors = max(1, racers - cut_count); 1 if at_cut == 1 and rank > survivors else 0",
     "Elimination flag on cut tick for one based rank in a nonempty field, ties resolved by "
     "host.",
     "Increase cut count to shorten heats.",
     [(5, 4, 2, 1, 1), (5, 3, 2, 1, 0), (1, 1, 2, 1, 0)]),
    ("racing", "grand-prix", "rank field_size wins_bonus classified",
     "base = max(0, field_size + 1 - rank); base + (wins_bonus if rank == 1 else 0) if "
     "classified == 1 else 0",
     "Championship points for one based finish rank and classification flag with nonnegative "
     "win bonus.",
     "Raise bonus to favor wins over consistency.",
     [(1, 8, 3, 1, 11), (8, 8, 3, 1, 1), (2, 8, 3, 0, 0)]),
    ("racing", "pit-window", "laps_left loss_ms wear_ms stop_ms",
     "savings = laps_left * loss_ms + wear_ms * laps_left * max(0, laps_left - 1) * 0.5; "
     "savings - stop_ms",
     "Net ms saved by pitting now with nonnegative first lap gain, additional gain per lap and "
     "stop cost.",
     "Add transit delays to stop cost for busy lanes.",
     [(0, 10, 2, 20, -20), (3, 10, 2, 20, 16), (2, 5, 0, 10, 0)]),
    ("racing", "wrong-way", "forward_dot speed_mps min_mps timer dt",
     "timer + dt if forward_dot < 0 and speed_mps >= min_mps else max(0, timer - 2 * dt)",
     "Wrong way warning seconds from heading dot in [-1,1], nonnegative speeds and timer.",
     "Raise minimum speed to ignore reversing out of barriers.",
     [(-1, 5, 5, 1, 1, 2), (0, 5, 5, 1, 1, 0), (1, 5, 5, 4, 1, 2)]),
    ("racing", "corner-speed", "radius_m lateral_mps2 bank_bonus straight_mps",
     "min(straight_mps, sqrt(radius_m * lateral_mps2 * (1 + bank_bonus))) if radius_m > 0 else "
     "straight_mps",
     "AI target m/s with nonnegative radius, acceleration and speed cap, fractional banking "
     "bonus, zero radius encodes straight.",
     "Lower lateral budget for cautious rivals.",
     [(4, 4, 0, 10, 4), (0, 4, 0, 10, 10), (9, 9, 0, 6, 6)]),
    ("racing", "photo-finish", "leader_us rival_us tie_us",
     "delta = rival_us - leader_us; 0 if abs(delta) <= tie_us else (1 if delta > 0 else -1)",
     "Result 1 lead car wins, -1 rival wins, 0 tie for nonnegative integer microsecond times "
     "and tolerance.",
     "Match tolerance to replay precision.",
     [(100, 105, 5, 0), (100, 106, 5, 1), (110, 100, 5, -1)]),
    # Traffic
    ("traffic", "following-gap", "speed_mps closing_mps buffer_m headway_s comfort_mps2",
     "base = buffer_m + speed_mps * headway_s; base + speed_mps * max(0, closing_mps) / (2 * "
     "comfort_mps2) if comfort_mps2 > 0 else base",
     "NPC desired gap m for nonnegative speed, buffer, time and comfort, positive closing adds "
     "margin unless comfort is zero.",
     "Raise headway for sparse traffic.",
     [(0, 2, 3, 2, 1, 3), (4, 2, 3, 2, 2, 13), (4, -2, 3, 2, 2, 11)]),
    ("traffic", "car-following", "free_mps2 speed_mps target_mps gap_m desired_m",
     "pace = speed_mps / target_mps if target_mps > 0 else 1; crowd = desired_m / gap_m if "
     "gap_m > 0 else 1; free_mps2 * max(-1, 1 - pace * pace - crowd * crowd) if gap_m > 0 and "
     "target_mps > 0 else -free_mps2",
     "Arcade traffic acceleration m/s squared for nonnegative speeds, distances and "
     "acceleration cap.",
     "Raise desired gap for earlier slowing.",
     [(4, 0, 4, 4, 2, 3), (4, 4, 4, 4, 2, -1), (4, 2, 4, 0, 2, -4)]),
    ("traffic", "lane-change", "gain_mps follower_loss_mps politeness threshold_mps clear",
     "1 if clear == 1 and gain_mps - politeness * follower_loss_mps > threshold_mps else 0",
     "Change flag for signed speed gain, nonnegative follower loss and threshold, politeness "
     "fraction and clearance flag.",
     "Raise threshold to cut weaving.",
     [(3, 2, 0.5, 2, 1, 0), (4, 2, 0.5, 2, 1, 1), (5, 0, 0, 1, 0, 0)]),
    ("traffic", "merge-slot", "arrival_ms previous_ms next_ms clearance_ms",
     "max(previous_ms + clearance_ms, arrival_ms) if max(previous_ms + clearance_ms, "
     "arrival_ms) <= next_ms - clearance_ms else -1",
     "Earliest merge ms in bounded gap or -1, nonnegative timestamps and clearance.",
     "Increase clearance for long vehicles.",
     [(2, 1, 8, 2, 3), (6, 1, 8, 2, 6), (7, 1, 8, 2, -1)]),
    ("traffic", "zipper-merge", "main_count ramp_count last_ramp",
     "2 if ramp_count > 0 and (main_count == 0 or last_ramp == 0) else (1 if main_count > 0 "
     "else 0)",
     "Next queue 2 ramp, 1 main or 0 empty with previous ramp flag.",
     "Seed last ramp to favor main road initially.",
     [(1, 1, 0, 2), (1, 1, 1, 1), (0, 0, 1, 0)]),
    ("traffic", "signal-phase", "clock_ms offset_ms green_ms amber_ms red_ms",
     "cycle = green_ms + amber_ms + red_ms; time = clock_ms + offset_ms; phase = time - cycle "
     "* floor(time / cycle) if cycle > 0 else 0; 2 if phase < green_ms else (1 if phase < "
     "green_ms + amber_ms else 0)",
     "Signal 2 green, 1 amber or 0 red from signed integer offset and nonnegative integer "
     "clock and durations in ms.",
     "Stagger offsets along busy roads.",
     [(0, -1, 3, 1, 2, 0), (3, 0, 3, 1, 2, 1), (6, 0, 3, 1, 2, 2)]),
    ("traffic", "signal-extension", "queue passed_ms minimum_ms maximum_ms per_car_ms",
     "target = min(maximum_ms, minimum_ms + queue * per_car_ms); max(0, target - passed_ms)",
     "Remaining green ms for queued cars and nonnegative timings with minimum at most maximum.",
     "Increase per car time to drain long queues.",
     [(3, 2, 5, 10, 2, 8), (0, 5, 5, 10, 2, 0), (1, 1, 5, 10, 2, 6)]),
    ("traffic", "intersection-claim", "priority other_priority arrival_tick other_tick blocked",
     "1 if blocked == 0 and (priority > other_priority or (priority == other_priority and "
     "arrival_tick < other_tick)) else 0",
     "Claim flag for priority scores and arrival ticks, blocked flag vetoes, host breaks exact "
     "ties.",
     "Use larger scores for transit priority.",
     [(2, 1, 5, 1, 0, 1), (1, 1, 2, 2, 0, 0), (1, 1, 1, 2, 1, 0)]),
    ("traffic", "turn-lane", "offset_m width_m lanes",
     "position = offset_m / width_m if width_m > 0 else -1; "
     f"slot = {boundary('position', 'floor')}; "
     "slot if slot >= 0 and slot < lanes else -1",
     "Zero based lane or -1 outside road, signed offset from left edge and nonnegative lane "
     "width.",
     "Shift offset origin for temporary lanes.",
     [(0, 3, 2, 0), (3, 3, 2, 1), (6, 3, 2, -1),
      (9.6, 3.2, 3, -1), (9.6, 3.2, 4, 3), (9.599, 3.2, 3, 2)]),
    ("traffic", "lane-center", "lane lanes width_m shoulder_m",
     "shoulder_m + (lane + 0.5) * width_m if lane >= 0 and lane < lanes else -1",
     "Center m from road edge for zero based lane index and nonnegative widths or -1 if "
     "missing.",
     "Increase shoulder for parked cars.",
     [(0, 2, 4, 1, 3), (1, 2, 4, 1, 7), (2, 2, 4, 1, -1),
      (-1, 2, 4, 1, -1)]),
    ("traffic", "queue-spillback", "cars car_m gap_m storage_m",
     "max(0, cars * car_m + max(0, cars - 1) * gap_m - storage_m)",
     "Overflow m for uniform stopped traffic and nonnegative lengths.",
     "Increase storage to keep intersections clear.",
     [(0, 4, 1, 0, 0), (3, 4, 1, 10, 4), (2, 4, 1, 9, 0)]),
    ("traffic", "traffic-congestion", "free_s demand capacity delay",
     "ratio = demand / capacity if capacity > 0 else 0; square = ratio * ratio; free_s * (1 + "
     "delay * square * square) if capacity > 0 else -1",
     "Travel seconds or -1 on closed links, nonnegative free time and delay multiplier, demand "
     "and capacity in vehicles per tick.",
     "Reduce delay to soften peak crowding.",
     [(10, 0, 4, 1, 10), (10, 8, 4, 0.5, 90), (10, 1, 0, 1, -1)]),
    ("traffic", "route-diversion", "usual_s alternate_s switch_s saved_s",
     "benefit = usual_s - alternate_s - switch_s; 1 if benefit > saved_s and alternate_s > 0 "
     "else 0",
     "Divert flag for nonnegative route times, switch cost and minimum saving, zero alternate "
     "means unavailable.",
     "Raise minimum saving to stabilize route choices.",
     [(10, 5, 2, 3, 0), (10, 4, 2, 3, 1), (10, 0, 1, 1, 0)]),
    ("traffic", "parking-fit", "bay_m car_m clearance_m angle_rad",
     "usable = bay_m * max(0, cos(angle_rad)); usable - car_m - 2 * clearance_m",
     "Signed spare m along car axis using projected bay length only, nonnegative dimensions "
     "and heading error within quarter turn.",
     "Add clearance to prefer straighter parking.",
     [(6, 4, 1, 0, 0), (8, 4, 1, 0, 2), (6, 4, 1, 1.570796327, -6)]),
    ("traffic", "parking-search", "occupied spaces tries",
     "fraction = min(1, occupied / spaces) if spaces > 0 else 1; 1 - pow(fraction, tries) if "
     "tries > 0 else 0",
     "Chance to find space in independent random probes with replacement.",
     "Raise tries for patient drivers.",
     [(1, 2, 2, 0.75), (0, 2, 1, 1), (0, 0, 1, 0)]),
    ("traffic", "road-toll", "distance_m block_m cents_per_block cap_cents",
     "blocks = ceil(distance_m / block_m) if block_m > 0 else 0; min(cap_cents, blocks * "
     "cents_per_block)",
     "Toll cents for whole meter counts, zero block disables charges.",
     "Lower cap to attract long trips.",
     [(0, 5, 3, 10, 0), (6, 5, 3, 10, 6), (20, 5, 3, 10, 10)]),
    ("traffic", "bus-bunching", "front_s rear_s max_hold_s",
     "min(max_hold_s, max(0, (rear_s - front_s) * 0.5))",
     "Stop hold seconds to equalize nonnegative time gaps to previous and following buses with "
     "nonnegative limit.",
     "Cap holds to protect onboard passengers.",
     [(2, 8, 5, 3), (8, 2, 5, 0), (2, 10, 1, 1)]),
    ("traffic", "timed-transfer", "feeder_ms walk_ms departure_ms max_hold_ms",
     "late = feeder_ms + walk_ms - departure_ms; max(0, late) if late <= max_hold_ms else -1",
     "Required hold ms or -1 for missed connection using nonnegative arrival, walk, departure "
     "and limit.",
     "Increase hold limit at sparse stops.",
     [(4, 2, 8, 2, 0), (8, 2, 8, 2, 2), (9, 2, 8, 2, -1)]),
    ("traffic", "bus-dwell", "board alight board_ms alight_ms doors open_ms",
     "groups = ceil(board / doors) if doors > 0 else 0; open_ms + max(groups * board_ms, "
     "alight * alight_ms) if doors > 0 else -1",
     "Stop ms for parallel entry doors and one exit with nonnegative times, -1 if no entry "
     "door.",
     "Increase boarding time for cash fares.",
     [(5, 2, 2, 1, 2, 1, 7), (0, 3, 2, 3, 2, 1, 10), (0, 0, 1, 1, 0, 1, -1)]),
    ("traffic", "depot", "idle bays ready dispatch_limit",
     "available = min(idle, ready); min(dispatch_limit, max(0, available - max(0, idle - "
     "bays)))",
     "Vehicles dispatchable this tick when overflow idle vehicles block ready bays, ready "
     "count is a subset of idle.",
     "Expand bays to reduce yard congestion.",
     [(5, 4, 3, 3, 2), (3, 3, 3, 1, 1), (0, 3, 0, 1, 0)]),
    # Rail
    ("rail", "track-gauge", "vehicle_mm track_mm dual_mm",
     "1 if track_mm > 0 and (vehicle_mm == track_mm or vehicle_mm == dual_mm) and vehicle_mm > "
     "0 else 0",
     "Compatibility flag for integer gauge counts in mm, zero means absent.",
     "Set dual gauge to zero on single gauge lines.",
     [(10, 10, 0, 1), (8, 10, 8, 1), (0, 10, 0, 0)]),
    ("rail", "block-signaling", "occupied next_busy locked_out",
     "0 if occupied == 1 or locked_out == 1 else (1 if next_busy == 1 else 2)",
     "Aspect 0 stop, 1 caution or 2 proceed from block occupancy and route exclusion flags.",
     "Treat unseen blocks as occupied for conservative NPCs.",
     [(1, 0, 0, 0), (0, 1, 0, 1), (0, 0, 0, 2)]),
    ("rail", "track-reservation", "owner train clear requested",
     "owner if owner > 0 and owner != train else (train if requested == 1 and (clear == 1 or "
     "owner == train) else 0)",
     "Next owner ID with zero unclaimed, positive train ID, clear and request flags, process "
     "one claimant at a time.",
     "Keep request active until tail clears.",
     [(0, 2, 1, 1, 2), (3, 2, 1, 1, 3), (2, 2, 0, 0, 0)]),
    ("rail", "passing-loop", "length_a length_b loop_m margin_m priority_a",
     "room = loop_m - margin_m; 1 if length_a <= room and (length_b > room or priority_a == 0) "
     "else (2 if length_b <= room else 0)",
     "Train to sidetrack 1 A, 2 B or 0 neither for nonnegative lengths in meters and through "
     "priority A flag.",
     "Increase margin for long stopping animations.",
     [(6, 5, 6, 0, 1, 2), (4, 6, 6, 1, 1, 1), (6, 6, 6, 1, 0, 0)]),
    ("rail", "rail-junction", "current_branch target_branch locked throw_done",
     "current_branch if locked == 1 or target_branch == current_branch else (target_branch if "
     "throw_done == 1 else -1)",
     "Usable zero based branch or -1 while moving with lock and completion flags.",
     "Delay completion for slower switches.",
     [(1, 2, 1, 0, 1), (1, 2, 0, 0, -1), (1, 2, 0, 1, 2)]),
    ("rail", "train-consist", "engines coaches engine_m coach_m coupler_m",
     "joints = max(0, engines + coaches - 1); engines * engine_m + coaches * coach_m + joints "
     "* coupler_m",
     "Total train m for engine and coach counts and nonnegative body lengths and coupler gaps.",
     "Count coupler slack when testing short sidings.",
     [(0, 0, 5, 3, 1, 0), (1, 2, 5, 3, 1, 13), (2, 0, 5, 3, 1, 11)]),
    ("rail", "full-load-order", "loaded capacity waiting_s timeout_s",
     "1 if capacity > 0 and loaded >= capacity else (2 if timeout_s > 0 and waiting_s >= "
     "timeout_s else 0)",
     "Dispatch code 1 full, 2 timed out or 0 wait, nonnegative seconds with zero disabling "
     "timeout.",
     "Use timeout to release low demand trains.",
     [(5, 5, 0, 0, 1), (4, 5, 2, 2, 2), (0, 0, 2, 0, 0)]),
    ("rail", "rail-brake-wave", "wagon lag_ms since_ms ramp_ms",
     "local = since_ms - wagon * lag_ms; min(1, local / ramp_ms) if local >= 0 and ramp_ms > 0 "
     "else (1 if local >= 0 else 0)",
     "Brake fraction on zero based wagon for nonnegative propagation lag per wagon, elapsed "
     "and ramp times.",
     "Increase lag to exaggerate long train compression.",
     [(2, 3, 5, 2, 0), (2, 3, 7, 2, 0.5), (2, 3, 6, 0, 1)]),
    ("rail", "rail-coupler", "stretch_m slack_m stiffness tension_cap compression_cap",
     "pull = max(0, stretch_m - slack_m); push = min(0, stretch_m + slack_m); "
     "max(-compression_cap, min(tension_cap, (pull + push) * stiffness))",
     "Signed force N positive in tension for signed displacement and nonnegative slack, "
     "stiffness N/m and caps in N.",
     "Increase slack to show shunting jolts.",
     [(1, 1, 4, 5, 6, 0), (3, 1, 4, 5, 6, 5), (-2, 1, 4, 5, 6, -4)]),
    ("rail", "locomotive-effort", "speed_mps power_kw adhesion_kn resistance_kn",
     "drive = min(adhesion_kn, power_kw / speed_mps) if speed_mps > 0 else (adhesion_kn if "
     "power_kw > 0 else 0); drive - resistance_kn",
     "Net forward kN for nonnegative speed, power, adhesion and train resistance using full "
     "starting effort.",
     "Lower adhesion on wet rails.",
     [(0, 10, 4, 2, 2), (5, 10, 4, 2, 0), (10, 10, 4, 2, -1)]),
    ("rail", "rail-grade", "mass_t rise_m run_m gravity",
     "length = sqrt(rise_m * rise_m + run_m * run_m); mass_t * gravity * rise_m / length if "
     "length > 0 else 0",
     "Uphill resistance kN for signed rise and nonnegative tonnes, horizontal run and gravity "
     "m/s squared, zero on empty segment.",
     "Scale gravity for steeper fictional grades.",
     [(2, 3, 4, 10, 12), (2, -3, 4, 10, -12), (2, 0, 0, 10, 0)]),
    ("rail", "train-overhang", "radius_m bogie_span_m",
     "half = bogie_span_m * 0.5; radius_m - sqrt(max(0, radius_m * radius_m - half * half)) if "
     "half <= radius_m else -1",
     "Midbody inward offset m on circular rail for nonnegative radius and bogie spacing or -1 "
     "if impossible.",
     "Shorten spacing to fit tighter curves.",
     [(5, 6, 1), (5, 10, 5), (4, 10, -1)]),
    ("rail", "switch-clearance", "nose_m train_m switch_end_m margin_m",
     "tail = nose_m - train_m; 1 if tail >= switch_end_m + margin_m else 0",
     "Release flag on forward track with signed nose and switch stations and nonnegative "
     "length and margin.",
     "Increase margin for buffered route release.",
     [(10, 4, 5, 1, 1), (9, 4, 5, 1, 0), (0, 1, -2, 1, 1)]),
    ("rail", "rail-headway", "block_m train_m speed_mps release_s",
     "(block_m + train_m) / speed_mps + release_s if speed_mps > 0 else -1",
     "Minimum simulated dispatch interval s for constant nonnegative speed, lengths and "
     "release delay or -1 if stopped.",
     "Shorten blocks to raise throughput.",
     [(10, 5, 5, 2, 5), (10, 0, 2, 1, 6), (10, 5, 0, 2, -1)]),
    ("rail", "station-skip", "waiting exiting mandatory late_s threshold_s",
     "1 if waiting + exiting == 0 and mandatory == 0 and late_s > threshold_s else 0",
     "Skip flag for empty optional call with signed lateness and nonnegative threshold "
     "seconds.",
     "Raise threshold to keep advertised stops.",
     [(0, 0, 0, 5, 4, 1), (0, 1, 0, 5, 4, 0), (0, 0, 0, 4, 4, 0)]),
    ("rail", "rail-turntable", "incoming_rad outgoing_rad rate_rad_s lock_s",
     "delta = abs(outgoing_rad - incoming_rad); angle = min(delta, 6.283185307179586 - delta); "
     "angle / rate_rad_s + lock_s if rate_rad_s > 0 else (lock_s if angle == 0 else -1)",
     "Shortest rotation seconds for headings in [0,2 pi), nonnegative rate and locking time or "
     "-1 if stalled.",
     "Increase lock delay for heavier stock.",
     [(0, 0, 0, 2, 2), (0, 1, 0, 2, -1), (0, 5, 1, 1, 2.2831853072)]),
    ("rail", "rail-yard-split", "wagons destination_run keep cut_allowed",
     "destination_run if cut_allowed == 1 and destination_run + keep <= wagons else 0",
     "Rear wagons to detach as an intact destination group with a legal cut flag and minimum "
     "through count.",
     "Reserve extra wagons for through service.",
     [(8, 4, 5, 1, 0), (8, 4, 4, 1, 4), (8, 4, 4, 0, 0)]),
    ("rail", "pantograph-contact", "wire_m reach_m min_m insulated",
     "span = reach_m - min_m; u = (wire_m - min_m) / span if span > 0 else -1; min(1, 4 * "
     "min(u, 1 - u)) if insulated == 0 and u >= 0 and u <= 1 else 0",
     "Power fraction fading near travel extremes for nonnegative wire and pickup heights, "
     "insulated flag or empty range cuts power.",
     "Widen travel to tolerate uneven overhead lines.",
     [(3, 5, 1, 0, 1), (1.5, 5, 1, 0, 0.5), (3, 5, 1, 1, 0)]),
    ("rail", "rail-crossing", "nose_m tail_m speed_mps warning_s exit_m",
     "1 if tail_m <= exit_m and (nose_m >= 0 or (nose_m >= -speed_mps * warning_s and "
     "speed_mps > 0)) else 0",
     "Game crossing animation flag from signed stations relative to entry, tail at or behind "
     "nose, nonnegative speed, warning and crossing length.",
     "Increase warning for longer gate animations.",
     [(-5, -10, 1, 5, 3, 1), (-6, -10, 1, 5, 3, 0), (10, 4, 2, 5, 3, 0)]),
]
