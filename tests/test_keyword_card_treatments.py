from __future__ import annotations

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from magic_hour_subtitles._1_understanding.vision import lit_box
from magic_hour_subtitles._3_creative.style import keyword_card_treatments as cards
from magic_hour_subtitles._3_creative.style.caption_style_presets import apply_caption_style_preset
from magic_hour_subtitles._3_creative.style.template_registry import (
    FINAL_TEMPLATE_IDS, MANUAL_TEMPLATE_IDS, TEMPLATE_CATALOG)
from magic_hour_subtitles._4_layout.layout import resolve_visual_config
from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
from magic_hour_subtitles.core.contracts import CaptionStyleMode
from magic_hour_subtitles.core.models import (
    FrameAnalysis, LayoutConfig, RenderedWord, StyleConfig, SubtitleState, VideoInfo, Word)

VIDEO = VideoInfo(1280, 720, 30.0, 4.0)
PORTRAIT = VideoInfo(720, 1280, 30.0, 4.0)
# The shared card path: Billboard's geometry and wipe without its adaptive cards.
LIME = cards.BILLBOARD_CLASSIC
WORDS = cards.SKYLINE


def plan(texts, start=0.0, step=.4):
    words = [Word(t, start + i * step, start + (i + 1) * step - .05) for i, t in enumerate(texts)]
    return SimpleNamespace(caption=SimpleNamespace(words=words, start=words[0].start, end=words[-1].end))


def line(texts, start, end, x=640, gap=120):
    first = x - gap * (len(texts) - 1) / 2
    return SubtitleState([RenderedWord(t, round(first + i * gap), 650) for i, t in enumerate(texts)], start, end)


def frame(time, person):
    empty = np.zeros_like(person)
    return FrameAnalysis(time, round(time * 30), person.shape[1], person.shape[0], person, empty, empty,
                         foreground_map=person, person_confidence=.95, face_map=empty)


def person_in_centre(width=160, height=90):
    mask = np.zeros((height, width), dtype=np.uint8)
    mask[5:, 60:100] = 255
    return mask


def card_texts(states):
    texts = []
    for s in states:
        text = " ".join(w.text for w in s.rendered_words if w.resolved_color == LIME.text_color)
        if text and (not texts or texts[-1] != text):
            texts.append(text)
    return texts


class CardSequenceTests(unittest.TestCase):
    def test_opening_word_or_short_lead_pair_as_veed(self):
        # Heads read off VEED's exports of the Smriti and solo podcast clips.
        cases = {("clearly,", "you", "wanted"): "clearly,", ("and", "you're", "winning."): "and you're",
                 ("I'm", "sure", "that"): "i'm sure", ("of", "course,", "those"): "of course,",
                 ("things", "have", "not"): "things", ("you", "know"): "you know",
                 ("a", "lot", "and"): "a lot", ("mentor",): "mentor", ("to", "me,"): "to me,",
                 ("have", "not", "changed."): "have not", ("because", "you", "must"): "because you"}
        for texts, expected in cases.items():
            count = cards.card_head(list(texts))
            self.assertEqual(" ".join(texts[:count]).lower(), expected, texts)

    def test_every_word_goes_on_a_card_one_card_at_a_time(self):
        plans = [plan(["clearly,", "you", "wanted", "to", "win"], start=.5)]
        states = [line(["clearly,", "you", "wanted", "to", "win"], .5, 2.6)]
        chosen = cards.choose_cards(plans, states, LIME)
        self.assertEqual([c.text for c in chosen], ["clearly,", "you wanted", "to win"])
        self.assertEqual(chosen[0].start, .5)
        self.assertEqual(chosen[-1].end, 2.6)
        # Back to back: each card holds until the next card's first word.
        for a, b in zip(chosen, chosen[1:]):
            self.assertEqual(a.end, b.start)
        self.assertAlmostEqual(chosen[2].start, plans[0].caption.words[3].start)


class OnePlaceTests(unittest.TestCase):
    def setUp(self):
        self.style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.plans = [plan(["clearly,", "you", "wanted"]), plan(["and", "you're", "winning."], start=1.7)]
        self.states = [line(["clearly,", "you", "wanted"], 0., 1.6), line(["and", "you're", "winning."], 1.7, 3.0)]

    def test_no_subtitle_line_layer_exists(self):
        states, _, _ = cards.plan_keyword_cards(self.states, self.plans, VIDEO, [], self.style, LIME)
        for state in states:
            self.assertTrue(all(w.resolved_color == LIME.text_color for w in state.rendered_words), state.start)
            self.assertLessEqual(len(state.decoration_lines), 1)
        self.assertEqual(card_texts(states), ["clearly,", "you wanted", "and you're", "winning."])

    def test_classic_card_is_whole_from_its_first_frame(self):
        # Founder 2026-11-11: no wipe. The card and its words appear together.
        states, _, records = cards.plan_keyword_cards(self.states[:1], self.plans[:1], VIDEO, [], self.style, LIME)
        first = [s for s in states if s.start < records[0]["end"] - 1e-6 and s.rendered_words]
        x0, _, x1, _ = records[0]["card"]
        for state in first:
            lime = next((d for d in state.decoration_lines if d.color == LIME.card_color), None)
            self.assertIsNotNone(lime, state.start)
            self.assertEqual((lime.x1, lime.x2), (x0, x1))

    def test_card_is_drawn_behind_a_continuous_person_mask(self):
        analyses = [frame(t, person_in_centre()) for t in np.arange(0., 3.01, .25)]
        _, compositor, records = cards.plan_keyword_cards(self.states, self.plans, VIDEO, analyses,
                                                          self.style, LIME)
        self.assertTrue(all(r["mode"] == "BEHIND_SUBJECT" for r in records))
        self.assertEqual(compositor["person_matte_backend"], "sam2")
        for block in compositor["headline_blocks"]:
            for (_, behind), (_, card) in zip(block["states"], block["card_states"]):
                self.assertEqual(behind, card)

    def test_without_person_evidence_the_card_is_drawn_in_front(self):
        _, compositor, records = cards.plan_keyword_cards(self.states, self.plans, VIDEO, [], self.style, LIME)
        self.assertEqual(records[0]["mode"], "FOREGROUND")
        self.assertFalse(compositor["behind_subject"])
        self.assertEqual(compositor["headline_blocks"][0]["states"][0][1], ())


class CardGeometryTests(unittest.TestCase):
    def test_text_spans_the_card_width_and_never_exceeds_the_caps(self):
        for video in (VIDEO, PORTRAIT):
            portrait = video is PORTRAIT
            cap = LIME.layout.portrait_max_height_ratio if portrait else LIME.layout.max_height_ratio
            for text in ("i", "india", "clearly,", "extraordinarily"):
                x0, y0, x1, y1 = cards.fit_card(text, video, LIME).card
                self.assertLessEqual(x1 - x0, round(video.width * LIME.layout.max_width_ratio) + 1, text)
                self.assertLessEqual(y1 - y0, round(video.height * cap) + 1, text)
                self.assertAlmostEqual((x0 + x1) / 2, video.width / 2, delta=1)

    def test_cards_scale_about_veeds_fixed_point_in_each_orientation(self):
        for video, anchor in ((VIDEO, LIME.layout.anchor_ratio), (PORTRAIT, LIME.layout.portrait_anchor_ratio)):
            for text in ("india", "of course,"):
                _, y0, _, y1 = cards.fit_card(text, video, LIME).card
                self.assertAlmostEqual(y0 + .2 * (y1 - y0), video.height * anchor, delta=1)
        _, y0, _, _ = cards.fit_card("hi", VIDEO, LIME).card
        self.assertAlmostEqual(y0 / VIDEO.height, .111, delta=.005)

    def test_card_hugs_the_ink_with_veeds_tight_letter_spacing(self):
        # VEED's portrait cards, 556 px wide: "connotation." 74 px tall, "have you" 120 px.
        # Inter is a little narrower than VEED's face, so at equal width it runs ~10% taller.
        heights = {}
        for text, veed_height in (("connotation.", 74), ("have you", 120)):
            _, y0, _, y1 = cards.fit_card(text, PORTRAIT, LIME).card
            heights[text] = y1 - y0
            self.assertAlmostEqual(y1 - y0, veed_height, delta=veed_height * .15, msg=text)
        self.assertAlmostEqual(heights["have you"] / heights["connotation."], 120 / 74, delta=.08)
        # Letters tighten more than the word gap.
        geometry = cards.fit_card("have you", PORTRAIT, LIME)
        (_, have), (_, you) = geometry.words
        self.assertGreater(you - have, geometry.font_px * 1.8)
        loose = replace(LIME, tracking_em=0.)
        self.assertGreater(cards.fit_card("connotation.", PORTRAIT, LIME).font_px,
                           cards.fit_card("connotation.", PORTRAIT, loose).font_px)

    def test_portrait_matches_veeds_solo_podcast_card(self):
        # VEED's "connotation." card: 82-637 px wide, about 16-18% down a 720x1280 frame.
        x0, y0, x1, y1 = cards.fit_card("connotation.", PORTRAIT, LIME).card
        self.assertAlmostEqual((x1 - x0) / PORTRAIT.width, (637 - 82) / 720, delta=.03)
        self.assertTrue(.15 < y0 / PORTRAIT.height < .2)

    def test_layout_is_deterministic(self):
        for video in (VIDEO, PORTRAIT):
            self.assertEqual(cards.fit_card("you know", video, LIME), cards.fit_card("you know", video, LIME))


class SwappableStyleTests(unittest.TestCase):
    def setUp(self):
        self.style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.plans = [plan(["clearly,", "you"])]
        self.states = [line(["clearly,", "you"], 0., 1.6)]

    def test_font_colours_and_matte_come_from_the_spec(self):
        other = replace(LIME, font_key="library_inter_static_inter_28pt_regular", text_color="#FFFFFF",
                        card_color="#FF0055", matte_backend="yolo", text_case="as_spoken")
        states, compositor, _ = cards.plan_keyword_cards(self.states, self.plans, VIDEO, [], self.style, other)
        words = [w for s in states for w in s.rendered_words]
        self.assertTrue(words and all(w.resolved_color == "#FFFFFF" for w in words))
        self.assertTrue(all(w.resolved_font_path.endswith("Inter_28pt-Regular.ttf") for w in words))
        self.assertIn("#FF0055", {d.color for s in states for d in s.decoration_lines})
        self.assertEqual(compositor["person_matte_backend"], "yolo")

    def test_cut_motion_shows_the_whole_card_at_once(self):
        cut = replace(LIME, motion=replace(LIME.motion, kind="cut"))
        states, _, records = cards.plan_keyword_cards(self.states, self.plans, VIDEO, [], self.style, cut)
        first = next(s for s in states if s.rendered_words)
        rect = next(d for d in first.decoration_lines if d.color == cut.card_color)
        x0, _, x1, _ = records[0]["card"]
        self.assertEqual((first.start, rect.x1, rect.x2), (0., x0, x1))

    def test_geometry_comes_from_the_spec(self):
        narrow = replace(LIME, layout=replace(LIME.layout, max_width_ratio=.4))
        x0, _, x1, _ = cards.fit_card("connotation.", VIDEO, narrow).card
        self.assertLessEqual(x1 - x0, round(VIDEO.width * .4) + 1)


