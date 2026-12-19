"""Explicit manual template identities composed from production primitives."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .caption_style_presets import (CaptionStylePresetName, CaptionStylePreset, CAPTION_STYLE_PRESETS)
from .keyword_card_treatments import (BILLBOARD, BILLBOARD_CLASSIC, BLAZE, ECLIPSE, HORIZON, LUXE, OVERDRIVE, SKYLINE,
                                      BackgroundCardStyle)
from .karaoke_pill import KaraokePill
from .typing_reveal import TypingReveal
from magic_hour_subtitles._4_layout.caption_composition import CaptionCompositionPolicy
from ..palette.palette_registry import PaletteId
from ..typography.typography import FONT_REGISTRY
from ..motion.motion_style_plan import MotionStylePlan, MotionProvenance
from .content_style_policies import PlacementPolicyType
from ..._1_understanding.content_profile import ContentStyleProfile
from magic_hour_subtitles.core.contracts import PodcastFormat
from magic_hour_subtitles.core.models import CaptionOverrides


TEMPLATE_REGISTRY_VERSION = 1


@dataclass(frozen=True)
class TemplateLook:
    """One named look of a template: its style preset and, when the look
    changes how cards behave, its own card style (None: the template's)."""
    preset: CaptionStylePreset
    background_card: BackgroundCardStyle | None = None


@dataclass(frozen=True)
class CaptionTemplateSpec:
    """Manual styling authority composed from existing renderer primitives.

    Frame containment, platform margins and aspect fitting remain LayoutConfig /
    LayoutEngine responsibilities. Local contrast support remains a safety pass.
    """
    template_id: str
    preset: CaptionStylePreset
    # Product name shown wherever a template is offered.
    label: str = ""
    # Named looks of this one template, chosen with PipelineConfig.template_variant.
    # The first is the template's own preset and card (the default).
    variants: tuple[tuple[str, TemplateLook], ...] = ()
    composition: CaptionCompositionPolicy = CaptionCompositionPolicy()
    version: int = TEMPLATE_REGISTRY_VERSION
    listed: bool = False
    palette_id: PaletteId | None = None
    motion: MotionStylePlan | None = None
    max_lines: int | None = None
    # Row limit for landscape frames when it differs from ``max_lines``.
    landscape_max_lines: int | None = None
    default_placement: PlacementPolicyType | None = None
    emphasis_threshold: float | None = None
    preferred_regions: tuple[str, ...] = ()
    # Redline's kinetic support/hero text grammar and its subject-pocket fit
    # (style.redline_treatments). Placement is face_side_placement.
    kinetic_grammar: bool = False
    # One horizontally centered reading line inside platform safe areas;
    # blocks move only for verified face/occupancy conflicts.
    reading_line_placement: bool = False
    # Face-side placement (placement.PlacementPlanner.plan_fixed_face_side):
    # the whole block sits beside the speaker's face on the side they face,
    # holding one position per shot. A template that also has
    # reading_line_placement uses it by default and can opt out per run
    # (PipelineConfig.face_side_policy "classic"); otherwise it is the
    # template's only placement.
    face_side_placement: bool = False
    # Face-side shot hold, so captions do not follow a face that moves or turns
    # inside a shot: "steady" (Caret: a shot's blocks are chosen together and
    # move only when clearly worth it) or "fixed" (Spotlight: one position per
    # shot, clear of all its faces). None fits blocks on their own
    # (PlacementPlanner shot_hold).
    face_side_shot_hold: str | None = None
    # Clear space face-side placement keeps around faces, as a share of the
    # frame's shorter side.
    face_side_gap_ratio: float = .025
    # Portrait face-side only: prefer positions that keep the speaker's body
    # clear, and fall back to the safe top band instead of covering a person.
    portrait_person_rescue: bool = False
    # Treat a person mask with no verified face (masked, helmeted or turned
    # away) as a head to keep captions off.
    person_head_avoidance: bool = False
    # Reading line: hold one position for a whole shot (re-evaluated at cuts unless
    # ``hold_position_across_cuts``),
    # then keep each shot's held position after the landscape face-side pass
    # unless its measured box conflicts (PlacementPlanner.hold_shot_placements).
    hold_position_per_shot: bool = False
    # With ``hold_position_per_shot``: one home position for the whole video,
    # kept across cuts. A block whose home box conflicts takes its own
    # placement for that block only; the next block tries home again.
    hold_position_across_cuts: bool = False
    # Reading line (top-anchored, left-pinned): each shot's start goes beside
    # where the viewer looks (PlacementPlanner.focus_starts) instead of the
    # fixed anchor, which stays the fallback for diffuse evidence.
    focus_placement: bool = False
    # Reading line: minimum bottom inset (fraction of frame height) above the
    # platform's, with each block's visible ink below its box kept above it;
    # None keeps the platform safe area.
    reading_line_bottom_inset: float | None = None
    # Readability support (backing/edge) is resolved once per caption block.
    block_readability: bool = False
    # Extra function words that must not end a caption block (speech timing
    # is unchanged; only the boundary between adjacent blocks moves).
    weak_boundary_words: tuple[str, ...] = ()
    # After line fitting, move a dangling phrase-opening word ("because",
    # "for") into the next block when it still fits. Timing is unchanged.
    release_hanging_words: bool = False
    # Upper bound on words per caption block (None keeps the chunker's limits).
    max_block_words: int | None = None
    # Fewest words either part of such a split may keep (1 lets a three-word
    # block become two words and one, as Hush's reference does).
    min_split_part_words: int = 2
    # Shortest time (s) either part of such a split may stay on screen
    # (None keeps the chunker's anti-flash minimum).
    min_split_part_seconds: float | None = None
    # Shortest fragment a shot cut may leave on either side of a sentence
    # (None keeps chunking_rules.MIN_CUT_GROUP_SECONDS; 0 splits at every
    # cut, for templates that place each shot beside its own face).
    min_cut_group_seconds: float | None = None
    text_blend_mode: str = "normal"
    hero_threshold: float = 15.0
    hero_fraction: float = .10
    hero_gap_seconds: float = 6.0
    # Reference-recreation grammar shared by single-face templates. None/False
    # leaves every existing template on its established path.
    # Base font size as a fraction of frame height (CSS ``cqh``); fixed scale.
    font_height_ratio: float | None = None
    # Landscape override for ``font_height_ratio``; None keeps one ratio.
    landscape_font_height_ratio: float | None = None
    # Blocks end at sentence/clause punctuation, then hold (min, max)
    # characters including spaces (greedy, no semantic boundary scores).
    clause_char_limits: tuple[int, int] | None = None
    # Only sentence punctuation ends a block (tscaps boundary mode "sentence",
    # the default of a bare {"type": "boundary"}); False also ends at clauses.
    sentence_boundaries_only: bool = False
    # Shortest display a clause block keeps before joining a neighbour in the
    # same sentence (clause_char_limits with max_block_words). None keeps the
    # shared flash guard.
    min_block_seconds: float | None = None
    # One face per block; rows balanced by measured width within this fraction
    # of frame width (up to ``max_lines`` rows).
    balanced_row_width_ratio: float | None = None
    # Balanced rows never leave one ordinary word alone on a row in a block of
    # three or more words when another split fits; the accent may stand alone.
    avoid_lone_word_rows: bool = False
    # Primary reading-line anchor: which block edge sits at what fraction of
    # frame height ("top"/"center"/"bottom"). None keeps the planner default.
    reading_line_anchor: tuple[str, float] | None = None
    # Hold each block until the next one when the gap is at most this long,
    # otherwise this long past its last word (tscaps gap_free).
    hold_gap_seconds: float | None = None
    # One-word blocks: an implausibly long aligned word shows only its
    # plausible tail (template_adaptation.trim_stretched_onsets).
    trim_stretched_onsets: bool = False
    # Export on the exact source frame clock (compositor frame_exact_output).
    frame_exact_export: bool = False
    # Keyframe motion preset (magic_hour_subtitles._3_creative.motion.keyframe_motion) that
    # re-animates the layout's reveal states before readability approval.
    # None keeps every existing template on its layout reveal.
    keyframe_motion: str | None = None
    # Landscape only: place each shot epoch's whole composition beside the
    # single confident face when it fits (reusing the fixed-composition
    # face-side planner), else keep the reading line. Portrait is unchanged.
    landscape_face_side: bool = False
    # Small left-aligned lines around one isolated big word chosen by time on
    # screen (magic_hour_subtitles._3_creative.style.isolated_word_treatments). False leaves
    # every existing template unchanged.
    isolated_word_grammar: bool = False
    # Reading line pinned at this fraction of frame width for the block's left
    # text edge (tscaps horizontalAlign left). None keeps it centered.
    reading_line_left: float | None = None
    # Share of a face box a reading-line block may cover before it must move.
    # None keeps the planner default (only substantial coverage counts).
    reading_line_face_overlap: float | None = None
    # Every block stays on the anchored line; no face or occupancy moves it.
    reading_line_pinned: bool = False
    # One or two huge display words chosen by Redline's acoustic phrase stress
    # over small quiet support rows (magic_hour_subtitles._3_creative.style.
    # stressed_headline_treatments). False leaves every existing template unchanged.
    stressed_headline_grammar: bool = False
    # One centred row with an occasional same-baseline script word
    # (magic_hour_subtitles._3_creative.style.script_word_treatments). False leaves every
    # existing template unchanged.
    script_word_grammar: bool = False
    # Small left-aligned groups with script
    # accents (magic_hour_subtitles._3_creative.style.hush_treatments). False
    # leaves every existing template unchanged.
    hush_grammar: bool = False
    # Reading line centred on the single verified face's column (not the
    # frame) and allowed to overlay that face. False keeps it frame-centred.
    reading_line_face_column: bool = False
    # Every caption on cards behind the speaker, no subtitle line: font,
    # card geometry, entry motion and matte come from this style
    # (keyword_card_treatments.BackgroundCardStyle). None leaves every
    # existing template unchanged.
    background_card: BackgroundCardStyle | None = None
    # Letter-by-letter typing (style.typing_reveal).
    typing_reveal: TypingReveal | None = None
    # Whole block shown with a pill behind the spoken word (style.karaoke_pill).
    karaoke_pill: KaraokePill | None = None
    # Black glow and stronger shadow on blocks over bright backgrounds
    # (readability.apply_bright_backdrop_shadow), for white text without a
    # heavy authored shadow. False keeps the authored look (Redline's heavy
    # shadow already separates on white).
    bright_backdrop_shadow: bool = False
    # A soft black halo instead, for white text whose look has no dark edge
    # (readability.apply_bright_backdrop_halo); normal footage keeps it plain.
    bright_backdrop_halo: bool = False
    # Accent words take each shot's dominant vivid hue
    # (palette.scene_accent); the preset accent remains the fallback.
    scene_accent: bool = False
    # Characters on screen (palette.character_colors) give their blocks one
    # color each, before the scene accent; known neutral or ambiguous
    # characters keep the preset accent. Also labels voices and splits
    # blocks at speaker turns. Requires scene_accent.
    character_colors: bool = False
    # Frame band (left, top, right, bottom fractions) whose luma the scene
    # accent must read against. None keeps palette.scene_accent.CAPTION_BAND.
    scene_accent_band: tuple[float, float, float, float] | None = None
    # A shot color repeating the last shown hue takes the shot's next readable
    # hue, else the preset accent, so one dominant color cannot take over a
    # video (palette.scene_accent). Requires scene_accent.
    scene_accent_variety: bool = False
    # Shot colors recolor accents when no character color applies. False:
    # only character colors do; other blocks keep the preset accent.
    scene_accent_shot_colors: bool = True
    # A block that fits neither face pocket and whose centred fallback covers a
    # face takes the nearest clear spot (PlacementPlanner.face_clear_spot).
    face_clear_recovery: bool = False
    # Each spoken phrase's accent is its measured acoustic stress winner
    # (semantics.acoustic_phrase_stress), not the lexical keyword ranking.
    acoustic_phrase_stress: bool = False
    # Final geometry approval keeps the grammar's sealed per-word sizes and
    # fits only the rest of the block.
    sealed_word_sizes: bool = False
    # Portrait: the block may span the whole platform-safe width instead of
    # the wider generic portrait margin.
    portrait_full_safe_width: bool = False
    # Portrait as well as landscape: the grammar's face-side composition
    # planner (template_adaptation.landscape_face_side_planner) runs.
    portrait_face_side: bool = False
    # Behind-subject: only HERO blocks with confident person evidence may sit
    # behind the speaker (placement.occlusion_policy.gate_hero_only_occlusion).
    behind_subject_hero_only: bool = False
    # Keyframe entrance mirrored for a block right of the face, so it never
    # slides across the speaker.
    mirror_entrance_beside_face: bool = False


# Modal verbs and subject pronouns that must not end a spoken caption block.
SPOKEN_WEAK_BOUNDARY_WORDS = ("will", "would", "can", "could", "should", "must", "might",
                              "may", "shall", "i", "you", "we", "they", "he", "she", "it's", "i'm")

# Product status (docs/TEMPLATES.md). Final templates are the decided product
# set; drafts stay selectable for experimentation and may change freely.
FINAL_TEMPLATE_IDS = ("redline_kinetic", "sara", "ezra", "glow_script", "pastor", "overdrive",
                      "billboard", "skyline", "horizon", "swatch", "caret", "spotlight", "hush", "blaze")
DRAFT_TEMPLATE_IDS = ("eclipse", "luxe")

TEMPLATE_CATALOG = {
    "normal-subtitle": CaptionTemplateSpec(
        "normal-subtitle", CAPTION_STYLE_PRESETS[CaptionStylePresetName.NORMAL_SUBTITLE]),
}
TEMPLATE_CATALOG["redline_kinetic"] = CaptionTemplateSpec(
    "redline_kinetic", CAPTION_STYLE_PRESETS[CaptionStylePresetName.REDLINE_KINETIC], "Redline",
    version=10, listed=True, palette_id=PaletteId.MOTORSPORT_RED, max_lines=3,
    composition=CaptionCompositionPolicy(caption_width_ratio=.38),
    default_placement=PlacementPolicyType.BOTTOM_CENTER_SAFE,
    preferred_regions=("middle-left", "middle-right", "middle-center", "bottom-center"),
    kinetic_grammar=True, face_side_placement=True, block_readability=True,
    # Revision 10: when the centred fallback would cover a face, take the
    # nearest clear spot anywhere in the frame.
    face_clear_recovery=True,
    acoustic_phrase_stress=True, behind_subject_hero_only=True,
    # Founder 2026-10-31: Hulk's text green. Sara's character accent
    # recolors the red hero words; red stays the fallback. Revision 9
    # (founder 2026-11-11: orange and red on one clip read as a bug): no shot
    # colors, so an accent is red or its speaker's color.
    scene_accent=True, character_colors=True, scene_accent_shot_colors=False,
    frame_exact_export=True,
    release_hanging_words=True, max_block_words=4,
    weak_boundary_words=SPOKEN_WEAK_BOUNDARY_WORDS,
    emphasis_threshold=7.,
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=40., highlight_reveal_duration_ms=90.,
        normal_reveal_scale=1., highlight_reveal_scale=.96,
        highlight_reveal_kind="pop", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:redline_kinetic",))),
)
# Recreates tscaps templates/sara (MIT): template.json and style.scss at
# commit 9a34f7e. Only the reading line moves, and only for verified conflicts.
TEMPLATE_CATALOG["sara"] = CaptionTemplateSpec(
    "sara", CAPTION_STYLE_PRESETS[CaptionStylePresetName.SARA], "Sara",
    version=6, listed=True, max_lines=3, scene_accent=True, character_colors=True, scene_accent_variety=True,
    # line-height: 1 over IM Fell's hhea metrics (ascent 1854, descent 744 of
    # 2048 units) gives a .771/.229 em line box. Words are inline blocks
    # .22em apart less the -.048em tracking after their last letter: .172em,
    # i.e. .875 of the .9 x .218em measured space.
    composition=CaptionCompositionPolicy(word_spacing_multiplier=.875, line_box_em=(.771, .229)),
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center", "bottom-center"),
    # The 4.92cqh portrait reference and its V3 landscape proportion
    # (.060/.043), raised 12% for readability (founder 2026-10-24), then 1.25x
    # (founder 2026-11-28 asked up to 1.5x; Rahul found 1.5x too big in renders).
    font_height_ratio=.06875, landscape_font_height_ratio=.096, clause_char_limits=(9, 34), balanced_row_width_ratio=.60,
    avoid_lone_word_rows=True,
    # Landscape blocks take at most two rows (Rahul 2026-11-29: three is too much).
    landscape_max_lines=2,
    reading_line_placement=True, reading_line_anchor=("top", .62), hold_gap_seconds=1.,
    face_side_placement=True, portrait_person_rescue=True,
    frame_exact_export=True,
    block_readability=True, bright_backdrop_shadow=True,
    emphasis_threshold=11.,
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=160., highlight_reveal_duration_ms=160.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", reveal_opacity_start=.65, reveal_easing="css-ease",
        word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:sara",))),
)

# Final (tscaps reference recreation). Owner: Ezra template thread.
# Recreates tscaps templates/ezra (MIT): template.json and style.scss at commit
# 9a34f7e. Revision 3 improves phone readability in both orientations. Revision 4
# (2026-11-25) keeps a held start only when it covers no more face, a few
# frames past a cut no longer move a held caption, and a caption spoken into a
# new shot keeps its spot there while clear (2026-11-26).
TEMPLATE_CATALOG["ezra"] = CaptionTemplateSpec(
    "ezra", CAPTION_STYLE_PRESETS[CaptionStylePresetName.EZRA], "Ezra",
    version=4, listed=True, max_lines=6, landscape_face_side=True,
    # Words are inline blocks .08em margins apart: .863 of the .9 x .186em
    # measured Fraunces Bold space keeps the former Inter gap (.145em).
    composition=CaptionCompositionPolicy(word_spacing_multiplier=.863),
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center", "bottom-center"),
    # template.json: bare boundary splitter (sentence mode), then 6-35 chars.
    # Readable on a phone in both orientations, 12% above revision 3's
    # 5% / 6.7% (founder 2026-10-24); size and weight carry the emphasis.
    font_height_ratio=.056, landscape_font_height_ratio=.075,
    clause_char_limits=(6, 35), sentence_boundaries_only=True,
    isolated_word_grammar=True, sealed_word_sizes=True, mirror_entrance_beside_face=True,
    bright_backdrop_shadow=True,
    # Segment box top-left at 6% of the width and 55% of the height, held for
    # the shot so nearby captions start at exactly the same point.
    reading_line_placement=True, reading_line_anchor=("top", .55), reading_line_left=.06,
    # .10 matches the final 90% bottom safety margin, so nothing is nudged later.
    hold_position_per_shot=True, reading_line_bottom_inset=.10,
    # Founder 2026-10-31: follow the video's focus, not a fixed corner.
    focus_placement=True,
    hold_gap_seconds=1., frame_exact_export=True, keyframe_motion="ezra_entrance",
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=40., highlight_reveal_duration_ms=40.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:ezra",))),
)

# Final. Yellow headlines over Outfit Bold support (2026-11-01), headlines on about one block in
# three and calm spoken fades. Revision 7 (Rahul, 2026-11-13) sets the headlines in Passion One
# Black (OFL) in place of the unlicensed Gill Sans Ultra Bold Condensed of revisions 5-6.
TEMPLATE_CATALOG["pastor"] = CaptionTemplateSpec(
    "pastor", CAPTION_STYLE_PRESETS[CaptionStylePresetName.PASTOR], "Pastor",
    # Revision 6 (founder 2026-11-11): one home position kept across cuts.
    # Revision 8 (2026-11-25): face area decides a held home, lower blocks share
    # a line and headlines must stay long enough to read.
    # Revision 9 (2026-11-29): support 1.25x larger, every headline at least
    # 1.3x its support and support wrapped before it shrinks.
    version=9, listed=True, palette_id=PaletteId.PASTOR_YELLOW, max_lines=3,
    # Redline's spoken block boundaries and emphasis cadence.
    release_hanging_words=True, max_block_words=4, weak_boundary_words=SPOKEN_WEAK_BOUNDARY_WORDS,
    emphasis_threshold=7.,
    frame_exact_export=True,
    # Natural word spacing; opacity-only motion cannot collide on overshoot.
    # Landscape blocks may span 60% of the width (shared default 42%), so the
    # 50%-width headline is not capped by the text area (Rahul 2026-11-29).
    composition=CaptionCompositionPolicy(word_spacing_multiplier=1., caption_width_ratio=.60),
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center",),
    stressed_headline_grammar=True, block_readability=True, bright_backdrop_shadow=True,
    acoustic_phrase_stress=True, sealed_word_sizes=True, portrait_full_safe_width=True,
    # Founder 2026-11-11: keep the text static and move it only with a good
    # reason, not at every cut. Only detected faces move it: faceless person
    # "heads" from the mask were mostly hands and arms in product footage.
    hold_position_per_shot=True, hold_position_across_cuts=True, reading_line_bottom_inset=.10,
    # Sara's character/scene accent recolors the yellow headline
    # words only (support stays white; yellow is the fallback). Readability
    # is measured over the top reading band, where Pastor's blocks sit.
    scene_accent=True, character_colors=True, scene_accent_band=(.1, .03, .9, .4),
    # Founder 2026-10-31: support too small. Portrait 6.2% (from 5.2%);
    # landscape keeps 7.5%, where the 50%-width headline would otherwise fall
    # under twice the support and be demoted (Rahul 2026-11-01). Both raised
    # 1.25x (founder 2026-11-28 asked ~1.5x; Rahul chose 1.25x from renders);
    # the width-fitted headline keeps its size.
    font_height_ratio=.0775, landscape_font_height_ratio=.09375,
    reading_line_placement=True, reading_line_anchor=("top", .07),
    # The top band is where faces are: any real overlap moves the block.
    reading_line_face_overlap=.01,
    # Landscape: beside the speaker when a face blocks the top line.
    landscape_face_side=True,
    keyframe_motion="pastor_fade",
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=40., highlight_reveal_duration_ms=40.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:pastor",))),
)


# Final (VEED reference recreation). Owner: glow script template thread.
# Recreates VEED's automatic "glow + script word" captions from the export
# benchmarks/veed_outputs/tom_holland_social_anxiety_01.mp4 (preset name not
# identified). Status: final.
TEMPLATE_CATALOG["glow_script"] = CaptionTemplateSpec(
    "glow_script", CAPTION_STYLE_PRESETS[CaptionStylePresetName.GLOW_SCRIPT], "Glow Script",
    version=4, listed=True, max_lines=1,
    # Tight word gaps, as the reference's tracked-in lines.
    composition=CaptionCompositionPolicy(word_spacing_multiplier=.8),
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center", "bottom-center"),
    # Revision 2 raises landscape body size for inline phone viewing.
    # Portrait: 4.5% reads at phone size; long lines wrap into two rows.
    font_height_ratio=.045, landscape_font_height_ratio=.067,
    # Phrase/punctuation blocks of at most 5 words on one line.
    clause_char_limits=(0, 26), max_block_words=5, script_word_grammar=True, portrait_face_side=True,
    bright_backdrop_shadow=True,
    # Landscape: beside the speaker's face (Sara/Redline face-side policy),
    # else the frame-centred line at mid height. Portrait: the line over the
    # speaker's face column at mid height, as the reference; frame-centred
    # without one verified face. Only occupancy conflicts move it.
    reading_line_placement=True, reading_line_anchor=("center", .5), reading_line_face_column=True,
    landscape_face_side=True, portrait_person_rescue=True, hold_gap_seconds=1.,
    # One position per shot: no jump between a shot's captions.
    face_side_shot_hold="fixed",
    frame_exact_export=True,
    # Body and occasional script words fade in over 70 ms.
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=70., highlight_reveal_duration_ms=70.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:glow_script",))),
)

# VEED reference recreation. Owner: style.keyword_card_treatments
# (BILLBOARD) and this entry. Recreates VEED's "lime card" exports of
# assets/inputs/smriti_mandhana_emotions_interview_clip.mp4 and
# solo_podcast_short.mp4: every caption on lime cards behind the speaker, no
# subtitle line.
TEMPLATE_CATALOG["billboard"] = CaptionTemplateSpec(
    "billboard", CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD], "Billboard",
    # Revision 4 (founder review 2026-11-11): one word per card, shown with no wipe.
    # Revision 5 (2026-11-15): the classic look loses its wipe too.
    # Revision 6 (founder review 2026-11-17): lane and size held per shot.
    # Revision 7 (founder 2026-11-28): portrait cards start near the top when
    # a high head leaves no room above it.
    # Revision 8 (2026-12-05): exports on the exact source clock.
    version=8, listed=True, max_lines=1,
    default_placement=PlacementPolicyType.BOTTOM_CENTER_SAFE,
    preferred_regions=("bottom-center",),
    # VEED's subtitle line is Inter at 9.1% of the frame height (x-height 4.7%
    # and line widths on the 720p export); portrait keeps the earlier ratio.
    font_height_ratio=.058, landscape_font_height_ratio=.091,
    # A few words at a time on one line. VEED's line reaches 75% of the width;
    # layout still counts the card's opening words, so allow 85%.
    # VEED's phrases cross commas and break at sentence ends.
    clause_char_limits=(0, 30), sentence_boundaries_only=True, max_block_words=5,
    # VEED holds each card about 1.2 s; very short phrases join a neighbour.
    min_block_seconds=.8,
    composition=CaptionCompositionPolicy(caption_width_ratio=.85),
    reading_line_placement=True, reading_line_anchor=("bottom", .95), hold_gap_seconds=.6,
    background_card=BILLBOARD,
    # Rahul 2026-11-12: the original VEED look (one- or two-word cards at a
    # fixed anchor with a short delayed wipe) is a look, not its own template.
    variants=(("one-word", TemplateLook(CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD])),
              ("classic", TemplateLook(CAPTION_STYLE_PRESETS[CaptionStylePresetName.BILLBOARD],
                                       background_card=BILLBOARD_CLASSIC))),
    emphasis_threshold=float("inf"),
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=0., highlight_reveal_duration_ms=0.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:billboard",))),
)

