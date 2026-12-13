"""Layout engine for subtitle text wrapping and positioning.

Uses Pillow font metrics to measure word widths, then groups words into
lines, lines into pages, and pages into timed SubtitleState snapshots
for all three display modes (karaoke, word, chunk).
"""

from __future__ import annotations

import logging
from bisect import bisect_left, bisect_right
from dataclasses import replace
from itertools import accumulate
from math import ceil, floor

from PIL import ImageFont

from .caption_composition import CaptionCompositionPolicy, CompositionDiagnostics
from magic_hour_subtitles.core.models import (
    CaptionPlan,
    CaptionStyle,
    FontRole,
    LayoutConfig,
    PlacementPlan,
    SemanticFontRole,
    StyleConfig,
    SubtitleState,
    VideoInfo,
    Word,
    WordTimingDiagnostic,
)
from .._3_creative.style.style_behavior import resolve_style_behavior
from .._3_creative.style.renderer_style_defaults import (
    DYNAMIC_STYLE_DEFAULTS,
    POLISHED_STYLE_DEFAULTS,
    get_word_font_role,
    resolve_style_config,
    resolve_style_fonts,
)
from .._3_creative.typography.typography import measure_word, shadow_padding
from magic_hour_subtitles.core.models import ResolvedCaptionLine, ResolvedWordStyle
from .constraints import LayoutConstraints
from .caption_geometry import CaptionGeometry
from .caption_states import CaptionStateBuilder
from .geometry import is_portrait, BOTTOM_CENTER_SAFE, Rect, is_forbidden_anchor, resolve_anchor_y

PORTRAIT_FONT_SIZE_RATIO = 0.039
PORTRAIT_MARGIN_X_RATIO = 0.15
PORTRAIT_MARGIN_Y_RATIO = 0.06
PORTRAIT_MAX_LINES = 2
PORTRAIT_KEYWORD_SCALE_MAX = 1.08
PORTRAIT_ACTIVE_SCALE_MAX = 1.10
PORTRAIT_COMBINED_SCALE_MAX = 1.15


def resolve_visual_config(
    video: VideoInfo,
    style: StyleConfig,
    layout: LayoutConfig,
) -> tuple[StyleConfig, LayoutConfig]:
    """Resolve style values and conservative portrait-only layout limits."""
    behavior = resolve_style_behavior(style)
    style = resolve_style_config(video, style)
    if behavior.max_layout_lines is not None:
        layout = replace(
            layout,
            max_lines=min(behavior.max_layout_lines, max(1, layout.max_lines)),
        )
    if is_forbidden_anchor(layout.position):
        layout = replace(
            layout,
            position=BOTTOM_CENTER_SAFE,
            fallback_reason=f"forbidden_anchor_{layout.position.strip().lower()}",
        )

    if not is_portrait(video):
        return style, layout

    font_cap = (
        style.font_size
        if behavior.progressive_reveal
        else max(1, int(round(video.height * PORTRAIT_FONT_SIZE_RATIO)))
    )
    resolved_font_size = min(max(1, style.font_size), font_cap)
    resolved_highlight_size = style.highlight_size
    if resolved_highlight_size > 0:
        resolved_highlight_size = min(
            resolved_highlight_size,
            max(resolved_font_size, int(round(font_cap * 1.15))),
        )
    proportional_outline = max(
        2,
        min(5, int(round(resolved_font_size * 0.09))),
    )
    proportional_shadow = max(
        1,
        min(2, int(round(resolved_font_size * 0.045))),
    )
    resolved_style = replace(
        style,
        font_size=resolved_font_size,
        highlight_size=resolved_highlight_size,
        outline_width=min(style.outline_width, proportional_outline),
        shadow_offset=min(style.shadow_offset, proportional_shadow),
    )
    resolved_layout = replace(
        layout,
        max_lines=min(max(1, layout.max_lines), PORTRAIT_MAX_LINES),
        margin_x=max(layout.margin_x, int(round(video.width * PORTRAIT_MARGIN_X_RATIO))),
        margin_y=max(layout.margin_y, int(round(video.height * PORTRAIT_MARGIN_Y_RATIO))),
    )
    return resolved_style, resolved_layout


