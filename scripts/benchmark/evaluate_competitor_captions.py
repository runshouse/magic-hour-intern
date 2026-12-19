"""Evaluation-only Original/Magic Hour/competitor caption benchmark.

This module is deliberately outside the production package. It observes the
existing pipeline and CreativePlan contracts, then creates comparison media and
review artifacts. It must not be imported by production code.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path
from statistics import mean, median
from typing import Any
from unittest.mock import patch

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from magic_hour_subtitles._0_media.ffmpeg import get_video_info
from magic_hour_subtitles._0_media.ffmpeg import get_ffmpeg_exe
from magic_hour_subtitles._3_creative.creative_plan import CreativePlan
from magic_hour_subtitles._3_creative.creative_plan_io import save_creative_plan
from magic_hour_subtitles._3_creative.creative_plan_replay import build_states_from_creative_plan
from magic_hour_subtitles._3_creative.planning.creative_plan_compiler import compile_creative_plan
from magic_hour_subtitles.core.contracts import CaptionStyleMode
from magic_hour_subtitles.core.models import LayoutConfig, PipelineConfig, StyleConfig
from magic_hour_subtitles.pipeline import run_pipeline


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "benchmarks" / "manifests" / "competitor" / "captions.json"
REPORT_ROOT = ROOT / "benchmarks" / "generated" / "competitor" / "reports"
COMPARISON_ROOT = ROOT / "benchmarks" / "generated" / "competitor" / "comparisons"
COMPETITOR_ROOT = ROOT / "benchmarks" / "competitor_outputs"


def jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return jsonable(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, set)):
        return [jsonable(v) for v in value]
    if hasattr(value, "value"):
        return jsonable(value.value)
    if hasattr(value, "name") and not isinstance(value, (str, bytes)):
        return value.name
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def load_manifest() -> dict[str, Any]:
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    clips = payload.get("clips")
    if not isinstance(clips, list) or not clips:
        raise ValueError("competitor benchmark manifest must contain clips")
    ids = [clip.get("id") for clip in clips]
    if len(ids) != len(set(ids)) or any(not isinstance(item, str) for item in ids):
        raise ValueError("manifest clip ids must be unique strings")
    return payload


def discover_vendors(clip_id: str) -> dict[str, Path]:
    result: dict[str, Path] = {}
    if not COMPETITOR_ROOT.is_dir():
        return result
    for vendor_dir in sorted(p for p in COMPETITOR_ROOT.iterdir() if p.is_dir()):
        candidate = vendor_dir / f"{clip_id}.mp4"
        if candidate.is_file():
            result[vendor_dir.name] = candidate
    return result


def media_info(path: Path) -> dict[str, Any]:
    info = get_video_info(path)
    return {
        "path": str(path),
        "width": info.width,
        "height": info.height,
        "fps": info.fps,
        "duration_seconds": round(info.duration, 4),
    }


def _magic_hour_run(clip: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    source = ROOT / "assets" / "inputs" / clip["source"]
    clip_dir = output_dir / clip["id"]
    clip_dir.mkdir(parents=True, exist_ok=True)
    output_video = clip_dir / "magic_hour.mp4"
    plan_path = clip_dir / "creative_plan.json"
    diagnostics: list[Any] = []
    captured: list[CreativePlan] = []
    original_compile = compile_creative_plan

    def capture_plan(*args: Any, **kwargs: Any) -> CreativePlan:
        plan = original_compile(*args, **kwargs)
        captured.append(plan)
        return plan

    config = PipelineConfig(
        input_video=source,
        output_video=output_video,
        style=StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC),
        layout=LayoutConfig(),
        dynamic_captions=True,
        smart_placement=True,
        caption_diagnostics=True,
    )
    with patch(
        "magic_hour_subtitles._3_creative.planning.creative_plan_compiler.compile_creative_plan",
        side_effect=capture_plan,
    ):
        run_pipeline(config, diagnostics_callback=diagnostics.append)
    if not captured:
        raise RuntimeError(f"Magic Hour did not produce a CreativePlan for {clip['id']}")

    plan = captured[0]
    save_creative_plan(plan, plan_path)
    vinfo = get_video_info(source)
    cuts = plan.provenance.diagnostics.get("cut_timestamps", ()) if plan.provenance else ()
    states = build_states_from_creative_plan(plan, vinfo, cut_timestamps=cuts)
    diag = diagnostics[-1] if diagnostics else None
    creative = getattr(diag, "creative_diagnostics", {}) if diag else {}
    plan_captions = []
    emphasis_rows = []
    for caption in plan.captions:
        plan_captions.append({
            "caption_index": caption.caption_index,
            "start": caption.start,
            "end": caption.end,
            "words": list(caption.words),
            "word_starts": list(caption.word_starts),
            "word_ends": list(caption.word_ends),
            "primary_span": list(caption.primary_span),
            "keyword_spans": [list(span) for span in caption.keyword_spans],
            "word_roles": list(caption.word_roles),
            "prominence_reasons": list(caption.prominence_reasons),
            "placement": jsonable(caption.placement),
        })
        emphasized = sorted(set(caption.primary_span).union(
            index for span in caption.keyword_spans for index in span
        ))
        emphasis_rows.append({
            "caption_index": caption.caption_index,
            "text": " ".join(caption.words),
            "emphasized_words": [caption.words[i] for i in emphasized if i < len(caption.words)],
            "word_roles": list(caption.word_roles),
            "prominence_reasons": list(caption.prominence_reasons),
        })
    timing = reveal_delay_report(plan, states)
    report = {
        "clip": clip,
        "source": media_info(source),
        "magic_hour_output": media_info(output_video),
        "caption_count": len(plan.captions),
        "state_count": len(states),
        "creative_plan": {"plan_id": plan.plan_id, "schema_version": plan.schema_version},
        "captions": plan_captions,
        "emphasis_review": emphasis_rows,
        "timing_lag": timing,
        "creative_diagnostics": jsonable(creative),
        "speaker_analysis": speaker_analysis(clip),
    }
    (clip_dir / "magic_hour_diagnostics.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


def reveal_delay_report(plan: CreativePlan, states: list[Any]) -> dict[str, Any]:
    """Compare canonical word starts with existing visual_reveal_time fields."""
    delays: list[dict[str, Any]] = []
    for caption in plan.captions:
        for index, (word, start) in enumerate(zip(caption.words, caption.word_starts)):
            matches = [
                rw.visual_reveal_time
                for state in states
                for rw in state.rendered_words
                if rw.text == word and abs(rw.aligned_start - start) <= 1e-4 and rw.opacity > 0
            ]
            visible = min(matches) if matches else None
            if visible is not None:
                delays.append({
                    "caption_index": caption.caption_index,
                    "word_index": index,
                    "word": word,
                    "canonical_word_start": start,
                    "visual_reveal_time": visible,
                    "reveal_delay_ms": round((visible - start) * 1000, 3),
                })
    values = [row["reveal_delay_ms"] for row in delays]
    if not values:
        return {"available": False, "reason": "no rendered visual_reveal_time fields matched canonical words"}
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, max(0, math.ceil(len(ordered) * 0.9) - 1))]
    return {
        "available": True,
        "word_count": len(values),
        "mean_ms": round(mean(values), 3),
        "median_ms": round(median(values), 3),
        "p90_ms": round(p90, 3),
        "max_ms": round(max(values), 3),
        "large_positive_delay_count_over_100ms": sum(value > 100 for value in values),
        "words": delays,
    }


def speaker_analysis(clip: dict[str, Any]) -> dict[str, Any]:
    conversation = clip["case"] == "interview_conversation"
    return {
        "conversation_case": conversation,
        "speaker_identity_available": False,
        "current_signal": "CreativePlan captions contain speech timing and visual placement, but no speaker_id or diarization identity.",
        "minimum_future_signal": "Stable diarized speaker labels aligned to caption spans, plus tracked face/person observations when visible.",
        "future_mapping": "Map speaker labels to observed subject regions or tracked identities; do not hardcode left/right positions.",
    }


def _filter_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def create_comparison(clip: dict[str, Any], magic: Path, vendors: dict[str, Path], output: Path) -> dict[str, Any]:
    source = ROOT / "assets" / "inputs" / clip["source"]
    columns = [("Original", source), ("Magic Hour", magic), *sorted(vendors.items())]
    width, height = 640, 360
    filters = []
    for index, (label, _) in enumerate(columns):
        escaped = _filter_escape(label)
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"drawbox=x=8:y=8:w={max(120, len(label) * 12)}:h=32:color=black@0.70:t=fill,"
            f"drawtext=text='{escaped}':x=16:y=15:fontsize=18:fontcolor=white[v{index}]"
        )
    joined = "".join(f"[v{i}]" for i in range(len(columns)))
    filters.append(f"{joined}hstack=inputs={len(columns)}:shortest=1[vout]")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [get_ffmpeg_exe(), "-y"]
    for _, path in columns:
        command.extend(["-i", str(path)])
    command.extend([
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac",
        "-shortest", str(output),
    ])
    subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    source_info = media_info(source)
    durations = {"Original": source_info["duration_seconds"], "Magic Hour": media_info(magic)["duration_seconds"]}
    for vendor, path in vendors.items():
        durations[vendor] = media_info(path)["duration_seconds"]
    return {
        "columns": [label for label, _ in columns],
        "cell_size": [width, height],
        "geometry_policy": "letterbox/pad to 640x360; no crop or stretch; source audio only",
        "durations_seconds": durations,
        "duration_delta_from_original_seconds": {
            label: round(duration - source_info["duration_seconds"], 4)
            for label, duration in durations.items()
        },
        "output": str(output),
    }


def _letterbox(frame: Any, width: int = 480, height: int = 270) -> Any:
    import cv2
    h, w = frame.shape[:2]
    scale = min(width / w, height / h)
    resized = cv2.resize(frame, (max(1, round(w * scale)), max(1, round(h * scale))))
    canvas = __import__("numpy").zeros((height, width, 3), dtype=resized.dtype)
    y = (height - resized.shape[0]) // 2
    x = (width - resized.shape[1]) // 2
    canvas[y:y + resized.shape[0], x:x + resized.shape[1]] = resized
    return canvas


def _frame(path: Path, timestamp: float) -> Any:
    import cv2
    capture = cv2.VideoCapture(str(path))
    capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp) * 1000)
    ok, frame = capture.read()
    capture.release()
    return frame if ok else None


def create_review_artifacts(clip: dict[str, Any], report: dict[str, Any], vendors: dict[str, Path]) -> None:
    import cv2
    import numpy as np
    source = ROOT / "assets" / "inputs" / clip["source"]
    clip_dir = REPORT_ROOT / clip["id"]
    clip_dir.mkdir(parents=True, exist_ok=True)
    duration = report["source"]["duration_seconds"]
    timestamps = [duration * fraction for fraction in (0.25, 0.5, 0.75)]
    comparison_paths = [("Original", source), ("Magic Hour", Path(report["magic_hour_output"]["path"]))]
    comparison_paths.extend(sorted(vendors.items()))
    for index, timestamp in enumerate(timestamps, 1):
        tiles = []
        for label, path in comparison_paths:
            frame = _frame(path, timestamp)
            if frame is None:
                continue
            tile = _letterbox(frame)
            cv2.putText(tile, label, (12, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
            tiles.append(tile)
        if tiles:
            cv2.imwrite(str(clip_dir / f"contact_{index:02d}.jpg"), np.hstack(tiles))

    diagnostics = report.get("creative_diagnostics", {})
    placements = diagnostics.get("placements", []) if isinstance(diagnostics, dict) else []
    occupancy = diagnostics.get("occupancy", {}) if isinstance(diagnostics, dict) else {}
    review_frame = _frame(source, duration * 0.5)
    if review_frame is not None:
        height, width = review_frame.shape[:2]
        for item in placements:
            bbox = item.get("visual_bbox")
            if isinstance(bbox, list) and len(bbox) == 4:
                left, top, right, bottom = [round(float(value)) for value in bbox]
                cv2.rectangle(review_frame, (left, top), (right, bottom), (0, 255, 0), 3)
                cv2.putText(review_frame, str(item.get("anchor", "selected")), (left, max(20, top - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        for region in occupancy.get("regions", []) if isinstance(occupancy, dict) else []:
            rect = region.get("rect")
            if isinstance(rect, (list, tuple)) and len(rect) == 4:
                x, y, w, h = [round(float(v)) for v in rect]
                cv2.rectangle(review_frame, (x, y), (x + w, y + h), (0, 0, 255), 2)
        cv2.imwrite(str(clip_dir / "placement_review_midpoint.jpg"), review_frame)


def run(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    clips = manifest["clips"]
    print("Canonical benchmark clips:")
    for clip in clips:
        source = ROOT / "assets" / "inputs" / clip["source"]
        print(f"- {clip['id']}: {source.name} ({clip['case']})")
    if args.list:
        return 0
    if args.all or args.run_magic_hour:
        REPORT_ROOT.mkdir(parents=True, exist_ok=True)
        for clip in clips:
            print(f"Running Magic Hour evaluation: {clip['id']}")
            _magic_hour_run(clip, REPORT_ROOT / "magic_hour")
    for clip in clips:
        report_path = REPORT_ROOT / "magic_hour" / clip["id"] / "magic_hour_diagnostics.json"
        if not report_path.is_file():
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        vendors = discover_vendors(clip["id"])
        if args.all or args.compare:
            comparison = COMPARISON_ROOT / f"{clip['id']}.mp4"
            metadata = create_comparison(clip, Path(report["magic_hour_output"]["path"]), vendors, comparison)
            (REPORT_ROOT / clip["id"] / "comparison.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        if args.all or args.review:
            create_review_artifacts(clip, report, vendors)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="Print and validate the canonical clip set")
    parser.add_argument("--run-magic-hour", action="store_true", help="Run current Magic Hour only and capture diagnostics")
    parser.add_argument("--compare", action="store_true", help="Create available Original/Magic Hour/vendor comparisons")
    parser.add_argument("--review", action="store_true", help="Create contact sheets and placement review images")
    parser.add_argument("--all", action="store_true", help="Run Magic Hour, comparisons, and review artifacts")
    args = parser.parse_args()
    if not (args.list or args.run_magic_hour or args.compare or args.review or args.all):
        parser.error("choose --list, --run-magic-hour, --compare, --review, or --all")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
