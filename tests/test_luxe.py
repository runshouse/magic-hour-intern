"""Luxe (real-estate promo): lock-ups over one big gradient word; talk words one at a time."""
from __future__ import annotations

from dataclasses import replace

from types import SimpleNamespace

import numpy as np

from magic_hour_subtitles._3_creative.style import keyword_card_treatments as cards
from magic_hour_subtitles._3_creative.style.caption_style_presets import apply_caption_style_preset
from magic_hour_subtitles._3_creative.style.template_registry import (
    DRAFT_TEMPLATE_IDS, TEMPLATE_CATALOG, resolve_production_template)
from magic_hour_subtitles._4_layout.layout import resolve_visual_config
from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
from magic_hour_subtitles.core.contracts import CaptionStyleMode
from magic_hour_subtitles.core.models import (
    FaceDirectionEvidence, FrameAnalysis, LayoutConfig, RenderedWord, StyleConfig, SubtitleState, VideoInfo, Word)

PORTRAIT = VideoInfo(720, 1280, 30.0, 12.0)
LANDSCAPE = VideoInfo(1920, 1080, 30.0, 12.0)
SPEC = TEMPLATE_CATALOG["luxe"]
SENTENCE = "I put these two luxury properties under contract in just two weeks.".split()
# The opener's sentence, then one of talk words only.
TALK_AFTER = SENTENCE + "So it was a good time for us.".split()


def one_word_plans(texts, step=.3):
    return [SimpleNamespace(caption=SimpleNamespace(words=[Word(t, i * step, i * step + step - .05)],
                                                    start=i * step, end=i * step + step - .05))
            for i, t in enumerate(texts)]


def one_word_states(texts, step=.3):
    return [SubtitleState([RenderedWord(t, 360, 700)], i * step, i * step + step - .05)
            for i, t in enumerate(texts)]


