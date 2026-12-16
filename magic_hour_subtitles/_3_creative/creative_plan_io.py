"""Canonical serialization, deserialization, and asset resolution for CreativePlan.

Phase 2E Stage 4: Makes CreativePlan a durable, portable, deterministic production artifact.

Design invariants:
- Does NOT serialize machine-local font paths; uses portable FONT_REGISTRY keys instead.
- Does NOT serialize runtime Layer 2 objects (CaptionPlan, Caption, Word) embedded in
  PlacementPlan.caption_plan; reconstructs a minimal stub on deserialization.
- Does NOT serialize runtime CaptionTreatmentPlan.motion_factors (resolved motion is
  already fully captured in MotionStylePlan).
- Round-trip: save → load → validate produces a plan execution-equivalent to the original.
- Canonical JSON is deterministic: stable key order, UTF-8, no wall-clock state, no random IDs.
- Schema version gate: unknown future schemas fail clearly before any field access.

Separation of concerns:
    contract       → creative_plan.py (CreativePlan dataclasses, validate_creative_plan)
    serialization  → this module (to_dict, from_dict, save, load, fingerprint)
    asset resolution → this module (resolve_creative_plan_assets)
    replay         → creative_plan_compiler.py (creative_plan_to_layout_input, unchanged)
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from magic_hour_subtitles._3_creative.creative_plan import (
    CREATIVE_PLAN_SCHEMA_VERSION,
    CreativeCaption,
    CreativePlan,
    CreativePlanDegradation,
    CreativePlanProvenance,
    CreativeTypographyPlan,
    SubsystemDegradation,
    validate_creative_plan,
)
from magic_hour_subtitles._3_creative.motion.motion_sequence_plan import (
    MotionSequencePlan,
    MotionTransition,
)
from magic_hour_subtitles._3_creative.motion.motion_style_plan import MotionProvenance, MotionStylePlan
from magic_hour_subtitles._3_creative.planning.caption_treatment_director import (
    AnimationProfileId,
    CaptionIntent,
    CaptionTreatmentPlan,
    ColorRole,
    EffectProfileId,
    TypographyRole,
    VideoStyleBible,
)
from magic_hour_subtitles._4_layout.caption_composition import CaptionComposition
from magic_hour_subtitles._3_creative.style.visual_style_plan import (
    BackingSpecification,
    ColorPalette,
    ContrastPolicy,
    EdgeTreatmentSpecification,
    EmphasisAppearancePolicy,
    ShadowSpecification,
    VisualStylePlan,
    VisualStyleProvenance,
)
from magic_hour_subtitles.core.contracts import ContentCategory
from magic_hour_subtitles.core.models import (
    Caption,
    CaptionPlan,
    CaptionStyle,
    Placement,
    PlacementPlan,
    SemanticFontRole,
    Tone,
    Word,
)


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _val(v: Any) -> Any:
    """Recursively normalize a value to a JSON-native type.

    Rules:
    - Enum → .value (str)
    - Path → str using forward slashes
    - dict → ordered dict with normalized keys and values
    - list/tuple → list with normalized values
    - None, bool, int, float, str → unchanged
    """
    from enum import Enum
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, Path):
        return v.as_posix()
    if isinstance(v, dict):
        return {str(k): _val(vv) for k, vv in sorted(v.items())}
    if isinstance(v, (list, tuple)):
        return [_val(item) for item in v]
    # Fallback: try str conversion rather than silently serializing arbitrary objects.
    return str(v)


def _treatment_to_dict(t: CaptionTreatmentPlan) -> dict[str, Any]:
    """Serialize CaptionTreatmentPlan, dropping the runtime `motion_factors` object.

    `motion_factors` is an acoustic-prosody runtime object that is NOT needed for
    deterministic replay: all motion parameters are fully resolved into MotionStylePlan.
    """
    return {
        "intent": t.intent.value,
        "emphasis_span": list(t.emphasis_span) if t.emphasis_span is not None else None,
        "emphasis_role": t.emphasis_role.value,
        "composition": t.composition.value,
        "typography_role": t.typography_role.value,
        "effect_profile": t.effect_profile.value,
        "animation_profile": t.animation_profile.value,
        "color_role": t.color_role.value,
        "intensity": t.intensity,
        "confidence": t.confidence,
        # motion_factors intentionally excluded — runtime acoustic object, not needed for replay
    }


def _placement_to_dict(p: PlacementPlan) -> dict[str, Any]:
    """Serialize PlacementPlan, excluding the embedded Layer 2 CaptionPlan runtime object.

    PlacementPlan.caption_plan holds a full Layer 2 CaptionPlan (with Words). This is a
    runtime reference; all necessary speech data is already stored in CreativeCaption.
    On deserialization a minimal stub is reconstructed.
    """
    pl = p.placement
    return {
        # Placement geometry
        "name": pl.name,
        "x": pl.x,
        "y": pl.y,
        "width": pl.width,
        "height": pl.height,
        "text_alignment": pl.text_alignment,
        # PlacementPlan diagnostic fields (execution-affecting: anchor/geometry, not caption_plan)
        "scores": _val(dict(p.scores)),
        "person_overlaps": _val(dict(p.person_overlaps)),
        "head_overlaps": _val(dict(p.head_overlaps)),
        "foreground_overlaps": _val(dict(p.foreground_overlaps)),
        "best_raw_candidate": p.best_raw_candidate,
        "hysteresis_applied": p.hysteresis_applied,
        "hysteresis_reason": p.hysteresis_reason,
        "safety_override": p.safety_override,
        "previous_person_overlap": p.previous_person_overlap,
        "occlusion_opportunity": p.occlusion_opportunity,
        "opportunity_score": p.opportunity_score,
        "no_person_context": p.no_person_context,
        "effective_hysteresis": p.effective_hysteresis,
        "baseline_tiebreak_applied": p.baseline_tiebreak_applied,
        "foreground_type": p.foreground_type,
        "persistent_anchor": p.persistent_anchor,
        "previous_anchor": p.previous_anchor,
        "anchor_retained": p.anchor_retained,
        "movement_improvement": p.movement_improvement,
        "move_threshold": p.move_threshold,
        "change_reason": p.change_reason,
        "fallback_reason": p.fallback_reason,
        "degraded": p.degraded,
        "baseline_placement": p.baseline_placement,
        "person_present": p.person_present,
        "bottom_center_safe": p.bottom_center_safe,
        "display_start": p.display_start,
        "display_end": p.display_end,
        "scene_cut": p.scene_cut,
        "temporary_placement": p.temporary_placement,
        "candidate_anchors": list(p.candidate_anchors),
        "preferred_regions": list(p.preferred_regions),
        "occupancy_affected": p.occupancy_affected,
        "occupancy_evaluated_candidate_count": p.occupancy_evaluated_candidate_count,
        "occupancy_hard_excluded_candidates": list(p.occupancy_hard_excluded_candidates),
        # caption_plan intentionally excluded — Layer 2 runtime object
    }


def _motion_provenance_to_dict(mp: MotionProvenance) -> dict[str, Any]:
    return {
        "source": mp.source,
        "animation_profile": mp.animation_profile,
        "emphasis_intent": mp.emphasis_intent,
        "duration_multiplier": mp.duration_multiplier,
        "prosody_applied": mp.prosody_applied,
        "reasons": list(mp.reasons),
        "fallback_reason": mp.fallback_reason,
        "semantic_enter_multiplier": mp.semantic_enter_multiplier,
        "prosody_enter_multiplier": mp.prosody_enter_multiplier,
        "semantic_reveal_multiplier": mp.semantic_reveal_multiplier,
        "prosody_reveal_multiplier": mp.prosody_reveal_multiplier,
        "semantic_settle_rate": mp.semantic_settle_rate,
        "prosody_settle_multiplier": mp.prosody_settle_multiplier,
        "clamped_fields": list(mp.clamped_fields),
        "sequence_applied": mp.sequence_applied,
        "sequence_enter_multiplier": mp.sequence_enter_multiplier,
        "sequence_reveal_multiplier": mp.sequence_reveal_multiplier,
        "sequence_settle_multiplier": mp.sequence_settle_multiplier,
        "sequence_transition_kind": mp.sequence_transition_kind,
        "sequence_run_length": mp.sequence_run_length,
        "sequence_gap_ms": mp.sequence_gap_ms,
    }


def _motion_style_to_dict(m: MotionStylePlan) -> dict[str, Any]:
    # Explicit fade keys are written only when used, so plans of templates
    # without them serialize exactly as before.
    explicit_fade = ({"reveal_opacity_start": m.reveal_opacity_start, "reveal_easing": m.reveal_easing}
                     if m.reveal_opacity_start is not None or m.reveal_easing != "quadratic-out" else {})
    return {
        **explicit_fade,
        "schema_version": m.schema_version,
        "caption_enter_enabled": m.caption_enter_enabled,
        "caption_enter_duration_ms": m.caption_enter_duration_ms,
        "caption_enter_scale_start": m.caption_enter_scale_start,
        "caption_enter_y_offset_ratio": m.caption_enter_y_offset_ratio,
        "word_reveal_duration_ms": m.word_reveal_duration_ms,
        "highlight_reveal_duration_ms": m.highlight_reveal_duration_ms,
        "highlight_reveal_kind": m.highlight_reveal_kind,
        "normal_reveal_scale": m.normal_reveal_scale,
        "highlight_reveal_scale": m.highlight_reveal_scale,
        "settle_rate": m.settle_rate,
        "enable_animation": m.enable_animation,
        "perceptual_word_offset_ms": m.perceptual_word_offset_ms,
        "word_reveal_delay_ms": m.word_reveal_delay_ms,
        "minimum_state_duration_ms": m.minimum_state_duration_ms,
        "provenance": _motion_provenance_to_dict(m.provenance),
    }


def _motion_transition_to_dict(t: MotionTransition) -> dict[str, Any]:
    return {
        "caption_index": t.caption_index,
        "gap_ms": t.gap_ms,
        "transition_kind": t.transition_kind,
        "is_reset": t.is_reset,
        "run_length": t.run_length,
        "enter_multiplier": t.enter_multiplier,
        "reveal_multiplier": t.reveal_multiplier,
        "settle_multiplier": t.settle_multiplier,
        "reasons": list(t.reasons),
    }


def _sequence_plan_to_dict(sp: MotionSequencePlan) -> dict[str, Any]:
    return {
        "schema_version": sp.schema_version,
        "video_caption_count": sp.video_caption_count,
        "reset_count": sp.reset_count,
        "continuation_count": sp.continuation_count,
        "cadence_count": sp.cadence_count,
        "contrast_count": sp.contrast_count,
        "plans": [_motion_style_to_dict(p) for p in sp.plans],
        "transitions": [_motion_transition_to_dict(t) for t in sp.transitions],
    }


def _typography_to_dict(t: CreativeTypographyPlan) -> dict[str, Any]:
    """Serialize typography using portable FONT_REGISTRY keys, NOT machine-local paths.

    Font paths are local resolution artifacts. Registry keys are the portable identity.
    Paths are re-resolved on load from the local FONT_REGISTRY.
    """
    return {
        "pairing_key": t.pairing_key,
        # Portable identity: registry keys only
        "primary_font_key": t.primary_font_key,
        "highlight_font_key": t.highlight_font_key,
        "numeric_font_key": t.numeric_font_key,
        # Paths excluded from the portable artifact: re-resolved from registry on load
        # "primary_font_path": excluded
        # "highlight_font_path": excluded
        # "numeric_font_path": excluded
        "primary_optical_scale": t.primary_optical_scale,
        "highlight_optical_scale": t.highlight_optical_scale,
        "font_size": t.font_size,
        "editorial_scale": t.editorial_scale,
        "role_font_map": _val(dict(t.role_font_map)),
    }


def _bible_to_dict(b: VideoStyleBible) -> dict[str, Any]:
    return {
        "category": b.category.value,
        "primary_font_pairing": b.primary_font_pairing,
        "secondary_accent_font": b.secondary_accent_font,
        "numeric_font": b.numeric_font,
        "impact_font": b.impact_font,
        "base_palette": b.base_palette,
        "glow_family": b.glow_family,
        "default_motion_family": b.default_motion_family,
        "allowed_compositions": [c.value for c in b.allowed_compositions],
        "maximum_intensity": b.maximum_intensity,
        "decorative_density": b.decorative_density,
    }


def _visual_style_to_dict(vs: VisualStylePlan) -> dict[str, Any]:
    p = vs.palette
    s = vs.shadow
    e = vs.edge
    b = vs.backing
    em = vs.emphasis
    cp = vs.contrast_policy
    prov = vs.provenance
    return {
        "schema_version": vs.schema_version,
        "palette": {
            "primary": p.primary,
            "accent": p.accent,
            "secondary": p.secondary,
            "muted": p.muted,
            "glow_rgb": list(p.glow_rgb),
        },
        "shadow": {
            "offset_x": s.offset_x,
            "offset_y": s.offset_y,
            "blur_radius": s.blur_radius,
            "color_rgba": list(s.color_rgba),
        },
        "edge": {
            "treatment": e.treatment,
            "width_px": e.width_px,
            "color_rgba": list(e.color_rgba),
            "core_alpha": e.core_alpha,
            "core_blur_px": e.core_blur_px,
        },
        "backing": {
            "white_glow_enabled": b.white_glow_enabled,
            "white_glow_alpha": b.white_glow_alpha,
            "white_glow_highlight_alpha": b.white_glow_highlight_alpha,
            "white_glow_blur_ratio": b.white_glow_blur_ratio,
            "white_glow_color": list(b.white_glow_color),
            "black_glow_enabled": b.black_glow_enabled,
            "black_glow_alpha": b.black_glow_alpha,
            "black_glow_blur_ratio": b.black_glow_blur_ratio,
            "backplate_enabled": b.backplate_enabled,
            "backplate_color": b.backplate_color,
            "backplate_alpha": b.backplate_alpha,
            "backplate_padding_ratio": b.backplate_padding_ratio,
            "backplate_radius_ratio": b.backplate_radius_ratio,
        },
        "emphasis": {
            "hero_role": em.hero_role,
            "numeric_role": em.numeric_role,
            "keyword_role": em.keyword_role,
            "important_role": em.important_role,
        },
        "contrast_policy": {
            "mode": cp.mode,
            "target_contrast_ratio": cp.target_contrast_ratio,
            "allow_shadow_strengthening": cp.allow_shadow_strengthening,
            "allow_edge_strengthening": cp.allow_edge_strengthening,
            "allow_backing": cp.allow_backing,
            "allow_foreground_flip": cp.allow_foreground_flip,
            "temporal_hysteresis_frames": cp.temporal_hysteresis_frames,
        },
        "provenance": {
            "source": prov.source,
            "preset_name": prov.preset_name,
            "palette_id": prov.palette_id,
            "reasons": list(prov.reasons),
            "candidate_scores": _val(dict(prov.candidate_scores)),
            "evidence_confidence": prov.evidence_confidence,
            "fallback_reason": prov.fallback_reason,
        },
    }


def _caption_to_dict(c: CreativeCaption) -> dict[str, Any]:
    return {
        "caption_index": c.caption_index,
        "caption_id": c.caption_id,
        "start": c.start,
        "end": c.end,
        "words": list(c.words),
        "word_starts": list(c.word_starts),
        "word_ends": list(c.word_ends),
        "primary_span": list(c.primary_span),
        "keyword_spans": [list(s) for s in c.keyword_spans],
        "prominence_reasons": list(c.prominence_reasons),
        "word_roles": list(c.word_roles),
        "resolved_lines": _execution_encode(c.resolved_lines),
        "resolved_word_styles": _execution_encode(c.resolved_word_styles),
        "design_intensity": c.design_intensity,
        "design_composition": c.design_composition,
        "degraded": c.degraded,
        "fallback_reason": c.fallback_reason,
        "treatment": _treatment_to_dict(c.treatment) if c.treatment is not None else None,
        "placement": _placement_to_dict(c.placement) if c.placement is not None else None,
        "motion": _motion_style_to_dict(c.motion) if c.motion is not None else None,
        "transition": _motion_transition_to_dict(c.transition) if c.transition is not None else None,
    }


# ---------------------------------------------------------------------------
# Public serialization API
# ---------------------------------------------------------------------------

from functools import lru_cache


@lru_cache(maxsize=1)
def _execution_types() -> dict[str, type]:
    """Closed set of trusted execution primitives; never import types from JSON."""
    from dataclasses import is_dataclass
    from enum import Enum
    from magic_hour_subtitles.core import models
    from magic_hour_subtitles._3_creative.style import visual_style_plan
    from magic_hour_subtitles._3_creative.motion import motion_style_plan, motion_sequence_plan
    from magic_hour_subtitles._3_creative.planning import caption_treatment_director
    from magic_hour_subtitles._4_layout import caption_composition
    from magic_hour_subtitles._3_creative.typography.typography import FontPair
    core_names = ("StyleConfig", "CaptionStyleMode", "LayoutConfig", "VideoInfo", "SubtitleState", "RenderedWord",
                  "CaptionStyle", "CaptionPlan", "Caption", "Word", "Placement", "OcclusionDecision",
                  "FrameAnalysis", "Tone", "ExpressionType", "FontRole", "SemanticFontRole",
                  "ResolvedCaptionLine", "ResolvedWordStyle", "ResolvedDecorationLine", "CutoutLetters",
                  "WordTransform")
    classes = [getattr(models, name) for name in core_names] + [FontPair]
    for module in (visual_style_plan, motion_style_plan, motion_sequence_plan,
                   caption_treatment_director, caption_composition):
        classes.extend(value for value in vars(module).values() if isinstance(value, type)
                       and value.__module__ == module.__name__
                       and (is_dataclass(value) or issubclass(value, Enum)))
    return {cls.__name__: cls for cls in classes}


@lru_cache(maxsize=None)
def _registered_font_key(path: str) -> str | None:
    """The registry key of a font file. Remembered: finding one resolves every
    registered path, and a plan looks its fonts up once per caption."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    resolved = Path(path).resolve()
    return next((key for key, font in FONT_REGISTRY.items() if font.path.resolve() == resolved), None)


