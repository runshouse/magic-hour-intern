"""Caption measurement, composition and positioning owned by ``LayoutEngine``."""

from __future__ import annotations

from dataclasses import replace
from math import ceil, floor
from PIL import ImageFont
from .caption_composition import CaptionComposition, CompositionDiagnostics
from .._3_creative.typography.display_text import DisplayToken, format_display_tokens
from magic_hour_subtitles._2_speech.chunking_rules import AVOID_END_WORDS
from magic_hour_subtitles.core.models import CaptionPlan, CaptionStyle, ExpressionType, FontRole, Line, Placement, RenderedWord, SemanticFontRole, Tone, Word
from .._3_creative.style.renderer_style_defaults import DYNAMIC_STYLE_DEFAULTS, POLISHED_STYLE_DEFAULTS
from .._3_creative.typography.typography import measure_word, shadow_padding
from magic_hour_subtitles.core.models import ResolvedDecorationLine
from .geometry import BOTTOM_CENTER_SAFE, LEFT_MIDDLE, RIGHT_MIDDLE
from .geometry import is_portrait


def resolve_word_scale(
    style: CaptionStyle,
    tone: Tone,
    expression: ExpressionType,
    *,
    is_active: bool,
    legacy_keyword: bool = False,
) -> float:
    """Resolve one bounded scale instead of multiplying emphasis effects."""
    expr_val = getattr(expression, "value", expression)
    if expr_val == ExpressionType.NONE.value or expression == ExpressionType.NONE:
        if legacy_keyword and is_active:
            return style.combined_scale
        if legacy_keyword:
            return style.keyword_scale
        return style.active_scale if is_active else 1.0

    targets = {
        ExpressionType.CONTENT_KEYWORD: (1.06, 1.10),
        ExpressionType.NUMERIC_MAGNITUDE: (1.07, 1.09),
        ExpressionType.CONTRAST_REVEAL: (1.04, 1.07),
        ExpressionType.QUESTION_CUE: (1.08, 1.10),
    }
    if expr_val == ExpressionType.TONE_TRIGGER.value or expression == ExpressionType.TONE_TRIGGER:
        tone_val = getattr(tone, "value", tone)
        target = {
            Tone.EXCITED.value: (1.10, 1.12),
            Tone.SERIOUS.value: (1.07, 1.09),
            Tone.QUESTION.value: (1.08, 1.10),
            Tone.NEUTRAL.value: (1.08, 1.10),
        }.get(tone_val, (1.08, 1.10))[int(is_active)]
    else:
        for k, v in targets.items():
            if expression == k or expr_val == k.value:
                target = v[int(is_active)]
                break
        else:
            target = 1.0
    return max(1.0, min(target, style.combined_scale))


