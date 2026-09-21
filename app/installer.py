from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from huggingface_hub import HfApi

from .config import COMFYUI_DIR, COMFYUI_VENV, COMFY_PORT, COMFYUI_FRONTEND_REF, HF_TOKEN, RUNTIME_STATE_DIR, STATE_DIR, VERIFY_HASHES, comfy_python
from .manifest import Manifest, get_manifest
from .process_manager import process_manager


@dataclass
class Job:
    id: str
    pack_id: str
    status: str = "queued"
    phase: str = "Preparing"
    item: str = ""
    message: str = ""
    percent: float = 0.0
    bytes_done: int = 0
    bytes_total: int = 0
    speed_bps: float = 0.0
    step_index: int = 0
    step_count: int = 0
    optional_missing: list[str] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    error: str | None = None
    cancel_requested: bool = False
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        data["percent"] = round(self.percent, 1)
        data["logs"] = self.logs[-120:]
        return data


JOBS: dict[str, Job] = {}
JOBS_LOCK = threading.RLock()
INSTALL_LOCK = threading.Lock()
ACTIVE_STATUSES = {"queued", "waiting", "running"}


def detect_gpu() -> dict[str, Any] | None:
    """Return the first NVIDIA GPU name and VRAM when nvidia-smi is available."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=4,
        ).strip()
        if not out:
            return None
        first = out.splitlines()[0]
        name, mem_mib = [part.strip() for part in first.rsplit(",", 1)]
        vram_gb = round(int(mem_mib) / 1024, 1)
        return {"name": name, "vram_gb": vram_gb}
    except Exception:
        return None


def active_install_job() -> Job | None:
    with JOBS_LOCK:
        active = [job for job in JOBS.values() if job.status in ACTIVE_STATUSES]
        if not active:
            return None
        return max(active, key=lambda job: job.started_at)


def _log(job: Job, message: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    job.logs.append(f"[{stamp}] {message}")
    job.message = message


def _run(job: Job, cmd: list[str], cwd: Path | None = None, env: dict | None = None, optional: bool = False) -> bool:
    _log(job, "$ " + " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        if job.cancel_requested:
            proc.terminate()
            raise RuntimeError("Installation cancelled")
        line = line.rstrip()
        if line:
            _log(job, line[-1000:])
    rc = proc.wait()
    if rc != 0:
        msg = f"Command failed ({rc}): {' '.join(cmd)}"
        if optional:
            _log(job, "Optional step skipped: " + msg)
            return False
        raise RuntimeError(msg)
    return True


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(16 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _existing_ok(asset: dict[str, Any], target: Path) -> bool:
    if not target.exists() or target.stat().st_size == 0:
        return False
    expected_size = asset.get("size_bytes")
    if expected_size and target.stat().st_size != int(expected_size):
        return False
    expected_hash = asset.get("sha256")
    if VERIFY_HASHES and expected_hash:
        return _sha256(target).lower() == expected_hash.lower()
    return True


def _hf_url(repo_id: str, filename: str, revision: str, repo_type: str) -> str:
    prefix = "datasets/" if repo_type == "dataset" else ""
    return f"https://huggingface.co/{prefix}{repo_id}/resolve/{quote(revision, safe='')}/{quote(filename, safe='/')}?download=true"


def _download_hf_file(job: Job, asset: dict[str, Any], target: Path, progress_base: float, progress_span: float) -> None:
    if _existing_ok(asset, target):
        job.bytes_done = target.stat().st_size
        job.bytes_total = target.stat().st_size
        job.speed_bps = 0
        _log(job, f"Already present: {target.name}")
        _create_aliases(asset, target)
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    headers: dict[str, str] = {}
    if HF_TOKEN:
        headers["Authorization"] = f"Bearer {HF_TOKEN}"
    existing = partial.stat().st_size if partial.exists() else 0
    if existing:
        headers["Range"] = f"bytes={existing}-"

    url = _hf_url(
        asset["repo_id"],
        asset["filename"],
        asset.get("revision", "main"),
        asset.get("repo_type", "model"),
    )
    with requests.get(url, headers=headers, stream=True, allow_redirects=True, timeout=(30, 120)) as response:
        if response.status_code == 404:
            raise FileNotFoundError(f"Not found on Hugging Face: {asset['repo_id']} :: {asset['filename']}")
        response.raise_for_status()
        resumed = response.status_code == 206 and existing > 0
        if not resumed and existing:
            existing = 0
            partial.unlink(missing_ok=True)
        content_length = int(response.headers.get("content-length") or 0)
        total = existing + content_length if content_length else int(asset.get("size_bytes") or 0)
        mode = "ab" if resumed else "wb"
        done = existing
        job.bytes_done = done
        job.bytes_total = total
        last_t = time.monotonic()
        last_b = done
        with partial.open(mode) as f:
            for chunk in response.iter_content(chunk_size=8 * 1024 * 1024):
                if job.cancel_requested:
                    raise RuntimeError("Installation cancelled")
                if not chunk:
                    continue
                f.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last_t >= 0.35:
                    job.bytes_done = done
                    job.bytes_total = total
                    job.speed_bps = (done - last_b) / max(now - last_t, 0.001)
                    frac = (done / total) if total else 0.0
                    job.percent = min(99.0, progress_base + progress_span * frac)
                    last_t, last_b = now, done

    partial.replace(target)
    job.bytes_done = target.stat().st_size
    job.bytes_total = target.stat().st_size
    job.speed_bps = 0

    if asset.get("sha256") and VERIFY_HASHES:
        job.phase = "Verifying"
        _log(job, f"Verifying SHA256: {target.name}")
        actual = _sha256(target)
        if actual.lower() != asset["sha256"].lower():
            target.unlink(missing_ok=True)
            raise RuntimeError(f"SHA256 mismatch for {target.name}")

    _create_aliases(asset, target)
    _log(job, f"Installed: {target.name}")


def _create_aliases(asset: dict[str, Any], target: Path) -> None:
    for alias_rel in asset.get("aliases", []):
        alias = COMFYUI_DIR / alias_rel
        alias.parent.mkdir(parents=True, exist_ok=True)
        if alias.exists() or alias.is_symlink():
            alias.unlink()
        try:
            os.link(target, alias)
        except OSError:
            try:
                alias.symlink_to(os.path.relpath(target, alias.parent))
            except OSError:
                shutil.copy2(target, alias)


def _expand_repo_glob(job: Job, asset: dict[str, Any]) -> list[dict[str, Any]]:
    api = HfApi(token=HF_TOKEN)
    repo_type = asset.get("repo_type", "model")
    try:
        files = api.list_repo_files(
            repo_id=asset["repo_id"],
            repo_type="dataset" if repo_type == "dataset" else None,
            revision=asset.get("revision", "main"),
        )
    except Exception as exc:
        if asset.get("optional", False):
            job.optional_missing.append(f"{asset['repo_id']} ({exc})")
            _log(job, f"Optional repo unavailable: {asset['repo_id']}")
            return []
        raise
    patterns = asset.get("patterns", ["*.safetensors"])
    exclude_patterns = asset.get("exclude_patterns", [])

    def matches(value: str, patterns_to_check: list[str]) -> bool:
        return any(fnmatch.fnmatch(value, p) or fnmatch.fnmatch(Path(value).name, p) for p in patterns_to_check)

    matched = [
        f for f in files
        if matches(f, patterns) and not (exclude_patterns and matches(f, exclude_patterns))
    ]
    if not matched and not asset.get("optional", False):
        raise RuntimeError(f"No files matched {patterns} in {asset['repo_id']}")
    if not matched:
        job.optional_missing.append(f"No files matched in {asset['repo_id']}: {patterns}")
    expanded: list[dict[str, Any]] = []
    for filename in matched:
        expanded.append({
            "type": "hf_file",
            "label": Path(filename).name,
            "repo_id": asset["repo_id"],
            "repo_type": repo_type,
            "revision": asset.get("revision", "main"),
            "filename": filename,
            "destination": str(Path(asset["destination"]) / Path(filename).name) if asset.get("flatten", True) else str(Path(asset["destination"]) / filename),
            "optional": asset.get("optional", False),
            "after_nodes": asset.get("after_nodes", False),
        })
    return expanded


def _install_node(job: Job, node: dict[str, Any]) -> None:
    custom_nodes = COMFYUI_DIR / "custom_nodes"
    custom_nodes.mkdir(parents=True, exist_ok=True)
    dest = custom_nodes / node["folder"]
    repo = node["repo"]
    revision = node.get("revision")
    env = os.environ.copy()
    env["COMFYUI_PATH"] = str(COMFYUI_DIR)
    env["COMFYUI_MODEL_PATH"] = str(COMFYUI_DIR / "models")

    if not (dest / ".git").exists():
        if dest.exists():
            shutil.rmtree(dest)
        _run(job, ["git", "clone", "--filter=blob:none", repo, str(dest)])
    else:
        _run(job, ["git", "-C", str(dest), "fetch", "--all", "--tags", "--prune"])

    if revision:
        _run(job, ["git", "-C", str(dest), "checkout", "--force", revision])
    else:
        _run(job, ["git", "-C", str(dest), "pull", "--ff-only"], optional=True)

    req = dest / "requirements.txt"
    if req.exists():
        _run(job, [str(comfy_python()), "-m", "pip", "install", "--no-cache-dir", "-r", str(req)])

    post = node.get("post_install")
    if post:
        _run(job, [str(comfy_python()), *post], cwd=dest, env=env)


def _version_tuple(value: str) -> tuple[int, ...]:
    import re
    nums = re.findall(r"\d+", value or "")
    return tuple(int(x) for x in nums[:3])


def _runtime_preflight(job: Job, manifest: Manifest) -> None:
    requirements = manifest.data.get("requirements", {})
    min_comfy = requirements.get("comfyui_min")
    expected_frontend = requirements.get("frontend_ref")
    if min_comfy:
        try:
            current = subprocess.check_output(
                ["git", "-C", str(COMFYUI_DIR), "describe", "--tags", "--exact-match"],
                text=True, stderr=subprocess.DEVNULL, timeout=5,
            ).strip()
        except Exception:
            current = ""
        if not current or _version_tuple(current) < _version_tuple(str(min_comfy)):
            raise RuntimeError(
                f"{manifest.name} requires ComfyUI >= v{str(min_comfy).lstrip('v')}; "
                f"current checkout is {current or 'unknown'}. Update the RunPod template/runtime before installing this setup."
            )
        _log(job, f"ComfyUI preflight OK: {current}")
    if expected_frontend and str(COMFYUI_FRONTEND_REF) != str(expected_frontend):
        raise RuntimeError(
            f"{manifest.name} is pinned to frontend {expected_frontend}; current template uses {COMFYUI_FRONTEND_REF}. "
            f"Set COMFYUI_FRONTEND_REF={expected_frontend} and restart/redeploy the Pod."
        )
    if expected_frontend:
        _log(job, f"Frontend preflight OK: {COMFYUI_FRONTEND_REF}")

    gpu_req = manifest.data.get("gpu", {})
    min_driver = gpu_req.get("min_driver")
    optional_driver_min = gpu_req.get("optional_driver_min")
    driver_floor = min_driver or optional_driver_min
    if driver_floor:
        try:
            driver = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                text=True, timeout=5,
            ).strip().splitlines()[0].strip()
            def drv(v: str):
                return tuple(int(x) for x in v.split(".")[:3])
            if drv(driver) < drv(str(driver_floor)):
                if min_driver:
                    raise RuntimeError(f"NVIDIA driver {driver} is below required {min_driver} for this setup")
                msg = (
                    f"NVIDIA driver {driver} is below {optional_driver_min}; optional RTX Video Super Resolution "
                    "may be unavailable. The supplied workflow has that RTX VSR node bypassed by default, "
                    "so core Video Generator installation will continue."
                )
                job.optional_missing.append(msg)
                _log(job, "WARNING: " + msg)
            else:
                _log(job, f"NVIDIA driver preflight OK: {driver}")
        except RuntimeError:
            raise
        except Exception as exc:
            _log(job, f"Could not verify NVIDIA driver version: {exc}")


def _safe_comfy_path(rel: str) -> Path:
    base = COMFYUI_DIR.resolve()
    target = (COMFYUI_DIR / rel).resolve(strict=False)
    if target != base and base not in target.parents:
        raise RuntimeError(f"Refusing path outside ComfyUI: {rel}")
    return target


def _cleanup_manifest_paths(job: Job, paths: list[str]) -> None:
    for rel in paths:
        target = _safe_comfy_path(rel)
        if not target.exists() and not target.is_symlink():
            continue
        _log(job, f"Removing superseded Video Generator dependency: {rel}")
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)


def _install_system_packages(job: Job, packages: list[str]) -> None:
    if not packages:
        return
    command_map = {"ffmpeg": "ffmpeg", "git": "git", "curl": "curl"}
    missing = [pkg for pkg in packages if shutil.which(command_map.get(pkg, pkg)) is None]
    if not missing:
        for pkg in packages:
            _log(job, f"System dependency already present: {pkg}")
        return
    _log(job, "Installing system dependencies: " + ", ".join(missing))
    _run(job, ["apt-get", "update"])
    _run(job, ["apt-get", "install", "-y", *missing])


def _wait_validate_comfy(job: Job, validation: dict[str, Any], timeout: int = 180) -> None:
    required_nodes = list(validation.get("required_node_types", []))
    optional_nodes = list(validation.get("optional_node_types", []))
    required_options = list(validation.get("required_model_options", []))
    required_paths = list(validation.get("required_paths", []))
    if not required_nodes and not optional_nodes and not required_options and not required_paths:
        return
    url = f"http://127.0.0.1:{COMFY_PORT}/object_info"
    deadline = time.time() + timeout
    last_error = "ComfyUI did not become ready"
    while time.time() < deadline:
        if job.cancel_requested:
            raise RuntimeError("Installation cancelled")
        try:
            response = requests.get(url, timeout=8)
            response.raise_for_status()
            info = response.json()
            missing_nodes = [name for name in required_nodes if name not in info]
            missing_options = []
            for check in required_options:
                node_type = check["node_type"]
                value = check["value"]
                node_info = info.get(node_type)
                if node_info is None or value not in json.dumps(node_info, ensure_ascii=False):
                    missing_options.append(f"{node_type}: {value}")
            missing_paths = [rel for rel in required_paths if not (COMFYUI_DIR / rel).exists()]
            if not missing_nodes and not missing_options and not missing_paths:
                missing_optional_nodes = [name for name in optional_nodes if name not in info]
                if missing_optional_nodes:
                    msg = "Optional nodes unavailable: " + ", ".join(missing_optional_nodes)
                    if msg not in job.optional_missing:
                        job.optional_missing.append(msg)
                    _log(job, "WARNING: " + msg)
                _log(job, "Runtime validation passed: required nodes and model selections are registered.")
                return
            bits = []
            if missing_nodes:
                bits.append("missing nodes: " + ", ".join(missing_nodes))
            if missing_options:
                bits.append("missing model selections: " + "; ".join(missing_options))
            if missing_paths:
                bits.append("missing required paths: " + ", ".join(missing_paths))
            last_error = " | ".join(bits)
        except Exception as exc:
            last_error = str(exc)
        time.sleep(3)
    raise RuntimeError("ComfyUI validation failed after restart: " + last_error)


def _manifest_validation_stamp(manifest: Manifest) -> Path:
    return RUNTIME_STATE_DIR / f"pack.{manifest.id}.validated"


def _manifest_digest(manifest: Manifest) -> str:
    return hashlib.sha256(manifest.path.read_bytes()).hexdigest()


def _clear_validation_stamp(manifest: Manifest) -> None:
    _manifest_validation_stamp(manifest).unlink(missing_ok=True)


def _write_validation_stamp(manifest: Manifest) -> None:
    RUNTIME_STATE_DIR.mkdir(parents=True, exist_ok=True)
    _manifest_validation_stamp(manifest).write_text(_manifest_digest(manifest) + "\n", encoding="utf-8")


def _validation_stamp_ok(manifest: Manifest) -> bool:
    if not manifest.data.get("validation"):
        return True
    stamp = _manifest_validation_stamp(manifest)
    try:
        return stamp.read_text(encoding="utf-8").strip() == _manifest_digest(manifest)
    except Exception:
        return False


def _status_for_manifest(manifest: Manifest) -> dict[str, Any]:
    required = []
    optional = []
    for asset in manifest.data.get("assets", []):
        if asset.get("type") != "hf_file":
            continue
        target = COMFYUI_DIR / asset["destination"]
        ok = _existing_ok(asset, target)
        (optional if asset.get("optional") else required).append(ok)
    for node in manifest.data.get("nodes", []):
        exists = (COMFYUI_DIR / "custom_nodes" / node["folder"] / ".git").exists()
        (optional if node.get("optional") else required).append(exists)
    if required and all(required) and _validation_stamp_ok(manifest):
        state = "installed"
    elif any(required):
        state = "partial"
    else:
        state = "not_installed"
    return {
        "state": state,
        "required_ready": sum(1 for x in required if x),
        "required_total": len(required),
        "optional_ready": sum(1 for x in optional if x),
        "optional_total": len(optional),
    }


def pack_catalog() -> list[dict[str, Any]]:
    from .manifest import load_manifests
    result = []
    for manifest in load_manifests():
        meta = manifest.data.get("ui", {})
        result.append({
            "id": manifest.id,
            "name": manifest.name,
            "description": manifest.data.get("description", ""),
            "estimated_gb": manifest.data.get("estimated_gb"),
            "badge": meta.get("badge", "READY"),
            "accent": meta.get("accent", "blue"),
            "gpu": manifest.data.get("gpu", {}),
            **_status_for_manifest(manifest),
        })
    return result


def create_install_job(pack_id: str) -> Job:
    get_manifest(pack_id)  # validates id
    with JOBS_LOCK:
        active = [j for j in JOBS.values() if j.status in ACTIVE_STATUSES]
        if active:
            current = max(active, key=lambda j: j.started_at)
            raise RuntimeError(f"Another install is already active: {current.pack_id}")
        job = Job(id=uuid.uuid4().hex[:12], pack_id=pack_id)
        JOBS[job.id] = job
    thread = threading.Thread(target=_install_worker, args=(job,), daemon=True)
    thread.start()
    return job


def get_job(job_id: str) -> Job | None:
    with JOBS_LOCK:
        return JOBS.get(job_id)


def cancel_job(job_id: str) -> bool:
    job = get_job(job_id)
    if not job:
        return False
    job.cancel_requested = True
    _log(job, "Cancellation requested…")
    return True


def _install_worker(job: Job) -> None:
    if not INSTALL_LOCK.acquire(blocking=False):
        job.status = "failed"
        job.phase = "Busy"
        job.error = "Another install is already active"
        _log(job, job.error)
        job.finished_at = time.time()
        return
    try:
        manifest = get_manifest(job.pack_id)
        _clear_validation_stamp(manifest)
        job.status = "running"
        _log(job, f"Starting {manifest.name}")
        job.phase = "Preflight"
        job.item = "Checking runtime compatibility"
        _runtime_preflight(job, manifest)
        assets: list[dict[str, Any]] = []
        for raw in manifest.data.get("assets", []):
            if raw.get("type") == "hf_repo_glob":
                job.phase = "Discovering LoRAs"
                assets.extend(_expand_repo_glob(job, raw))
            else:
                assets.append(raw)

        pre_assets = [asset for asset in assets if not asset.get("after_nodes", False)]
        post_assets = [asset for asset in assets if asset.get("after_nodes", False)]
        nodes = manifest.data.get("nodes", [])
        cleanup_paths = manifest.data.get("cleanup_paths", [])
        system_packages = manifest.data.get("system_packages", [])
        extra_steps = (1 if cleanup_paths else 0) + (1 if system_packages else 0)
        total = len(pre_assets) + len(nodes) + len(post_assets) + extra_steps + 1
        job.step_count = max(total, 1)
        step = 0

        if cleanup_paths:
            step += 1
            job.step_index = step
            job.phase = "Removing previous Video Generator runtime"
            job.item = "Superseded dependencies"
            job.percent = ((step - 1) / total) * 100
            _cleanup_manifest_paths(job, cleanup_paths)

        if system_packages:
            step += 1
            job.step_index = step
            job.phase = "Installing system dependencies"
            job.item = ", ".join(system_packages)
            job.percent = ((step - 1) / total) * 100
            _install_system_packages(job, system_packages)

        def install_asset(asset: dict[str, Any]) -> None:
            nonlocal step
            if job.cancel_requested:
                raise RuntimeError("Installation cancelled")
            step += 1
            job.step_index = step
            job.phase = asset.get("group", "Downloading")
            job.item = asset.get("label") or Path(asset.get("filename", "asset")).name
            job.bytes_done = job.bytes_total = 0
            progress_base = ((step - 1) / total) * 100
            progress_span = 100 / total
            job.percent = progress_base
            target = COMFYUI_DIR / asset["destination"]
            try:
                if asset.get("type") == "hf_file":
                    _download_hf_file(job, asset, target, progress_base, progress_span)
                else:
                    raise RuntimeError(f"Unknown asset type: {asset.get('type')}")
            except Exception as exc:
                if asset.get("optional", False):
                    job.optional_missing.append(f"{job.item}: {exc}")
                    _log(job, f"Optional asset skipped: {job.item}")
                    return
                raise

        for asset in pre_assets:
            install_asset(asset)

        for node in nodes:
            if job.cancel_requested:
                raise RuntimeError("Installation cancelled")
            step += 1
            job.step_index = step
            job.phase = "Installing custom nodes"
            job.item = node.get("label", node["folder"])
            job.percent = ((step - 1) / total) * 100
            try:
                _install_node(job, node)
            except Exception as exc:
                if node.get("optional", False):
                    msg = f"{job.item}: {exc}"
                    job.optional_missing.append(msg)
                    _log(job, f"Optional custom node skipped: {job.item}")
                    continue
                raise

        # Some model files live inside a custom-node folder. Install these only
        # after the node repo exists so a git clone cannot erase the model.
        for asset in post_assets:
            install_asset(asset)

        step += 1
        job.step_index = step
        job.phase = "Finalizing"
        job.item = "Restarting ComfyUI"
        job.percent = ((step - 1) / total) * 100
        restart = process_manager.restart_comfy()
        if not restart.get("managed", False) and restart.get("reason"):
            job.optional_missing.append(restart["reason"])

        job.phase = "Validating runtime"
        job.item = "Checking nodes and model registrations"
        _wait_validate_comfy(job, manifest.data.get("validation", {}))
        _write_validation_stamp(manifest)

        for reminder in manifest.data.get("manual_items", []):
            _log(job, "Manual item: " + reminder)

        job.percent = 100.0
        job.status = "completed"
        job.phase = "Ready"
        job.item = ""
        _log(job, "Setup complete.")
    except Exception as exc:
        job.error = str(exc)
        if "cancelled" in str(exc).lower():
            job.status = "cancelled"
            job.phase = "Cancelled"
        else:
            job.status = "failed"
            job.phase = "Failed"
        _log(job, str(exc))
    finally:
        job.finished_at = time.time()
        INSTALL_LOCK.release()


def custom_lora_job(repo_id: str, filename: str | None = None, revision: str = "main", repo_type: str = "model") -> Job:
    with JOBS_LOCK:
        active = [j for j in JOBS.values() if j.status in ACTIVE_STATUSES]
        if active:
            current = max(active, key=lambda j: j.started_at)
            raise RuntimeError(f"Another install is already active: {current.pack_id}")
        job = Job(id=uuid.uuid4().hex[:12], pack_id="custom-lora")
        JOBS[job.id] = job

    def worker() -> None:
        if not INSTALL_LOCK.acquire(blocking=False):
            job.status = "failed"
            job.phase = "Busy"
            job.error = "Another install is already active"
            _log(job, job.error)
            job.finished_at = time.time()
            return
        try:
            job.status = "running"
            base_asset = {
                "repo_id": repo_id,
                "revision": revision,
                "repo_type": repo_type,
                "destination": "models/loras",
                "flatten": True,
                "patterns": ["*.safetensors"],
            }
            if filename:
                assets = [{
                    "type": "hf_file",
                    "label": Path(filename).name,
                    "repo_id": repo_id,
                    "revision": revision,
                    "repo_type": repo_type,
                    "filename": filename,
                    "destination": str(Path("models/loras") / Path(filename).name),
                }]
            else:
                job.phase = "Discovering LoRAs"
                assets = _expand_repo_glob(job, base_asset)
            if not assets:
                raise RuntimeError("No .safetensors files found")
            job.step_count = len(assets)
            for idx, asset in enumerate(assets, 1):
                job.step_index = idx
                job.phase = "Downloading custom LoRA"
                job.item = asset["label"]
                base = ((idx - 1) / len(assets)) * 100
                span = 100 / len(assets)
                _download_hf_file(job, asset, COMFYUI_DIR / asset["destination"], base, span)
            job.percent = 100
            job.status = "completed"
            job.phase = "Ready"
            _log(job, "Custom LoRA download complete. Refresh ComfyUI model lists if it is already open.")
        except Exception as exc:
            job.error = str(exc)
            job.status = "failed"
            job.phase = "Failed"
            _log(job, str(exc))
        finally:
            job.finished_at = time.time()
            INSTALL_LOCK.release()

    threading.Thread(target=worker, daemon=True).start()
    return job

