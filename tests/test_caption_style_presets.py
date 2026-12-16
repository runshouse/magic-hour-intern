from __future__ import annotations

import unittest
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from magic_hour_subtitles._3_creative.style.caption_style_presets import (
    CAPTION_STYLE_PRESETS,
    CaptionStylePresetName,
    apply_caption_style_preset,
    caption_style_preset_metadata,
    resolve_caption_style_preset,
)
from magic_hour_subtitles._3_creative.typography.font_profiles import FontCategory
from magic_hour_subtitles.cli import main
from magic_hour_subtitles._4_layout.layout import LayoutEngine, resolve_visual_config
from magic_hour_subtitles.core.models import (
    LayoutConfig,
    PipelineConfig,
    StyleConfig,
    VideoInfo,
    Word,
)
from magic_hour_subtitles.pipeline import run_pipeline
from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
from magic_hour_subtitles._3_creative.style.style_behavior import resolve_pipeline_style
from magic_hour_subtitles.core.contracts import ContentCategory
from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, resolve_font_pair
from scripts.benchmark.evaluate_caption_style_presets import HERO_INDEX, SAMPLE_TEXT, shared_caption_plan
from magic_hour_subtitles.core.contracts import CaptionStyleMode


class CaptionStylePresetTests(unittest.TestCase):
    def setUp(self):
        self.video = VideoInfo(720, 1280, 30.0, 4.0)
        self.base_style, _ = resolve_visual_config(
            self.video,
            StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC),
            LayoutConfig(position="bottom-center-safe"),
        )

    def test_preset_names_and_resolution_are_deterministic(self):
        expected = (
            "clean-editorial",
            "tech-premium",
            "educational-focus",
            "social-punch",
            "sports-hype",
            "cinematic-minimal",
            "creator-story",
            "creator-casual",
            "podcast-short-clean",
            "podcast-short-editorial",
            "podcast-short-calligraphy",
            "podcast-short-signature",
            "universal-fallback",
            "normal-subtitle",
            "redline_kinetic",
            "sara",
            "ezra",
            "glow_script",
            "pastor",
            "billboard",
            "skyline",
            "horizon",
            "eclipse",
            "overdrive",
            "blaze",
            "luxe",
            "swatch",
            "caret",
            "spotlight",
            "hush",
        )
        self.assertEqual(tuple(item.value for item in CaptionStylePresetName), expected)
        self.assertEqual(
            tuple(item.value for item in CAPTION_STYLE_PRESETS),
            expected,
        )
        for name in expected:
            self.assertIs(resolve_caption_style_preset(name), resolve_caption_style_preset(name))
        with self.assertRaisesRegex(ValueError, "Unknown caption style preset"):
            resolve_caption_style_preset("neon-chaos")

    def test_every_preset_resolves_bundled_typography_and_supported_values(self):
        for name in CaptionStylePresetName:
            with self.subTest(preset=name.value):
                style = apply_caption_style_preset(self.base_style, name)
                metadata = caption_style_preset_metadata(name, style)
                self.assertTrue(Path(style.font_path).is_file())
                self.assertTrue(Path(style.editorial_font_path).is_file())
                if name is CaptionStylePresetName.NORMAL_SUBTITLE:
                    self.assertEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 0)
                elif name is CaptionStylePresetName.REDLINE_KINETIC:
                    self.assertEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.font_path, str(FONT_REGISTRY["library_helvetica_now_display_extra_bold"].path))
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 1)
                elif name is CaptionStylePresetName.SARA:
                    # One face; lifted words differ by size only.
                    self.assertEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.40)
                    self.assertEqual(style.editorial_word_limit, 1)
                elif name is CaptionStylePresetName.EZRA:
                    # Inter lines, Playfair isolated word; its size is sealed per word.
                    self.assertNotEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 1)
                elif name is CaptionStylePresetName.GLOW_SCRIPT:
                    # Inter body, Pinyon Script word; its size is sealed per word.
                    self.assertNotEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 1)
                elif name is CaptionStylePresetName.PASTOR:
                    # Outfit support, Passion One Black headline; headline sizes are sealed per word.
                    self.assertNotEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 1)
                elif name in (CaptionStylePresetName.BILLBOARD, CaptionStylePresetName.SKYLINE, CaptionStylePresetName.BLAZE,
                              CaptionStylePresetName.LUXE, CaptionStylePresetName.HORIZON, CaptionStylePresetName.ECLIPSE,
                              CaptionStylePresetName.OVERDRIVE, CaptionStylePresetName.SWATCH,
                              CaptionStylePresetName.CARET, CaptionStylePresetName.SPOTLIGHT):
                    # One face; the card or tag layer carries the emphasis.
                    self.assertEqual(style.font_path, style.editorial_font_path)
                    self.assertEqual(style.editorial_scale, 1.00)
                    self.assertEqual(style.editorial_word_limit, 0)
                else:
                    self.assertNotEqual(style.font_path, style.editorial_font_path)
                    self.assertGreaterEqual(style.editorial_scale, 1.12)
                    self.assertLessEqual(style.editorial_scale, 1.50)
                    self.assertEqual(style.editorial_word_limit, 1)
                self.assertFalse(metadata["fallback_used"])
                self.assertEqual(metadata["caption_style_preset"], name.value)
                self.assertEqual(metadata["font_size"], style.font_size)
                self.assertEqual(metadata["hero_scale"], style.editorial_scale)
                self.assertEqual(
                    metadata["hero_effective_size"],
                    round(style.font_size * style.editorial_scale),
                )
                self.assertEqual(metadata["keyword_color"], style.highlight_color)
                self.assertEqual(metadata["stroke"]["width"], 0)

    def test_presets_do_not_collapse_to_one_visual_configuration(self):
        configurations = set()
        typography_pairs = set()
        hero_fonts = set()
        for name in CaptionStylePresetName:
            style = apply_caption_style_preset(self.base_style, name)
            configurations.add((
                style.font_path,
                style.editorial_font_path,
                style.font_size,
                style.editorial_scale,
                style.highlight_color,
                style.uppercase,
                style.caption_enter_duration_ms,
                style.shadow_alpha,
            ))
            typography_pairs.add((style.font_path, style.editorial_font_path))
            hero_fonts.add(style.editorial_font_path)
        self.assertEqual(len(configurations), len(CaptionStylePresetName))
        # Typography pairs: each preset has a distinct (body, hero) font path pair
        # except when two presets intentionally share the same physical fonts
        # (e.g. podcast-short variants share a hero script font with creator-story).
        # We assert at least 12 unique pairs so no two unrelated presets collapse.
        self.assertGreaterEqual(len(typography_pairs), 12)
        self.assertGreaterEqual(len(hero_fonts), 6)

    def test_renderer_receives_resolved_preset_values(self):
        style = apply_caption_style_preset(self.base_style, "social-punch")
        renderer = SubtitleRenderer(self.video, style)
        self.assertEqual(renderer.style, style)
        self.assertEqual(renderer.style.font_path, str(FONT_REGISTRY["poppins_semibold"].path))
        self.assertEqual(renderer.style.editorial_font_path, str(FONT_REGISTRY["anton_regular"].path))
        self.assertEqual(renderer.style.highlight_color, "#FF6B4A")
        self.assertEqual(renderer.style.editorial_scale, 1.40)
        self.assertEqual(renderer.style.highlight_baseline_shift_em, -0.010)
        self.assertEqual(renderer.style.caption_enter_duration_ms, 140)
        self.assertEqual(renderer.style.word_reveal_duration_ms, 80)

    def test_missing_preset_font_uses_reported_safe_fallback(self):
        missing = replace(
            FONT_REGISTRY["space_grotesk_medium"],
            path=Path("missing-space-grotesk-medium.ttf"),
        )
        with patch.dict(FONT_REGISTRY, {"space_grotesk_medium": missing}):
            style = apply_caption_style_preset(self.base_style, "tech-premium")
            metadata = caption_style_preset_metadata("tech-premium", style)
        self.assertEqual(style.font_path, str(FONT_REGISTRY["manrope_medium"].path))
        self.assertEqual(style.editorial_font_path, str(FONT_REGISTRY["manrope_extra_bold"].path))
        self.assertTrue(metadata["fallback_used"])
        self.assertEqual(metadata["requested_font_category"], FontCategory.GEOMETRIC_TECH.value)
        self.assertNotEqual(style.font_path, style.editorial_font_path)

    def test_revised_primary_and_hero_pairings_are_deterministic(self):
        expected = {
            "clean-editorial": ("inter_medium", "playfair_display_bold", 1.22),
            "tech-premium": ("space_grotesk_medium", "space_grotesk_bold", 1.12),
            "educational-focus": ("inter_medium", "montserrat_extra_bold", 1.18),
            "social-punch": ("poppins_semibold", "anton_regular", 1.40),
            "sports-hype": ("barlow_condensed_semibold", "anton_regular", 1.48),
            "cinematic-minimal": ("manrope_medium", "instrument_serif_italic", 1.24),
            "creator-story": ("manrope_medium", "allura_regular", 1.48),
            "creator-casual": ("poppins_semibold", "caveat_bold", 1.40),
        }
        for name, (primary, hero, scale) in expected.items():
            with self.subTest(preset=name):
                preset = resolve_caption_style_preset(name)
                style = apply_caption_style_preset(self.base_style, preset)
                renderer = SubtitleRenderer(self.video, style)
                self.assertEqual(preset.primary_font, primary)
                self.assertEqual(preset.hero_font, hero)
                self.assertEqual(style.font_path, str(FONT_REGISTRY[primary].path))
                self.assertEqual(style.editorial_font_path, str(FONT_REGISTRY[hero].path))
                self.assertEqual(renderer.style.editorial_font_path, style.editorial_font_path)
                self.assertAlmostEqual(renderer.style.editorial_scale, scale)
                self.assertEqual(
                    renderer.style.highlight_baseline_shift_em,
                    preset.hero_baseline_adjustment_em,
                )

    def test_hero_animation_strength_and_safe_canvas_bounds(self):
        plan = shared_caption_plan()
        for name in CaptionStylePresetName:
            with self.subTest(preset=name.value):
                preset = resolve_caption_style_preset(name)
                style = apply_caption_style_preset(self.base_style, preset)
                states = LayoutEngine(
                    self.video,
                    style,
                    LayoutConfig(position="bottom-center-safe", max_lines=2),
                ).build_dynamic_states([plan])
                hero_states = [
                    state for state in states
                    if any(word.is_current and word.font_role.value == "editorial"
                           for word in state.rendered_words)
                ]
                if name in (CaptionStylePresetName.NORMAL_SUBTITLE, CaptionStylePresetName.BILLBOARD,
                            CaptionStylePresetName.SKYLINE, CaptionStylePresetName.BLAZE, CaptionStylePresetName.LUXE,
                            CaptionStylePresetName.HORIZON, CaptionStylePresetName.ECLIPSE, CaptionStylePresetName.OVERDRIVE,
                            CaptionStylePresetName.SWATCH, CaptionStylePresetName.CARET,
                            CaptionStylePresetName.SPOTLIGHT):
                    # No hero words: Lime Card repeats its keyword on a card layer instead.
                    self.assertEqual(hero_states, [])
                    bbox = SubtitleRenderer(self.video, style).render(states[-1]).getbbox()
                    self.assertIsNotNone(bbox)
                    continue
                self.assertTrue(hero_states)
                first_hero = next(
                    word for word in hero_states[0].rendered_words if word.is_current
                )
                self.assertAlmostEqual(
                    first_hero.scale,
                    style.editorial_scale * preset.hero_reveal_scale_start,
                )
                bbox = SubtitleRenderer(self.video, style).render(states[-1]).getbbox()
                self.assertIsNotNone(bbox)
                self.assertGreater(bbox[0], 0)
                self.assertGreater(bbox[1], 0)
                self.assertLess(bbox[2], self.video.width)
                self.assertLess(bbox[3], self.video.height)

    def test_default_and_legacy_paths_remain_unchanged_without_selection(self):
        config = PipelineConfig(
            "input.mp4", "output.mp4", self.base_style, LayoutConfig())
        resolved_config, behavior = resolve_pipeline_style(config)
        typography = resolve_font_pair(resolved_config.style.font_pair)
        self.assertIsNone(config.caption_style_preset)
        self.assertEqual(typography.primary_font.key, "montserrat_bold")
        self.assertEqual(typography.highlight_font.key, "allura_regular")
        self.assertTrue(behavior.is_dynamic)
        with self.assertRaisesRegex(ValueError, "require the dynamic renderer"):
            apply_caption_style_preset(StyleConfig(), "clean-editorial")

    def test_style_application_does_not_touch_classification_or_fusion_config(self):
        config = PipelineConfig(
            "input.mp4",
            "output.mp4",
            self.base_style,
            LayoutConfig(),
            auto_classify_content=True,
            content_classifier_mode="semantic",
            caption_style_preset="creator-story",
        )
        before = (
            config.auto_classify_content,
            config.content_classifier_mode,
            config.content_category,
        )
        apply_caption_style_preset(config.style, config.caption_style_preset)
        self.assertEqual(
            before,
            (
                config.auto_classify_content,
                config.content_classifier_mode,
                config.content_category,
            ),
        )

    def test_evaluation_caption_content_and_timings_are_fixed(self):
        first = shared_caption_plan()
        second = shared_caption_plan()
        expected = [
            (token, 0.40 + index * 0.55, 0.95 + index * 0.55)
            for index, token in enumerate(SAMPLE_TEXT.split())
        ]
        self.assertEqual(
            [(word.text, word.start, word.end) for word in first.caption.words],
            expected,
        )
        self.assertEqual(first.caption.words, second.caption.words)
        self.assertIsNot(first.caption.words, second.caption.words)
        self.assertEqual(first.dynamic_hero_index, HERO_INDEX)

    def test_explicit_preset_overrides_category_typography_only(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "input.mp4"
            source.touch()
            words = [Word("Final", .1, .4), Word("score", .5, .9)]
            captured = []
            config = PipelineConfig(
                source,
                Path(temp) / "output.mp4",
                StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC),
                LayoutConfig(position="bottom-center-safe"),
                content_category=ContentCategory.PRODUCT_TECH,
                caption_style_preset="redline_kinetic",
                layout_position_is_manual=True,
            )
            with patch("magic_hour_subtitles.pipeline.transcribe", return_value=words), \
                 patch("magic_hour_subtitles.pipeline.align_words", return_value=words), \
                 patch("magic_hour_subtitles.pipeline.extract_audio"), \
                 patch("magic_hour_subtitles.pipeline.compose"):
                run_pipeline(
                    config,
                    video_info=VideoInfo(640, 360, 30, 2),
                    diagnostics_callback=captured.append,
                )
        self.assertEqual(len(captured), 1)
        diagnostics = captured[0]
        self.assertEqual(diagnostics.caption_style_preset, "redline_kinetic")
        self.assertEqual(diagnostics.style_profile.style_family.value, "polished-promo")
        self.assertEqual(diagnostics.typography_selection["style_family"], "social-energetic")
        self.assertEqual(
            diagnostics.resolved_style.font_path,
            str(FONT_REGISTRY["library_helvetica_now_display_extra_bold"].path),
        )
        self.assertEqual(config.content_category, ContentCategory.PRODUCT_TECH)
        self.assertFalse(config.auto_classify_content)

    def test_cli_exposes_explicit_dynamic_preset_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "input.mp4"
            source.touch()
            with patch("magic_hour_subtitles._0_media.ffmpeg.get_ffmpeg_exe", return_value="ffmpeg"), \
                 patch("magic_hour_subtitles._0_media.ffmpeg.get_ffmpeg_version", return_value="test"), \
                 patch("magic_hour_subtitles._0_media.ffmpeg.get_video_info", return_value=self.video), \
                 patch("magic_hour_subtitles.pipeline.run_pipeline") as pipeline:
                result = CliRunner().invoke(main, [
                    str(source), "--caption-style-preset", "sara",
                ])
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertEqual(
                    pipeline.call_args.args[0].caption_style_preset,
                    "sara",
                )
                pipeline.reset_mock()
                result = CliRunner().invoke(main, [
                    str(source), "--caption-style-preset", "sara",
                ])
                self.assertEqual(result.exit_code, 0, result.output)
                pipeline.assert_called_once()


if __name__ == "__main__":
    unittest.main()