def _execution_encode(value: Any, assets: dict[str, Any] | None = None) -> Any:
    """Lossless execution encoding, with portable, content-verified font assets."""
    from dataclasses import fields, is_dataclass
    from enum import Enum
    from magic_hour_subtitles._0_media.identity import media_sha256
    if assets is None:
        assets = {}
    if isinstance(value, Enum):
        return {"$enum": type(value).__name__, "value": value.value}
    if is_dataclass(value):
        if type(value).__name__ not in _execution_types():
            raise CreativePlanSchemaError(f"Unsupported execution primitive: {type(value).__name__}")
        data = {}
        for field in fields(value):
            item = getattr(value, field.name)
            if field.name == "motion_factors":
                item = None  # Runtime acoustic evidence is not an execution decision.
            if field.name.endswith("font_path") and item:
                path = str(item)  # each spelling resolved once: a long plan names its fonts per word
                if path not in assets:
                    key = _registered_font_key(path)
                    if key is None:
                        raise MissingCreativePlanAssetError(f"Execution font is not registered: {item}")
                    assets[path] = {"$font": key, "sha256": media_sha256(Path(item))}
                data[field.name] = assets[path]
            else:
                data[field.name] = _execution_encode(item, assets)
        return {"$type": type(value).__name__, "fields": data}
    if isinstance(value, tuple):
        return {"$tuple": [_execution_encode(item, assets) for item in value]}
    if isinstance(value, list):
        return [_execution_encode(item, assets) for item in value]
    if isinstance(value, dict):
        return {key: _execution_encode(item, assets) for key, item in sorted(value.items())}
    # Only compositing masks need sampled evidence; raw model results are excluded.
    import numpy as np
    if isinstance(value, np.bool_):
        # Geometry/occupancy comparisons can produce NumPy booleans. Persist
        # the same JSON boolean contract as Python comparisons.
        return bool(value)
    if isinstance(value, np.ndarray):
        import base64, zlib
        if value.dtype != np.uint8 or value.ndim != 2:
            raise CreativePlanSchemaError("Execution masks must be two-dimensional uint8 arrays")
        return {"$mask": base64.b64encode(zlib.compress(value.tobytes())).decode("ascii"),
                "shape": list(value.shape)}
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise CreativePlanSchemaError(f"Unsupported execution value: {type(value).__name__}")


