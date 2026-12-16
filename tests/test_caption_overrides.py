"""User overrides on templates: fonts, colours and border (style.caption_overrides)."""

from dataclasses import replace

import pytest

from magic_hour_subtitles._3_creative.style.caption_overrides import (
    ALL_CONTROLS, BORDER_EM, OVERRIDE_FONTS, apply_border, apply_overrides, check_overrides, recolor_states,
    supported_overrides)
from magic_hour_subtitles._3_creative.style.template_registry import (
    MANUAL_TEMPLATE_IDS, TEMPLATE_CATALOG, resolve_production_template)
from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
from magic_hour_subtitles.core.models import (
    CaptionOverrides,
    FontRole,
    LayoutConfig,
    PipelineConfig,
    RenderedWord,
    StyleConfig,
    SubtitleState,
)
from magic_hour_subtitles.core.contracts import CaptionStyleMode


def test_every_override_font_is_bundled_and_licensed():
    for font_id, (label, key) in OVERRIDE_FONTS.items():
        font = FONT_REGISTRY[key]
        assert font.path.is_file(), font_id
        readme = next(font.path.parent.glob("README*"), None) or next(font.path.parent.parent.glob("README*"), None)
        assert readme is None or "LICENSE STATUS: PENDING" not in readme.read_text(encoding="utf8"), font_id
        assert label


@pytest.mark.parametrize("template_id, allowed", [
    ("redline_kinetic", set(ALL_CONTROLS)), ("ezra", set(ALL_CONTROLS)), ("glow_script", set(ALL_CONTROLS)),
    ("pastor", set(ALL_CONTROLS)),
    ("sara", set(ALL_CONTROLS) - {"highlight_font"}), ("caret", set(ALL_CONTROLS) - {"highlight_font"}),
    ("billboard", {"font", "text_color", "highlight_color"}),
    ("skyline", {"font", "highlight_font", "text_color", "highlight_color"}),
    ("horizon", {"font", "highlight_font", "text_color", "highlight_color"}),
    ("eclipse", {"font", "highlight_font", "highlight_color"}),
    ("overdrive", {"font", "highlight_font"}),
    ("swatch", set()),
])
def test_each_template_family_declares_what_it_honours(template_id, allowed):
    assert supported_overrides(TEMPLATE_CATALOG[template_id]) == allowed


def test_every_listed_template_has_a_declared_family():
    for template_id in MANUAL_TEMPLATE_IDS:
        supported_overrides(TEMPLATE_CATALOG[template_id])


def test_requests_fail_naming_what_the_template_allows():
    with pytest.raises(ValueError, match=r"cannot override border_color \(it allows: font, text_color, highlight_color\)"):
        check_overrides(TEMPLATE_CATALOG["billboard"], CaptionOverrides(border_color="#000000"))
    with pytest.raises(ValueError, match="Unknown font 'comic-sans'"):
        check_overrides(TEMPLATE_CATALOG["sara"], CaptionOverrides(font="comic-sans"))
    with pytest.raises(ValueError, match="#RRGGBB"):
        CaptionOverrides(text_color="red")
    assert CaptionOverrides(text_color="#ffe45c").text_color == "#FFE45C"


def test_no_overrides_leave_every_template_untouched():
    for template_id in MANUAL_TEMPLATE_IDS:
        spec = TEMPLATE_CATALOG[template_id]
        assert apply_overrides(spec, None) is spec
        assert apply_overrides(spec, CaptionOverrides()) is spec
        assert resolve_production_template(explicit_template=template_id).template == spec


def test_caption_line_fonts_replace_the_presets_body_and_highlight_faces():
    spec = apply_overrides(TEMPLATE_CATALOG["glow_script"], CaptionOverrides(font="montserrat", highlight_font="kalam"))
    assert spec.preset.primary_font == OVERRIDE_FONTS["montserrat"][1]
    assert spec.preset.hero_font == OVERRIDE_FONTS["kalam"][1]
    only_body = apply_overrides(TEMPLATE_CATALOG["glow_script"], CaptionOverrides(font="montserrat"))
    assert only_body.preset.hero_font == TEMPLATE_CATALOG["glow_script"].preset.hero_font


