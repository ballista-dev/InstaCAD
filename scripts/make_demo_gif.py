"""Spec 032 R7: turn the newest demo video (test-results/demo/**/video.webm) into docs/media/demo.gif and
docs/media/demo.mp4 with ffmpeg (on PATH). Stdlib only.

    uv run --no-sync python scripts/make_demo_gif.py [--width 960] [--fps 12]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--skip", type=float, default=0.4, help="seconds cut from the start (blank page)")
    opts = ap.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    videos = sorted((REPO / "test-results" / "demo").rglob("*.webm"), key=lambda p: p.stat().st_mtime)
    if not ffmpeg or not videos:
        print("needs ffmpeg on PATH and a video from `npx playwright test -c playwright.demo.config.ts`")
        return 1
    src = videos[-1]
    media = REPO / "docs" / "media"
    scale = f"fps={opts.fps},scale={opts.width}:-1:flags=lanczos"
    gif = media / "demo.gif"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", str(opts.skip), "-i", str(src), "-vf",
                    f"{scale},split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];"
                    "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                    "-loop", "0", str(gif)], check=True)
    mp4 = media / "demo.mp4"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", str(opts.skip), "-i", str(src), "-vf",
                    "scale=1280:-2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", "-movflags",
                    "+faststart", "-an", str(mp4)], check=True)
    for f in (gif, mp4):
        print(f"{f.relative_to(REPO)}: {f.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
