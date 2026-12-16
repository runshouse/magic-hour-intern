"""Video compositor -- stitches subtitle PNGs and overlays onto source (Layer 5 Render / Compositing / Export).

Pipeline:
  1. Render each SubtitleState as a transparent PNG via SubtitleRenderer.
  2. Write a concat demuxer file mapping each PNG to its display duration.
  3. FFmpeg creates an alpha-channel subtitle video from the concat list.
  4. FFmpeg overlays the subtitle video onto the source video (or composites
     behind subjects if depth-occlusion is enabled).

Architectural Audit Note:
Layer 5 dependencies on Layer 3:
1. `magic_hour_subtitles._3_creative.placement.occlusion_policy` (MaskStabilizationStats, TemporalMaskProvider, iter_dense_masks):
   Required for foreground subject segmentation mask extraction during behind-subject compositing.
   Future refactor target: move mask rasterization contract to Layer 4/5 boundary.
2. `magic_hour_subtitles._3_creative.style.style_behavior.resolve_style_behavior`:
   Used to query `allows_behind_subject` and `progressive_reveal` capability flags.
   Future refactor target: pre-resolve capability flags on StyleConfig/RenderPolicy.
"""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Callable

from fractions import Fraction
from math import ceil

from magic_hour_subtitles._0_media.ffmpeg import exact_frame_rate, run_ffmpeg, source_preparation_filters
from magic_hour_subtitles.core.models import (
    FrameAnalysis,
    OcclusionDecision,
    StyleConfig,
    SubtitleState,
    VideoInfo,
)
from magic_hour_subtitles._3_creative.placement.occlusion_policy import (
    MaskStabilizationStats,
    TemporalMaskProvider,
    iter_dense_masks,
)
from magic_hour_subtitles._3_creative.style.style_behavior import resolve_style_behavior
from .export import validate_timeline_assets, validate_exported_video, check_has_audio

from .renderer import SubtitleRenderer
from magic_hour_subtitles._4_layout.temporal import normalise_timeline

_log = logging.getLogger(__name__)

# Every final export uses broadly playable 8-bit 4:2:0 H.264 High profile with
# the index at the front of the file. Filter graphs that composite in RGB
# (Difference blending, masked merges) would otherwise negotiate yuv444p.
def composite_frame_rate(video_info: VideoInfo, style: StyleConfig, *,
                         frame_exact_output: bool = False,
                         exact_source_rate: bool = False) -> int | Fraction | None:
    """Clock that progressive-reveal styles composite on (None: source clock).

    Screen recordings can have frame gaps, so timed text is overlaid on a
    filled constant clock of at least 30 FPS before the final export rate.
    That legacy clock is then converted to fractional export rates by the
    encoder, which shows each output frame a composite 1.5-2.4 frames old
    (measured: ~62 ms caption and picture lag at 23.98/23.16 FPS). With
    ``frame_exact_output`` fractional sources composite directly on their
    exact export rate, so no conversion follows. ``exact_source_rate`` extends
    that to whole-number rates: without it a 24 or 25 FPS source is filled to
    30 and exported there, repeating frames unevenly (visible judder). It is a
    separate flag so plans sealed without it keep their clock on replay.
    """
    if resolve_style_behavior(style).progressive_reveal:
        if frame_exact_output and (exact_source_rate or export_frame_rate(video_info) is not None):
            return exact_frame_rate(video_info.fps)
        return max(30, round(video_info.fps))
    return None


def export_frame_rate(video_info: VideoInfo) -> float | None:
    """Final constant export rate for fractional sources (None: composite clock)."""
    return video_info.fps if abs(video_info.fps - round(video_info.fps)) > 0.01 else None


def overlay_frame_clock(video_info: VideoInfo, style: StyleConfig, *,
                        frame_exact_output: bool = False,
                        exact_source_rate: bool = False) -> Fraction:
    """Exact clock on which caption states are overlaid (one owner for samplers)."""
    return exact_frame_rate(composite_frame_rate(video_info, style, frame_exact_output=frame_exact_output,
                                                 exact_source_rate=exact_source_rate)
                            or video_info.fps)


H264_EXPORT_ARGS = (
    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
    "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart",
)
AAC_EXPORT_ARGS = ("-c:a", "aac", "-b:a", "192k")


