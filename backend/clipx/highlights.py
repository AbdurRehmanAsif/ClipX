"""Find the most clip-worthy windows in a transcript.

Local heuristic scoring (no API needed). Each candidate window is built from whole
sentences/segments so clips start and end on natural boundaries, and is scored on:
  * hook words / questions / exclamations (engagement language)
  * speech density (words per second, penalising dead air)
  * audio energy (loud, dynamic moments: laughs, shouts, hype on streams)
Top windows are chosen greedily with no overlap.
"""
from __future__ import annotations
import re
import subprocess
from pathlib import Path

import numpy as np

from .config import MAX_CLIP_S, MAX_CLIPS, MIN_CLIP_S
from .models import Clip, Segment

HOOK_WORDS = {
    "secret", "mistake", "never", "always", "best", "worst", "insane", "crazy", "unbelievable",
    "shocking", "truth", "why", "how", "biggest", "hack", "stop", "warning", "wow", "omg",
    "actually", "literally", "incredible", "amazing", "lost", "won", "win", "clutch", "no way",
    "let's go", "oh my god", "changed my life", "nobody", "everyone", "money", "free",
}
STOPWORDS = set("the a an and or but so to of in on it is that this i you we they for with as at be was are".split())


def audio_energy(video: Path, rate: int = 8000) -> tuple[np.ndarray, float]:
    """Return per-second RMS energy array (normalised 0..1)."""
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(rate),
         "-f", "s16le", "-"],
        capture_output=True, check=True,
    )
    pcm = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = len(pcm) // rate
    if n == 0:
        return np.zeros(1), 1.0
    rms = np.sqrt((pcm[: n * rate].reshape(n, rate) ** 2).mean(axis=1))
    hi = np.percentile(rms, 95) or 1.0
    return np.clip(rms / hi, 0, 1), 1.0


def _text_score(text: str) -> float:
    low = text.lower()
    toks = re.findall(r"[a-z']+", low)
    if not toks:
        return 0.0
    hooks = sum(1 for h in HOOK_WORDS if h in low)
    q = low.count("?")
    ex = low.count("!")
    return min(1.0, 0.12 * hooks + 0.08 * q + 0.08 * ex)


def _title(text: str) -> str:
    first = re.split(r"(?<=[.!?])\s+", text.strip())[0]
    words = first.split()
    t = " ".join(words[:12])
    return (t + ("…" if len(words) > 12 else "")).strip() or "Highlight"


def find_clips(
    segments: list[Segment],
    energy: np.ndarray | None = None,
    min_s: float = MIN_CLIP_S,
    max_s: float = MAX_CLIP_S,
    max_clips: int = MAX_CLIPS,
) -> list[Clip]:
    segs = [s for s in segments if s.text.strip()]
    if not segs:
        return []
    cands = []
    for i in range(len(segs)):
        for j in range(i, len(segs)):
            start, end = segs[i].start, segs[j].end
            dur = end - start
            if dur > max_s:
                break
            if dur < min_s:
                continue
            text = " ".join(s.text for s in segs[i : j + 1])
            nwords = len(text.split())
            density = min(1.0, (nwords / dur) / 3.0)  # ~3 wps is brisk speech
            ts = _text_score(text)
            en = 0.0
            if energy is not None and len(energy) > 1:
                seg_e = energy[int(start) : max(int(end), int(start) + 1)]
                if len(seg_e):
                    en = float(0.6 * seg_e.mean() + 0.4 * seg_e.max())
            # first sentence is the hook: weight it extra
            hook = _text_score(segs[i].text)
            score = 0.35 * ts + 0.2 * hook + 0.25 * density + 0.2 * en
            # prefer ~35-45s clips slightly
            score *= 1.0 - min(0.15, abs(dur - 40) / 200)
            cands.append((score, start, end, text))
    cands.sort(reverse=True)
    chosen: list[tuple] = []
    for c in cands:
        if all(c[2] <= o[1] or c[1] >= o[2] for o in chosen):
            chosen.append(c)
        if len(chosen) >= max_clips:
            break
    chosen.sort(key=lambda c: c[1])
    top = max((c[0] for c in chosen), default=1.0) or 1.0
    return [
        Clip(
            id=f"c{i + 1}",
            start=round(s, 2),
            end=round(e, 2),
            score=round(100 * sc / top * min(1.0, 0.5 + sc), 1),
            title=_title(text),
            reason="Strong hook, dense delivery and high energy" if sc > 0.4 else "Self-contained segment",
        )
        for i, (sc, s, e, text) in enumerate(chosen)
    ]
