"""Data models for Magic Hour Dynamic Subtitles pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import os
import re
from typing import TYPE_CHECKING, Any

from .._3_creative.typography.display_text import format_display_text

from .contracts import (
    CaptionStyleMode,
    ContentCategory,
    ContentFormat,
    PodcastFormat,
    SubtitleMode,
)

if TYPE_CHECKING:
    from .._1_understanding.analysis_bundle import AnalysisBundle
    from .._2_speech.canonical_speech import CanonicalSpeechPlan
    from .._3_creative.creative_context import CreativeContext
    from .._1_understanding.content_classification import ContentClassification, GenrePrediction
    from .._1_understanding.content_profile import ContentStyleProfile
    from .._1_understanding.occupancy.track import OccupancyTrack


@dataclass
class Word:
    """A single transcribed word with timing information from Whisper."""

    text: str
    start: float
    end: float
    confidence: float = 1.0
    asr_start: float | None = None
    asr_end: float | None = None
    aligned_start: float | None = None
    aligned_end: float | None = None
    alignment_score: float | None = None
    alignment_source: str = "asr"
    speaker_id: str | None = None

    @property
    def raw_start(self) -> float:
        return self.asr_start if self.asr_start is not None else self.start

    @property
    def raw_end(self) -> float:
        return self.asr_end if self.asr_end is not None else self.end

    def visual_reveal_time(self, offset_ms: float = 30.0) -> float:
        base = max(self.start, self.aligned_start if self.aligned_start is not None else self.start)
        return base + offset_ms / 1000.0


@dataclass
class Caption:
    """A natural group of timed words displayed together."""


    words: list[Word] = field(default_factory=list)

    @property
    def text(self) -> str:
        return format_display_text([word.text for word in self.words])

    @property
    def start(self) -> float:
        return self.words[0].start if self.words else 0.0

    @property
    def end(self) -> float:
        return self.words[-1].end if self.words else 0.0


class Tone(str, Enum):
    NEUTRAL = "neutral"
    EXCITED = "excited"
    SERIOUS = "serious"
    QUESTION = "question"


class ExpressionType(str, Enum):
    NONE = "none"
    CONTENT_KEYWORD = "content-keyword"
    TONE_TRIGGER = "tone-trigger"
    NUMERIC_MAGNITUDE = "numeric-magnitude"
    CONTRAST_REVEAL = "contrast-reveal"
    QUESTION_CUE = "question-cue"


class FontRole(str, Enum):
    PRIMARY = "normal"
    HIGHLIGHT = "editorial"
    NUMERIC = "numeric"
    # Backward-compatible aliases and wire values for saved V1/V2 states.
    NORMAL = PRIMARY
    EDITORIAL = HIGHLIGHT


class SemanticFontRole(str, Enum):
    BASE = "base"
    EDITORIAL = "editorial"
    EMOTIONAL = "emotional"
    TECHNICAL = "technical"
    NUMERIC = "numeric"
    IMPACT = "impact"
    KEYWORD = "keyword"


@dataclass(frozen=True)
class CaptionStyle:
    """Restrained tone-specific overrides for one caption."""

    font_color: str
    active_color: str
    keyword_color: str
    outline_width_delta: int = 0
    keyword_scale: float = 1.10
    active_scale: float = 1.15
    combined_scale: float = 1.20
    active_y_offset_frac: float = 0.0
    editorial_scale: float = 1.12
    active_scale_delta: float = 0.05


@dataclass(frozen=True)
class CaptionPlan:
    """Analyzed caption ready for dynamic layout and rendering."""

    caption: Caption
    tone: Tone
    keyword_indices: tuple[int, ...]
    style: CaptionStyle
    expression_types: tuple[ExpressionType, ...] = ()
    hero_emphasis_index: int | None = None
    confident_emphasis_index: int | None = None
    dynamic_hero_index: int | None = None
    hero_score: float = 0.0
    hero_reason: str = ""
    semantic_font_roles: tuple[SemanticFontRole, ...] = ()
    emphasis_intent: str | None = None
    treatment_plan: Any | None = None
    primary_span: tuple[int, ...] = ()
    keyword_spans: tuple[tuple[int, ...], ...] = ()
    prominence_reasons: tuple[str, ...] = ()
    motion_style_plan: Any | None = None
    resolved_lines: tuple[ResolvedCaptionLine, ...] = ()
    resolved_word_styles: tuple[ResolvedWordStyle, ...] = ()
    design_intensity: str = ""
    design_composition: str = ""
    # Resolved display end after the last word (a template hold); None ends
    # the block at its last word as before. Never extends past the next block.
    hold_until: float | None = None

    @property
    def keywords(self) -> list[str]:
        return [self.caption.words[index].text for index in self.keyword_indices]

    def expression_for(self, index: int) -> ExpressionType:
        if 0 <= index < len(self.expression_types):
            return self.expression_types[index]
        return ExpressionType.NONE

    @property
    def expressions(self) -> list[tuple[str, ExpressionType]]:
        return [
            (word.text, expression)
            for index, word in enumerate(self.caption.words)
            if (expression := self.expression_for(index)) is not ExpressionType.NONE
        ]


_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
# Installed wheels carry the tracked model files here (setup.py).
_PACKAGE_MODELS = Path(__file__).resolve().parents[1] / "assets" / "models"


def cache_directory(name: str) -> Path | None:
    """The folder for one persistent result cache, or None when caching is off.

    Every persistent cache (frame analysis, speech, person matte) lives under
    ``MAGIC_HOUR_CACHE_DIR`` (default ``.cache`` in the working directory);
    ``MAGIC_HOUR_CACHE=off`` turns them off. ``prune_cache_folder`` keeps
    each folder within its size cap.
    """
    if os.environ.get("MAGIC_HOUR_CACHE", "").lower() in ("off", "0", "false", "no"):
        return None
    return Path(os.environ.get("MAGIC_HOUR_CACHE_DIR") or ".cache") / name


def prune_cache_folder(folder: Path, limit_bytes: float, *, keep: str | None = None) -> int:
    """Delete the least recently used entries until ``folder`` fits ``limit_bytes``.

    An entry is every file sharing a name stem (``<key>.npz`` with
    ``<key>.json``); hidden temporaries are never touched, and nor is the
    entry ``keep``. Files another worker deletes or holds open at the same
    time are skipped, so pruning never fails the render that triggered it.
    Returns the number of entries removed.
    """
    entries: dict[str, list] = {}
    for path in folder.glob("*"):
        if path.name.startswith(".") or not path.is_file():
            continue
        try:
            status = path.stat()
        except OSError:
            continue  # Removed meanwhile.
        entry = entries.setdefault(path.name.split(".")[0], [0., 0, []])
        entry[0] = max(entry[0], status.st_mtime)
        entry[1] += status.st_size
        entry[2].append(path)
    total = sum(size for _mtime, size, _paths in entries.values())
    removed = 0
    for stem, (_mtime, size, paths) in sorted(entries.items(), key=lambda item: item[1][0]):
        if total <= limit_bytes:
            break
        if stem == keep:
            continue
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass  # Open elsewhere (Windows) or already gone.
        total -= size
        removed += 1
    return removed


def cache_limit_bytes(variable: str, default_mb: float) -> float:
    """A cache's size limit from ``variable`` (megabytes), else ``default_mb``."""
    try:
        return float(os.environ.get(variable) or default_mb) * 1024 * 1024
    except ValueError as exc:
        raise ValueError(f"{variable} must be a number of megabytes") from exc


