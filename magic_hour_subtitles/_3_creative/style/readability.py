"""Bounded Layer 3 readability support from final-region sampled evidence.

Runs after creative and subject-palette styling. It resolves existing dark
stroke or permitted backing, and picks one fill per video for difference-blended
words (silver, or translucent white where silver would not read).
Speech timing and motion remain unchanged.
"""
from bisect import bisect_left, bisect_right
from dataclasses import replace
from math import ceil, floor

import numpy as np

from magic_hour_subtitles.core.models import (
    FontRole, FrameAnalysis, StyleConfig, SubtitleState, VideoInfo, WordTransform)
from .visual_style_plan import ContrastPolicy

# Tiny highlights do not justify a caption-wide treatment. Broad failures do.
MIN_POOR_CONTRAST_FRACTION = 0.20
MAX_EVIDENCE_DISTANCE_SECONDS = 0.5
MAX_SUPPORT_EDGE_WIDTH = 2
MAX_SUPPORT_EDGE_ALPHA = 220
MAX_SUPPORT_BACKING_ALPHA = 205
# Block-consistent support: a caption block keeps backing only when backed
# states cover this share of its display time; then every state of the block
# uses the same (strongest) backing, so it never flickers mid-caption.
MIN_BLOCK_SUPPORT_FRACTION = 0.30


def relative_luma(values):
    """Linear-light sRGB channels (0-1) from 0-255 values; weight by Rec. 709 for luminance."""
    channel = np.asarray(values, dtype=float) / 255
    return np.where(channel <= .04045, channel / 12.92, ((channel + .055) / 1.055) ** 2.4)


def color_luma(color):
    """WCAG relative luminance of a #RRGGBB color."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return float(np.dot(relative_luma(rgb), (.2126, .7152, .0722)))


def local_pixels(frame, box, video):
    """Gray-map pixels (0-255) under a frame-space box."""
    height,width=frame.gray_map.shape[:2]
    left,top,right,bottom=box
    x0,y0=max(0,floor(left*width/video.width)),max(0,floor(top*height/video.height))
    x1,y1=min(width,ceil(right*width/video.width)),min(height,ceil(bottom*height/video.height))
    return frame.gray_map[y0:y1,x0:x1].astype(float).ravel()


def _evidence_frames(state, frames, times, cuts):
    """The sampled frames that show a state's footage: those inside it, after
    the one nearest its start when close enough and not across a cut.
    ``frames`` (at ``times``) and ``cuts`` are in time order and searched, so
    the work grows with the video's length, not with its square."""
    after = bisect_right(times, state.start)
    found = frames[after:bisect_left(times, state.end)]
    beside = [i for i in (bisect_left(times, state.start) - 1, bisect_left(times, state.start)) if 0 <= i < len(times)]
    if beside:
        nearest = min(beside, key=lambda i: abs(times[i] - state.start))
        low, high = sorted((times[nearest], state.start))
        if high - low <= MAX_EVIDENCE_DISTANCE_SECONDS and bisect_right(cuts, low) == bisect_right(cuts, high):
            found = [frames[nearest], *found]
    return found


def _gray_frames(analyses):
    """(frames with a gray map, their times, the cut times), in time order."""
    frames = sorted((f for f in analyses if isinstance(f.gray_map, np.ndarray) and f.gray_map.size),
                    key=lambda f: f.timestamp)
    return frames, [f.timestamp for f in frames], sorted(f.timestamp for f in analyses if f.scene_cut)


def _measure_local_evidence(state, style, video, boxes, frame, policy):
    samples, contrasts, colors = [], [], []
    for word, (left, top, right, bottom) in zip(state.rendered_words, boxes, strict=True):
        if not word.text or word.opacity <= 0 or word.visible_characters == 0:
            continue
        pixels = local_pixels(frame,(left,top,right,bottom),video)
        if not pixels.size:
            continue
        color = word.resolved_color or (style.highlight_color if word.font_role in (FontRole.HIGHLIGHT, FontRole.NUMERIC) else style.font_color)
        foreground = color_luma(color)
        # Existing dark backing already supplies separation; do not stack support.
        if style.backplate_enabled:
            pixels = pixels * (1 - style.backplate_alpha / 255) + int(style.backplate_color[1:3], 16) * style.backplate_alpha / 255
        if (word.resolved_blend_mode or style.text_blend_mode) == "difference":
            rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)])
            # Existing gray-map evidence is a luminance proxy, not RGB inference.
            foreground = relative_luma(np.abs(pixels[:, None] - rgb)) @ np.array((.2126, .7152, .0722))
        background = relative_luma(pixels)
        ratio = (np.maximum(foreground, background) + .05) / (np.minimum(foreground, background) + .05)
        samples.extend(pixels); contrasts.extend(ratio); colors.append(color)
    if not samples:
        return None
    target = _contrast_target(state, style, policy)
    poor_fraction = float(np.mean(np.asarray(contrasts) < target))
    p10 = float(np.percentile(contrasts, 10))
    return samples, colors, {"sample_timestamp": frame.timestamp,
        "local_luma_mean": round(float(np.mean(samples)), 3),
        "local_luma_p90": round(float(np.percentile(samples, 90)), 3),
        "contrast_p10": round(p10, 3),
        "poor_contrast_fraction": round(poor_fraction, 3),
        "foreground_colors": sorted(set(colors))}


