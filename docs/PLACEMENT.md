# Placement contracts and acceptance status

Placement is Layer 3's `legacy` engine (`placement/placement.py`,
`podcast_placement.py`), within the common production pipeline.
The experimental `spatiotemporal` engine was retired on 2026-11-14. On the
2026-10-15 eight-clip run it cut face interference about tenfold but recorded
forbidden source-text collisions on ASUS and took about 20x the placement time,
so it never passed promotion. Its code is last present in commit `54d0d75`.

NORMAL defaults to `BOTTOM_CENTER_SAFE`; top/upper requests resolve there.
Only high-confidence forbidden occupancy over the actual display interval permits
the deterministic escape to `MIDDLE_CENTER_SAFE`. If both are forbidden, choose
the deterministic least-bad candidate and record degradation.

CREATIVE vocabulary belongs to the template/policy. Ordinary portrait candidates
are bottom-center-safe and middle-center-safe.

## Template placement settings

A template chooses its placement with `CaptionTemplateSpec` settings in
`style/template_registry.py`. No placement code checks a template's name, so
any template can reuse a behavior by turning its setting on:

| Setting | Behavior | Used by |
|---|---|---|
| `face_side_placement` | The shared face-side planner (`PlacementPlanner.plan_fixed_face_side`, described below) places each whole block beside the speaker's face | Redline, Sara, Swatch, Caret, Spotlight |
| `face_side_shot_hold` | With face-side placement, only a cut re-anchors. `"steady"`: a shot's blocks are chosen together and move only when clearly worth it. `"fixed"`: one position per shot, clear of all its faces ([shot hold](#shot-hold)) | `"steady"`: Caret; `"fixed"`: Spotlight, Glow Script, Hush |
| `face_clear_recovery` | When a block fits neither pocket and its fallback would cover a face, take the clear spot nearest the speaker anywhere in the safe frame (`PlacementPlanner.face_clear_spot`) | Redline |
| `portrait_person_rescue` | Portrait face-side search keeps the body clear and may use the full safe height | Sara, Glow Script, Swatch, Caret, Spotlight, Hush |
| `face_side_gap_ratio` | Clear space kept around faces, as a share of the shorter side (default 2.5%) | Swatch (8%) |
| `reading_line_placement` | One centered reading line that moves only for verified conflicts (`plan_reading_line`) | Sara Classic, Spotlight Classic, Ezra, Glow Script, Pastor, Overdrive, Hush (fallback), behind-the-person templates (Billboard, Skyline, Horizon, Eclipse, Blaze, Luxe) |
| `reading_line_pinned` | The reading line never moves: no face or occupancy conflict shifts a block (`plan_reading_line(pinned=True)`) | Overdrive, Luxe |
| `reading_line_face_overlap` | Share of a face box a block may cover before it must move | Pastor (1%) |
| `reading_line_face_column` | The line is centred on the one verified face and may overlay it | Glow Script (portrait) |
| `hold_position_per_shot` | The reading line holds one start per shot and keeps nearby starts identical ([held reading line](#held-reading-line)) | Pastor, Ezra |
| `reading_line_bottom_inset` | Minimum bottom inset for the reading line, with each block's visible ink below its box kept above it | Pastor, Ezra |
| `focus_placement` | A top-anchored, left-pinned reading line takes each shot's start beside the visual focus ([focus placement](#focus-placement)) | Ezra |
| `hold_position_across_cuts` | With `hold_position_per_shot`: one home position for the whole video, kept across cuts; a conflicting block moves for that block only | Pastor |
| `person_head_avoidance` | Person masks without a verified face count as heads to avoid | None (Pastor until revision 6) |
| `landscape_face_side` | Landscape only: the template's own face-side composition planner, else the reading line | Ezra, Glow Script, Pastor, Hush |
| `portrait_face_side` | The template's own face-side composition planner in portrait too | Glow Script, Hush |
| `PlacementPlanner.comparable_faces_only` | Planner flag: a second face makes a shot speaker-ambiguous only at half the main face's height or more, so a held-up photo is not a speaker. Off by default | Hush (`style/hush_treatments.py`) |
| `portrait_full_safe_width` | Portrait text may span the whole platform-safe width | Pastor |
| `behind_subject_hero_only` | Behind-subject keeps only HERO blocks with confident person evidence | Redline |

Templates with a `background_card` (Billboard, Skyline, Horizon, Blaze,
Eclipse, Overdrive, Luxe) place their big type afterwards, from the card style
in `style/keyword_card_treatments.py`; the reading line above only places the
words left on the caption line. Luxe also re-places those talk words, sized and
set below the chin by the shot's median face
([Luxe](TEMPLATES.md#luxe-real-estate-promo-recreation-draft)).

Redline and Sara use one face-side policy. They differ only in settings:
Sara adds `portrait_person_rescue`, and each template's text grammar fits its
blocks to the pocket before placement (Redline's subject pockets in
`style/redline_treatments.py`; Sara's balanced rows in
`style/balanced_row_treatments.py`, for templates with
`balanced_row_width_ratio`). A template with both face-side and reading-line
placement (Sara) uses face-side by default; `--face-side-policy classic`
(`PipelineConfig.face_side_policy`) keeps its reading line. Spotlight works
the same way: face-side by default, `classic` keeps its reading line centred
at 70% of the height. On a placement
error, face-side templates hold a lower-center fallback marked degraded.
Redline keeps its own recovery: its grammar refits each block for the lower
band from its authored sizes. Forcing failures on the seven template windows
showed the shared recovery would move Redline's blocks (up to 16 px in
landscape) and change their sizes, so the two are not merged.

**Faces first when nothing verifies.** An unverified fallback never covers a
face just to stay off source lettering. When the position it would hold covers
more than a graze of a face box (`FACE_GRAZE_SHARE`), `off_the_face` takes the
centred spot in the safe height covering the least face, then the least
lettering, nearest the lower band's centre; consecutive unplaceable blocks
share it. It stays degraded. This covers the shared lower-center fallback, the
per-block recovery and the steady lower line. A fallback already clear of faces
does not move. Because per-block recovery chooses verified lines nearest the
fallback, a moved fallback can also change a neighbouring verified line.

## Shot hold

With the `"fixed"` shot hold (`face_side_shot_hold`,
`PlacementPlanner(shot_hold="fixed")`) the
face-side planner decides once per shot. Face moves and turns no longer release
the position, a block belongs to the shot showing most of it, and every block
is checked against all faces detected anywhere in the shot, so a face the
detector misses in some frames (profiles, drawn faces) stays protected. The
whole shot takes one side of the held face (rows are re-wrapped for the shot
as a whole), else one centred line. The line is the clear one nearest the lower
band's centre; when none is clear, it is the line covering the least of the
faces, then the least source lettering, lowest first, recorded as degraded. Cuts are the vision
pass's scene cuts plus picture-change cuts with no other change within 0.3 s;
fast motion reports the latter sample after sample. A face the detector never
finds in a shot is still unprotected, and a block straddling a cut keeps its
shot's position for its short stay in the other shot.

## Face-side placement

The face-side planner (Redline revision 8, shared by Sara) uses
`PlacementPlanner` face-side reading zones without an object grid. Only YuNet `face_directions` with confidence >= .7 are faces;
upper-person proxies do not qualify. Every confident face has a small 2.5%
short-side margin. Body, shoulders, microphones, cups and background objects
are allowed under captions. Hard and strong-cost text/card occupancy and
platform safe areas remain hard exclusions.

A majority vote over confident visible YuNet faces prefers the facing side;
unclear direction chooses the side with more horizontal space. A fixed eye-to-chin reading axis holds for the shot, and taller
blocks grow around it. Only cuts, face-center moves greater than 12% of the
frame, or an opposite-facing majority held for two consecutive captions release
the axis, at block boundaries.
With the `"steady"` shot hold (`face_side_shot_hold`, Caret) only a cut releases the
position: a face that moves or turns does not, and the shot's first visible
face anchors blocks spoken before it appears or while it is hidden. A shot that
one side holds uses it throughout. Blocks beside the face share one top edge for
the shot. Otherwise each block may take either side or the lower line, and the
shot's choice covers the fewest conflicts, then takes a move only for at least
`STEADY_MOVE_WORTH` (3) more blocks beside the face (`_steady_shot`). The lower
line is one top edge for the whole video, set so its tallest block ends at 88%
of the height (`STEADY_LOWER_BOTTOM`), so first rows never shift with row count
or descenders. A block leaves it only for a face or for text that must never be
covered (hard occupancy); faint text does not move it, since a small dodge reads
as shivering (`_steady_lower`). A block over faint text, or with no clear edge,
stays on the line, marked degraded.
A block never moves during its display. Complete blocks fit before placement,
retaining at least 55% of authored role scale (Redline instead keeps its
[ordinary-word floor](TEMPLATES.md#redline-production-typography-placement-and-focus)) and a nominal minimum of 4.5% of
frame height (rounded up to pixels). If the side cannot fit at that size,
that block uses a verified lower-center position, while other blocks that fit stay
beside the face (each block is fitted on its own when a neighbour does not fit).
The fallback is also face/text-safe and inside the platform bounds. When a
readable safe fit is impossible, export through the same stable lower-center
fallback and record the constraint conflict as degraded.
Historical sealed CreativePlans replay their approved geometry unchanged.

Glow script in landscape uses the fixed-composition face-side planner (as Sara
and Redline) with a two-row wrap when one line does not fit, else the
frame-centred reading line. In portrait it uses the reading-line planner
(`plan_reading_line`) in face-column mode (`face_column`): the line is centred
on the one verified face in most of the block's frames (held until that face
moves 6% of the width) and may overlay it, so only occupancy conflicts move
it; without one verified face it stays frame-centred.

The floor is shared by fitted Redline/script type and the fixed-composition
face-side planner. Landscape template adapters reject smaller side compositions
and keep their original below/centre reading line. They do not accept a tiny
side fit merely because its measured rectangle fits. Existing authored sizing
on those fallback lines is retained.

Burned-in subtitles and overlay lettering are production occupancy evidence.
The shared vision sampling pass reads luma up to a 960px long side while it
samples each frame, separate from the 160px subject/clutter maps, and keeps only
the glyph blocks it finds (`text_blocks`). OpenCV groups contrasting, baseline-aligned
glyphs (including joined thin letters) and tracks their geometry through changing
words. Persistent strong groups become forbidden; ambiguous or person-attached
groups remain costly. Both are exclusions for Redline and Sara's face-side and
reading-line planners. The same occupancy contract applies to other reading-line
templates, including Pastor. No OCR, additional
model or second video decode is required.

Exclusions reserve the observed rectangle envelope with glyph-height clearance,
use neighboring sample midpoints for their display intervals, and stop at cuts
or disappearance. A single observation creates no exclusion. Detection is
geometry-based: short, low-contrast or stylized text can be missed, and repetitive
scene detail can still resemble lettering. If no face/text-safe position fits,
the existing planner records a degraded fallback rather than claiming safety.

### Focus placement

With `focus_placement` (`plan_reading_line(focus=True)`,
`PlacementPlanner.focus_starts`; founder 2026-10-31: follow where the viewer
looks, not a fixed corner), each shot's start is chosen beside its subject
instead of the template's fixed anchor:

- Subject: BiRefNet (`_1_understanding/subject_saliency.py`, the local
  `assets/models/BiRefNet-matting` weights) segments three analysed frames per
  shot plus the frame nearest each caption's middle, then releases the GPU.
  It finds drawn characters and the objects they use (beds, tables, clocks)
  while leaving walls and floors out, which the person and foreground
  detectors cannot do for illustrations. Confident faces and detected people,
  foreground or products also count. Without the weights the run warns and
  uses the detectors only (`focus_subjects` diagnostics).
- Start: on a 2% grid, the shot's largest block may cover at most 2% subject
  cells (subject widened by 1.5% of the width), scored for every block over
  its own display (the worst counts, since a caption group can straddle a
  cut). Among clear starts the centre nearest the focus centre wins (faces
  weigh most), with a pull toward the previous shot's start; the previous
  start stays while it is clear and at most .12 diagonals farther from the
  focus.
- Narrower wraps: a shot whose authored composition has no clear start takes
  the grammar's first narrower re-wrap that has one
  (`template_adaptation.narrower_compositions`; Ezra's 40%, 34% and 28% small-line
  wraps, sizes unchanged; landscape only, since in portrait they stack one word
  per line), else the least-covering option.
- Diffuse or missing evidence keeps the previous start. Conflicts, the shot
  hold and the same-start rules below then apply as usual.

Known limit: a frame filled by subjects (a crowd across the width) has no
clear start for Ezra's large blocks even at the narrowest wrap; the
least-covering start is used. The start moves at cuts as the subject does.

### Held reading line

With `hold_position_per_shot` (`plan_reading_line(lock_shot=True)`) the
template's anchored edge (Ezra's top-left start, Pastor's top) is held for the
shot and released only at a cut or a verified conflict at the held position.
With `hold_position_across_cuts` (Pastor) cuts no longer release it: the first
block's position is the home for the whole video, a conflicting block takes
its own position for that block only, and the next block returns home.
Further rules (founder 2026-10-31: no layout shift between captions):

- One home line per video: when a block near the anchor is too tall to reach
  it above the bottom bound, the whole line rises once, by at most
  `READING_LINE_SAME_START` (5% of height), so every such block shares one
  start. A taller block rises alone.
- A block whose start would land within 5% of the previous block's keeps the
  previous start when that is clear, also across a cut.
- When every position conflicts, a block keeps the previous start unless that
  adds hard occupancy or face cover (`<conflict>-least-bad:held`), rather than
  jumping between conflicted positions.
- `reading_line_bottom_inset` (.10 for both) matches the final 90% visual
  bottom safety pass, and the planner keeps each block's measured ink below its
  box above it, so that pass never nudges a held block afterwards.
- The post-placement shot hold (`hold_shot_placements`) keeps a left-pinned
  line's top-left corner (`reading_line_left`); centred lines keep Pastor's
  rule (top edge, or bottom edge below the frame centre).
- Face area decides between two spots that both touch a face
  (`FACE_COVER_TOLERANCE`, 2% of the face box). On every shot-held line the
  reading line keeps the previous start only when it
  covers no more than the alternative. With a home across cuts (Pastor) the
  hold keeps the home by the same test; Ezra's per-shot hold keeps the contact
  rule.
- With a home across cuts, consecutive blocks of a shot that left home for the
  lower band share one of their own bottom edges
  (`PlacementPlanner._share_lower_line`) when every one of them stays in the
  safe area and gains no face area, face contact or source-text conflict. Home
  and beside-face blocks never move for it.
- A caption may run a few frames past a cut. The hold keeps its spot when every
  check passes before the cut and, for a tail of at most
  `HOLD_BRIEF_CUT_TAIL_SECONDS` (.35 s), only the next shot's face clearance
  margin is touched, never a face box (`shot-held:brief-cut-tail`). Otherwise
  those frames would move the caption for its whole display, inside the shot it
  is read in.
- Per shot, a block still spoken past a cut (so shown in the next shot) gives
  that shot its spot: the next blocks keep it while it is fully clear
  (`shot-held:spoken-across-cut`), and otherwise take their own placement,
  never a degraded hold. A silent tail is not shown past a cut: it is trimmed
  at the cut frame's exact decoded time, so the new shot's first frame never
  carries the old text. Speech ending less than one frame past a cut counts
  as ended at it (aligned word ends are not more precise than that).

Sara uses the reading-line planner (`plan_reading_line`) with a template anchor:
its text box (inside the measured effect padding) has its top edge at 62% of
frame height, centered. Blocks move only for verified conflicts (confident
faces, hard/strong-cost occupancy, safe areas), by the smallest vertical shift,
and return after two clear blocks. This is Sara Classic
(`--face-side-policy classic`, or a competing manual,
behind-subject, CreativePlan replay or Normal route).
Automatic creative Sara defaults to the shared face-side planner: the same YuNet
face tracking, facing-side selection, lip axis and permitted reset rules as
Redline. It moves
Sara's complete unchanged composition; no Redline typography fitter runs.
One tracking epoch reserves the largest measured Sara block.
The held face's envelope defines its inner edge. Other faces keep their
hard exclusions; they do not push that edge beyond the farthest person.
Face selection remains Redline's dominant initial face, without active-speaker attribution.
If any block has no reliable face or cannot fit beside it, the epoch holds bottom-center-safe
only for the blocks that cannot fit: blocks that fit alone stay beside the face
(speaker first, then fallback). Occupancy-conflicted
fallbacks are labeled degraded; a composition too large for safe fallback, or a
placement error, holds one degraded lower-center axis without resizing.
Sara revision 3 may re-wrap an epoch's rows narrower (never smaller type)
before this planner runs; `fixed_face_side_epochs`/`fixed_face_side_fits`
share the exact epoch and fit test with `plan_fixed_face_side`. Sara epochs try the
facing then the opposite pocket, treat two-person shots (a second face at
least half the largest face's height, `TWO_PERSON_FACE_RATIO`) and other
multi-face blocks without decisive lip-motion evidence as speaker-ambiguous,
and verify every lower-center axis
(`fixed_face_side_fallback`). When no shared axis verifies,
`fixed_face_side_runs` places blocks individually on vertical lines that keep
consecutive blocks together; a block with no verified line is degraded and
names its conflict. Sara's bounded holds are respected. Classic and Redline's
existing routes remain unchanged. For Sara Classic, card evidence that
spans the full width, runs off the top or bottom edge and is at least 15% of
the frame tall is treated as a background plane (desk, floor), not an overlay,
for this planner only. A block taller than the space to the platform safe area
is clamped upward on the same axis.

Other templates retain their candidate vocabulary and analysis behavior.
Layer 3 owns placement; Layer 4 owns measured text fitting and wrapping.

`placement/placement.py` and `podcast_placement.py` own default and active
speaker/stability policies. Podcast content uses the common pipeline without a
separate renderer. Layer 1 occupancy supplies independent evidence.

One continuously visible block owns one base anchor/X/Y across its display
segment. Word opacity/scale/reveal cannot move that base. Preserve position through
cuts during speech; `_4_layout/temporal.py` trims silent post-speech hold at cuts.
Approved placement and cut decisions are sealed into CreativePlan.