def resolve_caption_style(
    video: VideoInfo,
    style: CaptionStyle,
) -> CaptionStyle:
    """Cap animated emphasis only for portrait output."""
    if not is_portrait(video):
        return style
    return replace(
        style,
        keyword_scale=min(style.keyword_scale, PORTRAIT_KEYWORD_SCALE_MAX),
        active_scale=min(style.active_scale, PORTRAIT_ACTIVE_SCALE_MAX),
        combined_scale=min(style.combined_scale, PORTRAIT_COMBINED_SCALE_MAX),
    )


class LayoutEngine(CaptionStateBuilder, CaptionGeometry):
    """Calculates text wrapping and produces positioned SubtitleStates."""

    def __init__(
        self,
        video: VideoInfo,
        style: StyleConfig,
        layout: LayoutConfig,
        composition_policy: CaptionCompositionPolicy | None = None,
        resolved_lines: tuple[ResolvedCaptionLine, ...] = (),
        constraints: LayoutConstraints | None = None,
        resolved_word_styles: tuple[ResolvedWordStyle, ...] = (),
        deferred_width_fit: bool = False,
    ) -> None:
        style = resolve_style_fonts(style)
        self.video = video
        self.style = style
        self.style_behavior = resolve_style_behavior(style)
        self.layout = layout
        self.composition_policy = composition_policy
        self.resolved_lines = tuple(resolved_lines)
        self.resolved_word_styles = tuple(resolved_word_styles)
        self.composition_diagnostics: dict[int, CompositionDiagnostics] = {}
        self.timing_diagnostics: list[WordTimingDiagnostic] = []
        self._caption_engines: dict[tuple, LayoutEngine] = {}
        # A later stage fits over-wide caption words to the frame (keyword
        # cards with ``fit_caption_width``, Overdrive), so landscape
        # containment centres an over-wide caption instead of refusing it.
        self.deferred_width_fit = deferred_width_fit

        self.font = ImageFont.truetype(style.font_path, style.font_size)
        highlight_size = (
            style.highlight_size if style.highlight_size > 0 else style.font_size
        )
        self.highlight_font = ImageFont.truetype(style.font_path, highlight_size)
        self._dynamic_fonts: dict[int, ImageFont.FreeTypeFont] = {}
        if style.editorial_font_path:
            try:
                self.editorial_font = ImageFont.truetype(
                    style.editorial_font_path,
                    style.font_size,
                )
            except Exception:
                if style.font_pair is not None:
                    raise
                self.editorial_font = self.font
        else:
            self.editorial_font = self.font
        self._dynamic_editorial_fonts: dict[int, ImageFont.FreeTypeFont] = {}
        if getattr(style, "numeric_font_path", ""):
            try:
                self.numeric_font = ImageFont.truetype(
                    style.numeric_font_path,
                    style.font_size,
                )
            except Exception:
                self.numeric_font = self.font
        else:
            self.numeric_font = self.font
        self._dynamic_numeric_fonts: dict[int, ImageFont.FreeTypeFont] = {}
        self.space_width = self.font.getlength(" ")
        if self.style_behavior.is_polished:
            self.space_width = self._dynamic_font(style.normal_scale).getlength(" ") * POLISHED_STYLE_DEFAULTS.word_spacing

        if self.style_behavior.is_dynamic:
            self.space_width = measure_word(style, " ", FontRole.PRIMARY, style.normal_scale).advance * DYNAMIC_STYLE_DEFAULTS.word_spacing

        if composition_policy is not None:
            self.space_width *= composition_policy.word_spacing_multiplier

        # Subtitle area
        self.area_width = video.width - 2 * layout.margin_x
        if self.style_behavior.is_dynamic and video.width > video.height:
            # Compact blocks can fit beside a speaker; full-width phrases
            # leave the placement policy no clear space to choose.
            self.area_width = min(self.area_width, round(video.width * (
                composition_policy.caption_width_ratio if composition_policy is not None
                and composition_policy.caption_width_ratio is not None
                else DYNAMIC_STYLE_DEFAULTS.landscape_caption_width_ratio)))
        self.area_x_start = layout.margin_x
        if self.style_behavior.is_dynamic:
            self.area_x_start = (video.width - self.area_width) // 2

        # Vertical anchor with explicit fallback reason for forbidden anchors
        anchor_frac, fallback_reason = resolve_anchor_y(layout.position)
        self.anchor_y = int(video.height * anchor_frac)
        self.layout_fallback_reason = layout.fallback_reason or fallback_reason

        # Configure neutral LayoutConstraints
        if constraints is not None:
            self.constraints = constraints
        else:
            m_x = float(layout.margin_x)
            margin_x_frac = m_x / max(1.0, float(video.width)) if m_x >= 1.0 else m_x
            self.constraints = LayoutConstraints.from_dimensions(
                video_width=video.width,
                video_height=video.height,
                margin_x=margin_x_frac,
                min_scale=getattr(layout, "min_scale", 0.8),
                max_scale=getattr(layout, "max_scale", 1.3),
                max_lines=getattr(layout, "max_lines", 2),
                line_gap_multiplier=getattr(composition_policy, "line_gap_multiplier", 1.0) if composition_policy else 1.0,
            )

    def evaluate_ordered_candidates(
        self,
        candidate_anchors: Sequence[str],
        measured_boxes: dict[str, Rect],
    ) -> tuple[str, str | None]:
        """Evaluate Layer 3 ordered candidates against constraints.
        
        Never invents new candidates. Evaluates candidates strictly in the order provided.
        """
        if not candidate_anchors:
            return BOTTOM_CENTER_SAFE, None

        best_anchor = None
        best_penalty = float("inf")

        for anchor in candidate_anchors:
            # Check if anchor is forbidden in production
            if is_forbidden_anchor(anchor):
                continue
            box = measured_boxes.get(anchor)
            if box is None:
                # If no measured box provided, accept candidate in preference order
                return anchor, None
            is_valid, penalty, _ = self.constraints.evaluate_box(box)
            if is_valid and penalty < best_penalty:
                best_penalty = penalty
                best_anchor = anchor
                if penalty == 0.0:
                    # Perfect fit with zero soft penalty
                    break

        if best_anchor is not None:
            return best_anchor, None

        # All candidates failed constraints -> fall back to safe anchor with explicit reason
        return BOTTOM_CENTER_SAFE, "all_candidates_failed_constraints"

    def _hero_indices(self, plan: CaptionPlan) -> tuple[int, ...]:
        if self.composition_policy is not None and self.composition_policy.hero_span:
            span = self.composition_policy.hero_span
            if span[-1] < len(plan.caption.words):
                return span
            return ()
        if self.style_behavior.is_dynamic and getattr(plan, "primary_span", ()):
            return plan.primary_span
        candidate = plan.dynamic_hero_index if self.style_behavior.is_dynamic else None
        return (candidate,) if candidate is not None else ()

    @property
    def _is_creative_engine(self) -> bool:
        return bool(getattr(self.style, "creative_accent_roles", ()))

    def _resolved_line(self, word_index):
        return next((line for line in self.resolved_lines
                     if word_index in line.indices), None)

    def _resolved_path(self, plan, word_index):
        if self.resolved_word_styles:
            return self.resolved_word_styles[word_index].font_path
        line = self._resolved_line(word_index)
        if line is None:
            return None
        return (line.keyword_font_path if word_index in self._hero_indices(plan)
                else line.primary_font_path)

    def _resolve_base_font_role(self, plan: CaptionPlan, word_index: int) -> FontRole:
        if self.resolved_word_styles:
            return FontRole.PRIMARY
        if self.resolved_lines:
            return FontRole.HIGHLIGHT if word_index in self._hero_indices(plan) else FontRole.PRIMARY
        if plan.treatment_plan is not None and self._is_creative_engine:
            tp = plan.treatment_plan
            if tp.emphasis_span and word_index in tp.emphasis_span:
                from .._3_creative.planning.caption_treatment_director import TypographyRole
                if tp.typography_role == TypographyRole.ACCENT_NUMERIC or tp.emphasis_role == SemanticFontRole.NUMERIC:
                    return FontRole.NUMERIC
                elif tp.typography_role != TypographyRole.BASE_ONLY:
                    return FontRole.HIGHLIGHT
                return FontRole.PRIMARY
            elif tp.emphasis_span is None:
                return FontRole.PRIMARY
        if (
            self.composition_policy is not None
            and word_index in self._hero_indices(plan)
            and self.style.editorial_word_limit > 0
        ):
            return FontRole.HIGHLIGHT
        if (
            self.style_behavior.is_dynamic
            and word_index in self._hero_indices(plan)
            and self.style.editorial_word_limit > 0
        ):
            return FontRole.HIGHLIGHT
        return get_word_font_role(plan, word_index, self.style)

    def _font_role(self, plan: CaptionPlan, word_index: int) -> FontRole:
        role = self._resolve_base_font_role(plan, word_index)
        if role == FontRole.HIGHLIGHT:
            if self.composition_policy and self.composition_policy.hero_span:
                return role
            from .._3_creative.typography.typography import is_script_font
            highlight_font = getattr(self.style, "hero_font", "") or getattr(getattr(self.style, "font_pair", None), "highlight_font", "")
            if is_script_font(highlight_font) or is_script_font(getattr(self.style, "editorial_font_path", "")):
                hero_span = self._hero_indices(plan)
                # Never use script for the entire caption; fall back to primary
                if len(hero_span) >= len(plan.caption.words):
                    return FontRole.PRIMARY
                # Never use for long multi-word lines (> 2 words); fall back to primary
                if len(hero_span) > 2:
                    return FontRole.PRIMARY
        return role

    def get_composition_diagnostics(
        self,
        plan: CaptionPlan,
    ) -> CompositionDiagnostics | None:
        return self.composition_diagnostics.get(id(plan))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_states(self, words: list[Word]) -> list[SubtitleState]:
        """Convert transcribed words into a list of timed SubtitleStates."""
        if not words:
            return []

        mode = self.layout.mode
        if mode == "karaoke":
            return self._build_karaoke(words)
        elif mode == "word":
            return self._build_word(words)
        elif mode == "chunk":
            return self._build_chunk(words)
        else:
            raise ValueError(f"Unknown mode: {mode!r}")


    # ------------------------------------------------------------------
    # Mode: karaoke (build-up)
    # ------------------------------------------------------------------


    # ------------------------------------------------------------------
    # Mode: word (one at a time)
    # ------------------------------------------------------------------


    # ------------------------------------------------------------------
    # Mode: chunk (N words at a time)
    # ------------------------------------------------------------------


    # ------------------------------------------------------------------
    # Text wrapping
    # ------------------------------------------------------------------

    def _resolved_plan_engine(self, plan: CaptionPlan) -> LayoutEngine:
        """Measure and execute compiled typography with the same geometry authority."""
        if not plan.resolved_lines and not plan.resolved_word_styles:
            return self
        if (self.resolved_lines == plan.resolved_lines
                and self.resolved_word_styles == plan.resolved_word_styles):
            return self
        if plan.resolved_word_styles and len(plan.resolved_word_styles) != len(plan.caption.words):
            raise ValueError("Resolved word typography must cover every source word")
        if plan.resolved_lines:
            covered = [i for row in plan.resolved_lines for i in row.indices]
            if sorted(covered) != list(range(len(plan.caption.words))):
                raise ValueError("Resolved caption rows must cover source words exactly once")
        key = (plan.resolved_lines, plan.resolved_word_styles)
        if key not in self._caption_engines:
            self._caption_engines[key] = LayoutEngine(
                self.video, self.style, self.layout,
                composition_policy=self.composition_policy,
                resolved_lines=plan.resolved_lines, constraints=self.constraints,
                resolved_word_styles=plan.resolved_word_styles,
                deferred_width_fit=self.deferred_width_fit)
            self._caption_engines[key].timing_diagnostics = self.timing_diagnostics
        return self._caption_engines[key]


    # ------------------------------------------------------------------
    # Positioning
    # ------------------------------------------------------------------


