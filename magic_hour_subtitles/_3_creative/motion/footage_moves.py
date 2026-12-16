"""Edits to the footage itself on its cuts: whip blurs and exposure flashes
(Luxe's real-estate promo reference).

``plan_footage_moves`` decides them from the cuts, as a footage edit: plain
tuples, sealed with the compositor settings and executed by
``_5_render.footage_edit``. Whips are ``(cut, half_seconds, radius_ratio,
angle)``: a directional blur of up to ``radius_ratio`` of the width on the
cut, fading over ``half_seconds`` on each side, applied to the finished
frames, captions included. Flashes are ``(cut, seconds, lift)``: the footage
lifted ``lift`` of the way to white on the cut, back to normal after
``seconds``; captions are not flashed.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FootageMotion:
    """A template's footage edit (``plan_footage_moves``), measured on the reference.

    Cuts alternate a whip blur (``whip_half_seconds`` each side,
    ``whip_radius_ratio`` of the width at its peak, ``whip_angle`` degrees)
    and a flash (``flash_lift`` of the way to white, gone after
    ``flash_seconds``), starting with a whip."""

    whip_half_seconds: float
    whip_radius_ratio: float
    whip_angle: float
    flash_seconds: float
    flash_lift: float


def plan_footage_moves(analyses, duration: float, motion: FootageMotion) -> dict:
    """The footage edit for the cuts in ``analyses``."""
    cuts = sorted(a.timestamp for a in analyses if a.scene_cut and 0 < a.timestamp < duration)
    whips, flashes = [], []
    for number, cut in enumerate(cuts):
        if number % 2 == 0:
            whips.append((round(cut, 4), motion.whip_half_seconds, motion.whip_radius_ratio, motion.whip_angle))
        else:
            flashes.append((round(cut, 4), motion.flash_seconds, motion.flash_lift))
    return {"whips": tuple(whips), "flashes": tuple(flashes)}
