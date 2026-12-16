"""Executes a sealed footage edit (``_3_creative.motion.footage_moves``) as
timed FFmpeg filters: one per strength, switched on at every frame that needs
it, so their number does not grow with the cuts (each blur holds a
frame-sized buffer).

``flash_filters`` act on the source picture before captions are overlaid;
``whip_filters`` on the finished frames, captions included.
"""
from __future__ import annotations


def _windows(cut: float, seconds_before: float, seconds_after: float, fps):
    """(offset in frames, time window) of each output frame from
    ``seconds_before`` the cut to ``seconds_after`` it."""
    frame = 1 / float(fps)
    for k in range(-round(seconds_before / frame), round(seconds_after / frame) + 1):
        start = cut + k * frame - frame / 2
        if start + frame > 0:
            yield k, f"between(t,{max(0., start):.6f},{start + frame - 1e-4:.6f})"


def _any_of(times: list[str]) -> str:
    """The sum of ``times``, grouped in halves: FFmpeg 9 refuses an expression
    over 100 levels deep, and a plain sum is one level per term."""
    if len(times) <= 16:
        return "+".join(times)
    half = len(times) // 2
    return f"({_any_of(times[:half])})+({_any_of(times[half:])})"


def _timed(windows: dict[str, list[str]]) -> list[str]:
    """Each filter switched on in all of its windows."""
    return [f"{name}:enable='{_any_of(times)}'" for name, times in windows.items()]


def flash_filters(edit: dict | None, fps) -> list[str]:
    """Filters lifting the footage toward white on each flash's cut: ``lift``
    on the cut frame, easing out quadratically to nothing after ``seconds``."""
    windows: dict[str, list[str]] = {}
    for cut, seconds, lift in (edit or {}).get("flashes", ()):
        frames = max(1, round(seconds * float(fps)))
        for k, window in _windows(cut, 0., seconds, fps):
            amount = lift * (1 - k / frames) ** 2
            if amount < .005:
                continue
            expression = f"val+(255-val)*{amount:.4f}"
            windows.setdefault(f"lutrgb=r='{expression}':g='{expression}':b='{expression}'", []).append(window)
    return _timed(windows)


def whip_filters(edit: dict | None, width: int, fps) -> str:
    """Filters blurring the finished frames around each whip's cut: a
    directional blur peaking on the cut frame, fading quadratically over
    ``half_seconds`` on each side. Empty without whips."""
    windows: dict[str, list[str]] = {}
    for cut, half, radius_ratio, angle in (edit or {}).get("whips", ()):
        frames = max(1, round(half * float(fps)))
        for k, window in _windows(cut, half, half, fps):
            radius = radius_ratio * width * (1 - abs(k) / (frames + 1)) ** 2
            if radius >= 1:
                windows.setdefault(f"dblur=angle={angle:g}:radius={radius:.1f}", []).append(window)
    return ",".join(_timed(windows))
