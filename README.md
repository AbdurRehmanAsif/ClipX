# ClipX

Turn long YouTube / Twitch videos (or uploads) into short, captioned, share-ready clips, in the spirit of Klap / OpusClip.

**Pipeline:** `yt-dlp` download → `faster-whisper` transcription (word timestamps) → highlight scoring → trim/edit in the browser → `ffmpeg` render (9:16 / 1:1 / 4:5 / 16:9, burned-in animated captions) → download or share.

## Run

Requires Python 3.10+ and `ffmpeg` on PATH.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn clipx.api:app --port 8000
# open http://localhost:8000
```

First transcription downloads the Whisper model (`base` by default; set `CLIPX_WHISPER_MODEL=small` for better accuracy).

## Test

```bash
cd backend && python -m pytest -q
```

## Config (env vars)

`CLIPX_DATA` (storage dir), `CLIPX_WHISPER_MODEL`, `CLIPX_MIN_CLIP` / `CLIPX_MAX_CLIP` (seconds), `CLIPX_MAX_CLIPS`, `CLIPX_MAX_UPLOAD_MB`.

## How highlights are picked

`backend/clipx/highlights.py` builds candidate windows from whole sentences (so clips start/end cleanly) and scores them on hook words/questions, speech density and audio energy (good for laughs and hype moments on streams). The best non-overlapping windows win. It's a heuristic, and the function is isolated so an LLM scorer can replace it.

## Sharing

Clips can be downloaded, shared via the native share sheet (mobile/Safari/Chrome on supported OSes), or you can jump to each platform's upload page. **One-click publishing** to TikTok / YouTube Shorts / Instagram needs per-platform OAuth apps and review. It isn't built yet (see roadmap).

## Roadmap

- LLM highlight scoring + auto titles/hashtags (Claude) behind the same interface
- Speaker/face tracking for smart 9:16 reframing (currently centre-crop or blurred-fit)
- Twitch chat-spike signal for stream highlights
- OAuth publishing (YouTube Data API, TikTok Content Posting API, Instagram Graph API)
- Auth, Postgres, a Redis/Celery queue and S3 storage for a hosted multi-user version
- Caption editing and translation

## Legal

Only clip content you own or have permission to reuse. Downloading from YouTube/Twitch may violate their terms for content you don't have rights to.