def source_fingerprint(*modules) -> str:
    """sha256 of the given modules' source files: a cache made by other code is a miss."""
    import hashlib
    import inspect
    digest = hashlib.sha256()
    for module in modules:
        digest.update(Path(inspect.getfile(module)).read_bytes())
    return digest.hexdigest()


def resolve_bundled_reference(reference: str) -> str:
    """Resolve a relative model/asset path independently of the working directory.

    A worker's ``MAGIC_HOUR_MODELS_DIR`` (see ``provisioning``) is searched
    first. Otherwise a relative path that exists from the working directory
    keeps that meaning, then the copy in this source checkout, then a file of
    the same name in ``assets/models`` (the one home for model files, e.g. the
    local ``yolo11n-seg.pt``), then the copy an installed wheel carries. Anything
    else, such as an Ultralytics model name it may download, is returned
    unchanged so the existing fallbacks still apply.
    """
    path = Path(reference)
    if path.is_absolute():
        return reference
    configured = os.environ.get("MAGIC_HOUR_MODELS_DIR")
    if configured:
        # "assets/models/x/y.onnx" lives at <dir>/x/y.onnx; bare names at <dir>/<name>.
        parts = path.parts[2:] if path.parts[:2] == ("assets", "models") else (path.name,)
        if parts and Path(configured).joinpath(*parts).exists():
            return str(Path(configured).joinpath(*parts))
    if path.exists():
        return reference
    for bundled in (_REPOSITORY_ROOT / path, _REPOSITORY_ROOT / "assets" / "models" / path.name,
                    _PACKAGE_MODELS / path.name):
        if bundled.exists():
            return str(bundled)
    return reference


@dataclass(frozen=True)
class VisionConfig:
    """Small, Colab-friendly controls for sampled frame analysis.

    Relative ``model_name``/``face_model_path`` resolve through
    ``resolve_bundled_reference``, so callers outside the repository root still
    use the bundled YuNet model instead of silently losing face detection.
    """

    model_name: str = "yolo11n-seg.pt"
    analysis_fps: float = 7.5
    long_side: int = 640
    map_long_side: int = 160
    confidence: float = 0.35
    person_dilation: int = 5
    scene_cut_threshold: float = 0.35
    device: str | None = None
    hysteresis: float = 0.08
    foreground_class_ids: tuple[int, ...] = (0, 1, 2, 3, 5, 7, 56)
    foreground_min_area_ratio: float = 0.01
    product_class_ids: tuple[int, ...] = (62, 63, 64, 66, 67, 73)
    face_detection: bool = True
    face_confidence: float = 0.60
    face_margin_x: float = 0.20
    face_margin_y: float = 0.30
    face_model_path: str = "assets/models/face_detection_yunet_2023mar.onnx"
    # Storage policy is excluded from analysis identity; None uses the environment/default.
    cache_dir: str | Path | None = None


