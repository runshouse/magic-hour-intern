# Integrating the caption engine

How another application (Magic Hour HQ) drives this repository today, what it
can rely on, and which contracts still need confirmation against HQ. Everything
under "Current contract" is verified in this repository; everything under
"Open questions for HQ" is an assumption until HQ's code is available.

## Start here

The shortest path from a fresh GPU machine to captioned videos in a backend:

1. **Set up the worker.** Install the engine from this repository (README
   quick start), run `python -m magic_hour_subtitles.api provision`, then
   `... check`. Every final template should report `ready`
   ([Worker setup](#worker-setup)).
2. **Build the picker.** `... catalog` lists templates, their looks, the
   controls users may change and the fonts they may pick.
3. **Render.** Send `render-request.v1`; read `render-result.v1`. Deliver when
   `status` is `ok`; show `error.message` otherwise ([JSON API](#json-api-recommended-for-a-backend)).
4. **Watch the flags.** `warnings` and `quality` say when a render needs a
   person to look at it (missed speech, a failed quality gate, a CPU fallback).
5. **Restyle cheaply.** A second render of the same video reuses speech and
   the person matte when the workers share `MAGIC_HOUR_CACHE_DIR`.
6. **Accept the worker.** `python -m scripts.diagnostics.verify_worker_renders --video clip.mp4`
   renders every template, look and user control through the JSON API and
   checks the refusals; it exits 0 only when all pass ([Worker setup](#worker-setup)).
7. **Measure.** Run `scripts/benchmark/worker_speed.py` on a real clip to size
   timeouts and GPU count ([Sizing and limits](#sizing-and-limits)).
8. **Decide** the [open questions](#open-questions-for-hq), especially model
   and font licences.

## Current contract

### Entry points

| Entry | Use |
|---|---|
| `magic_hour_subtitles.api.render(request) -> result` / `python -m magic_hour_subtitles.api render` | Versioned JSON boundary for a backend ([JSON API](#json-api-recommended-for-a-backend)) |
| `magic_hour_subtitles.pipeline.run_pipeline(config, *, video_info=None, progress_callback=None, diagnostics_callback=None) -> Path` | In-process Python API; returns the final MP4 path |
| `magic_hour_subtitles.isolated.run_pipeline_isolated(config, *, timeout_seconds, should_cancel=None, progress_callback=None, diagnostics_summary=None, diagnostics_callback=None, log_callback=None) -> Path` | Same job in a spawned process with a hard timeout and cancellation (see below) |
| `python -m magic_hour_subtitles INPUT -o OUTPUT [options]` / `magic-hour-subtitles` | CLI; builds the same `PipelineConfig` (`magic_hour_subtitles/cli.py`) |
| `PipelineConfig(..., creative_plan=<plan.json>)` / `--creative-plan` | Replay a sealed plan with no ASR, alignment, vision or model calls (except the behind-the-person templates, which re-run the person matte: [plan replay](ARCHITECTURE.md#plan-authority-and-replay)) |

A minimal template run from Python:

```python
from magic_hour_subtitles.core.contracts import CaptionStyleMode
from magic_hour_subtitles.core.models import LayoutConfig, PipelineConfig, StyleConfig
from magic_hour_subtitles.pipeline import run_pipeline

config = PipelineConfig(
    input_video="in.mp4", output_video="out.mp4",
    style=StyleConfig(caption_style_mode=CaptionStyleMode.DYNAMIC),
    layout=LayoutConfig(position="bottom-center-safe"),
    dynamic_captions=True, subtitle_mode="creative",
    caption_style_preset="sara",          # any id in MANUAL_TEMPLATE_IDS
    profile_content=True,                # as the JSON API and CLI do
    whisper_device="cuda", whisper_compute_type="float16",  # or "cpu", "int8"
)
final_path = run_pipeline(config)
```

`PipelineConfig.__post_init__` validates and normalizes options and raises
`ValueError` for invalid combinations before any model work.

### JSON API (recommended for a backend)

`magic_hour_subtitles.api` is the versioned JSON boundary. A backend in any
language needs only these calls:

| Call | Command line | Returns |
|---|---|---|
| `template_catalog()` | `python -m magic_hour_subtitles.api catalog` | `template-catalog.v1`: every offered template with `status`, `revision`, `looks`, `default_look`, the `controls` users may change, `needs_person_matte`, and `available` (with the reason when this worker cannot run it), plus the `fonts` users may pick |
| `render(request)` | `python -m magic_hour_subtitles.api render REQUEST.json [--result RESULT.json]` | `render-result.v1` (exit code 0 only when `status` is `ok`) |
| `request_schema()`, `result_schema()` | `python -m magic_hour_subtitles.api schema request\|result` | JSON Schema, generated from the validator's own field table |
| `provisioning.check()` | `python -m magic_hour_subtitles.api check` | `worker-check.v1`: GPU, FFmpeg, every model and package, and per template `ready`, `degraded` or `unavailable` with reasons (exit code 0 only when every final template is ready; see [Worker setup](#worker-setup)) |

A request needs four fields; everything else has a default:

```json
{"schema": "render-request.v1",
 "input_video": "/jobs/123/in.mp4",
 "output_video": "/jobs/123/out.mp4",
 "template": "pastor",
 "look": null,
 "overrides": {"highlight_font": "anton", "highlight_color": "#00C2FF"},
 "platform": "reels",
 "language": "auto",
 "words_file": null,
 "export_srt": true,
 "device": "cuda",
 "timeout_seconds": null,
 "max_video_seconds": null}
```

Calling `render` from Python starts each job in a fresh process (`spawn`),
which re-imports the caller's entry script. Guard it, or every job re-runs
your script:

```python
from magic_hour_subtitles import api

def main():
    result = api.render({"schema": "render-request.v1", "input_video": "in.mp4",
                         "output_video": "out.mp4", "template": "sara"})
    print(result["status"], result["error"])

if __name__ == "__main__":
    main()
```

The `render` command needs no guard.

`render` validates the request, checks that the worker has the template's
fonts and model weights, then runs the job through `run_pipeline_isolated`
(hard timeout, cancellation through `should_cancel`, progress through
`progress(stage, done, total)`). It never raises for a job problem; the result
carries `status` (`ok`, `failed`, `cancelled`, `timed_out`) and, on failure,
`error.code` with a sentence saying how to fix it:

| Code | Meaning |
|---|---|
| `INVALID_REQUEST` | The request does not match `render-request.v1` |
| `UNKNOWN_TEMPLATE`, `UNKNOWN_LOOK` | Not in the catalog |
| `INVALID_OVERRIDE` | Unknown font, malformed colour, or a control the template does not allow |
| `TEMPLATE_UNAVAILABLE`, `MODEL_MISSING` | This worker lacks a font or model weights the template needs |
| `INPUT_NOT_FOUND`, `INPUT_UNREADABLE` | The input video is missing or is not readable video |
| `INPUT_TOO_LONG` | The video is longer than the request's `max_video_seconds` (refused before any model work) |
| `TIMEOUT`, `CANCELLED` | The job hit `timeout_seconds` or was cancelled |
| `RENDER_FAILED` | The engine failed; the message carries its error |

A successful result, here a Spotlight render with a pill colour (real output, paths shortened):

```json
{"schema": "render-result.v1",
 "status": "ok",
 "engine_version": "0.1.0",
 "output_video": "/jobs/123/out.mp4",
 "srt": "/jobs/123/out.srt",
 "plan": "/jobs/123/out.creative-plan.json",
 "template": "spotlight",
 "look": null,
 "overrides": {"highlight_color": "#FF2D55"},
 "video_seconds": 10.385,
 "elapsed_seconds": 13.365,
 "words": 34,
 "speech_without_words": [],
 "quality": {"passed": true, "outside_frame": [], "unshown_words": [], "undrawable_words": []},
 "reused": ["speech", "analysis"],
 "warnings": [],
 "error": null}
```

It gives the paths of the video, `.srt` and sealed
`.creative-plan.json`, the video length, the number of captioned words, and
`speech_without_words` (detected speech no caption covers) with matching
`warnings`, including a speech model that fell back from CUDA to CPU, and
`reused`: the cached work (`speech`, `analysis`) the render did not repeat.

**Quality gate.** Every creative render checks its sealed plan before
compositing (`check_final_captions` in `_4_layout/layout.py`) and reports
`quality`: `passed`, `outside_frame` (start times of settled captions whose
text leaves the frame), `unshown_words` (`[word start, word]` spoken but
never drawn) and `undrawable_words` (`[state start, word, missing characters]`
drawn with a face that has no glyph for them, so they show as empty boxes or
nothing; there is no fallback face). Across the 461 sealed plans of current templates in this
repository (2026-11-12), no caption left the frame and every spoken word was
drawn, except one Overdrive render of a Hindi song whose speech had been
misheard as dozens of stacked zero-length "Well, no." captions: the case the
gate exists to catch. A failure is an engine or speech fault: the video is still
delivered (`status` stays `ok`) with a "Quality gate failed" warning, and HQ
decides whether to hold it for review. The gate costs under 1 s a render.
Text near faces is not judged: face boxes reach from hair to neck, and a box
test flagged reviewed renders that set text under the chin.

The JSON path and the command line build the same run: both take their style
and layout from `api.build_style_and_layout`, and a test requires their
`PipelineConfig` to match field for field (a JSON render of Sara on the
YouTube interview was 1,049 of 1,049 frames identical to the command-line
render).

### Inputs

- **Video:** a local file path. Audio is extracted from the same file; there is
  no separate audio input. Any FFmpeg-decodable container works; VFR sources are
  exported constant-rate (see [Architecture](ARCHITECTURE.md)). Uploads that
  are not a plain upright MP4 are handled, not refused (`tests/test_media_inputs.py`):
  - A phone clip stored sideways with a rotation tag is analysed and exported
    upright, with the tag removed (`_0_media/frames.py:open_video_capture`,
    `ffmpeg.source_preparation_filters`).
  - An odd width or height loses its last column or row, because H.264 4:2:0
    needs even sizes: 853x480 exports as 852x480.
  - A recording with no duration header (browser `MediaRecorder` WebM) is
    measured by reading its packets.
  - Size, frame rate, duration and rotation are read from the video stream
    itself, never from the file name or metadata such as a title.
- **Transcript:** `transcript_path` is an optional *script* used to correct the
  ASR words and their alignment; ASR and alignment still run.
- **Timed words:** `timed_words_path` (`--timed-words`) replaces ASR with words
  timed elsewhere, in seconds on the source media clock:

  ```json
  {"schema_version": "timed-words.v1",
   "words": [{"text": "Hello", "start": 0.12, "end": 0.48, "confidence": 0.98}]}
  ```

  `confidence` (0-1) and a non-empty string `speaker_id` are optional.
  Different supplied speaker IDs are hard caption boundaries, including during
  short-caption merging. Detected shot cuts and explicit dialogue markers also
  partition caption groups; this is not acoustic diarization of off-screen voices.
  A cut inside a sentence splits it only when the clause fragments on both
  sides last at least 0.8 s (`chunking_rules.MIN_CUT_GROUP_SECONDS`); a cut
  after clause punctuation always splits. Fast edits such as trailers otherwise
  flash one-word captions.
  Words must be non-empty and ordered with
  `0 <= start <= end`, otherwise a `ValueError` names the offending word. The
  words are still acoustically aligned to the audio (English), but they are
  authoritative content: no script correction, recovery decode or low-evidence
  deletion changes them. It cannot be combined with `transcript_path`. The
  plan's speech provenance records `asr_engine: "supplied"` and the file's
  sha256 (`supplied_words_hash`). Re-aligning words that were already aligned
  moved onsets by about 19 ms (under one frame) on the Tom Holland window.
  Accented Latin spelling is decomposed for the English acoustic vocabulary.
  Unsupported-script or symbol-only words raise `ValueError` asking for their
  spoken English spelling; unrelated letters never stand in for acoustic evidence.
  Automatic English display text corrects sentence starts and the pronoun `I`
  without rewriting speech. Supplied/script spelling and canonical ASR provenance
  remain authoritative; caption wrapping alone never starts a new sentence.
- **Template:** `caption_style_preset` takes a template id from
  `magic_hour_subtitles/_3_creative/style/template_registry.py:MANUAL_TEMPLATE_IDS`
  (catalog and status in [TEMPLATES.md](TEMPLATES.md)). Each template seals
  its current revision (`revision` in `api.template_catalog()`); Sara's color
  attribution was accepted on 2026-10-29 at revision 5. Existing plans retain their sealed revision.
  Billboard (both looks), Skyline, Horizon, Blaze, Eclipse and Luxe draw type behind people
  (`needs_person_matte` in the catalog), so a worker offering them needs the `person-matte` extra and the local SAM 2.1 and BiRefNet weights;
  without them the export fails. Expect them to take several times longer than the other templates.
- **Template variant:** `template_variant` (`--template-variant`) picks one of a
  template's named looks (`CaptionTemplateSpec.variants`); None uses its
  first. One template has variants today: Billboard (`one-word` default,
  `classic`). Swatch's `chaotic` and `swatch-colours` looks were removed
  on 2026-11-28 (founder: one look); a request naming one fails as an unknown look.
  An unknown name, or a variant without a template, raises
  `ValueError` before any model work. The sealed plan carries the chosen
  look's style, so replay needs no variant.
- **User overrides:** `caption_overrides=CaptionOverrides(font=..., highlight_font=...,
  text_color=..., highlight_color=..., border_color=...)` (CLI `--override-*`)
  changes a template's fonts, colours and outline; every field is optional and
  None keeps the template's choice. Fonts are ids from
  `caption_overrides.OVERRIDE_FONTS`, colours `#RRGGBB`. Each template allows
  only the controls that fit it (`caption_overrides.supported_overrides(spec)`;
  table in [user overrides](TEMPLATES.md#user-overrides)); anything else raises
  `ValueError` naming what it allows, before model work. Overrides combine with
  `template_variant`, and the sealed plan carries the result.
- **Platform safe areas:** `platform` (`tiktok`, `reels`, `shorts`).

Sara's character-color pass is local. An established visible speaker's color takes priority; an
identified character with no usable color, or ambiguous speaker evidence,
retains gold. Shot color is used only when no character is identified.
The optional `speaker-voices` package extra supplies ONNX Runtime; WeSpeaker
weights and cached CLIP weights must be provisioned separately. Missing voice
support leaves supplied labels intact; missing CLIP support falls back to shot
colors. See [Sara](TEMPLATES.md#sara-tscaps-reference-recreation) for model paths,
color thresholds and remaining acceptance limits.

### Outputs

- The MP4 at `output_video`: H.264 High, yuv420p, `+faststart`, source audio
  preserved. It is encoded into a staging directory beside the target, validated,
  and only then moved onto `output_video`.
- `<output>.creative-plan.json` for creative runs: the sealed CreativePlan
  (`creative_plan.v1`) with words, timings, typography, placement, approved
  states and source identity. It is the caption metadata and timing contract;
  replaying it through `creative_plan` renders the same approved geometry.
  Sara also seals its chosen word colors and the `scene_accent`, `characters`
  and `speaker_voices` safety diagnostics. Replay uses those colors without
  running character or voice inference again.
- `<output>.srt` when `export_srt=True`.
- `diagnostics_callback` receives a `PipelineDiagnostics` (`magic_hour_subtitles/core/models.py`)
  with the timed words, caption plans, placement plans, occupancy and analysis
  cache diagnostics, and the creative plan.
- **Difference blend mode contract:** Words sealed with difference blending
  evaluate `$|Pixel_{video} - Pixel_{text}|$` directly in the FFmpeg filtergraph
  against decoded video frames, so they cannot be pre-rendered into a standalone
  transparent alpha stream. Overdrive's ordinary words use it, so an Overdrive
  export must be composited by this package, not delivered as a caption
  overlay; plans from the retired Milo draft saved before 2026-10-21 also
  replay with their sealed difference-blended anchors.
- **Templates tied to the footage:** two more templates cannot be delivered as a
  reusable caption overlay. Luxe edits the footage itself on its cuts: a flash
  lifts the picture under the captions, and a whip blurs the finished frame,
  captions included. Its gold and magenta, and Blaze's red, take each pixel's
  colour from the footage under it in that frame. Deliver the finished MP4. The
  sealed plan holds the edit (compositor `footage_edit`) and the colour rules
  (in `headline_blocks`), so a replay on the same source repeats both
  ([architecture](ARCHITECTURE.md#plan-authority-and-replay)).

### Errors and progress

- Raised before work starts: `FileNotFoundError` (missing input), `ValueError`
  (invalid configuration, identical input/output). During work: `ValueError`
  and `RuntimeError` with context (missing dependencies, unopenable media,
  replay of a tampered plan, a changed source, or missing fonts).
- `progress_callback(stage: str, current: int, total: int)` is called at stage
  boundaries. For the in-process Python API, raising from it cancels
  cooperatively at the next progress point, never mid-model-call.
- `run_pipeline_isolated` gives hard limits. The job runs in a freshly spawned
  process; `timeout_seconds` (finite, positive) bounds it including startup and
  teardown, and `should_cancel()` is polled about every 100 ms. On timeout
  (`TimeoutError`), cancellation (`PipelineCancelled`, an `InterruptedError`), a
  raising `progress_callback`, or a child failure (`PipelineFailed`, a
  `RuntimeError` whose `error_type` names the child's exception), the whole
  process tree including FFmpeg is killed and the job's private workspace,
  partial export and scratch files are removed; only a completed export and its
  sibling artifacts (the sealed plan) are published. Engine log records arrive
  on `log_callback(level, message)` or are re-emitted on the caller's
  `magic_hour_subtitles` logger. `diagnostics_summary` runs in the child and
  must be importable there (a module-level function); it reduces
  `PipelineDiagnostics` to something picklable for `diagnostics_callback`.
  Because it uses the `spawn` start method, the calling program's entry module
  must be importable and guarded by `if __name__ == "__main__":`. Each job
  loads its models fresh. Verified on `tom_12s` with Sara: a full job published
  its export and plan in about 58 s; a 15 s limit stopped a running job at
  15.5 s with nothing published and no encoder left running.
- Engine reports use the `magic_hour_subtitles` logger (`INFO` for stage reports,
  `WARNING` for degraded routes). The library installs only a `NullHandler`;
  embedding applications configure their own logging. The CLI sends reports to
  stdout and warnings to stderr, then restores the host's logging on exit.
- Occupancy detector failures are non-fatal and reported in diagnostics
  (`available`, `degraded`, `detector_failures`).

### Runtime environment

- Python 3.10+, dependencies from `pyproject.toml`. FFmpeg comes from
  `imageio-ffmpeg`/`static-ffmpeg`.
- Models: provision them with `python -m magic_hour_subtitles.api provision`
  (see [Worker setup](#worker-setup)). A missing or failing CUDA runtime makes
  speech fall back to a CPU model. Local weight files are resolved by name via
  `resolve_bundled_reference`: `MAGIC_HOUR_MODELS_DIR` first, then
  `assets/models/` in the checkout (git-ignored, except the tracked YuNet face
  model).
- Set `MAGIC_HOUR_TMP_DIR` to specify a dedicated high-capacity scratch directory
  for intermediate subtitle PNG states, MKV concatenation files, and temporary audio
  extraction. If unset, the system default temporary directory is used. Cloud and
  container environments with limited `/tmp` partitions should point this to a fast
  scratch volume with at least 10 GB capacity.
  Isolated jobs allocate a private child directory on that volume. The parent
  removes only that job's directory after success, failure, timeout or
  cancellation. Export staging stays beside the destination for publication on
  the same filesystem; the caller's scratch root and other jobs are preserved.
- Fonts and the YuNet model live in the repository's `assets/`. Relative model
  references resolve against the checkout, not the process working directory.
- `python -m pip wheel . --no-deps` builds a self-contained wheel:
  `setup.py` copies the fonts with their license files and the YuNet model into
  `magic_hour_subtitles/assets/`, leaving out any family whose README marks its
  license as pending (currently Druk Wide, which Overdrive needs; see
  [FONT_LIBRARY.md](FONT_LIBRARY.md)). The font registry and model lookup use
  that folder when there is no checkout. A template needing an excluded font
  fails at selection with an explicit error, so Overdrive does not run
  from a wheel until Druk Wide is licensed. Evaluation media and local weights are never
  packaged. Installing a wheel into a fresh environment and running from outside
  the repository was verified to resolve the packaged fonts, load face detection,
  export a live Sara render, and replay a checkout-sealed plan pixel-identically.
- **Caches.** Every persistent cache lives in one folder, `MAGIC_HOUR_CACHE_DIR`
  (default `.cache`, relative to the working directory), and
  `MAGIC_HOUR_CACHE=off` turns them all off. A second render of the same video
  (another template, look, font or colour) reuses their work; it is an
  ordinary render and nothing changes in the request.

  | Folder | Holds | Size cap (MB) |
  |---|---|---|
  | `vision_analyses/` | sampled frame analysis (`_1_understanding/analysis_cache.py`) | `MAGIC_HOUR_VISION_CACHE_MB` (4096) |
  | `speech_plans/` | final timed words (`_2_speech/speech_cache.py`) | `MAGIC_HOUR_SPEECH_CACHE_MB` (256) |
  | `person_mattes/` | full-resolution person cut-out (`CachedPersonMatte`) | `MAGIC_HOUR_MATTE_CACHE_MB` (2048) |

  - Keys cover everything that changes the result: the video's bytes, the
    settings, the producing code, model weights and library versions. A
    change is a miss, never a stale hit. Speech that fell back from the
    requested model or device is not stored.
  - A matte entry records which frames were requested; a render asking for
    other frames rebuilds the tracking from the start, so its masks equal an
    uncached render's.
  - Above its cap a folder is pruned least recently used first; reuse
    refreshes an entry. Writes are atomic.
  - A cache never fails a render. A damaged entry is a miss, and a full disk,
    an unwritable folder or another worker pruning the same folder are logged
    while the render completes. Workers may share the folder.
  - `VisionConfig(cache_dir=...)`, CLI `--vision-cache-dir` or
    `MAGIC_HOUR_VISION_CACHE_DIR` still move the frame-analysis cache alone,
    in that precedence order. An explicit `cache_dir` or `--vision-cache-dir`
    keeps it on even with `MAGIC_HOUR_CACHE=off`. Hits replay full float
    precision; older rounded entries are missed.

  Cached and uncached renders give identical frames; delete the folders at
  any time to reclaim space. Measured on a 4 GB RTX 3050 (2026-11-12): Billboard
  on `solo_podcast_short` took 177 s with empty caches and 19 s again; with a
  new text colour, 24 s instead of 181 s. Sara on the 40 s Tom clip took 86 s
  instead of 106 s. Skyline after Billboard on the same clip (other frames, so
  the matte was rebuilt) matched its uncached render frame for frame. A matte
  entry is about 16 MB per 10 s of video, a frame analysis about 14 MB.
- GPU is optional; the CUDA cache is released after visual analysis
  (`_release_gpu_cache`). ASR and alignment models stay cached per process
  (`functools.lru_cache`), so a long-lived worker keeps them in memory.

### Sizing and limits

The engine sets no maximum video length of its own. A request can carry
`max_video_seconds`: a longer video is refused with `INPUT_TOO_LONG` before
any model work, so HQ can cap length per template or per plan. Without it,
`timeout_seconds` is the only guard.

There is no minimum video size: text is sized from the frame and shrinks to
fit it. Below a shorter side of about 240 px it is too small to read well.

Leave `timeout_seconds` null (the default) and the API sizes the limit from the
video: 30 s per second of video at 1080p30, multiplied by the extra pixels per
second above that (4 times for 2160x3840 at 30 fps), and never under 7,200 s
(2 hours).
It is a guard against a hung job, not a time estimate: above the 2-hour floor it
is about twice the slowest render measured. Command-line renders have no limit.

On a 4 GB RTX 3050 one 60 s 2160x3840 clip (2026-11-27, twelve templates, most
reusing cached speech and analysis) took from 199 s (Swatch) to 3,441 s (Ezra,
57x the video length).

A real 10-minute render, measured on a 4 GB RTX 3050 with caches off
(2026-11-13; Sara, 1886x1060, 1,465 words):

| Measure | Result |
|---|---|
| Outcome | `ok`, quality gate passed |
| Wall time | 1,994 s (3.3x the video length) |
| Peak memory of the job's processes | 7.2 GB |
| Peak GPU memory | 2.4 GB |
| Sealed plan file | 96 MB (8,888 caption states) |
| Export | 189 MB |

Allow about 0.7 GB of memory per minute of video. Short-clip
measurements (2026-11-12), all growing linearly with length:

| Cost | Measured | A 10-minute video |
|---|---|---|
| Frame-analysis cache entry | 80-110 MB per minute | about 1 GB of the 4 GB cap (extrapolated) |
| Person-matte cache entry, also held in memory until the job ends | about 16 MB per 10 s | about 1 GB of the 2 GB cap (extrapolated) |
| Render time, behind-the-speaker templates | Billboard: 136-177 s for an 8-10 s clip | hours (extrapolated, not run): set `max_video_seconds` for these templates |

- The default cache caps suit one machine. The 4 GB frame-analysis cap holds
  about 45 minutes of video in total, so a fleet that wants restyle hits
  should raise `MAGIC_HOUR_VISION_CACHE_MB` and `MAGIC_HOUR_MATTE_CACHE_MB`.
- One job per GPU is the verified mode. Each job loads its models in a fresh
  process, and a behind-the-speaker render used 3.8 GB of a 4 GB card.
- Six processes sharing one cache folder with caps small enough to force
  constant pruning produced no errors, wrong entries or leftover temporary
  files (2026-11-12); on Windows some writes were skipped while another
  process held the file, which only costs a later recompute.

### Worker setup

`magic_hour_subtitles/provisioning.py` lists every model weight with its
source, pinned commit, licence and checksum, and which templates need it.

```bash
python -m magic_hour_subtitles.api provision   # download what is missing, verify, print the check
python -m magic_hour_subtitles.api check       # worker-check.v1; exit 1 unless every final template is ready
```

`provision` takes model ids to fetch only some. Files are verified against
their sha256 before they are moved into place, so an interrupted or tampered
download is never installed. Where each weight lives:

| Model | Used for | Needed by | Licence | Home |
|---|---|---|---|---|
| `whisper-large-v3-turbo` | speech recognition | every render | MIT | Hugging Face cache |
| `wav2vec2-base-960h` | word timing | every render | Apache-2.0 | Hugging Face cache |
| `all-MiniLM-L6-v2` | content classification | every render | Apache-2.0 | Hugging Face cache |
| `yolo11n-seg` | people and faces | every render | AGPL-3.0 | models folder |
| `clip-vit-base-patch32` | who is on screen | character colours (Sara, Redline, Pastor, Spotlight) | MIT | Hugging Face cache |
| `wespeaker-resnet34` | who is speaking | character colours | CC-BY-4.0 | models folder |
| `birefnet-matting` | subject and person edges | behind-the-speaker templates, Ezra | MIT | models folder |
| `sam2.1-hiera-tiny` | person tracking | behind-the-speaker templates | Apache-2.0 | models folder |

The Hugging Face cache is `HF_HOME`; the models folder is
`MAGIC_HOUR_MODELS_DIR` (default `assets/models`). Notes:

- Some models degrade a template instead of failing it: without CLIP or
  WeSpeaker, Sara, Redline, Pastor and Spotlight render with fewer colours; without
  BiRefNet, Ezra places around faces only. Each logs a warning. `check`
  lists such templates as `degraded`, and as `unavailable` when a model, the
  `sam2`/`onnxruntime`/`timm` package or a font is missing.
- SAM 2.1 comes from `facebook/sam2.1-hiera-tiny` on Hugging Face (Meta's
  own download host served an expired certificate on 2026-11-12). It is stored
  as a half-precision copy, checked by a hash of its tensor values: the
  weights every verified render used.
- YOLO11 is AGPL-3.0: a commercial deployment needs an Ultralytics licence
  or a replacement detector. HQ should decide this before launch.

No render calls a language model service (the AI caption planner was removed
on 2026-11-14), so a worker needs no LLM service or API key.

**Acceptance run.** `python -m scripts.diagnostics.verify_worker_renders --video clip.mp4`
reads this worker's catalog and renders, through the JSON API, every offered
template with its default look, each other look, once with every control it
allows, and Normal mode. A render passes when the result is `ok`, the quality
gate passes, the sealed plan exists and the export lasts as long as the
source. It then sends requests that must be refused and checks their error
codes. Results are a JSON file and a Markdown table in
`benchmarks/generated/<date>/worker-renders/`; the exit code is 0 only when
everything passed. New templates and looks are covered without editing it.

**Trying it as a user.** `python -m scripts.diagnostics.serve_test_site`
serves a throwaway page on `http://127.0.0.1:8765` that uses only the JSON API:
the pickers come from the catalog, a video is uploaded, one render runs at a
time, and the result plays back with MP4 and SRT download links. Uploads and
results stay under `.tmp/test-site/`. It is a stand-in for the product's upload
page, not a deliverable.

**Speed on your GPU.** `python -m scripts.benchmark.worker_speed --video clip.mp4`
renders each final template on a clip through the JSON API, once with empty
caches and once as a restyle (another text colour, warm caches), and writes a
CSV, JSON and Markdown table to `benchmarks/generated/<date>/worker-speed/`:
GPU, CPU threads, peak GPU memory, seconds and seconds per second of video. Use a
clip like your real traffic; renders run one at a time. `--template` limits the
run. The last section of `notebooks/Magic_Hour_Dynamic_Subtitles_Demo.ipynb`
runs it on a Colab GPU for Sara (text only) and Blaze (person cut-out).

Measured on `solo_podcast_short` (10.4 s, 720x1280, 23.98 fps) at `839b667`,
2026-12-16:

| GPU | CPU threads | Template | Caches | Render (s) | Seconds per second of video | Peak GPU memory |
|---|---|---|---|---|---|---|
| RTX 3050 Laptop (4 GB) | 12 | Sara | empty | 39 | 3.7 | 2.3 GB |
| | | | warm | 21-22 | 2.0-2.1 | 0.1 GB |
| | | Blaze | empty | 212-214 | 20.4-20.6 | 3.8 GB |
| | | | warm | 82-92 | 7.9-8.9 | 0.1 GB |
| Colab Tesla T4 (16 GB) | 2 | Sara | empty | 68 | 6.5 | 1.9 GB |
| | | | warm | 53-54 | 5.1-5.2 | 0.1 GB |
| | | Blaze | empty | 363 | 35.0 | 6.6 GB |
| | | | warm | 168 | 16.1 | 0.1 GB |

Two runs each, except the T4's Blaze (one). The first job after a pause is
slower: Sara took 55-58 s instead of 39 s on the RTX 3050 and 93 s instead of
68 s on the T4, so run one job before timing a machine. A warm-cache render does
almost no GPU work: its time is drawing and encoding on the CPU, so Colab's T4
machine, with 2 CPU threads, is slower there than the laptop. Choose a worker's
CPU as carefully as its GPU.

A provisioned worker renders identical frames with the network off: Sara
(1,030 frames) and Billboard (250 frames) rendered with `HF_HUB_OFFLINE=1`,
only freshly provisioned weights and no language model service matched renders
from the development machine exactly (2026-11-12).

### Fixed behavior defaults

Integrators get the behavior measured on the eight canonical clips on
2026-10-15 (all eight exports passed integrity checks):

- **Segmentation: greedy chunker** (templates with clause limits use clause
  blocks). The global phrase chunker had marginally fewer too-fast (181 vs 189)
  and too-brief (74 vs 77) captions but nearly double the weak line endings
  (17 vs 9) over 377/383 captions; it was never promoted and has been removed.
- **Placement: `legacy` engine**, the only engine. The experimental
  `spatiotemporal` engine was retired on 2026-11-14 ([PLACEMENT.md](PLACEMENT.md)).

### Determinism

The same input, configuration and environment produce the same plan. Replay of a sealed plan is the reproducibility
contract: it validates source identity, plan checksum and font fingerprints and
renders the approved states without inference (behind-the-person templates excepted: they
re-run the person matte, see [plan replay](ARCHITECTURE.md#plan-authority-and-replay)).

## Open questions for HQ

These need HQ's code before an adapter is written; nothing here is implemented.

1. **Distribution.** The import package is `magic_hour_subtitles` (distribution
   `magic-hour-subtitles`). Decide whether HQ installs the wheel, vendors the
   repository, or runs the engine as a separate process/service.
2. **Invocation boundary.** The [JSON API](#json-api-recommended-for-a-backend)
   works from Python (`api.render`) or any language (the `render` command); it
   runs one isolated job per call. HQ still decides how many jobs share a GPU
   (one per process and per GPU is the verified mode) and whether a long-lived
   worker process wraps it.
3. **Speech input.** Whether HQ's ASR output can be exported as
   `timed-words.v1` (above), and on which media clock its timestamps are.
4. **Storage.** Local paths in and out; HQ object storage, cache location and
   cleanup policy for `.cache/vision_analyses`, the restyle caches and the plan
   artifacts. Workers that share a cache folder share restyle speedups.
5. **Cancellation, retries, timeouts.** `run_pipeline_isolated` provides hard
   limits and cancellation; HQ still needs to choose its job timeout, worker
   concurrency per GPU and retry policy.
6. **Template exposure.** HQ chooses which templates to expose. Base designs
   are accepted, including Sara's colour attribution. Each template's current
   revision is in `api.template_catalog()`.
   Overdrive needs a Druk Wide licence (Commercial Type) before an installed
   wheel can offer it (a checkout carries the font). Commercial Type's EULA
   names no server or video licence and bars use with AI services, so ask
   info@commercialtype.com for written terms.
7. **Logging.** HQ can attach a handler to `magic_hour_subtitles`; confirm its
   structured record format and correlation identifiers before writing an adapter.
8. **Model licences.** `yolo11n-seg` (people and faces, every render) is
   AGPL-3.0: a commercial service needs an Ultralytics licence or a replacement
   detector. The other weights are MIT, Apache-2.0 or CC-BY-4.0 (attribution).
9. **Quality gate policy.** Whether a render with `quality.passed: false` is
   delivered, held for review or retried.