def compose(
    source_video: str | Path,
    output_path: str | Path,
    states: list[SubtitleState],
    video_info: VideoInfo,
    style: StyleConfig,
    *,
    progress_callback: Callable[[str, int, int], None] | None = None,
    behind_subject: bool = False,
    frame_analyses: list[FrameAnalysis] | None = None,
    occlusion_decisions: list[OcclusionDecision] | None = None,
    mask_dilate: int = 2,
    mask_blur: int = 5,
    occlusion_diagnostics: bool = False,
    strict_execution: bool = False,
    foreground_regions: tuple[tuple[float, float, int, int, int, int], ...] | None = None,
    foreground_alpha_clipping: bool = False,
    headline_blocks: tuple[dict, ...] | None = None,
    headline_mask_min_confidence: float = .75,
    headline_mask_max_dropout_frames: int = 2,
    frame_exact_output: bool = False,
    dense_person_matte: bool = False,
    person_matte_backend: str = "yolo",
    causal_word_reveal: bool = False,
    exact_source_rate: bool = False,
    footage_edit: dict | None = None,
) -> Path:
    """Render subtitle states and burn them onto the source video.

    Parameters
    ----------
    source_video:
        Path to the original video file.
    output_path:
        Destination path for the final subtitled video.
    states:
        Ordered list of subtitle states with timing.
    video_info:
        Metadata about the source video.
    style:
        Visual styling configuration.
    progress_callback:
        Optional ``(phase, current, total)`` callback for progress updates.
    footage_edit:
        Optional sealed footage edit (``_3_creative.motion.footage_moves``):
        its flashes light the source before captions, its whip blurs the
        finished frames (``footage_edit``).
    """
    source_video = Path(source_video)
    output_path = Path(output_path)
    if source_video.resolve() == output_path.resolve():
        raise ValueError("Input and output video paths must be different.")
    if video_info.width % 2 or video_info.height % 2:
        raise ValueError(
            f"Cannot export {video_info.width}x{video_info.height} as yuv420p H.264: "
            "both dimensions must be even. Re-encode the source to an even size first."
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    states = normalise_timeline(states, video_info.duration)
    style_behavior = resolve_style_behavior(style)
    renderer = SubtitleRenderer(video_info, style)

    tmp_base = os.environ.get("MAGIC_HOUR_TMP_DIR")
    if tmp_base and not Path(tmp_base).is_dir():
        Path(tmp_base).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="src_", dir=tmp_base) as tmp_dir, \
         tempfile.TemporaryDirectory(prefix=f".{output_path.stem}_", dir=output_path.parent) as staging_dir:
        tmp = Path(tmp_dir)
        staged_output = Path(staging_dir) / output_path.name

        # Render subtitle PNGs.
        _notify(progress_callback, "Rendering subtitle frames", 0, len(states))
        png_paths: list[Path] = []
        glyph_paths: list[Path] = []
        headline_paths, front_paths = {}, {}
        # Blocks shown together (a poster's groups) share state starts: their
        # word indices are merged, never overwritten.
        headline_membership, card_membership, layered_starts = {}, {}, set()
        for block in headline_blocks or ():
            if block.get('layered_words'):
                layered_starts.update(start for start, _ in block.get('card_states', ()))
            if block['mode'] == 'BEHIND_SUBJECT':
                for start, indices in block['states']:
                    headline_membership[start] = (*headline_membership.get(start, ()), *indices)
            # Optional flat card words (any mode); absent on older sealed plans.
            for start, indices in block.get('card_states', ()):
                card_membership[start] = (*card_membership.get(start, ()), *indices)
        # Optional stroke-only front copy of behind card words (width px, colour).
        card_outline = {start: tuple(block['front_outline']) for block in (headline_blocks or ())
                        if block.get('front_outline') for start,_ in block.get('card_states', ())}
        def blends_text(state):
            return ((state.visual_style or style).text_blend_mode == "difference"
                    or any(word.resolved_blend_mode == "difference" for word in state.rendered_words))
        blend_glyphs = any(blends_text(state) for state in states)
        for i, state in enumerate(states):
            png_path = tmp / f"state_{i:05d}.png"
            if state.start in headline_membership or state.start in card_membership:
                from PIL import Image
                head, front = renderer.render_headline_layers(state, headline_membership.get(state.start, ()),
                                                              card_membership.get(state.start, ()),
                                                              card_outline.get(state.start),
                                                              layered_cards=state.start in layered_starts)
                headline_paths[i], front_paths[i] = tmp / f"head_{i:05d}.png", tmp / f"front_{i:05d}.png"
                head.save(headline_paths[i], "PNG")
                front.save(front_paths[i], "PNG")
                Image.alpha_composite(head, front).save(png_path, "PNG", compress_level=1)
                if blend_glyphs:
                    # Card words draw normally; the difference layer has nothing here.
                    glyph_path = tmp / f"glyph_{i:05d}.png"
                    Image.new("RGBA", (video_info.width, video_info.height)).save(glyph_path, "PNG")
                    glyph_paths.append(glyph_path)
            elif blend_glyphs:
                glyph_path = tmp / f"glyph_{i:05d}.png"
                if blends_text(state):
                    support, glyphs = renderer.render_layers(state)
                else:
                    from PIL import Image
                    support, glyphs = renderer.render(state), Image.new("RGBA", (video_info.width, video_info.height))
                support.save(png_path, "PNG", compress_level=1)
                glyphs.save(glyph_path, "PNG")
                glyph_paths.append(glyph_path)
            else:
                renderer.render_to_file(state, png_path)
            png_paths.append(png_path)
            _notify(progress_callback, "Rendering subtitle frames", i + 1, len(states))

        if not png_paths:
            # No subtitles -- preserve an already playable source; otherwise
            # convert it so the output meets the same export contract.
            from magic_hour_subtitles._0_media.ffmpeg import get_video_stream_format
            from .export import PLAYABLE_PIXEL_FORMAT, PLAYABLE_VIDEO_CODEC
            source_format = get_video_stream_format(source_video)
            if (source_video.suffix.lower() == output_path.suffix.lower()
                    and source_format.codec == PLAYABLE_VIDEO_CODEC
                    and source_format.pixel_format == PLAYABLE_PIXEL_FORMAT):
                import shutil
                shutil.copy2(str(source_video), str(staged_output))
            else:
                run_ffmpeg(
                    "-y",
                    "-i", str(source_video),
                    "-map", "0:v:0",
                    "-map", "0:a?",
                    *(["-vf", ",".join(prepare)] if (prepare := source_preparation_filters(source_video)) else []),
                    *H264_EXPORT_ARGS,
                    *AAC_EXPORT_ARGS,
                    "-map_metadata", "0",
                    str(staged_output),
                )
            validate_exported_video(staged_output, video_info, require_audio=check_has_audio(source_video))
            staged_output.replace(output_path)
            return output_path

        # Validate asset integrity according to real compositor timeline contract
        validate_timeline_assets(states, png_paths)

        # Write the concat demuxer list.
        concat_path = tmp / "concat.txt"
        reveal_clock = (overlay_frame_clock(video_info, style, frame_exact_output=frame_exact_output,
                                            exact_source_rate=exact_source_rate)
                        if causal_word_reveal else None)
        _write_concat_file(concat_path, states, png_paths, video_info.duration, frame_clock=reveal_clock)

        # Create the subtitle overlay video (PNG codec with alpha).
        overlay_video = tmp / "subtitle_overlay.mkv"
        _notify(progress_callback, "Creating subtitle overlay", 0, 1)

        run_ffmpeg(
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_path),
            "-fps_mode", "vfr",
            "-c:v", "png",
            "-pix_fmt", "rgba",
            str(overlay_video),
        )
        _notify(progress_callback, "Creating subtitle overlay", 1, 1)

        glyph_video = None
        if blend_glyphs:
            validate_timeline_assets(states, glyph_paths)
            glyph_concat = tmp / "glyph_concat.txt"
            _write_concat_file(glyph_concat, states, glyph_paths, video_info.duration, frame_clock=reveal_clock)
            glyph_video = tmp / "glyph_overlay.mkv"
            run_ffmpeg("-y", "-f", "concat", "-safe", "0", "-i", str(glyph_concat),
                       "-fps_mode", "vfr", "-c:v", "png", "-pix_fmt", "rgba", str(glyph_video))

        render_fps = composite_frame_rate(video_info, style, frame_exact_output=frame_exact_output,
                                          exact_source_rate=exact_source_rate)
        picture_filters, finish_filters = [], ""
        if footage_edit:
            from .footage_edit import flash_filters, whip_filters
            clock = render_fps or min(30., max(1., video_info.fps))
            picture_filters = flash_filters(footage_edit, clock)
            finish_filters = whip_filters(footage_edit, video_info.width, clock)

        # Final overlay, optionally restoring foreground person pixels.
        _notify(progress_callback, "Compositing final video", 0, 1)
        _compose_final(
            source_video,
            overlay_video,
            staged_output,
            tmp,
            video_info,
            glyph_video=glyph_video,
            # Finalized region clipping is an approved execution operation, not
            # the legacy style family's whole-caption occlusion capability.
            behind_subject=behind_subject and (
                style_behavior.allows_behind_subject or foreground_alpha_clipping or bool(headline_blocks)
            ),
            strict_execution=strict_execution,
            foreground_regions=foreground_regions,
            foreground_alpha_clipping=foreground_alpha_clipping,
            raster_states=states,
            raster_paths=png_paths,
            headline_blocks=headline_blocks,
            headline_paths=headline_paths,
            front_paths=front_paths,
            headline_mask_min_confidence=headline_mask_min_confidence,
            headline_mask_max_dropout_frames=headline_mask_max_dropout_frames,
            dense_person_matte=dense_person_matte,
            person_matte_backend=person_matte_backend,
            frame_analyses=frame_analyses or [],
            occlusion_decisions=occlusion_decisions or [],
            mask_dilate=mask_dilate,
            mask_blur=mask_blur,
            occlusion_diagnostics=occlusion_diagnostics,
            opening_fade_seconds=(
                max(0, style.opening_fade_duration_ms if style.opening_fade_duration_ms is not None else 600) / 1000.0
                if style_behavior.progressive_reveal and style.enable_animation else 0.0
            ),
            render_fps=render_fps,
            output_fps=export_frame_rate(video_info),
            frame_exact_output=frame_exact_output,
            picture_filters=picture_filters,
            finish_filters=finish_filters,
        )
        _notify(progress_callback, "Compositing final video", 1, 1)
        validate_exported_video(staged_output, video_info, require_audio=check_has_audio(source_video))
        staged_output.replace(output_path)

    return output_path