class CardRenderTests(unittest.TestCase):
    def test_layered_card_words_add_up_instead_of_replacing_each_other(self):
        style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC),
                                         LayoutConfig())
        style = apply_caption_style_preset(style, TEMPLATE_CATALOG["blaze"].preset)
        path = cards.card_font_path(cards.BLAZE)
        solid = RenderedWord("2,", 300, 600, scale=1., resolved_font_path=path, resolved_color="#FFFFFF")
        faint = replace(solid, x=310, opacity=.1)  # a blur copy over it
        state = SubtitleState([solid, faint], 0., 1.)
        renderer = SubtitleRenderer(PORTRAIT, style)
        _, plain = renderer.render_headline_layers(state, (), (0, 1))
        _, layered = renderer.render_headline_layers(state, (), (0, 1), layered_cards=True)
        solid_alpha = np.asarray(renderer.render_headline_layers(replace(state, rendered_words=[solid]),
                                                                 (), (0,))[1])[..., 3]
        inside = solid_alpha == 255
        self.assertLess(np.asarray(plain)[..., 3][inside].min(), 100)  # the old single layer: a faint hole
        self.assertEqual(np.asarray(layered)[..., 3][inside].min(), 255)  # layered: the word stays whole
        edge = (np.asarray(layered)[..., 3] > 0)
        self.assertTrue((np.asarray(layered)[..., :3][edge] == 255).all())  # no dark fringe on white

    def test_card_words_render_flat_on_the_card_layer(self):
        style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        style = apply_caption_style_preset(style, TEMPLATE_CATALOG["billboard"].preset)
        out, _, records = cards.plan_keyword_cards([line(["mentor"], 0., 1.)], [plan(["mentor"])], VIDEO, [],
                                                   style, LIME)
        state = out[-1]
        index = next(i for i, w in enumerate(state.rendered_words) if w.resolved_color == LIME.text_color)
        head, front = SubtitleRenderer(VIDEO, style).render_headline_layers(state, (index,), (index,))
        x0, y0, x1, y1 = records[0]["card"]
        card = np.asarray(head)[y0:y1, x0:x1, :3].reshape(-1, 3).astype(float)
        # Only lime, the near-black text and their antialiased blends: no shadow halo.
        lime, ink = np.array([0x95, 0xFE, 0x1A]), np.array([0x16, 0x16, 0x16])
        share = (card - ink) @ (lime - ink) / ((lime - ink) @ (lime - ink))
        residual = np.abs(card - (ink + np.outer(np.clip(share, 0, 1), lime - ink))).max(axis=1)
        self.assertLess(residual.max(), 6)
        self.assertEqual(np.asarray(front)[..., 3].max(), 0)


class BillboardRegistryTests(unittest.TestCase):
    def test_background_card_templates_are_offered_and_configured_by_their_spec(self):
        for template_id, card in (("billboard", cards.BILLBOARD), ("skyline", WORDS), ("horizon", cards.HORIZON)):
            self.assertIn(template_id, MANUAL_TEMPLATE_IDS)
            self.assertIs(TEMPLATE_CATALOG[template_id].background_card, card)
        self.assertEqual({t for t, spec in TEMPLATE_CATALOG.items() if spec.background_card},
                         {"billboard", "skyline", "horizon", "eclipse", "overdrive", "blaze", "luxe"})
        self.assertIn("billboard", FINAL_TEMPLATE_IDS)

    def test_classic_is_a_billboard_look_with_the_original_cards(self):
        """Rahul 2026-11-12: Billboard Classic lives under Billboard, not as its own template."""
        from magic_hour_subtitles._3_creative.style.template_registry import resolve_production_template
        self.assertNotIn("billboard_classic", TEMPLATE_CATALOG)
        self.assertEqual([name for name, _ in TEMPLATE_CATALOG["billboard"].variants], ["one-word", "classic"])
        default = resolve_production_template(explicit_template="billboard").template
        classic = resolve_production_template(explicit_template="billboard", variant="classic").template
        self.assertIs(default.background_card, cards.BILLBOARD)
        self.assertIs(classic.background_card, cards.BILLBOARD_CLASSIC)
        self.assertEqual((classic.template_id, classic.preset), ("billboard", default.preset))
        # Templates built from Billboard's spec do not inherit its looks.
        self.assertEqual({t for t, spec in TEMPLATE_CATALOG.items() if spec.variants}, {"billboard"})

    def test_an_unknown_or_unsupported_look_fails_naming_the_choices(self):
        from magic_hour_subtitles._3_creative.style.template_registry import resolve_production_template
        from magic_hour_subtitles.core.models import PipelineConfig
        with self.assertRaisesRegex(ValueError, "one-word, classic"):
            resolve_production_template(explicit_template="billboard", variant="neon")
        base = dict(input_video="in.mp4", output_video="out.mp4",
                    style=StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), layout=LayoutConfig())
        with self.assertRaisesRegex(ValueError, "has no variant"):
            PipelineConfig(**base, caption_style_preset="sara", template_variant="classic")
        with self.assertRaisesRegex(ValueError, "needs a template"):
            PipelineConfig(**base, template_variant="classic")
        self.assertEqual(PipelineConfig(**base, caption_style_preset="billboard",
                                        template_variant="classic").template_variant, "classic")

    def test_skyline_differs_from_billboard_only_by_its_own_settings(self):
        card, words = TEMPLATE_CATALOG["billboard"], TEMPLATE_CATALOG["skyline"]
        same = replace(words, template_id=card.template_id, preset=card.preset, label=card.label, version=card.version,
                       max_block_words=card.max_block_words, background_card=card.background_card,
                       motion=card.motion, variants=card.variants)
        self.assertEqual(same, card)

    def test_blaze_is_a_final_template(self):
        from magic_hour_subtitles._3_creative.style.template_registry import DRAFT_TEMPLATE_IDS, FINAL_TEMPLATE_IDS
        self.assertIn("blaze", FINAL_TEMPLATE_IDS)  # founder approved 2026-12-05
        self.assertNotIn("blaze", DRAFT_TEMPLATE_IDS)

    def test_blaze_is_skyline_with_its_own_red_league_spartan_words(self):
        skyline, blaze = TEMPLATE_CATALOG["skyline"], TEMPLATE_CATALOG["blaze"]
        same = replace(blaze, template_id=skyline.template_id, preset=skyline.preset, label=skyline.label,
                       clause_char_limits=skyline.clause_char_limits, max_block_words=skyline.max_block_words,
                       version=skyline.version, background_card=skyline.background_card, motion=skyline.motion)
        self.assertEqual(same, skyline)
        card = blaze.background_card
        self.assertEqual((card.font_key, card.text_case, card.card_color),
                         ("library_league_spartan_static_leaguespartan_black", "block_first_upper", None))
        self.assertTrue(card.behind)
        self.assertEqual((card.lead_in.font_key, card.lead_in.color),
                         ("library_league_spartan_static_leaguespartan_extrabold", "#FFFFFF"))


