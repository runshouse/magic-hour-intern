"""Render each caption template on the clip that suits it, for founder review.

Each render goes through the production CLI (``python -m magic_hour_subtitles``
with ``--caption-style-preset``), so the showcase shows exactly what the
product does. Output lands in the ignored
``benchmarks/generated/<date>/founder-showcase/`` tree unless ``--output`` is set.

    python -m scripts.showcase.run_founder_showcase
    python -m scripts.showcase.run_founder_showcase --template sara --template ezra
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from magic_hour_subtitles._0_media.ffmpeg import get_video_info

INPUTS = REPO_ROOT / "assets" / "inputs"

# Template -> the input clip whose content suits that design.
SHOWCASE = {
    "redline_kinetic": "spider_man_vs_smart_hulk",
    "sara": "kikis_delivery_service_trailer",
    "ezra": "solo_podcast_short",
    "pastor": "asus_product_tech",
    "glow_script": "tom_holland_social_anxiety_01",
    "overdrive": "you_are_not_lazy_motivation_clip",
    "billboard": "youtube_interview_clip",
    "billboard:classic": "solo_podcast_short",  # template:look
    "skyline": "extreme_sports_adrenaline_montage",
    "blaze": "solo_podcast_short",
    "luxe": "dying_father_promise_story_clip",
    "horizon": "extreme_sports_adrenaline_montage",
    "eclipse": "spider_man_vs_smart_hulk",
    "swatch": "smriti_mandhana_emotions_interview_clip",
    "caret": "youtube_interview_clip",
    "spotlight": "solo_podcast_short",
    "hush": "youtube_interview_clip",
}

# Output durations may differ from the source by a frame or two of encoding.
DURATION_TOLERANCE_S = 0.1


def render(entry: str, clip: str, output_dir: Path, index: int) -> Path:
    template, _, look = entry.partition(":")
    source = INPUTS / f"{clip}.mp4"
    if not source.is_file():
        raise FileNotFoundError(f"Showcase input for {entry} is missing: {source}")
    output = output_dir / f"{index:02d}_{entry.replace(':', '-')}__{clip}.mp4"
    log = output.with_suffix(".log")
    command = [sys.executable, "-m", "magic_hour_subtitles", str(source),
               "-o", str(output), "--caption-style-preset", template,
               *(["--template-variant", look] if look else [])]
    with log.open("w", encoding="utf-8") as handle:
        result = subprocess.run(command, cwd=REPO_ROOT, stdin=subprocess.DEVNULL,
                                stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode != 0 or not output.is_file():
        raise RuntimeError(f"{entry} render failed (exit {result.returncode}); see {log}")
    expected, actual = get_video_info(source).duration, get_video_info(output).duration
    if abs(expected - actual) > DURATION_TOLERANCE_S:
        raise RuntimeError(f"{entry}: output lasts {actual:.2f}s but the source lasts {expected:.2f}s")
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--template", action="append", choices=sorted(SHOWCASE),
                        help="Template or template:look to render (repeatable); default is every entry.")
    parser.add_argument("--output", type=Path,
                        default=REPO_ROOT / "benchmarks" / "generated" / date.today().isoformat() / "founder-showcase")
    args = parser.parse_args(argv)

    selected = args.template or list(SHOWCASE)
    args.output.mkdir(parents=True, exist_ok=True)
    for index, template in enumerate(selected, start=1):
        print(f"[{index}/{len(selected)}] {template} on {SHOWCASE[template]}", flush=True)
        print(f"  -> {render(template, SHOWCASE[template], args.output, index)}", flush=True)


if __name__ == "__main__":
    main()