def style_for(video=PORTRAIT):
    style, _ = resolve_visual_config(video, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
    return apply_caption_style_preset(style, SPEC.preset)


def plan(texts, video=PORTRAIT, step=.3):
    return cards.plan_keyword_cards(one_word_states(texts, step), one_word_plans(texts, step), video, [],
                                    style_for(video), cards.LUXE)


def test_is_a_draft_template_with_one_word_blocks():
    assert "luxe" in DRAFT_TEMPLATE_IDS
    assert resolve_production_template(explicit_template="luxe").template is SPEC
    assert SPEC.background_card is cards.LUXE and SPEC.max_block_words == 1


def test_a_number_joins_the_big_word_and_the_words_before_it_go_small():
    assert cards._lockup_split(SENTENCE, cards.LUXE_FUNCTION_WORDS) == (3, 2)  # "I put these" + "two luxury"
    assert cards._lockup_split("and here's exactly how".split(), cards.LUXE_FUNCTION_WORDS) == (2, 1)
    assert cards._lockup_split("over 5 million people".split(), cards.LUXE_FUNCTION_WORDS) == (1, 2)


def test_function_words_and_short_words_never_score():
    word = Word("under", 0., .5)
    assert cards.lockup_score(word, .2, cards.LUXE_FUNCTION_WORDS) == 0.
    assert cards.lockup_score(Word("the", 0., .5), .2, cards.LUXE_FUNCTION_WORDS) == 0.
    assert cards.lockup_score(Word("5", 0., .2), .2, cards.LUXE_FUNCTION_WORDS) == 2.
    assert cards.lockup_score(Word("photography,", 0., .2), .2, cards.LUXE_FUNCTION_WORDS) == 2.


def test_a_picked_phrase_becomes_one_lock_up_and_the_rest_stay_talk_words():
    states, compositor, records = plan(SENTENCE)
    # The second number phrase stacks under the first, as the reference's
    # "every single month" under "5 million".
    assert [(r["text"], r["lead"]) for r in records] == [("luxury", "I put these 2"), ("two weeks", "in just")]
    talk = [w.text for s in states for w in s.rendered_words if w.resolved_font_path is None]
    talk = [t for i, t in enumerate(talk) if i == 0 or talk[i - 1] != t]  # states split at card frames
    assert talk == []  # the opener holds over its sentence; no talk word under it
    assert all(len([w for w in s.rendered_words if w.resolved_font_path is None]) <= 1 for s in states)
    # Followed by talk words, the lock-up holds over them in the head lane.
    assert records[0]["end"] >= one_word_plans(SENTENCE)[SENTENCE.index("contract")].caption.end
    assert compositor["headline_blocks"][0].get("layered_words")


def test_big_words_carry_the_gradient_and_small_words_stay_white():
    states, _, _ = plan(SENTENCE)
    words = [w for s in states for w in s.rendered_words if w.resolved_font_path is not None]
    big = [w for w in words if w.text == "luxury"]
    small = [w for w in words if w.text in ("I", "put", "these")]
    assert big and all(w.fill_gradient == cards.LUXE_GOLD for w in big)
    assert all(w.fill_gradient == cards.LUXE_WHITE for w in words if w.text == "weeks.")  # stacked: white
    assert small and all(w.fill_gradient is None and w.resolved_color == "#FFFFFF" for w in small)


def test_lock_ups_alternate_gold_and_magenta():
    texts = ("We sell beautiful homes. " * 1 + "Nobody expected incredible results. "
             + "Everyone wanted gorgeous kitchens.").split()
    _, _, records = plan(texts, step=.5)
    states, _, _ = plan(texts, step=.5)
    fills = []
    for state in states:
        for word in state.rendered_words:
            if word.fill_gradient is not None and word.fill_gradient not in fills:
                fills.append(word.fill_gradient)
    assert len(records) >= 2 and fills[:2] == [cards.LUXE_GOLD, cards.LUXE_MAGENTA]


def test_talk_words_without_a_face_sit_centred_on_the_fallback_line():
    states, _, _ = plan(TALK_AFTER)
    talk = [w for s in states for w in s.rendered_words if w.resolved_font_path is None]
    assert {w.x for w in talk} == {PORTRAIT.width // 2}
    assert {w.y for w in talk} == {round(cards.LUXE.lockup.talk.fallback_baseline_ratio * PORTRAIT.height)}


def test_talk_words_scale_with_the_face():
    style = style_for()
    state = SubtitleState([RenderedWord("content", 360, 700)], 0., 1.)
    small_face = [(0., (.30, .34))]
    big_face = [(0., (.30, .42))]
    talk = cards.LUXE.lockup.talk
    near = cards._place_talk_word(state, style, PORTRAIT, big_face, talk).rendered_words[0]
    far = cards._place_talk_word(state, style, PORTRAIT, small_face, talk).rendered_words[0]
    assert near.scale > far.scale
    assert near.y > .42 * PORTRAIT.height  # below the chin


def test_lock_ups_stay_inside_the_frame():
    for video in (PORTRAIT, LANDSCAPE):
        for text, lead, head in (("photography", ("professional",), False), ("luxury", ("comment",), True)):
            choice = cards.CardChoice(0, text, 0., 1., (0.,), tuple((t, 0.) for t in lead),
                                      enter_from="head" if head else "chest")
            for face in (None, (.02, .08), (.4, .5)):
                geometry = cards._lockup_geometry(choice, video, cards.LUXE, face)
                x0, y0, x1, y1 = geometry.card
                assert 0 <= x0 < x1 <= video.width and 0 <= y0 < y1 <= video.height
                assert x1 - x0 <= cards.LUXE.lockup.max_width_ratio * video.width + 2


def test_words_slide_in_from_the_left_settle_and_smear_out_right():
    choice = cards.CardChoice(0, "buyers", 0., 2., (0.,), (("the right", 0.),), enter_from="chest")
    geometry = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, None)
    segments = cards._slide_frames(choice, geometry, 30., cards.LUXE, PORTRAIT)
    first = segments[0][3][0][1]
    settled = next(s[3][0][1] for s in segments if s[0] >= .5)
    last = segments[-1][3][0][1]
    assert first.dx < -.25 * PORTRAIT.width and first.motion_blur > 0 and first.blur > 0
    assert abs(settled.dx) < .02 * PORTRAIT.width and settled.blur < .5
    assert last.dx > .2 * PORTRAIT.width and last.motion_blur > 10


def test_small_words_enter_one_by_one_without_crossing_each_other():
    """"and he passed": each word as spoken, the later ones only across their gap."""
    choice = cards.CardChoice(0, "away", 0., 2., (.6,), (("And", 0.), ("he", .2), ("passed", .35)),
                              enter_from="chest")
    geometry = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, None)
    segments = cards._slide_frames(choice, geometry, 30., cards.LUXE, PORTRAIT)
    shown_at = {index: min(a for a, _, _, shown in segments if index in shown) for index in (1, 2, 3)}
    assert shown_at[1] == 0. and abs(shown_at[2] - .2) < 1e-6 and abs(shown_at[3] - .35) < 1e-6
    px = geometry.lead_slots[1][2]
    gap = cards.LUXE.lead_in.word_space_em * px
    for index in (2, 3):  # "he" and "passed" never further left than their gap
        assert min(shown[index][1].dx for _, _, _, shown in segments if index in shown) >= -gap - 1
    first = min(shown[1][1].dx for _, _, _, shown in segments if 1 in shown)
    assert first < -.1 * PORTRAIT.width  # the first small word slides in its full path


def test_gradient_fill_runs_left_to_right_across_the_ink():
    renderer = SubtitleRenderer(PORTRAIT, style_for())
    word = RenderedWord("WWWWWW", 360, 640, resolved_color="#EB00B8", resolved_font_path=cards.card_font_path(cards.LUXE),
                        fill_gradient=((0., "#EB00B8"), (1., "#F25FCA")))
    layer, _ = renderer.render_headline_layers(SubtitleState([word], 0., 1.), (0,), card_indices=(0,),
                                               layered_cards=True)
    ink = np.asarray(layer)
    solid = ink[..., 3] == 255
    cols = np.flatnonzero(solid.any(axis=0))
    left = ink[:, cols[0]:cols[0] + 10][solid[:, cols[0]:cols[0] + 10]]
    right = ink[:, cols[-1] - 10:cols[-1]][solid[:, cols[-1] - 10:cols[-1]]]
    assert left[:, 1].mean() < 15 and right[:, 1].mean() > 80  # green rises: magenta to pink


