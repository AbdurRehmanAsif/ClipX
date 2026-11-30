"""Cut a clip, reframe to the target aspect ratio, and burn in captions with ffmpeg."""
from __future__ import annotations
import subprocess
from pathlib import Path

from .captions import ASPECTS, build_ass
from .models import Word


def render_clip(
    source: Path,
    out: Path,
    start: float,
    end: float,
    words: list[Word],
    style: str = "bold",
    aspect: str = "9:16",
    framing: str = "fill",      # fill = centre crop, fit = letterbox over blurred copy
    captions: bool = True,
) -> Path:
    if aspect not in ASPECTS:
        raise ValueError(f"Unsupported aspect {aspect}")
    w, h = ASPECTS[aspect]
    out.parent.mkdir(parents=True, exist_ok=True)
    ass_name = out.with_suffix(".ass").name
    (out.parent / ass_name).write_text(build_ass(words, style, aspect), encoding="utf-8")

    if framing == "fit":
        graph = (
            f"[0:v]split[a][b];"
            # blur a tiny copy then scale up: visually identical, ~10x cheaper than blurring full-res
            f"[a]scale={w // 8}:{h // 8}:force_original_aspect_ratio=increase,crop={w // 8}:{h // 8},"
            f"boxblur=6:2,scale={w}:{h}:flags=bilinear[bg];"
            f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
        )
    else:
        graph = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1[v0]"
    graph += f";[v0]ass={ass_name}[v]" if captions and words else ";[v0]null[v]"

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(source.resolve()),
        "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out.name),
    ]
    # run in output dir so the ass filename needs no path escaping
    subprocess.run(cmd, check=True, cwd=out.parent)
    return out
