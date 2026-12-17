"""Local FastAPI bridge from the SimVLA dashboard to the Phase 9 PyBullet engine."""
from __future__ import annotations

import io
import json
import logging
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
import pybullet as p

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from simvla.config import SimConfig
from simvla.execution.phase9_executor import execute_phase9_plan
from simvla.language.parser import InstructionError
from simvla.planning.phase8_planner import build_phase8_plan, validate_phase8_plan
from simvla.perception import VisionGuidedController
from simvla.sim import SimulationEnvironment

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("simvla.dashboard")

app = FastAPI(title="SimVLA Dashboard API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

class RunRequest(BaseModel):
    instruction: str = Field(min_length=8, max_length=500)

class Runtime:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.thread: threading.Thread | None = None
        self.env: SimulationEnvironment | None = None
        self.status: dict[str, Any] = {
            "state": "idle", "message": "Simulation is ready",
            "success": None, "completed_steps": 0, "total_steps": 0,
            "stopped_early": False, "results": [], "instruction": "",
            "started_at": None, "finished_at": None, "report_path": None,
        }

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return json.loads(json.dumps(self.status))

    def start(self, instruction: str) -> None:
        with self.lock:
            if self.status["state"] == "running":
                raise HTTPException(409, "A simulation task is already running.")
            if self.env is not None:
                try:
                    self.env.disconnect()
                except Exception:
                    pass
                self.env = None
            self.status = {
                "state": "starting", "message": "Validating instruction and starting simulation",
                "success": None, "completed_steps": 0, "total_steps": 0,
                "stopped_early": False, "results": [], "instruction": instruction,
                "started_at": time.time(), "finished_at": None, "report_path": None,
            }
            self.thread = threading.Thread(target=self._run, args=(instruction,), daemon=True)
            self.thread.start()

    def _run(self, instruction: str) -> None:
        try:
            plan = build_phase8_plan(instruction)
            validate_phase8_plan(plan)
            with self.lock:
                self.status["plan"] = plan.to_dict()
                self.status["total_steps"] = len(plan.steps)
                self.status["state"] = "running"
                self.status["message"] = "Executing with Phase 9 checkpoints"
            cfg = SimConfig(gui=False, camera_width=960, camera_height=640)
            env = SimulationEnvironment(cfg)
            env.connect()
            with self.lock:
                self.env = env
            controller = VisionGuidedController(env)
            report = execute_phase9_plan(plan, env, controller)
            payload = report.to_dict()
            report_dir = PROJECT_ROOT / "reports"
            report_dir.mkdir(exist_ok=True)
            report_path = report_dir / "dashboard_phase9_latest.json"
            report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            with self.lock:
                self.status.update({
                    "state": "completed" if report.success else "failed",
                    "message": "All requested placements verified" if report.success else "Execution stopped; inspect the failed checkpoint",
                    "success": report.success,
                    "completed_steps": report.completed_steps,
                    "total_steps": report.total_steps,
                    "stopped_early": report.stopped_early,
                    "results": [r.__dict__ for r in report.results],
                    "started_at": report.started_at,
                    "finished_at": report.finished_at,
                    "report_path": str(report_path),
                    "plan": plan.to_dict(),
                })
        except Exception as exc:
            log.exception("Dashboard simulation failed")
            with self.lock:
                self.status.update({
                    "state": "error", "success": False,
                    "message": f"{type(exc).__name__}: {exc}",
                    "finished_at": time.time(),
                })

    def reset(self) -> None:
        with self.lock:
            if self.status["state"] in ("running", "starting"):
                raise HTTPException(409, "Wait for the current task to finish before resetting.")
            if self.env is not None:
                self.env.reset()
            self.status = {
                "state": "idle", "message": "Simulation reset and ready",
                "success": None, "completed_steps": 0, "total_steps": 0,
                "stopped_early": False, "results": [], "instruction": "",
                "started_at": None, "finished_at": None, "report_path": None,
            }

runtime = Runtime()

@app.get("/api/health")
def health():
    return {"ok": True, "service": "SimVLA Dashboard API", "version": "1.0.0"}

@app.get("/api/status")
def status():
    return runtime.snapshot()

@app.post("/api/run")
def run(request: RunRequest):
    try:
        build_phase8_plan(request.instruction)
    except (InstructionError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    runtime.start(request.instruction)
    return {"accepted": True, "message": "Simulation task accepted"}

@app.post("/api/reset")
def reset():
    runtime.reset()
    return {"ok": True, "message": "Simulation reset"}

@app.get("/api/camera")
def camera():
    with runtime.lock:
        if runtime.status["state"] in ("running", "starting"):
            raise HTTPException(409, "Camera snapshot is available after the current motion sequence finishes.")
        env = runtime.env
        if env is None:
            raise HTTPException(404, "Start a simulation to activate the camera.")
        try:
            # Dedicated dashboard overview camera. Do not alter the calibrated
            # Phase 4 perception camera or its vision coordinate transforms.
            width, height = 1280, 800
            eye = (2.35, -3.10, 2.35)
            target = (0.40, 0.0, 0.22)
            up = (0.0, 0.0, 1.0)
            view = env.client.computeViewMatrix(eye, target, up)
            projection = env.client.computeProjectionMatrixFOV(
                fov=62.0, aspect=width / height, nearVal=0.05, farVal=8.0
            )
            _, _, rgba, _, _ = env.client.getCameraImage(
                width, height, view, projection, renderer=p.ER_TINY_RENDERER
            )
            from PIL import Image
            image = Image.frombytes("RGBA", (width, height), bytes(rgba)).convert("RGB")
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=88, optimize=True)
            return Response(
                buffer.getvalue(),
                media_type="image/jpeg",
                headers={"Cache-Control": "no-store"},
            )
        except Exception as exc:
            raise HTTPException(503, f"Camera capture unavailable: {exc}")

@app.on_event("shutdown")
def shutdown():
    with runtime.lock:
        if runtime.env is not None:
            runtime.env.disconnect()
            runtime.env = None