def test_luxe_magenta_is_one_colour_like_the_reference():
    assert cards.LUXE_MAGENTA == ((0., "#EB00B8"), (1., "#EB00B8"))  # a pink rise read pink against it


def test_gold_turns_lemon_over_dark_footage_and_orange_over_bright():
    from PIL import Image
    from magic_hour_subtitles._5_render.compositor import _tint_by_footage
    image = np.zeros((1, 2, 4), np.uint8)
    image[0, :] = (253, 199, 1, 255)  # LUXE_GOLD
    footage = np.zeros((1, 2, 3), np.uint8)
    footage[0, 1] = 230  # dark on the left, bright on the right
    keys = [(0., 1., cards.LUXE.text_color, cards.LUXE.footage_tint)]
    out = np.array(_tint_by_footage(Image.fromarray(image, "RGBA"), footage, keys))
    assert out[0, 0, 1] >= 238 and out[0, 1, 1] <= 175  # the reference's lemon and orange-gold
    assert cards.LUXE_GOLD == ((0., cards.LUXE.text_color), (1., cards.LUXE.text_color))  # one colour, tinted


def test_overrides_reach_talk_words_small_words_and_big_words():
    import pytest
    from magic_hour_subtitles._3_creative.style import caption_overrides as co
    from magic_hour_subtitles.core.models import CaptionOverrides
    assert co.supported_overrides(SPEC) == {"font", "highlight_font", "text_color", "highlight_color"}
    with pytest.raises(ValueError):
        co.check_overrides(SPEC, CaptionOverrides(border_color="#000000"))
    spec = co.apply_overrides(SPEC, CaptionOverrides(font="inter", highlight_font="montserrat",
                                                     text_color="#111111", highlight_color="#22AA22"))
    card = spec.background_card
    assert spec.preset.primary_font == card.lead_in.font_key == co.OVERRIDE_FONTS["inter"][1]
    assert card.font_key == co.OVERRIDE_FONTS["montserrat"][1] and card.lead_in.color == "#111111"
    assert card.lockup.fills == (((0., "#22AA22"), (1., "#22AA22")),)
    assert card.footage_tint is None and co.apply_overrides(SPEC, CaptionOverrides(text_color="#111111")).background_card.footage_tint == cards.LUXE.footage_tint
    assert card.lockup.second_fill == cards.LUXE_WHITE
    states, _, _ = plan(TALK_AFTER)
    recoloured = co.recolor_states(states, style_for(), spec, CaptionOverrides(text_color="#111111"))
    talk = [w for s in recoloured for w in s.rendered_words if w.resolved_font_path is None]
    lockup = [w for s in recoloured for w in s.rendered_words if w.resolved_font_path is not None]
    assert talk and all(w.resolved_color == "#111111" for w in talk)
    assert all(w.resolved_color != "#111111" for w in lockup)  # the card's own colours


def test_a_close_up_keeps_lock_ups_after_the_opener_in_front_of_the_person():
    """A close-up's head would hide a head-lane word: the chest lane instead
    (only the video's opener stands behind the head in any shot)."""
    def analyses(face_height):
        return [SimpleNamespace(timestamp=t / 10, scene_cut=t == 0,
                                face_directions=[SimpleNamespace(box=(.42, .16, .58, .16 + face_height),
                                                                 confidence=.9)]) for t in range(40)]
    texts, step = "Hello there friends.".split() + ["..."] * 3 + SENTENCE, .3  # a pause, then the sentence
    for face, lane in ((.07, "head"), (.15, "chest")):
        choices = cards.pick_lockups(one_word_plans(texts, step), one_word_states(texts, step), cards.LUXE,
                                     analyses(face))
        assert choices[0].enter_from == "head" and choices[1].enter_from == lane


def test_the_entrance_smear_lasts_two_frames_and_the_word_slides_on_crisp():
    """The reference smears a word on its first two frames only; ours stayed
    see-through for the whole 0.3 s slide (the mic read as in front of it)."""
    choice = cards.CardChoice(0, "buyers", 0., 2., (0.,), (), enter_from="chest")
    geometry = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, None)
    segments = cards._slide_frames(choice, geometry, 30., cards.LUXE, PORTRAIT)
    entering = [(s[0], s[3][0][1]) for s in segments if s[0] < .3]
    assert all(t.motion_blur > 0 for a, t in entering if a < .05)
    assert all(t.motion_blur == 0 for a, t in entering if a >= .05)
    assert any(abs(t.dx) > .02 * PORTRAIT.width for a, t in entering if a >= .05)  # still sliding