# VEED reference recreation, same owner as billboard.
# Recreates VEED's second lime export of assets/inputs/solo_podcast_short.mp4:
# no card; each block's last word(s) in huge lime capitals behind the speaker,
# dropping into place word by word, under small shaded white handwritten
# lead-in words. Final for action/B-roll (2026-11-05). Blocks split into groups of up to four
# words (lead_in_split), so a big word comes early. Revision 3 (founder
# 2026-11-11): much bigger big words, and only the last word big when two would be small.
TEMPLATE_CATALOG["skyline"] = replace(
    TEMPLATE_CATALOG["billboard"], template_id="skyline", variants=(),  # Billboard's looks swap its own cards.
    # Revision 4 (founder 2026-11-28): bigger glowing white lead-ins and
    # Billboard's person-aware placement, above a high head in portrait.
    # Revision 5 (2026-12-05): exports on the exact source clock.
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.SKYLINE], label="Skyline", version=6,
    background_card=SKYLINE,
    motion=replace(TEMPLATE_CATALOG["billboard"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:skyline",))))

# Creator-academy promo recreation (Rahul's founder reference 2026-12-03),
# same owner as skyline: big red (pink over dark footage) League Spartan Black words behind
# the speaker's head under white League Spartan ExtraBold lead-in words (BLAZE).
# Final: the founder approved it (2026-12-05).
TEMPLATE_CATALOG["blaze"] = replace(
    TEMPLATE_CATALOG["skyline"], template_id="blaze",
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.BLAZE], label="Blaze", version=2,
    # Revision 2 (founder 2026-12-04, flicker): posters cut out without a
    # blink and composite on the exact source clock.
    background_card=BLAZE,
    # One poster per sentence, as the reference ("We're gonna finally release
    # the files!", "Everything is going to be there!").
    clause_char_limits=(0, 48), max_block_words=8,
    motion=replace(TEMPLATE_CATALOG["skyline"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:blaze",))))

# VEED reference recreation, same owner as billboard and skyline.
# Recreates VEED's portrait export of the extreme sports montage (letterboxed
# in 720x1280): each group's first word or two in big pale-yellow Gloock
# hanging from the picture's top edge behind the people in the shot, the rest
# small and centred under the picture (HORIZON).
TEMPLATE_CATALOG["horizon"] = replace(
    TEMPLATE_CATALOG["skyline"], template_id="horizon",
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.HORIZON], label="Horizon",
    # Revision 2 (founder 2026-11-28, Rahul 2026-12-01): on full-frame
    # portrait with a face, the big words fit above the head and the small
    # line sits just below the chin; landscape and letterbox are unchanged.
    # Revision 3 (2026-12-05): exports on the exact source clock.
    version=4, background_card=HORIZON,
    motion=replace(TEMPLATE_CATALOG["skyline"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:horizon",))))

# Experiment (fan-edit reference recreation). Owner: behind-the-subject thread.
# Recreates a Spider-Man fan edit (960x720): small white condensed capitals
# low on the frame, and only short complete sentences in big white capitals
# across the speaker's forehead, words grey until spoken (ECLIPSE).
# Draft: the person matte runs only while a headline is behind the speaker.
# Exit: PROMOTE after founder review, otherwise DELETE the entry, preset and ECLIPSE.
TEMPLATE_CATALOG["eclipse"] = replace(
    TEMPLATE_CATALOG["billboard"], template_id="eclipse", variants=(),  # Billboard's looks swap its own cards.
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.ECLIPSE], label="Eclipse",
    # Revision 2 (2026-12-05): exports on the exact source clock.
    version=2, background_card=ECLIPSE,
    font_height_ratio=.038, landscape_font_height_ratio=.057,
    clause_char_limits=(0, 32), max_block_words=6, reading_line_anchor=("bottom", .9),
    motion=replace(TEMPLATE_CATALOG["billboard"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:eclipse",))))

# Final (motorbike POV edit recreation). One wide capital word at a time,
# centred, hard cuts; intense words fill the frame in front of the footage
# (OVERDRIVE). No person matte, so it runs like any manual template.
TEMPLATE_CATALOG["overdrive"] = replace(
    TEMPLATE_CATALOG["billboard"], template_id="overdrive", variants=(),  # Billboard's looks swap its own cards.
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.OVERDRIVE], label="Overdrive",
    # Revision 3 (2026-12-05): exports on the exact source clock.
    version=3, listed=True, background_card=OVERDRIVE,
    # Druk Wide capitals are 0.744 of the font size. Founder 2026-11-28: 1.5x
    # the reference's 9.7% ink (revision 1: .070/.1257). A one-character
    # budget makes every word its own block.
    font_height_ratio=.105, landscape_font_height_ratio=.1886, text_blend_mode="difference",
    palette_id=PaletteId.OVERDRIVE_SILVER,
    clause_char_limits=(0, 1), sentence_boundaries_only=False, max_block_words=1, min_block_seconds=None,
    reading_line_anchor=("center", .49), reading_line_pinned=True, hold_gap_seconds=.15,
    trim_stretched_onsets=True,
    motion=replace(TEMPLATE_CATALOG["billboard"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:overdrive",))))

# Real-estate promo recreation (Rahul's reference 2026-12-10), same owner as
# Overdrive: every word is its own block; picked phrases become lock-ups
# (small white words over one big gold, magenta or white word, sliding in
# from the left) and the rest stay talk words, one at a time in white medium
# italics, sized and placed by the face (LUXE).
TEMPLATE_CATALOG["luxe"] = replace(
    TEMPLATE_CATALOG["overdrive"], template_id="luxe",
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.LUXE], label="Luxe", version=1, background_card=LUXE,
    font_height_ratio=.05, landscape_font_height_ratio=.08, text_blend_mode="normal",
    bright_backdrop_halo=True,
    palette_id=None, reading_line_anchor=("center", .58),
    motion=replace(TEMPLATE_CATALOG["overdrive"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:luxe",))))

# Original design (founder reference smile_tags_reference.mp4), centred rows
# beside the speaker's face. Measured on the 1136x720 reference: cap height
# 8.75% of the height (Londrina caps are 0.718 em), tags 28 px (0.32 em) apart,
# rows 129 px (1.48 em) apart. Revision 2 (founder 2026-11-11) replaces the
# per-word tags and tape letters with ransom-note letters, each cut from a
# different magazine (caption_style_presets.SWATCH_CUTOUTS).
TEMPLATE_CATALOG["swatch"] = CaptionTemplateSpec(
    "swatch", CAPTION_STYLE_PRESETS[CaptionStylePresetName.SWATCH], "Swatch",
    # Founder 2026-11-28: one look, magazine (the chaotic and swatch-colours
    # looks are in git history).
    version=3, listed=True, max_lines=2,
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center",),
    # Founder 2026-11-28: letters 1.5x revision 2's size in landscape
    # (.105); portrait (.074) about 1.5x, as far as two words a row fit.
    font_height_ratio=.11, landscape_font_height_ratio=.1575,
    clause_char_limits=(0, 16), max_block_words=3, min_block_seconds=.8,
    balanced_row_width_ratio=.40,
    # Founder 2026-11-28: rows closer together (revision 2: 4.6, 1.48 em
    # apart); the line gap is at its lower bound, so rows sit about 1.0 em
    # apart. Words 0.5 em apart (Londrina's space is 0.2 em).
    composition=CaptionCompositionPolicy(word_spacing_multiplier=2.5, line_gap_multiplier=.8, center_rows=True),
    # The reference leaves at least about 17% of the height beside the face;
    # tight two-person interviews have no room for that.
    face_side_placement=True, portrait_person_rescue=True, face_side_gap_ratio=.08,
    emphasis_threshold=float("inf"),
    motion=replace(TEMPLATE_CATALOG["billboard"].motion,
                   provenance=MotionProvenance(source="preset", reasons=("template:swatch",))))

# Experiments reachable only through the CLI's --caption-style-preset; never
# offered in the HQ integration.
CLI_ONLY_TEMPLATE_IDS: tuple[str, ...] = ()

# Normal mode: fixed phone-readable sizes in both orientations (a landscape
# frame watched inline on a phone is about 219pt tall).
TEMPLATE_CATALOG["normal-subtitle"] = replace(TEMPLATE_CATALOG["normal-subtitle"], label="Normal", version=2,
                                              font_height_ratio=.05, landscape_font_height_ratio=.067)

# Every manual template the CLI offers: the status lists above are the one
# place a template's product status is declared.
MANUAL_TEMPLATE_IDS = (*FINAL_TEMPLATE_IDS, *DRAFT_TEMPLATE_IDS)

# VEED reference recreation: Bricolage Grotesque,
# placed beside the face like Sara and Swatch, typing on letter by letter
# (style.typing_reveal). Revision 2 (founder 2026-11-11) removes VEED's moving bar.
TEMPLATE_CATALOG["caret"] = replace(
    TEMPLATE_CATALOG["normal-subtitle"], template_id="caret",
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.CARET], label="Caret", version=3, listed=True, max_lines=2,
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE, preferred_regions=("middle-center",),
    clause_char_limits=(0, 22), max_block_words=4, balanced_row_width_ratio=.40,
    # Normal's sizes (.05/.067) raised 1.25x in portrait and 1.5x in landscape
    # (founder 2026-11-28 asked ~1.5x; Rahul chose per orientation from renders).
    font_height_ratio=.0625, landscape_font_height_ratio=.1005,
    # One accent word a block, chosen as Sara chooses it (this also resolves the
    # per-word styles the face-side row fitter measures). Its colour comes from
    # the scene, else gold; no character colours (Rahul 2026-11-26).
    emphasis_threshold=11., scene_accent=True, scene_accent_variety=True,
    face_side_placement=True, portrait_person_rescue=True,
    face_side_shot_hold="steady",
    # A fixed line box: the baseline sits at one depth whatever letters a row
    # has, so captions placed at one top edge never shift (ink stacking moved
    # rows without tall letters up to 9 px). 1.08 em keeps the row spacing.
    composition=replace(TEMPLATE_CATALOG["normal-subtitle"].composition or CaptionCompositionPolicy(),
                        line_box_em=(.78, .30)),
    # White text, never a box (CARET.no_backing): bright captions get Sara's dark glow.
    block_readability=True, bright_backdrop_shadow=True,
    typing_reveal=TypingReveal("library_bricolage_grotesque_static_bricolagegrotesque_14pt_bold"))

# Original design: the market's most used caption style (word-by-word bold
# sans with the spoken word highlighted). The whole block sits beside the
# speaker's face (shared face-side policy, as Sara, Swatch and Caret) and a
# pill moves behind each word as it is spoken (style.karaoke_pill).
# --face-side-policy classic keeps the lower reading line.
TEMPLATE_CATALOG["spotlight"] = replace(
    TEMPLATE_CATALOG["normal-subtitle"], template_id="spotlight",
    # Revision 3 (Rahul, 2026-11-26): one position per shot, and the pill takes
    # the speaker's or shot's colour as Sara and Pastor do; violet is the fallback.
    preset=CAPTION_STYLE_PRESETS[CaptionStylePresetName.SPOTLIGHT], label="Spotlight", version=4, listed=True,
    max_lines=2, default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center", "bottom-center"),
    # Short blocks keep one size. Revision 2: rows wrap at 68% of the width, inside
    # the portrait design inset (15% a side), so a block that falls below the face
    # wraps into two rows instead of being shrunk; landscape text 8.5% (was 7.2%).
    # Revision 4: both 1.25x (founder 2026-11-28 asked 1.25-1.3x; Rahul chose
    # 1.25x over 1.5x from renders, where half the landscape blocks wrapped).
    font_height_ratio=.065, landscape_font_height_ratio=.10625,
    clause_char_limits=(0, 18), max_block_words=3, balanced_row_width_ratio=.68,
    # Room between words for the pill's padding on both sides.
    composition=CaptionCompositionPolicy(word_spacing_multiplier=1.6),
    reading_line_placement=True, reading_line_anchor=("center", .70), hold_gap_seconds=.6,
    face_side_placement=True, portrait_person_rescue=True, face_side_shot_hold="fixed",
    scene_accent=True, character_colors=True,
    emphasis_threshold=float("inf"), bright_backdrop_shadow=True, frame_exact_export=True,
    karaoke_pill=KaraokePill("#7C4DFF"))

# Final (founder-recommended, 2026-12-01). Podcast-edit recreation
# (Bending Spoons interview reference): groups of up
# to two quiet lowercase words in a soft white bloom, left-aligned beside
# the speaker, built word by word; script accents on clause endings
# (style.hush_treatments).
TEMPLATE_CATALOG["hush"] = CaptionTemplateSpec(
    "hush", CAPTION_STYLE_PRESETS[CaptionStylePresetName.HUSH], "Hush",
    # Revision 2 (2026-12-02): a shot that fits beside the face only without
    # its widest groups shrinks just those groups (hush_treatments.shrink_outliers).
    # Revision 3 (2026-12-16): a soft dark halo on bright footage (bright_backdrop_halo).
    version=3, listed=True, max_lines=1,
    # The reference's words almost touch ("allthe", "inlife").
    composition=CaptionCompositionPolicy(word_spacing_multiplier=.7),
    default_placement=PlacementPolicyType.MIDDLE_CENTER_SAFE,
    preferred_regions=("middle-center", "bottom-center"),
    # Reference body x-height 18 px of 360 in landscape; Figtree's shorter
    # x-height needs 9.9% of frame height to match it (Plus Jakarta Sans
    # matched at 9.2%); portrait 6.8% (5.4% read too small, Rahul
    # 2026-12-01), wrapping a long group into two centred rows.
    font_height_ratio=.068, landscape_font_height_ratio=.099,
    # Mostly two-word groups, as the reference ("there are" / "worse things").
    clause_char_limits=(0, 16), max_block_words=2, min_split_part_words=1,
    min_split_part_seconds=.25, min_block_seconds=.25, min_cut_group_seconds=0.,
    hush_grammar=True,
    reading_line_placement=True, reading_line_anchor=("center", .70),
    landscape_face_side=True, portrait_face_side=True, portrait_person_rescue=True,
    face_side_shot_hold="fixed", hold_gap_seconds=.6,
    # The reference has no dark glow; only bright footage, where white words
    # would not read, gets the soft halo.
    bright_backdrop_halo=True, frame_exact_export=True,
    # Words appear at their onsets with no entrance (the glow flash is
    # hush_treatments.apply_glow_flash); the next group replaces the line on a cut.
    motion=MotionStylePlan(caption_enter_enabled=False,
        caption_enter_scale_start=1., caption_enter_y_offset_ratio=0.,
        word_reveal_duration_ms=0., highlight_reveal_duration_ms=0.,
        normal_reveal_scale=1., highlight_reveal_scale=1.,
        highlight_reveal_kind="fade", word_reveal_delay_ms=0, perceptual_word_offset_ms=0,
        provenance=MotionProvenance(source="preset", reasons=("template:hush",))),
)

FALLBACK_TEMPLATE_ID = "normal-subtitle"


@dataclass(frozen=True)
class TemplateSelection:
    template_id: str
    preset: CaptionStylePresetName
    version: int
    reason_codes: tuple[str, ...]
    fallback: bool = False
    source: str = "automatic"
    variant: str | None = None  # a name from the template's ``variants``; None: the default
    overrides: CaptionOverrides | None = None  # the user's fonts, colours and border

    @property
    def template(self) -> CaptionTemplateSpec:
        from .caption_overrides import apply_overrides
        spec = TEMPLATE_CATALOG[self.template_id]
        if self.variant is not None:
            look = dict(spec.variants)[self.variant]
            spec = replace(spec, preset=look.preset, background_card=look.background_card or spec.background_card)
        return apply_overrides(spec, self.overrides)


def check_template_variant(spec: CaptionTemplateSpec, variant: str | None) -> None:
    """Raise ``ValueError`` naming the choices when ``variant`` is not one of the template's."""
    if variant is not None and variant not in dict(spec.variants):
        choices = ", ".join(name for name, _ in spec.variants) or "none"
        raise ValueError(f"Template {spec.template_id!r} has no variant {variant!r} (variants: {choices})")


def _require_template_fonts(spec: CaptionTemplateSpec) -> None:
    """Fail clearly when a template's font is not installed.

    Distributions leave out font families whose license is pending (setup.py),
    so a requested template that needs one stops here instead of in rendering.
    """
    for key in (spec.preset.primary_font, spec.preset.hero_font):
        font = FONT_REGISTRY.get(key)
        if font is None or not font.path.is_file():
            where = font.path if font is not None else "the font registry"
            raise FileNotFoundError(
                f"Template {spec.template_id!r} needs font {key!r}, which is not installed ({where}). "
                "Packaged builds exclude fonts whose license is pending; see docs/FONT_LIBRARY.md."
            )


def resolve_production_template(
    profile: ContentStyleProfile | None = None,
    *,
    podcast_format: PodcastFormat | None = None,
    explicit_template: str | CaptionStylePresetName | None = None,
    auto_template: str | CaptionStylePresetName | None = None,
    variant: str | None = None,
    overrides: CaptionOverrides | None = None,
) -> TemplateSelection:
    """Resolve a current manual design or the deterministic safe fallback.

    An invalid explicit request falls back; it never silently becomes Auto.
    Profile arguments are accepted for compatibility, but cannot select designs.
    auto_template is a legacy explicit-selection argument, not the Auto product.
    """
    requested = explicit_template if explicit_template is not None else auto_template
    if requested is not None:
        key = requested.value if isinstance(requested, CaptionStylePresetName) else requested
        spec = TEMPLATE_CATALOG.get(key)
        if spec is not None:
            from .caption_overrides import check_overrides
            check_template_variant(spec, variant)
            check_overrides(spec, overrides)
            selection = TemplateSelection(spec.template_id, spec.preset.name, spec.version,
                                          ("selection:explicit" if explicit_template is not None
                                           else "selection:auto",),
                                          source="manual" if explicit_template is not None else "automatic",
                                          variant=variant, overrides=overrides)
            _require_template_fonts(selection.template)
            return selection
        return TemplateSelection(FALLBACK_TEMPLATE_ID, CaptionStylePresetName.NORMAL_SUBTITLE,
                                 TEMPLATE_CATALOG[FALLBACK_TEMPLATE_ID].version, ("fallback:unknown-template",),
                                 True, "fallback")
    return TemplateSelection(FALLBACK_TEMPLATE_ID, CaptionStylePresetName.NORMAL_SUBTITLE,
                             TEMPLATE_CATALOG[FALLBACK_TEMPLATE_ID].version, ("fallback:no-selection",),
                             True, "fallback")