class CaptionGeometry:
    """Measurement, line composition and positioning for ``LayoutEngine``.

    Methods read the engine's style, layout, video and composition state; they
    are composed into ``LayoutEngine`` and are not used on their own.
    """

    def _position_dividers(self, plan, positioned):
        if not any(row.divider_after for row in self.resolved_lines):
            return ()
        from .text_measurement import measure_rendered_word_bounds
        slots = {i: replace(w, scale=self._dynamic_word_max_scale(plan, i)) for i,w in positioned}
        rows = [tuple(measure_rendered_word_bounds(self.style, slots[i]) for i in row.indices)
                for row in self.resolved_lines]
        all_bounds = [b for group in rows for b in group]
        center = (min(b[0] for b in all_bounds) + max(b[2] for b in all_bounds))/2
        available = min(self.area_width, self.constraints.safe_area.width - 2*shadow_padding(self.style))
        decorations = []
        for i,row in enumerate(self.resolved_lines[:-1]):
            if not row.divider_after:
                continue
            width = min(available * row.divider_width_ratio, self.video.width-2*self.layout.margin_x)
            upper = max(b[3] for b in rows[i])
            lower = min(b[1] for b in rows[i+1])
            # Keep the structural rail immediately below the headline, reserving
            # the remainder of the gap as intentional negative space.
            y = round(upper + min((lower-upper)*.25, self.style.font_size*.55))
            decorations.append(ResolvedDecorationLine(round(center-width/2), round(center+width/2),
                               y, max(1,round(self.style.font_size*row.divider_thickness_em)),
                               row.primary_color))
        return tuple(decorations)

    def _dynamic_vertical_bounds(self, plan):
        from math import floor, ceil
        bounds = [measure_word(self.style, "Ayg", FontRole.PRIMARY, self.style.normal_scale).bbox]
        for index, token in enumerate(self._dynamic_display_tokens(plan)):
            role = self._font_role(plan, index)
            base = self._dynamic_word_max_scale(plan, index)
            # Include onset font rounding as well as the final script ink.
            highlight_start = (
                self.style.highlight_reveal_scale_start
                if self.style.highlight_reveal_scale_start is not None
                else DYNAMIC_STYLE_DEFAULTS.highlight_reveal_scale
            )
            for factor in (
                1.0,
                highlight_start
                if role is FontRole.HIGHLIGHT
                else DYNAMIC_STYLE_DEFAULTS.normal_reveal_scale,
            ):
                bounds.append(measure_word(self.style, token.text, role, base * factor, self._resolved_path(plan, index)).bbox)
        return floor(min(b[1] for b in bounds)), ceil(max(b[3] for b in bounds)), shadow_padding(self.style)

    def _position_dynamic_caption(
        self,
        plan: CaptionPlan,
        placement: Placement | None = None,
    ) -> list[tuple[int, RenderedWord]]:
        """Position a caption using maximum-scale slots to prevent reflow."""
        lines, reserve_font, line_height, block_width, block_height = (
            self._dynamic_caption_geometry(plan)
        )
        display_tokens = self._dynamic_display_tokens(plan)

        if not self.style_behavior.is_dynamic:
            if placement is not None:
                block_left = placement.x
                block_top = placement.y
            else:
                block_left = self.area_x_start + (self.area_width - block_width) / 2
                block_top = self._fixed_block_top(block_height)
            block_left = max(0, min(block_left, self.video.width - block_width))
            block_top = max(0, min(block_top, self.video.height - block_height))
        else:
            if placement is not None:
                anchor_name = placement.name
                anchor_center_x = placement.x + placement.width / 2.0
                block_top = placement.y
            else:
                anchor_name = self.layout.position
                anchor_center_x = self.area_x_start + self.area_width / 2.0
                block_top = self._fixed_block_top(block_height)
            block_top = max(0, min(block_top, self.video.height - block_height))

            is_left_anchor = (
                anchor_name in (LEFT_MIDDLE, "middle-left", "bottom-left")
                or "left" in anchor_name.lower()
            )
            is_right_anchor = (
                anchor_name in (RIGHT_MIDDLE, "middle-right", "bottom-right")
                or "right" in anchor_name.lower()
            )
            if self.composition_policy is not None and self.composition_policy.center_rows:
                is_left_anchor = is_right_anchor = False
            is_center_anchor = not (is_left_anchor or is_right_anchor)

        normal_total = sum(self.font.getmetrics())
        reserve_total = sum(reserve_font.getmetrics())
        vertical_padding = max(0, (reserve_total - normal_total) // 2)
        if self.style_behavior.is_dynamic:
            top, _bottom, padding = self._dynamic_vertical_bounds(plan)
            vertical_padding = padding - top
        elif self.style_behavior.is_polished:
            top, _bottom, padding = self._polished_vertical_bounds(plan)
            vertical_padding = padding - top
        positioned: list[tuple[int, RenderedWord]] = []

        for line_index, line in enumerate(lines):
            widths = [
                self._dynamic_slot_width(
                    display_tokens[word_index].text,
                    plan,
                    word_index,
                )
                for word_index, word in line
            ]
            gaps = [
                self._word_gap(line[offset - 1][0], word_index)
                if offset > 0 and display_tokens[word_index].space_before
                else 0.0
                for offset, (word_index, _word) in enumerate(line)
            ]
            line_width = sum(widths) + sum(gaps)

            if not self.style_behavior.is_dynamic:
                cursor_x = block_left + (block_width - line_width) / 2
            elif is_center_anchor:
                line_cursor_x = anchor_center_x - line_width / 2.0
                if self.style.font_pair is not None and bool(self.style.creative_accent_roles):
                    line_has_highlight = any(self._font_role(plan, w_idx) == FontRole.HIGHLIGHT for w_idx, _ in line)
                    if line_has_highlight:
                        from .._3_creative.typography.typography import FONT_REGISTRY, FONT_PAIRS
                        pair_obj = self.style.font_pair
                        if isinstance(pair_obj, str):
                            pair_obj = FONT_PAIRS.get(pair_obj)
                        if pair_obj and hasattr(pair_obj, "highlight_font"):
                            cfg = FONT_REGISTRY.get(pair_obj.highlight_font)
                            if cfg and cfg.optical_center_x_offset_frac:
                                line_cursor_x += cfg.optical_center_x_offset_frac * line_width
                cursor_x = max(0.0, min(line_cursor_x, float(self.video.width) - line_width))
            elif placement is not None and placement.text_alignment == "left":
                cursor_x = max(0.0, min(float(placement.x), float(self.video.width) - line_width))
            elif placement is not None and placement.text_alignment == "right":
                line_right = placement.x + placement.width
                cursor_x = max(0.0, min(line_right - line_width, float(self.video.width) - line_width))
            elif is_right_anchor:
                if placement is not None:
                    line_right = placement.x + placement.width
                    cursor_x = max(0.0, min(line_right - line_width, float(self.video.width) - line_width))
                else:
                    cursor_x = max(0.0, self.area_x_start + self.area_width - line_width)
            else:
                if placement is not None:
                    cursor_x = max(0.0, min(float(placement.x), float(self.video.width) - line_width))
                else:
                    cursor_x = self.area_x_start

            if self.resolved_lines:
                alignment = self.resolved_lines[line_index].alignment
                inset = shadow_padding(self.style)
                left = placement.x if placement is not None else anchor_center_x - block_width / 2.
                width = placement.width if placement is not None else block_width
                if alignment == "justify":
                    # CSS space-between across the block's widest row; a lone
                    # word stays at the row start.
                    spare = max(0., block_width - sum(widths))
                    gaps = [0.] + [spare / max(1, len(line) - 1)] * (len(line) - 1)
                    line_width = block_width
                indent = self.resolved_lines[line_index].indent_em * self.style.font_size
                cursor_x = (left + inset + indent if alignment == "left" else
                            left + width - inset - line_width if alignment == "right" else
                            left + (width - line_width) / 2)
            line_y = block_top + line_index * line_height + vertical_padding
            if self.resolved_lines and self.style_behavior.is_dynamic:
                row_offsets, _height = self._resolved_row_geometry(plan, lines)
                line_y = block_top + row_offsets[line_index]

            normal_asc, normal_desc = self.font.getmetrics()
            ed_asc, ed_desc = self.editorial_font.getmetrics()
            baseline_y_offset = normal_asc - ed_asc

            for (word_index, word), slot_width, gap in zip(line, widths, gaps):
                cursor_x += gap
                text = display_tokens[word_index].text
                role = self._font_role(plan, word_index)
                base_font = self.editorial_font if role == FontRole.HIGHLIGHT else self.font
                normal_width = base_font.getlength(text)
                word_y = int(line_y + (baseline_y_offset if role == FontRole.HIGHLIGHT else 0))
                if self.style_behavior.paired_geometry:
                    word_y = int(line_y)  # Typography metadata supplies optical shifts.
                is_important = (
                    word_index in plan.keyword_indices
                    or any(word_index in sp for sp in getattr(plan, "keyword_spans", ()))
                    or (word_index == 0 and bool(self.style.creative_accent_roles))
                    or (word_index < len(plan.semantic_font_roles)
                        and plan.semantic_font_roles[word_index] in (
                            SemanticFontRole.KEYWORD, SemanticFontRole.NUMERIC
                        ))
                    or plan.expression_for(word_index)
                    is not ExpressionType.NONE
                )

                if self.resolved_word_styles:
                    resolved_fill = self.resolved_word_styles[word_index].color
                elif self.resolved_lines:
                    resolved_fill = (
                        self._resolved_line(word_index).keyword_color
                        if role == FontRole.HIGHLIGHT
                        else self._resolved_line(word_index).primary_color
                    )
                else:
                    is_accent = (
                        role in (FontRole.HIGHLIGHT, FontRole.NUMERIC)
                        or (is_important and bool(getattr(self.style, "creative_accent_roles", ())))
                    )
                    resolved_fill = self.style.highlight_color if is_accent else self.style.font_color

                if role in (FontRole.HIGHLIGHT, FontRole.NUMERIC):
                    resolved_glow = self.style.white_glow_highlight_alpha
                elif is_important and bool(getattr(self.style, "creative_accent_roles", ())):
                    resolved_glow = round(self.style.white_glow_highlight_alpha * 0.50)
                else:
                    resolved_glow = self.style.white_glow_alpha

                positioned.append((
                    word_index,
                    RenderedWord(
                        text=text,
                        resolved_font_path=self._resolved_path(plan, word_index),
                        resolved_color=resolved_fill,
                        resolved_blend_mode=(self.resolved_word_styles[word_index].blend_mode
                                             if self.resolved_word_styles else None),
                        resolved_weight_boost=(self.resolved_word_styles[word_index].weight_boost
                                               if self.resolved_word_styles else 0),
                        resolved_glow_alpha=resolved_glow,
                        x=(int(cursor_x + slot_width / 2) if self.style_behavior.paired_geometry
                           else int(cursor_x + (slot_width - normal_width) / 2)),
                        y=word_y,
                        is_important=is_important,
                        expression=plan.expression_for(word_index),
                        font_role=role,
                    ),
                ))
                cursor_x += slot_width

        return positioned

    def measure_dynamic_caption(self, plan: CaptionPlan) -> tuple[int, int]:
        """Measure the stable maximum-scale box used by every word state."""
        engine = self._resolved_plan_engine(plan)
        if engine is not self:
            return engine.measure_dynamic_caption(plan)
        _lines, _font, _line_height, width, height = (
            self._dynamic_caption_geometry(plan)
        )
        return (int(round(width)), int(round(height)))

    def position_caption_snapshot(self, plan: CaptionPlan, placement: Placement) -> list[tuple[int, RenderedWord]]:
        """Measured static slots for authored hard-cut states, with source timing."""
        engine = self._resolved_plan_engine(plan)
        if engine is not self:
            return engine.position_caption_snapshot(plan, placement)
        if self.resolved_word_styles and len(self.resolved_word_styles) != len(plan.caption.words):
            raise ValueError("Resolved word typography must cover every source word")
        return [(i, replace(rw, scale=self._dynamic_word_max_scale(plan, i),
                            asr_start=plan.caption.words[i].raw_start, asr_end=plan.caption.words[i].raw_end,
                            raw_start=plan.caption.words[i].raw_start, raw_end=plan.caption.words[i].raw_end,
                            aligned_start=(plan.caption.words[i].aligned_start if plan.caption.words[i].aligned_start is not None else plan.caption.words[i].start),
                            aligned_end=(plan.caption.words[i].aligned_end if plan.caption.words[i].aligned_end is not None else plan.caption.words[i].end),
                            confidence=plan.caption.words[i].confidence,
                            visual_reveal_time=plan.caption.words[i].start))
                for i, rw in self._position_dynamic_caption(plan, placement)]

    def measure_final_visual_bbox(
        self,
        plan: CaptionPlan,
        placement: Placement,
        *,
        contain: bool = False,
    ) -> tuple[int, int, int, int]:
        """Compute the exact visual bounding box (left, top, right, bottom) of the positioned caption.

        Reuses the exact run measurement, slot positioning, and shadow padding
        as Renderer._render_dynamic to eliminate any drift.
        Proposal validation uses raw geometry by default; ``contain=True``
        measures the geometry emitted by build_dynamic_states.
        """
        engine = self._resolved_plan_engine(plan)
        if engine is not self:
            return engine.measure_final_visual_bbox(plan, placement, contain=contain)
        positioned = self._position_dynamic_caption(plan, placement)
        if contain:
            positioned = self._contain_dynamic_caption(plan, positioned)
        if not positioned:
            return (placement.x, placement.y, placement.x + placement.width, placement.y + placement.height)
        return self._positioned_visual_bbox(plan, positioned)

    def _positioned_visual_bbox(
        self, plan: CaptionPlan, positioned: list[tuple[int, RenderedWord]],
    ) -> tuple[int, int, int, int]:
        from math import floor, ceil
        runs = []
        for word_index, rw in positioned:
            if not rw.text:
                continue
            scale = self._dynamic_word_max_scale(plan, word_index)
            run = measure_word(self.style, rw.text, rw.font_role, scale, rw.resolved_font_path)
            x = rw.x - (min(0, run.bbox[0]) + max(run.advance, run.bbox[2])) / 2
            y = rw.y
            runs.append((rw, run, x, y))
        if not runs:
            return (0, 0, 0, 0)
        ink_left = floor(min(x + r.bbox[0] for w, r, x, y in runs))
        ink_top = floor(min(y + r.bbox[1] for w, r, x, y in runs))
        ink_right = ceil(max(x + r.bbox[2] for w, r, x, y in runs))
        ink_bottom = ceil(max(y + r.bbox[3] for w, r, x, y in runs))
        pad = shadow_padding(self.style)
        offset = max(0, getattr(self.style, "shadow_offset", 0))
        return (ink_left - pad, ink_top - pad, ink_right + pad + offset, ink_bottom + pad + offset)

    def _contain_dynamic_caption(
        self, plan: CaptionPlan, positioned: list[tuple[int, RenderedWord]],
    ) -> list[tuple[int, RenderedWord]]:
        """Clamp the complete landscape render envelope once, before reveal.

        Slot widths are not ink bounds: overhang and effect padding can cross
        an edge even when the placement rectangle fits. Keep proposal measurement
        unmodified for Layer 3 validation; containment owns emitted geometry only.
        Portrait uses its established placement contract unchanged.
        """
        if is_portrait(self.video) or not self.style_behavior.is_dynamic or not positioned:
            return positioned
        from math import ceil, floor

        safe = self.constraints.safe_area
        left = ceil(max(0, self.layout.margin_x, safe.left))
        right = floor(min(self.video.width, self.video.width - self.layout.margin_x, safe.right))
        top = ceil(max(0, self.layout.margin_y, safe.top))
        bottom = floor(min(self.video.height, self.video.height - self.layout.margin_y, safe.bottom))
        x0, y0, x1, y1 = self._positioned_visual_bbox(plan, positioned)
        too_wide, too_tall = x1 - x0 > right - left, y1 - y0 > bottom - top
        # Lines are wrapped by their letters' widths; the envelope adds the
        # shadow's margin and rounding. A caption over by no more than that is
        # centred, and ``approve_execution_geometry`` scales it to fit.
        margin = 2 * shadow_padding(self.style) + max(0, getattr(self.style, "shadow_offset", 0)) + 2
        if ((x1 - x0 > right - left + margin and not self.deferred_width_fit)
                or y1 - y0 > bottom - top + margin):
            raise ValueError("Caption render envelope exceeds the available safe area; fit or wrap the caption before rendering")
        # Deferred width fit: centre now; the later stage scales it into the frame.
        dx = (left + right - x0 - x1) / 2 if too_wide else max(left - x0, min(0, right - x1))
        dy = (top + bottom - y0 - y1) / 2 if too_tall else max(top - y0, min(0, bottom - y1))
        return [(index, replace(word, x=word.x + dx, y=word.y + dy))
                for index, word in positioned]

    def dynamic_line_count(self, plan: CaptionPlan) -> int:
        """Return the measured line count for a dynamic caption."""
        lines, *_rest = self._dynamic_caption_geometry(plan)
        return len(lines)

    def _balanced_dynamic_lines(
        self,
        indexed_words: list[tuple[int, Word]],
        plan: CaptionPlan,
        display_tokens: list[DisplayToken],
        available_width: float,
    ) -> list[list[tuple[int, Word]]] | None:
        choices = []
        for split in range(1, len(indexed_words)):
            if not display_tokens[split].space_before:
                continue
            candidate = [indexed_words[:split], indexed_words[split:]]
            widths = [
                self._dynamic_line_width(line, plan, display_tokens)
                for line in candidate
            ]
            if max(widths) > available_width:
                continue
            ending = indexed_words[split - 1][1].text.lower().strip(",.!?")
            penalty = self.style.font_size * 2 if ending in AVOID_END_WORDS else 0
            orphan = (
                self.style.font_size
                if min(split, len(indexed_words) - split) == 1 else 0
            )
            choices.append((abs(widths[0] - widths[1]) + penalty + orphan, split))
        if not choices:
            return None
        split = min(choices)[1]
        return [indexed_words[:split], indexed_words[split:]]

    def _resolve_composition_lines(
        self,
        indexed_words: list[tuple[int, Word]],
        plan: CaptionPlan,
        display_tokens: list[DisplayToken],
        available_width: float,
        default_lines: list[list[tuple[int, Word]]],
    ) -> tuple[list[list[tuple[int, Word]]], CaptionComposition, str | None, bool]:
        policy = self.composition_policy
        assert policy is not None
        requested = policy.composition
        balanced = self._balanced_dynamic_lines(
            indexed_words, plan, display_tokens, available_width,
        )

        def fits(candidate: list[list[tuple[int, Word]]]) -> bool:
            return (
                1 <= len(candidate) <= 3
                and all(candidate)
                and all(
                    self._dynamic_line_width(line, plan, display_tokens)
                    <= available_width
                    for line in candidate
                )
            )

        def safe_fallback():
            if balanced is not None:
                return (
                    balanced,
                    CaptionComposition.TWO_LINE_BALANCED,
                    CaptionComposition.TWO_LINE_BALANCED.value,
                    True,
                )
            return (
                default_lines,
                CaptionComposition.INLINE,
                CaptionComposition.INLINE.value,
                True,
            )

        if requested == CaptionComposition.INLINE:
            return default_lines, requested, None, False

        if requested == CaptionComposition.TWO_LINE_BALANCED:
            if balanced is not None:
                return balanced, requested, None, False
            return safe_fallback()

        hero = self._hero_indices(plan)
        if not hero:
            return safe_fallback()
        start, end = hero[0], hero[-1] + 1

        if requested == CaptionComposition.HERO_SECOND_LINE:
            candidate = [indexed_words[:start], indexed_words[start:]]
            candidate = [line for line in candidate if line]
            if len(candidate) == 2 and fits(candidate):
                return candidate, requested, None, False
            return safe_fallback()

        if requested == CaptionComposition.HERO_CENTERED:
            if len(indexed_words) > 6 or len(hero) > 3:
                return safe_fallback()
            candidate = [
                indexed_words[:start],
                indexed_words[start:end],
                indexed_words[end:],
            ]
            candidate = [line for line in candidate if line]
            if len(candidate) >= 2 and fits(candidate):
                return candidate, requested, None, False
            # A two-word expressive phrase may use two centered hero lines
            # rather than shrinking or mixing primary and hero words.
            if len(hero) == 2 and not indexed_words[end:]:
                candidate = [
                    indexed_words[:start],
                    indexed_words[start:start + 1],
                    indexed_words[start + 1:end],
                ]
                candidate = [line for line in candidate if line]
                if len(candidate) <= 3 and fits(candidate):
                    return candidate, requested, None, True
            return safe_fallback()

        return safe_fallback()

    def _dynamic_caption_geometry(
        self,
        plan: CaptionPlan,
    ) -> tuple[
        list[list[tuple[int, Word]]],
        ImageFont.FreeTypeFont,
        int,
        float,
        int,
    ]:
        # V3 explicitly budgets ink and shadow inside safe margins; the legacy
        # extra 5% reserve would unnecessarily split valid two-line phrases.
        available_width = (
            self.area_width - 2 * shadow_padding(self.style)
            if self.style_behavior.is_dynamic
            else self.area_width * 0.95
        )
        indexed_words = list(enumerate(plan.caption.words))
        display_tokens = self._dynamic_display_tokens(plan)
        lines: list[list[tuple[int, Word]]] = []
        current_line: list[tuple[int, Word]] = []
        current_width = 0.0

        for word_index, word in indexed_words:
            display = display_tokens[word_index]
            text = display.text
            slot_width = self._dynamic_slot_width(
                text,
                plan,
                word_index,
            )
            needed = slot_width + (
                self._word_gap(current_line[-1][0], word_index)
                if current_line and display.space_before
                else 0.0
            )
            if (
                current_width + needed > available_width
                and current_line
                and display.space_before
            ):
                lines.append(current_line)
                current_line = [(word_index, word)]
                current_width = slot_width
            else:
                current_line.append((word_index, word))
                current_width += needed
        if current_line:
            lines.append(current_line)

        resolved_composition = None
        fallback_composition = None
        clipping_prevention_triggered = False
        if self.resolved_lines:
            lines = [[indexed_words[i] for i in line.indices] for line in self.resolved_lines]
        elif self.composition_policy is not None:
            (
                lines,
                resolved_composition,
                fallback_composition,
                clipping_prevention_triggered,
            ) = self._resolve_composition_lines(
                indexed_words,
                plan,
                display_tokens,
                available_width,
                lines,
            )
        elif plan.treatment_plan is not None and plan.treatment_plan.composition is not None and self._is_creative_engine:
            comp = plan.treatment_plan.composition
            if comp == CaptionComposition.HERO_SECOND_LINE and plan.treatment_plan.emphasis_span:
                split = plan.treatment_plan.emphasis_span[0]
                if 0 < split < len(indexed_words) and display_tokens[split].space_before:
                    candidate = [indexed_words[:split], indexed_words[split:]]
                    widths = [self._dynamic_line_width(line, plan, display_tokens) for line in candidate]
                    if max(widths) <= available_width:
                        lines = candidate
            elif comp == CaptionComposition.TWO_LINE_BALANCED:
                balanced = self._balanced_dynamic_lines(indexed_words, plan, display_tokens, available_width)
                if balanced is not None:
                    lines = balanced
        elif self.style_behavior.paired_geometry and len(lines) == 2:
            # Keep the measured line count but balance legal phrase boundaries.
            choices = []
            for split in range(1, len(indexed_words)):
                if not display_tokens[split].space_before:
                    continue
                candidate = [indexed_words[:split], indexed_words[split:]]
                widths = [self._dynamic_line_width(line, plan, display_tokens)
                          for line in candidate]
                if max(widths) > available_width:
                    continue
                ending = indexed_words[split - 1][1].text.lower().strip(",.!?")
                penalty = (self.style.font_size * 2 if ending in AVOID_END_WORDS else 0)
                orphan = self.style.font_size if min(split, len(indexed_words) - split) == 1 else 0
                choices.append((abs(widths[0] - widths[1]) + penalty + orphan, split))
            if choices:
                split = min(choices)[1]
                lines = [indexed_words[:split], indexed_words[split:]]

        reserve_scale = max(
            (
                self._dynamic_word_max_scale(plan, word_index)
                for word_index, _word in indexed_words
            ),
            default=1.0,
        )
        reserve_font = self._dynamic_font(reserve_scale)
        reserve_bbox = reserve_font.getbbox("Ayg|")
        line_spacing = 1.25 if is_portrait(self.video) else 1.35
        line_height = int((reserve_bbox[3] - reserve_bbox[1]) * line_spacing)
        offset_room = abs(int(self.style.font_size * plan.style.active_y_offset_frac))
        line_height += offset_room
        block_height = len(lines) * line_height
        if self.style_behavior.is_dynamic:
            top, bottom, padding = self._dynamic_vertical_bounds(plan)
            ink_height = bottom - top
            line_gap_multiplier = (
                self.composition_policy.line_gap_multiplier
                if self.composition_policy is not None else 1.0
            )
            line_height = ink_height + max(1, round(
                self.style.font_size
                * DYNAMIC_STYLE_DEFAULTS.line_gap_frac
                * line_gap_multiplier
            ))
            block_height = ink_height + (len(lines) - 1) * line_height + 2 * padding
            if self.resolved_lines:
                _offsets, block_height = self._resolved_row_geometry(plan, lines)
        elif self.style_behavior.is_polished:
            top, bottom, padding = self._polished_vertical_bounds(plan)
            ink_height = bottom - top
            line_gap_multiplier = (self.composition_policy.line_gap_multiplier
                                   if self.composition_policy is not None else 1.0)
            line_height = ink_height + max(1, round(self.style.font_size * POLISHED_STYLE_DEFAULTS.line_gap_frac
                                                    * line_gap_multiplier))
            block_height = ink_height + (len(lines) - 1) * line_height + 2 * padding
        line_widths = [
            self._resolved_row_width(row_index, line, plan, display_tokens)
            for row_index, line in enumerate(lines)
        ]
        block_width = max(line_widths, default=1.0)
        if self.resolved_lines:
            block_width = max(block_width, max((min(available_width, self.constraints.safe_area.width - 2*shadow_padding(self.style))
                              * row.divider_width_ratio for row in self.resolved_lines if row.divider_after), default=0.))
        if self.style_behavior.is_dynamic:
            block_width += 2 * shadow_padding(self.style)
        if self.composition_policy is not None and resolved_composition is not None:
            block_left = self.area_x_start + (self.area_width - block_width) / 2
            block_top = self._fixed_block_top(block_height)

            def line_text(line):
                parts = []
                for offset, (word_index, _word) in enumerate(line):
                    token = display_tokens[word_index]
                    if offset > 0 and token.space_before:
                        parts.append(" ")
                    parts.append(token.text)
                return "".join(parts)

            hero = self._hero_indices(plan)
            self.composition_diagnostics[id(plan)] = CompositionDiagnostics(
                requested_policy=self.composition_policy.composition.value,
                resolved_policy=resolved_composition.value,
                resolved_lines=tuple(line_text(line) for line in lines),
                hero_span=hero,
                hero_text=" ".join(
                    display_tokens[index].text for index in hero
                ),
                hero_only_casing=(
                    self.composition_policy.hero_uppercase
                    and not self.style.uppercase
                ),
                measured_line_widths=tuple(round(width, 2) for width in line_widths),
                layout_bbox=(
                    round(block_left),
                    round(block_top),
                    round(block_left + block_width),
                    round(block_top + block_height),
                ),
                fallback_composition=fallback_composition,
                clipping_prevention_triggered=clipping_prevention_triggered,
            )
        return lines, reserve_font, line_height, block_width, block_height

    def _resolved_row_geometry(self, plan, lines):
        """Compact measured row baselines for unequal support/display roles.

        A hero's height must not become every support row's line height. This
        same ink calculation is used by both candidate measurement and emission.
        """
        tokens = self._dynamic_display_tokens(plan)
        padding = shadow_padding(self.style)
        cursor = padding
        offsets = []
        line_box = self.composition_policy.line_box_em if self.composition_policy else None
        row_boxes = [row.line_box_em for row in self.resolved_lines[:len(lines)]]
        if line_box is not None or (row_boxes and all(row_boxes)):
            # Baseline sits the line box's ascent below its top; glyph ink may
            # overflow the box exactly as it does in CSS.
            for row_index, line in enumerate(lines):
                ascent, descent = (row_boxes[row_index] if row_boxes else None) or line_box
                size = self.style.font_size * max(self._dynamic_word_max_scale(plan, i) for i, _word in line)
                offsets.append(round(cursor + ascent * size))
                cursor += (ascent + descent) * size
                if row_index < len(lines) - 1 and row_index < len(self.resolved_lines):
                    # CSS margin between line boxes, in em of the base size.
                    cursor += self.resolved_lines[row_index].gap_after_em * self.style.font_size
            return offsets, ceil(cursor + padding)
        multiplier = self.composition_policy.line_gap_multiplier if self.composition_policy else 1.
        gap = max(1, round(self.style.font_size * DYNAMIC_STYLE_DEFAULTS.line_gap_frac * multiplier))
        for row_index, line in enumerate(lines):
            bounds = [measure_word(self.style, tokens[i].text, self._font_role(plan, i),
                      self._dynamic_word_max_scale(plan, i), self._resolved_path(plan, i)).bbox
                      for i, _word in line]
            top = floor(min(b[1] for b in bounds))
            bottom = ceil(max(b[3] for b in bounds))
            offsets.append(cursor-top)
            row_gap = max(gap, round(self.style.font_size * self.resolved_lines[row_index].gap_after_em))
            cursor += bottom-top + (row_gap if row_index < len(lines)-1 else 0)
        return offsets, cursor+padding

    def _dynamic_slot_width(
        self,
        text: str,
        plan: CaptionPlan,
        word_index: int,
    ) -> float:
        role = self._font_role(plan, word_index)
        if self.style_behavior.is_dynamic:
            return measure_word(self.style, text, role, self._dynamic_word_max_scale(plan, word_index),
                                self._resolved_path(plan, word_index)).width
        base_font = self.editorial_font if role == FontRole.HIGHLIGHT else self.font
        max_scale = self._dynamic_word_max_scale(plan, word_index)
        scaled_font = self._dynamic_font(max_scale, font_role=role)
        if self.style_behavior.is_polished:
            bbox = scaled_font.getbbox(text, anchor="ls")
            return max(scaled_font.getlength(text), bbox[2] - bbox[0])
        return max(
            base_font.getlength(text),
            scaled_font.getlength(text),
        )

    def _word_gap(self, previous_index: int, word_index: int) -> float:
        """Space between two adjacent words: the line's word space unless either
        word sets its own (``ResolvedWordStyle.space_em``; the wider one wins)."""
        own = [self.resolved_word_styles[i].space_em for i in (previous_index, word_index)
               if self.resolved_word_styles and self.resolved_word_styles[i].space_em is not None]
        return max(own) * self.style.font_size if own else self.space_width

    def _dynamic_word_max_scale(
        self,
        plan: CaptionPlan,
        word_index: int,
    ) -> float:
        if self.resolved_word_styles:
            return self.resolved_word_styles[word_index].scale
        line = self._resolved_line(word_index)
        if line is not None:
            return line.keyword_scale if word_index in self._hero_indices(plan) else line.primary_scale
        if self.style_behavior.is_dynamic:
            role = self._font_role(plan, word_index)
            if role is FontRole.HIGHLIGHT:
                return self.style.editorial_scale
            if role is FontRole.NUMERIC:
                return min(self.style.editorial_scale, self.style.normal_scale * 1.15)
            if bool(self.style.creative_accent_roles) and (
                word_index == 0
                or word_index in plan.keyword_indices
                or any(word_index in span for span in plan.keyword_spans)
                or (word_index < len(plan.semantic_font_roles) and plan.semantic_font_roles[word_index] in (
                    SemanticFontRole.KEYWORD, SemanticFontRole.NUMERIC
                ))
                or plan.expression_for(word_index) is not ExpressionType.NONE
            ):
                return min(self.style.editorial_scale, self.style.normal_scale * 1.25)
            return self.style.normal_scale
        if self.style_behavior.is_editorial or self.style_behavior.is_polished:
            role = self._font_role(plan, word_index)
            base_scale = (
                self.style.editorial_scale
                if role == FontRole.HIGHLIGHT
                else (self.style.normal_scale if self.style_behavior.is_polished else 1.0)
            )
            delta = self.style.active_scale_delta
            if self.style_behavior.is_polished:
                word = plan.caption.words[word_index]
                boundary = (plan.caption.words[word_index + 1].start
                            if word_index + 1 < len(plan.caption.words) else word.end)
                if not self.style.enable_animation or boundary - word.start < 0.10:
                    delta = 0.0
            return base_scale + delta

        expression = plan.expression_for(word_index)
        legacy_keyword = (
            word_index in plan.keyword_indices
            and expression is ExpressionType.NONE
        )
        return max(
            resolve_word_scale(
                plan.style,
                plan.tone,
                expression,
                is_active=False,
                legacy_keyword=legacy_keyword,
            ),
            resolve_word_scale(
                plan.style,
                plan.tone,
                expression,
                is_active=True,
                legacy_keyword=legacy_keyword,
            ),
        )

    def _polished_vertical_bounds(self, plan: CaptionPlan) -> tuple[int, int, int]:
        bounds = [self._dynamic_font(self.style.normal_scale).getbbox("Ayg|", anchor="ls")]
        for index, token in enumerate(self._dynamic_display_tokens(plan)):
            font = self._dynamic_font(self._dynamic_word_max_scale(plan, index),
                                      self._font_role(plan, index))
            bounds.append(font.getbbox(token.text, anchor="ls"))
        padding = self.style.outline_width + self.style.shadow_offset + int(self.style.shadow_blur * 3) + 1
        return min(b[1] for b in bounds), max(b[3] for b in bounds), padding

    def _dynamic_font(
        self,
        scale: float,
        font_role: FontRole = FontRole.PRIMARY,
    ) -> ImageFont.FreeTypeFont:
        size = max(1, int(round(self.style.font_size * scale)))
        if font_role == FontRole.HIGHLIGHT and self.style.editorial_font_path:
            if size not in self._dynamic_editorial_fonts:
                try:
                    self._dynamic_editorial_fonts[size] = ImageFont.truetype(
                        self.style.editorial_font_path,
                        size,
                    )
                except Exception:
                    if self.style.font_pair is not None:
                        raise
                    return self._dynamic_font(scale, FontRole.PRIMARY)
            return self._dynamic_editorial_fonts[size]

        if font_role == FontRole.NUMERIC and getattr(self.style, "numeric_font_path", ""):
            if size not in self._dynamic_numeric_fonts:
                try:
                    self._dynamic_numeric_fonts[size] = ImageFont.truetype(
                        self.style.numeric_font_path,
                        size,
                    )
                except Exception:
                    return self._dynamic_font(scale, FontRole.PRIMARY)
            return self._dynamic_numeric_fonts[size]

        if size not in self._dynamic_fonts:
            self._dynamic_fonts[size] = ImageFont.truetype(
                self.style.font_path,
                size,
            )
        return self._dynamic_fonts[size]

    def _dynamic_display_tokens(self, plan: CaptionPlan) -> list[DisplayToken]:
        tokens = format_display_tokens(
            [word.text for word in plan.caption.words],
            uppercase=self.style.uppercase,
        )
        if (
            self.composition_policy is not None
            and self.composition_policy.hero_uppercase
            and not self.style.uppercase
        ):
            hero_indices = set(self._hero_indices(plan))
            tokens = [
                replace(token, text=token.text.upper())
                if index in hero_indices else token
                for index, token in enumerate(tokens)
            ]
        if self.resolved_word_styles:
            from .._3_creative.typography.display_text import lowercase_display_text
            tokens = [replace(token, text=token.text.upper()) if self.resolved_word_styles[i].uppercase
                      else replace(token, text=lowercase_display_text(token.text)) if self.resolved_word_styles[i].lowercase
                      else token for i, token in enumerate(tokens)]
        # Script Typography Contract: script fonts preserve natural casing rather than forcing ALL CAPS
        from .._3_creative.typography.typography import is_script_font
        highlight_font = getattr(self.style, "hero_font", "") or getattr(getattr(self.style, "font_pair", None), "highlight_font", "")
        if is_script_font(highlight_font) or is_script_font(getattr(self.style, "editorial_font_path", "")):
            from .._3_creative.typography.display_text import _clean_token_text
            for index, word in enumerate(plan.caption.words):
                if index < len(tokens) and self._font_role(plan, index) == FontRole.HIGHLIGHT:
                    tokens[index] = replace(tokens[index], text=_clean_token_text(word.text))
        if self.style.smart_punctuation:
            from .._3_creative.typography.display_text import smart_punctuation
            tokens = [replace(token, text=smart_punctuation(token.text)) for token in tokens]
        if self.style.remove_trailing_punctuation:
            from .._3_creative.typography.display_text import remove_trailing_punctuation
            tokens = [replace(token, text=remove_trailing_punctuation(token.text)) for token in tokens]
        if self.style.title_case:
            from .._3_creative.typography.display_text import title_case_display_text
            tokens = [replace(token, text=title_case_display_text(token.text)) for token in tokens]
        return tokens

    def _resolved_row_width(self, row_index, line, plan, display_tokens) -> float:
        """Row width; a justified row is its words alone (gaps absorb the rest)."""
        if self.resolved_lines and self.resolved_lines[row_index].alignment == "justify":
            return sum(self._dynamic_slot_width(display_tokens[i].text, plan, i) for i, _word in line)
        indent = (self.resolved_lines[row_index].indent_em * self.style.font_size
                  if self.resolved_lines and self.resolved_lines[row_index].alignment == "left" else 0.)
        return indent + self._dynamic_line_width(line, plan, display_tokens)

    def _dynamic_line_width(
        self,
        line: list[tuple[int, Word]],
        plan: CaptionPlan,
        display_tokens: list[DisplayToken],
    ) -> float:
        width = 0.0
        for offset, (word_index, _word) in enumerate(line):
            display = display_tokens[word_index]
            if offset > 0 and display.space_before:
                width += self._word_gap(line[offset - 1][0], word_index)
            width += self._dynamic_slot_width(
                display.text,
                plan,
                word_index,
            )
        return width

    def _fixed_block_top(self, block_height: float) -> float:
        """Resolve a fixed vertical block position using the configured anchor."""
        if self.layout.position == "top":
            block_top = self.layout.margin_y
        elif self.layout.position == "bottom":
            block_top = self.video.height - self.layout.margin_y - block_height
        else:
            block_top = self.anchor_y - block_height // 2

        if self.layout.position == BOTTOM_CENTER_SAFE:
            safe_bottom = self.video.height - self.layout.margin_y
            block_top = min(block_top, safe_bottom - block_height)
        return max(0, min(block_top, self.video.height - block_height))

    def _position_lines(
        self,
        lines: list[Line],
        highlight_word_index: int | None = None,
        total_lines_hint: int | None = None,
    ) -> list[RenderedWord]:
        """Compute pixel (x, y) for every word across multiple lines.

        The text block is vertically centred on ``self.anchor_y``.
        Each line is horizontally centred within the subtitle area.
        ``total_lines_hint`` reserves vertical space for future lines
        in karaoke mode so text doesn't jump around as lines are added.
        """
        line_height = self._line_height()
        display_lines = total_lines_hint if total_lines_hint else len(lines)
        block_height = display_lines * line_height
        block_top = self._fixed_block_top(block_height)

        rendered: list[RenderedWord] = []
        global_word_idx = 0

        for line_idx, line in enumerate(lines):
            line_width = sum(self._word_slot_width(w.text) for w in line.words)
            line_width += self.space_width * max(0, len(line.words) - 1)
            line_x = self.area_x_start + int((self.area_width - line_width) / 2)
            line_y = (
                block_top
                + line_idx * line_height
                + self._highlight_vertical_padding()
            )

            cursor_x = line_x
            for w in line.words:
                normal_width = self.font.getlength(w.text)
                slot_width = self._word_slot_width(w.text)
                is_current = (
                    highlight_word_index is not None
                    and global_word_idx == highlight_word_index
                )
                rendered.append(RenderedWord(
                    text=w.text,
                    x=int(cursor_x + (slot_width - normal_width) / 2),
                    y=int(line_y),
                    is_current=is_current,
                ))
                cursor_x += slot_width + self.space_width
                global_word_idx += 1

        return rendered

    def _center_single_word(self, text: str) -> RenderedWord:
        """Position a single word at the centre of the subtitle anchor."""
        word_width = self.font.getlength(text)
        bbox = self.font.getbbox(text)
        highlight_bbox = self.highlight_font.getbbox(text)
        word_height = max(
            bbox[3] - bbox[1],
            highlight_bbox[3] - highlight_bbox[1],
        )
        vertical_padding = self._highlight_vertical_padding()

        x = self.area_x_start + int((self.area_width - word_width) / 2)
        y = self._fixed_block_top(word_height) + vertical_padding
        y = max(
            vertical_padding,
            min(y, self.video.height - word_height + vertical_padding),
        )

        return RenderedWord(text=text, x=x, y=y, is_current=True)

    def _line_height(self) -> int:
        """Compute line height from font metrics with comfortable spacing."""
        normal_bbox = self.font.getbbox("Ayg|")
        highlight_bbox = self.highlight_font.getbbox("Ayg|")
        raw_height = max(
            normal_bbox[3] - normal_bbox[1],
            highlight_bbox[3] - highlight_bbox[1],
        )
        return int(raw_height * 1.35)

    def _word_slot_width(self, text: str) -> float:
        """Reserve enough horizontal room for the word's highlighted size."""
        return max(
            self.font.getlength(text),
            self.highlight_font.getlength(text),
        )

    def _highlight_vertical_padding(self) -> int:
        normal_asc, normal_desc = self.font.getmetrics()
        highlight_asc, highlight_desc = self.highlight_font.getmetrics()
        return max(
            0,
            ((highlight_asc + highlight_desc) - (normal_asc + normal_desc)) // 2,
        )