@dataclass(frozen=True)
class FrameChromaticEvidence:
    """Compact color and perceptual evidence for one sampled video frame."""

    mean_lightness: float  # 0.0 - 100.0 (perceptual L* from Lab)
    mean_saturation: float  # 0.0 - 1.0 (from HSV S channel)
    warm_cool_score: float  # -1.0 (cool/blue) to +1.0 (warm/amber-red)
    colorfulness: float  # >= 0.0 (Hasler-Süsstrunk metric)
    dominant_colors: tuple[str, ...] = ()  # Top dominant hex colors e.g. ("#1A2B3C", ...)


@dataclass(frozen=True)
class FaceDirectionEvidence:
    """Detected face box and coarse screen-facing direction, not eye gaze."""

    box: tuple[float, float, float, float]
    facing: str
    confidence: float


@dataclass(frozen=True)
class FrameAnalysis:
    """Reduced occupancy/statistic maps for one sampled video frame."""

    timestamp: float
    frame_index: int
    map_width: int
    map_height: int
    person_map: Any
    clutter_map: Any
    motion_map: Any
    foreground_map: Any = None
    foreground_type: str = "none"
    person_confidence: float = 0.0
    scene_cut: bool = False
    face_map: Any = None
    face_boxes: tuple[tuple[float, float, float, float], ...] = ()
    product_map: Any = None
    product_boxes: tuple[tuple[float, float, float, float], ...] = ()
    # Grayscale luma at map resolution (uint8, same shape as person_map).
    # Populated by VisionAnalyzer during the sampling pass.
    # Occupancy detectors use this directly for flatness/gradient analysis.
    gray_map: Any = None
    # Read from the frame's luma at up to 960px while it is sampled; the large
    # luma itself is not kept, so a long video's analysis stays small.
    # Glyph blocks for source-text occupancy (occupancy.detectors.source_text).
    text_blocks: tuple[dict, ...] | None = None
    # (left, top, right, bottom) shares of the frame the picture lights, without
    # black bars (vision.lit_box); () when the whole frame is dark.
    lit_box: tuple[float, float, float, float] | tuple[()] | None = None
    chroma: FrameChromaticEvidence | None = None
    face_directions: tuple[FaceDirectionEvidence, ...] = ()


@dataclass(frozen=True)
class Placement:
    """One measured caption rectangle in source-video coordinates."""

    name: str
    x: int
    y: int
    width: int
    height: int
    text_alignment: str = "auto"


@dataclass(frozen=True)
class PlacementPlan:
    """A caption plan paired with one stable scene-aware placement."""

    caption_plan: CaptionPlan
    placement: Placement
    scores: dict[str, float] = field(default_factory=dict)
    person_overlaps: dict[str, float] = field(default_factory=dict)
    head_overlaps: dict[str, float] = field(default_factory=dict)
    best_raw_candidate: str = ""
    hysteresis_applied: bool = False
    hysteresis_reason: str = "not applicable"
    safety_override: bool = False
    previous_person_overlap: float | None = None
    occlusion_opportunity: bool = False
    opportunity_score: float = 0.0
    no_person_context: bool = False
    effective_hysteresis: float = 0.08
    baseline_tiebreak_applied: bool = False
    foreground_overlaps: dict[str, float] = field(default_factory=dict)
    foreground_type: str = "none"
    persistent_anchor: str = ""
    previous_anchor: str = ""
    anchor_retained: bool = False
    movement_improvement: float = 0.0
    move_threshold: float = 0.08
    change_reason: str = "initial-anchor"
    temporary_placement: bool = False
    scene_cut: bool = False
    baseline_placement: str = "bottom-center"
    person_present: bool = False
    bottom_center_safe: bool = True
    display_start: float | None = None
    display_end: float | None = None
    preferred_regions: tuple[str, ...] = ()
    candidate_anchors: tuple[str, ...] = ()
    fallback_reason: str | None = None
    degraded: bool = False
    occupancy_evaluated_candidate_count: int = 0
    occupancy_hard_excluded_candidates: tuple[str, ...] = ()
    occupancy_affected: bool = False


@dataclass(frozen=True)
class OcclusionDecision:
    """Readability decision for one caption's behind-subject effect."""

    caption_plan: CaptionPlan
    enabled: bool
    person_overlap: float
    caption_occlusion: float
    reason: str
    opportunity_score: float = 0.0
    rejection_code: str = ""
    foreground_overlap: float = 0.0
    foreground_type: str = "none"
    head_overlap: float = 0.0
    head_safe: bool = True

    @property
    def start(self) -> float:
        return self.caption_plan.caption.start

    @property
    def end(self) -> float:
        return self.caption_plan.caption.end


