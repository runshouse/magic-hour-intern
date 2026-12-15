import numpy as np
from dataclasses import replace

from magic_hour_subtitles._3_creative.style.readability import apply_bright_backdrop_halo, apply_bright_backdrop_shadow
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


def line(*texts, color='#FFFFFF', **fields):
    return [RenderedWord(text, 960, 700, visual_reveal_time=.2 * i, resolved_color=color, **fields)
            for i, text in enumerate(texts, 1)]


def halo(states, analyses, spans=(), box=(900, 650, 1020, 720)):
    regions = [[box] * len(s.rendered_words) for s in states]
    plain = StyleConfig(font_size=60, white_glow_enabled=True, shadow_alpha=0, black_glow_enabled=False,
                        optical_core_glow_enabled=False)
    return apply_bright_backdrop_halo(states, plain, VIDEO, analyses, regions, spans)


def test_soft_halo_belongs_to_hush_and_luxe():
    assert {k for k, v in TEMPLATE_CATALOG.items() if v.bright_backdrop_halo} == {'hush', 'luxe'}
    assert not any(v.bright_backdrop_halo and v.bright_backdrop_shadow for v in TEMPLATE_CATALOG.values())


def test_white_words_on_bright_footage_get_one_soft_halo_without_a_hard_edge():
    built = line('really', 'happy')
    states = [SubtitleState(built[:1], .2, .4), SubtitleState(built, .4, 1.8)]
    lit, records = halo(states, frames(230))
    assert [s.rendered_words for s in lit] == [s.rendered_words for s in states]
    for state in lit:
        style = state.visual_style
        assert (style.shadow_alpha, style.shadow_offset, style.shadow_blur) == (230, 0, 7.2)
        assert not style.white_glow_enabled  # it would wash the halo out
        assert not style.black_glow_enabled and not style.optical_core_glow_enabled
    assert [r['treatment'] for r in records] == ['soft-halo'] and records[0]['text'] == 'really happy'
    plain, records = halo(states, frames(90))
    assert plain == states and [r['treatment'] for r in records] == ['authored']


def test_a_phrase_that_builds_up_switches_as_a_whole():
    """Only its second word sits on the bright half; the first must not change when that word appears."""
    analyses = frames(30)
    for frame in analyses:
        frame.gray_map[:, 80:] = 230
    built = line('really', 'happy')
    states = [SubtitleState(built[:1], .2, .4), SubtitleState(built, .4, 1.8), SubtitleState(line('then'), 2.2, 3.)]
    regions = [[(100, 650, 300, 720)], [(100, 650, 300, 720), (1200, 650, 1700, 720)], [(100, 650, 300, 720)]]
    lit, _ = apply_bright_backdrop_halo(states, StyleConfig(), VIDEO, analyses, regions)
    assert lit[0].visual_style == lit[1].visual_style != None and lit[2].visual_style is None


def test_the_halo_does_not_blink_between_bright_phrases_of_a_shot():
    def lit(*levels, cut=None):
        times = [.1 + .4 * i for i in range(len(levels))]
        analyses = [replace(frames(level)[0], timestamp=t, scene_cut=i == cut)
                    for i, (t, level) in enumerate(zip(times, levels))]
        states = [SubtitleState(line(f'word{i}'), t, t + .2) for i, t in enumerate(times)]
        return [s.visual_style is not None for s in halo(states, analyses)[0]]
    # Word by word over one shirt: only the words between two bright ones join them.
    assert lit(120, 150, 120, 130, 160, 120) == [False, True, True, True, True, False]
    assert lit(150, 120, 40, 120, 150) == [True, False, False, False, True]  # dark ground between
    assert lit(150, 120, 120, 150, cut=2) == [True, False, False, True]  # a cut between


def test_dark_words_and_footage_before_a_cut_bring_no_halo():
    states = [SubtitleState(line('wow', color='#101010'), .2, 1.8)]
    assert halo(states, frames(230))[0] == states  # a user's dark text reads on white as it is
    analyses = frames(230)
    analyses[2] = replace(analyses[2], scene_cut=True, gray_map=np.full((90, 160), 30, np.uint8))
    states = [SubtitleState(line('wow'), 1.9, 2.25)]  # the bright shot ends between 1.0 and 2.3 s
    assert halo(states, analyses[2:])[0] == states


def test_lock_up_words_take_the_halo_below_their_coloured_word():
    from magic_hour_subtitles.core.models import WordTransform
    small = replace(line('day')[0], transform=WordTransform(dx=12.))
    big = replace(line('ahead')[0], text='ahead', fill_gradient=((0., '#FDC701'), (1., '#FDC701')), scale=2.)
    states = [SubtitleState([big, small], .2, 1.8), SubtitleState(line('talk'), 2.2, 3.)]
    (card, talk), _ = halo(states, frames(230), spans=((.2, 1.8),))
    assert card.rendered_words[0] == big and card.visual_style is None  # the gold word is left as it was
    moved = card.rendered_words[1].transform
    assert (moved.dx, moved.glow_color, moved.glow_under) == (12., '#000000', True) and moved.glow_sigma > 0
    assert talk.visual_style.shadow_alpha == 230 and talk.rendered_words[0].transform is None