def test_a_chosen_face_replaces_both_of_carets_alternating_weights():
    caret = apply_overrides(TEMPLATE_CATALOG["caret"], CaptionOverrides(font="inter"))
    assert caret.typing_reveal.bold_font_key == caret.preset.primary_font == OVERRIDE_FONTS["inter"][1]
    with pytest.raises(ValueError, match="cannot override highlight_font"):
        check_overrides(TEMPLATE_CATALOG["caret"], CaptionOverrides(highlight_font="anton"))


def test_card_families_take_fonts_and_colours_on_their_card_styles():
    billboard = apply_overrides(TEMPLATE_CATALOG["billboard"],
                                CaptionOverrides(font="anton", text_color="#FFFFFF", highlight_color="#FF2D55"))
    card = billboard.background_card
    assert (card.font_key, card.text_color, card.card_color) == (OVERRIDE_FONTS["anton"][1], "#FFFFFF", "#FF2D55")
    skyline = apply_overrides(TEMPLATE_CATALOG["skyline"], CaptionOverrides(
        font="inter", highlight_font="bangers", text_color="#FFE45C", highlight_color="#00C2FF")).background_card
    assert (skyline.lead_in.font_key, skyline.lead_in.color) == (OVERRIDE_FONTS["inter"][1], "#FFE45C")
    assert (skyline.font_key, skyline.text_color) == (OVERRIDE_FONTS["bangers"][1], "#00C2FF")
    overdrive = apply_overrides(TEMPLATE_CATALOG["overdrive"], CaptionOverrides(font="anton", highlight_font="inter"))
    assert overdrive.preset.primary_font == OVERRIDE_FONTS["anton"][1]
    assert overdrive.background_card.font_key == OVERRIDE_FONTS["inter"][1]


def test_variant_and_overrides_combine_in_a_selection():
    selection = resolve_production_template(explicit_template="sara", overrides=CaptionOverrides(font="outfit"))
    assert selection.overrides.font == "outfit"
    assert selection.template.preset.primary_font == OVERRIDE_FONTS["outfit"][1]
    assert selection.template.version == TEMPLATE_CATALOG["sara"].version


def test_border_is_an_outline_measured_like_any_other():
    style = StyleConfig(font_size=100, outline_width=0)
    bordered = apply_border(style, CaptionOverrides(border_color="#000000"))
    assert (bordered.outline_color, bordered.outline_alpha) == ("#000000", 255)
    assert bordered.outline_width == round(100 * BORDER_EM)
    assert apply_border(style, CaptionOverrides(text_color="#FFFFFF")) is style


def _word(text, color=None, font=None, scale=1., role=FontRole.PRIMARY):
    return RenderedWord(text=text, x=0, y=0, resolved_color=color, resolved_font_path=font, scale=scale,
                        font_role=role)


def test_recolouring_keeps_the_templates_choice_of_highlighted_words():
    spec = TEMPLATE_CATALOG["glow_script"]
    hero = str(FONT_REGISTRY[spec.preset.hero_font].path)
    body = str(FONT_REGISTRY[spec.preset.primary_font].path)
    style = StyleConfig(font_color="#FFFFFF", highlight_color="#FFFFFF")
    state = SubtitleState([
        _word("plain", "#FFFFFF", body), _word("accent", "#FD060A", body), _word("script", "#FFFFFF", hero),
        _word("big", None, body, scale=1.4), _word("card", "#161616", body, role=FontRole.HIGHLIGHT)], 0., 1.)
    words = recolor_states([state], style, spec,
                           CaptionOverrides(text_color="#FFE45C", highlight_color="#00C2FF"))[0].rendered_words
    assert [w.resolved_color for w in words] == ["#FFE45C", "#00C2FF", "#00C2FF", "#00C2FF", "#161616"]
    only_text = recolor_states([state], style, spec, CaptionOverrides(text_color="#FFE45C"))[0].rendered_words
    assert [w.resolved_color for w in only_text][:2] == ["#FFE45C", "#FD060A"]


def test_recolouring_skips_card_families():
    state = SubtitleState([_word("x", "#FFFFFF")], 0., 1.)
    assert recolor_states([state], StyleConfig(), TEMPLATE_CATALOG["billboard"],
                          CaptionOverrides(text_color="#000000"))[0] is state


