"""Speed table for a render worker: empty-cache and warm-cache time per template.

Runs on the worker's own GPU through the production JSON API
(``magic_hour_subtitles.api.render``), so the numbers are what the backend
will see. Each template renders once with empty caches, then once more as a
restyle of the same video with another text colour (warm caches). Renders run
one at a time. Results go to ``benchmarks/generated/<date>/worker-speed/`` (or
``--output``) as a CSV with one row per render, JSON and a Markdown table. The
CSV is rewritten after every render, so a later failure keeps earlier rows.

Export encoding and drawing run on the CPU, so compare two GPUs with the
``cpu_threads`` column in view.

    python -m scripts.benchmark.worker_speed --video my_clip.mp4
    python -m scripts.benchmark.worker_speed --video my_clip.mp4 --template sara --template blaze
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

RESTYLE_COLOR = "#FFE45C"
VRAM_SAMPLE_MS = 200


class PeakVram:
    """Peak GPU memory in use while the block runs, above what was in use before it.

    Read from ``nvidia-smi`` because the job runs in its own process and its
    speech model does not allocate through torch. ``gb`` stays None without it.
    """

    def __init__(self) -> None:
        self.gb: float | None = None
        self._samples: list[int] = []

    def __enter__(self) -> PeakVram:
        query = ["nvidia-smi", "-i", "0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
        try:
            self._idle = int(subprocess.run(query, capture_output=True, text=True, check=True).stdout)
        except (OSError, subprocess.CalledProcessError, ValueError):
            self._process = None
            return self
        self._process = subprocess.Popen([*query, "-lms", str(VRAM_SAMPLE_MS)], stdout=subprocess.PIPE, text=True)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        return self

    def _read(self) -> None:
        self._samples.extend(int(line) for line in self._process.stdout if line.strip().isdigit())

    def __exit__(self, *_exc) -> None:
        if self._process is None:
            return
        self._process.terminate()
        self._reader.join()
        self._process.wait()
        if self._samples:
            self.gb = round(max(0, max(self._samples) - self._idle) / 1024, 2)


def engine_commit() -> str:
    """The checkout's commit, marked ``-dirty`` when tracked files differ from it."""
    try:
        return subprocess.run(["git", "describe", "--always", "--dirty", "--exclude", "*"], cwd=REPO_ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def usable_cpu_threads() -> int | None:
    """CPU threads this process may run on: its affinity, not the machine's total."""
    if hasattr(os, "process_cpu_count"):  # Python 3.13+.
        return os.process_cpu_count()
    if hasattr(os, "sched_getaffinity"):  # Linux.
        return len(os.sched_getaffinity(0))
    try:
        import psutil  # Installed with ultralytics; needed for Windows on Python < 3.13.
        return len(psutil.Process().cpu_affinity())
    except (ImportError, AttributeError, OSError):
        return os.cpu_count()


def _render(video: Path, template: str, output: Path, overrides: dict) -> tuple[dict, float | None]:
    from magic_hour_subtitles import api
    with PeakVram() as peak:
        result = api.render({"schema": "render-request.v1", "input_video": str(video), "output_video": str(output),
                             "template": template, "overrides": overrides or None})
    if result["status"] != "ok":
        raise RuntimeError(f"{template}: {result['error']['code']}: {result['error']['message']}")
    return result, peak.gb


def measure(video: Path, templates: list[str], folder: Path) -> Iterator[dict]:
    """One row per render, as each finishes."""
    from magic_hour_subtitles import api
    catalog = {t["id"]: t for t in api.template_catalog()["templates"]}
    for template in templates:
        entry = catalog[template]
        if not entry["available"]:
            yield {"template": template, "skipped": entry["unavailable"]["message"]}
            continue
        caches = folder / "caches" / template
        shutil.rmtree(caches, ignore_errors=True)  # An earlier run into this folder left it warm.
        if caches.exists():
            raise RuntimeError(f"Could not empty {caches}; the first render would not be a cold one.")
        os.environ["MAGIC_HOUR_CACHE_DIR"] = str(caches)
        os.environ["MAGIC_HOUR_VISION_CACHE_DIR"] = str(caches / "vision_analyses")
        restyle = {"text_color": RESTYLE_COLOR} if "text_color" in entry["controls"] else {}
        for cache_state, name, overrides in (("empty", template, {}), ("warm", f"{template}-restyle", restyle)):
            result, peak_vram_gb = _render(video, template, folder / f"{name}.mp4", overrides)
            yield {"template": template, "cache_state": cache_state, "reused": "+".join(result["reused"]) or "none",
                   "video_seconds": result["video_seconds"], "render_seconds": result["elapsed_seconds"],
                   "seconds_per_video_second": round(result["elapsed_seconds"] / result["video_seconds"], 2),
                   "peak_vram_gb": peak_vram_gb, "words": result["words"], "warnings": "; ".join(result["warnings"])}


RUN_COLUMNS = ("logged_at", "gpu", "gpu_memory_gb", "cpu_threads", "engine_commit", "video", "width", "height", "fps")
RENDER_COLUMNS = ("template", "cache_state", "reused", "video_seconds", "render_seconds", "seconds_per_video_second",
                  "peak_vram_gb", "words", "warnings", "skipped")


def write_csv(rows: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, (*RUN_COLUMNS, *RENDER_COLUMNS), restval="")
        writer.writeheader()
        writer.writerows(rows)


def table(rows: list[dict]) -> str:
    first = rows[0]
    memory = f" ({first['gpu_memory_gb']} GB)" if first["gpu_memory_gb"] else ""
    lines = [f"Worker: {first['gpu']}{memory}, {first['cpu_threads']} CPU threads, engine {first['engine_commit']}",
             f"Video: {first['video']}, {first['width']}x{first['height']}, {first['fps']:g} fps", "",
             "| Template | Caches | Video (s) | Render (s) | Seconds per second of video | Peak GPU memory (GB) |",
             "|---|---|---|---|---|---|"]
    notes = []
    for row in rows:
        if "skipped" in row:
            lines.append(f"| {row['template']} | | | skipped: {row['skipped']} | | |")
            continue
        peak = "" if row["peak_vram_gb"] is None else row["peak_vram_gb"]
        lines.append(f"| {row['template']} | {row['cache_state']} | {row['video_seconds']:.1f} | "
                     f"{row['render_seconds']:.1f} | {row['seconds_per_video_second']:.2f} | {peak} |")
        if row["warnings"]:
            notes.append(f"- {row['template']}, {row['cache_state']} caches: {row['warnings']}")
    return "\n".join(lines + (["", "Warnings:", "", *notes] if notes else [])) + "\n"


def main() -> None:
    from magic_hour_subtitles._0_media.ffmpeg import get_video_info
    from magic_hour_subtitles._3_creative.style.template_registry import FINAL_TEMPLATE_IDS
    from magic_hour_subtitles.provisioning import check
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--video", type=Path, required=True, help="A representative clip of the worker's own traffic.")
    parser.add_argument("--template", action="append", help="Template id (repeatable; default: every final template).")
    parser.add_argument("--output", type=Path, help="Result folder (default: benchmarks/generated/<date>/worker-speed).")
    args = parser.parse_args()
    if not args.video.is_file():
        parser.error(f"video not found: {args.video}")
    folder = args.output or REPO_ROOT / "benchmarks" / "generated" / date.today().isoformat() / "worker-speed"
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    worker, video = check(), get_video_info(args.video)
    gpu = worker["gpu"] or {"name": "CPU only", "memory_gb": ""}
    run = {"gpu": gpu["name"], "gpu_memory_gb": gpu["memory_gb"], "cpu_threads": usable_cpu_threads(),
           "engine_commit": engine_commit(), "video": args.video.name, "width": video.width, "height": video.height,
           "fps": video.fps}
    rows: list[dict] = []
    for row in measure(args.video.resolve(), args.template or list(FINAL_TEMPLATE_IDS), folder):
        rows.append({"logged_at": datetime.now().isoformat(timespec="seconds"), **run, **row})
        write_csv(rows, folder / "worker-speed.csv")
        print(json.dumps(row), flush=True)
    (folder / "worker-speed.json").write_text(json.dumps({"worker": worker, "rows": rows}, indent=2), encoding="utf-8")
    (folder / "worker-speed.md").write_text(table(rows), encoding="utf-8")
    print(f"\n{table(rows)}\nSaved in {folder}")


if __name__ == "__main__":
    main()
