"""End-to-end subtitle pipeline with optional content-aware enhancements."""

from __future__ import annotations

import logging
import os
import tempfile
import time
import warnings
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Callable

import numpy as np

from magic_hour_subtitles._3_creative.planning.caption_analysis import analyze_captions
from magic_hour_subtitles._3_creative.semantics.creative_profile import CreativeProfiler, assign_semantic_roles, sample_visual_intent
from magic_hour_subtitles._3_creative.semantics.phrase_prominence import resolve_phrase_prominence
from magic_hour_subtitles._3_creative.palette.palette_registry import apply_profile_palette, resolve_profile_palette
from magic_hour_subtitles._3_creative.style.visual_style_plan import resolve_visual_style_plan, apply_visual_style_plan_to_style
from magic_hour_subtitles._4_layout.contrast_adapter import ContrastSafetyAdapter, CaptionGeometryContext
from magic_hour_subtitles._3_creative.style.approved_creative_styles import select_creative_style, resolve_creative_style, FONT_PAIRINGS, PlacementGeometryEnvelope
from magic_hour_subtitles._4_layout.caption_composition import CaptionCompositionPolicy, apply_composition_effects
from magic_hour_subtitles._2_speech.caption_chunker import (
    chunk_words,
    fit_captions_to_line_limit,
    merge_micro_captions,
    refine_phrase_boundaries,
)
from magic_hour_subtitles._3_creative.placement.podcast_placement import (
    PodcastPlacementPlanner,
    PodcastStabilityConfig,
)
from magic_hour_subtitles._4_layout.temporal import trim_post_speech_tails_at_cuts
from magic_hour_subtitles._5_render.compositor import compose
from magic_hour_subtitles._1_understanding.content_classification import (
    GenreFusion,
)
from magic_hour_subtitles._1_understanding.content_profile import (
    ContentStyleProfiler,
    format_to_content_category,
    resolve_layout_category,
    resolve_podcast_category,
)
from magic_hour_subtitles.core.contracts import ContentFormat
from magic_hour_subtitles._0_media.ffmpeg import extract_audio, get_video_info, lacks_audio_stream, run_ffmpeg
from magic_hour_subtitles._3_creative.typography.font_profiles import font_profile_metadata
from magic_hour_subtitles._2_speech.alignment import align_words
from magic_hour_subtitles._2_speech.canonical_speech import (
    CanonicalSpeechPlan,
    build_canonical_speech_plan,
)
from magic_hour_subtitles._3_creative.creative_context import (
    CREATIVE_CONTEXT_SCHEMA_VERSION,
    CreativeContext,
)
from magic_hour_subtitles._4_layout.geometry import is_portrait
from magic_hour_subtitles._4_layout.layout import (
    LayoutEngine,
    enforce_bottom_safe_margin,
    resolve_caption_style,
    resolve_visual_config,
)
from magic_hour_subtitles.core.models import (
    CaptionPlan,
    FrameAnalysis,
    OcclusionDecision,
    PipelineConfig,
    PipelineDiagnostics,
    Placement,
    PlacementPlan,
    VideoInfo,
)
from magic_hour_subtitles._3_creative.placement.occlusion_policy import OcclusionPlanner
from magic_hour_subtitles._3_creative.placement.placement import (
    PlacementPlanner,
    PlacementPreference,
    plan_normal_mode_placements,
    resolve_placement_preference,
)
from magic_hour_subtitles._1_understanding.occupancy.track import EMPTY_TRACK, OccupancyClass, OccupancyTrack
from magic_hour_subtitles._1_understanding.analysis_bundle import AnalysisBundle, build_analysis_bundle
from magic_hour_subtitles.pipeline_support import (
    ProgressCallback,
    _export_srt,
    _notify,
    _print_caption_diagnostics,
    _print_dynamic_stage_diagnostics,
    _print_occlusion_diagnostics,
    _print_placement_diagnostics,
    _print_word_stage,
    _release_gpu_cache,
    _representative_caption_states,
    _validate_caption_coverage,
    _validate_plan_coverage,
    _validate_state_coverage,
    _print_per_plan_diagnostics,
)
from magic_hour_subtitles._3_creative.style.style_behavior import renderer_mode_identifier, resolve_pipeline_style
from magic_hour_subtitles._3_creative.style.template_registry import resolve_production_template
from magic_hour_subtitles._3_creative.style.content_style_policies import (
    resolve_style_profile,
    PlacementPolicyType,
    resolve_caption_behavior_policy,
    resolve_podcast_format,
)
from magic_hour_subtitles.core.contracts import ContentCategory, PodcastFormat
from magic_hour_subtitles.core.contracts import SubtitleMode
from magic_hour_subtitles._3_creative.style.caption_style_presets import (
    apply_caption_style_preset,
    caption_style_preset_metadata,
    CaptionStylePresetName,
    resolve_caption_style_preset,
)
from magic_hour_subtitles._3_creative.style.renderer_style_defaults import (
    apply_caption_behavior_defaults,
    apply_caption_behavior_to_plans,
    apply_caption_behavior_to_style,
    apply_style_profile,
)
from magic_hour_subtitles._1_understanding.semantic_genre import build_transcript_classifier
from magic_hour_subtitles._2_speech.prominence import analyze_word_prominence
from magic_hour_subtitles._1_understanding.visual_genre import classify_video_visual
from magic_hour_subtitles._2_speech.transcription import transcribe
from magic_hour_subtitles._1_understanding.analysis_cache import MANIFEST_SCHEMA_VERSION
from magic_hour_subtitles._1_understanding.vision import VisionAnalyzer, smart_placement_dependencies_available


_log = logging.getLogger(__name__)
DiagnosticsCallback = Callable[[PipelineDiagnostics], None]


def _uses_face_side_placement(template_selection, config) -> bool:
    """Whether the run places blocks with the shared face-side planner.

    ``CaptionTemplateSpec.face_side_placement`` opts a template in; a template
    that also has a reading line follows ``PipelineConfig.face_side_policy``.
    """
    return bool(template_selection is not None and template_selection.template.face_side_placement
                and config.face_side_policy != "classic")


def _keyframe_motion_padding(template, style):
    """Placement reservation for a keyframe-motion template (None otherwise)."""
    if not template.keyframe_motion:
        return None
    from magic_hour_subtitles._3_creative.motion.keyframe_motion import motion_extent, resolve_motion_preset
    extent = motion_extent(resolve_motion_preset(template.keyframe_motion))
    # Offsets are in em of the largest word the layout can draw.
    em_px = style.font_size * max(1.0, style.editorial_scale, style.normal_scale)
    return lambda width, height: extent.padding(width, height, em_px)


def _portrait_travel_rooms(placement_plans, video_info, platform):
    """(left, right) px each placed block may travel inside the portrait safe area."""
    if not placement_plans or video_info.height <= video_info.width:
        return ()
    from magic_hour_subtitles._3_creative.style.platform_presets import resolve_platform_safe_area
    area = resolve_platform_safe_area(platform, video_info.width, video_info.height)
    left, right = video_info.width * area.left, video_info.width * (1 - area.right)
    return [(max(0, int(p.placement.x - left)),
             max(0, int(right - (p.placement.x + p.placement.width))))
            for p in placement_plans]


def _initial_analysis_cache_diagnostics() -> dict:
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "key": "",
        "hit": False,
        "path": "",
        "load_seconds": 0.0,
        "write_seconds": 0.0,
        "invalidation_reason": "not_run",
        "frame_count": 0,
    }


@dataclass
class _PipelineRun:
    """State of one ``run_pipeline`` call, filled in stage order.

    Stages read what earlier stages resolved and record their own results here;
    ``creative_diagnostics`` keeps its insertion order because it is sealed into
    the CreativePlan provenance.
    """

    config: PipelineConfig
    style_behavior: object
    progress_callback: ProgressCallback | None
    pipeline_started: float
    # Config resolution.
    smart_placement_explicit: bool = False
    template_selection: object = None
    requested_template_layout: object = None
    caption_style_preset: object = None
    caption_style_preset_source: str = "none"
    composition_policy: CaptionCompositionPolicy | None = None
    creative_diagnostics: dict = field(default_factory=dict)
    placement_route: dict = field(default_factory=dict)
    # Media and speech preparation.
    input_path: Path | None = None
    output_path: Path | None = None
    video_info: VideoInfo | None = None
    audio_path: Path | None = None
    speech_plan: CanonicalSpeechPlan | None = None
    words: list = field(default_factory=list)
    # Understanding and caption policy.
    effective_format: ContentFormat | None = None
    content_format_source: str = "none"
    content_category_source: str = "none"
    transcript_prediction: object = None
    visual_prediction: object = None
    content_classification: object = None
    creative_profile: object = None
    visual_character: object = None
    content_style_profile: object = None
    semantic_category: ContentCategory | None = None
    layout_category: ContentCategory | None = None
    podcast_format: PodcastFormat | None = None
    podcast_format_source: str = "none"
    profile: object = None
    behavior_policy: object = None
    behavior_policy_source: str = "none"
    placement_preference: PlacementPreference | None = None
    placement_source: str = "fallback"
    smart_placement_auto_enabled: bool = False
    placement_fallback_reason: str = ""
    # Visual style.
    resolved_style: object = None
    resolved_layout: object = None
    is_normal_mode: bool = False
    analysis_options: dict = field(default_factory=dict)
    typography_selection: dict | None = None
    visual_style_plan: object = None

    @property
    def audio_source(self) -> Path | None:
        """The extracted audio track when present, else the input video."""
        return self.audio_path if self.audio_path and Path(self.audio_path).is_file() else self.input_path

    def mono_audio(self) -> np.ndarray:
        """The soundtrack at 16 kHz mono, decoded once per run (empty without audio)."""
        if self.mono_audio_cache is None:
            from magic_hour_subtitles._2_speech.prosody import decode_audio_mono
            source = self.audio_source
            self.mono_audio_cache = (decode_audio_mono(source) if source is not None
                                     else np.array([], dtype=np.float32))
        return self.mono_audio_cache

    @property
    def language(self) -> str:
        """Spoken language: the speech plan's resolved code, else the configured one."""
        return self.speech_plan.language if self.speech_plan is not None else self.config.language
    visual_style_updated: bool = False
    portrait: bool = False
    # Visual analysis (run at most once, on demand).
    visual_evidence_required: bool = False
    analysis_attempted: bool = False
    analysis_bundle: AnalysisBundle | None = None
    analyses: list[FrameAnalysis] = field(default_factory=list)
    occupancy_track: OccupancyTrack = EMPTY_TRACK
    occupancy_error: str | None = None
    occupancy_failures: tuple[tuple[str, str], ...] = ()
    vision_analysis_seconds: float = 0.0
    occupancy_detection_seconds: float = 0.0
    vision_cache_hit: bool = False
    speech_cache_hit: bool = False
    # Sung or recited lines (transcript_normalizer.is_lyric_transcript),
    # decided once before lyric punctuation is added.
    lyric_transcript: bool = False
    final_checks: dict | None = None
    analysis_cache_diagnostics: dict = field(default_factory=_initial_analysis_cache_diagnostics)
    # Soundtrack (decoded at most once, on demand; see audio_source).
    mono_audio_cache: np.ndarray | None = field(default=None, repr=False)
    music_beat_times: tuple[float, ...] | None = None
    # Creative planning, layout and approval.
    engine: LayoutEngine | None = None
    captions: list = field(default_factory=list)
    plans: list[CaptionPlan] = field(default_factory=list)
    word_prominence: tuple = ()
    placement_engine: object = None
    geometry_engines: list = field(default_factory=list)
    treatments: list = field(default_factory=list)
    bible: object = None
    prosody_active: bool = False
    vision_summary: tuple[str, int, float] | None = None
    planner_type: str = "fixed"
    placement_plans: list[PlacementPlan] = field(default_factory=list)
    occlusion_decisions: list[OcclusionDecision] = field(default_factory=list)
    keyword_card_compositor: dict = field(default_factory=dict)
    states: list = field(default_factory=list)
    creative_context: CreativeContext | None = None
    creative_plan: object = None
    animation_policy: str | None = None


def run_pipeline(
    config: PipelineConfig,
    *,
    video_info: VideoInfo | None = None,
    progress_callback: ProgressCallback | None = None,
    diagnostics_callback: DiagnosticsCallback | None = None,
) -> Path:
    """Run the configured pipeline and return the final captioned MP4 path.

    Concurrency & Thread-Safety Note:
    ``run_pipeline`` executes synchronously and mutates process-global state
    (CUDA device memory, OpenCV logger level, cached model instances). It is not
    thread-safe. For multi-job server deployments, web worker queues, timeouts,
    cancellation, and hard process cleanup, call
    ``magic_hour_subtitles.isolated.run_pipeline_isolated`` instead.
    """
    # Canonical replay is detected before models, ASR, or alignment are touched.
    if config.creative_plan:
        import json
        from magic_hour_subtitles._3_creative.creative_plan import CREATIVE_PLAN_SCHEMA_VERSION
        artifact = json.loads(Path(config.creative_plan).read_text(encoding="utf-8"))
        if artifact.get("schema_version") == CREATIVE_PLAN_SCHEMA_VERSION:
            from magic_hour_subtitles._3_creative.creative_plan_replay import render_from_creative_plan
            return render_from_creative_plan(config.creative_plan, config.input_video,
                                            config.output_video, video_info=video_info,
                                            progress_callback=progress_callback)
        raise ValueError(f"{config.creative_plan} is not a {CREATIVE_PLAN_SCHEMA_VERSION} artifact; "
                         "contextual-plan files from the retired AI planner are no longer replayed")
    pipeline_started = time.perf_counter()
    _warm_cuda()
    run = _resolve_run_config(config, progress_callback, pipeline_started)
    _prepare_media_and_speech(run, video_info)
    _understand_content(run)
    _resolve_caption_policy(run)
    _resolve_visual_style(run)
    _plan_and_approve_layout(run)
    _resolve_animation_policy(run)
    _print_resolution_summary(run)
    _seal_creative_plan(run)
    _check_final_captions(run)
    _compose_output(run)
    _write_artifacts(run, diagnostics_callback)
    return run.output_path