def _contrast_target(state, style, policy):
    # The large-display policy is authored only for Redline's real ExtraBold
    # face. Small support retains the ordinary contrast target; no other
    # template changes its readability policy.
    if policy.mode == 'large_display' and any(style.font_size*w.scale < 24
            for w in state.rendered_words if w.text):
        return 4.5
    return policy.target_contrast_ratio


def apply_local_readability_support(
    states: list[SubtitleState], base: StyleConfig, video: VideoInfo,
    analyses: list[FrameAnalysis], regions: list[list[tuple[int, int, int, int]]],
    policy: ContrastPolicy,
) -> tuple[list[SubtitleState], list[dict]]:
    """Resolve support using local gray-map pixels under final visible words.

    Missing/distant evidence leaves styling unchanged. Existing scene-cut
    evidence prevents borrowing a sample from the other side of a known cut.
    Grayscale evidence yields a WCAG-informed luminance proxy, not RGB WCAG.
    """
    frames = [f for f in analyses if isinstance(f.gray_map, np.ndarray) and f.gray_map.size]
    cuts = sorted(f.timestamp for f in analyses if f.scene_cut)
    result, records = [], []
    for index, (state, boxes) in enumerate(zip(states, regions, strict=True)):
        style = state.visual_style or base
        record = {"state_index": index, "start": state.start, "end": state.end,
                  "regions": boxes, "treatment": "unchanged"}
        frame = min(frames, key=lambda f: abs(f.timestamp - state.start)) if frames else None
        if frame is None or abs(frame.timestamp - state.start) > MAX_EVIDENCE_DISTANCE_SECONDS or any(
            min(frame.timestamp, state.start) < cut <= max(frame.timestamp, state.start) for cut in cuts
        ):
            record["reason"] = "local_evidence_unavailable"
            result.append(state); records.append(record)
            continue
        # A held state can see moving imagery or a cut while its anchor stays
        # fixed. Cover its entire display interval using existing samples.
        candidates = [frame] + [f for f in frames if state.start < f.timestamp < state.end]
        measured = [e for f in candidates
                    if (e := _measure_local_evidence(state, style, video, boxes, f, policy)) is not None]
        if not measured:
            record["reason"] = "empty_visible_region"
            result.append(state); records.append(record)
            continue
        bright = [e for e in measured if e[2]["local_luma_p90"] >= 135]
        samples, colors, evidence = max(measured if style.text_blend_mode == "difference" else (bright or measured), key=lambda e: e[2]["poor_contrast_fraction"])
        record.update(evidence)
        poor_fraction = evidence["poor_contrast_fraction"]
        p10 = evidence["contrast_p10"]
        existing_dark_edge = (style.outline_width >= 1 and style.outline_alpha >= 200
                              and color_luma(style.outline_color) < .05
                              and all(not w.resolved_weight_boost or w.resolved_edge_alpha is not None
                                      for w in state.rendered_words))
        if style.text_blend_mode == "normal" and record["local_luma_p90"] < 135:
            record["reason"] = "outside_bright_background_scope"
            result.append(state); records.append(record)
            continue
        if poor_fraction < MIN_POOR_CONTRAST_FRACTION or existing_dark_edge:
            record["reason"] = "adequate_contrast" if not existing_dark_edge else "existing_dark_edge"
            result.append(state); records.append(record)
            continue
        if not policy.allow_edge_strengthening:
            if policy.allow_backing:
                # Use the existing backing primitive when the authored visual
                # identity forbids an edge. Final geometry approval budgets its
                # padding; replay persists this resolved support unchanged.
                background = float(np.percentile(samples, 90))
                foreground = min(color_luma(color) for color in colors)
                alpha = next((a for a in range(1, MAX_SUPPORT_BACKING_ALPHA + 1)
                    if (foreground + .05) / (float(relative_luma(background*(1-a/255))) + .05)
                    >= _contrast_target(state, style, policy)), MAX_SUPPORT_BACKING_ALPHA)
                supported = replace(style,backplate_enabled=True,
                                    backplate_alpha=max(style.backplate_alpha,alpha))
                if policy.mode == 'large_display':
                    supported = replace(supported, backplate_padding_ratio=.035,
                                        backplate_radius_ratio=.04)
                result.append(replace(state,visual_style=supported))
                record.update(treatment="backing",reason="edge_disallowed_local_low_contrast",
                              backplate_alpha=supported.backplate_alpha)
                records.append(record)
                continue
            record["reason"] = "edge_support_disallowed"
            result.append(state); records.append(record)
            continue
        # Smallest opacity meeting the permitted contrast target against local
        # bright evidence. Bound both opacity and width; never change the hue.
        background = float(np.percentile(samples, 90))
        foreground = (min(float(relative_luma(np.abs(background - np.array([int(color[i:i + 2], 16)
                         for i in (1, 3, 5)]))) @ np.array((.2126, .7152, .0722))) for color in colors)
                      if style.text_blend_mode == "difference"
                      else min(color_luma(color) for color in colors))
        alpha = next((a for a in range(1, MAX_SUPPORT_EDGE_ALPHA + 1)
                      if (foreground + .05) / (float(relative_luma(background * (1 - a / 255))) + .05)
                      >= policy.target_contrast_ratio), MAX_SUPPORT_EDGE_ALPHA)
        width = 2 if poor_fraction >= .75 and p10 < 1.5 else 1
        supported = replace(style, outline_color="#000000", outline_width=max(style.outline_width, min(width, MAX_SUPPORT_EDGE_WIDTH)),
                            outline_alpha=min(MAX_SUPPORT_EDGE_ALPHA, max(style.outline_alpha if style.outline_width > 0 else 0, alpha)))
        result.append(replace(state, visual_style=supported, rendered_words=[
            replace(word, resolved_edge_alpha=supported.outline_alpha) for word in state.rendered_words
        ]))
        record.update(treatment="dark_edge", outline_width=supported.outline_width,
                      outline_alpha=supported.outline_alpha, reason="local_low_contrast")
        records.append(record)
    return result, records