def _compose_final(
    source_video: Path,
    overlay_video: Path,
    output_path: Path,
    temp_dir: Path,
    video_info: VideoInfo,
    *,
    behind_subject: bool,
    frame_analyses: list[FrameAnalysis],
    occlusion_decisions: list[OcclusionDecision],
    mask_dilate: int,
    mask_blur: int,
    occlusion_diagnostics: bool = False,
    opening_fade_seconds: float = 0.0,
    render_fps: float | None = None,
    output_fps: float | None = None,
    strict_execution: bool = False,
    glyph_video: Path | None = None,
    foreground_regions=None,
    foreground_alpha_clipping: bool = False,
    raster_states=None,
    raster_paths=None,
    headline_blocks=None,
    headline_paths=None,
    front_paths=None,
    headline_mask_min_confidence=.75,
    headline_mask_max_dropout_frames=2,
    frame_exact_output: bool = False,
    dense_person_matte: bool = False,
    person_matte_backend: str = "yolo",
    picture_filters: list[str] | None = None,
    finish_filters: str = "",
) -> None:
    if frame_exact_output and behind_subject and not headline_blocks:
        raise ValueError("Frame-exact output is not implemented for behind-subject compositing")
    if headline_blocks and behind_subject and not frame_analyses:
        raise ValueError("Approved headline occlusion requires its saved person masks")
    use_foreground = (
        behind_subject
        and bool(frame_analyses)
        and (any(decision.enabled for decision in occlusion_decisions) or bool(headline_blocks))
    )
    # Text coloured by the footage under it is written frame by frame too, even
    # when nothing in the video stands behind the person.
    recoloured = any(block.get("footage_tint") or block.get("footage_lift") for block in headline_blocks or ())
    if use_foreground or recoloured:
        try:
            if headline_blocks:
                _compose_headline_alpha(source_video, output_path, temp_dir, video_info,
                    frame_analyses, occlusion_decisions, None, raster_states, raster_paths,
                    mask_dilate, mask_blur, render_fps=render_fps, output_fps=output_fps,
                    opening_fade_seconds=opening_fade_seconds, headline_blocks=headline_blocks,
                    headline_paths=headline_paths, front_paths=front_paths,
                    headline_mask_min_confidence=headline_mask_min_confidence,
                    headline_mask_max_dropout_frames=headline_mask_max_dropout_frames,
                    dense_person_matte=dense_person_matte,
                    person_matte_backend=person_matte_backend,
                    frame_exact_output=frame_exact_output, picture_filters=picture_filters,
                    finish_filters=finish_filters)
                return
            if foreground_alpha_clipping:
                if glyph_video is not None or not foreground_regions or not raster_states or not raster_paths:
                    raise ValueError("Final headline alpha clipping requires approved normal RGBA rasters and regions")
                _compose_headline_alpha(source_video, output_path, temp_dir, video_info,
                    frame_analyses, occlusion_decisions, foreground_regions,
                    raster_states, raster_paths, mask_dilate, mask_blur,
                    render_fps=render_fps, output_fps=output_fps,
                    opening_fade_seconds=opening_fade_seconds, picture_filters=picture_filters,
                    finish_filters=finish_filters)
                return
            if picture_filters or finish_filters:
                raise ValueError("A footage edit needs headline or clipped compositing")
            _compose_behind_subject(
                source_video,
                overlay_video,
                output_path,
                temp_dir,
                video_info,
                frame_analyses,
                occlusion_decisions,
                mask_dilate,
                mask_blur,
                occlusion_diagnostics,
                glyph_video=glyph_video,
                foreground_regions=foreground_regions,
            )
            if occlusion_diagnostics:
                _log.info("OCCLUSION FINAL: mode=behind-subject, fallback_reason=none")
            return
        except Exception as exc:
            if strict_execution or headline_blocks:
                raise RuntimeError("Approved behind-subject execution failed; refusing to change the saved compositing decision") from exc
            _log.warning(
                "\nBehind-subject compositing unavailable; "
                f"using normal captions: {exc}"
            )
            if occlusion_diagnostics:
                _log.warning(f"OCCLUSION FINAL: mode=fallback, fallback_reason={exc}")
    if opening_fade_seconds > 0 or render_fps is not None or glyph_video is not None:
        _compose_normal(
            source_video,
            overlay_video,
            output_path,
            opening_fade_seconds=opening_fade_seconds,
            render_fps=render_fps or (video_info.fps if glyph_video is not None else None),
            output_fps=output_fps,
            glyph_video=glyph_video,
            duration_seconds=video_info.duration,
            frame_exact_output=frame_exact_output,
            picture_filters=picture_filters,
            finish_filters=finish_filters,
        )
    else:
        _compose_normal(source_video, overlay_video, output_path, duration_seconds=video_info.duration,
                        picture_filters=picture_filters, finish_filters=finish_filters)


