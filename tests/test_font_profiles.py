"""Semantic font taxonomy and concrete bundled-profile resolution."""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import ImageFont
from magic_hour_subtitles._3_creative.typography.font_profiles import (
    FONT_PROFILES,
    FontCategory,
    resolve_font_profile,
)
from magic_hour_subtitles._3_creative.style.content_style_policies import (
    STYLE_FAMILY_FONT_CATEGORIES,
    StyleFamily,
    default_font_category,
)
from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, FONTS_DIR


class FontProfileTests(unittest.TestCase):
    def test_font_category_taxonomy_has_exactly_eighteen_unique_values(self):
        self.assertEqual(len(FontCategory), 19)
        self.assertEqual(len({category.value for category in FontCategory}), 19)
        self.assertEqual({category.name for category in FontCategory}, {
            'GEOMETRIC_TECH', 'MODERN_GROTESK', 'CLEAN_UI_SANS',
            'HUMANIST_SANS', 'EDITORIAL_SANS', 'BOLD_DISPLAY_SANS',
            'CONDENSED_DISPLAY', 'HEAVY_IMPACT', 'FUTURISTIC_DISPLAY',
            'SPORT_DISPLAY', 'ELEGANT_SERIF', 'EDITORIAL_SERIF',
            'CINEMATIC_SERIF', 'LUXURY_DISPLAY', 'HANDWRITTEN_ACCENT',
            'SCRIPT_ELEGANT', 'PLAYFUL_ROUNDED', 'CREATOR_SOCIAL',
            'UNIVERSAL_FALLBACK',
        })

    def test_every_style_family_has_the_requested_default_category(self):
        expected = {
            StyleFamily.CLEAN_EDITORIAL: FontCategory.EDITORIAL_SANS,
            StyleFamily.INFORMATIVE: FontCategory.CLEAN_UI_SANS,
            StyleFamily.SOCIAL_ENERGETIC: FontCategory.CREATOR_SOCIAL,
            StyleFamily.HIGH_ENERGY: FontCategory.BOLD_DISPLAY_SANS,
            StyleFamily.CINEMATIC: FontCategory.CINEMATIC_SERIF,
            StyleFamily.POLISHED_PROMO: FontCategory.GEOMETRIC_TECH,
        }
        self.assertEqual(STYLE_FAMILY_FONT_CATEGORIES, expected)
        for family, category in expected.items():
            self.assertIs(default_font_category(family), category)

    def test_resolution_is_deterministic_and_profiles_are_concrete(self):
        resolved_keys = set()
        for category in FontCategory:
            first = resolve_font_profile(category)
            second = resolve_font_profile(category.value)
            self.assertIs(first, second)
            self.assertIs(first.category, category)
            resolved_keys.add(first.key)
            for key in (first.body_font, first.hero_font):
                self.assertIn(key, FONT_REGISTRY)
                self.assertTrue(FONT_REGISTRY[key].path.is_file())
                font = ImageFont.truetype(FONT_REGISTRY[key].path, 48)
                self.assertGreater(font.getlength('RTX 5090 GPU performance'), 0)
                self.assertIsNotNone(font.getbbox('240Hz OLED gaming'))
        self.assertEqual(len(resolved_keys), len(FontCategory))
        for choices in FONT_PROFILES.values():
            self.assertIsInstance(choices, tuple)
            self.assertGreater(len(choices), 0)
            for profile in choices:
                for key in (profile.body_font, profile.hero_font):
                    self.assertTrue(FONT_REGISTRY[key].path.is_file())

    def test_unavailable_category_falls_back_safely(self):
        fallback = resolve_font_profile(FontCategory.EDITORIAL_SANS)
        broken = replace(
            FONT_REGISTRY['space_grotesk_bold'],
            path=Path('missing-space-grotesk-bold.ttf'),
        )
        with patch.dict(FONT_REGISTRY, {'space_grotesk_bold': broken}):
            self.assertIs(resolve_font_profile(FontCategory.GEOMETRIC_TECH), fallback)

    def test_expected_families_and_licenses_are_registered(self):
        expected = {
            FontCategory.GEOMETRIC_TECH: ('space_grotesk_medium', 'space_grotesk_bold'),
            FontCategory.FUTURISTIC_DISPLAY: ('rajdhani_semibold', 'rajdhani_bold'),
            FontCategory.SPORT_DISPLAY: ('barlow_condensed_semibold', 'barlow_condensed_bold'),
            FontCategory.CINEMATIC_SERIF: ('cormorant_garamond_semibold', 'cormorant_garamond_bold'),
            FontCategory.LUXURY_DISPLAY: ('playfair_display_semibold', 'playfair_display_bold'),
            FontCategory.HANDWRITTEN_ACCENT: ('manrope_medium', 'caveat_bold'),
            FontCategory.SCRIPT_ELEGANT: ('manrope_medium', 'allura_regular'),
        }
        for category, pair in expected.items():
            profile = resolve_font_profile(category)
            self.assertEqual((profile.body_font, profile.hero_font), pair)

        documentation = (FONTS_DIR / 'SOURCES.md').read_text(encoding='utf-8')
        for key, font in FONT_REGISTRY.items():
            if key in ('library_helvetica_now_display_extra_bold',
                       'library_helvetica_now_display_helveticanowdisplay_blackita'):
                self.assertEqual(font.license, 'Monotype proprietary')
                self.assertEqual(font.family, 'Helvetica Now Display')
                self.assertFalse(font.is_alias)
                self.assertEqual(font.license_file, 'Helvetica_Now_Display/LICENSE.txt')
                notice = (FONTS_DIR / font.license_file).read_text(encoding='utf-8')
                self.assertIn('Monotype Imaging Inc.', notice)
                self.assertIn('You may not copy or distribute', notice)
                provenance = (font.path.parent / 'README.md').read_text(encoding='utf-8')
                self.assertIn('explicitly confirmed permission', provenance)
                self.assertIn('User-supplied licensed font', font.source)
                continue
            if key == 'library_druk_wide_drukwidemedium':
                self.assertEqual((font.license, font.family), ('Commercial Type proprietary', 'Druk Wide'))
                self.assertFalse(font.is_alias)
                notice = (FONTS_DIR / font.license_file).read_text(encoding='utf-8')
                self.assertIn('Commercial Type', notice)
                provenance = (font.path.parent / 'README.md').read_text(encoding='utf-8')
                self.assertIn('LICENSE STATUS: PENDING', provenance)
                self.assertIn('web font', provenance)
                continue
            self.assertIn(font.license, ('OFL-1.1', 'Apache-2.0'))
            self.assertTrue(font.source)
            self.assertTrue(font.license_file)
            license_path = FONTS_DIR / font.license_file
            self.assertTrue(license_path.is_file(), key)
            self.assertIn('APACHE LICENSE' if font.license == 'Apache-2.0' else 'SIL OPEN FONT LICENSE',
                          license_path.read_text(encoding='utf-8').upper())
            self.assertIn(key, documentation)


if __name__ == '__main__':
    unittest.main()
