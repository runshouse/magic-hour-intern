# Caption engine architecture

`magic_hour_subtitles/pipeline.py:run_pipeline` is the production orchestrator.
Two entry points build its configuration: the command line (`cli.py`, started by
`__main__.py`), which calls it in process, and the JSON API (`api.py`), which
runs it in a separate process through `isolated.py`.
The numbered layers define ownership; understanding and speech work may be
interleaved as dependencies require.

```mermaid
flowchart TD
    Video --> Media[Layer 0: _0_media]
    Media --> Understanding[Layer 1: _1_understanding]
    Media --> Speech[Layer 2: _2_speech]
    Understanding --> Creative[Layer 3: _3_creative]
    Speech --> Creative
    Creative --> Normal[Normal contract]
    Creative --> Manual[Selected manual template]
    Normal --> Plan[CreativePlan]
    Manual --> Plan
    Plan --> Layout[Layer 4: _4_layout]
    Layout --> Approved[Approved execution states]
    Approved --> Render[Layer 5: _5_render]
    Render --> Output
```

`run_pipeline` only orchestrates. A canonical CreativePlan file goes straight
to replay; any other run passes one private `_PipelineRun` state through named
stage functions in `magic_hour_subtitles/pipeline.py`, in this order:

| Stage | Functions | Layer it calls into |
|---|---|---|
| Config resolution | `_resolve_run_config` | renderer style, route guards, explicit template |
| Media and speech | `_prepare_media_and_speech` | `_0_media` metadata/audio, `_2_speech` canonical speech plan |
| Understanding | `_understand_content`, `_resolve_caption_policy` | `_1_understanding` classification/profile; behavior, placement and template defaults |
| Creative style | `_resolve_visual_style` | `_3_creative` normal-mode guard, presets, typography, visual style plan |
| Layout and approval | `_plan_and_approve_layout` | segmentation, prominence, creative direction, placement (with recovery), CreativePlan compile/projection, `_4_layout` states, user colours, contrast, contextual palette, cut/readability safety, occlusion, then the template's own pass over the states (background cards, typing reveal, glow flash or karaoke pill) |
| Resolution trace | `_resolve_animation_policy`, `_print_resolution_summary` | animation policy label and log output |
| Sealing and compose | `_seal_creative_plan`, `_check_final_captions`, `_compose_output` | `_3_creative` plan sealing/save, `_4_layout` quality gate (reports, never blocks), `_5_render` through the sealed plan |
| Artifacts | `_write_artifacts` | SRT, occupancy and `PipelineDiagnostics` |

Visual analysis runs at most once, on demand (`_ensure_analysis_bundle`). The
stages share one ordered `creative_diagnostics` dict because it is sealed into
the CreativePlan provenance. Callers and tests still patch the layer functions
through their `magic_hour_subtitles.pipeline` imports.

Auto Designer is future work. It has no implementation or selection route.
Magic Hour HQ integration contracts and open questions are in
[INTEGRATION.md](INTEGRATION.md).

## Ownership and actual runtime path

