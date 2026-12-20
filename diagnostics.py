"""Measure local combat and frame traces, optionally pairing two captures by trial ID."""
from __future__ import annotations

import argparse
from decimal import Context, Decimal
import json
import math
from pathlib import Path
import stat
import sys


MAX_BYTES = 4 * 1024 * 1024
MAX_TRIALS = 10_000
MAX_FRAMES = 250_000

INTERVALS = {
    "button_to_start_ms": ("input_ms", "start_ms"),
    "startup_ms": ("start_ms", "hitbox_on_ms"),
    "hitbox_active_ms": ("hitbox_on_ms", "hitbox_off_ms"),
    "hitbox_to_contact_ms": ("hitbox_on_ms", "contact_ms"),
    "button_to_contact_ms": ("input_ms", "contact_ms"),
    "hitstop_ms": ("hitstop_start_ms", "hitstop_end_ms"),
    "feedback_delay_ms": ("contact_ms", "feedback_ms"),
    "reaction_delay_ms": ("contact_ms", "reaction_ms"),
}
EVENTS = {key for pair in INTERVALS.values() for key in pair}
ORDER = ("input_ms", "start_ms", "hitbox_on_ms", "contact_ms")


def _fields(obj, allowed, label):
    if not isinstance(obj, dict):
        raise ValueError(f"{label} must be an object")
    for key in obj:
        if key not in allowed:
            raise ValueError(f"{label} has an unknown field")


def _name(value, label):
    if (not isinstance(value, str) or not 1 <= len(value) <= 128
            or not value.isprintable() or value.strip() != value):
        raise ValueError(f"{label} must be a nonempty, trimmed printable string (max 128)")
    return value


def _number(value, label, *, positive=False):
    if type(value) not in (int, float) or not 0 <= value <= 2**53 or (positive and value == 0):
        sign = "positive" if positive else "nonnegative"
        raise ValueError(f"{label} must be a finite {sign} number up to 2^53")
    return value


def _target(value):
    fps = _number(value, "fps", positive=True)
    if not math.isfinite(1000 / fps):
        raise ValueError("fps is too small to compute the frame budget")
    return fps