@dataclass(frozen=True)
class ResolvedCaptionLine:
    """Trusted line typography compiled from a validated creative plan."""
    word_start: int
    word_end: int
    primary_font_path: str
    keyword_font_path: str
    primary_scale: float
    keyword_scale: float
    primary_color: str
    keyword_color: str
    alignment: str
    # Explicit groups may move a transcript span into a separate visual zone;
    # source indices (and clocks) remain intact and each word is covered once.
    word_indices: tuple[int, ...] = ()
    gap_after_em: float = 0.
    divider_after: bool = False
    divider_width_ratio: float = .9
    divider_thickness_em: float = .025
    reveal_at_block_start: bool = False
    # CSS line box (ascent, descent) in em of the row's largest word; None
    # uses the composition line box or measured ink rows.
    line_box_em: tuple[float, float] | None = None
    # Left-aligned rows only: extra start offset in em of the base font size
    # (CSS margin-left of an inline-block line).
    indent_em: float = 0.

    @property
    def indices(self) -> tuple[int, ...]:
        return self.word_indices or tuple(range(self.word_start, self.word_end))

    def __post_init__(self):
        from math import isfinite
        if (not isfinite(self.gap_after_em) or not 0 <= self.gap_after_em <= 24
                or not isfinite(self.indent_em) or not 0 <= self.indent_em <= 24
                or not 0 < self.divider_width_ratio <= 1
                or not .01 <= self.divider_thickness_em <= .1):
            raise ValueError("Invalid bounded row gap/divider configuration")
        if self.word_indices and (min(self.word_indices) < 0 or
                tuple(sorted(set(self.word_indices))) != self.word_indices):
            raise ValueError("Row source indices must be unique and ordered")


@dataclass(frozen=True)
class ResolvedDecorationLine:
    """Layer 4 approved horizontal divider; Layer 5 only draws these pixels."""
    x1: int
    x2: int
    y: int
    thickness: int
    color: str
    opacity: float = 1.
    radius: int = field(default=0, repr=False)  # rounded corners, px; 0 keeps the plain line

    def __post_init__(self):
        if self.x2 <= self.x1 or self.thickness < 1 or not 0 <= self.opacity <= 1:
            raise ValueError("Invalid resolved divider geometry/opacity")


@dataclass(frozen=True)
class WordTransform:
    """One frame's transform of a word's finished raster, applied after drawing.

    Offsets are sub-pixel, scale and rotation (degrees, clockwise) act about
    the word's ink centre, ``blur`` is a Gaussian sigma in pixels and
    ``motion_blur`` a directional smear of that length in pixels along
    ``motion_angle`` (degrees, 0 = horizontal, clockwise). ``glow_color``
    adds a glow behind the word: its ink blurred by a Gaussian of
    ``glow_sigma`` pixels, at ``glow_alpha`` strength; ``glow_under`` puts
    it under every word of the layer, not only its own. ``skew`` slants the
    ink (degrees, positive leans its top right, an oblique) about its
    centre. Executed only for
    card words drawn on their own layers
    (``SubtitleRenderer.render_headline_layers(layered_cards=True)``).
    """

    dx: float = 0.
    dy: float = 0.
    scale: float = 1.
    rotation: float = 0.
    blur: float = 0.
    motion_blur: float = 0.
    motion_angle: float = 0.
    glow_color: str | None = None
    glow_sigma: float = 0.
    glow_alpha: float = 0.
    skew: float = 0.
    glow_under: bool = False

    def __post_init__(self):
        if self.scale <= 0 or self.blur < 0 or self.motion_blur < 0:
            raise ValueError("WordTransform needs a positive scale and non-negative blurs")
        if self.glow_color is not None and (self.glow_sigma <= 0 or not 0 < self.glow_alpha <= 1):
            raise ValueError("A WordTransform glow needs a positive sigma and a strength in (0, 1]")


@dataclass
class RenderedWord:
    """A word positioned on the subtitle canvas, ready for rendering."""

    text: str
    x: int
    y: int
    is_current: bool = False
    is_important: bool = False
    expression: ExpressionType = ExpressionType.NONE
    scale: float = 1.0
    scale_x: float = field(default=1.0, repr=False)  # horizontal stretch about ``x``
    y_offset: int = 0
    font_role: FontRole = FontRole.PRIMARY
    opacity: float = 1.0
    asr_start: float = 0.0
    asr_end: float = 0.0
    raw_start: float = 0.0
    raw_end: float = 0.0
    aligned_start: float = 0.0
    aligned_end: float = 0.0
    confidence: float = 1.0
    visual_reveal_time: float = 0.0
    resolved_font_path: str | None = None
    resolved_color: str | None = None
    resolved_glow_alpha: int | None = None
    resolved_edge_alpha: int | None = None
    visible_characters: int | None = None
    resolved_weight_boost: float = 0
    # Per-word compositing intent; None follows StyleConfig.text_blend_mode.
    # A "difference" word paints only its fill through the glyph blend mask,
    # with no shadow or glow (CSS mix-blend-mode with text-shadow: none).
    resolved_blend_mode: str | None = None
    # Per-frame raster transform (layered card words only); None draws the word as placed.
    transform: WordTransform | None = field(default=None, repr=False)
    # Horizontal fill across the word's ink, left to right (layered card words
    # only): (share of the ink width, "#RRGGBB") stops in rising share, linear
    # between them and held past the ends. None: ``resolved_color`` throughout.
    fill_gradient: tuple[tuple[float, str], ...] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class ResolvedWordStyle:
    """Display-only font/scale/color, independent of semantic prominence."""
    font_path: str
    scale: float
    color: str
    uppercase: bool = False
    # Display-only lower case (quiet support); ignored when ``uppercase``.
    lowercase: bool = False
    # None follows the caption style; "difference" blends this word alone.
    blend_mode: str | None = None
    # Synthetic bold (fill stroke per side, px), as browsers fake a missing heavier weight.
    weight_boost: float = 0
    # Word space on either side of this word, in em of the base font size;
    # None keeps the line's word spacing.
    space_em: float | None = None


