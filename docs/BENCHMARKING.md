# Benchmarking

Use the dedicated `assets/inputs/` videos for new runs. Never use
`benchmarks/inputs/`. Generated videos, frames, reports and caches stay local;
bundled fonts, the required detector and small intentional fixtures remain tracked.

| Directory | Purpose |
|---|---|
| `datasets/canonical/` | Dataset metadata; videos live in assets |
| `datasets/competitor/` | External source provenance |
| `manifests/production/` | Canonical inventory, content labels, reviewed profiles |
| `manifests/speech/`, `manifests/placement/` | Subsystem evaluation manifests |
| `manifests/visual/`, `manifests/competitor/` | Reviewed visual labels and matched exports |
| `competitor/reviews/` | Review schema and guidance |
| `evaluations/` | Small intentional evaluation specifications |
| `generated/` | Ignored generated results |

The [Sara revision 4 color evaluation](../benchmarks/evaluations/captions/sara_rev4.json)
records the 2026-10-25 ten-clip color-stage review and subsequent Hulk recheck.
It retains input hashes, configuration, source-count measurements and unresolved
cases without tracking media or generated reports. The cross-video run precedes
the final dull-character adjustment; only the targeted recheck covers that
adjustment. These measurements are color decisions, not labelled identity
accuracy, placement acceptance or end-to-end render latency.

The canonical inventory contains ASUS and dying-father portrait clips, and
Tom Holland, speaking-better, discipline, Smriti Mandhana, breaking-habits and
not-lazy landscape clips. Preserve reviewed labels; never transfer old labels to
different footage. Each loader defines its manifest-relative paths; the canonical
generation manifest uses checkout-relative `input`. The shared loader discovers
the project marker, so nested manifests resolve correctly.

```powershell
python -m pytest -q
python -m scripts.diagnostics.check_benchmark_environment
python -m scripts.benchmark.run_canonical_production_benchmark
python -m scripts.diagnostics.template_smoke --output benchmarks/generated/template-before
python -m scripts.diagnostics.template_smoke --output benchmarks/generated/template-after --compare benchmarks/generated/template-before/snapshot.json --render
```

`python -m scripts.benchmark.benchmark_head_pose <video.mp4>` measures the
production facing classifier's latency and direction distribution. It uses no
second pose implementation and makes no ground-truth accuracy claim.

