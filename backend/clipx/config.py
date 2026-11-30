import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("CLIPX_DATA", Path(__file__).resolve().parents[2] / "data"))
WHISPER_MODEL = os.environ.get("CLIPX_WHISPER_MODEL", "base")
MIN_CLIP_S = float(os.environ.get("CLIPX_MIN_CLIP", 20))
MAX_CLIP_S = float(os.environ.get("CLIPX_MAX_CLIP", 60))
MAX_CLIPS = int(os.environ.get("CLIPX_MAX_CLIPS", 8))
MAX_UPLOAD_MB = int(os.environ.get("CLIPX_MAX_UPLOAD_MB", 2048))


def project_dir(pid: str) -> Path:
    p = DATA_DIR / "projects" / pid
    p.mkdir(parents=True, exist_ok=True)
    return p