# Plans sealed before StyleConfig.caption_style_mode stored the mode as the
# booleans style_v1/style_v2/style_v3 (and a no-op CaptionStyle.style_v1).
# Their raw execution payload and fingerprint stay untouched; only decoding maps
# them to the current field. Remove once no such sealed plans need replay:
# verify by loading every retained plan with this adapter deleted.
_LEGACY_STYLE_MODES = (("style_v3", "dynamic"), ("style_v2", "polished"), ("style_v1", "editorial"))


def _upgrade_legacy_style_fields(type_name: str, fields: dict[str, Any]) -> dict[str, Any]:
    if type_name not in ("StyleConfig", "CaptionStyle") or not any(
        legacy in fields for legacy, _ in _LEGACY_STYLE_MODES
    ):
        return fields
    upgraded = {key: item for key, item in fields.items()
                if key not in {legacy for legacy, _ in _LEGACY_STYLE_MODES}}
    if type_name == "StyleConfig":
        mode = next((mode for legacy, mode in _LEGACY_STYLE_MODES if fields.get(legacy)), "classic")
        upgraded["caption_style_mode"] = {"$enum": "CaptionStyleMode", "value": mode}
    return upgraded


# Plans sealed before FrameAnalysis read its text evidence while sampling store
# the old FrameAnalysis.text_gray_map field, always None in a plan (the compositor
# payload drops it). Only decoding drops it; the payload and fingerprint stay
# untouched. Remove once no such sealed plans need replay: verify by loading every
# retained plan with this adapter deleted.
def _upgrade_legacy_frame_fields(type_name: str, fields: dict[str, Any]) -> dict[str, Any]:
    if type_name != "FrameAnalysis" or "text_gray_map" not in fields:
        return fields
    if fields["text_gray_map"] is not None:
        raise CreativePlanSchemaError("Sealed FrameAnalysis carries a text_gray_map; "
                                      "plans never stored one, so this payload is not a sealed plan")
    return {key: item for key, item in fields.items() if key != "text_gray_map"}