class BillboardUnchangedTests(unittest.TestCase):
    """billboard's planned states, compositor blocks and records, byte for byte.

    Fingerprints captured before the skyline options (no card, left
    alignment, word gap, blur entry, lead-in) were added; every option
    defaults to billboard's behaviour. Text is measured with Pillow's BASIC
    layout so the fingerprints do not depend on whether libraqm is installed.
    """

    # State digests hash StyleConfig reprs; they changed only when
    # caption_style_mode replaced the style_v1/2/3 booleans and when the preset
    # was renamed lime_card -> billboard (both verified: the old name or flags
    # reproduce the previous digests).
    # 2026-11-06: StyleConfig gained glyph_tape, decoration_grain and
    # title_case (all off by default); the states' repr changed, stripping
    # them gives the earlier 5254d442f471fa34 / 2454f8243eab1737 exactly.
    # 2026-11-15: the classic card no longer wipes in (founder 2026-11-11: no
    # wipe), so states and compositor blocks lose the ghost and wipe frames;
    # the records (card choices and geometry) are unchanged.
    EXPECTED = ((VIDEO, ("c296bd3bd8ead16a", "6fbf82817aea9735", "3208f3faaaedca22")),
                (PORTRAIT, ("ee87bc9d5c3d7b53", "6fbf82817aea9735", "9a2f354a09ee995b")))

    def setUp(self):
        from unittest import mock
        from PIL import ImageFont
        from magic_hour_subtitles._3_creative.typography import typography
        truetype = ImageFont.truetype
        basic = lambda *args, **kwargs: truetype(*args, **{**kwargs, "layout_engine": ImageFont.Layout.BASIC})
        patcher = mock.patch.object(ImageFont, "truetype", basic)
        caches = (typography.load_font, typography.measure_text)
        for cache in caches:
            cache.cache_clear()
        patcher.start()
        self.addCleanup(lambda: [cache.cache_clear() for cache in caches])
        self.addCleanup(patcher.stop)

    def test_billboard_plan_is_unchanged(self):
        import hashlib
        from pathlib import Path
        # Font paths are absolute; strip the checkout location so the digest is portable.
        root = repr(str(Path(__file__).resolve().parents[1]))[1:-1]
        digest = lambda value: hashlib.sha256(
            repr(value).replace(root, "<repo>").replace("\\\\", "/").encode()).hexdigest()[:16]
        for video, expected in self.EXPECTED:
            style, _ = resolve_visual_config(video, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
            style = apply_caption_style_preset(style, TEMPLATE_CATALOG["billboard"].preset)
            texts = [["clearly,", "you", "wanted"], ["and", "you're", "winning."], ["connotation."]]
            plans = [plan(t, start=1.4 * i) for i, t in enumerate(texts)]
            states = [line(t, 1.4 * i, 1.4 * i + 1.3) for i, t in enumerate(texts)]
            analyses = [frame(t / 10, person_in_centre()) for t in range(45)]
            out, compositor, records = cards.plan_keyword_cards(states, plans, video, analyses, style, LIME)
            self.assertEqual((digest(out), digest(compositor["headline_blocks"]), digest(records)), expected)
            self.assertFalse(any("blur_states" in block for block in compositor["headline_blocks"]))


class SkylineTests(unittest.TestCase):
    def setUp(self):
        self.style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.plans = [plan(["has", "a", "negative"], step=.3)]
        self.states = [line(["has", "a", "negative"], 0., 1.6)]
        self.analyses = [frame(t / 10, person_in_centre(90, 160)) for t in range(17)]

    def plan_words(self, card=None):
        return cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, self.analyses, self.style,
                                        card or WORDS)

    def test_landscape_keeps_the_big_full_width_line_without_lanes(self):
        # Rahul 2026-11-30: lanes beside the person halved Skyline's landscape
        # words, so only portrait takes Billboard's person-aware placement.
        style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        analyses = [frame(t / 10, person_in_centre(160, 90)) for t in range(17)]
        _, _, records = cards.plan_keyword_cards(self.states, self.plans, VIDEO, analyses, style, WORDS)
        self.assertTrue(records and all("side" not in r for r in records))
        self.assertTrue(all(r["card"][1] == round(VIDEO.height * WORDS.layout.anchor_ratio) for r in records))

    def test_last_words_big_in_capitals_with_no_card_lead_in_before(self):
        states, compositor, records = self.plan_words()
        self.assertEqual((records[0]["text"], records[0]["lead"]), ("A NEGATIVE", "has"))
        self.assertFalse(any(s.decoration_lines for s in states))
        last = states[-1]
        self.assertEqual([w.text for w in last.rendered_words], ["A", "NEGATIVE", "has"])
        self.assertEqual([w.resolved_color for w in last.rendered_words],
                         [WORDS.text_color, WORDS.text_color, WORDS.lead_in.color])
        # Big words behind the speaker, the lead-in in front.
        block = compositor["headline_blocks"][0]
        self.assertEqual(dict(block["states"])[last.start], (0, 1))
        # Big words print flat; the white lead-in keeps its soft drop shadow.
        self.assertEqual(dict(block["card_states"])[last.start], (0, 1))
        self.assertEqual(last.visual_style.shadow_alpha, WORDS.lead_in.shadow_alpha)
        self.assertGreater(last.visual_style.shadow_offset, 0)

    def test_a_last_word_spoken_just_before_the_next_group_opens_that_group(self):
        """Speech timed "to" 10 ms before "me,": it must not flash for a frame as the group is replaced."""
        from dataclasses import replace
        texts = ["a", "negative", "connotation", "to", "me,"]
        timed = plan(texts, step=.3)
        words = timed.caption.words
        words[3] = replace(words[3], start=words[4].start - .01, end=words[4].start)
        _, _, records = cards.plan_keyword_cards([line(texts, 0., 1.8)], [timed], VIDEO, [], self.style, WORDS)
        self.assertEqual([(r.get("lead"), r["text"]) for r in records],
                         [("a negative", "CONNOTATION"), ("to", "ME,")])
        # Ordinary timing keeps VEED's groups of four.
        _, _, records = cards.plan_keyword_cards([line(texts, 0., 1.8)], [plan(texts, step=.3)], VIDEO, [],
                                                 self.style, WORDS)
        self.assertEqual([(r.get("lead"), r["text"]) for r in records],
                         [("a negative", "CONNOTATION TO"), (None, "ME,")])

    def test_groups_of_up_to_four_words_end_with_their_last_one_or_two_big(self):
        texts = ["we", "got", "one", "shot", "like", "the", "crazy", "one?", "wildest", "dreams?", "you", "know"]
        plans = [plan(texts, step=.3)]
        states = [line(texts, 0., 3.8)]
        _, _, records = cards.plan_keyword_cards(states, plans, VIDEO, [], self.style, WORDS)
        self.assertEqual([(r.get("lead"), r["text"]) for r in records],
                         [("we got", "ONE SHOT"), ("like the", "CRAZY ONE?"), ("wildest", "DREAMS?"),
                          ("you", "KNOW")])
        self.assertEqual([cards.lead_in_split(t) for t in (["connotation."], ["has", "a", "negative"])],
                         [(0, 1), (1, 2)])
        # Back to back from the block start to its end.
        self.assertEqual(records[0]["start"], 0.)
        self.assertEqual(records[-1]["end"], 3.8)
        for a, b in zip(records, records[1:]):
            self.assertEqual(a["end"], b["start"])

    def test_each_big_word_drops_into_place_at_its_onset_without_flashing(self):
        states, compositor, _ = self.plan_words()
        self.assertFalse(any("blur_states" in block for block in compositor["headline_blocks"]))
        shown = [(s.start, {w.text: w for w in s.rendered_words}) for s in states if s.rendered_words]
        self.assertEqual(list(shown[0][1]), ["has"])
        first_a = next(t for t, words in shown if "A" in words)
        first_neg = next(t for t, words in shown if "NEGATIVE" in words)
        self.assertAlmostEqual(first_a, .3)
        self.assertAlmostEqual(first_neg, .6)
        entering = [words["A"] for t, words in shown if "A" in words]
        opacity = [w.opacity for w in entering]
        offsets = [w.y_offset for w in entering]
        self.assertGreater(opacity[0], 0)
        self.assertLess(opacity[0], 1)
        self.assertLess(offsets[0], 0)
        self.assertEqual(opacity, sorted(opacity))
        self.assertEqual(offsets, sorted(offsets))
        self.assertEqual((opacity[-1], offsets[-1]), (1., 0))
        # Fully opaque before the drop ends, while the word is still above its place.
        settled_at = opacity.index(1.)
        self.assertLess(offsets[settled_at], 0)
        self.assertLess(settled_at, len(offsets) - 1)
        # No frame-to-frame jump reads as a flash; the lead-in never moves.
        self.assertTrue(all(b - a <= .4 for a, b in zip([0., *opacity], opacity)))
        self.assertTrue(all((w["has"].opacity, w["has"].y_offset) == (1., 0) for _, w in shown))

    def test_landscape_matches_veed_montage_column_and_lead_in(self):
        choice = cards.CardChoice(0, "A NEGATIVE", 0., 1., (0., .3), (("has", 0.),))
        sizes = {}
        for video in (VIDEO, PORTRAIT):
            [(_, _, px)] = cards.fit_lead_in(choice, cards.fit_card("A NEGATIVE", video, WORDS), video, WORDS)
            sizes[video is PORTRAIT] = px / video.height
        self.assertAlmostEqual(sizes[True], WORDS.lead_in.height_ratio, delta=.002)
        self.assertAlmostEqual(sizes[False], WORDS.lead_in.landscape_height_ratio, delta=.002)
        # Fixed landscape column (founder 2026-11-11: wider than VEED's 26.8% left
        # edge so the type can be really big), top 23.1%; no head anchoring.
        x0, y0, x1, y1 = cards.fit_card("ONE SHOT", VIDEO, WORDS, head_top=.4).card
        self.assertEqual((x0, y0), (round(VIDEO.width * .05), round(VIDEO.height * .231)))
        self.assertGreater(y1 - y0, .3 * VIDEO.height)

    def test_two_big_words_too_small_leave_only_the_last_word_big(self):
        plans = [plan(["has", "negative", "connotation?"], step=.4)]
        states = [line(["has", "negative", "connotation?"], 0., 1.2)]
        records = cards.plan_keyword_cards(states, plans, PORTRAIT, [], self.style, WORDS)[2]
        self.assertEqual(records[0]["text"], "CONNOTATION?")
        short = [plan(["we", "got", "one", "shot"], step=.4)]
        records = cards.plan_keyword_cards([line(["we", "got", "one", "shot"], 0., 1.6)], short, PORTRAIT, [],
                                           self.style, WORDS)[2]
        self.assertEqual(records[0]["text"], "ONE SHOT")

    def test_big_words_fit_left_aligned_inside_the_frame(self):
        for video in (VIDEO, PORTRAIT):
            for text in ("A NEGATIVE", "CONNOTATION.", "BE CELEBRATING", "IT"):
                geometry = cards.fit_card(text, video, WORDS)
                x0, y0, x1, y1 = geometry.card
                left, room = WORDS.layout.column(video)
                self.assertEqual(x0, round(video.width * left))
                self.assertLessEqual(x1, round(video.width * (left + room)) + 1, text)
                anchor = WORDS.layout.portrait_anchor_ratio if video is PORTRAIT else WORDS.layout.anchor_ratio
                self.assertEqual(y0, round(video.height * anchor))

    def test_rising_word_renders_lower_and_fainter(self):
        style = apply_caption_style_preset(self.style, TEMPLATE_CATALOG["skyline"].preset)
        states, _, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, self.analyses,
                                                style, WORDS)
        state = states[-1]
        renderer = SubtitleRenderer(PORTRAIT, style)
        word = state.rendered_words[0]
        rising = replace(state, rendered_words=[replace(word, opacity=.5, y_offset=40), *state.rendered_words[1:]])
        settled, _ = renderer.render_headline_layers(state, (0,), (0,))
        entering, _ = renderer.render_headline_layers(rising, (0,), (0,))
        alpha = lambda image: np.asarray(image)[..., 3].astype(int)
        top = lambda image: np.argwhere(alpha(image) > 0)[:, 0].min()
        self.assertGreater(top(entering), top(settled))
        self.assertLess(alpha(entering).max(), alpha(settled).max())


class OutlineGhostTests(unittest.TestCase):
    """Solid word behind the person, a stroke-only copy in front (Adobe Basics' outline text)."""

    def setUp(self):
        self.style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.style = apply_caption_style_preset(self.style, TEMPLATE_CATALOG["skyline"].preset)
        self.plans = [plan(["has", "a", "negative"], step=.3)]
        self.states = [line(["has", "a", "negative"], 0., 1.6)]
        self.analyses = [frame(t / 10, person_in_centre(90, 160)) for t in range(17)]

    def test_skyline_draws_no_outline(self):
        # Founder review 2026-11-05: the lime ring over the speaker read as an extra border.
        self.assertIsNone(WORDS.front_outline_em)

    def test_behind_words_carry_a_front_outline_and_foreground_ones_do_not(self):
        outlined = replace(WORDS, front_outline_em=.012)
        _, compositor, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, self.analyses,
                                                    self.style, outlined)
        width, color = compositor["headline_blocks"][0]["front_outline"]
        self.assertGreaterEqual(width, 2)
        self.assertEqual(color, WORDS.text_color)
        _, compositor, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, [], self.style, outlined)
        self.assertFalse(any("front_outline" in b for b in compositor["headline_blocks"]))
        _, compositor, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, self.analyses,
                                                    self.style, cards.BILLBOARD)
        self.assertFalse(any("front_outline" in b for b in compositor["headline_blocks"]))

    def test_front_outline_is_a_ring_outside_the_fill(self):
        states, _, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, self.analyses,
                                                self.style, WORDS)
        state = states[-1]
        renderer = SubtitleRenderer(PORTRAIT, self.style)
        head, front = renderer.render_headline_layers(state, (0, 1), (0, 1, 2), (6, WORDS.text_color))
        _, plain_front = renderer.render_headline_layers(state, (0, 1), (0, 1, 2))
        fill = np.asarray(head)[..., 3] > 128
        ring = (np.asarray(front)[..., 3] > 128) & ~(np.asarray(plain_front)[..., 3] > 0)
        self.assertGreater(ring.sum(), 0)
        # The ring traces the letters from outside; it never paints over the fill.
        self.assertLess((ring & fill).sum(), .02 * ring.sum())


def person_from(top, width=90, height=160):
    mask = np.zeros((height, width), dtype=np.uint8)
    mask[round(top * height):, 25:65] = 255
    return mask


# Skyline's card without its person-aware lanes: the head-anchored layout that
# cards without ``adaptive`` (Billboard's classic look) still use.
HEAD_ANCHORED = replace(cards.SKYLINE, adaptive=None)


class HeadAnchoredPlacementTests(unittest.TestCase):
    """Founder review: text mostly above the person, only its bottom tucked behind."""

    def setUp(self):
        self.style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        texts = ["it", "has", "a", "negative", "connotation."]
        self.plans = [plan(texts, step=.4)]
        self.states = [line(texts, 0., 2.2)]

    def plan(self, analyses, card=HEAD_ANCHORED):
        return cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, analyses, self.style, card)

    def test_cards_in_a_shot_share_one_top_and_only_their_bottom_tucks_behind_the_head(self):
        for card in (HEAD_ANCHORED, LIME):
            head = .45
            _, _, records = self.plan([frame(t / 10, person_from(head)) for t in range(23)], card)
            self.assertGreater(len(records), 1)
            self.assertEqual(len({r["card"][1] for r in records}), 1, card.font_key)
            self.assertTrue(all(r["head_top"] == round(head, 4) for r in records))
            for record in records:
                _, y0, _, y1 = record["card"]
                hidden = max(0, y1 - head * PORTRAIT.height) / (y1 - y0)
                self.assertLessEqual(hidden, card.layout.head_tuck_share + .01, record["text"])
                self.assertGreaterEqual(y0, card.layout.top_margin_ratio * PORTRAIT.height - 1)

    def test_a_new_shot_with_a_lower_head_moves_the_line_down(self):
        analyses = [replace(frame(t / 10, person_from(.4 if t < 12 else .55)), scene_cut=t == 12)
                    for t in range(23)]
        _, _, records = self.plan(analyses)
        early = [r["card"][1] for r in records if r["start"] < 1.2]
        late = [r["card"][1] for r in records if r["start"] >= 1.2]
        self.assertTrue(early and late)
        self.assertGreater(min(late), max(early))

    def test_no_person_or_no_headroom_keeps_the_fixed_anchor(self):
        fixed = round(PORTRAIT.height * HEAD_ANCHORED.layout.portrait_anchor_ratio)
        empty = np.zeros((160, 90), dtype=np.uint8)
        for analyses in ([], [frame(t / 10, empty) for t in range(23)],
                         [frame(t / 10, person_from(.05)) for t in range(23)]):
            _, _, records = self.plan(analyses)
            self.assertTrue(all("head_top" not in r for r in records))
            self.assertTrue(all(r["card"][1] == fixed for r in records))

    def test_skyline_with_no_room_above_a_high_head_goes_as_high_as_its_lead_in_allows(self):
        # Founder 2026-11-28 (Leclerc, head top at 12.5%): "PASSED AWAY" sat
        # across the face; with no room above the head the card now starts
        # ``crowded_top_ratio`` down, so the head only cuts its lower part.
        states, _, records = self.plan([frame(t / 10, person_from(.125)) for t in range(23)], WORDS)
        tops = {r["card"][1] for r in records}
        self.assertEqual(tops, {round(PORTRAIT.height * WORDS.adaptive.crowded_top_ratio)})
        lead = [w for s in states for w in s.rendered_words if w.resolved_font_path.endswith("Kalam-Bold.ttf")]
        self.assertTrue(lead and min(w.y for w in lead) < min(tops))

    def test_skyline_goes_up_only_as_far_as_the_speaker_needs(self):
        # Rahul 2026-12-14: pinned to the top whoever the speaker was looked odd.
        own = round(PORTRAIT.height * WORDS.layout.portrait_anchor_ratio)
        highest = round(PORTRAIT.height * WORDS.adaptive.crowded_top_ratio)

        def placed(person):
            _, _, records = self.plan([frame(t / 10, person) for t in range(23)], WORDS)
            return [r["card"] for r in records]
        small = np.zeros((160, 90), dtype=np.uint8)
        small[40:, 43:47] = 255  # far away, crossing one or two letters
        self.assertTrue(all(card[1] == own for card in placed(small)))
        head = cards.shot_head_tops([frame(0., person_from(.25))])[0][1] * PORTRAIT.height
        resting = placed(person_from(.25))
        self.assertTrue(all(card[1] >= highest for card in resting))
        on_the_head = {card[3] for card in resting if card[1] > highest}
        self.assertLessEqual(len(on_the_head), 1)  # one line for the whole shot
        self.assertTrue(all(abs(bottom - head) < .04 * PORTRAIT.height for bottom in on_the_head))

    def test_a_skyline_word_said_just_before_a_cut_sits_with_the_next_shots_words(self):
        # 2026-12-15: "MANUALLY" came in 0.13 s before a cut from a speaker to
        # a screen recording, and stood above the recording's other words.
        speaker, empty = person_from(.125), np.zeros((160, 90), dtype=np.uint8)
        frames = [replace(frame(t / 10, speaker if t < 6 else empty), scene_cut=t in (0, 6)) for t in range(31)]
        words = ["I", "started", "searching", "manually", "reading", "comments"]
        _, _, records = cards.plan_keyword_cards([line(words, 0., 3., x=360, gap=100)], [plan(words, step=.5)],
                                                 PORTRAIT, frames, self.style, WORDS)
        own = round(PORTRAIT.height * WORDS.layout.portrait_anchor_ratio)
        self.assertEqual((records[0]["start"], records[0]["end"]), (0., 2.))  # mostly after the cut at 0.6 s
        self.assertEqual({r["card"][1] for r in records}, {own})