def test_the_entrance_blur_clears_gradually_not_in_one_jump():
    """A 2-frame blur jumped from a dark see-through smear to full colour
    (Rahul: the pink and gold words flickered dark coming in); the
    reference firms up over about 5 frames."""
    choice = cards.CardChoice(0, "buyers", 0., 2., (0.,), (), enter_from="chest")
    geometry = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, None)
    frame = 1 / 24
    segments = cards._slide_frames(choice, geometry, 24., cards.LUXE, PORTRAIT)
    blur = [next(s[3][0][1].blur for s in segments if s[0] <= k * frame + 1e-6 < s[1]) for k in range(6)]
    assert all(a > b for a, b in zip(blur, blur[1:4]))  # falling every frame
    assert blur[2] > .25 * blur[0] and blur[4] < .15 * blur[0]  # still soft on frame 3, crisp by frame 5


def test_a_short_big_word_never_goes_behind_the_head():
    """The head hides a few middle letters: fine for "luxury", not for "2027"."""
    analyses = [SimpleNamespace(timestamp=t / 10, scene_cut=t == 0,
                                face_directions=[SimpleNamespace(box=(.46, .16, .54, .23), confidence=.9)])
                for t in range(40)]
    lock = cards.LUXE.lockup
    choices = cards.pick_lockups(one_word_plans(SENTENCE, .3), one_word_states(SENTENCE, .3), cards.LUXE, analyses)
    assert choices[0].enter_from == "head"
    short = replace(cards.LUXE, lockup=replace(lock, head_lane_min_letters=99))
    choices = cards.pick_lockups(one_word_plans(SENTENCE, .3), one_word_states(SENTENCE, .3), short, analyses)
    assert choices[0].enter_from == "chest"


def test_the_video_opens_behind_the_head_even_in_a_close_up_with_no_talk_word_under_it():
    texts = "It was the Tuesday of Baku. I had a race.".split()
    close = [SimpleNamespace(timestamp=t / 10, scene_cut=t == 0,
                             face_directions=[SimpleNamespace(box=(.3, .1, .7, .45), confidence=.9)])
             for t in range(40)]
    choices = cards.pick_lockups(one_word_plans(texts), one_word_states(texts), cards.LUXE, close)
    assert (choices[0].text, choices[0].enter_from, choices[0].start) == ("Tuesday", "head", 0.)
    assert [t for t, _ in choices[0].lead] == ["It", "was", "the", "Baku"]  # "Baku" the accent
    states, _, records = plan(texts)
    opener = records[0]
    talk = [s for s in states if any(w.resolved_font_path is None for w in s.rendered_words)]
    assert all(s.start >= opener["end"] - 1e-6 for s in talk)  # plain words start after it


def test_big_and_small_words_are_solid_as_the_reference():
    states, _, _ = plan(SENTENCE)
    words = [w for s in states for w in s.rendered_words if w.resolved_font_path is not None]
    assert {w.opacity for w in words if w.fill_gradient is not None} <= {1.}
    assert all(w.opacity == 1. for w in words if w.fill_gradient is None and w.text in ("I", "put", "these"))


def test_a_close_up_opener_stands_on_the_head():
    choice = cards.CardChoice(0, "Tuesday", 0., 2., onsets=(0.,), lead=(("It", 0.), ("was", 0.)),
                              enter_from="head")
    far = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.16, .22), .15)
    close = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.16, .53), .13)
    assert close.font_px == far.font_px  # the big words' measured size, not enlarged
    # Its ink stands on the head: only the lowest quarter of an x-height behind it.
    assert .13 * PORTRAIT.height < close.baseline <= .13 * PORTRAIT.height + .3 * close.font_px
    assert close.card[1] >= cards.ABOVE_HEAD_TOP_RATIO * PORTRAIT.height - 1


def test_the_opener_has_both_colours_as_the_reference():
    """"I put these" white, "2" magenta beside them, "luxury" gold under them."""
    texts = "I put these two luxury properties under contract".split()
    first = cards.pick_lockups(one_word_plans(texts), one_word_states(texts), cards.LUXE, [])[0]
    assert ([t for t, _ in first.lead], first.text) == (["I", "put", "these", "2"], "luxury")
    assert (first.fill, first.accent_fill) == (cards.LUXE_GOLD, cards.LUXE_MAGENTA)
    states, _, _ = plan(texts)
    two = [w for s in states for w in s.rendered_words if w.text == "2"]
    assert two and all(w.fill_gradient == cards.LUXE_MAGENTA and w.opacity == 1. for w in two)
    # With no number, the sentence's last key word is the accent ("Baku"), not a lock-up of its own.
    texts = "It was on the Tuesday of Baku.".split()
    face = [SimpleNamespace(timestamp=0., scene_cut=True,
                            face_directions=[SimpleNamespace(box=(.42, .16, .58, .31), confidence=.9)])]
    choices = cards.pick_lockups(one_word_plans(texts), one_word_states(texts), cards.LUXE, face)
    assert [t for t, _ in choices[0].lead][-1] == "Baku" and "Baku" not in [c.text for c in choices]