def _execution_decode(value: Any, assets: dict[str, str] | None = None) -> Any:
    from magic_hour_subtitles._0_media.identity import media_sha256
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    if assets is None:
        assets = {}
    if isinstance(value, list):
        return [_execution_decode(item, assets) for item in value]
    if not isinstance(value, dict):
        return value
    if "$font" in value:
        key = value["$font"]
        if key not in assets:
            font = FONT_REGISTRY.get(key)
            if font is None or not font.path.is_file():
                raise MissingCreativePlanAssetError(f"Execution font unavailable: {key}")
            if media_sha256(font.path) != value["sha256"]:
                raise MissingCreativePlanAssetError(f"Execution font content changed: {key}")
            assets[key] = str(font.path)
        return assets[key]
    if "$enum" in value or "$type" in value:
        classes = _execution_types()
        name = value.get("$enum", value.get("$type"))
        if name not in classes:
            raise CreativePlanSchemaError(f"Unknown execution primitive: {name}")
        if "$enum" in value:
            return classes[name](value["value"])
        fields = _upgrade_legacy_frame_fields(name, _upgrade_legacy_style_fields(name, value["fields"]))
        return classes[name](**{key: _execution_decode(item, assets)
                                for key, item in fields.items()})
    if "$tuple" in value:
        return tuple(_execution_decode(item, assets) for item in value["$tuple"])
    if "$mask" in value:
        import base64, zlib, numpy as np
        raw = zlib.decompress(base64.b64decode(value["$mask"], validate=True))
        return np.frombuffer(raw, dtype=np.uint8).reshape(value["shape"]).copy()
    return {key: _execution_decode(item, assets) for key, item in value.items()}


def creative_plan_to_dict(plan: CreativePlan) -> dict[str, Any]:
    """Convert a CreativePlan to a canonical, JSON-native, deterministic dictionary.

    This is the authoritative serialization path. It replaces the convenience
    `CreativePlan.to_dict()` for persistence: it handles the portability boundary
    (font registry keys vs. local paths) and the Layer 2 runtime boundary
    (no CaptionPlan objects serialized inside PlacementPlan).

    The resulting dict is stable: given the same CreativePlan, this function
    produces byte-identical JSON when passed through `json.dumps` with `sort_keys=False`
    (keys are already ordered stably).
    """
    prov = plan.provenance
    deg = plan.degradation

    data: dict[str, Any] = {
        "schema_version": plan.schema_version,
        "plan_id": plan.plan_id,
        "video_id": plan.video_id,
        "video_duration": float(plan.video_duration),
        "provenance": {
            "schema_version": prov.schema_version,
            "generator": prov.generator,
            "content_category": prov.content_category,
            "content_format": prov.content_format,
            "profile_confidence": prov.profile_confidence,
            "prosody_active": prov.prosody_active,
            "director_bible_family": prov.director_bible_family,
            "placement_engine": prov.placement_engine,
            "diagnostics": _val(dict(prov.diagnostics)),
        },
        "degradation": {
            "is_degraded": deg.is_degraded,
            "subsystems": [
                {
                    "subsystem": s.subsystem,
                    "degraded": s.degraded,
                    "fallback_used": s.fallback_used,
                    "reason": s.reason,
                }
                for s in deg.subsystems
            ],
        },
        "visual_style": _visual_style_to_dict(plan.visual_style) if plan.visual_style is not None else None,
        "typography": _typography_to_dict(plan.typography) if plan.typography is not None else None,
        "bible": _bible_to_dict(plan.bible) if plan.bible is not None else None,
        "sequence_plan": _sequence_plan_to_dict(plan.sequence_plan) if plan.sequence_plan is not None else None,
        "captions": [_caption_to_dict(c) for c in plan.captions],
    }
    if plan.execution_payload is not None:
        data["execution"] = json.loads(plan.execution_payload)
    return data


def compute_plan_fingerprint(plan: CreativePlan) -> str:
    """Compute a deterministic sha256 fingerprint of the canonical plan content.

    Uses the canonical JSON payload (UTF-8, stable key order, no trailing whitespace).
    The fingerprint field itself is NOT included in the hash payload.

    Use cases:
    - Corruption detection on load
    - Cache identity in batch workflows
    - Debugging ("is this the same plan as the reference?")
    """
    payload = _canonical_json_bytes(creative_plan_to_dict(plan))
    return hashlib.sha256(payload).hexdigest()


