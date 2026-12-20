import numpy as np

from magic_hour_subtitles._3_creative.style.readability import apply_bright_backdrop_shadow
from magic_hour_subtitles._3_creative.style.template_registry import TEMPLATE_CATALOG
from magic_hour_subtitles.core.models import FrameAnalysis, RenderedWord, StyleConfig, SubtitleState, VideoInfo

VIDEO = VideoInfo(1920, 1080, 30, 4.)


def frames(level):
    gray = np.full((90, 160), level, dtype=np.uint8)
    empty = np.zeros((90, 160), np.uint8)
    return [FrameAnalysis(t, int(t * 30), 160, 90, empty, empty, empty, gray_map=gray) for t in (.3, 1., 2.3, 3.)]


def test_dark_backdrop_only_over_bright_backgrounds_for_whole_blocks():
    word = RenderedWord('wow', 960, 700)
    states = [SubtitleState([word], .2, 1.8), SubtitleState([word], 2.2, 3.8)]
    boxes = [[(900, 650, 1020, 720)]] * 2
    bright, records = apply_bright_backdrop_shadow(states, StyleConfig(), VIDEO, frames(230), boxes, [0, 1])
    assert all(s.visual_style.black_glow_enabled and s.visual_style.black_glow_color == (0, 0, 0)
               and s.visual_style.shadow_alpha >= 230 for s in bright)
    assert {r['treatment'] for r in records} == {'dark-backdrop'}
    dark, _ = apply_bright_backdrop_shadow(states, StyleConfig(), VIDEO, frames(30), boxes, [0, 1])
    assert all(s.visual_style is None for s in dark)


def test_only_white_text_templates_opt_in():
    assert {k for k, v in TEMPLATE_CATALOG.items() if v.bright_backdrop_shadow} == {'sara', 'ezra', 'glow_script', 'pastor', 'spotlight', 'caret'}
