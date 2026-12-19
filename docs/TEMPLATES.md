# Current caption templates

NORMAL is a product mode. CREATIVE offers sixteen manual templates: fourteen final designs (Redline, Sara, Ezra, Glow Script, Pastor, Overdrive, Billboard, Skyline, Horizon, Swatch, Caret, Spotlight, Hush, Blaze) and two drafts (Eclipse, Luxe). Billboard has two looks (one-word, classic).
The Milo draft was retired on 2026-11-02; its saved plans still replay. Auto Designer is not implemented. Classification supplies context, not manual design selection.
The public renderer-generation selector has been removed.

Manual templates use their own deterministic keyword/emphasis rules; no
language model designs captions. See
[template emphasis and colour](ARCHITECTURE.md#template-emphasis-and-colour).

| ID | Grammar | Status |
|---|---|---|
| `normal-subtitle` | Restrained body typography in bundled Inter SemiBold at fixed phone-readable sizes (5% portrait / 6.7% landscape, version 2); conventional safe placement | Stable: conventional Normal mode |
| `redline_kinetic` | Subject-aware placement, kinetic support/hero treatment and red accent | Final: revision 10 (2026-11-25) sets a size floor for ordinary words and smaller highlights, review pending, on revision 9 (2026-11-14: character colours only) and revision 8 accepted (2026-10-20) |
| `sara` | tscaps Sara recreation: IM Fell English with character/scene accents, crisp drop shadow, balanced rows, per-word fade | Final: background-first accent order with readable fallback (2026-11-20) on revision 6 (2026-11-29: 1.25x text, two rows in landscape, brighter gold, no lone ordinary word on a row), revision 5 adding accent color variety (2026-11-09) to revision 4's color attribution and portrait person rescue, accepted (2026-10-29) on hotel tour, Spirited Away, ASUS, solo podcast and dying-father clips |
| `ezra` | tscaps Ezra recreation: left-aligned Fraunces lines around one isolated big Fraunces word (one font family); landscape face-side composition | Final: revision 4 (2026-11-25) keeps a held start only when it covers no more face, review pending, on revision 3, founder readability recommendations addressed and accepted (2026-10-20) |
| `glow_script` | VEED glow + script word recreation: white Inter Bold line with black halo bloom and legible Dancing Script Bold hero word | Final: revision 2 Dancing Script typography accepted and finalized; revision 3 holds one position per shot and moves off source lettering (2026-11-26); revision 4 keeps portrait body text full size beside a wide script word (2026-11-27) |
| `pastor` | Passion One Black headlines on about one block in three, in the character/scene accent with yellow fallback, over white support; spoken-onset fades | Final: revision 9 (2026-11-29) makes the support words 1.25x larger, keeps every headline at least 1.3x its support without dropping highlights and wraps support before shrinking it; revision 8 (2026-11-25) steadies lower captions, keeps them off faces and stops headlines flashing; revision 7 sets headlines in Passion One Black (OFL) in place of the unlicensed Gill Sans (2026-11-13) on revision 6, which keeps one home position across cuts (founder 2026-11-11) on revision 5 (2026-10-30) with Sara's character/scene accents (2026-10-31) |
| `overdrive` | Motorbike POV edit recreation: one Druk Wide capital word at a time, difference-blended with no shadow, hard cuts; intense words fill the frame in translucent red Anton capitals | Final: revision 2 (founder and Rahul 2026-11-28) makes words 1.5x, keeps silver for the whole video unless it fails on most words (then translucent white throughout) and makes every giant word red, on revision 1 (2026-11-03; Druk Wide license pending), accepted after review on four new clips (2026-11-04); revision 3 (2026-12-05) exports on the source frame rate (no repeated frames on 23.98 sources) |
| `billboard` | VEED lime card recreation: every caption on one-word lime cards behind the speaker, shown with no wipe, placed opposite them with one lane and size per shot, no subtitle line. Look `classic`: the original one- or two-word head-anchored cards, also shown with no wipe | Final: revision 4 one word per card, no wipe (founder review 2026-11-11), on revision 3's person-aware placement; revision 5 (2026-11-15) removes the wipe from `classic` too; revision 6 (founder review 2026-11-17) holds lane and size per shot instead of per block; revision 7 (2026-11-30) starts portrait cards near the top when the head leaves no room above it; `classic` was the Billboard Classic draft template until 2026-11-12; revision 8 (2026-12-05) exports on the source frame rate (no repeated frames on 23.98 sources) |
| `skyline` | VEED lime words recreation: each block's last word(s) in huge lime capitals behind the speaker, rising out from behind their head, under small white handwritten lead-in words; no card | Final for action/B-roll footage (founder, 2026-11-05); revision 3 makes the big words much bigger (founder 2026-11-11); revision 4 (2026-11-30) takes bigger glowing white lead-ins and, in portrait, Billboard's placement above the head; not yet fit for clips with on-screen slides or graphics, which its words can cover; revision 5 (2026-12-05) exports on the source frame rate (no repeated frames on 23.98 sources); revision 6 (2026-12-14) places portrait words by the speaker instead of always near the top |
| `horizon` | VEED pale-yellow serif recreation: each group's first word or two in big Gloock hanging from the picture's top edge (into the letterbox bar above it) behind the people in the shot, the rest in small Gloock centred under the picture (on full-frame portrait, revision 2: with a face, big words fitted above the head and the small line just below the chin) | Final (Rahul's lineup, 2026-11-06); revision 2 (2026-11-29) keeps full-frame portrait captions in one place; revision 3 (2026-12-05) exports on the source frame rate (no repeated frames on 23.98 sources); revision 4 (2026-12-14) places full-frame portrait words by the speaker instead of always at the top |
| `swatch` | Original design: ransom-note letters, each cut from a different magazine (mixed faces, cases and paper scraps), centred rows beside the face | Final: revision 3 (founder 2026-11-28) keeps only the magazine look, makes landscape letters 1.5x, brings rows closer and spaces letters slightly, on revision 2 ransom-note letters (founder 2026-11-11; Rahul picked the "magazine" mockup) |
| `caret` | VEED typing recreation: Bricolage Grotesque at 6.25% portrait / 10.05% landscape, placed beside the face like Sara, typing on letter by letter with no bar (revision 2), word weights alternating | Final (Rahul, 2026-11-10); revision 2 removes VEED's moving bar (founder 2026-11-11: too distracting); revision 3 (2026-11-29) takes Sara's brighter fallback gold and larger text |
| `spotlight` | Karaoke pill: up to three Montserrat ExtraBold capitals beside the speaker's face, the whole block shown with a pill behind the spoken word, in the speaker's or shot's colour (violet fallback) | Final (Rahul, 2026-11-14); revision 2 (2026-11-15) wraps rows inside the portrait inset and raises landscape text; revision 3 (2026-11-26) holds one position per shot and colours the pill; revision 4 (2026-11-29) makes the text 1.25x larger |
| `eclipse` | Fan-edit recreation: small white condensed capitals low on the frame; only short phrases become huge white capitals across the speaker's forehead, words grey until spoken | Draft: founder review against the reference pending; revision 2 (2026-12-05) exports on the source frame rate (no repeated frames on 23.98 sources) |
| `blaze` | Creator-academy promo recreation: a two-place poster per sentence: the first big red League Spartan Black word in capitals behind the speaker's head, the rest lower case stacked over the chest, white League Spartan ExtraBold small words overlapping them; red screens the inverted footage (pink over dark, red over bright); words spring in blurred and tilted, then float and sway together, posters cut out whole | Final: approved by the founder (2026-12-05) at revision 2, which removed the off-on-off blink and exports on the source frame rate |
| `hush` | Podcast-edit recreation: groups of up to two quiet lowercase Figtree words in a wide white haze that flashes as each word appears, left-aligned beside the speaker and built word by word; Damion script accents on clause endings and key words | Final: recommended by the founder (2026-12-01); revision 2 (2026-12-02) lets a few wide groups shrink instead of moving a whole shot below the face; revision 3 (2026-12-16) puts a soft dark halo behind words on bright footage |
| `luxe` | Real-estate promo recreation: every word its own block; picked phrases become lock-ups (small white Helvetica Now ExtraBold words over one big word, gold or magenta recoloured pixel by pixel by the footage behind, slanted ones in Black Italic, white when stacked under another), building word by word as spoken, each word sliding in from the left and smearing out to the right, behind the person for the opener and in far shots; the rest are talk words, one at a time in white Inter Medium Italic, sized and placed by the face; the footage gets whip blurs and flashes on its cuts | Draft: revision 1 (2026-12-10), Rahul's review pending |

Status vocabulary: **stable** describes the established conventional mode;
**conditional** requires the stated review or content constraints; **draft** is
selectable but outside the decided product set and may change freely; **unstable**
has known unresolved behavior failures. These labels do not certify every input.

`style/template_registry.py` owns identity, revisions, product labels,
placement vocabulary, composition and motion. `MANUAL_TEMPLATE_IDS` is the one
list the CLI offers, split by status into `FINAL_TEMPLATE_IDS` and
`DRAFT_TEMPLATE_IDS`.
`CLI_ONLY_TEMPLATE_IDS` holds experiments reachable only through `--caption-style-preset` (currently empty).
Landscape face-side templates are placed by
the grammar planner `template_adaptation.landscape_face_side_planner` returns,
and every face-side placement then passes the shared readable-type floor
(`resolved_caption_fit.below_readable_floor`, 4.5% of frame height) or keeps
its reading line. `style/caption_style_presets.py` supplies font/style
primitives. `style/template_adaptation.py` applies bounded emphasis and grammar;
specialized treatment modules own measured group planning. The compiler records
the selected identity/revision in CreativePlan.

Status is documentation, not runtime behavior.

## Reusable template settings

Each behavior is implemented once and switched on per template in its
`CaptionTemplateSpec` (`style/template_registry.py`), its `CaptionStylePreset`
(`style/caption_style_presets.py`) or, for templates with a `background_card`,
its `BackgroundCardStyle` (`style/keyword_card_treatments.py`). No runtime code checks a template's name, so
giving another template a behavior means setting the field. For example, Pastor
took Sara's colors by setting `scene_accent=True, character_colors=True`.

| Concern | Setting | Owner module | Used by |
|---|---|---|---|
| Character/scene accent color | `scene_accent`, `character_colors`, `scene_accent_band`, `scene_accent_variety` (Sara, Caret), `scene_accent_shot_colors` (off for Redline) | `palette/scene_accent.py`, `palette/character_colors.py` | Sara, Pastor, Redline, Spotlight, Caret (scene colours only) |
| Accent by spoken stress | `acoustic_phrase_stress` | `semantics/acoustic_phrase_stress.py` | Redline, Pastor |
| Face-side placement | `face_side_placement`, `portrait_person_rescue`, `face_side_shot_hold` | `placement/placement.py` ([placement settings](PLACEMENT.md#template-placement-settings)) | Redline, Sara, Swatch, Caret, Spotlight (rescue also Glow Script, Hush; shot hold: Caret, Spotlight, Glow Script, Hush) |
| Reading line | `reading_line_placement`, `reading_line_anchor`, `reading_line_pinned` (Overdrive, Luxe), `hold_position_per_shot`, `hold_position_across_cuts`, `reading_line_bottom_inset`, `focus_placement`, `person_head_avoidance`, `portrait_full_safe_width` | `placement/placement.py`, `style/template_adaptation.py` | Sara Classic, Spotlight Classic, Ezra, Glow Script, Pastor, Hush (fallback), Overdrive, behind-the-person templates (Billboard, Skyline, Horizon, Eclipse, Blaze, Luxe) |
| Grammar composition beside the speaker | `landscape_face_side`, `portrait_face_side` | `style/template_adaptation.py` | Ezra, Glow Script, Pastor, Hush (portrait too: Glow Script, Hush) |
| Behind-subject | `behind_subject_hero_only` | `placement/occlusion_policy.py` | Redline |
| Final fit keeps authored word sizes | `sealed_word_sizes` | `planning/creative_plan_compiler.py` | Ezra, Pastor |
| Bright-background shadow | `bright_backdrop_shadow` | `style/readability.py` | Sara, Ezra, Glow Script, Pastor, Caret, Spotlight |
| Bright-background soft halo | `bright_backdrop_halo` | `style/readability.py` | Hush, Luxe |
| Readability device | preset `large_display`, `no_edge_stroke`, `authored_readability` | `style/visual_style_plan.py` | Redline/Pastor; Sara/Overdrive/Swatch/Luxe; Sara/Glow Script/Ezra/Overdrive/Swatch/Hush/Luxe |
| Keyframe motion | `keyframe_motion`, `mirror_entrance_beside_face` | `motion/keyframe_motion.py` | Ezra, Pastor (mirrored: Ezra; `ezra_entrance` fades in place, so the mirror has no travel to flip) |
| Cut-out letters | `StyleConfig.cutout_letters` (`CutoutLetters`: faces, papers, tilt, sizes) | `_5_render/renderer.py` | Swatch |
| Title Case, centred rows | preset `title_case`; composition `center_rows` | `typography/display_text.py`, `_4_layout/caption_geometry.py` | Swatch |
| Tape glyphs, grained tags | preset `glyph_tape`, `decoration_grain` | `_5_render/renderer.py` | No current template (Swatch revision 1's sealed plans) |
| Text grammar (one per template) | `kinetic_grammar`, `stressed_headline_grammar`, `isolated_word_grammar`, `script_word_grammar`, `hush_grammar`, `balanced_row_width_ratio`, `background_card` | `style/*_treatments.py` | Redline, Pastor, Ezra, Glow Script, Hush; balanced rows: Sara, Swatch, Caret, Spotlight; background cards: Billboard, Skyline, Horizon, Eclipse, Overdrive, Blaze, Luxe |
| Letter-by-letter typing, pill behind the spoken word | `typing_reveal`, `karaoke_pill` | `style/typing_reveal.py`, `style/karaoke_pill.py` | Caret; Spotlight |
| Person matte behind big type | card `behind`, `matte_backend` | `_1_understanding/person_matte.py`, `_5_render/compositor.py` | Billboard, Skyline, Horizon, Eclipse, Blaze, Luxe |
| Text colour read from the footage, per pixel | card `footage_tint`, `footage_lift`; spec `text_blend_mode="difference"` | `_5_render/compositor.py` (`_tint_by_footage`, `_lift_by_footage`, difference blend) | Tint: Blaze, Luxe (gold); lift: Luxe (magenta); difference: Overdrive |
| Edits to the footage on its cuts | card `footage` (`FootageMotion`) | planned by `motion/footage_moves.py`, executed by `_5_render/footage_edit.py` | Luxe (whip blurs, flashes) |
| No fade in from black | card `opening_fade=False` | `pipeline.py` (`_apply_keyword_cards`) | Blaze, Luxe |
| Music-stretched words shortened | `trim_stretched_onsets` | `style/template_adaptation.py` | Overdrive, Luxe |
| Segmentation at splits and cuts | `min_split_part_words`, `min_split_part_seconds` (with `max_block_words`), `min_cut_group_seconds` | `_2_speech/caption_chunker.py`, `_2_speech/chunking_rules.py` | Hush (two-word groups; splits at every shot cut) |

A text grammar defines a template's look. Placement, color and readability
settings combine freely with any grammar.

**Bright-background shadow.** Sara, Glow Script, Ezra, Pastor, Caret and Spotlight keep their
authored look except where a caption block sits on bright pixels (median
gray-map luma under its words of 140 or more in any sampled frame, such as a
whiteboard). That whole block then gets a black centred glow, a tight dark core
around each glyph and a full-strength drop shadow
(`CaptionTemplateSpec.bright_backdrop_shadow`,
`readability.apply_bright_backdrop_shadow`), sealed in the `backdrop_shadow`
safety record. Redline already separates from bright frames with its heavy
shadow.

**Bright-background soft halo.** Hush and Luxe are plain white type whose looks
have no dark edge, so white words on a cream drawing or a bright window sat at
1.1-1.5:1. There (the same 140 luma, judged on the light words alone) they take
one soft black halo instead: no offset, blurred by 0.12 em, at 90%, which brings
the footage right beside the letters to 2.4-3.6:1 without a visible outline
(`CaptionTemplateSpec.bright_backdrop_halo`, `readability.apply_bright_backdrop_halo`,
Rahul 2026-12-16). It is decided once per phrase (states that share a word, so a
line or lock-up that builds up word by word never changes halfway) after every
word has its final place, and recorded under the same `backdrop_shadow` key. In
a shot, the phrases between two such take it too when a quarter of their ground
is at least 100 luma, so it does not come and go word by word over one shirt.
Hush's white glow and flash, which would wash the halo out, are off in those
phrases. In Luxe's lock-ups the halo lies under all the words
(`WordTransform.glow_under`), so the gold and magenta keep their colours;
coloured words take none, nor does dark text a user picked. Everything else
keeps its plain look.

## User overrides

Users can change a template's look with five optional controls
(`CaptionOverrides`, owner `style/caption_overrides.py`), and nothing that
moves text (founder 2026-11-11: font and colours only). The set is the common
ground of VEED (font, outline, active-word colour, with the highlighted word
styled separately), Captions (text colour, emphasis colour, stroke) and
Submagic (primary and highlight colours):

| Control | CLI | Meaning |
|---|---|---|
| `font` | `--override-font` | Face of ordinary words |
| `highlight_font` | `--override-highlight-font` | Face of the template's highlighted words |
| `text_color` | `--override-text-color` | Colour of ordinary words |
| `highlight_color` | `--override-highlight-color` | Colour of highlighted words |
| `border_color` | `--override-border-color` | An outline of this colour around every word |

A control left empty keeps the template's own choice, and with no overrides a
template renders exactly as before. Fonts are ids from `OVERRIDE_FONTS`:
18 bundled, commercially licensed faces legible at caption sizes (`inter`,
`montserrat`, `outfit`, `league-spartan`, `bricolage`, `space-grotesk`,
`anton`, `barlow-condensed`, `bangers`, `lilita-one`, `fraunces`, `dm-serif`,
`playfair`, `gloock`, `im-fell`, `dancing-script`, `permanent-marker`,
`kalam`). Colours are `#RRGGBB`.

Each template family honours what fits its design; asking for anything else
fails before model work with `ValueError` naming what the template allows:

| Template | Font | Highlight font | Text colour | Highlight colour | Border |
|---|---|---|---|---|---|
| Redline, Ezra, Glow Script, Pastor, Hush | Ordinary words (Hush: caps runs too) | Highlighted words (Redline's stressed word, Ezra's big word, Glow Script's script word, Pastor's headline, Hush's script accent) | Ordinary words | Highlighted words | Outline |
| Sara, Caret, Normal | Every word (Caret: both of its alternating weights) | No: they highlight by colour only | Ordinary words | Highlighted words (Caret: its accent word) | Outline |
| Spotlight | Every word | No: it highlights with its pill | Words off the pill (the spoken word keeps white) | The pill behind the spoken word | Outline |
| Billboard (both looks) | Card text | No | Card text | The card | No |
| Skyline, Horizon, Blaze | Small lead-in words | Big words | Small words | Big words | No |
| Luxe | Talk words and lock-ups' small words | Lock-ups' big words | Talk words and small words | Big words (a flat colour in place of the gold and magenta, not recoloured by the footage; a stacked lock-up keeps white) | No |
| Eclipse | Caption line | Punch-line words | No: keeps its grey-until-spoken reveal | Punch-line words | No |
| Overdrive | Ordinary words | Giant words | No: words blend by difference with the footage | No | No |
| Swatch | No | No | No | No | No |

How they apply:

- Fonts replace the template's faces before layout (on its preset, its card
  style or Caret's typing), so text is measured in the face it is drawn in.
  A selection carries the overrides with its look
  (`TemplateSelection.overrides`), and the sealed plan records them.
- Caption-line colours recolour the final words before contrast approval, so
  shadows and edges adapt to the chosen colours (`recolor_states`). A word is
  highlighted when the template coloured it differently from its ordinary text
  (Redline's red, Sara's character and scene colours, Pastor's headlines,
  Caret's alternate words), drew it in its own highlight face (Glow Script's
  script word, Ezra's big word) or drew it larger. A highlight colour replaces
  Sara's and Pastor's per-character and scene accents with one colour.
- The border is an outline 0.06 of the font size wide (at least 2 px), set on
  the resolved style before layout (`apply_border`).
- Card families take their fonts and colours on the card style.

## Template development strategy

New templates are not invented designs. Each recreates one proven commercial
caption template (for example from Submagic, Captiks, OpusClip or VEED) with high
fidelity: font family/weight/proportions, hierarchy and line arrangement, palette
and keyword highlighting, spacing, position and alignment, entrance/reveal/exit
timing and easing, word grouping and rhythm, and outlines/shadows/backgrounds.
The reference is not reinterpreted or mixed with other styles.

Magic Hour adapts only the engineering needed to run it on real content: ASR
timing and alignment, caption chunking, text measurement and fitting,
resolution/aspect handling, playable export, platform safe areas, deterministic
CreativePlans/replay, and necessary readability/collision safeguards. Smart
placement stays available but does not override the reference's composition.

Workflow per template: (A) research actual reference footage, screenshots,
exports and documentation, never properties from memory; (B) reverse-engineer it
frame by frame, separating observed behavior from assumptions; (C) implement it
as a separate versioned template on existing infrastructure; (D) render matched
windows and compare against the reference at the same timestamps for design,
animation, timing, readability and playback, correcting differences rather than
redesigning.

Explicit templates suppress category-driven design replacement. Layout still enforces containment and
platform margins; local contrast protection still applies. Word animation cannot
move the block's base anchor during its display interval.

All manual templates resolve a minimum horizontal design inset of 8%
of frame width before phrase fitting, measured composition and placement. Stronger
portrait (15%), platform and explicit user margins win. Final geometry approval
contains glyph ink, readability support and decorations within this reduced
canvas. The resolved pixel inset is saved in CreativePlan; historical finalized
plans replay their original margins instead of adopting new defaults.

```powershell
python -m magic_hour_subtitles input.mp4 -o creative.mp4 --subtitle-mode creative --caption-style-preset sara
python -m magic_hour_subtitles input.mp4 -o normal.mp4 --subtitle-mode normal
```

The active catalog is exactly the IDs above. Retired aliases such as
`podcast-short-clean` and `tech-premium`, and the retired templates
`inline_accent`, `serif_rail`, `stacked_condensed`, `handwritten_hero`,
`monochrome_microtype` and `redline_keyframe_motion`, no longer select designs. The CLI rejects
unavailable IDs; programmatic unknown-ID selection records a deterministic fallback
to `normal-subtitle`. Approved plans replay resolved decisions independently of
the catalog. Do not remap serialized legacy style values to current designs:
their appearance can differ.

## Adding a template

Reuse before you build: most behavior is a [reusable setting](#reusable-template-settings),
so a new template is usually a preset plus a spec. In order:

1. **Fonts.** Add each new family under `assets/fonts/` with its license
   ([FONT_LIBRARY.md](FONT_LIBRARY.md)). A README marked `LICENSE STATUS: PENDING`
   keeps the family out of built packages.
2. **Style preset.** Add a `CaptionStylePresetName` member and its
   `CAPTION_STYLE_PRESETS` entry in `style/caption_style_presets.py`, then
   extend the preset snapshot in `tests/test_caption_style_presets.py`.
3. **Spec.** Add `TEMPLATE_CATALOG["<id>"] = CaptionTemplateSpec(...)` in
   `style/template_registry.py`, turning on existing settings. Use at most one
   text grammar.
4. **Status.** Add the id to exactly one of `FINAL_TEMPLATE_IDS`,
   `DRAFT_TEMPLATE_IDS` or `CLI_ONLY_TEMPLATE_IDS`. `MANUAL_TEMPLATE_IDS` and
   the CLI choices follow from these lists.
5. **Looks (optional).** A variation of the same design is a look, not
   another template: list `variants=(("name", TemplateLook(preset)), ...)` on
   the spec, the default first. A look can swap the style preset, the card
   style (`TemplateLook(preset, background_card=...)`) or both. Billboard is
   the example.
6. **New text grammar (only if none fits).** Add `style/<grammar>_treatments.py`,
   a setting on `CaptionTemplateSpec`, and its branches in
   `style/template_adaptation.py`.
7. **Keyframe motion (optional).** Add a preset to `MOTION_PRESETS` in
   `motion/keyframe_motion.py` and name it in `keyframe_motion`.
8. **Showcase clip.** Map the id to an `assets/inputs/` clip in
   `scripts/showcase/run_founder_showcase.py`.
9. **Docs.** Add a catalog row above and a section for the template, and extend
   the reusable-settings and override tables here, the
   [placement table](PLACEMENT.md#template-placement-settings) and the README
   gallery and controls tables.
10. **Verify.** Add `tests/test_<id>.py`, then run
   `python -m pytest -q tests/test_template_registry.py` (its
   `test_every_template_is_fully_wired` names any missing step), the
   template smoke (`python -m scripts.diagnostics.template_smoke`, which covers
   every catalog template automatically) and the full suite. Then render it
   for real on a GPU machine:
   `python -m scripts.diagnostics.verify_worker_renders --video clip.mp4 --template <id>`
   renders the template, each look and every control it allows through the
   JSON API.

Nothing else needs editing. These follow from the spec and the status lists:

| Follows automatically | From |
|---|---|
| CLI `--caption-style-preset` choices and `--template-variant` checking | `TEMPLATE_CATALOG`, `variants` |
| JSON API catalog entry (`looks`, `controls`, `needs_person_matte`, `available`) and request validation | `api.template_catalog`, `api.parse_request` |
| Which user controls the template honours | `caption_overrides.supported_overrides`, from the spec's text grammar and card style ([user overrides](#user-overrides)) |
| Models and fonts the worker check requires for it | `provisioning.check`, from the spec |
| Sealed plan and replay | the plan stores the resolved style, so replay never looks the template up |

## Redline production typography, placement and focus

Redline places captions beside the speaker on the side they face, at lip
level (a speech-bubble feel), held for the shot, in the cinematic style of the reference
(`assets/inputs/f1_cinematic_editorial_reference.mp4`): short 1-4 word groups,
rare red landing words, clean type with a soft shadow and no outline. Historical sealed plans retain their approved appearance.
Reproduce current windows with `scripts/benchmark/evaluate_template_windows.py`.

**Typography.** Genuine bundled Helvetica Now Display ExtraBold (800) for every
word; support/key contrast comes from size and white/red color, not font
substitution, synthetic bold or stretching. The landing words take Sara's
character accent (`scene_accent`, `character_colors`; founder
2026-10-31: Hulk's words green), with red `#FD060A` as the fallback; support
stays white. Revision 9 turns shot colours off (`scene_accent_shot_colors=False`):
the founder read orange shot accents next to red fallbacks on the Hulk clip as
a bug (2026-11-11), so every accent is now red or its speaker's colour. A speaker hue within 25
degrees of the red keeps the red (`AUTHORED_FAMILY_DEGREES`): a red cape graded
crimson rendered hot pink and red-orange clothing coral, three near-reds on one
film clip (2026-11-25). Redline uses a vivid speaker tone or the red, never a
pale tint, and its accents are not re-checked under the words after layout.
Character colors also label voices and split blocks at speaker
turns. Base size is 1.45x the profile size. Accent/hero relative scales 1.7/2.0
(an accent that is its whole caption 1.35), hero support .90, landscape
group-width cap 38%. Long support rows may regroup into at most three measured
rows before uniform shrinking. Ordinary words keep at least .86 of the base size
(`SUPPORT_FLOOR_SCALE`, 7.5% of height in landscape); a block that cannot keep
it in the 38% column widens in steps to at most 70%. The floor yields only when
even the widest fallback cannot hold it, and in tight portrait layouts it is not
yet met. As a landscape last resort, when the lower fallback would cover a face,
the block may sit beside the face with ordinary words at .75 of the base size
(6.5% of height, `LAST_RESORT_FLOOR_SCALE`, reason `redline:last-resort-size`).
The highlight stays at least 1.3x its support, which can also widen the column.
Every row is centered on the block's axis.

**Placement.** The existing `PlacementPlanner` uses confident YuNet faces
(`face_directions`, >= .7), with 2.5% short-side clearance; upper-person proxies
are ignored. A confident-direction majority over visible frames selects the
side, or horizontal space breaks an unclear direction. A face must appear in
at least half of a block's visible frames; one-off detections (laptop lids,
hands) do not anchor text. One lip-level reading axis (68% down the
margin-expanded face box) is held for the shot, with taller blocks growing
around it. Shot boundaries are detector cuts plus large gray-map changes
between analyzed frames (same-set interview cuts the histogram test misses),
and smaller changes that stand out at least 8x from the frames on either side
(two dark shots of one set).
A main-face move greater than 12% of the frame or a 1.25x size change
re-anchors the line without changing side; only a cut or a clear opposite
majority held for two consecutive captions changes the preferred side. Bodies and physical
objects are allowed beneath captions. Text/cards from hard or strong-cost
occupancy and platform safe areas remain hard exclusions.
The block hugs the face: its inner edge sits just past the face margin (rounded
away from the face), like a speech bubble, rather than centred in the free space.
A large red key word is reduced on its own first (100% down to 66% of its
authored size) before the block is refitted. If the block still cannot fit
beside the face (ordinary words at their size floor, the key word >=66% of its
authored scale and at least 1.3x its support, everything >=4.5% frame height),
the opposite pocket is tried before that block uses the shot's safe lower band.
Fitting and placement reuse the shared held-face envelope and per-block verifier;
an oversized neighbour does not force fitting captions below the face. A
fallback block is refitted for the band from its authored sizes rather than
keeping a size shrunk for the pocket, so a punch word
never lands below its support size. Each fallback records why in
its sealed reasons (`redline:side-rejected:` followed by `no-confident-face`,
`ambiguous-speaker` or `pocket-too-small`). No grid or additional object model is used. Unsatisfiable placement exports
through the held lower-center fallback and records the reason as degraded.
Revision 10 (`face_clear_recovery`): when that fallback would cover a face, the
block takes the clear spot nearest the speaker's lip line anywhere in the safe
frame, off-centre if needed (`redline:face-clear-fit`, placement reason
`face-clear-spot`). Order: ordinary words at their size floor with a re-wrap or
smaller highlight as needed, then in landscape .75 beside the face, then .75 in
a clear spot. On a 4-minute film clip (2026-11-25) face-covering placements went
from 17 to 9 of 156 (11 before revision 10); the 9 are close-ups where no
tested size had a clear spot.

**Portrait (2026-11-25).** The safe width is 70% of the frame (504 px at 720
wide). When a highlight cannot stay 1.3x its words there, the block first takes
the widest column, then three explicit rows, then a smaller highlight, down to
the size of its words (`redline:portrait-level-highlight`, told apart by
colour), instead of shrinking every word: on one product clip ordinary words
went from a 4.0% minimum to 5.3% of height. A single long word such as
"CONNOTATION?" is still limited by that width (about 4.6%). Kept by Rahul
(2026-11-25) with that limit.

**Revision 10 open limits (seven-clip check, 2026-11-25).** Landscape close-ups
with no clear spot still cover a face (8 of 156 on a film clip; none on four
other landscape clips). Raw
contrast of the red, or of a speaker color, against a similar backdrop can fall
under 2:1 (the shadow carries it), and one speaker color can take several
lightness steps across shots. Revision 10 awaits human review.

**Emphasis.** Redline highlights the strongest measured acoustic word in every
spoken phrase, even when the phrase spans multiple visual blocks. A phrase ends
at sentence punctuation or a gap of at least 600 ms. Duration per estimated
syllable contributes 35%, pitch 35%, and RMS 30%. Duration and pitch receive
more weight because full-mix RMS can be dominated by music. Linear trends in
RMS dBFS and pitch peak versus word position are removed independently in each
phrase before robust residual normalization. Pitch uses 40 ms autocorrelation
windows at 10 ms intervals, an 80% detrended 90th-percentile peak and 20%
within-word rise. Missing pitch contributes neutral evidence. An acoustic
candidate needs reliable audio and at least 120 ms total or 80 ms per estimated
syllable. Two measured words leave no residual level/peak contrast after a linear
fit; duration and within-word rise still distinguish them.

The acoustic score is primary. The last content word of a phrase gets a 0.02
lead (the default English nuclear accent); semantic score breaks exact ties.
Function words, pronouns, degree words (including "pretty") and honorifics
(including "Mam") need at least a 0.10 acoustic lead over the best eligible
content word. An all-function phrase still receives one highlight. Repeated
stems, global accent budgets and accent spacing do not remove selected beats.
If a whole phrase has no usable acoustic interval, its best semantic content
word receives the accent with `stress:unavailable` recorded. Direct planning
without audio uses that same fallback. Other templates retain their policy.
Words with CTC alignment confidence below 0.1 cannot receive either measured
or fallback accents. A phrase whose every word lacks acoustic support remains
unaccented; semantic meaning must not certify uncertain speech over music.
Redline acoustic highlights run by default.

Source-track RMS and pitch can include music and overlapping voices: this is not
vocal source separation. Incorrect ASR words or uncertain alignments also limit
what the measurements can establish. Review the actual frames/audio alongside
the phrase table; the score is a deterministic stress estimate, not human ground
truth. A simple vowel-group estimate adjusts duration for syllable count and
can be inaccurate for names and non-English speech.

Hero size, rarity (at most 10% of blocks) and six-second spacing remain bounded.
Hero strength follows retained acoustic content/contrast beats. The visual
compiler additionally applies the shared two-block content cadence, prioritizing
role/identity and passion subjects over generic stress and filling quiet gaps.
It may move a generic beat such as "this robot" onto "robot"; a standalone
contrast beat remains eligible. Newly selected semantic words receive normal
red accents, not the old word's acoustic hero score. The 0.1 CTC evidence guard
still applies to every added or retained accent. Word timestamps are unchanged,
and the selected color/geometry is sealed before replay.

**Segmentation.** The established greedy chunker runs unchanged. Redline adds
modals and clause-opening pronouns (`weak_boundary_words`) to the boundary
repair, so blocks do not end on "will", "can" or "you" when the next block
follows without a pause. After line fitting, a block that still ends on a
phrase-opening word (article, preposition, conjunction, "than", possessive) hands
it to the next block when that block still fits its rows and six-word budget
("your craving | for something you don't want"). Blocks are capped at four
words (`max_block_words`), split at the most natural break (pause,
punctuation; never after a phrase opener or inside a bound pair), and only when
both parts keep two words and stay on screen at least 0.45 s; otherwise the
block stays whole. An accent that ends its block and is spoken as a landing
(stress, a following pause or hero strength) becomes its own punch block when
both parts stay readable ("the power of | AMBITION"). Word objects and
timestamps never change and each word reveals at its own onset; no block is
lengthened, delayed or merged across a pause to meet a duration target.

**Readability.** Clean type: no outline, no optical glow and no backing panels;
the soft shadow separates text from the frame. Bounded shadow support is
resolved per block, so it never changes mid-caption. No Difference blending or color inversion.
Punctuation attached to an accented word takes that word's color ("COMMON."
is red through the period).

**Motion.** Support reveals use a 40ms opacity entrance;
power words use a 90ms eased scale pop from .96 to 1, without vertical motion.
Ordinary exports composite directly on their final frame clock, avoiding a
second FPS conversion that delayed captions on fractional-rate sources.
Reveal follows speech onset and source timestamps remain unchanged.

Resolved rows, fonts, colors, support, reveal and placement are sealed through
the normal CreativePlan path. Replay consumes approved execution and never
reruns this grammar or placement. No renderer primitive is added.

Validate structural work with template tests, save/load/replay, containment and
readability checks. `scripts/diagnostics/template_smoke.py` compares exact RGBA frame
and approved-state hashes on fixed portrait/landscape speech for every registry
template (manual, including behind-the-person, and Normal), with optional sealed
replay encoding. Behind-the-person templates plan their cards against a synthetic centred person and
`--render` swaps in a mocked person matte, so no matte model loads. This does
not establish ASR, inferred-placement or matte quality.

## Sara (tscaps reference recreation)

**Status: final** (see the status table). Known open conditions, both visible in the
evaluation windows
([`benchmarks/evaluations/captions/sara_rev3.json`](../benchmarks/evaluations/captions/sara_rev3.json)):

- ASUS block 7 ("You have the new...") remains `unverified:face-overlap`: the
  overlapping YuNet boxes are transient detections on hands and the laptop lid,
  not a face. Detector output is not suppressed; the block exports degraded and
  says so. Resolution belongs to a separate vision-quality evaluation.
- Smriti's second-speaker shot is verified clear of every detected card and
  face, but the text crosses the microphone arm and hands, which no current
  evidence detects. This is an unresolved composition limitation, not a safety
  verdict.

`sara` recreates the Sara template of tscaps
(github.com/francozanardi/tscaps, `templates/sara`, MIT, commit 9a34f7e) with
the values of its `template.json` and `style.scss`. Nothing is redesigned; only
engineering needed to run on real speech is added.

**Typography.** Bundled IM Fell English Regular 400 (OFL, Google Fonts) for
every word, 6.875% of frame height in portrait, -0.048em tracking, white, no
outline. Landscape uses 9.6% of frame height (the V3 profile's
landscape/portrait height proportion, .060/.043, applied to the reference), so
1080p landscape text is about 104 px. Revision 6 sets both to 1.25x the earlier
5.5%/7.68% (founder 2026-11-28 asked for up to 1.5x; Rahul found 1.5x too big
in side-by-side renders), which were 12% above the reference's `4.92cqh` (and 6.86%) for phone
readability (founder 2026-10-24). In portrait the larger text is mostly
width-bound: a long accent word already fills the row, so blocks grow less
than 1.25x. Selected words are lifted
1.4x in the same face, with bright gold `#FFCC33` as the fallback (revision 6;
the reference's Champagne Gold `#E5C378` read dull, Rahul 2026-11-29). Accents
stand for the reference's `.emphasis/.accent/.entity` tags. Tags come from the existing
shared content-word ranking and two-phrase cadence: at least one meaningful
accent per two consecutive blocks when content is available. Role/identity and
passion subjects take priority even beside another accent; no accent cap or
spacing rule suppresses them. tscaps assigns tags
with an LLM or by hand. Smart punctuation renders
curly apostrophes/quotes, ellipses and em dashes (display only).

**Shadow and accent.** Sara retains the accepted crisp black shadow (alpha
220, offset 0.035em, blur 0.065em). Selected accent words take the character or
scene accent below; the bright gold is the preset and fallback color.

**Color acceptance status.** Color attribution was accepted on
2026-10-29. Known limitations: hand-only regions can
acquire a character color, the same animated lead can split into different
identities across shots, and conflicting voice associations can leave a
visible colored speaker on gold.

**Character and scene accent.** Accent words take the color of
the character who speaks the block, else of the block's shot. Characters
come from the reusable `_3_creative/palette/character_colors.py` (template
flag `character_colors`), shot colors and the final per-block choice from
`_3_creative/palette/scene_accent.py` (flag `scene_accent`); Sara, Pastor,
Redline and Spotlight enable both, Caret only `scene_accent`. Redline takes
character colors only
([its rules](#redline-production-typography-placement-and-focus)). Deterministic,
local, no network.

*Voices.* Before segmentation, words are labelled by voice
(`_2_speech/speaker_voices.py`) only when all input words lack speaker labels;
supplied labels remain authoritative. Continuous speech (gaps under .3 s, at most
4 s) of at least 1 s is fingerprinted with the local WeSpeaker ResNet34 model
(VoxCeleb, `Wespeaker/wespeaker-voxceleb-resnet34-LM`, CC-BY-4.0, ONNX on CPU,
file under `assets/models/wespeaker-voxceleb-resnet34-LM/`, not tracked) on
Kaldi 80-bin log-mel features, and fingerprints are clustered by average
cosine similarity (merge at .45). Shorter speech joins a voice only at .55
similarity and a .08 lead over the next voice; an uncertain stretch between
two stretches of the same voice takes that voice only when both adjacent gaps
are at most .3 s and the segment acoustically matches that voice. A voice
heard under 2 s in total is dropped. Lyrics are not labelled (one singer
under music became many voices; see [architecture](ARCHITECTURE.md)). Words get
`speaker_id` "voice-1", "voice-2", ...; supplied labels are kept. Blocks then
end at every known speaker turn, including a turn separated by unknown
words. Caption merging and phrase repair preserve those boundaries. A block
claims a voice only when one uncontradicted label covers more than half its
words; unknown words never turn a minority label into a confident identity. Without the
model or audio, labels stay unset (warning, `speaker_voices` diagnostic).
Short audio is judged by decoded sample duration; invalid model embeddings
are rejected. Clustering uses exact size-weighted average-linkage updates
with cannot-link constraints propagated through merges.

*Characters, one color each.* People are the vision pass's person regions
(people only, never products; under 3% of the picture ignored) in three
representative analysed frames per shot plus the analysed frame nearest each
caption midpoint. This avoids applying distant evidence throughout long shots.
Their crops, from 448 px frames with the
backdrop inside the box greyed out, are embedded with the local CLIP model
(`openai/clip-vit-base-patch32`, local Hugging Face cache only) and clustered
(average cosine similarity .8) into characters, so Spider-Man in a dark shot
and in a bright one is one character; two people (each region holding a
detected face) seen in the same frame are never one character, however
alike, while face-less parts of one person (two hands) may still join. Clusters heard in the same voice that
already read as the same color (within 30°) are one person framed differently
and may merge unless two faced people in one frame prove they are distinct;
a shared voice alone never merges
two looks. A person whose detected face crops CLIP reads confidently as
unnatural skin (green, teal, blue or purple at .45+, prompts "a face with
<color> skin" against "a face with natural human skin") and one read as
natural skin (.3+) are never one character either, so Smart Hulk does not
merge with a man in the same dark clothes. Unnatural skin comes first
(founder 2026-10-31: Hulk's words green): when at least 70% of a
character's face crops (three or more) have an unnatural top family and
their mean unnatural probability reaches .5, the leading unnatural family's
canonical hue is the character's color (`character_skin`), whatever they
wear; cold-graded shots reading one green face as teal or blue still count.
Otherwise the color comes from CLIP's color family over
all their crops ("a person in red", ..., or "a person dressed in black,
white or grey"): when the family's mean probability is at least .3 and leads
by .08, the shade is the mean hue of their mildly chromatic pixels (saturation
60+, chroma 16+) within 40° of the family when those cover 5% of their
pixels; a dull character (at most 5% vivid) with the family at .45 or more
(.4 across at least three shots and four distinct frames),
leading by .25, and named by at least 60% of their crops one by one (a
stability rule: one confident crop cannot carry the guess), takes the
family's canonical hue (graded olive-lit green
skin still reads as green); otherwise their pixels decide. CLIP at least .4
sure of "black, white or grey" (leading by .08) means no color of their own
(vivid pixels inside the padded region are surroundings). Without a
confident family, their dominant vivid hue (30° bins scored with their two
neighbours) must cover 15% of their pixels.
Detector-backed face boxes (`face_directions`, enlarged 15% per side) are
left out. The broader `face_boxes` includes protective head fallbacks over
hands and arms; those remain in placement safety but never prove a separate
character or a speaking face. Warm hues (under 50°) count only when strongly saturated, so dim skin and hair never
become a color. Characters are decided strongest evidence first and never
take a hue within 30° of another's.

*Who speaks a block.* The speaking person on screen is voted from the shot
frames nearest the block's midpoint (within .5 s of the nearest and no more
than .5 s outside its spoken interval): the face
the existing active-speaker logic picks (single face, or the one with
clearly more lip motion), else the only person in frame. Face coordinates and
motion come from that
frame, rather than a median box from another moment. Votes count character
identities across frames; only a strict majority identifies the visible
speaker. Multiple faces are scored individually, including faces on the same
side of the frame. Mouth activity is measured relative to whole-face motion
so a nodding listener or shared camera movement does not win merely by moving
more. Tied or insufficient local mouth motion stays unknown. Appearances count distinct
frames, not disconnected body parts. A voice belongs to the character seen speaking at least two of its blocks and 60% of the
blocks where a speaker is seen. A block belongs to an established colored
character seen speaking it (seen in at least four frames), else to its
voice's character (lines spoken off screen), else to whoever is seen. When
the block's voice is seen at least as often as a different established
character (a line heard over another character's shot), the block claims no
character and stays the fallback gold rather than take a wrong color.

*Model requirements and offline behaviour.* Install the optional voice runtime
with `python -m pip install -e ".[speaker-voices]"`. This supplies ONNX Runtime;
model weights are separate. Provision WeSpeaker at
`assets/models/wespeaker-voxceleb-resnet34-LM/voxceleb_resnet34_LM.onnx`
and CLIP `openai/clip-vit-base-patch32` in the local Hugging Face cache before
rendering. No voice or CLIP weights are bundled with the Python package or
downloaded by these passes.

CLIP ViT-B/32 loads once per
render from the local Hugging Face cache (`~/.cache/huggingface/hub`) with
`local_files_only`, so nothing is downloaded at render time. CPU cost depends
on crop count and hardware (`characters` diagnostic: `model_load_seconds`,
`crops`, `elapsed_seconds`). Without the
cached weights (or without `transformers`) the render warns, records
`characters.status = "unavailable"` and every block uses its shot color.
The WeSpeaker voice model is likewise read only from `assets/models/`.

*Block order.*

1. *Character:* the block's character's color, in any shot, when readable.
   A character without a usable color (neutral, uncertain, a hue another
   character owns, or unreadable here) takes the shot's *background*: the same
   hue rule on the picture with the people masked out, so a line never takes
   another person's color (source `background`). Without person masks the
   background cannot be separated, and the block falls to step 3 (Rahul,
   2026-11-20: speaker color, then background, then fallback).
2. *No character:* the block's shot decides. A scenery pixel names its hue
   from 25% saturation (`MIN_SCENE_SATURATION`; anime skies and watercolor
   rooms sit at 20-35%, and the accent is rebuilt as a vivid tone anyway).
   Grey, near-black and low-chroma dark noise never count; letterbox bars are
   dropped. Lit skin-toned pixels (warm hue under 50°, moderate saturation)
   are excluded only inside the people (person/foreground masks), so warm
   lamplight, hair and wallpaper count (2026-11-20: the old global skin rule
   removed 30-46% of warm anime frames). A subject-focused shot (people or
   characters cover 10% of the picture) offers the subject's winning hue
   first when it covers 15% of the subject. Then the shot's colors: a hue
   covering 8% of the picture, or 3% when it stands out from the color behind
   the words (the caption band's hue when one covers 25% of the band, compared
   by 30° bin), ranked with colors that stand out first; the backdrop's own
   hue family comes last (a blue window beats the yellow desktop it sits on).
3. *Fallback:* the template's gold, lightened in its own hue until it reads over
   the caption band (up to .90 lightness: pale gold on a yellow scene).

*Variety (`scene_accent_variety`, Sara).* A block's shot color that repeats the
hue of the last color shown (same or neighbouring 30° bin; gold does not
count) takes the shot's next strongest readable hue covering at least 3% of
the picture (source `variety`), else the fallback gold when gold is a different
color (an orange or yellow shot keeps its own color: gold would repeat it), so one dominant color,
such as foliage, cannot take over a video. Character colors never change.
On *The Boy and the Heron* trailer green accents went from 13 of 31 to 7; on
the five accepted clips only one block changed (2026-11-09).

Every hue becomes an HLS accent at saturation .88 and lightness .60, raised
in .04 steps until it is lighter than what it sits on: 1.5:1 above the raw
backdrop and 3:1 above the shadow-darkened one. The check is one-sided: a
darker accent on a white window is not readable, since Sara is light text on
a dark shadow. Candidates are tried in order as vivid tones (lightness up to
.76) and only then as pale tints (up to .90) before the fallback; a
character's own color is tried vivid and pale before any other candidate, so
a person keeps one color family (a paler blue on a bright spot, never the
wall's orange). The first
pick is judged over the caption band (frame x 20-80%, y 45-85%) of the
block's shot; after layout `finalize_accents_at_text` re-checks it on the
gray-map pixels under the block's accent words. A pick that reads there
stays; otherwise the block's first candidate that reads there wins, else the
gold lightened there, else the color stays and the record says the shadow
carries it (`final_check`, `text_backdrop_luma`). Color is constant within a
block.
The color pass preserves body text, fonts, scale, rows, timing and motion;
the earlier voice pass can split blocks at speaker turns. Each block's accent, voice, character,
source (`character`, `character_skin`, `character_canonical`, `character_pixels`, `background`,
`subject`, `scene`, `variety`, `fallback`) and reason is recorded under `scene_accent`, each
character's evidence under `characters` and the voice clustering under
`speaker_voices`, in the
diagnostics and the CreativePlan safety record; replay reproduces the sealed
colors without decoding audio or frames.

Known limits: CLIP similarity is appearance evidence, not a guaranteed person
identifier; its [documented fine-grained classification limits](https://openai.com/index/clip/)
apply to look-alike characters. The local voice pass clusters speech embeddings;
it does not separate overlapping voices or detect every change within a
continuous four-second segment. [Overlap-aware diarization research](https://www.isca-archive.org/interspeech_2021/bredin21_interspeech.html)
uses explicit speaker segmentation for that problem. Conflicting character
and voice evidence uses the background color, else gold; missing character
evidence may still use the shot color. On the Kaiju No. 8 ending (anime, no
confident character colors) 36 of 40 blocks were gold before this order and
13 of 26 after, 9 of those lightened to read on its yellow scenes
(2026-11-20). Broader identity
accuracy still needs independently labelled video and speaker turns.

**Segmentation and rows.** Blocks end at sentence or clause punctuation, then
hold 9-34 characters (greedy, no boundary scores, as tscaps runs locally).
Engineering guards for real speech (shared by Sara and Ezra): dotted
initialisms ("U.S.A.", "e.g.") end a clause only before a capitalised word and
honorifics ("Dr.") never do; a character cut prefers not to leave a
phrase-opening word ("the", "and") at a block end; and a block the next one
would replace within 0.35 s under the gap-free hold joins a neighbour when the
result stays within the character limit (so a quick "No," never flashes for
a few frames).
Rows use the reference balanced-pixel-width splitter: the greedy row count at
60% of frame width (capped at three; at two in landscape since revision 6,
where three rows read as too much), then each split nearest an equal share of
the measured width, counting each word's half gaps as the reference's
inline-block margins do. Revision 6 adds one rule on top (`avoid_lone_word_rows`):
in a block of three or more words, no ordinary word stands alone on a row. The
split with the fewest rows, then the narrowest widest row, is used instead, as
long as no row is wider than 60% of the frame or the block's widest balanced
row. The accent word may still stand alone, and when no split fits the
balanced rows are kept. Rows stack by CSS line box (`line-height: 1` over the
font's hhea metrics: .771/.229em ascent/descent).

**Motion and timing.** Each word fades from 0.65 to 1 over 160 ms with CSS `ease`
at its own onset; slots are reserved for the whole block, so text never
reflows. Readable initial opacity avoids delaying captions behind speech;
this timing correction differs from the reference's fade from zero.
A block holds until the next one when the gap is at most 1 s,
otherwise 1 s past its last word (`gap_free`). Word timestamps never change.

**Placement.** The text box's top edge sits at 62% of frame height,
horizontally centered (the reference alignment); this is Sara Classic, selected
with `--face-side-policy classic`. Automatic creative
Sara defaults to face-side placement (`face_side_placement`), which
moves the complete Sara composition beside a reliable face with the same
face-side planner as Redline: facing-side, lip-height and tracking/reset policy. Font, shadow, 160ms fades, emphasis, rows
and scales remain authored; side fit never resizes or reflows. If any block in
the tracking epoch cannot fit, the epoch holds safe bottom-center. The
side pocket is measured from the held face's envelope; secondary
faces remain hard exclusions rather than moving that inner edge past them.
The anchor remains Redline's dominant initial face, not a verified active speaker.
When no reliable face exists, Sara uses the same fallback. An unavoidable
face/text conflict is recorded as degraded. As with Redline, a block too large
for the safe band and any placement error still export: the unchanged
composition holds one lower-center axis, marked degraded with its reason
(`measured-block-exceeds-safe-fallback`, `placement-error:<type>`); epochs
without a reliable face record `no-reliable-face`.

**Portrait person rescue.** In portrait, a Sara or Glow Script block that cannot
sit beside the face may search the full safe height, including above the heads,
rather than only the lower band from 55% down (template setting
`portrait_person_rescue`, passed to `PlacementPlanner` for face-side placement and
`plan_script_word_face_side`). Positions whose box covers at least 15% person
mask (`PORTRAIT_RESCUE_PERSON_COVER`) in any sampled frame are tried last, so
captions move up or down off bodies as well as faces. When no body-clear
position verifies, the face-only search applies unchanged, still ranked from the
lower band's centre. Landscape, Redline and Pastor are unaffected; Pastor's
shot-held reading line uses its own faceless-head avoidance instead (see Pastor).

**Adaptive face-side rows.** Before placement, each block within a tracking
epoch with a reliable face keeps its authored rows when it fits the side
pocket. Otherwise the same balanced-row split is re-run at
the widest budget that fits: the measured pocket, then 45%, 42% and 38% of frame
width when narrower. The budget excludes the measured glow/shade padding; the
fit uses the placement planner's own epoch and safety test. The facing
pocket is tried first, then the pocket behind the held face. A wrap is rejected
when it needs more than three rows, a row overflows (one long word), or a block
of three or more words would leave a one-word row. Font size, roles, glow,
fades and timing never change. Each block is fitted independently inside the held face envelope: a wide neighbour
does not force fitting captions below the face. Blocks with no acceptable wrap keep
authored rows and the shared safe fallback. Every block seals a `sara-face-side:`
reason with the decision, face reliability, speaker evidence, side, pocket
width, row counts and measured box before/after (layout diagnostics only; no
emphasis consumer reads them). Older sealed plans replay their sealed layouts.

**Speaker ambiguity.** When most of a block's frames hold two confident faces
of comparable size (the second at least half the largest face's height), the
block is a two-person shot: it holds lower-center so neither person is
favoured, whoever speaks (`speaker=two-person-shot`). When the extra faces are
smaller, face-side placement requires the existing lip-motion resolver
(`resolve_active_speaker`) to decisively name the held face's half of the
frame; face size is never treated as speaker evidence. Otherwise the epoch is
`ambiguous-speaker` and holds lower-center.

**Verified fallback.** A lower-center axis must pass safe bounds, confident-face
clearance and occupancy (burned-in cards, logos, text) for every block in the
epoch. If the normal band fails, the emergency band (55-90% of height) is
searched outward from its centre (`verified-emergency-band`). If no shared
axis verifies (it reserves the epoch's largest block against every block's
evidence), blocks recover individually: still centred, moving only
vertically within the emergency band, each run of consecutive blocks takes the
line nearest the shot anchor that verifies the longest run
(`shared-axis-rejected;verified-per-block-line:dy=<px>`). Only if a block has
no verified line does it export degraded, with
`unverified:<conflict>@x,y,WxH` in its fallback reason; placement errors export
as `placement-error:<type>;unverified:no-face-evidence`. Degraded output is never
reported as verified-safe. Transient YuNet boxes on hands or objects (seen on the ASUS
window) are still treated as faces: ignoring them would not make a position
verified, so such blocks stay unverified pending a separate vision-quality
evaluation.
A competing manual, CreativePlan replay, behind-subject or
Normal route keeps Classic by default and rejects an explicit face-side request.
Sara Classic uses the stable reading-line planner with the same evidence
policy: confident YuNet faces, hard/strong-cost occupancy, platform safe areas,
the smallest vertical shift on the centered axis and a two-block return. Moves
are recorded in sealed placement reasons.

**Known differences.** Text is shaped with Pillow, not a browser: kerning and
ligatures differ by about 1-2% of a word's width, so near-tie row splits can
fall on a different word. Word slots include glyph overhang beyond the advance
(for example a final "f"), so a few gaps are slightly wider. The final block
still trims at detected cuts. Full-bleed background planes (a desk detected as
a card) do not move blocks; real burned-in cards and the platform safe area
still can. The shadow radius does not grow with a lifted word. Sara exports with
`frame_exact_output` (see [architecture](ARCHITECTURE.md)): on fractional and
variable-rate sources the default conversion would show each frame about
40-50 ms late.

**Readability.** The crisp shadow separates the white body text and gold
emphasis from the background. Bright busy imagery remains the weakest case. Landscape deliberately departs from the raw reference scale
(see Typography), which rendered text about 11 pt tall on a phone.

Reference comparison renders the same words and lifted-word tags through the
real tscaps engine (`@tscaps/engine` built from the pinned commit, Chrome via
Playwright) and compares frames at matched timestamps. tscaps is an external
tool; it is not a repository dependency.

## Ezra (tscaps reference recreation)

Isolated word (2026-10-20): only meaningful words qualify (the shared content
ranking without filler such as "that", "than", "like"; `isolated_word_treatments.meaningful_indices`);
the reference's latest-word and on-screen-time rules still apply among them. A
block without one stays plain.

Recreates tscaps `templates/ezra` (MIT, commit 9a34f7e: `template.json`,
`style.scss`) on the CreativePlan pipeline. Owner module:
`style/isolated_word_treatments.py`; preset `EZRA`; motion preset
`ezra_entrance`.

**Status: final** (see the status table).

- Type: one family per video (founder feedback 2026-10-24: fewer fonts):
  Fraunces Bold (72pt cut) support lines, pure white, at 5.6% of frame height
  in portrait and 7.5% in landscape. Every word carries `0 .03em .25em` black over a
  black haze of alpha 190 and .12em blur (the reference uses 21.25% at .25em);
  no outline, glow or backing. One look per video (founder 2026-10-31): the
  shadow, haze and the template's bright-background shadow are the preset's
  `authored_readability` device, so no adaptive backing box or per-word edge
  switches on for some captions and not others. Fraunces was chosen over
  Playfair Display, DM Serif Display, League Spartan, Outfit, Montserrat,
  Space Grotesk and Fredoka (open stand-ins for Didot, Futura, Benton,
  Officina and Waltograph, which cannot be redistributed): it keeps the
  editorial serif while its hairlines (.043em) are twice Playfair's.
- Segmentation: sentence punctuation only (a bare tscaps `boundary` splitter
  defaults to sentence mode), then 6-35 characters; gap-free 1 s hold.
- Isolated word (`isolated-word` line splitter): the latest word, never the
  first, with 4+ letters that stays on screen 0.8 s from its onset to the
  block's held end (else 0.6 s). It stands alone on the second line in
  Fraunces Black, sized `clamp(1.2em, 86cqw / its width em, 2.1em)`
  and carried as the caption's primary span; the words before and after form
  the first and third lines. The third line ends where the big word ends when
  narrower. Without a qualifying word the block is one line.
- Rows: left-aligned on the segment's left edge, each word's .08em
  inline-block margin as the row indent (`ResolvedCaptionLine.indent_em`), CSS
  line boxes (Fraunces Bold at line-height 1.1; the big line trimmed to cap height
  above its baseline and to the word's own ink below it, so descenders and a
  trailing comma clear the next line; founder 2026-10-31) and .1em margins
  around the big line (`gap_after_em`). Small lines
  wrap at 88% of the frame width, or before the widest platform right inset in
  portrait.
- Placement: the reading-line planner with the segment's top-left at 6% of the
  width and 55% of the height (`reading_line_left`), moving only vertically
  for verified conflicts. Only the platform's left inset bounds the left edge.
  The line is held (`hold_position_per_shot`, `reading_line_bottom_inset=.10`;
  founder 2026-10-31: no layout shift), so nearby captions start at exactly
  the same point; see [held reading line](PLACEMENT.md#held-reading-line).
  Each shot's start goes beside its subject in clear space instead of the
  fixed corner (`focus_placement`; founder 2026-10-31), taking a narrower
  small-line wrap when needed; see [focus placement](PLACEMENT.md#focus-placement).
  Revision 4: when every position conflicts, the held start is kept only if it
  also covers no more face area than the best position. On a three-minute
  cocktail clip a held top start had put three close-up captions across the
  speaker's eyes; they now sit below the face. A caption running .22 s past a
  cut no longer changes side before it, a caption spoken into a new shot keeps
  its spot for that shot while clear, and old text no longer stays on the
  first frame after a cut
  ([held reading line](PLACEMENT.md#held-reading-line)). Open on that clip:
  captions can cover objects being shown (a notebook, a glass).
- Motion: each word fades from .65 to 1 over 120 ms at its own spoken onset.
  The reference's 1.05 small-word scale and the big word's frame-wide slide
  are removed, so no entrance travel is reserved.

Landscape face-side composition (`landscape_face_side`,
`isolated_word_treatments.plan_isolated_word_face_side`), with the shared
evidence policy: per shot epoch of the shared fixed-composition face-side planner (shot
stability, face clearance, occupancy exclusions), the whole measured
composition goes beside the single confident face when every block of the
epoch fits, first with the reference wrap and then with the small lines wrapped
at 40%, 34% or 28% of the width (sizes never change). Otherwise the epoch keeps
the bottom-left reading line. Accepted blocks share the top-left corner of the
epoch's verified largest box, so line starts never jump within an epoch. Each
block records `ezra:face-side[:wrap=<ratio>]` or `ezra:reading-line:<reason>`
(`no-reliable-face`, `does-not-fit-beside-face`, `multiple-faces`,
`degraded`). Larger type can lower face-side coverage; a readable lower line is
preferred over miniature type in a close-up pocket.

Deviations from the reference, all deliberate: the single Fraunces family,
weight, colour, sizes, haze and fade motion above; shadow and haze radii follow the base size,
so the big word's are smaller than the reference's; final geometry approval
keeps shadow support inside the platform left inset, which moves portrait
blocks slightly right on 720-wide clips.

Evaluation: `benchmarks/evaluations/captions/ezra_rev1.json` and
`ezra_rev2.json`; renders under `benchmarks/generated/` (ignored).

## Pastor

Owner module: `style/stressed_headline_treatments.py`; preset `PASTOR`;
palette `PASTOR_YELLOW`; motion preset `pastor_fade`. The look follows the
Pastor row of the project's caption-style comparison sheet. It is not a
frame-matched reference recreation.

**Status: final** (see the status table).

- Speech grammar is Redline's: segmentation (weak boundary words,
  four-word blocks, released hanging words), acoustic phrase stress
  (`acoustic_phrase_stress`, `semantics/acoustic_phrase_stress.py`) and onset-locked per-word reveal (no
  perceptual offset). Word objects and timestamps never change.
- Headlines are moderate (`select_headline_blocks`): about one block in three.
  A candidate block's headline (`headline_key`: the phrase stress winner when it
  is a content word, else the block's strongest measured content word) is a
  content word with stress evidence: a phrase winner in the block, or a measured
  score for that word (one spoken phrase often spans several blocks). Brands
  and product codes ("LG", "386H") are content words.
  Candidates rank by Redline hero status, then phrase winners, then the
  headline's measured stress, then its length; each headline keeps at least
  three blocks (`HEADLINE_BLOCK_INTERVAL`) and two seconds
  (`HEADLINE_MIN_GAP_SECONDS`) from every other, so a giant word never swaps in
  on consecutive blocks. One adjacent eligible word may join it while the pair
  keeps twice the support size ("GOOD HABITS"). Redline heroes are labelled
  `HERO`, other headlines `ACCENT`; all are sized alike. Blocks without stress
  evidence never headline. Every other block is support only.
  Revision 8: a block is not a candidate when a headline word would show for
  less than .45 s (`PUNCH_MIN_DISPLAY_SECONDS`) between its spoken onset and
  the next block, so another block takes the headline. A scene cut can still
  trim a caption's tail after selection.
- Filler: a block with no eligible word ("that we,", "I can say,") joins the
  following block's support (else the previous block's, preferring a
  neighbour with a headline) across a pause of at most .6 s while the merged
  block stays at most four words (`pastor:merged-filler`).
  Filler that cannot merge stays alone as support only.
- Headline size: bundled Passion One Black (OFL; Gill Sans Ultra Bold Condensed
  until revision 7), upper case, colored by Sara's character/scene accent (`scene_accent`,
  `character_colors`) with full `#F2E14C` as the
  fallback; readability is measured over the top reading band
  (`scene_accent_band`, 10-90% wide, 3-40% high). Fitted so
  the headline row spans 85% of the frame width in portrait (50% in
  landscape), never wider than the platform-safe canvas and never taller than
  18% of the frame height. It sits on its own row in spoken order: support said
  before it sits above, support said after it below. It is the caption's primary span. Wide
  support first wraps into balanced rows (up to three rows in all); a
  too-wide headline then shrinks on its own (down to 50%) before the whole
  block shrinks. Revision 9 hierarchy rule (Rahul 2026-11-29: a headline must
  always read bigger than the words around it, highlights must not be
  dropped for it, and support sizes must not jump between blocks): a
  headline never goes below 1.3x its support (`MIN_HEADLINE_SUPPORT_RATIO`).
  When the fitted headline falls short, only that block's support shrinks to
  restore the ratio (reason `pastor:support-shrunk-for-headline:<scale>`),
  down to 75% (`MIN_SUPPORT_SHARE`); only below that would the block show
  support only (`pastor:headline-demoted:hierarchy`). Beside the face the
  same 1.3x minimum replaces the earlier 2x, which at the larger support
  dropped 9 of 44 highlights on the bladeless-turbine clip. Landscape blocks
  may span 60% of the frame width (`caption_width_ratio`; the shared default
  is 42%), so the 50%-width headline is not capped by the text area.
- Support: bundled Outfit Bold (OFL), pure white, at 7.75% of frame height in
  portrait and 9.375% in landscape since revision 9 (2026-11-29: 1.25x the
  earlier 6.2%/7.5%; the founder asked about 1.5x and Rahul chose 1.25x from
  side-by-side renders, where 1.5x landscape support wrapped and crowded the
  headline; the width-fitted headline keeps its size). Earlier
  (founder 2026-10-31: support too small and
  Montserrat SemiBold hard to read; Rahul chose Outfit Bold over Montserrat
  SemiBold/Bold, Inter Bold and League Spartan Bold on `asus_product_tech`).
  Support is lower case
  (display only, via `ResolvedWordStyle.lowercase`, preserving the pronoun `I`
  and its contractions). Brands, acronyms and product codes ("ASUS", "RTX",
  "386H", "iPhone") and mid-sentence capitals ("Intel") keep their transcript
  spelling (`display_text.keeps_proper_case`; founder 2026-10-31); a
  sentence-initial capital still lowers. Support before and after the headline uses separate
  rows. Support wider than the canvas wraps into two balanced rows. Word
  spacing is 1.0.
- Readability: a soft black shadow (alpha 230, .025em offset, .09em blur); no outline, glow or backing. Contrast uses Redline's
  large-display policy.
- Placement: the reading-line planner with the block's top edge at 7% of the
  height, clamped inside the platform safe area (at least 10% from the bottom,
  `reading_line_bottom_inset`), moving only vertically for
  verified face/occupancy conflicts. Revision 6 (founder 2026-11-11: keep the
  text static, move only with a good reason; `hold_position_across_cuts`):
  the first block's position is the home for the whole video, kept across
  cuts; a block whose home box covers a verified face or source text takes
  its own position for that block only, and the next block returns home. On
  the ASUS clip the text sits at its home for 32 of 37 blocks, against 6 of 37
  in revision 5 (22 distinct heights down to 3). Any overlap above 1% of a confident face box is a
  conflict (`reading_line_face_overlap`), so in portrait the block drops below a
  face in the top band. When every position conflicts, the shot-locked line
  takes the position covering the least face area among those without hard
  occupancy (`<conflict>-least-bad`, degraded). Hard occupancy still outranks
  the face: a block spanning a cut from a shot whose burned-in text forbids
  every lower position keeps the clear top line even if it covers the face
  after the cut. Revision 8: the previous start is then kept only if it also
  covers no more face area than the best position, and the final hold keeps a
  home that touches a face only if it covers no more of it than the block's
  own position. Consecutive lower-band blocks of one shot share one bottom
  line (`:shared-lower-line`) where it adds no face area, face contact or
  source-text conflict
  ([held reading line](PLACEMENT.md#held-reading-line)). On a three-minute
  speech clip, captions with solid text on at least 15% of a detected face fell
  from 16 to none (at least 5%: 32 to 3), and in-scene moves where a block's
  top, centre and bottom all shift fell from 13 to 9 (from sampled frames, not
  a full-speed watch). Small height changes between blocks still happen.
  Open on that clip: lower-priority evidence such as a hand-held meter's
  reading or a large burned-in year can still be covered, flat blurred objects
  can still be read as overlay cards and move a line, and three headline words
  still show for .37-.43 s where a caption's tail is trimmed.
- Faceless people: revision 6 turned `person_head_avoidance` off. On product
  footage its person-mask "heads" were hands and arms (22 of 37 ASUS blocks
  moved for them), so a masked or helmeted person with no detected face is
  no longer avoided. The setting is still available: a masked, helmeted or
  dark-silhouette person is still a person. Each person-mask component holding no confident face
  protects its top 40% (`PERSON_HEAD_SHARE`, never taller than the component
  is wide) exactly like a face box, on the reading line and in the shot hold;
  a held position over such a head is released
  (`shot-conflict:person-head-overlap`). Only the head is protected, so text
  may sit over the body; a person the mask misses is not avoided.
- Landscape (`landscape_face_side`,
  `stressed_headline_treatments.plan_stressed_headline_face_side`): a shot
  epoch whose top-line blocks a face pushed off goes beside the speaker
  instead, using the shared fixed-composition face-side planner and refitting
  every block of the epoch to 45%, 40% or 34% of the frame width, then the
  close-up widths (28% down to 18%). Support retains its authored
  landscape size; only the headline shrinks, with an exact 1.3x-support minimum (2x before revision 9).
  Support can wrap. If width fitting fails, an additional minimum-headline
  pass checks height-constrained pockets. Only after these attempts does an
  individually unfit headline become ordinary support
  (`pastor:face-side:headline-demoted`); its budget slot is consumed, never
  transferred to a neighbouring block. The shared planner still verifies the
  epoch's largest rectangle against every frame context. If the epoch cannot
  fit, try the verified lower band (`pastor:close-up-band`), first with every
  headline kept, then demoting only headlines that do not fit the band itself
  (`pastor:close-up-band:headline-demoted`). A shot still pushed off a face
  then takes one verified lower-center position for all its blocks, clear of
  faces and source text, with every block hanging from the same top edge
  (`pastor:shot-safe-band`), instead of a degraded reading line across the
  face. A shot moves only when its text crosses a tight face box (forehead to
  chin) by more than 10% (`MAX_FACE_CROSSING`); chest-level text grazing a chin
  stays. Within a moved shot, blocks first take verified beside-face or lower
  positions with headlines kept; a headline whose own reading-line spot never
  crossed a face keeps that spot (`pastor:headline-restored:*`). Only when no
  such position verifies does the reading-line fallback remain. When no band
  serves the whole shot, each block still crossing a face takes its own
  verified position, giving up its headline only if needed
  (`pastor:block-face-clear:*`). Type never goes below 6.5% of frame height in
  landscape (`font-below-readable-floor`; the shared 4.5% floor is unchanged
  for other templates). A block whose frames hold two confident faces keeps
  the reading line (`pastor:reading-line:ambiguous-speaker`). Each block
  records `pastor:face-side:width=<ratio>`, `pastor:shot-safe-band` or
  `pastor:reading-line[:<reason>]`.
- Revision 8: before the speaker-side step, a second face that no other frame
  of the shot repeats within 1 s is ignored (`_without_flicker_faces`); the
  largest face always stays. On the speech clip a raised hand read as a face
  in one frame. Many captions still stay below the speaker because a shot
  moves beside the face only when its blocks fit together. Letting each block
  join on its own raised side captions from 19 to 45 there but in-shot moves
  from 10 to 18, and in its preview render also covered a part the speaker was
  holding up, so Rahul kept the steadier version (2026-11-25).
- Persistent source text uses the shared sampled-luma occupancy detector,
  including burned-in subtitles and overlay cards. Unsampled brief overlays
  remain a detection limit; infeasible face/text layouts report degraded
  placement.
- Motion (`pastor_fade`): every word, headline included, fades from .65 to 1
  over 120 ms at its own spoken onset. No scale, rise, spring or overshoot, and
  the headline never appears before it is spoken.

## Glow script (VEED reference recreation)

Recreates VEED's automatic "glow + script word" captions from the unedited
export `benchmarks/veed_outputs/tom_holland_social_anxiety_01.mp4` (VEED's
preset name is not identified). Owner module:
`style/script_word_treatments.py`; preset `GLOW_SCRIPT`.

**Status: final** (see the status table).

- Type: Inter Bold (bundled 28pt cut), white, -.045em tracking and .8 word
  spacing, at 6.7% of frame height in landscape (the reference's line widths
  match 6.1%) and 4.5% in portrait. No outline; a black glow is the only support: a centred shade
  (0.24em CSS blur, 59%), a black halo (0.14em, 71%) and a wide black bloom
  (0.3em, 59%). No backing, and no adaptive shade, edge or backing from the
  readability pass, so support never switches on for some words only.
- Segmentation: sentence or clause punctuation, then at most 26 characters and
  5 words per block, one centred line (two rows beside a face in landscape,
  up to three in portrait); gap-free 1 s hold. The clause chunker's shared
  0.35-second display-duration guard joins a block that would be replaced
  sooner with a neighbour, and runs again after the word-count split.
- Script word: the shared two-phrase cadence selects meaningful keywords in
  at least half the blocks when meaningful content permits. Role and passion subjects may appear in
  adjacent accented blocks. Each selected word uses Dancing
  Script Bold at 2em on the same baseline, carried as the primary span: its most
  stressed eligible content word, else its longest content word. Shared weak-word
  exclusions prevent fillers such as "just" or "all" taking priority over
  "feeling" or "amazing". Candidates have at least two letters; long professions
  such as "photographer" remain eligible. Single-word content blocks may receive
  an accent. Articles, conjunctions, short prepositions and pronouns stay plain. The script word
  keeps .25em of clear air on each side (`ResolvedWordStyle.space_em`). Each
  block records `script-word:resolved` or `script-word:plain`.
- Placement, both orientations: the shared face-side evidence policy
  (`landscape_face_side` with `portrait_face_side`,
  `script_word_treatments.plan_script_word_face_side`).
  One position per shot (`face_side_shot_hold="fixed"`,
  [shot hold](PLACEMENT.md#shot-hold)): the whole shot takes one side or one
  centred line, facing side first; a shot that would lose its side to a long
  script word first steps that accent down. A block that does not fit wraps into two
  balanced centred rows within the pocket, or three when the script word needs
  a row of its own. A portrait line too wide for the text area wraps first, keeping
  the script word at 1.4em or more: balanced rows, else rows with one body word
  alone (three long words). Only then does the script word step to 1.2 or 1em,
  so the final geometry gate does not shrink the whole block. Body type never
  shrinks. If a long 2em script accent makes
  even the safe fallback fail verification, only that accent can step down to
  1.8, 1.6 or 1.4em; the first verified placement wins. A failed side fit uses the shared safe
  fallback, rather than restoring a line over the face. Oversized neighbouring
  blocks do not prevent a fitting block from using side space. Each block records
  `glow-script:face-side` or `glow-script:safe-fallback:<reason>`.
- Source lettering: when a shot's lower line lands on a title, quote or credit
  card, the whole shot takes one centred line anywhere in the safe height, else
  a column beside the lettering (up to four rows; only the script accent may
  step down). A spot is taken only when it is clear of lettering and faces
  (`source-lettering:clear-line`, `source-lettering:column-left`/`-right`);
  otherwise the shot stays degraded. A long line beside a full-height credit
  list does not fit at body size and stays over it.
- Motion: body and script words fade in over 70 ms at their spoken onsets
  (the template's motion plan, `TEMPLATE_CATALOG["glow_script"].motion`, sets
  this and takes precedence over the preset's `word_reveal_duration_ms`). The
  whole line clears at the next block.

Deviations from the reference, all deliberate: landscape lines sit beside the
face; the script word is rarer and keeps clear air; the line is laid out at its
final width; Dancing Script Bold replaces VEED's thinner monoline script; the halo
and bloom are black instead of white.

Evaluation: `benchmarks/evaluations/captions/glow_script_rev1.json`; renders
under `benchmarks/generated/` (ignored).

## Overdrive (motorbike POV edit recreation)

Recreates a motorbike POV edit, measured frame by frame and on the pixels
(and checked by rendering the reference footage itself). Spec `overdrive`;
preset `OVERDRIVE`; giant words from `OVERDRIVE` in
`style/keyword_card_treatments.py`. No person matte.

- **Ordinary words:** one word at a time (`max_block_words=1`, a one-character
  clause budget so nothing merges back), hard cuts, no punctuation. Timing is
  the reference's, measured frame by frame against its speech: a word appears
  on its spoken onset and clears 0.15 s after it ends, leaving pauses blank,
  unless the next word follows within 0.15 s (`hold_gap_seconds=.15`). A word
  aligned to more than twice the time its letters plausibly take (0.18 s +
  0.07 s per letter; over music the aligner can absorb the pause before it)
  shows only that plausible tail (`trim_stretched_onsets`); the pipeline's state
  coverage check follows these trimmed caption timings (a sung "Let" at the
  very start of a clip had failed it, stress test 2026-11-30). Druk Wide Medium capitals
  (the reference's face, unstretched; Commercial Type, license pending, see
  [FONT_LIBRARY.md](FONT_LIBRARY.md)): on the reference's "SAY" and "JUST"
  width, stem weight and ink coverage agree within 2-5%, ink 58 px of 600.
  Revision 2 (founder 2026-11-28: "increase the default size by 1.5x"): ink
  14.6% of the height in landscape, 1.5x the reference's 9.7% (font
  `landscape_font_height_ratio` .1886, portrait .105), centred at 49% (`reading_line_anchor=("center", .49)`,
  `reading_line_pinned`: no face, body or on-screen text moves it). **No shadow, glow, haze or edge** (`no_edge_stroke`,
  `authored_readability`: readability safety never adds one). The fill blends
  by **difference** with the footage (`text_blend_mode`) using silver
  `#DFE2E5` (`PaletteId.OVERDRIVE_SILVER`), measured on the reference as
  letter plus ground over dark asphalt: about 196 grey there, cyan over red,
  dark over bright, with the ground's own grain inside the letters.
  Revision 2 (founder 2026-11-28: "make sure the visuals we show in the text
  contrast with the video"): over mid-tone ground (sunlit asphalt, beige
  knitwear) the difference fill turns grey on grey, and over mixed ground (a
  dark mic on a light jumper) its letters flip between light and dark
  mid-word. `readability.resolve_difference_video_fill` judges every word on
  the gray map under its box at its onset and while it shows (never across a
  cut): a word fails when more than 35% of its box falls below a 3:1 contrast
  proxy or more than 25% reads the other way round from the rest. One fill
  holds for the whole video (Rahul 2026-11-28: switching word by word
  distracts): silver throughout, or, only when more than 75% of the judged
  words fail, every word in white at 85% opacity (normal blend, still no
  shadow). Measured: the Dolomites road POV fails on 64% of words and keeps
  silver (Rahul: silver looks good there), a beige-jumper podcast on 97%.
  The choice is stored on the words and replays from the sealed plan. Without
  evidence the difference fill stays. Words
  wider than 88% of the frame shrink to fit, centred, in both orientations
  (landscape layout containment defers to this fit: `LayoutEngine.deferred_width_fit`).
- **Intense words** fill the frame in front of the footage, replacing their
  caption. Only `OVERDRIVE_WORDS` qualify; every giant word is **red**
  `#E0182D` (Rahul 2026-11-28; revision 1 made only heavy words red, the
  rest white). Heavy words (`OVERDRIVE_HEAVY_WORDS`: violence, death, rage,
  faith) win a conflict between picks. Which
  of them land is deterministic (`beat_score`, no model): +3 heavy; +0-2 as
  the word is drawn out beyond the speaker's median word length; +1 for a
  0.25 s pause after it; +1 at a sentence end (+0.5 more for "!"); +1 when
  the edit cuts within two frames of it; +1 when a music beat hits within
  two frames of it; -2 when the same word was a candidate in the last 15 s.
  Music beats (`prosody.music_beats`, no model) are strong bass hits
  (30-150 Hz spectral flux), counted only where the bass repeats at a steady
  period of 0.3-1.2 s and again at twice it, which a music bed does and speech
  does not. It is judged per 16 s stretch, so music in one part of a long
  video gives beats only there (a clip up to 32 s is also judged whole, for
  sparse beds); a talk with no music gets none. The evidence for each
  candidate is one `BeatEvidence`. Candidates are taken by score (earlier on a
  tie) when no other pick lies within 4 s. Cuts never block a pick: the edit
  cuts on the beat and the word holds through it. Anton capitals thickened
  0.02 em, tracked 0.04 em, ink up to 40% of the height (22% in portrait),
  stretched to 88% of the width (`CardLayout.stretch_to_width`,
  `RenderedWord.scale_x`), 60% opacity, normal blending; cut in whole, fade
  out over the last 0.17 s. On the reference footage it picks the
  reference's ANGRY, GOD, SORRY, GOD at their beats.

Why it works, and the limits kept from it: one word at a time is rapid serial
visual presentation, which keeps comprehension up to about 250-350 words a
minute, so each word stays for its whole spoken length and is never flashed; isolated capital
words are recognised fastest; a rare giant word is an isolation (von Restorff)
beat, which is why picks stay 4 s apart and favour the most intense word;
extended faces lose legibility when pushed further, so the stretch stays at
the reference's.

## Billboard (VEED lime card recreation)

Recreates VEED's "lime card" captions from VEED's lime renders of
`assets/inputs/smriti_mandhana_emotions_interview_clip.mp4` (1282x720) and
`assets/inputs/solo_podcast_short.mp4` (720x1280), measured frame by frame.
Owner module: `style/keyword_card_treatments.py`; preset `BILLBOARD`; `--caption-style-preset billboard`.

- One place only (founder review): every caption is on the card; there is no
  subtitle line. Each block becomes a sequence of one-word cards (revision 4,
  founder review 2026-11-11: one word at a time), lower case with
  punctuation. A card holds from its word's onset until the next card's
  (the block's first card from the block start, its last to the block end).
  The `classic` look keeps VEED's pairing: two words when the first has at most
  three letters or is a weak function word and carries no punctuation
  ("you know", "and you're", "to me,").
- Configuration, not code paths: `CaptionTemplateSpec.background_card` holds a
  `BackgroundCardStyle`: font (`font_key`, `tracking_em`, `text_case`) and
  colours (`card_color` None draws no card); `CardLayout` geometry (`align`
  centre or left, optional `word_space_em`); `CardMotion` entry (`cut`, `settle`
  or `dim`); an optional `LeadInText`; and the matte backend. A new
  behind-the-person style is a new `BackgroundCardStyle` (`skyline` below).
- `BILLBOARD` geometry: lime `#95FE1A` rectangle, text `#161616` Inter Medium
  Italic at -0.07 em tracking (VEED's letters nearly touch; the space between
  words is tracked once, so word gaps stay open), spanning the
  card (2% em padding) up to 77.5% of the frame width; the card is 97% of the
  text's ink height with the ink centred (VEED's card hugs the letters, so
  "connotation." gets a shorter card than "have you"), centred, and scaled
  about the point 20% down it. Landscape: capped at 52.4% of the height, that
  point at 21.6% (the largest card spans 11.1-63.5%). Portrait: capped at
  16.5% of the height, that point at 19.4% (VEED's solo podcast cards, top
  edges 16-18% down, just above the head).
- Head-anchored placement (founder review: text mostly above the person,
  behind only partly; `CardLayout.head_tuck_share`, `top_margin_ratio`):
  with person evidence, the frame analyses give the top of the person per
  shot (median over the shot's samples, `shot_head_tops`), and every card in
  that shot starts at one top line. The tallest card ends `head_tuck_share`
  (lime card 20%) of its height below the head top, so at most that bottom
  part can go behind the person; shorter cards end higher. The card's top
  stays `top_margin_ratio` (8%) below the frame top; when the headroom allows
  less than half the usual height cap, or no person is in most of the shot,
  the fixed anchor above applies. The plan records `head_top` per card.
- Readability and placement (`BackgroundCardStyle.adaptive`; founder review:
  words were not on screen long enough to read): one word per card, shown at
  once with no wipe (revision 4), so each word is readable for its whole time
  on screen. Landscape: every card's top is on one line (11% of the height),
  at most 20% of the height tall and never under 15%. Revision 6 (founder
  review 2026-11-17: the card jittered left and right and changed size within
  a scene): one lane and one size per shot, the smallest that fits every card
  of the shot. The lane comes from where people are over the shot's whole
  caption time: one person on the right puts the card left, one on the left
  puts it right, none or several centre it. The card reaches about one average
  letter of the alphabet (not of the word) into the person, so they cut it
  without hiding the words and its anchored edge stays put from word to word;
  only a cut moves or resizes it. Each card takes the shot on screen while it
  shows, not the shot its caption block started in; a card still showing at a
  cut is split there, so the new shot's lane and size apply from the cut
  (2026-11-25). This replaces head-anchored placement in landscape.
  Portrait: the card above the head, 12% of the card behind it. Revision 7
  (founder 2026-11-28: unreadable on vertical, "put it above the person"):
  when the head leaves no room above it (Leclerc's head top is 12.5% of the
  height), the card starts 4% down (`AdaptiveCards.crowded_top_ratio`) instead
  of the fixed 19.4% anchor, so the head cuts only its lower part; before,
  it covered the middle of every word. Room above the head for less than half
  the usual card height also counts as none (`CROWDED_MIN_SHARE`): after a cut
  to a slightly lower head, "as" had been squeezed to 5% of the height.
- Motion (`cut`, revision 4; founder review 2026-11-11 disliked the swipe):
  card and word appear together at the word's onset and cut out at the card's end.
- The card is always drawn behind the speaker; letters they cover are hidden,
  as in VEED. Without video analysis it is drawn in front. The matte is
  computed on every output frame at full resolution
  (`_1_understanding/person_matte.py`), not from the 160 px sampled analysis
  maps. The plan seals compositor `person_matte_backend="sam2"`:
  SAM 2.1 Hiera-T (tiny) video tracking, prompted by YOLO's person boxes at the first
  frame of each analysed shot (and again if the track is lost), with the
  outline redrawn by BiRefNet matting on a 512 px crop (3.1x faster than its native 1024 px,
  masks at IoU 0.98 with it, edges slightly softer) and small edge-band
  changes smoothed over time. Foreground BiRefNet finds touching the tracked
  person (the microphone and its arm, a mug) joins the matte, so it stays in
  front of the card as in VEED; SAM alone tracks the person without them. It needs the `person-matte` extra and local
  weights `assets/models/sam2.1_t.pt` (SAM 2.1 Hiera-T, Apache-2.0) and
  `assets/models/BiRefNet-matting/` (MIT, Hugging Face
  `ZhengPeng7/BiRefNet-matting`); without them the export fails rather than
  silently using another matte. The compositor's own default, `yolo` (bundled
  YOLO segmentation at 640 px, edges snapped by a guided filter), remains for
  other callers. MatAnyone (non-commercial S-Lab licence) and RVM (GPL-3.0)
  were ruled out for product use.
- Matte evidence (Smriti clip, measured 2026-10-23; the local evidence folder
  is no longer kept): against `yolo`, `sam2` cuts edge flicker on static
  pixels by ~40% and the alpha transition width by ~60% and removes YOLO's
  dark hair halo, at ~1.2 s per 1886x1060 frame on an RTX 3050 Laptop
  (4 GB; ~2.3 GB peak) against ~0.18 s (measured before foreground objects
  joined the matte).

Known differences: one word per card with no wipe, and side placement,
go beyond VEED for readability. VEED's card font is not bundled (its italic "f" descends
and its proportions differ). VEED also shows the rest of each phrase as a
small white line; here, by the founder's one-place rule, every word is on a
card instead. Each card's geometry is sealed in the plan's `keyword_cards`
safety record.

Evaluation: `scripts/benchmark/evaluate_keyword_card.py` against the
frame-aligned VEED export; evidence under `benchmarks/generated/<date>/lime-*`
(ignored).

Billboard's `classic` look (`TemplateLook` with card treatment
`BILLBOARD_CLASSIC`) is Billboard without `adaptive`, with VEED's one- or
two-word cards, head-anchored. Since revision 5 it appears at once like
Billboard (`cut`; founder 2026-11-11: no wipe). VEED's delayed wipe showed
the dark words on the video before their card arrived, unreadable on dark
footage; plans sealed with the wipe still replay it.
It was the separate `billboard_classic` draft template until 2026-11-12;
plans sealed under that id still replay (their states are sealed).

## Skyline (VEED lime words recreation)

Recreates VEED's second lime render of `assets/inputs/solo_podcast_short.mp4`
(720x1280, 30 fps) and, for landscape, VEED's lime words on
`assets/inputs/extreme_sports_adrenaline_montage.mp4` (960x720; local
reference `assets/inputs/extreme_sports_veed_lime_words_reference.mp4`),
measured frame by frame. Same owner module and system as
Billboard: `SKYLINE` is another `BackgroundCardStyle`; preset
`SKYLINE`; `--caption-style-preset skyline`.

- One place, no card: each block is split into VEED's groups
  (`lead_in_split`, revised 2026-11-04 against both references): up to four
  words, ending after a sentence end; the last two big when there are three
  or more, else the last one; the rest is the small lead-in. "We got" +
  "ONE SHOT", "like the" + "CRAZY ONE?", "has" + "A NEGATIVE", "You" +
  "KNOW", "CONNOTATION." alone. A group holds from its first word's onset
  until the next group's (the block's first from the block start, its last
  to the block end). A group's last word spoken under 0.08 s (two frames,
  `MIN_WORD_SHOW_SECONDS`) before the next group starts would flash and
  vanish, so it opens the next group instead (2026-11-13; speech timed "to"
  10 ms before "me,": "to" + "ME,"); this also applies to Horizon. Revision 3: when two big words would need a font under
  14% of the frame width (`CardLayout.min_font_ratio`), only the last word
  stays big and the other joins the lead-in ("has negative" + "CONNOTATION?":
  10% of the width as two words, 17% as one).
- Big words: Anton (OFL 1.1, bundled) capitals, lime `#95FE1A`, left-aligned,
  words 0.3 em apart; the group always fits (VEED lets "A NEGATIVE" run off
  the right edge). Revision 3 (founder 2026-11-11: words behind people were
  hard to read, "make it really, really big") roughly doubles them: a 90%
  column from 5% of the width, at most 30% of the height tall in portrait and
  34% in landscape. VEED's measured sizes were a 77% column from 11.5% with
  at most 20.4% in portrait, and in landscape (montage, 58 frames) ink left at
  26.8%, at most 14% of the height and 68% of the width. Portrait keeps the ink
  top at 18.9% of the height with head anchoring; landscape keeps the top at
  23.1% with none.
- No outline ghost (2026-11-05): the founder read Skyline's lime ring over
  the speaker as an extra border, so hidden letters stay hidden. The option
  remains on `BackgroundCardStyle.front_outline_em` (a share of the font
  size, at least 2 px): behind the speaker, each big word also gets a
  stroke-only copy in front of them, so letters their head hides stay
  traced (solid fill behind, outline in front, as in Adobe's Premiere
  "outline text" effect). The block's `front_outline` (width px, colour)
  carries it to the compositor; the ring is the stroked word minus its fill,
  so it never paints over visible letters. Not drawn in front-only renders.
- Placement, revision 4 (founder 2026-11-28: "use the area above his head
  more", shown on Leclerc's "PAS…WAY," with "SED A" behind the head): the big
  words take Billboard's person-aware placement (`AdaptiveCards`) in portrait
  only (`landscape=False`): landscape keeps revision 3's big full-width line,
  because lanes beside the person (tried 2026-11-30) halved the words and
  Rahul kept them big. Portrait: up to two lines above the head with 12% of
  the card behind it. Before, the words sat at a fixed 18.9% across the face.
  Revision 6 (Rahul 2026-12-14: pinned to the top whoever the speaker was
  looked odd): where two lines do not fit above the head, the place is chosen
  once per shot (`AdaptiveCards.follows_speaker`). The words keep their own
  place, 18.9% down, when the speaker hides at most 20% of every big word
  there (`CLEAR_WORD_COVER`). Otherwise they share one bottom line on the
  head, and only a word too tall for that, or a head near the top of the
  frame, starts at the highest place, 11% down (`crowded_top_ratio`, room for
  the lead-in), where the head cuts its lower part.
- Entry (`settle`, 2026-11-04, as VEED): each big word appears at its own
  onset 0.1 em above its place (about 2% of the frame height in portrait) and
  drops into place over 0.2 s with a cubic ease-out, fading in linearly until
  fully opaque at half of the move (`CardMotion.fade_share`), so no frame's
  opacity step exceeds 0.4 at 24 fps or more. VEED's faint blur-in is left
  out: the founder found it flashing. Entering words carry their opacity and y offset
  on the rendered word, so the compositor needs no extra state. Lead-in words
  never move. The block cuts out at its end.
- Lead-in, revision 4 (founder 2026-11-28: bigger, pure white with a
  slight black glow): Kalam Bold (OFL 1.1, bundled; registry key
  `caveat_bold`), white, 7% of the frame height in portrait and 11% in
  landscape, with a light centred glow (`LeadInText.shadow_alpha` 110, no
  offset, blur 0.1 em). Revisions 1-3 used Gaegu Regular (VEED's closest
  felt-tip match) at 5.3%/9.1% with an offset shade, which read thin and weak.
  Glowing lead-in words leave the flat card pass, the big words stay flat.
  A lead-in line keeps 5% of the width, and at least half its font size,
  clear of each side (the approval check pads each word by its glow, about
  half an em on a 4K portrait, where "Automatically" had crossed the left
  edge), shrinking when it cannot fit. Baseline 1.7% of the height above (4.3% in landscape) the big ink
  top, left-aligned with it; each word appears at its onset with
  no animation and stays until the block ends. It is drawn in front of the
  speaker, the big words behind (same SAM 2 matte as Billboard).

Known differences: VEED's two faces are not bundled (Anton and, before
revision 4, Gaegu were close substitutes). Block splits follow our chunker, so which words are big can
differ from VEED's. Status: accepted for action/B-roll footage after the
montage comparison (2026-11-05). On a talking head with on-screen slides
(`how_to_speak_better_clip`) the words cover printed titles and boards;
avoiding on-screen text is open work.

## Blaze (creator-academy promo recreation)

Recreates the opening shot of a creator-academy promo (720x1280, 29.97 fps;
Rahul's founder reference, 2026-12-03), measured frame by frame. Same owner
module and system as Skyline: `BLAZE` is another `BackgroundCardStyle`;
preset `BLAZE`; `--caption-style-preset blaze`.

- Blocks: one sentence each, up to eight words (`clause_char_limits=(0, 48)`,
  `max_block_words=8`), as the reference's "We're gonna finally release the
  files!" and "Everything is going to be there!".
- Groups (`content_word_split`): up to five words (at most four small words,
  as the reference's longest small line) ending at the first content
  word or a sentence end, so each group has one big word and its small words
  are the ones before it ("We're gonna" + "FINALLY", "the" + "files!",
  "is going to be" + "there!"). Lead words, short contractions ("we're",
  "I'm"; not "everything's") and fillers (`SPOKEN_FILLERS`: gonna, going, ...)
  never end a group.
- Poster (`PosterLayout`, measured on the reference shot): every big word
  fitted to 78% of the width unless its capitals would pass 10% of the frame
  height (15% in landscape; the frame is the picture lit while the poster
  shows, `picture_samples`, so letterbox and pillarbox bars stay clear and a
  boxed picture gets smaller words), centred (the reference's FINALLY, release and
  EVERYTHING are 555-575 px wide at 720, "there!" 128 px tall). A block's first
  group is the head word, in capitals, its baseline 45% of its capital height
  below the top of the person's head (30% down with no person), behind them;
  the head top is the highest row the person reaches in a quarter of the
  frames the poster is shown over (`_window_head_top`), so a head that bobs
  up mid-poster (handheld vlogs) does not swallow a middle letter;
  a block's later head words are lower case and tuck by their x-height
  instead, so an ascender ("contract.") does not push the short letters
  behind the hair; a head word comes in front of the person instead in a
  shot with no face (hands, products, screens: a moving arm or object would
  swallow it) or when the person maps of the frames it is shown over
  (`person_samples`: its own time window, not the shot, so a missed cut
  does not average the head away) would cover over 35% of its ink box.
  A wide picture first slides such a word, with its small words, the least
  way sideways that leaves about 10% of it hidden (35% where there is less
  room), so it stays behind the head instead of crossing the face; portrait
  has no such room and keeps the word in front.
  Measured: the reference hides 9% of FINALLY; words that still read hide
  up to 33% (TUESDAY, FLIGHT, RACE. on a large head); ones that do not, 37% and more ("like" on a close-up, "HE" pushed down by the
  top margin, 67%). A poster running over a cut goes by the face and head of
  the shot its head word is mostly seen in (`_mostly_shown_at`), so a word
  coming in just before a cut to a close-up stays off the face.
  Later groups are lower case and stack from the chest place, 3% of the
  height above the face detector's chin line (49% down with no face; the
  reference's "release" starts 628 px against a 668 px chin line), each
  word's ink starting 60% of the way down the one above, in
  front of the person; the second chest word is white. A block with more
  than two chest groups starts a new poster. Every group of a poster holds
  until its last one ends.
- Small words: white League Spartan ExtraBold at 6.6% of the height (9.9% in
  landscape), with no shadow or glow, centred over their big word: over the
  head word with their baseline just above its ink top (it is drawn over
  them), over a chest word 1.8% of the height into it ("is going to be" over
  "there!"); a single word of up to three letters in
  the chest sits inline at the big word's left, overlapping it ("the files!").
- Typeface: League Spartan (OFL, bundled), the close open match Rahul chose
  for the reference's Sofia Pro Black (proprietary): big words Black (as heavy
  as the reference's; best ink overlap on "there!", 0.45 vs ExtraBold 0.42),
  small words ExtraBold (better than Bold: "We're" 0.57 vs 0.50), all set
  0.055 em tight so the gaps between letters match the reference's (9.5% of
  the letter height in "We're"; 12.7% at 0.03 em).
- Red (`BackgroundCardStyle.footage_tint`, executed per frame by the
  compositor's `_tint_by_footage`): a red word's pixel takes its colour from
  the luma of the footage under it, linear between knots measured as the
  medians of the reference's letter fill (at least 4 px inside the ink edge,
  four frames, about 115k pixels) per luma band of its text-free frame: pink
  (254, 108, 110) over black, (250, 60, 38) at luma 112, pure red (252, 0, 0)
  from about 150 up. Measuring the fill rather than all ink matters: edges
  and glow had pulled an earlier fit to a dull coral (red about 238).
  The rendered red is `#E70001` (Rahul) and every shade of it is tinted.
- Motion by section (`CardMotion(kind="spring")`, `WordSpring`, one
  `WordRole` each, Rahul's four sections, 2026-12-04). Each entrance is the
  reference's own curve (`WordRole.curve`): the share of the word's starting
  offset still to go, one value per frame at 30 fps, tracked by template
  matching each word against its settled self:
  1. small words over the head word, from 8.9% of the height below
     ("We're gonna": 114, 36, 0 px; the reference then bounces up to 40 px
     past its place, which Rahul left out), behind the person, growing in
     from 1.4x as one line, then still;
  2. the head word from 12.5% below (FINALLY: a tall smear, then 116, 84,
     66, 54, 46 ... 14 px, in place by frame 22), tilted 2.5 degrees and
     rocking, glowing, then floating (rise and a sway shared by the poster,
     1 degree and 0.7% of the width every 1.6 s);
  3. a red chest word from 13.75% below ("release": 176, 126, 100, 80, 64
     ... 22 px, in place by frame 19), then floating;
  4. the chest's other words from 27% of the width to the left ("the
     files!": 196, 144, 111, 88, 70 ... 11 px), then still, no edge.
  Measured on our render the same way: "release" 180, 132, 104, 84, 68, 56;
  FINALLY 134, 106, 74, 58, 48, 42; "the files" 211, 183, 137, 105, 85 (a
  word's spoken start falls between frames, so some start a frame later).
  Every word is opaque from its first frame, starts blurred (clearing in
  0.08-0.15 s) and is smeared by the distance it moves each frame. A word
  spoken under 0.35 s before its card ends runs its entrance faster.
  Pacing (`PosterLayout`): a later group of a block appears once the previous
  group's big word has been said (at most 0.25 s after it starts), its small
  words 0.05 s apart, its big word 0.1 s after them; the head group's small
  words appear together. Measured against the reference: FINALLY 0.32 s
  (0.27), release 0.57 (0.70), "the files" 0.96 (0.90), "is going to be"
  2.53 (2.40), "there!" 2.63 (2.54).
- Per-word transforms (`core.models.WordTransform`: sub-pixel offset, scale
  and rotation about the ink centre, Gaussian and directional blur) are
  executed by `renderer.apply_word_transform` on each word's own layer, in
  premultiplied colour so blurred edges keep the word's colour. Only card
  words drawn on separate layers run them
  (`render_headline_layers(layered_cards=True)`, block flag `layered_words`,
  set for spring cards); any other path refuses a transform. Placement
  checks measure the placed geometry; a transform's entrance offset may
  start beyond the frame edge and is clipped.
- Glow (`BackgroundCardStyle.glow`, `WordGlow`, executed as a
  `WordTransform` glow: the word's ink blurred behind it in the glow colour):
  only the head word glows, a tight red haze (`#FF3C32`, a Gaussian of 0.97%
  of the frame width at 56%), measured around FINALLY over 36 reference
  frames against the text-free frames, away from the white words and from
  footage already red: the red channel takes 0.23, 0.18, 0.12, 0.08, 0.05 of
  its headroom at 1, 2, 3, 6, 11 px, gone by 15 px. The chest's red words have none ("there!"),
  and white words have no edge (it read as a drop shadow on the red).
- Exit: a poster cuts out at its end, and holds through a pause of up to
  0.2 s before the next one unless a cut is there (`POSTER_HOLD_SECONDS`).
  Revision 1 copied the reference's off-on-off blink there; it read as a
  fault (founder 2026-12-04).
- Clock (revision 2): word motion is cut and composited on the exact source
  frame rate, as for every keyword-card template since 2026-12-05
  ([architecture](ARCHITECTURE.md#plan-authority-and-replay)). On the filled
  30 FPS clock a 23.98 source showed each caption about 60 ms late and
  sampled one-frame states unevenly.
- No opening fade (`BackgroundCardStyle.opening_fade=False`): the footage
  starts at full brightness, as the reference.
- The reference's framing changes come from its source edit, not the
  captions, so Blaze adds none.

## Horizon (VEED pale-yellow serif recreation)

Recreates VEED's portrait export of
`assets/inputs/extreme_sports_adrenaline_montage.mp4`: the 960x720 montage
letterboxed in a 720x1280 frame (picture rows 370-909), measured frame by
frame. Same owner module and system as Skyline: `HORIZON` is another
`BackgroundCardStyle`; preset `HORIZON`; `--caption-style-preset horizon`.
To reproduce the reference, letterbox the source the same way (ffmpeg
`scale=720:540,pad=720:1280:0:370`) and render that.

- Picture: `picture_band` finds the letterbox bars, rows dark in every
  analysed frame (`lit_box`, read from the 960px luma while sampling, about
  1.3 px a row at 1280). Without bars
  the picture is the whole frame.
- Groups (`trailing_split`): up to four words ending after a sentence end;
  the first two big when there are three or more, else the first one; the
  rest small ("We got" + "one shot", "the crazy" + "one?", "wildest" +
  "dreams?", "Good."). Groups follow each other as in Skyline: a group holds
  from its first word's onset until the next group's.
- Big words: Gloock (OFL 1.1, bundled for this template), `#FDF594`, tracked
  -0.06 em (predicted ink heights match VEED's within 3%). Each group is
  sized to span 82% of the width, left-aligned from 9%, its ascender line
  (the top of an "l") 7.9% of the width above the picture's top edge
  (`CardLayout.picture_rise_ratio`), so the letters rise out of the bar.
  The size is capped so the ascender is at most 36% of the picture height
  (VEED's largest group, "and a", is about 248 px). Behind the people in the
  shot (SAM 2 matte, as Skyline), always; bringing hidden words in front was
  tried on 2026-11-09 and rejected by Rahul.
- Groups that cannot show fully on top go down: big words needing a font under
  120 px at 720 wide (`CardLayout.min_font_ratio`; VEED's smallest top group is
  128 px, and "running like" and "towards our", 114-115 px to fit, are on its
  small line) or that the person would hide more than 35% of
  (`BackgroundCardStyle.max_word_cover`, a word's ink box, median of the
  sampled person maps while it shows; hair crossing a word stays at or under a
  third, words lost on `real_steel` reach 89%). They become a group of their
  own on the small line and the next group starts after them. VEED also
  puts a few short phrases down that would fit ("just one.", "at all."); that
  choice is not recreated.
- Small words (`LeadInText.trailing`): Gloock 87 px at 720 wide (12.1% of the
  width), tracked like the big words, words 0.26 em apart, centred, baseline
  6.9% of the width below the picture's bottom edge, so only ascenders reach
  into the picture. In front of the footage. On a short wide frame (1280x534)
  the line rises so its descenders plus 0.15 em of effect padding stay inside
  the frame, and big hanging words are capped the same way
  (`HANGING_BOTTOM_PAD_EM`; stress test 2026-11-30). Revision 2 (founder 2026-11-28:
  on a full-frame phone video the big words at the top and small words at the
  bottom made the eye jump): in a portrait frame whose picture fills at least
  90% of the height (no letterbox), the small line sits just under the big
  words instead, its ascenders 0.3 em of the small size below the big ink
  (`_under_big_words`); a group with no big words takes the big words' top
  position. Decided per shot (Rahul 2026-12-01): with a face in the shot,
  the big words go by the speaker (revision 4, Rahul 2026-12-14): they stay
  where they hang when the speaker hides at most 20% of every one of the
  shot's big words there, else they share one baseline on the head, up to 3%
  from the top for a high head, shrunk only as much as needed so at most a
  quarter of their ink passes behind it, never under the 120 px minimum: below
  a head too high for that, words the speaker hides more than 20% of go to the
  small line. A group running over a cut goes by the shot it is mostly seen in
  (`_mostly_shown_in`, Skyline's portrait words too). The small line goes just
  below the chin (the shot's median face bottom plus 0.3 em) with a soft dark halo,
  never on the face; with no face, just under the big words when every
  group's line there clears the person's head, otherwise the
  reference line. Letterboxed video and landscape keep the reference layout.
- Entry: every word cuts in at its spoken onset with no movement; the group
  cuts out at its end (VEED's small words take one 33% frame; left out).
- Without bars (landscape footage, full-frame portrait) the same type sits
  on the footage: the big line starts 8% below the frame top and the small
  baseline stays 8% above the frame bottom, at the letterboxed sizes and
  flat. A smaller, shadowed variant was tried on the 960x720 montage
  (2026-11-08) and Rahul preferred this one.

Measured against VEED (`benchmarks/generated/2026-11-08/horizon/`, ignored):
big-line ink matches within a few pixels where the groups agree ("We got",
"than a", "or not", "I got"), word gaps 41/47/41 px against VEED's 39/37/35.
Known differences: VEED also puts words behind objects (the hot-air balloon,
the blimp); the matte cuts out people only. Groups follow our chunker, so
which words are big can differ (VEED shows "One life, just one." all small).

## Swatch (ransom-note letters)

Revision 3 (founder review 2026-11-28: letters "2x or maybe more", rows
closer together, slightly more space between characters, one set of styles as
the preset, the one on the Spider-Man render) keeps only the `magazine` look
and changes the sizes and spacing below. Rahul compared 1.5x, 1.75x and 2x
landscape renders of the Spider-Man clip and chose 1.5x (2x was too big). The `chaotic` and `swatch-colours`
looks are in git history; Swatch has no `--template-variant` choices.

Revision 2 (founder review 2026-11-11: take inspiration from the letters
"serial killers put together with collages from magazines", a more
recognisable style; Rahul picked mockup A, "magazine", from
`benchmarks/generated/2026-11-11/swatch-ransom/`). Spec `swatch`; preset
`SWATCH`; letters `caption_style_presets.SWATCH_CUTOUTS`;
`--caption-style-preset swatch`. No person matte. Revision 1 (per-word tags
and tape letters from the founder's `smile_tags_reference.mp4`) is in git
history; plans sealed with it still replay their tags, `glyph_tape` and
`decoration_grain`.

- Letters (`StyleConfig.cutout_letters`, a `CutoutLetters`, drawn by
  `SubtitleRenderer._paste_cutout_word`): each letter of a word is its own
  scrap, cut from one of 17 bundled faces (bold sans such as Anton, Bungee,
  Rubik Mono One, Black Ops One, and display serifs such as Abril Fatface, DM
  Serif Display, Playfair Display, IM Fell English; all OFL), upper case 55%
  of the time, at 0.75 em of the font size within +-12%, on a newsprint,
  black, red, yellow or grey paper scrap with its ink pair, padded 0.03-0.08
  em, corners roughened by up to 0.05 em, faint grain, tilted within +-4
  degrees, nudged within +-0.05 em and over a soft shadow. Scraps sit 0.02 em
  apart (revision 2: overlapping by 0.08 em). Choices are seeded by the word's text and onset, so a word looks
  the same in every state and frame.
- Fit: the scraps span the word's measured glyph width plus 0.06 em a side
  (`side_pad_em`), scaled within 0.75-1.15 to fit. Revision 3 measures
  Londrina Solid tracked 0.1 em (`primary_tracking_em`), widening each box
  for the space between scraps. Revision 2 measured it untracked, as in
  revision 1, so every block kept revision 1's box and placement (the
  placement counts below are revision 2's): on the YouTube, Tom Holland, Smriti, solo podcast and
  hotel clips the same blocks sit beside the face (28/33, 22/35, 35/51,
  0/11, 0/28). Wider scraps were tried and rejected: 0.06-0.16 em paper
  margins tracked 0.15 em put 23 of 33 YouTube blocks beside the face, and
  even 0.03 em tracking (boxes about 5% wider) moved hotel blocks from the
  clear top band onto the people. The cost is size: magazine faces are wider
  per letter than Londrina, so in the same box a letter is about 0.73 em of
  the font size and its capitals about 30% shorter than revision 1's. Measured
  on 160 transcript words per look in both orientations, 97-100% of words fill
  their box within 10%; very short words such as "I" come
  out narrower. State bounds (`measure_rendered_state_bounds`,
  `CutoutLetters.bounds_em`) add 0.2 em a side and 0.22 em above and below,
  covering every measured scrap and shadow.
- Measuring face: Londrina Solid Black, Title Case (`title_case`), trailing
  punctuation removed; its glyphs are never drawn. No shadow, glow or stroke
  on the letters; the scraps are the readability device.
- Size and spacing (revision 3): landscape font 15.75% of the height
  (revision 2: 10.5%), portrait 11% (revision 2: 7.4%; portrait rows shrink to fit the
  width, so two-word rows come out about 1.3x revision 2 and one-word rows
  about 1.5x); words 0.5 em apart (`word_spacing_multiplier` 2.5); rows about
  1.0 em apart (`line_gap_multiplier` 0.8, its lower bound; revision 2: 4.6,
  1.48 em). Rows sit no closer without changing the shared row pitch, which
  measures the font's full ascent and descent. Blocks of up to three words
  and 16 characters (revision 2: four and 22) in balanced rows, centred on the
  block (`center_rows`).
- Motion and placement: every word cuts in whole at its onset; a block builds
  up and clears at its end. Face-side, holding one side per shot, with 8% of
  the frame's shorter side kept clear around faces (`face_side_gap_ratio`;
  other face-side templates keep 2.5%); portrait falls back below the face.

Known differences: letters are about 1.5x the chosen mockup's (about 5.5%
of the height in landscape). Blocks that do not fit beside the face fall back
over the speaker, as in revision 1.

## Caret (VEED typing recreation)

Recreates the typing animation of a VEED export of
`assets/inputs/extreme_sports_adrenaline_montage.mp4` (720x1280, 30 fps),
measured frame by frame. Spec `caret`; preset `CARET`; typing
`CaptionTemplateSpec.typing_reveal` (`style/typing_reveal.py`);
`--caption-style-preset caret`. Sizes are Normal mode's raised 1.25x in
portrait and 1.5x in landscape (6.25% / 10.05% of frame height; revision 3,
founder 2026-11-28 asked about 1.5x and Rahul chose per orientation from
side-by-side renders); placement is the
shared face-side policy (`face_side_placement`, `portrait_person_rescue`,
as Sara and Swatch), with blocks of up to four words in balanced rows. VEED's
own line sits under a letterboxed picture; that position is not recreated.

- Font: Bricolage Grotesque (OFL 1.1, bundled), Medium and Bold cut at optical
  size 14 (VEED's line widths fit it at 47 px within 1%). Words alternate
  Medium and Bold in speech order, and each line is re-centred on the new widths.
- Typing: each word's letters are spread over its spoken time on the frame
  grid; the newest letter shows at 50% for its first frame, then solid
  (`visible_characters`; earlier letters stay solid underneath). Blocks cut
  in and out.
- Finished hold (2026-11-26): on fast speech the last letter landed as the
  block left, so the whole caption was never readable. A word that would leave
  the finished caption under 0.25 s now types faster, at most three letters a
  frame and never before it is spoken; the last frame is always whole and solid. Block
  timing is unchanged, so a word spoken right at a block's end still gives a
  shorter hold.
- Level text (2026-11-26): rows stack by a fixed line box (`line_box_em`,
  1.08 em), not by their letters' ink, so a row without tall letters no longer
  sits a few pixels higher than its neighbours.
- Accent colour (2026-11-26, Rahul chose it from three test renders): one word
  a block, selected as Sara selects it (threshold 11), at Caret's own size. It
  takes the shot's scene colour with Sara's variety rule, else Sara's bright gold `#FFCC33`
  (`scene_accent`, `scene_accent_variety`). `character_colors` is off: on a
  real vlog the cartoon skin-colour rule read the speaker's skin as purple. On
  that clip 132 of 197 captions had an accent: 116 gold, 15 orange, 1 blue.
- One position per shot (2026-11-26, `face_side_shot_hold="steady"`): only
  a cut releases the held face position. When no single side holds every block
  of a shot, the blocks are chosen together
  ([placement](PLACEMENT.md#face-side-placement)).
- No box (2026-11-26, Rahul: no black box behind Caret): the preset's
  `no_backing` switches off the adaptive backing that drew a dark box on
  washed-out frames, which grew letter by letter and showed on some captions
  only. Bright captions get the bright-background shadow instead, one
  treatment per caption block (`block_readability`).
- No bar (revision 2, founder review 2026-11-11: "too distracting"). VEED
  draws a rounded grey bar behind the newest letter; revision 1 recreated it
  (2.79 em tall, 0.3 em corners). Plans sealed with revision 1 keep their bar
  on replay (`ResolvedDecorationLine.radius` stays for them).

## Spotlight (karaoke pill)

Original design filling the lineup's gap: the market's most used caption
style is word-by-word bold sans with the spoken word highlighted (karaoke /
Hormozi families; OpusClip's 2026 clip study). Spec `spotlight`; preset
`SPOTLIGHT`; pill pass `CaptionTemplateSpec.karaoke_pill`
(`style/karaoke_pill.py`); `--caption-style-preset spotlight`.

- Font: Montserrat ExtraBold (OFL, bundled), white capitals, Normal's shadow
  plus the bright-backdrop shadow. 6.5% of the frame height in portrait,
  10.625% in landscape (revision 4, 2026-11-29: 1.25x the earlier 5.2%/8.5%;
  the founder asked for 1.25-1.3x and Rahul chose 1.25x over 1.5x, where half
  the landscape blocks wrapped into two rows). Landscape was 7.2% before
  revision 2.
- Blocks: up to three words and 18 characters in at most two balanced rows of
  up to 68% of the frame width. That fits the portrait design inset (15% a
  side), so a block that falls back below the face wraps into two rows rather
  than being shrunk (revision 2; revision 1's 88% rows shrank those blocks to
  about 0.77). A single word too long for the column, such as "CONNOTATION?",
  is still scaled down to fit.
- Placement: the shared face-side policy (`face_side_placement`,
  `portrait_person_rescue`, as Sara, Swatch and Caret) puts the text beside
  the speaker's face and keeps the body clear in portrait. Revision 3 holds
  one position per shot (`face_side_shot_hold="fixed"`,
  [shot hold](PLACEMENT.md#shot-hold)), so captions move only at cuts.
  `--face-side-policy classic` keeps a reading line centred at 70% of the
  height, moved only for verified face or occupancy conflicts.
- Pill colour (revision 3): Sara's and Pastor's
  [character and scene accent](#sara-tscaps-reference-recreation) colours the pill: the speaking
  character, else the shot's background or colour; the violet `#7C4DFF` is the
  fallback. One colour holds per shot, the one most of its blocks chose,
  because here every block is coloured. A light colour is deepened in its own
  hue until the white word reads at 3.5:1. A colour that would vanish into the
  picture behind the captions (CIE76 under 35 from the shot's caption band,
  such as pink on a red screen) gives way to the violet when that stands out
  more. A highlight colour override replaces all of this.
- Karaoke: each block shows whole from its start. At each word's aligned
  start a rounded pill (0.18 em corners) moves behind it and the word turns
  white on it. The pill spans the word's ink plus 0.16 em each side
  and the font's cap height plus 0.16 em above and below, so it keeps one
  height along a line. Words sit 1.6x the normal space apart to leave room
  for the padding. No pill before the block's first word is spoken.
- Highlight colour override recolours the pill.

Known differences: no moving bar. Block splits follow our chunker.

## Eclipse (fan-edit reference recreation, draft)

Recreates a Spider-Man fan edit (960x720) that puts text behind the speaker
only on punch lines, which is the founder's round-2 direction ("text above the
person, behind only rarely"). Spec `eclipse`; style `ECLIPSE`
in `style/keyword_card_treatments.py`; preset `ECLIPSE`.

Measured on the reference, frame by frame:

- **Ordinary lines** stay the template's caption line: Anton capitals
  (capitals are 0.86 of the font size, so `landscape_font_height_ratio`
  .057 gives the reference's 4.9% ink), word by word, low on the frame, with a
  soft shadow for bright footage.
- **Texture:** the reference's letters are white mottled with a cloudy cyan.
  The preset's `fill_texture` (`#4FC9D3`, 60%) blends that colour into every
  glyph fill by a smooth noise mask fixed to the frame, so it never crawls;
  the headline layer inherits it.
- **Punch lines** (`HeadlinePick`): a block of 2-6 words,
  with no cut during it (the reference cuts with the shot) and a face on
  most of its own samples (cut detection can miss a cut; a hand close-up has
  no head to go behind). Candidates rank by `beat_score` (2026-11-05:
  sentence end, a pause after, drawn-out delivery, a cut on the onset), so
  the strongest beats win rather than the earliest, and picks stay at least
  3 s apart.
  Its caption words are replaced by the whole sentence in off-white Anton
  capitals (its flat-cut S matches the reference), in one or two balanced lines (the
  larger type wins; one line on a tie). On the 4:3 reference a line's ink is
  10.4% of the height within 75% of the width; wider frames allow up to 15%
  and 88% so the headline still dominates. The block is centred 10% of the
  height below the top of the person's head (held per shot), so the head
  cuts through it. In portrait the head covers far more of the width, so the
  block is centred 2% above the head top instead: only its lower line tucks
  behind the hair and the phrase stays readable.
- **Reveal** (`CardMotion(kind="dim")`): every headline word appears with the
  block at 45% opacity (grey) and turns full white at its spoken onset; no
  motion. The headline cuts out at its end.
- **Cost:** the compositor runs the SAM 2 person matte only while a headline
  is behind the speaker (`_behind_intervals`), so a clip with few punch lines
  mattes only a few seconds.

Not yet matched: the reference's left-aligned small line (ours is centred). Without person evidence every
block stays an ordinary caption.

## Hush (podcast-edit recreation)

Recreates the captions of a podcast interview edit (the Bending Spoons CEO
interview, a 40 s 640x360 reference studied frame by frame; the clip is not
tracked). Owner module: `style/hush_treatments.py`; preset `HUSH`.

**Status: final**, recommended by the founder (see the status table).

- Type: Figtree Medium (OFL), white, as spoken (no forced case),
  -.06em tracking and .7 word spacing, at 9.9% of frame height in landscape
  and 6.8% in portrait (5.4% read too small; long groups wrap into two rows). The face
  was picked by Rahul from about 45 open sans fonts compared against the reference's
  words ("worse things", "that conversation", "doing", "been possible") at
  the reference's own 33 px; it has the reference's wide round bowls, flat
  terminals, tailless two-storey a and open one-storey g. At 33 px
  it matches the reference's width (182 px) and x-height (18 px). The 360p
  reference cannot prove a pixel-identical face; the original may be
  commercial.
- Glow: fitted frame by frame to the reference's dark opening shot
  (brightness 1.5-4 px and 8-25 px from the letters at its 360p, on its own
  text-free frame). At rest a faint tight white halo (glow 65, 0.13em,
  about 20 against a background of 9). Each new word flashes the
  renderer's wide bloom (glow above 255, 0.7em): held for three frames
  (about 95/45), falling for three to the reference's last flash level
  (about 58/31), then a three-frame cosine ease to rest where the
  reference drops in one frame (the drop read as abrupt; Rahul,
  2026-12-01). About 0.3 s in all; while words keep coming each starts its
  own flash. No outline, shadow, backing or dark glow, except the soft halo
  on bright footage (`bright_backdrop_halo`, [above](#reusable-template-settings)).
- Segmentation: clause punctuation, then at most 16 characters and 2 words per
  group, as the reference ("there are" / "worse things"); a longer block may
  split into two words and one, and parts as short as 0.25 s stay on their
  own (faster speech keeps three words rather than flash). One line (a longer
  group from direct planning wraps into two left rows); groups hold to the
  next onset (0.6 s gap at most). Trailing `. , ; :` are dropped; `?` and `!`
  stay ("large numbers?").
- Script accent: the last one or two content words of a group, set in
  Damion Regular (OFL; the reference's monoline script with an epsilon-shaped
  e, picked from about 60 open scripts) at 1.25x, the rest of the group in
  Figtree ("your *mentality*", "*large numbers?*"). The group must end a
  sentence or clause, or, since transcripts of rambling speech often lack
  punctuation, end in a content word of six or more letters ("in
  *manifestation*"). Questions first, then sentence and clause ends, then
  stress and word length; at least 8 s apart (about one every 14 s on the
  Smriti Mandhana interview, against one every 20 s in the reference).
  1.25x splits the difference between the reference's "mentality" (Damion
  1.40x) and "large numbers?" (1.11x). Blocks record `hush:script`, others
  `hush:plain`.
- Placement, both orientations: the shared face-side evidence policy. A
  shot first tries one position for all its groups
  (`face_side_shot_hold="fixed"`). When its widest group does not fit beside
  the face, its widest groups wrap into two left rows; then the whole shot
  steps down in size, at most 20% (`hush:shot-scale:<factor>`); then a
  too-wide script accent goes back to Figtree (`hush:script-dropped`); then,
  at full size and then at each shot step, only the shot's widest groups
  shrink alone (wrapping first, then down to 60%, `hush:group-scale:<factor>`),
  for at most a tenth of its groups (`shrink_outliers`). So a long word
  beside a close face, or one long word in a long podcast shot, never sends
  the shot below the face (revision 2, 2026-12-02: a 60 s guest shot had
  put all 102 groups on the lower line for one 618 px group in a 506 px
  pocket). A
  second face counts as a possible speaker only at half the main face's
  height or more (the planner's `comparable_faces_only`), so a photo held
  up to the camera does not make the shot speaker-ambiguous. A group still
  shown across a shot cut (speech running over it) is checked against the
  faces on both sides; when its position covers a face there, it takes the
  neighbouring shot's position or the verified fallback line if that covers
  clearly less face on average (`hush:cut-straddle`). Off the face side the
  line is centred. Only a shot
  that still does not fit takes the verified safe fallback (the centred line
  at 70% of the height). Consecutive groups on one side share
  one left edge and top, moving only away from the face, so the line start
  never jumps and words build to the right. Blocks record `hush:face-side` or
  `hush:safe-fallback:<reason>`.
- Motion: each word appears at its spoken onset with no entrance (no fade,
  scale or travel); its glow flash (`apply_glow_flash`, above) is the only
  animation. The next group replaces the whole line on a cut.

Deviations from the reference, all deliberate: the flash is on the new word
only; the reference's bold capital sentences (and the frame dim behind
them) are left out at Rahul's request (2026-12-01); the
editor's logo and number graphics are not recreated; Damion stands in for
the reference's unidentified script; Figtree is the open stand-in Rahul chose for its sans.

## Luxe (real-estate promo recreation, draft)

Recreates a real-estate promo (720x1280, 29.97 fps, 35.7 s; Rahul's
reference, 2026-12-09), measured frame by frame (14 lock-ups, timeline and
values kept with the local evidence in `benchmarks/generated/luxe-reference/`).
Same owner module and system as Overdrive and Blaze: `LUXE` is another
`BackgroundCardStyle` with a `LockupLayout`; preset `LUXE`;
`--caption-style-preset luxe`.

- Blocks: every word its own block, as Overdrive (`max_block_words=1`).
  Picked phrases become lock-ups; every other word is a talk word, shown
  alone while spoken.
- Talk words (`TalkWords`): white Inter Medium Italic tracked +0.025 em
  (Regular read light; Medium matches the ink of the reference's "looking"),
  plain: no shadow, glow, haze or edge stroke, as the reference. The preset
  declares `authored_readability`, so the adaptive readability adds none; only
  over bright footage do the white words take a soft halo (`bright_backdrop_halo`).
  Each is centred, a letter about 0.45 face heights wide (font 3-10% of the
  frame height), its baseline 0.65 face heights below the chin of the shot's
  median face (`shot_face_bands`); with no face, 5% of the height on a line at
  58%. Each is held about 4 frames (`min_seconds`, `_hold_talk_words`; a
  1-frame "I" read as a stutter): a short word delays the next, a word cut off
  by a lock-up comes in early enough for two frames, and no word
  starts more than 0.1 s after it is spoken, so in fast speech some hold 3
  frames. A pause takes up the delay, and no talk word runs on under a lock-up.
- Lock-ups (`pick_lockups`): sentences split into phrases
  (`_lockup_split`): the small words up to a run of at most two content
  words, whose last is the big word ("professional" + "photography"); a
  number joins the word after it ("5 million", "two luxury"). A phrase
  scores (`lockup_score`) +2 for a number, +1.5 when it closes a clause,
  +0.5 for six letters or more and up to +1.5 for a drawn-out word;
  function and filler words never score. Phrases of score 2 or more that do
  not cross a cut are picked best first, at least 1.2 s apart (about one
  every 3 s, the reference's rate).
- Type: big words Helvetica Now Display ExtraBold (tracking -0.05 em),
  x-height 6.2% of the height (9% in landscape), at most 81% of the width, as
  measured on the reference's round letters and its widest word,
  "photography". Small words are the same face in white at 62% of the big
  size, 0.3 em apart (0.22 em ran words together), their baseline on the big
  word's x-height top: ascenders and descenders cross, the baselines do not.
  The face was identified letter by letter on the reference's "photography":
  each separate letter overlays this font's within a pixel at its own weight,
  and the horizontal terminals on e, s and a rule out Arial. Big words show no
  comma or full stop ("photography", not "photography,"); "!" and quotes
  stay, as the reference's "miss it!".
- Colour: big words alternate gold and magenta; a lock-up stacked under a held
  one is white. Each is one solid colour with no gradient across the word,
  recoloured every frame, pixel by pixel, by the brightness of the footage
  behind it, so the footage's texture and edges show through the letters as
  in the reference (Rahul 2026-12-12 kept this over one steady colour per
  lock-up). The gold `#FDC701` (`footage_tint`, as Blaze's red) goes from
  lemon (255, 240, 1) over dark footage through (250, 195, 2) to orange-gold
  (249, 171, 2) over bright. The magenta `#EB00B8` (`footage_lift`) moves
  toward a pale pink `#FD9FFA`: (252, 155, 250) over dark footage,
  (246, 95, 218) over mid, (247, 34, 199) over bright. Measured on every held
  frame of eight lock-ups, the footage under the letters inpainted from their
  surroundings, in true BT.709 colour.
- Lanes: a lock-up sits in the head lane, behind the person, when its sentence
  goes on for at least five more words, the next three of them talk words; the
  shot is far (the face at most 10% of the frame height: a close-up's head
  would hide the word; with no face there is no head to stand behind); and its big words have at least five
  letters (the head hides a few middle letters, as the reference's "lux_ry";
  "2027" would be lost). Its baseline is 20% of the face height below the top
  of the face, and it holds over those talk words, up to 2.5 s; a phrase picked
  meanwhile stacks in the chest lane, white. Any other lock-up sits in the
  chest lane, in front of the person: baseline at 58.5% of the height and at
  least an x-height plus 1.5% of the height below the chin. It ends when the
  next talk word starts, after a 0.6 s hold at most. The person matte runs
  only while a head-lane lock-up shows.
- Opening (`opening_head`, `_opening_group`): the video opens, as the
  reference does, on a lock-up behind the person from the first word
  ("I put these / 2 luxury"): the first sentence's first phrase that does not
  cross a cut and whose big words have five letters or more, in the head lane
  in any shot, close-ups included, held over the rest of its sentence (2.5 s at
  most) and gone by the next sentence's first word. With no face it also leaves
  for the next lock-up, and only a number can be its accent. It has both colours (`_opening_accent`): the big word is gold, and a
  magenta accent in big type stands after its small words. The accent is the
  phrase's number ("2", spoken numbers written as digits) or else the last
  content word of its sentence starting within 2.5 s in the same shot ("It was
  on the Baku." over "Tuesday"), which is then no lock-up of its own. The small
  words stack on two lines (the first half of them above: "I put" / "these"),
  0.57 of their size apart (further only when their letters would collide more
  than the reference's do, "And yes," over "I started", and then just clear of
  each other: `_clear_line_share`), right-aligned against the accent, which is 1.09 of
  the big size, overlaps the lines by 0.18 of their size and stands on the
  lower line's baseline; the block is centred. In a close-up it stands on the
  top of the person's head instead: only the lowest quarter of its x-height goes
  behind the head, and its top stays at least 3% of the height down. No talk
  word shows under the opener, so the plain caption starts once it leaves.
  When the head would hide more than 35% of the big word there
  (`_opener_is_lost`: "riding" read "ing" beside a head on the left), the opener
  is an ordinary chest lock-up instead: in front, no accent, its small words on
  one line, and the talk words go on after it. It still leans.
- Lean (`CardChoice.slant`): the opener's big words, that word when it comes
  back as a lock-up, and a lone adverb (-ly, or "fast") are slanted, exactly the
  words the reference leans ("luxury", "exactly", "fast"). They are set in
  Helvetica Now Display Black Italic (`LockupLayout.slant_font_key`), the
  heavier true italic of the reference's "luxury"; with a chosen big-word font
  they are that font slanted 10 degrees (`WordTransform.skew`). Other flat
  adverbs ("hard", "late", "quick") read as adjectives as often and stay upright.
- Build-up: a lock-up, the opener included, builds word by word as it is
  spoken: each small word 0.15 s before it is said (`small_early_seconds`, the
  first at the lock-up's start) and the big word and the opener's accent
  0.25 s before (`early_seconds`); except in the opener, a big word with small
  words comes at least 0.15 s after the start (`big_after_seconds`). The
  reference's opener shows "I put" at 0.03 s, "these" 0.20, "2" 0.33 and
  "luxury" 0.53, spoken at 0.16, 0.34, 0.62 and 0.86. Every piece lands at
  least 0.6 s (`hold_seconds`) before the lock-up leaves.
- Motion (`SlideMotion`): each word slides in from the left along the measured
  ease-out, 30.7% of the width for big words and half that for small ones, with
  a smear on its first two frames and a blur that clears over about four
  (`blur_seconds` 0.07; a faster one flickered from see-through to full
  colour), then finishes the slide crisp. A small word joining words already on
  its line slides in only across its word gap, so it never crosses them. While
  held the lock-up stays still; it leaves with a 0.1 s smear to the right (the
  reference cuts out on a whip transition of its edit).
- No opening fade (`opening_fade=False`), as Blaze.
- Footage edit (`FootageMotion`, planned by
  `_3_creative/motion/footage_moves.py`, executed by
  `_5_render/footage_edit.py` as timed FFmpeg filters): unlike Blaze, Luxe
  edits the footage on its cuts, as its reference's editor did. Cuts
  alternate, starting with a whip: a directional blur over the finished
  frames, captions included, up to 12% of the width on the cut frame and
  fading over 0.17 s each side; then a flash lifting the footage (not the
  captions) 55% of the way to white on the cut, gone in 0.2 s. The
  reference's zooms on one take are not reproduced. The edit is sealed with
  the compositor settings (`footage_edit`), so a replay repeats it. It also
  means Luxe cannot be delivered as a separate caption overlay
  ([outputs](INTEGRATION.md#outputs)). A video with no captions is returned
  unedited.
- Draft limits: phrases are picked from the transcript alone, so a clip
  matches the reference's rate but not its editor's choices (the reference
  also picks "they might miss it!", "story" and "home"); a picked phrase in
  the chest lane covers the talk words' line while it shows.

## Keyframe motion

`motion/keyframe_motion.py` describes motion as data: easing, keyframe tracks
on caption, line or word scope, speech-clock anchors, recipes ported from the
tscaps animation library, and presets (`kinetic_punch`, `soft_editorial`,
`line_rise_typewriter`, `ezra_entrance`, `pastor_fade`). `_4_layout/keyframe_sampling.py` samples a preset on
the compositor's overlay clock (`compositor.overlay_frame_clock`) into
frame-aligned states that keep the layout's geometry and word onsets.

A template opts in with `CaptionTemplateSpec.keyframe_motion`. Only the
templates `ezra` (`ezra_entrance`) and `pastor` (`pastor_fade`) do; every other template keeps its
layout reveal and exports bit-identically. For that template the pipeline
reserves the preset's motion extent in face-side placement, re-animates the
layout states before contrast/readability approval, and saves
`frame_exact_output` in the plan so fractional-rate sources composite on their
exact rate (replay uses the same clock).

Speech policy enforced by the sampler: a word is drawn from the frame the
export gives its reveal time, its composed opacity never starts below 0.5, and
numbers and emphasis words are never partially typed. Tracks may target the
last word (`last_word`/`non_last_word`) and may apply only to breathing points
(first caption, or after a 1 s speech gap) or only to ordinary captions
(`KeyframeTrack.when`); exclusive tracks are checked separately.

Status: in production; the final templates `ezra` and `pastor` use it.