def unify_block_readability_support(states, base, blocks):
    """Resolve one support treatment per caption block (backing and shadow).

    Contrast tiers and local readability decide support per reveal state;
    within one caption that would make a backing box or a heavier shadow
    switch on and off as words appear. blocks lists the state indices of
    each caption block. A block keeps backing only when backed states cover
    MIN_BLOCK_SUPPORT_FRACTION of its display time (then all states share the
    strongest backing); otherwise no state in it is backed. Shadow uses the
    block's strongest resolved shadow. Speech, geometry, glyph colors and the
    authored edge are untouched.
    """
    result, records = list(states), []
    for block in blocks:
        if not block:
            continue
        styles = [states[i].visual_style or base for i in block]
        durations = [max(0., states[i].end - states[i].start) for i in block]
        backed = [s for s in styles if s.backplate_enabled]
        share = (sum(d for d, s in zip(durations, styles) if s.backplate_enabled)
                 / max(sum(durations), 1e-9))
        keep = bool(backed) and share >= MIN_BLOCK_SUPPORT_FRACTION
        strongest = max(backed, key=lambda s: s.backplate_alpha) if keep else None
        shadow = max(styles, key=lambda s: (s.shadow_alpha, s.shadow_blur, s.shadow_offset))
        for i, style in zip(block, styles):
            unified = replace(style, backplate_enabled=keep,
                              shadow_alpha=shadow.shadow_alpha, shadow_blur=shadow.shadow_blur,
                              shadow_offset=shadow.shadow_offset)
            source = strongest if keep else base
            unified = replace(unified, backplate_alpha=source.backplate_alpha,
                              backplate_color=source.backplate_color,
                              backplate_padding_ratio=source.backplate_padding_ratio,
                              backplate_radius_ratio=source.backplate_radius_ratio)
            result[i] = replace(states[i], visual_style=None if unified == base else unified)
        records.append(dict(start=round(states[block[0]].start, 3), states=len(block),
                            backing=keep, backing_share=round(share, 3),
                            backplate_alpha=strongest.backplate_alpha if keep else 0,
                            shadow_alpha=shadow.shadow_alpha))
    return result, records