def test_white_words_have_no_shadow_and_held_lock_ups_stay_still():
    assert style_for().shadow_alpha == 0
    states, _, _ = plan(SENTENCE)
    held = [w.transform for s in states if .9 < s.start < 1.2 for w in s.rendered_words if w.text == "I" and w.transform]
    assert held and {(t.dx, t.dy, t.scale) for t in held} == {(0., 0., 1.)}


def test_the_opener_stacks_its_small_words_on_two_lines_beside_the_accent():
    """The reference's "I put" / "these" beside a magenta "2", over "luxury"."""
    choice = cards.CardChoice(0, "luxury", 0., 2., onsets=(0.,),
                              lead=(("I", 0.), ("put", 0.), ("these", 0.), ("2", 0.)), enter_from="head",
                              fill=cards.LUXE_GOLD, accent_fill=cards.LUXE_MAGENTA)
    g = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.3, .36), .29)
    (i, xi, pi), (put, xp, _), (these, xt, _), (two, x2, p2) = g.lead_slots
    assert g.lead_rises[:3] == (g.lead_rises[0], g.lead_rises[0], 0) and g.lead_rises[0] > 0  # "I put" above "these"
    assert g.lead_rises[3] == 0 and p2 == round(g.font_px * cards.LUXE.lockup.accent_size_share)  # on the lower line
    assert x2 > max(xi, xp, xt)  # beside them, on the right


def test_magenta_lifts_toward_pink_over_dark_footage_and_gold_stays():
    from PIL import Image
    from magic_hour_subtitles._5_render.compositor import _lift_by_footage
    image = np.zeros((2, 2, 4), np.uint8)
    image[0, :] = (235, 0, 184, 255)  # the reference's magenta
    image[1, :] = (247, 192, 10, 255)  # gold
    footage = np.zeros((2, 2, 3), np.uint8)
    footage[:, 1] = 255  # dark on the left, bright on the right
    keys = [(0., 1., *cards.LUXE.footage_lift[0])]
    out = np.array(_lift_by_footage(Image.fromarray(image, "RGBA"), footage, keys))
    # Pale pink over dark, magenta over white, as measured: (252, 155, 250), (247, 34, 199).
    assert out[0, 0, 1] > 145 and out[0, 0, 2] > 240 and 5 < out[0, 1, 1] < 25 and 185 < out[0, 1, 2] < 200
    assert (out[1] == image[1]).all()  # gold untouched


def test_the_opener_leans_and_big_words_carry_the_reference_weight():
    from magic_hour_subtitles._5_render.renderer import apply_word_transform
    from magic_hour_subtitles.core.models import WordTransform
    layer = np.zeros((60, 60, 4), np.uint8)
    layer[10:50, 28:32] = 255  # an upright stroke
    leaned = apply_word_transform(layer, WordTransform(skew=10.))
    ys, xs = np.nonzero(leaned[..., 3] > 128)
    assert xs[ys < 20].mean() > xs[ys > 40].mean() + 4  # its top leans right
    texts = "I put these two luxury properties under contract".split()
    choices = cards.pick_lockups(one_word_plans(texts), one_word_states(texts), cards.LUXE, [])
    assert choices[0].slant == 10. and all(c.slant == 0. for c in choices[1:])
    assert cards.LUXE.weight_boost_em == 0. and cards.LUXE.tracking_em == -.05  # measured on the reference


def test_big_words_drop_commas_and_full_stops_but_keep_exclamations():
    texts = "and here's exactly how I did it, so they might miss it! Then photography,".split()
    choices = cards.pick_lockups(one_word_plans(texts), one_word_states(texts), cards.LUXE, [])
    bigs = [c.text for c in choices]
    assert not any(t.endswith((",", ".")) for t in bigs)
    assert all(t.rstrip(",.") == t for t in bigs)


def test_the_opener_its_word_again_and_lone_adverbs_lean():
    assert cards._leans("exactly") and cards._leans("Exactly") and cards._leans("fast")
    assert cards._leans("“luxury”", "luxury") and not cards._leans("luxury")  # the closing "luxury"
    for upright in ("photography", "lifestyle", "home", "demand", "offers", "only", "really fast"):
        assert not cards._leans(upright, "luxury")


def test_the_opener_stack_sits_on_the_big_word_as_measured():
    choice = cards.CardChoice(0, "luxury", 0., 2., onsets=(0.,),
                              lead=(("I", 0.), ("put", 0.), ("these", 0.), ("2", 0.)), enter_from="head",
                              fill=cards.LUXE_GOLD, accent_fill=cards.LUXE_MAGENTA)
    g = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.3, .36), .29)
    lock = cards.LUXE.lockup
    assert g.lead_slots[0][2] == max(8, round(g.font_px * lock.lead_size_share))
    assert g.lead_slots[-1][2] == round(g.font_px * lock.accent_size_share)
    assert g.lead_baseline < g.baseline  # the lower line stands on the big word's x-height top
    assert lock.lead_size_share == .62