def test_pipeline_config_rejects_overrides_a_template_cannot_honour():
    base = dict(input_video="in.mp4", output_video="out.mp4", layout=LayoutConfig(),
                style=StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC))
    with pytest.raises(ValueError, match="cannot override font"):
        PipelineConfig(**base, caption_style_preset="swatch", caption_overrides=CaptionOverrides(font="inter"))
    with pytest.raises(ValueError, match="need a template"):
        PipelineConfig(**base, caption_overrides=CaptionOverrides(text_color="#FFFFFF"))
    config = PipelineConfig(**base, caption_style_preset="sara",
                            caption_overrides=CaptionOverrides(font="outfit", border_color="#000000"))
    assert config.caption_overrides.requested() == ("font", "border_color")


@pytest.mark.parametrize("template_id", ["blaze", "luxe"])
def test_a_chosen_highlight_colour_is_not_retinted_by_the_footage(template_id):
    """Both templates recolour their big words by the footage behind them;
    Blaze's re-tinting turned a chosen blue back into red."""
    spec = TEMPLATE_CATALOG[template_id]
    assert spec.background_card.footage_tint is not None
    card = apply_overrides(spec, CaptionOverrides(highlight_color="#00C2FF")).background_card
    assert card.footage_tint is None
    kept = apply_overrides(spec, CaptionOverrides(text_color="#FFE45C")).background_card
    assert kept.footage_tint == spec.background_card.footage_tint


@pytest.mark.parametrize("template_id, text, font", [
    ("skyline", "\u00c5ngstr\u00f6m", None), ("horizon", "It's", "montserrat"), ("horizon", "Why", "permanent-marker")])
def test_tall_letters_and_chosen_fonts_stay_inside_the_frame(template_id, text, font):
    """An accented capital or a chosen face rose a few pixels above the frame,
    and the final check then refused the whole render."""
    from magic_hour_subtitles._3_creative.style import keyword_card_treatments as cards
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    from magic_hour_subtitles.core.models import VideoInfo
    card = apply_overrides(TEMPLATE_CATALOG[template_id], CaptionOverrides(highlight_font=font)).background_card
    video, style = VideoInfo(720, 1280, 30., 4.), StyleConfig(font_size=60)
    choice = cards.CardChoice(0, text, 0., 2., onsets=(0.,))
    geometry = cards.fit_card(text, video, card, None, None)
    size = geometry.font_px
    raised = replace(geometry, baseline=round(size * .5), card=(geometry.card[0], 0, geometry.card[2], size))
    states, _ = cards._splice_cards([], [(choice, raised, False)], card, style, video, 30.)
    boxes = [measure_rendered_state_bounds(style, state) for state in states if state.rendered_words]
    assert boxes and all(box[1] >= 0 and box[3] <= video.height for box in boxes)
    words = [RenderedWord("in", 360, 640, resolved_font_path=cards.card_font_path(card))]
    assert cards._into_frame(words, style, video) == (0, 0)


@pytest.mark.parametrize("width, height", [(64, 64), (160, 284), (220, 392)])
def test_a_line_wider_than_a_very_small_video_shrinks_to_fit(width, height):
    """Skyline's glow has a least width, so on a tiny video a line whose
    letters fit was refused."""
    from magic_hour_subtitles._3_creative.style import keyword_card_treatments as cards
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    from magic_hour_subtitles.core.models import VideoInfo
    card = TEMPLATE_CATALOG["skyline"].background_card
    style = StyleConfig(font_size=60, shadow_blur=1)
    video = VideoInfo(width, height, 30., 4.)
    word = RenderedWord("celebrating", width // 2, height // 2, resolved_font_path=cards.card_font_path(card))

    def drawn(video):
        scale = cards._frame_scale([word], style, video)
        return scale, measure_rendered_state_bounds(
            style, SubtitleState(rendered_words=[cards._scaled(word, scale)], start=0., end=1.))

    scale, box = drawn(video)
    assert scale < 1 and box[2] - box[0] <= width and box[3] - box[1] <= height
    assert cards._frame_scale([word], style, VideoInfo(720, 1280, 30., 4.)) == 1.  # normal sizes: untouched
