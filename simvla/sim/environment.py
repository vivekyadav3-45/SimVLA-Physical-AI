"""PyBullet tabletop environment with a Franka Panda arm (Phases 1-2)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pybullet as p
import pybullet_data
from pybullet_utils import bullet_client

from simvla.config import SimConfig
from simvla.robot import RobotArm
from simvla.scene_layout import CUBE_SPAWNS, CONTAINER_SPAWNS, make_scene_layout

log = logging.getLogger(__name__)

TABLE_TOP_Z = 0.0          # table surface is the world z=0 plane for convenience
CUBE_HALF = 0.02           # 4 cm cubes
CUBE_MASS = 0.05
ROBOT_BASE_POSITION = (0.0, 0.0, 0.0)   # arm is bolted to the table at the origin

CUBE_RGBA = {
    "red": (0.9, 0.1, 0.1, 1.0),
    "blue": (0.1, 0.2, 0.9, 1.0),
    "green": (0.1, 0.8, 0.2, 1.0),
    "yellow": (0.95, 0.85, 0.1, 1.0),
}
CONTAINER_RGBA = {
    "red": (0.6, 0.1, 0.1, 1.0),
    "blue": (0.1, 0.15, 0.6, 1.0),
}


@dataclass
class CameraFrame:
    rgb: np.ndarray            # (H, W, 3) uint8
    depth_buffer: np.ndarray   # (H, W) float32, raw z-buffer in [0, 1]
    segmentation: np.ndarray   # (H, W) int32, body unique ids
    view_matrix: tuple
    proj_matrix: tuple
    width: int
    height: int
    near: float
    far: float


class SimulationEnvironment:
    CAMERA_EYE = (0.45, 0.0, 0.9)
    CAMERA_TARGET = (0.45, 0.0, 0.0)
    CAMERA_UP = (0.0, 1.0, 0.0)
    CAMERA_ALTERNATES = {
        "positive_y": (0.45, 0.42, 0.90),
        "negative_y": (0.45, -0.42, 0.90),
        "front": (0.85, 0.0, 0.90),
        "rear": (0.05, 0.0, 0.90),
    }
    CAMERA_FOV = 60.0
    CAMERA_NEAR = 0.05
    CAMERA_FAR = 2.0

    def __init__(self, config: Optional[SimConfig] = None) -> None:
        self.config = config or SimConfig.from_env()
        self._client: Optional[bullet_client.BulletClient] = None
        self.bodies: dict[str, int] = {}
        self.arm: Optional[RobotArm] = None
        self.scene_layout = make_scene_layout()

    # ---- lifecycle -------------------------------------------------
    def connect(self) -> None:
        mode = p.GUI if self.config.gui else p.DIRECT
        self._client = bullet_client.BulletClient(connection_mode=mode)
        self._client.setAdditionalSearchPath(pybullet_data.getDataPath())
        self.reset()
        log.info("Simulation connected (gui=%s)", self.config.gui)

    def disconnect(self) -> None:
        if self._client is not None:
            self._client.disconnect()
            self._client = None

    def __enter__(self) -> "SimulationEnvironment":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.disconnect()

    @property
    def client(self) -> bullet_client.BulletClient:
        if self._client is None:
            raise RuntimeError("Simulation not connected; call connect() first")
        return self._client

    # ---- world building -------------------------------------------
    def reset(self, *, randomize_cubes: bool = False, seed: Optional[int] = None, obstacle: bool = False) -> None:
        # Generate and validate the layout before destroying the previous scene.
        layout = make_scene_layout(randomized=randomize_cubes, seed=seed)
        c = self.client
        c.resetSimulation()
        c.setGravity(0, 0, -9.81)
        c.setTimeStep(self.config.time_step)
        self.bodies = {}
        self.motion_routes = []
        self._build_floor_and_table()
        for color, (x, y) in layout.cube_positions.items():
            self.bodies[f"{color}_cube"] = self._spawn_cube(color, x, y)
        for color, (x, y) in CONTAINER_SPAWNS.items():
            self.bodies[f"{color}_container"] = self._spawn_container(color, x, y)
        if obstacle:
            half = [.025, .035, .085]
            col = c.createCollisionShape(p.GEOM_BOX, halfExtents=half)
            vis = c.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=(.85, .52, .12, 1))
            self.bodies["obstacle_barrier"] = c.createMultiBody(
                0, col, vis, basePosition=[.60, 0, half[2]])
        self.arm = RobotArm(c, self.step, base_position=ROBOT_BASE_POSITION)
        self.bodies["robot"] = self.arm.body_id
        self.step(self.config.settle_steps)
        self.scene_layout = layout

    def _build_floor_and_table(self) -> None:
        c = self.client
        self.bodies["floor"] = c.loadURDF("plane.urdf", [0, 0, -0.7])
        half = [0.6, 0.5, 0.02]
        col = c.createCollisionShape(p.GEOM_BOX, halfExtents=half)
        vis = c.createVisualShape(p.GEOM_BOX, halfExtents=half,
                                  rgbaColor=(0.35, 0.35, 0.38, 1.0))
        table = c.createMultiBody(0, col, vis,
                                  basePosition=[0.4, 0.0, TABLE_TOP_Z - half[2]])
        c.changeDynamics(table, -1, lateralFriction=1.0)
        self.bodies["table"] = table

    def _spawn_cube(self, color: str, x: float, y: float) -> int:
        c = self.client
        h = CUBE_HALF
        col = c.createCollisionShape(p.GEOM_BOX, halfExtents=[h, h, h])
        vis = c.createVisualShape(p.GEOM_BOX, halfExtents=[h, h, h],
                                  rgbaColor=CUBE_RGBA[color])
        body = c.createMultiBody(CUBE_MASS, col, vis,
                                 basePosition=[x, y, TABLE_TOP_Z + h + 0.001])
        c.changeDynamics(body, -1, lateralFriction=1.0,
                         spinningFriction=0.01, rollingFriction=0.001)
        return body

    def _spawn_container(self, color: str, x: float, y: float) -> int:
        """Open-top box: one floor plate and four walls as a static compound body."""
        c = self.client
        t, wall_h, inner = 0.005, 0.025, 0.07   # half-thickness, half-height, half-inner
        outer = inner + 2 * t
        boxes = [
            ([outer, outer, t], [0, 0, t]),                                # floor
            ([outer, t, wall_h], [0, inner + t, 2 * t + wall_h]),          # +y wall
            ([outer, t, wall_h], [0, -(inner + t), 2 * t + wall_h]),       # -y wall
            ([t, inner, wall_h], [inner + t, 0, 2 * t + wall_h]),          # +x wall
            ([t, inner, wall_h], [-(inner + t), 0, 2 * t + wall_h]),       # -x wall
        ]
        extents = [b[0] for b in boxes]
        offsets = [b[1] for b in boxes]
        n = len(boxes)
        col = c.createCollisionShapeArray(
            shapeTypes=[p.GEOM_BOX] * n, halfExtents=extents,
            collisionFramePositions=offsets)
        vis = c.createVisualShapeArray(
            shapeTypes=[p.GEOM_BOX] * n, halfExtents=extents,
            visualFramePositions=offsets,
            rgbaColors=[CONTAINER_RGBA[color]] * n)
        return c.createMultiBody(0, col, vis,
                                 basePosition=[x, y, TABLE_TOP_Z])

    # ---- simulation ------------------------------------------------
    def step(self, n: int = 1) -> None:
        for _ in range(n):
            self.client.stepSimulation()

    def get_position(self, name: str) -> tuple[float, float, float]:
        pos, _ = self.client.getBasePositionAndOrientation(self.bodies[name])
        return tuple(pos)

    # ---- camera ----------------------------------------------------
    def capture(self, *, view: str = "primary") -> CameraFrame:
        c, cfg = self.client, self.config
        if view == "primary":
            eye = self.CAMERA_EYE
        elif view in self.CAMERA_ALTERNATES:
            eye = self.CAMERA_ALTERNATES[view]
        else:
            raise ValueError(f"Unknown camera view: {view}")
        view = c.computeViewMatrix(eye, self.CAMERA_TARGET, self.CAMERA_UP)
        proj = c.computeProjectionMatrixFOV(
            self.CAMERA_FOV, cfg.camera_width / cfg.camera_height,
            self.CAMERA_NEAR, self.CAMERA_FAR)
        w, h, rgba, depth, seg = c.getCameraImage(
            cfg.camera_width, cfg.camera_height, view, proj,
            renderer=p.ER_TINY_RENDERER)   # CPU renderer, works on integrated graphics
        rgb = np.reshape(rgba, (h, w, 4))[:, :, :3].astype(np.uint8)
        return CameraFrame(
            rgb=rgb,
            depth_buffer=np.reshape(depth, (h, w)).astype(np.float32),
            segmentation=np.reshape(seg, (h, w)).astype(np.int32),
            view_matrix=tuple(view), proj_matrix=tuple(proj),
            width=w, height=h, near=self.CAMERA_NEAR, far=self.CAMERA_FAR)
