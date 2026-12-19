"""Game audio mixing, signal processing, spatial cues, dialogue and rhythm.

Use finite values at game scale, nonnegative whole counts and indices,
flags of 0 or 1, fractions in [0, 1] and nonnegative durations in seconds
unless named otherwise. Feed state back each step. Cases end with results.
"""

from ._rounding import boundary

RULES = [
    # Mixing
    ("mixing", "amplitude-meter", "sample floor_db",
     "max(floor_db, 20 * log(abs(sample)) / log(10)) if sample != 0 else floor_db",
     "Sample magnitude in dB relative to unity, with a nonpositive display floor for silence.",
     "Lower the floor to inspect quiet fades.",
     [(0, -80, -80), (-1, -60, 0), (0.01, -70, -40), (0.001, -40, -40)]),
    ("mixing", "ac-rms-meter", "square_sum sample_sum frames",
     "mean = sample_sum / frames if frames > 0 else 0; sqrt(max(0, square_sum / frames - mean * "
     "mean)) if frames > 0 else 0",
     "RMS amplitude after removing the block mean, using sum of squares and signed sum over the "
     "same samples. Empty blocks return zero.",
     "Compare against full RMS to detect DC offset.",
     [(4, 4, 4, 0), (2, 0, 8, 0.5), (0, 0, 0, 0), (4, 2, 4, 0.866025404)]),
    ("mixing", "crest-factor", "peak rms limit_db",
     "ratio = peak / rms if rms > 0 else 1; min(limit_db, 20 * log(max(1, ratio)) / log(10))",
     "Peak to RMS gap in dB from nonnegative magnitudes and display cap. A silent block reads "
     "zero.",
     "Use a longer window to reveal isolated transients.",
     [(1, 0.1, 40, 20), (1, 0.001, 30, 30), (0, 0, 40, 0)]),
    ("mixing", "stereo-correlation", "cross_sum left_energy right_energy",
     "denom = sqrt(left_energy) * sqrt(right_energy); max(-1, min(1, cross_sum / denom)) if "
     "denom > 0 else 0",
     "Normalized stereo dot product from summed sample products and nonnegative channel "
     "energies. A silent side returns zero.",
     "Check negative readings in mono for cancellation.",
     [(4, 4, 4, 1), (-3, 4, 9, -0.5), (0, 0, 1, 0)]),
    ("mixing", "stereo-width", "left right width",
     "mid = (left + right) / 2; side = (left - right) / 2; mid + width * side",
     "Left output from a mid side width control with nonnegative width. Exchange input channels "
     "for right output.",
     "Use zero for mono and leave headroom above unity width.",
     [(1, -1, 0, 0), (1, 0, 1, 1), (0, 1, 2, -0.5)]),
    ("mixing", "equal-power-pan", "sample pan right_side",
     "position = pan if right_side > 0 else -pan; sample * sqrt((1 + position) / 2)",
     "One stereo output from a mono sample with pan from -1 left to 1 right and a side "
     "selector.",
     "Pan direct sounds and keep diffuse returns wider.",
     [(1, -1, 0, 1), (1, -1, 1, 0), (1, 0, 1, 0.707106781)]),
    ("mixing", "surround-downmix", "front center surround rear_gain headroom",
     "sum_signal = front + center * 0.7071067811865476 + surround * rear_gain; sum_signal * "
     "headroom",
     "One stereo channel from corresponding front and surround samples plus shared center. Use "
     "fractional surround gain and headroom, omitting LFE.",
     "Reduce headroom multiplier if correlated effects clip.",
     [(1, 0, 1, 0.5, 0.5, 0.75), (0, 1, 0, 0, 1, 0.707106781), (1, 1, 1, 1, 0, 0)]),
    ("mixing", "audio-bus", "sample fader parent_gain muted solo_active soloed",
     "0 if muted > 0 or (solo_active > 0 and soloed == 0) else sample * fader * parent_gain",
     "Routed sample with nonnegative linear gains and mute taking precedence over solo.",
     "Apply parent gain once per bus hierarchy level.",
     [(1, 0.5, 0.5, 0, 0, 0, 0.25), (1, 1, 1, 1, 1, 1, 0), (-1, 1, 2, 0, 1, 0, 0), (-1, 1, 2, 0, 1, 1, -2)]),
    ("mixing", "reverb-send", "sample channel_gain send_gain pre_fader",
     "sample * send_gain * (1 if pre_fader > 0 else channel_gain)",
     "Auxiliary send sample using nonnegative linear gains before or after the channel fader.",
     "Select pre fader when fading dry sound into the room.",
     [(1, 0, 0.5, 1, 0.5), (1, 0, 0.5, 0, 0), (-1, 2, 0.25, 0, -0.5)]),
    ("mixing", "volume-slider", "position range_db muted",
     "pow(10, (position - 1) * range_db / 20) if position > 0 and muted == 0 else 0",
     "Linear gain for fractional slider travel over a nonnegative dB range with a silent bottom "
     "detent.",
     "Use a narrower range for more control near unity.",
     [(0, 40, 0, 0), (0.5, 40, 0, 0.1), (1, 40, 0, 1), (1, 40, 1, 0)]),
    ("mixing", "loudness-normalization", "measured target peak ceiling max_boost",
     "desired = min(max_boost, target - measured); min(desired, ceiling - peak)",
     "Suggested static trim in dB for supplied loudness and target in LUFS, peak and ceiling in "
     "dBTP and nonnegative boost limit.",
     "Leave extra peak margin for later processing.",
     [(-24, -16, -4, -1, 10, 3), (-10, -16, -1, -1, 6, -6), (-30, -16, -20, -1, 4, 4)]),
    ("mixing", "mix-headroom", "voices correlation",
     "power = voices * (1 + max(0, voices - 1) * correlation); 1 / sqrt(power) if power > 1 "
     "else 1",
     "Approximate per voice gain for equal power voices with common nonnegative correlation "
     "fraction. Empty groups use unity.",
     "Move correlation toward one for stacked copies of a sample.",
     [(4, 0, 0.5), (4, 1, 0.25), (0, 1, 1)]),
    ("mixing", "phase-inversion", "dry wet gain invert",
     "dry + wet * gain * (-1 if invert > 0 else 1)",
     "Parallel mix sample with nonnegative wet gain and optional polarity reversal.",
     "Invert a matched return to audition residual differences.",
     [(1, 1, 1, 1, 0), (1, 1, 1, 0, 2), (0, -1, 0.25, 1, 0.25)]),
    ("mixing", "crossfade", "outgoing incoming progress correlation",
     "a = 1 - progress; power = a * a + progress * progress + 2 * correlation * a * progress; "
     "(outgoing * a + incoming * progress) / sqrt(power)",
     "Crossfaded sample for fractional progress and estimated correlation in [0,1], assuming "
     "equal input power.",
     "Use correlation one for identical loops to avoid midpoint gain.",
     [(1, 0, 0, 0, 1), (1, 0, 0.5, 0, 0.707106781), (1, 1, 0.5, 1, 1), (1, -1, 1, 0, -1)]),
    ("mixing", "balance-control", "channel balance right_side",
     "away = -balance if right_side > 0 else balance; channel * (1 - max(0, away))",
     "Existing stereo channel sample after attenuating the opposite side, with balance from -1 "
     "left to 1 right.",
     "Keep centered stereo music at zero balance for unity on both sides.",
     [(1, 0, 0, 1), (1, 1, 0, 0), (-1, -0.25, 1, -0.75)]),
    # Dynamics
    ("dynamics", "audio-clipping", "sample negative_limit positive_limit",
     "max(-negative_limit, min(positive_limit, sample))",
     "Hard clipped sample for nonnegative negative and positive rail magnitudes.",
     "Use matched limits to avoid introducing asymmetry.",
     [(-2, 0.5, 1, -0.5), (2, 1, 0.75, 0.75), (0.2, 1, 1, 0.2)]),
    ("dynamics", "soft-clipping", "sample drive",
     "x = sample * drive; x / (1 + abs(x))",
     "Saturated sample approaching signed unity for nonnegative input drive.",
     "Increase drive gradually and compensate output level separately.",
     [(0, 4, 0), (1, 1, 0.5), (-1, 3, -0.75)]),
    ("dynamics", "peak-follower", "sample previous fall_per_second dt",
     "max(abs(sample), previous - fall_per_second * dt)",
     "Next peak magnitude from nonnegative prior level and linear fall rate per second with "
     "instant attack.",
     "Slow the fall to keep short hits visible.",
     [(-1, 0.2, 1, 0.5, 1), (0, 1, 0.5, 1, 0.5), (0, 0.2, 1, 1, 0)]),
    ("dynamics", "peak-hold", "level held remaining hold_time",
     "hold_time if level >= held else max(0, remaining - 1)",
     "Remaining meter hold in frames after comparing nonnegative current and held amplitudes. "
     "Times count frames.",
     "Freeze the displayed peak while the counter is positive.",
     [(1, 1, 2, 10, 10), (0.5, 1, 3, 10, 2), (0, 1, 0, 10, 0)]),
    ("dynamics", "rms-envelope", "prior_power sample retention",
     "prior_power * retention + sample * sample * (1 - retention)",
     "Next mean square estimate with nonnegative prior power and fractional retention per "
     "sample.",
     "Increase retention for slower response and take the square root for amplitude.",
     [(0, -2, 0.5, 2), (4, 1, 1, 4), (2, 0, 0, 0)]),
    ("dynamics", "downward-expander", "level_db threshold_db ratio range_db",
     "below = max(0, threshold_db - level_db); -min(range_db, below * (ratio - 1))",
     "Gain change in dB for ratio at least one and nonnegative maximum attenuation below "
     "threshold.",
     "Use a low ratio to retain quiet consonants.",
     [(-30, -40, 2, 20, 0), (-45, -40, 3, 20, -10), (-70, -40, 2, 15, -15)]),
    ("dynamics", "soft-knee-reduction", "level_db threshold_db ratio knee_db",
     "x = level_db - threshold_db; half = knee_db / 2; over = (x + half) * (x + half) / (2 * "
     "knee_db) if knee_db > 0 and abs(x) < half else max(0, x); over * (1 - 1 / max(1, ratio))",
     "Positive compressor reduction in dB for nonnegative knee width and ratio at least one. "
     "Zero width gives a hard knee.",
     "Widen knee to start compressing more gradually.",
     [(-14, -10, 2, 8, 0), (-10, -10, 2, 8, 0.5), (-6, -10, 2, 8, 2), (-4, -10, 3, 0, 4)]),
    ("dynamics", "lookahead-limiter", "future_peak ceiling previous release_step",
     "required = min(1, ceiling / future_peak) if future_peak > 0 else 1; min(required, "
     "previous + release_step)",
     "Next gain fraction from upcoming nonnegative peak and ceiling, prior gain fraction and "
     "nonnegative recovery per block.",
     "Delay the dry path by the lookahead interval and slow recovery to reduce pumping.",
     [(2, 1, 1, 0.1, 0.5), (0, 1, 0.5, 0.25, 0.75), (1, 1, 1, 0.5, 1)]),
    ("dynamics", "transient-shaper", "sample fast slow attack sustain",
     "share = max(0, fast - slow) / fast if fast > 0 else 0; sample * (sustain + (attack - "
     "sustain) * share)",
     "Shaped sample using nonnegative fast and slow envelopes and linear attack and sustain "
     "gains.",
     "Raise attack gain above sustain to emphasize impacts.",
     [(1, 1, 0, 2, 0.5, 2), (1, 0, 0, 2, 0.5, 0.5), (-1, 2, 1, 2, 1, -1.5)]),
    ("dynamics", "de-esser", "sample high_band detector_db threshold_db depth",
     "excess = max(0, detector_db - threshold_db); reduction = min(1, excess / 12) * depth; "
     "sample - high_band * reduction",
     "Output after subtracting a time aligned treble band with fractional depth ramping over 12 "
     "dB of excess.",
     "Lower depth if speech loses articulation.",
     [(1, 0.5, -20, -20, 1, 1), (1, 0.5, -14, -20, 1, 0.75), (1, 0.5, 0, -20, 0.5, 0.75), (1, 1, 0, -20, 1, 0)]),
    ("dynamics", "sidechain-input", "main external enabled blend",
     "power = (1 - blend) * main * main + blend * external * external; sqrt(power) if enabled > "
     "0 else abs(main)",
     "Detector magnitude for a fractional blend of main and external sample powers, or main "
     "only when disabled.",
     "Blend in dialogue to control music with speech energy.",
     [(-2, 0, 0, 1, 2), (0, 2, 1, 0.25, 1), (3, -1, 1, 1, 1)]),
    ("dynamics", "silence-trimming", "quiet_frames hold_frames tail_frames ended",
     "allowed = max(0, quiet_frames - tail_frames); allowed if ended > 0 and quiet_frames >= "
     "hold_frames else 0",
     "Trailing frames to remove once a clip ends with at least the required quiet run. Preserve "
     "the requested tail in frames.",
     "Raise the hold count to keep short pauses intact.",
     [(100, 50, 20, 1, 80), (49, 50, 10, 1, 0), (90, 50, 10, 0, 0), (50, 50, 10, 1, 40)]),
    ("dynamics", "overload-run", "previous_sample sample threshold run",
     "run + 1 if abs(sample) >= threshold and previous_sample * sample > 0 and "
     "abs(previous_sample) >= threshold else (1 if abs(sample) >= threshold else 0)",
     "Consecutive same polarity samples at or beyond a positive amplitude threshold. Supply "
     "prior run length in samples.",
     "Flag longer runs to distinguish flat tops from isolated peaks.",
     [(1, 1, 1, 3, 4), (-1, 1, 1, 2, 1), (1, 0, 1, 4, 0)]),
    ("dynamics", "gain-ramp", "start target index frames",
     "t = min(1, index / frames) if frames > 0 else 1; start + (target - start) * t * t * (3 - "
     "2 * t)",
     "Linear gain at sample frame offset from ramp start using nonnegative endpoints and "
     "smoothstep easing. Zero duration snaps.",
     "Use short ramps across mute changes to suppress clicks.",
     [(0, 1, 0, 8, 0), (0, 1, 2, 8, 0.15625), (1, 0, 4, 4, 0), (0, 2, 0, 0, 2)]),
    # Dsp
    ("dsp", "dc-blocker", "sample last_input last_output pole",
     "sample - last_input + pole * last_output",
     "Next high pass sample for pole in [0,1). Keep previous input and output per channel.",
     "Move pole closer to one to retain more bass.",
     [(1, 1, 0, 0.9, 0), (1, 0, 0, 0.5, 1), (0, 1, 1, 0.75, -0.25)]),
    ("dsp", "biquad-filter", "x x1 x2 y1 y2 b0 b1 b2 a1 a2",
     "feed = b0 * x + b1 * x1 + b2 * x2; feed - (a1 * y1 + a2 * y2)",
     "Direct form I output for current and two prior inputs and two prior outputs with stable "
     "coefficients normalized to a0 equal to one.",
     "Clear both histories when replacing a filter on a silent channel.",
     [(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1), (0, 2, 4, 0, 0, 0, 0.5, 0.5, 0, 0, 3), (0, 0, 0, 2, 1, 1, 0, 0, -0.5, 0.25, 0.75)]),
    ("dsp", "feedback-delay", "sample delayed feedback damping",
     "returned = delayed * feedback; sample + returned * (1 - damping)",
     "Sample to write to the echo buffer for signed feedback magnitude below one and fractional "
     "per repeat loss.",
     "Increase damping to shorten echo trails.",
     [(1, 0, 0.5, 0, 1), (0, 1, -0.5, 0.5, -0.25), (0, 2, 0.75, 1, 0)]),
    ("dsp", "fractional-delay", "before center after fraction",
     "slope = (after - before) / 2; bend = (after + before) / 2 - center; center + fraction * "
     "(slope + fraction * bend)",
     "Quadratic interpolated tap from three consecutive delayed samples at a fraction from "
     "center toward after. Can overshoot.",
     "Allow headroom when modulating delay time.",
     [(0, 1, 4, 0, 1), (0, 1, 4, 0.5, 2.25), (1, 0, -1, 1, -1)]),
    ("dsp", "oscillator-phase", "phase hz frames sample_rate",
     "advance = frames * hz / sample_rate if sample_rate > 0 else 0; total = phase + advance; "
     "total - floor(total)",
     "Next cycle phase in [0,1) for signed frequency in Hz, elapsed frames and rate in Hz. "
     "Invalid rate freezes phase.",
     "Use negative frequency to read a wavetable backward.",
     [(0.75, 2, 1, 4, 0.25), (0, -1, 1, 4, 0.75), (0.25, 1, 4, 0, 0.25)]),
    ("dsp", "pulse-wave", "phase duty amplitude",
     "amplitude * (1 - duty) if phase < duty else -amplitude * duty",
     "Naive zero mean pulse for phase in [0,1), duty fraction and nonnegative peak to peak "
     "amplitude. May alias.",
     "Use at low rates for stepped modulation.",
     [(0, 0.25, 2, 1.5), (0.25, 0.25, 2, -0.5), (0.5, 1, 3, 0)]),
    ("dsp", "triangle-wave", "phase skew",
     "rise = phase / skew if skew > 0 else 0; fall = (1 - phase) / (1 - skew) if skew < 1 else "
     "0; 2 * (rise if phase < skew else fall) - 1",
     "Bipolar modulation from cycle phase in [0,1) and peak position fraction. Endpoint skew "
     "produces saw ramps.",
     "Move the peak earlier for quick swells with long falls.",
     [(0, 0.5, -1), (0.25, 0.25, 1), (0.5, 0, 0), (0.25, 1, -0.5)]),
    ("dsp", "ring-modulation", "carrier modulator bias",
     "carrier * (bias + (1 - bias) * modulator)",
     "Modulated sample using a bipolar modulator in [-1,1] and fractional dry bias.",
     "Raise bias to retain more original pitch.",
     [(1, -1, 0, -1), (0.5, 0, 1, 0.5), (0.5, -1, 0.5, 0)]),
    ("dsp", "sample-and-hold", "sample held frame period",
     "trigger = frame - period * floor(frame / period) if period > 0 else 0; sample if trigger "
     "== 0 else held",
     "Next held sample from zero based frame and period in frames. Zero period bypasses "
     "holding.",
     "Increase period for a rougher downsampled effect.",
     [(1, 0, 4, 2, 1), (1, -1, 3, 2, -1), (0, 1, 2, 0, 0)]),
    ("dsp", "bitcrusher", "sample bits",
     "steps = pow(2, min(24, max(1, bits)) - 1); code = floor(sample * steps + 0.5); "
     "max(-steps, min(steps - 1, code)) / steps",
     "Signed quantized sample with bit count clamped to 1 through 24 and ties rounded upward.",
     "Lower bit depth for stronger quantization texture.",
     [(1, 3, 0.75), (-2, 4, -1), (0.125, 3, 0.25), (0, 1, 0)]),
    ("dsp", "audio-aliasing", "frequency sample_rate",
     "cycles = floor(frequency / sample_rate + 0.5) if sample_rate > 0 else 0; abs(frequency - "
     "cycles * sample_rate) if sample_rate > 0 else 0",
     "Apparent baseband frequency in Hz for a sampled sinusoid. Nonpositive rate returns zero.",
     "Remove frequencies above half the rate before resampling.",
     [(30000, 48000, 18000), (24000, 48000, 24000), (-49000, 48000, 1000), (100, 0, 0)]),
    ("dsp", "hann-window", "index length",
     "0.5 - 0.5 * cos(6.283185307179586 * index / (length - 1)) if length > 1 and index < "
     "length else (1 if length == 1 and index == 0 else 0)",
     "Symmetric Hann analysis weight for sample index and window length in frames. Outside "
     "returns zero and singleton returns one.",
     "Lengthen the window for finer frequency bins.",
     [(0, 5, 0), (1, 5, 0.5), (2, 5, 1), (0, 1, 1), (0, 0, 0)]),
    ("dsp", "zero-crossing", "previous sample rising",
     "delta = sample - previous; valid_sign = 1 if (rising > 0 and previous < 0 and sample >= "
     "0) or (rising == 0 and previous > 0 and sample <= 0) else 0; -previous / delta if "
     "valid_sign > 0 and delta != 0 else -1",
     "Linear crossing fraction in the selected direction, or -1 if absent. Exact zero belongs "
     "to the interval ending there.",
     "Use matching directions on both loop boundaries.",
     [(-1, 3, 1, 0.25), (2, 0, 0, 1), (0, 0, 1, -1), (1, -1, 1, -1)]),
    ("dsp", "wavefolding", "sample threshold",
     "width = 4 * threshold; phase = sample + threshold; folded = phase - width * floor(phase / "
     "width) if width > 0 else 0; threshold - abs(folded - 2 * threshold)",
     "Reflected sample within symmetric nonnegative threshold rails. Zero threshold yields "
     "silence.",
     "Reduce threshold for denser harmonics and oversample to limit aliasing.",
     [(1, 1, 1), (1.5, 1, 0.5), (-3, 1, 1), (1, 0, 0)]),
    # Acoustics
    ("acoustics", "propagation-delay", "distance speed sample_rate",
     "frames = distance * sample_rate / speed if speed > 0 else 0; "
     f"{boundary('frames', 'ceil')}",
     "Whole audio frames until arrival for nonnegative distance, speed in units per second and "
     "sample rate in Hz. Zero speed bypasses delay.",
     "Use a slower fictional speed to exaggerate distant thunder.",
     [(0, 340, 48000, 0), (1, 3, 10, 4), (10, 0, 100, 0), (3, 6, 20, 10),
      (0.07, 1, 100, 7), (0.0701, 1, 100, 8)]),
    ("acoustics", "head-shadow", "lateral right_side loss_db",
     "away = -lateral if right_side > 0 else lateral; -loss_db * max(0, away) * max(0, away)",
     "Far ear treble gain in dB for lateral direction from -1 left to 1 right and nonnegative "
     "maximum loss.",
     "Use less loss in low frequency bands.",
     [(1, 0, 12, -12), (1, 1, 12, 0), (-0.5, 1, 12, -3)]),
    ("acoustics", "sound-emitter", "forward_cos omni power",
     "lobe = (1 + forward_cos) / 2; omni + (1 - omni) * pow(lobe, max(1, power))",
     "Directional emitter gain from signed unit forward cosine, omnidirectional floor fraction "
     "and exponent at least one.",
     "Increase exponent to focus a loudspeaker toward its audience.",
     [(1, 0, 2, 1), (0, 0.2, 2, 0.4), (-1, 0.25, 3, 0.25)]),
    ("acoustics", "audio-occlusion", "blocked rays transmission",
     "fraction = min(blocked, rays) / rays if rays > 0 else 0; sqrt(1 - fraction * (1 - "
     "transmission * transmission))",
     "Direct gain from blocked and total ray counts and per obstruction amplitude fraction, "
     "averaging power. No rays assumes clear.",
     "Spread ray endpoints around large emitters for softer changes.",
     [(0, 0, 0, 1), (3, 4, 0, 0.5), (4, 4, 0.25, 0.25)]),
    ("acoustics", "sound-transmission", "thickness loss_per_unit interfaces loss_per_face",
     "-(thickness * loss_per_unit + interfaces * loss_per_face)",
     "Signed path gain in dB for nonnegative material thickness, dB loss per unit and per "
     "crossed interface.",
     "Give thin doors a smaller boundary loss than sealed walls.",
     [(0, 2, 0, 3, 0), (2, 4, 2, 3, -14), (0.5, 6, 1, 2, -5)]),
    ("acoustics", "sound-diffraction", "direct detour wavelength",
     "extra = max(0, detour - direct); wavelength / (wavelength + extra) if wavelength > 0 else "
     "(1 if extra == 0 else 0)",
     "Stylized corner gain for nonnegative direct and bent path lengths and wavelength. Zero "
     "wavelength passes straight paths only.",
     "Use longer wavelengths for bass that carries around corners.",
     [(5, 5, 1, 1), (5, 8, 1, 0.25), (4, 5, 0, 0)]),
    ("acoustics", "early-reflection", "along source_height listener_height speed",
     "sum_height = source_height + listener_height; diff = source_height - listener_height; "
     "echo = sqrt(along * along + sum_height * sum_height); direct = sqrt(along * along + diff "
     "* diff); (echo - direct) / speed if speed > 0 else 0",
     "Extra seconds for one flat floor reflection with nonnegative horizontal separation, "
     "heights and speed in units per second. Zero speed gives zero.",
     "Increase floor distance for more separation from direct sound.",
     [(3, 2, 2, 10, 0.2), (0, 2, 1, 4, 0.5), (5, 0, 2, 10, 0), (3, 1, 1, 0, 0)]),
    ("acoustics", "reverberation-time", "volume area absorption cap",
     "effective = area * absorption; min(cap, 0.161 * volume / effective) if effective > 0 else "
     "cap",
     "Approximate diffuse room RT60 seconds for nonnegative cubic meters, square meters and "
     "mean absorption fraction. No absorption uses the duration cap.",
     "Increase absorption for furnished rooms.",
     [(100, 40, 0.5, 5, 0.805), (100, 10, 0, 3, 3), (0, 10, 1, 2, 0)]),
    ("acoustics", "reverb-tail", "delay_seconds rt60",
     "pow(0.001, delay_seconds / rt60) if rt60 > 0 and delay_seconds > 0 else 0",
     "Feedback gain for 60 dB amplitude decay over RT60 seconds with one delay per loop. Zero "
     "delay or decay disables feedback.",
     "Use the actual delay of each comb for matching decay times.",
     [(1, 1, 0.001), (1, 3, 0.1), (0, 3, 0), (1, 0, 0)]),
    ("acoustics", "reverb-zone", "signed_distance inward outward",
     "span = inward + outward; weight = min(1, max(0, (outward - signed_distance) / span)) if "
     "span > 0 else (1 if signed_distance <= 0 else 0); weight * weight",
     "Wet send fraction from signed boundary distance positive outside and nonnegative inner "
     "and outer fade widths. Zero widths include boundary.",
     "Increase outer width to hear a room before entering.",
     [(0, 2, 2, 0.25), (-2, 2, 2, 1), (3, 1, 2, 0), (0, 0, 0, 1)]),
    ("acoustics", "sound-absorption", "energy coefficient bounces",
     "energy * pow(1 - coefficient, bounces) if bounces > 0 else energy",
     "Remaining nonnegative band energy after a count of identical reflections with fractional "
     "energy absorption.",
     "Raise high band absorption to darken later reflections.",
     [(8, 0.5, 3, 1), (4, 1, 0, 4), (4, 1, 1, 0)]),
    ("acoustics", "portal-leakage", "opening wall_gain open_gain",
     "wall_power = wall_gain * wall_gain; open_power = open_gain * open_gain; sqrt(wall_power + "
     "opening * (open_power - wall_power))",
     "Effective gain combining independent closed and open path powers using aperture area "
     "fraction and two amplitude fractions.",
     "Keep a small wall contribution to hint at sounds beyond a door.",
     [(0, 0.2, 1, 0.2), (1, 0.2, 1, 1), (0.25, 0, 1, 0.5)]),
    ("acoustics", "room-mode", "nx ny nz length width height speed",
     "a = nx / length if length > 0 else 0; b = ny / width if width > 0 else 0; c = nz / height "
     "if height > 0 else 0; speed * sqrt(a * a + b * b + c * c) / 2",
     "Ideal rectangular room resonance in Hz from mode indices and nonnegative sound speed in "
     "units per second. Nonpositive room dimensions omit that axis.",
     "Use low mode indices when choosing subtle resonant ambience.",
     [(1, 0, 0, 5, 4, 3, 340, 34), (3, 4, 0, 10, 10, 8, 340, 85), (0, 0, 1, 3, 3, 0, 340, 0)]),
    ("acoustics", "listener-focus", "bearing_rad focus_rad peripheral",
     "turn = 6.283185307179586; "
     "angle = abs(bearing_rad - turn * floor(bearing_rad / turn + 0.5)); "
     "edge = min(3.141592653589793, max(0, focus_rad)); "
     "peripheral if angle > edge else 1",
     "Audibility multiplier for signed bearing in radians, forward half angle in [0,pi] and "
     "fractional peripheral gain.",
     "Widen the focus cone when rapid camera turns are common.",
     [(0, 0, 0.25, 1), (2, 1, 0.5, 0.5), (-1, 1.5, 0, 1),
      (6.283185307179586, 0, 0.25, 1), (-6.283185307179586, 0, 0.25, 1), (0.001, 0, 0.25, 0.25)]),
    # Playback
    ("playback", "voice-stealing", "candidate priority age protected margin",
     "1 if protected == 0 and age > 0 and candidate > priority + margin else 0",
     "1 to steal an unprotected voice after its first frame when incoming priority beats "
     "current score plus nonnegative margin.",
     "Raise margin to reduce rapid replacements.",
     [(8, 5, 2, 0, 2, 1), (7, 5, 2, 0, 2, 0), (9, 5, 1, 1, 0, 0), (9, 5, 0, 0, 0, 0)]),
    ("playback", "voice-virtualization", "gain_db threshold_db grace silent_frames looping",
     "1 if looping > 0 and gain_db < threshold_db and silent_frames >= grace else 0",
     "1 to advance a quiet loop without mixing it. Grace and consecutive silent count are in "
     "frames.",
     "Lengthen grace to avoid churn around occluders.",
     [(-60, -50, 4, 4, 1, 1), (-50, -50, 4, 4, 1, 0), (-60, -50, 4, 3, 1, 0), (-60, -50, 4, 4, 0, 0)]),
    ("playback", "audio-concurrency-group", "group_count group_limit total pool_limit reserved privileged",
     "available = pool_limit if privileged > 0 else max(0, pool_limit - reserved); max(0, "
     "min(group_limit - group_count, available - total))",
     "Additional voices available under group and global limits with reserved slots accessible "
     "to privileged sounds.",
     "Reserve several slots for critical cues during busy battles.",
     [(1, 5, 7, 10, 2, 0, 1), (1, 5, 7, 10, 2, 1, 3), (5, 5, 5, 10, 0, 0, 0)]),
    ("playback", "sound-variation", "variants previous roll",
     "skip = 1 if previous >= 0 and previous < variants and variants > 1 else 0; pick = "
     "floor(roll * (variants - skip)); pick + 1 if skip > 0 and pick >= previous else (pick if "
     "variants > 0 else -1)",
     "Uniform variant index excluding the previous integer index when possible. Use -1 "
     "initially and roll in [0,1). Empty bank returns -1.",
     "Keep separate histories per event group.",
     [(4, 1, 0.5, 2), (4, -1, 0.75, 3), (1, 0, 0, 0), (0, -1, 0, -1)]),
    ("playback", "sound-layering", "intensity center width",
     "distance = abs(intensity - center); weight = max(0, 1 - distance / width) if width > 0 "
     "else (1 if distance == 0 else 0); sqrt(weight)",
     "Equal power layer gain over a triangular power window for fractional intensity, center "
     "and half width. Zero width matches center only.",
     "Space centers one half width apart for overlapping layers.",
     [(0.5, 0.5, 0, 1), (0.125, 0.5, 0.5, 0.5), (1, 0.25, 0.5, 0)]),
    ("playback", "audio-prefetch", "rate latency_ms quantum buffered",
     "need = ceil(rate * latency_ms / 1000) + quantum; max(0, need - buffered)",
     "Additional decoded frames for nonnegative sample rate in Hz, worst fetch time in "
     "milliseconds and one callback quantum in frames.",
     "Use a high percentile fetch time for slower storage.",
     [(48000, 10, 128, 256, 352), (1000, 0, 64, 64, 0), (100, 15, 4, 0, 6)]),
    ("playback", "audio-buffer-underrun", "queued produced consumed capacity",
     "ready = min(capacity, queued + produced); max(0, consumed - ready)",
     "Silent frames needed when writes precede one callback read, all counts in frames and "
     "queue initially within capacity.",
     "Increase capacity when bursts are being discarded before the read.",
     [(10, 5, 12, 20, 0), (4, 2, 10, 10, 4), (4, 20, 12, 8, 4), (0, 0, 8, 0, 8)]),
    ("playback", "audio-streaming", "queued low_water high_water chunk",
     "missing = max(0, high_water - queued); ceil(missing / chunk) if queued <= low_water and "
     "chunk > 0 else 0",
     "Chunks to request at or below the low watermark. All sizes in frames, high at least low "
     "and zero chunk disables requests. Allow room for rounding.",
     "Separate watermarks to reduce small reads.",
     [(4, 4, 10, 4, 2), (5, 4, 10, 4, 0), (0, 2, 10, 0, 0)]),
    ("playback", "audio-seeking", "target preroll block total",
     "safe = max(0, min(total, target) - preroll); floor(safe / block) * block if block > 0 "
     "else safe",
     "Decoder start frame for a requested position with seek pre roll, block size and total "
     "length in frames. Zero block permits exact position.",
     "Discard decoded frames before target to warm filters.",
     [(100, 12, 16, 200, 80), (4, 10, 8, 100, 0), (300, 20, 0, 200, 180)]),
    ("playback", "loop-playhead", "position advance start end",
     "next_frame = position + advance; span = end - start; next_frame - span * "
     "floor((next_frame - start) / span) if span > 0 and next_frame >= end else next_frame",
     "Next fractional frame position for nonnegative forward playback with optional intro and "
     "exclusive loop end. Empty or reversed loop plays through.",
     "Choose matching waveform phases at loop edges.",
     [(1, 2, 5, 10, 3), (9, 1, 5, 10, 5), (7, 16, 5, 10, 8), (4, 2, 4, 4, 6)]),
    ("playback", "ping-pong-loop", "elapsed frames",
     "span = frames - 1; cycle = 2 * span; phase = elapsed - cycle * floor(elapsed / cycle) if "
     "span > 0 else 0; span - abs(phase - span) if span > 0 else span",
     "Sample frame index after elapsed whole frames in a reversing loop without doubled "
     "endpoints. Empty clip returns -1.",
     "Use sustained textures that tolerate reversed attacks.",
     [(0, 4, 0), (3, 4, 3), (4, 4, 2), (10, 1, 0), (0, 0, -1)]),
    ("playback", "audio-clock", "written queued latency rate",
     "played = max(0, written - queued - latency); played / rate if rate > 0 else 0",
     "Estimated audible timeline seconds from cumulative written frames minus queued and "
     "additional device latency frames. Invalid sample rate in Hz returns zero.",
     "Exclude any latency already represented by queued frames.",
     [(48000, 12000, 0, 48000, 0.75), (100, 80, 30, 100, 0), (20, 0, 0, 0, 0)]),
    ("playback", "audio-handles", "source_frames in_frame out_frame requested",
     "head = max(0, in_frame); tail = max(0, source_frames - out_frame); min(requested, "
     "min(head, tail))",
     "Symmetric extra frames available around a valid edit range with exclusive out point and "
     "requested handle length in frames.",
     "Leave longer handles when crossfading dialogue takes.",
     [(100, 10, 95, 20, 5), (100, 0, 50, 4, 0), (100, 20, 80, 8, 8)]),
    ("playback", "sound-bank", "used incoming budget reclaimable",
     "shortfall = max(0, used + incoming - budget); 1 if shortfall == 0 else (2 if shortfall <= "
     "reclaimable else 0)",
     "Bank load decision in bytes, 1 load immediately, 2 evict then load, 0 defer. Reclaimable "
     "memory is part of used memory.",
     "Keep frequently replayed banks out of the reclaimable pool.",
     [(50, 50, 100, 0, 1), (90, 20, 100, 10, 2), (90, 30, 100, 10, 0)]),
    ("playback", "audio-event", "last_tick now_tick cooldown active retrigger",
     "elapsed = now_tick - last_tick; 1 if (last_tick < 0 or elapsed >= cooldown) and (active "
     "== 0 or retrigger > 0) else 0",
     "1 to start an event after cooldown in integer ticks and optional retrigger while active. "
     "Use -1 for no prior tick.",
     "Increase cooldown for noisy collision callbacks.",
     [(-1, 0, 5, 0, 0, 1), (1, 5, 5, 0, 0, 0), (1, 6, 5, 1, 0, 0), (1, 6, 5, 1, 1, 1)]),
    # Speech
    ("speech", "subtitle-reading-speed", "characters duration_ms pause_ms",
     "available = duration_ms - pause_ms; 1000 * characters / available if available > 0 else "
     "(-1 if characters > 0 else 0)",
     "Required visible characters per second excluding reserved pause time in milliseconds, or "
     "-1 for text without reading time.",
     "Split captions when the required rate exceeds the selected preference.",
     [(20, 2500, 500, 10), (10, 500, 500, -1), (0, 0, 0, 0)]),
    ("speech", "subtitle-timing", "start_ms spoken_end_ms next_ms minimum_ms gap_ms",
     "desired = max(spoken_end_ms, start_ms + minimum_ms); max(start_ms, min(desired, next_ms - "
     "gap_ms))",
     "Subtitle hide timestamp in milliseconds, extending to minimum duration when space "
     "permits. Next cue limit wins and result never precedes start.",
     "Reduce gap before shortening short captions.",
     [(100, 400, 1500, 800, 100, 900), (0, 1200, 1100, 300, 100, 1000), (100, 400, 150, 300, 100, 100)]),
    ("speech", "subtitle-segmentation", "left_chars right_chars line_limit phrase_break penalty",
     "imbalance = abs(left_chars - right_chars); cost = imbalance + (0 if phrase_break > 0 else "
     "penalty); cost if max(left_chars, right_chars) <= line_limit and min(left_chars, "
     "right_chars) > 0 else -1",
     "Two line break cost in character equivalents with nonnegative phrase penalty. Reject -1 "
     "and prefer lowest valid score.",
     "Raise penalty to favor intact phrases over equal line lengths.",
     [(12, 12, 20, 1, 4, 0), (8, 14, 20, 0, 5, 11), (10, 21, 20, 1, 4, -1), (0, 5, 8, 1, 2, -1)]),
    ("speech", "subtitle-positioning", "bottom_px height_px obstacle_top obstacle_bottom gap_px",
     "top = bottom_px - height_px; overlap = 1 if top < obstacle_bottom + gap_px and bottom_px "
     "> obstacle_top - gap_px else 0; max(0, obstacle_top - gap_px - height_px) if overlap > 0 "
     "else max(0, top)",
     "Caption top in downward screen pixels, moving above one ordered obstacle with nonnegative "
     "dimensions and gap. Check fit separately at screen top.",
     "Increase gap around interactive HUD elements.",
     [(100, 20, 60, 70, 5, 80), (100, 20, 90, 96, 5, 65), (40, 30, 10, 30, 5, 0)]),
    ("speech", "subtitle-background", "text_luma scene_luma contrast",
     "ratio = max(1, contrast); "
     "required = (ratio - 1) / 20; "
     "maximum = (text_luma - required) / ratio; "
     "-1 if text_luma < required else max(0, 1 - maximum / scene_luma) if scene_luma > 0 else 0",
     "Minimum black backing opacity for light text using linear luminance fractions and "
     "contrast ratio at least one, or -1 when impossible.",
     "Use the brightest background patch under the glyphs.",
     [(0.95, 0.5, 4, 0.6), (1, 0, 5, 0), (0, 0.5, 2, -1),
      (0.35, 0.5, 8, 1), (0.349, 0.5, 8, -1), (0.35, 0, 8, 0)]),
    ("speech", "caption-direction", "bearing_rad sectors",
     "turn = bearing_rad / 6.283185307179586; nearest = floor(turn * sectors + 0.5); nearest - "
     "sectors * floor(nearest / sectors) if sectors > 0 else -1",
     "Directional caption sector index clockwise from forward for clockwise bearing in radians. "
     "Ties round clockwise and no sectors returns -1.",
     "Use fewer sectors for a less jittery pointer.",
     [(0, 8, 0), (1.570796327, 8, 2), (-1.570796327, 8, 6), (0, 0, -1)]),
    ("speech", "caption-priority", "urgency audible shown repeats repeat_cost",
     "base = 4 * urgency + (0 if audible > 0 else 2) + shown; base - min(2, repeats * "
     "repeat_cost)",
     "Display score for fractional urgency, audible and already shown flags and nonnegative "
     "penalty per repeat. Higher wins.",
     "Lower repeat cost for persistent hazards.",
     [(1, 0, 0, 0, 1, 6), (0.5, 1, 1, 3, 1, 1), (0, 1, 0, 0, 0, 0)]),
    ("speech", "audio-description", "gap_ms lead_ms tail_ms narration_ms max_rate",
     "free = gap_ms - lead_ms - tail_ms; rate = max(1, narration_ms / free) if free > 0 else 0; "
     "rate if rate <= max_rate else 0",
     "Playback multiplier needed to fit narration in a speech gap after margins in "
     "milliseconds, or zero to defer. Use maximum rate at least one.",
     "Shorten narration before increasing the permitted rate.",
     [(2000, 100, 100, 900, 1.5, 1), (1200, 100, 100, 1250, 1.5, 1.25), (500, 300, 200, 100, 2, 0), (1000, 0, 0, 2000, 1.5, 0)]),
    ("speech", "voice-activation", "speech_probability threshold hang_frames remaining muted",
     "0 if muted > 0 else (hang_frames + 1 if speech_probability >= threshold else max(0, "
     "remaining - 1))",
     "Transmit frames remaining including this one from speech probability and threshold "
     "fractions, hang count and previous counter. Mute clears state.",
     "Increase hang frames to avoid clipping word endings.",
     [(0.5, 0.5, 3, 0, 0, 4), (0, 0.5, 3, 2, 0, 1), (1, 0.5, 3, 2, 1, 0)]),
    ("speech", "voice-activity-indicator", "rms noise_floor full_scale transmitting",
     "span = full_scale - noise_floor; level = max(0, rms - noise_floor); min(1, sqrt(level / "
     "span)) if transmitting > 0 and span > 0 else 0",
     "Indicator fill fraction for nonnegative RMS levels, hidden when idle or full scale does "
     "not exceed noise floor.",
     "Set the floor just above idle microphone noise.",
     [(0.3, 0.1, 0.9, 1, 0.5), (1, 0, 1, 0, 0), (1, 0, 0.5, 1, 1)]),
    ("speech", "dialogue-interrupt", "elapsed_ms protected_ms incoming_priority playing_priority forced",
     "2 if forced > 0 else (1 if elapsed_ms >= protected_ms and incoming_priority > "
     "playing_priority else 0)",
     "Interruption action for signed priority scores and millisecond timing, 0 queue, 1 fade, 2 "
     "cut immediately.",
     "Protect the opening words of an important line.",
     [(100, 200, 4, 2, 0, 0), (200, 200, 4, 2, 0, 1), (0, 200, 0, 4, 1, 2)]),
    ("speech", "dialogue-comping", "pitch_gap_cents level_gap_db pitch_limit level_limit",
     "pitch = abs(pitch_gap_cents) / pitch_limit if pitch_limit > 0 else 0; level = "
     "abs(level_gap_db) / level_limit if level_limit > 0 else 0; pitch * pitch + level * level",
     "Mismatch cost for joining takes from signed pitch and level differences in cents and dB. "
     "Nonpositive tolerances omit a feature. Prefer lower scores.",
     "Tighten pitch tolerance on sustained vowels.",
     [(0, 0, 50, 3, 0), (-50, 3, 50, 3, 2), (100, -1, 0, 2, 0.25)]),
    ("speech", "viseme-weight", "time_ms center_ms lead_ms trail_ms",
     "delta = time_ms - center_ms; span = lead_ms if delta < 0 else trail_ms; max(0, 1 - "
     "abs(delta) / span) if span > 0 else (1 if delta == 0 else 0)",
     "Mouth pose weight around a speech marker with independent anticipation and release in "
     "milliseconds. Zero span gives a hard edge.",
     "Start lip closures just ahead of their sound.",
     [(80, 100, 40, 10, 0.5), (100, 100, 0, 0, 1), (120, 100, 40, 10, 0)]),
    ("speech", "speech-pacing", "syllables elapsed_ms desired_rate pause_cap_ms",
     "ideal = 1000 * syllables / desired_rate if desired_rate > 0 else elapsed_ms; "
     "min(pause_cap_ms, max(0, ideal - elapsed_ms))",
     "Extra pause milliseconds after a phrase to approach target syllables per second. "
     "Nonpositive target disables pauses.",
     "Limit added pauses during urgent dialogue.",
     [(6, 1000, 4, 800, 500), (4, 2000, 4, 800, 0), (10, 500, 5, 300, 300), (4, 200, 0, 500, 0)]),
    ("speech", "dialogue-history", "newest age capacity stored",
     "slot = newest - age; slot - capacity * floor(slot / capacity) if capacity > 0 and age < "
     "min(stored, capacity) else -1",
     "Ring slot for a transcript age in lines with newest at age zero, or -1 when unavailable. "
     "Supply newest slot index and stored line count.",
     "Raise capacity to retain more optional conversations.",
     [(1, 2, 5, 4, 4), (3, 0, 5, 4, 3), (3, 4, 5, 4, -1), (0, 0, 0, 0, -1)]),
    # Rhythm
    ("rhythm", "beat-synchronization", "frame origin frames_per_beat",
     "offset = frame - origin; beats = offset / frames_per_beat if frames_per_beat > 0 else 0; "
     "beats - floor(beats)",
     "Fractional beat phase from audio frame indices and positive beat length in frames. Pre "
     "roll wraps and zero length returns zero.",
     "Use the audible clock to compensate for queued audio.",
     [(100, 100, 20, 0), (95, 100, 20, 0.75), (130, 100, 20, 0.5), (10, 0, 0, 0)]),
    ("rhythm", "music-quantization", "tick division strength deadband",
     "nearest = floor(tick / division + 0.5) * division if division > 0 else tick; delta = "
     "nearest - tick; amount = abs(delta) * strength + 0.5; "
     f"shift = {boundary('amount', 'floor')} if abs(delta) > deadband else "
     "0; tick + (shift if delta > 0 else -shift)",
     "Adjusted event tick toward nearest grid division using fractional strength and deadband "
     "in ticks. Grid ties move forward and zero division leaves timing unchanged.",
     "Lower strength to retain some human timing.",
     [(9, 4, 1, 0, 8), (10, 4, 0.5, 0, 11), (7, 4, 1, 1, 7), (5, 0, 1, 0, 5), (100, 200, .145, 0, 115)]),
    ("rhythm", "swing-timing", "step pair_ticks swing",
     "pair = floor(step / 2); "
     "odd = step - 2 * pair; "
     "shifted = pair_ticks * swing + 0.5; "
     f"pair * pair_ticks + odd * {boundary('shifted', 'floor')}",
     "Tick offset for zero based subdivision using integer pair duration and first note share "
     "fraction. Half tick ties round up.",
     "Use half for straight rhythm or two thirds for triplet swing.",
     [(0, 12, 0.5, 0), (1, 12, 0.75, 9), (2, 12, 0.75, 12), (3, 5, 0.5, 8),
      (1, 100, 0.145, 15), (1, 100, 0.1449, 14)]),
    ("rhythm", "music-stinger", "cue_tick now_tick attack_ticks tolerance",
     "start = cue_tick - attack_ticks; late = now_tick - start; max(now_tick, start) if late <= "
     "tolerance else -1",
     "Start tick aligning a stinger attack to a cue, or -1 when beyond lateness tolerance in "
     "ticks.",
     "Increase attack offset for stingers with long pickups.",
     [(100, 70, 10, 5, 90), (100, 95, 10, 5, 95), (100, 96, 10, 5, -1)]),
    ("rhythm", "musical-vamp", "iteration minimum exit_requested boundary ready",
     "1 if iteration >= minimum and exit_requested > 0 and boundary > 0 and ready > 0 else 0",
     "1 to leave a repeated section at a valid boundary after the minimum completed loop count "
     "and next section readiness.",
     "Require extra loops to let a theme establish itself.",
     [(2, 2, 1, 1, 1, 1), (1, 2, 1, 1, 1, 0), (3, 2, 1, 0, 1, 0), (3, 2, 1, 1, 0, 0)]),
    ("rhythm", "beat-judgment", "input_ms target_ms offset_ms perfect_ms good_ms miss_ms",
     "slack = 4.440892098500626e-16 * (abs(input_ms) + abs(target_ms) + abs(offset_ms)); "
     "error = abs(input_ms - target_ms - offset_ms) - slack; 3 if error <= perfect_ms else (2 if error "
     "<= good_ms else (1 if error <= miss_ms else 0))",
     "Timing grade from 3 perfect to 0 miss with ordered nonnegative windows in milliseconds "
     "and signed offset positive for late input.",
     "Calibrate offset separately from widening judgment windows.",
     [(115, 100, 5, 10, 20, 30, 3), (80, 100, 0, 10, 20, 30, 2), (125, 100, 0, 10, 20, 30, 1), (131, 100, 0, 10, 20, 30, 0), (10.3, 10, 0, .3, 1, 2, 3)]),
    ("rhythm", "rhythm-score", "error_ms early_ms late_ms points",
     "window = early_ms if error_ms < 0 else late_ms; "
     "accuracy = max(0, window - abs(error_ms)) / window if window > 0 else (1 if error_ms == 0 else 0); "
     "shifted = points * accuracy * accuracy + 0.5; scale = 1 + 2 * points * accuracy; "
     f"{boundary('shifted', 'floor', 'scale')}",
     "Whole points for signed timing error positive late using separate early and late windows "
     "in milliseconds and nonnegative point budget. Zero windows require exact timing.",
     "Widen the early window for anticipatory play.",
     [(-10, 20, 40, 100, 25), (10, 20, 40, 100, 56), (0, 0, 0, 100, 100), (50, 20, 40, 100, 0),
      (9, 10, 10, 50, 1), (9, 10, 10, 49, 0), (9.9, 10, 10, 5000, 1), (9.901, 10, 10, 5000, 0)]),
    ("rhythm", "hold-note", "start_tick end_tick previous_tick current_tick held interval",
     "lo = max(start_tick, previous_tick); hi = min(end_tick, current_tick); count = floor((hi "
     "- start_tick) / interval) - floor((lo - start_tick) / interval) if interval > 0 else 0; "
     "max(0, count) if held > 0 else 0",
     "Sustain awards crossed after previous tick through current tick while held throughout, "
     "excluding onset. Zero tick interval disables awards.",
     "Shorten interval for more frequent feedback on long notes.",
     [(10, 30, 5, 20, 1, 5, 2), (10, 30, 20, 40, 1, 5, 2), (10, 30, 10, 30, 0, 5, 0), (10, 30, 10, 30, 1, 0, 0)]),
    ("rhythm", "chord-window", "first_ms latest_ms pressed required spread_ms",
     "age = latest_ms - first_ms; -1 if age > spread_ms else (1 if pressed >= required else 0)",
     "Chord state for ordered press times and maximum spread in milliseconds with distinct "
     "required keys counted. Return -1 expired, 0 pending or 1 complete.",
     "Increase spread for controllers with slower button travel.",
     [(10, 30, 3, 3, 20, 1), (10, 31, 3, 3, 20, -1), (10, 15, 2, 3, 20, 0)]),
    ("rhythm", "tap-tempo", "sum_ms intervals shortest_ms longest_ms",
     "trim = 1 if intervals >= 3 else 0; duration = sum_ms - trim * (shortest_ms + longest_ms); "
     "60000 * (intervals - 2 * trim) / duration if duration > 0 and intervals > 0 else 0",
     "Estimated BPM from positive tap intervals and their total and extremes in milliseconds. "
     "Discard both extremes at three intervals or more. Empty input returns zero.",
     "Use a short history when tracking deliberate tempo changes.",
     [(1500, 3, 400, 600, 120), (1200, 2, 500, 700, 100), (0, 0, 0, 0, 0)]),
    ("rhythm", "tempo-ramp", "start_bpm end_bpm duration elapsed",
     "t = min(duration, elapsed); area = t * (start_bpm + (end_bpm - start_bpm) * 0.5 * t / "
     "duration) if duration > 0 else 0; (area + (elapsed - t) * end_bpm) / 60",
     "Beats elapsed through a linear ramp between nonnegative tempos in beats per minute "
     "followed by constant final tempo. Zero duration changes immediately.",
     "Lengthen ramp for smoother transitions between zones.",
     [(60, 120, 4, 2, 2.5), (60, 120, 4, 6, 10), (60, 120, 0, 1, 2)]),
    ("rhythm", "polyrhythm", "step pulses steps rotation",
     "shift = step + rotation; hits = min(steps, pulses); floor((shift + 1) * hits / steps) - "
     "floor(shift * hits / steps) if steps > 0 else 0",
     "1 on an evenly distributed pulse, else 0, for zero based step, pulse and cycle counts and "
     "signed integer rotation. Empty cycles rest.",
     "Rotate a second pattern to interlock accents.",
     [(0, 3, 8, 0, 0), (2, 3, 8, 0, 1), (0, 3, 8, -1, 1), (0, 1, 0, 0, 0)]),
    ("rhythm", "voice-leading", "previous pitch_class",
     "octave = floor((previous - pitch_class) / 12 + 0.5); highest = floor((127 - pitch_class) "
     "/ 12); pitch_class + 12 * max(0, min(highest, octave))",
     "Nearest MIDI note from 0 to 127 with desired pitch class from 0 to 11 and previous MIDI "
     "note. Ties favor upward motion within range.",
     "Keep separate previous notes per harmony voice.",
     [(60, 11, 59), (60, 6, 66), (0, 11, 11), (127, 8, 116)]),
    ("rhythm", "note-frequency", "note tuning_hz bend",
     "tuning_hz * pow(2, (note - 69 + bend) / 12)",
     "Equal tempered frequency in Hz for MIDI note 0 through 127, positive A4 tuning and signed "
     "bend within 24 semitones.",
     "Use small bends to add expression without switching notes.",
     [(69, 440, 0, 440), (57, 440, 0, 220), (69, 432, 12, 864)]),
    ("rhythm", "music-marker", "previous current marker length",
     "crossed = 1 if previous < marker and marker <= current else 0; wrapped = 1 if marker > "
     "previous or marker <= current else 0; (crossed if current >= previous else wrapped) if "
     "marker < length else 0",
     "1 if a loop marker was crossed since previous frame position, excluding previous and "
     "including current. Use valid offsets within a positive loop and advance less than one "
     "cycle.",
     "Use an unwrapped clock for updates longer than a loop.",
     [(1, 5, 5, 8, 1), (5, 6, 5, 8, 0), (7, 1, 0, 8, 1), (7, 1, 4, 8, 0)]),
]