def _canonical_json_bytes(data: dict[str, Any]) -> bytes:
    """Produce deterministic UTF-8 JSON bytes with 2-space indentation and sorted keys."""
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


def save_creative_plan(
    plan: CreativePlan,
    path: Path | str,
    *,
    include_fingerprint: bool = True,
) -> None:
    """Save a CreativePlan to a JSON file at the given path.

    Args:
        plan: The validated CreativePlan to persist.
        path: Destination file path. Parent directories must exist.
        include_fingerprint: If True (default), computes and writes a `fingerprint`
            field containing the sha256 of the canonical content. This allows
            load_creative_plan to detect file corruption.

    The saved file is deterministic: saving the same plan twice produces the
    same canonical JSON bytes (modulo filesystem metadata).
    """
    errors = validate_creative_plan(plan)
    if errors:
        raise ValueError("Cannot save invalid CreativePlan: " + "; ".join(errors))
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = creative_plan_to_dict(plan)
    if include_fingerprint:
        # Hash the content without the fingerprint field itself, then add it.
        data["fingerprint"] = hashlib.sha256(_canonical_json_bytes(data)).hexdigest()
    target.write_bytes(_canonical_json_bytes(data))


# ---------------------------------------------------------------------------
# Deserialization helpers
# ---------------------------------------------------------------------------

def _from_treatment(d: dict[str, Any]) -> CaptionTreatmentPlan:
    emphasis_span_raw = d.get("emphasis_span")
    emphasis_span = tuple(emphasis_span_raw) if emphasis_span_raw is not None else None
    return CaptionTreatmentPlan(
        intent=CaptionIntent(d["intent"]),
        emphasis_span=emphasis_span,
        emphasis_role=SemanticFontRole(d["emphasis_role"]),
        composition=CaptionComposition(d["composition"]),
        typography_role=TypographyRole(d["typography_role"]),
        effect_profile=EffectProfileId(d["effect_profile"]),
        animation_profile=AnimationProfileId(d["animation_profile"]),
        color_role=ColorRole(d["color_role"]),
        intensity=float(d.get("intensity", 1.0)),
        confidence=float(d.get("confidence", 1.0)),
        motion_factors=None,  # Runtime acoustic object — not stored in artifact
    )


def _stub_caption_plan(words: list[str], word_starts: list[float], word_ends: list[float]) -> CaptionPlan:
    """Reconstruct a minimal CaptionPlan stub sufficient for creative_plan_to_layout_input().

    The layout adapter uses CaptionPlan primarily as a `replace()` target for
    `treatment_plan` and `motion_style_plan`. The stub carries correct speech
    timing so downstream timing calculations are truthful.
    """
    stub_words = [
        Word(text=t, start=s, end=e)
        for t, s, e in zip(words, word_starts, word_ends)
    ]
    caption = Caption(words=stub_words)
    return CaptionPlan(
        caption=caption,
        tone=Tone.NEUTRAL,
        keyword_indices=(),
        style=CaptionStyle(
            font_color="#FFFFFF",
            active_color="#FFFFFF",
            keyword_color="#FFFFFF",
        ),
    )


def _from_placement(d: dict[str, Any], words: list[str], word_starts: list[float], word_ends: list[float]) -> PlacementPlan:
    placement = Placement(
        name=d["name"],
        x=int(d["x"]),
        y=int(d["y"]),
        width=int(d["width"]),
        height=int(d["height"]),
        text_alignment=d.get("text_alignment", "auto"),
    )
    stub = _stub_caption_plan(words, word_starts, word_ends)
    return PlacementPlan(
        caption_plan=stub,
        placement=placement,
        scores={k: float(v) for k, v in d.get("scores", {}).items()},
        person_overlaps={k: float(v) for k, v in d.get("person_overlaps", {}).items()},
        head_overlaps={k: float(v) for k, v in d.get("head_overlaps", {}).items()},
        foreground_overlaps={k: float(v) for k, v in d.get("foreground_overlaps", {}).items()},
        best_raw_candidate=d.get("best_raw_candidate", ""),
        hysteresis_applied=bool(d.get("hysteresis_applied", False)),
        hysteresis_reason=d.get("hysteresis_reason", "not applicable"),
        safety_override=bool(d.get("safety_override", False)),
        previous_person_overlap=d.get("previous_person_overlap"),
        occlusion_opportunity=bool(d.get("occlusion_opportunity", False)),
        opportunity_score=float(d.get("opportunity_score", 0.0)),
        no_person_context=bool(d.get("no_person_context", False)),
        effective_hysteresis=float(d.get("effective_hysteresis", 0.08)),
        baseline_tiebreak_applied=bool(d.get("baseline_tiebreak_applied", False)),
        foreground_type=d.get("foreground_type", "none"),
        persistent_anchor=d.get("persistent_anchor", ""),
        previous_anchor=d.get("previous_anchor", ""),
        anchor_retained=bool(d.get("anchor_retained", False)),
        movement_improvement=float(d.get("movement_improvement", 0.0)),
        move_threshold=float(d.get("move_threshold", 0.08)),
        change_reason=d.get("change_reason", "initial-anchor"),
        fallback_reason=d.get("fallback_reason"),
        degraded=bool(d.get("degraded", False)),
        baseline_placement=d.get("baseline_placement", "bottom-center"),
        person_present=bool(d.get("person_present", False)),
        bottom_center_safe=bool(d.get("bottom_center_safe", True)),
        display_start=d.get("display_start"),
        display_end=d.get("display_end"),
        scene_cut=bool(d.get("scene_cut", False)),
        temporary_placement=bool(d.get("temporary_placement", False)),
        candidate_anchors=tuple(d.get("candidate_anchors", ())),
        preferred_regions=tuple(d.get("preferred_regions", ())),
        occupancy_affected=bool(d.get("occupancy_affected", False)),
        occupancy_evaluated_candidate_count=int(d.get("occupancy_evaluated_candidate_count", 0)),
        occupancy_hard_excluded_candidates=tuple(d.get("occupancy_hard_excluded_candidates", ())),
    )


