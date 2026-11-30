from __future__ import annotations
import re
import shutil
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import pipeline, store
from .captions import ASPECTS, STYLES
from .config import MAX_UPLOAD_MB, project_dir
from .downloader import validate_url

app = FastAPI(title="ClipX")
STATIC = Path(__file__).parent / "static"


class NewProject(BaseModel):
    url: str


class RenderReq(BaseModel):
    style: str = "bold"
    aspect: str = "9:16"
    framing: str = "fill"
    captions: bool = True
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, ge=0)


def _proj(pid: str) -> dict:
    try:
        return store.load(pid)
    except KeyError:
        raise HTTPException(404, "Project not found")


@app.post("/api/projects")
def create_project(body: NewProject):
    try:
        url = validate_url(body.url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    p = store.create(url=url, created=time.time(), title=url)
    pipeline.submit(pipeline.analyze, p["id"], url=url)
    return p


@app.post("/api/projects/upload")
def upload_project(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
        raise HTTPException(400, "Upload an mp4, mov, mkv or webm file")
    p = store.create(created=time.time(), title=Path(file.filename).stem[:80])
    dest = project_dir(p["id"]) / f"source{ext}"
    size = 0
    with dest.open("wb") as f:
        while chunk := file.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB << 20:
                f.close(); shutil.rmtree(dest.parent, ignore_errors=True)
                raise HTTPException(413, f"File exceeds {MAX_UPLOAD_MB} MB")
            f.write(chunk)
    pipeline.submit(pipeline.analyze, p["id"], source=dest)
    return p


@app.get("/api/projects")
def list_projects():
    return store.list_all()


@app.get("/api/options")
def options():
    return {"styles": list(STYLES), "aspects": list(ASPECTS), "framings": ["fill", "fit"]}


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return _proj(pid)


@app.get("/api/projects/{pid}/source")
def get_source(pid: str):
    p = _proj(pid)
    if not p.get("source"):
        raise HTTPException(404, "Source not ready")
    return FileResponse(project_dir(pid) / p["source"])


@app.post("/api/projects/{pid}/clips/{cid}/render")
def render_clip_ep(pid: str, cid: str, body: RenderReq):
    p = _proj(pid)
    clip = next((c for c in p["clips"] if c["id"] == cid), None)
    if not clip:
        raise HTTPException(404, "Clip not found")
    if body.style not in STYLES or body.aspect not in ASPECTS or body.framing not in ("fill", "fit"):
        raise HTTPException(400, "Invalid style, aspect or framing")
    start = clip["start"] if body.start is None else body.start
    end = clip["end"] if body.end is None else body.end
    if not (1 <= end - start <= 180):
        raise HTTPException(400, "Clip must be between 1 and 180 seconds")
    if p.get("duration") and end > p["duration"] + 1:
        raise HTTPException(400, "End is beyond the video length")
    rid = uuid.uuid4().hex[:8]
    opts = body.model_dump() | {"start": start, "end": end}
    with store._lock:
        p = store.load(pid)
        next(c for c in p["clips"] if c["id"] == cid)["render"][rid] = {"status": "rendering", **opts}
        store.save(p)
    pipeline.submit(pipeline.render, pid, cid, rid, opts)
    return {"render_id": rid}


@app.get("/api/projects/{pid}/clips/{cid}/download/{rid}")
def download_render(pid: str, cid: str, rid: str, inline: bool = False):
    p = _proj(pid)
    clip = next((c for c in p["clips"] if c["id"] == cid), None)
    r = clip and clip["render"].get(rid)
    if not r or r.get("status") != "ready":
        raise HTTPException(404, "Render not ready")
    name = re.sub(r"[^\w\- ]", "", clip["title"])[:50].strip() or "clip"
    return FileResponse(
        project_dir(pid) / "renders" / r["file"], media_type="video/mp4",
        filename=f"{name}.mp4", content_disposition_type="inline" if inline else "attachment",
    )


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    _proj(pid)
    shutil.rmtree(project_dir(pid), ignore_errors=True)
    return {"ok": True}


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
