"""Trusted, authored rules and independent expected examples."""

from . import flight, motion, production, rendering, settlement, sound, survival, systems, tabletop, tactics, vehicles

PACKS = {
    "motion": motion.RULES,
    "systems": systems.RULES,
    "survival": survival.RULES,
    "vehicles": vehicles.RULES,
    "flight": flight.RULES,
    "production": production.RULES,
    "settlement": settlement.RULES,
    "rendering": rendering.RULES,
    "sound": sound.RULES,
    "tactics": tactics.RULES,
    "tabletop": tabletop.RULES,
}