class TemplatePlacedGeometryTests(unittest.TestCase):
    def test_execution_gate_checks_but_never_refits_template_placed_blocks(self):
        from magic_hour_subtitles._4_layout.layout import approve_execution_geometry
        style, layout = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        plans = [plan(["clearly,", "you", "wanted"])]
        # Below the generic safe bottom (which would refit it), inside the frame.
        low = [replace(line(["clearly,", "you", "wanted"], 0., 1.6), rendered_words=[
            replace(w, y=690) for w in line(["clearly,", "you", "wanted"], 0., 1.6).rendered_words])]
        approved, records = approve_execution_geometry(low, plans, VIDEO, style, layout, placed_by_template=True)
        self.assertEqual(approved, low)
        self.assertEqual(records[0]["scale"], 1.)
        outside = [replace(low[0], rendered_words=[replace(w, y=760) for w in low[0].rendered_words])]
        with self.assertRaises(ValueError):
            approve_execution_geometry(outside, plans, VIDEO, style, layout, placed_by_template=True)


if __name__ == "__main__":
    unittest.main()


HEADLINE = cards.ECLIPSE


class EclipseTests(unittest.TestCase):
    """Fan-edit reference: long lines stay captions; short phrases go big behind the head."""

    def setUp(self):
        self.style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.texts = [["they're", "coming", "here", "because", "of", "you", "kid"],  # 7 words: too long
                      ["because", "i'm", "peter", "parker?"],                  # punch line
                      ["so", "cast", "a", "new", "spell."],                     # too soon after it
                      ["who", "peter", "parker", "is."]]                        # punch line again
        starts = [0., 2.6, 4.4, 8.]
        self.plans = [plan(t, start=s) for t, s in zip(self.texts, starts)]
        self.states = [line(t, s, s + .4 * len(t)) for t, s in zip(self.texts, starts)]
        self.analyses = [self.face(frame(t / 10, person_from(.2, 160, 90))) for t in range(100)]

    @staticmethod
    def face(analysis):
        return replace(analysis, face_boxes=((.4, .2, .6, .45),))

    def run_plan(self, analyses=None):
        return cards.plan_keyword_cards(self.states, self.plans, VIDEO,
                                        self.analyses if analyses is None else analyses, self.style, HEADLINE)

    def test_only_short_phrases_spaced_apart_become_headlines(self):
        states, _, records = self.run_plan()
        self.assertEqual([r["text"] for r in records], ["BECAUSE I'M PETER PARKER?", "WHO PETER PARKER IS."])
        # The other blocks keep their caption words; headline blocks lose theirs.
        captions = {w.text for s in states for w in s.rendered_words if w.resolved_font_path is None}
        self.assertEqual(captions, {*self.texts[0], *self.texts[2]})

    def test_a_cut_inside_a_block_or_a_faceless_shot_keeps_it_a_caption(self):
        # A cut during "because i'm peter parker?" (2.6-4.2 s); no face after 7 s.
        analyses = [replace(self.face(frame(t / 10, person_from(.2, 160, 90))), scene_cut=t in (30, 70))
                    if t < 70 else replace(frame(t / 10, person_from(.2, 160, 90)), scene_cut=t == 70)
                    for t in range(100)]
        _, _, records = self.run_plan(analyses)
        self.assertEqual([r["text"] for r in records], ["SO CAST A NEW SPELL."])

    def test_without_a_person_every_block_stays_a_caption(self):
        empty = np.zeros((90, 160), dtype=np.uint8)
        for analyses in ([], [frame(t / 10, empty) for t in range(100)]):
            states, compositor, records = self.run_plan(analyses)
            self.assertEqual(records, [])
            self.assertEqual(compositor["headline_blocks"], ())
            self.assertEqual([w.text for s in states for w in s.rendered_words],
                             [w for t in self.texts for w in t])

    def test_headline_is_centred_across_the_head_in_at_most_two_balanced_lines(self):
        _, _, records = self.run_plan()
        cap = HEADLINE.layout.max_height_ratio * VIDEO.height
        for record in records:
            x0, y0, x1, y1 = record["card"]
            self.assertLessEqual(x1 - x0, HEADLINE.layout.max_width_ratio * VIDEO.width + 1)
            self.assertLessEqual(y1 - y0, 2 * cap + record["font_px"])
            centre = (record["head_top"] + HEADLINE.layout.head_offset_ratio) * VIDEO.height
            self.assertAlmostEqual((y0 + y1) / 2, max(centre, HEADLINE.layout.top_margin_ratio * VIDEO.height
                                                      + (y1 - y0) / 2), delta=2)
        # Too wide for one line at the cap: two lines, larger than one would be.
        geometry = cards.fit_card("THEY ALL FORGET WHO I REALLY AM", VIDEO, HEADLINE, .2)
        self.assertEqual(len(set(geometry.baselines)), 2)
        self.assertGreater(geometry.font_px, cards.fit_card("THEY ALL FORGET WHO I REALLY AM", VIDEO,
                           replace(HEADLINE, layout=replace(HEADLINE.layout, max_lines=1)), .2).font_px)
        one = cards.fit_card("WHO PETER PARKER IS.", VIDEO, HEADLINE, .2)
        self.assertEqual(len(set(one.baselines)), 1)

    def test_words_are_grey_until_spoken_then_white_and_never_move(self):
        states, compositor, _ = self.run_plan()
        block = compositor["headline_blocks"][0]
        onsets = [w.start for w in self.plans[1].caption.words]
        seen = []
        for state in states:
            if not block["start"] - 1e-6 <= state.start < block["end"] - 1e-6:
                continue
            big = [w for w in state.rendered_words if w.resolved_font_path]
            self.assertEqual(len(big), 4)
            self.assertTrue(all(w.y_offset == 0 for w in big))
            seen.append([w.opacity for w in big])
            for word, onset in zip(big, onsets):
                spoken = onset <= state.start + 1e-6 or onset <= block["start"] + 1e-6
                self.assertEqual(word.opacity, 1. if spoken else HEADLINE.motion.dim_opacity)
        self.assertEqual(seen[-1], [1.] * 4)
        self.assertTrue(all(idx for _, idx in block["states"]))  # every headline word behind the person

    def test_portrait_headline_sits_higher_so_only_its_lower_line_tucks_behind(self):
        head = .3
        geometry = cards.fit_card("A NEGATIVE CONNOTATION?", PORTRAIT, HEADLINE, head)
        _, y0, _, y1 = geometry.card
        self.assertAlmostEqual((y0 + y1) / 2, (head + HEADLINE.layout.portrait_head_offset_ratio) * PORTRAIT.height,
                               delta=2)
        self.assertLess(min(geometry.baselines), head * PORTRAIT.height)

    def test_registry_entry_is_a_cli_only_experiment(self):
        spec = TEMPLATE_CATALOG["eclipse"]
        self.assertIn("eclipse", MANUAL_TEMPLATE_IDS)
        self.assertIs(spec.background_card, HEADLINE)
        self.assertIsNone(HEADLINE.front_outline_em)


HORIZON = cards.HORIZON


def narrow_person(width=90, height=160):
    """A person too thin to hide a whole word."""
    mask = np.zeros((height, width), dtype=np.uint8)
    mask[5:, 44:47] = 255
    return mask