def test_white_words_are_plain_without_shadow_glow_haze_or_stroke():
    from magic_hour_subtitles._3_creative.style.caption_style_presets import (
        CAPTION_STYLE_PRESETS, CaptionStylePresetName)
    preset = CAPTION_STYLE_PRESETS[CaptionStylePresetName.LUXE]
    assert preset.authored_readability and preset.no_edge_stroke  # no adaptive shadow, stroke or backing
    assert (preset.shadow_alpha, preset.glow_enabled, preset.haze_alpha) == (0, False, 0)
    from magic_hour_subtitles._3_creative.style.caption_style_presets import apply_caption_style_preset
    style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
    assert style.black_glow_enabled  # the default a preset must switch off
    style = apply_caption_style_preset(style, preset)
    assert not (style.black_glow_enabled or style.white_glow_enabled or style.optical_core_glow_enabled)
    assert preset.primary_font == "library_inter_static_inter_28pt_mediumitalic"  # the reference's weight: Regular read light
    assert preset.primary_tracking_em == .025


def test_small_words_keep_a_visible_gap():
    """0.22 em ran "was in Formula" together; the reference's gaps are 0.4-0.74 x-heights."""
    choice = cards.CardChoice(0, "Two", 0., 2., onsets=(0.,), lead=(("I", 0.), ("was", 0.), ("in", 0.),
                                                                    ("Formula", 0.)), enter_from="chest")
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    g = cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.3, .36), .29)
    path = str(FONT_REGISTRY[cards.LUXE.lead_in.font_key].path)
    (_, was, px), (_, into, _) = g.lead_slots[1], g.lead_slots[2]
    a, b = (measure_text(path, px, t, cards.LUXE.tracking_em).bbox for t in ("was", "in"))
    gap = (into - (b[2] - b[0]) / 2) - (was + (a[2] - a[0]) / 2)  # ink to ink, the words centred on their slots
    x_height = measure_text(path, px, "x", 0.).bbox
    assert gap > .5 * (x_height[3] - x_height[1])


def test_lockups_come_in_in_spoken_order():
    """Small words one by one as spoken (Rahul: "and he passed" arriving
    together was wrong), the big word as it is said."""
    texts = ("It was on the Tuesday of Baku. I was in Formula Two at the time and he passed away "
             "on the Tuesday. I had to get to the race.").split()
    states = one_word_states(texts)
    choices = cards.pick_lockups(one_word_plans(texts), states, cards.LUXE, [])
    assert len(choices) >= 2
    lock = cards.LUXE.lockup
    first = choices[0]  # the opener builds piece by piece, in spoken order
    assert first.start in {t for _, t in first.lead}
    for choice in choices[1:]:
        times = [t for _, t in choice.lead]
        assert times[0] == choice.start and times == sorted(times) and len(set(times)) == len(times)
        spoken = min(s.start for s in states if s.start >= choice.start - 1e-6 and s.rendered_words[0].text.strip(".") == choice.text.split()[0].strip("."))
        onset = min(choice.onsets)
        assert onset >= choice.start + lock.big_after_seconds - 1e-6 if choice.lead else onset == choice.start
        assert onset <= max(spoken, choice.start + lock.big_after_seconds) + 1e-6


def test_the_opener_builds_piece_by_piece_as_spoken():
    """The reference's "I put" 0.03 s, "these" 0.20, "2" 0.33, "luxury" 0.53."""
    texts = "It was on the Tuesday of Baku. I was in Formula Two at the time.".split()
    states = one_word_states(texts)
    choices = cards.pick_lockups(one_word_plans(texts), states, cards.LUXE, [])
    opener, lock = choices[0], cards.LUXE.lockup
    spoken = {}
    for state in states:
        spoken.setdefault(state.rendered_words[0].text.strip("."), state.start)
    lead = dict(opener.lead)
    assert lead["It"] == opener.start
    for word in ("was", "on", "the"):  # word by word, as spoken
        assert lead[word] == max(opener.start, spoken[word] - lock.small_early_seconds)
    assert lead["It"] < lead["was"] < lead["on"] < lead["the"]
    if opener.accent_fill:
        accent = opener.lead[-1]
        assert abs(accent[1] - max(opener.start, min(spoken[accent[0]] - lock.early_seconds,
                                                    opener.end - lock.hold_seconds))) < 1e-6
    assert opener.onsets[0] > opener.start


def test_slanted_big_words_use_the_true_black_italic_unskewed():
    from dataclasses import replace as swap
    upright = cards.CardChoice(0, "luxury", 0., 1., (0.,), fill=cards.LUXE_GOLD)
    slanted = swap(upright, slant=cards.LUXE.lockup.slant_deg)
    path, skew = cards._big_font(slanted, cards.LUXE)
    assert path.endswith("HelveticaNowDisplay-BlackIta.ttf") and skew == 0.
    assert cards._big_font(upright, cards.LUXE) == (cards.card_font_path(cards.LUXE), 0.)
    plain = swap(cards.LUXE, lockup=swap(cards.LUXE.lockup, slant_font_key=None))
    assert cards._big_font(slanted, plain) == (cards.card_font_path(cards.LUXE), cards.LUXE.lockup.slant_deg)


