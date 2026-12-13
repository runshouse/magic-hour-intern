"""User overrides on a template: fonts, colours and a border, nothing that moves text.

Five optional controls, the common ground of VEED, Captions and Submagic:
``font`` (ordinary words), ``highlight_font`` (the template's highlighted
words), ``text_color``, ``highlight_color`` and ``border_color``. A template
keeps its own look for every control the user leaves empty, and each template
family declares which controls it can honour (``supported_overrides``); asking
for any other raises ``ValueError`` naming the ones it allows.

How they apply, by family:

- Caption-line templates (Redline, Sara, Ezra, Glow Script, Pastor, Caret,
  Normal): fonts replace the preset's fonts before layout, so text is measured
  in the face it is drawn in. ``highlight_font`` exists only where the
  template draws its highlighted words in a face of their own (Redline,
  Ezra, Glow Script, Pastor); Sara and Normal highlight by colour only, and
  Caret's chosen font replaces both of its alternating weights.
  Colours recolour the final words (``recolor_states``): a word is highlighted
  when the template coloured it differently from its ordinary text (Redline's
  red, Sara's character colours, Pastor's headlines, Caret's alternate words)
  or drew it in its own highlight face or larger (Ezra's big word, Glow
  Script's script word). The border is an outline on every word
  (``apply_border``), measured by layout like any outline.
- Billboard: the card is the highlight. ``font`` and ``text_color`` are its
  text, ``highlight_color`` its card.
- Skyline and Horizon: the big words are the highlight, the small lead-in
  words the ordinary text.
- Luxe: ``font`` and ``text_color`` are the small words (the talk words
  and the lock-ups' small words), ``highlight_font`` and ``highlight_color``
  the lock-ups' big words; a chosen highlight colour replaces the gold and
  magenta gradients with that flat colour (a lock-up stacked under another
  keeps white).
- Eclipse: fonts, and the punch-line words' colour; its caption line keeps
  its spoken-word reveal (grey until spoken), so it takes no text colour.
- Overdrive: fonts only; its words are blended by difference with the
  footage, so their colour is the picture's.
- Spotlight: a caption-line template whose highlight is its pill:
  ``highlight_color`` recolours the pill, ``text_color`` the words off it
  (the karaoke pass, after it, gives the spoken word the pill's text colour), and ``font`` every word.
- Swatch: none; its letters are cut from magazines in their own faces and colours.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from magic_hour_subtitles.core.models import CaptionOverrides

if TYPE_CHECKING:
    from magic_hour_subtitles.core.models import StyleConfig, SubtitleState
    from .template_registry import CaptionTemplateSpec

# Fonts users may pick: bundled, licensed for commercial use, and legible at
# caption sizes. Product ids stay stable whatever the registry keys become.
OVERRIDE_FONTS: dict[str, tuple[str, str]] = {
    "inter": ("Inter Bold", "library_inter_static_inter_28pt_bold"),
    "montserrat": ("Montserrat ExtraBold", "library_montserrat_static_montserrat_extrabold"),
    "outfit": ("Outfit Bold", "library_outfit_static_outfit_bold"),
    "league-spartan": ("League Spartan Bold", "library_league_spartan_static_leaguespartan_bold"),
    "bricolage": ("Bricolage Grotesque Bold", "library_bricolage_grotesque_static_bricolagegrotesque_14pt_bold"),
    "space-grotesk": ("Space Grotesk Bold", "library_space_grotesk_static_spacegrotesk_bold"),
    "anton": ("Anton", "library_anton_anton_regular"),
    "barlow-condensed": ("Barlow Condensed Bold", "library_barlow_condensed_barlowcondensed_bold"),
    "bangers": ("Bangers", "library_bangers_bangers_regular"),
    "lilita-one": ("Lilita One", "library_lilita_one_lilitaone_regular"),
    "fraunces": ("Fraunces Bold", "library_fraunces_static_fraunces_72pt_bold"),
    "dm-serif": ("DM Serif Display", "library_dm_serif_display_dmserifdisplay_regular"),
    "playfair": ("Playfair Display Bold", "library_playfair_display_static_playfairdisplay_bold"),
    "gloock": ("Gloock", "library_gloock_gloock_regular"),
    "im-fell": ("IM Fell English", "library_im_fell_english_imfeenrm28p"),
    "dancing-script": ("Dancing Script Bold", "library_dancing_script_static_dancingscript_bold"),
    "permanent-marker": ("Permanent Marker", "library_permanent_marker_permanentmarker_regular"),
    "kalam": ("Kalam Bold", "library_kalam_kalam_bold"),
}

ALL_CONTROLS = ("font", "highlight_font", "text_color", "highlight_color", "border_color")

# Border width as a share of the font size: a visible stroke that does not
# fill counters at caption sizes (VEED's default outline is about this weight).
BORDER_EM = .06


def _family(spec: CaptionTemplateSpec) -> str:
    if spec.preset.cutout_letters is not None:
        return "cutout"
    card = spec.background_card
    if card is None:
        return "caption"
    if spec.text_blend_mode == "difference":
        return "blended"
    if card.lockup is not None:
        return "lockup"
    if card.lead_in is not None:
        return "lead_in"
    if card.headlines is not None:
        return "headlines"
    return "card"


_SUPPORTED = {
    "caption": frozenset(ALL_CONTROLS),
    "caption_colour_highlights": frozenset(ALL_CONTROLS) - {"highlight_font"},
    "card": frozenset({"font", "text_color", "highlight_color"}),
    "lead_in": frozenset({"font", "highlight_font", "text_color", "highlight_color"}),
    "lockup": frozenset({"font", "highlight_font", "text_color", "highlight_color"}),
    "headlines": frozenset({"font", "highlight_font", "highlight_color"}),
    "blended": frozenset({"font", "highlight_font"}),
    "cutout": frozenset(),
}


def _draws_highlight_face(spec: CaptionTemplateSpec) -> bool:
    """Whether the template draws its highlighted words in its preset's highlight face."""
    return (spec.kinetic_grammar or spec.isolated_word_grammar or spec.script_word_grammar
            or spec.stressed_headline_grammar or spec.hush_grammar)


