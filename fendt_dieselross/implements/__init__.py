"""Interchangeable classic 1950s rear implements for the Fendt Dieselross F24."""

from .drehpflug import build_drehpflug
from .kartoffelroder import build_kartoffelroder
from .kipper import build_kipper
from .kreiselheuer import build_kreiselheuer

__all__ = [
    "build_drehpflug",
    "build_kartoffelroder",
    "build_kipper",
    "build_kreiselheuer",
]
