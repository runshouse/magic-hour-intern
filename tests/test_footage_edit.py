"""Footage edits (Luxe): whip blurs and exposure flashes on cuts."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from magic_hour_subtitles._3_creative.motion import footage_moves as moves
from magic_hour_subtitles._3_creative.style.keyword_card_treatments import LUXE
from magic_hour_subtitles._5_render import footage_edit

MOTION = LUXE.footage


def analyses(cuts=(4., 8.), duration=12.):
    return [SimpleNamespace(timestamp=t / 10, scene_cut=any(abs(t / 10 - c) < 1e-9 for c in cuts))
            for t in range(int(duration * 10))]


def test_cuts_alternate_whip_and_flash_starting_with_a_whip():
    edit = moves.plan_footage_moves(analyses(cuts=(4., 8., 10.)), 12., MOTION)
    assert [w[0] for w in edit["whips"]] == [4., 10.] and [f[0] for f in edit["flashes"]] == [8.]


def test_no_cuts_no_edit():
    assert moves.plan_footage_moves(analyses(cuts=()), 12., MOTION) == {"whips": (), "flashes": ()}


def test_whip_filters_peak_on_the_cut_frame():
    text = footage_edit.whip_filters({"whips": ((2., .1, .1, 20.),)}, 1000, 30.)
    parts = {float(part.split("radius=")[1].split(":")[0]): part for part in text.split(",dblur")}
    assert len(parts) == 4 and max(parts) == 100.  # one filter per strength: the cut frame, then 3 each side
    assert parts[100.].count("between") == 1 and "between(t,1.983333" in parts[100.]
    assert all(part.count("between") == 2 for radius, part in parts.items() if radius < 100.)
    assert footage_edit.whip_filters(None, 1000, 30.) == ""


def test_flash_filters_peak_on_the_cut_and_fade_out():
    filters = footage_edit.flash_filters({"flashes": ((2., .2, .5),)}, 30.)
    amounts = [float(f.split("*")[1].split("'")[0]) for f in filters]
    assert amounts[0] == .5 and amounts == sorted(amounts, reverse=True) and len(filters) == 6
    assert "between(t,1.983333" in filters[0] and footage_edit.flash_filters(None, 30.) == []


def test_filters_do_not_multiply_with_the_cuts(tmp_path):
    """One filter per cut frame overflowed the Windows command line at about
    45 cuts and held a frame buffer each; a long graph goes through a file."""
    from magic_hour_subtitles._0_media.ffmpeg import MAX_INLINE_FILTER_GRAPH, get_video_info, run_ffmpeg
    edit = {"whips": tuple((i + .25, .17, .12, 20.) for i in range(300)),
            "flashes": tuple((i + .75, .2, .5) for i in range(300))}
    flashes, whips = footage_edit.flash_filters(edit, 30.), footage_edit.whip_filters(edit, 1080, 30.)
    assert len(flashes) <= 8 and whips.count("dblur") <= 8
    graph = "[0:v]" + ",".join([*flashes, whips]) + "[v]"
    assert len(graph) > 32767 > MAX_INLINE_FILTER_GRAPH
    output = tmp_path / "many.mp4"
    run_ffmpeg("-y", "-f", "lavfi", "-i", "testsrc=size=64x96:rate=30:duration=1", "-filter_complex", graph,
               "-map", "[v]", "-pix_fmt", "yuv420p", str(output))
    assert abs(get_video_info(output).duration - 1.) < .05


def test_the_timing_of_many_cuts_stays_within_ffmpegs_expression_depth():
    """FFmpeg 9 allows 100 levels; "a+b+c..." is one level per term."""
    import ast

    def depth(node):
        return 1 + max((depth(child) for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)), default=0)
    edit = {"whips": (), "flashes": tuple((float(i), .2, .5) for i in range(3000))}
    for text in footage_edit.flash_filters(edit, 30.):
        enable = text.split("enable='")[1].rstrip("'")
        assert enable.count("between") >= 2999 and depth(ast.parse(enable, mode="eval").body) < 50


@pytest.mark.parametrize("version, option", [
    ("4.4.2-0ubuntu0.22.04.1", "-filter_complex_script"), ("6.1.1-3ubuntu5", "-filter_complex_script"),
    ("7.1-essentials_build-www.gyan.dev", "-/filter_complex"), ("n9.0.2-17-g2a571b6068-20260930", "-/filter_complex"),
    ("N-118193-g5f38c82536", "-/filter_complex")])
def test_a_long_filter_graph_uses_the_option_the_ffmpeg_build_has(version, option):
    from magic_hour_subtitles._0_media.ffmpeg import _graph_file_option
    assert _graph_file_option(version) == option


def test_edited_frames_keep_their_size_and_clock(tmp_path):
    from magic_hour_subtitles._0_media.ffmpeg import get_video_info, run_ffmpeg
    edit = {"whips": ((.3, .1, .1, 20.),), "flashes": ((.6, .2, .5),)}
    output = tmp_path / "edited.mp4"
    run_ffmpeg("-y", "-f", "lavfi", "-i", "testsrc=size=64x96:rate=30:duration=1",
               "-vf", ",".join([*footage_edit.flash_filters(edit, 30.), footage_edit.whip_filters(edit, 64, 30.)]),
               "-pix_fmt", "yuv420p", str(output))
    info = get_video_info(output)
    assert (info.width, info.height) == (64, 96) and abs(info.duration - 1.) < .05


def test_a_saved_plan_keeps_the_footage_edit():
    import json
    from magic_hour_subtitles._3_creative.creative_plan_io import _execution_decode, _execution_encode
    edit = moves.plan_footage_moves(analyses(), 12., MOTION)
    saved = json.loads(json.dumps(_execution_encode({"footage_edit": edit})))
    assert _execution_decode(saved)["footage_edit"] == edit
