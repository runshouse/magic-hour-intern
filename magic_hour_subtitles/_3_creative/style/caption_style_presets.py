"""Reusable opt-in creative caption presets for the dynamic renderer."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from ..typography.font_profiles import FontCategory, resolve_font_profile
from ..palette.palette_registry import PaletteId, resolve_palette
from magic_hour_subtitles.core.models import CutoutLetters, StyleConfig
from .content_style_policies import StyleFamily
from magic_hour_subtitles.core.contracts import CaptionStyleMode
from .renderer_style_defaults import DYNAMIC_STYLE_DEFAULTS, resolve_style_fonts
from ..typography.typography import FONT_REGISTRY, FontPair, resolve_font_pair


class CaptionStylePresetName(str, Enum):
    CLEAN_EDITORIAL = "clean-editorial"
    TECH_PREMIUM = "tech-premium"
    EDUCATIONAL_FOCUS = "educational-focus"
    SOCIAL_PUNCH = "social-punch"
    SPORTS_HYPE = "sports-hype"
    CINEMATIC_MINIMAL = "cinematic-minimal"
    CREATOR_STORY = "creator-story"
    CREATOR_CASUAL = "creator-casual"
    PODCAST_SHORT_CLEAN = "podcast-short-clean"
    PODCAST_SHORT_EDITORIAL = "podcast-short-editorial"
    PODCAST_SHORT_CALLIGRAPHY = "podcast-short-calligraphy"
    PODCAST_SHORT_SIGNATURE = "podcast-short-signature"
    UNIVERSAL_FALLBACK = "universal-fallback"
    NORMAL_SUBTITLE = "normal-subtitle"
    REDLINE_KINETIC = "redline_kinetic"
    SARA = "sara"
    EZRA = "ezra"
    GLOW_SCRIPT = "glow_script"
    PASTOR = "pastor"
    BILLBOARD = "billboard"
    SKYLINE = "skyline"
    HORIZON = "horizon"
    ECLIPSE = "eclipse"
    OVERDRIVE = "overdrive"
    BLAZE = "blaze"
    LUXE = "luxe"
    SWATCH = "swatch"
    CARET = "caret"
    SPOTLIGHT = "spotlight"
    HUSH = "hush"


class AnimationPolicy(str, Enum):
    SUBTLE = "subtle"
    RESTRAINED = "restrained"
    MODERATE = "moderate"
    ENERGETIC = "energetic"


@dataclass(frozen=True)
class CaptionStylePreset:
    """Creative controls currently supported by the resolved V3 style."""

    name: CaptionStylePresetName
    style_family: StyleFamily
    font_category: FontCategory
    primary_font: str
    hero_font: str
    font_size_multiplier: float
    hero_scale: float
    hero_color: str
    uppercase: bool
    primary_tracking_em: float
    highlight_tracking_em: float
    hero_baseline_adjustment_em: float
    max_emphasis_words: int
    animation_policy: AnimationPolicy
    caption_enter_enabled: bool
    caption_enter_duration_ms: int
    caption_enter_scale_start: float
    caption_enter_y_offset_ratio: float
    word_reveal_duration_ms: int
    highlight_reveal_duration_ms: int
    shadow_alpha: int
    shadow_offset_ratio: float
    shadow_blur_ratio: float
    glow_enabled: bool
    glow_alpha: int
    glow_highlight_alpha: int
    glow_blur_ratio: float
    hero_reveal_scale_start: float | None = None
    # Bloom color; None keeps the style default (white).
    glow_rgb: tuple[int, int, int] | None = None
    # Optional centered dark glow ("haze") hugging the glyphs, and CSS
    # text-shadow paint order (drop shade beneath the glows). None/False keep
    # the existing style defaults.
    haze_rgb: tuple[int, int, int] | None = None
    haze_alpha: int = 215
    haze_blur_ratio: float = .08
    shadow_under_glow: bool = False
    smart_punctuation: bool = False
    remove_trailing_punctuation: bool = False
    title_case: bool = False  # StyleConfig.title_case
    # Readability device (visual_style_plan contrast policy). Large display
    # type reads at a 3:1 target with clean type (no stroke or optical core
    # glow) and never takes adaptive backing.
    large_display: bool = False
    # Clean type without a stroke or optical core glow; the preset's own
    # shadow and glows separate it from the frame.
    no_edge_stroke: bool = False
    # Cloudy tint over the glyph fill (StyleConfig.fill_texture); None: flat.
    fill_texture: tuple[str, float] | None = None
    glyph_tape: float = 0.  # StyleConfig.glyph_tape
    decoration_grain: float = 0.  # StyleConfig.decoration_grain
    cutout_letters: CutoutLetters | None = None  # StyleConfig.cutout_letters
    # The preset's authored shadow/glow layers are its readability device: no
    # adaptive shadow, edge or backing, so support never switches on per word.
    authored_readability: bool = False
    # Never a box behind the text; shadow and edge may still adapt.
    no_backing: bool = False


def caption_style_preset_named(name: str | None) -> CaptionStylePreset | None:
    """The registered preset with this name value, if any."""
    try:
        return CAPTION_STYLE_PRESETS.get(CaptionStylePresetName(name))
    except ValueError:
        return None


CAPTION_STYLE_PRESETS: dict[CaptionStylePresetName, CaptionStylePreset] = {
    CaptionStylePresetName.CLEAN_EDITORIAL: CaptionStylePreset(
        CaptionStylePresetName.CLEAN_EDITORIAL,
        StyleFamily.CLEAN_EDITORIAL,
        FontCategory.MODERN_GROTESK,
        "inter_medium", "playfair_display_bold",
        0.98, 1.22, "#F7E7CE", False, -0.010, 0.005, 0.0, 1,
        AnimationPolicy.SUBTLE,
        True, 240, 0.98, 0.005, 140, 180,
        145, 0.035, 0.055,
        True, 45, 60, 0.060, 0.94,
    ),
    CaptionStylePresetName.TECH_PREMIUM: CaptionStylePreset(
        CaptionStylePresetName.TECH_PREMIUM,
        StyleFamily.POLISHED_PROMO,
        FontCategory.GEOMETRIC_TECH,
        "space_grotesk_medium", "space_grotesk_bold",
        1.00, 1.12, "#9BD8FF", False, -0.010, 0.0, 0.0, 1,
        AnimationPolicy.RESTRAINED,
        True, 180, 0.96, 0.010, 110, 150,
        155, 0.035, 0.050,
        False, 0, 0, 0.055, 0.90,
    ),
    CaptionStylePresetName.EDUCATIONAL_FOCUS: CaptionStylePreset(
        CaptionStylePresetName.EDUCATIONAL_FOCUS,
        StyleFamily.INFORMATIVE,
        FontCategory.CLEAN_UI_SANS,
        "inter_medium", "montserrat_extra_bold",
        1.00, 1.18, "#FFE082", False, 0.0, -0.010, 0.0, 1,
        AnimationPolicy.RESTRAINED,
        True, 220, 0.98, 0.005, 130, 160,
        165, 0.035, 0.055,
        True, 45, 70, 0.060, 0.96,
    ),
    CaptionStylePresetName.SOCIAL_PUNCH: CaptionStylePreset(
        CaptionStylePresetName.SOCIAL_PUNCH,
        StyleFamily.SOCIAL_ENERGETIC,
        FontCategory.BOLD_DISPLAY_SANS,
        "poppins_semibold", "anton_regular",
        1.06, 1.40, "#FF6B4A", False, -0.020, 0.010, -0.010, 1,
        AnimationPolicy.ENERGETIC,
        True, 140, 0.92, 0.020, 80, 110,
        175, 0.045, 0.060,
        True, 60, 90, 0.070, 0.78,
    ),
    CaptionStylePresetName.SPORTS_HYPE: CaptionStylePreset(
        CaptionStylePresetName.SPORTS_HYPE,
        StyleFamily.HIGH_ENERGY,
        FontCategory.SPORT_DISPLAY,
        "barlow_condensed_semibold", "anton_regular",
        1.08, 1.48, "#FFD166", True, 0.010, 0.025, -0.015, 1,
        AnimationPolicy.ENERGETIC,
        True, 130, 0.90, 0.025, 75, 100,
        185, 0.050, 0.065,
        True, 65, 95, 0.070, 0.72,
    ),
    CaptionStylePresetName.CINEMATIC_MINIMAL: CaptionStylePreset(
        CaptionStylePresetName.CINEMATIC_MINIMAL,
        StyleFamily.CINEMATIC,
        FontCategory.EDITORIAL_SERIF,
        "manrope_medium", "instrument_serif_italic",
        0.94, 1.24, "#F4E6CE", False, 0.005, 0.0, -0.015, 1,
        AnimationPolicy.SUBTLE,
        True, 320, 0.99, 0.0, 180, 220,
        125, 0.025, 0.045,
        True, 30, 45, 0.055, 0.96,
    ),
    CaptionStylePresetName.CREATOR_STORY: CaptionStylePreset(
        CaptionStylePresetName.CREATOR_STORY,
        StyleFamily.SOCIAL_ENERGETIC,
        FontCategory.SCRIPT_ELEGANT,
        "manrope_medium", "allura_regular",
        1.00, 1.48, "#FFE0B2", False, -0.010, 0.0, -0.030, 1,
        AnimationPolicy.MODERATE,
        True, 190, 0.95, 0.012, 105, 150,
        160, 0.040, 0.060,
        True, 50, 80, 0.065, 0.90,
    ),
    CaptionStylePresetName.CREATOR_CASUAL: CaptionStylePreset(
        CaptionStylePresetName.CREATOR_CASUAL,
        StyleFamily.SOCIAL_ENERGETIC,
        FontCategory.HANDWRITTEN_ACCENT,
        "poppins_semibold", "caveat_bold",
        1.03, 1.40, "#FFD08A", False, -0.015, 0.0, -0.015, 1,
        AnimationPolicy.MODERATE,
        True, 175, 0.94, 0.014, 95, 145,
        165, 0.040, 0.060,
        True, 50, 82, 0.065, 0.86,
    ),
}


# Reference-derived short podcast treatments share the normal preset/renderer path.
CAPTION_STYLE_PRESETS.update({
    CaptionStylePresetName.PODCAST_SHORT_CLEAN: replace(
        CAPTION_STYLE_PRESETS[CaptionStylePresetName.EDUCATIONAL_FOCUS],
        name=CaptionStylePresetName.PODCAST_SHORT_CLEAN,
        primary_font="inter_bold", hero_font="montserrat_extra_bold",
        font_size_multiplier=1.00, hero_scale=1.20, hero_color="#FFFFFF",
        primary_tracking_em=-0.015, highlight_tracking_em=-0.020,
        caption_enter_y_offset_ratio=0.0, caption_enter_scale_start=1.0,
        word_reveal_duration_ms=80, highlight_reveal_duration_ms=110,
        hero_reveal_scale_start=0.96, glow_enabled=False,
    ),
    CaptionStylePresetName.PODCAST_SHORT_EDITORIAL: replace(
        CAPTION_STYLE_PRESETS[CaptionStylePresetName.CREATOR_STORY],
        name=CaptionStylePresetName.PODCAST_SHORT_EDITORIAL,
        primary_font="montserrat_semibold", hero_font="italianno_regular",
        font_size_multiplier=1.00, hero_scale=1.45, hero_color="#FFF9EF",
        caption_enter_y_offset_ratio=0.0, caption_enter_scale_start=1.0,
        word_reveal_duration_ms=100, highlight_reveal_duration_ms=140,
        hero_reveal_scale_start=0.98, glow_enabled=False,
    ),

})

for name, font in (
    (CaptionStylePresetName.PODCAST_SHORT_CALLIGRAPHY, "great_vibes_regular"),
    (CaptionStylePresetName.PODCAST_SHORT_SIGNATURE, "parisienne_regular"),
):
    CAPTION_STYLE_PRESETS[name] = replace(
        CAPTION_STYLE_PRESETS[CaptionStylePresetName.PODCAST_SHORT_EDITORIAL],
        name=name, hero_font=font,
    )


CAPTION_STYLE_PRESETS[CaptionStylePresetName.UNIVERSAL_FALLBACK] = CaptionStylePreset(
    CaptionStylePresetName.UNIVERSAL_FALLBACK,
    StyleFamily.CLEAN_EDITORIAL,
    FontCategory.UNIVERSAL_FALLBACK,
    "montserrat_medium", "allura_regular",
    1.00, 1.45, "#F7E7CE", False, -0.010, 0.0, -0.020, 1,
    AnimationPolicy.SUBTLE,
    True, 200, 0.96, 0.008, 110, 150,
    150, 0.035, 0.055,
    True, 45, 65, 0.060, 0.92,
)

# NORMAL_SUBTITLE: dedicated preset for NORMAL mode: neutral, conventional
# subtitles in bundled Inter SemiBold (600), no emphasis. SemiBold and a firm
# soft shadow keep the default mode readable on a phone (Medium at 5.9% of
# frame height read thinner than every creative template).
CAPTION_STYLE_PRESETS[CaptionStylePresetName.NORMAL_SUBTITLE] = CaptionStylePreset(
    CaptionStylePresetName.NORMAL_SUBTITLE,
    StyleFamily.CLEAN_EDITORIAL,
    FontCategory.MODERN_GROTESK,
    "library_inter_static_inter_24pt_semibold", "library_inter_static_inter_24pt_semibold",
    0.98, 1.00, "#F7E7CE", False, -0.010, 0.0, 0.0, 0,
    AnimationPolicy.SUBTLE,
    True, 200, 0.98, 0.005, 140, 180,
    210, 0.03, 0.08,
    True, 45, 60, 0.060, 0.94,
)


CAPTION_STYLE_PRESETS[CaptionStylePresetName.REDLINE_KINETIC] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.SOCIAL_PUNCH],
    name=CaptionStylePresetName.REDLINE_KINETIC,
    primary_font="library_helvetica_now_display_extra_bold",
    hero_font="library_helvetica_now_display_extra_bold",
    # 1.45x the profile size: 12% above revision 8 (founder 2026-10-24).
    font_size_multiplier=1.45, hero_scale=1.,
    hero_color=resolve_palette(PaletteId.MOTORSPORT_RED).accent,
    uppercase=True, primary_tracking_em=-.015, highlight_tracking_em=-.015,
    hero_baseline_adjustment_em=0., max_emphasis_words=1,
    animation_policy=AnimationPolicy.RESTRAINED,
    caption_enter_enabled=False, caption_enter_scale_start=1.,
    caption_enter_y_offset_ratio=0., word_reveal_duration_ms=40,
    highlight_reveal_duration_ms=90, hero_reveal_scale_start=.96,
    shadow_alpha=160, shadow_offset_ratio=.02, shadow_blur_ratio=.03,
    glow_enabled=False, large_display=True,
)

# Sara recreates tscaps templates/sara (MIT, Franco Zanardi) at commit 9a34f7e.
# Upgraded with Champagne Gold emphasis and crisp high-contrast shadow (no grey haze).
CAPTION_STYLE_PRESETS[CaptionStylePresetName.SARA] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.CINEMATIC_MINIMAL],
    name=CaptionStylePresetName.SARA,
    primary_font="library_im_fell_english_imfeenrm28p",
    hero_font="library_im_fell_english_imfeenrm28p",
    # Bright gold fallback accent (Rahul 2026-11-29: champagne #E5C378 read dull).
    font_size_multiplier=1., hero_scale=1.4, hero_color="#FFCC33",
    uppercase=False, primary_tracking_em=-.048, highlight_tracking_em=-.048,
    hero_baseline_adjustment_em=0., max_emphasis_words=1,
    animation_policy=AnimationPolicy.SUBTLE,
    caption_enter_enabled=False, caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
    word_reveal_duration_ms=160, highlight_reveal_duration_ms=160, hero_reveal_scale_start=1.,
    shadow_alpha=220, shadow_offset_ratio=.035, shadow_blur_ratio=.065,
    glow_enabled=False, glow_alpha=0, glow_highlight_alpha=0, glow_blur_ratio=.06,
    haze_rgb=(0, 0, 0), haze_alpha=0, haze_blur_ratio=.06,
    shadow_under_glow=False, smart_punctuation=True,
    no_edge_stroke=True, authored_readability=True,
)

# Recreates tscaps templates/ezra (MIT) @ 9a34f7e: Inter small lines around one
# isolated Playfair Display 800 word (sizes and rows:
# style.isolated_word_treatments). Every word carries text-shadow
# 0 .03em .25em black over a wide 0 0 .5em black haze at 21.25% (.25 contrast
# x .85) in the reference; revision 3 strengthens the haze. Blur ratios are halved CSS
# radii, as for Sara.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.EZRA] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.CINEMATIC_MINIMAL],
    name=CaptionStylePresetName.EZRA,
    # One family per video (founder 2026-10-24): Fraunces Bold support lines,
    # the isolated word differs only by size and Black weight. Fraunces keeps
    # twice Playfair's hairline at support size.
    primary_font="library_fraunces_static_fraunces_72pt_bold",
    hero_font="library_fraunces_static_fraunces_72pt_black",
    font_size_multiplier=1., hero_scale=1., hero_color="#FFFFFF",
    uppercase=False, primary_tracking_em=0., highlight_tracking_em=0.,
    hero_baseline_adjustment_em=0., max_emphasis_words=1,
    animation_policy=AnimationPolicy.SUBTLE,
    caption_enter_enabled=False, caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
    word_reveal_duration_ms=120, highlight_reveal_duration_ms=120, hero_reveal_scale_start=1.,
    shadow_alpha=255, shadow_offset_ratio=.03, shadow_blur_ratio=.125,
    glow_enabled=False, glow_alpha=0, glow_highlight_alpha=0, glow_blur_ratio=.06,
    haze_rgb=(0, 0, 0), haze_alpha=190, haze_blur_ratio=.12,
    # One look per video (founder 2026-10-31): the shadow and haze, plus the
    # template's bright_backdrop_shadow, are the readability device; no
    # adaptive backing box or per-word edge.
    authored_readability=True,
)

# Recreates a VEED automatic-caption look (glow + script word): tightly
# tracked white Inter Bold in a black glow with legible Dancing Script Bold hero word.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.GLOW_SCRIPT] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.CINEMATIC_MINIMAL],
    name=CaptionStylePresetName.GLOW_SCRIPT,
    primary_font="library_inter_static_inter_28pt_bold",
    hero_font="library_dancing_script_static_dancingscript_bold",
    font_size_multiplier=1., hero_scale=1., hero_color="#FFFFFF",
    uppercase=False, primary_tracking_em=-.045, highlight_tracking_em=0.,
    hero_baseline_adjustment_em=0., max_emphasis_words=1,
    animation_policy=AnimationPolicy.SUBTLE,
    caption_enter_enabled=False, caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
    word_reveal_duration_ms=0, highlight_reveal_duration_ms=70, hero_reveal_scale_start=1.,
    # Black reads weaker than white at the reference's radii, so a centred
    # shade (0.24em CSS blur) and a 0.14em halo carry a wide 0.3em bloom; all
    # three stay translucent (about 60%) so the glow stays soft.
    shadow_alpha=150, shadow_offset_ratio=0., shadow_blur_ratio=.12,
    glow_rgb=(0, 0, 0), glow_enabled=True, glow_alpha=150, glow_highlight_alpha=150, glow_blur_ratio=.15,
    haze_rgb=(0, 0, 0), haze_alpha=180, haze_blur_ratio=.07,
    shadow_under_glow=True, authored_readability=True,
)


# Pastor: one or two huge Passion One Black headline words over short,
# quieter Outfit Bold support (roles and rows: style.stressed_headline_treatments). Colors come
# from PaletteId.PASTOR_YELLOW; a soft black shadow separates bright backgrounds.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.PASTOR] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.REDLINE_KINETIC],
    name=CaptionStylePresetName.PASTOR,
    # Outfit Bold support (Rahul 2026-11-01, over Montserrat SemiBold/Bold,
    # Inter Bold and League Spartan Bold): heavier and narrower, so the larger
    # support reads on busy frames without extra wrapping.
    primary_font="library_outfit_static_outfit_bold",
    hero_font="library_passion_one_passionone_black",
    font_size_multiplier=.9, hero_scale=1., hero_color="#F2E14C",
    uppercase=False, primary_tracking_em=0., highlight_tracking_em=0.,
    word_reveal_duration_ms=40, highlight_reveal_duration_ms=40, hero_reveal_scale_start=1.,
    shadow_alpha=230, shadow_offset_ratio=.025, shadow_blur_ratio=.09,
    large_display=True,
)

# Billboard (experiment): a plain Inter base, no shadow or backing. Every
# caption is on the card layer (style.keyword_card_treatments), which brings
# its own font and colours. The hero face matches the body so prominence never
# restyles it.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.CINEMATIC_MINIMAL],
    name=CaptionStylePresetName.BILLBOARD,
    primary_font="library_inter_static_inter_28pt_regular",
    hero_font="library_inter_static_inter_28pt_regular",
    font_size_multiplier=1., hero_scale=1., hero_color="#FFFFFF",
    uppercase=False, primary_tracking_em=0., highlight_tracking_em=0.,
    hero_baseline_adjustment_em=0., max_emphasis_words=0,
    animation_policy=AnimationPolicy.SUBTLE,
    caption_enter_enabled=False, caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
    word_reveal_duration_ms=0, highlight_reveal_duration_ms=0, hero_reveal_scale_start=1.,
    shadow_alpha=0, shadow_offset_ratio=0., shadow_blur_ratio=0.,
    glow_enabled=False,
)

# Skyline: Billboard's plain base in the big words' Anton
# capitals; the big words and lead-in layer (style.keyword_card_treatments)
# brings its own fonts, sizes and colours.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.SKYLINE] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.SKYLINE,
    primary_font="library_anton_anton_regular", hero_font="library_anton_anton_regular", uppercase=True)

# Horizon: Billboard's plain base in Gloock; the big and small words
# (style.keyword_card_treatments) bring their own sizes and colour.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.HORIZON] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.HORIZON,
    primary_font="library_gloock_gloock_regular", hero_font="library_gloock_gloock_regular")

# Behind headline (experiment): small cyan-mottled capitals; punch lines go behind the speaker.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.ECLIPSE] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.SKYLINE], name=CaptionStylePresetName.ECLIPSE,
    shadow_alpha=150, shadow_offset_ratio=.02, shadow_blur_ratio=.04, fill_texture=("#4FC9D3", .6))

# Overdrive: one Druk Wide capital word at a time with no shadow,
# glow or haze; the template blends it by difference against the footage.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.OVERDRIVE] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.OVERDRIVE,
    primary_font="library_druk_wide_drukwidemedium", hero_font="library_druk_wide_drukwidemedium",
    uppercase=True, primary_tracking_em=0., highlight_tracking_em=0.,
    shadow_alpha=0, shadow_offset_ratio=0., shadow_blur_ratio=0., glow_enabled=False,
    haze_rgb=(0, 0, 0), haze_alpha=0, no_edge_stroke=True, authored_readability=True)

# Blaze: Billboard's plain base in the big words' League Spartan ExtraBold capitals;
# the big words and lead-in layer (style.keyword_card_treatments.BLAZE)
# brings its own fonts, sizes and colours.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.BLAZE] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.BLAZE,
    primary_font="library_league_spartan_static_leaguespartan_extrabold",
    hero_font="library_league_spartan_static_leaguespartan_extrabold", uppercase=True)

# Luxe: the talk words, one at a time in white Inter Medium Italic; the
# lock-ups (style.keyword_card_treatments.LUXE) bring their own fonts and fills.
# Plain white type with no shadow, glow, haze or edge stroke (Rahul 2026-12-11:
# the reference has none; around its white words the footage is 13 luma darker
# than further out, ours had 53 from the default black glow and the adaptive
# shadow and stroke; a haze of None keeps the default glow, alpha 0 ends it), so the
# preset declares its readability authored. Medium, tracked +0.025 em (Rahul
# 2026-12-12: Regular read light): per x-height squared the reference's
# "looking" has 3.25 of ink, Inter Medium Italic 3.18, Regular 2.72; it is
# 6.47 x-heights wide, Medium untracked 6.16.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.LUXE] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.LUXE,
    primary_font="library_inter_static_inter_28pt_mediumitalic",
    hero_font="library_inter_static_inter_28pt_mediumitalic",
    primary_tracking_em=.025, highlight_tracking_em=.025,
    shadow_alpha=0, shadow_offset_ratio=0., shadow_blur_ratio=0., glow_enabled=False,
    haze_rgb=(0, 0, 0), haze_alpha=0, no_edge_stroke=True, authored_readability=True)

# Swatch revision 2 (founder 2026-11-11: "letters serial killers put together
# from magazine collages"; Rahul picked mockup A, "magazine"): every letter cut
# from a different magazine, bold sans and display serif faces, on newsprint,
# black, red and yellow scraps (StyleConfig.cutout_letters). Londrina Solid
# stays the layout's measuring face, untracked, so every block keeps revision
# 1's box and placement; the scraps fit inside it. The
# paper scraps are the readability device: no shadow, glow or stroke.
SWATCH_CUTOUTS = CutoutLetters(
    font_keys=("library_anton_anton_regular", "library_bungee_bungee_regular",
               "library_rubik_mono_one_rubikmonoone_regular", "library_black_ops_one_blackopsone_regular",
               "library_russo_one_russoone_regular", "library_lilita_one_lilitaone_regular",
               "library_bangers_bangers_regular", "library_barlow_condensed_barlowcondensed_bold",
               "library_league_spartan_static_leaguespartan_semibold", "library_montserrat_static_montserrat_semibold",
               "library_abril_fatface_abrilfatface_regular", "library_dm_serif_display_dmserifdisplay_regular",
               "library_playfair_display_static_playfairdisplay_semibold", "library_gloock_gloock_regular",
               "library_fraunces_static_fraunces_72pt_supersoft_semibold", "library_im_fell_english_imfeenrm28p",
               "library_cinzel_static_cinzel_semibold"),
    papers=(("#F1ECE0", "#151515"), ("#151515", "#F1ECE0"), ("#C9222F", "#FFFFFF"),
            ("#F2D02B", "#151515"), ("#DAD8D2", "#1B1B1B"), ("#F1ECE0", "#C9222F")),
    # Founder 2026-11-28: slightly more space between letters. Scraps sit
    # 0.02 em apart; the preset's tracking widens the measured box to match.
    overlap_em=-.02)
CAPTION_STYLE_PRESETS[CaptionStylePresetName.SWATCH] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], name=CaptionStylePresetName.SWATCH,
    primary_font="library_londrina_solid_londrinasolid_black",
    hero_font="library_londrina_solid_londrinasolid_black",
    uppercase=False, primary_tracking_em=.1, highlight_tracking_em=.1,
    haze_rgb=(0, 0, 0), haze_alpha=0, no_edge_stroke=True, authored_readability=True,
    remove_trailing_punctuation=True, title_case=True, cutout_letters=SWATCH_CUTOUTS)

# Caret: Normal's plain setup in Bricolage Grotesque; the typing pass
# (style.typing_reveal) alternates its weights. One word a block takes a scene
# colour, with Sara's gold as the fallback.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.CARET] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.NORMAL_SUBTITLE], name=CaptionStylePresetName.CARET,
    primary_font="library_bricolage_grotesque_static_bricolagegrotesque_14pt_medium",
    hero_font="library_bricolage_grotesque_static_bricolagegrotesque_14pt_medium",
    primary_tracking_em=0., no_backing=True,
    hero_color=CAPTION_STYLE_PRESETS[CaptionStylePresetName.SARA].hero_color, hero_scale=1.)

# Spotlight: bold capitals in Montserrat ExtraBold (OFL); the karaoke pass
# (style.karaoke_pill) puts a pill behind the spoken word.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.SPOTLIGHT] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.NORMAL_SUBTITLE], name=CaptionStylePresetName.SPOTLIGHT,
    primary_font="library_montserrat_static_montserrat_extrabold",
    hero_font="library_montserrat_static_montserrat_extrabold",
    hero_color="#FFFFFF", uppercase=True, primary_tracking_em=0.)

# Hush: quiet, tightly tracked white Figtree Medium (Rahul's pick of about 45
# open sans fonts compared against the reference at its own 33 px size: wide
# round bowls, flat terminals, single-storey g) with a tight white halo and a
# wide bloom flash per new word; Damion script
# accents (style.hush_treatments). The bloom is the only support, stronger on
# script accents.
CAPTION_STYLE_PRESETS[CaptionStylePresetName.HUSH] = replace(
    CAPTION_STYLE_PRESETS[CaptionStylePresetName.GLOW_SCRIPT],
    name=CaptionStylePresetName.HUSH,
    primary_font="library_figtree_figtree_medium",
    hero_font="library_damion_damion_regular",
    primary_tracking_em=-.06, hero_scale=1.25, remove_trailing_punctuation=True,
    word_reveal_duration_ms=0, highlight_reveal_duration_ms=0,
    shadow_alpha=0, shadow_offset_ratio=0., shadow_blur_ratio=0.,
    glow_rgb=None, glow_enabled=True, glow_alpha=65, glow_highlight_alpha=65, glow_blur_ratio=.13,
    # CSS layer order keeps the halo's blurred edge white: the default canvas
    # blurs in black, a dark fringe that showed on bright backgrounds between
    # flashes. Hush has no shadow or dark glow, so nothing else changes.
    haze_rgb=None, shadow_under_glow=True, authored_readability=True,
)

FONT_FAMILY_BY_KEY = {
    "akzidenz_grotesk_medium": "Akzidenz Grotesk",
    "akzidenz_grotesk_bold": "Akzidenz Grotesk",
    "akzidenz_grotesk_regular": "Akzidenz Grotesk",
    "italianno_regular": "Italianno",
    "great_vibes_regular": "Great Vibes",
    "parisienne_regular": "Parisienne",
    "roboto_bold": "Roboto",
    "montserrat_bold": "Montserrat",
    "montserrat_extra_bold": "Montserrat",
    "montserrat_medium": "Montserrat",
    "allura_regular": "Allura",
    "instrument_serif_italic": "Instrument Serif",
    "space_grotesk_medium": "Space Grotesk",
    "space_grotesk_bold": "Space Grotesk",
    "inter_medium": "Inter",
    "inter_bold": "Inter",
    "manrope_medium": "Manrope",
    "manrope_extra_bold": "Manrope",
    "poppins_semibold": "Poppins",
    "poppins_extra_bold": "Poppins",
    "anton_regular": "Anton",
    "barlow_condensed_semibold": "Barlow Condensed",
    "barlow_condensed_bold": "Barlow Condensed",
    "rajdhani_semibold": "Rajdhani",
    "rajdhani_bold": "Rajdhani",
    "cormorant_garamond_semibold": "Cormorant Garamond",
    "cormorant_garamond_bold": "Cormorant Garamond",
    "playfair_display_semibold": "Playfair Display",
    "playfair_display_bold": "Playfair Display",
    "caveat_bold": "Caveat",
}

FONT_STYLE_BY_KEY = {
    "akzidenz_grotesk_medium": "medium",
    "akzidenz_grotesk_bold": "bold",
    "akzidenz_grotesk_regular": "regular",
    "italianno_regular": "script",
    "great_vibes_regular": "script",
    "parisienne_regular": "script",
    "roboto_bold": "bold",
    "montserrat_bold": "bold",
    "montserrat_extra_bold": "extra-bold",
    "montserrat_medium": "medium",
    "allura_regular": "script",
    "instrument_serif_italic": "italic",
    "space_grotesk_medium": "medium",
    "space_grotesk_bold": "bold",
    "inter_medium": "medium",
    "inter_bold": "bold",
    "manrope_medium": "medium",
    "manrope_extra_bold": "extra-bold",
    "poppins_semibold": "semibold",
    "poppins_extra_bold": "extra-bold",
    "anton_regular": "display",
    "barlow_condensed_semibold": "semibold",
    "barlow_condensed_bold": "bold",
    "rajdhani_semibold": "semibold",
    "rajdhani_bold": "bold",
    "cormorant_garamond_semibold": "semibold",
    "cormorant_garamond_bold": "bold",
    "playfair_display_semibold": "semibold",
    "playfair_display_bold": "bold",
    "caveat_bold": "handwritten",
}

FONT_TYPOGRAPHY_CLASS_BY_KEY = {
    "akzidenz_grotesk_medium": "grotesque",
    "akzidenz_grotesk_bold": "grotesque",
    "akzidenz_grotesk_regular": "grotesque",
    "italianno_regular": "script",
    "great_vibes_regular": "script",
    "parisienne_regular": "script",
    "roboto_bold": "neutral-sans",
    "montserrat_bold": "geometric-sans",
    "montserrat_extra_bold": "geometric-sans",
    "montserrat_medium": "geometric-sans",
    "allura_regular": "script",
    "instrument_serif_italic": "italic-serif",
    "space_grotesk_medium": "geometric-sans",
    "space_grotesk_bold": "geometric-sans",
    "inter_medium": "neutral-sans",
    "inter_bold": "neutral-sans",
    "manrope_medium": "neutral-sans",
    "manrope_extra_bold": "neutral-sans",
    "poppins_semibold": "geometric-sans",
    "poppins_extra_bold": "geometric-sans",
    "anton_regular": "heavy-display",
    "barlow_condensed_semibold": "condensed",
    "barlow_condensed_bold": "condensed",
    "rajdhani_semibold": "condensed",
    "rajdhani_bold": "condensed-display",
    "cormorant_garamond_semibold": "editorial-serif",
    "cormorant_garamond_bold": "editorial-serif",
    "playfair_display_semibold": "editorial-serif",
    "playfair_display_bold": "editorial-serif",
    "caveat_bold": "handwritten",
}


def _resolve_preset_font_pair(
    preset: CaptionStylePreset,
) -> tuple[FontPair, bool, str | None, FontCategory]:
    """Resolve the requested contrast pair or one deterministic safe fallback."""
    requested_available = all(
        key in FONT_REGISTRY and FONT_REGISTRY[key].path.is_file()
        for key in (preset.primary_font, preset.hero_font)
    )
    if requested_available:
        primary_key = preset.primary_font
        hero_key = preset.hero_font
        resolved_category = preset.font_category
        fallback_used = False
        fallback_reason = None
    else:
        fallback = resolve_font_profile(preset.font_category)
        primary_key = fallback.body_font
        hero_key = fallback.hero_font
        resolved_category = fallback.category
        fallback_used = True
        missing = [
            key for key in (preset.primary_font, preset.hero_font)
            if key not in FONT_REGISTRY or not FONT_REGISTRY[key].path.is_file()
        ]
        fallback_reason = f"missing preset font assets: {', '.join(missing)}"

    hero = FONT_REGISTRY[hero_key]
    return (
        FontPair(
            key=f"caption-preset:{preset.name.value}",
            display_name=preset.name.value.replace("-", " ").title(),
            primary_font=primary_key,
            highlight_font=hero_key,
            primary_scale=1.0,
            highlight_scale=(
                preset.hero_scale
                / hero.optical_scale
                / DYNAMIC_STYLE_DEFAULTS.highlight_scale_multiplier
            ),
            highlight_baseline_shift_em=preset.hero_baseline_adjustment_em,
        ),
        fallback_used,
        fallback_reason,
        resolved_category,
    )


def resolve_caption_style_preset(
    name: CaptionStylePresetName | str,
) -> CaptionStylePreset:
    """Resolve a stable preset name before any rendering work starts."""
    try:
        key = CaptionStylePresetName(name)
        return CAPTION_STYLE_PRESETS[key]
    except (KeyError, ValueError):
        choices = ", ".join(item.value for item in CaptionStylePresetName)
        raise ValueError(f"Unknown caption style preset {name!r}. Choose from: {choices}") from None


def apply_caption_style_preset(
    style: StyleConfig,
    preset: CaptionStylePreset | CaptionStylePresetName | str,
) -> StyleConfig:
    """Apply an explicit preset without mutating category or pipeline state."""
    preset = (
        preset
        if isinstance(preset, CaptionStylePreset)
        else resolve_caption_style_preset(preset)
    )
    if style.caption_style_mode is not CaptionStyleMode.DYNAMIC:
        raise ValueError("Caption style presets currently require the dynamic renderer.")
    pair, _fallback_used, _fallback_reason, _resolved_category = (
        _resolve_preset_font_pair(preset)
    )
    profiled = resolve_style_fonts(replace(style, font_pair=pair))
    font_size = max(1, round(profiled.font_size * preset.font_size_multiplier))
    return replace(
        profiled,
        font_size=font_size,
        editorial_scale=preset.hero_scale,
        highlight_color=preset.hero_color,
        uppercase=preset.uppercase,
        primary_tracking_em=preset.primary_tracking_em,
        highlight_tracking_em=preset.highlight_tracking_em,
        highlight_baseline_shift_em=preset.hero_baseline_adjustment_em,
        editorial_word_limit=preset.max_emphasis_words,
        enable_animation=True,
        caption_enter_enabled=preset.caption_enter_enabled,
        caption_enter_duration_ms=preset.caption_enter_duration_ms,
        caption_enter_scale_start=preset.caption_enter_scale_start,
        caption_enter_y_offset_ratio=preset.caption_enter_y_offset_ratio,
        word_reveal_duration_ms=preset.word_reveal_duration_ms,
        highlight_reveal_duration_ms=preset.highlight_reveal_duration_ms,
        highlight_reveal_scale_start=preset.hero_reveal_scale_start,
        outline_width=0,
        shadow_alpha=preset.shadow_alpha,
        shadow_offset=max(0, round(font_size * preset.shadow_offset_ratio)),
        shadow_blur=round(font_size * preset.shadow_blur_ratio, 2),
        white_glow_enabled=preset.glow_enabled,
        white_glow_alpha=preset.glow_alpha,
        white_glow_highlight_alpha=preset.glow_highlight_alpha,
        white_glow_blur_ratio=preset.glow_blur_ratio,
        **({} if preset.glow_rgb is None else dict(white_glow_color=preset.glow_rgb)),
        caption_style_preset_source=preset.name.value,
        shadow_under_glow=preset.shadow_under_glow,
        smart_punctuation=preset.smart_punctuation,
        remove_trailing_punctuation=preset.remove_trailing_punctuation,
        title_case=preset.title_case,
        fill_texture=preset.fill_texture,
        glyph_tape=preset.glyph_tape,
        decoration_grain=preset.decoration_grain,
        cutout_letters=preset.cutout_letters,
        **({} if preset.haze_rgb is None else dict(
            black_glow_enabled=preset.haze_alpha > 0, black_glow_color=preset.haze_rgb,
            black_glow_alpha=preset.haze_alpha, black_glow_blur_ratio=preset.haze_blur_ratio,
            optical_core_glow_enabled=False)),
    )


def caption_style_preset_metadata(
    preset: CaptionStylePreset | CaptionStylePresetName | str,
    style: StyleConfig,
) -> dict:
    """Export requested and concrete preset values for diagnostics."""
    preset = (
        preset
        if isinstance(preset, CaptionStylePreset)
        else resolve_caption_style_preset(preset)
    )
    pair, fallback_used, fallback_reason, resolved_category = (
        _resolve_preset_font_pair(preset)
    )
    typography = resolve_font_pair(pair)
    primary = typography.primary_font
    hero = typography.highlight_font
    return {
        "caption_style_preset": preset.name.value,
        "style_family": preset.style_family.value,
        "requested_font_category": preset.font_category.value,
        "resolved_font_category": resolved_category.value,
        "font_profile": pair.key,
        "normal_font_category": resolved_category.value,
        "normal_font_key": primary.key,
        "normal_font_family": FONT_FAMILY_BY_KEY.get(primary.key, primary.family),
        "normal_requested_family": primary.requested_family or FONT_FAMILY_BY_KEY.get(primary.key, primary.family),
        "normal_resolved_family": primary.family,
        "normal_typography_class": FONT_TYPOGRAPHY_CLASS_BY_KEY.get(primary.key, primary.category),
        "normal_font_file": str(primary.path),
        "normal_actual_file": str(primary.path),
        "normal_weight": FONT_STYLE_BY_KEY.get(primary.key, str(primary.weight)),
        "normal_requested_weight": primary.requested_weight or primary.weight,
        "normal_resolved_weight": primary.weight,
        "normal_is_alias": primary.is_alias,
        "normal_fallback_reason": primary.fallback_reason,
        "hero_font_category": resolved_category.value,
        "hero_font_key": hero.key,
        "hero_font_family": FONT_FAMILY_BY_KEY.get(hero.key, hero.family),
        "hero_requested_family": hero.requested_family or FONT_FAMILY_BY_KEY.get(hero.key, hero.family),
        "hero_resolved_family": hero.family,
        "hero_typography_class": FONT_TYPOGRAPHY_CLASS_BY_KEY.get(hero.key, hero.category),
        "hero_font_file": str(hero.path),
        "hero_actual_file": str(hero.path),
        "hero_weight": FONT_STYLE_BY_KEY.get(hero.key, str(hero.weight)),
        "hero_requested_weight": hero.requested_weight or hero.weight,
        "hero_resolved_weight": hero.weight,
        "hero_is_alias": hero.is_alias,
        "hero_fallback_reason": hero.fallback_reason,
        "optical_diagnostics": typography.optical_diagnostics,
        "body_scale": style.normal_scale,
        "base_size_multiplier": preset.font_size_multiplier,
        "font_size": style.font_size,
        "primary_size": round(style.font_size * style.normal_scale),
        "hero_effective_size": round(style.font_size * style.editorial_scale),
        "hero_scale": style.editorial_scale,
        "hero_casing": "uppercase" if style.uppercase else "preserve",
        "hero_baseline_adjustment_em": style.highlight_baseline_shift_em,
        "keyword_color": style.highlight_color,
        "uppercase": style.uppercase,
        "primary_tracking_em": style.primary_tracking_em,
        "highlight_tracking_em": style.highlight_tracking_em,
        "max_emphasis_words": style.editorial_word_limit,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,

        "animation_policy": preset.animation_policy.value,
        "animation": {
            "enabled": style.enable_animation,
            "caption_enter_enabled": style.caption_enter_enabled,
            "caption_enter_duration_ms": style.caption_enter_duration_ms,
            "caption_enter_scale_start": style.caption_enter_scale_start,
            "caption_enter_y_offset_ratio": style.caption_enter_y_offset_ratio,
            "word_reveal_duration_ms": style.word_reveal_duration_ms,
            "highlight_reveal_duration_ms": style.highlight_reveal_duration_ms,
            "highlight_reveal_scale_start": style.highlight_reveal_scale_start,
        },
        "shadow": {
            "color": style.shadow_color,
            "alpha": style.shadow_alpha,
            "offset": style.shadow_offset,
            "blur": style.shadow_blur,
        },
        "glow": {
            "enabled": style.white_glow_enabled,
            "alpha": style.white_glow_alpha,
            "highlight_alpha": style.white_glow_highlight_alpha,
            "blur_ratio": style.white_glow_blur_ratio,
        },
        "stroke": {
            "width": style.outline_width,
            "color": style.outline_color,
        },
    }