def fit_caption_font_size(
    video: VideoInfo,
    style: StyleConfig,
    layout: LayoutConfig,
    plan: CaptionPlan,
    *,
    min_font_size: int | None = None,
    max_font_size: int | None = None,
    composition_policy: Any | None = None,
) -> tuple[int, dict[str, Any]]:
    """Deterministic fit-to-layout: measures actual text with actual font and fits available geometry.

    Layer 3 produces preferred size, bounds, and roles.
    Layer 4 owns exact measurement, reducing size within allowed bounds if text overflows
    line limits or available width, or scaling up bounded punchy short captions.
    """
    preferred_size = style.font_size
    min_size = min_font_size if min_font_size is not None else max(14, int(round(preferred_size * 0.75)))
    max_size = max_font_size if max_font_size is not None else int(round(preferred_size * 1.15))

    current_size = preferred_size
    diagnostics = {
        "preferred_font_size": preferred_size,
        "min_font_size": min_size,
        "max_font_size": max_size,
        "final_font_size": preferred_size,
        "fit_scale_ratio": 1.0,
        "overflow_reduced": False,
        "lines_count": 1,
    }

    # Deterministic step-down iteration
    for _ in range(16):
        test_style = replace(style, font_size=current_size)
        engine = LayoutEngine(
            video,
            test_style,
            layout,
            composition_policy=composition_policy,
        )
        lines, _, _, width, height = engine._dynamic_caption_geometry(plan)
        available_width = (
            engine.area_width - 2 * shadow_padding(test_style)
            if engine.style_behavior.is_dynamic
            else engine.area_width * 0.95
        )
        available_height = video.height - 2 * layout.margin_y

        overflow_lines = len(lines) > layout.max_lines
        overflow_width = width > available_width
        overflow_height = height > available_height

        if not (overflow_lines or overflow_width or overflow_height) or current_size <= min_size:
            diagnostics["final_font_size"] = current_size
            diagnostics["fit_scale_ratio"] = round(current_size / preferred_size, 3)
            diagnostics["lines_count"] = len(lines)
            diagnostics["overflow_reduced"] = current_size < preferred_size
            return current_size, diagnostics

        # Deterministic reduction step
        reduction = min(available_width / max(1.0, width), 0.92)
        next_size = max(min_size, int(round(current_size * reduction)))
        if next_size >= current_size:
            next_size = current_size - 2
        current_size = max(min_size, next_size)

    diagnostics["final_font_size"] = current_size
    diagnostics["fit_scale_ratio"] = round(current_size / preferred_size, 3)
    diagnostics["overflow_reduced"] = current_size < preferred_size
    return current_size, diagnostics