# A block whose text sits on pixels at least this bright (median gray-map luma
# under its words, in any sampled frame of its display) gets a dark backdrop:
# white text needs separation there. Darker frames keep the authored look.
BRIGHT_BACKDROP_LUMA = 140
BACKDROP_GLOW_ALPHA = 255
BACKDROP_GLOW_BLUR_RATIO = .07
# A tight dark core hugging each glyph, as the shared optical core glow.
BACKDROP_CORE_ALPHA = 245
BACKDROP_CORE_BLUR_RATIO = .03
BACKDROP_SHADOW_ALPHA = 255


def apply_bright_backdrop_shadow(
    states: list[SubtitleState], base: StyleConfig, video: VideoInfo,
    analyses: list[FrameAnalysis], regions: list[list[tuple[int, int, int, int]]],
    block_of: list[int | None],
) -> tuple[list[SubtitleState], list[dict]]:
    """Add a black centred glow and stronger shadow to blocks over bright backgrounds.

    A whole block switches together, so a phrase never changes treatment
    mid-display. Without local evidence the authored look is kept.
    """
    frames = [f for f in analyses if isinstance(f.gray_map, np.ndarray) and f.gray_map.size]
    brightest: dict[int, float] = {}
    for state, boxes, block in zip(states, regions, block_of, strict=True):
        if block is None or not frames:
            continue
        nearest = min(frames, key=lambda f: abs(f.timestamp - state.start))
        candidates = ([nearest] if abs(nearest.timestamp - state.start) <= MAX_EVIDENCE_DISTANCE_SECONDS else []) + [
            f for f in frames if state.start < f.timestamp < state.end]
        for frame in candidates:
            pixels = [p for word, box in zip(state.rendered_words, boxes, strict=True)
                      if word.text and word.opacity > 0 for p in local_pixels(frame, box, video)]
            if pixels:
                brightest[block] = max(brightest.get(block, 0.), float(np.median(pixels)))
    lit = {block for block, luma in brightest.items() if luma >= BRIGHT_BACKDROP_LUMA}
    result = []
    for state, block in zip(states, block_of, strict=True):
        if block in lit:
            style = state.visual_style or base
            state = replace(state, visual_style=replace(style, black_glow_enabled=True,
                black_glow_color=(0, 0, 0), black_glow_alpha=BACKDROP_GLOW_ALPHA,
                black_glow_blur_ratio=BACKDROP_GLOW_BLUR_RATIO, optical_core_glow_enabled=True,
                optical_core_glow_alpha=BACKDROP_CORE_ALPHA, optical_core_glow_blur_ratio=BACKDROP_CORE_BLUR_RATIO,
                shadow_alpha=max(style.shadow_alpha, BACKDROP_SHADOW_ALPHA)))
        result.append(state)
    records = [dict(block=block, median_luma=round(luma, 1),
                    treatment="dark-backdrop" if block in lit else "authored")
               for block, luma in sorted(brightest.items())]
    return result, records


# Hush and Luxe are plain white type with no dark edge (Rahul 2026-11-30 and
# 2026-12-11), which left white on white at 1.1-1.5:1 over a cream drawing and a
# bright window. There their words take one soft black halo (Rahul 2026-12-16:
# only on bright footage): 2.4-3.6:1 right beside the letters, close to the
# 2.6-3.9:1 of the backdrop above without its tight dark core.
BACKDROP_HALO_ALPHA = 230
BACKDROP_HALO_BLUR_EM = .12
LIGHT_TEXT_LUMINANCE = .5  # darker words read on bright footage as they are
# Phrases between two lit ones in a shot take the halo too when a quarter of
# their ground is at least this bright: over a cyan shirt with a black
# microphone "made" (154) and "watch" (158) took it and "me" (139.5) between
# them did not, which blinked. Only between: reaching past the lit ones took
# Hush's white glow off a whole sunlit shot for one bright phrase.
BACKDROP_HALO_FILL_LUMA = 100


