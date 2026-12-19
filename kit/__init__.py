"""Portable gameplay helpers. Run with python -m kit."""

from .ports import TARGETS, show
from .rules import find

__all__ = ["TARGETS", "find", "show"]
