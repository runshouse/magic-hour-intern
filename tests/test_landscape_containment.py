"""Final Layer 4 containment, independent of candidate acceptance."""
from dataclasses import replace

import pytest

from magic_hour_subtitles._3_creative.planning.caption_analysis import analyze_captions
from magic_hour_subtitles._4_layout.constraints import LayoutConstraints
from magic_hour_subtitles._4_layout.geometry import Rect
from magic_hour_subtitles._4_layout.layout import LayoutEngine, resolve_visual_config
from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
from magic_hour_subtitles.core.models import Caption, LayoutConfig, Placement, PlacementPlan, StyleConfig, VideoInfo, Word
from magic_hour_subtitles.core.contracts import CaptionStyleMode


def make_engine(video, margin=0, constraints=None):
    style, layout = resolve_visual_config(
        video, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig(margin_x=margin, margin_y=0)
    )
    return LayoutEngine(video, style, layout, constraints=constraints)


def make_plan(text):
    return analyze_captions([Caption([
        Word(word, i * .3, (i + 1) * .3)
        for i, word in enumerate(text.split())
    ])])[0]


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("margin", [0, 48])
def test_landscape_side_ink_and_effects_fit_without_anchor_change(side, margin):
    video = VideoInfo(1886, 1060, 30, 10)
    engine = make_engine(video, margin)
    plan = make_plan("which doesn't exist anymore")
    width, height = engine.measure_dynamic_caption(plan)
    placement = Placement("middle-" + side, margin if side == "left" else video.width - margin - width,
                          450, width, height)
    raw = engine.measure_final_visual_bbox(plan, placement)
    assert raw[0] < margin if side == "left" else raw[2] > video.width - margin
    box = engine.measure_final_visual_bbox(plan, placement, contain=True)
    assert margin <= box[0] < box[2] <= video.width - margin
    assert 0 <= box[1] < box[3] <= video.height
    states = engine.build_dynamic_states([plan], [PlacementPlan(plan, placement)])
    coordinates = {}
    for state in states:
        for word in state.rendered_words:
            coordinates.setdefault(word.text, set()).add((word.x, word.y))
    assert all(len(xy) == 1 for xy in coordinates.values())
    # Render on a padded canvas so frame clipping cannot hide overflowing ink.
    pad = 100
    renderer = SubtitleRenderer(replace(video, width=video.width + 2 * pad,
                                        height=video.height + 2 * pad), engine.style)
    final = replace(states[-1], rendered_words=[
        replace(word, x=word.x + pad, y=word.y + pad)
        for word in states[-1].rendered_words
    ])
    ink = renderer.render(final).getchannel("A").getbbox()
    assert ink is not None
    assert pad + margin <= ink[0] < ink[2] <= pad + video.width - margin
    assert pad <= ink[1] < ink[3] <= pad + video.height
    assert placement.name == "middle-" + side
    # Proposal bounds remain raw: this fix must not alter Layer 3 acceptance.
    assert engine.measure_final_visual_bbox(plan, placement) == raw


def test_long_landscape_caption_wraps_and_honors_supplied_safe_area():
    video = VideoInfo(1886, 1060, 30, 20)
    constraints = LayoutConstraints(1886, 1060, Rect(100, 120, 1686, 800))
    engine = make_engine(video, 64, constraints)
    plan = make_plan("A long wide caption about uncomfortable repetitive thoughts and becoming more aware")
    width, height = engine.measure_dynamic_caption(plan)
    line_count = engine.dynamic_line_count(plan)
    assert line_count > 1
    placement = Placement("middle-right", video.width - width, 0, width, height)
    box = engine.measure_final_visual_bbox(plan, placement, contain=True)
    assert 100 <= box[0] < box[2] <= 1786
    assert 120 <= box[1] < box[3] <= 920
    engine.build_dynamic_states([plan], [PlacementPlan(plan, placement)])
    assert engine.dynamic_line_count(plan) == line_count