def _distribution(values):
    data = sorted(values)
    if not data:
        return dict(n=0, median=None, p95=None, min=None, max=None)
    mid = len(data) // 2
    center = data[mid]
    if len(data) % 2 == 0:
        clock = Context(prec=350)
        total = clock.add(Decimal(str(data[mid - 1])), Decimal(str(center)))
        center = float(clock.divide(total, Decimal(2)))
    # Nearest rank, so the tail statistic always represents an observed sample.
    return dict(n=len(data), median=center, p95=data[(95 * len(data) - 1) // 100],
                min=data[0], max=data[-1])


def _ordering_error(events):
    # Skip absent events, retaining order checks across gaps in the capture.
    for tail in (("hitbox_off_ms",), ("hitstop_start_ms", "hitstop_end_ms"),
                 ("feedback_ms",), ("reaction_ms",)):
        known = [k for k in ORDER + tail if k in events]
        for earlier, later in zip(known, known[1:]):
            if events[later] < events[earlier]:
                return f"{later} precedes {earlier}"
    return None


def _measure(trace, fps):
    _fields(trace, {"scenario", "fps", "trials"}, "trace")
    if "scenario" in trace:
        _name(trace["scenario"], "scenario")
    if "fps" in trace:
        _target(trace["fps"])
    fps = _target(fps) if fps is not None else trace.get("fps")
    budget = 1000 / fps if fps else None
    trials = trace.get("trials")
    if not isinstance(trials, list) or not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError(f"trials must be an array of 1 to {MAX_TRIALS} trials")

    samples = {}
    # Subtract the displayed decimal timestamps before converting the duration
    # to float. Allow 16 integer digits (2^53) and up to 324 fractional places.
    clock = Context(prec=340)
    frame_times = []
    over = invalid = presses = 0
    findings = []
    caveats = ["Event times measure the instrumented callbacks on the recorded clock. "
               "They cannot establish display latency or player preference."]
    for index, row in enumerate(trials):
        label = f"trials[{index}]"
        _fields(row, EVENTS | {"id", "missed", "frames_ms"}, label)
        trial = _name(row.get("id"), f"{label}.id")
        if trial in samples:
            raise ValueError(f"duplicate trial id at {label}")
        values = samples[trial] = {}
        frames = row.get("frames_ms", [])
        if not isinstance(frames, list) or len(frame_times) + len(frames) > MAX_FRAMES:
            raise ValueError(f"{label}.frames_ms must be an array (max {MAX_FRAMES} frames per trace)")
        if frames:
            for i, frame in enumerate(frames):
                _number(frame, f"{label}.frames_ms[{i}]", positive=True)
            frame_times.extend(frames)
            stats = _distribution(frames)
            values.update(frame_median_ms=stats["median"], frame_p95_ms=stats["p95"])
            if budget is not None:
                count = sum(frame > budget for frame in frames)
                over += count
                values["over_budget_pct"] = 100 * count / len(frames)

        events = {key: _number(row[key], f"{label}.{key}") for key in EVENTS if key in row}
        if not frames and not events:
            raise ValueError(f"{label} needs at least one timestamp or frame duration")
        if "missed" in row:
            if type(row["missed"]) is not bool or "input_ms" not in events:
                raise ValueError(f"{label}.missed requires a boolean and input_ms")
            if row["missed"] and len(events) > 1:
                raise ValueError(f"{label} cannot record a missed input and attack events together")
        error = _ordering_error(events)
        if error:
            invalid += 1
            if invalid <= 3:
                findings.append(f"{label}: {error}. Attack excluded.")
            continue
        if "input_ms" in events:
            presses += 1
            if "missed" in row or "start_ms" in events:
                values["missed_pct"] = 100 if row.get("missed") else 0
        for metric, (start, end) in INTERVALS.items():
            if start in events and end in events:
                first, last = events[start], events[end]
                if type(first) is int and type(last) is int:
                    values[metric] = last - first
                else:
                    values[metric] = float(clock.subtract(Decimal(str(last)), Decimal(str(first))))

    metrics = {key: _distribution(v[key] for v in samples.values() if key in v)
               for key in INTERVALS}
    outcomes = [v["missed_pct"] for v in samples.values() if "missed_pct" in v]
    missed = outcomes.count(100)
    unknown = presses - len(outcomes)
    inputs = dict(presses=presses, known=len(outcomes), missed=missed, unknown=unknown,
                  missed_pct=100 * missed / len(outcomes) if outcomes else None)
    frames = dict(_distribution(frame_times), budget_ms=budget,
                  over_budget=over if budget is not None and frame_times else None,
                  over_budget_pct=100 * over / len(frame_times) if budget is not None and frame_times else None)
    if invalid:
        caveats.append(f"{invalid} invalid attack timelines excluded. Independent frame samples retained.")
    if missed:
        findings.append(f"{missed}/{len(outcomes)} known input outcomes were recorded as missed.")
    if unknown:
        caveats.append(f"{unknown} input outcomes unknown. Log start_ms or an explicit missed flag.")
    if over:
        findings.append(f"{over}/{len(frame_times)} frame intervals exceeded the {budget:.6g} ms budget.")
    if frame_times and budget is None:
        caveats.append("No target fps provided. Frame budget checks skipped.")
    if any(m["n"] < len(trials) for m in metrics.values()):
        caveats.append("Each timing uses only trials with both endpoints. A missing event is not a zero.")
    if fps != trace.get("fps") and "fps" in trace:
        caveats.append(f"Budget override replaces the recorded {trace['fps']} fps target.")
    return dict(trials=len(trials), invalid_attacks=invalid, fps=fps, inputs=inputs, metrics=metrics,
                frames=frames, findings=findings, caveats=caveats), samples


def analyze(trace, *, fps=None):
    """Return aggregate measurements without retaining trial identifiers or event streams."""
    return _measure(trace, fps)[0]


def compare(baseline, variant, *, fps=None):
    """Compare only measurements available for the same trial on both sides."""
    a, before = _measure(baseline, fps)
    b, after = _measure(variant, fps)
    if baseline.get("scenario") != variant.get("scenario"):
        raise ValueError("scenario must match across traces")
    if a["fps"] != b["fps"]:
        raise ValueError("different fps targets. Supply a common fps for budget checks")
    common = before.keys() & after.keys()
    caveats = ["Deltas are variant minus baseline within each pair. Whole-trace summaries include "
               "unmatched trials. These observations do not prove a win or a cause."]
    if not baseline.get("scenario"):
        caveats.append("Scenario unspecified. Verify that matching IDs represent the same conditions.")
    if len(common) < max(len(before), len(after)):
        caveats.append("Unmatched IDs excluded from all paired measurements.")
    paired = {}
    findings = []
    missing = []
    for key in (*INTERVALS, "missed_pct", "frame_median_ms", "frame_p95_ms", "over_budget_pct"):
        pairs = [(before[i][key], after[i][key]) for i in common if key in before[i] and key in after[i]]
        if not pairs:
            if any(key in before[i] or key in after[i] for i in common):
                missing.append(key)
            continue
        clock = Context(prec=350)
        changes = [float(clock.subtract(Decimal(str(right)), Decimal(str(left)))) for left, right in pairs]
        unit = "percentage points" if key.endswith("_pct") else "ms"
        stats = _distribution(changes)
        paired[key] = dict(stats, unit=unit, lower=sum(x < 0 for x in changes),
                           higher=sum(x > 0 for x in changes), unchanged=changes.count(0))
        if key.endswith("_pct"):
            delta = math.fsum(changes) / len(changes)
            paired[key]["mean"] = delta
            statistic = "mean"
        else:
            delta = stats["median"]
            statistic = "median"
        if any(changes):
            findings.append(f"{key}: {statistic} delta {delta:+.6g} {unit} in {len(pairs)} pairs "
                            f"({paired[key]['lower']} lower, {paired[key]['higher']} higher).")
    if not paired:
        caveats.append("No comparable measurements. Record the same endpoints for matching trial IDs.")
    if missing:
        caveats.append("No usable pairs for " + ", ".join(missing) + ".")
    if any(v["n"] < len(common) for v in paired.values()):
        caveats.append("Pair counts vary by metric. Lost outcomes or missing events can bias the comparison.")
    return dict(baseline=a, variant=b, matched_trials=len(common), baseline_only=len(before) - len(common),
                variant_only=len(after) - len(common), paired=paired, findings=findings, caveats=caveats)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _integer(token):
    # Bound conversion work even on Python versions without an integer digit limit.
    if len(token) > 17:
        raise ValueError("oversized JSON integer")
    return int(token)


def _decimal(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    if value == 0 and token.lower().partition("e")[0].strip("-0."):
        raise ValueError("JSON number underflow")
    if abs(value) >= 2**53 and Decimal(token).copy_abs() > 2**53:
        raise ValueError("JSON number exceeds 2^53")
    return value


def load(path):
    """Decode bounded local JSON. Analyze or compare the result to validate the trace."""
    if str(path).replace("\\", "/").startswith("//"):
        raise ValueError("expected a regular local trace file")
    # Keep '..' until its preceding component has been checked for redirection.
    path = Path(path).absolute()
    if path.drive.startswith("\\\\"):
        raise ValueError("expected a regular local trace file")
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except (FileNotFoundError, NotADirectoryError):
            raise ValueError("expected a regular local trace file") from None
        if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("trace paths cannot contain links or reparse points")
        expected = stat.S_ISREG if part == path else stat.S_ISDIR
        if not expected(info.st_mode):
            raise ValueError("expected a regular local trace file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"trace exceeds {MAX_BYTES} bytes")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                          parse_int=_integer, parse_float=_decimal, parse_constant=_decimal)
    except RecursionError:
        raise ValueError("JSON nesting too deep") from None


def _report(summary):
    print(f"{summary['trials']} trials, {summary['invalid_attacks']} invalid attacks")
    inputs = summary["inputs"]
    print(f"Inputs: {inputs['missed']} missed / {inputs['known']} known, {inputs['unknown']} unknown")
    for key, data in {**summary["metrics"], "frame_ms": summary["frames"]}.items():
        if data["n"]:
            print(f"{key}: n={data['n']}, median={data['median']:.6g}, p95={data['p95']:.6g}, "
                  f"range={data['min']:.6g}..{data['max']:.6g} ms")
    frames = summary["frames"]
    if frames["over_budget"] is not None:
        print(f"Budget: {frames['budget_ms']:.6g} ms, {frames['over_budget_pct']:.6g}% over")
    for line in summary["findings"] + summary["caveats"]:
        print("-", line)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", help="Local UTF-8 JSON trace")
    parser.add_argument("variant", nargs="?", help="Second trace from the same scenario")
    parser.add_argument("--fps", type=_decimal, help="Override the target frame rate for both traces")
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    args = parser.parse_args(argv)
    try:
        trace = load(args.baseline)
        if args.variant is None:
            result = analyze(trace, fps=args.fps)
        else:
            result = compare(trace, load(args.variant), fps=args.fps)
    except (ValueError, OSError) as exc:
        print(f"diagnostics: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, allow_nan=False))
    elif args.variant is None:
        _report(result)
    else:
        for key in ("baseline", "variant"):
            print(key.title())
            _report(result[key])
        print(f"Matched trials: {result['matched_trials']}, baseline only: {result['baseline_only']}, "
              f"variant only: {result['variant_only']}")
        for key, data in result["paired"].items():
            if data["unchanged"] == data["n"]:
                print(f"{key}: unchanged in {data['n']} pairs")
        for line in result["findings"] + result["caveats"]:
            print("-", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
