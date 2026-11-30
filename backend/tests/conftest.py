import json, os, subprocess, sys, tempfile
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["CLIPX_DATA"] = tempfile.mkdtemp(prefix="clipx-test-")


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory):
    out = tmp_path_factory.mktemp("v") / "sample.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=90",
                    "-f", "lavfi", "-i", "sine=f=440:d=90", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(out)], check=True)
    return out