| Boundary | Modules and responsibility |
|---|---|
| Entry points | `cli.py`, `__main__.py`: command line; `api.py`: versioned JSON requests, results and template catalog; `isolated.py`: one job per process with a hard timeout and cancellation; `provisioning.py`: model weights manifest, download and worker check ([integration](INTEGRATION.md)) |
| Media | `_0_media/ffmpeg.py`: probing, extraction, encoding helpers; `frames.py`: upright frame decoding; `identity.py`: source fingerprints |
| Understanding | `analysis_bundle.py`, `analysis_cache.py`, `vision.py`, `occupancy/`: shared evidence, subjects, faces, source text and forbidden regions; `content_classification.py`, `content_profile.py`, `semantic_genre.py`, `visual_genre.py`, `chromatic_profile.py`: what the video is about and its colours; `subject_saliency.py`: BiRefNet subject masks for focus placement; `person_matte.py`: the full-resolution person cut-out of the behind-the-person templates and its cache |
| Speech | `transcription.py`, `alignment.py`, `transcript_normalizer.py`, `canonical_speech.py`, `acronyms.py`, `censor_beeps.py`, chunkers and prominence/prosody: timed words and segmentation; `prosody.py` also owns audio decoding (`decode_audio_mono`, `audio_time_offset`) and `music_beats` (bass hits of a steady music bed, for templates that rank giant words by `beat_score`); `speaker_voices.py`: local voice-cluster `speaker_id` labels (templates with `character_colors`); `speech_cache.py`: the stored final speech plan a restyle of the same video reuses. The pipeline run decodes the soundtrack once (`_PipelineRun.mono_audio`) and computes music beats at most once (`music_beat_times`) for any consumer |
| Creative | `planning/caption_analysis.py`, `style/template_registry.py`, `style/template_adaptation.py`, `placement/`, `palette/` (incl. `scene_accent.py` per-shot accents and `character_colors.py` on-screen characters with one color each, CLIP from the local cache), `motion/` (keyframe motion; `footage_moves.py` plans edits to the footage on its cuts), `semantics/`, `typography/`: semantic/design decisions and policy safety |
| Plan | `creative_plan.py`, `planning/creative_plan_compiler.py`, `creative_plan_io.py`: canonical decision contract, projection, sealing, save/load |
| Layout | `layout.py` (`LayoutEngine` construction, public API, fitting, execution approval and the measured bottom safe-margin pass `enforce_bottom_safe_margin`) composes `caption_states.py` (`CaptionStateBuilder`: timed state, reveal-interval and pagination building) and `caption_geometry.py` (`CaptionGeometry`: measurement, line composition, positioning, containment, `resolve_word_scale`); `geometry.py` (spatial primitives, `is_portrait`), `text_measurement.py`, `keyframe_sampling.py`, `contrast_adapter.py`, `temporal.py` |
| Render | `renderer.py`, `compositor.py`, `footage_edit.py` (a sealed footage edit as timed FFmpeg filters), `export.py`: deterministic rasterization, compositing, encoding and validation; every final export is H.264 High yuv420p with `+faststart`, probed after encoding |
| Shared | `core/models.py`, `core/contracts.py`, `core/caption_rows.py`: shared data and row grammar |
| Orchestration | `pipeline.py` (stages) and `pipeline_support.py` (diagnostics printing, SRT export, coverage validation, GPU cleanup) |

Creative `style/` module map:

| Module | Owns |
|---|---|
| `template_registry.py` | Template identities, status lists and every per-template setting ([reusable settings](TEMPLATES.md#reusable-template-settings)) |
| `caption_style_presets.py` | Font, color, shadow/glow and readability-device primitives per preset |
| `template_adaptation.py` | Applying a template's settings to style, layout and caption plans |
| `*_treatments.py` | One text grammar each: `redline`, `stressed_headline` (Pastor), `isolated_word` (Ezra), `script_word` (Glow Script), `hush`, `balanced_row` (Sara, Swatch, Caret, Spotlight), `keyword_card` (background cards: Billboard, Skyline, Horizon, Blaze, Eclipse, Overdrive, Luxe) |
| `typing_reveal.py`, `karaoke_pill.py` | Caret's letter-by-letter typing; Spotlight's pill behind the spoken word |
| `caption_overrides.py` | User fonts, colours and border, and which controls each template allows |
| `readability.py`, `visual_style_plan.py` | Bounded readability support and the video-wide visual style plan |
| `platform_presets.py` | TikTok/Reels/Shorts platform defaults and safe areas |
| `renderer_style_defaults.py` | Default style definitions per renderer mode (dynamic, editorial, polished) and caption-behavior defaults |
| `content_style_policies.py` | Content categories, style families, placement policy types and podcast format rules |
| `approved_creative_styles.py` | Approved font pairings and effects for non-template (category-driven) creative styling |
| `style_behavior.py` | Runtime behavior of each caption style mode (`resolve_style_behavior`) |

The container end is the export duration contract, including a source whose AAC
priming/edit list advertises an end beyond decoded samples. Media probing uses
existing PyAV metadata for the precise duration when available, retaining
FFmpeg's displayed duration as a fallback. Compositing pads decoded audio with
silence to that end and caps output there; it preserves the picture frame clock
and caption onsets. Players retain the last picture during any short audio-only
tail. No speech is repeated or removed to repair the duration discrepancy.

Source-text occupancy shares the existing vision sampling pass. While a frame
is sampled, its luma at up to 960px is read for glyph blocks
(`FrameAnalysis.text_blocks`) and the lit picture without black bars
(`FrameAnalysis.lit_box`), then dropped: keeping that luma for every sampled
frame cost about 0.5 MB a frame, some 14 GB for an hour of 1080p. The analysis
cache stores the blocks, so its key carries the source-text detector version;
change the block logic, bump that version.
A cache hit replays the stored frame evidence at full float precision, so it is
bit-identical to a fresh analysis; only manifest identity fields are rounded to
keep cache keys stable. Changing the stored row encoding bumps the cache format
version, which changes the key and forces re-analysis.
YuNet's five landmarks use the sampled frame's coordinates. Head pose uses
frame-sized estimated camera intrinsics and an image-axis 3D reference;
non-finite, behind-camera or poorly reprojected fits fall back to the coarse
eye/nose ratio. This estimates screen-facing direction, not gaze or calibrated
pose accuracy. `vision-analyzer.v5` invalidates evidence from the earlier pose
algorithm without removing existing caches.
The default occupancy registry groups aligned glyphs with OpenCV and tracks
their time-bounded envelopes before placement. Layer 3 consumes these through
the existing face/text exclusions; Layer 4 retains measurement and fitting
ownership. Luma evidence is stripped from sealed compositor masks, so historical
CreativePlans retain their approved geometry and no inference runs on replay,
except the person matte of the behind-the-person templates, described under plan replay.

Speech alignment separates decoder word onsets from CTC letter-posterior peaks.
Connected speech uses decoder onsets; sustained 500–4000 Hz attacks after
pauses refine boundaries on a 5 ms clock, with a 250 ms search around the CTC
peak. This excludes bass music from the attack measurement. The attack is the
last rise before the CTC peak, so a previous word's echo inside the pause cannot
pull the onset early. CTC occurrence
evidence also checks short decoder words that absorbed a silent pause: a clear
sustained speech-band attack after a CTC-confirmed pause can delay their onset,
without moving connected speech or applying a global audio shift. A decoder
onset may not lead a confident CTC peak near its ASR span by more than 100 ms
(`MAX_ONSET_LEAD_SECONDS`, source `ctc-capped-whisper-onset`); Whisper otherwise
showed words up to ~0.5 s before they were spoken in connected speech and song.
After a pause of 1 s or more, a speech-band attack may move a word earlier than
its decoder onset by at most 250 ms: "Can" after a pause had latched onto an
earlier sound and showed 0.7 s early (film trailer, 2026-11-26).
A forced path must place every letter, so a word's first letter can land on a
stray sound before the word. When at most two leading letters (at most a third
of the word) are weak evidence (best probability under .6), a gap of at least
.5 s follows them and the audio in that gap sits 10 dB under the rest of the
word, the CTC onset is where the remaining letters start (`_main_onset`,
`STRANDED_*`). On 3,345 words from 30 saved transcripts (2026-11-25) two moved,
each about 1.2 s later; the weak-letter condition was added after the first run
also moved a clearly heard first "wasn't" of a repeat transcribed once. The
thresholds were set on those same clips, not on independent data.
Unpunctuated lyric transcripts, whose only structure is a capital at each line
start, get a full stop at every line end before sentence casing
(`transcript_normalizer.punctuate_lyric_lines`); punctuated speech is unchanged.
Both lyric punctuation and sentence casing (`normalize_sentence_case`: "I" and
sentence starts) run in `pipeline._capitalize_opening_word`, after the speech
plan is built and cached. The speech plan therefore keeps the decoder's case
and marks ("i", "and" after a full stop, unpunctuated lyrics); compare caption
words, not speech-plan words, with a rendered plan.
A transcript is lyrics (`is_lyric_transcript`) when almost nothing is
punctuated, or when a few marks (chant commas, a hallucinated "We'll be right
back.") sit among at least 3 unpunctuated lines opened by an everyday word
(`LYRIC_LINE_OPENERS`, never a name or "I"), 3% of its words. On 22 cached
transcripts (2026-11-19) only songs and a recited poem qualified. English
only, like the rest of this stage; other languages are unchanged. Lyrics skip
voice labelling: under music the voice model split one singer into 8 voices
(Kaiju No. 8 ending) or 7 (Coco, "Remember Me"), every turn mid-line, and
fingerprint similarity cannot tell that from real speakers (the Tom Holland /
Jay Shetty pair is closer, .63, than those false voices, .54-.64). CTC occurrence
drift beyond 200 ms is re-anchored locally. Speech timing disables destructive
VAD cropping and temperature fallback. The primary model is large-v3-turbo
(faster-whisper, CUDA float16); poorly supported English spans route to
deterministic 30-second windows of the same cached model on CPU/int8, with no
download.

These decoder settings differ from Magic Hour's production subtitle worker,
which uses the same model with VAD on and library defaults. Compared on the
music-heavy clips `spider_man_vs_smart_hulk`, `real_steel` and
`infinity_war_park_fight` (2026-11-01), the worker settings kept fewer words
(134/51/126 versus 147/73/153), dropping lines under music such as "Save your
breath", "Get him!" and "I'm being beamed up". The current settings are kept,
except language: like the worker, the default `language="auto"` detects it
with Whisper on the first 30 seconds of VAD-kept speech (the unfiltered
opening when VAD keeps nothing), so an instrumental intro cannot decide it.
The detected code is the plan's `language` and drives the English prompt,
CTC alignment, recovery and sentence casing, which stay English-only. An
explicit `--language` code skips detection. Supplied timed words have no
detection and default to English. A video with no audio stream transcribes
generated silence of its length, so it exports with no captions like a
silent soundtrack.
Transcribing a Demucs vocal stem instead of the mix recovered extra dialogue
on `infinity_war_park_fight` but invented lyrics from the `real_steel` crowd
chant, so separation is not used. Recovery
replaces a primary phrase only when recovery words overlap its time interval;
primary phrases in gaps remain, including when recovery returns no words.
Recovery decodes only its fixed 30-second windows, so a primary phrase that
crosses a window edge keeps its words outside every window (Spider-Man vs Hulk:
"Both fighting a losing battle against the" before the 30 s block).
Inside a window, primary words in a gap of at least 2 s between recovered
words (`RECOVERY_OMISSION_SECONDS`) also remain: unpunctuated sung lyrics with
no pause form one long phrase, and the recovery decoder can skip half a minute
of it (Kaiju No. 8 ending, 2026-11-19: 29.8-61.5 s heard by the primary only;
83 of 178 primary words were lost before this rule). Shorter gaps belong to
the recovery's own phrasing, so the two decodes never interleave.
A complementary VAD pass can refine an omitted utterance when the unfiltered
primary decode agrees on at least three words and half its tokens at the same
time. VAD-only utterances are not added. Competing decodes at the same occurrence
retain recovery authority, with one exception: a recovery word under .8
confidence that stands one-for-one where the primary and VAD decodes both hear
another word at .9 or more gives way to that word
(`canonical_speech._restore_agreed_substitutions`; "Bye-bye." had replaced
"further." at the end of a 30 s block on a vlog). A run of two or more such
recovery words gives way the same way when the primary reads it with the same
number of words, starting and ending within 350 ms
(`RUN_EDGE_TOLERANCE_SECONDS`), and every word in it meets those confidences
("I mix" for "I'm excited" on a cooking video, where the merge then also kept
"excited" beside "mix"). The word count never changes. Recovered words that are the primary's word at the same occurrence (350 ms)
keep the primary's punctuation and case. If the VAD decode heard such a word
there too, its confidence is at least the lower of those two views, so recovery
doubt alone cannot delete it (the "I" of "Can I lie?"). English transcription without a caller
prompt uses a style-only punctuated prompt (`transcription.DEFAULT_ENGLISH_PROMPT`):
with previous-text conditioning disabled, large-v3-turbo otherwise writes
unpunctuated lower case, and caption chunking needs sentence punctuation. A
caller prompt replaces it; the provenance fingerprint records the prompt used.

Inside a recovery window, a primary word the recovery decode left out also
stays when the VAD decode heard the same word within .35 s of it and nothing
recovered overlaps or repeats it (`canonical_speech._merge_recovery_words`).
When both views are at least .8 sure, a recovery word that only clips its edge
(under half of the shorter word) does not hide it either ("in human" between a
stretched "revolution" and "history").
Without this a short phrase both other decodes heard, in a pause too short to
count as an omission, was deleted ("Step one," on an interview clip). The
missed-speech recovery cannot see such a loss when the remaining gap is under
its 1 s minimum.

Whisper can split one written word into two tokens ("26" "%", "next" "-gen",
"o" "'clock").
`transcription._segment_words` joins the second to the first only when it has
no leading space, starts within 50 ms (`CONTINUATION_MAX_GAP_SECONDS`) and is
either a percent sign after a digit, a hyphen followed by letters or digits, or
an apostrophe followed by letters.
Without this the "%" was dropped and the hyphen halves showed as two words.
Other tokens, including spaced dialogue dashes and scripts written without
spaces, are untouched.

The final words never share an onset: a word that starts within 50 ms
(`canonical_speech.MIN_ONSET_GAP_SECONDS`) of the previous word's onset starts
50 ms after it, and the previous word ends no later than that (`separate_stacked_onsets`,
the last word-timing normalization stage, also for supplied words). The word moves only if
it keeps 50 ms of its own; `asr_start` keeps the decoder's stamp. A decode had
put "I" and "had" both at 3.10 s, so Overdrive's one-word card for "I" was cut
off by the next card before a frame and never drawn.

Swear words are never censored: no stage filters profanity, and every
decode suppresses the vocabulary tokens that hold "*"
(`transcription._spelled_out_suppression`, 12 tokens such as "**"), because
Whisper learned from starred subtitles and otherwise writes "f**k" for a swear
it clearly hears (Rahul 2026-11-29: captions stay uncensored). Audio that was
already censored is captioned "***" (`censor_beeps.mark_censor_beeps`, the
final normalization stage, real audio only; founder 2026-11-28). A censor beep
is found from the soundtrack alone, never from a word list: one frequency
between 700 Hz and 2.5 kHz holding most of the frame's energy for at least
0.12 s (`find_censor_beeps`). Whatever covers more of the beep decides: a word
heard over it (Whisper's guess at the bleeped word) shows as "***" with its
punctuation, and a gap of at most 1 s inside a sentence (the first word does
not end one) receives a new "***" word. A ding or a glass clink in a pause
touches neither and stays silent. On `emma_watson_cocktails_3min` the 1 kHz beep in "wake me up and ___
me up" (17.3 s) became "***"; two sound-effect tones in 2-3 s pauses after
"taste test." and "espresso martini." were left alone, and six other clips
(speech, songs, anime, engine noise) had no tone at all.

Whisper can also skip a line in the middle of a clip. For English caption
timing, every stretch of at least 1 s where voice activity detection hears
speech that no word covers (`transcription.speech_gaps`) is decoded on its own
with the same settings (`transcription._recover_gaps`). A segment is added only
at the opening recovery's confidence (-0.6), without repeated-text output
(compression ratio at most 2.4) and when it is not a piece of the prompt;
existing words never change. On 11 flagged stretches from six clips
(2026-11-25) it added one real line, a spoken countdown, and nothing else:
made-up text scored -0.68 to -1.30, and a long growl was rejected as repeated
text. The cutoffs come from those same clips. Plain subtitles, other languages
and the recovery pass's VAD decode do not use it. Each flagged stretch costs
one extra short decode. Across all 32 input clips it added text on four: the
countdown and three additions not yet checked by ear.

With the prompt, Whisper can start its first segment after a short opening
line by another voice (Tom Holland clip: "Close to them." at 0.0-0.5 s, first
segment at 0.6 s). When at least 0.3 s precedes the first word and voice
activity detection hears at least 0.15 s of speech there, that stretch is
decoded again on its own with the same settings (`transcription._recover_opening`).
Short music openings make Whisper invent text or echo its prompt ("No. Well,
okay."), so only segments with average log probability of at least -0.6 that
are not a piece of the prompt are kept. On the 26 evaluation clips this adds
"Close to them." to the Tom Holland clip and nothing anywhere else; the
words after the first decoded word never change. Every run also records
`speech_without_words`: stretches of at least 1 s where voice activity
detection hears speech that no final word covers, as a review report of
possibly missed lines (music can register as speech, so nothing is deleted
or recovered from it). A recovery run of four or more identical consecutive
tokens ("no, no, no, no" over music) is rejected only when the primary decode
does not also repeat that token at least four times at the same occurrence
(350 ms timing tolerance). Agreed repetitions stay. Rejected runs are recorded
in rejected words; only individual primary/VAD words intersecting their time
intervals are suppressed, preserving the rest of each phrase.
A rejected run of 10 s or more is decoded again from fixed later points, 5 s
apart, at temperature 0 (`transcription._redecode_after_loop`): shouting at the
start of a window can hold the decoder in one word over later dialogue (a comedy
short lost its closing lines this way, 2026-11-26). The first restart that does
not repeat itself supplies the words inside the rejected span
(`redecoded_words`); segments under -1.0 average log probability are dropped,
and when every restart repeats itself nothing is added.
Stretched
decoder words receive a contextual timing check; matching crops may refine
timestamps but cannot introduce transcript tokens. The original audio remains
the alignment and export source. Segment gating
requires both no_speech_prob >= 0.6 and avg_logprob <= -1.0. Unsupported words
require weak decoder and CTC evidence plus weak utterance context before deletion;
CTC below 0.1 always disqualifies a Redline accent, including semantic fallback.
Canonical provenance records primary/effective runtime, recovery windows, segment
decisions, rejected words and speech without words. The sealed CreativePlan retains this audit.
Speaker labels also constrain segmentation: unknown words do not erase the
preceding known speaker, and a subsequent different known speaker starts a
new utterance. `chunking_rules.has_speaker_change` keeps micro-caption merges,
flash guards and phrase repairs from mixing known speakers; word text and
clocks remain unchanged. This applies to supplied labels and local voice labels.
Every manual template seals frame-exact compositing
into the plan so fractional-rate exports and replay share one caption clock.

For Redline, `prominence.py` measures word RMS, a 40 ms/10 ms pitch contour,
and duration per estimated syllable on the same normalized media clock. It ranks
within sentence/breath groups from `caption_chunker.py`, across visual blocks;
RMS and pitch contours are detrended before scoring (35% duration, 35% pitch,
30% RMS). The last content word gets a 0.02 nuclear-accent lead; function, degree and honorific
words require a 0.10 lead over content words. Unavailable audio uses a recorded
semantic fallback. Templates with `acoustic_phrase_stress` take each phrase winner
(`semantics/acoustic_phrase_stress.py`); Redline's visual owner, `redline_treatments.py`, then applies
the shared content-keyword cadence: supported content and role/passion subjects
take priority over generic stress, and quiet display blocks receive a meaningful
accent at least every two blocks when supported words are available. Standalone
contrast beats remain. Added or replaced semantic accents use normal accent
strength, never the previous word's acoustic hero score. The speech scorer and
other templates retain their existing acoustic policy.

Manual CREATIVE prepares media, builds the analysis bundle and canonical speech
plan, analyzes captions, resolves the explicit template, adapts its grammar with
measured context, and calls `compile_creative_plan`. Decisions are projected through
`creative_plan_to_layout_input`. Layout builds states; contrast/readability, subject
regions, cut-tail trimming and containment approval complete before
`finalize_creative_plan` seals execution. `compose_creative_plan` executes those
approved states through the normal compositor.

Templates with keyframe motion (currently
`ezra` and `pastor`, see [TEMPLATES.md](TEMPLATES.md)) re-sample the layout
states with `_4_layout/keyframe_sampling.py` before contrast/readability approval,
so approval and the sealed plan see the animated states. The overlay frame clock
has one owner, `_5_render/compositor.py:overlay_frame_clock`; exact rational frame
rates come from `_0_media/ffmpeg.py:exact_frame_rate`.

NORMAL follows the same media/speech/analysis foundation. It suppresses creative
style/category overrides, uses `normal-subtitle`, produces the current plan/layout
execution contract, and uses the existing renderer. Its forbidden-occupancy safety
escape is described in [PLACEMENT.md](PLACEMENT.md).

## Plan authority and replay

`creative_plan.v1` is a persisted schema identifier, not a product generation.
Approved artifacts retain typography, motion, layout, intervals, safety records
and applicable compositing evidence. Bundled registered fonts are fingerprinted
and validated. Source identity and artifact checksum are checked.

A template that edits the footage itself on its cuts (Luxe: whips, flashes)
seals the edit as plain tuples under the compositor's `footage_edit` setting;
`compose` turns it into timed FFmpeg filters (`_5_render/footage_edit.py`):
flashes on the source picture before captions, the whip blur at the end of
the final graph, on both a fresh render and a replay.

At pipeline entry, canonical saved plans are detected before ASR, alignment,
vision or inference. `creative_plan_replay.py:render_from_creative_plan` validates
the artifact, restores states and calls the same compositor. It does not select
a new template or restyle captions. Missing fonts, changed source content,
tampering and unsupported execution primitives fail clearly.

**Exception: behind-the-person templates.** `billboard`, `skyline`, `horizon`, `blaze`,
`eclipse` and `luxe` seal
`dense_person_matte` and `person_matte_backend` into the compositor settings
instead of the matte itself, so replay constructs `DensePersonMatte` and re-runs
YOLO (and SAM 2 with BiRefNet for `sam2`) on the source, unless the restyle
cache (`person_matte_provider`, see [integration](INTEGRATION.md)) already
holds this exact matte. A replayed behind-the-person render without it costs inference time
and GPU memory, and may differ slightly if the model weights or device change. Replay checks the local weights first and
raises `MissingCreativePlanAssetError` naming the missing files instead of
letting Ultralytics download them. The plan never embeds the matte: the
restyle cache persists it under `person_mattes/` (`CachedPersonMatte`, format
`person-matte-cache.v1`), so a replay on the machine that rendered the video
skips inference while a replay elsewhere re-runs it.
Unsealed older canonical plans retain reconstruction compatibility. Older contextual
files retain a loading adapter and may require ordinary speech preparation; they
are not sealed execution artifacts.

Legacy progressive-reveal exports composite on a filled 30+ FPS clock and convert
to fractional source rates at encode. New progressive exports seal the compositor flag
`frame_exact_output`, which composites directly on the exact rational source rate
instead, keyword-card (headline block) exports included since 2026-12-05.
Behind-subject compositing without headline blocks rejects it. Non-progressive
templates opt in through `CaptionTemplateSpec.frame_exact_export`.
New exports also seal `exact_source_rate`, which applies the same rule to
whole-number rates: a 24 or 25 FPS source exports at its own rate instead of
being filled to 30 with repeated frames. Plans sealed without it replay on the
30 FPS clock their states were approved on.
New progressive exports additionally seal `causal_word_reveal`: sparse state
boundaries round forward to the first output frame at or after onset, including
the difference-blended glyph stream. A word cannot bypass its canonical onset
through an earlier alignment timestamp. Both flags are sealed in compositor
settings; older saved plans retain their original clocks on replay.

The export contract is constant-rate, including for VFR inputs. The source `fps`
filter consumes decoded presentation timestamps before overlay, filling dropped
frame gaps without changing the audio clock. Probed average FPS is not a frame
timestamp. Fixtures must verify actual decoded PTS gaps, picture identity,
caption onset/removal and audio duration: sub-frame jitter can quantize away.
Unusual non-NTSC rates still retain the reported decimal precision; the snap
helper cannot recover an arbitrary rational from rounded metadata. Original VFR
frame counts are not preserved by this intentionally filled CFR export.

## Template emphasis and colour

Captions are designed by the selected template; no language model designs
or styles them (the optional AI caption planner and AI palette were removed on
2026-11-14). Speech transcription, alignment, scene/face analysis and the
person matte use their own models.

Template emphasis is deterministic: Redline combines measured acoustic stress
with content-word selection; Sara and Glow Script use the shared phrase-keyword
selector in `planning/caption_analysis.py`. It covers each two-phrase window
with content emphasis when possible, and emphasizes at least half the phrases
when meaningful content permits. Role/identity and passion statements take
priority over spacing limits; no closed job-title dictionary is needed.
Selected words receive an explicit visible accent treatment; filler-only
phrases stay plain. These guards do not rewrite words or their timing.

Sara, Pastor, Redline and Spotlight additionally label voices before segmentation and resolve
accent colors after emphasis styling, before placement and plan sealing (Redline
from characters only; the others also from the shot). Caret takes shot colors
without voices or characters. These
local passes are enabled by the template. Only authored accent colors change.
The sealed word styles and safety diagnostics preserve the decisions for
replay; missing optional model support exposes a warning and the recorded
fallback. [Sara's contract](TEMPLATES.md#sara-tscaps-reference-recreation)
owns the priority rules, model requirements and acceptance limits.

`PipelineConfig.profile_content` profiles the transcript and sampled frames
(creative and content-style profile) even without a content category; the
JSON API and the CLI turn it on, and `run_pipeline` callers choose it.

Engine diagnostics use package logging with no library console handler. The
frame-analysis, speech and person-matte caches share `MAGIC_HOUR_CACHE_DIR`
(see [integration](INTEGRATION.md)); the frame-analysis folder can also be set
through `VisionConfig.cache_dir`, the CLI or `MAGIC_HOUR_VISION_CACHE_DIR`.
Location is excluded from analysis identity.

Occupancy failures remain nonfatal and logged. The analysis builder additionally
reports per-detector errors, preserves healthy evidence, and records identities
only for successful detectors. Pipeline occupancy diagnostics distinguish
successful empty evidence from unavailable/degraded detection through `available`,
`degraded`, `error` and `detector_failures`; this does not change caption geometry
or historical plan replay.

## Protected migrations

There is one production orchestrator and renderer. Internal classic/editorial/
polished behavior remains for compatibility/regression coverage; consolidation
requires old unsealed replay and output-equivalence proof.
`StyleConfig.caption_style_mode` (`CaptionStyleMode` in `core/contracts.py`)
is the only selector of these runtime capabilities; product modes are
`SubtitleMode.NORMAL` and `SubtitleMode.CREATIVE`. Plans sealed before this
field stored it as `style_v1/style_v2/style_v3` booleans (plus a no-op
`CaptionStyle.style_v1`). `creative_plan_io._upgrade_legacy_style_fields`
maps them while decoding the execution payload; the raw payload and its
fingerprint are unchanged, so such plans replay byte-identically. Delete the
adapter once no retained sealed plan carries those fields (verify by loading
every retained plan without it).
The dynamic-style hero word is `CaptionPlan.dynamic_hero_index` (chosen by
`caption_analysis.select_dynamic_hero_index`). It needs no decode adapter:
sealed plans never encode a `CaptionPlan`, only its resolved lines, word
styles and render states.

The CLI offers the manual templates of
`MANUAL_TEMPLATE_IDS` ([TEMPLATES.md](TEMPLATES.md)) and Normal. Older preset
definitions (`clean-editorial`, `podcast-short-*`, the automatic font pairings
such as `social_playful`) are not selectable templates: they drive the
automatic creative route used when no template is chosen, and several manual
templates inherit their defaults. Removing them needs that route retired and
their inherited values materialized first.

Deferred migrations, each blocked on separately approved behavior evidence:

1. **Preset data:** see above.
2. **Renderer branches:** internal classic/editorial/polished branches
   remain until unsealed-replay equivalence fixtures exist; sealed replay
   stays authoritative.
3. **Benchmark tooling:** some helpers still accept historical metadata names.

The retired short-form renderer and evaluation-only DesignSystem executor are
removed. Active podcast format/placement/stability policies remain in the common
pipeline. Placement collision metrics live in `scripts/benchmark/placement_metrics.py`; production does not depend on scripts.