@pytest.mark.parametrize("anchor", ["bottom-center-safe", "middle-center-safe"])
def test_portrait_containment_preserves_existing_word_geometry(anchor):
    video = VideoInfo(720, 1280, 30, 10)
    engine = make_engine(video)
    plan = make_plan("Keep the portrait placement unchanged")
    width, height = engine.measure_dynamic_caption(plan)
    placement = Placement(anchor, (video.width - width) // 2, 700, width, height)
    original = engine._position_dynamic_caption(plan, placement)
    assert engine._contain_dynamic_caption(plan, original) == original
    assert engine.measure_final_visual_bbox(plan, placement, contain=True) == engine.measure_final_visual_bbox(plan, placement)



def test_final_measurement_fits_late_weight_and_keeps_caption_position_stable():
    from magic_hour_subtitles._4_layout.layout import approve_execution_geometry
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
    engine = make_engine(VideoInfo(1280, 720, 30, 4), 48)
    plan = make_plan("A wider weighted caption")
    states = engine.build_dynamic_states([plan])
    changed = [replace(state, rendered_words=[replace(word, x=word.x + 900,
        resolved_weight_boost=2) for word in state.rendered_words]) for state in states]
    approved, records = approve_execution_geometry(changed, [plan], engine.video, engine.style, engine.layout)
    assert records[0]["dx"] < 0
    coordinates = {}
    for state in approved:
        for word in state.rendered_words:
            bounds = measure_rendered_word_bounds(state.visual_style or engine.style, word)
            assert 48 <= bounds[0] < bounds[2] <= 1232
            coordinates.setdefault(word.raw_start, set()).add((word.x, word.y))
    assert all(len(points) == 1 for points in coordinates.values())
    assert [(state.start, state.end) for state in approved] == [(state.start, state.end) for state in states]


def _gate_case(text="I'm here, aren't you"):
    from types import SimpleNamespace
    video = VideoInfo(1280, 720, 30, 4)
    engine = make_engine(video, 48)
    plan = make_plan(text)
    states = engine.build_dynamic_states([plan])
    caption = SimpleNamespace(start=plan.caption.start, end=plan.caption.end, words=text.split(),
                              word_starts=tuple(w.start for w in plan.caption.words))
    return video, engine.style, states, [caption]


def test_the_quality_gate_passes_contained_captions_with_every_word_drawn():
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, captions = _gate_case()
    assert check_final_captions(states, captions, video, style) == {
        "outside_frame": [], "unshown_words": [], "undrawable_words": []}
    # Typographic apostrophes and punctuation in the drawn text still match the spoken words.
    curly = [replace(s, rendered_words=[replace(w, text=w.text.replace("'", "’").upper())
                                        for w in s.rendered_words]) for s in states]
    assert check_final_captions(curly, captions, video, style)["unshown_words"] == []


def test_the_quality_gate_reports_settled_text_off_frame_but_not_entrances():
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, captions = _gate_case()
    last = states[-1]
    shifted = replace(last, rendered_words=[replace(w, x=w.x + video.width) for w in last.rendered_words])
    assert check_final_captions(states[:-1] + [shifted], captions, video, style)["outside_frame"] == [
        round(last.start, 3)]
    entering = replace(shifted, rendered_words=[replace(w, opacity=.4) for w in shifted.rendered_words])
    assert check_final_captions(states[:-1] + [entering], captions, video, style)["outside_frame"] == []


def test_the_quality_gate_names_spoken_words_never_drawn():
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, captions = _gate_case()
    dropped = [replace(s, rendered_words=[w for w in s.rendered_words if w.text.strip(",") != "here"])
               for s in states]
    assert check_final_captions(dropped, captions, video, style)["unshown_words"] == [
        (round(captions[0].word_starts[1], 3), "here")]


def test_a_word_repeated_across_paged_states_counts_each_time_it_is_drawn():
    """Billboard pages "I think I mentioned but I" two words at a time: every "I" is shown."""
    from types import SimpleNamespace
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, _ = _gate_case("I think I mentioned")
    template = states[-1]
    pages = [replace(template, start=0., end=.55, rendered_words=[replace(w, text=t) for w, t in
                                                                zip(template.rendered_words, ("I", "think"))][:2]),
             replace(template, start=.6, end=1.2, rendered_words=[replace(w, text=t) for w, t in
                                                                 zip(template.rendered_words, ("I", "mentioned"))][:2])]
    caption = SimpleNamespace(start=0., end=1.2, words=("I", "think", "I", "mentioned"),
                              word_starts=(0., .3, .6, .9))
    assert check_final_captions(pages, [caption], video, style)["unshown_words"] == []
    assert check_final_captions(pages[:1], [caption], video, style)["unshown_words"] == [(.6, "i"), (.9, "mentioned")]


def test_the_quality_gate_names_drawn_words_the_font_has_no_glyphs_for():
    """A game clip's invented Russian captions rendered as boxes and passed the gate (2026-11-25)."""
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    video, style, states, captions = _gate_case()
    anton = str(FONT_REGISTRY["library_anton_anton_regular"].path)  # Latin only, no Cyrillic.
    boxed = [replace(s, rendered_words=[replace(w, text="Музыка" if w.text.strip(",") == "here" else w.text,
                                                resolved_font_path=anton)
                                        for w in s.rendered_words]) for s in states]
    first = next(s.start for s in boxed if any(w.text == "Музыка" and w.opacity > 0 for w in s.rendered_words))
    assert check_final_captions(boxed, captions, video, style)["undrawable_words"] == [
        (round(first, 3), "Музыка", "Музыка")]


def test_ransom_note_words_must_be_drawable_in_every_cut_out_face():
    from magic_hour_subtitles._3_creative.style.caption_style_presets import SWATCH_CUTOUTS
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, captions = _gate_case()
    cutouts = replace(style, cutout_letters=SWATCH_CUTOUTS)
    assert check_final_captions(states, captions, video, cutouts)["undrawable_words"] == []
    boxed = [replace(s, rendered_words=[replace(w, text="音楽") for w in s.rendered_words]) for s in states]
    assert [(text, missing) for _, text, missing in
            check_final_captions(boxed, captions, video, cutouts)["undrawable_words"]] == [("音楽", "音楽")]


def _too_wide(deferred):
    # One word wider than the frame, as an Overdrive-sized landscape word.
    video = VideoInfo(1886, 1060, 30, 10)
    style, layout = resolve_visual_config(
        video, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig(margin_x=0, margin_y=0))
    style = replace(style, font_size=style.font_size * 4)
    engine = LayoutEngine(video, style, layout, deferred_width_fit=deferred)
    plan = make_plan("PHOTOGRAPHER.")
    width, height = engine.measure_dynamic_caption(plan)
    assert width > video.width
    return video, engine, plan, Placement("center", round((video.width - width) / 2), 400, width, height)


def test_an_over_wide_landscape_caption_is_refused_unless_a_later_stage_fits_it():
    video, engine, plan, placement = _too_wide(deferred=False)
    with pytest.raises(ValueError, match="exceeds the available safe area"):
        engine.measure_final_visual_bbox(plan, placement, contain=True)


def test_deferred_width_fit_centres_an_over_wide_caption_for_the_card_stage():
    # Overdrive's keyword cards scale over-wide words into the frame after layout.
    video, engine, plan, placement = _too_wide(deferred=True)
    left, _, right, _ = engine.measure_final_visual_bbox(plan, placement, contain=True)
    assert abs((left + right) / 2 - video.width / 2) <= 1


def test_the_quality_gate_accepts_numbers_in_digits_and_words_hidden_by_design():
    from types import SimpleNamespace
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    video, style, states, _ = _gate_case("I sold two homes")
    digits = [replace(s, rendered_words=[replace(w, text="2" if w.text == "two" else w.text) for w in s.rendered_words
                                         if w.text != "homes"]) for s in states]
    caption = SimpleNamespace(start=0., end=2., words=("I", "sold", "two", "homes"), word_starts=(0., .1, .2, .3))
    assert check_final_captions(digits, [caption], video, style)["unshown_words"] == [(.3, "homes")]
    block = dict(start=.25, end=1., hides_talk=True)
    assert check_final_captions(digits, [caption], video, style, (block,))["unshown_words"] == []
    assert check_final_captions(digits, [caption], video, style, (dict(block, hides_talk=False),))["unshown_words"]


def test_a_caption_over_only_by_its_shadow_margin_is_fitted_not_refused():
    """Lines are wrapped by their letters; on square video the shadow's margin
    then put a full line 1 px over, and the whole render was refused."""
    from magic_hour_subtitles._4_layout.layout import approve_execution_geometry
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    video = VideoInfo(1080, 1080, 30, 4)
    plan = make_plan("A wide line")
    wide = make_engine(video, 64, LayoutConstraints(1080, 1080, Rect(0, 0, 1080, 1080)))
    width, height = wide.measure_dynamic_caption(plan)
    placement = Placement("middle", (1080 - width) // 2, 500, width, height)
    box = wide.measure_final_visual_bbox(plan, placement)
    ink = box[2] - box[0]
    for over, refused in ((1, False), (300, True)):
        area = Rect((1080 - ink + over) / 2, 0, ink - over, 1080)
        engine = make_engine(video, 64, LayoutConstraints(1080, 1080, area))
        positioned = wide._position_dynamic_caption(plan, placement)
        if refused:
            with pytest.raises(ValueError, match="envelope exceeds"):
                engine._contain_dynamic_caption(plan, positioned)
            continue
        words = [word for _, word in engine._contain_dynamic_caption(plan, positioned)]
        states = [replace(wide.build_dynamic_states([plan], [PlacementPlan(plan, placement)])[-1], rendered_words=words)]
        approved, records = approve_execution_geometry(states, [plan], video, wide.style,
                                                       replace(wide.layout, margin_x=round(area.x) + 1, margin_y=0))
        final = measure_rendered_state_bounds(wide.style, approved[0])
        assert records[0]["scale"] > .95 and final[0] >= area.x - 1 and final[2] <= area.x + area.width + 1
