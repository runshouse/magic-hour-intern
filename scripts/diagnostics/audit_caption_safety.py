"""Audit sealed caption geometry and source-text evidence without changing placement.

Run with an explicit real source and its production CreativePlan. Reports and
annotated, timestamp-matched frames belong in an ignored output directory.
Source-text detections are shadow evidence, not placement inputs or ground truth.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import av
from PIL import Image, ImageDraw

from magic_hour_subtitles._0_media.identity import media_sha256
from magic_hour_subtitles._1_understanding.analysis_bundle import build_analysis_bundle
from magic_hour_subtitles._1_understanding.occupancy.detectors.source_text import SourceTextRegionDetector
from magic_hour_subtitles._3_creative.creative_plan_io import load_creative_plan
from magic_hour_subtitles._3_creative.motion.keyframe_motion import motion_extent, resolve_motion_preset
from magic_hour_subtitles._3_creative.style.template_registry import TEMPLATE_CATALOG
from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
from magic_hour_subtitles.core.models import VisionConfig


def frame_timing(source):
    with av.open(str(source)) as container:
        stream = container.streams.video[0]
        rate = str(stream.average_rate)
        timestamps = [float(frame.pts * frame.time_base) for frame in container.decode(stream)]
    gaps = [b-a for a,b in zip(timestamps, timestamps[1:])]
    return dict(average_rate=rate, frames=len(timestamps), timestamps=timestamps,
                distinct_gaps=sorted({round(gap, 6) for gap in gaps}), max_gap=max(gaps, default=0.))


def footprint(state, style):
    return measure_rendered_state_bounds(style, state)


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def audit(plan_path, source, output):
    output.mkdir(parents=True, exist_ok=True)
    plan = load_creative_plan(plan_path)
    if media_sha256(source) != plan.source_sha256:
        raise ValueError('Source identity differs from the sealed plan')
    video, style = plan.execution_video_info, plan.execution_style
    started = time.perf_counter()
    bundle = build_analysis_bundle(source, video, VisionConfig()).bundle
    evidence = list(bundle.frame_analysis)
    shadow_started = time.perf_counter()
    regions = SourceTextRegionDetector().detect(evidence, video)
    shadow_seconds = time.perf_counter()-shadow_started
    rows, renderer = [], SubtitleRenderer(video, style)
    template = TEMPLATE_CATALOG.get(plan.template_id or '')
    extent = (motion_extent(resolve_motion_preset(template.keyframe_motion))
              if template is not None and template.keyframe_motion else None)
    for index, caption in enumerate(plan.captions):
        stop = plan.captions[index+1].start if index+1 < len(plan.captions) else video.duration
        group = [s for s in plan.approved_states if caption.start-.001 <= s.start < stop-.001]
        placement = caption.placement.placement if caption.placement else None
        reserve = plan.execution_data.get('execution_safety', {}).get('keyframe_motion', {}).get('reservations', {}).get(f'caption[{index}]')
        if reserve is None and placement and extent:
            pad = extent.padding(placement.width, placement.height,
                                 style.font_size*max(1., style.editorial_scale, style.normal_scale))
            reserve = (placement.x-pad[0], placement.y-pad[1],
                       placement.x+placement.width+pad[2], placement.y+placement.height+pad[3])
        frames_outside, reserve_violations, raster_violations, face_intersections = [], [], [], []
        for state in group:
            ink = renderer.render(state).getchannel('A').getbbox()
            if ink and reserve and (ink[0] < reserve[0] or ink[1] < reserve[1] or ink[2] > reserve[2] or ink[3] > reserve[3]):
                raster_violations.append(state.start)
            box = footprint(state, style)
            if box is None:
                continue
            if box[0] < 0 or box[1] < 0 or box[2] > video.width or box[3] > video.height:
                frames_outside.append(state.start)
            if reserve and (box[0] < reserve[0] or box[1] < reserve[1] or box[2] > reserve[2] or box[3] > reserve[3]):
                reserve_violations.append(state.start)
            previous = [f for f in evidence if f.timestamp <= state.start]
            frame = previous[-1] if previous else evidence[0] if evidence else None
            if frame and any(intersects(box, (d.box[0]*video.width,d.box[1]*video.height,
                                             d.box[2]*video.width,d.box[3]*video.height))
                             for d in frame.face_directions if d.confidence >= .7):
                face_intersections.append(state.start)
        rows.append(dict(caption=index, text=' '.join(caption.words), states=len(group),
                         degraded=bool(caption.placement and caption.placement.degraded),
                         reason=caption.placement.fallback_reason if caption.placement else None,
                         outside_frame=frames_outside, outside_reservation=reserve_violations,
                         raster_outside_reservation=raster_violations,
                         face_intersections=face_intersections, reservation=reserve))
    timing = frame_timing(source)
    report = dict(source=str(source), source_sha256=plan.source_sha256, template=plan.template_id,
                  captions=rows, timing=timing, shadow_seconds=shadow_seconds,
                  source_text_regions=[vars(region) for region in regions],
                  shadow_mode=True, human_acceptance='pending', audit_seconds=time.perf_counter()-started,
                  execution_safety=plan.execution_data.get('execution_safety', {}))
    (output/'metrics.json').write_text(json.dumps(report, indent=2, default=str)+'\n', encoding='utf-8')
    # Review both detector hits and evenly spaced frames (to expose missed text).
    targets = sorted({round(video.duration*f, 3) for f in (.02,.25,.5,.75,.95)} |
                     {round((r.t_start+r.t_end)/2, 3) for r in regions} |
                     {round(r['face_intersections'][0], 3) for r in rows if r['face_intersections']})
    tiles = []
    with av.open(str(source)) as container:
        position = 0
        for frame in container.decode(video=0):
            t = float(frame.pts * frame.time_base)
            if position >= len(targets):
                break
            if t < targets[position]:
                continue
            image = frame.to_image().convert('RGBA')
            state = next((s for s in plan.approved_states if s.start <= t < s.end), None)
            if state:
                image = Image.alpha_composite(image, renderer.render(state))
            draw = ImageDraw.Draw(image)
            previous = [f for f in evidence if f.timestamp <= t]
            sampled = previous[-1] if previous else evidence[0] if evidence else None
            for face in sampled.face_directions if sampled else ():
                if face.confidence >= .7:
                    rect = tuple(v*(video.width if i%2==0 else video.height) for i,v in enumerate(face.box))
                    draw.rectangle(rect, outline='magenta', width=3)
            for region in regions:
                if region.t_start <= t <= region.t_end:
                    rect = tuple(v*(video.width if i%2==0 else video.height) for i,v in enumerate(region.rect))
                    draw.rectangle(rect, outline='yellow', width=4)
            draw.text((12,12), f'{t:.3f}s | yellow: text hypothesis | magenta: sampled face', fill='yellow', stroke_width=2, stroke_fill='black')
            image.convert('RGB').save(output/f'frame-{targets[position]:.3f}.jpg')
            image.thumbnail((360,640) if video.height>video.width else (640,360))
            tiles.append(image.convert('RGB'))
            position += 1
    width = max((t.width for t in tiles), default=1)
    height = max((t.height for t in tiles), default=1)
    sheet = Image.new('RGB', (width*3,height*((len(tiles)+2)//3)), 'black')
    for index,tile in enumerate(tiles):
        sheet.paste(tile, ((index%3)*width,(index//3)*height))
    sheet.save(output/'gallery.jpg')
    print(json.dumps(dict(captions=len(rows), outside_frame=sum(bool(r['outside_frame']) for r in rows),
                         outside_reservation=sum(bool(r['outside_reservation']) for r in rows),
                         face_intersections=sum(bool(r['face_intersections']) for r in rows),
                         shadow_regions=len(regions), shadow_seconds=shadow_seconds), indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit(args.plan, args.source, args.output)


if __name__ == '__main__':
    main()
