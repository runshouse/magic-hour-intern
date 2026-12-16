"""WordTransform execution on a single word's layer (renderer.apply_word_transform)."""

from dataclasses import replace

import numpy as np
import pytest

from magic_hour_subtitles._5_render.renderer import apply_word_transform
from magic_hour_subtitles.core.models import WordTransform


def word_layer():
    layer = np.zeros((200, 300, 4), np.uint8)
    layer[80:120, 100:220] = (240, 14, 14, 255)  # a red bar standing in for a word
    return layer


def centroid(layer):
    a = layer[..., 3].astype(float)
    ys, xs = np.indices(a.shape)
    return (xs * a).sum() / a.sum(), (ys * a).sum() / a.sum()


def tilt(layer):
    ys, xs = np.nonzero(layer[..., 3] > 127)
    pts = np.column_stack([xs, ys]).astype(float)
    vals, vecs = np.linalg.eigh(np.cov((pts - pts.mean(axis=0)).T))
    axis = vecs[:, np.argmax(vals)]
    return np.degrees(np.arctan2(axis[1], axis[0])) % 180


def test_identity_leaves_the_word_in_place():
    layer = word_layer()
    out = apply_word_transform(layer, WordTransform())
    assert np.abs(out.astype(int) - layer).max() <= 1


def test_offsets_are_sub_pixel():
    x, y = centroid(word_layer())
    nx, ny = centroid(apply_word_transform(word_layer(), WordTransform(dx=10.5, dy=-3.25)))
    assert nx - x == pytest.approx(10.5, abs=.05)
    assert ny - y == pytest.approx(-3.25, abs=.05)


def test_rotation_is_clockwise_degrees_about_the_ink_centre():
    out = apply_word_transform(word_layer(), WordTransform(rotation=10.))
    assert tilt(out) == pytest.approx(10., abs=.5)
    assert centroid(out) == pytest.approx(centroid(word_layer()), abs=.5)


def test_scale_grows_the_ink_about_its_centre():
    out = apply_word_transform(word_layer(), WordTransform(scale=1.3))
    xs = np.nonzero(out[..., 3].max(axis=0) > 127)[0]
    assert xs.max() - xs.min() + 1 == pytest.approx(120 * 1.3, abs=2)


def test_motion_blur_smears_along_its_direction_only():
    out = apply_word_transform(word_layer(), WordTransform(motion_blur=40.))
    cols = np.nonzero(out[..., 3].max(axis=0) > 0)[0]
    rows = np.nonzero(out[..., 3].max(axis=1) > 0)[0]
    assert cols.max() - cols.min() + 1 >= 120 + 36  # longer sideways
    assert rows.max() - rows.min() + 1 <= 40 + 2  # not taller
    assert out[..., 3].astype(float).sum() == pytest.approx(word_layer()[..., 3].astype(float).sum(), rel=.02)


def test_blurred_edges_keep_the_word_colour():
    out = apply_word_transform(word_layer(), WordTransform(blur=4., motion_blur=20.))
    edge = (out[..., 3] > 10) & (out[..., 3] < 245)
    assert edge.any()
    assert np.abs(out[edge][:, :3].astype(int) - (240, 14, 14)).max() <= 2  # no dark fringe


def test_a_word_moved_off_the_frame_is_clipped():
    out = apply_word_transform(word_layer(), WordTransform(dx=-150.))  # bar now spans x -50..70
    assert out[..., 3][:, 75:].max() == 0
    assert out[..., 3].max() > 0


def test_invalid_values_fail():
    with pytest.raises(ValueError):
        WordTransform(scale=0.)
    with pytest.raises(ValueError):
        WordTransform(blur=-1.)


def test_glow_spreads_the_glow_colour_behind_the_word_and_fades_with_distance():
    out = apply_word_transform(word_layer(), WordTransform(glow_color="#000000", glow_sigma=4., glow_alpha=.6))
    assert tuple(out[100, 160]) == (240, 14, 14, 255)  # the word itself is unchanged
    near, far = out[100, 223], out[100, 232]  # 3 and 12 px right of the ink
    assert tuple(near[:3]) == (0, 0, 0) and 20 < near[3] < 120  # dark, partly opaque (about 11% here)
    assert far[3] < near[3] / 4  # fading out
    assert out[100, 260, 3] == 0  # gone well away from it


def test_a_glow_under_the_layer_is_drawn_apart_from_its_word():
    glow = dict(glow_color="#000000", glow_sigma=4., glow_alpha=.6)
    under = WordTransform(**glow, glow_under=True)
    word, below = apply_word_transform(word_layer(), under), apply_word_transform(word_layer(), under, glow_only=True)
    assert np.array_equal(word, apply_word_transform(word_layer(), WordTransform()))  # the plain word
    assert not below[..., :3].any() and 140 <= below[100, 160, 3] <= 153  # black at 60%, under the ink too
    together = apply_word_transform(word_layer(), WordTransform(**glow))
    assert abs(int(below[100, 223, 3]) - int(together[100, 223, 3])) <= 1  # outside the ink, the same glow


