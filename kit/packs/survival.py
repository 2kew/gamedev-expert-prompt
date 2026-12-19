"""Scent tracking and competing food lures. The host owns markers, paths and timers."""

from ._rounding import boundary

RULES = [
    ("survival", "scent-trail", "carry distance spacing teleported",
     "intervals = (max(0, carry) + max(0, distance)) / spacing if teleported <= 0 and spacing > 0 else 0; "
     f"{boundary('intervals', 'floor')}",
     "Scent markers to place along this ground segment, including distance carried from the previous step.",
     "Place the first at spacing minus carry. Keep the remaining distance and clear it on teleport.",
     [(.25, 2.9, 1, 0, 3), (0, .2, 1, 0, 0), (.4, 50, 1, 1, 0), (0, 1, 0, 0, 0), (0, .3, .1, 0, 3)]),
    ("survival", "rain-washout", "strength dry_rate wash_rate rain shelter dt",
     "exposure = max(0, rain) * (1 - min(1, max(0, shelter))); "
     "loss = (max(0, dry_rate) + max(0, wash_rate) * exposure) * max(0, dt); max(0, strength - loss)",
     "Remaining scent strength on a marker after dry decay and local rain. Shelter 1 blocks all rain.",
     "Apply before sensing. Raise wash_rate to erase exposed trails sooner and retire markers at zero.",
     [(1, .1, .5, 1, 0, 1, .4), (1, .1, .5, 1, 1, 1, .9),
      (1, .1, .5, 1, .5, 1, .65), (.4, .1, .5, 1, 0, 1, 0), (0, .1, .5, 0, 0, 1, 0)]),
    ("survival", "scent-memory", "prior observed distance radius threshold forget_rate dt",
     "local = observed * max(0, 1 - max(0, distance) / radius) if radius > 0 else 0; "
     "faded = max(0, prior - max(0, forget_rate * dt)); max(faded, local) if local >= threshold else faded",
     "Updated confidence for one sensed marker. A weak or out-of-range observation leaves only fading memory.",
     "Store clues separately. Increase forget_rate to shorten investigation after a trail fades.",
     [(.2, 1, 2, 8, .5, .1, 1, .75), (.8, .3, 0, 8, .5, .1, 1, .7),
      (.4, 1, 9, 8, .5, .2, 3, 0), (0, 1, 0, 0, .5, .1, 1, 0)]),
    ("survival", "lure-selection", "tracking food freshness distance available current margin",
     "bait = food * freshness / (1 + max(0, distance)) if available > 0 else 0; "
     "guard = max(0, margin) if current == 1 and tracking > 0 else -max(0, margin) if current == 2 and bait > 0 else 0; "
     "2 if bait > 0 and (tracking <= 0 or bait > tracking + guard or (current == 2 and bait == tracking + guard)) "
     "else 1 if tracking > 0 else 0",
     "Goal ID for patrol 0, scent 1 or food 2. Only reachable unclaimed food competes with a valid trail.",
     "Zero tracking for invalid trails. Feed back the winner and raise margin to resist repeated switching.",
     [(.5, 1.1, 1, 1, 1, 1, .1, 1), (.5, 2, 1, 1, 1, 1, .1, 2), (.55, 1, 1, 1, 1, 2, .1, 2),
      (.2, 4, 1, 0, 0, 2, .5, 1), (0, 1, 0, 0, 1, 2, .1, 0), (0, .1, 1, 0, 1, 1, 1, 2)]),
    ("survival", "investigation", "goal changed reachable arrived elapsed timeout",
     "0 if goal <= 0 else 1 if changed > 0 else -1 if reachable <= 0 or elapsed >= timeout else 3 if arrived > 0 else 2",
     "Next action for idle 0, request route 1, follow 2, search 3 or reject clue -1.",
     "Reset elapsed on a new route and remove rejected clues before rescoring. Increase timeout for long approaches.",
     [(0, 0, 1, 0, 0, 5, 0), (1, 1, 0, 0, 6, 5, 1), (2, 0, 1, 0, 1, 5, 2),
      (1, 0, 1, 1, 2, 5, 3), (1, 0, 0, 0, 1, 5, -1), (1, 0, 1, 1, 5, 5, -1)]),
]