def _compose_normal(
    source_video: Path,
    overlay_video: Path,
    output_path: Path,
    *,
    opening_fade_seconds: float = 0.0,
    render_fps: float | None = None,
    output_fps: float | None = None,
    glyph_video: Path | None = None,
    duration_seconds: float | None = None,
    frame_exact_output: bool = False,
    picture_filters: list[str] | None = None,
    finish_filters: str = "",
) -> None:
    # Fade the source picture only. Caption onsets and the audio clock remain
    # untouched, and text can reveal over the opening just as in the reference.
    source = "[0:v:0]"
    preparation = ""
    filters = source_preparation_filters(source_video)
    if render_fps is not None:
        # Fill gaps in screen recordings before applying timed text. Resampling
        # after overlay can move a future subtitle frame back in time.
        filters.append(f"fps={_rate_argument(render_fps)}")
    if opening_fade_seconds > 0:
        filters.append(f"fade=t=in:st=0:d={opening_fade_seconds:.3f}")
    # A footage edit's flashes (``footage_edit``) light the footage, not the captions.
    filters += picture_filters or []
    if filters:
        preparation = "[0:v:0]" + ",".join(filters) + "[prepared];"
        source = "[prepared]"
    run_ffmpeg(
        "-y",
        "-i", str(source_video),
        "-i", str(overlay_video),
        *(["-i", str(glyph_video)] if glyph_video is not None else []),
        "-filter_complex",
        preparation + _text_composite_filter(source, "[1:v:0]", "[2:v:0]" if glyph_video is not None else None,
                                             "[vtext];[vtext]" + finish_filters + "[vout]" if finish_filters
                                             else "[vout]"),
        "-map", "[vout]",
        "-map", "0:a?",
        # AAC priming/edit lists can advertise an end after the decoded audio.
        # Preserve that approved clock with silence; picture/word PTS stay put.
        *(["-af", f"apad=whole_dur={duration_seconds:.6f}"]
          if duration_seconds is not None and check_has_audio(source_video) else []),
        *H264_EXPORT_ARGS,
        *AAC_EXPORT_ARGS,
        "-map_metadata", "0",
        *(["-movie_timescale", "1000000"] if output_path.suffix.lower() in (".mp4", ".mov", ".m4v") else []),
        *(
            ["-fps_mode", "cfr", "-r", _rate_argument(render_fps if frame_exact_output and render_fps is not None else output_fps)]
            if output_fps is not None
            else (
                ["-fps_mode", "cfr", "-r", _rate_argument(render_fps)]
                if render_fps is not None
                else []
            )
        ),
        # Sparse alpha assets may carry a final packet longer than the source.
        # The approved source clock, never an auxiliary stream, owns the end.
        *(["-t", f"{duration_seconds:.6f}"] if duration_seconds is not None else []),
        str(output_path),
    )