@dataclass
class Line:
    """A line of words that fits within the subtitle area width."""

    words: list[Word] = field(default_factory=list)

    @property
    def text(self) -> str:
        return format_display_text([w.text for w in self.words])

    @property
    def start(self) -> float:
        return self.words[0].start if self.words else 0.0

    @property
    def end(self) -> float:
        return self.words[-1].end if self.words else 0.0


@dataclass
class Page:
    """A group of lines displayed together on screen (cleared as a unit)."""

    lines: list[Line] = field(default_factory=list)

    @property
    def start(self) -> float:
        return self.lines[0].start if self.lines else 0.0

    @property
    def end(self) -> float:
        return self.lines[-1].end if self.lines else 0.0

    @property
    def all_words(self) -> list[Word]:
        return [w for line in self.lines for w in line.words]


@dataclass
class SubtitleState:
    """
    A single snapshot of what the subtitle overlay should look like.

    Each state maps to one transparent PNG. In karaoke mode, a new state is
    produced for every word (showing accumulated text with the current word
    highlighted). In word mode, each state is a single word. In chunk mode,
    each state is a block of N words.
    """

    rendered_words: list[RenderedWord] = field(default_factory=list)
    start: float = 0.0
    end: float = 0.0
    caption_style: CaptionStyle | None = None
    is_caption_entrance: bool = False
    caption_enter_progress: float = 1.0
    # Optional resolved per-caption typography, shared by all its reveal states.
    visual_style: StyleConfig | None = None
    # Explicit compositing intent; absent on all ordinary overlay states.
    background_color: str | None = None
    decoration_lines: tuple[ResolvedDecorationLine, ...] = ()


@dataclass
class VideoInfo:
    """Metadata extracted from the source video via FFmpeg."""

    width: int
    height: int
    fps: float
    duration: float


@dataclass(frozen=True)
class CaptionOverrides:
    """A user's optional changes to a template's look (style.caption_overrides).

    ``font`` and ``highlight_font`` are ids from ``caption_overrides.OVERRIDE_FONTS``;
    colours are ``#RRGGBB``. None keeps the template's own choice.
    """

    font: str | None = None
    highlight_font: str | None = None
    text_color: str | None = None
    highlight_color: str | None = None
    border_color: str | None = None

    def __post_init__(self):
        for name in ("text_color", "highlight_color", "border_color"):
            value = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise ValueError(f"{name} must be #RRGGBB, got {value!r}")
            object.__setattr__(self, name, value.upper())

    def requested(self) -> tuple[str, ...]:
        """The controls this override sets, in a fixed order."""
        return tuple(name for name in ("font", "highlight_font", "text_color", "highlight_color", "border_color")
                     if getattr(self, name) is not None)


@dataclass(frozen=True)
class CutoutLetters:
    """Ransom-note letters: the renderer draws each letter of a word as its own
    magazine cut-out, fitted to the word's measured box.

    Every letter takes a font from ``font_keys`` (``FONT_REGISTRY`` keys), a
    random case, a (paper, ink) pair from ``papers``, a size of ``letter_em``
    of the style's font size within ``size_jitter``, a tilt within
    ``tilt_deg``, a vertical nudge within ``baseline_jitter`` and paper
    padding between ``pad_em`` (shares of the font size), on a scrap with
    slightly rough corners, faint grain and a soft shadow. The scraps span the
    word's glyph width plus ``side_pad_em`` a side. Choices are seeded by the
    word's text and onset, so a word looks the same in every state and frame.
    """

    font_keys: tuple[str, ...]
    papers: tuple[tuple[str, str], ...]
    letter_em: float = .75
    tilt_deg: float = 4.
    size_jitter: float = .12
    upper_share: float = .55
    baseline_jitter: float = .05
    pad_em: tuple[float, float] = (.03, .08)
    overlap_em: float = .08  # neighbouring scraps overlap this much
    side_pad_em: float = .06
    # How far scraps and shadow reach beyond the word's glyph box (x, y, em);
    # measured per look in tests/test_swatch.py, used by state bounds.
    bounds_em: tuple[float, float] = (.2, .22)
    shadow_alpha: int = 115
    grain: float = 7.  # paper grain noise, 0-255 levels

    def __post_init__(self):
        if not self.font_keys or not self.papers:
            raise ValueError("CutoutLetters needs fonts and papers")


