from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

from .config import (
    BASE_READY,
    BASE_STATUS,
    COMFYUI_DIR,
    COMFY_READY,
    COMFY_PORT,
    COMFYUI_FRONTEND_REF,
    JUPYTER_READY,
    JUPYTER_PORT,
    RUNTIME_STATE_DIR,
    WORKSPACE,
    comfy_python,
    jupyter_python,
)


class ProcessManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.comfy: subprocess.Popen | None = None
        self.jupyter: subprocess.Popen | None = None
        self._watcher_started = False
        RUNTIME_STATE_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def port_open(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            return sock.connect_ex(("127.0.0.1", port)) == 0

    @staticmethod
    def _http_ok(url: str, expect_json: bool = False) -> bool:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "workflow-hub-health/5"})
            with urllib.request.urlopen(req, timeout=1.5) as res:
                if res.status != 200:
                    return False
                if expect_json:
                    json.loads(res.read().decode("utf-8"))
                return True
        except Exception:
            return False

    @classmethod
    def comfy_healthy(cls) -> bool:
        return cls._http_ok(f"http://127.0.0.1:{COMFY_PORT}/system_stats", expect_json=True)

    @classmethod
    def jupyter_healthy(cls) -> bool:
        return cls._http_ok(f"http://127.0.0.1:{JUPYTER_PORT}/api", expect_json=True)

    @staticmethod
    def _pidfile(name: str) -> Path:
        return RUNTIME_STATE_DIR / f"{name}.pid"

    @classmethod
    def _read_live_pid(cls, name: str) -> int | None:
        p = cls._pidfile(name)
        try:
            pid = int(p.read_text().strip())
            if psutil.pid_exists(pid):
                proc = psutil.Process(pid)
                if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                    return pid
        except Exception:
            pass
        p.unlink(missing_ok=True)
        return None

    @classmethod
    def _write_pid(cls, name: str, pid: int) -> None:
        cls._pidfile(name).write_text(str(pid))

    @classmethod
    def _clear_pid(cls, name: str) -> None:
        cls._pidfile(name).unlink(missing_ok=True)

    @staticmethod
    def _terminate_pid(pid: int | None) -> None:
        if not pid:
            return
        try:
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                child.terminate()
            parent.terminate()
            _, alive = psutil.wait_procs([parent, *children], timeout=8)
            for p in alive:
                p.kill()
        except Exception:
            pass

    @staticmethod
    def _terminate(proc: subprocess.Popen | None) -> None:
        if proc is None or proc.poll() is not None:
            return
        ProcessManager._terminate_pid(proc.pid)

    def start_comfy(self) -> dict:
        with self._lock:
            if not COMFY_READY.exists():
                return {"running": False, "starting": True, "managed": False, "port": COMFY_PORT}

            if self.comfy is not None and self.comfy.poll() is None:
                return {
                    "running": self.comfy_healthy(),
                    "starting": not self.comfy_healthy(),
                    "managed": True,
                    "port": COMFY_PORT,
                }

            existing_pid = self._read_live_pid("comfyui")
            if existing_pid is not None:
                return {
                    "running": self.comfy_healthy(),
                    "starting": not self.comfy_healthy(),
                    "managed": False,
                    "port": COMFY_PORT,
                }

            # If something unknown owns the port, never spawn a duplicate.
            if self.port_open(COMFY_PORT):
                return {
                    "running": self.comfy_healthy(),
                    "starting": not self.comfy_healthy(),
                    "managed": False,
                    "port": COMFY_PORT,
                }

            main_py = COMFYUI_DIR / "main.py"
            if not main_py.exists():
                return {"running": False, "starting": True, "managed": False, "port": COMFY_PORT}

            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            log_path = WORKSPACE / "workflow-hub-logs" / "comfyui.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log = open(log_path, "a", buffering=1)
            self.comfy = subprocess.Popen(
                [
                    str(comfy_python()), "main.py",
                    "--listen", "0.0.0.0",
                    "--port", str(COMFY_PORT),
                    "--front-end-version", f"Comfy-Org/ComfyUI_frontend@{COMFYUI_FRONTEND_REF}",
                ],
                cwd=COMFYUI_DIR,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            self._write_pid("comfyui", self.comfy.pid)
            return {"running": False, "starting": True, "managed": True, "port": COMFY_PORT}

    def restart_comfy(self) -> dict:
        with self._lock:
            pid = self.comfy.pid if self.comfy is not None and self.comfy.poll() is None else self._read_live_pid("comfyui")
            self._terminate_pid(pid)
            self.comfy = None
            self._clear_pid("comfyui")
            for _ in range(40):
                if not self.port_open(COMFY_PORT):
                    break
                time.sleep(0.25)
            return self.start_comfy()

    def start_jupyter(self) -> dict:
        with self._lock:
            if not JUPYTER_READY.exists():
                return {"running": False, "starting": True, "managed": False, "port": JUPYTER_PORT}

            if self.jupyter is not None and self.jupyter.poll() is None:
                return {
                    "running": self.jupyter_healthy(),
                    "starting": not self.jupyter_healthy(),
                    "managed": True,
                    "port": JUPYTER_PORT,
                }

            existing_pid = self._read_live_pid("jupyter")
            if existing_pid is not None:
                return {
                    "running": self.jupyter_healthy(),
                    "starting": not self.jupyter_healthy(),
                    "managed": False,
                    "port": JUPYTER_PORT,
                }

            if self.port_open(JUPYTER_PORT):
                return {
                    "running": self.jupyter_healthy(),
                    "starting": not self.jupyter_healthy(),
                    "managed": False,
                    "port": JUPYTER_PORT,
                }

            py = jupyter_python()
            cmd = [
                str(py), "-m", "jupyterlab",
                "--ip=0.0.0.0",
                f"--port={JUPYTER_PORT}",
                "--no-browser",
                "--allow-root",
                f"--ServerApp.root_dir={WORKSPACE}",
                "--ServerApp.port_retries=0",
                "--IdentityProvider.token=",
                "--ServerApp.password=",
            ]
            log_path = WORKSPACE / "workflow-hub-logs" / "jupyter.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log = open(log_path, "a", buffering=1)
            self.jupyter = subprocess.Popen(
                cmd,
                cwd=WORKSPACE,
                env=os.environ.copy(),
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            self._write_pid("jupyter", self.jupyter.pid)
            return {"running": False, "starting": True, "managed": True, "port": JUPYTER_PORT}

    def start_watchdog(self) -> None:
        with self._lock:
            if self._watcher_started:
                return
            self._watcher_started = True

        def loop() -> None:
            while True:
                try:
                    if self.comfy is not None and self.comfy.poll() is not None:
                        self.comfy = None
                        self._clear_pid("comfyui")
                    if self.jupyter is not None and self.jupyter.poll() is not None:
                        self.jupyter = None
                        self._clear_pid("jupyter")

                    if COMFY_READY.exists() and not self.comfy_healthy():
                        self.start_comfy()
                    if JUPYTER_READY.exists() and not self.jupyter_healthy():
                        self.start_jupyter()
                except Exception:
                    pass
                time.sleep(3)

        threading.Thread(target=loop, name="service-watchdog", daemon=True).start()

    def base_status(self) -> dict:
        text = "Starting"
        try:
            if BASE_STATUS.exists():
                text = BASE_STATUS.read_text().strip() or text
        except Exception:
            pass
        return {"ready": BASE_READY.exists(), "status": text}

    def status(self) -> dict:
        comfy_running = self.comfy_healthy()
        jupyter_running = self.jupyter_healthy()
        return {
            "base": self.base_status(),
            "comfyui": {
                "running": comfy_running,
                "starting": COMFY_READY.exists() and not comfy_running,
                "ready": COMFY_READY.exists(),
                "port": COMFY_PORT,
                "managed": self._read_live_pid("comfyui") is not None,
            },
            "jupyter": {
                "running": jupyter_running,
                "starting": JUPYTER_READY.exists() and not jupyter_running,
                "ready": JUPYTER_READY.exists(),
                "port": JUPYTER_PORT,
                "managed": self._read_live_pid("jupyter") is not None,
            },
        }


process_manager = ProcessManager()
