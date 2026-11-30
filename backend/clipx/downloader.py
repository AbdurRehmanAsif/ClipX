"""Fetch a video from YouTube / Twitch (VODs, clips) / most sites via yt-dlp."""
from __future__ import annotations
import re
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

ALLOWED_HOSTS = (
    "youtube.com", "youtu.be", "twitch.tv", "clips.twitch.tv", "kick.com",
    "vimeo.com", "twitter.com", "x.com", "facebook.com", "tiktok.com",
)


def validate_url(url: str) -> str:
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Enter a valid http(s) video URL")
    host = u.hostname.lower()
    if not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
        raise ValueError(f"Unsupported site: {host}")
    return url.strip()


def download(url: str, out_dir: Path, max_height: int = 1080, progress=None) -> dict:
    """Download best mp4 up to max_height. Returns {path, title, duration, subs?}."""
    url = validate_url(url)
    out_dir.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(d["downloaded_bytes"] / total)

    opts = {
        "format": f"bv*[height<={max_height}]+ba/b[height<={max_height}]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
        "writeautomaticsub": True,
        "writesubtitles": True,
        "subtitleslangs": ["en.*"],
        "subtitlesformat": "vtt",
        "socket_timeout": 30,
        "retries": 3,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    src = next(iter(sorted(out_dir.glob("source.mp4"))), None) or next(out_dir.glob("source.*"))
    return {
        "path": str(src),
        "title": re.sub(r"\s+", " ", info.get("title") or "Untitled").strip(),
        "duration": float(info.get("duration") or 0),
    }