def test_short_talk_words_hold_longer_but_never_fall_behind():
    from magic_hour_subtitles._3_creative.style.keyword_card_treatments import _hold_talk_words
    states = one_word_states(["I", "had", "a", "Formula"])
    states = [replace(s, start=t, end=t + d) for s, (t, d) in zip(states, ((0., .04), (.04, .3), (.34, .04), (.38, .5)))]
    gap = replace(states[0], rendered_words=[], start=.88, end=1.5)
    held = _hold_talk_words(states + [gap], .17)
    assert all(s.end - s.start >= .125 - 1e-9 for s in held if s.rendered_words)  # 3 frames at 24 fps at least
    assert all(h.start - o.start <= .1 + 1e-9 for h, o in zip(held, states))  # never more than 0.1 s late
    assert all(a.end <= b.start + 1e-9 for a, b in zip(held, held[1:]))
    assert held[-1].end == 1.5 and held[-1].start >= .88  # the pause takes up the delay


def test_held_talk_words_never_spill_into_a_lockup():
    """Fast words before a lock-up share their time; none runs on under it."""
    from magic_hour_subtitles._3_creative.style.keyword_card_treatments import _hold_talk_words
    states = one_word_states(["that", "gave", "me"])
    states = [replace(s, start=t, end=t + .05) for s, t in zip(states, (0., .05, .1))]
    lockup = replace(states[0], rendered_words=[], start=.15, end=1.)
    held = _hold_talk_words(states + [lockup], .17, [(.15, 1.)])
    assert all(s.end <= .15 + 1e-9 for s in held if s.rendered_words)
    assert held[-1] == lockup and all(a.end <= b.start + 1e-9 for a, b in zip(held, held[1:]))
    assert [s.rendered_words[0].text for s in held[:3]] == ["that", "gave", "me"]  # none squeezed out


def test_without_a_face_no_lock_up_holds_over_other_words():
    """With no face a lock-up sits on the talk words' own line: it was held
    behind the person as in a far shot, and "can" was drawn inside "million"."""
    texts = "Hello there everyone. We made over 5 million that you can have with us for so long.".split()
    states, _, records = plan(texts)
    assert [r["mode"] for r in records][1:] == ["FOREGROUND"] * (len(records) - 1)
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(records, records[1:]))
    for state in states:
        kinds = {w.resolved_font_path is None for w in state.rendered_words}
        assert len(kinds) < 2 or state.end - state.start < .002


def test_the_opener_leaves_before_the_next_sentence_and_the_gate_knows_what_it_hides():
    """Its hold hid the next sentence's first words ("I had"); the words of its
    own sentence are left out by design, and "two" is drawn as "2"."""
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    for texts in ("Hello everyone. I had to get to the race.".split(), TALK_AFTER):
        states, compositor, records = plan(texts, step=.2)
        sentence_end = next(i for i, t in enumerate(texts) if t.endswith("."))
        assert records[0]["end"] <= (sentence_end + 1) * .2 + 1e-6
        blocks = compositor["headline_blocks"]
        assert [bool(b.get("hides_talk")) for b in blocks] == [True] + [False] * (len(blocks) - 1)
        captions = [SimpleNamespace(words=[t], word_starts=[i * .2], start=i * .2, end=i * .2 + .15)
                    for i, t in enumerate(texts)]
        checks = check_final_captions(states, captions, PORTRAIT, style_for(), blocks)
        assert checks["unshown_words"] == []


def test_footage_colours_are_applied_with_no_lock_up_behind_the_person(tmp_path, monkeypatch):
    """They were skipped: the gold stayed flat unless the video opened behind the head."""
    from magic_hour_subtitles._5_render import compositor
    seen = []
    monkeypatch.setattr(compositor, "_compose_headline_alpha", lambda *a, **k: seen.append(k["headline_blocks"]))
    monkeypatch.setattr(compositor, "_compose_normal", lambda *a, **k: seen.append("normal"))
    for tint in (("#FDC701", cards.LUXE.footage_tint), None):
        block = dict(start=0., end=1., mode="FOREGROUND", states=((0., ()),), card_states=((0., (0,)),))
        if tint:
            block["footage_tint"] = tint
        compositor._compose_final(tmp_path / "s.mp4", tmp_path / "o.mkv", tmp_path / "out.mp4", tmp_path, PORTRAIT,
                                  behind_subject=False, frame_analyses=[], occlusion_decisions=[], mask_dilate=0,
                                  mask_blur=0, headline_blocks=[block])
    assert seen[0][0]["footage_tint"] and seen[1] == "normal"