def _warm_cuda() -> None:
    try:
        import torch
        if torch.cuda.is_available():
            _ = torch.nn.functional.conv2d(
                torch.zeros(1, 1, 3, 3, device="cuda"),
                torch.zeros(1, 1, 1, 1, device="cuda")
            )
    except Exception:
        pass


# ----------------------------------------------------------------------
# Config resolution
# ----------------------------------------------------------------------

def _resolve_run_config(
    config: PipelineConfig,
    progress_callback: ProgressCallback | None,
    pipeline_started: float,
) -> _PipelineRun:
    """Resolve the renderer, route guards and the explicitly requested template."""
    smart_placement_explicit = (
        config.smart_placement or config.smart_placement_is_manual
    )
    config, style_behavior = resolve_pipeline_style(config)
    # Global production rule, including explicit legacy/manual upper positions.
    upper_requested = config.layout.position.lower().startswith(("top", "upper"))
    if upper_requested:
        config = replace(config,layout=replace(config.layout,position="bottom-center-safe"))
    template_selection = (
        resolve_production_template(explicit_template=config.caption_style_preset,
                                    variant=config.template_variant, overrides=config.caption_overrides)
        if config.caption_style_preset is not None else None
    )
    requested_template_layout = config.layout
    explicit_caption_style_preset = template_selection.template.preset if template_selection else None
    if explicit_caption_style_preset is not None and not style_behavior.is_dynamic:
        raise ValueError("Caption style presets currently require the dynamic renderer.")
    if config.layout_position_is_manual:
        config = replace(config, smart_placement=False)
    creative_diagnostics = {"active":False,"prosody_active":False,
                            "prosody_status":"inactive: audio adapter remains evaluation-only"}
    placement_route = {
        "effective_engine": "normal" if config.subtitle_mode is SubtitleMode.NORMAL else "legacy",
        "fallback_reason": None,
    }
    creative_diagnostics["placement_route"] = placement_route
    return _PipelineRun(
        config=config,
        style_behavior=style_behavior,
        progress_callback=progress_callback,
        pipeline_started=pipeline_started,
        smart_placement_explicit=smart_placement_explicit,
        template_selection=template_selection,
        requested_template_layout=requested_template_layout,
        caption_style_preset=explicit_caption_style_preset,
        caption_style_preset_source=template_selection.source if template_selection else "none",
        creative_diagnostics=creative_diagnostics,
        placement_route=placement_route,
    )


# ----------------------------------------------------------------------
# Media and speech preparation
# ----------------------------------------------------------------------