@dataclass
class StyleConfig:
    """Visual styling parameters consumed after style resolution.

    ``caption_style_mode`` selects the renderer/layout capability family; its
    cross-stage behavior is defined in
    :mod:`magic_hour_subtitles._3_creative.style.style_behavior`.
    """

    font_path: str = ""
    font_size: int = 0
    font_color: str = "#FFFFFF"
    highlight_color: str = "#FFD700"
    outline_color: str = "#000000"
    outline_width: int = 5
    shadow_color: str = "#000000"
    shadow_offset: int = 2
    uppercase: bool = False
    highlight_size: int = 0  # 0 = same as font_size; >0 = px size for highlighted word
    editorial_font_path: str = ""
    caption_style_mode: CaptionStyleMode = CaptionStyleMode.CLASSIC
    editorial_scale: float = 1.12
    active_scale_delta: float = 0.05
    editorial_word_limit: int = 1
    enable_animation: bool = True
    shadow_blur: float = 0.0
    shadow_alpha: int = 160
    # (colour, strength): cloudy frame-fixed tint over glyph fills; out of repr.
    fill_texture: tuple[str, float] | None = field(default=None, repr=False)
    # Masking-tape glyphs (0-1): letters cut from straight strips, with stroke
    # fibres and a darker rim, frame-fixed. 0: clean glyphs.
    glyph_tape: float = 0.
    # Paper grain (0-1) on decoration shapes (word tags, cards): fibre tone
    # variation and a faint darker inner rim. 0: flat colour.
    decoration_grain: float = 0.
    # Ransom-note cut-out letters drawn in place of each word; out of repr. None: ordinary glyphs.
    cutout_letters: CutoutLetters | None = field(default=None, repr=False)
    font_pair: str | FontPair | None = None
    normal_scale: float = 1.0
    primary_tracking_em: float = 0.0
    highlight_tracking_em: float = 0.0
    primary_baseline_shift_em: float = 0.0
    highlight_baseline_shift_em: float = 0.0
    # None means use the selected style's default; false and zero are overrides.
    word_reveal_delay_ms: int | None = None
    white_glow_enabled: bool | None = None
    white_glow_alpha: int = 55
    white_glow_highlight_alpha: int = 75
    white_glow_blur_ratio: float = 0.08
    white_glow_expand_ratio: float = 0.015  # Legacy serialized no-op.
    speech_anchored_reveal: bool | None = None
    perceptual_word_offset_ms: int = 30
    caption_enter_enabled: bool | None = None
    caption_enter_duration_ms: int = 200
    caption_enter_scale_start: float = 0.96
    caption_enter_y_offset_ratio: float = 0.015
    word_reveal_duration_ms: int = 120
    highlight_reveal_duration_ms: int = 160
    # None preserves the dynamic style definition; presets may opt into stronger hero pop.
    highlight_reveal_scale_start: float | None = None
    # None selects the style default; zero disables the opening picture fade.
    opening_fade_duration_ms: int | None = None
    # Evaluation-friendly dynamic-style readability effects; inert by default.
    outline_alpha: int = 255
    backplate_enabled: bool = False
    backplate_color: str = "#000000"
    backplate_alpha: int = 0
    backplate_padding_ratio: float = 0.14
    backplate_radius_ratio: float = 0.10
    creative_accent_roles: tuple[SemanticFontRole, ...] = ()
    white_glow_color: tuple[int, int, int] = (255, 255, 255)
    numeric_font_path: str = ""
    # Layout resolves this into per-state colors before execution is sealed.
    accent_active_only: bool = False
    color_role: str = ""
    effect_profile: str = ""
    animation_profile: str = ""
    black_glow_enabled: bool = True
    black_glow_alpha: int = 215
    black_glow_blur_ratio: float = 0.08
    optical_core_glow_enabled: bool = True
    optical_core_glow_alpha: int = 220
    optical_core_glow_blur_ratio: float = 0.035
    visual_style_plan: Any = None
    caption_style_preset_source: str = "none"
    # Resolved execution intent; historical plans default to ordinary overlay.
    text_blend_mode: str = "normal"
    # Leading/trailing punctuation of an accent-colored word keeps the base
    # font color ("CHANGED" red, "." white). Replay-only: Redline plans sealed
    # before 2026-10-25 carry True; no template sets it now, so punctuation
    # takes its word's color. Remove once those saved plans need no replay.
    neutral_accent_punctuation: bool = False
    # Centered dark-glow color; historical plans default to black.
    black_glow_color: tuple[int, int, int] = (0, 0, 0)
    # CSS text-shadow paint order (drop shade beneath the dark and color
    # glows). Historical plans keep glow beneath the drop shade.
    shadow_under_glow: bool = False
    # Display-only typographic quotes, apostrophes, ellipses and dashes.
    smart_punctuation: bool = False
    # Display-only removal of trailing . , ; : and ellipses (tscaps effect).
    remove_trailing_punctuation: bool = False
    # Display-only Title Case: each word's first letter capitalized, the rest kept.
    title_case: bool = False
    # Apply primary tracking to resolved per-word font paths as well
    # (historical resolved roles were measured without tracking).
    resolved_font_tracking: bool = False

    def __post_init__(self):
        self.caption_style_mode = CaptionStyleMode(self.caption_style_mode)
        if self.text_blend_mode not in ("normal", "difference"):
            raise ValueError("text_blend_mode must be normal or difference")