def test_a_lock_up_in_front_renders_in_footage_colours_without_a_person_matte(tmp_path, monkeypatch):
    from magic_hour_subtitles._0_media.ffmpeg import get_video_info, run_ffmpeg
    from magic_hour_subtitles._0_media.frames import open_video_capture
    from magic_hour_subtitles._1_understanding import person_matte
    from magic_hour_subtitles._5_render.compositor import compose

    def refuse(*a, **k):
        raise AssertionError("no word is behind the person")
    monkeypatch.setattr(person_matte, "person_matte_provider", refuse)
    source = tmp_path / "bright.mp4"
    run_ffmpeg("-y", "-f", "lavfi", "-i", "color=white:size=360x640:rate=30:duration=1.6", "-pix_fmt", "yuv420p",
               str(source))
    video = get_video_info(source)
    font = cards.card_font_path(cards.LUXE)
    word = RenderedWord("luxury", 180, 400, scale=.6, resolved_font_path=font, resolved_color=cards.LUXE.text_color)
    state = SubtitleState([word], 0., 1.5)
    block = dict(start=0., end=1.5, mode="FOREGROUND", states=((0., ()),), card_states=((0., (0,)),),
                 footage_tint=(cards.LUXE.text_color, cards.LUXE.footage_tint))
    output = compose(source, tmp_path / "out.mp4", [state], video, style_for(video), headline_blocks=(block,),
                     dense_person_matte=True, frame_analyses=[])
    capture = open_video_capture(output)
    capture.set(1, 20)
    frame = capture.read()[1]
    capture.release()
    ink = frame[frame[..., 0] < 60]  # the gold's blue is near 0; the footage is white
    assert len(ink) > 100 and np.median(ink[..., 1]) < 185  # over bright: orange-gold (171), not #FDC701 (199)


def test_a_word_cut_off_by_a_lock_up_still_shows_for_two_frames():
    """"of" spoken 35 ms before a lock-up showed for one frame."""
    def state(text, start, end):
        return SubtitleState([RenderedWord(text, 360, 700)] if text else [], start, end)
    held = cards._hold_talk_words([state("out", .4, .7), state("of", .7, .735), state("", .735, 1.5)], .17,
                                  [(.735, 1.5)])
    assert [(round(s.start, 3), round(s.end, 3)) for s in held] == [(.4, .655), (.655, .735), (.735, 1.5)]


def opener_geometry(*small):
    choice = cards.CardChoice(0, "riding", 0., 2., onsets=(0.,), lead=tuple((t, 0.) for t in (*small, "2")),
                              enter_from="head", fill=cards.LUXE_GOLD, accent_fill=cards.LUXE_MAGENTA)
    return cards._lockup_geometry(choice, PORTRAIT, cards.LUXE, (.3, .36), .29)


def test_opener_lines_open_up_only_when_their_letters_collide():
    """Rahul 2026-12-15: "And yes," ran into "I started"; the reference's own
    tight pairs, approved, keep their measured spacing."""
    share = cards.LUXE.lockup.lead_line_share
    for small in (("I", "put", "these"), ("It", "was", "on", "the")):
        g = opener_geometry(*small)
        assert g.lead_rises[0] == round(share * g.lead_slots[0][2])
    g = opener_geometry("And", "yes,", "I", "started")
    px = g.lead_slots[0][2]
    assert 1.3 * share * px < g.lead_rises[0] < 1.1 * px
    assert g.card[1] > 0 and g.lead_baseline - g.lead_rises[0] - px > 0  # still inside the frame


def test_an_opener_the_head_would_hide_is_a_chest_lock_up_instead():
    """Rahul 2026-12-15: "riding" read "ing" and "start" read "st"."""
    def planned(columns):
        person = np.zeros((128, 72), dtype=np.uint8)
        person[int(.1 * 128):, slice(*columns)] = 255
        face = FaceDirectionEvidence((.2, .12, .6, .45), "front", .9)
        analyses = [FrameAnalysis(t / 10, t * 3, 72, 128, person, person * 0, person * 0, person, scene_cut=t == 0,
                                  face_directions=(face,)) for t in range(40)]
        return cards.plan_keyword_cards(one_word_states(TALK_AFTER), one_word_plans(TALK_AFTER), PORTRAIT, analyses,
                                        style_for(), cards.LUXE)
    (_, _, clear), (states, _, lost) = planned((34, 38)), planned((0, 45))
    assert (clear[0]["mode"], clear[0]["lead"], clear[0]["text"]) == ("BEHIND_SUBJECT", "I put these 2", "luxury")
    assert (lost[0]["mode"], lost[0]["lead"], lost[0]["text"]) == ("FOREGROUND", "I put these", "two luxury")
    assert lost[0]["card"][1] > .45 * PORTRAIT.height  # under the chin
    talk = [s for s in states if any(w.resolved_font_path is None for w in s.rendered_words)]
    assert min(s.start for s in talk) < clear[0]["end"]  # the talk words go on after it