def approve_execution_geometry(states, plans, video, style, layout, *, fit_rest_only=False,
                               placed_by_template=False):
    """Final Layer 4 measurement after late typography/weight decisions.

    Layout states before this gate are provisional. One caption receives one
    shared fit/translation across its full animated footprint, preserving anchor
    stability. No placement candidate selection or creative decisions occur here.
    ``fit_rest_only`` measures only fully opaque (rest) states, so an entrance
    that travels in from beyond the safe area is clipped by the frame, as in
    CSS, instead of shrinking the settled caption.
    ``placed_by_template`` is for templates that position every glyph from a
    measured reference (Billboard): their geometry is only checked to lie
    inside the frame, never refitted, so no block is moved or resized.
    """
    from math import ceil, floor
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    engine = LayoutEngine(video, style, layout)
    safe = engine.constraints.safe_area
    left = ceil(max(0, layout.margin_x, safe.left))
    top = ceil(max(0, layout.margin_y, safe.top))
    right = floor(min(video.width, video.width - layout.margin_x, safe.right))
    bottom = floor(min(video.height, video.height - layout.margin_y, safe.bottom))
    result = list(states)
    groups = {}
    # The first caption (in start order) not over before a word is its own:
    # searched on the latest end so far, so the work does not grow with the
    # square of the video's length.
    ends = list(accumulate((plan.caption.end for plan in plans), max))
    for index, state in enumerate(result):
        if not state.rendered_words:
            continue
        onset = min(word.raw_start for word in state.rendered_words)
        caption_index = bisect_left(ends, onset - .001)
        if caption_index == len(plans) or plans[caption_index].caption.start - .001 > onset:
            caption_index = index
        groups.setdefault(caption_index, []).append(index)
    records = []
    for caption_index, indices in groups.items():
        if placed_by_template:
            # Placed geometry only: a word's WordTransform (an entrance offset
            # that may start beyond an edge) is clipped by the frame.
            bounds = [b for b in (measure_rendered_state_bounds(style, result[i]) for i in indices)
                      if b is not None]
            if (min(b[0] for b in bounds) < 0 or min(b[1] for b in bounds) < 0
                    or max(b[2] for b in bounds) > video.width or max(b[3] for b in bounds) > video.height):
                box = (min(b[0] for b in bounds), min(b[1] for b in bounds),
                       max(b[2] for b in bounds), max(b[3] for b in bounds))
                raise ValueError(f"Template-placed caption {caption_index} extends outside the frame: "
                                 f"ink {box} in {video.width}x{video.height}")
            records.append(dict(caption_index=caption_index, scale=1.0, dx=0, dy=0))
            continue
        factor = 1.0
        measured = indices
        if fit_rest_only:
            measured = [i for i in indices
                        if all(word.opacity >= 1 for word in result[i].rendered_words)] or indices
        for attempt in range(4):
            bounds = [b for b in (measure_rendered_state_bounds(style, result[i]) for i in measured)
                      if b is not None]
            x0, y0 = min(b[0] for b in bounds), min(b[1] for b in bounds)
            x1, y1 = max(b[2] for b in bounds), max(b[3] for b in bounds)
            if x1 - x0 <= right - left and y1 - y0 <= bottom - top:
                break
            if attempt == 3 or right <= left or bottom <= top:
                raise ValueError("Final caption glyph footprint cannot fit inside the configured safe area")
            shrink = min((right - left) / max(1, x1 - x0),
                         (bottom - top) / max(1, y1 - y0)) * .98
            factor *= shrink
            for i in indices:
                result[i] = replace(result[i], rendered_words=[replace(word,
                    scale=word.scale * shrink,
                    x=round(x0 + (word.x - x0) * shrink),
                    y=round(y0 + (word.y - y0) * shrink)) for word in result[i].rendered_words],
                    decoration_lines=tuple(replace(line,
                        x1=round(x0+(line.x1-x0)*shrink), x2=round(x0+(line.x2-x0)*shrink),
                        y=round(y0+(line.y-y0)*shrink), radius=round(line.radius*shrink), thickness=max(1,round(line.thickness*shrink)))
                        for line in result[i].decoration_lines))
        dx = max(left - x0, min(0, right - x1))
        dy = max(top - y0, min(0, bottom - y1))
        if dx or dy:
            for i in indices:
                result[i] = replace(result[i], rendered_words=[replace(word, x=word.x + dx, y=word.y + dy)
                                                              for word in result[i].rendered_words],
                    decoration_lines=tuple(replace(line, x1=line.x1+dx, x2=line.x2+dx, y=line.y+dy)
                                           for line in result[i].decoration_lines))
        records.append(dict(caption_index=caption_index, scale=factor, dx=dx, dy=dy))
    return result, records