def letterboxed(time, top=370, bottom=910, person=None):
    """A 720x1280 frame analysis whose picture spans rows ``top``-``bottom`` (lit box read from a 1/10 luma)."""
    gray = np.zeros((128, 72), dtype=np.uint8)
    gray[top // 10:bottom // 10] = 120
    analysis = frame(time, person if person is not None else narrow_person())
    return replace(analysis, lit_box=lit_box(gray))


class HorizonTests(unittest.TestCase):
    def setUp(self):
        self.style, _ = resolve_visual_config(PORTRAIT, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        self.plans = [plan(["We", "got", "one", "shot"], step=.3)]
        self.states = [line(["We", "got", "one", "shot"], 0., 1.3)]
        self.analyses = [letterboxed(t / 10) for t in range(14)]

    def test_picture_band_is_the_frame_without_letterbox_bars(self):
        self.assertEqual(cards.picture_band(self.analyses, PORTRAIT), (370, 910))
        full = [replace(a, lit_box=(0., 0., 1., 1.)) for a in self.analyses]
        self.assertEqual(cards.picture_band(full, PORTRAIT), (0, 1280))
        self.assertEqual(cards.picture_band([], PORTRAIT), (0, 1280))
        # A dark scene is not a bar while another frame lights those rows.
        dark = [replace(self.analyses[0], lit_box=()), *self.analyses[1:]]
        self.assertEqual(cards.picture_band(dark, PORTRAIT), (370, 910))

    def test_groups_open_with_their_first_one_or_two_words_big(self):
        cases = {("We", "got", "one", "shot"): (2, 2), ("the", "crazy", "one?"): (2, 1),
                 ("wildest", "dreams?"): (1, 1), ("Good.",): (1, 0), ("is", "nuts.", "Good."): (1, 1)}
        for texts, expected in cases.items():
            self.assertEqual(cards.trailing_split(list(texts)), expected, texts)

    def test_big_words_hang_from_the_picture_top_small_words_sit_under_it(self):
        states, compositor, records = cards.plan_keyword_cards(
            self.states, self.plans, PORTRAIT, self.analyses, self.style, HORIZON)
        self.assertEqual((records[0]["text"], records[0]["lead"], records[0]["picture"]),
                         ("We got", "one shot", [370, 910]))
        last = states[-1]
        self.assertEqual([w.text for w in last.rendered_words], ["We", "got", "one", "shot"])
        self.assertEqual({w.resolved_color for w in last.rendered_words}, {HORIZON.text_color})
        big, small = last.rendered_words[:2], last.rendered_words[2:]
        # The big line rises out of the bar above the picture; the small line's
        # baseline sits under the picture's bottom edge, centred.
        x0, y0, x1, _ = records[0]["card"]
        self.assertLess(y0, 370)
        self.assertGreater(big[0].y, 370)
        self.assertAlmostEqual(x0, PORTRAIT.width * (1 - HORIZON.layout.max_width_ratio) / 2, delta=1)
        self.assertAlmostEqual(x1, PORTRAIT.width * (1 + HORIZON.layout.max_width_ratio) / 2, delta=2)
        self.assertEqual({w.y for w in small}, {910 + round(PORTRAIT.width * HORIZON.lead_in.gap_ratio)})
        self.assertAlmostEqual(sum(w.x for w in small) / 2, PORTRAIT.width / 2, delta=40)
        # Big words behind the person, small words in front, all flat.
        block = compositor["headline_blocks"][0]
        self.assertEqual(dict(block["states"])[last.start], (0, 1))
        self.assertEqual(dict(block["card_states"])[last.start], (0, 1, 2, 3))

    def test_big_words_a_person_would_hide_go_down_and_the_next_group_follows(self):
        # This person covers the right third of the frame: all of "got".
        analyses = [letterboxed(t / 10, person=person_in_centre(90, 160)) for t in range(14)]
        _, _, records = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, analyses, self.style, HORIZON)
        self.assertEqual((records[0]["text"], records[0]["lead"]), ("", "We got"))
        self.assertEqual(records[1]["lead"], "shot")

    def test_big_words_too_small_to_fit_go_down_and_the_rest_regroups(self):
        texts = ["towards", "our", "wildest", "dreams?"]
        plans = [plan(texts, step=.3)]
        states = [line(texts, 0., 1.3)]
        _, _, records = cards.plan_keyword_cards(states, plans, PORTRAIT, self.analyses, self.style, HORIZON)
        self.assertEqual([(r["text"], r.get("lead")) for r in records],
                         [("", "towards our"), ("wildest", "dreams?")])

    def test_words_that_stay_on_top_are_always_behind_the_person(self):
        states, compositor, records = cards.plan_keyword_cards(
            self.states, self.plans, PORTRAIT, self.analyses, self.style, HORIZON)
        self.assertEqual(records[0]["text"], "We got")
        self.assertEqual(dict(compositor["headline_blocks"][0]["states"])[states[-1].start], (0, 1))

    def test_words_cut_in_at_their_onsets_without_moving(self):
        states, _, _ = cards.plan_keyword_cards(
            self.states, self.plans, PORTRAIT, self.analyses, self.style, HORIZON)
        shown = [[w.text for w in s.rendered_words] for s in states if s.rendered_words]
        self.assertEqual(shown[0], ["We"])
        self.assertEqual([texts for texts in shown if len(texts) == 2][0], ["We", "got"])
        self.assertEqual(shown[-1], ["We", "got", "one", "shot"])
        for state in states:
            self.assertTrue(all(w.opacity == 1. and w.y_offset == 0 for w in state.rendered_words))
        positions = {(w.text, w.x, w.y) for s in states for w in s.rendered_words}
        self.assertEqual(len(positions), 4)

    def test_without_bars_the_lines_stay_inside_the_frame(self):
        full = [replace(a, lit_box=(0., 0., 1., 1.)) for a in self.analyses]
        states, _, records = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
        self.assertEqual(records[0]["picture"], [0, 1280])
        self.assertGreaterEqual(records[0]["card"][1], 0)
        small = states[-1].rendered_words[2:]
        self.assertLessEqual(max(w.y for w in small),
                             PORTRAIT.height - round(PORTRAIT.height * HORIZON.lead_in.bottom_margin_ratio))

    def test_full_frame_portrait_keeps_the_small_line_just_under_the_big_words(self):
        # Founder 2026-11-28: big words at the top and small words at the
        # bottom of a full-frame phone video made the eye jump; one place now.
        # With no head in the way (no person cut-out here).
        full = [replace(a, lit_box=(0., 0., 1., 1.), person_map=None)
                for a in self.analyses]
        states, _, records = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
        big_bottom = records[0]["card"][3]
        small = states[-1].rendered_words[2:]
        baseline = {w.y for w in small}
        self.assertEqual(len(baseline), 1)
        # Ascenders clear the big ink by a short gap; the pair stays in the top third.
        self.assertGreater(baseline.pop(), big_bottom)
        self.assertLess(max(w.y for w in small), big_bottom + HORIZON.lead_in.font_px(PORTRAIT) * 1.5)
        self.assertLess(max(w.y for w in small), PORTRAIT.height / 3)

    def test_the_small_line_never_moves_onto_the_head(self):
        # Rahul 2026-12-01: under the big words only when it clears the head.
        full = [replace(a, lit_box=(0., 0., 1., 1.)) for a in self.analyses]
        head = cards.shot_head_tops(full)[0][1]
        self.assertIsNotNone(head)
        states, _, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
        small = states[-1].rendered_words[2:]
        self.assertTrue(all(w.y > head * PORTRAIT.height for w in small))

    def test_with_a_face_the_small_line_never_lands_on_it(self):
        # Rahul 2026-12-01: big words stay at the top; the small line goes just
        # below the chin, one place per shot, never inside the face.
        from magic_hour_subtitles.core.models import FaceDirectionEvidence
        face = FaceDirectionEvidence((.4, .1, .6, .3), "front", .95)
        full = [replace(a, lit_box=(0., 0., 1., 1.), face_directions=(face,))
                for a in self.analyses]
        states, _, _ = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
        lines = {w.y for s in states for w in s.rendered_words[2:]}
        self.assertEqual(len(lines), 1)
        y = lines.pop()
        chin = .3 * PORTRAIT.height
        self.assertGreater(y, chin)  # below the chin, never on the face
        self.assertLess(y, chin + HORIZON.lead_in.font_px(PORTRAIT) * 2)

    def test_with_a_face_the_big_words_rest_on_the_head_or_stay_where_they_hang(self):
        # Rahul 2026-12-14: the words go up only as far as the speaker needs,
        # at most a quarter of their ink behind the head.
        from magic_hour_subtitles.core.models import FaceDirectionEvidence
        face = FaceDirectionEvidence((.4, .1, .6, .3), "front", .95)
        hanging = None
        # Covers sit well inside the 20% and 35% limits: text measures slightly
        # differently on Linux and Windows.
        for head_top, columns in ((.5, (30, 60)), (.18, (20, 70)), (.14, (28, 62))):
            person = np.zeros((160, 90), dtype=np.uint8)
            person[int(head_top * 160):, slice(*columns)] = 255
            full = [replace(a, person_map=person, foreground_map=person, map_width=90, map_height=160,
                            lit_box=(0., 0., 1., 1.), face_directions=(face,))
                    for a in self.analyses]
            head = cards.shot_head_tops(full)[0][1] * PORTRAIT.height
            _, _, records = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
            top, bottom = records[0]["card"][1], records[0]["card"][3]
            if head_top == .5:  # nothing in the way: where Horizon hangs them, 8% down
                hanging = records[0]["card"]
                self.assertGreater(top, .07 * PORTRAIT.height)
                continue
            self.assertNotEqual(records[0]["card"], hanging)
            self.assertLessEqual(bottom - head, .25 * (bottom - top) + 3)
            self.assertGreaterEqual(top, .03 * PORTRAIT.height - 2)

    def test_big_words_under_a_very_high_head_are_never_tiny(self):
        # A custom font on a close-up (2026-12-15): "reason," came out as
        # 31 px type in the corner, squeezed above a head 5% down.
        from magic_hour_subtitles.core.models import FaceDirectionEvidence
        face = FaceDirectionEvidence((.4, .1, .6, .3), "front", .95)
        for head_top in (.04, .06, .08, .1):
            for columns in ((20, 40), (28, 48), (30, 60), (40, 50)):
                person = np.zeros((160, 90), dtype=np.uint8)
                person[int(head_top * 160):, slice(*columns)] = 255
                full = [replace(a, person_map=person, foreground_map=person, map_width=90, map_height=160,
                                lit_box=(0., 0., 1., 1.), face_directions=(face,)) for a in self.analyses]
                _, _, records = cards.plan_keyword_cards(self.states, self.plans, PORTRAIT, full, self.style, HORIZON)
                for record in records:  # big enough, or all on the small line
                    self.assertTrue(not record["text"] or record["font_px"] >= 120, (head_top, columns, record))

    def test_words_over_a_cut_go_by_the_shot_they_are_mostly_seen_in(self):
        shots = [(0., .1), (2., None), (4., .4)]
        at = lambda start, end: cards._mostly_shown_in(SimpleNamespace(start=start, end=end), shots)
        self.assertEqual([at(.5, 1.5), at(1.95, 2.6), at(1., 2.1), at(1.9, 4.1), at(3.9, 9.)], [0, 1, 0, 1, 2])
        self.assertEqual(cards._mostly_shown_in(SimpleNamespace(start=1., end=2.), []), 0)


BILLBOARD = cards.BILLBOARD


def person_columns(*spans, width=160, height=90):
    mask = np.zeros((height, width), dtype=np.uint8)
    for left, right in spans:
        mask[:, left:right] = 255
    return mask


class AdaptiveBillboardTests(unittest.TestCase):
    def setUp(self):
        self.style, _ = resolve_visual_config(VIDEO, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())

    def records(self, texts, video=VIDEO, analyses=(), step=.2, card=BILLBOARD):
        plans = [plan(texts, step=step)]
        states = [line(texts, 0., len(texts) * step)]
        return cards.plan_keyword_cards(states, plans, video, list(analyses), self.style, card)[2]

    def analyses(self, *spans):
        return [frame(t / 10, person_columns(*spans)) for t in range(12)]

    def test_every_word_gets_its_own_card_even_short_leads_and_quick_words(self):
        records = self.records(["and", "one", "two", "three", "four"])
        self.assertEqual([r["text"] for r in records], ["and", "one", "two", "three", "four"])

    def test_classic_keeps_two_word_cards_after_a_short_lead(self):
        records = self.records(["and", "one", "two"], card=cards.BILLBOARD_CLASSIC)
        self.assertEqual([r["text"] for r in records], ["and one", "two"])

    def test_card_goes_opposite_one_person_and_reaches_one_letter_into_them(self):
        right = self.records(["we", "got", "time"], analyses=self.analyses((110, 150)))
        self.assertEqual(right[0]["side"], "left")
        edge = 110 * 1280 / 160
        self.assertGreater(right[0]["card"][2], edge)
        self.assertLess(right[0]["card"][2] - edge, right[0]["font_px"])
        left = self.records(["we", "got", "time"], analyses=self.analyses((10, 50)))
        self.assertEqual(left[0]["side"], "right")
        edge = 50 * 1280 / 160
        self.assertLess(left[0]["card"][0], edge)
        self.assertLess(edge - left[0]["card"][0], left[0]["font_px"])

    def test_no_person_or_several_people_centre_the_card(self):
        for analyses in ((), self.analyses(), self.analyses((10, 50), (110, 150))):
            record = self.records(["we", "got", "time"], analyses=analyses)[0]
            self.assertAlmostEqual((record["card"][0] + record["card"][2]) / 2, 640, delta=2)

    def test_a_person_with_no_room_beside_them_centres_the_card(self):
        record = self.records(["we", "got", "time"], analyses=self.analyses((30, 130)))[0]
        self.assertEqual(record["side"], "centre")

    def test_every_landscape_card_shares_one_top_line_and_its_block_one_size(self):
        records = self.records(["one", "two", "three", "wonderful", "day"], step=.7)
        self.assertEqual({r["card"][1] for r in records}, {round(720 * BILLBOARD.adaptive.top_line_ratio)})
        self.assertEqual(len({r["font_px"] for r in records}), 1)
        self.assertEqual(len({r["card"][3] - r["card"][1] for r in records}), 1)

    def test_a_person_near_the_middle_keeps_the_shots_side(self):
        video_plans = [plan(["we", "got"], start=0., step=.5), plan(["more", "time"], start=1., step=.5)]
        states = [line(["we", "got"], 0., 1.), line(["more", "time"], 1., 2.)]
        early = [frame(t / 10, person_columns((105, 145))) for t in range(10)]
        late = [frame(1 + t / 10, person_columns((60, 96))) for t in range(10)]
        records = cards.plan_keyword_cards(states, video_plans, VIDEO, early + late, self.style, BILLBOARD)[2]
        self.assertEqual({r["side"] for r in records}, {"left"})

    def test_cards_hold_one_lane_size_and_edge_within_a_shot(self):
        # Founder review 2026-11-17: no jitter within a scene. The person
        # drifts and the blocks' words differ in length, yet every card keeps
        # its anchored edge and size until a cut.
        texts = [["we", "got"], ["wonderful", "time"], ["remarkably", "so"]]
        video_plans = [plan(t, start=float(i), step=.5) for i, t in enumerate(texts)]
        states = [line(t, float(i), i + 1.) for i, t in enumerate(texts)]
        analyses = [frame(t / 10, person_columns((100 + t // 6, 150))) for t in range(30)]
        records = cards.plan_keyword_cards(states, video_plans, VIDEO, analyses, self.style, BILLBOARD)[2]
        self.assertEqual({r["side"] for r in records}, {"left"})
        self.assertEqual(len({r["font_px"] for r in records}), 1)
        self.assertEqual(len({r["card"][2] for r in records}), 1)

    def test_a_person_changing_sides_at_a_cut_moves_the_card(self):
        video_plans = [plan(["we", "got"], start=0., step=.5), plan(["more", "time"], start=1., step=.5)]
        states = [line(["we", "got"], 0., 1.), line(["more", "time"], 1., 2.)]
        early = [frame(t / 10, person_columns((110, 150))) for t in range(10)]
        late = [replace(frame(1 + t / 10, person_columns((10, 50))), scene_cut=t == 0) for t in range(10)]
        records = cards.plan_keyword_cards(states, video_plans, VIDEO, early + late, self.style, BILLBOARD)[2]
        self.assertEqual([records[0]["side"], records[-1]["side"]], ["left", "right"])

    def test_a_block_spanning_a_cut_changes_layout_at_the_cut(self):
        # One caption block runs across the cut at 0.75 s, inside its second word.
        texts = ["we", "got", "more", "time"]
        before = [frame(t / 20, person_columns((110, 150))) for t in range(15)]
        after = [replace(frame(t / 20, person_columns((10, 50))), scene_cut=t == 15) for t in range(15, 40)]
        records = self.records(texts, analyses=before + after, step=.5)
        self.assertEqual([(r["text"], r["start"], r["end"], r["side"]) for r in records],
                         [("we", 0., .5, "left"), ("got", .5, .75, "left"), ("got", .75, 1., "right"),
                          ("more", 1., 1.5, "right"), ("time", 1.5, 2., "right")])
        # Each side keeps one anchored edge, measured from its own shot's people.
        self.assertEqual(len({r["card"][2] for r in records[:2]}), 1)
        self.assertEqual(len({r["card"][0] for r in records[2:]}), 1)

    def test_portrait_card_sits_above_the_head_with_the_head_cutting_its_bottom(self):
        head = person_in_centre(90, 160)
        analyses = [frame(t / 10, np.where(np.arange(160)[:, None] >= 60, head, 0).astype(np.uint8)) for t in range(12)]
        records = self.records(["connotation?"], video=PORTRAIT, analyses=analyses, step=.6)
        record = records[0]
        self.assertEqual(record["text"], "connotation?")
        head_line = record["head_top"] * PORTRAIT.height if "head_top" in record else 60 / 160 * PORTRAIT.height
        self.assertGreater(record["card"][3], head_line)
        self.assertLess(record["card"][3] - head_line, .2 * (record["card"][3] - record["card"][1]))

    def test_portrait_card_over_a_high_head_starts_near_the_top(self):
        # Founder 2026-11-28 (Leclerc, head top 12.5%): no room above the head,
        # so the card starts ``crowded_top_ratio`` down, not across the face.
        head = person_in_centre(90, 160)
        analyses = [frame(t / 10, np.where(np.arange(160)[:, None] >= 20, head, 0).astype(np.uint8)) for t in range(12)]
        record = self.records(["formula"], video=PORTRAIT, analyses=analyses, step=.6)[0]
        self.assertEqual(record["card"][1], round(PORTRAIT.height * BILLBOARD.adaptive.crowded_top_ratio))
        self.assertLess(record["card"][1], round(PORTRAIT.height * BILLBOARD.layout.portrait_anchor_ratio))

    def test_a_little_room_above_the_head_never_squeezes_the_card(self):
        # 2026-11-30: after a cut "as" drew at 5% of the height in a sliver above
        # the head; with too little room the card keeps its size and goes high.
        head = person_in_centre(90, 160)
        for top in (20, 24, 28):
            analyses = [frame(t / 10, np.where(np.arange(160)[:, None] >= top, head, 0).astype(np.uint8))
                        for t in range(12)]
            record = self.records(["as"], video=PORTRAIT, analyses=analyses, step=.6)[0]
            height = record["card"][3] - record["card"][1]
            self.assertGreater(height, .5 * BILLBOARD.layout.portrait_max_height_ratio * PORTRAIT.height, top)

    def test_cards_appear_whole_with_no_wipe(self):
        self.assertEqual(BILLBOARD.motion.kind, "cut")
        self.assertEqual(cards.BILLBOARD_CLASSIC.motion.kind, "cut")


class StressFrameBoundsTests(unittest.TestCase):
    """Stress renders 2026-11-30: every word, with its effect padding, stays in the frame."""

    def assert_inside(self, video, card, texts):
        from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
        style, _ = resolve_visual_config(video, StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC), LayoutConfig())
        plans, states = [plan(texts, step=.3)], [line(texts, 0., .3 * len(texts) + .2)]
        analyses = [frame(t / 10, np.zeros((160, 90) if video.height > video.width else (90, 160), dtype=np.uint8))
                    for t in range(12)]
        out, _, _ = cards.plan_keyword_cards(states, plans, video, analyses, style, card)
        for state in out:
            bounds = measure_rendered_state_bounds(style, state)
            if bounds is not None:
                self.assertGreaterEqual(min(bounds[:2]), 0, (texts, bounds))
                self.assertLessEqual(bounds[2], video.width, (texts, bounds))
                self.assertLessEqual(bounds[3], video.height, (texts, bounds))

    def test_a_long_lead_in_on_a_4k_portrait_stays_inside(self):
        # "Automatically" led a Skyline group 27 px past the left edge.
        self.assert_inside(VideoInfo(2160, 3840, 30., 4.), WORDS, ["Automatically", "trolled"])

    def test_horizon_on_a_short_wide_frame_keeps_its_small_line_inside(self):
        # 1280x534: "People"'s descender and padding reached 3 px below the frame.
        self.assert_inside(VideoInfo(1280, 534, 24., 4.), cards.HORIZON, ["People", "look", "at", "Sonny"])


class BlazeMotionTests(unittest.TestCase):
    """Blaze: one big word per group, spring motion, poster layout."""

    video = SimpleNamespace(width=720, height=1280, fps=30.)

    def test_groups_end_at_their_first_content_word(self):
        self.assertEqual(cards.content_word_split("We're gonna finally release the files!".split()), (2, 1))
        self.assertEqual(cards.content_word_split("is going to be there!".split()), (4, 1))
        self.assertEqual(cards.content_word_split(["Everything"]), (0, 1))
        # At most four small words, as the reference's longest small line.
        self.assertEqual(cards.content_word_split("and I had, was that our".split()), (4, 1))

    def test_block_first_group_is_upper_case_later_groups_lower(self):
        self.assertEqual(cards._cased("finally", cards.BLAZE, 0), "FINALLY")
        self.assertEqual(cards._cased("Release", cards.BLAZE, 1), "release")

    def _frames(self, start, end, onset, enter_from="head"):
        choice = cards.CardChoice(0, "FINALLY", start, end, (onset,), (("We're", start),), enter_from=enter_from)
        geometry = cards.CardGeometry(font_px=100, words=(("FINALLY", 360),), baseline=300, card=(80, 220, 640, 320))
        return cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)

    @staticmethod
    def _at(segments, time, index=0):
        return next(shown for a, b, _, shown in segments if a - 1e-6 <= time < b - 1e-6)[index][1]

    def test_the_head_word_rises_from_below_large_tilted_blurred_and_opaque(self):
        segments = self._frames(0., 2., .5)
        opacity = next(shown for a, b, _, shown in segments if a - 1e-6 <= .5 < b - 1e-6)[0][0]
        first = self._at(segments, .5)
        self.assertEqual(opacity, 1.)  # opaque from its first frame
        self.assertGreater(first.dy, 20)  # from below (section 2)
        self.assertLess(abs(first.dx), 10)  # straight up, only the poster's sway sideways
        self.assertGreater(first.rotation, 1.5)  # tilted clockwise
        self.assertGreater(first.scale, 1.05)  # larger
        self.assertGreater(first.blur, 2)  # blurred
        self.assertGreater(first.motion_blur, 5)  # smeared by its speed

    def test_a_red_chest_word_rises_and_floats_and_a_white_one_slides_in_and_stays(self):
        red = self._frames(0., 3., .5, enter_from="chest")
        first, late, later = self._at(red, .5), self._at(red, 1.6), self._at(red, 2.6)
        self.assertGreater(first.dy, 20)  # from below (section 3)
        self.assertLess(later.dy, late.dy)  # floats up
        choice = cards.CardChoice(0, "files", 0., 3., (.5,), (("the", 0.),), color="#FFFFFF", enter_from="chest")
        geometry = cards.CardGeometry(font_px=100, words=(("files", 360),), baseline=300, card=(80, 220, 640, 320))
        white = cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
        first, late, later = self._at(white, .5), self._at(white, 1.6), self._at(white, 2.6)
        self.assertLess(first.dx, -40)  # from the left (section 4)
        self.assertEqual(first.dy, 0.)
        for now, after in zip((late.dx, late.dy, late.rotation), (later.dx, later.dy, later.rotation)):
            self.assertAlmostEqual(now, after, delta=.3)  # stays (only the spring's last fraction of a pixel)
        self.assertLess(abs(late.dx), 1)

    def test_every_word_sways_together_on_the_video_clock(self):
        head = self._frames(0., 4., .2, enter_from="head")
        chest = self._frames(0., 4., .9, enter_from="chest")
        for time in (3.0, 3.3, 3.6):  # long after both entrances have stopped rocking
            self.assertAlmostEqual(self._at(head, time).rotation, self._at(chest, time).rotation, delta=.05)
        spring = cards.BLAZE.motion.spring
        rotations = [self._at(head, t).rotation for t in np.arange(2.2, 3.8, 1 / 30)]
        self.assertAlmostEqual(max(rotations), spring.rest_tilt_deg + spring.sway_deg, delta=.1)
        self.assertAlmostEqual(min(rotations), spring.rest_tilt_deg - spring.sway_deg, delta=.1)

    def test_the_sway_is_timed_from_the_poster_start(self):
        spring = cards.BLAZE.motion.spring
        geometry = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        rotations = []
        for poster_start in (0., .5):
            choice = cards.CardChoice(0, "x", poster_start, poster_start + 4., (poster_start,),
                                      enter_from="head", poster_start=poster_start)
            segments = cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
            rotations.append(self._at(segments, poster_start + 3.))
        self.assertAlmostEqual(rotations[0].rotation, rotations[1].rotation, delta=.01)

    def test_every_frame_of_the_video_clock_moves_smoothly(self):
        segments = self._frames(.013, 3., .5)  # a card starting off the clock
        frames = [(a, shown[0][1]) for a, _, _, shown in segments if 1.2 <= a < 2.5 and shown]
        self.assertTrue(all(abs(a * 30 - round(a * 30)) < 1e-6 for a, _ in frames))  # on the clock
        xs = np.array([t.dx for _, t in frames])
        # No jumps: speed changes gradually (the sway alone bends it by about .09 px a frame; a jump is pixels).
        self.assertLess(np.abs(np.diff(xs, 2)).max(), .3)
        self.assertTrue(any(t.dx != round(t.dx) for _, t in frames))  # sub-pixel

    def test_the_heads_small_words_rise_from_below_then_stay(self):
        segments = self._frames(0., 3., .5)
        first, late, later = (self._at(segments, t, 1) for t in (0., 1.6, 2.6))  # "We're", from 0 s
        self.assertGreater(first.dy, 10)  # from below (section 1)
        for now, after in zip((late.dx, late.dy, late.rotation), (later.dx, later.dy, later.rotation)):
            self.assertAlmostEqual(now, after, delta=.3)  # no float (only the spring's last fraction of a pixel)
        self.assertLess(abs(late.dy), 1)

    def test_the_block_stays_whole_to_its_last_frame(self):
        segments = self._frames(0., 2., .5)
        shown_words = [len(shown) for a, _, _, shown in segments if a >= .5 - 1e-6]
        self.assertTrue(all(count == 2 for count in shown_words))  # no blink before it cuts out

    def test_a_late_word_settles_before_the_card_ends(self):
        segments = self._frames(0., 1., .9)
        last = segments[-1][3][0][1]
        self.assertLess(last.blur, .5)  # sharp before the card ends

    def _poster(self, head_top=.35, chin=.46):
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "FINALLY", 0., 1., (.4,), (("We're", 0.), ("gonna", .2))), g, True),
                (cards.CardChoice(0, "release", 1., 1.5, (1.,)), g, True),
                (cards.CardChoice(0, "files!", 1.5, 2., (1.7,), (("the", 1.5),)), g, True)]
        return cards._poster_cards(page, self.video, [(0., head_top)], [(0., chin)], cards.BLAZE)

    def test_the_poster_puts_the_first_word_at_the_head_and_the_rest_under_the_chin(self):
        top, release, files = self._poster()
        self.assertEqual({c.end for c, _, _ in (top, release, files)}, {2.})  # held until the poster ends
        ink_h = top[1].card[3] - top[1].card[1]
        head = .35 * 1280
        self.assertAlmostEqual(top[1].card[3], head + .45 * ink_h, delta=2)  # behind the top of the head
        # Its ink starts 3% of the height above the face boxes' bottom (the reference's release).
        self.assertAlmostEqual(release[1].card[1], (.46 - .03) * 1280, delta=2)
        self.assertGreater(files[1].card[1], release[1].card[1])  # overlaps the bottom of "release"
        self.assertEqual(files[0].color, "#FFFFFF")  # the second chest word is white
        self.assertEqual([b for _, _, b in (top, release, files)], [True, False, False])  # chest in front
        for _, g, _ in (top, release):  # centred on the frame ("files!" is centred with its inline "the")
            self.assertAlmostEqual((g.card[0] + g.card[2]) / 2, 360, delta=2)

    def test_a_poster_holds_through_a_short_pause_but_not_across_a_cut(self):
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))

        def first_end(next_start, cuts=()):
            page = [(cards.CardChoice(0, "FINALLY", 0., 1., (.4,)), g, True),
                    (cards.CardChoice(1, "release", next_start, next_start + 1., (next_start,)), g, True)]
            return cards._poster_cards(page, self.video, [(0., .35)], [(0., .46)], cards.BLAZE, cuts=cuts)[0][0].end

        self.assertAlmostEqual(first_end(1.05), 1.05)
        self.assertAlmostEqual(first_end(1.5), 1.)  # a real silence stays empty
        self.assertAlmostEqual(first_end(1.05, cuts=(1.02,)), 1.)

    def test_a_lower_case_head_word_tucks_by_its_x_height(self):
        """"contract." lost its short letters behind the hair when the tuck was a
        share of its ascender-tall ink."""
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        heads = {}
        for text in ("CONTRACT.", "contract."):
            page = [(cards.CardChoice(0, text, 0., 1., (.4,)), g, True)]
            (_, heads[text], _), = cards._poster_cards(page, self.video, [(0., .35)], [(0., .46)], cards.BLAZE)
        head = .35 * 1280
        caps, lower = heads["CONTRACT."], heads["contract."]
        self.assertAlmostEqual(caps.card[3], head + .45 * (caps.card[3] - caps.card[1]), delta=2)
        x_height = .55 * (lower.card[3] - lower.card[1])  # "t" stands well above the short letters
        self.assertLess(lower.baseline - head, .45 * (lower.card[3] - lower.card[1]) - 5)
        self.assertGreater(lower.baseline - head, .45 * x_height - 5)

    def test_small_words_overlap_their_big_word_or_sit_inline_to_its_left(self):
        top, _, files = self._poster()
        # Baseline just above the head word's ink, which is drawn over them and
        # hides only their lower edge (descenders and the bottom of round letters).
        self.assertAlmostEqual(top[1].lead_baseline, top[1].card[1] - .006 * 1280, delta=1)
        (_, the_x, _), = files[1].lead_slots
        self.assertLess(the_x, files[1].card[0])  # "the" left of "files!"
        self.assertLess(files[1].lead_baseline, files[1].baseline)

    def test_a_head_word_still_hidden_at_the_top_margin_comes_in_front(self):
        person = np.zeros((128, 72))  # a high head: no room above it under the top margin
        person[int(.12 * 128):, 24:48] = 1.
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "HE", 0., 1., (.4,), (("and", 0.),)), g, True)]
        (_, head, behind), = cards._poster_cards(page, self.video, [(0., .12)], [(0., .3)], cards.BLAZE,
                                                 [(0., person)])
        self.assertGreater(cards._hidden_share(person, head.card, self.video), .35)
        self.assertFalse(behind)  # readable in front of the person
        (_, _, behind), = cards._poster_cards(page, self.video, [(0., .12)], [(0., .3)], cards.BLAZE)
        self.assertTrue(behind)  # without a person map: behind, as the reference

    def test_a_poster_over_a_cut_goes_by_the_shot_it_is_mostly_seen_in(self):
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "HE", .4, 1.4, (.4,), (("and", .4),)), g, True)]

        def behind(cut, before, after):
            (_, _, result), = cards._poster_cards(page, self.video, [(0., .35), (cut, .35)],
                                                  [(0., before), (cut, after)], cards.BLAZE)
            return result
        self.assertTrue(behind(.6, None, .52))   # just before the cut to a face: never over the face
        self.assertFalse(behind(.6, .52, None))  # just before the cut to hands or a product
        self.assertTrue(behind(1.2, .52, None))  # mostly on the face it starts on
        self.assertFalse(behind(2., None, .52))  # the cut comes after the poster

    def test_a_head_word_with_room_above_the_head_stays_behind(self):
        person = np.zeros((128, 72))
        person[int(.35 * 128):, 30:43] = 1.  # a head 130 px wide, as the reference's
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "HE", 0., 1., (.4,), (("and", 0.),)), g, True)]
        (_, head, behind), = cards._poster_cards(page, self.video, [(0., .35)], [(0., .52)], cards.BLAZE,
                                                 [(0., person)])
        self.assertTrue(behind)  # tucked 45% under the head top: its upper half reads
        self.assertLessEqual(cards._hidden_share(person, head.card, self.video), .35)
        (_, _, behind), = cards._poster_cards(page, self.video, [(0., .35)], [(0., None)], cards.BLAZE,
                                              [(0., person)])
        self.assertFalse(behind)  # no face in the shot (hands, products): in front

    def test_a_short_head_word_on_a_close_up_comes_in_front(self):
        person = np.zeros((128, 72))
        person[int(.35 * 128):, 22:50] = 1.  # a close-up head wider than "HE"
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "HE", 0., 1., (.4,), (("and", 0.),)), g, True)]
        (_, head, behind), = cards._poster_cards(page, self.video, [(0., .35)], [(0., .52)], cards.BLAZE,
                                                 [(0., person)])
        self.assertGreater(cards._hidden_share(person, head.card, self.video), .35)
        self.assertFalse(behind)

    def test_a_wide_picture_slides_a_hidden_head_word_beside_the_head(self):
        """"WORKED" on a landscape close-up was drawn across the speaker's forehead."""
        wide = SimpleNamespace(width=1280, height=720)
        person = np.zeros((72, 128))
        person[int(.05 * 72):, 45:72] = 1.  # head near the top of the frame, left of centre
        g = cards.CardGeometry(font_px=100, words=(("x", 640),), baseline=200, card=(400, 120, 880, 200))

        def head_word(lead, who=person):
            page = [(cards.CardChoice(0, "KIDS", 0., 1., (.4,), lead), g, True)]
            return cards._poster_cards(page, wide, [(0., .05)], [(0., .55)], cards.BLAZE, [(0., who)])[0]

        _, head, behind = head_word((("So", 0.), ("to", .1)))
        self.assertTrue(behind)
        self.assertLessEqual(cards._hidden_share(person, head.card, wide), .1)
        self.assertGreater(head.card[0], 640)  # the side nearer its usual place
        self.assertLess(head.card[2], 1280)
        self.assertTrue(all(slot > 640 for _, slot, _ in head.lead_slots))  # its small words go with it
        everywhere = np.ones((72, 128))  # no room on either side: in front, centred, as before
        _, head, behind = head_word((), everywhere)
        self.assertFalse(behind)
        self.assertAlmostEqual((head.card[0] + head.card[2]) / 2, 640, delta=2)

    def test_the_person_map_is_the_share_of_samples_while_the_head_word_shows(self):
        samples = cards.person_samples([
            SimpleNamespace(timestamp=1., scene_cut=False, person_map=np.zeros((2, 2), np.uint8)),
            SimpleNamespace(timestamp=0., scene_cut=False, person_map=np.full((2, 2), 255, np.uint8)),
            SimpleNamespace(timestamp=.5, scene_cut=False, person_map=None),
            SimpleNamespace(timestamp=2., scene_cut=False, person_map=np.full((2, 2), 255, np.uint8))])
        self.assertEqual([t for t, _ in samples], [0., 1., 2.])
        self.assertEqual(cards._person_map_between(samples, 0., 1.).tolist(), [[.5, .5], [.5, .5]])
        # No cut needed: a later window sees only its own samples.
        self.assertEqual(cards._person_map_between(samples, 1.5, 2.5).tolist(), [[1., 1.], [1., 1.]])
        # Between samples: the last one before the window.
        self.assertEqual(cards._person_map_between(samples, 1.2, 1.4).tolist(), [[0., 0.], [0., 0.]])
        self.assertIsNone(cards._person_map_between([], 0., 1.))

    def test_a_head_that_bobs_up_mid_poster_lifts_the_head_word(self):
        low, high = np.zeros((128, 72)), np.zeros((128, 72))
        low[int(.35 * 128):, 30:43], high[int(.25 * 128):, 30:43] = 1., 1.
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "FINALLY", 0., 2., (.4,)), g, True)]
        samples = [(0., low), (.5, low), (1., low), (1.5, high)]  # up in a quarter of the poster
        (_, head, _), = cards._poster_cards(page, self.video, [(0., .35)], [(0., .52)], cards.BLAZE, samples)
        (_, still, _), = cards._poster_cards(page, self.video, [(0., .35)], [(0., .52)], cards.BLAZE,
                                             samples[:3])
        self.assertAlmostEqual(head.card[1] - still.card[1], -(44 - 32) / 128 * 1280, delta=2)  # map rows

    def test_the_picture_is_the_lit_part_of_the_frame_while_the_poster_shows(self):
        boxed = np.zeros((100, 100), np.uint8)
        boxed[13:87, :] = 120  # letterbox bars 13% top and bottom
        pillar = np.zeros((100, 100), np.uint8)
        pillar[13:87, 22:78] = 120  # and pillarbox bars from 9.5 s, as the song clip's
        noise = np.full((100, 100), 120, np.uint8)
        noise[:2, :] = 0  # a 2% dark edge is no bar
        samples = cards.picture_samples([
            SimpleNamespace(timestamp=t, lit_box=lit_box(m), gray_map=None)
            for t, m in ((0., boxed), (5., boxed), (9.5, pillar), (11., pillar), (20., noise))])
        video = SimpleNamespace(width=1000, height=500)
        self.assertEqual(cards._picture_between(samples, 0., 6., video), (0, 65, 1000, 435))
        self.assertEqual(cards._picture_between(samples, 9.5, 12., video), (220, 65, 780, 435))
        self.assertEqual(cards._picture_between(samples, 4., 10., video), (0, 65, 1000, 435))  # the union
        self.assertEqual(cards._picture_between(samples, 20., 21., video), (0, 0, 1000, 500))
        self.assertEqual(cards._picture_between([], 0., 1., video), (0, 0, 1000, 500))

    def test_a_letterboxed_poster_is_laid_out_inside_the_picture(self):
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "UNTIL", 0., 1., (.4,), (("you", 0.),)), g, True),
                (cards.CardChoice(0, "ring", 1., 2., (1.2,)), g, True)]
        bars = [(0., (.22, .13, .78, .87))]
        full = cards._poster_cards(page, self.video, [(0., .1)], [(0., .3)], cards.BLAZE)
        boxed = cards._poster_cards(page, self.video, [(0., .1)], [(0., .3)], cards.BLAZE, (), bars)
        for (_, geometry, _), (_, wide, _) in zip(boxed, full):
            x0, y0, x1, y1 = geometry.card
            self.assertGreaterEqual(x0, .22 * 720)
            self.assertLessEqual(x1, .78 * 720)
            self.assertGreaterEqual(min(y0, geometry.lead_baseline or y0), .13 * 1280)
            self.assertLessEqual(y1, .87 * 1280)
            self.assertLess(geometry.font_px, wide.font_px)  # fitted to the picture's width

    def test_a_chest_words_small_words_sit_into_it(self):
        g = cards.CardGeometry(font_px=100, words=(("x", 360),), baseline=300, card=(80, 220, 640, 320))
        page = [(cards.CardChoice(0, "EVERYTHING", 0., 1., (.4,)), g, True),
                (cards.CardChoice(0, "there!", 1., 2., (1.6,), (("is", 1.), ("going", 1.2), ("to", 1.3), ("be", 1.4))),
                 g, True)]
        _, (_, there, _) = cards._poster_cards(page, self.video, [(0., .35)], [(0., .52)], cards.BLAZE)
        # "is going to be" over "there!": baseline 23 px into its ink at 1280.
        self.assertAlmostEqual(there.lead_baseline, there.card[1] + .018 * 1280, delta=1)
        self.assertGreater(there.card[1], (.52 - .03) * 1280 + 10)  # below its small words at the chest place

    def test_the_chest_words_share_one_size(self):
        _, release, files = self._poster()
        self.assertEqual(release[1].font_px, files[1].font_px)  # "files!" no bigger than "release"

    def test_big_words_share_one_size_unless_too_wide(self):
        words = [g for _, g, _ in self._poster()]
        shared = max(g.font_px for g in words)  # the capital-height size
        ink_h = words[2].card[3] - words[2].card[1]
        self.assertGreater(ink_h, .094 * 1280)  # "files!" keeps the capital height
        for g in words:
            width = g.card[2] - g.card[0]
            self.assertLessEqual(width, .78 * 720 + 1)  # never past 78% of the width (the reference's)
            if g.font_px < shared:  # narrowed only to fit: then exactly that width (whole font sizes)
                self.assertAlmostEqual(width, .78 * 720, delta=6)