def _phrases(states):
    """A phrase number per state: states that share a word are one phrase,
    such as a line or a lock-up that builds up word by word."""
    phrases, phrase_of = [], {}
    for index, state in enumerate(states):
        words = [(word.text, word.visual_reveal_time) for word in state.rendered_words if word.text]
        phrase = next((phrase_of[word] for word in words if word in phrase_of), index)
        phrase_of.update(dict.fromkeys(words, phrase))
        phrases.append(phrase)
    return phrases


def apply_bright_backdrop_halo(
    states: list[SubtitleState], base: StyleConfig, video: VideoInfo,
    analyses: list[FrameAnalysis], regions: list[list[tuple[int, int, int, int]]],
    layered_spans: tuple[tuple[float, float], ...] = (),
) -> tuple[list[SubtitleState], list[dict]]:
    """Put a soft black halo behind the light words of phrases over bright backgrounds.

    A phrase (``_phrases``) is judged as the caption blocks of
    ``apply_bright_backdrop_shadow`` are, on its light words alone, and
    switches as a whole, as do phrases between two such in a shot
    (``BACKDROP_HALO_FILL_LUMA``). Its white glow, which would wash the halo out, goes.
    Words on their own layers (states inside ``layered_spans``, the lock-ups in time order)
    take the halo on their transform, below every word of the lock-up, so its
    coloured words keep their colours; gradient-filled words take none.
    """
    frames, times, cuts = _gray_frames(analyses)
    phrases = _phrases(states)
    span_starts = [start for start, _ in layered_spans]

    def is_light(state, word):
        style = state.visual_style or base
        color = word.resolved_color or (
            style.highlight_color if word.font_role in (FontRole.HIGHLIGHT, FontRole.NUMERIC) else style.font_color)
        return bool(word.text) and word.fill_gradient is None and color_luma(color) >= LIGHT_TEXT_LUMINANCE

    brightest: dict[int, float] = {}
    upper: dict[int, float] = {}  # the brightest upper quartile
    size: dict[int, float] = {}
    text: dict[int, str] = {}
    judged = set()  # a held lock-up is many states with the same words in the same place
    for state, boxes, phrase in zip(states, regions, phrases, strict=True):
        light = [(word, box) for word, box in zip(state.rendered_words, boxes, strict=True)
                 if is_light(state, word) and word.opacity > 0]
        if not light:
            continue
        size[phrase] = max(size.get(phrase, 0.), *(
            (state.visual_style or base).font_size * word.scale for word, _ in light))
        text[phrase] = " ".join(word.text for word in state.rendered_words if word.text)
        for frame in _evidence_frames(state, frames, times, cuts):
            place = (phrase, frame.timestamp, tuple(box for _, box in light))
            if place in judged:
                continue
            judged.add(place)
            pixels = np.concatenate([local_pixels(frame, box, video) for _, box in light])
            if pixels.size:
                median, quartile = np.percentile(pixels, (50, 75))
                brightest[phrase] = max(brightest.get(phrase, 0.), float(median))
                upper[phrase] = max(upper.get(phrase, 0.), float(quartile))
    lit = {phrase for phrase, luma in brightest.items() if luma >= BRIGHT_BACKDROP_LUMA}
    between, shot = None, None  # the fairly bright phrases since the last lit one of this shot
    for phrase in sorted(brightest):
        here = bisect_right(cuts, states[phrase].start + 1e-6)
        if brightest[phrase] >= BRIGHT_BACKDROP_LUMA:
            if between and here == shot:
                lit.update(between)
            between, shot = [], here
        elif upper[phrase] < BACKDROP_HALO_FILL_LUMA:
            between = None
        elif between is not None:
            between.append(phrase)
    result = []
    for state, phrase in zip(states, phrases, strict=True):
        if phrase in lit:
            style = state.visual_style or base
            span = bisect_right(span_starts, state.start + 1e-6) - 1
            if span >= 0 and state.start < layered_spans[span][1] - 1e-6:
                state = replace(state, rendered_words=[
                    replace(word, transform=replace(
                        word.transform or WordTransform(), glow_color="#000000", glow_under=True,
                        glow_alpha=round(BACKDROP_HALO_ALPHA / 255, 3),
                        glow_sigma=round(BACKDROP_HALO_BLUR_EM * style.font_size * word.scale, 2)))
                    if is_light(state, word) else word for word in state.rendered_words])
            else:
                state = replace(state, visual_style=replace(
                    style, white_glow_enabled=False, shadow_alpha=BACKDROP_HALO_ALPHA, shadow_offset=0,
                    shadow_blur=round(BACKDROP_HALO_BLUR_EM * size[phrase], 2)))
        result.append(state)
    records = [dict(text=text[phrase], start=round(states[phrase].start, 3), median_luma=round(luma, 1),
                    treatment="soft-halo" if phrase in lit else "authored")
               for phrase, luma in sorted(brightest.items())]
    return result, records


