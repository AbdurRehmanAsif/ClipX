"""Speech-to-text with word timestamps (faster-whisper, runs locally)."""
from __future__ import annotations
import subprocess
from pathlib import Path

from .config import WHISPER_MODEL
from .models import Segment, Word

_model = None


def extract_audio(video: Path, wav: Path) -> Path:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
        check=True,
    )
    return wav


def transcribe(wav: Path, language: str | None = None) -> list[Segment]:
    global _model
    from faster_whisper import WhisperModel

    if _model is None:
        _model = WhisperModel(WHISPER_MODEL, device="auto", compute_type="int8")
    segs, _info = _model.transcribe(
        str(wav), word_timestamps=True, vad_filter=True, language=language
    )
    out: list[Segment] = []
    for s in segs:
        words = [Word(w.start, w.end, w.word.strip()) for w in (s.words or []) if w.word.strip()]
        out.append(Segment(s.start, s.end, s.text.strip(), words))
    return out
