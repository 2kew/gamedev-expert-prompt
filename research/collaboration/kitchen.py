"""Kitchen lighting scene model and deterministic viewpoint measurements.

Scene parameters (`BASE`):
- `WindowLight.energy` (0.0..2.0, default 1.0): Local intensity of the window
  fixture. Contributes localized fill near the window and counter without
  coupling to the shared gameplay light bus or the neighboring room.
- `WindowLight.warmth` (0.0..1.0, default 0.0): Local color warmth of the
  window fixture (0.0 cool/neutral to 1.0 warm afternoon light).
- `Room.brightness` (0.0..2.0, default 1.0): Shared ambient illumination bus
  for the kitchen. Drives guard visibility exposure at both viewpoints, spills
  into the neighboring room (`next_room`), and illuminates the doorway warning.
- `Room.tint` (0.0..1.0, default 0.0): Room-wide color cast across walls and
  surfaces. Strong tint reduces doorway warning contrast.
- `Counter.roughness` (0.0..1.0, default 0.2): Surface roughness of the
  kitchen counter (0.0 mirror-like specular reflection to 1.0 diffuse matte).
  Higher roughness slightly reduces glare clutter around the key.
- `Key.glint` (0.0..1.0, default 0.0): Local specular highlight accent on the
  key. Improves key visibility from both viewpoints without changing ambient
  stealth exposure.
- `Key.contrast` (0.0..1.0, default 0.0): Local value/backdrop contrast behind
  the key on the counter. Improves key visibility from both viewpoints without
  changing ambient stealth exposure.

Derived measurements (`measure(state)`):
- Guard detection (`door.detected`, `sink.detected`):
  Samples the shared gameplay light bus (`Room.brightness`). The sink sits
  closer to the guard's sightline (exposure factor 0.92) than the recessed
  doorway (exposure factor 0.72). Detection triggers when exposure >= 1.0
  (for example, raising `Room.brightness` to 1.2 pushes sink exposure to 1.104
  and triggers detection at the sink while keeping the doorway at 0.864).
- Key visibility (`door.key_visibility`, `sink.key_visibility`):
  Combines dim baseline illumination from room brightness and window energy
  with local `Key.glint` and `Key.contrast` cues and a minor counter-glare
  term from `Counter.roughness`. Clamped to [0.0, 1.0].
- Warning contrast (`door.warning_contrast`, `sink.warning_contrast`):
  Peaks near baseline `Room.brightness == 1.0`, drops when the room becomes
  too dark or over-brightly washed out, and degrades under strong `Room.tint`.
  The sink viewpoint also sees minor local window spill. Clamped to [0.0, 1.0].
- Neighboring room spill (`next_room`):
  Proportional to the shared room brightness (`0.5 * Room.brightness`).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

BASE: dict[str, float] = {
    "WindowLight.energy": 1.0,
    "WindowLight.warmth": 0.0,
    "Room.brightness": 1.0,
    "Room.tint": 0.0,
    "Counter.roughness": 0.2,
    "Key.glint": 0.0,
    "Key.contrast": 0.0,
}

RANGES: dict[str, tuple[float, float]] = {
    "WindowLight.energy": (0.0, 2.0),
    "WindowLight.warmth": (0.0, 1.0),
    "Room.brightness": (0.0, 2.0),
    "Room.tint": (0.0, 1.0),
    "Counter.roughness": (0.0, 1.0),
    "Key.glint": (0.0, 1.0),
    "Key.contrast": (0.0, 1.0),
}

GUARD_DETECTION_THRESHOLD: float = 1.0
DOOR_EXPOSURE_FACTOR: float = 0.72
SINK_EXPOSURE_FACTOR: float = 0.92
NEXT_ROOM_SPILL_FACTOR: float = 0.5


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def validate(state: Any) -> dict[str, float]:
    """Validate a kitchen state mapping and return a normalized float dict.

    Raises ValueError if `state` is not a mapping, has missing or unexpected
    keys, has non-finite or non-numeric values (including booleans), or has
    any parameter outside its allowed range in `RANGES`.
    """
    if not isinstance(state, Mapping):
        raise ValueError(f"State must be a mapping, got {type(state).__name__}")

    expected_keys = set(BASE)
    actual_keys = set(state.keys())
    missing = sorted(expected_keys - actual_keys)
    extra = sorted(actual_keys - expected_keys)
    if missing or extra:
        parts: list[str] = []
        if missing:
            parts.append(f"missing keys: {', '.join(missing)}")
        if extra:
            parts.append(f"unexpected keys: {', '.join(extra)}")
        raise ValueError("Invalid state keys (" + "; ".join(parts) + ")")

    normalized: dict[str, float] = {}
    for key, (lo, hi) in RANGES.items():
        raw = state[key]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(
                f"Parameter {key!r} must be a finite number, got {raw!r}"
            )
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"Parameter {key!r} must be finite, got {raw!r}")
        if value < lo or value > hi:
            raise ValueError(
                f"Parameter {key!r}={value} out of allowed range [{lo}, {hi}]"
            )
        normalized[key] = value
    return normalized


def measure(state: Mapping[str, float]) -> dict[str, Any]:
    """Compute JSON-serializable viewpoint and neighboring-room measurements."""
    s = validate(state)

    energy = s["WindowLight.energy"]
    warmth = s["WindowLight.warmth"]
    brightness = s["Room.brightness"]
    tint = s["Room.tint"]
    roughness = s["Counter.roughness"]
    glint = s["Key.glint"]
    contrast = s["Key.contrast"]

    # Shared gameplay light drives guard detection at both viewpoints.
    door_detected = (DOOR_EXPOSURE_FACTOR * brightness) >= GUARD_DETECTION_THRESHOLD
    sink_detected = (SINK_EXPOSURE_FACTOR * brightness) >= GUARD_DETECTION_THRESHOLD

    # Key visibility starts dim at baseline; local glint and/or contrast
    # reliably lift visibility at both viewpoints without altering stealth.
    glare_relief = 0.04 * (roughness - BASE["Counter.roughness"])
    door_key = _clamp(
        0.18 * brightness
        + 0.10 * energy
        + 0.75 * glint
        + 0.74 * contrast
        + glare_relief
    )
    sink_key = _clamp(
        0.24 * brightness
        + 0.12 * energy
        + 0.72 * glint
        + 0.76 * contrast
        + glare_relief
    )

    # Doorway warning stays readable near baseline brightness and degrades
    # under darkness, over-bright washout, or strong room-wide tint.
    if brightness <= 1.0:
        brightness_clarity = brightness
    else:
        brightness_clarity = max(0.0, 1.0 - 0.35 * (brightness - 1.0))

    door_warning = _clamp(0.78 * brightness_clarity - 0.35 * tint)
    sink_warning = _clamp(
        0.68 * brightness_clarity
        - 0.28 * tint
        - 0.04 * warmth
        + 0.02 * (energy - BASE["WindowLight.energy"])
    )

    next_room = round(NEXT_ROOM_SPILL_FACTOR * brightness, 4)

    return {
        "door": {
            "detected": bool(door_detected),
            "key_visibility": round(door_key, 4),
            "warning_contrast": round(door_warning, 4),
        },
        "sink": {
            "detected": bool(sink_detected),
            "key_visibility": round(sink_key, 4),
            "warning_contrast": round(sink_warning, 4),
        },
        "next_room": next_room,
    }