class BlazeGroupingTests(unittest.TestCase):
    def test_only_short_contractions_are_filler(self):
        self.assertEqual(cards.content_word_split("We're gonna finally".split()), (2, 1))
        self.assertEqual(cards.content_word_split("and everything's going".split()), (1, 1))


class FootageTintTests(unittest.TestCase):
    """Blaze's red follows the footage's brightness, as measured on the reference."""

    def _screen(self, caption, frame):
        from PIL import Image
        from magic_hour_subtitles._5_render.compositor import _tint_by_footage
        return np.array(_tint_by_footage(Image.fromarray(caption, "RGBA"), frame,
                                         [(0, 1, cards.BLAZE.text_color, cards.BLAZE.footage_tint)]))

    def test_the_red_follows_the_footage_as_the_reference(self):
        caption = np.zeros((20, 40, 4), np.uint8)
        caption[5:15, 5:35] = (0xE7, 0x00, 0x01, 255)
        caption[2:4, 5:35] = (255, 255, 255, 255)  # a white small word
        frame = np.zeros((20, 40, 3), np.uint8)
        frame[:, :20] = (16, 16, 16)  # dark footage (BGR)
        frame[:, 20:] = (190, 190, 190)  # bright footage
        out = self._screen(caption, frame).astype(int)
        # The reference's letter fill over footage of luma 0-31: (254, 108, 110);
        # over 160-191: (252, 0, 0).
        self.assertLessEqual(np.abs(out[10, 8, :3] - (254, 108, 110)).max(), 2)
        self.assertLessEqual(np.abs(out[10, 32, :3] - (252, 0, 0)).max(), 2)
        self.assertEqual(tuple(out[3, 8]), (255, 255, 255, 255))  # white words untouched

    def test_a_shaded_text_pixel_keeps_its_shade_and_alpha(self):
        caption = np.zeros((4, 4, 4), np.uint8)
        caption[...] = (116, 0, 1, 128)  # half-covered edge pixel: half the text colour
        out = self._screen(caption, np.full((4, 4, 3), 128, np.uint8))
        knots = cards.BLAZE.footage_tint
        full = np.array([np.interp(128., [k[0] for k in knots], [k[1][c] for k in knots]) for c in range(3)])
        self.assertLessEqual(np.abs(out[0, 0, :3] - full * 116 / 231).max(), 2)  # half the tinted colour
        self.assertEqual(out[0, 0, 3], 128)

    # Exact output pinned, so speed work on the tint cannot shift a single
    # pixel: Blaze red and a white word with anti-aliased edges, at the frame's
    # edge and away from it, over noisy footage (and footage of another size).
    PINNED_TINT_HASHES = [
        "a2264ce65654214e4775e5af2c2f79a1e337dbdcd350f64d0a97b5cd9f344f0d",
        "9c26e5e781dae7f3a18a3b82cced8b61278f93302824fd7ceba29ac225a8fbc0",
        "d472a8e022f81a6a8b2e0666ada222314351209db818c99f563fce9b7b7b87e1",
        "55873fecc61a79e87ca550c7072e38ccdd7ecb600ace286fe4717952a97c42b0",
    ]  # from the code before the speed work

    @staticmethod
    def pinned_tint_case(case):
        import cv2
        rng = np.random.default_rng(case)
        caption = np.zeros((120, 200, 4), np.uint8)
        origin = [(20, 70), (-9, 20), (150, 125), (60, 60)][case]
        if case != 3:
            cv2.putText(caption, "BLAZE", origin, cv2.FONT_HERSHEY_DUPLEX, 1.4, (0xE7, 0x00, 0x01, 255), 3, cv2.LINE_AA)
            cv2.putText(caption, "we're", (origin[0], origin[1] - 35), cv2.FONT_HERSHEY_DUPLEX, .7,
                        (255, 255, 255, 255), 1, cv2.LINE_AA)
        size = (120, 200) if case != 2 else (240, 400)
        return caption, rng.integers(0, 256, (*size, 3), dtype=np.uint8)

    def test_tint_output_is_pinned(self):
        import hashlib
        for case, expected in enumerate(self.PINNED_TINT_HASHES):
            with self.subTest(case=case):
                out = self._screen(*self.pinned_tint_case(case))
                self.assertEqual(hashlib.sha256(out.tobytes()).hexdigest(), expected)

