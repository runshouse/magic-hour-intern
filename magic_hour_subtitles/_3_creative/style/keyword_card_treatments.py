"""Background text captions: big type behind the speaker.

Templates recreated from VEED renders:

- ``billboard`` (``BILLBOARD``), from VEED's lime renders of
  ``assets/inputs/smriti_mandhana_emotions_interview_clip.mp4`` (landscape) and
  ``assets/inputs/solo_podcast_short.mp4`` (portrait): each caption block is a
  sequence of one-word cards, lower case with their punctuation, in type on a
  coloured rectangle behind the speaker, each shown at once at its word's onset.
  ``BILLBOARD_CLASSIC`` (Billboard's ``classic`` look) keeps VEED's cards of one or two words (two when the
  first is a short lead such as "and", "i'm", "of"), shown at once like Billboard.
- ``skyline`` (``SKYLINE``), from VEED's second solo podcast render: no
  card; each block's last one or two words in huge lime condensed capitals
  behind the speaker, each rising into place at its own onset, under small
  white handwritten lead-in words that build up in front of the speaker.
- ``horizon`` (``HORIZON``), from VEED's portrait export of
  ``assets/inputs/extreme_sports_adrenaline_montage.mp4`` (the landscape
  montage letterboxed in 720x1280): each group's first word or two in big
  pale-yellow Gloock hanging from the picture's top edge into the bar above
  it, behind the people in the shot; the rest in small Gloock centred under
  the picture's bottom edge (on full-frame portrait, just under the big words).

Billboard's and Skyline's captions appear in one place, with no subtitle line;
Horizon's small words sit in their own line under the picture, or under the
big words on full-frame portrait.

A style is configuration, not code. ``BackgroundCardStyle`` combines
independent parts that a template selects (``CaptionTemplateSpec.background_card``):

- ``font_key``, ``tracking_em``, ``text_case`` and colours: the big type's
  typeface (a ``FONT_REGISTRY`` key), letter spacing and case; ``card_color``
  None draws no card;
- ``CardLayout``: the card geometry, as ratios of the frame. The text spans the
  card up to a width share; the card is ``ink_fill`` times the text's ink
  height (VEED's card hugs the letters), capped at a share of the frame height, and scaled about a point ``anchor_share`` down the card that
  stays at ``anchor_ratio`` of the height. Portrait and landscape take their
  own cap and anchor (VEED's two renders); ``align`` centres the card or puts
  it at the left edge of that width;
- ``CardMotion``: entry ("cut": card and text together; "settle": each big word appears at its own
  onset, settling into place as it fades in). Every card cuts out at its end;
- ``LeadInText`` (optional): a group's opening words before the big type,
  small, in their own font above it and in front of the speaker, each from
  its onset;
- ``matte_backend``: the compositor's person cutout (``_1_understanding.person_matte``).

Execution reuses the compositor's headline blocks: ``states`` lists the big
words clipped behind the person, ``card_states`` draws every card word flat
(no shadow, outline or backplate); words still entering carry their opacity
and y offset on the rendered word itself. The compositor mattes the
speaker on every output frame at full resolution.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import accumulate
from math import ceil, floor

from magic_hour_subtitles._0_media.ffmpeg import exact_frame_rate
from magic_hour_subtitles._2_speech.chunking_rules import AVOID_END_WORDS
from magic_hour_subtitles._3_creative.motion.footage_moves import FootageMotion, plan_footage_moves
from magic_hour_subtitles.core.models import (FontRole, RenderedWord, ResolvedDecorationLine, SubtitleState,
                                              WordTransform)

# Opening words too weak to stand alone take the next word with them, as VEED's
# "i'm sure", "of course", "a lot", "the video": short words and function words.
LEAD_MAX_LETTERS = 3
LEAD_WORDS = AVOID_END_WORDS | frozenset({
    "have", "has", "had", "were", "was", "are", "will", "would", "could", "should",
    "because", "when", "what", "just", "then", "there", "some"})
_PUNCT = ".,!?;:\"“”‘’…"


@dataclass(frozen=True)
class CardLayout:
    """Card geometry as ratios of the frame; ``portrait_*`` apply to tall frames."""

    max_width_ratio: float
    max_height_ratio: float
    anchor_ratio: float
    portrait_max_height_ratio: float
    portrait_anchor_ratio: float
    anchor_share: float = .2
    ink_fill: float = .97
    pad_x_em: float = .02
    max_words: int = 2
    align: str = "center"
    word_space_em: float | None = None  # gap between words; None: the font's space
    # Head-anchored placement (founder review: text mostly above the person,
    # only partly behind). With person evidence the card's bottom sits this
    # share of its height below the top of the person's head, held for the
    # whole shot, so only that bottom part can be hidden. None: fixed anchor.
    head_tuck_share: float | None = None
    # The card's top stays at least this share of the height below the frame
    # top (platform UI, and any lead-in line above the type).
    top_margin_ratio: float = .08
    # Up to this many balanced lines. Above one, ``max_height_ratio`` (and its
    # portrait twin) caps each line's ink height and lines sit ``line_gap_em``
    # apart, centred.
    max_lines: int = 1
    line_gap_em: float = .12
    # Behind the head: with person evidence the block's centre sits this share
    # of the height below the top of the person's head (held per shot), so the
    # head crosses the type. Takes precedence over ``head_tuck_share``.
    head_offset_ratio: float | None = None
    portrait_head_offset_ratio: float | None = None  # None: ``head_offset_ratio``
    # A line narrower than ``max_width_ratio`` is stretched horizontally to it.
    stretch_to_width: bool = False
    # Landscape column for left-aligned type: its left edge at this share of
    # the width and at most ``landscape_max_width_ratio`` wide, at the fixed
    # anchor (no head anchoring). None: centred ``max_width_ratio``.
    landscape_left_ratio: float | None = None
    landscape_max_width_ratio: float | None = None
    # Hang the type from the picture's top edge (``picture_band``: the frame
    # without letterbox bars): its ascender line sits this share of the frame
    # width above that edge, but at least ``top_margin_ratio`` below the frame
    # top, so with no bars it starts inside the frame. The type spans the
    # column; ``max_height_ratio`` caps its ascender height as a share of the
    # picture height. None: ``anchor_ratio`` or the head line places it.
    picture_rise_ratio: float | None = None
    # Big type needing a font smaller than this share of the frame width is
    # too small: hanging type's words go on the trailing small line instead,
    # and with a lead-in above only the last word stays big.
    min_font_ratio: float | None = None

    def column(self, video) -> tuple[float, float]:
        """(left edge, width) of the type as shares of the frame width."""
        if self.landscape_left_ratio is not None and video.width >= video.height:
            return self.landscape_left_ratio, self.landscape_max_width_ratio or self.max_width_ratio
        return (1 - self.max_width_ratio) / 2, self.max_width_ratio


@dataclass(frozen=True)
class CardMotion:
    """Card entry: "cut" (card and words at once), "settle" (each word at its onset, offset ``settle_em`` from its place,
    positive below and negative above, moving into place with a cubic
    ease-out over ``settle_seconds``; fully opaque after ``fade_share`` of it)
    or "dim" (every word from the card's start at ``dim_opacity``, full once
    spoken)."""

    kind: str = "cut"
    settle_seconds: float = .25
    settle_em: float = .6
    fade_share: float = .45
    dim_opacity: float = .45
    fade_out_seconds: float = 0.  # "cut": linear fade over the card's last moments
    # "spring": every word moves on its own (``WordSpring``), opaque from its
    # onset.
    spring: "WordSpring | None" = None
    # "slide": lock-up words slide in from the left and smear out (``SlideMotion``).
    slide: "SlideMotion | None" = None


@dataclass(frozen=True)
class WordRole:
    """How one kind of word moves (``WordSpring``): it starts ``path_ratio``
    (x, y as shares of the frame width and height, positive right and down)
    from its place and settles like a spring of ``hz``; it starts
    ``start_scale`` times its size, shrinking with ``scale_seconds``, and
    ``tilt_start_deg`` clockwise, rocking back; it starts blurred, clearing
    with ``blur_seconds``. ``floats``: once in, it keeps rising
    (``rise_ratio`` of the frame height a second, slowing) and sways with the
    poster; otherwise it stays where it lands. ``edge``: it takes the style's
    glow (``BackgroundCardStyle.glow``)."""

    path_ratio: tuple[float, float]
    hz: float
    start_scale: float
    scale_seconds: float
    tilt_start_deg: float
    blur_seconds: float
    floats: bool
    rise_ratio: float = 0.
    edge: bool = True
    damping: float | None = None  # spring damping ratio; None: ``WordSpring.position_damping``
    # The entrance as the reference's own curve: the share of ``path_ratio``
    # still to go, one value per frame at 30 fps from the word's first frame
    # (linearly interpolated, 0 after the last). None: the spring.
    curve: tuple[float, ...] | None = None


@dataclass(frozen=True)
class WordSpring:
    """Each word's motion from its onset, by its section of the poster:
    ``head_lead`` (small words over the head word), ``head_big`` (the head
    word), ``chest_big`` (a big chest word in the style's colour) and
    ``chest_other`` (the chest's other words: its small words and a big word
    in another colour). Shared: the spring damping ``position_damping``, tilt
    rocking (``tilt_hz``, ``tilt_damping``), the blur (a Gaussian of
    ``blur_em`` of the word's size) plus the distance it moves each frame as
    motion blur (one-frame shutter), and for floating words a resting tilt
    ``rest_tilt_deg`` and a sway shared by the poster, ``sway_deg`` of tilt
    and ``sway_ratio`` of the width sideways every ``sway_seconds``, its first
    peak ``sway_phase_seconds`` plus a quarter period after the poster
    starts. A word spoken less than ``min_entry_seconds`` before its card
    ends runs its entrance faster so it settles in time."""

    head_lead: WordRole
    head_big: WordRole
    chest_big: WordRole
    chest_other: WordRole
    position_damping: float
    tilt_hz: float
    tilt_damping: float
    blur_em: float
    rise_seconds: float
    rest_tilt_deg: float
    sway_deg: float
    sway_ratio: float
    sway_seconds: float
    sway_phase_seconds: float
    min_entry_seconds: float = .35


@dataclass(frozen=True)
class HeadlinePick:
    """Only some blocks become cards ("punch lines"); the rest keep the
    template's ordinary caption line.

    A block is picked when it is short (``min_words`` to ``max_words`` words)
    with no cut during it (unless not ``avoid_cuts``), a face on most of its samples when ``needs_face``
    (a person to put it behind, not a hand), one of ``words`` when given, and
    no other pick lies within ``min_gap_seconds`` of it. Picks containing an
    ``accent_words`` word use ``accent_color`` and win a conflict (the most
    intense beat stands out); otherwise the earlier block wins."""

    min_words: int = 2
    max_words: int = 6
    min_gap_seconds: float = 1.
    needs_face: bool = True
    avoid_cuts: bool = True  # False: a pick may span a cut (edits often cut on the beat)
    words: frozenset[str] | None = None
    accent_words: frozenset[str] = frozenset()
    accent_color: str | None = None
    strip_punctuation: bool = False
    # Rank candidates by ``beat_score`` (timing evidence of a stressed beat)
    # instead of accent first, then time.
    beat_scoring: bool = False


@dataclass(frozen=True)
class LeadInText:
    """Small words in front of the speaker: a group's opening words above the
    big type or, when ``trailing``, its closing words centred under the picture."""

    font_key: str
    color: str
    height_ratio: float  # font size as a share of the frame height (portrait)
    gap_ratio: float  # baseline above the big type's ink top, share of the height (portrait)
    landscape_height_ratio: float | None = None  # None: ``height_ratio``
    landscape_gap_ratio: float | None = None  # None: ``gap_ratio``
    # Soft drop shadow so white words read on bright sky or spray; 0 draws them flat.
    shadow_alpha: int = 0
    shadow_offset_em: float = 0.
    shadow_blur_em: float = 0.
    # Trailing: the group's big words come first and these words close it.
    # ``height_ratio`` and ``gap_ratio`` are then shares of the frame width
    # (the picture's own scale in a letterbox) and the baseline sits ``gap_ratio``
    # below the picture's bottom edge, at most ``bottom_margin_ratio`` of the
    # height from the frame bottom.
    trailing: bool = False
    bottom_margin_ratio: float = .08
    word_space_em: float | None = None  # gap between words; None: the font's space, tracked

    def ratios(self, video) -> tuple[float, float]:
        """(font size, gap) as shares of this frame's height (width when ``trailing``)."""
        if self.trailing or video.height > video.width:
            return self.height_ratio, self.gap_ratio
        return (self.landscape_height_ratio or self.height_ratio, self.landscape_gap_ratio or self.gap_ratio)

    def unscaled_px(self, video) -> float:
        return (video.width if self.trailing else video.height) * self.ratios(video)[0]

    def font_px(self, video) -> int:
        return max(8, round(self.unscaled_px(video)))


@dataclass(frozen=True)
class AdaptiveCards:
    """Readable, steady cards: placement that answers the people in the shot.

    In landscape every card sits on one top line at one size and one lane per
    shot, opposite a single person (centred for none or several) and reaching
    about one letter into them, so the person cuts the card without hiding its
    words.
    In portrait a card takes up to two lines above the head, its bottom just
    behind the hair."""

    portrait_tuck_share: float = .12  # share of the card behind the head
    # Portrait with too little room above the head: None keeps the layout's
    # fixed anchor; a ratio puts the card's top that high instead, so the head
    # covers only the card's lower part (Skyline, founder 2026-11-28).
    crowded_top_ratio: float | None = None
    # Portrait, when two lines do not fit above the head: the shot's cards keep
    # the layout's own anchor while the speaker cuts little of them there, else
    # they rest on the head, never above ``crowded_top_ratio`` (Skyline, Rahul
    # 2026-12-14: pinned to the top whoever the speaker was looked odd).
    # False: ``crowded_top_ratio`` is where they go.
    follows_speaker: bool = False
    # False: landscape keeps the layout's fixed full-width line (Skyline:
    # Rahul 2026-11-30 kept its big landscape words over lanes beside people).
    landscape: bool = True
    top_line_ratio: float = .11  # landscape card top, share of the height
    max_card_height_ratio: float = .2
    min_font_height_ratio: float = .15
    occupied_share: float = .15  # a column belongs to a person above this cover of the card's band
    min_person_width_ratio: float = .04
    edge_margin_ratio: float = .02
    min_side_room_ratio: float = .25  # less space than this beside the person: centre instead
    cut_letters: float = .75  # how far the card reaches into the person, in average letter widths


@dataclass(frozen=True)
class WordGlow:
    """A glow behind every spring-moved word (``WordTransform`` glow): words
    in the style's ``text_color`` glow in that colour, others (white words)
    in ``other_color``; sigma as a share of the frame width, strength 0-1."""

    text_sigma_ratio: float
    text_alpha: float
    other_color: str
    other_sigma_ratio: float
    other_alpha: float
    text_color: str | None = None  # the red words' glow colour; None: the style's ``text_color``


@dataclass(frozen=True)
class PosterLayout:
    """Blaze's poster: every big word at one size (capital height ``cap_ratio``
    of the frame height, narrower when the word would pass ``max_width_ratio``
    of the width), centred. A block's first group goes in the head place: its
    baseline ``head_tuck_share`` of its letters' body (capital height, or
    x-height for a lower-case word) below the top of the person's head
    (``head_fallback_ratio`` ink top with no person); in a shot with no
    face, or one whose person would cover over ``max_hidden_share`` of its
    ink box, it goes in front of them; a wide picture first slides it beside
    the head, where it stays behind (``beside_hidden_share``). Later
    groups stack down from the chest place, ``chest_gap_ratio`` under the
    chin (``chest_fallback_ratio`` with no face), each word's ink starting
    ``chest_step_share`` of the one above's ink height down it, so they
    overlap; chest words sit in front of the person, the head word behind.
    The chest's big words share one size, the smallest any of them needs to
    fit the width. Small words sit centred over their big word with their baseline
    ``lead_overlap_ratio`` under its ink top (``chest_lead_overlap_ratio`` in
    the chest place), or, for one word of at most
    ``inline_lead_letters`` letters in the chest place, just left of it,
    overlapping it by ``inline_overlap_em`` of the small size, with their
    baseline ``inline_rise_share`` of the capital height above the big
    baseline. At most ``max_chest_groups`` groups share the chest place; a
    longer block starts a new poster. Ratios are of the frame height unless
    named for the width; ``landscape_cap_ratio`` sizes landscape type."""

    cap_ratio: float
    landscape_cap_ratio: float
    max_width_ratio: float
    head_tuck_share: float
    head_fallback_ratio: float
    chest_gap_ratio: float
    chest_fallback_ratio: float
    chest_step_share: float  # next chest word's ink top, share of the one above's ink height down it
    head_gap_ratio: float  # least gap between the head word's ink and the chest
    lead_overlap_ratio: float
    max_hidden_share: float = 1.
    beside_hidden_share: float = .1  # about what the reference's head hides of FINALLY
    chest_lead_overlap_ratio: float = 0.
    inline_lead_letters: int = 3
    inline_overlap_em: float = .25
    inline_rise_share: float = .35
    max_chest_groups: int = 2
    # Pacing (the reference shows a group once the previous group's big word
    # has been said, before its own words): a later group of a block starts
    # at the earlier of its first word and the end of the previous group's
    # big word (at most ``spoken_word_seconds`` after it starts: transcripts
    # stretch word ends), at least ``min_group_gap_seconds`` after the
    # previous group;
    # its small words follow ``lead_stagger_seconds`` apart and its big word
    # ``big_delay_seconds`` after the first, each never later than spoken.
    min_group_gap_seconds: float = .15
    spoken_word_seconds: float = .25  # longest a big word counts as being said
    lead_stagger_seconds: float = .05
    big_delay_seconds: float = .1
    # The second group under the chin takes this colour (the reference's white
    # "files!" under red "release"); None keeps the style's colour.
    second_chest_color: str | None = None
    top_margin_ratio: float = .06
    bottom_margin_ratio: float = .06


@dataclass(frozen=True)
class SlideMotion:
    """"slide" motion (Luxe): every lock-up word slides in from ``path_ratio``
    of the frame width to its left (small words ``lead_path_share`` of it),
    along ``curve`` (the share still to go, per frame at 30 fps), blurred by
    ``blur_em`` of its size clearing with ``blur_seconds`` and, for its first
    ``smear_seconds`` only, smeared by the distance it moves each frame (the
    reference's smear shows on two frames; the word is crisp while it
    finishes sliding). Once in, the lock-up stays still (a drift or growth
    read as a zoom). It leaves over its last ``exit_seconds``, accelerating right by
    ``exit_ratio`` of the width, smeared."""

    path_ratio: float
    curve: tuple[float, ...]
    lead_path_share: float
    blur_em: float
    blur_seconds: float
    smear_seconds: float
    exit_seconds: float
    exit_ratio: float


@dataclass(frozen=True)
class TalkWords:
    """Luxe's talk words: the caption line, one word at a time, sized and
    placed by the shot's face. A word's font makes its average lower-case
    letter ``letter_face_share`` of the face height wide, between
    ``min_font_ratio`` and ``max_font_ratio`` of the frame height
    (``fallback_font_ratio`` with no face), centred, its baseline
    ``baseline_face_heights`` face heights below the chin
    (``fallback_baseline_ratio`` of the height with no face), and at most
    ``max_width_ratio`` of the width wide. A word shorter than
    ``min_seconds`` is held longer, never falling more than 0.1 s behind the
    speech (``_hold_talk_words``)."""

    letter_face_share: float
    min_font_ratio: float
    max_font_ratio: float
    fallback_font_ratio: float
    baseline_face_heights: float
    fallback_baseline_ratio: float
    max_width_ratio: float
    bottom_margin_ratio: float = .12
    min_seconds: float = 0.


@dataclass(frozen=True)
class LockupLayout:
    """Luxe's lock-ups: a short phrase as small white words over one big word.

    Picking: each sentence (words up to one ending in . ? !) is split into
    phrases (``_lockup_split``: small words up to a run of at most
    ``LOCKUP_RUN_WORDS`` content words, the last of them big; a number joins
    the word after it, "5 million"); a phrase whose big word scores at least
    ``min_score`` (``lockup_score``) is a candidate, the best first, kept when
    no other lock-up starts within ``min_gap_seconds`` of it.

    Timing: a lock-up builds word by word as it is spoken (Rahul
    2026-12-12: "and he passed" arriving together was wrong): each small
    word ``small_early_seconds`` before it is spoken (the first at the
    lock-up's start), the big word ``early_seconds`` before it is spoken but
    at least ``big_after_seconds`` after the start, the opener's accent
    ``early_seconds`` before it (the reference's opener: "I put" at 0.03 s,
    "these" 0.20, "2" 0.33, "luxury" 0.53, spoken 0.16, 0.34, 0.62, 0.86).
    A small word joining words already on its line slides in only across
    its word gap (``_slide_frames``), so it never crosses them. It holds ``hold_seconds`` after its
    last word, until the next lock-up, a cut, or the next talk word, whichever
    comes first, but at most ``max_seconds``.

    Head lane: a lock-up followed in its sentence by at least
    ``head_lane_words`` words, the first ``head_lane_talk_words`` of them talk
    words (a long sentence going on: the reference's opener and call to
    action) and in a shot whose face is at most ``head_lane_max_face_share``
    of the frame height (a far shot, as the reference's; a close-up's head
    would hide the word), whose big words have at least
    ``head_lane_min_letters`` letters (the head hides a few middle letters:
    the reference's "lux_ry", "5 m_llion"; a short word would be lost),
    holds over them (until the sentence's
    end, ``hold_seconds`` after it) behind the person, its baseline
    ``head_face_share`` face heights below the top of the face; a lock-up
    starting during it stacks in the chest lane in ``second_fill``. With
    ``opening_head``, the video opens as the reference's does: the first
    sentence's first phrase whose big words have enough letters
    (``_opening_group``) is always picked and goes in the head lane in any
    shot, builds piece by piece as spoken, and no talk word shows under
    it; with an accent (``CardChoice.accent_fill``) its small words stack on
    two lines ``lead_line_share`` of their size apart, right-aligned against
    the accent in the big size. Chest
    lane: in front of the person, baseline at ``chest_baseline_ratio`` of the
    height and at least the big x-height plus ``chest_chin_gap_ratio`` below
    the chin.

    Size: the big word's x-height is ``xheight_ratio`` of the frame height
    (``landscape_xheight_ratio``), narrower to fit ``max_width_ratio``; small
    words are ``lead_size_share`` of its size, centred over it with their
    baseline on its x-height top.
    Fills cycle through ``fills`` (gradient stops, ``RenderedWord.fill_gradient``)."""

    xheight_ratio: float
    landscape_xheight_ratio: float
    max_width_ratio: float
    lead_size_share: float
    lead_line_share: float
    chest_baseline_ratio: float
    chest_chin_gap_ratio: float
    head_face_share: float
    fills: tuple[tuple[tuple[float, str], ...], ...]
    second_fill: tuple[tuple[float, str], ...]
    min_score: float
    min_gap_seconds: float
    early_seconds: float
    big_after_seconds: float
    small_early_seconds: float
    hold_seconds: float
    max_seconds: float
    head_lane_talk_words: int
    head_lane_words: int
    head_lane_max_face_share: float
    head_lane_min_letters: int
    opening_head: bool
    # The opener's small words stack (``CardChoice.accent_fill``) beside an
    # accent this share of the big size and this share of the small size
    # from the lines (negative: overlapping them).
    accent_size_share: float
    accent_gap_share: float
    # Big words that lean (``CardChoice.slant``, degrees): the opener's and a
    # lone adverb in -ly ("exactly").
    slant_deg: float
    function_words: frozenset[str]
    talk: TalkWords
    top_margin_ratio: float = .08
    # A true italic for the slanted big words, drawn without ``slant_deg``;
    # None slants the upright face by ``slant_deg``.
    slant_font_key: str | None = None


@dataclass(frozen=True)
class BackgroundCardStyle:
    font_key: str
    tracking_em: float
    text_color: str
    card_color: str | None
    layout: CardLayout
    motion: CardMotion
    matte_backend: str = "sam2"
    text_case: str = "lower"  # "lower", "upper" or "as_spoken"
    lead_in: LeadInText | None = None
    # Outline ghost: a stroke-only copy of each behind word in front of the
    # person, this share of the font size wide, so hidden letters stay traced
    # (solid fill behind, outline in front). None: no front copy.
    front_outline_em: float | None = None
    weight_boost_em: float = 0.  # same-colour stroke, share of the font size
    behind: bool = True  # False: cards always in front, no person matte
    text_opacity: float = 1.
    fit_caption_width: bool = False  # shrink caption words wider than ``max_width_ratio``
    # None: every block is on cards. Otherwise only the picked blocks are,
    # one card each with the whole block, and the rest keep their captions.
    headlines: HeadlinePick | None = None
    # With a trailing small line: big words the person would hide more than
    # this share of (a word's ink box, median of the samples while it shows)
    # cannot be shown fully on top, so the group goes on the small line.
    # Words that stay on top always stay behind the person.
    max_word_cover: float | None = None
    # Longer holds and person-aware placement; None keeps ``layout`` as is.
    adaptive: AdaptiveCards | None = None
    # Two-place poster (Blaze): a block's first group at the head, the rest
    # stacked under the chin, all held until the block ends. None: off.
    poster: "PosterLayout | None" = None
    # False: the footage opens without the pipeline's fade in from black.
    opening_fade: bool = True
    # Glow behind each word ("spring" motion only); None: no glow.
    glow: WordGlow | None = None
    # The small words over the head word go behind the person too.
    head_lead_behind: bool = False
    # The red words' colour follows the brightness of the footage behind
    # them, every frame: (luma 0-255, (R, G, B)) knots in rising luma, the
    # colour linear between knots and held past the ends. None: flat colour.
    footage_tint: tuple[tuple[float, tuple[float, float, float]], ...] | None = None
    # Gradient-filled words that follow the footage behind them, every frame:
    # (fill gradient, (luma 0-255, share) knots in rising luma, the "#RRGGBB"
    # colour each pixel is moved toward by that share). Empty: none.
    footage_lift: tuple = ()
    # Only each group's last word big, the rest in the lead-in.
    one_big_word: bool = False
    # Lock-ups (Luxe): only picked phrases become cards; every other word stays
    # a talk word on the caption line, placed by the face. None: off.
    lockup: LockupLayout | None = None
    # Edits to the footage itself on its cuts (Luxe: whips and flashes),
    # planned with the cards. None leaves the footage untouched.
    footage: FootageMotion | None = None


# VEED's lime card, measured frame by frame on its two exports. Landscape
# (1282x720): the largest card spans 11.1%-63.5% of the height; portrait
# (720x1280): 16.5% at most, its point 20% down at 19.4% of the height. Both
# span at most 77.5% of the width, centred.
BILLBOARD = BackgroundCardStyle(
    font_key="library_inter_static_inter_28pt_mediumitalic", tracking_em=-.07, text_color="#161616", card_color="#95FE1A",
    layout=CardLayout(max_width_ratio=.775, max_height_ratio=.524, anchor_ratio=.111 + .2 * .524,
                      portrait_max_height_ratio=.165, portrait_anchor_ratio=.194, head_tuck_share=.2,
                      max_words=1),
    # Founder review 2026-11-11: one word at a time, shown at once with no
    # wipe, so each word is readable for its whole time on screen.
    motion=CardMotion(kind="cut"),
    # Founder 2026-11-28: unreadable on vertical video, put it above the person.
    # With no room above a high head the card starts 4% down instead of the
    # fixed anchor, so the head only cuts its lower part.
    adaptive=AdaptiveCards(crowded_top_ratio=.04))

# The original look, before the readability revisions: one- or two-word cards,
# head-anchored. Shown at once like Billboard (founder 2026-11-11: no wipe); VEED's
# delayed wipe showed the dark words on the video before their card arrived.
BILLBOARD_CLASSIC = replace(BILLBOARD, layout=replace(BILLBOARD.layout, max_words=2), adaptive=None)

# VEED's lime words (solo podcast, 720x1280): Anton-like capitals left-aligned
# at x 10.5-87%, ink top at 18.9% of the height, the tallest ("ME,") 20.4% of
# it, words 0.3 em apart; white felt-tip lead-in words (Gaegu, 4.1% of the
# height, the closest OFL match to VEED's hand), baseline 1.7% above. Landscape has no
# VEED reference: the same column, a larger height cap, higher on the frame.
SKYLINE = BackgroundCardStyle(
    font_key="library_anton_anton_regular", tracking_em=0., text_color="#95FE1A", card_color=None,
    # Landscape: VEED's lime words on extreme_sports_adrenaline_montage
    # (960x720), measured on 58 frames: one fixed column, ink left at 26.8% of
    # the width and top at 23.1% of the height, single lines 13.8-14.7% tall.
    # VEED runs long lines off the right edge; here they shrink to fit.
    # Founder 2026-11-11: words behind people were hard to read, so the big
    # type is "really, really big": a 90% column, up to 34% of the height in
    # landscape and 30% in portrait, so a person never hides the whole word.
    layout=CardLayout(max_width_ratio=.9, max_height_ratio=.34, anchor_ratio=.231,
                      landscape_left_ratio=.05, landscape_max_width_ratio=.9,
                      portrait_max_height_ratio=.30, portrait_anchor_ratio=.189,
                      # Two big words under 14% of the width ("NEGATIVE
                      # CONNOTATION?", 10%): only the last word stays big.
                      min_font_ratio=.14,
                      anchor_share=0., ink_fill=1., pad_x_em=0., align="left", word_space_em=.3,
                      # The lead-in line (4.1% + 1.7% gap) sits above the big type.
                      head_tuck_share=.25, top_margin_ratio=.14),
    # VEED's big words drop about 2% of the frame height into place in
    # 0.15-0.2 s. Its faint blur-in is left out: the founder found it flashing.
    motion=CardMotion(kind="settle", settle_seconds=.2, settle_em=-.1, fade_share=.5),
    text_case="upper",
    # Founder 2026-11-28: the lead-in words bigger, pure white with only a
    # slight black glow (VEED's thin Gaegu with its offset shade read weak), so
    # Kalam Bold (OFL; registry key ``caveat_bold``), about 1.3x the size, with
    # a light centred glow instead of a drop shadow.
    lead_in=LeadInText(font_key="caveat_bold", color="#FFFFFF",
                       height_ratio=.07, gap_ratio=.017,
                       landscape_height_ratio=.11, landscape_gap_ratio=.043,
                       shadow_alpha=110, shadow_offset_em=0., shadow_blur_em=.1),
    # Founder 2026-11-28: use the room above the head, as Billboard does, in
    # portrait: up to two lines above the head, or, when the head leaves no
    # room, a card top 11% down (the lead-in's 7% tall Kalam letters, glow and
    # 1.7% gap fit above). Landscape keeps the full-width line (Rahul
    # 2026-11-30: lanes beside the person halved the words).
    adaptive=AdaptiveCards(crowded_top_ratio=.11, landscape=False, follows_speaker=True))

# Blaze: a creator-academy promo (720x1280, Rahul's founder reference
# 2026-12-03), measured on its opening shot. The reference is set in Sofia
# Pro Black (Rahul, 2026-12-04; proprietary); Blaze uses its close open match
# League Spartan (OFL, bundled, Rahul's choice): big words Black (heavier, as
# the reference's; best ink overlap on "there!", 0.45), small words
# ExtraBold (better than Bold: "We're" 0.57 vs 0.50), all set 0.055 em tight
# so the gaps between letters match the reference's (9.5% of the letter
# height in "We're").
# Big words are laid out as a two-place poster (``PosterLayout``); the white
# small words overlap them. The red follows the brightness of the footage
# behind it (``footage_tint``, measured inside the reference's letters
# against its text-free frames): full pure red over bright footage, pink
# over dark footage. Motion by section (``WordSpring``);
# a poster cuts out at its end (the reference's off-on-off blink there read
# as a fault, founder 2026-12-04).
BLAZE = BackgroundCardStyle(
    font_key="library_league_spartan_static_leaguespartan_black", tracking_em=-.055, text_color="#E70001", card_color=None,
    layout=CardLayout(max_width_ratio=.88, max_height_ratio=.2, anchor_ratio=.24,
                      portrait_max_height_ratio=.16, portrait_anchor_ratio=.2,
                      anchor_share=0., ink_fill=1., pad_x_em=0., word_space_em=.22, top_margin_ratio=.1),
    # Fitted on every word of the reference shot, frame by frame against its
    # text-free frames (30 fps): words come from the lower left and settle
    # with a little overshoot ("there!" closes about 18% of its gap a frame;
    # "release" overshoots 7 px); head words also rise (FINALLY 50 px,
    # EVERYTHING 70 px); words arrive tilted about 2.5 degrees and rock
    # (EVERYTHING +2.4 to -1.7 and back, about 0.8 s a swing); they start
    # larger (small words about 1.25x, FINALLY about 1.08x) and blurred,
    # clearing within a few tenths of a second; then all of them sway together
    # about 1 degree and 5 px every 1.6 s (FINALLY and "We're gonna" peak on
    # the same frame), and small words rise about 19 px in their first second.
    # Tracks measured against the text-free frames, as shares of the frame:
    # FINALLY from (-.093, +.039), EVERYTHING (-.10, +.054), closing with time
    # constants of about .27 s (rise) and .2 s (slide); chest words from about
    # (-.10 to -.19, 0) ("release", "the files!", "there!"), .2 s; small words
    # over a chest word from about (-.15, 0) ("is going to be"), over the head
    # word barely sliding ("We're gonna"), placed within a few frames and
    # hardly tilted; FINALLY starts 1.16x
    # and still 1.06x after 1.1 s (a slow zoom-out); "We're gonna" 1.37x to 1x
    # within about 15 frames.
    # Four sections (Rahul, 2026-12-04). Each entrance is the reference's own
    # curve, tracked frame by frame (30 fps) by template matching each word
    # against its settled self, as the share of its starting offset still to
    # go: 1 "We're gonna" from 114 px below (8.9% of the height): 114, 36, 0
    # (the reference then bounces up to 40 px past its place and back; Rahul
    # wants the rise only) (behind the person; stays);
    # 2 FINALLY from about 160 px below (12.5%), a tall smear on its first
    # frame, then 116, 84, 66, 54, 46, 40, 36, 30, 26, 22, 18, 14 px and on to
    # its place by frame 22 (tilted, red glow; floats); 3 "release" from 176
    # px below (13.75%): 176, 126, 100, 80, 64, 52, 42, 34, 28, 22 px, in place
    # by frame 19 (floats); 4 "the files!" from 196 px to the left (27% of the
    # width): 196, 144, 111, 88, 70, 57, 47, 39, 32, 26, 22, 17, 14, 11 px, in
    # place by frame 19 (stays, no edge).
    motion=CardMotion(kind="spring", spring=WordSpring(
        head_lead=WordRole(path_ratio=(0., .089), hz=4.2, start_scale=1.4, scale_seconds=.08,
                           tilt_start_deg=0., blur_seconds=.08, floats=False, edge=False,
                           # Rahul: rise only, no bounce past its place.
                           curve=(1., .316, 0.)),
        head_big=WordRole(path_ratio=(0., .125), hz=2.2, start_scale=1.15, scale_seconds=1.,
                          tilt_start_deg=2.5, blur_seconds=.15, floats=True, rise_ratio=.006,
                          curve=(1., .725, .525, .413, .338, .288, .25, .225, .188, .163, .138, .113, .088,
                                 .07, .056, .044, .034, .025, .017, .01, .005, .002, 0.)),
        chest_big=WordRole(path_ratio=(0., .1375), hz=3.6, start_scale=1.08, scale_seconds=.1,
                           tilt_start_deg=2.5, blur_seconds=.1, floats=True, rise_ratio=.006, edge=False,
                           curve=(1., .716, .568, .455, .364, .295, .239, .193, .159, .125,
                                  .1, .08, .063, .048, .035, .024, .015, .008, .003, 0.)),
        chest_other=WordRole(path_ratio=(-.272, 0.), hz=3.6, start_scale=1., scale_seconds=.1,
                             tilt_start_deg=0., blur_seconds=.08, floats=False, edge=False,
                             curve=(1., .735, .566, .449, .357, .291, .24, .199, .163, .133, .112, .087,
                                    .071, .056, .042, .03, .019, .01, .004, 0.)),
        position_damping=.8, tilt_hz=1.25, tilt_damping=.25, blur_em=.04, rise_seconds=.8,
        rest_tilt_deg=.8, sway_deg=1., sway_ratio=.007, sway_seconds=1.6, sway_phase_seconds=.47)),
    head_lead_behind=True,
    text_case="block_first_upper", one_big_word=True, opening_fade=False,
    # Glow measured around FINALLY over 36 frames of the reference against
    # its text-free frames, away from the white words and from footage
    # already red: the red channel rises by 0.23, 0.18, 0.12, 0.10, 0.08,
    # 0.05 of its headroom at 1, 2, 3, 6, 8, 11 px, gone by 15 px. A 7 px
    # Gaussian (at 720 px wide) of the ink at 56% reproduces it within 0.03
    # at every distance. (An earlier fit around EVERYTHING, 12 px at 85%,
    # had counted red text above that word as glow.) The chest's red words
    # have none ("there!"), and white words have no edge (it read as a drop
    # shadow on the red).
    glow=WordGlow(text_sigma_ratio=.0097, text_alpha=.56, other_color="#000000",
                  other_sigma_ratio=.0038, other_alpha=.8, text_color="#FF3C32"),
    # Medians of the reference's letter fill (at least 4 px inside the ink
    # edge, four frames, about 115k pixels) per band of the luma of its
    # text-free frame behind: red about 252 over any footage, pink
    # (254, 108, 110) over black, pure red from mid-grey up. Edges come from
    # each pixel's shade of the text colour.
    footage_tint=((16., (254., 108., 110.)), (48., (253., 99., 96.)), (80., (253., 79., 67.)),
                  (112., (250., 60., 38.)), (144., (251., 9., 4.)), (176., (252., 0., 0.))),
    lead_in=LeadInText(font_key="library_league_spartan_static_leaguespartan_extrabold", color="#FFFFFF",
                       # "We're gonna": 56 px capitals at 1280 (6.6% of the
                       # height for League Spartan), its words 0.18 em apart.
                       height_ratio=.066, gap_ratio=.003, word_space_em=.12,
                       landscape_height_ratio=.099, landscape_gap_ratio=.005),
    # The reference's big words span up to about 86% of the width (FINALLY 43-661 px).
    # Measured on the reference (720x1280): every big word is fitted to about
    # 78% of the width (FINALLY 567 px, release 555, EVERYTHING 575) unless
    # its capitals would pass 10% of the height ("there!" 522 px wide, 128 px
    # tall); the chest's first ink starts about 3% of the height above the
    # face detector's chin line (release 628 px against 668), and a chest
    # word's small words sit with their baseline about 23 px into it ("is
    # going to be" over "there!").
    poster=PosterLayout(cap_ratio=.1, landscape_cap_ratio=.15, max_width_ratio=.78,
                        head_tuck_share=.45, head_fallback_ratio=.3,
                        chest_gap_ratio=-.03, chest_fallback_ratio=.49,
                        # The head word, drawn over its small words, should hide only
                        # their lower edge: their baseline just above its ink.
                        chest_step_share=.6, head_gap_ratio=.005, lead_overlap_ratio=-.006,
                        chest_lead_overlap_ratio=.018,
                        # Measured on shot person maps: the reference's head hides 9%
                        # of FINALLY's box; words that still read hide up to 33%
                        # (TUESDAY .25, FLIGHT .30, RACE. .33 on leclerc); ones that do
                        # not, 37% and more ("like" .37 on a close-up, "HE" .67).
                        max_hidden_share=.35,
                        second_chest_color="#FFFFFF"))

# VEED's pale-yellow serif words (extreme_sports_adrenaline_montage letterboxed
# in 720x1280, picture rows 370-909), measured frame by frame: Gloock tracked
# -0.06 em (the predicted ink heights match within 3%), #FDF594. The big group
# spans x 64-655 (82% of the width, left-aligned) with its ascender line at
# y 313, 57 px (7.9% of the width) above the picture; its words cut in at their
# onsets. Its largest group ("and a") is about 248 px: an ascender 36% of the
# picture height, the cap that keeps one short word from filling the picture.
# Its smallest top group is 128 px; "running like" and "towards our" (114-115 px
# to fit) go on the small line instead, hence the 120 px floor.
# The small words (Gloock 87 px: 12.1% of the width, tracked as the big ones,
# words 0.26 em apart) are centred with their baseline 50 px (6.9%) under the
# picture, so only ascenders reach in.
HORIZON = BackgroundCardStyle(
    font_key="library_gloock_gloock_regular", tracking_em=-.06, text_color="#FDF594", card_color=None,
    layout=CardLayout(max_width_ratio=.82, max_height_ratio=.36, anchor_ratio=0.,
                      portrait_max_height_ratio=.36, portrait_anchor_ratio=0.,
                      anchor_share=0., ink_fill=1., pad_x_em=0., align="left", picture_rise_ratio=.079,
                      min_font_ratio=120 / 720),
    motion=CardMotion(kind="settle", settle_seconds=1 / 30, settle_em=0., fade_share=0.),
    text_case="as_spoken",
    # Hair crossing a word stays at or under a third (Tom Holland interview,
    # solo podcast); words lost behind a body reach .7-.9 (Real Steel).
    max_word_cover=.35,
    lead_in=LeadInText(font_key="library_gloock_gloock_regular", color="#FDF594",
                       height_ratio=.121, gap_ratio=.069, trailing=True, word_space_em=.26))

# Behind headline: a Spider-Man fan edit, measured frame by frame.
ECLIPSE = BackgroundCardStyle(
    font_key="library_anton_anton_regular", tracking_em=0., text_color="#F2F2F2", card_color=None,
    layout=CardLayout(max_width_ratio=.88, max_height_ratio=.15, anchor_ratio=.2,
                      portrait_max_height_ratio=.085, portrait_anchor_ratio=.2,
                      anchor_share=0., ink_fill=1., pad_x_em=0., max_lines=2,
                      head_offset_ratio=.10, portrait_head_offset_ratio=-.02, top_margin_ratio=.05),
    motion=CardMotion(kind="dim"), text_case="upper",
    # The strongest spoken beats win (sentence ends, pauses, drawn-out words,
    # cuts) rather than the earliest eligible lines; 3 s apart keeps them rare.
    headlines=HeadlinePick(min_gap_seconds=3., beat_scoring=True))


# Overdrive: a motorbike POV edit, measured frame by frame. Ordinary words are
# the caption line, one at a time, in Druk Wide Medium (the reference's face).
# An intense word fills the frame in front of the footage: Anton capitals
# thickened 0.02 em and letter-spaced, stretched to 88% of the width (ink up
# to 40% of the height), translucent white, red for the heaviest.
# Heavy words (red, +3 beat score): violence, death, rage, faith. Strong
# words (white): vulnerability, drive and absolutes. Only these become giant;
# beat_score decides which of them land.
OVERDRIVE_HEAVY_WORDS = frozenset({
    "hate", "hated", "kill", "killed", "dead", "death", "die", "died", "war", "blood", "fire", "revenge",
    "rage", "god", "hell", "destroy", "destroyed", "burn", "scream", "pain"})
OVERDRIVE_WORDS = OVERDRIVE_HEAVY_WORDS | frozenset({
    "angry", "anger", "sorry", "alone", "lonely", "afraid", "scared", "fear", "hurt", "broken", "lost",
    "cry", "cried", "tears", "sad", "empty", "weak", "tired", "free", "alive", "fight", "never",
    "forever", "love", "loved", "dream", "believe", "everything", "nothing", "enough", "crazy",
    "insane", "air", "breathe", "soul", "heaven", "pray", "faith", "enemy", "win", "lose"})
# Rahul 2026-11-28: every giant word red (revision 1: red for heavy words
# only, white for the rest); heavy words still win a conflict.
OVERDRIVE = BackgroundCardStyle(
    font_key="library_anton_anton_regular", tracking_em=.04, text_color="#E0182D", card_color=None,
    layout=CardLayout(max_width_ratio=.88, max_height_ratio=.40, anchor_ratio=.47,
                      portrait_max_height_ratio=.22, portrait_anchor_ratio=.47,
                      anchor_share=.5, ink_fill=1., pad_x_em=0., max_words=1, stretch_to_width=True),
    motion=CardMotion(kind="cut", fade_out_seconds=.17), text_case="upper", behind=False, text_opacity=.6,
    fit_caption_width=True, weight_boost_em=.02,
    headlines=HeadlinePick(min_words=1, max_words=1, min_gap_seconds=4., needs_face=False, avoid_cuts=False,
                           words=OVERDRIVE_WORDS,
                           accent_words=OVERDRIVE_HEAVY_WORDS,  # the accent colour gives them priority
                           accent_color="#E0182D", strip_punctuation=True, beat_scoring=True))

# Luxe: a real-estate promo (720x1280, 29.97 fps, Rahul's reference
# 2026-12-10), measured frame by frame: 14 lock-ups in 35.7 s, every other
# word one at a time in white italics. Big words and the small words over
# them in Helvetica Now Display ExtraBold (the reference reads Black), slanted
# big words in its Black Italic, talk words in Inter Medium Italic.
# Fills: one gold and one magenta, each pixel taking its colour from the luma
# of the footage under it, so the footage's texture and edges show through
# (the knit in "buyers", hard colour edges along a lamp post in "more");
# neither has a gradient across the word. Measured 2026-12-12 in true BT.709
# colour (OpenCV decodes with BT.601 and reads saturated colours darker), the
# footage under the letters inpainted from their surroundings on every held
# frame of eight lock-ups (870k gold, 290k magenta pixels), medians by luma:
# gold (254, 240, 1) at 0-40, (251, 213, 2) at 60-80, (249, 194, 4) at
# 100-120, (250, 186, 2) at 140-160, (250, 174, 1) at 180-200; magenta
# (252, 155, 250) at 0-40, (249, 116, 242) at 60-80, (246, 95, 218) at
# 100-120, (246, 66, 206) at 140-160, (247, 34, 199) at 180-200.
# The second lock-up of a stacked pair is white ("every
# single month", "stronger offers").
# Big x-heights 55-86 px (4.3-6.7% of the height), widths up to 92% of the
# width ("photography"); measured on round letters (2026-12-11) the "o" of
# an uncapped big word is 74-82 px (home, million, video; opener x-height
# 77). Read the same way (dense-ink rows of the x-height band), our
# opener at 5.8% measured 72 px against the reference's 77, its width 382
# against 410 px, so the x-height is 6.2% of the height; the widest, "photography",
# spans 583 of 720 px (at most 81% of the width). Small words 0.62 of the
# big size, their baseline on its x-height top (measured on photography,
# exactly, video, a lifestyle, luxury: 0 to 0.13 of the x-height above;
# the apparent overlap is ascenders and descenders). Chest lock-ups sit on a baseline at about 58.5% of the
# height (buyers 739, exactly 741, miss it 734, video 750 px).
# Entrance (exactly, photography, story, buyers): from the left, the centre
# offset per frame 221, 143, 97, 68, 47, 32, 20, 11, 5, 2, 0 px (30.7% of the
# width), its edges sharpening over about 0.3 s. Exit: the reference
# cuts out on a whip transition in about 3 frames; here a 0.1 s smear right.
# Big words appear about 0.25 s before spoken. Talk words: a letter about 0.45
# face heights wide, baseline about 0.65 of our face detector's heights below
# its chin (1.65 measured on the reference's own face boxes).
LUXE_GOLD = ((0., "#FDC701"), (1., "#FDC701"))  # recoloured by the footage (``LUXE.footage_tint``)
LUXE_MAGENTA = ((0., "#EB00B8"), (1., "#EB00B8"))  # one colour, lifted by the footage (``LUXE.footage_lift``)
LUXE_WHITE = ((0., "#FFFFFF"), (1., "#FFFFFF"))
LUXE_FUNCTION_WORDS = frozenset({
    "over", "under", "into", "onto", "from", "with", "about", "this", "that", "these", "those", "they", "them",
    "their", "there", "here", "your", "yours", "what", "when", "where", "which", "while", "than", "then",
    "were", "been", "being", "have", "just", "also", "even", "only", "very", "really", "every", "each",
    "something", "anything", "nothing", "someone", "it's", "that's", "you're", "they're",
    "we're", "don't", "doesn't", "didn't", "can't", "won't", "isn't", "aren't", "looking", "means", "mean"})
LUXE = BackgroundCardStyle(
    font_key="library_helvetica_now_display_extra_bold", tracking_em=-.05, text_color="#FDC701", card_color=None,
    layout=CardLayout(max_width_ratio=.86, max_height_ratio=.2, anchor_ratio=.5,
                      portrait_max_height_ratio=.2, portrait_anchor_ratio=.5,
                      anchor_share=0., ink_fill=1., pad_x_em=0., word_space_em=.22),
    motion=CardMotion(kind="slide", slide=SlideMotion(
        path_ratio=.307, curve=(1., .647, .439, .308, .213, .145, .09, .05, .023, .009, 0.),
        # The blur clears over about 4 frames (Rahul 2026-12-12: the pink and
        # gold words flickered dark as they came in; a 2-frame blur jumped from
        # the see-through smear to full colour in one frame). The reference
        # firms up over about 5 frames: its "story" reads (202, 87, 181),
        # (215, 86, 189), (226, 85, 197) ... (235, 54, 219) as decoded.
        lead_path_share=.5, blur_em=.05, blur_seconds=.07, smear_seconds=.05,
        exit_seconds=.1, exit_ratio=.7)),
    # The reference's big words are solid: its magenta keeps green 0 over
    # footage with green 188 and its gold keeps blue 10 over blue 171 (90%
    # opacity would show 19 and 26). Font checked letter by letter on
    # its "photography" (2026-12-11): Helvetica Now Display ExtraBold at its
    # own weight (the "o" stroke 0.274 of its height against the font's
    # 0.288, the difference one threshold pixel); horizontal terminals on
    # e/s/a rule out Arial; letter spacing -0.04 to -0.06 em by word
    # (photography, home, luxury), -0.05 here.
    text_case="as_spoken", opening_fade=False,
    # The magenta moves toward a pale pink #FD9FFA by the share the measured
    # green gives (159 at luma 0-40, 34 at 180-200); blue and red then land
    # within 10 of the measured medians above.
    footage_lift=((LUXE_MAGENTA, ((0., 1.), (30., .95), (50., .8), (70., .73), (90., .67), (110., .6),
                                  (130., .48), (150., .41), (170., .34), (190., .22), (230., .12), (255., .08)),
                   "#FD9FFA"),),
    # The gold (``text_color``, ``LUXE_GOLD``) recoloured by the footage
    # luma under each pixel, the measured interiors above.
    footage_tint=((10., (255., 240., 1.)), (30., (254., 239., 1.)), (50., (252., 224., 2.)),
                  (70., (251., 212., 2.)), (90., (250., 201., 2.)), (120., (250., 195., 2.)),
                  (150., (250., 186., 2.)), (170., (250., 179., 2.)), (190., (250., 174., 1.)),
                  (215., (249., 171., 2.))),
    # Small words 0.3 em apart: the reference's gaps are 0.4 ("see your")
    # to 0.74 ("I put") of their x-height; 0.22 em gave 0.33 and read as
    # one word ("wasinFormula"); ink to ink, 0.3 em is over half an x-height.
    lead_in=LeadInText(font_key="library_helvetica_now_display_extra_bold", color="#FFFFFF",
                       height_ratio=.03, gap_ratio=0., word_space_em=.3),
    lockup=LockupLayout(
        xheight_ratio=.062, landscape_xheight_ratio=.09, max_width_ratio=.81,
        lead_size_share=.62, lead_line_share=.57,
        accent_size_share=1.09, accent_gap_share=-.18,
        chest_baseline_ratio=.585, chest_chin_gap_ratio=.015, head_face_share=.2,
        fills=(LUXE_GOLD, LUXE_MAGENTA), second_fill=LUXE_WHITE,
        min_score=2., min_gap_seconds=1.2, early_seconds=.25, big_after_seconds=.15, small_early_seconds=.15, hold_seconds=.6, max_seconds=2.5,
        head_lane_talk_words=3, head_lane_words=5, head_lane_max_face_share=.1,
        head_lane_min_letters=5, opening_head=True, slant_deg=10.,
        # The reference's slanted "luxury" is Helvetica Now Display Black
        # Italic (heavier than ExtraBold slanted 10 degrees; Rahul supplied
        # the face 2026-12-12).
        slant_font_key="library_helvetica_now_display_helveticanowdisplay_blackita", function_words=LUXE_FUNCTION_WORDS,
        talk=TalkWords(letter_face_share=.45, min_font_ratio=.03, max_font_ratio=.1, fallback_font_ratio=.05,
                       baseline_face_heights=.65, fallback_baseline_ratio=.58, max_width_ratio=.86,
                       min_seconds=.17)),  # 4 frames: the reference never shows a talk word for fewer
    # The reference's footage edit (2026-12-10, frame by frame): its cuts
    # alternate a whip (about 10 frames of directional blur, sharpness down
    # about 100x on the cut) and an exposure flash (luma +80, gone in about
    # 6 frames), starting with a whip.
    footage=FootageMotion(whip_half_seconds=.17, whip_radius_ratio=.12, whip_angle=20.,
                          flash_seconds=.2, flash_lift=.55))


@dataclass(frozen=True)
class CardChoice:
    caption_index: int
    text: str
    start: float
    end: float
    onsets: tuple[float, ...] = ()  # per big word, for the "settle" entry
    lead: tuple[tuple[str, float], ...] = ()  # lead-in (word, onset)
    color: str | None = None  # None: the style's ``text_color``
    # Spring entrance path of the big word: "head" (the poster's first word)
    # or "chest" (``WordSpring.head_path_ratio`` / ``chest_path_ratio``).
    enter_from: str = ""
    # Start of the poster this card belongs to; its words sway in time from
    # it (``WordSpring.sway_phase_seconds``). None: the card's own start.
    poster_start: float | None = None
    score: float = 0.  # ``beat_score`` when the pick ranks by it
    # Every caption block the card replaces (lock-ups span several); empty:
    # ``caption_index`` alone.
    caption_indices: tuple[int, ...] = ()
    fill: tuple[tuple[float, str], ...] | None = None  # big words' gradient (``RenderedWord.fill_gradient``)
    # Luxe's opener: the last ``lead`` word is a big accent in this gradient
    # (the reference's magenta "2" beside "I put these"); None: no accent.
    accent_fill: tuple[tuple[float, str], ...] | None = None
    slant: float = 0.  # the big words' oblique, degrees (``WordTransform.skew``)


def card_font_path(card: BackgroundCardStyle) -> str:
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    return str(FONT_REGISTRY[card.font_key].path)


def _big_font(choice, card: BackgroundCardStyle) -> tuple[str, float]:
    """The big words' font path and synthetic skew (degrees): a slanted
    lock-up takes ``LockupLayout.slant_font_key``, a true italic, unskewed."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
    key = card.lockup.slant_font_key if card.lockup is not None and choice.slant else None
    return (str(FONT_REGISTRY[key].path), 0.) if key else (card_font_path(card), choice.slant)


def card_head(texts: list[str], max_words: int = 2) -> int:
    """How many opening words go on the next card: one, or two after a short lead word."""
    if not texts or not any(c.isalnum() for c in texts[0]):
        return 1 if texts else 0
    first = texts[0].strip()
    bare = first.strip(_PUNCT).lower()
    if (max_words > 1 and len(texts) > 1 and (len(bare) <= LEAD_MAX_LETTERS or bare in LEAD_WORDS)
            and not first.endswith(tuple(_PUNCT))):
        return 2
    return 1


def _cased(text: str, card: BackgroundCardStyle, group: int = 0) -> str:
    """``text_case``: "lower", "upper", "as_spoken", or "block_first_upper"
    (a block's first group in capitals, its later groups lower case)."""
    if card.text_case == "block_first_upper":
        return text.upper() if group == 0 else text.lower()
    return text.lower() if card.text_case == "lower" else text.upper() if card.text_case == "upper" else text


_DROPPED_STOPS = ",.;:"


# Adverbs of manner without -ly that lean as the -ly ones do (the
# reference's "see your home fast"). Kept to "fast": "hard", "late" or
# "quick" read as adjectives as often, and leaning those is unmeasured.
_FLAT_ADVERBS = frozenset({"fast", "faster"})


def _word_key(text: str) -> str:
    return text.strip().strip("\"'“”‘’!?").lower()


def _leans(text: str, opener_word: str | None = None) -> bool:
    """A lone adverb ("exactly", "fast") or the opener's big word coming back
    (the reference's closing "luxury"): the reference's leaning big words.
    Its other big words (photography, lifestyle, million, home, demand,
    offers) stand upright."""
    word = _word_key(text)
    if " " in word or not word.isalpha():
        return False
    return ((len(word) >= 5 and word.endswith("ly")) or word in _FLAT_ADVERBS
            or (opener_word is not None and word == opener_word))


def choose_cards(plans, states, card: BackgroundCardStyle, fits_on_top=None) -> list[CardChoice]:
    """Every word of every block on a card: consecutive cards from each word's onset.

    A block's first card starts when the block is shown, its last ends with it;
    each other card holds until the next card's first word is spoken. With a
    lead-in, a block is split the same way into VEED's groups
    (``lead_in_split``): a short small phrase, then its last word or two big.
    ``fits_on_top(words, end)``: with trailing small lines, big words that
    fail it become a group of their own on the small line, and the next group
    starts after them; with a lead-in above, two big words that fail it leave
    only the last word big and the other joins the lead-in. A group's last
    word that would be replaced within MIN_WORD_SHOW_SECONDS of being spoken
    opens the next group instead.
    """
    starts = [plan.caption.start for plan in plans] + [float("inf")]
    choices = []
    for ci, plan in enumerate(plans):
        shown = [s for s in states if starts[ci] - 1e-6 <= s.start < starts[ci + 1] and s.rendered_words]
        words = [w for w in plan.caption.words if w.text.strip()]
        if not shown or not words:
            continue
        block_start, block_end = min(s.start for s in shown), max(s.end for s in shown)
        groups, down, last_big, index = [], set(), set(), 0
        while index < len(words):
            if card.lead_in is not None:
                split = (trailing_split if card.lead_in.trailing
                         else content_word_split if card.one_big_word else lead_in_split)
                available = len(words) - index
                while True:
                    texts = [w.text for w in words[index:index + available]]
                    count = sum(split(texts))
                    following = words[index + count] if index + count < len(words) else None
                    # A group is replaced when the next one starts, so a last word spoken
                    # just before that would flash for a frame: it opens the next group.
                    if (count > 1 and following is not None and not card.one_big_word
                            and following.start - words[index + count - 1].start < MIN_WORD_SHOW_SECONDS):
                        available = count - 1
                        continue
                    break
                if fits_on_top is not None and card.lead_in.trailing:
                    big = split(texts)[0]
                    if not fits_on_top(words[index:index + big], words[index + count - 1].end):
                        count = big
                        down.add(len(groups))
                elif fits_on_top is not None:
                    lead, big = split(texts)
                    if big > 1 and not fits_on_top(words[index + lead:index + count], words[index + count - 1].end):
                        last_big.add(len(groups))
            else:
                count = card_head([w.text for w in words[index:]], card.layout.max_words)
            groups.append(words[index:index + count])
            index += count
        onsets = [max(block_start, g[0].start) for g in groups]
        onsets[0] = block_start
        if card.poster is not None:
            # A later group shows once the previous group's big word is said.
            for k in range(1, len(groups)):
                said = groups[k - 1][-1]  # transcripts stretch word ends: count at most this long
                said_end = min(said.end, said.start + card.poster.spoken_word_seconds)
                onsets[k] = max(onsets[k - 1] + card.poster.min_group_gap_seconds,
                                min(groups[k][0].start, said_end))
            onsets = [min(t, block_end) for t in onsets]
        ends = onsets[1:] + [block_end]
        for number, (group, start, end) in enumerate(zip(groups, onsets, ends)):
            if end - start <= 1e-6:
                continue
            if card.lead_in is not None:
                choice = _lead_in_card(ci, group, start, end, card, number in down, number in last_big,
                                       paced=card.poster is not None and number > 0)
                if card.text_case == "block_first_upper":
                    choice = replace(choice, text=_cased(choice.text, card, number))
                choices.append(choice)
                continue
            text = " ".join(w.text.strip() for w in group)
            choices.append(CardChoice(ci, _cased(text, card), start, end))
    return choices


def pick_headlines(plans, states, card: BackgroundCardStyle, analyses, beats=()) -> list[CardChoice]:
    """One card per picked block (``HeadlinePick``), its words' onsets for the "dim" entry."""
    from bisect import bisect_right
    pick = card.headlines
    samples = sorted(analyses, key=lambda a: a.timestamp)
    tops = shot_head_tops(samples)
    cuts = [a.timestamp for a in samples if a.scene_cut]
    starts = [plan.caption.start for plan in plans] + [float("inf")]
    spoken = sorted((w for plan in plans for w in plan.caption.words if w.text.strip()), key=lambda w: w.start)
    median = sorted(w.end - w.start for w in spoken)[len(spoken) // 2] if spoken else 0.
    candidates = []
    for ci, plan in enumerate(plans):
        shown = [s for s in states if starts[ci] - 1e-6 <= s.start < starts[ci + 1] and s.rendered_words]
        words = [w for w in plan.caption.words if w.text.strip()]
        if not shown or not pick.min_words <= len(words) <= pick.max_words:
            continue
        start, end = min(s.start for s in shown), max(s.end for s in shown)
        during = [a for a in samples if start <= a.timestamp < end]
        faced = sum(bool(a.face_boxes) for a in during) * 2 > len(during)
        crosses_cut = bisect_right(cuts, start + 1e-6) != bisect_right(cuts, end - 1e-6)
        bare = {w.text.strip().strip(_PUNCT).lower() for w in words}
        if ((pick.avoid_cuts and crosses_cut)
                or (pick.needs_face and (_head_top_at(start, tops) is None or not faced))
                or (pick.words is not None and not bare & pick.words)):
            continue
        onsets = tuple(min(end, max(start, w.start)) for w in words)
        color = pick.accent_color if bare & pick.accent_words else None
        texts = [w.text.strip().strip(_PUNCT) if pick.strip_punctuation else w.text.strip() for w in words]
        choice = CardChoice(ci, _cased(" ".join(texts), card), start, end, onsets, color=color)
        if pick.beat_scoring:
            later = [w.start for w in spoken if w.start >= words[-1].end - 1e-6]
            choice = replace(choice, score=beat_score(words, BeatEvidence(
                heavy=color is not None, median_duration=median,
                pause_after=(later[0] if later else float("inf")) - words[-1].end,
                cut_distance=min((abs(c - words[0].start) for c in cuts), default=float("inf")),
                music_distance=min((abs(b - words[0].start) for b in beats), default=float("inf")),
                repeated=any(c.text == choice.text and choice.start - c.start < REPEAT_WINDOW_SECONDS
                             for c in candidates))))
        candidates.append(choice)
    choices = []
    rank = ((lambda c: (-c.score, c.start)) if pick.beat_scoring else (lambda c: (c.color is None, c.start)))
    for choice in sorted(candidates, key=rank):
        if all(choice.start - other.end >= pick.min_gap_seconds or other.start - choice.end >= pick.min_gap_seconds
               for other in choices):
            choices.append(choice)
    return sorted(choices, key=lambda c: c.start)


REPEAT_WINDOW_SECONDS = 15.
BEAT_SYNC_SECONDS = 2 / 30  # a cut or music beat this close to the onset lands on it


@dataclass(frozen=True)
class BeatEvidence:
    """Timing evidence around one candidate (seconds; distances are inf when absent)."""

    heavy: bool = False  # contains an accent word
    median_duration: float = 0.  # the speaker's median word length
    pause_after: float = 0.
    cut_distance: float = float("inf")  # nearest scene cut to the onset
    music_distance: float = float("inf")  # nearest music beat (prosody.music_beats) to the onset
    repeated: bool = False  # the same word was a candidate in the last REPEAT_WINDOW_SECONDS


def beat_score(words, evidence: BeatEvidence) -> float:
    """How strongly the timing marks ``words`` as a spoken beat (higher is stronger).

    +3 for a heavy (accent) word; +0..2 as it is drawn out beyond the median
    word length; +1 for a pause of 0.25 s or more after it; +1 when it ends a
    sentence (+0.5 more for "!"); +1 when the edit cuts, and +1 when a music
    beat hits, within ``BEAT_SYNC_SECONDS`` of its onset; -2 when repeated.
    """
    duration = words[-1].end - words[0].start
    median = evidence.median_duration
    stretch = min(2., max(0., duration / median - 1.)) if median > 0 else 0.
    last = words[-1].text.strip().rstrip("\"'”’")
    return round((3. if evidence.heavy else 0.) + stretch + (1. if evidence.pause_after >= .25 else 0.)
                 + (1. if last.endswith((".", "?", "!", "…")) else 0.) + (.5 if last.endswith("!") else 0.)
                 + (1. if evidence.cut_distance <= BEAT_SYNC_SECONDS else 0.)
                 + (1. if evidence.music_distance <= BEAT_SYNC_SECONDS else 0.)
                 - (2. if evidence.repeated else 0.), 3)


_SENTENCE_END = (".", "?", "!", "…")
LEAD_IN_GROUP_WORDS = 4
# Shortest time a group's last word is on screen before the next group replaces
# it; a later word joins the next group instead ("to" timed 10 ms before "me,").
# Two frames: across the sealed Skyline and Horizon plans of 2026-11-12, flashes
# lasted 0.01-0.06 s and ordinary fast speech 0.10 s or more.
MIN_WORD_SHOW_SECONDS = .08


def _group_size(texts: list[str]) -> int:
    """Words in the next group: up to ``LEAD_IN_GROUP_WORDS``, ending after a sentence end."""
    count = 0
    for count, text in enumerate(texts[:LEAD_IN_GROUP_WORDS], 1):
        if text.strip().endswith(_SENTENCE_END):
            break
    return count


def lead_in_split(texts: list[str]) -> tuple[int, int]:
    """(lead-in, big) word counts of the next group, as in VEED's lime words
    (montage and podcast): up to four words, ending after a sentence end;
    the last two big when there are three or more, else the last one ("We got"
    + "ONE SHOT", "has" + "A NEGATIVE", "You" + "KNOW", "CONNOTATION.")."""
    count = _group_size(texts)
    big = 2 if count >= 3 else min(count, 1)
    return count - big, big


# The reference's longest small line is four words ("is going to be" + "there!");
# longer ones read as clutter on fast speech ("now than you were, because").
CONTENT_GROUP_WORDS = 5
# Spoken contractions that never carry a group ("We're gonna" + "FINALLY").
SPOKEN_FILLERS = frozenset({"gonna", "wanna", "gotta", "kinda", "sorta", "going", "being", "really", "about"})


def content_word_split(texts: list[str]) -> tuple[int, int]:
    """(lead-in, big) word counts of the next group with one big word: up to
    ``CONTENT_GROUP_WORDS`` words ending at the first content word (not a
    lead word, over ``LEAD_MAX_LETTERS`` letters) or a sentence end, as in
    the Blaze reference ("We're gonna" + "FINALLY", "is going to be" + "there!")."""
    count = 0
    for count, text in enumerate(texts[:CONTENT_GROUP_WORDS], 1):
        bare = text.strip().strip(_PUNCT).lower()
        # A contraction is filler when its stem is ("we're", "I'm"; not "everything's").
        stem = bare.replace("’", "'").split("'")[0]
        filler = (bare in LEAD_WORDS or bare in SPOKEN_FILLERS
                  or (stem != bare and (len(stem) <= LEAD_MAX_LETTERS or stem in LEAD_WORDS)))
        if text.strip().endswith(_SENTENCE_END) or (len(bare) > LEAD_MAX_LETTERS and not filler):
            break
    return count - 1, min(count, 1)


def trailing_split(texts: list[str]) -> tuple[int, int]:
    """(big, small) word counts of the next group, as in VEED's yellow serif
    words (montage): up to four words, ending after a sentence end; the first
    two big when there are three or more, else the first one ("We got" +
    "one shot", "the crazy" + "one?", "wildest" + "dreams?", "Good.")."""
    count = _group_size(texts)
    big = 2 if count >= 3 else min(count, 1)
    return big, count - big


def _lead_in_card(ci, words, start, end, card: BackgroundCardStyle, down: bool = False,
                  last_word_big: bool = False, paced: bool = False) -> CardChoice:
    if down:
        head, lead = [], words
    elif card.lead_in.trailing:
        big_count, _ = trailing_split([w.text for w in words])
        head, lead = words[:big_count], words[big_count:]
    else:
        lead_count, _ = lead_in_split([w.text for w in words])
        if last_word_big or card.one_big_word:
            lead_count = len(words) - 1
        lead, head = words[:lead_count], words[lead_count:]
    onsets = [min(end, max(start, w.start)) for w in head]
    lead_onsets = [min(end, max(start, w.start)) for w in lead]
    if card.poster is not None and not paced:  # the head's small words come in as one line
        lead_onsets = [start] * len(lead_onsets)
    if paced:  # ``PosterLayout`` pacing: small words in quick succession, then the big word
        poster = card.poster
        lead_onsets = [min(t, start + k * poster.lead_stagger_seconds) for k, t in enumerate(lead_onsets)]
        delay = poster.big_delay_seconds if lead else 0.
        onsets = [min(end, max(start, min(t, start + delay))) for t in onsets]
    if lead_onsets and (down or not card.lead_in.trailing):
        lead_onsets[0] = start
    else:
        onsets[0] = start
    return CardChoice(ci, _cased(" ".join(w.text.strip() for w in head), card), start, end, tuple(onsets),
                      tuple((w.text.strip(), t) for w, t in zip(lead, lead_onsets)))


@dataclass(frozen=True)
class CardGeometry:
    font_px: int
    words: tuple[tuple[str, int], ...]  # (word, text slot centre, renderer convention)
    baseline: int
    card: tuple[int, int, int, int]  # x0, y0, x1, y1
    baselines: tuple[int, ...] = ()  # per word on multi-line cards; empty: all on ``baseline``
    scale_x: float = 1.  # horizontal stretch of every word (``CardLayout.stretch_to_width``)
    picture: tuple[int, int] | None = None  # (top, bottom) rows the type hangs from; None: the frame
    # Placed small words (word, slot, font px) on ``lead_baseline`` (poster
    # layout); empty: ``fit_lead_in`` places them.
    lead_slots: tuple[tuple[str, int, int], ...] = ()
    lead_baseline: int | None = None
    # Per lead slot, px its baseline sits above ``lead_baseline`` (Luxe's
    # opener stacks its small words on two lines); empty: all on it.
    lead_rises: tuple[int, ...] = ()


def head_line(head_top: float | None, video, card: BackgroundCardStyle) -> tuple[float, float] | None:
    """(height cap, card top) as shares of the frame height for a head-anchored
    card, or None to keep the fixed anchor.

    The tallest card ends ``head_tuck_share`` of its height below the head top,
    so at most that bottom share can go behind the person; shorter cards start
    at the same top and end higher. Too little headroom above the person (under
    half the usual cap) keeps the fixed anchor.
    """
    layout = card.layout
    if head_top is None or layout.head_tuck_share is None:
        return None
    if layout.landscape_left_ratio is not None and video.width >= video.height:
        return None
    portrait = video.height > video.width
    cap = layout.portrait_max_height_ratio if portrait else layout.max_height_ratio
    tuck = layout.head_tuck_share
    cap = min(cap, (head_top - layout.top_margin_ratio) / (1 - tuck))
    if cap < .5 * (layout.portrait_max_height_ratio if portrait else layout.max_height_ratio):
        return None
    return cap, head_top - (1 - tuck) * cap


def shot_head_tops(analyses) -> list[tuple[float, float | None]]:
    """(shot start, median top of the person as a share of the height, or None)
    per shot, so every card in a shot shares one line."""
    import numpy as np
    shots: list[list] = []
    for analysis in sorted(analyses, key=lambda a: a.timestamp):
        if analysis.scene_cut or not shots:
            shots.append([])
        shots[-1].append(analysis)
    result = []
    for shot in shots:
        tops = []
        for analysis in shot:
            person = None if analysis.person_map is None else np.asarray(analysis.person_map)
            if person is None or not person.size:
                continue
            maximum = 255. if np.issubdtype(person.dtype, np.integer) else 1.
            rows = np.flatnonzero((person >= maximum * .5).any(axis=1))
            if rows.size:
                tops.append(rows[0] / analysis.map_height)
        # A person in at most half the shot's samples is no line to hold.
        top = float(np.median(tops)) if tops and len(tops) * 2 > len(shot) else None
        result.append((shot[0].timestamp, top))
    return result


def picture_band(analyses, video) -> tuple[int, int]:
    """(top, bottom) rows of the picture in the frame, without letterbox bars.

    A bar row is dark (``LETTERBOX_MAX``) in every analysed frame; only bars
    touching the top or bottom edge count. Without analyses, or with no bars,
    the picture is the whole frame."""
    boxes = [box for _, box in picture_samples(analyses)]
    if not boxes:
        return 0, video.height
    return (round(min(box[1] for box in boxes) * video.height),
            round(max(box[3] for box in boxes) * video.height))


# Bars thinner than this share of the frame are noise, not a letterbox.
MIN_BAR_SHARE = .03


def picture_samples(analyses) -> list[tuple[float, tuple[float, float, float, float]]]:
    """(time, (left, top, right, bottom) shares of the frame the picture lights,
    without black bars) per analysed frame with a lit box, in time order: the
    one the vision pass read at full size, else one read from ``gray_map``."""
    import numpy as np
    from magic_hour_subtitles._1_understanding.vision import lit_box
    samples = []
    for analysis in sorted(analyses, key=lambda a: a.timestamp):
        box = analysis.lit_box
        if box is None:
            gray = None if analysis.gray_map is None else np.asarray(analysis.gray_map)
            box = lit_box(gray) if gray is not None and gray.ndim == 2 and gray.size else ()
        if box:
            samples.append((analysis.timestamp, box))
    return samples


def _picture_between(samples, start: float, end: float, video) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) px of the picture lit from ``start`` to ``end`` (the
    last sample before ``start`` when none falls inside); the whole frame
    without samples or with bars under ``MIN_BAR_SHARE``."""
    inside = [box for time, box in samples if start - 1e-6 <= time <= end + 1e-6]
    if not inside:
        inside = [box for time, box in samples if time < start][-1:]
    if not inside:
        return 0, 0, video.width, video.height
    left, top = min(b[0] for b in inside), min(b[1] for b in inside)
    right, bottom = max(b[2] for b in inside), max(b[3] for b in inside)
    if left < MIN_BAR_SHARE and 1 - right < MIN_BAR_SHARE:
        left, right = 0., 1.
    if top < MIN_BAR_SHARE and 1 - bottom < MIN_BAR_SHARE:
        top, bottom = 0., 1.
    return (round(left * video.width), round(top * video.height),
            round(right * video.width), round(bottom * video.height))


def _moved(geometry: CardGeometry, dx: int, dy: int) -> CardGeometry:
    """``geometry`` shifted ``dx``, ``dy`` px."""
    x0, y0, x1, y1 = geometry.card
    return replace(geometry, words=tuple((word, slot + dx) for word, slot in geometry.words),
                   baseline=geometry.baseline + dy, card=(x0 + dx, y0 + dy, x1 + dx, y1 + dy),
                   baselines=tuple(b + dy for b in geometry.baselines),
                   lead_slots=tuple((word, slot + dx, px) for word, slot, px in geometry.lead_slots),
                   lead_baseline=None if geometry.lead_baseline is None else geometry.lead_baseline + dy)


def _word_cover(text, slot, start, end, geometry, video, analyses, card) -> float:
    """Median share of a big word's ink box the person hides while it shows."""
    import numpy as np
    from magic_hour_subtitles._3_creative.typography.typography import measure_text
    run = measure_text(card_font_path(card), geometry.font_px, text, card.tracking_em)
    left = slot - (min(0, run.bbox[0]) + max(run.advance, run.bbox[2])) / 2 + run.bbox[0]
    right = left + run.bbox[2] - run.bbox[0]
    top, bottom = geometry.baseline + run.bbox[1], geometry.baseline + run.bbox[3]
    samples = ([a for a in analyses if start <= a.timestamp < end]
               or [min(analyses, key=lambda a: abs(a.timestamp - start))])
    shares = []
    for analysis in samples:
        person = None if analysis.person_map is None else np.asarray(analysis.person_map)
        if person is None or not person.size:
            continue
        x_scale, y_scale = analysis.map_width / video.width, analysis.map_height / video.height
        patch = person[max(0, int(top * y_scale)):ceil(bottom * y_scale),
                       max(0, int(left * x_scale)):ceil(right * x_scale)]
        maximum = 255. if np.issubdtype(person.dtype, np.integer) else 1.
        if patch.size:
            shares.append(float((patch >= maximum * .5).mean()))
    return float(np.median(shares)) if shares else 0.


def _fits_on_top(words, end, video, analyses, card: BackgroundCardStyle, picture, tops=(), chins=()) -> bool:
    """Whether big ``words`` can show fully on top: large enough, and not lost
    behind the person. Under a head too high for readable words above it
    (``_above_head_px``) they must read where they hang."""
    text = _cased(" ".join(w.text.strip() for w in words), card)
    geometry = fit_card(text, video, card, None, picture)
    if card.layout.min_font_ratio is not None and geometry.font_px < video.width * card.layout.min_font_ratio:
        return False
    if not analyses or not card.behind or card.max_word_cover is None:
        return True
    most = card.max_word_cover
    if _full_frame_portrait(geometry, video):
        seen = _mostly_shown_at(words[0].start, end, tops)
        head, chin = _head_top_at(seen, tops), _head_top_at(seen, chins)
        if (head is not None and chin is not None and card.layout.min_font_ratio is not None
                and _above_head_px(head, video, card) < video.width * card.layout.min_font_ratio):
            most = min(most, CLEAR_WORD_COVER)
    return all(_word_cover(placed, slot, word.start, end, geometry, video, analyses, card) <= most
               for (placed, slot), word in zip(geometry.words, words))


# A head in a quarter of a poster's samples already hides the letters it
# reaches in those frames (the 4K vlog's MANY and TIMES?).
WINDOW_HEAD_SHARE = .25


def person_samples(analyses) -> list[tuple[float, object]]:
    """(time, person map: 1 where the person is, 0 elsewhere) per analysed
    frame with a person map, in time order."""
    import numpy as np
    samples = []
    for analysis in sorted(analyses, key=lambda a: a.timestamp):
        person = None if analysis.person_map is None else np.asarray(analysis.person_map)
        if person is None or not person.size:
            continue
        maximum = 255. if np.issubdtype(person.dtype, np.integer) else 1.
        samples.append((analysis.timestamp, (person >= maximum * .5).astype(np.float32)))
    return samples


def _person_map_between(samples, start: float, end: float):
    """Share of the samples from ``start`` to ``end`` showing the person at
    each map pixel (the last sample before ``start`` when none falls inside),
    or None with no samples. A window, not a shot: a missed cut would average
    a head away."""
    import numpy as np
    inside = [person for time, person in samples if start - 1e-6 <= time <= end + 1e-6]
    if not inside:
        inside = [person for time, person in samples if time < start][-1:]
    inside = [person for person in inside if person.shape == inside[0].shape] if inside else []
    return np.mean(inside, axis=0) if inside else None


def _window_head_top(person, shot_top: float | None) -> float | None:
    """Top of the person over a poster's time window (a share of the height):
    the highest row the person reaches in ``WINDOW_HEAD_SHARE`` of its
    samples, so a head that bobs up mid-poster still clears the head word's
    letters; ``shot_top`` with no person map or no person in it."""
    import numpy as np
    if person is None:
        return shot_top
    rows = np.flatnonzero((person >= WINDOW_HEAD_SHARE).any(axis=1))
    return rows[0] / person.shape[0] if rows.size else shot_top


def _hidden_share(person, box, video) -> float:
    """Share of ``box`` (x0, y0, x1, y1 px) where ``person`` (a map of the
    frame, 0-1 per pixel) shows the person in at least half the samples."""
    import numpy as np
    if person is None:
        return 0.
    height, width = person.shape
    x0, y0, x1, y1 = box
    cols = slice(max(0, int(x0 * width / video.width)), max(1, int(np.ceil(x1 * width / video.width))))
    rows = slice(max(0, int(y0 * height / video.height)), max(1, int(np.ceil(y1 * height / video.height))))
    region = person[rows, cols]
    return float((region >= .5).mean()) if region.size else 0.


def _head_top_at(time: float, tops: list[tuple[float, float | None]]) -> float | None:
    current = tops[0][1] if tops else None
    for start, top in tops:
        if start <= time + 1e-6:
            current = top
    return current


def _mostly_shown_at(start: float, end: float, shots) -> float:
    """``start``, or the start of the later shot (``shots``: (start, value)
    per shot) that ``start`` to ``end`` mostly falls in: speech runs over
    cuts, so a word can come in just before one."""
    starts = [time for time, _ in shots]
    spans = [(min(end, until) - max(start, since), -max(start, since))
             for since, until in zip([float("-inf"), *starts[1:]], [*starts[1:], float("inf")])]
    seconds, since = max(spans, default=(0., -start))
    return -since if seconds > 0 else start


def _mostly_shown_in(choice, shots) -> int:
    """Index in ``shots`` of the one ``choice`` is mostly seen in (``_mostly_shown_at``)."""
    from bisect import bisect_right
    return max(0, bisect_right([time for time, _ in shots], _mostly_shown_at(choice.start, choice.end, shots)) - 1)


def fit_card(text, video, card: BackgroundCardStyle, head_top: float | None = None,
             picture: tuple[int, int] | None = None) -> CardGeometry:
    """Text spans the card width; the card height follows the type, capped.

    ``head_top`` (share of the height) places the card from the person's head
    (``head_line``) instead of the fixed anchor; ``picture`` (``picture_band``)
    is the edge ``CardLayout.picture_rise_ratio`` type hangs from."""
    layout = card.layout
    if layout.picture_rise_ratio is not None:
        if not text:  # every word of the group is on the small line
            return CardGeometry(0, (), 0, (0, 0, 0, 0), picture=picture or (0, video.height))
        return _fit_hanging(text, video, card, picture or (0, video.height))
    if layout.max_lines > 1:
        return _fit_lines(text, video, card, head_top)
    portrait = video.height > video.width
    max_height = layout.portrait_max_height_ratio if portrait else layout.max_height_ratio
    anchor = layout.portrait_anchor_ratio if portrait else layout.anchor_ratio
    headed = head_line(head_top, video, card)
    if headed is not None:
        max_height = headed[0]
    path = card_font_path(card)
    _, bbox = _card_line(path, 1000, text, card.tracking_em, layout.word_space_em)
    ink_w, ink_h = (bbox[2] - bbox[0]) / 1000, (bbox[3] - bbox[1]) / 1000
    left, room = layout.column(video)
    size = min(video.width * room / (ink_w + 2 * layout.pad_x_em),
               video.height * max_height / (ink_h * layout.ink_fill))
    size = max(8, int(size))
    runs, bbox = _card_line(path, size, text, card.tracking_em, layout.word_space_em)
    pad = ceil(size * layout.pad_x_em)
    width = round(bbox[2] - bbox[0]) + 2 * pad
    height = round((bbox[3] - bbox[1]) * layout.ink_fill)
    if layout.align == "left":
        x0 = round(video.width * left)
    else:
        x0 = round((video.width - width) / 2)
    y0 = (round(video.height * headed[1]) if headed is not None
          else round(video.height * anchor - layout.anchor_share * height))
    # Ink centred vertically in the card.
    baseline = round(y0 + height / 2 - (bbox[1] + bbox[3]) / 2)
    origin = x0 + pad - bbox[0]
    words = tuple((word, _word_slot(origin, x, run)) for word, run, x in runs)
    stretch = max(1., video.width * layout.max_width_ratio / width) if layout.stretch_to_width else 1.
    if stretch > 1.:
        centre = x0 + width / 2
        words = tuple((word, round(centre + (slot - centre) * stretch)) for word, slot in words)
        x0, width = round(centre - width * stretch / 2), round(width * stretch)
    return CardGeometry(size, words, baseline, (x0, y0, x0 + width, y0 + height), scale_x=stretch)


# Hanging type's descenders end at least this share of the height, plus this
# share of the font size (the approval check's effect padding), above the
# frame's bottom.
HANGING_BOTTOM_MARGIN_RATIO = .02
HANGING_BOTTOM_PAD_EM = .15


def _fit_hanging(text, video, card: BackgroundCardStyle, picture: tuple[int, int]) -> CardGeometry:
    """One line spanning the column, its ascender line ``picture_rise_ratio``
    of the width above the picture (``CardLayout.picture_rise_ratio``).

    The ascender line is the top of an "l", so a group's line and size depend
    only on its full text: words revealed one by one never move."""
    from magic_hour_subtitles._3_creative.typography.typography import measure_text
    layout = card.layout
    path = card_font_path(card)
    ascender = -measure_text(path, 1000, "l", card.tracking_em).bbox[1] / 1000
    descender = measure_text(path, 1000, "p", card.tracking_em).bbox[3] / 1000
    _, bbox = _card_line(path, 1000, text, card.tracking_em, layout.word_space_em)
    left, room = layout.column(video)
    line = max(video.height * layout.top_margin_ratio, picture[0] - video.width * layout.picture_rise_ratio)
    # A very wide, short frame (1280x534): a full-width word's descenders must
    # still end inside the frame, so the room below the line caps the size too.
    below = video.height * (1 - HANGING_BOTTOM_MARGIN_RATIO) - line
    size = max(8, int(min(video.width * room / ((bbox[2] - bbox[0]) / 1000),
                          (picture[1] - picture[0]) * layout.max_height_ratio / ascender,
                          below / (ascender + descender + HANGING_BOTTOM_PAD_EM))))
    baseline = round(line + ascender * size)
    runs, bbox = _card_line(path, size, text, card.tracking_em, layout.word_space_em)
    x0 = round(video.width * left)
    origin = x0 - bbox[0]
    words = tuple((word, _word_slot(origin, x, run)) for word, run, x in runs)
    card_box = (x0, round(baseline + bbox[1]), x0 + round(bbox[2] - bbox[0]), round(baseline + bbox[3]))
    return CardGeometry(size, words, baseline, card_box, picture=picture)


def _word_slot(origin, x, run) -> int:
    """Renderer convention: draw origin = slot - (min(0, bbox0) + max(advance, bbox2)) / 2."""
    return round(origin + x + (min(0, run.bbox[0]) + max(run.advance, run.bbox[2])) / 2)


def _line_splits(count: int, lines: int):
    """Every split of ``count`` words into ``lines`` non-empty runs, as (start, end) pairs."""
    from itertools import combinations
    for cuts in combinations(range(1, count), lines - 1):
        edges = (0, *cuts, count)
        yield list(zip(edges, edges[1:]))


def _fit_lines(text, video, card: BackgroundCardStyle, head_top: float | None) -> CardGeometry:
    """The largest type over one to ``max_lines`` lines; fewer lines win a tie.

    Each line's ink is capped at ``max_height_ratio`` of the height and
    ``max_width_ratio`` of the width; lines are centred, ``line_gap_em``
    apart. With a head top and ``head_offset_ratio`` the block is centred
    that far below the head, else its top sits at the anchor."""
    layout = card.layout
    portrait = video.height > video.width
    line_cap = video.height * (layout.portrait_max_height_ratio if portrait else layout.max_height_ratio)
    path, words = card_font_path(card), text.split()
    best = None
    for count in range(1, min(layout.max_lines, len(words)) + 1):
        for split in _line_splits(len(words), count):
            lines = [" ".join(words[a:b]) for a, b in split]
            boxes = [_card_line(path, 1000, line, card.tracking_em, layout.word_space_em)[1] for line in lines]
            size = min(min(video.width * layout.column(video)[1] / ((b[2] - b[0]) / 1000),
                           line_cap / ((b[3] - b[1]) / 1000)) for b in boxes)
            if best is None or size > best[0] + 1e-6:
                best = (size, lines)
    size = max(8, int(best[0]))
    laid = [_card_line(path, size, line, card.tracking_em, layout.word_space_em) for line in best[1]]
    gap = round(size * layout.line_gap_em)
    total = sum(round(bbox[3] - bbox[1]) for _, bbox in laid) + gap * (len(laid) - 1)
    offset = (layout.portrait_head_offset_ratio if portrait and layout.portrait_head_offset_ratio is not None
              else layout.head_offset_ratio)
    if head_top is not None and offset is not None:
        top = video.height * (head_top + offset) - total / 2
    else:
        top = video.height * (layout.portrait_anchor_ratio if portrait else layout.anchor_ratio)
    y = y0 = max(round(video.height * layout.top_margin_ratio), round(top))
    placed, baselines, left, right = [], [], video.width, 0
    for runs, bbox in laid:
        width = round(bbox[2] - bbox[0])
        x0 = (round(video.width * layout.column(video)[0]) if layout.align == "left"
              else round((video.width - width) / 2))
        origin, baseline = x0 - bbox[0], round(y - bbox[1])
        for word, run, x in runs:
            placed.append((word, _word_slot(origin, x, run)))
            baselines.append(baseline)
        left, right = min(left, x0), max(right, x0 + width)
        y += round(bbox[3] - bbox[1]) + gap
    return CardGeometry(size, tuple(placed), baselines[0], (left, y0, right, y0 + total), tuple(baselines))


def _card_line(path, size, text, tracking_em, word_space_em=None):
    """Words tracked tight, joined by a space tracked once (CSS letter-spacing shrinks it twice).

    Returns (word, run, x offset) per word and the line's ink box.
    """
    from magic_hour_subtitles._3_creative.typography.typography import load_font, measure_text
    space = (load_font(path, size).getlength(" ") + size * tracking_em if word_space_em is None
             else size * word_space_em)
    runs, x = [], 0.
    for word in text.split():
        run = measure_text(path, size, word, tracking_em)
        runs.append((word, run, x))
        x += run.advance + space
    bbox = (min(x + r.bbox[0] for _, r, x in runs), min(r.bbox[1] for _, r, _ in runs),
            max(x + r.bbox[2] for _, r, x in runs), max(r.bbox[3] for _, r, _ in runs))
    return runs, bbox


def _type_band(card: BackgroundCardStyle, size: int) -> tuple[float, float]:
    """(top, bottom) of the type's fixed band: capitals to descenders, whatever the letters."""
    _, bbox = _card_line(card_font_path(card), size, "Hgp", card.tracking_em)
    return bbox[1], bbox[3]


def _landscape_size(text, video, card: BackgroundCardStyle, room: float) -> int:
    """The largest size that fits ``room`` px wide within the card height limit."""
    _, bbox = _card_line(card_font_path(card), 1000, text, card.tracking_em, card.layout.word_space_em)
    top, bottom = _type_band(card, 1000)
    return max(8, int(min(room / ((bbox[2] - bbox[0]) / 1000 + 2 * card.layout.pad_x_em),
                          video.height * card.adaptive.max_card_height_ratio / ((bottom - top) / 1000))))


def _people_in_band(start, end, video, analyses, adaptive: AdaptiveCards) -> tuple[int, float, float]:
    """(people, left edge px, right edge px) in the landscape card band over a block."""
    import numpy as np
    samples = ([a for a in analyses if start <= a.timestamp < end]
               or [min(analyses, key=lambda a: abs(a.timestamp - start))])
    counts, lefts, rights, faces = [], [], [], []
    for analysis in samples:
        if analysis.person_map is None:
            continue
        person = np.asarray(analysis.person_map)
        person = person >= (255. if np.issubdtype(person.dtype, np.integer) else 1.) * .5
        top = int(adaptive.top_line_ratio * analysis.map_height)
        bottom = ceil((adaptive.top_line_ratio + adaptive.max_card_height_ratio) * analysis.map_height)
        occupied = person[top:bottom].mean(axis=0) > adaptive.occupied_share
        scale = video.width / len(occupied)
        runs, begin = [], None
        for column, taken in enumerate([*occupied, False]):
            if taken and begin is None:
                begin = column
            elif not taken and begin is not None:
                if (column - begin) * scale >= adaptive.min_person_width_ratio * video.width:
                    runs.append((begin * scale, column * scale))
                begin = None
        counts.append(len(runs))
        faces.append(len(analysis.face_boxes or ()))
        if runs:
            lefts.append(runs[0][0])
            rights.append(runs[-1][1])
    if not lefts:
        return 0, 0., 0.
    return (max(int(np.median(counts)), 2 if np.median(faces) >= 2 else 0),
            float(np.median(lefts)), float(np.median(rights)))


_ALPHABET = "abcdefghijklmnopqrstuvwxyz"


@dataclass(frozen=True)
class _CardLane:
    side: str  # "left", "right" or "centre"
    edge: float  # the person's edge the card reaches to, px
    room: float  # px the card may span


def _shot_at(time: float, analyses) -> int:
    """The shot on screen at ``time``: the number of analysed cuts at or before it."""
    return sum(a.scene_cut and a.timestamp <= time + 1e-6 for a in analyses)


def _split_at_cuts(choices, analyses) -> list[CardChoice]:
    """Cards still showing at a cut become one card on each side of it."""
    cuts = [a.timestamp for a in analyses if a.scene_cut]
    pieces = []
    for choice in choices:
        times = [choice.start, *(t for t in cuts if choice.start + 1e-6 < t < choice.end - 1e-6), choice.end]
        pieces += [replace(choice, start=start, end=end) for start, end in zip(times, times[1:])]
    return pieces


def _card_lanes(choices, video, analyses, card: BackgroundCardStyle) -> dict[int, _CardLane]:
    """Per shot, one lane for all its cards: opposite one person, else centred.

    Founder review 2026-11-17: a card may move at a cut, never within a shot,
    so the people are measured over the whole shot's caption time."""
    adaptive = card.adaptive
    centred = _CardLane("centre", video.width / 2, video.width * card.layout.max_width_ratio)
    spans: dict[int, list[float]] = {}
    for choice in choices:
        span = spans.setdefault(_shot_at(choice.start, analyses), [choice.start, choice.end])
        span[0], span[1] = min(span[0], choice.start), max(span[1], choice.end)
    shot_lanes = {}
    for shot, (start, end) in spans.items():
        lane = centred
        people, left, right = _people_in_band(start, end, video, analyses, adaptive) if analyses else (0, 0., 0.)
        if people == 1:
            side = "left" if (left + right) / 2 >= video.width / 2 else "right"
            edge = left if side == "left" else right
            margin = adaptive.edge_margin_ratio * video.width
            room = edge - margin if side == "left" else video.width - margin - edge
            if room >= adaptive.min_side_room_ratio * video.width:
                lane = _CardLane(side, edge, min(room, centred.room))
        shot_lanes[shot] = lane
    return shot_lanes


def _landscape_card(text, video, card: BackgroundCardStyle, size: int, lane: _CardLane) -> CardGeometry:
    """One line on the fixed top line, reaching about one letter into the person."""
    adaptive = card.adaptive
    runs, bbox = _card_line(card_font_path(card), size, text, card.tracking_em, card.layout.word_space_em)
    top, bottom = _type_band(card, size)
    pad = ceil(size * card.layout.pad_x_em)
    width = round(bbox[2] - bbox[0]) + 2 * pad
    # The average letter of the alphabet, not of this word, so a lane's
    # anchored edge stays put from word to word within a shot.
    _, alphabet = _card_line(card_font_path(card), size, _ALPHABET, card.tracking_em)
    cut = adaptive.cut_letters * (alphabet[2] - alphabet[0]) / len(_ALPHABET)
    x0 = (round(lane.edge + cut) - width if lane.side == "left"
          else round(lane.edge - cut) if lane.side == "right"
          else round((video.width - width) / 2))
    margin = round(adaptive.edge_margin_ratio * video.width)
    x0 = max(margin, min(video.width - margin - width, x0))
    y0 = round(video.height * adaptive.top_line_ratio)
    origin = x0 + pad - bbox[0]
    return CardGeometry(size, tuple((word, _word_slot(origin, x, run)) for word, run, x in runs), round(y0 - top),
                        (x0, y0, x0 + width, y0 + round(bottom - top)))


# Room above the head for less than this share of a card's usual height counts
# as no room when the card has a crowded position.
CROWDED_MIN_SHARE = .5


def _portrait_card(text, video, card: BackgroundCardStyle, head_top: float | None) -> CardGeometry:
    """Up to two balanced lines, the head cutting the bottom of the card a little."""
    layout, adaptive = card.layout, card.adaptive
    lines = 1 if len(text.split()) < 2 else 2
    room = head_top - layout.top_margin_ratio if head_top is not None else lines * layout.portrait_max_height_ratio
    line_cap = min(layout.portrait_max_height_ratio, room / (1.15 * lines))
    # A head with only a little room above it would squeeze the card into a
    # sliver ("as" at 5% of the height after a cut, 2026-11-30): with a crowded
    # position the card keeps its size and goes high instead.
    crowded = (adaptive.crowded_top_ratio is not None
               and line_cap < CROWDED_MIN_SHARE * layout.portrait_max_height_ratio)
    if line_cap < .04 or crowded:
        if adaptive.crowded_top_ratio is not None:
            high = replace(layout, portrait_anchor_ratio=adaptive.crowded_top_ratio, anchor_share=0.)
            return fit_card(text, video, replace(card, layout=high), None)
        return fit_card(text, video, card, head_top)
    two = replace(card, layout=replace(layout, max_lines=2, portrait_max_height_ratio=line_cap))
    geometry = _fit_lines(text, video, two, None)
    x0, y0, x1, y1 = geometry.card
    pad = round(geometry.font_px * .08)
    height = y1 - y0 + 2 * pad
    top = (round(head_top * video.height + adaptive.portrait_tuck_share * height) - height if head_top is not None
           else round(video.height * layout.portrait_anchor_ratio - layout.anchor_share * height))
    top = max(round(video.height * layout.top_margin_ratio), top)
    shift = top + pad - y0
    return replace(geometry, baseline=geometry.baseline + shift, baselines=tuple(b + shift for b in geometry.baselines),
                   card=(x0 - pad, top, x1 + pad, top + height))


# A word the person hides more than this share of is cut too much to stay put.
CLEAR_WORD_COVER = .2


def _reads_in_place(placed, video, analyses, card: BackgroundCardStyle) -> bool:
    """Whether the speaker leaves every word of a shot's ``placed`` cards
    ((choice, geometry) pairs) nearly whole where it is."""
    return all(_word_cover(text, slot, choice.start, choice.end, geometry, video, analyses, card) <= CLEAR_WORD_COVER
               for choice, geometry in placed for text, slot in geometry.words)


def _cards_by_speaker(choices, video, analyses, card: BackgroundCardStyle) -> dict[int, CardGeometry]:
    """id(choice) -> its place in a portrait shot whose speaker leaves no room
    for two lines above the head (``AdaptiveCards.follows_speaker``): the
    layout's own anchor, or one bottom line per shot on the head."""
    import numpy as np
    layout, adaptive = card.layout, card.adaptive
    tops = shot_head_tops(analyses)
    two_lines = layout.top_margin_ratio + 2.3 * CROWDED_MIN_SHARE * layout.portrait_max_height_ratio
    shots: dict[int, list] = {}
    for choice in choices:
        shots.setdefault(_mostly_shown_in(choice, tops), []).append(choice)
    result = {}
    for shot, members in shots.items():
        head = tops[shot][1] if tops else None
        if head is None or head >= two_lines:
            continue
        placed = [(choice, fit_card(choice.text, video, card)) for choice in members]
        if not _reads_in_place(placed, video, analyses, card):
            heights = [geometry.card[3] - geometry.card[1] for _, geometry in placed]
            rest = round(head * video.height + adaptive.portrait_tuck_share * float(np.median(heights)))
            highest = round(adaptive.crowded_top_ratio * video.height)
            placed = [(choice, _moved(geometry, 0, max(highest, rest - height) - geometry.card[1]))
                      for (choice, geometry), height in zip(placed, heights)]
        result.update({id(choice): geometry for choice, geometry in placed})
    return result


def _adapted_cards(choices, video, analyses, card: BackgroundCardStyle):
    """(cards, place(choice, head top) -> geometry, side per card)."""
    adaptive = card.adaptive
    analyses = sorted(analyses, key=lambda a: a.timestamp)
    if video.height > video.width:
        if not adaptive.follows_speaker:
            return choices, lambda choice, head_top: _portrait_card(choice.text, video, card, head_top), {}
        tops = shot_head_tops(analyses)
        followed = _cards_by_speaker(choices, video, analyses, card)
        return choices, (lambda choice, _: followed.get(id(choice)) or _portrait_card(
            choice.text, video, card, tops[_mostly_shown_in(choice, tops)][1] if tops else None)), {}
    choices = _split_at_cuts(choices, analyses)
    lanes = _card_lanes(choices, video, analyses, card)
    sizes: dict[int, int] = {}
    for choice in choices:  # every card of a shot shares its smallest size
        shot = _shot_at(choice.start, analyses)
        own = _landscape_size(choice.text, video, card, lanes[shot].room)
        sizes[shot] = min(sizes.get(shot, own), own)
    floor = max(8, round(adaptive.min_font_height_ratio * video.height))

    def place(choice, _):
        shot = _shot_at(choice.start, analyses)
        return _landscape_card(choice.text, video, card, max(floor, sizes[shot]), lanes[shot])
    return choices, place, {choice: lanes[_shot_at(choice.start, analyses)].side for choice in choices}


NUMBER_WORDS = frozenset({
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "twenty",
    "thirty", "forty", "fifty", "hundred", "thousand", "million", "billion", "half", "double", "triple"})


def _bare(text: str) -> str:
    return text.strip().strip(_PUNCT).lower()


def _is_number(text: str) -> bool:
    bare = _bare(text)
    return bare in NUMBER_WORDS or any(c.isdigit() for c in bare)


def lockup_score(word, median_duration: float, function_words: frozenset[str]) -> float:
    """How strongly ``word`` (a transcript word) reads as a lock-up's big word:
    0 for a word that cannot carry one (``_content``); else +2 for a number,
    +1.5 when it closes a clause (, . ! ? ;), +0.5 for six letters or more,
    and +0 to 1.5 as it is drawn out beyond the speaker's median word length."""
    if not _content(word.text, function_words):
        return 0.
    bare = _bare(word.text)
    stretch = min(1.5, max(0., (word.end - word.start) / median_duration - 1.)) if median_duration > 0 else 0.
    closes = word.text.strip().rstrip("\"'”’").endswith((",", ".", "!", "?", ";"))
    return round((2. if _is_number(word.text) else 0.) + (1.5 if closes else 0.)
                 + (.5 if len(bare) >= 6 else 0.) + stretch, 3)


def _content(text: str, function_words: frozenset[str]) -> bool:
    """A word that can carry a lock-up: over ``LEAD_MAX_LETTERS`` letters and
    not a lead, filler or function word (nor a contraction of one), or a number."""
    bare = _bare(text)
    if _is_number(text):
        return True
    stem = bare.replace("’", "'").split("'")[0]
    filler = (bare in LEAD_WORDS or bare in SPOKEN_FILLERS or bare in function_words
              or (stem != bare and (len(stem) <= LEAD_MAX_LETTERS or stem in LEAD_WORDS or stem in function_words)))
    return len(bare) > LEAD_MAX_LETTERS and not filler


# A lock-up's phrase: at most this many content words in a row ("professional
# photography"); a longer run ("luxury property deserves cinematic video,") is
# several phrases.
LOCKUP_RUN_WORDS = 2


def _lockup_split(texts: list[str], function_words: frozenset[str]) -> tuple[int, int]:
    """(small, big) word counts of the next group: up to ``CONTENT_GROUP_WORDS``
    words ending at a sentence end or at the last of the first run of content
    words (``_content``), the reference's phrase head ("cinematic" + "video",
    "professional" + "photography"); a number joins the word after it
    ("5 million"). A run stops after a word ending in punctuation."""
    def closes(text):
        return text.strip().rstrip("\"'”’").endswith(tuple(_PUNCT))
    count = 0
    for count, text in enumerate(texts[:CONTENT_GROUP_WORDS], 1):
        if text.strip().endswith(_SENTENCE_END) or _content(text, function_words):
            break
    if not count:
        return 0, 0
    if not _content(texts[count - 1], function_words):
        return count - 1, 1
    if (_is_number(texts[count - 1]) and count < len(texts) and not closes(texts[count - 1])
            and _content(texts[count], function_words)):
        return count - 1, 2  # "5 million", "two luxury": the number and its word together
    # Extend over the run of content words; the last is big.
    end = count
    while (end < len(texts) and end < CONTENT_GROUP_WORDS and end - count < LOCKUP_RUN_WORDS - 1
           and not closes(texts[end - 1]) and _content(texts[end], function_words)):
        end += 1
    return end - 1, 1


def _opening_group(sentence, lock: LockupLayout, cuts):
    """The video's opening lock-up (``LockupLayout.opening_head``): the first
    phrase of the first sentence whose big words have at least
    ``head_lane_min_letters`` letters and stay in one shot, as
    (score, group, small, sentence); None when there is none."""
    from bisect import bisect_right
    index = 0
    while index < len(sentence):
        small, big = _lockup_split([w.text for _, w in sentence[index:]], lock.function_words)
        group = sentence[index:index + small + big]
        index += small + big
        bigs = group[small:]
        if not big or sum(ch.isalnum() for _, w in bigs for ch in w.text) < lock.head_lane_min_letters:
            continue
        if bisect_right(cuts, group[0][1].start + 1e-6) != bisect_right(cuts, bigs[-1][1].end - 1e-6):
            continue
        return (float("inf"), group, small, sentence)
    return None


SPOKEN_DIGITS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
                 "eight": "8", "nine": "9", "ten": "10"}


def _numeral_text(text: str) -> str:
    """A spoken number as the reference writes it ("two" -> "2"); any other word as is."""
    return SPOKEN_DIGITS.get(_bare(text), text.strip())


def _opening_accent(opener, lock: LockupLayout, cuts, holds: bool = True):
    """(caption index, word) of the opener's accent, the reference's magenta
    "2" beside "I put these": the opener's number before its big word ("2
    luxury"), else the last content word of its sentence after it that is
    starting in the same shot within ``max_seconds`` of its start ("Tuesday"
    ... "Baku."); None when there is none. Without ``holds`` (the opener leaves
    for the next lock-up) a later word would be gone before it is spoken, so
    only the number counts."""
    from bisect import bisect_right
    _, group, small, sentence = opener
    bigs = group[small:]
    if len(bigs) > 1 and _is_number(bigs[0][1].text):
        return bigs[0]
    if not holds:
        return None
    start = group[0][1].start
    shot = bisect_right(cuts, start + 1e-6)
    later = [item for item in sentence[sentence.index(group[-1]) + 1:]
             if _content(item[1].text, lock.function_words) and not _is_number(item[1].text)
             and item[1].start < start + lock.max_seconds and bisect_right(cuts, item[1].start + 1e-6) == shot]
    return later[-1] if later else None


def pick_lockups(plans, states, card: BackgroundCardStyle, analyses, opener_in_front=False) -> list[CardChoice]:
    """Luxe's lock-ups (``LockupLayout``): picked phrases, each a card of small
    words over one big word, spanning the caption blocks of its words.

    ``opener_in_front``: the opener is an ordinary chest lock-up, for a head
    that would hide it (``_opener_is_lost``)."""
    from bisect import bisect_left, bisect_right
    lock = card.lockup
    starts = [plan.caption.start for plan in plans] + [float("inf")]
    words = []  # (caption index, word)
    shown = sorted(s.start for s in states if s.rendered_words)
    for ci, plan in enumerate(plans):
        if bisect_left(shown, starts[ci] - 1e-6) < bisect_left(shown, starts[ci + 1]):
            words += [(ci, w) for w in plan.caption.words if w.text.strip()]
    if not words:
        return []
    words.sort(key=lambda item: item[1].start)
    word_starts = [w.start for _, w in words]
    median = sorted(w.end - w.start for _, w in words)[len(words) // 2]
    cuts = sorted(a.timestamp for a in analyses if a.scene_cut)
    faces = shot_face_bands(analyses)

    def far(time):
        band = _head_top_at(time, faces)
        # With no face there is no head to stand behind: the lock-up would hold
        # on the talk words' own line, over them.
        return band is not None and band[1] - band[0] <= lock.head_lane_max_face_share
    # Sentences, then groups within them.
    sentences, sentence = [], []
    for item in words:
        sentence.append(item)
        if item[1].text.strip().rstrip("\"'”’").endswith(_SENTENCE_END):
            sentences.append(sentence)
            sentence = []
    if sentence:
        sentences.append(sentence)
    candidates = []
    for sentence in sentences:
        index = 0
        while index < len(sentence):
            small, big = _lockup_split([w.text for _, w in sentence[index:]], lock.function_words)
            group = sentence[index:index + small + big]
            index += small + big
            if not big:
                continue
            bigs = group[small:]
            score = max(lockup_score(w, median, lock.function_words) for _, w in bigs)
            if score < lock.min_score:
                continue
            first = group[0][1]
            crosses = bisect_right(cuts, first.start + 1e-6) != bisect_right(cuts, bigs[-1][1].end - 1e-6)
            if crosses:
                continue
            candidates.append((score, group, small, sentence))
    chosen = []
    opener = _opening_group(sentences[0], lock, cuts) if lock.opening_head else None
    accent = None  # (caption index, word) of the opener's magenta accent
    if opener is not None:
        chosen.append(opener)
    if opener is not None and not opener_in_front:
        accent = _opening_accent(opener, lock, cuts, holds=_head_top_at(opener[1][0][1].start, faces) is not None)
    for score, group, small, sentence in sorted(candidates, key=lambda c: (-c[0], c[1][0][1].start)):
        start = group[0][1].start
        if accent is not None and any(w is accent[1] for _, w in group):
            continue  # the opener shows it
        if all(abs(start - other[1][0][1].start) >= lock.min_gap_seconds and group is not other[1]
               for other in chosen):
            chosen.append((score, group, small, sentence))
    chosen.sort(key=lambda c: c[1][0][1].start)
    picked = {id(w) for _, group, _, _ in chosen for _, w in group}
    choices, head_until, fill_index, opener_word = [], -1., 0, None
    for number, (_, group, small, sentence) in enumerate(chosen):
        lead, bigs = group[:small], group[small:]
        start = group[0][1].start
        # Small words together at the first word, the big word as it is said.
        big_onset = max(start + (lock.big_after_seconds if small else 0.), bigs[0][1].start - lock.early_seconds)
        last_end = group[-1][1].end
        following = chosen[number + 1][1][0][1].start if number + 1 < len(chosen) else float("inf")
        next_cut = cuts[bisect_right(cuts, start + 1e-6)] if bisect_right(cuts, start + 1e-6) < len(cuts) else float("inf")
        talk_after = [w for _, w in sentence[sentence.index(group[-1]) + 1:]]
        stacked = start < head_until - 1e-6
        letters = sum(ch.isalnum() for _, w in bigs for ch in w.text)
        first = opener is not None and number == 0
        opening = first and not opener_in_front
        if opening:  # the opener builds piece by piece (the reference's "I put" / "these" / "2" / "luxury")
            big_onset = max(start, bigs[0][1].start - lock.early_seconds)
            if accent is not None and any(w is accent[1] for _, w in bigs):
                bigs = [item for item in bigs if item[1] is not accent[1]]  # "2" of "2 luxury"
        head = opening or (not first and not stacked and far(start) and letters >= lock.head_lane_min_letters
                           and len(talk_after) >= lock.head_lane_words
                           and all(id(w) not in picked for w in talk_after[:lock.head_lane_talk_words]))
        if head:
            held = talk_after[-1].end if talk_after else last_end
            end = min(held + lock.hold_seconds, next_cut, start + lock.max_seconds)
            if opening:  # no talk word shows under it, so it leaves before the next sentence's first
                end = min(end, next((w.start for _, w in words if w.start > sentence[-1][1].start + 1e-6),
                                    float("inf")))
                if _head_top_at(start, faces) is None:  # on the chest line: nothing can stack under it
                    end = min(end, following)
            head_until = end
        else:
            next_talk = next((w.start for _, w in words[bisect_right(word_starts, last_end - 1e-6):]
                              if id(w) not in picked and not (stacked and w.start < head_until)), float("inf"))
            end = min(last_end + lock.hold_seconds, following, next_cut, next_talk, start + lock.max_seconds)
            if stacked:
                end = min(max(end, head_until), following, next_cut)
        end = max(end, bigs[-1][1].end)
        if stacked:
            fill = lock.second_fill
        else:
            fill = lock.fills[fill_index % len(lock.fills)]
            fill_index += 1
        # The reference shows no comma or full stop on a big word; "!" and
        # quotes stay ("miss it!", "luxury").
        text = " ".join(w.text.strip() for _, w in bigs).rstrip(_DROPPED_STOPS)
        latest = max(start, end - lock.hold_seconds)  # every piece lands before the lock-up leaves
        leads = tuple((w.text.strip(), min(latest, max(start, w.start - lock.small_early_seconds)))
                      for _, w in lead)
        big_onset = min(big_onset, latest)
        indices = {ci for ci, _ in group}
        accent_fill = None
        if opening and accent is not None:
            leads += ((_cased(_numeral_text(accent[1].text), card).rstrip(_DROPPED_STOPS),
                       min(latest, max(start, accent[1].start - lock.early_seconds))),)
            indices.add(accent[0])
            accent_fill = lock.fills[fill_index % len(lock.fills)]
            fill_index += 1
        choices.append(CardChoice(
            group[0][0], _cased(text, card), start, end, tuple(big_onset for _ in bigs), leads,
            enter_from="head" if head else "chest", caption_indices=tuple(sorted(indices)),
            fill=fill, accent_fill=accent_fill,
            slant=lock.slant_deg if first or _leans(text, opener_word) else 0.))
        if first:
            opener_word = _word_key(text)
    return choices


def shot_face_bands(analyses) -> list[tuple[float, tuple[float, float] | None]]:
    """(shot start, median (top, bottom) of the largest confident face as
    shares of the height, or None) per shot."""
    import numpy as np
    shots: list[list] = []
    for analysis in sorted(analyses, key=lambda a: a.timestamp):
        if analysis.scene_cut or not shots:
            shots.append([])
        shots[-1].append(analysis)
    result = []
    for shot in shots:
        boxes = []
        for analysis in shot:
            faces = [d.box for d in getattr(analysis, "face_directions", ()) if d.confidence >= .7]
            if faces:
                boxes.append(max(faces, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])))
        band = None
        if boxes and len(boxes) * 2 > len(shot):
            band = (float(np.median([b[1] for b in boxes])), float(np.median([b[3] for b in boxes])))
        result.append((shot[0].timestamp, band))
    return result


def _without_talk_during(states, start: float, end: float):
    """``states`` with no talk word from ``start`` to ``end`` (the opening
    lock-up's time); a word still spoken at ``end`` shows from then."""
    result = []
    for state in states:
        if not state.rendered_words or not start - 1e-6 <= state.start < end - 1e-6:
            result.append(state)
        elif state.end > end + 1e-6:
            result.append(replace(state, start=end))
        else:
            result.append(replace(state, rendered_words=[], visual_style=None))
    return result


SHORTEST_TALK_SECONDS = .08  # two frames at 25-30 fps; one frame reads as a flicker


def _hold_talk_words(states, min_seconds: float, lockups=(), max_lag: float = .1):
    """``states`` (in time order) with short talk words held longer (the
    reference keeps a talk word up at least 3-4 frames; a 1-frame "I" read
    as a stutter). A worded state shows at least ``min_seconds`` and pushes
    the next later, but no word starts more than ``max_lag`` after it is
    spoken or after its own end; past that the word before gives the time
    back. A pause after a word takes up its delay; a lock-up (``lockups``,
    (start, end) pairs) never does: the word before it ends when it starts.
    A word that leaves under ``SHORTEST_TALK_SECONDS`` (a lock-up cuts in right
    after it) comes in that much earlier, out of the word before it."""
    if min_seconds <= 0:
        return states
    result, cursor = [], float("-inf")

    def trim(until):  # the previous worded state ends by ``until``
        if result and result[-1].rendered_words and result[-1].end > until + 1e-9:
            result[-1] = replace(result[-1], end=max(until, result[-1].start + 1e-3))

    for state in states:
        if state.rendered_words:
            start = max(state.start, min(cursor, state.start + max_lag, (state.start + state.end) / 2))
            trim(start)
            end = max(state.end, start + min_seconds)
            result.append(state if (start, end) == (state.start, state.end) else replace(state, start=start, end=end))
            cursor = end
        elif any(a < state.end - 1e-6 and state.start < b - 1e-6 for a, b in lockups):
            trim(state.start)
            result.append(state)
            cursor = state.start
        else:
            start = max(state.start, cursor)
            if start < state.end - 1e-6:
                result.append(state if start == state.start else replace(state, start=start))
    for i in range(1, len(result)):
        before, word = result[i - 1], result[i]
        if (word.rendered_words and before.rendered_words and before.end > word.start - 1e-3
                and word.end - word.start < SHORTEST_TALK_SECONDS - 1e-6):
            start = max(word.end - SHORTEST_TALK_SECONDS, (before.start + word.end) / 2)
            if start < word.start:
                result[i - 1], result[i] = replace(before, end=start), replace(word, start=start)
    return result


def _place_talk_word(state, style, video, faces, talk: TalkWords):
    """``state``'s one caption word sized and placed by the shot's face (``TalkWords``)."""
    from magic_hour_subtitles._3_creative.typography.typography import measure_word
    if len(state.rendered_words) != 1:
        return state
    word = state.rendered_words[0]
    band = _head_top_at(state.start, faces)
    base = measure_word(style, "abcdefghijklmnopqrstuvwxyz", word.font_role, 1., word.resolved_font_path)
    letter_em = base.advance / 26 / style.font_size
    if band is not None:
        face_px = (band[1] - band[0]) * video.height
        px = talk.letter_face_share * face_px / letter_em
        px = min(max(px, talk.min_font_ratio * video.height), talk.max_font_ratio * video.height)
        baseline = band[1] * video.height + talk.baseline_face_heights * face_px
    else:
        px = talk.fallback_font_ratio * video.height
        baseline = talk.fallback_baseline_ratio * video.height
    scale = px / style.font_size
    run = measure_word(style, word.text, word.font_role, scale, word.resolved_font_path)
    width = run.bbox[2] - run.bbox[0]
    if width > talk.max_width_ratio * video.width:
        scale *= talk.max_width_ratio * video.width / width
        run = measure_word(style, word.text, word.font_role, scale, word.resolved_font_path)
    baseline = min(baseline, (1 - talk.bottom_margin_ratio) * video.height - run.bbox[3])
    return replace(state, rendered_words=[replace(word, scale=scale, x=round(video.width / 2), y=round(baseline))])


# Ink two opener lines may share at ``LockupLayout.lead_line_share``, in square
# em: the reference's "I put" / "these" share 0.026 and Leclerc's "It was" /
# "on the" 0.029 and read; "And yes," / "I started" share 0.096 and collide.
MAX_SHARED_LINE_INK = .035


def _clear_line_share(lines, px: int, line_share: float) -> float:
    """``line_share`` (of ``px``), or the least wider spacing at which the
    letters of two right-aligned ``lines`` (``_card_line`` runs at ``px``) no
    longer touch, when at ``line_share`` they collide."""
    import numpy as np
    from PIL import Image, ImageDraw
    if len(lines) < 2:
        return line_share
    masks = []
    for runs in lines:
        right = max(x + run.bbox[2] for _, run, x in runs)
        image = Image.new("L", (ceil(right - min(x + run.bbox[0] for _, run, x in runs)) + 4, 4 * px))
        draw = ImageDraw.Draw(image)
        for _, run, x in runs:
            run.draw(draw, (image.width - 2 - right + x, 2 * px), 255)
        masks.append(np.asarray(image) > 127)
    width = min(mask.shape[1] for mask in masks)
    upper, lower = (mask[:, mask.shape[1] - width:] for mask in masks)

    def shared(share):  # ink of both lines with the lower one ``share`` em under the upper
        down = round(share * px)
        return int((upper[down:] & lower[:len(lower) - down]).sum()) / px ** 2
    if shared(line_share) <= MAX_SHARED_LINE_INK:
        return line_share
    while shared(line_share) > 0 and line_share < 1.2:
        line_share += .02
    return line_share


# The opener goes behind the head only while the head hides at most this
# share of each of its big words (Blaze's ``max_hidden_share``): past it
# "riding" read "ing" and "start" read "st".
OPENER_MAX_HIDDEN = .35


def _opener_is_lost(choice: CardChoice, video, analyses, card: BackgroundCardStyle, faces, tops) -> bool:
    """Whether the head hides too much of a head-lane opener's big word."""
    if not analyses or choice.enter_from != "head":
        return False
    geometry = _lockup_geometry(choice, video, card, _head_top_at(choice.start, faces),
                                _head_top_at(choice.start, tops))
    return any(_word_cover(text, slot, onset, choice.end, geometry, video, analyses, card) > OPENER_MAX_HIDDEN
               for (text, slot), onset in zip(geometry.words, choice.onsets))


def _lockup_geometry(choice: CardChoice, video, card: BackgroundCardStyle, face,
                     head_top: float | None = None) -> CardGeometry:
    """The lock-up's big word centred in its lane (``LockupLayout``), its small
    words centred over it, their baseline on its x-height top. In a close-up the head lane
    (the opener only) stands on the person's head (``head_top``, a share of
    the height): only its lower
    ``ABOVE_HEAD_TUCK_SHARE`` of an x-height goes behind it, its top at least
    ``ABOVE_HEAD_TOP_RATIO`` of the height down."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    lock = card.lockup
    path, lead_path = _big_font(choice, card)[0], str(FONT_REGISTRY[card.lead_in.font_key].path)
    x_box = measure_text(path, 1000, "x", card.tracking_em).bbox
    x_em = (x_box[3] - x_box[1]) / 1000
    portrait = video.height > video.width
    x_px = (lock.xheight_ratio if portrait else lock.landscape_xheight_ratio) * video.height
    close = (choice.enter_from == "head" and face is not None and head_top is not None
             and face[1] - face[0] > lock.head_lane_max_face_share)
    _, box = _card_line(path, 1000, choice.text, card.tracking_em, card.layout.word_space_em)
    size = int(min(x_px / x_em, video.width * lock.max_width_ratio / ((box[2] - box[0]) / 1000)))
    runs, box = _card_line(path, size, choice.text, card.tracking_em, card.layout.word_space_em)
    while size > 8 and box[2] - box[0] > video.width * lock.max_width_ratio:  # rounding at this size
        size -= 1
        runs, box = _card_line(path, size, choice.text, card.tracking_em, card.layout.word_space_em)
    x_height = x_em * size
    if close:
        baseline = head_top * video.height + ABOVE_HEAD_TUCK_SHARE * x_height
    elif choice.enter_from == "head" and face is not None:
        face_px = (face[1] - face[0]) * video.height
        baseline = face[0] * video.height + lock.head_face_share * face_px
    else:
        baseline = lock.chest_baseline_ratio * video.height
        if face is not None:
            baseline = max(baseline, face[1] * video.height + x_height + lock.chest_chin_gap_ratio * video.height)
    origin = (video.width - (box[2] - box[0])) / 2 - box[0]
    words = tuple((word, _word_slot(origin, x, run)) for word, run, x in runs)
    lead_slots, lead_baseline, lead_top, lead_rises = (), None, None, ()
    if choice.lead:
        px = max(8, round(size * lock.lead_size_share))
        small = choice.lead[:-1] if choice.accent_fill else choice.lead
        accent = choice.lead[-1][0] if choice.accent_fill else None
        room = video.width * lock.max_width_ratio

        lead_baseline = baseline - x_height
        if accent is None:
            line = " ".join(text for text, _ in small)
            lruns, lbox = _card_line(lead_path, px, line, card.tracking_em, card.lead_in.word_space_em)
            if lbox[2] - lbox[0] > room:
                px = max(8, int(px * room / (lbox[2] - lbox[0])))
                lruns, lbox = _card_line(lead_path, px, line, card.tracking_em, card.lead_in.word_space_em)
            lead_origin = video.width / 2 - (lbox[0] + lbox[2]) / 2
            lead_slots = tuple((text, _word_slot(lead_origin, x, run), px) for text, run, x in lruns)
            lead_top = lead_baseline + lbox[1]
        else:
            # The reference's opener: the small words on two lines ("I put" /
            # "these"), right-aligned against the accent ("2") whose foot is on
            # the second line's baseline; the block centred.
            texts = [text for text, _ in small]
            split = (len(texts) + 1) // 2
            lines = [line for line in (texts[:split], texts[split:]) if line]

            def lay(px, apx):
                runs = [_card_line(lead_path, px, " ".join(line), card.tracking_em, card.lead_in.word_space_em)
                        for line in lines]
                aruns, abox = _card_line(card_font_path(card), apx, accent, card.tracking_em, card.layout.word_space_em)
                widest = max((b[2] - b[0] for _, b in runs), default=0)
                gap = lock.accent_gap_share * px if lines else 0.
                return runs, aruns, abox, widest, gap, widest + gap + (abox[2] - abox[0])
            apx = round(size * lock.accent_size_share)
            runs, aruns, abox, widest, gap, width = lay(px, apx)
            if width > room:
                px, apx = max(8, int(px * room / width)), max(8, int(apx * room / width))
                runs, aruns, abox, widest, gap, width = lay(px, apx)
            left = video.width / 2 - width / 2
            right = left + widest  # the small lines' right edge
            step = round(_clear_line_share([run[0] for run in runs], px, lock.lead_line_share) * px)
            slots, rises, lead_top = [], [], float("inf")
            for number, (lruns, lbox) in enumerate(runs):
                rise = step * (len(runs) - 1 - number)
                origin = right - lbox[2]
                slots += [(text, _word_slot(origin, x, run), px) for text, run, x in lruns]
                rises += [rise] * len(lruns)
                lead_top = min(lead_top, lead_baseline - rise + lbox[1])
            accent_origin = right + gap - abox[0]
            slots += [(text, _word_slot(accent_origin, x, run), apx) for text, run, x in aruns]
            rises += [0] * len(aruns)
            lead_top = min(lead_top, lead_baseline + abox[1])
            lead_slots, lead_rises = tuple(slots), tuple(rises)
    # Keep the whole lock-up inside the top margin and the frame bottom.
    top = min(baseline + box[1], lead_top if lead_top is not None else float("inf"))
    shift = max(0., (ABOVE_HEAD_TOP_RATIO if close else lock.top_margin_ratio) * video.height - top)
    shift -= max(0., baseline + shift + box[3] - (1 - lock.top_margin_ratio) * video.height)
    baseline += shift
    if lead_baseline is not None:
        lead_baseline = round(lead_baseline + shift)
    x0 = round(origin + box[0])
    return CardGeometry(size, words, round(baseline),
                        (x0, round(baseline + box[1]), round(x0 + box[2] - box[0]), round(baseline + box[3])),
                        lead_slots=lead_slots, lead_baseline=lead_baseline, lead_rises=lead_rises)


def _slide_frames(choice, geometry, fps, card: BackgroundCardStyle, video):
    """(start, end, None, shown) segments for the "slide" motion (``SlideMotion``);
    shown maps word index (big words, then small words) to (1, ``WordTransform``)."""
    from math import ceil, exp, floor
    slide = card.motion.slide
    frame = 1 / max(1., fps)
    skew = _big_font(choice, card)[1]
    big = len(choice.onsets)
    onsets = [*choice.onsets, *(t for _, t in choice.lead)]
    sizes = [geometry.font_px] * big + [px for _, _, px in geometry.lead_slots]
    sizes += [geometry.font_px] * (len(onsets) - len(sizes))
    cuts = {choice.start, choice.end, *onsets}
    cuts |= {k * frame for k in range(ceil(choice.start / frame - 1e-6), floor(choice.end / frame + 1e-6) + 1)}
    cuts = sorted(t for t in cuts if choice.start - 1e-6 <= t <= choice.end + 1e-6)
    exit_start = max(choice.start, choice.end - slide.exit_seconds)

    # A small word joining words already on its line slides only across its
    # word gap, so it never crosses them (the opener's accent is big type).
    paths = [slide.path_ratio * (1. if index < big else slide.lead_path_share) * video.width
             for index in range(len(onsets))]
    rises = (*geometry.lead_rises, *[0] * len(geometry.lead_slots))
    small_count = len(choice.lead) - (1 if choice.accent_fill else 0)
    for k in range(1, small_count):
        if rises[k] == rises[k - 1] and onsets[big + k] > onsets[big + k - 1] + 1e-6:
            paths[big + k] = min(paths[big + k], card.lead_in.word_space_em * sizes[big + k])

    def place(index, onset, time):
        path = paths[index]
        speed = max(1., .35 / max(frame, choice.end - onset - LANDED_FRAMES * frame))
        x = -path * _curve_offset((time - onset) * speed, slide.curve)
        if time > exit_start:
            x += slide.exit_ratio * video.width * ((time - exit_start) / max(frame, slide.exit_seconds)) ** 2
        return x

    segments = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a <= 1e-6:
            continue
        shown = {}
        for index, onset in enumerate(onsets):
            if onset > a + 1e-6:
                continue
            x0, x1 = place(index, onset, a), place(index, onset, a + frame)
            t = a - onset
            shown[index] = (1., WordTransform(
                dx=round(x0, 2),
                blur=round(slide.blur_em * sizes[index] * exp(-t / slide.blur_seconds), 2),
                motion_blur=round(abs(x1 - x0), 2) if t < slide.smear_seconds or a >= exit_start else 0.,
                motion_angle=0., skew=skew if index < big else 0.))
        segments.append((a, b, None, shown))
    return segments


def plan_keyword_cards(states, plans, video, analyses, style, card: BackgroundCardStyle = BILLBOARD,
                       music_beats=()):
    """Put every caption on cards behind the speaker; return states, compositor, records.

    ``music_beats`` (s) feed ``beat_score`` when the headlines rank by it."""
    from bisect import bisect_right
    from magic_hour_subtitles._3_creative.placement.occlusion_policy import MAX_DROPOUT_FRAMES
    tops, chins = shot_head_tops(analyses), shot_chin_lines(analyses)
    picture = picture_band(analyses, video) if card.layout.picture_rise_ratio is not None else None
    fits = None
    if card.lead_in is not None and (card.lead_in.trailing or card.layout.min_font_ratio is not None):
        def fits(words, end):
            return _fits_on_top(words, end, video, analyses, card, picture, tops, chins)
    choices = (pick_lockups(plans, states, card, analyses) if card.lockup
               else pick_headlines(plans, states, card, analyses, music_beats) if card.headlines
               else choose_cards(plans, states, card, fits))
    faces = shot_face_bands(analyses)
    if card.lockup and choices and _opener_is_lost(choices[0], video, analyses, card, faces, tops):
        choices = pick_lockups(plans, states, card, analyses, opener_in_front=True)
    place, sides = None, {}
    if card.adaptive is not None and (video.height > video.width or card.adaptive.landscape):
        choices, place, sides = _adapted_cards(choices, video, analyses, card)
    # One place only: a carded block's caption words are replaced by its cards
    # (every block, unless the style picks headlines).
    starts = [plan.caption.start - 1e-6 for plan in plans]
    carded = {i for choice in choices for i in (choice.caption_indices or (choice.caption_index,))}
    picks_some = card.headlines is not None or card.lockup is not None
    opener = None  # the opening lock-up, under which no talk word shows
    emptied = [replace(state, rendered_words=[], visual_style=None)
               if not picks_some or bisect_right(starts, state.start) - 1 in carded else state
               for state in states]
    if card.lockup is not None:  # the talk words, placed by the face
        if card.lockup.opening_head and choices and choices[0].enter_from == "head":
            opener = choices[0]
            emptied = _without_talk_during(emptied, opener.start, opener.end)
        emptied = [_place_talk_word(state, style, video, faces, card.lockup.talk) for state in emptied]
        emptied = _hold_talk_words(emptied, card.lockup.talk.min_seconds,
                                   [(choice.start, choice.end) for choice in choices])
    if card.fit_caption_width:
        strip = bool(card.headlines and card.headlines.strip_punctuation)
        emptied = [_fit_caption_words(state, style, video, card.layout.max_width_ratio, strip)
                   for state in emptied]
    # Card motion is cut on the exact export clock (23.98 means 24000/1001),
    # the one the compositor samples it on.
    fps = min(30., float(exact_frame_rate(video.fps)))
    # With video analysis the card goes behind the speaker, matted per frame.
    behind = bool(analyses) and card.behind
    cards, records = [], []
    for choice in choices:
        head_top = _head_top_at(choice.start, tops)
        if place:
            geometry = place(choice, head_top)
        elif card.lockup is not None:
            geometry = _lockup_geometry(choice, video, card, _head_top_at(choice.start, faces), head_top)
        else:
            geometry = fit_card(choice.text, video, card, head_top, picture)
        # Lock-ups go behind the person only in the head lane.
        cards.append((choice, geometry, behind and (card.lockup is None or choice.enter_from == "head")))
        record = dict(text=choice.text, caption_index=choice.caption_index,
            start=round(choice.start, 3), end=round(choice.end, 3), font_px=geometry.font_px,
            card=list(geometry.card), mode="BEHIND_SUBJECT" if cards[-1][2] else "FOREGROUND")
        if head_top is not None and (card.layout.head_offset_ratio is not None
                                     or head_line(head_top, video, card) is not None):
            record["head_top"] = round(head_top, 4)
        if choice in sides:
            record["side"] = sides[choice]
        if choice.lead:
            record["lead"] = " ".join(text for text, _ in choice.lead)
        if geometry.picture is not None:
            record["picture"] = list(geometry.picture)
        if card.headlines and card.headlines.beat_scoring:
            record["beat_score"] = choice.score
        records.append(record)
    cards = _big_words_above_heads(cards, tops, chins, video, card, analyses)
    for record, (_choice, geometry, _behind) in zip(records, cards):
        record["card"], record["font_px"] = list(geometry.card), geometry.font_px
    if card.poster is not None:
        cards = _poster_cards(cards, video, tops, chins, card, person_samples(analyses),
                              picture_samples(analyses), [f.timestamp for f in analyses if f.scene_cut])
    for record, (choice, geometry, _behind) in zip(records, cards):
        record["card"], record["end"] = list(geometry.card), round(choice.end, 3)
    under = _small_line_baselines(cards, tops, chins, video, card)
    result, blocks = _splice_cards(emptied, cards, card, style, video, fps, under)
    if opener is not None:  # for the quality gate: its words left out are a design choice
        blocks = [dict(b, hides_talk=True) if b["start"] == opener.start else b for b in blocks]
    compositor = dict(behind_subject=any(b["mode"] == "BEHIND_SUBJECT" for b in blocks),
        headline_blocks=tuple(blocks),
        frame_analyses=[replace(f, foreground_map=f.person_map, clutter_map=None, motion_map=None,
            gray_map=None, text_blocks=None, lit_box=None, chroma=None, face_map=None, face_boxes=(),
            face_directions=(), product_map=None, product_boxes=()) for f in analyses],
        headline_mask_max_dropout_frames=MAX_DROPOUT_FRAMES, dense_person_matte=behind,
        person_matte_backend=card.matte_backend)
    if card.footage is not None and analyses:
        footage = plan_footage_moves(analyses, video.duration, card.footage)
        if any(footage.values()):
            compositor["footage_edit"] = footage
    return result, compositor, records


def _fit_caption_words(state, style, video, width_ratio: float, strip_punctuation: bool = False):
    """``state`` with each word wider than ``width_ratio`` of the frame scaled down to it
    and centred (edge punctuation dropped when ``strip_punctuation``)."""
    max_width = video.width * width_ratio
    from magic_hour_subtitles._3_creative.typography.typography import measure_word
    words = []
    for word in state.rendered_words:
        if strip_punctuation and word.text.strip(_PUNCT):
            word = replace(word, text=word.text.strip(_PUNCT))
        shown = word.text.upper() if style.uppercase else word.text
        run = measure_word(style, shown, word.font_role, word.scale, word.resolved_font_path)
        width = run.bbox[2] - run.bbox[0]
        words.append(replace(word, scale=word.scale * max_width / width, x=round(video.width / 2))
                     if width > max_width else word)
    return replace(state, rendered_words=words)


def fit_lead_in(choice: CardChoice, geometry: CardGeometry, video, card: BackgroundCardStyle):
    """(word, slot x, font px) per lead-in word: left-aligned with the big type
    above its ink or, when trailing, the whole line centred on the frame."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, load_font, measure_text
    lead = card.lead_in
    path = str(FONT_REGISTRY[lead.font_key].path)
    texts = [text for text, _ in choice.lead]
    size = lead.font_px(video)
    room = video.width * card.layout.column(video)[1]

    def layout(px):
        space = (load_font(path, px).getlength(" ") + px * card.tracking_em if lead.word_space_em is None
                 else px * lead.word_space_em)
        runs, x = [], 0.
        for text in texts:
            run = measure_text(path, px, text, card.tracking_em)
            runs.append((text, run, x))
            x += run.advance + space
        return runs, max(x + run.bbox[2] for _, run, x in runs) - min(x + run.bbox[0] for _, run, x in runs)

    # Lead-in lines keep a margin on both sides of the frame: the approval
    # check pads every word by its glow, which grows with the font (about half
    # an em on a 4K portrait).
    def margin(px):
        return max(video.width * LEAD_IN_EDGE_MARGIN_RATIO, LEAD_IN_EDGE_MARGIN_EM * px)
    runs, width = layout(size)
    if width > min(room, video.width - 2 * margin(size)):
        size = max(8, int(size * min(room, video.width - 2 * margin(size)) / width))
        runs, width = layout(size)
    origin = ((video.width - width) / 2 - min(x + run.bbox[0] for _, run, x in runs) if lead.trailing
              else geometry.card[0] - runs[0][1].bbox[0])
    # A card in a right-hand lane starts far right: a long lead-in line moves
    # left so it still ends inside the frame, but never past the left margin.
    left, right = margin(size), video.width - margin(size)
    ink_left = origin + min(x + run.bbox[0] for _, run, x in runs)
    ink_right = origin + max(x + run.bbox[2] for _, run, x in runs)
    if ink_right > right:
        origin -= min(ink_right - right, max(0., ink_left - left))
    elif ink_left < left:
        origin += left - ink_left
    return [(text, _word_slot(origin, x, run), size) for text, run, x in runs]


# Lead-in lines keep this share of the width, and at least this share of their
# font size, clear of each frame edge.
LEAD_IN_EDGE_MARGIN_RATIO = .05
LEAD_IN_EDGE_MARGIN_EM = .5


def _card_words(choice: CardChoice, geometry: CardGeometry, card: BackgroundCardStyle,
                font_size: int, video=None, small_baseline: int | None = None) -> list[RenderedWord]:
    """Big words, then lead-in words."""
    baselines = geometry.baselines or (geometry.baseline,) * len(geometry.words)
    words = [RenderedWord(text=text, x=x, y=y, scale=geometry.font_px / font_size,
        font_role=FontRole.HIGHLIGHT, asr_start=choice.start, asr_end=choice.end,
        raw_start=choice.start, raw_end=choice.end, aligned_start=choice.start,
        aligned_end=choice.end, visual_reveal_time=choice.start,
        resolved_font_path=_big_font(choice, card)[0], resolved_color=choice.color or card.text_color,
        resolved_weight_boost=round(card.weight_boost_em * geometry.font_px),
        opacity=card.text_opacity, scale_x=geometry.scale_x, fill_gradient=choice.fill)
        for (text, x), y in zip(geometry.words, baselines)]
    if choice.lead and geometry.lead_baseline is not None:
        from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
        path = str(FONT_REGISTRY[card.lead_in.font_key].path)
        rises = (*geometry.lead_rises, *[0] * len(geometry.lead_slots))
        words += [RenderedWord(text=text, x=x, y=geometry.lead_baseline - rise, scale=px / font_size,
            font_role=FontRole.HIGHLIGHT, asr_start=onset, asr_end=choice.end,
            raw_start=onset, raw_end=choice.end, aligned_start=onset,
            aligned_end=choice.end, visual_reveal_time=onset,
            resolved_font_path=path, resolved_color=card.lead_in.color)
            for (text, x, px), (_, onset), rise in zip(geometry.lead_slots, choice.lead, rises)]
        if choice.accent_fill and words:  # the opener's accent: big type, its own gradient
            words[-1] = replace(words[-1], resolved_font_path=card_font_path(card), resolved_color=card.text_color,
                                fill_gradient=choice.accent_fill, opacity=card.text_opacity,
                                resolved_weight_boost=round(card.weight_boost_em * geometry.font_px))
    elif choice.lead:
        from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY
        lead = card.lead_in
        if lead.trailing and small_baseline is not None:
            baseline = small_baseline
        elif lead.trailing:
            from magic_hour_subtitles._3_creative.typography.typography import measure_text
            bottom = (geometry.picture or (0, video.height))[1]
            # The small line's descenders and effect padding stay inside a
            # short frame too (1280x534: "People" reached 3 px below it).
            px = fit_lead_in(choice, geometry, video, card)[0][2]
            drop = measure_text(str(FONT_REGISTRY[lead.font_key].path), px, "p", card.tracking_em).bbox[3]
            baseline = min(bottom + round(video.width * lead.gap_ratio),
                           video.height - round(video.height * lead.bottom_margin_ratio),
                           video.height - round(drop + HANGING_BOTTOM_PAD_EM * px))
        else:
            baseline = geometry.card[1] - round(video.height * lead.ratios(video)[1])
        path = str(FONT_REGISTRY[lead.font_key].path)
        words += [RenderedWord(text=text, x=x, y=baseline, scale=px / font_size,
            font_role=FontRole.HIGHLIGHT, asr_start=onset, asr_end=choice.end,
            raw_start=onset, raw_end=choice.end, aligned_start=onset,
            aligned_end=choice.end, visual_reveal_time=onset,
            resolved_font_path=path, resolved_color=card.lead_in.color)
            for (text, x, px), (_, onset) in zip(fit_lead_in(choice, geometry, video, card), choice.lead)]
    return words


# A picture band this close to the frame height has no letterbox bars.
FULL_FRAME_PICTURE_SHARE = .9
# Gap between the big words' ink and the small line's ascenders, in em of the small size.
UNDER_BIG_WORDS_GAP_EM = .3
# Clear space (em of the small size) kept between that line's descenders and
# the top of the person's head.
UNDER_BIG_WORDS_HEAD_GAP_EM = .3
# Big words above a head on full-frame portrait (Billboard/Skyline style):
# top edge (share of the height) and the most of their ink the head may cover.
ABOVE_HEAD_TOP_RATIO = .03
ABOVE_HEAD_TUCK_SHARE = .25
# Soft dark halo behind a small line moved onto the person.
OVER_PERSON_SHADOW_ALPHA = 170
OVER_PERSON_SHADOW_BLUR_EM = .12


def _above_head_px(head: float, video, card: BackgroundCardStyle) -> int:
    """Largest type whose ink fits between ``ABOVE_HEAD_TOP_RATIO`` and a head
    top (``head``, a share of the height), at most its bottom
    ``ABOVE_HEAD_TUCK_SHARE`` behind the head."""
    from magic_hour_subtitles._3_creative.typography.typography import measure_text
    path = card_font_path(card)
    ink = (measure_text(path, 1000, "p", card.tracking_em).bbox[3]
           - measure_text(path, 1000, "l", card.tracking_em).bbox[1]) / 1000
    room = (head * video.height - round(video.height * ABOVE_HEAD_TOP_RATIO)) / (1 - ABOVE_HEAD_TUCK_SHARE)
    return int(room / ink)


def _big_words_above_heads(cards, tops, chins, video, card: BackgroundCardStyle, analyses=()):
    """Full-frame portrait shots with a face: big words placed by the speaker.

    A shot whose speaker cuts little of them keeps its big words where they
    hang. Otherwise they share one baseline on the head, as high as
    ``ABOVE_HEAD_TOP_RATIO`` where that needs it, and shrink just enough that
    only their bottom ``ABOVE_HEAD_TUCK_SHARE`` may pass behind the head; they
    never grow. Other cards unchanged.
    """
    from magic_hour_subtitles._3_creative.typography.typography import measure_text
    if card.lead_in is None or not card.lead_in.trailing or card.layout.picture_rise_ratio is None:
        return cards
    path = card_font_path(card)
    ascender = -measure_text(path, 1000, "l", card.tracking_em).bbox[1] / 1000
    shots: dict[int, list] = {}
    for choice, geometry, _ in cards:
        shots.setdefault(_mostly_shown_in(choice, tops), []).append((choice, geometry))
    in_place = {shot for shot, placed in shots.items() if analyses and _reads_in_place(placed, video, analyses, card)}
    result = []
    for choice, geometry, behind in cards:
        shot = _mostly_shown_in(choice, tops)
        if shot in in_place:
            result.append((choice, geometry, behind))
            continue
        head = tops[shot][1] if tops else None
        chin = chins[shot][1] if chins else None
        if head is None or chin is None or not geometry.words or not _full_frame_portrait(geometry, video):
            result.append((choice, geometry, behind))
            continue
        top = round(video.height * ABOVE_HEAD_TOP_RATIO)
        size = min(geometry.font_px, _above_head_px(head, video, card))
        if size < max(8, video.width * (card.layout.min_font_ratio or 0)):
            result.append((choice, geometry, behind))
            continue
        layout = card.layout
        runs, bbox = _card_line(path, size, choice.text, card.tracking_em, layout.word_space_em)
        left, _ = layout.column(video)
        x0 = round(video.width * left)
        baseline = max(round(top + ascender * size), round(head * video.height))
        words = tuple((word, _word_slot(x0 - bbox[0], x, run)) for word, run, x in runs)
        box = (x0, round(baseline + bbox[1]), x0 + round(bbox[2] - bbox[0]), round(baseline + bbox[3]))
        result.append((choice, replace(geometry, font_px=size, words=words, baseline=baseline, card=box,
                                       baselines=()), behind))
    return result


def shot_chin_lines(analyses) -> list[tuple[float, float | None]]:
    """(shot start, median bottom of the largest confident face as a share of
    the height, or None) per shot."""
    return [(start, None if band is None else band[1]) for start, band in shot_face_bands(analyses)]


def _small_line_baselines(cards, tops, chins, video, card: BackgroundCardStyle) -> dict:
    """id(choice) -> baseline of its small line on full-frame portrait.

    Per shot, the big words always staying at the top: with a face, the small
    line goes just below the chin (the shot's median face bottom), never on
    the face; with no face, just under the big words when every group's small
    line there clears the person's head; otherwise the reference line under
    the picture (absent from the result).
    """
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    lead = card.lead_in
    if lead is None or not lead.trailing or video is None:
        return {}
    path = str(FONT_REGISTRY[lead.font_key].path)
    shots: dict[int, list] = {}
    for choice, geometry, _behind in cards:
        if choice.lead and _full_frame_portrait(geometry, video):
            shots.setdefault(_mostly_shown_in(choice, tops), []).append((choice, geometry))
    result = {}
    for shot, members in shots.items():
        head = tops[shot][1] if tops else None
        sizes = {id(c): fit_lead_in(c, g, video, card)[0][2] for c, g in members}
        px = max(sizes.values())
        ascender = -measure_text(path, px, "l", card.tracking_em).bbox[1]
        chin = chins[shot][1] if chins else None
        if chin is not None:
            # A face: the big words stay at the top; the small line goes just
            # below the chin (Rahul 2026-12-01), never on the face.
            baseline = round(chin * video.height + UNDER_BIG_WORDS_GAP_EM * px + ascender)
            result.update({id(c): baseline for c, _ in members})
            continue

        def clear(choice, geometry):
            if head is None:
                return True
            size = sizes[id(choice)]
            bottom = _under_big_words(choice, geometry, video, card) + measure_text(path, size, "p", card.tracking_em).bbox[3]
            return bottom + UNDER_BIG_WORDS_HEAD_GAP_EM * size <= head * video.height

        if all(clear(c, g) for c, g in members):
            result.update({id(c): _under_big_words(c, g, video, card) for c, g in members})
    return result

def _full_frame_portrait(geometry: CardGeometry, video) -> bool:
    """A portrait frame whose picture fills it: no bars to hang type from.

    VEED's reference is letterboxed, so its big words and small line sit close
    to the picture's edges; on full-frame portrait those edges are the top and
    bottom of the screen and the eye jumps between them (founder 2026-11-28)."""
    top, bottom = geometry.picture or (0, video.height)
    return video.height > video.width and bottom - top >= FULL_FRAME_PICTURE_SHARE * video.height


def _under_big_words(choice: CardChoice, geometry: CardGeometry, video, card: BackgroundCardStyle) -> int:
    """Baseline of a trailing small line set just under the group's big words
    (where the big words would hang when the group has none)."""
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    lead = card.lead_in
    px = fit_lead_in(choice, geometry, video, card)[0][2]
    ascender = -measure_text(str(FONT_REGISTRY[lead.font_key].path), px, "l", card.tracking_em).bbox[1]
    if geometry.words:
        top = geometry.card[3]
    else:
        top = max(video.height * card.layout.top_margin_ratio,
                  (geometry.picture or (0, video.height))[0] - video.width * card.layout.picture_rise_ratio)
        return round(top + ascender)
    return round(top + UNDER_BIG_WORDS_GAP_EM * px + ascender)


def _settle_frames(choice, geometry, fps, motion: CardMotion):
    """(start, end, None, shown) segments; shown maps word index (big words,
    then lead-in) to its (opacity, y offset px), (1, 0) once in place.

    A blur-in read as flashing in founder review, so the word only moves and
    fades: linearly over ``fade_share`` of the move, so from 24 fps up no
    frame's opacity step exceeds 0.4."""
    frame = 1 / max(1., fps)
    steps = max(1, ceil(motion.settle_seconds * fps - 1e-6))
    offset = motion.settle_em * geometry.font_px
    onsets = [*choice.onsets, *(t for _, t in choice.lead)]
    big = len(choice.onsets)
    cuts = {choice.start, choice.end, *onsets}
    cuts |= {t + j * frame for t in choice.onsets for j in range(1, steps)}
    cuts = sorted(t for t in cuts if choice.start <= t <= choice.end)
    segments = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a <= 1e-6:
            continue
        shown = {}
        for index, onset in enumerate(onsets):
            if onset > a + 1e-6:
                continue
            step = int((a - onset) / frame + 1e-6)
            time = min(1., (step + 1) / steps) if index < big else 1.
            opacity = min(1., time / motion.fade_share) if motion.fade_share > 0 else 1.
            shown[index] = (round(opacity, 3), round(offset * (1 - time) ** 3))
        segments.append((a, b, None, shown))
    return segments


# Frames a word has left after its entrance before its card ends, at least.
LANDED_FRAMES = 2


def _curve_offset(t: float, curve: tuple[float, ...]) -> float:
    """Share of the path still to go at ``t`` seconds on a curve sampled at 30 fps."""
    position = max(0., t) * 30.
    index = int(position)
    if index >= len(curve) - 1:
        return curve[-1] if index == len(curve) - 1 else 0.
    return curve[index] + (curve[index + 1] - curve[index]) * (position - index)


def _spring_offset(t: float, hz: float, damping: float) -> float:
    """Share of a damped spring's starting offset left at ``t`` seconds (1 at 0).

    The word is already moving at full speed on its first frame (the
    reference's opaque smear), so the offset decays at once rather than
    starting from rest: exp(-damping * w * t) * cos(w_d * t)."""
    from math import cos, exp, pi, sqrt
    if t <= 0:
        return 1.
    omega = 2 * pi * hz
    return exp(-damping * omega * t) * cos(omega * sqrt(1 - damping ** 2) * t)


def _spring_frames(choice, geometry, fps, card: BackgroundCardStyle, video):
    """(start, end, None, shown) segments for the "spring" motion; shown maps
    word index (big words, then lead-in) to (opacity, ``WordTransform``) and
    leaves out hidden words. Each word moves by its section role
    (``WordSpring``). Segments follow the video's own frame clock (multiples
    of 1 / fps), so every output frame moves and floating words sway in step."""
    from math import atan2, ceil, degrees, exp, floor, hypot, pi, sin
    motion, spring = card.motion, card.motion.spring
    frame = 1 / max(1., fps)
    big = len(choice.onsets)
    lead_px = card.lead_in.unscaled_px(video) if card.lead_in is not None else 0.
    onsets = [*choice.onsets, *(t for _, t in choice.lead)]
    head = choice.enter_from == "head"
    big_colour = choice.color or card.text_color
    red_big = big_colour.upper() == card.text_color.upper()
    lead_colour = card.lead_in.color if card.lead_in is not None else card.text_color
    if head:
        roles = [spring.head_big if i < big else spring.head_lead for i in range(len(onsets))]
    else:
        roles = [spring.chest_big if i < big and red_big else spring.chest_other for i in range(len(onsets))]
    sizes = [geometry.font_px if i < big else lead_px for i in range(len(onsets))]
    # The head's small words grow into place as one line, about its centre.
    slots = [x for _, x, _ in geometry.lead_slots]
    line_centre = (min(slots) + max(slots)) / 2 if slots and head else None
    colours = [big_colour if i < big else lead_colour for i in range(len(onsets))]

    def glow_for(index):
        if card.glow is None or not roles[index].edge:
            return {}
        if colours[index].upper() == card.text_color.upper():
            return dict(glow_color=card.glow.text_color or card.text_color, glow_alpha=card.glow.text_alpha,
                        glow_sigma=round(card.glow.text_sigma_ratio * video.width, 2))
        return dict(glow_color=card.glow.other_color, glow_alpha=card.glow.other_alpha,
                    glow_sigma=round(card.glow.other_sigma_ratio * video.width, 2))
    glows = {i: glow_for(i) for i in range(len(onsets))}
    cuts = {choice.start, choice.end, *onsets}
    cuts |= {k * frame for k in range(ceil(choice.start / frame - 1e-6), floor(choice.end / frame + 1e-6) + 1)}
    cuts = sorted(t for t in cuts if choice.start - 1e-6 <= t <= choice.end + 1e-6)

    sway_zero = (choice.start if choice.poster_start is None else choice.poster_start) + spring.sway_phase_seconds

    def swaying(time):  # share of the sway, -1 to 1
        return sin(2 * pi * (time - sway_zero) / spring.sway_seconds)

    def place(index, onset, time):
        """(dx, dy) of word ``index`` at ``time`` on the video clock."""
        role = roles[index]
        ex, ey = role.path_ratio
        # A late word runs its entrance faster so it settles before the card ends.
        speed = max(1., spring.min_entry_seconds / max(frame, choice.end - onset - LANDED_FRAMES * frame))
        t = (time - onset) * speed
        left = (_curve_offset(t, role.curve) if role.curve is not None
                else _spring_offset(t, role.hz, spring.position_damping if role.damping is None else role.damping))
        x, y = ex * video.width * left, ey * video.height * left
        if role.floats:
            y -= (role.rise_ratio * video.height * spring.rise_seconds
                  * (1 - exp(-max(0., time - onset) / spring.rise_seconds)))
            x += spring.sway_ratio * video.width * swaying(time)
        return x, y, t

    segments = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a <= 1e-6:
            continue
        shown = {}
        for index, onset in enumerate(onsets):
            if onset > a + 1e-6:
                continue
            role = roles[index]
            x0, y0, t = place(index, onset, a)
            x1, y1, _ = place(index, onset, a + frame)  # the shutter is open to the next frame
            tilt = role.tilt_start_deg * _spring_offset(t, spring.tilt_hz, spring.tilt_damping)
            if role.floats:
                tilt += spring.rest_tilt_deg + spring.sway_deg * swaying(a)
            scale = 1 + (role.start_scale - 1) * exp(-t / role.scale_seconds)
            if line_centre is not None and index >= big and index - big < len(slots):
                x0 += (slots[index - big] - line_centre) * (scale - 1)
                x1 += (slots[index - big] - line_centre) * (scale - 1)
            shown[index] = (1., WordTransform(
                # Placed where the word is at this frame (the reference's tracks);
                # the motion blur covers the way to the next frame.
                dx=round(x0, 2), dy=round(y0, 2),
                scale=round(scale, 4),
                rotation=round(tilt, 3),
                blur=round(spring.blur_em * sizes[index] * exp(-t / role.blur_seconds), 2),
                motion_blur=round(hypot(x1 - x0, y1 - y0), 2),
                motion_angle=round(degrees(atan2(y1 - y0, x1 - x0)), 2), **glows[index]))
        segments.append((a, b, None, shown))
    return segments


# A poster holds through a pause this short before the next one, so the screen
# does not blink empty between them; never within CUT_MARGIN_SECONDS of a cut
# (cut times come from sampled frames).
POSTER_HOLD_SECONDS = .2
CUT_MARGIN_SECONDS = .15


def _poster_cards(cards, video, tops, chins, card: BackgroundCardStyle, people=(), pictures=(), cuts=()):
    """Lay each block out as Blaze's poster (``PosterLayout``): the first
    group at the head, later groups (up to ``max_chest_groups``) stacked under
    the chin, every group of a poster held until its last one ends.
    ``people`` (``person_samples``) keeps head words readable; ``pictures``
    (``picture_samples``) lay a poster out inside the picture lit while it
    shows, as if it were the frame, never on letterbox or pillarbox bars."""
    pages, page = [], []
    for item in cards:
        choice = item[0]
        if page and (page[-1][0].caption_index != choice.caption_index
                     or abs(page[-1][0].end - choice.start) > 1e-6
                     or len(page) > card.poster.max_chest_groups):
            pages.append(page)
            page = []
        page.append(item)
    if page:
        pages.append(page)
    out = []
    for position, page in enumerate(pages):
        end = page[-1][0].end
        if position + 1 < len(pages):
            following = pages[position + 1][0][0].start
            if (0 < following - end <= POSTER_HOLD_SECONDS
                    and not any(end - CUT_MARGIN_SECONDS < cut < following + CUT_MARGIN_SECONDS for cut in cuts)):
                end = following
        # The shot its head word is mostly seen in, not the one it starts in:
        # a word coming in just before a cut to a close-up belongs to the face.
        first = page[0][0]
        seen = _mostly_shown_at(first.onsets[0] if first.onsets else first.start, end, tops)
        head_top = _head_top_at(seen, tops)
        chin = _head_top_at(seen, chins)
        person = _person_map_between(people, page[0][0].start, end) if people else None
        head_top = _window_head_top(person, head_top)
        x0, y0, x1, y1 = _picture_between(pictures, page[0][0].start, end, video)
        picture = video
        if (x0, y0, x1, y1) != (0, 0, video.width, video.height):
            from types import SimpleNamespace
            picture = SimpleNamespace(**{**vars(video), "width": x1 - x0, "height": y1 - y0})

        def inside(share):
            return None if share is None else (share * video.height - y0) / picture.height
        placed = [_moved(geometry, x0, y0) for geometry in
                  _poster_page([choice for choice, _, _ in page], picture, card, inside(head_top), inside(chin))]
        # The head word goes behind a head: in a shot with no face (hands,
        # products, screens) a moving arm or object would swallow it, and one
        # the person would hide too much of (a short word on a close-up, or
        # pushed down by the top margin) does not read; both come in front,
        # unless a wide picture has room for the word beside the head.
        if chin is not None and x1 - x0 > y1 - y0:
            placed[0] = _beside_head(placed[0], person, card, video, x0, x1)
        head_behind = (chin is not None
                       and _hidden_share(person, placed[0].card, video) <= card.poster.max_hidden_share)
        colour = card.poster.second_chest_color
        # Only the head word goes behind the person; chest words sit in front.
        # The head word rises in from the lower left (FINALLY, EVERYTHING),
        # chest words come from the left (release, files!, there!).
        out.extend((replace(choice, end=end, color=colour if number == 2 and colour else choice.color,
                            enter_from="chest" if number else "head", poster_start=page[0][0].start),
                    geometry, behind and number == 0 and head_behind)
                   for number, ((choice, _, behind), geometry) in enumerate(zip(page, placed)))
    return out


def _beside_head(geometry: CardGeometry, person, card: BackgroundCardStyle, video, left: int, right: int) -> CardGeometry:
    """``geometry`` slid the least way sideways, inside ``left`` to ``right``
    px, that leaves the person hiding ``beside_hidden_share`` of its big word,
    or failing that ``max_hidden_share``; as given when it already reads or
    neither side has room (in front it would cover the face)."""
    poster = card.poster
    if _hidden_share(person, geometry.card, video) <= poster.max_hidden_share:
        return geometry
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    margin = round(video.width * LEAD_IN_EDGE_MARGIN_RATIO)
    x0, y0, x1, y1 = geometry.card
    if geometry.lead_slots:  # the small words centred over it can be the wider line
        box = measure_text(str(FONT_REGISTRY[card.lead_in.font_key].path), geometry.lead_slots[0][2],
                           " ".join(text for text, _, _ in geometry.lead_slots), card.tracking_em).bbox
        margin += max(0, ceil((box[2] - box[0] - (x1 - x0)) / 2))
    step = max(1, video.width // 160)
    shifts = sorted((dx for dx in range(left + margin - x0, right - margin - x1 + 1, step)), key=abs)
    hidden = [(dx, _hidden_share(person, (x0 + dx, y0, x1 + dx, y1), video)) for dx in shifts]
    for most in (poster.beside_hidden_share, poster.max_hidden_share):
        for dx, share in hidden:
            if share <= most:
                return _moved(geometry, dx, 0)
    return geometry


def _body_px(text: str, size: int, card: BackgroundCardStyle) -> float:
    """Height of ``text``'s letter body at ``size``: the capital height, or the
    x-height for a lower-case word. Head-word tucks are shares of it, from the
    baseline, so ascenders and descenders do not push short letters behind
    the head."""
    from magic_hour_subtitles._3_creative.typography.typography import measure_text
    glyph = "H" if any(c.isupper() or c.isdigit() for c in text) else "x"
    body = measure_text(card_font_path(card), 1000, glyph, card.tracking_em).bbox
    return (body[3] - body[1]) / 1000 * size


def _poster_page(choices, video, card: BackgroundCardStyle, head_top, chin) -> list[CardGeometry]:
    from magic_hour_subtitles._3_creative.typography.typography import FONT_REGISTRY, measure_text
    poster, lead = card.poster, card.lead_in
    portrait = video.height > video.width
    path, lead_path = card_font_path(card), str(FONT_REGISTRY[lead.font_key].path)
    cap_h = measure_text(path, 1000, "H", card.tracking_em).bbox
    cap_em = (cap_h[3] - cap_h[1]) / 1000
    cap_px = (poster.cap_ratio if portrait else poster.landscape_cap_ratio) * video.height
    height = video.height
    margin = video.width * LEAD_IN_EDGE_MARGIN_RATIO

    def big(text, room=None, most=None):
        _, box = _card_line(path, 1000, text, card.tracking_em, card.layout.word_space_em)
        room = video.width * poster.max_width_ratio if room is None else room
        size = int(min(cap_px / cap_em, room / ((box[2] - box[0]) / 1000), most or float("inf")))
        runs, box = _card_line(path, size, text, card.tracking_em, card.layout.word_space_em)
        return size, runs, box

    def small(texts, room):
        px = lead.font_px(video)
        room = min(room, video.width - 2 * max(margin, LEAD_IN_EDGE_MARGIN_EM * px))
        line = " ".join(texts)
        width = measure_text(lead_path, px, line, card.tracking_em).bbox
        if width[2] - width[0] > room:
            px = max(8, int(px * room / (width[2] - width[0])))
        runs, box = _card_line(lead_path, px, line, card.tracking_em, lead.word_space_em)
        return px, runs, box

    def place(choice, ink_top, is_chest, most=None):
        """Geometry with the big ink top at ``ink_top`` (px), and its ink bottom;
        ``most`` caps the big word's font size."""
        texts = [text for text, _ in choice.lead]
        overlap_ratio = poster.chest_lead_overlap_ratio if is_chest else poster.lead_overlap_ratio
        inline = (is_chest and len(texts) == 1
                  and len(texts[0].strip(_PUNCT)) <= poster.inline_lead_letters)
        if texts:
            px, lruns, lbox = small(texts, video.width)
            lead_w = lbox[2] - lbox[0]
        # An inline small word and its big word share the width together.
        size, runs, box = big(choice.text, video.width * poster.max_width_ratio
                              - (lead_w - poster.inline_overlap_em * px) if inline else None, most)
        baseline = round(ink_top - box[1])
        lead_slots, lead_baseline = (), None
        big_w = box[2] - box[0]
        if texts:
            if inline:
                overlap = poster.inline_overlap_em * px
                total = lead_w + big_w - overlap
                left = (video.width - total) / 2
                lead_origin = left - lbox[0]
                big_origin = left + lead_w - overlap - box[0]
                lead_baseline = round(baseline - poster.inline_rise_share * (box[3] - box[1]))
            else:
                big_origin = (video.width - big_w) / 2 - box[0]
                centre = big_origin + (box[0] + box[2]) / 2
                left = min(max(margin, centre - lead_w / 2), video.width - margin - lead_w)
                lead_origin = left - lbox[0]
                lead_baseline = round(ink_top + overlap_ratio * height)
            lead_slots = tuple((text, _word_slot(lead_origin, x, run), px) for text, run, x in lruns)
        else:
            big_origin = (video.width - big_w) / 2 - box[0]
        words = tuple((word, _word_slot(big_origin, x, run)) for word, run, x in runs)
        x0 = round(big_origin + box[0])
        geometry = CardGeometry(size, words, baseline, (x0, round(ink_top), round(x0 + big_w),
                                                        round(ink_top + box[3] - box[1])),
                                lead_slots=lead_slots, lead_baseline=lead_baseline)
        lead_rise = 0.
        if texts and not inline:  # small words above the ink: their cap height plus the overlap back
            lead_rise = max(0., -lbox[1] - overlap_ratio * height)
        return geometry, ink_top + box[3] - box[1], lead_rise

    def shift(geometry, dy):
        x0, y0, x1, y1 = geometry.card
        return replace(geometry, baseline=geometry.baseline + dy,
                       lead_baseline=None if geometry.lead_baseline is None else geometry.lead_baseline + dy,
                       card=(x0, y0 + dy, x1, y1 + dy))

    first, rest = choices[0], choices[1:]
    size, _, box = big(first.text)
    body_px = _body_px(first.text, size, card)
    top = ((head_top * height + poster.head_tuck_share * body_px + box[1]) if head_top is not None
           else poster.head_fallback_ratio * height)
    head_geometry, _, rise = place(first, top, False)
    floor = poster.top_margin_ratio * height + rise
    if top < floor:
        head_geometry = shift(head_geometry, round(floor - top))
    placed = [head_geometry]
    cursor = (chin * height + poster.chest_gap_ratio * height) if chin is not None \
        else poster.chest_fallback_ratio * height
    cursor = max(cursor, head_geometry.card[3] + poster.head_gap_ratio * height)
    chest = []
    # The chest words share one size: the smallest any of them needs to fit
    # ("release" sets it; "files!" is no bigger), as the reference's.
    shared = min((place(choice, 0, True)[0].font_px for choice in rest), default=None)
    for choice in rest:
        _, _, rise = place(choice, 0, True, shared)
        geometry, bottom, _ = place(choice, cursor + rise, True, shared)
        chest.append(geometry)
        cursor = geometry.card[1] + poster.chest_step_share * (bottom - geometry.card[1])
    overflow = max((g.card[3] for g in chest), default=0) - (1 - poster.bottom_margin_ratio) * height
    if chest and overflow > 0:
        chest = [shift(g, -round(overflow)) for g in chest]
    return placed + chest


def _dim_frames(choice, motion: CardMotion):
    """(start, end, None, shown) segments: every word from the card's start,
    at ``dim_opacity`` until its onset, then full."""
    cuts = sorted({choice.start, choice.end, *(t for t in choice.onsets if choice.start < t < choice.end)})
    return [(a, b, None, {i: (1. if onset <= a + 1e-6 else motion.dim_opacity, 0)
                          for i, onset in enumerate(choice.onsets)})
            for a, b in zip(cuts, cuts[1:]) if b - a > 1e-6]


def _fade_out_frames(choice, count, fps, card: BackgroundCardStyle):
    """(start, end, None, shown) segments: whole until the fade, then one step per frame."""
    frame = 1 / max(1., fps)
    steps = max(1, round(card.motion.fade_out_seconds * fps))
    fade_start = max(choice.start, choice.end - steps * frame)
    segments = [(choice.start, fade_start, None, None)] if fade_start - choice.start > 1e-6 else []
    for j in range(steps):
        a, b = fade_start + j * frame, min(choice.end, fade_start + (j + 1) * frame)
        if b - a > 1e-6:
            opacity = round(card.text_opacity * (1 - (j + 1) / (steps + 1)), 3)
            segments.append((a, b, None, {k: (opacity, 0) for k in range(count)}))
    return segments


def _card_frames(choice, geometry):
    """(start, end, card x-range): the whole card for the card's whole interval."""
    x0, _, x1, _ = geometry.card
    return [(choice.start, choice.end, (x0, x1))] if choice.end - choice.start > 1e-6 else []


def _frame_scale(words, style, video) -> float:
    """The size, 1 or less, at which ``words`` fit the frame with their effects:
    1 for any card that fits already. Text is sized by its letters; on a very
    small video the glow around them, which has a least width, can be what
    does not fit."""
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    scale = 1.
    for _ in range(8):
        box = measure_rendered_state_bounds(style, SubtitleState(
            rendered_words=[_scaled(word, scale) for word in words], start=0., end=1.))
        # Whole pixels: ``_into_frame`` moves the card by them.
        width, height = (ceil(box[2]) - floor(box[0]), ceil(box[3]) - floor(box[1])) if box else (0, 0)
        if width <= video.width and height <= video.height:
            break
        scale *= .98 * min(1., video.width / width, video.height / height)
    return scale


def _scaled(word, scale: float):
    return word if scale == 1. else replace(word, x=round(word.x * scale), y=round(word.y * scale),
                                           scale=word.scale * scale)


def _into_frame(words, style, video, rectangle=None) -> tuple[int, int]:
    """The shift that brings a card's words, effects and ``rectangle`` included, back inside the
    frame: (0, 0) for any card already inside, as the templates' own faces are.
    An accented capital or a chosen face can rise above the measured height,
    and the final check refuses text outside the frame."""
    from magic_hour_subtitles._4_layout.text_measurement import measure_rendered_state_bounds
    box = measure_rendered_state_bounds(style, SubtitleState(rendered_words=list(words), start=0., end=1.))
    if box is None:
        return 0, 0
    if rectangle is not None:
        box = (*map(min, box[:2], rectangle[:2]), *map(max, box[2:], rectangle[2:]))
    left, top, right, bottom = floor(box[0]), floor(box[1]), ceil(box[2]), ceil(box[3])
    dx = max(-left, min(0, video.width - right)) if right - left <= video.width else 0
    dy = max(-top, min(0, video.height - bottom)) if bottom - top <= video.height else 0
    return dx, dy


def _splice_cards(states, cards, card, style, video, fps, under=None):
    """Split states at card frame boundaries and add each card's word and rectangle.

    Gaps inside a card interval get card-only states. Returns the new states
    and one compositor headline block per card. States, cuts and cards are in
    time order and searched, so the work grows with the video's length, not
    with its square.
    """
    from bisect import bisect_left, bisect_right
    if not cards:
        return list(states), []
    if card.motion.kind == "settle":
        frames = {id(choice): _settle_frames(choice, geometry, fps, card.motion) for choice, geometry, _ in cards}
    elif card.motion.kind == "spring":
        frames = {id(choice): _spring_frames(choice, geometry, fps, card, video)
                  for choice, geometry, _ in cards}
    elif card.motion.kind == "slide":
        frames = {id(choice): _slide_frames(choice, geometry, fps, card, video) for choice, geometry, _ in cards}
    elif card.motion.kind == "dim":
        frames = {id(choice): _dim_frames(choice, card.motion) for choice, _, _ in cards}
    elif card.motion.kind == "cut" and card.motion.fade_out_seconds > 0:
        frames = {id(choice): _fade_out_frames(choice, len(geometry.words), fps, card)
                  for choice, geometry, _ in cards}
    else:
        frames = {id(choice): [(*seg, None) for seg in _card_frames(choice, geometry)]
                  for choice, geometry, _ in cards}
    cuts_all = sorted({t for segs in frames.values() for a, b, _, _ in segs for t in (a, b)})
    result = []
    for state in sorted(states, key=lambda s: s.start):
        inside = cuts_all[bisect_right(cuts_all, state.start):bisect_left(cuts_all, state.end)]
        cuts = sorted({state.start, state.end, *inside})
        result.extend(replace(state, start=a, end=b) for a, b in zip(cuts, cuts[1:]))
    starts = [s.start for s in result]
    # The latest end so far: states may overlap, so their ends are not in order.
    reach = list(accumulate((s.end for s in result), max))
    filled, recent = [], []  # the cards' gap states; those a later card can still meet
    for choice, _, _ in cards:
        near = result[bisect_right(reach, choice.start):bisect_left(starts, choice.end)]
        covered = sorted((s.start, s.end) for s in (*near, *recent) if s.end > choice.start and s.start < choice.end)
        cursor, gaps = choice.start, []
        for a, b in covered:
            if a > cursor + 1e-6:
                gaps.append((cursor, a))
            cursor = max(cursor, b)
        if cursor < choice.end - 1e-6:
            gaps.append((cursor, choice.end))
        new = [SubtitleState(rendered_words=[], start=a, end=b) for a, b in gaps]
        filled += new
        recent = [s for s in (*recent, *new) if s.end > choice.start]
    result = sorted((*result, *filled), key=lambda s: s.start)
    starts = [s.start for s in result]
    # Card words carry a resolved font path; this style applies the card's tracking to it.
    card_style = replace(style, primary_tracking_em=card.tracking_em, resolved_font_tracking=True,
                         text_blend_mode="normal")
    blocks = []
    for choice, geometry, behind in cards:
        rows, card_rows = [], []
        _, y0, _, y1 = geometry.card
        state_style = card_style
        lead = card.lead_in
        if choice.lead and lead.shadow_alpha:
            # Shaded lead-in words leave the flat card pass; the big words stay flat.
            px = lead.unscaled_px(video)
            state_style = replace(card_style, shadow_alpha=lead.shadow_alpha,
                                  shadow_offset=max(1, round(lead.shadow_offset_em * px)),
                                  shadow_blur=round(lead.shadow_blur_em * px, 2))
        elif choice.lead and id(choice) in (under or {}):
            # Moved onto the person (full-frame portrait): pale words there sat
            # near 2:1 on a light sweater, so they take a soft dark halo.
            px = lead.unscaled_px(video)
            state_style = replace(card_style, shadow_alpha=OVER_PERSON_SHADOW_ALPHA, shadow_offset=0,
                                  shadow_blur=round(OVER_PERSON_SHADOW_BLUR_EM * px, 2))
        all_words = _card_words(choice, geometry, card, card_style.font_size, video,
                                small_baseline=(under or {}).get(id(choice)))
        segments = frames[id(choice)]
        # An entrance may start above or below the resting place; it counts too.
        offsets = {v[1] for _, _, _, shown in segments for v in (shown or {}).values()
                   if not isinstance(v[1], WordTransform)}
        reached = [*all_words, *(replace(word, y_offset=offset) for offset in offsets for word in all_words)]
        scale = _frame_scale(reached, state_style, video) if card.card_color is None else 1.
        if scale != 1.:
            all_words = [_scaled(word, scale) for word in all_words]
            reached = [_scaled(word, scale) for word in reached]
        dx, dy = _into_frame(reached, state_style, video, geometry.card if card.card_color is not None else None)
        if dx or dy:
            all_words = [replace(word, x=word.x + dx, y=word.y + dy) for word in all_words]
            y0, y1 = y0 + dy, y1 + dy
        big = len(geometry.words)
        for i in range(bisect_left(starts, choice.start - 1e-6), bisect_right(starts, choice.end + 1e-6)):
            state = result[i]
            if state.end > choice.end + 1e-6:
                continue
            rect, shown = next(((r, v) for a, b, r, v in segments if a - 1e-6 <= state.start < b - 1e-6),
                               (None, None))
            # shown None: every word in place (cut entries).
            keep = range(len(all_words)) if shown is None else sorted(shown)
            if card.head_lead_behind and choice.enter_from == "head":
                # The head word is drawn over its small words (it hides their lower edge).
                keep = sorted(keep, key=lambda k: k < big)
            words, kept = [], []
            for k in keep:
                if shown is None or shown[k] == (1., 0):
                    words.append(all_words[k])
                    kept.append(k)
                elif isinstance(shown[k][1], WordTransform):  # spring: (opacity, transform)
                    # A transform may start the word beyond an edge; the frame clips it.
                    opacity, transform = shown[k]
                    words.append(replace(all_words[k], opacity=round(all_words[k].opacity * opacity, 3),
                                         transform=transform))
                    kept.append(k)
                else:
                    words.append(replace(all_words[k], opacity=shown[k][0], y_offset=shown[k][1]))
                    kept.append(k)
            keep = kept
            lines = state.decoration_lines
            if rect is not None and card.card_color is not None:
                # The card rectangle is a horizontal line of thickness h; a wide
                # line covers y - (h - 1) // 2 onwards, so this fills y0..y1 - 1.
                lines = (*lines, ResolvedDecorationLine(x1=rect[0] + dx, x2=rect[1] + dx, y=y0 + (y1 - y0 - 1) // 2,
                                                        thickness=y1 - y0, color=card.card_color))
            offset = len(state.rendered_words)
            indices = tuple(offset + n for n, k in enumerate(keep)
                            if k < big or state_style is card_style)
            result[i] = replace(state, rendered_words=[*state.rendered_words, *words], decoration_lines=lines,
                                visual_style=state_style)
            card_rows.append((state.start, indices))
            # Lead-in words stay in front of the speaker, unless the head's go behind.
            lead_behind = card.head_lead_behind and choice.enter_from == "head"
            behind_indices = tuple(offset + n for n, k in enumerate(keep) if k < big or lead_behind)
            rows.append((state.start, behind_indices if behind else ()))
        if rows:
            block = dict(start=choice.start, end=choice.end,
                         mode="BEHIND_SUBJECT" if behind else "FOREGROUND",
                         states=tuple(rows), card_states=tuple(card_rows))
            if card.footage_tint is not None:
                block["footage_tint"] = (card.text_color, card.footage_tint)
            lifts = tuple(lift for lift in card.footage_lift if lift[0] in (choice.fill, choice.accent_fill))
            if lifts:
                block["footage_lift"] = lifts
            if card.motion.kind in ("spring", "slide"):  # each word transformed on its own layer
                block["layered_words"] = True
            if behind and card.front_outline_em:
                block["front_outline"] = (max(2, round(card.front_outline_em * geometry.font_px)),
                                          card.text_color)
            blocks.append(block)
    return result, blocks