def check_final_captions(states, captions, video, style, headline_blocks=()) -> dict:
    """Independent check of a sealed plan's drawn captions: the render quality gate.

    A violation is an engine, speech or font fault. The first two invariants
    held on 460 of the 461 sealed plans of current templates (2026-11-12); the
    exception was misheard speech stacked into zero-length captions:

    - ``outside_frame``: start times of settled states (every word fully
      opaque) whose glyph and effect bounds leave the frame. Entrances may
      travel in from beyond the edge and are clipped like CSS
      (``approve_execution_geometry(fit_rest_only=True)``).
    - ``unshown_words``: (word start, word) of spoken words that no visible
      state draws between the word's onset and its caption's end. A number
      may be drawn in digits ("two" as "2"), and words spoken under a block of
      ``headline_blocks`` that ``hides_talk`` (Luxe's opener) are left out by
      design.
    - ``undrawable_words``: (state start, word, missing characters), once per
      word, of drawn words with characters their face has no glyph for; they
      render as empty boxes or not at all (Cyrillic in a Latin-only face).
      There is no fallback face. A ransom-note word must be drawable in every
      cut-out face, whose per-letter choice is made at draw time.

    Text near faces is deliberately not judged: sampled face boxes reach from
    hair to neck, so a box test flagged every reviewed template that sets text
    under the chin.
    """
    import re
    from magic_hour_subtitles._3_creative.style.keyword_card_treatments import SPOKEN_DIGITS
    from magic_hour_subtitles._3_creative.typography.typography import (
        FONT_REGISTRY, measure_word, missing_glyphs)
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds

    def token(text):
        bare = re.sub(r"[\W_]", "", text.casefold())  # Apostrophe styles and punctuation differ.
        return SPOKEN_DIGITS.get(bare, bare)
    outside = []
    for state in states:
        if not state.rendered_words or any(word.opacity < 1 for word in state.rendered_words):
            continue
        box = measure_rendered_state_bounds(style, state)
        if box and (box[0] < 0 or box[1] < 0 or box[2] > video.width or box[3] > video.height):
            outside.append(round(state.start, 3))
    unshown = []
    quiet = [(block["start"], block["end"]) for block in headline_blocks or () if block.get("hides_talk")]
    timeline = sorted(states, key=lambda state: state.start)
    onsets, reach = [s.start for s in timeline], list(accumulate((s.end for s in timeline), max))
    for index, caption in enumerate(captions):
        stop = max(caption.end, captions[index + 1].start if index + 1 < len(captions) else video.duration)
        # A word counts as shown when a state draws it between its onset and
        # the caption's end: templates that page one or two words at a time
        # repeat a word ("I think I ...") in different states.
        drawn = [(state.start, state.end, {token(w.text) for w in state.rendered_words
                                           if w.opacity >= .5 and w.visible_characters != 0})
                 for state in timeline[bisect_right(reach, caption.start - 1e-3):bisect_left(onsets, stop + 1e-3)]
                 if state.end > caption.start - 1e-3]
        for word, onset in zip(caption.words, caption.word_starts):
            wanted = token(word)
            if any(start - 1e-3 <= onset < end - 1e-3 for start, end in quiet):
                continue
            if wanted and not any(end > onset - 1e-3 and wanted in words for _start, end, words in drawn):
                unshown.append((round(onset, 3), wanted))
    undrawable = {}
    for state in states:
        effective = state.visual_style or style
        cutouts = effective.cutout_letters
        for word in state.rendered_words:
            if word.opacity <= 0 or word.visible_characters == 0:
                continue
            if cutouts is None:
                faces = [measure_word(effective, word.text, word.font_role, word.scale,
                                      word.resolved_font_path).font.path]
                drawn_text = word.text
            else:
                faces = [str(FONT_REGISTRY[key].path) for key in cutouts.font_keys]
                # Ransom-note letters take either case.
                drawn_text = "".join(c.upper() + c.lower() if c.isalpha() else c for c in word.text)
            missing = "".join(dict.fromkeys("".join(missing_glyphs(face, drawn_text) for face in faces)))
            if missing:
                undrawable.setdefault((word.text, missing), round(state.start, 3))
    return {"outside_frame": outside, "unshown_words": unshown,
            "undrawable_words": sorted((start, text, missing)
                                       for (text, missing), start in undrawable.items())}