def supported_overrides(spec: CaptionTemplateSpec) -> frozenset[str]:
    """The controls this template can honour."""
    family = _family(spec)
    if family == "caption" and not _draws_highlight_face(spec):
        family = "caption_colour_highlights"
    return _SUPPORTED[family]


def check_overrides(spec: CaptionTemplateSpec, overrides: CaptionOverrides | None) -> None:
    """Raise ``ValueError`` for an unknown font or a control the template cannot honour."""
    if overrides is None:
        return
    for name in ("font", "highlight_font"):
        value = getattr(overrides, name)
        if value is not None and value not in OVERRIDE_FONTS:
            raise ValueError(f"Unknown {name.replace('_', ' ')} {value!r} (fonts: {', '.join(OVERRIDE_FONTS)})")
    unsupported = [name for name in overrides.requested() if name not in supported_overrides(spec)]
    if unsupported:
        allowed = ", ".join(c for c in ALL_CONTROLS if c in supported_overrides(spec)) or "none"
        raise ValueError(f"Template {spec.template_id!r} cannot override {', '.join(unsupported)} "
                         f"(it allows: {allowed})")


def _font_key(font_id: str | None) -> str | None:
    return None if font_id is None else OVERRIDE_FONTS[font_id][1]


def apply_overrides(spec: CaptionTemplateSpec, overrides: CaptionOverrides | None) -> CaptionTemplateSpec:
    """The template with the user's fonts, and card colours for card families, in place.

    Caption-line colours and the border are applied later, to the resolved
    style and the final words (``apply_border``, ``recolor_states``)."""
    if overrides is None or not overrides.requested():
        return spec
    check_overrides(spec, overrides)
    font, highlight = _font_key(overrides.font), _font_key(overrides.highlight_font)
    family, preset, card = _family(spec), spec.preset, spec.background_card
    if family == "caption":
        spec = replace(spec, preset=replace(preset, primary_font=font or preset.primary_font,
                                            hero_font=highlight or preset.hero_font))
        if spec.typing_reveal is not None and font:
            # Caret alternates two weights of one face; a chosen face replaces both.
            spec = replace(spec, typing_reveal=replace(spec.typing_reveal, bold_font_key=font))
        if spec.karaoke_pill is not None and overrides.highlight_color:
            # Spotlight's highlight is its pill; a chosen colour also replaces
            # the speaker and shot colours.
            spec = replace(spec, scene_accent=False, character_colors=False,
                           karaoke_pill=replace(spec.karaoke_pill, color=overrides.highlight_color))
        return spec
    if family == "card":
        return replace(spec, background_card=replace(
            card, font_key=font or card.font_key, text_color=overrides.text_color or card.text_color,
            card_color=overrides.highlight_color or card.card_color))
    if family == "lead_in":
        lead = replace(card.lead_in, font_key=font or card.lead_in.font_key,
                       color=overrides.text_color or card.lead_in.color)
        return replace(spec, background_card=replace(
            card, lead_in=lead, font_key=highlight or card.font_key,
            text_color=overrides.highlight_color or card.text_color,
            # A chosen colour stays as chosen: no re-tinting by the footage (Blaze's red).
            footage_tint=None if overrides.highlight_color else card.footage_tint))
    if family == "lockup":
        lead = replace(card.lead_in, font_key=font or card.lead_in.font_key,
                       color=overrides.text_color or card.lead_in.color)
        lock = card.lockup
        footage_tint, footage_lift = card.footage_tint, card.footage_lift
        if overrides.highlight_color:
            flat = ((0., overrides.highlight_color), (1., overrides.highlight_color))
            lock = replace(lock, fills=(flat,))
            footage_tint, footage_lift = None, ()  # the chosen colour stays as chosen, never re-tinted
        if highlight:
            lock = replace(lock, slant_font_key=None)  # the chosen font, slanted, not the template's italic
        return replace(spec, preset=replace(preset, primary_font=font or preset.primary_font,
                                            hero_font=font or preset.hero_font),
                       background_card=replace(card, lead_in=lead, lockup=lock, footage_tint=footage_tint, footage_lift=footage_lift,
                                               font_key=highlight or card.font_key))
    # Headline and blended families: the caption line is the preset's, the
    # punch-line or giant words the card's.
    return replace(spec, preset=replace(preset, primary_font=font or preset.primary_font,
                                        hero_font=font or preset.hero_font),
                   background_card=replace(card, font_key=highlight or card.font_key,
                                           text_color=overrides.highlight_color or card.text_color))