def _from_motion_provenance(d: dict[str, Any]) -> MotionProvenance:
    return MotionProvenance(
        source=d["source"],
        animation_profile=d.get("animation_profile"),
        emphasis_intent=d.get("emphasis_intent"),
        duration_multiplier=float(d.get("duration_multiplier", 1.0)),
        prosody_applied=bool(d.get("prosody_applied", False)),
        reasons=tuple(d.get("reasons", ())),
        fallback_reason=d.get("fallback_reason"),
        semantic_enter_multiplier=float(d.get("semantic_enter_multiplier", 1.0)),
        prosody_enter_multiplier=float(d.get("prosody_enter_multiplier", 1.0)),
        semantic_reveal_multiplier=float(d.get("semantic_reveal_multiplier", 1.0)),
        prosody_reveal_multiplier=float(d.get("prosody_reveal_multiplier", 1.0)),
        semantic_settle_rate=float(d.get("semantic_settle_rate", 0.60)),
        prosody_settle_multiplier=float(d.get("prosody_settle_multiplier", 1.0)),
        clamped_fields=tuple(d.get("clamped_fields", ())),
        sequence_applied=bool(d.get("sequence_applied", False)),
        sequence_enter_multiplier=float(d.get("sequence_enter_multiplier", 1.0)),
        sequence_reveal_multiplier=float(d.get("sequence_reveal_multiplier", 1.0)),
        sequence_settle_multiplier=float(d.get("sequence_settle_multiplier", 1.0)),
        sequence_transition_kind=d.get("sequence_transition_kind"),
        sequence_run_length=int(d.get("sequence_run_length", 0)),
        sequence_gap_ms=float(d.get("sequence_gap_ms", 0.0)),
    )


def _from_motion_style(d: dict[str, Any]) -> MotionStylePlan:
    return MotionStylePlan(
        schema_version=d.get("schema_version", "motion-style-plan.v1"),
        caption_enter_enabled=bool(d.get("caption_enter_enabled", False)),
        caption_enter_duration_ms=float(d["caption_enter_duration_ms"]),
        caption_enter_scale_start=float(d.get("caption_enter_scale_start", 0.96)),
        caption_enter_y_offset_ratio=float(d.get("caption_enter_y_offset_ratio", 0.015)),
        word_reveal_duration_ms=float(d["word_reveal_duration_ms"]),
        highlight_reveal_duration_ms=float(d.get("highlight_reveal_duration_ms", 160.0)),
        highlight_reveal_kind=d.get("highlight_reveal_kind", "fade"),
        reveal_opacity_start=(None if d.get("reveal_opacity_start") is None
                              else float(d["reveal_opacity_start"])),
        reveal_easing=d.get("reveal_easing", "quadratic-out"),
        normal_reveal_scale=float(d.get("normal_reveal_scale", 0.98)),
        highlight_reveal_scale=float(d.get("highlight_reveal_scale", 0.97)),
        settle_rate=float(d.get("settle_rate", 0.60)),
        enable_animation=bool(d.get("enable_animation", True)),
        perceptual_word_offset_ms=int(d.get("perceptual_word_offset_ms", 30)),
        word_reveal_delay_ms=int(d.get("word_reveal_delay_ms", 0)),
        minimum_state_duration_ms=float(d.get("minimum_state_duration_ms", 30.0)),
        provenance=_from_motion_provenance(d["provenance"]),
    )


def _from_motion_transition(d: dict[str, Any]) -> MotionTransition:
    return MotionTransition(
        caption_index=int(d["caption_index"]),
        gap_ms=float(d["gap_ms"]),
        transition_kind=d["transition_kind"],
        is_reset=bool(d["is_reset"]),
        run_length=int(d["run_length"]),
        enter_multiplier=float(d["enter_multiplier"]),
        reveal_multiplier=float(d["reveal_multiplier"]),
        settle_multiplier=float(d["settle_multiplier"]),
        reasons=tuple(d.get("reasons", ())),
    )


def _from_sequence_plan(d: dict[str, Any]) -> MotionSequencePlan:
    return MotionSequencePlan(
        schema_version=d.get("schema_version", "motion-sequence-plan.v1"),
        plans=tuple(_from_motion_style(p) for p in d.get("plans", [])),
        transitions=tuple(_from_motion_transition(t) for t in d.get("transitions", [])),
        video_caption_count=int(d.get("video_caption_count", 0)),
        reset_count=int(d.get("reset_count", 0)),
        continuation_count=int(d.get("continuation_count", 0)),
        cadence_count=int(d.get("cadence_count", 0)),
        contrast_count=int(d.get("contrast_count", 0)),
    )


def _from_visual_style(d: dict[str, Any]) -> VisualStylePlan:
    p = d["palette"]
    s = d["shadow"]
    e = d["edge"]
    b = d["backing"]
    em = d["emphasis"]
    cp = d["contrast_policy"]
    prov = d["provenance"]
    return VisualStylePlan(
        schema_version=d.get("schema_version", "visual-style-plan.v1"),
        palette=ColorPalette(
            primary=p["primary"],
            accent=p["accent"],
            secondary=p.get("secondary", ""),
            muted=p.get("muted", ""),
            glow_rgb=tuple(p.get("glow_rgb", [255, 255, 255])),
        ),
        shadow=ShadowSpecification(
            offset_x=int(s["offset_x"]),
            offset_y=int(s["offset_y"]),
            blur_radius=float(s["blur_radius"]),
            color_rgba=tuple(s["color_rgba"]),
        ),
        edge=EdgeTreatmentSpecification(
            treatment=e.get("treatment", "none"),
            width_px=int(e.get("width_px", 0)),
            color_rgba=tuple(e.get("color_rgba", [0, 0, 0, 255])),
            core_alpha=int(e.get("core_alpha", 0)),
            core_blur_px=float(e.get("core_blur_px", 0.0)),
        ),
        backing=BackingSpecification(
            white_glow_enabled=bool(b.get("white_glow_enabled", False)),
            white_glow_alpha=int(b.get("white_glow_alpha", 55)),
            white_glow_highlight_alpha=int(b.get("white_glow_highlight_alpha", 75)),
            white_glow_blur_ratio=float(b.get("white_glow_blur_ratio", 0.08)),
            white_glow_color=tuple(b.get("white_glow_color", [255, 255, 255])),
            black_glow_enabled=bool(b.get("black_glow_enabled", False)),
            black_glow_alpha=int(b.get("black_glow_alpha", 215)),
            black_glow_blur_ratio=float(b.get("black_glow_blur_ratio", 0.08)),
            backplate_enabled=bool(b.get("backplate_enabled", False)),
            backplate_color=b.get("backplate_color", "#000000"),
            backplate_alpha=int(b.get("backplate_alpha", 0)),
            backplate_padding_ratio=float(b.get("backplate_padding_ratio", 0.10)),
            backplate_radius_ratio=float(b.get("backplate_radius_ratio", 0.08)),
        ),
        emphasis=EmphasisAppearancePolicy(
            hero_role=em.get("hero_role", "accent"),
            numeric_role=em.get("numeric_role", "accent"),
            keyword_role=em.get("keyword_role", "primary"),
            important_role=em.get("important_role", "accent"),
        ),
        contrast_policy=ContrastPolicy(
            mode=cp.get("mode", "safety_only"),
            target_contrast_ratio=float(cp.get("target_contrast_ratio", 4.5)),
            allow_shadow_strengthening=bool(cp.get("allow_shadow_strengthening", True)),
            allow_edge_strengthening=bool(cp.get("allow_edge_strengthening", True)),
            allow_backing=bool(cp.get("allow_backing", False)),
            allow_foreground_flip=bool(cp.get("allow_foreground_flip", False)),
            temporal_hysteresis_frames=int(cp.get("temporal_hysteresis_frames", 15)),
        ),
        provenance=VisualStyleProvenance(
            source=prov["source"],
            preset_name=prov.get("preset_name"),
            palette_id=prov.get("palette_id"),
            reasons=tuple(prov.get("reasons", ())),
            candidate_scores={k: float(v) for k, v in prov.get("candidate_scores", {}).items()},
            evidence_confidence=float(prov.get("evidence_confidence", 1.0)),
            fallback_reason=prov.get("fallback_reason", "none"),
        ),
    )