class BlazeGlowTests(unittest.TestCase):
    video = SimpleNamespace(width=720, height=1280, fps=30.)

    def _first(self, colour=None):
        choice = cards.CardChoice(0, "there!", 0., 2., (.5,), (("is", 0.),), color=colour, enter_from="chest")
        geometry = cards.CardGeometry(font_px=170, words=(("there!", 360),), baseline=800, card=(80, 700, 640, 820))
        segments = cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
        shown = next(shown for a, b, _, shown in segments if a - 1e-6 <= 1. < b - 1e-6)
        return shown[0][1], shown[1][1]  # big word, small word

    def test_only_the_head_word_glows_red_and_white_words_have_no_edge(self):
        big, small = self._first()  # a red chest word and its small words
        self.assertIsNone(big.glow_color)  # the chest's red words have no glow ("there!")
        self.assertIsNone(small.glow_color)  # no dark edge on white words
        choice = cards.CardChoice(0, "FINALLY", 0., 2., (.5,), (("We're", 0.),), enter_from="head")
        geometry = cards.CardGeometry(font_px=170, words=(("FINALLY", 360),), baseline=400, card=(80, 300, 640, 420))
        shown = next(s for a, b, _, s in cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
                     if a - 1e-6 <= 1. < b - 1e-6)
        head, lead = shown[0][1], shown[1][1]
        self.assertEqual((head.glow_color, head.glow_sigma, head.glow_alpha), ("#FF3C32", 6.98, .56))
        self.assertIsNone(lead.glow_color)

    def test_a_white_chest_word_has_no_edge(self):
        big, _ = self._first("#FFFFFF")
        self.assertIsNone(big.glow_color)