def test_a_glow_under_the_layer_leaves_the_other_words_colours_alone():
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    from magic_hour_subtitles._5_render.renderer import SubtitleRenderer
    from magic_hour_subtitles.core.models import (
        CaptionStyleMode, RenderedWord, StyleConfig, SubtitleState, VideoInfo)
    font = str(FONT_REGISTRY["library_anton_anton_regular"].path)
    renderer = SubtitleRenderer(VideoInfo(640, 360, 30, 1.), StyleConfig(
        caption_style_mode=CaptionStyleMode.DYNAMIC, font_path=font, font_size=60))
    big = RenderedWord("ahead", 320, 220, scale=2., resolved_color="#FDC701", transform=WordTransform())
    small = RenderedWord("day", 320, 150, resolved_color="#FFFFFF", transform=WordTransform())

    def drawn(transform):
        state = SubtitleState([big, replace(small, transform=transform)], 0., 1.)
        return np.asarray(renderer.render_headline_layers(state, (), (0, 1), layered_cards=True)[1]).astype(int)
    plain = drawn(WordTransform())
    haloed = drawn(WordTransform(glow_color="#000000", glow_sigma=7., glow_alpha=.9, glow_under=True))
    solid = plain[..., 3] == 255
    assert solid.sum() > 1000 and np.array_equal(haloed[solid], plain[solid])  # letters, gold and white, unchanged
    assert (haloed[..., 3] > plain[..., 3] + 60).sum() > 500  # and a halo beside them


def test_a_glow_needs_a_size_and_strength():
    with pytest.raises(ValueError):
        WordTransform(glow_color="#FF0000", glow_sigma=0., glow_alpha=.5)



# Exact output pinned for a spread of transforms, so speed work on
# apply_word_transform cannot shift a single pixel (hashes of the uint8 RGBA).
# Long motion blurs are left out: OpenCV's filter2D rounds differently
# across platforms (Linux CI vs Windows), so their bytes are not portable.
def pinned_word(edge):
    import cv2
    layer = np.zeros((180, 260, 4), np.uint8)
    origin = {"middle": (60, 110), "top_left": (-12, 18), "bottom_right": (190, 178)}[edge]
    cv2.putText(layer, "BLAZE", origin, cv2.FONT_HERSHEY_DUPLEX, 1.6, (231, 0, 1, 255), 3, cv2.LINE_AA)
    return layer


PINNED_TRANSFORMS = [
    ("middle", WordTransform()),
    ("middle", WordTransform(dx=3.4, dy=-7.75, scale=1.8, rotation=-12.5)),
    ("middle", WordTransform(scale=0.45, rotation=90, blur=2.3)),
    ("middle", WordTransform(dx=0.5, dy=0.25, rotation=33)),
    ("middle", WordTransform(dy=11.1, glow_color="#FFD700", glow_sigma=5, glow_alpha=0.8)),
    ("middle", WordTransform(dx=-290, dy=5)),
    ("top_left", WordTransform(dx=-4.2, scale=2.6, rotation=170, blur=1.1, motion_blur=6, motion_angle=200,
                               glow_color="#00E5FF", glow_sigma=2.5, glow_alpha=0.4)),
    ("bottom_right", WordTransform(dx=7.9, dy=6.6, scale=1.3, rotation=45)),
]
PINNED_HASHES = [
    "e3b461bd6ce46940d161ee8c1e32ab833a056071ab92f8404fb4b9e9e63a3598",
    "5da7e425629bfde355ee6c152a55c912652e3ee270119468f23aeec70db27790",
    "a6f2ec919199efd1af254ad329a806cce60e075942d2337fcd4e2543f47ce561",
    "49412e33040a58d0b7e67795f64d7d03ea31f1c4946cec6b442185384f9ceab1",
    "41482742765cc335cd15a6ab07493347dc423fd984df5f035403802a5fac03d4",
    "b1973a6f7a06562b5331a67cf7cbe7c0ae2b83c3ae9d27f3f27e78c644290f6c",
    "66574cd1711f5a8f4caa39bbc3af2acfcc9df5921d6870dcb4cf476fea171ce5",
    "fd77dded6518009a10b5f8776fedd53802dad252610e18304e271bdd50b9763c",
]  # from the code before the speed work


@pytest.mark.parametrize("case", range(len(PINNED_TRANSFORMS)))
def test_word_transform_output_is_pinned(case):
    import hashlib
    edge, transform = PINNED_TRANSFORMS[case]
    out = apply_word_transform(pinned_word(edge), transform)
    assert out.dtype == np.uint8 and out.shape == (180, 260, 4)
    assert hashlib.sha256(out.tobytes()).hexdigest() == PINNED_HASHES[case]