def _from_bible(d: dict[str, Any]) -> VideoStyleBible:
    return VideoStyleBible(
        category=ContentCategory(d["category"]),
        primary_font_pairing=d["primary_font_pairing"],
        secondary_accent_font=d.get("secondary_accent_font"),
        numeric_font=d.get("numeric_font"),
        impact_font=d.get("impact_font"),
        base_palette=d["base_palette"],
        glow_family=d["glow_family"],
        default_motion_family=d["default_motion_family"],
        allowed_compositions=tuple(CaptionComposition(c) for c in d.get("allowed_compositions", [])),
        maximum_intensity=float(d.get("maximum_intensity", 1.0)),
        decorative_density=float(d.get("decorative_density", 0.35)),
    )


def _resolve_typography_from_dict(d: dict[str, Any]) -> CreativeTypographyPlan:
    """Deserialize typography, re-resolving local font paths from the FONT_REGISTRY.

    The serialized artifact contains only registry keys (portable identity).
    Local paths are resolved against the current machine's FONT_REGISTRY.
    If a key is missing from the registry, raises MissingCreativePlanAssetError.
    """
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY

    primary_key = d["primary_font_key"]
    highlight_key = d["highlight_font_key"]
    numeric_key = d.get("numeric_font_key")

    def _resolve_path(key: str | None, role: str) -> str:
        if key is None:
            return ""
        if key not in FONT_REGISTRY:
            raise MissingCreativePlanAssetError(
                f"Font asset required for replay is not in the local FONT_REGISTRY: "
                f"key={key!r} role={role!r}. "
                f"Ensure the bundled font library is complete on this machine."
            )
        cfg = FONT_REGISTRY[key]
        if not cfg.path.is_file():
            raise MissingCreativePlanAssetError(
                f"Font file required for replay is missing from the filesystem: "
                f"key={key!r} path={cfg.path} role={role!r}."
            )
        return str(cfg.path)

    primary_path = _resolve_path(primary_key, "primary")
    highlight_path = _resolve_path(highlight_key, "highlight")
    numeric_path = _resolve_path(numeric_key, "numeric") if numeric_key else None

    return CreativeTypographyPlan(
        pairing_key=d["pairing_key"],
        primary_font_key=primary_key,
        primary_font_path=primary_path,
        highlight_font_key=highlight_key,
        highlight_font_path=highlight_path,
        numeric_font_key=numeric_key,
        numeric_font_path=numeric_path,
        primary_optical_scale=float(d.get("primary_optical_scale", 1.0)),
        highlight_optical_scale=float(d.get("highlight_optical_scale", 1.0)),
        font_size=int(d.get("font_size", 42)),
        editorial_scale=float(d.get("editorial_scale", 1.12)),
        role_font_map=dict(d.get("role_font_map", {})),
    )


def _from_caption(d: dict[str, Any]) -> CreativeCaption:
    words = list(d["words"])
    word_starts = [float(x) for x in d["word_starts"]]
    word_ends = [float(x) for x in d["word_ends"]]

    treatment = _from_treatment(d["treatment"]) if d.get("treatment") is not None else None
    placement = _from_placement(d["placement"], words, word_starts, word_ends) if d.get("placement") is not None else None
    motion = _from_motion_style(d["motion"]) if d.get("motion") is not None else None
    transition = _from_motion_transition(d["transition"]) if d.get("transition") is not None else None

    return CreativeCaption(
        caption_index=int(d["caption_index"]),
        caption_id=d["caption_id"],
        start=float(d["start"]),
        end=float(d["end"]),
        words=tuple(words),
        word_starts=tuple(word_starts),
        word_ends=tuple(word_ends),
        primary_span=tuple(d.get("primary_span", ())),
        keyword_spans=tuple(tuple(s) for s in d.get("keyword_spans", [])),
        prominence_reasons=tuple(d.get("prominence_reasons", ())),
        word_roles=tuple(d.get("word_roles", ())),
        resolved_lines=_execution_decode(d["resolved_lines"]) if "resolved_lines" in d else (),
        resolved_word_styles=_execution_decode(d["resolved_word_styles"]) if "resolved_word_styles" in d else (),
        design_intensity=d.get("design_intensity", ""),
        design_composition=d.get("design_composition", ""),
        degraded=bool(d.get("degraded", False)),
        fallback_reason=d.get("fallback_reason"),
        treatment=treatment,
        placement=placement,
        motion=motion,
        transition=transition,
    )


# ---------------------------------------------------------------------------
# Public deserialization API
# ---------------------------------------------------------------------------

class CreativePlanSchemaError(ValueError):
    """Raised when a serialized plan has an unsupported or unrecognized schema version."""


class MissingCreativePlanAssetError(FileNotFoundError):
    """Raised when a font or other asset required for replay is unavailable locally."""


class CreativePlanFingerprintError(ValueError):
    """Raised when the loaded plan's fingerprint does not match its content."""