@dataclass
class WordTimingDiagnostic:
    """Diagnostic metrics for calibrated word reveal timing."""

    word: str
    raw_start: float
    aligned_start: float
    visual_start: float
    previous_word_end: float
    inter_word_gap: float
    offset_applied: float
    was_clamped: bool
    clamp_reason: str
    reveal_animation_duration: float
    animation_status: str  # "full", "shortened", "skipped"
    desired_visual_start: float = 0.0
    actual_visual_start: float = 0.0
    effective_delay_ms: float = 0.0
    delay_clamped: bool = False


@dataclass
class LayoutConfig:
    """Parameters controlling text wrapping and positioning."""

    mode: str = "karaoke"
    words_per_line: int | None = None
    max_lines: int = 3
    words_per_chunk: int = 3
    position: str = "lower"
    margin_x: int = 0
    margin_y: int = 0
    fallback_reason: str | None = None
    min_scale: float = 0.8
    max_scale: float = 1.3


@dataclass
class PipelineConfig:
    """Inputs for the subtitle pipeline.

    The caption style mode lives on ``style`` and is normalized once when
    orchestration starts.
    """

    input_video: str | Path
    output_video: str | Path
    style: StyleConfig
    layout: LayoutConfig
    language: str = "auto"  # ISO code, or "auto" to detect it from speech
    whisper_prompt: str | None = None
    transcript_path: str | Path | None = None
    # Externally timed words (timed-words.v1 JSON) used instead of ASR;
    # see magic_hour_subtitles._2_speech.canonical_speech.load_supplied_words.
    timed_words_path: str | Path | None = None
    export_srt: bool = False
    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "cuda"
    whisper_compute_type: str = "float16"
    cpu_model: str | None = None
    dynamic_captions: bool = False
    caption_diagnostics: bool = False
    smart_placement: bool | None = None
    # Placement precedence: manual position > explicit smart choice > category
    # preference > generic fixed fallback. This distinguishes opt-out from unset.
    smart_placement_is_manual: bool | None = None
    vision: VisionConfig = field(default_factory=VisionConfig)
    behind_subject: bool = False
    behind_subject_min_overlap: float = 0.10
    behind_subject_mask_dilate: int = 2
    behind_subject_mask_blur: int = 5
    behind_subject_max_occlusion: float = 0.45
    # None preserves the legacy flow; a category explicitly enables policy routing.
    content_category: ContentCategory | str | None = None
    # Explicit content format profile; overrides automatic classification.
    content_format: ContentFormat | str | None = None
    # Explicit caller choices remain authoritative over category defaults.
    caption_behavior_override: CaptionBehaviorPolicy | None = None
    layout_position_is_manual: bool = False
    layout_max_lines_is_manual: bool = False
    # Opt-in automatic genre classification; manual content_category wins.
    auto_classify_content: bool = False
    # Semantic modes remain optional; heuristic preserves the existing default.
    content_classifier_mode: str = "heuristic"
    # Only applies to podcast/talking-head categories. None selects by duration.
    podcast_format: PodcastFormat | str | None = None
    # Explicit creative style; independent of category and disabled by default.
    caption_style_preset: str | None = None
    # One of the template's named looks (CaptionTemplateSpec.variants); None: its default.
    template_variant: str | None = None
    # The user's fonts, colours and border on the template (style.caption_overrides).
    caption_overrides: CaptionOverrides | None = None
    # Vertical-feed safe area for reading-line templates (tiktok/reels/shorts).
    # None keeps captions inside all supported platform safe areas at once.
    platform: str | None = None
    creative_style: bool = False
    # Profile the transcript and sampled frames (creative and content-style
    # profile) even without a content category or classification. The JSON
    # API and the CLI turn it on.
    profile_content: bool = False
    creative_plan: str | Path | None = None
    # User-facing mode: CREATIVE (default) preserves all existing behaviour;
    # NORMAL forces fixed bottom-center-safe and body-only rendering.
    subtitle_mode: SubtitleMode | str = "creative"
    # Placement choice for a template with both face-side and reading-line
    # placement (CaptionTemplateSpec.face_side_placement and
    # reading_line_placement; Sara). None resolves to face-side for automatic
    # creative runs and to classic (the reading line) otherwise; an explicit
    # value is validated strictly. Any other template keeps None: a template
    # with only face-side placement (Redline) always uses it.
    face_side_policy: str | None = None

    def __post_init__(self) -> None:
        from .._3_creative.style.template_registry import TEMPLATE_CATALOG
        preset = getattr(self.caption_style_preset, "value", self.caption_style_preset)
        template = TEMPLATE_CATALOG.get(preset) if preset is not None else None
        if self.template_variant is not None:
            if template is None:
                raise ValueError("template_variant needs a template (caption_style_preset)")
            from .._3_creative.style.template_registry import check_template_variant
            check_template_variant(template, self.template_variant)
        if self.caption_overrides is not None and self.caption_overrides.requested():
            if template is None:
                raise ValueError("caption_overrides need a template (caption_style_preset)")
            from .._3_creative.style.caption_overrides import check_overrides
            check_overrides(template, self.caption_overrides)
        optional_face_side = bool(template and template.face_side_placement
                                  and template.reading_line_placement)
        # A replayed CreativePlan carries its own placement.
        competing_route = bool(
            self.layout_position_is_manual
            or self.behind_subject
            or self.creative_plan or self.subtitle_mode == "normal")
        if self.face_side_policy is None:
            if optional_face_side:
                self.face_side_policy = "classic" if competing_route else "face-side"
        elif self.face_side_policy not in {"classic", "face-side"}:
            raise ValueError("face_side_policy must be classic or face-side")
        elif not optional_face_side:
            raise ValueError("face_side_policy needs a template with both face-side and "
                             "reading-line placement (Sara)")
        if self.face_side_policy == "face-side":
            if competing_route:
                raise ValueError("Face-side placement requires an automatic creative run without "
                                 "a competing layout/material route")
            self.smart_placement = True
            self.smart_placement_is_manual = True
        if self.timed_words_path is not None and self.transcript_path is not None:
            raise ValueError("timed_words_path and transcript_path cannot be combined; "
                             "supplied timed words are the transcript")
        if self.platform is not None:
            from .._3_creative.style.platform_presets import PLATFORM_SAFE_AREAS
            self.platform = self.platform.lower()
            if self.platform not in PLATFORM_SAFE_AREAS:
                raise ValueError(f"platform must be one of: {', '.join(PLATFORM_SAFE_AREAS)}")
        if self.smart_placement_is_manual is None:
            if self.smart_placement is None:
                self.smart_placement = False
                self.smart_placement_is_manual = False
            else:
                self.smart_placement = bool(self.smart_placement)
                self.smart_placement_is_manual = True
        else:
            self.smart_placement = bool(self.smart_placement) if self.smart_placement is not None else False
            self.smart_placement_is_manual = bool(self.smart_placement_is_manual)
        if self.content_category is not None:
            self.content_category = ContentCategory(self.content_category)
        if self.content_format is not None:
            self.content_format = ContentFormat(self.content_format)
        if self.podcast_format is not None:
            self.podcast_format = PodcastFormat(self.podcast_format)
        if self.content_classifier_mode not in {"heuristic", "semantic", "hybrid"}:
            raise ValueError(
                "content_classifier_mode must be heuristic, semantic, or hybrid"
            )
        if isinstance(self.subtitle_mode, str):
            self.subtitle_mode = SubtitleMode(self.subtitle_mode)


