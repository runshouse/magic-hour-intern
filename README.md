<h1 align="center">Magic Hour Captions</h1>

<p align="center">
  <strong>A local caption engine: word-timed speech, visual understanding and fourteen designed caption templates, rendered deterministically to H.264.</strong>
</p>

<p align="center">
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" /></a>
  <a href="docs/INTEGRATION.md"><img src="https://img.shields.io/badge/API-JSON%20v1-0A7B83?style=for-the-badge" alt="JSON API v1" /></a>
  <a href="docs/TEMPLATES.md"><img src="https://img.shields.io/badge/Templates-14%20Final-7C3AED?style=for-the-badge" alt="Fourteen final templates" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-555555?style=for-the-badge" alt="MIT license" /></a>
</p>

<p align="center">
  <a href="#templates">Templates</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#customization">Customization</a> ·
  <a href="#production-deployment">Deployment</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#verification">Verification</a>
</p>

---

## Overview

The engine turns a video into styled, word-timed captions burned into an H.264
export (plus an optional SRT). It runs speech recognition and alignment
locally, finds faces, people and on-screen text, picks emphasis and placement,
and seals every decision into a **CreativePlan** that replays without any model.

- **Fourteen final templates and two drafts**, each with its own typography,
  colour, placement and motion. No language model designs captions.
- **User customization**: looks, fonts, text, highlight and border colours,
  and TikTok, Reels or Shorts safe areas. Each template allows only the
  controls that fit its design.
- **One versioned JSON API** (`render-request.v1` → `render-result.v1`) with
  isolated jobs, hard timeouts, cancellation and stable error codes.
- **Restyle cache**: a second style on the same video reuses speech and
  analysis, 2–8× faster.
- **Quality gate and replay**: every render checks that no caption leaves the
  frame and every spoken word is drawn. Sealed plans replay byte for byte.

## Templates

Portrait (left) and landscape (right) frames of real renders through the JSON
API, with each template's default settings.

| | |
|:--|:--|
| ![Redline](docs/images/template_redline_kinetic.jpg)<br>**Redline** `redline_kinetic`: kinetic text beside the face; the stressed word in red or the speaker's colour | ![Sara](docs/images/template_sara.jpg)<br>**Sara** `sara`: IM Fell English with character and scene accent colours |
| ![Ezra](docs/images/template_ezra.jpg)<br>**Ezra** `ezra`: left-aligned Fraunces with one isolated big word, following the video's focus | ![Glow Script](docs/images/template_glow_script.jpg)<br>**Glow Script** `glow_script`: white Inter glow with a Dancing Script hero word |
| ![Pastor](docs/images/template_pastor.jpg)<br>**Pastor** `pastor`: Passion One headlines over white support, held in one place | ![Overdrive](docs/images/template_overdrive.jpg)<br>**Overdrive** `overdrive`: one wide capital word at a time, blended into the footage |
| ![Billboard](docs/images/template_billboard.jpg)<br>**Billboard** `billboard`: one word per lime card behind the speaker; looks `one-word`, `classic` | ![Skyline](docs/images/template_skyline.jpg)<br>**Skyline** `skyline`: the last word in huge lime capitals behind the speaker |
| ![Horizon](docs/images/template_horizon.jpg)<br>**Horizon** `horizon`: big Gloock words hanging from the picture's top edge | ![Swatch](docs/images/template_swatch.jpg)<br>**Swatch** `swatch`: big ransom-note letters cut from magazine pages |
| ![Caret](docs/images/template_caret.jpg)<br>**Caret** `caret`: Bricolage Grotesque typing on letter by letter beside the face | ![Spotlight](docs/images/template_spotlight.jpg)<br>**Spotlight** `spotlight`: karaoke capitals with a pill behind the spoken word |
| ![Hush](docs/images/template_hush.jpg)<br>**Hush** `hush`: quiet glowing groups beside the face with handwritten key words | ![Blaze](docs/images/template_blaze.jpg)<br>**Blaze** `blaze`: a big red word behind the head, the rest of the sentence stacked over the chest |
| ![Eclipse](docs/images/template_eclipse.jpg)<br>**Eclipse** `eclipse` (draft): punch lines in huge capitals behind the head | ![Luxe](docs/images/template_luxe.jpg)<br>**Luxe** `luxe` (draft): one white italic word at a time, picked phrases in big gold and magenta type; whip blurs and flashes on the video's cuts |
| ![Normal](docs/images/template_normal-subtitle.jpg)<br>**Normal** `normal-subtitle`: conventional safe-area subtitles | |

