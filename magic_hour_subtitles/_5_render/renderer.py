"""Pillow-based subtitle renderer.

Renders each SubtitleState as a transparent RGBA PNG with thick outlines,
drop shadows, and optional word highlighting -- matching TikTok subtitle
quality.
"""

from __future__ import annotations

from pathlib import Path
from dataclasses import replace
from functools import lru_cache, partial

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .._3_creative.style.style_behavior import resolve_style_behavior
from .._3_creative.style.renderer_style_defaults import resolve_style_fonts
from .._3_creative.typography.typography import measure_word, shadow_padding

from magic_hour_subtitles.core.models import (
    CaptionStyle,
    ExpressionType,
    FontRole,
    RenderedWord,
    StyleConfig,
    SubtitleState,
    VideoInfo,
)


def apply_word_transform(layer: np.ndarray, transform, glow_only: bool = False) -> np.ndarray:
    """``layer`` (one word on a transparent full-frame RGBA array) moved,
    scaled, slanted and rotated about its ink centre with sub-pixel precision, then
    blurred, with its glow behind it (``WordTransform``). Resampling and
    blurs run on premultiplied colour, so edges keep the word's colour
    instead of darkening. A ``glow_under`` glow is left out here and drawn
    by a ``glow_only`` call (the glow without its word), which the caller
    puts under its layer's words."""
    import cv2
    from math import ceil, cos, radians, sin, tan
    alpha = layer[..., 3]
    ys, xs = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
    if not len(xs):
        return layer
    height, width = alpha.shape
    x0, x1, y0, y1 = xs[0], xs[-1] + 1, ys[0], ys[-1] + 1
    centre = ((x0 + x1) / 2, (y0 + y1) / 2)
    half = max(x1 - x0, y1 - y0) / 2
    # Room for the scaled, rotated ink and the blurs around it.
    margin = ceil(half * max(transform.scale, 1.) * (1.5 + abs(tan(radians(transform.skew)))) - half
                  + 3 * transform.blur
                  + transform.motion_blur / 2 + 3 * transform.glow_sigma + 4)
    left, top = int(x0) - margin, int(y0) - margin
    right, bottom = int(x1) + margin, int(y1) + margin
    crop = np.zeros((bottom - top, right - left, 4), np.float32)
    sx0, sy0, sx1, sy1 = max(left, 0), max(top, 0), min(right, width), min(bottom, height)
    crop[sy0 - top:sy1 - top, sx0 - left:sx1 - left] = layer[sy0:sy1, sx0:sx1]
    premultiplied = crop.copy()
    premultiplied[..., :3] *= premultiplied[..., 3:] / 255.
    # Whole-pixel offset moves the crop; the fraction goes into the resampling.
    whole_x, whole_y = int(np.floor(transform.dx)), int(np.floor(transform.dy))
    matrix = cv2.getRotationMatrix2D((centre[0] - left, centre[1] - top), -transform.rotation, transform.scale)
    if transform.skew:
        # Slant first (x moves right above the centre), then scale and rotate.
        k = tan(radians(transform.skew))
        shear = np.array([[1., -k, k * (centre[1] - top)], [0., 1., 0.], [0., 0., 1.]])
        matrix = (np.vstack([matrix, [0., 0., 1.]]) @ shear)[:2]
    matrix[0, 2] += transform.dx - whole_x
    matrix[1, 2] += transform.dy - whole_y
    out = cv2.warpAffine(premultiplied, matrix, (crop.shape[1], crop.shape[0]), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    if transform.blur > 0:
        out = cv2.GaussianBlur(out, (0, 0), transform.blur)
    if transform.motion_blur >= 1:
        length = ceil(transform.motion_blur) | 1
        kernel = np.zeros((length, length), np.float32)
        c, angle = length // 2, radians(transform.motion_angle)
        for t in np.linspace(-c, c, 4 * length):
            kernel[int(round(c + t * sin(angle))), int(round(c + t * cos(angle)))] = 1.
        out = cv2.filter2D(out, -1, kernel / kernel.sum(), borderType=cv2.BORDER_CONSTANT)
    if transform.glow_color is not None and (glow_only or not transform.glow_under):
        # The word over its own blurred ink in the glow colour.
        ink = out[..., 3] / 255.
        glow = cv2.GaussianBlur(ink, (0, 0), transform.glow_sigma) * transform.glow_alpha
        if glow_only:
            ink, out = np.zeros_like(ink), np.zeros_like(out)
        under = (glow * (1 - ink))[..., None]
        colour = np.array(_hex_to_rgba(transform.glow_color)[:3], np.float32)
        out[..., :3] += under * colour
        out[..., 3:] += under * 255.
    result = np.zeros_like(layer)
    a = out[..., 3:]
    rgb = np.divide(out[..., :3] * 255., a, out=np.zeros_like(out[..., :3]), where=a > 0)
    out = np.concatenate([np.clip(rgb, 0, 255), np.clip(a, 0, 255)], axis=2)
    dx0, dy0 = left + whole_x, top + whole_y
    tx0, ty0 = max(dx0, 0), max(dy0, 0)
    tx1, ty1 = min(dx0 + out.shape[1], width), min(dy0 + out.shape[0], height)
    if tx1 > tx0 and ty1 > ty0:
        result[ty0:ty1, tx0:tx1] = np.round(out[ty0 - dy0:ty1 - dy0, tx0 - dx0:tx1 - dx0]).astype(layer.dtype)
    return result


def _fill_gradient(layer: np.ndarray, stops) -> None:
    """Colour ``layer``'s ink (one word, RGBA) left to right across its ink
    width by ``stops`` ((share, "#RRGGBB") in rising share), in place."""
    ink = layer[..., 3] > 0
    xs = np.flatnonzero(ink.any(axis=0))
    if not len(xs):
        return
    share = (np.arange(layer.shape[1], dtype=np.float32) - xs[0]) / max(1, xs[-1] - xs[0])
    knots = [s for s, _ in stops]
    columns = np.stack([np.interp(share, knots, [_hex_to_rgba(c)[k] for _, c in stops]) for k in range(3)], axis=1)
    rows, cols = np.nonzero(ink)
    layer[rows, cols, :3] = np.round(columns[cols]).astype(layer.dtype)


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """Convert ``#RRGGBB`` hex string to an RGBA tuple."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (r, g, b, alpha)


def _stretch_about(layer: Image.Image, x: int, factor: float) -> Image.Image:
    """``layer`` stretched horizontally by ``factor`` about column ``x``, same size."""
    box = layer.getbbox()
    if box is None:
        return layer
    piece = layer.crop(box)
    width = max(1, round(piece.width * factor))
    out = Image.new("RGBA", layer.size)
    out.paste(piece.resize((width, piece.height), Image.Resampling.LANCZOS),
              (round(x + (box[0] - x) * factor), box[1]))
    return out


@lru_cache(maxsize=256)
def _cutout_font(key: str, size: int) -> ImageFont.FreeTypeFont:
    """A ransom-note letter's face (``CutoutLetters.font_keys``) at ``size`` px."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    return ImageFont.truetype(str(FONT_REGISTRY[key].path), size)


# Masking-tape letters (``glyph_tape``), measured on the founder's reference:
# outlines straight to within this many em, strokes thinned this many em a
# side so counters stay open after the straight cuts.
TAPE_CUT_EM = .035
# Wide bloom (a word glow alpha above 255): the glyphs blurred by this many em
# of the font size, at gain (alpha - 255) / WIDE_BLOOM_GAIN_UNIT, over the
# full-strength tight glow. Fitted to the Hush reference's flash frames.
WIDE_BLOOM_BLUR_EM = .7
WIDE_BLOOM_GAIN_UNIT = 145.
TAPE_THIN_EM = .014

class SubtitleRenderer:
    """Renders SubtitleState objects to transparent PNG images."""

    def __init__(self, video: VideoInfo, style: StyleConfig) -> None:
        self.video = video
        style = resolve_style_fonts(style)
        self.width = video.width
        self.height = video.height
        self.style = style
        self._caption_renderers: dict[str, SubtitleRenderer] = {}
        self.style_behavior = resolve_style_behavior(style)
        self.font = ImageFont.truetype(style.font_path, style.font_size)

        hl_size = style.highlight_size if style.highlight_size > 0 else style.font_size
        self.highlight_font = ImageFont.truetype(style.font_path, hl_size)
        self._has_highlight_size = style.highlight_size > 0
        self._scaled_fonts: dict[int, ImageFont.FreeTypeFont] = {}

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
        self._scaled_editorial_fonts: dict[int, ImageFont.FreeTypeFont] = {}

        self.font_color = _hex_to_rgba(style.font_color)
        self.highlight_color = _hex_to_rgba(style.highlight_color)
        self.outline_color = _hex_to_rgba(style.outline_color)
        shadow_alpha = (
            style.shadow_alpha
            if style.shadow_alpha > 0
            else (140 if self.style_behavior.is_editorial else 160)
        )
        self.shadow_color = _hex_to_rgba(style.shadow_color, alpha=shadow_alpha)

    def render(self, state: SubtitleState) -> Image.Image:
        """Render a subtitle state to a transparent RGBA ``Image``."""
        stretched = [w for w in state.rendered_words if w.scale_x != 1.]
        if stretched:
            image = self.render(replace(state, rendered_words=[w for w in state.rendered_words if w.scale_x == 1.]))
            for word in stretched:
                layer = self.render(replace(state, rendered_words=[replace(word, scale_x=1.)],
                                            decoration_lines=(), background_color=None))
                image.alpha_composite(_stretch_about(layer, word.x, word.scale_x))
            return image
        if state.visual_style is not None and state.visual_style != self.style:
            # Cache the small set of caption treatments; use this same renderer
            # for measurement-compatible rasterization, not a second draw path.
            key = (repr(state.visual_style), state.visual_style.fill_texture, state.visual_style.cutout_letters)
            if key not in self._caption_renderers:
                if len(self._caption_renderers) >= 16:
                    self._caption_renderers.pop(next(iter(self._caption_renderers)))
                self._caption_renderers[key] = SubtitleRenderer(self.video, state.visual_style)
            return self._caption_renderers[key].render(replace(state, visual_style=None))
        if self.style.cutout_letters is not None and state.rendered_words:
            img = self.render(replace(state, rendered_words=[]))
            for word in state.rendered_words:
                self._paste_cutout_word(img, word)
            return img
        background = _hex_to_rgba(state.background_color) if state.background_color else (0, 0, 0, 0)
        img = Image.new("RGBA", (self.width, self.height), background)
        self._draw_decorations(img, state)
        if not state.rendered_words:
            return img

        if self.style_behavior.is_dynamic:
            return self._render_dynamic(state, img)

        if self.style_behavior.is_polished and state.caption_style is not None:
            return self._render_polished(state, img)

        draw = ImageDraw.Draw(img)

        for rw in state.rendered_words:
            if state.caption_style is not None:
                fill = self._dynamic_fill(rw, state.caption_style)
                self._draw_dynamic_word(draw, rw, fill, state.caption_style)
            else:
                fill = self.highlight_color if rw.is_current else self.font_color
                self._draw_word(draw, rw, fill)

        return img

    def render_headline_layers(self, state: SubtitleState, headline_indices,
                               card_indices=(), front_outline=None,
                               layered_cards=False) -> tuple[Image.Image, Image.Image]:
        """Finish all headline drawing on one RGBA layer; support is independent.

        Membership is sealed by planning. This executor does not select roles.
        All decorations belong to the headline; no glyph pass follows masking.
        ``card_indices`` words are drawn flat (no shadow, glow, outline or
        backplate) over their layer's other words, as type printed on a card.
        ``front_outline`` (width px, colour) adds a stroke-only copy of each
        headline card word to the front layer, so letters the person hides
        stay traced in front of them. ``layered_cards`` draws each card word
        on its own layer, in its own colour to the edge of its ink, and
        stacks the layers with alpha compositing, so overlapping translucent
        copies (motion blur) add up instead of replacing each other.
        """
        indices = set(headline_indices)
        card = set(card_indices)
        if any(i < 0 or i >= len(state.rendered_words) for i in indices | card):
            raise ValueError("Approved headline word index is outside the rendered state")
        if card:
            style = state.visual_style or self.style
            flat_style = replace(style, shadow_alpha=0, white_glow_enabled=False, black_glow_enabled=False,
                                 optical_core_glow_enabled=False, outline_width=0, backplate_enabled=False)

            def layer(members, decorations):
                image = self.render(replace(state, background_color=None if decorations else state.background_color,
                    decoration_lines=state.decoration_lines if decorations else (),
                    rendered_words=[w for i, w in enumerate(state.rendered_words)
                                    if i in members and i not in card]))
                flat = [w for i, w in enumerate(state.rendered_words) if i in members and i in card]
                if flat and layered_cards:
                    drawn = []
                    for word in flat:
                        one = np.array(self.render(replace(state, visual_style=flat_style, background_color=None,
                                                           decoration_lines=(), rendered_words=[word])))
                        if word.fill_gradient is not None:
                            _fill_gradient(one, word.fill_gradient)
                        elif word.resolved_color is not None:
                            # Drawing onto transparency darkens a partly covered
                            # pixel's colour; a flat word is one colour throughout.
                            one[one[..., 3] > 0, :3] = _hex_to_rgba(word.resolved_color)[:3]
                        if word.transform is not None:
                            if word.transform.glow_under:  # below every word, so first
                                image.alpha_composite(Image.fromarray(
                                    apply_word_transform(one, word.transform, glow_only=True), "RGBA"))
                            one = apply_word_transform(one, word.transform)
                        drawn.append(one)
                    for one in drawn:
                        image.alpha_composite(Image.fromarray(one, "RGBA"))
                elif flat:
                    if any(word.transform is not None or word.fill_gradient is not None for word in flat):
                        raise ValueError("Word transforms and fill gradients are executed only for layered card words")
                    image.alpha_composite(self.render(replace(state, visual_style=flat_style,
                        background_color=None, decoration_lines=(), rendered_words=flat)))
                return image
            everything = set(range(len(state.rendered_words)))
            front = layer(everything - indices, False)
            ghosts = [state.rendered_words[i] for i in sorted(indices & card)]
            if front_outline and ghosts:
                width, color = front_outline
                plain = replace(state, visual_style=flat_style, background_color=None, decoration_lines=(),
                                rendered_words=ghosts)
                inner = np.asarray(self.render(plain))[..., 3].astype(np.int16)
                outer = np.asarray(self.render(replace(plain, visual_style=replace(
                    flat_style, outline_width=width, outline_alpha=255))))[..., 3].astype(np.int16)
                ring = Image.new("RGBA", front.size, _hex_to_rgba(color))
                ring.putalpha(Image.fromarray(np.clip(outer - inner, 0, 255).astype(np.uint8)))
                front = Image.alpha_composite(ring, front)
            return layer(indices, True), front
        headline = self.render(replace(state, background_color=None,
            rendered_words=[w for i,w in enumerate(state.rendered_words) if i in indices]))
        support = self.render(replace(state, decoration_lines=(),
            rendered_words=[w for i,w in enumerate(state.rendered_words) if i not in indices]))
        return headline, support

    def render_layers(self, state: SubtitleState) -> tuple[Image.Image, Image.Image]:
        """Rasterize approved support and glyphs separately for text blending.

        Uses the same measured dynamic draw path. This method never selects a
        blend mode or adapts styling; the compositor consumes resolved intent.
        """
        if state.visual_style is not None and state.visual_style != self.style:
            key = repr(state.visual_style)
            if key not in self._caption_renderers:
                if len(self._caption_renderers) >= 16:
                    self._caption_renderers.pop(next(iter(self._caption_renderers)))
                self._caption_renderers[key] = SubtitleRenderer(self.video, state.visual_style)
            return self._caption_renderers[key].render_layers(replace(state, visual_style=None))
        if not self.style_behavior.is_dynamic:
            raise ValueError("Text blending requires measured dynamic glyph states")
        background = _hex_to_rgba(state.background_color) if state.background_color else (0, 0, 0, 0)
        support = Image.new("RGBA", (self.width, self.height), background)
        self._draw_decorations(support, state)
        if any(word.resolved_blend_mode is not None for word in state.rendered_words):
            # Per-word intent: ordinary words render completely on the support
            # layer; difference words contribute their fill to the mask and
            # their soft shadow to the support layer, so an inverted word
            # keeps a dark edge on mid-grey video.
            blended = [word for word in state.rendered_words
                       if (word.resolved_blend_mode or self.style.text_blend_mode) == "difference"]
            ordinary = [word for word in state.rendered_words if word not in blended]
            support = self._render_dynamic(replace(state, rendered_words=ordinary), support)
            under, glyphs = self._render_dynamic(replace(state, rendered_words=blended),
                                            Image.new("RGBA", support.size), separate_layers=True)
            support.alpha_composite(under)
            return support, glyphs
        return self._render_dynamic(state, support, separate_layers=True)

    def _draw_decorations(self, image, state):
        if not state.decoration_lines:
            return
        layer = Image.new("RGBA", image.size)
        draw = ImageDraw.Draw(layer)
        for line in state.decoration_lines:
            fill = _hex_to_rgba(line.color, round(255*line.opacity))
            if line.radius:
                self._paste_rounded_bar(layer, line, fill)
            else:
                draw.line((line.x1, line.y, line.x2, line.y), fill=fill, width=line.thickness)
        if self.style.decoration_grain > 0:
            layer = self._grained(layer)
        image.alpha_composite(layer)

    @staticmethod
    def _paste_rounded_bar(layer: Image.Image, line, fill) -> None:
        """A rounded bar with antialiased corners, centred on ``line.y``."""
        # The layout's shift can leave fractional coordinates.
        left, width, height, scale = round(line.x1), round(line.x2 - line.x1), round(line.thickness), 4
        mask = Image.new("L", (width * scale, height * scale))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * scale - 1, height * scale - 1),
                                               radius=line.radius * scale, fill=fill[3])
        layer.paste(Image.new("RGBA", (width, height), (*fill[:3], 255)),
                    (left, round(line.y) - height // 2), mask.resize((width, height), Image.Resampling.LANCZOS))

    def _grained(self, layer: Image.Image) -> Image.Image:
        """Paper/wood grain on decoration shapes (``decoration_grain``): fine
        horizontal fibres and a faint darker inner rim."""
        rgba = np.asarray(layer, np.float32).copy()
        grain = self.style.decoration_grain
        fibres = .7 * self._frame_noise(31, self.height // 5, self.width // 50)             + .3 * self._frame_noise(32, self.height // 2, self.width // 12)
        alpha = rgba[..., 3] / 255
        inner = np.asarray(layer.getchannel("A").filter(ImageFilter.MinFilter(5)), np.float32) / 255
        tone = (1 + grain * (fibres - .5)) * (1 - .18 * (alpha - inner))
        rgba[..., :3] = np.clip(rgba[..., :3] * tone[..., None], 0, 255)
        return Image.fromarray(rgba.round().astype(np.uint8), "RGBA")

    def _render_dynamic(self, state: SubtitleState, img: Image.Image, *, separate_layers=False):
        """Shared measured runs, whole-word script shaping, and shadow-only contrast."""
        from math import floor, ceil
        runs = []
        for word in state.rendered_words:
            if not word.text or word.opacity <= 0:
                continue
            run = measure_word(self.style, word.text, word.font_role, word.scale, word.resolved_font_path)
            # Slot centers are fixed, including left/right script overhangs.
            x = word.x - (min(0, run.bbox[0]) + max(run.advance, run.bbox[2])) / 2
            y = word.y + getattr(word, "y_offset", 0)
            if word.visible_characters is not None:
                # Compute x from the complete word before drawing its prefix.
                # This preserves kerning-aware slot placement during typing.
                run = measure_word(self.style, word.text[:word.visible_characters],
                                   word.font_role, word.scale, word.resolved_font_path)
            runs.append((word, run, x, y))
        if not runs:
            return (img, Image.new("RGBA", img.size)) if separate_layers else img
        ink_left = floor(min(x + r.bbox[0] for w, r, x, y in runs))
        ink_top = floor(min(y + r.bbox[1] for w, r, x, y in runs))
        ink_right = ceil(max(x + r.bbox[2] for w, r, x, y in runs))
        ink_bottom = ceil(max(y + r.bbox[3] for w, r, x, y in runs))
        pad = shadow_padding(self.style)
        left, top = ink_left - pad, ink_top - pad
        right, bottom = ink_right + pad, ink_bottom + pad

        if getattr(self.style, "backplate_enabled", False):
            plate_pad = round(
                self.style.font_size * self.style.backplate_padding_ratio
            )
            radius = round(
                self.style.font_size * self.style.backplate_radius_ratio
            )
            plate_color = _hex_to_rgba(
                self.style.backplate_color,
                self.style.backplate_alpha,
            )
            ImageDraw.Draw(img).rounded_rectangle(
                (
                    max(0, ink_left - plate_pad),
                    max(0, ink_top - plate_pad),
                    min(self.width, ink_right + plate_pad),
                    min(self.height, ink_bottom + plate_pad),
                ),
                radius=max(0, radius),
                fill=plate_color,
            )
        shadow = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)))
        draw = ImageDraw.Draw(shadow)
        for word, run, x, y in runs:
            offset = self.style.shadow_offset
            run.draw(draw, (x - left + offset, y - top + offset),
                     (0, 0, 0, round(self.style.shadow_alpha * word.opacity)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(self.style.shadow_blur))

        # A blur also spreads the RGB of fully transparent pixels. In CSS mode
        # the transparent canvas carries the glow's own color, so a white bloom
        # stays white at its edges instead of fading through gray.
        css_layers = self.style.shadow_under_glow

        def white_glow():
            glow = Image.new("RGBA", shadow.size,
                             (*self.style.white_glow_color, 0) if css_layers else 0)
            glow_draw = ImageDraw.Draw(glow)
            for word, run, x, y in runs:
                if getattr(word, "resolved_glow_alpha", None) is not None:
                    # Above 255 the tight glow is full strength and the wide
                    # bloom below adds the flash.
                    alpha = min(255, word.resolved_glow_alpha)
                elif word.font_role in (FontRole.HIGHLIGHT, FontRole.NUMERIC):
                    alpha = self.style.white_glow_highlight_alpha
                else:
                    alpha = self.style.white_glow_alpha
                run.draw(
                    glow_draw,
                    (x - left, y - top),
                    (*self.style.white_glow_color, round(alpha * word.opacity)),
                )
            glow_blur = max(1.0, round(self.style.font_size * self.style.white_glow_blur_ratio, 2))
            glow = glow.filter(ImageFilter.GaussianBlur(glow_blur))
            img.alpha_composite(glow, (left, top))
            # A per-word alpha above 255 asks for a wide bloom: the glyphs
            # blurred by WIDE_BLOOM_BLUR_EM of the font size on their own
            # full-frame canvas (not bounded by the layout padding), at gain
            # (alpha - 255) / WIDE_BLOOM_GAIN_UNIT, clipped.
            wide = [(word, run, x, y) for word, run, x, y in runs
                    if (getattr(word, "resolved_glow_alpha", None) or 0) > 255]
            if wide:
                sigma = self.style.font_size * WIDE_BLOOM_BLUR_EM
                reach = ceil(3 * sigma)
                haze = np.zeros((img.height, img.width), dtype=np.float32)
                for word, run, x, y in wide:
                    x0 = max(0, floor(x + run.bbox[0]) - reach)
                    y0 = max(0, floor(y + run.bbox[1]) - reach)
                    x1 = min(img.width, ceil(x + run.bbox[2]) + reach)
                    y1 = min(img.height, ceil(y + run.bbox[3]) + reach)
                    if x1 <= x0 or y1 <= y0:
                        continue
                    mask = Image.new("RGBA", (x1 - x0, y1 - y0))
                    run.draw(ImageDraw.Draw(mask), (x - x0, y - y0), (255, 255, 255, 255))
                    blurred = np.asarray(mask.getchannel("A").filter(ImageFilter.GaussianBlur(sigma)),
                                         dtype=np.float32)
                    gain = (word.resolved_glow_alpha - 255) / WIDE_BLOOM_GAIN_UNIT * word.opacity
                    region = haze[y0:y1, x0:x1]
                    np.maximum(region, np.minimum(255., blurred * gain), out=region)
                bloom = np.zeros((img.height, img.width, 4), dtype=np.uint8)
                bloom[..., :3] = self.style.white_glow_color
                bloom[..., 3] = haze.round().astype(np.uint8)
                img.alpha_composite(Image.fromarray(bloom, "RGBA"))

        # Centered black glow: explicitly configured from Layer 3 styling directives
        def black_glow():
            black_glow = Image.new("RGBA", shadow.size,
                                   (*self.style.black_glow_color, 0) if css_layers else 0)
            bg_draw = ImageDraw.Draw(black_glow)
            bg_alpha_base = getattr(self.style, "black_glow_alpha", 215)
            bg_blur_ratio = getattr(self.style, "black_glow_blur_ratio", 0.08)
            for word, run, x, y in runs:
                bg_alpha = round(bg_alpha_base * word.opacity)
                run.draw(bg_draw, (x - left, y - top), (*self.style.black_glow_color, bg_alpha))
            bg_blur = max(1.5, round(self.style.font_size * bg_blur_ratio, 2))
            black_glow = black_glow.filter(ImageFilter.GaussianBlur(bg_blur))
            img.alpha_composite(black_glow, (left, top))

        white_enabled = getattr(self.style, "white_glow_enabled", False)
        black_enabled = getattr(self.style, "black_glow_enabled", True)
        if self.style.shadow_under_glow:
            # CSS text-shadow order: drop shade, dark glow, then color bloom.
            img.alpha_composite(shadow, (left, top))
            if black_enabled:
                black_glow()
            if white_enabled:
                white_glow()
        else:
            if white_enabled:
                white_glow()
            if black_enabled:
                black_glow()

        # Optical core glow: explicitly configured from Layer 3 edge treatment directives
        core_glow_enabled = getattr(self.style, "optical_core_glow_enabled", None)
        if core_glow_enabled is None:
            core_glow_enabled = (getattr(self.style, "outline_width", 5) == 0 or getattr(self.style, "outline_alpha", 255) == 0)

        if core_glow_enabled:
            core_glow = Image.new("RGBA", shadow.size)
            core_draw = ImageDraw.Draw(core_glow)
            core_alpha_base = getattr(self.style, "optical_core_glow_alpha", 220)
            core_blur_ratio = getattr(self.style, "optical_core_glow_blur_ratio", 0.035)
            for word, run, x, y in runs:
                core_alpha = round(core_alpha_base * word.opacity)
                run.draw(core_draw, (x - left, y - top), (0, 0, 0, core_alpha))
            core_blur = max(1.0, round(self.style.font_size * core_blur_ratio, 2))
            core_glow = core_glow.filter(ImageFilter.GaussianBlur(core_blur))
            img.alpha_composite(core_glow, (left, top))

        if not self.style.shadow_under_glow:
            img.alpha_composite(shadow, (left, top))
        layer = Image.new("RGBA", shadow.size)
        draw = ImageDraw.Draw(layer)
        for word, run, x, y in runs:
            if getattr(word, "resolved_color", None) is not None:
                color = _hex_to_rgba(word.resolved_color)
            else:
                color = (
                    self.highlight_color
                    if word.font_role in (FontRole.HIGHLIGHT, FontRole.NUMERIC)
                    else self.font_color
                )
            if separate_layers and self.style.outline_width > 0 and self.style.outline_alpha > 0:
                # Ordinary support stays outside the blended fill mask.
                run.draw(ImageDraw.Draw(img), (x, y), (0, 0, 0, 0),
                         stroke_width=self.style.outline_width + word.resolved_weight_boost,
                         stroke_fill=(*self.outline_color[:3], round((word.resolved_edge_alpha
                             if word.resolved_edge_alpha is not None else self.style.outline_alpha) * word.opacity)))
            if (not separate_layers and word.resolved_edge_alpha is not None and word.resolved_weight_boost and self.style.outline_width > 0
                    and self.style.outline_alpha > 0):
                # Execute the edge outside the already resolved heavier fill;
                # a weight boost must not replace a requested dark outline.
                run.draw(draw, (x - left, y - top),
                         (*color[:3], round(255 * word.opacity)),
                         stroke_width=word.resolved_weight_boost + self.style.outline_width,
                         stroke_fill=(*self.outline_color[:3], round(word.resolved_edge_alpha * word.opacity)))
            glyph_draw = run.draw
            if (self.style.neutral_accent_punctuation and not separate_layers
                    and color[:3] != self.font_color[:3]):
                # Accent color belongs to the word, not its punctuation.
                glyph_draw = partial(run.draw_edge_punctuation,
                                     punctuation_fill=(*self.font_color[:3], round(255 * word.opacity)))
            glyph_draw(
                draw,
                (x - left, y - top),
                (*color[:3], round(255 * word.opacity)),
                stroke_width=(word.resolved_weight_boost if separate_layers else (word.resolved_weight_boost if word.resolved_edge_alpha is not None and word.resolved_weight_boost
                              and self.style.outline_alpha > 0 and self.style.outline_width > 0
                              else max(0, self.style.outline_width, word.resolved_weight_boost))),
                stroke_fill=(
                    (*color[:3], round(255 * word.opacity))
                    if word.resolved_weight_boost
                    else (*self.outline_color[:3], round(self.style.outline_alpha * word.opacity))
                ),
            )
        if self.style.fill_texture is not None:
            layer = self._textured(layer, left, top)
        if self.style.glyph_tape > 0:
            layer = self._taped(layer, left, top)
        if separate_layers:
            glyphs = Image.new("RGBA", img.size)
            glyphs.alpha_composite(layer, (left, top))
            return img, glyphs
        img.alpha_composite(layer, (left, top))
        return img

    def _paste_cutout_word(self, image: Image.Image, word) -> None:
        """Draw ``word`` as ransom-note letters (``cutout_letters``), centred on its measured box."""
        from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
        if word.opacity <= 0:
            return
        text = word.text if word.visible_characters is None else word.text[:word.visible_characters]
        if not text:
            return
        x1, _, x2, _ = measure_rendered_word_bounds(self.style, word)
        cap = measure_word(self.style, "H", word.font_role, word.scale, word.resolved_font_path).bbox
        px = self.style.font_size * word.scale
        piece, (ax, ay) = self._cutout_piece(text, round(word.aligned_start, 3), round(px), max(1, x2 - x1))
        if word.opacity < 1:
            piece = piece.copy()
            piece.putalpha(piece.getchannel("A").point(lambda a: round(a * word.opacity)))
        centre_y = word.y + word.y_offset + (cap[1] + cap[3]) / 2
        image.alpha_composite(piece, (round((x1 + x2) / 2 - ax), round(centre_y - ay)))

    def _cutout_piece(self, text: str, onset: float, px: int, ink_width: int):
        """(RGBA scraps of the whole word with their shadow, its centre point); cached.

        The scraps are scaled (within 0.75-1.15) so the word spans its glyph
        width plus ``side_pad_em`` a side: the footprint the layout reserved."""
        import hashlib
        import random
        cutouts = self.style.cutout_letters
        cache = self.__dict__.setdefault("_cutouts", {})
        key = (text, onset, px, ink_width)
        if key in cache:
            return cache[key]

        def scraps(size):
            rng = random.Random(int(hashlib.sha256(f"{text}|{onset:.3f}".encode()).hexdigest()[:12], 16))
            out = []
            for ch in text:
                font = _cutout_font(rng.choice(cutouts.font_keys),
                                    max(6, round(size * (1 + rng.uniform(-cutouts.size_jitter, cutouts.size_jitter)))))
                if ch.isalpha():
                    ch = ch.upper() if rng.random() < cutouts.upper_share else ch.lower()
                paper, ink = rng.choice(cutouts.papers)
                left, top, right, bottom = font.getbbox(ch)
                pads = [font.size * rng.uniform(*cutouts.pad_em) for _ in range(4)]
                w = max(2, round(right - left + pads[0] + pads[2]))
                h = max(2, round(bottom - top + pads[1] + pads[3]))
                rough, margin = font.size * .05, 4
                scrap = Image.new("RGBA", (w + 2 * margin, h + 2 * margin))
                corners = [(margin + rng.uniform(0, rough), margin + rng.uniform(0, rough)),
                           (margin + w - rng.uniform(0, rough), margin + rng.uniform(0, rough)),
                           (margin + w - rng.uniform(0, rough), margin + h - rng.uniform(0, rough)),
                           (margin + rng.uniform(0, rough), margin + h - rng.uniform(0, rough))]
                ImageDraw.Draw(scrap).polygon(corners, fill=paper)
                if cutouts.grain > 0:
                    rgba = np.asarray(scrap, np.float32).copy()
                    noise = np.random.default_rng(rng.randrange(1 << 30)).normal(0, cutouts.grain, rgba.shape[:2])
                    rgba[..., :3] = np.clip(rgba[..., :3] + (noise * (rgba[..., 3] > 0))[..., None], 0, 255)
                    scrap = Image.fromarray(rgba.round().astype(np.uint8), "RGBA")
                ImageDraw.Draw(scrap).text((margin + pads[0] - left, margin + pads[1] - top), ch, font=font, fill=ink)
                scrap = scrap.rotate(rng.uniform(-cutouts.tilt_deg, cutouts.tilt_deg),
                                     resample=Image.Resampling.BICUBIC, expand=True)
                scrap = scrap.crop(scrap.getbbox())
                out.append((scrap, rng.uniform(-cutouts.baseline_jitter, cutouts.baseline_jitter) * size))
            return out

        overlap = cutouts.overlap_em * px
        target = ink_width + 2 * cutouts.side_pad_em * px

        def span(pieces):
            return sum(p.width for p, _ in pieces) - overlap * (len(pieces) - 1)

        size = px * cutouts.letter_em
        pieces = scraps(size)
        fit = min(1.15, max(.75, target / max(1., span(pieces))))
        if abs(fit - 1) > .01:
            pieces = scraps(size * fit)
        height = max(p.height + 2 * abs(dy) for p, dy in pieces)
        blur = max(1., px * .05)
        pad = round(3 * blur + px * .06)
        word = Image.new("RGBA", (round(span(pieces)) + 2 * pad, round(height) + 2 * pad))
        shadow = Image.new("RGBA", word.size)
        x = pad
        for scrap, dy in pieces:
            y = round(pad + (height - scrap.height) / 2 + dy)
            dark = Image.new("RGBA", scrap.size, (0, 0, 0, 255))
            dark.putalpha(scrap.getchannel("A").point(lambda a: a * cutouts.shadow_alpha // 255))
            shadow.alpha_composite(dark, (round(x + px * .03), y + round(px * .04)))
            word.alpha_composite(scrap, (round(x), y))
            x += scrap.width - overlap
        out = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)), word)
        if len(cache) >= 512:
            cache.pop(next(iter(cache)))
        cache[key] = (out, (out.width / 2, pad + height / 2))
        return cache[key]

    def _frame_noise(self, seed: int, rows: int, cols: int) -> np.ndarray:
        """Frame-sized smooth value noise in 0..1 on a ``rows`` x ``cols`` grid
        (bicubic), fixed to the frame so textures never crawl; cached per grid."""
        cache = self.__dict__.setdefault("_noise", {})
        key = (seed, rows, cols)
        if key not in cache:
            grid = np.random.default_rng(seed).random((max(2, rows), max(2, cols))).astype(np.float32)
            cache[key] = np.clip(np.asarray(Image.fromarray(grid).resize(
                (self.width, self.height), Image.Resampling.BICUBIC)), 0, 1)
        return cache[key]

    def _frame_pieces(self, seed: int, cell: int) -> tuple[np.ndarray, np.ndarray]:
        """Frame-fixed irregular pieces (jittered-grid Voronoi cells about
        ``cell`` px across): a 0..1 tone per piece and a 0/1 seam map."""
        cache = self.__dict__.setdefault("_pieces", {})
        if (seed, cell) not in cache:
            step = 3  # compute at 1/3 resolution, then upscale
            rows, cols = self.height // cell + 2, self.width // cell + 2
            rng = np.random.default_rng(seed)
            seeds = (np.stack(np.meshgrid(np.arange(rows), np.arange(cols), indexing="ij"), -1)
                     + rng.random((rows, cols, 2))) * cell
            tones = rng.random((rows, cols)).astype(np.float32)
            ys, xs = np.mgrid[0:self.height:step, 0:self.width:step].astype(np.float32)
            gy, gx = (ys // cell).astype(int), (xs // cell).astype(int)
            best = np.full(ys.shape, np.inf, np.float32)
            label = np.zeros(ys.shape, np.int64)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    cy, cx = np.clip(gy + dy, 0, rows - 1), np.clip(gx + dx, 0, cols - 1)
                    d = (seeds[cy, cx, 0] - ys) ** 2 + (seeds[cy, cx, 1] - xs) ** 2
                    closer = d < best
                    best[closer], label[closer] = d[closer], (cy * cols + cx)[closer]
            tone = tones.ravel()[label]
            seam = np.zeros(label.shape, np.float32)
            seam[1:] = label[1:] != label[:-1]
            seam[:, 1:] = np.maximum(seam[:, 1:], label[:, 1:] != label[:, :-1])
            size = (self.width, self.height)
            cache[(seed, cell)] = tuple(np.asarray(Image.fromarray(a).resize(size, Image.Resampling.NEAREST))
                                        for a in (tone, seam))
        return cache[(seed, cell)]

    def _cut_from_tape(self, alpha: np.ndarray) -> np.ndarray:
        """``alpha`` as letters cut from straight strips of tape: strokes
        thinned by ``TAPE_THIN_EM`` a side and every outline traced in straight
        segments within ``TAPE_CUT_EM`` of the glyph, so curves become hard
        angled cuts. Depends only on the glyphs, so a word never changes shape."""
        import cv2
        peak = float(alpha.max())
        if peak <= 0:
            return alpha
        scale, px = 4, self.style.font_size
        big = cv2.resize(alpha, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        solid = (big > .5 * peak).astype(np.uint8)
        thin = round(TAPE_THIN_EM * px * scale)
        if thin:
            solid = cv2.erode(solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * thin + 1, 2 * thin + 1)))
        contours, hierarchy = cv2.findContours(solid, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        canvas = np.zeros(solid.shape, np.uint8)
        if contours:
            # Outer outlines first, then the counters punched out of them.
            for hole in (False, True):
                for contour, links in zip(contours, hierarchy[0]):
                    if bool(links[3] >= 0) is hole:
                        polygon = cv2.approxPolyDP(contour, TAPE_CUT_EM * px * scale, True)
                        cv2.fillPoly(canvas, [polygon], 0 if hole else 255)
        return cv2.resize(canvas, (alpha.shape[1], alpha.shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 * peak

    def _taped(self, layer: Image.Image, left: int, top: int) -> Image.Image:
        """Masking-tape glyphs (``glyph_tape``): letters cut from straight
        strips, tape-piece tone, fibres along both stroke directions and a
        faint darker rim, all frame-fixed."""
        rgba = np.asarray(layer, np.float32).copy()
        y0, x0 = max(0, top), max(0, left)
        y1, x1 = min(self.height, top + rgba.shape[0]), min(self.width, left + rgba.shape[1])
        if y1 <= y0 or x1 <= x0:
            return layer
        h, w, tape = self.height, self.width, self.style.glyph_tape
        region = (slice(y0, y1), slice(x0, x1))
        local = (slice(y0 - top, y1 - top), slice(x0 - left, x1 - left))
        # Tape pieces: irregular patches about 3% of the height, each a little
        # lighter or darker, with a thin seam where one overlaps the next;
        # faint fibres.
        pieces, seams = (a[region] for a in self._frame_pieces(21, max(8, h // 32)))
        fibres = .5 * (self._frame_noise(22, h // 4, w // 40) + self._frame_noise(23, h // 40, w // 4))[region]
        alpha = self._cut_from_tape(rgba[local][..., 3] / 255)
        inner = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)),
                           np.float32) / 255
        tone = ((1 + tape * (.14 * (pieces - .5) + .12 * (fibres - .5))) * (1 - .25 * (alpha - inner))
                * (1 - tape * .05 * seams))
        rgba[local][..., :3] = np.clip(rgba[local][..., :3] * tone[..., None], 0, 255)
        rgba[local][..., 3] = alpha * 255
        return Image.fromarray(rgba.round().astype(np.uint8), "RGBA")

    def _textured(self, layer: Image.Image, left: int, top: int) -> Image.Image:
        """Blend ``fill_texture``'s colour into the fill by a cloudy frame-fixed mask."""
        if getattr(self, "_texture", None) is None:
            rng = np.random.default_rng(7)
            cloud = np.zeros((self.height, self.width), np.float32)
            for cells, weight in ((5, .55), (14, .3), (40, .15)):
                grid = rng.random((cells, max(2, round(cells * self.width / self.height)))).astype(np.float32)
                cloud += weight * np.asarray(Image.fromarray(grid).resize((self.width, self.height),
                                                                          Image.Resampling.BICUBIC))
            self._texture = np.clip((cloud - .4) * 2.2, 0, 1)
        color, strength = self.style.fill_texture
        rgba = np.asarray(layer, np.float32).copy()
        mask = np.zeros(rgba.shape[:2], np.float32)
        y0, x0 = max(0, top), max(0, left)
        y1, x1 = min(self.height, top + rgba.shape[0]), min(self.width, left + rgba.shape[1])
        if y1 > y0 and x1 > x0:
            mask[y0 - top:y1 - top, x0 - left:x1 - left] = self._texture[y0:y1, x0:x1] * strength
        tint = np.array(_hex_to_rgba(color)[:3], np.float32)
        rgba[..., :3] = rgba[..., :3] * (1 - mask[..., None]) + tint * mask[..., None]
        return Image.fromarray(rgba.round().astype(np.uint8), "RGBA")

    def _render_polished(self, state: SubtitleState, img: Image.Image) -> Image.Image:
        """Baseline-anchored glyphs with a cropped, softly blurred shadow."""
        glyphs = []
        for word in state.rendered_words:
            if not word.text:
                continue
            editorial = word.font_role is FontRole.HIGHLIGHT
            cache = self._scaled_editorial_fonts if editorial else self._scaled_fonts
            size = max(1, round(self.style.font_size * word.scale))
            if size not in cache:
                path = self.style.editorial_font_path if editorial else self.style.font_path
                cache[size] = ImageFont.truetype(path or self.style.font_path, size)
            font = cache[size]
            box = font.getbbox(word.text, anchor="ls")
            x = word.x - (box[0] + box[2]) / 2
            glyphs.append((word, font, x, box))
        if not glyphs:
            return img
        pad = self.style.outline_width + self.style.shadow_offset + int(self.style.shadow_blur * 3) + 2
        left = int(min(x + box[0] for w, f, x, box in glyphs)) - pad
        top = min(w.y + box[1] for w, f, x, box in glyphs) - pad
        right = int(max(x + box[2] for w, f, x, box in glyphs)) + pad + 1
        bottom = max(w.y + box[3] for w, f, x, box in glyphs) + pad + 1
        shadow = Image.new("RGBA", (right - left, bottom - top))
        shadow_draw = ImageDraw.Draw(shadow)
        for word, font, x, _box in glyphs:
            so = self.style.shadow_offset
            color = (*self.shadow_color[:3], round(self.style.shadow_alpha * word.opacity))
            shadow_draw.text((x - left + so, word.y - top + so), word.text,
                             font=font, anchor="ls", fill=color,
                             stroke_width=self.style.outline_width, stroke_fill=color)
        shadow = shadow.filter(ImageFilter.GaussianBlur(self.style.shadow_blur))
        img.alpha_composite(shadow, (left, top))
        # Composite the text over its shadow, rather than replacing alpha pixels.
        text_layer = Image.new("RGBA", shadow.size)
        draw = ImageDraw.Draw(text_layer)
        for word, font, x, _box in glyphs:
            alpha = round(255 * word.opacity)
            draw.text((x - left, word.y - top), word.text, font=font, anchor="ls",
                      fill=(*self.font_color[:3], alpha),
                      stroke_width=self.style.outline_width,
                      stroke_fill=(*self.outline_color[:3], alpha))
        img.alpha_composite(text_layer, (left, top))
        return img

    def render_to_file(self, state: SubtitleState, path: Path) -> Path:
        """Render a subtitle state and save as PNG."""
        img = self.render(state)
        img.save(str(path), "PNG")
        return path

    def _draw_word(
        self,
        draw: ImageDraw.ImageDraw,
        rw: RenderedWord,
        fill: tuple[int, int, int, int],
    ) -> None:
        x, y = rw.x, rw.y
        text = rw.text
        ow = self.style.outline_width
        so = self.style.shadow_offset

        use_big = rw.is_current and self._has_highlight_size
        font = self.highlight_font if use_big else self.font

        if use_big:
            # Use font design metrics (ascent+descent) for accurate centering
            normal_asc, normal_desc = self.font.getmetrics()
            big_asc, big_desc = self.highlight_font.getmetrics()
            normal_total = normal_asc + normal_desc
            big_total = big_asc + big_desc

            # Shift up by half the height difference so it's vertically centred
            y = y - (big_total - normal_total) // 2

            # Horizontally center the larger glyph over the normal position
            normal_w = self.font.getlength(text)
            big_w = self.highlight_font.getlength(text)
            x = x - int((big_w - normal_w) / 2)

        # Shadow pass (offset, semi-transparent)
        if so > 0:
            draw.text(
                (x + so, y + so),
                text,
                font=font,
                fill=self.shadow_color,
                stroke_width=ow,
                stroke_fill=self.shadow_color,
            )

        # Main text with thick outline
        draw.text(
            (x, y),
            text,
            font=font,
            fill=fill,
            stroke_width=ow,
            stroke_fill=self.outline_color,
        )

    def _dynamic_fill(
        self,
        word: RenderedWord,
        caption_style: CaptionStyle,
    ) -> tuple[int, int, int, int]:
        if self.style_behavior.is_editorial:
            return self.font_color

        if word.is_current:
            color = caption_style.active_color
        elif word.expression in {
            ExpressionType.TONE_TRIGGER,
            ExpressionType.QUESTION_CUE,
        }:
            color = caption_style.active_color
        elif word.is_important:
            color = caption_style.keyword_color
        else:
            color = caption_style.font_color
        return _hex_to_rgba(color)

    def _draw_dynamic_word(
        self,
        draw: ImageDraw.ImageDraw,
        word: RenderedWord,
        fill: tuple[int, int, int, int],
        caption_style: CaptionStyle,
    ) -> None:
        if word.font_role == FontRole.HIGHLIGHT and self.editorial_font:
            base_font = self.editorial_font
            font_cache = self._scaled_editorial_fonts
            font_path = self.style.editorial_font_path or self.style.font_path
        else:
            base_font = self.font
            font_cache = self._scaled_fonts
            font_path = self.style.font_path

        size = max(1, int(round(self.style.font_size * word.scale)))
        if size not in font_cache:
            try:
                font_cache[size] = ImageFont.truetype(font_path, size)
            except Exception:
                font_cache[size] = self.font
        font = font_cache[size]

        normal_width = base_font.getlength(word.text)
        scaled_width = font.getlength(word.text)
        normal_total = sum(base_font.getmetrics())
        scaled_total = sum(font.getmetrics())
        x = word.x - int((scaled_width - normal_width) / 2)
        y = word.y - (scaled_total - normal_total) // 2 + word.y_offset

        if self.style_behavior.is_editorial:
            outline_width = self.style.outline_width
        else:
            outline_width = max(
                0,
                self.style.outline_width + caption_style.outline_width_delta,
            )
            if self.height > self.width:
                portrait_outline_cap = max(
                    2,
                    min(5, int(round(self.style.font_size * 0.12))),
                )
                outline_width = min(outline_width, portrait_outline_cap)

        if self.style.shadow_offset > 0:
            draw.text(
                (x + self.style.shadow_offset, y + self.style.shadow_offset),
                word.text,
                font=font,
                fill=self.shadow_color,
                stroke_width=outline_width,
                stroke_fill=self.shadow_color,
            )

        draw.text(
            (x, y),
            word.text,
            font=font,
            fill=fill,
            stroke_width=outline_width,
            stroke_fill=self.outline_color,
        )
