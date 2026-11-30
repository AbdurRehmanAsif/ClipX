"""Background jobs: download -> transcribe -> find highlights; and per-clip rendering."""
from __future__ import annotations
import json
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from . import store
from .captions import clip_words
from .config import project_dir
from .downloader import download
from .highlights import audio_energy, find_clips
from .models import Segment, Word
from .render import render_clip
from .transcribe import extract_audio, transcribe

pool = ThreadPoolExecutor(max_workers=2)


def _set(pid, stage, progress, **kw):
    store.update(pid, stage=stage, progress=round(progress, 3), **kw)


def load_segments(pid: str) -> list[Segment]:
    f = project_dir(pid) / "transcript.json"
    data = json.loads(f.read_text())
    return [Segment(s["start"], s["end"], s["text"], [Word(**w) for w in s["words"]]) for s in data]


def analyze(pid: str, url: str | None = None, source: Path | None = None) -> None:
    d = project_dir(pid)
    try:
        if url:
            _set(pid, "Downloading video", 0.02, status="processing")
            info = download(url, d, progress=lambda f: _set(pid, "Downloading video", 0.02 + 0.28 * f))
            source = Path(info["path"])
            store.update(pid, title=info["title"], duration=info["duration"])
        assert source and source.exists()
        store.update(pid, source=source.name, status="processing")

        _set(pid, "Extracting audio", 0.32)
        wav = extract_audio(source, d / "audio.wav")

        _set(pid, "Transcribing speech", 0.4)
        segments = transcribe(wav)
        (d / "transcript.json").write_text(json.dumps([asdict(s) for s in segments]))

        _set(pid, "Finding highlights", 0.85)
        energy, _ = audio_energy(source)
        clips = find_clips(segments, energy)
        _set(pid, "Done", 1.0, status="ready", clips=[c.to_dict() for c in clips])
        wav.unlink(missing_ok=True)
    except Exception as e:  # surfaced to the UI
        traceback.print_exc()
        store.update(pid, status="error", error=str(e)[:400], stage="Failed")


def render(pid: str, cid: str, rid: str, opts: dict) -> None:
    d = project_dir(pid)
    try:
        proj = store.load(pid)
        clip = next(c for c in proj["clips"] if c["id"] == cid)
        start, end = opts.get("start", clip["start"]), opts.get("end", clip["end"])
        words = clip_words(load_segments(pid), start, end) if opts.get("captions", True) else []
        out = d / "renders" / f"{cid}_{rid}.mp4"
        render_clip(d / proj["source"], out, start, end, words, opts["style"], opts["aspect"],
                    opts["framing"], opts.get("captions", True))
        status = {"status": "ready", "file": out.name}
    except Exception as e:
        traceback.print_exc()
        status = {"status": "error", "error": str(e)[:300]}
    with store._lock:
        proj = store.load(pid)
        for c in proj["clips"]:
            if c["id"] == cid:
                c["render"][rid] = {**c["render"].get(rid, {}), **status}
        store.save(proj)


def submit(fn, *a, **kw):
    return pool.submit(fn, *a, **kw)