| Template | Looks | User controls | Person cut-out |
|---|---|---|---|
| Redline, Ezra, Glow Script, Pastor, Hush | — | font, highlight font, text, highlight, border | — |
| Sara, Caret, Spotlight | — | font, text, highlight, border | — |
| Overdrive | — | font, highlight font | — |
| Billboard | `one-word` (default), `classic` | font, text, card colour | yes |
| Skyline, Horizon, Blaze | — | font, highlight font, text, highlight | yes |
| Eclipse (draft) | — | font, highlight font, highlight | yes |
| Luxe (draft) | — | font, highlight font, text, highlight | yes |
| Swatch | — | — | — |

Behaviour, sources and limits of each template are in
[the template guide](docs/TEMPLATES.md); [adding a template](docs/TEMPLATES.md#adding-a-template)
is a preset plus a spec.

<details>
<summary>Example sources</summary>

Portrait: `assets/inputs/solo_podcast_short.mp4`. Landscape: seconds 14–26 of
`assets/inputs/tom_holland_social_anxiety_01.mp4`. Regenerate a tile with
`python -m scripts.showcase.generate_readme_assets <id>=<portrait.mp4>@<s>,<landscape.mp4>@<s>`.
Frames (portrait s, landscape s): Redline 3.82, 8.26 · Sara 8.48, 6.72 ·
Ezra 5.6, 5.66 · Glow Script 8.88, 3.29 · Pastor 3.82, 8.26 · Overdrive 3.99, 3.39 ·
Billboard 5.6, 5.66 · Skyline 6.45, 1.86 · Horizon 5.6, 5.66 · Swatch 5.31, 9.85 ·
Caret 4.11, 10.02 · Spotlight 2.73, 1.92 · Eclipse 5.6, 6.72 · Normal 5.6, 6.72 ·
Hush 3.6, 3.39 · Blaze 2.4, 2.6 · Luxe 2.4, 5.0.
</details>

## Quick Start

**Requirements:** Python 3.10+ (3.12 verified); FFmpeg is bundled through
`imageio-ffmpeg`. An NVIDIA GPU with 4 GB or more is recommended (speech falls
back to CPU without CUDA). Disk: about 5 GB for model weights. On Linux,
OpenCV needs the `libGL` and `glib` system libraries, which slim images such as
`python:3.12-slim` leave out; without them every command fails with
`ImportError: libGL.so.1`. On Windows, plain `pip` installs a CPU-only torch:
install the CUDA build first (the Windows line below), or `check` reports
`"gpu": null` and every render runs on the CPU. That CUDA build also supplies
the libraries GPU speech needs, so Windows needs nothing else.

```bash
sudo apt-get install -y git libgl1 libglib2.0-0     # Linux (Debian/Ubuntu) only
git clone https://github.com/runshouse/magic-hour-intern.git
cd magic-hour-intern
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
# Windows only, before anything else: the CUDA build of torch
# python -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install -e ".[test]"

# Character colours and the behind-the-speaker templates
python -m pip install -e ".[speaker-voices]" timm einops kornia
SAM2_BUILD_CUDA=0 python -m pip install --no-build-isolation sam2==1.1.0   # Windows: $env:SAM2_BUILD_CUDA="0"; ...

# Fetch every pinned, checksum-verified model weight, then see what this machine can render
python -m magic_hour_subtitles.api provision
python -m magic_hour_subtitles.api check
```

Renders never download weights. `check` reports each template as `ready`,
`degraded` (fewer colours without the optional colour models) or `unavailable`,
with the reason.

**Linux GPU speech:** faster-whisper needs the CUDA 12 cuBLAS and cuDNN 9
libraries, which current torch builds (CUDA 13) do not provide. Without them,
speech falls back to CPU and the render result warns
`Speech ran on cpu instead of cuda`. Install them and expose them before running:

```bash
python -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
SP=$(python -c "import site; print(site.getsitepackages()[0])")
export LD_LIBRARY_PATH=$SP/nvidia/cublas/lib:$SP/nvidia/cudnn/lib:$LD_LIBRARY_PATH
```

## Usage

### Command line

```bash
# A template
python -m magic_hour_subtitles input.mp4 -o out.mp4 --caption-style-preset sara --export-srt

# A look, the user's font and colours, and a platform safe area
python -m magic_hour_subtitles input.mp4 -o out.mp4 --caption-style-preset billboard --template-variant classic
python -m magic_hour_subtitles input.mp4 -o out.mp4 --caption-style-preset spotlight \
    --override-font anton --override-text-color "#FFE14D" --override-highlight-color "#E5262B" \
    --override-border-color "#000000" --preset tiktok

# Conventional subtitles, supplied word timings, and replay of a sealed plan
python -m magic_hour_subtitles input.mp4 -o out.mp4 --subtitle-mode normal
python -m magic_hour_subtitles input.mp4 -o out.mp4 --caption-style-preset sara --timed-words words.json
python -m magic_hour_subtitles input.mp4 -o replay.mp4 --creative-plan out.creative-plan.json
```

### JSON API (recommended for a backend)

```bash
python -m magic_hour_subtitles.api catalog              # templates, looks, controls, fonts, platforms
python -m magic_hour_subtitles.api schema request       # JSON Schema of the request (or: result)
python -m magic_hour_subtitles.api render request.json --result result.json
```

```json
{"schema": "render-request.v1",
 "input_video": "/jobs/123/in.mp4",
 "output_video": "/jobs/123/out.mp4",
 "template": "spotlight",
 "look": null,
 "overrides": {"font": "anton", "highlight_color": "#FF2D55"},
 "platform": "reels",
 "language": "auto",
 "words_file": null,
 "export_srt": true,
 "device": "cuda",
 "timeout_seconds": null,
 "max_video_seconds": 600}
```

Only `schema`, `input_video`, `output_video` and `template` are required. The
result reports `status` (`ok`, `failed`, `cancelled`, `timed_out`), the output,
SRT and sealed-plan paths, the quality gate, warnings, cached work reused, and
on failure an `error.code` with a sentence saying how to fix it:

```json
{"schema": "render-result.v1", "status": "ok", "template": "spotlight",
 "output_video": "/jobs/123/out.mp4", "srt": "/jobs/123/out.srt",
 "plan": "/jobs/123/out.creative-plan.json", "video_seconds": 10.385,
 "elapsed_seconds": 13.365, "words": 34,
 "quality": {"passed": true, "outside_frame": [], "unshown_words": [], "undrawable_words": []},
 "reused": ["speech", "analysis"], "warnings": [], "error": null}
```

| Error code | Meaning |
|---|---|
| `INVALID_REQUEST`, `UNKNOWN_TEMPLATE`, `UNKNOWN_LOOK`, `INVALID_OVERRIDE` | The request; refused before any model work |
| `INPUT_NOT_FOUND`, `INPUT_UNREADABLE`, `INPUT_TOO_LONG` | The input video |
| `TEMPLATE_UNAVAILABLE`, `MODEL_MISSING` | This worker lacks a font or model the template needs |
| `TIMEOUT`, `CANCELLED`, `RENDER_FAILED` | The job |

From Python, `api.render(request_dict)` returns the same result. Each job runs
in a fresh process, so guard the entry script with `if __name__ == "__main__":`.
The full contract, progress callbacks and cancellation are in
[the integration guide](docs/INTEGRATION.md#json-api-recommended-for-a-backend).

## Customization

| Setting | Request field / CLI | Values |
|---|---|---|
| Template | `template` / `--caption-style-preset` | the catalog ids above, or `normal-subtitle` |
| Look | `look` / `--template-variant` | Billboard: `one-word`, `classic` |
| Font | `overrides.font` / `--override-font` | `inter`, `montserrat`, `outfit`, `league-spartan`, `bricolage`, `space-grotesk`, `anton`, `barlow-condensed`, `bangers`, `lilita-one`, `fraunces`, `dm-serif`, `playfair`, `gloock`, `im-fell`, `dancing-script`, `permanent-marker`, `kalam` |
| Highlight font | `overrides.highlight_font` / `--override-highlight-font` | the same 18 fonts, for the template's highlighted words |
| Text, highlight, border colour | `overrides.text_color`, `highlight_color`, `border_color` / `--override-*-color` | `#RRGGBB` |
| Platform safe area | `platform` / `--preset` | `tiktok`, `reels`, `shorts`; none keeps captions inside all three |
| Speech | `language`, `words_file` / `--language`, `--timed-words` | ISO code or `auto`; or `timed-words.v1` words to skip recognition |

What "highlight" means depends on the template: Spotlight's pill, Billboard's
card, Pastor's headline, Redline's stressed word, Luxe's big words. The
per-template table is in
[user overrides](docs/TEMPLATES.md#user-overrides). A control a template does
not allow is refused with `INVALID_OVERRIDE`, naming the controls it allows.

## Production Deployment

**Worker setup.** Install as in [Quick start](#quick-start), run `provision`,
then `check`, which exits 0 only when every final template is ready. Accept a
new worker with
`python -m scripts.diagnostics.verify_worker_renders --video clip.mp4`: it
renders every template, look and control through the JSON API and checks the
refusals. Size it with `python -m scripts.benchmark.worker_speed --video clip.mp4`.

**Measured on an RTX 3050 Laptop GPU (4 GB)**, 10-second clip:

| Templates | First render | Restyle, same video |
|---|---|---|
| Caption templates (Redline, Sara, Ezra, Glow Script, Pastor, Overdrive, Swatch, Caret, Spotlight) | 26–46 s | 9–24 s |
| Behind-the-speaker (Billboard, Skyline, Horizon) | 129–166 s | 18–21 s |

Hush, Blaze and Luxe were not in this run; Blaze and Luxe also need the person
cut-out. Blaze, measured later on a 10-second clip, took 212–214 s, and 82–92 s
for a restyle ([all speed figures](docs/INTEGRATION.md#worker-setup)).

A 10-minute Sara render took 1,994 s (3.3× the video length), 7.2 GB peak RAM
and 2.4 GB of GPU memory.

**Operating guidance**
- Run one job per GPU, the verified mode. Leave `timeout_seconds` null: every
  job then gets at least 2 hours, more for long, large or high-frame-rate videos.
- Set `max_video_seconds` for the behind-the-speaker templates (catalog
  `needs_person_matte`); they refuse long videos before any model work.
- Share `MAGIC_HOUR_CACHE_DIR` between workers so restyles hit the cache.
- Deliver on `status: ok`. A failed quality gate keeps `ok` with a warning,
  so decide whether to hold those for review.

| Environment variable | Default | Purpose |
|---|---|---|
| `MAGIC_HOUR_MODELS_DIR` | `assets/models` | Model weights folder (`HF_HOME` holds the Hugging Face models) |
| `MAGIC_HOUR_CACHE_DIR` | `.cache` | Speech, frame-analysis and person cut-out caches |
| `MAGIC_HOUR_CACHE` | on | `off` disables every cache |
| `MAGIC_HOUR_VISION_CACHE_MB`, `MAGIC_HOUR_SPEECH_CACHE_MB`, `MAGIC_HOUR_MATTE_CACHE_MB` | 4096, 256, 2048 | Cache size caps; least recently used entries are pruned |
| `MAGIC_HOUR_TMP_DIR` | system temp | Scratch for intermediate frames and audio; 10 GB or more |

**Before commercial launch**
- `yolo11n-seg` (people and faces, every render) is AGPL-3.0, so it needs an
  Ultralytics licence or a replacement detector.
- Overdrive's Druk Wide font needs a licence from Commercial Type.

Every model, its licence and its use are listed in
[worker setup](docs/INTEGRATION.md#worker-setup).

## Architecture

```text
 input video / supplied words
        │
        ├── speech: transcription · alignment · voice labels · word timing
        ├── vision: faces · people · cuts · on-screen text
        ▼
 caption design: segmentation · emphasis · colour · typography · placement · motion
        ▼
 CreativePlan (sealed decisions + safety evidence) ──► replay without models
        ▼
 deterministic rendering ──► H.264 MP4 · SRT
```

| Package | Owns |
|---|---|
| `_0_media/` | FFmpeg probing, extraction, source identity and encoding |
| `_1_understanding/` | Frame analysis, faces, people, occupancy, person cut-out, caches |
| `_2_speech/` | Faster-Whisper, alignment, normalization, chunking, voice labels |
| `_3_creative/` | Templates, emphasis, colour, placement and plan compilation |
| `_4_layout/` | Text measurement, wrapping, caption states and layout approval |
| `_5_render/` | Rasterization, compositing and export |
| `api.py`, `cli.py`, `pipeline.py`, `core/` | Entry points, orchestration and shared contracts |

Ownership, execution order and replay are in [architecture](docs/ARCHITECTURE.md).

## Verification

```bash
python -m pytest -q                                                       # no GPU or model downloads
python -m scripts.diagnostics.template_smoke --render                     # offline renders, every template
python -m scripts.diagnostics.verify_worker_renders --video clip.mp4     # GPU acceptance
```

Latest results:

| Check (13 December 2026, Windows, Python 3.12, RTX 3050 Laptop GPU, 4 GB) | Result |
|---|---|
| Worker acceptance, portrait and landscape clips: every template and look, plain and with every override it takes, Normal, eight invalid requests | 41 / 41 each |
| Offline smoke renders, every template | all pass |
| Automated tests | 2,358 pass |
| CreativePlan replay, five templates including four with a person matte | same frames as the first render |
| Square video, platform preset, Normal and plain captions, SRT, supplied words, test site | render |
| Font library | 217 files valid |

Earlier runs (Windows, Python 3.12, RTX 3050 Laptop GPU), each covering the
templates that existed on its date. Hush and Blaze came after the November runs,
Luxe after all of them.

| Check | Date | Result |
|---|---|---|
| Frame timing, every final template on a 23.98 frames-a-second portrait clip | 6 December 2026 | under 1% of frames repeated or skipped; picture on time |
| Settings matrix: every template and look in both orientations, every control alone and combined, all 18 fonts, every refusal, platforms, SRT, supplied words | 15 November 2026 | 214 cases pass |
| Worker acceptance, portrait and landscape clips | 15 November 2026 | 37 / 37 each |
| Stability: every template re-rendered from scratch and replayed from its sealed plan | 15 November 2026 | frame-identical |

A passing test or a valid MP4 does not replace visual review; see
[benchmarking](docs/BENCHMARKING.md).

## Repository

| Path | Contents |
|---|---|
| `magic_hour_subtitles/` | The engine (installable package) |
| `tests/` | Automated tests |
| `scripts/` | Benchmark, diagnostic, maintenance and showcase tools |
| `docs/` | Guides: [integration](docs/INTEGRATION.md), [templates](docs/TEMPLATES.md), [architecture](docs/ARCHITECTURE.md), [placement](docs/PLACEMENT.md), [benchmarking](docs/BENCHMARKING.md), [fonts](docs/FONT_LIBRARY.md) |
| `assets/` | Fonts with licences and the bundled face detector; local evaluation clips (not tracked) |
| `benchmarks/` | Manifests, evaluation records; generated output is ignored |
| `notebooks/` | Colab demo |
| [`AGENTS.md`](AGENTS.md) | Repository operating policy |

## License and Author

MIT — see [LICENSE](LICENSE). Template source credits and font licences are in
the guides above.

**Rahul Sharma** · Computer Science & Engineering (AI & Data Science), IIIT Manipur