class BlazePacingTests(unittest.TestCase):
    video = SimpleNamespace(width=720, height=1280, fps=30.)

    def test_a_later_group_shows_once_the_previous_big_word_is_said(self):
        texts = "We're gonna finally release the files".split()
        state = line(texts, 0., 2.4)
        choices = cards.choose_cards([plan(texts)], [state], cards.BLAZE)
        self.assertEqual([c.text for c in choices], ["FINALLY", "release", "files"])
        head, release, files = choices
        # Words are .4 s apart; a big word counts as said .25 s after it starts:
        # "finally" (.8) by 1.05, "release" (1.2) by 1.45.
        self.assertAlmostEqual(release.start, 1.05)  # not at its own onset, 1.2
        self.assertAlmostEqual(files.start, 1.45)  # "the" shows as "release" is said, not at 1.6
        self.assertAlmostEqual(files.lead[0][1], 1.45)
        self.assertAlmostEqual(files.onsets[0], 1.55)  # its big word just after (not 2.0)
        self.assertAlmostEqual(head.onsets[0], .8)  # the head word keeps its spoken onset

    def test_the_heads_small_words_come_in_together_and_grow_as_one_line(self):
        texts = "We're gonna finally".split()
        head = cards.choose_cards([plan(texts)], [line(texts, 0., 1.2)], cards.BLAZE)[0]
        self.assertEqual([t for _, t in head.lead], [0., 0.])  # one line, at once
        geometry = cards.CardGeometry(font_px=150, words=(("FINALLY", 360),), baseline=500, card=(60, 400, 660, 520),
                                      lead_slots=(("We're", 250, 80), ("gonna", 470, 80)), lead_baseline=410)
        choice = replace(head, enter_from="head")
        shown = next(s for a, b, _, s in cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
                     if a - 1e-6 <= 0. < b - 1e-6)
        left, right = shown[1][1], shown[2][1]
        self.assertLess(left.dx, 0)  # pushed apart about the line's centre (360), so they never overlap
        self.assertAlmostEqual(left.dx, -right.dx, delta=.02)


class BlazeEntranceCurveTests(unittest.TestCase):
    """Each section's entrance follows the reference's own per-frame curve."""

    video = SimpleNamespace(width=720, height=1280, fps=30.)

    def test_the_heads_small_words_rise_like_the_reference_with_no_bounce(self):
        choice = cards.CardChoice(0, "FINALLY", 0., 3., (2.,), (("We're", 0.),), enter_from="head")
        geometry = cards.CardGeometry(font_px=150, words=(("FINALLY", 360),), baseline=500, card=(60, 400, 660, 520))
        segments = cards._spring_frames(choice, geometry, 30., cards.BLAZE, self.video)
        dys = [next(s for a, b, _, s in segments if a - 1e-6 <= k / 30 < b - 1e-6)[1][1].dy for k in range(8)]
        # Reference "We're gonna" (px below its place): 114, 36, 0 at 1280, then
        # it bounces 40 px past; Rahul wants the rise only, so it stays at 0.
        reference = [114, 36, 0, 0, 0, 0, 0, 0]
        for ours, theirs in zip(dys, reference):
            self.assertAlmostEqual(ours, theirs, delta=12)  # mid-frame sampling of a fast curve
