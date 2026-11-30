import json, subprocess, time
import numpy as np
from fastapi.testclient import TestClient

from clipx import pipeline, store
from clipx.captions import build_ass, clip_words, group_words
from clipx.config import project_dir
from clipx.highlights import audio_energy, find_clips
from clipx.models import Segment, Word
from clipx.downloader import validate_url
import pytest


def make_segments():
    segs, t = [], 0.0
    texts = ["So here is the biggest mistake nobody talks about.", "I literally lost everything doing this.",
             "And then something insane happened!", "Why does this keep happening to people?",
             "Let me explain how to stop it.", "First you never trust the first offer.",
             "Second always read the contract.", "That is the secret.", "Anyway thanks for watching today.",
             "Boring filler sentence about nothing in particular here.", "More filler continues for a while."]
    for tx in texts:
        ws = tx.split(); d = 4.0
        words = [Word(t + i * d / len(ws), t + (i + 1) * d / len(ws), w) for i, w in enumerate(ws)]
        segs.append(Segment(t, t + d, tx, words)); t += d + 0.3
    return segs


def test_find_clips_no_overlap_and_bounds():
    clips = find_clips(make_segments(), min_s=10, max_s=25, max_clips=3)
    assert 1 <= len(clips) <= 3
    for c in clips:
        assert 10 <= c.end - c.start <= 25
    for a, b in zip(clips, clips[1:]):
        assert a.end <= b.start
    assert all(0 <= c.score <= 100 for c in clips)


def test_find_clips_empty():
    assert find_clips([]) == []


def test_audio_energy(sample_video):
    e, _ = audio_energy(sample_video)
    assert len(e) in (89, 90) and e.max() <= 1


def test_caption_words_retimed_and_ass():
    segs = make_segments()
    words = clip_words(segs, 4.3, 12.0)
    assert words and words[0].start >= 0 and max(w.end for w in words) <= 7.7 + 1e-6
    ass = build_ass(words, "bold", "9:16")
    assert "PlayResX: 1080" in ass and "Dialogue:" in ass
    assert all(len(g) <= 3 for g in group_words(words))


def test_caption_escapes_override_braces():
    ass = build_ass([Word(0, 1, "{\\evil}")], "minimal")
    assert "{\\evil}" not in ass


@pytest.mark.parametrize("url,ok", [
    ("https://www.youtube.com/watch?v=abc", True), ("https://youtu.be/abc", True),
    ("https://www.twitch.tv/videos/123", True), ("https://clips.twitch.tv/Foo", True),
    ("file:///etc/passwd", False), ("http://localhost:8000/x", False),
    ("https://evilyoutube.com/x", False), ("https://youtube.com.evil.io/x", False)])
def test_validate_url(url, ok):
    if ok:
        assert validate_url(url)
    else:
        with pytest.raises(ValueError):
            validate_url(url)


def test_render_dimensions(sample_video, tmp_path):
    from clipx.render import render_clip
    for aspect, framing, size in [("9:16", "fill", "1080x1920"), ("9:16", "fit", "1080x1920"), ("1:1", "fill", "1080x1080")]:
        out = render_clip(sample_video, tmp_path / f"o_{aspect.replace(':','x')}_{framing}.mp4", 5, 15,
                          clip_words(make_segments(), 5, 15), "neon", aspect, framing)
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0:s=x", str(out)], capture_output=True, text=True).stdout.strip()
        assert probe == size
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True).stdout)
        assert 9.5 < dur < 10.6


def test_api_end_to_end(sample_video, monkeypatch):
    # replace whisper with canned transcript so the test is offline
    monkeypatch.setattr(pipeline, "transcribe", lambda wav, language=None: make_segments())
    from clipx.api import app
    c = TestClient(app)
    with sample_video.open("rb") as f:
        r = c.post("/api/projects/upload", files={"file": ("sample.mp4", f, "video/mp4")})
    assert r.status_code == 200
    pid = r.json()["id"]
    for _ in range(60):
        p = c.get(f"/api/projects/{pid}").json()
        if p["status"] in ("ready", "error"):
            break
        time.sleep(0.5)
    assert p["status"] == "ready", p
    assert p["clips"]
    cid = p["clips"][0]["id"]
    r = c.post(f"/api/projects/{pid}/clips/{cid}/render", json={"style": "bold", "aspect": "9:16", "framing": "fit"})
    assert r.status_code == 200
    rid = r.json()["render_id"]
    for _ in range(240):
        rr = c.get(f"/api/projects/{pid}").json()["clips"][0]["render"][rid]
        if rr["status"] != "rendering":
            break
        time.sleep(0.5)
    assert rr["status"] == "ready", rr
    d = c.get(f"/api/projects/{pid}/clips/{cid}/download/{rid}")
    assert d.status_code == 200 and d.headers["content-type"] == "video/mp4" and len(d.content) > 5000
    assert c.get("/").status_code == 200
    assert c.delete(f"/api/projects/{pid}").status_code == 200


def test_api_rejects_bad_input():
    from clipx.api import app
    c = TestClient(app)
    assert c.post("/api/projects", json={"url": "file:///etc/passwd"}).status_code == 400
    assert c.get("/api/projects/../../etc").status_code in (404, 405)
    assert c.get("/api/projects/zzzzzzzzzzzz").status_code == 404
    assert c.post("/api/projects/upload", files={"file": ("x.exe", b"hi")}).status_code == 400