def _compose_behind_subject(
    source_video: Path,
    overlay_video: Path,
    output_path: Path,
    temp_dir: Path,
    video_info: VideoInfo,
    analyses: list[FrameAnalysis],
    decisions: list[OcclusionDecision],
    mask_dilate: int,
    mask_blur: int,
    occlusion_diagnostics: bool,
    *, glyph_video: Path | None = None, foreground_regions=None,
) -> None:
    from PIL import Image

    provider = TemporalMaskProvider(
        analyses,
        output_width=video_info.width,
        output_height=video_info.height,
        dilate=mask_dilate,
        blur=mask_blur,
    )
    mask_stats = MaskStabilizationStats()
    mask_fps, frame_count, masks = iter_dense_masks(
        provider,
        decisions,
        video_info,
        stats=mask_stats,
        active_intervals=([(r[0],r[1]) for r in foreground_regions]
                          if foreground_regions is not None else None),
    )
    mask_dir = temp_dir / "foreground_masks"
    mask_dir.mkdir(parents=True, exist_ok=True)
    for frame_index, mask in enumerate(masks):
        if foreground_regions is not None:
            mask = _clip_foreground_regions(mask, frame_index / mask_fps, foreground_regions)
        Image.fromarray(mask, mode="L").save(
            mask_dir / f"mask_{frame_index:06d}.png",
            "PNG",
        )
    if occlusion_diagnostics:
        _log.info(
            "\nOCCLUSION MASKS: "
            f"requested={mask_stats.requested_frames}, "
            f"available={mask_stats.available_frames}, "
            f"temporal_reused={mask_stats.reused_frames}, "
            f"normal_fallback={mask_stats.fallback_frames}, "
            f"malformed={mask_stats.malformed_frames}"
        )

    mask_video = temp_dir / "foreground_mask.mkv"
    run_ffmpeg(
        "-y",
        "-framerate", f"{mask_fps:.6f}",
        "-i", str(mask_dir / "mask_%06d.png"),
        "-frames:v", str(frame_count),
        "-c:v", "ffv1",
        "-pix_fmt", "gray",
        str(mask_video),
    )
    run_ffmpeg(
        "-y",
        "-i", str(source_video),
        "-i", str(overlay_video),
        "-i", str(mask_video),
        *(["-i", str(glyph_video)] if glyph_video is not None else []),
        "-filter_complex",
        "[0:v:0]" + "".join(f + "," for f in source_preparation_filters(source_video))
        + (f"fps={mask_fps:g},split=2[base][foreground];" if glyph_video is not None
           else "split=2[base][foreground];")
        + _text_composite_filter("[base]", "[1:v:0]", "[3:v:0]" if glyph_video is not None else None, "[captioned]") + ";"
        "[captioned]format=gbrp[captioned_rgb];"
        "[foreground]format=gbrp[foreground_rgb];"
        "[2:v:0]format=gbrp[mask_rgb];"
        "[captioned_rgb][foreground_rgb][mask_rgb]maskedmerge,"
        "format=yuv420p[vout]",
        "-map", "[vout]",
        "-map", "0:a?",
        *H264_EXPORT_ARGS,
        *AAC_EXPORT_ARGS,
        "-map_metadata", "0",
        *(["-movie_timescale", "1000000"] if output_path.suffix.lower() in (".mp4", ".mov", ".m4v") else []),
        *(["-af", f"apad=whole_dur={video_info.duration:.6f}"] if check_has_audio(source_video) else []),
        "-t", f"{video_info.duration:.6f}",
        str(output_path),
    )


