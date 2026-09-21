from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import REPO_ROOT
from .installer import (
    active_install_job,
    cancel_job,
    create_install_job,
    custom_lora_job,
    detect_gpu,
    get_job,
    pack_catalog,
)
from .process_manager import process_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    process_manager.start_watchdog()
    yield


app = FastAPI(title="Workflow Hub", version="5.9.4", lifespan=lifespan)
STATIC = REPO_ROOT / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class CustomLoraRequest(BaseModel):
    repo_id: str = Field(min_length=3, examples=["ljaee/kreafingeer"])
    filename: str | None = None
    revision: str = "main"
    repo_type: str = "model"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "services": process_manager.status()}


@app.get("/api/packs")
def packs():
    services = process_manager.status()
    active = active_install_job()
    return {
        "packs": pack_catalog(),
        "services": services,
        "base_ready": services["base"]["ready"],
        "gpu": detect_gpu(),
        "install_busy": active is not None,
        "active_job": active.public() if active else None,
    }


@app.post("/api/install/{pack_id}")
def install(pack_id: str):
    if not process_manager.base_status()["ready"]:
        raise HTTPException(status_code=503, detail="System setup is still running")
    try:
        job = create_install_job(pack_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Setup not found")
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return job.public()


@app.post("/api/repair/{pack_id}")
def repair(pack_id: str):
    return install(pack_id)


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.public()


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: str):
    if not cancel_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True}


@app.post("/api/custom-lora")
def custom_lora(body: CustomLoraRequest):
    if not process_manager.base_status()["ready"]:
        raise HTTPException(status_code=503, detail="System setup is still running")
    if body.repo_type not in {"model", "dataset"}:
        raise HTTPException(status_code=400, detail="repo_type must be model or dataset")
    try:
        return custom_lora_job(
            body.repo_id.strip(),
            body.filename.strip() if body.filename else None,
            body.revision.strip(),
            body.repo_type,
        ).public()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.post("/api/services/comfyui/restart")
def restart_comfyui():
    return process_manager.restart_comfy()