`python -m scripts.diagnostics.verify_worker_renders --video <video.mp4>` renders
every template (drafts included), look and user control through the JSON API and
checks the refusals. `python -m scripts.benchmark.worker_speed --video <video.mp4>`
times a first render and a restyle of each final template and records peak GPU
memory; compare workers on the same clip, and read `cpu_threads` beside the GPU,
because drawing and H.264 encoding run on the CPU. Measured figures live in
[INTEGRATION.md](INTEGRATION.md#worker-setup). Export validation is not
subjective visual acceptance.
`python -m scripts.diagnostics.verify_production_path --input <video.mp4>`
records actual progress-stage intervals, without inventing separate timings for
layers that share a stage, and checks the exported audio/video streams.

The production benchmark runs the real pipeline and a CLI invocation. It requires
local ASR/alignment/vision assets. Report
per-clip errors: process exit zero alone does not prove export success. Offline
frame checks use fixed speech and the production compiler/layout/replay/compositor;
they do not replace the full benchmark.

## Template visual evaluation

Template revisions and commercial references are compared on fixed windows in
`benchmarks/manifests/visual/template_windows.json` (source and cut SHA-256,
known burned-in overlays, aligned vendor exports). Every render uses the
production CLI; `--code-ref` renders another git revision's runtime code for
matched before/after media.

Generated benchmark output is organized by date under the ignored
`benchmarks/generated/`: prepared clips in `inputs/template-windows/`, and each
run in `<YYYY-MM-DD>/<label>/`. `render` dates a bare label with today's date
and prints it; the other commands take that dated label. Comparison videos and
sheets are written inside the "after" run. Delete dated folders once their
evidence is no longer needed; keep only the runs a current decision cites.

```powershell
python -m scripts.benchmark.evaluate_template_windows prepare
python -m scripts.benchmark.evaluate_template_windows render --label before --code-ref <commit>
python -m scripts.benchmark.evaluate_template_windows render --label after
python -m scripts.benchmark.evaluate_template_windows render --label after --fixed-speech benchmarks/generated/<date>/before
python -m scripts.benchmark.evaluate_template_windows sheets --label <date>/after
python -m scripts.benchmark.evaluate_template_windows comparison-sheets --before <date>/before --after <date>/after
python -m scripts.benchmark.evaluate_template_windows compare --before <date>/before --after <date>/after
python -m scripts.benchmark.evaluate_template_windows accents --labels <date>/before <date>/after
python -m scripts.benchmark.evaluate_template_windows --window habits_12s competitors --label <date>/after --times 1.4 3.5 5.6 9.4
python -m scripts.benchmark.evaluate_template_windows probe --label <date>/after
```

Acceptance is a human review of phone-size sheets and full playable videos for
readability and timing. Audit each encoded word against its saved timestamp
and matching source audio with the existing timing diagnostic:

```powershell
python -m scripts.diagnostics.diagnose_timing --plan <sealed-plan> --source <matching-source> --rendered <export> --output benchmarks/generated/<timing-review>
```

`render --fixed-speech <directory>` uses the matching sealed plan's words and
timestamps, checks source SHA-256 identity, and recomputes the entire creative,
layout and export path. It freezes speech for placement comparisons; it does not
measure ASR or replay the old placement. `--code-ref <ref> --working-changes`
applies the current uncommitted runtime-package diff in the disposable revision tree,
allowing a template on a separate branch to be evaluated without importing its
changes into the current branch. It fails if the patch does not apply.
`--plan-only` with fixed speech seals recomputed plans without video export;
compare approved states before deciding which matched videos need regeneration.
`--runtime-directory <worktree>` runs a local worktree's runtime without
switching branches (exclusive with `--code-ref`). `--shared-analysis-cache
<directory>` reuses content-addressed sampled evidence across fixed-speech runs.
Each fixed-speech render writes `<window>.metrics.json` with processing time, occupancy and
placements. `comparison-sheets` tiles before/after frames at identical caption
clocks. These options are evaluation tooling and do not alter runtime
configuration or source plans.

The audit reports decoded glyph-frame evidence, ASR/aligned/plan/state timing,
RMS attacks and Silero VAD regions. Connected speech without a clear pause is
labelled ambiguous: RMS and VAD alone cannot establish every word boundary.
Frame sampling may round an off-grid onset slightly early or late. Review
the audio and saved frames alongside the measurements.

Score saved render plans against an independent word reference with:

```powershell
python -m scripts.benchmark.evaluate_production_speech --reference <reference.json> --plan <render.creative-plan.json> --start 0 --end 13 --output benchmarks/generated/<timing-metrics.json>
```

The scorer reports signed mean/median, median absolute onset error, matched-word
and reference-word percentages within 100 ms, unmatched words and coverage.
Ordered lexical matching uses timing to resolve repeated-word ties. Extra and
missed words include recognition substitutions against the supplied reference;
a machine reference does not establish actual hallucinations. Inspect acoustic
boundaries independently, freeze the reference, and report disagreements rather
than moving labels to match the implementation. Pair plan metrics with decoded
frame evidence from `diagnose_timing` and export/audio/frame-count checks.

The `accents --labels before after` command reports every sentence/breath group,
its acoustic winner (RMS, pitch rise, duration and confidence), and each export's
highlighted words in JSON and a Markdown table. Optional `expected_stress`
annotations on manifest windows freeze each phrase text, accepted stress words,
and label provenance. Agreement compares saved highlights against these hand
labels; matching the selector's own winner is not an acceptance metric. Unlabelled
phrases receive no agreement score. It uses the first export's word
times and rejects different source hashes or changed words/timestamps. Missing
pitch and unavailable acoustic intervals are explicit. A soundtrack with music
is not an isolated vocal stem; review confidence and ASR quality before treating
the ranking as perceived stress. Use the matching saved frames for pixel review.

Visual acceptance also covers
readability, position stability, hierarchy, accent naturalness, safe areas,
phrase integrity and consistency; passing tests, hashes or geometry checks alone
is not acceptance. Record each evaluation's inputs, environment, measurements
and verdicts in `benchmarks/evaluations/captions/` (Redline revision 8:
`redline_kinetic_rev8.json`). Reference observations for template selection live
in `benchmarks/competitor/reviews/` and separate observed behavior from
assumptions.

Scripts are grouped into benchmark, diagnostics, maintenance and showcase.
Prefer `python -m scripts.…` for
package imports. `python -m scripts.showcase.run_founder_showcase` renders each
template on the clip that suits it through the production CLI, into
`benchmarks/generated/<date>/founder-showcase/`. Historical one-off podcast
renderers, the podcast V1/V2 placement studies and contextual-evaluation
scripts are removed. Retained helpers may still reference old metadata/internal
style flags: compatibility tooling, not product architectures. Do not run their
retired-media defaults; supply dedicated inputs/current metadata. Remaining
dataset migration is explicitly deferred.

Benchmarks measure behavior, not define it. Comparison tools must use production
styling/rendering. Keep small intentional golden fixtures; historical development
reviews remain in Git history. Cleanup archives are outside the checkout.

Chunker consolidation needs segmentation/timing comparison on dedicated inputs.
Placement consolidation needs portrait/landscape face safety, subject proximity,
forbidden occupancy, cut stability, empty-space use and fallback acceptance.
Passing structural tests does not change either default.

`python -m scripts.diagnostics.audit_caption_safety --plan <sealed-plan> --source
<matching-source> --output benchmarks/generated/<review>` checks actual unclipped
glyph/effect footprints, reservations, face intersections and decoded source PTS.
It runs source-text detection on cached sampled luma and writes review galleries.
Yellow rectangles are hypotheses, not labels. Precision and recall require
independent time/region annotations. The production source-text detector uses
higher-resolution luma, aligned glyph geometry and temporal support; inspect
false positives on textured footage and missed short/stylized text alongside
matched before/after placement. Zero off-frame glyphs does not certify face
safety or human visual acceptance.

The chunker comparison (greedy vs the global phrase chunker, on timed words
from all eight canonical CreativePlans) settled on greedy; the phrase chunker
and its comparison tooling are retired. The measured numbers are recorded in
[INTEGRATION.md](INTEGRATION.md#fixed-behavior-defaults).