@dataclass(frozen=True)
class PipelineDiagnostics:
    """Structured observations captured from one completed pipeline run."""

    video_info: VideoInfo
    words: tuple[Word, ...]
    caption_plans: tuple[CaptionPlan, ...]
    placement_plans: tuple[PlacementPlan, ...]
    occlusion_decisions: tuple[OcclusionDecision, ...]
    resolved_style: StyleConfig
    resolved_layout: LayoutConfig
    processing_seconds: float
    style_profile: StyleProfile | None = None
    caption_behavior_policy: CaptionBehaviorPolicy | None = None
    content_category_source: str = "none"
    content_format_source: str = "none"
    semantic_category: ContentCategory | None = None
    layout_category: ContentCategory | None = None
    behavior_policy_source: str = "none"
    placement_source: str = "fallback"
    preferred_placement_regions: tuple[str, ...] = ()
    smart_placement_auto_enabled: bool = False
    placement_fallback_reason: str = ""
    content_classification: ContentClassification | None = None
    content_style_profile: ContentStyleProfile | None = None
    transcript_classification: GenrePrediction | None = None
    visual_classification: GenrePrediction | None = None
    typography_selection: dict[str, Any] | None = None
    caption_style_preset: str | None = None
    caption_style_preset_source: str = "none"
    composition_policy: str | None = None
    placement_policy: str | None = None
    animation_policy: str | None = None
    renderer_mode: str = "classic"
    podcast_format: PodcastFormat | None = None
    podcast_format_source: str = "not-podcast"
    creative_diagnostics: dict[str, Any] = field(default_factory=dict)
    subtitle_states: tuple[SubtitleState, ...] = ()
    occupancy: dict[str, Any] | None = None
    occupancy_track: OccupancyTrack | None = None
    analysis_cache: dict[str, Any] | None = None
    analysis_bundle: AnalysisBundle | None = None
    speech_plan: CanonicalSpeechPlan | None = None
    speech_cache_hit: bool = False
    final_checks: dict[str, Any] | None = None
    creative_context: CreativeContext | None = None
    creative_plan: Any = None