def creative_plan_from_dict(data: Mapping[str, Any]) -> CreativePlan:
    """Deserialize a CreativePlan from a canonical dictionary.

    Schema version is checked before any field access. Unknown future versions
    fail explicitly — they are NOT silently interpreted as v1.

    Typography font paths are re-resolved from the local FONT_REGISTRY using
    the portable registry keys stored in the artifact.

    Returns a fully typed, immutable CreativePlan with all nested contracts
    restored to their proper dataclass/enum types.

    Raises:
        CreativePlanSchemaError: schema_version is missing, unknown, or future.
        MissingCreativePlanAssetError: a required font key is absent from the local registry.
        KeyError / ValueError: data is structurally malformed.
    """
    schema = data.get("schema_version")
    if schema != CREATIVE_PLAN_SCHEMA_VERSION:
        raise CreativePlanSchemaError(
            f"Cannot load CreativePlan: unsupported schema_version {schema!r}. "
            f"This implementation supports {CREATIVE_PLAN_SCHEMA_VERSION!r} only. "
            f"Do not attempt to deserialize future schemas as v1."
        )

    prov_d = data.get("provenance", {})
    provenance = CreativePlanProvenance(
        schema_version=prov_d.get("schema_version", CREATIVE_PLAN_SCHEMA_VERSION),
        generator=prov_d.get("generator", "magic-hour.creative-compiler.v1"),
        content_category=prov_d.get("content_category"),
        content_format=prov_d.get("content_format"),
        profile_confidence=float(prov_d.get("profile_confidence", 1.0)),
        prosody_active=bool(prov_d.get("prosody_active", False)),
        director_bible_family=prov_d.get("director_bible_family"),
        placement_engine=prov_d.get("placement_engine", "legacy"),
        diagnostics=dict(prov_d.get("diagnostics", {})),
    )

    deg_d = data.get("degradation", {})
    degradation = CreativePlanDegradation(
        is_degraded=bool(deg_d.get("is_degraded", False)),
        subsystems=tuple(
            SubsystemDegradation(
                subsystem=s["subsystem"],
                degraded=bool(s.get("degraded", False)),
                fallback_used=s.get("fallback_used"),
                reason=s.get("reason"),
            )
            for s in deg_d.get("subsystems", [])
        ),
    )

    visual_style_d = data.get("visual_style")
    visual_style = _from_visual_style(visual_style_d) if visual_style_d is not None else None

    typography_d = data.get("typography")
    typography = _resolve_typography_from_dict(typography_d) if typography_d is not None else None

    bible_d = data.get("bible")
    bible = _from_bible(bible_d) if bible_d is not None else None

    sequence_plan_d = data.get("sequence_plan")
    sequence_plan = _from_sequence_plan(sequence_plan_d) if sequence_plan_d is not None else None

    captions = tuple(_from_caption(c) for c in data.get("captions", []))

    execution_raw = data.get("execution")
    execution = _execution_decode(execution_raw) if execution_raw is not None else {}
    if execution and execution.get("version") != 1:
        raise CreativePlanSchemaError("Unsupported CreativePlan execution version")
    plan = CreativePlan(
        schema_version=str(data["schema_version"]),
        plan_id=str(data["plan_id"]),
        video_id=str(data["video_id"]),
        video_duration=float(data["video_duration"]),
        captions=captions,
        visual_style=visual_style,
        typography=typography,
        bible=bible,
        sequence_plan=sequence_plan,
        degradation=degradation,
        provenance=provenance,
        template_id=execution.get("template_id"),
        template_revision=execution.get("template_revision"),
        source_sha256=execution.get("source_sha256"),
        execution_payload=_canonical_json_bytes(execution_raw) if execution_raw is not None else None,
    )
    if execution_raw is not None:
        from dataclasses import replace
        plan = replace(plan, final_fingerprint=compute_plan_fingerprint(plan))
    return plan


def load_creative_plan(
    path: Path | str,
    *,
    verify_fingerprint: bool = True,
    skip_validation: bool = False,
) -> CreativePlan:
    """Load and validate a CreativePlan from a JSON file.

    Execution path:
        read JSON → schema gate → deserialize typed contracts →
        optional fingerprint verification → validate_creative_plan()

    Args:
        path: Path to the saved creative_plan.json file.
        verify_fingerprint: If True (default) and the file contains a `fingerprint`
            field, verify it matches the loaded content. Raises
            CreativePlanFingerprintError on mismatch.
        skip_validation: If True, bypasses validate_creative_plan() after load.
            Only use in tests that intentionally test partial or malformed plans.

    Raises:
        FileNotFoundError: path does not exist.
        CreativePlanSchemaError: schema_version is unknown or incompatible.
        CreativePlanFingerprintError: fingerprint mismatch (file corrupted or tampered).
        MissingCreativePlanAssetError: a required font asset is unavailable locally.
        ValueError: plan fails validate_creative_plan() post-load.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"CreativePlan file not found: {source}")

    raw = json.loads(source.read_bytes().decode("utf-8"))

    # Extract and remove fingerprint from the payload before deserialization
    stored_fingerprint = raw.pop("fingerprint", None)

    if verify_fingerprint and stored_fingerprint is not None:
        computed = hashlib.sha256(_canonical_json_bytes(raw)).hexdigest()
        if computed != stored_fingerprint:
            raise CreativePlanFingerprintError(
                f"CreativePlan fingerprint mismatch for {source}. "
                f"The file may be corrupted or have been modified after saving. "
                f"Expected: {stored_fingerprint!r}, got: {computed!r}."
            )

    plan = creative_plan_from_dict(raw)

    if not skip_validation:
        errors = validate_creative_plan(plan)
        if errors:
            raise ValueError(
                f"Loaded CreativePlan from {source} failed validation: "
                + "; ".join(errors)
            )

    return plan


# ---------------------------------------------------------------------------
# Asset resolution (separate from deserialization)
# ---------------------------------------------------------------------------

def resolve_creative_plan_assets(plan: CreativePlan) -> dict[str, Any]:
    """Verify all assets required for deterministic replay are locally available.

    Returns a manifest of resolved asset paths. Raises MissingCreativePlanAssetError
    if any required asset is absent. Does NOT mutate the plan.

    This is an explicit checkpoint between load and replay. Call it before passing
    the plan to creative_plan_to_layout_input() in the replay path.

    Returns:
        dict with keys:
            "primary_font": str path
            "highlight_font": str path
            "numeric_font": str | None
            "all_available": bool (always True if this returns without raising)
    """
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY

    manifest: dict[str, Any] = {
        "primary_font": None,
        "highlight_font": None,
        "numeric_font": None,
        "all_available": False,
    }

    if plan.typography is None:
        manifest["all_available"] = True
        return manifest

    typo = plan.typography

    def _check(key: str | None, role: str) -> str | None:
        if key is None:
            return None
        if key not in FONT_REGISTRY:
            raise MissingCreativePlanAssetError(
                f"Font asset required for replay is not in the local FONT_REGISTRY: "
                f"key={key!r} role={role!r}."
            )
        cfg = FONT_REGISTRY[key]
        if not cfg.path.is_file():
            raise MissingCreativePlanAssetError(
                f"Font file required for replay is missing: key={key!r} path={cfg.path} role={role!r}."
            )
        return str(cfg.path)

    manifest["primary_font"] = _check(typo.primary_font_key, "primary")
    manifest["highlight_font"] = _check(typo.highlight_font_key, "highlight")
    manifest["numeric_font"] = _check(typo.numeric_font_key, "numeric") if typo.numeric_font_key else None
    manifest["all_available"] = True
    return manifest