# Difference-blended words (Overdrive): founder 2026-11-28, "make sure the
# visuals we show in the text contrast with the video". A difference fill
# reads where the ground is clearly darker or lighter than it, but turns grey
# on grey over mid-tone ground (asphalt, beige knitwear), and over mixed
# ground (a dark mic on a light jumper) its letters flip between light and
# dark mid-word. Rahul 2026-11-28: decide once per video, never word by word
# (switching mid-video distracts): silver throughout, or translucent white
# throughout only when silver fails on most words. Measured 2026-11-28: the
# Dolomites road POV fails on 64% of words and keeps silver (Rahul: "silver
# was looking good on the road video"); a beige-jumper podcast fails on 97%.
DIFFERENCE_CONTRAST_TARGET = 3.0  # WCAG large-text ratio, on the gray-map proxy
DIFFERENCE_MAX_POOR_FRACTION = .35  # more of a word's box below target: the word fails
DIFFERENCE_MAX_FLIPPED_SHARE = .25  # more of the box reading the other way round: mixed ground
DIFFERENCE_MAX_FAILING_WORDS = .75  # more of the video's words failing: white throughout
PLAIN_FILL = "#FFFFFF"
PLAIN_OPACITY = .85


def _poor_fraction(foreground, pixels):
    background = relative_luma(pixels)
    ratio = (np.maximum(foreground, background) + .05) / (np.minimum(foreground, background) + .05)
    return float(np.mean(ratio < DIFFERENCE_CONTRAST_TARGET))


def resolve_difference_video_fill(
    states: list[SubtitleState], base: StyleConfig, video: VideoInfo,
    analyses: list[FrameAnalysis], regions: list[list[tuple[int, int, int, int]]],
) -> tuple[list[SubtitleState], dict]:
    """Keep the difference fill for the whole video, or draw every difference
    word translucent white (normal blend) when too many would not read.

    Each word is judged on the gray map under its measured box at its onset
    and while it shows, never across a known cut; words without evidence are
    not counted. The choice is stored on the words (``resolved_blend_mode``,
    ``resolved_color``, ``opacity``), so a sealed plan replays it.
    """
    frames, times, cuts = _gray_frames(analyses)
    judged, failing = [], 0
    for state, boxes in zip(states, regions, strict=True):
        style = state.visual_style or base
        candidates = _evidence_frames(state, frames, times, cuts)
        for word, box in zip(state.rendered_words, boxes, strict=True):
            if (not word.text or word.opacity <= 0
                    or (word.resolved_blend_mode or style.text_blend_mode) != "difference"):
                continue
            pixels = np.concatenate([local_pixels(f, box, video) for f in candidates] or [np.empty(0)])
            if not pixels.size:
                continue
            color = word.resolved_color or style.font_color
            rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)])
            difference = relative_luma(np.abs(pixels[:, None] - rgb)) @ np.array((.2126, .7152, .0722))
            poor = _poor_fraction(difference, pixels)
            lighter = float(np.mean(difference > relative_luma(pixels)))
            flipped = min(lighter, 1 - lighter)
            fails = poor > DIFFERENCE_MAX_POOR_FRACTION or flipped > DIFFERENCE_MAX_FLIPPED_SHARE
            failing += fails
            judged.append({"start": state.start, "word": word.text, "poor_contrast": round(poor, 3),
                           "flipped_share": round(flipped, 3), "fails": fails})
    share = failing / len(judged) if judged else 0.
    white = share > DIFFERENCE_MAX_FAILING_WORDS
    record = {"fill": "translucent white" if white else "difference", "words_judged": len(judged),
              "failing_share": round(share, 3), "words": judged}
    if not white:
        return states, record
    result = []
    for state in states:
        style = state.visual_style or base
        words = [replace(word, resolved_blend_mode="normal", resolved_color=PLAIN_FILL,
                         opacity=word.opacity * PLAIN_OPACITY)
                 if word.text and (word.resolved_blend_mode or style.text_blend_mode) == "difference" else word
                 for word in state.rendered_words]
        result.append(replace(state, rendered_words=words))
    return result, record