def _clip_final_headline_raster(raster, foreground_mask, region_mask):
    """Split a FINAL RGBA raster; clip every headline pixel, then leave front intact.

    No text is shaped or drawn after this operation. Region masks select the
    approved headline/decoration layer, not a new placement or styling decision.
    """
    import numpy as np
    from PIL import Image
    pixels = np.asarray(raster.convert("RGBA"))
    if foreground_mask.shape != pixels.shape[:2] or region_mask.shape != pixels.shape[:2]:
        raise ValueError("Headline raster and approved masks must have matching dimensions")
    headline, front = pixels.copy(), pixels.copy()
    alpha = pixels[..., 3].astype(np.uint16)
    selected = region_mask != 0
    headline[..., 3] = np.where(selected,
        (alpha * (255 - foreground_mask.astype(np.uint16)) + 127) // 255, 0).astype(np.uint8)
    front[..., 3] = np.where(selected, 0, pixels[..., 3])
    return Image.fromarray(headline), Image.fromarray(front)


def _compose_headline_alpha(source_video, output_path, temp_dir, video_info,
                            analyses, decisions, regions, states, raster_paths,
                            mask_dilate, mask_blur, *, render_fps, output_fps,
                            opening_fade_seconds, headline_blocks=None,
                            headline_paths=None, front_paths=None,
                            headline_mask_min_confidence=.75,
                            headline_mask_max_dropout_frames=2, dense_person_matte=False,
                            person_matte_backend="yolo", frame_exact_output=False, picture_filters=None,
                            finish_filters=""):
    """Clip cached final rasters at the frame clock, then execute normal overlay.

    Uses the same renderer-produced PNGs. Foreground support is added last.
    """
    import numpy as np
    from PIL import Image
    # An exact render clock (a rational) is sampled as a float and handed to FFmpeg as n/d.
    clock = render_fps or min(30., max(1.,video_info.fps))
    fps = float(clock)
    intervals = (_behind_intervals(headline_blocks) if headline_blocks else [(r[0],r[1]) for r in regions])
    if dense_person_matte and intervals:
        # Segmented at full resolution on every output frame with text behind
        # the speaker (sealed plan setting); tracking re-seeds after a gap.
        # A restyle of the same video reuses the cached matte (person_matte_provider).
        from magic_hour_subtitles._1_understanding.person_matte import person_matte_provider
        provider = person_matte_provider(source_video, output_width=video_info.width,
                                         output_height=video_info.height, backend=person_matte_backend,
                                         scene_cuts=[f.timestamp for f in analyses if f.scene_cut],
                                         frame_interval=1 / fps)
    else:
        provider = TemporalMaskProvider(analyses, output_width=video_info.width,
            output_height=video_info.height, dilate=mask_dilate, blur=mask_blur,
            mask_kind="person", min_confidence=headline_mask_min_confidence if headline_blocks else 0.)
    _, count, masks = iter_dense_masks(provider, decisions, replace(video_info,fps=fps),
        max_fps=fps, active_intervals=intervals, require_continuity=bool(headline_blocks),
        max_dropout_frames=headline_mask_max_dropout_frames,
        stabilization=0. if dense_person_matte else .15)
    folder = temp_dir / "clipped_caption_rasters"
    folder.mkdir()
    onsets = [s.start for s in states]
    full = np.full((video_info.height,video_info.width),255,dtype=np.uint8)
    blank = Image.new("RGBA",(video_info.width,video_info.height))
    try:
        _write_clipped_frames(masks, fps, onsets, states, raster_paths, headline_blocks, headline_paths,
                              front_paths, intervals, regions, full, blank, folder, source_video=source_video)
    finally:
        if hasattr(provider, "close"):
            provider.close()  # Releases the video; a cached matte stores what it computed.
    overlay = temp_dir / "clipped_caption_overlay.mkv"
    run_ffmpeg("-y","-framerate",_rate_argument(clock),"-i",str(folder / "caption_%06d.png"),
        "-frames:v",str(count),"-c:v","png","-pix_fmt","rgba",str(overlay))
    _compose_normal(source_video,overlay,output_path,render_fps=clock,
        output_fps=output_fps,opening_fade_seconds=opening_fade_seconds,
        duration_seconds=video_info.duration,frame_exact_output=frame_exact_output,
        picture_filters=picture_filters,finish_filters=finish_filters)


def _write_clipped_frames(masks, fps, onsets, states, raster_paths, headline_blocks, headline_paths,
                          front_paths, intervals, regions, full, blank, folder, source_video=None):
    """One clipped caption PNG per output frame, each with its person mask applied.

    Blocks with ``footage_tint`` (text colour, luma knots) recolour their
    text-coloured pixels by the brightness of the footage under them, read
    from ``source_video`` at the same frame clock; blocks with
    ``footage_lift`` ((gradient stops, luma knots, target colour) entries)
    move their pixels of each gradient's hues toward the target by it
    (``_lift_by_footage``)."""
    keyed = [(block['start'], block['end'], *block['footage_tint'])
             for block in (headline_blocks or ()) if block.get('footage_tint')]
    lifted = [(block['start'], block['end'], *lift)
              for block in (headline_blocks or ()) for lift in block.get('footage_lift', ())]
    source = _SourceFrames(source_video) if (keyed or lifted) and source_video is not None else None
    try:
        _write_frames(masks, fps, onsets, states, raster_paths, headline_blocks, headline_paths, front_paths,
                      intervals, regions, full, blank, folder, keyed, source, lifted)
    finally:
        if source is not None:
            source.close()


def _write_frames(masks, fps, onsets, states, raster_paths, headline_blocks, headline_paths, front_paths,
                  intervals, regions, full, blank, folder, keyed, source, lifted=()):
    from bisect import bisect_right
    from PIL import Image
    previous_index, raster = None, blank
    head, front = blank, blank
    for frame, mask in enumerate(masks):
        time = frame / fps
        index = bisect_right(onsets,time+1e-9)-1
        if index < 0 or time >= states[index].end:
            current = blank
        else:
            if index != previous_index:
                with Image.open(raster_paths[index]) as image:
                    raster = image.convert("RGBA")
                if headline_blocks and index in headline_paths:
                    with Image.open(headline_paths[index]) as image:
                        head = image.convert("RGBA")
                    with Image.open(front_paths[index]) as image:
                        front = image.convert("RGBA")
                previous_index = index
            current = raster
        if headline_blocks:
            active = any(start <= time < end for start,end in intervals)
            if active and current is not blank:
                if index not in headline_paths:
                    raise ValueError("Approved behind-subject block lacks its complete headline raster")
                clipped, _ = _clip_final_headline_raster(head, mask, full)
                current = Image.alpha_composite(clipped, front)
        elif (region := _clip_foreground_regions(full,time,regions)).any():
            headline, front = _clip_final_headline_raster(current,mask,region)
            # Nothing can redraw glyphs after this matte; support has never
            # been multiplied by the foreground mask and is composited last.
            current = Image.alpha_composite(headline,front)
        keys = [k for k in keyed if k[0] <= time < k[1]]
        lifts = [k for k in lifted if k[0] <= time < k[1]]
        if (keys or lifts) and source is not None and current is not blank:
            frame_bgr = source.at(time)
            if keys:
                current = _tint_by_footage(current, frame_bgr, keys)
            if lifts:
                current = _lift_by_footage(current, frame_bgr, lifts)
        current.save(folder / f"caption_{frame:06d}.png", "PNG", compress_level=1)


class _SourceFrames:
    """Source frames read forward in time, upright and at the caption size."""

    def __init__(self, video):
        from magic_hour_subtitles._0_media.frames import open_video_capture
        self.capture, self.frame, self.next_time = open_video_capture(video), None, 0.

    def at(self, time):
        import cv2
        while self.frame is None or self.next_time <= time + 1e-6:
            ok, image = self.capture.read()
            if not ok:
                break
            self.frame = image
            self.next_time = self.capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.
        return self.frame

    def close(self):
        self.capture.release()


# Text pixels within this RGB distance of a shade of the text colour are tinted.
FOOTAGE_TINT_COLOR_TOLERANCE = 12


def _footage_under_ink(image, frame_bgr):
    """(RGBA pixels of ``image``, the view of them inside the ink's bounding
    box, the footage luma 0-255 under that view); None without any ink. Only
    inked pixels can be recoloured, so the colour passes work on the view."""
    import cv2
    import numpy as np
    whole = np.array(image)
    height, width = whole.shape[:2]
    rows, cols = np.flatnonzero(whole[..., 3].any(axis=1)), np.flatnonzero(whole[..., 3].any(axis=0))
    if not len(rows):
        return None
    if frame_bgr.shape[:2] != (height, width):
        frame_bgr = cv2.resize(frame_bgr, (width, height), interpolation=cv2.INTER_AREA)
    box = np.s_[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    luma = frame_bgr[box][..., ::-1].astype(np.float32) @ np.array([.2126, .7152, .0722], np.float32)
    return whole, whole[box], luma


def _tint_by_footage(image, frame_bgr, keys):
    """``image`` with each key's text-coloured pixels recoloured by the luma
    (0-255) of the footage under them, linear between the key's (luma, RGB)
    knots; a pixel's shade (the opacity or shading its raster colour carries)
    and alpha are kept."""
    import numpy as np
    from PIL import Image
    if frame_bgr is None or (inked := _footage_under_ink(image, frame_bgr)) is None:
        return image
    whole, rgba, luma = inked
    rgb = rgba[..., :3].astype(np.float32)
    for _, _, text, knots in keys:
        text_rgb = np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
        # Rasters carry a word's opacity and shading in its colour, so a text
        # pixel is any shade of the text colour.
        shade = np.clip(rgb @ text_rgb / float(text_rgb @ text_rgb), 0., 1.)
        near = np.abs(rgb - shade[..., None] * text_rgb).max(axis=2) <= FOOTAGE_TINT_COLOR_TOLERANCE
        keyed = near & (shade > .02) & (rgba[..., 3] > 0)
        at = [knot[0] for knot in knots]
        tinted = np.stack([np.interp(luma[keyed], at, [knot[1][c] for knot in knots]) for c in range(3)], axis=1)
        rgba[keyed, :3] = np.round(shade[keyed, None] * tinted).astype(np.uint8)
    return Image.fromarray(whole, "RGBA")


def _lift_by_footage(image, frame_bgr, keys):
    """``image`` with each key's gradient-coloured pixels (hue within
    ``FOOTAGE_LIFT_HUE_DEGREES`` of its stops' hues, saturated) moved toward
    the key's target colour by the share its (luma, share) knots give the
    footage luma (0-255) under them; alpha kept (Luxe's magenta: lilac pink
    over dark footage)."""
    import colorsys
    import cv2
    import numpy as np
    from PIL import Image
    if frame_bgr is None or (inked := _footage_under_ink(image, frame_bgr)) is None:
        return image
    whole, rgba, luma = inked
    hsv = cv2.cvtColor(np.ascontiguousarray(rgba[..., :3]), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    hue, sat = hsv[..., 0] * 360. / 255., hsv[..., 1] / 255.
    rgb = rgba[..., :3].astype(np.float32)
    for _, _, stops, knots, target in keys:
        goal = np.array([int(target[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
        hues = [colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255. for i in (1, 3, 5)))[0] * 360. for _, c in stops]
        mid = sum(hues) / len(hues)
        span = max(abs(h - mid) for h in hues) + FOOTAGE_LIFT_HUE_DEGREES
        near = np.abs((hue - mid + 180.) % 360. - 180.) <= span
        keyed = near & (sat > .35) & (rgba[..., 3] > 0)
        share = np.interp(luma[keyed], [k[0] for k in knots], [k[1] for k in knots])[:, None]
        rgb[keyed] += (goal - rgb[keyed]) * share
    rgba[..., :3] = np.round(np.clip(rgb, 0, 255)).astype(np.uint8)
    return Image.fromarray(whole, "RGBA")


# A pixel within this hue (degrees) of a lifted gradient's hues is of it.
FOOTAGE_LIFT_HUE_DEGREES = 12.


def _behind_intervals(headline_blocks):
    """Merged spans of behind-subject blocks whose states have words behind the speaker.

    A state lasts until the block's next state (the last until the block end);
    states with only words in front of the speaker need no matte.
    """
    spans = []
    for block in headline_blocks:
        if block['mode'] != 'BEHIND_SUBJECT':
            continue
        rows = block['states']
        for k, (start, indices) in enumerate(rows):
            if indices:
                spans.append((start, rows[k + 1][0] if k + 1 < len(rows) else block['end']))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + 1e-9:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _clip_foreground_regions(mask, timestamp, regions):
    """Execute approved timed clips after smoothing; other text stays foreground."""
    import numpy as np
    clipped = np.zeros_like(mask)
    height, width = mask.shape
    for start,end,x0,y0,x1,y1 in regions:
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height and start < end):
            raise ValueError("Invalid approved foreground region")
        if start <= timestamp < end:
            clipped[y0:y1,x0:x1] = mask[y0:y1,x0:x1]
    return clipped


def _rate_argument(fps) -> str:
    # Exact rationals (frame-exact output) as n/d; legacy probed floats unchanged.
    if isinstance(fps, Fraction):
        return f"{fps.numerator}/{fps.denominator}"
    return f"{fps:g}"


def _text_composite_filter(source, support, glyphs, output):
    """Execute resolved RGB Difference through only the glyph alpha mask.

    Support uses ordinary alpha overlay. Difference is abs(B-F) in RGB, then
    alpha interpolation: supported_B*(1-a) + abs(original_B-F)*a.
    Support cannot change the source pixels used by Difference.
    """
    normal = source + support + "overlay=0:0:eof_action=pass:repeatlast=0"
    if glyphs is None:
        return normal + output
    # Color and mask must reach the blend on the frames the support layer is
    # shown on. Overlaying the glyphs onto a transparent copy of the base clock
    # samples them with the same framesync rule as the support overlay, so a
    # caption handoff can never show one layer's old caption with the other's
    # new one.
    return (source + "split=3[raw_base][support_base][clock_base];"
            "[support_base]" + support + "overlay=0:0:eof_action=pass:repeatlast=0:format=rgb[supported];"
            "[supported]format=gbrp[merge_base];"
            "[raw_base]format=gbrp[blend_base];"
            "[clock_base]format=rgba,lutrgb=a=0[glyph_canvas];"
            "[glyph_canvas]" + glyphs + "overlay=0:0:eof_action=pass:repeatlast=0:format=rgb,"
            "split=2[glyph_color][glyph_alpha];"
            "[glyph_alpha]alphaextract,format=gbrp[glyph_mask];"
            "[glyph_color]format=gbrp[glyph_rgb];"
            "[blend_base][glyph_rgb]blend=all_mode=difference[blended];"
            "[merge_base][blended][glyph_mask]maskedmerge" + output)


def restore_foreground_pixels(original, captioned, mask):
    """Reference alpha formulation used by the FFmpeg masked merge."""
    import numpy as np

    if original.shape != captioned.shape or original.shape[:2] != mask.shape[:2]:
        raise ValueError("Original, captioned frame, and mask dimensions must match.")
    alpha = mask.astype(np.float32) / 255.0
    if alpha.ndim == 2:
        alpha = alpha[:, :, None]
    restored = original.astype(np.float32) * alpha + captioned.astype(np.float32) * (
        1.0 - alpha
    )
    return np.rint(restored).clip(0, 255).astype(np.uint8)



def _write_concat_file(
    concat_path: Path,
    states: list[SubtitleState],
    png_paths: list[Path],
    video_duration: float,
    *, frame_clock: Fraction | None = None,
) -> None:
    """Build the FFmpeg concat demuxer input file.

    Each entry maps a PNG to a duration. Gaps between states (silence)
    are filled with the first state's blank frame (or a transparent frame
    rendered as state index 0 if the first state doesn't start at 0).
    """
    if not png_paths:
        return

    lines: list[str] = []

    blank_path = png_paths[0].parent / "blank.png"
    _ensure_blank(blank_path, png_paths[0])
    cursor = 0.0

    for state, png_path in zip(states, png_paths):
        # A sparse overlay otherwise rounds onto a preceding output frame.
        # Sample causally: a word may first appear on the first frame AT/AFTER
        # its onset. Legacy saved plans omit frame_clock and retain their clock.
        start, end = state.start, state.end
        if frame_clock is not None:
            rate = float(frame_clock)
            start = ceil(start * rate - 1e-8) / rate
            end = ceil(end * rate - 1e-8) / rate
            if end <= start:
                continue
        gap = start - cursor
        if gap > 0:
            lines.append(f"file '{_escape_path(blank_path)}'")
            lines.append("option framerate 1000")
            lines.append(f"duration {gap:.6f}")

        duration = end - start
        lines.append(f"file '{_escape_path(png_path)}'")
        # PNG's default 25 FPS rounds concat timestamps to 40 ms. The MKV
        # overlay supports millisecond timestamps; retain sparse VFR states.
        lines.append("option framerate 1000")
        lines.append(f"duration {duration:.6f}")
        cursor = end

    # After the last subtitle, show blank for the remainder of the video
    remaining = video_duration - cursor
    if remaining > 0:
        lines.append(f"file '{_escape_path(blank_path)}'")
        lines.append("option framerate 1000")
        lines.append(f"duration {remaining:.6f}")

    # Concat demuxer requires a trailing entry without duration -- use blank
    lines.append(f"file '{_escape_path(blank_path)}'")
    lines.append("option framerate 1000")

    concat_path.write_text("\n".join(lines), encoding="utf-8")


def _render_blank(blank_path: Path, sample_png: Path) -> None:
    """Create a transparent blank PNG matching the video dimensions."""
    if blank_path.exists():
        return
    from PIL import Image
    # Read sample to get dimensions
    with Image.open(str(sample_png)) as sample:
        w, h = sample.size
    blank = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    blank.save(str(blank_path), "PNG")


def _ensure_blank(blank_path: Path, sample_png: Path) -> None:
    if not blank_path.exists():
        _render_blank(blank_path, sample_png)


def _escape_path(p: Path) -> str:
    """Escape single quotes in paths for the concat demuxer."""
    return str(p).replace("'", "'\\''")


def _notify(
    cb: Callable[[str, int, int], None] | None,
    phase: str,
    current: int,
    total: int,
) -> None:
    if cb is not None:
        cb(phase, current, total)