def enforce_bottom_safe_margin(
    placement_plans: list[PlacementPlan],
    engine: LayoutEngine,
    video_info: VideoInfo,
    *,
    safe_fraction: float = 0.90,
    diagnostics: bool = False,
) -> list[PlacementPlan]:
    """Enforce that the final visible rendered caption bounding box bottom does not exceed safe_fraction * height.

    Calculates the upward correction once for the complete display segment using the exact same
    measured visual bounding box as Renderer._render_dynamic (measure_final_visual_bbox).
    Preserves this correction across all reveal and animation states.
    """
    max_allowed_bottom = int(round(video_info.height * safe_fraction))
    adjusted: list[PlacementPlan] = []

    for plan in placement_plans:
        placement = plan.placement
        is_bottom = (
            "bottom" in getattr(placement, "name", "").lower()
            or placement.y > video_info.height * 0.5
        )
        if not is_bottom:
            adjusted.append(plan)
            continue

        _left, _top, _right, visual_bottom = engine.measure_final_visual_bbox(
            plan.caption_plan, placement
        )

        if visual_bottom > max_allowed_bottom:
            correction = visual_bottom - max_allowed_bottom
            new_y = max(0, placement.y - correction)
            new_placement = replace(placement, y=new_y)
            adjusted.append(replace(plan, placement=new_placement))
            if diagnostics:
                norm_bottom = (visual_bottom - correction) / video_info.height
                logging.getLogger(__name__).info(
                    f"SAFE BOTTOM ENFORCED: caption={plan.caption_plan.caption.text!r} "
                    f"raw_bottom={visual_bottom}px allowed={max_allowed_bottom}px "
                    f"correction=-{correction}px final_norm_bottom={norm_bottom:.3f}"
                )
        else:
            adjusted.append(plan)
            if diagnostics:
                norm_bottom = visual_bottom / video_info.height
                logging.getLogger(__name__).info(
                    f"SAFE BOTTOM OK: caption={plan.caption_plan.caption.text!r} "
                    f"visual_bottom={visual_bottom}px allowed={max_allowed_bottom}px "
                    f"norm_bottom={norm_bottom:.3f}"
                )

    return adjusted