def _prepare_media_and_speech(run: _PipelineRun, video_info: VideoInfo | None) -> None:
    """Validate paths, read metadata and build the canonical speech plan."""
    config, progress_callback = run.config, run.progress_callback
    input_path = Path(config.input_video)
    output_path = Path(config.output_video)

    if not input_path.is_file():
        raise FileNotFoundError(f"Input video not found: {input_path}")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Input and output video paths must be different.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if video_info is None:
        _notify(progress_callback, "Reading video metadata", 0, 1)
        video_info = get_video_info(input_path)
        _notify(progress_callback, "Reading video metadata", 1, 1)
    run.input_path, run.output_path, run.video_info = input_path, output_path, video_info

    speech_timing = (
        run.style_behavior.progressive_reveal
        and config.style.speech_anchored_reveal is not False
    )
    tmp_base = os.environ.get("MAGIC_HOUR_TMP_DIR")
    if tmp_base and not Path(tmp_base).is_dir():
        Path(tmp_base).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="src_", dir=tmp_base) as tmp:
        alignment_audio_path = input_path
        if lacks_audio_stream(input_path):
            # No audio stream: transcribe silence of the video's length, so the
            # run follows the same no-speech path as a silent soundtrack.
            audio_path = Path(tmp) / "silence.wav"
            run_ffmpeg("-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                       "-t", f"{max(video_info.duration, .1):.3f}", str(audio_path))
            alignment_audio_path = audio_path
        elif speech_timing:
            # PyAV decodes the original audio directly. Re-encoding to MP3
            # changes acoustic boundaries and can move ASR words into pauses.
            audio_path = input_path
        else:
            audio_path = Path(tmp) / "audio.mp3"
            _notify(progress_callback, "Extracting audio", 0, 1)
            extract_audio(input_path, audio_path)
            _notify(progress_callback, "Extracting audio", 1, 1)
        # Later stages keep this path; a temporary MP3 no longer exists then.
        run.audio_path = audio_path

        speech_stage_labels = {
            "transcription": "Transcribing with faster-whisper",
            "script_alignment": "Aligning to transcript",
            "acoustic_alignment": "Aligning words to audio",
        }

        def speech_stage(stage: str, done: bool) -> None:
            _notify(progress_callback, speech_stage_labels[stage], int(done), 1)

        speech_settings = dict(
            language=config.language,
            prompt=config.whisper_prompt,
            model_size=config.whisper_model,
            device=config.whisper_device,
            compute_type=config.whisper_compute_type,
            cpu_model_size=config.cpu_model,
            speech_timing=speech_timing,
            transcript_path=config.transcript_path,
            supplied_words_path=config.timed_words_path,
            report_speech_gaps=True,
        )
        # A re-render of the same video and speech settings reuses its words
        # (speech_cache); injected test speech functions never touch the cache.
        from magic_hour_subtitles._2_speech import alignment as _alignment, transcription as _transcription
        from magic_hour_subtitles._2_speech.speech_cache import (
            load_speech_plan, save_speech_plan, speech_cache_key)
        cacheable = transcribe is _transcription.transcribe and align_words is _alignment.align_words
        cache_key = speech_cache_key(input_path, speech_settings) if cacheable else None
        speech_plan = load_speech_plan(cache_key) if cache_key else None
        run.speech_cache_hit = speech_plan is not None
        if speech_plan is not None:
            _log.info("Speech: reused the cached words for this video and settings.")
            for stage in ("transcription", "acoustic_alignment"):
                speech_stage(stage, True)
        else:
            speech_plan = build_canonical_speech_plan(
                audio_path,
                alignment_audio_path,
                transcribe_fn=transcribe,
                align_words_fn=align_words,
                stage_callback=speech_stage,
                transcription_callback=(
                    lambda raw_words: _print_word_stage("TRANSCRIBED", list(raw_words))
                    if config.caption_diagnostics
                    else None
                ),
                **speech_settings,
            )
            if cache_key:
                save_speech_plan(cache_key, speech_plan)
        run.speech_plan = speech_plan
        run.words = speech_plan.to_legacy_words()
        run.creative_diagnostics["speech"] = asdict(speech_plan.provenance)
        _log.info(f"ASR: {speech_plan.provenance.primary_model} "
              f"{speech_plan.provenance.primary_device}/{speech_plan.provenance.primary_compute_type}; "
              f"effective={speech_plan.provenance.effective_model} "
              f"{speech_plan.provenance.effective_device}/{speech_plan.provenance.effective_compute_type}; "
              f"recovery_windows={speech_plan.provenance.recovery_windows}")
        if speech_plan.provenance.speech_without_words:
            _log.info("Speech with no captions (check for missed lines): "
                      + ", ".join(f"{a:.1f}-{b:.1f}s" for a, b in speech_plan.provenance.speech_without_words))


# ----------------------------------------------------------------------
# Understanding and analysis
# ----------------------------------------------------------------------

def _understand_content(run: _PipelineRun) -> None:
    """Resolve content format/category, classification and creative profile."""
    config, words, video_info = run.config, run.words, run.video_info
    input_path, progress_callback = run.input_path, run.progress_callback
    effective_format = None
    if getattr(config, "content_format", None) is not None:
        effective_format = ContentFormat(config.content_format)
        run.content_format_source = "manual"
    run.effective_format = effective_format

    effective_category = config.content_category
    if effective_category is not None:
        run.content_category_source = "manual"
    elif effective_format is not None:
        effective_category = format_to_content_category(effective_format)
        run.content_category_source = "manual_format"

    content_classification = None
    if effective_category is None and config.auto_classify_content:
        _notify(progress_callback, "Classifying content profile", 0, 1)
        run.transcript_prediction = build_transcript_classifier(
            config.content_classifier_mode,
        ).classify(words)
        run.visual_prediction = classify_video_visual(input_path, video_info.duration)
        content_classification = GenreFusion().fuse(
            run.transcript_prediction,
            run.visual_prediction,
        )
        effective_category = content_classification.category
        run.content_category_source = "automatic"
        _notify(progress_callback, "Classifying content profile", 1, 1)
    run.content_classification = content_classification

    content_style_profile = None
    if effective_format is not None or config.auto_classify_content or config.profile_content:
        density, character = sample_visual_intent(input_path, video_info.duration)
        run.visual_character = character
        run.creative_profile = CreativeProfiler().profile(
            words, effective_category,
            category_confidence=(
                content_classification.confidence
                if content_classification is not None else 1.0
            ),
            visual_density=density,
            visual_character=character,
        )
        content_style_profile = ContentStyleProfiler().profile(
            words,
            run.creative_profile,
            classification=content_classification,
            manual_format=effective_format,
            language=run.language,
        )
        run.creative_diagnostics["content_style_profile"] = asdict(content_style_profile)
    run.content_style_profile = content_style_profile

    run.semantic_category = (
        content_style_profile.category
        if content_style_profile is not None
        else effective_category
    )
    run.layout_category = (
        resolve_layout_category(content_style_profile)
        if content_style_profile is not None
        else effective_category
    )
    podcast_category = (
        resolve_podcast_category(content_style_profile)
        if content_style_profile is not None
        else effective_category
    )
    run.creative_diagnostics.update({
        "semantic_category": getattr(run.semantic_category, "value", None),
        "layout_category": getattr(run.layout_category, "value", None),
    })

    run.podcast_format, run.podcast_format_source = resolve_podcast_format(
        podcast_category,
        video_info.duration,
        manual_override=config.podcast_format,
    )


def _resolve_caption_policy(run: _PipelineRun) -> None:
    """Resolve behavior policy, style profile and the template's placement defaults."""
    config, template_selection = run.config, run.template_selection
    if run.layout_category is not None or config.caption_behavior_override is not None:
        run.behavior_policy = resolve_caption_behavior_policy(
            run.layout_category or ContentCategory.OTHER,
            manual_override=config.caption_behavior_override,
        )
        run.behavior_policy_source = (
            "manual" if config.caption_behavior_override is not None else "category"
        )
    if run.semantic_category is not None:
        run.profile = resolve_style_profile(run.semantic_category)
        if run.profile.placement_policy is not PlacementPolicyType.BOTTOM_CENTER_SAFE:
            raise ValueError(f"Placement policy not implemented: {run.profile.placement_policy.value}")
        if run.style_behavior.is_dynamic and run.profile.composition_policy is not None:
            run.composition_policy = CaptionCompositionPolicy(
                composition=run.profile.composition_policy,
            )
    if template_selection is not None:
        run.caption_style_preset = template_selection.template.preset
        run.composition_policy = template_selection.template.composition
        run.creative_diagnostics["template_selection"] = asdict(template_selection)
        run.creative_diagnostics["template_authority"] = {
            "styling": "resolved-template",
            "adaptations": "geometry-and-local-contrast-safety-only",
            "suppressed": [name for name, enabled in (
                ("creative_style", config.creative_style),
            ) if enabled],
        }
    behavior_policy = run.behavior_policy
    if behavior_policy is not None:
        run.placement_preference = resolve_placement_preference(
            behavior_policy,
            base_hysteresis=config.vision.hysteresis,
        )
        position = (
            config.layout.position
            if config.layout_position_is_manual
            else behavior_policy.fallback_placement.value
        )
        if position in ("top", "upper"):
            position = PlacementPolicyType.BOTTOM_CENTER_SAFE.value
        max_lines = (
            config.layout.max_lines
            if config.layout_max_lines_is_manual
            else min(config.layout.max_lines, behavior_policy.max_lines)
        )
        smart_placement = config.smart_placement
        if config.layout_position_is_manual:
            # Explicit fixed geometry is more specific than smart placement.
            smart_placement = False
            run.placement_source = "manual"
        elif run.smart_placement_explicit:
            run.placement_source = (
                "existing-smart-placement"
                if smart_placement
                else "category-policy"
            )
        elif run.placement_preference.auto_smart_placement:
            if smart_placement_dependencies_available():
                smart_placement = True
                run.smart_placement_auto_enabled = True
                run.placement_source = "existing-smart-placement"
            else:
                smart_placement = False
                run.placement_source = "fallback"
                run.placement_fallback_reason = "smart-placement dependencies unavailable"
        else:
            run.placement_source = "category-policy"
        config = replace(
            config,
            style=(config.style if template_selection is not None else
                   apply_caption_behavior_defaults(config.style, behavior_policy)),
            layout=replace(config.layout, position=position, max_lines=max_lines),
            smart_placement=smart_placement,
        )
    elif config.layout_position_is_manual:
        run.placement_source = "manual"
        if config.layout.position in ("top", "upper"):
            config = replace(
                config,
                layout=replace(config.layout, position=PlacementPolicyType.BOTTOM_CENTER_SAFE.value),
            )
    elif config.smart_placement:
        run.placement_source = "existing-smart-placement"

    if template_selection is not None and template_selection.template.max_lines is not None:
        config = replace(config, layout=replace(config.layout,
            max_lines=min(run.requested_template_layout.max_lines, template_selection.template.max_lines),
            position=(config.layout.position if config.layout_position_is_manual
                      or template_selection.template.default_placement is None
                      else template_selection.template.default_placement.value)),
            smart_placement=(config.smart_placement if run.smart_placement_explicit else
                bool(not config.layout_position_is_manual and template_selection.template.preferred_regions
                     and smart_placement_dependencies_available())))
        if template_selection.template.preferred_regions:
            from magic_hour_subtitles._3_creative.style.content_style_policies import CaptionStability
            run.placement_preference = PlacementPreference(
                template_selection.template.preferred_regions, CaptionStability.HIGH,
                True, config.vision.hysteresis, template_selection.template.default_placement)
        if not config.layout_position_is_manual and not config.smart_placement:
            run.placement_source = "template-default"
    run.config = config


# ----------------------------------------------------------------------
# Visual style (creative planning inputs)
# ----------------------------------------------------------------------

def _resolve_visual_style(run: _PipelineRun) -> None:
    """Resolve frame-relative style/layout, then template, typography and visual style plan."""
    run.resolved_style, run.resolved_layout = resolve_visual_config(
        run.video_info,
        run.config.style,
        run.config.layout,
    )
    _apply_normal_mode_guard(run)
    _capitalize_opening_word(run)
    _apply_caption_styling(run)
    run.portrait = is_portrait(run.video_info)
    if run.config.caption_diagnostics:
        _print_style_diagnostics(run)


def _apply_normal_mode_guard(run: _PipelineRun) -> None:
    # ------------------------------------------------------------------
    # NORMAL mode guard.
    # When subtitle_mode is NORMAL, bypass all creative/category routing
    # and force a fixed, conventional rendering treatment.
    # This block must come before apply_style_profile / apply_caption_style_preset
    # so that creative selections cannot bleed through.
    # ------------------------------------------------------------------
    run.is_normal_mode = run.config.subtitle_mode is SubtitleMode.NORMAL
    if not run.is_normal_mode:
        return
    run.template_selection = resolve_production_template(explicit_template="normal-subtitle")
    run.creative_diagnostics["template_selection"] = asdict(run.template_selection)
    normal_preset = resolve_caption_style_preset(
        CaptionStylePresetName.NORMAL_SUBTITLE.value
    )
    run.caption_style_preset = normal_preset
    run.caption_style_preset_source = "normal-mode"
    # Force stable bottom-center-safe; disable all dynamic placement.
    run.config = replace(
        run.config,
        smart_placement=False,
        layout=replace(run.config.layout, position="bottom-center-safe"),
    )
    run.resolved_layout = replace(run.resolved_layout, position="bottom-center-safe")
    # Suppress creative font-role promotion (editorial_word_limit=0).
    run.resolved_style = replace(run.resolved_style, editorial_word_limit=0)
    # Reset profile/behavior so category routing is fully bypassed.
    run.profile = None
    run.behavior_policy = None
    run.placement_preference = None
    run.composition_policy = None
    run.placement_source = "normal-mode"


def _capitalize_opening_word(run: _PipelineRun) -> None:
    words = run.words
    if (run.language.lower().startswith("en")
            and run.config.timed_words_path is None and run.config.transcript_path is None):
        from magic_hour_subtitles._2_speech.transcript_normalizer import (
            is_lyric_transcript, normalize_sentence_case, punctuate_lyric_lines)
        run.lyric_transcript = is_lyric_transcript(words)
        words = normalize_sentence_case(punctuate_lyric_lines(words))
        run.words = words
    if run.style_behavior.progressive_reveal and words:
        # Capitalize the first alphabetic character, preserving acronyms and
        # punctuation. Plan the opening highlight before measuring any caption.
        first = words[0].text
        for index, character in enumerate(first):
            if character.isalpha():
                first = first[:index] + character.upper() + first[index + 1:]
                break
        words = [replace(words[0], text=first), *words[1:]]
        run.words = words
    run.analysis_options = (
        {"opening_word": words[0]}
        if run.style_behavior.progressive_reveal and words
        else {}
    )


def _apply_caption_styling(run: _PipelineRun) -> None:
    config, style_behavior = run.config, run.style_behavior
    template_selection, caption_style_preset = run.template_selection, run.caption_style_preset
    semantic_category, profile = run.semantic_category, run.profile
    resolved_style = run.resolved_style
    if caption_style_preset is None:
        resolved_style = apply_style_profile(resolved_style, profile)
    resolved_style = apply_caption_behavior_to_style(
        resolved_style,
        run.behavior_policy if template_selection is None else None,
        editorial_limit_is_manual=(config.style.editorial_word_limit != 1),
    )
    if caption_style_preset is not None:
        resolved_style = apply_caption_style_preset(
            resolved_style,
            caption_style_preset,
        )
        if template_selection is not None:
            from magic_hour_subtitles._3_creative.style.template_adaptation import apply_template_execution_settings
            resolved_style, run.resolved_layout = apply_template_execution_settings(
                resolved_style, run.resolved_layout, template_selection.template, run.video_info,
                platform=config.platform)
        if run.is_normal_mode:
            resolved_style = replace(resolved_style, editorial_word_limit=0)
        if (
            template_selection is None
            and run.caption_style_preset_source in ("automatic", "manual_profile")
            and run.content_style_profile is not None
        ):
            palette_selection = resolve_profile_palette(run.content_style_profile)
            resolved_style = apply_profile_palette(resolved_style, palette_selection)
            run.creative_diagnostics["palette_selection"] = asdict(palette_selection)
        run.typography_selection = {
            "content_category": (
                semantic_category.value if semantic_category is not None else None
            ),
            **caption_style_preset_metadata(
                caption_style_preset,
                resolved_style,
            ),
        }
    elif profile is not None:
        run.typography_selection = {
            "content_category": (
                semantic_category or ContentCategory.OTHER
            ).value,
            "style_family": profile.style_family.value,
            **font_profile_metadata(profile.font_category),
            "font_size": resolved_style.font_size,
            "hero_scale": resolved_style.editorial_scale,
        }
    if run.composition_policy is not None and style_behavior.is_dynamic:
        resolved_style = apply_composition_effects(resolved_style, run.composition_policy)

    if (
        config.dynamic_captions
        or style_behavior.is_dynamic
        or style_behavior.is_editorial
        or style_behavior.is_polished
        or caption_style_preset is not None
        or run.content_style_profile is not None
    ):
        run.visual_style_plan = resolve_visual_style_plan(
            run.video_info,
            resolved_style,
            content_style_profile=run.content_style_profile,
            caption_style_preset=caption_style_preset,
            preset_source=("template" if template_selection is not None and not run.is_normal_mode
                          else run.caption_style_preset_source),
            category=getattr(semantic_category, "value", None),
            visual_intelligence=template_selection is None,
        )
        resolved_style = apply_visual_style_plan_to_style(resolved_style, run.visual_style_plan)
        run.creative_diagnostics["visual_style_plan"] = asdict(run.visual_style_plan)
    if run.template_selection is not None:
        from magic_hour_subtitles._3_creative.style.caption_overrides import apply_border
        resolved_style = apply_border(resolved_style, run.template_selection.overrides)
    run.resolved_style = resolved_style


def _print_style_diagnostics(run: _PipelineRun) -> None:
    video_info, resolved_style, resolved_layout = run.video_info, run.resolved_style, run.resolved_layout
    behavior_policy, typography_selection = run.behavior_policy, run.typography_selection
    _log.info(
        f"\nVIDEO ASPECT RATIO: {'portrait' if run.portrait else 'landscape'} "
        f"({video_info.width}x{video_info.height})"
        f"\nRESOLVED FONT SIZE: {resolved_style.font_size}px"
        f"\nRESOLVED OUTLINE WIDTH: {resolved_style.outline_width}px"
        f"\nRESOLVED SHADOW OFFSET: {resolved_style.shadow_offset}px"
        f"\nRESOLVED MAX CAPTION LINES: {resolved_layout.max_lines}"
    )
    if behavior_policy is not None:
        placement_mode = "smart" if run.config.smart_placement else resolved_layout.position
        _log.info(
            "CAPTION BEHAVIOR: "
            f"category={(run.layout_category or ContentCategory.OTHER).value}, "
            f"category_source={run.content_category_source}, "
            f"podcast_format={run.podcast_format.value if run.podcast_format else 'n/a'}, "
            f"podcast_format_source={run.podcast_format_source}, "
            f"policy_source={run.behavior_policy_source}, "
            f"placement={placement_mode}, "
            f"motion={behavior_policy.motion_intensity.value}, "
            f"emphasis={behavior_policy.keyword_emphasis.value}, "
            f"editorial={behavior_policy.editorial_allowance.value}"
        )
    if typography_selection is not None:
        _log.info(
            "TYPOGRAPHY: "
            f"category={typography_selection['content_category']}, "
            f"family={typography_selection['style_family']}, "
            f"preset={typography_selection.get('caption_style_preset') or 'none'}, "
            f"profile={typography_selection['font_profile']}, "
            f"normal_category={typography_selection['normal_font_category']}, "
            f"normal_font={typography_selection['normal_font_file']}, "
            f"normal_weight={typography_selection['normal_weight']}, "
            f"hero_category={typography_selection['hero_font_category']}, "
            f"hero_font={typography_selection['hero_font_file']}, "
            f"hero_weight={typography_selection['hero_weight']}, "
            f"font_size={typography_selection['font_size']}, "
            f"hero_scale={typography_selection['hero_scale']:.3f}, "
            f"fallback_used={str(typography_selection['fallback_used']).lower()}"
        )


# ----------------------------------------------------------------------
# On-demand visual analysis and creative context
# ----------------------------------------------------------------------

def _ensure_analysis_bundle(run: _PipelineRun) -> None:
    """Analyze frames once, only when this route needs visual evidence."""
    if run.analysis_attempted or run.analysis_bundle is not None:
        return
    if not run.visual_evidence_required:
        return
    run.analysis_attempted = True
    _notify(run.progress_callback, "Analyzing video frames", 0, 1)
    config, template_selection = run.config, run.template_selection
    try:
        _release_gpu_cache()
        analysis_config = config.vision
        if _uses_face_side_placement(template_selection, config):
            # Face-side placement protects detector faces, not the shared
            # upper-head expansion. Placement adds its own small face clearance.
            analysis_config = replace(config.vision, face_margin_x=0., face_margin_y=0.)
        analyzer = VisionAnalyzer(analysis_config)
        analysis_result = build_analysis_bundle(
            run.input_path,
            run.video_info,
            analysis_config,
            analyzer=analyzer,
        )
        run.analysis_bundle = analysis_result.bundle
        run.analyses = list(run.analysis_bundle.frame_analysis)
        run.occupancy_track = run.analysis_bundle.occupancy_track
        run.occupancy_error = analysis_result.occupancy_error
        run.occupancy_failures = analysis_result.occupancy_failures
        run.vision_analysis_seconds = analysis_result.vision_analysis_seconds
        run.occupancy_detection_seconds = analysis_result.occupancy_detection_seconds
        run.analysis_cache_diagnostics = dict(analysis_result.cache_diagnostics)
        run.vision_cache_hit = run.analysis_cache_diagnostics.get("hit") is True
        _notify(run.progress_callback, "Analyzing video frames", 1, 1)
    except Exception as exc:
        _log.warning(f"\nSmart placement unavailable; using fixed caption position: {exc}")
        run.analyses = []
        run.analysis_bundle = None
        run.occupancy_track = EMPTY_TRACK
        run.occupancy_error = f"{type(exc).__name__}: {exc}"


def _make_creative_context(run: _PipelineRun) -> CreativeContext | None:
    return (
        CreativeContext(
            schema_version=CREATIVE_CONTEXT_SCHEMA_VERSION,
            video_info=run.video_info,
            speech=run.speech_plan,
            analysis=run.analysis_bundle,
            classification=run.content_classification,
            content_profile=run.content_style_profile,
        )
        if not run.is_normal_mode and run.speech_plan is not None
        else None
    )


# ----------------------------------------------------------------------
# Creative planning, layout and approval
# ----------------------------------------------------------------------

def _plan_and_approve_layout(run: _PipelineRun) -> None:
    """Segment, plan, place and compile captions, then approve their states."""
    config, style_behavior = run.config, run.style_behavior
    engine_kwargs = (
        {"composition_policy": run.composition_policy}
        if run.composition_policy is not None else {}
    )
    run.engine = LayoutEngine(
        run.video_info,
        run.resolved_style,
        run.resolved_layout,
        deferred_width_fit=_defers_width_fit(run),
        **engine_kwargs,
    )
    _notify(run.progress_callback, "Calculating layout", 0, 1)
    run.visual_evidence_required = bool(
        config.smart_placement
        or config.behind_subject
        or run.is_normal_mode
        or (
            style_behavior.is_dynamic
            and not (style_behavior.is_editorial or style_behavior.is_polished)
        )
    )

    if config.dynamic_captions or config.smart_placement or config.behind_subject or run.is_normal_mode:
        _segment_captions(run)
        if style_behavior.is_dynamic:
            _resolve_caption_prominence(run)
        run.placement_engine = run.engine
        run.geometry_engines = [run.engine]
        if style_behavior.is_dynamic and run.template_selection is None and not run.is_normal_mode:
            _direct_creative_treatments(run)
        if config.caption_diagnostics and style_behavior.is_dynamic:
            _log.info(f"\nCREATIVE PROFILE: {run.creative_diagnostics.get('profile', 'manual style override')}")
            _log.info(f"STYLE SELECTOR: {run.creative_diagnostics}")
        if run.visual_evidence_required and run.plans:
            _plan_placements(run)
        _compile_canonical_plan(run)
        _build_dynamic_states(run)
        if run.template_selection is not None and run.template_selection.overrides is not None:
            # The user's colours, before contrast approval adapts shadows and edges to them.
            from magic_hour_subtitles._3_creative.style.caption_overrides import recolor_states
            run.states = recolor_states(run.states, run.resolved_style, run.template_selection.template,
                                        run.template_selection.overrides)
        _approve_state_contrast(run)
        run.creative_context = _make_creative_context(run)
        _apply_cut_and_readability_safety(run)
        # Regional placement consumes the already-resolved typography/support
        # treatment. It is still provisional: measurement approval and plan
        # sealing follow. No later creative styling can resize these regions.
        # Coverage follows the captions as the template timed them: Overdrive
        # trims a music-stretched onset ("Let" at 0.00-0.85 s shows from 0.46 s).
        caption_words = [word for plan in run.plans for word in plan.caption.words] if run.plans else run.words
        if style_behavior.progressive_reveal:
            _validate_state_coverage(caption_words, run.states, progressive=True)
        else:
            _validate_state_coverage(caption_words, run.states)
        _plan_occlusion(run)
        if run.template_selection is not None and run.template_selection.template.background_card:
            _apply_keyword_cards(run)
        if run.template_selection is not None and run.template_selection.template.bright_backdrop_halo:
            _apply_bright_backdrop_halo(run)
        if run.template_selection is not None and run.template_selection.template.typing_reveal:
            from magic_hour_subtitles._3_creative.style.typing_reveal import apply_typing_reveal
            run.states = apply_typing_reveal(run.states, run.resolved_style,
                                             run.template_selection.template.typing_reveal, run.video_info.fps)
        if run.template_selection is not None and run.template_selection.template.hush_grammar:
            from magic_hour_subtitles._3_creative.style.hush_treatments import apply_glow_flash
            run.states = apply_glow_flash(run.states, run.resolved_style, run.video_info.fps)
        if run.template_selection is not None and run.template_selection.template.karaoke_pill:
            from magic_hour_subtitles._3_creative.style.karaoke_pill import apply_karaoke_pill, shot_pill_colors
            run.states = apply_karaoke_pill(
                run.states, run.resolved_style, run.template_selection.template.karaoke_pill,
                block_colors=shot_pill_colors(run.creative_diagnostics.get("scene_accent", ()),
                                              run.template_selection.template.karaoke_pill.color))
        if config.caption_diagnostics:
            _print_layout_diagnostics(run)
    else:
        run.states = run.engine.build_states(run.words)
        run.creative_context = _make_creative_context(run)
    _notify(run.progress_callback, "Calculating layout", 1, 1)


def _segment_captions(run: _PipelineRun) -> None:
    """Chunk words into captions and analyze them into caption plans."""
    from magic_hour_subtitles._2_speech.chunking_rules import split_utterances
    template_selection = run.template_selection
    if (template_selection is not None and template_selection.template.character_colors
            and run.words and all(w.speaker_id is None for w in run.words)):
        if run.lyric_transcript:
            # Under music the voice model splits one singer into many voices
            # (8 on the Kaiju No. 8 ending, 7 on Coco's "Remember Me", every
            # turn mid-line), and each turn would cut a sung line.
            run.creative_diagnostics["speaker_voices"] = dict(status="skipped: lyrics")
        else:
            # Voice labels: blocks then split at speaker turns, and the scene
            # accent can follow the speaker. Supplied labels stay authoritative.
            run.words = _label_speaker_voices(run, run.words)
    words = run.words
    if run.visual_evidence_required:
        _ensure_analysis_bundle(run)
    cuts = sorted(set(f.timestamp for f in run.analyses if f.scene_cut)
                  | set(PlacementPlanner._visual_cuts(run.analyses)))
    groups = split_utterances(words, cuts, min_cut_group_seconds=(
        template_selection.template.min_cut_group_seconds if template_selection is not None else None))
    captions = [caption for group in groups for caption in _segment_caption_group(run, group)]
    analysis_options, portrait = run.analysis_options, run.portrait
    _validate_caption_coverage(words, captions)
    run.captions = captions
    plans = analyze_captions(captions, **analysis_options)
    if portrait:
        plans = [
            replace(
                plan,
                style=resolve_caption_style(run.video_info, plan.style),
            )
            if isinstance(plan, CaptionPlan)
            else plan
            for plan in plans
        ]
    plans = apply_caption_behavior_to_plans(
        plans, run.behavior_policy if template_selection is None else None)
    _validate_plan_coverage(words, plans)
    run.plans = plans


def _resolve_block_characters(run: _PipelineRun, plans, shots, shot_frames, shot_analyses):
    """Per-block characters and colors; all None (shot colors) when CLIP is unavailable."""
    from magic_hour_subtitles._3_creative.palette.character_colors import (
        ClipCharacterModel, decode_crop_frames, resolve_block_characters)
    timestamps = [a.timestamp for shot in shot_analyses for a in shot if a is not None]
    if not timestamps:
        run.creative_diagnostics["characters"] = dict(status="no analysed frames")
        return [None] * len(plans)
    started = time.perf_counter()
    clip = ClipCharacterModel()
    try:
        crops = decode_crop_frames(run.input_path, timestamps)
        blocks, characters = resolve_block_characters(
            plans, shots, shot_frames, shot_analyses, crops, clip)
    except (OSError, ImportError) as exc:
        # Offline without cached CLIP weights: never fail the render, the
        # blocks use their shot's color.
        warnings.warn(f"Character colors unavailable; using shot colors: {exc}", RuntimeWarning)
        run.creative_diagnostics["characters"] = dict(status="unavailable", error=str(exc)[:300])
        return [None] * len(plans)
    run.creative_diagnostics["characters"] = dict(
        status="resolved", characters=characters, model=clip.model_id,
        model_load_seconds=clip.load_seconds, crops=clip.crops_embedded,
        elapsed_seconds=round(time.perf_counter() - started, 3))
    return blocks


def _label_speaker_voices(run: _PipelineRun, words: list[Word]) -> list[Word]:
    """Words with voice-cluster speaker labels; unchanged when unavailable."""
    from magic_hour_subtitles._2_speech.speaker_voices import (
        VoiceModelUnavailable, label_speakers, load_voice_model)
    try:
        session = load_voice_model()
        audio = run.mono_audio()
        if not audio.size:
            raise ValueError("no decodable audio")
        labelled, report = label_speakers(words, audio, session)
    except (VoiceModelUnavailable, ImportError, ValueError, OSError) as exc:
        warnings.warn(f"Speaker voices unavailable; captions keep one speaker: {exc}", RuntimeWarning)
        run.creative_diagnostics["speaker_voices"] = dict(status="unavailable", error=str(exc)[:300])
        return words
    run.creative_diagnostics["speaker_voices"] = report
    return labelled


def _segment_caption_group(run: _PipelineRun, words: list[Word]) -> list[Caption]:
    """All chunking/merging stays inside a verified utterance/scene boundary."""
    template_selection = run.template_selection
    style_behavior, resolved_layout = run.style_behavior, run.resolved_layout
    analysis_options, portrait = run.analysis_options, run.portrait
    chunk_engine = run.engine
    if template_selection is not None and template_selection.template.clause_char_limits:
        # Reference segmentation: clause punctuation, then a character budget.
        from magic_hour_subtitles._2_speech.caption_chunker import chunk_clause_char_blocks
        min_chars, max_chars = template_selection.template.clause_char_limits
        captions = chunk_clause_char_blocks(
            words, min_chars=min_chars, max_chars=max_chars,
            sentence_only=template_selection.template.sentence_boundaries_only)
        if template_selection.template.max_block_words:
            from magic_hour_subtitles._2_speech.caption_chunker import split_long_captions
            captions = split_long_captions(
                captions, max_words=template_selection.template.max_block_words,
                min_part_words=template_selection.template.min_split_part_words,
                min_part_seconds=template_selection.template.min_split_part_seconds)
            from magic_hour_subtitles._2_speech.caption_chunker import _merge_flashing_clause_blocks
            template = template_selection.template
            captions = _merge_flashing_clause_blocks(captions, max_chars, **(dict(
                min_seconds=template.min_block_seconds, keep_sentences=template.sentence_boundaries_only)
                if template.min_block_seconds else {}))
    else:
        captions = chunk_words(
            words, portrait=portrait,
            **({"phrase_polish": True} if style_behavior.phrase_polish else {}),
        )
        if style_behavior.phrase_polish:
            captions = refine_phrase_boundaries(
                captions, portrait=portrait,
                extra_weak_end=(template_selection.template.weak_boundary_words
                                if template_selection is not None else ()))
        if portrait or style_behavior.phrase_polish:
            line_count = lambda caption: chunk_engine.dynamic_line_count(
                analyze_captions([caption], **analysis_options)[0]
            )
            captions = fit_captions_to_line_limit(
                captions,
                max_lines=resolved_layout.max_lines,
                line_count=line_count,
            )
            captions = merge_micro_captions(
                captions,
                line_count=line_count,
                max_lines=resolved_layout.max_lines,
                **({"max_words": 6} if style_behavior.phrase_polish else {}),
            )
            block_words = (template_selection.template.max_block_words
                           if template_selection is not None else None)
            if block_words:
                # Short, punchy blocks split at their most natural break.
                from magic_hour_subtitles._2_speech.caption_chunker import split_long_captions
                captions = split_long_captions(captions, max_words=block_words,
                                               min_part_words=template_selection.template.min_split_part_words,
                                               min_part_seconds=template_selection.template.min_split_part_seconds)
            if template_selection is not None and template_selection.template.release_hanging_words:
                from magic_hour_subtitles._2_speech.caption_chunker import release_hanging_words
                captions = release_hanging_words(
                    captions, line_count=line_count,
                    max_lines=resolved_layout.max_lines,
                    max_words=(block_words + 1) if block_words else 6)
    return captions


def _resolve_caption_prominence(run: _PipelineRun) -> None:
    """Assign semantic roles and resolve acoustic/semantic word prominence."""
    words, video_info, input_path = run.words, run.video_info, run.input_path
    template_selection, semantic_category = run.template_selection, run.semantic_category
    resolved_style, resolved_layout = run.resolved_style, run.resolved_layout
    plans = run.plans
    if run.creative_profile is None:
        _ensure_analysis_bundle(run)
        density, character = sample_visual_intent(
            input_path, video_info.duration, analyses=run.analyses if run.analyses else None
        )
        run.visual_character = character
        run.creative_profile = CreativeProfiler().profile(
            words,
            semantic_category,
            category_confidence=(
                run.content_classification.confidence
                if run.content_classification is not None else 1.0
            ),
            visual_density=density,
            visual_character=character,
        )
    if run.creative_profile is not None:
        plans = assign_semantic_roles(plans, run.creative_profile)
    prominence_audio = run.audio_path if Path(run.audio_path).is_file() else input_path
    acoustic_primary = bool(template_selection and template_selection.template.acoustic_phrase_stress)
    try:
        word_prominence = analyze_word_prominence(
            prominence_audio, plans, acoustic_primary=acoustic_primary)
    except Exception as exc:
        # Emphasis is optional: an unreadable soundtrack must not fail the
        # export. Kinetic templates keep one semantic winner per phrase.
        warnings.warn(f"Acoustic word prominence unavailable; using semantic fallback: {exc}",
                      RuntimeWarning)
        word_prominence = (
            analyze_word_prominence(np.array([], dtype=float), plans, acoustic_primary=True)
            if acoustic_primary else ()
        )
    run.word_prominence = word_prominence
    # Day 16: Canonical single-point phrase prominence resolution
    plans = resolve_phrase_prominence(
        plans,
        category=semantic_category,
        word_prominence=word_prominence if word_prominence else None,
    )
    if template_selection is not None:
        from magic_hour_subtitles._3_creative.style.template_adaptation import adapt_template_plans
        plans = adapt_template_plans(plans, template_selection.template, word_prominence,
            style=resolved_style, layout=resolved_layout, video_info=video_info)
        if template_selection.template.kinetic_grammar:
            # Rhythm: an accent spoken as a landing becomes its own punch
            # block. Segmentation only; word timing is unchanged.
            from magic_hour_subtitles._3_creative.semantics.acoustic_phrase_stress import split_punch_words
            from magic_hour_subtitles._3_creative.style.redline_treatments import compile_redline_treatments
            plans = compile_redline_treatments(
                split_punch_words(plans, word_prominence), template_selection.template,
                style=resolved_style, layout=resolved_layout, video_info=video_info)
    if (template_selection is not None and template_selection.template.scene_accent
            and run.input_path is not None and run.video_info is not None):
        # Deterministic accent per block (character, then shot), sealed into
        # the plan's word styles.
        from magic_hour_subtitles._3_creative.palette.scene_accent import (
            apply_scene_accents, decode_shot_frames, shots_from_analyses)
        analyses = run.analyses or ()
        shots = shots_from_analyses(analyses, run.video_info.duration)
        try:
            shot_frames, shot_masks, shot_analyses = decode_shot_frames(
                run.input_path, shots, analyses,
                block_times=[(p.caption.start + p.caption.end) / 2 for p in plans])
        except ValueError as exc:
            # The authored accent stays; each block records "no decoded frames".
            warnings.warn(f"Scene accent unavailable; keeping the preset accent: {exc}", RuntimeWarning)
            shot_frames, shot_masks, shot_analyses = [[] for _ in shots], [[] for _ in shots], [[] for _ in shots]
        block_characters = [None] * len(plans)
        if template_selection.template.character_colors:
            block_characters = _resolve_block_characters(run, plans, shots, shot_frames, shot_analyses)
        pill = template_selection.template.karaoke_pill
        # A pill template colours its pill: no word carries the pill colour, so
        # no word changes and only the per-block records are used.
        plans, accent_records = apply_scene_accents(
            plans, shots, shot_frames, pill.color if pill else template_selection.template.preset.hero_color,
            shot_masks, block_characters, vary_repeats=template_selection.template.scene_accent_variety,
            shot_colors=template_selection.template.scene_accent_shot_colors,
            **({"band": template_selection.template.scene_accent_band}
               if template_selection.template.scene_accent_band else {}))
        if pill:
            from magic_hour_subtitles._3_creative.palette.scene_accent import CAPTION_BAND
            from magic_hour_subtitles._3_creative.style.karaoke_pill import backdrop_color
            accent_records = [dict(record, backdrop_color=backdrop_color(shot_frames[record["shot"]], CAPTION_BAND)
                                   if record["shot"] is not None else None) for record in accent_records]
        run.creative_diagnostics["scene_accent"] = accent_records
    run.plans = plans
    run.creative_diagnostics["prominent_words"] = [
        {
            "caption_index": caption_index,
            "word": item.text,
            "score": round(item.score, 3),
            **({"acoustic_score": round(item.acoustic_score, 3),
                "acoustic_confidence": round(item.acoustic_confidence, 3),
                "rms_dbfs": item.rms_dbfs,
                "pitch_rise_semitones": item.pitch_rise_semitones,
                "duration_seconds": item.duration_seconds} if acoustic_primary else {}),
            "reasons": item.reasons,
        }
        for caption_index, caption_scores in enumerate(word_prominence)
        for item in caption_scores
        if item.selected
    ]
    run.creative_diagnostics["phrase_prominence"] = [
        {
            "caption_index": caption_index,
            "primary_span": plan.primary_span,
            "primary_words": [plan.caption.words[i].text for i in plan.primary_span],
            "keyword_spans": plan.keyword_spans,
            "keyword_words": [
                [plan.caption.words[i].text for i in span]
                for span in plan.keyword_spans
            ],
            "reasons": plan.prominence_reasons,
        }
        for caption_index, plan in enumerate(plans)
        if plan.primary_span or plan.keyword_spans
    ]


def _direct_creative_treatments(run: _PipelineRun) -> None:
    """Template-free creative direction: style selection, prosody and treatments."""
    config, words, plans = run.config, run.words, run.plans
    creative_diagnostics = run.creative_diagnostics
    selected = select_creative_style(run.creative_profile)
    creative_style, creative_composition = resolve_creative_style(run.resolved_style,selected)

    # Creative Director V2: Art-direction planning with acoustic prosody
    import importlib
    _prosody_mod = importlib.import_module("magic_hour_subtitles._2_speech.prosody")
    extract_audio_prosody = _prosody_mod.extract_audio_prosody
    from magic_hour_subtitles._3_creative.planning.caption_treatment_director import CaptionTreatmentDirector

    prosody_profiles = []
    prosody_active = False
    try:
        prosody_profiles = extract_audio_prosody(run.audio_path, plans, words=words)
        prosody_active = bool(prosody_profiles and any(p.confidence > 0 for p in prosody_profiles))
    except Exception:
        prosody_active = False
    run.prosody_active = prosody_active

    director = CaptionTreatmentDirector()
    bible = director.plan_video(
        words,
        run.semantic_category or ContentCategory.OTHER,
        visual_character=run.visual_character,
    )
    run.bible = bible
    treatments = director.plan_captions(
        plans,
        bible,
        prosody_profiles=prosody_profiles,
        word_prominence=run.word_prominence,
    )
    run.treatments = treatments
    if treatments:
        run.plans = [
            replace(plans[i], treatment_plan=treatments[i])
            if i < len(treatments)
            else plans[i]
            for i in range(len(plans))
        ]

    if selected is not None:
        creative_engine = LayoutEngine(run.video_info,creative_style,run.resolved_layout,
                                       composition_policy=creative_composition,
                                       deferred_width_fit=_defers_width_fit(run))
        run.geometry_engines.append(creative_engine)
        run.placement_engine = PlacementGeometryEnvelope(*run.geometry_engines)
        if config.creative_style:
            run.engine = creative_engine
            run.resolved_style = creative_style
            run.composition_policy = creative_composition
        pairing = FONT_PAIRINGS[selected.font_pairing].pair
        creative_diagnostics.update(
            active=config.creative_style,profile=asdict(run.creative_profile),
            selected=selected.id,font_pairing=selected.font_pairing,
            base_font=pairing.primary_font,accent_font=pairing.highlight_font,
            role_mapping={"base": pairing.primary_font,
                          **{r.value:pairing.highlight_font for r in selected.accent_roles}},
            effect=selected.effect.value,motion=selected.motion.value,
            composition=selected.composition.value,
            prosody_active=prosody_active,
            director_bible=asdict(bible),
            numeric_font=bible.numeric_font,
            treated_moments=sum(1 for t in treatments if getattr(t.intent, "value", str(t.intent)) != "neutral_information"),
        )
    else:
        creative_diagnostics.update(profile=asdict(run.creative_profile),selected="magic-hour-v3-safe")


def _plan_placements(run: _PipelineRun) -> None:
    """Place caption plans with the route's planner; recover or fail closed on errors."""
    config = run.config
    try:
        _ensure_analysis_bundle(run)
        if run.analyses:
            _refresh_style_from_chromatic_profile(run)

        if run.is_normal_mode:
            run.placement_plans = plan_normal_mode_placements(
                run.plans,
                run.video_info,
                run.resolved_layout,
                run.placement_engine,
                occupancy_track=run.occupancy_track,
                cut_timestamps=tuple(sorted({
                    float(frame.timestamp)
                    for frame in run.analyses
                    if frame.scene_cut
                })),
            )
            run.planner_type = "normal-mode-occupancy" if run.occupancy_track.regions else "normal-mode"
        elif config.smart_placement or config.behind_subject:
            _plan_legacy_placements(run)
        else:
            run.placement_plans = []
            run.planner_type = "fixed"
            run.placement_source = "manual" if config.layout_position_is_manual else "fixed"

        if not run.placement_plans and (config.smart_placement or config.behind_subject):
            run.placement_source = "fallback"
            run.placement_fallback_reason = "visual analysis returned no usable placement"
        device_name = getattr(run.analysis_bundle, "device", "cpu") if run.analysis_bundle is not None else "cpu"
        run.vision_summary = (
            device_name,
            len(run.analyses),
            run.vision_analysis_seconds,
        )
    except Exception as exc:
        _recover_placement_failure(run, exc)
    finally:
        _notify(run.progress_callback, "Analyzing video frames", 1, 1)


def _refresh_style_from_chromatic_profile(run: _PipelineRun) -> None:
    from magic_hour_subtitles._1_understanding.chromatic_profile import build_video_chromatic_profile
    style_behavior = run.style_behavior
    video_chromatic_profile = build_video_chromatic_profile(run.analyses)
    if run.visual_style_plan is not None and not run.is_normal_mode and not (style_behavior.is_editorial or style_behavior.is_polished):
        typography_selection, template_selection = run.typography_selection, run.template_selection
        is_script = (
            typography_selection.get("hero_font_category") == "script"
            or "italianno" in str(run.resolved_style.editorial_font_path or "").lower()
            if typography_selection is not None
            else False
        )
        run.visual_style_plan = resolve_visual_style_plan(
            run.video_info,
            run.resolved_style,
            content_style_profile=run.content_style_profile,
            caption_style_preset=run.caption_style_preset,
            preset_source=("template" if template_selection is not None and not run.is_normal_mode
                           else run.caption_style_preset_source),
            category=getattr(run.semantic_category, "value", None),
            video_chromatic_profile=video_chromatic_profile,
            is_script_emphasis=is_script,
            visual_intelligence=template_selection is None,
        )
        run.resolved_style = apply_visual_style_plan_to_style(run.resolved_style, run.visual_style_plan)
        run.visual_style_updated = True
        run.creative_diagnostics["visual_style_plan"] = asdict(run.visual_style_plan)
        run.creative_diagnostics["video_chromatic_profile"] = asdict(video_chromatic_profile)


def _plan_legacy_placements(run: _PipelineRun) -> None:
    """Podcast, layer-3 and template/general planners, then the bottom-safe margin.

    Plans and placements are written to ``run`` as soon as each step produces
    them, so a failure recovery sees exactly what the failed step left behind.
    """
    config, video_info, style_behavior = run.config, run.video_info, run.style_behavior
    template_selection, podcast_format = run.template_selection, run.podcast_format
    resolved_style, resolved_layout = run.resolved_style, run.resolved_layout
    placement_engine, analyses, occupancy_track = run.placement_engine, run.analyses, run.occupancy_track
    use_podcast_planner = (
        style_behavior.is_dynamic
        and podcast_format is not None
        and not (template_selection and template_selection.template.preferred_regions)
    )
    if use_podcast_planner:
        podcast_planner = PodcastPlacementPlanner(
            video_info,
            resolved_layout,
            category=ContentCategory.PODCAST_INTERVIEW.value,
            stability=PodcastStabilityConfig(),
            speaker_adjacent=podcast_format is PodcastFormat.LONG_FORM,
            occupancy_track=occupancy_track,
        )
        podcast_plans, _podcast_decisions = podcast_planner.plan_placements(
            run.plans, analyses, placement_engine
        )
        run.placement_plans = podcast_plans
        run.planner_type = "podcast-long-form-adjacent" if podcast_format is PodcastFormat.LONG_FORM else "podcast-short-form"
    else:
        planner_kwargs = {
            "font_size": resolved_style.font_size,
            "hysteresis": config.vision.hysteresis,
            "production": True,
            "occupancy_track": occupancy_track,
        }
        if style_behavior.adaptive_placement:
            planner_kwargs["person_safe_threshold"] = (
                style_behavior.person_safe_threshold
            )
            # Superseded in restored production path: do not split captions into shifting cut sub-segments
            planner_kwargs["adaptive"] = False
        if run.placement_preference is not None:
            planner_kwargs["preference"] = run.placement_preference
        face_side = _uses_face_side_placement(template_selection, config)
        template = template_selection.template if template_selection is not None else None
        if face_side:
            from magic_hour_subtitles._3_creative.style.platform_presets import resolve_platform_safe_area
            planner_kwargs["face_side_only"] = True
            planner_kwargs["face_clear_recovery"] = template.face_clear_recovery
            planner_kwargs["shot_hold"] = template.face_side_shot_hold
            planner_kwargs["portrait_person_rescue"] = template.portrait_person_rescue
            planner_kwargs["face_side_gap_ratio"] = template.face_side_gap_ratio
            planner_kwargs["safe_area"] = resolve_platform_safe_area(
                config.platform, video_info.width, video_info.height)
            planner_kwargs["motion_padding"] = _keyframe_motion_padding(template, resolved_style)
        if template is not None and template.person_head_avoidance:
            planner_kwargs["person_head_avoidance"] = True
        planner = PlacementPlanner(video_info, resolved_layout, **planner_kwargs)
        # Before face-side selection, each template's text grammar fits its
        # blocks to the space beside the face: Redline's subject pockets,
        # or measured balanced rows.
        if template is not None and template.kinetic_grammar:
            from magic_hour_subtitles._3_creative.style.redline_treatments import fit_redline_subject_pockets
            run.plans = fit_redline_subject_pockets(run.plans,planner,analyses,video_info,
                resolved_style,resolved_layout,template.composition)
        if face_side and template.balanced_row_width_ratio is not None:
            from magic_hour_subtitles._3_creative.style.balanced_row_treatments import fit_face_side_rows
            run.plans = fit_face_side_rows(run.plans, planner, analyses, template,
                placement_engine,
                style=resolved_style, layout=resolved_layout, video_info=video_info)
        plans = run.plans
        caption_sizes = [
            placement_engine.measure_dynamic_caption(plan) for plan in plans
        ]
        if face_side:
            run.placement_plans = planner.plan_fixed_face_side(plans,analyses,caption_sizes)
            run.planner_type = "face-side"
        elif template_selection is not None and template_selection.template.reading_line_placement:
            _plan_reading_line_placements(run, planner, caption_sizes)
        else:
            run.placement_plans = planner.plan(plans, analyses, caption_sizes)
            run.planner_type = "general"

    # Legacy-path only: apply bottom-safe-margin after planner.
    if run.placement_plans and (run.portrait or style_behavior.is_dynamic):
        for geometry_engine in run.geometry_engines:
            run.placement_plans = enforce_bottom_safe_margin(
                run.placement_plans,geometry_engine,video_info,safe_fraction=0.90,
                diagnostics=config.caption_diagnostics,
            )


def _plan_reading_line_placements(run: _PipelineRun, planner: PlacementPlanner, caption_sizes) -> None:
    from magic_hour_subtitles._3_creative.style.platform_presets import resolve_platform_safe_area
    from magic_hour_subtitles._3_creative.typography.typography import shadow_padding
    config, video_info, analyses = run.config, run.video_info, run.analyses
    template = run.template_selection.template
    resolved_style, resolved_layout = run.resolved_style, run.resolved_layout
    overhangs = None
    if template.reading_line_bottom_inset is not None:
        # Ink below each measured box, as the final bottom safety margin
        # measures it, so a held line is never nudged up afterwards.
        overhangs = [max(0, *(engine.measure_final_visual_bbox(plan, Placement('measure', 0, 0, *size))[3]
                              - size[1] for engine in run.geometry_engines))
                     for plan, size in zip(run.plans, caption_sizes)]
    subject_maps, focus_variants = None, []
    if template.focus_placement and run.input_path is not None:
        subject_maps = _focus_subject_maps(run)
        from magic_hour_subtitles._3_creative.style.template_adaptation import narrower_compositions
        focus_variants = [(variant, [run.placement_engine.measure_dynamic_caption(p) for p in variant])
                          for variant in narrower_compositions(run.plans, template, style=resolved_style,
                                                               layout=resolved_layout, video_info=video_info)]
    run.placement_plans = planner.plan_reading_line(
        run.plans, analyses, caption_sizes,
        safe_area=resolve_platform_safe_area(
            config.platform, video_info.width, video_info.height),
        anchor=template.reading_line_anchor,
        anchor_inset=shadow_padding(resolved_style),
        left=template.reading_line_left,
        **({"face_overlap": template.reading_line_face_overlap}
           if template.reading_line_face_overlap is not None else {}),
        lock_shot=template.hold_position_per_shot,
        bottom_inset=template.reading_line_bottom_inset, bottom_overhangs=overhangs,
        focus=template.focus_placement, subject_maps=subject_maps, focus_variants=focus_variants,
        pinned=template.reading_line_pinned,
        # Landscape face-side templates fall back to the frame-centred line.
        face_column=template.reading_line_face_column and not (
            template.landscape_face_side
            and video_info.width > video_info.height))
    if focus_variants:
        # A shot may have taken a narrower re-wrap to sit clear of its subject.
        run.plans = [placed.caption_plan for placed in run.placement_plans]
    run.planner_type = "reading-line"
    if (template.landscape_face_side
            and (video_info.width > video_info.height or template.portrait_face_side)):
        # Prefer a readable side pocket, retaining safe fallback geometry.
        from magic_hour_subtitles._3_creative.style.template_adaptation import (
            landscape_face_side_planner)
        plan_face_side = landscape_face_side_planner(template)
        reading_plans, reading_placements = list(run.plans), list(run.placement_plans)
        run.plans, run.placement_plans = plan_face_side(
            run.plans, template, style=resolved_style,
            layout=resolved_layout, video_info=video_info, analyses=analyses,
            occupancy_track=run.occupancy_track,
            safe_area=resolve_platform_safe_area(
                config.platform, video_info.width, video_info.height),
            reading_line=run.placement_plans,
            measure=run.placement_engine.measure_dynamic_caption)
        from magic_hour_subtitles._4_layout.resolved_caption_fit import below_readable_floor
        plans, placement_plans = run.plans, run.placement_plans
        safe_placements = None
        for i,(plan,placed) in enumerate(zip(plans,placement_plans)):
            if placed.placement.name.startswith('FACE_') and below_readable_floor(
                    plan, resolved_style, video_info):
                if template.script_word_grammar and safe_placements is None:
                    safe_placements = planner.plan_fixed_face_side(reading_plans, analyses,
                        [run.placement_engine.measure_dynamic_caption(p) for p in reading_plans])
                plans[i] = replace(reading_plans[i],prominence_reasons=(
                    *reading_plans[i].prominence_reasons,'face-side:minimum-font-fallback'))
                placement_plans[i] = replace((safe_placements or reading_placements)[i],caption_plan=plans[i],
                    fallback_reason='face-side-font-below-readable-floor')
        run.planner_type = "template-face-side"
    if template.hold_position_per_shot:
        run.placement_plans = planner.hold_shot_placements(
            run.plans,analyses,run.placement_plans,left_aligned=template.reading_line_left is not None,
            bottom_inset=template.reading_line_bottom_inset, across_cuts=template.hold_position_across_cuts)


def _focus_subject_maps(run: _PipelineRun) -> dict:
    """BiRefNet subject masks at a few analysed frames per shot; {} (reason recorded) when unavailable."""
    from magic_hour_subtitles._1_understanding.subject_saliency import shot_sample_times, subject_masks
    from magic_hour_subtitles._3_creative.placement.placement import FOCUS_GRID
    times = shot_sample_times(run.analyses or (), block_times=[
        (plan.caption.start + plan.caption.end) / 2 for plan in run.plans])
    started = time.perf_counter()
    try:
        # Masks a few times the focus grid's resolution, so the margin is exact.
        maps = subject_masks(run.input_path, times, 4 * FOCUS_GRID)
    except (FileNotFoundError, ValueError, ImportError, RuntimeError) as exc:
        warnings.warn(f"Focus placement without subject masks (detectors only): {exc}", RuntimeWarning)
        run.creative_diagnostics["focus_subjects"] = dict(status="unavailable", reason=str(exc))
        return {}
    run.creative_diagnostics["focus_subjects"] = dict(status="segmented", frames=len(maps),
                                                      seconds=round(time.perf_counter() - started, 2))
    return maps


def _recover_placement_failure(run: _PipelineRun, exc: Exception) -> None:
    """Template-held degraded placement, a fixed-position fallback, or fail closed."""
    config, video_info, template_selection = run.config, run.video_info, run.template_selection
    resolved_style, resolved_layout = run.resolved_style, run.resolved_layout
    plans, placement_engine = run.plans, run.placement_engine
    face_side = _uses_face_side_placement(template_selection, config)
    if face_side and template_selection.template.kinetic_grammar:
        from magic_hour_subtitles._3_creative.style.platform_presets import resolve_platform_safe_area
        # Redline's kinetic grammar refits each block for the lower band from
        # its authored sizes ('redline:lower-center-fit', read by the face-side
        # planner), so it keeps its own held lower-center recovery. Measured
        # on forced failures, the shared recovery below would move its blocks
        # and sizes.
        planner = PlacementPlanner(video_info,resolved_layout,face_side_only=True,font_size=resolved_style.font_size,
            safe_area=resolve_platform_safe_area(config.platform,video_info.width,video_info.height),
            motion_padding=_keyframe_motion_padding(template_selection.template, resolved_style))
        fallback_plans = [replace(p,prominence_reasons=(*p.prominence_reasons,
            'redline:lower-center-fit','redline:degraded:placement-error:'+type(exc).__name__)) for p in plans]
        run.placement_plans = planner.plan(fallback_plans,[],[
            placement_engine.measure_dynamic_caption(p) for p in fallback_plans])
        run.placement_source = 'fallback'
        run.placement_fallback_reason = str(exc)
        _log.warning(f'\nRedline placement degraded; holding lower-center: {exc}')
        held_fallback = True
    elif face_side:
        from magic_hour_subtitles._3_creative.style.platform_presets import resolve_platform_safe_area
        # Face-side recovery: no evidence holds the unchanged
        # composition lower-center, disclosed as degraded.
        # Occupancy evidence (if any) is still checked; faces are
        # not, so the result is never reported as verified.
        planner = PlacementPlanner(video_info,resolved_layout,face_side_only=True,font_size=resolved_style.font_size,
            occupancy_track=run.occupancy_track,
            safe_area=resolve_platform_safe_area(config.platform,video_info.width,video_info.height))
        run.placement_plans = [replace(p,degraded=True,
            fallback_reason='placement-error:'+type(exc).__name__+';unverified:no-face-evidence;'
                            +(p.fallback_reason or ''))
            for p in planner.plan_fixed_face_side(plans,[],[
                placement_engine.measure_dynamic_caption(p) for p in plans])]
        run.placement_source = 'fallback'
        run.placement_fallback_reason = str(exc)
        _log.warning(f'\nFace-side placement degraded; holding lower-center: {exc}')
        held_fallback = True
    else:
        held_fallback = False
    if not held_fallback:
        run.placement_source = "fallback"
        run.placement_fallback_reason = str(exc)
        run.occupancy_track = EMPTY_TRACK
    if not held_fallback and (not run.smart_placement_auto_enabled or config.caption_diagnostics):
        _log.warning(
            "\nSmart placement unavailable; using fixed caption position: "
            f"{exc}"
        )


def _compile_canonical_plan(run: _PipelineRun) -> None:
    """Compile and validate the canonical CreativePlan, then project it to layout inputs."""
    run.creative_plan = None
    analysis_bundle, is_normal_mode = run.analysis_bundle, run.is_normal_mode
    cut_ts = (
        tuple(float(f.timestamp) for f in analysis_bundle.frame_analysis if getattr(f, "scene_cut", False))
        if analysis_bundle and getattr(analysis_bundle, "frame_analysis", None)
        else ()
    )

    is_creative_production = (
        run.style_behavior.is_dynamic
        and not is_normal_mode
    )

    if not (is_creative_production or is_normal_mode):
        return
    creative_diagnostics = run.creative_diagnostics
    try:
        from magic_hour_subtitles._3_creative.planning.creative_plan_compiler import (
            compile_creative_plan,
            creative_plan_to_layout_input,
        )
        from magic_hour_subtitles._3_creative.creative_plan import validate_creative_plan

        creative_plan = compile_creative_plan(
            run.plans,
            run.video_info,
            context=_make_creative_context(run),
            style=run.resolved_style,
            layout=run.resolved_layout,
            category=run.semantic_category,
            creative_profile=run.creative_profile,
            visual_style=run.visual_style_plan,
            bible=run.bible,
            treatment_plans=run.treatments if run.treatments else None,
            placement_plans=run.placement_plans if run.placement_plans else None,
            placement_engine=run.placement_source,
            cut_timestamps=cut_ts,
            is_creative_engine=True,
            is_normal_mode=is_normal_mode,
            prosody_active=run.prosody_active,
            word_prominence=run.word_prominence if run.word_prominence else None,
            video_name=Path(run.input_path).name,
            diagnostics=creative_diagnostics,
            template=run.template_selection.template if run.template_selection is not None else None,
        )
        run.creative_plan = creative_plan

        # Canonical validation gate: invalid plan cannot enter Layer 4 layout
        validation_errors = validate_creative_plan(creative_plan) if run.plans else []
        if validation_errors:
            raise ValueError(f"Canonical CreativePlan failed validation: {'; '.join(validation_errors)}")

        # Project canonical Layer 3 decisions to runtime Layer 4 layout inputs
        projected_plans, projected_placements, projected_style = creative_plan_to_layout_input(
            creative_plan, run.plans, run.resolved_style
        )
        run.plans, run.resolved_style = projected_plans, projected_style
        if projected_placements:
            run.placement_plans = projected_placements

        creative_diagnostics.update(
            creative_plan_schema=creative_plan.schema_version,
            creative_plan_id=creative_plan.plan_id,
            compiler_used=True,
            compiler_status="ok",
            placement_engine=creative_plan.provenance.placement_engine,
            plan_degraded=creative_plan.degradation.is_degraded,
            degraded_subsystems=[asdict(s) for s in creative_plan.degradation.subsystems],
            fallback_reasons=[s.reason for s in creative_plan.degradation.subsystems if s.reason],
        )
    except Exception as exc:
        creative_diagnostics.update(
            compiler_used=True,
            compiler_status="failed",
            compiler_failed=True,
            fallback_path="legacy_recovery",
            compiler_error=f"{type(exc).__name__}: {exc}",
            fallback_reasons=[str(exc)],
        )
        if run.config.caption_diagnostics:
            _log.info(f"\n[CANONICAL COMPILER FAILURE] {type(exc).__name__}: {exc}")
        raise


def _defers_width_fit(run: _PipelineRun) -> bool:
    """Whether the template's keyword cards fit over-wide caption words later (Overdrive)."""
    card = run.template_selection.template.background_card if run.template_selection is not None else None
    return bool(card and card.fit_caption_width)


def _build_dynamic_states(run: _PipelineRun) -> None:
    """Lay out subtitle states, re-animated on the overlay clock for keyframe templates."""
    engine, video_info, template_selection = run.engine, run.video_info, run.template_selection
    resolved_style, placement_plans = run.resolved_style, run.placement_plans
    style_changed = (not run.is_normal_mode) and ((resolved_style != engine.style) or run.visual_style_updated)
    if style_changed:
        state_engine = LayoutEngine(
            video_info,
            resolved_style,
            run.resolved_layout,
            composition_policy=engine.composition_policy,
            resolved_lines=engine.resolved_lines,
            resolved_word_styles=engine.resolved_word_styles,
            deferred_width_fit=engine.deferred_width_fit,
        )
    else:
        state_engine = engine

    if placement_plans:
        states = state_engine.build_dynamic_states(run.plans, placement_plans)
    else:
        states = state_engine.build_dynamic_states(run.plans)
    if template_selection is not None and template_selection.template.keyframe_motion:
        # Re-animate the layout's geometry and onsets on the overlay clock
        # before contrast/readability approval evaluates the states.
        from magic_hour_subtitles._4_layout.keyframe_sampling import animate_caption_states
        from magic_hour_subtitles._5_render.compositor import overlay_frame_clock
        states, run.creative_diagnostics["keyframe_motion"] = animate_caption_states(
            states, run.plans, template_selection.template.keyframe_motion,
            rate=overlay_frame_clock(video_info, resolved_style, frame_exact_output=True,
                                     exact_source_rate=True),
            video_duration=video_info.duration, font_size=resolved_style.font_size,
            frame_width=video_info.width,
            # mirror_entrance_beside_face: a block right of the face slides in from
            # the right edge, so the entrance never crosses the speaker.
            mirrored=[p.placement.name == "FACE_RIGHT" for p in placement_plans]
            if template_selection.template.mirror_entrance_beside_face and placement_plans else (),
            # Portrait: platform UI overlays the frame edges, so a slide
            # stops at the safe area instead of passing under the buttons.
            travel_rooms=_portrait_travel_rooms(placement_plans, video_info, run.config.platform))
    run.states = states


def _approve_state_contrast(run: _PipelineRun) -> None:
    """Contrast safety per state against the measured background."""
    resolved_style, visual_style_plan = run.resolved_style, run.visual_style_plan
    states, plans, placement_plans = run.states, run.plans, run.placement_plans
    contrast_records: list[dict] = []
    # Bright-background support assumes normal light text; Difference
    # contrast is evaluated per pixel by the local readability pass below.
    if visual_style_plan is not None and resolved_style.text_blend_mode == "normal":
        contrast_adapter = ContrastSafetyAdapter(
            visual_style_plan,
            analysis_bundle=run.analysis_bundle,
            analyses=run.analyses,
            video_size=(run.video_info.width, run.video_info.height),
        )
        if states:
            new_states = []
            for state in states:
                matching_plan = None
                if placement_plans:
                    for p_plan in placement_plans:
                        if (
                            hasattr(p_plan, "caption_plan")
                            and hasattr(getattr(p_plan, "caption_plan", None), "caption")
                            and p_plan.caption_plan.caption.start - 0.05 <= state.start <= p_plan.caption_plan.caption.end + 0.05
                        ):
                            matching_plan = p_plan
                            break
                if matching_plan is not None and hasattr(matching_plan, "placement"):
                    rect = (
                        int(matching_plan.placement.x),
                        int(matching_plan.placement.y),
                        int(matching_plan.placement.width),
                        int(matching_plan.placement.height),
                    )
                elif state.rendered_words:
                    min_x = min(w.x for w in state.rendered_words)
                    min_y = min(w.y for w in state.rendered_words)
                    matching_cap_plan = next(
                        (
                            p for p in plans
                            if getattr(p, "caption", None) is not None
                            and p.caption.start - 0.05 <= state.start <= p.caption.end + 0.05
                        ),
                        None,
                    )
                    if matching_cap_plan is not None:
                        w, h = run.engine.measure_dynamic_caption(matching_cap_plan)
                    else:
                        font_sz = getattr(resolved_style, "font_size", 40)
                        w = max(100, font_sz * 5)
                        h = max(40, font_sz * 2)
                    rect = (int(min_x), int(min_y), int(w), int(h))
                else:
                    rect = None

                if rect is not None:
                    geo = CaptionGeometryContext(
                        rectangle=rect,
                        start_time=state.start,
                        end_time=state.end,
                    )
                    resolved_cap_style = contrast_adapter.resolve_caption_style(resolved_style, geo)
                    contrast_records.append({
                        "state_index": len(new_states),
                        "start_time": round(state.start, 3),
                        "end_time": round(state.end, 3),
                        "tier": resolved_cap_style.adaptation_tier,
                        "bg_luma": resolved_cap_style.measured_background_luma,
                        "bg_var": resolved_cap_style.measured_background_variance,
                        "wcag_ratio": resolved_cap_style.wcag_contrast_ratio,
                        "provenance": resolved_cap_style.provenance,
                    })
                    if resolved_cap_style.adaptation_tier > 0:
                        adapted_style = contrast_adapter.adapt_caption_style(resolved_style, geo)
                        new_states.append(replace(state, visual_style=adapted_style))
                    else:
                        new_states.append(state)
                else:
                    new_states.append(state)
            run.states = new_states
    run.creative_diagnostics["contrast_adaptations"] = contrast_records


def _apply_cut_and_readability_safety(run: _PipelineRun) -> None:
    """Trim tails at scene cuts, then local and per-block readability support."""
    config, style_behavior, analyses = run.config, run.style_behavior, run.analyses
    resolved_style, visual_style_plan = run.resolved_style, run.visual_style_plan
    plans, template_selection = run.plans, run.template_selection
    if style_behavior.is_dynamic and analyses:
        # Trim at the cut frame's exact time: rounded up even by .5 ms, the
        # frame-clock ceiling would keep the old text on the new shot's first frame.
        exact_cuts = sorted({float(f.timestamp) for f in analyses if getattr(f, "scene_cut", False)})
        cut_timestamps = sorted({round(t, 3) for t in exact_cuts})
        _trim_records = []
        if exact_cuts:
            run.states, _trim_records = trim_post_speech_tails_at_cuts(
                run.states, plans, exact_cuts, speech_tolerance=1 / run.video_info.fps)
            if config.caption_diagnostics and _trim_records:
                _log.info(f"\nCUT TAIL TRIM: {len(_trim_records)} state(s) trimmed at cut boundaries")
        run.creative_diagnostics["cut_tail_trimming"] = {
            "source": "frame_analysis", "cut_timestamps": cut_timestamps,
            "trim_records": _trim_records,
        }

    accent_records = run.creative_diagnostics.get("scene_accent")
    if (style_behavior.is_dynamic and analyses and accent_records and template_selection is not None
            and template_selection.template.scene_accent_shot_colors and len(accent_records) == len(run.plans)
            and not template_selection.template.karaoke_pill):
        # The accent was chosen over a fixed caption band; re-check it where
        # the words actually landed and recolor only accent words.
        from bisect import bisect_right
        from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
        from magic_hour_subtitles._3_creative.palette.scene_accent import finalize_accents_at_text
        starts = [plan.caption.start for plan in run.plans]
        block_of = [bisect_right(starts, state.start + 1e-6) - 1 if starts else None for state in run.states]
        regions = [[measure_rendered_word_bounds(state.visual_style or resolved_style, word)
                    for word in state.rendered_words] for state in run.states]
        run.states, run.creative_diagnostics["scene_accent"] = finalize_accents_at_text(
            run.states, regions, analyses, run.video_info, block_of, accent_records,
            template_selection.template.preset.hero_color)
    if (style_behavior.is_dynamic and analyses and template_selection is not None
            and template_selection.template.text_blend_mode == "difference"):
        # One fill for the whole video: difference silver, or translucent white.
        from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
        from magic_hour_subtitles._3_creative.style.readability import resolve_difference_video_fill
        regions = [[measure_rendered_word_bounds(state.visual_style or resolved_style, word)
                    for word in state.rendered_words] for state in run.states]
        run.states, run.creative_diagnostics["difference_contrast"] = resolve_difference_video_fill(
            run.states, resolved_style, run.video_info, analyses, regions)
    if style_behavior.is_dynamic and visual_style_plan is not None and analyses:
        from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
        from magic_hour_subtitles._3_creative.style.readability import apply_local_readability_support
        regions = [[measure_rendered_word_bounds(state.visual_style or resolved_style, word)
                    for word in state.rendered_words] for state in run.states]
        run.states, readability_records = apply_local_readability_support(
            run.states, resolved_style, run.video_info, analyses, regions,
            visual_style_plan.contrast_policy,
        )
        run.creative_diagnostics["local_readability"] = readability_records
        if template_selection is not None and template_selection.template.bright_backdrop_shadow:
            from bisect import bisect_right
            from magic_hour_subtitles._3_creative.style.readability import apply_bright_backdrop_shadow
            starts = [plan.caption.start for plan in run.plans]
            block_of = [bisect_right(starts, state.start + 1e-6) - 1 if starts else None for state in run.states]
            regions = [[measure_rendered_word_bounds(state.visual_style or resolved_style, word)
                        for word in state.rendered_words] for state in run.states]
            run.states, backdrop_records = apply_bright_backdrop_shadow(
                run.states, resolved_style, run.video_info, analyses, regions, block_of)
            run.creative_diagnostics["backdrop_shadow"] = backdrop_records
    if (template_selection is not None and template_selection.template.block_readability
            and visual_style_plan is not None):
        # Contrast tiers and local readability decide support per reveal
        # state; resolve one treatment per caption block so it cannot flicker.
        from magic_hour_subtitles._3_creative.style.readability import unify_block_readability_support
        states = run.states
        starts = [plan.caption.start for plan in plans] + [float("inf")]
        blocks = [[i for i, state in enumerate(states) if starts[b] <= state.start < starts[b + 1]]
                  for b in range(len(plans))]
        run.states, run.creative_diagnostics["block_readability"] = unify_block_readability_support(
            states, resolved_style, blocks)


def _plan_occlusion(run: _PipelineRun) -> None:
    config, analyses, placement_plans = run.config, run.analyses, run.placement_plans
    if not (config.behind_subject and analyses and placement_plans):
        return
    try:
        representative_states = _representative_caption_states(
            run.plans,
            run.states,
        )
        run.occlusion_decisions = OcclusionPlanner(
            run.video_info,
            run.resolved_style,
            analyses,
            min_overlap=config.behind_subject_min_overlap,
            max_occlusion=config.behind_subject_max_occlusion,
        ).plan(placement_plans, representative_states)
        if run.template_selection is not None and run.template_selection.template.behind_subject_hero_only:
            from magic_hour_subtitles._3_creative.placement.occlusion_policy import gate_hero_only_occlusion
            run.occlusion_decisions = gate_hero_only_occlusion(run.occlusion_decisions, analyses)
    except Exception as exc:
        _log.info(
            "\nBehind-subject decisions unavailable; "
            f"using normal captions: {exc}"
        )


def _apply_keyword_cards(run: _PipelineRun) -> None:
    """Replace the caption layer with the template's background cards."""
    from magic_hour_subtitles._3_creative.style.keyword_card_treatments import plan_keyword_cards
    card = run.template_selection.template.background_card
    beats = _music_beats(run) if card.headlines and card.headlines.beat_scoring else ()
    run.states, run.keyword_card_compositor, records = plan_keyword_cards(
        run.states, run.plans, run.video_info, run.analyses or [], run.resolved_style, card, beats)
    run.creative_diagnostics["keyword_cards"] = records
    if not card.opening_fade:
        run.resolved_style = replace(run.resolved_style, opening_fade_duration_ms=0)


def _apply_bright_backdrop_halo(run: _PipelineRun) -> None:
    """Soft halo behind white words over bright footage, once every word has its final place."""
    if not run.analyses:
        return
    from magic_hour_subtitles._3_creative.style.readability import apply_bright_backdrop_halo
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_word_bounds
    # Bounds leave a word's transform out: a lock-up's words are judged where they rest.
    regions = [[measure_rendered_word_bounds(state.visual_style or run.resolved_style, word)
                for word in state.rendered_words] for state in run.states]
    layered = tuple((block["start"], block["end"]) for block in run.keyword_card_compositor.get("headline_blocks", ())
                    if block.get("layered_words"))
    run.states, run.creative_diagnostics["backdrop_shadow"] = apply_bright_backdrop_halo(
        run.states, run.resolved_style, run.video_info, run.analyses, regions, layered)


def _music_beats(run: _PipelineRun) -> tuple[float, ...]:
    """Strong bass hits where the music has a steady beat, on the video timeline;
    () without music. Computed once per run and kept on it for any consumer."""
    if run.music_beat_times is None:
        from magic_hour_subtitles._2_speech.prosody import audio_time_offset, music_beats
        beats: tuple[float, ...] = ()
        # A video without an audio stream has no music; decoding it would raise.
        if run.audio_source is not None and not lacks_audio_stream(run.audio_source):
            try:
                offset = audio_time_offset(run.audio_source)
                beats = tuple(round(t + offset, 3) for t in music_beats(run.mono_audio()))
            except (OSError, StopIteration, ValueError) as exc:
                warnings.warn(f"Music beats unavailable; continuing without them: {exc}", RuntimeWarning)
        run.music_beat_times = beats
        run.creative_diagnostics["music_beats"] = dict(count=len(beats))
    return run.music_beat_times


def _print_layout_diagnostics(run: _PipelineRun) -> None:
    plans, placement_plans = run.plans, run.placement_plans
    _print_dynamic_stage_diagnostics(
        run.words,
        run.captions,
        plans,
        run.states,
        run.video_info,
        run.resolved_style,
        run.resolved_layout,
    )
    _print_caption_diagnostics(plans)
    if run.vision_summary is not None:
        device, frame_count, elapsed = run.vision_summary
        _log.info(
            f"\nVISION: device={device}, analyzed_frames={frame_count}, "
            f"analyzed_masks={frame_count}, elapsed={elapsed:.2f}s"
        )
        _log.info(f"PLANNER: type={run.planner_type}")
        _print_placement_diagnostics(placement_plans)
    _print_per_plan_diagnostics(
        plans,
        placement_plans,
        run.engine,
        run.video_info,
        effective_category=run.semantic_category.value if run.semantic_category is not None else None,
        planner_type=run.planner_type,
        composition_policy=run.composition_policy.composition.value if run.composition_policy is not None else None,
    )
    if run.config.behind_subject:
        _print_occlusion_diagnostics(
            plans,
            placement_plans,
            run.occlusion_decisions,
        )


def _resolve_animation_policy(run: _PipelineRun) -> None:
    style_behavior = run.style_behavior
    if run.caption_style_preset is not None:
        run.animation_policy = run.caption_style_preset.animation_policy.value
    elif style_behavior.is_dynamic:
        run.animation_policy = "v3-base" + (
            f"/{run.behavior_policy.motion_intensity.value}"
            if run.behavior_policy is not None else ""
        )
    elif run.semantic_category is not None:
        run.animation_policy = renderer_mode_identifier(style_behavior.mode)


def _print_resolution_summary(run: _PipelineRun) -> None:
    """Print the placement-preference and auto-style resolution traces."""
    config, style_behavior = run.config, run.style_behavior
    resolved_style, resolved_layout = run.resolved_style, run.resolved_layout
    profile, composition_policy = run.profile, run.composition_policy
    semantic_category, typography_selection = run.semantic_category, run.typography_selection
    creative_diagnostics = run.creative_diagnostics
    if config.caption_diagnostics and run.placement_preference is not None:
        chosen_regions = tuple(dict.fromkeys(
            plan.placement.name for plan in run.placement_plans
        ))
        chosen = ",".join(chosen_regions) if chosen_regions else resolved_layout.position
        retained = any(plan.anchor_retained for plan in run.placement_plans)
        _log.info(
            "\nPLACEMENT PREFERENCE: "
            f"source={run.placement_source}, "
            f"preferred={','.join(run.placement_preference.preferred_regions)}, "
            f"chosen={chosen}, retained_previous={'yes' if retained else 'no'}, "
            f"auto_smart={'yes' if run.smart_placement_auto_enabled else 'no'}, "
            f"fallback_reason={run.placement_fallback_reason or 'none'}"
        )

    if not config.auto_classify_content:
        return
    animation_policy = run.animation_policy
    transcript_prediction, visual_prediction = run.transcript_prediction, run.visual_prediction
    _log.info("\n## AUTO STYLE")
    if transcript_prediction is None:
        _log.info("Transcript prediction: skipped (manual category override)")
        _log.info("Transcript confidence: n/a")
        _log.info("Visual prediction: skipped (manual category override)")
        _log.info("Visual confidence: n/a")
    else:
        _log.info(f"Transcript prediction: {transcript_prediction.genre.value}")
        _log.info(f"Transcript confidence: {transcript_prediction.confidence:.3f}")
        _log.info(f"Visual prediction: {visual_prediction.genre.value}")
        _log.info(f"Visual confidence: {visual_prediction.confidence:.3f}")
    final_confidence = (
        f"{run.content_classification.confidence:.3f}"
        if run.content_classification is not None else "manual"
    )
    _log.info(f"Semantic category: {(semantic_category or ContentCategory.OTHER).value}")
    if run.content_style_profile is not None:
        _log.info(f"Presentation: {run.content_style_profile.presentation_format.value}")
    _log.info(f"Layout category: {(run.layout_category or ContentCategory.OTHER).value}")
    if run.podcast_format is not None:
        _log.info(f"Podcast format: {run.podcast_format.value} ({run.podcast_format_source})")
    _log.info(f"Final confidence: {final_confidence}")
    if typography_selection is not None:
        _log.info(
            f"Style family: "
            f"{profile.style_family.value if profile else typography_selection['style_family']}"
        )
        _log.info(f"Style profile: {creative_diagnostics.get('selected') if creative_diagnostics['active'] else typography_selection['font_profile']}")
        _log.info(f"Normal font: {resolved_style.font_path}")
        _log.info(f"Hero font: {resolved_style.editorial_font_path}")
    _log.info(
        f"Composition: "
        f"{composition_policy.composition.value if composition_policy else 'default'}"
    )
    _log.info(
        f"Placement: {profile.placement_policy.value if profile else 'legacy'} "
        f"({'smart' if config.smart_placement else resolved_layout.position})"
    )
    _log.info(f"Animation policy: {animation_policy or 'legacy'}")
    _log.info(f"Renderer: {renderer_mode_identifier(style_behavior.mode)}")
    plan_status = "deterministic"
    cat_name = (semantic_category or ContentCategory.OTHER).value if semantic_category else "none"
    style_name = profile.style_family.value if profile else "default"
    comp_name = composition_policy.composition.value if composition_policy else "default"
    place_name = "smart" if config.smart_placement else resolved_layout.position
    anim_name = animation_policy or "legacy"
    rend_name = renderer_mode_identifier(style_behavior.mode)
    norm_font = Path(resolved_style.font_path).stem if resolved_style.font_path else "default"
    hero_font = Path(resolved_style.editorial_font_path).stem if resolved_style.editorial_font_path else norm_font
    _log.info(
        f"\nPIPELINE RESOLUTION TRACE:\n"
        f"  Category [{cat_name}] -> Style [{style_name}] -> Creative [{plan_status}] "
        f"-> Fonts [{norm_font} / {hero_font}] "
        f"-> Composition [{comp_name}] -> Placement [{place_name}] -> Animation [{anim_name}] -> Renderer [{rend_name}]"
    )


# ----------------------------------------------------------------------
# Sealing and compose
# ----------------------------------------------------------------------

def _seal_creative_plan(run: _PipelineRun) -> None:
    """Seal approved states and compositor settings into the replayable CreativePlan."""
    if not run.style_behavior.is_dynamic:
        return
    from magic_hour_subtitles._3_creative.creative_plan_io import save_creative_plan
    from magic_hour_subtitles._3_creative.planning.creative_plan_compiler import compile_creative_plan
    config, template_selection = run.config, run.template_selection
    creative_diagnostics = run.creative_diagnostics
    if run.creative_plan is None:
        run.creative_plan = compile_creative_plan(
            run.plans, run.video_info, style=run.resolved_style, layout=run.resolved_layout,
            visual_style=run.visual_style_plan, placement_plans=run.placement_plans,
            is_normal_mode=run.is_normal_mode, video_name=run.input_path.name,
            template=template_selection.template if template_selection is not None else None)
    compositor_settings = {}
    if config.behind_subject:
        # Persist only compositor-consumed masks/decisions, not inference evidence.
        compositor_settings = dict(
            behind_subject=True,
            frame_analyses=[replace(frame, clutter_map=None, motion_map=None,
                gray_map=None, text_blocks=None, lit_box=None, chroma=None, face_map=None, face_boxes=(),
                product_map=None, product_boxes=()) for frame in run.analyses],
            occlusion_decisions=run.occlusion_decisions,
            mask_dilate=config.behind_subject_mask_dilate,
            mask_blur=config.behind_subject_mask_blur,
            occlusion_diagnostics=config.caption_diagnostics)
    if run.keyword_card_compositor:
        compositor_settings = {**compositor_settings, **run.keyword_card_compositor}
    if template_selection is not None and template_selection.template.keyframe_motion:
        # Saved with the plan, so replay exports on the same exact clock.
        compositor_settings = {**compositor_settings, "frame_exact_output": True, "exact_source_rate": True}
    if run.style_behavior.progressive_reveal:
        compositor_settings = {**compositor_settings, "causal_word_reveal": True}
    exact_template = template_selection is not None and template_selection.template.frame_exact_export
    # Behind-subject compositing has an exact clock only with headline blocks.
    if ((run.style_behavior.progressive_reveal or exact_template)
            and (compositor_settings.get("headline_blocks")
                 or not compositor_settings.get("behind_subject"))):
        # Composite on the exact export clock (sealed for replay); fractional
        # sources otherwise show each frame a composite ~1.5 frames old, and
        # 24/25 FPS sources are filled to 30 with repeated frames.
        compositor_settings = {**compositor_settings, "frame_exact_output": True, "exact_source_rate": True}
    from magic_hour_subtitles._3_creative.planning.creative_plan_compiler import finalize_creative_plan
    run.creative_plan = finalize_creative_plan(run.creative_plan,
        states=run.states, plans=run.plans, style=run.resolved_style, layout=run.resolved_layout,
        video_info=run.video_info, source_video=run.input_path, composition=run.composition_policy,
        safety={key: creative_diagnostics[key] for key in
            ("contrast_adaptations", "local_readability", "block_readability", "cut_tail_trimming",
             "keyword_cards", "backdrop_shadow", "scene_accent",
             "speaker_voices", "characters")
            if key in creative_diagnostics}, compositor=compositor_settings, visual_style=run.visual_style_plan,
        speech_provenance=creative_diagnostics.get("speech"))
    run.states = list(run.creative_plan.approved_states)
    plan_path = run.output_path.with_suffix(".creative-plan.json")
    save_creative_plan(run.creative_plan, plan_path)
    creative_diagnostics["execution_plan_path"] = str(plan_path)
    creative_diagnostics["execution_plan_approved"] = True


def _check_final_captions(run: _PipelineRun) -> None:
    """Quality gate on the sealed plan: reported, never blocking (check_final_captions)."""
    plan = run.creative_plan
    if plan is None or not run.style_behavior.is_dynamic:
        return
    from magic_hour_subtitles._4_layout.layout import check_final_captions
    run.final_checks = check_final_captions(plan.approved_states, plan.captions,
                                            plan.execution_video_info, plan.execution_style,
                                            plan.execution_compositor.get("headline_blocks"))
    if any(run.final_checks.values()):
        _log.warning("Quality gate: captions outside the frame at %s; spoken words never shown: %s; "
                     "words the font cannot draw: %s",
                     run.final_checks["outside_frame"] or "none", run.final_checks["unshown_words"] or "none",
                     run.final_checks["undrawable_words"] or "none")


def _compose_output(run: _PipelineRun) -> None:
    """Render through the sealed plan when one exists, else compose states directly."""
    config, creative_plan = run.config, run.creative_plan
    input_path, output_path, video_info = run.input_path, run.output_path, run.video_info
    if creative_plan is not None and creative_plan.approved_states is not None:
        from magic_hour_subtitles._3_creative.creative_plan_replay import compose_creative_plan
        compose_creative_plan(creative_plan, input_path, output_path, video_info,
                              progress_callback=run.progress_callback, compose_fn=compose)
        return
    compose_kwargs = dict(
        source_video=input_path,
        output_path=output_path,
        states=run.states,
        video_info=video_info,
        style=run.resolved_style,
        progress_callback=run.progress_callback,
    )
    if run.style_behavior.progressive_reveal and not config.behind_subject:
        compose_kwargs["frame_exact_output"] = True
        compose_kwargs["exact_source_rate"] = True
        compose_kwargs["causal_word_reveal"] = True
    if config.behind_subject:
        compose_kwargs.update({
            "behind_subject": True,
            "frame_analyses": run.analyses,
            "occlusion_decisions": run.occlusion_decisions,
            "mask_dilate": config.behind_subject_mask_dilate,
            "mask_blur": config.behind_subject_mask_blur,
            "occlusion_diagnostics": config.caption_diagnostics,
        })
    compose(**compose_kwargs)


# ----------------------------------------------------------------------
# Artifacts and diagnostics
# ----------------------------------------------------------------------

def _write_artifacts(run: _PipelineRun, diagnostics_callback: DiagnosticsCallback | None) -> None:
    """Write the optional SRT and report occupancy and pipeline diagnostics."""
    config = run.config
    if config.caption_diagnostics:
        _log.info(
            f"\nTOTAL PROCESSING TIME: "
            f"{time.perf_counter() - run.pipeline_started:.2f}s"
        )

    if config.export_srt:
        _export_srt(run.words, run.output_path.with_suffix(".srt"), captions=run.captions if run.plans else None)

    occupancy_diagnostics = _occupancy_diagnostics(run)
    run.creative_diagnostics["occupancy"] = occupancy_diagnostics
    run.creative_diagnostics["analysis_cache"] = run.analysis_cache_diagnostics

    if config.caption_diagnostics and occupancy_diagnostics["region_count"] > 0:
        _log.info(
            f"\nOCCUPANCY: schema={occupancy_diagnostics['schema_version']}, "
            f"regions={occupancy_diagnostics['region_count']} "
            f"(forbidden={occupancy_diagnostics['forbidden_region_count']}, "
            f"costly={occupancy_diagnostics['costly_region_count']}), "
            f"affected_captions={occupancy_diagnostics['affected_caption_count']}, "
            f"hard_excluded={occupancy_diagnostics['hard_excluded_candidate_count']}, "
            f"normal_escapes={occupancy_diagnostics['normal_mode_escape_count']}, "
            f"degraded={occupancy_diagnostics['degraded_fallback_count']}"
        )

    if diagnostics_callback is not None:
        diagnostics_callback(_pipeline_diagnostics(run, occupancy_diagnostics))


def _occupancy_diagnostics(run: _PipelineRun) -> dict:
    """Structured occupancy diagnostics for the final placements."""
    occupancy_track, placement_plans = run.occupancy_track, run.placement_plans
    registry_detector_ids = (
        [detector_id for detector_id, _version in run.analysis_bundle.occupancy_detectors]
        if run.analysis_bundle is not None
        else sorted({r.detector_id for r in occupancy_track.regions})
    )

    affected_caption_count = sum(
        1 for p in placement_plans if getattr(p, "occupancy_affected", False)
    )
    hard_excluded_candidate_count = sum(
        len(getattr(p, "occupancy_hard_excluded_candidates", ()))
        for p in placement_plans
    )
    degraded_fallback_count = sum(
        1 for p in placement_plans if getattr(p, "degraded", False)
    )
    normal_mode_escape_count = sum(
        1
        for p in placement_plans
        if getattr(p, "fallback_reason", None) == "normal_mode_forbidden_escape"
        or getattr(p, "change_reason", None) == "normal_mode_forbidden_escape"
    )

    analysis_cache_diagnostics = run.analysis_cache_diagnostics
    return {
        "schema_version": occupancy_track.schema_version,
        "detector_ids": registry_detector_ids,
        "available": bool(registry_detector_ids),
        "degraded": run.occupancy_error is not None,
        "error": run.occupancy_error,
        "detector_failures": [
            {"detector_id": detector_id, "error": error}
            for detector_id, error in run.occupancy_failures
        ],
        "region_count": len(occupancy_track.regions),
        "forbidden_region_count": sum(1 for r in occupancy_track.regions if r.cls == OccupancyClass.FORBIDDEN),
        "costly_region_count": sum(1 for r in occupancy_track.regions if r.cls == OccupancyClass.COSTLY),
        "regions": [
            {
                "kind": r.kind,
                "class": r.cls.name,
                "confidence": round(r.confidence, 4),
                "t_start": round(r.t_start, 3),
                "t_end": round(r.t_end, 3),
                "rect": tuple(round(coord, 4) for coord in r.rect),
                "detector_id": r.detector_id,
            }
            for r in occupancy_track.regions
        ],
        "affected_caption_count": affected_caption_count,
        "hard_excluded_candidate_count": hard_excluded_candidate_count,
        "degraded_fallback_count": degraded_fallback_count,
        "normal_mode_escape_count": normal_mode_escape_count,
        "vision_analysis_seconds": round(run.vision_analysis_seconds, 4),
        "vision_compute_seconds": round(run.vision_analysis_seconds, 4),
        "analysis_cache_load_seconds": round(
            float(analysis_cache_diagnostics.get("load_seconds", 0.0)), 4
        ),
        "analysis_cache_write_seconds": round(
            float(analysis_cache_diagnostics.get("write_seconds", 0.0)), 4
        ),
        "occupancy_detection_seconds": round(run.occupancy_detection_seconds, 4),
        "vision_cache_hit": run.vision_cache_hit,
    }


def _pipeline_diagnostics(run: _PipelineRun, occupancy_diagnostics: dict) -> PipelineDiagnostics:
    video_info, creative_diagnostics = run.video_info, run.creative_diagnostics
    profile, composition_policy = run.profile, run.composition_policy
    creative_diagnostics["planner_type"] = run.planner_type if run.plans else "fixed"
    creative_diagnostics["placements"] = []
    for placed in run.placement_plans:
        bbox = run.engine.measure_final_visual_bbox(
            placed.caption_plan, placed.placement, contain=True)
        if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
            left, top, right, bottom = bbox
        else:
            left = top = right = bottom = 0
        creative_diagnostics["placements"].append({
            "text": placed.caption_plan.caption.text,
            "anchor": placed.placement.name,
            "base_xy": (placed.placement.x, placed.placement.y),
            "visual_bbox": (left, top, right, bottom),
            "frame_margins": (left, top, video_info.width - right, video_info.height - bottom),
        })
    return PipelineDiagnostics(
        video_info=video_info,
        words=tuple(run.words),
        caption_plans=tuple(run.plans),
        placement_plans=tuple(run.placement_plans),
        occlusion_decisions=tuple(run.occlusion_decisions),
        resolved_style=run.resolved_style,
        resolved_layout=run.resolved_layout,
        creative_diagnostics=creative_diagnostics,
        subtitle_states=tuple(run.states),
        processing_seconds=time.perf_counter() - run.pipeline_started,
        style_profile=profile,
        caption_behavior_policy=run.behavior_policy,
        content_category_source=run.content_category_source,
        content_format_source=run.content_format_source,
        semantic_category=run.semantic_category,
        layout_category=run.layout_category,
        behavior_policy_source=run.behavior_policy_source,
        placement_source=run.placement_source,
        preferred_placement_regions=(
            run.placement_preference.preferred_regions
            if run.placement_preference is not None
            else ()
        ),
        smart_placement_auto_enabled=run.smart_placement_auto_enabled,
        placement_fallback_reason=run.placement_fallback_reason,
        content_classification=run.content_classification,
        content_style_profile=run.content_style_profile,
        transcript_classification=run.transcript_prediction,
        visual_classification=run.visual_prediction,
        typography_selection=run.typography_selection,
        caption_style_preset=(
            run.caption_style_preset.name.value
            if run.caption_style_preset is not None else None
        ),
        caption_style_preset_source=run.caption_style_preset_source,
        composition_policy=(
            composition_policy.composition.value
            if composition_policy is not None else None
        ),
        placement_policy=(
            profile.placement_policy.value if profile is not None else None
        ),
        animation_policy=run.animation_policy,
        renderer_mode=renderer_mode_identifier(run.style_behavior.mode),
        podcast_format=run.podcast_format,
        podcast_format_source=run.podcast_format_source,
        occupancy=occupancy_diagnostics,
        occupancy_track=run.occupancy_track,
        analysis_cache=run.analysis_cache_diagnostics,
        analysis_bundle=run.analysis_bundle,
        speech_plan=run.speech_plan,
        speech_cache_hit=run.speech_cache_hit,
        final_checks=run.final_checks,
        creative_context=run.creative_context,
        creative_plan=run.creative_plan,
    )