def apply_border(style: StyleConfig, overrides: CaptionOverrides | None) -> StyleConfig:
    """An outline of ``border_color`` on every word, BORDER_EM of the font size wide."""
    if overrides is None or overrides.border_color is None:
        return style
    return replace(style, outline_color=overrides.border_color, outline_alpha=255,
                   outline_width=max(style.outline_width, max(2, round(style.font_size * BORDER_EM))))


def recolor_states(states: list[SubtitleState], style: StyleConfig, spec: CaptionTemplateSpec,
                   overrides: CaptionOverrides | None) -> list[SubtitleState]:
    """Caption-line words in the user's text and highlight colours.

    A word counts as highlighted when the template gave it a colour other than
    its ordinary text colour, drew it in the template's highlight face (when
    that differs from the ordinary face), or drew it larger than ordinary text.
    Words on keyword cards keep their card colours (``apply_overrides``)."""
    if overrides is None or (overrides.text_color is None and overrides.highlight_color is None):
        return states
    if _family(spec) == "lockup":
        # Luxe's talk words are its only caption-line words: the text colour.
        if overrides.text_color is None:
            return states
        from magic_hour_subtitles.core.models import FontRole
        return [replace(state, rendered_words=[
            word if word.font_role is FontRole.HIGHLIGHT else replace(word, resolved_color=overrides.text_color)
            for word in state.rendered_words]) for state in states]
    if _family(spec) != "caption":
        return states
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    from magic_hour_subtitles.core.models import FontRole
    hero = FONT_REGISTRY[spec.preset.hero_font].path
    body = FONT_REGISTRY[spec.preset.primary_font].path
    result = []
    for state in states:
        effective = state.visual_style or style
        words = []
        for word in state.rendered_words:
            if word.font_role is FontRole.HIGHLIGHT:  # a keyword card's word
                words.append(word)
                continue
            color = (word.resolved_color or effective.font_color).upper()
            path = word.resolved_font_path
            highlighted = (color != effective.font_color.upper()
                           or (hero != body and path is not None and _same_path(path, hero))
                           or word.scale > 1.05)
            new = overrides.highlight_color if highlighted else overrides.text_color
            words.append(word if new is None else replace(word, resolved_color=new))
        result.append(replace(state, rendered_words=words))
    return result


def _same_path(a, b) -> bool:
    from pathlib import Path
    return Path(str(a)).resolve() == Path(str(b)).resolve()
