from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SceneVerification:
    verified: bool
    object_position: tuple[float, float, float] | None
    destination_position: tuple[float, float, float] | None
    reason: str


def verify_object_in_container(
    env: Any,
    object_color: str,
    destination_color: str,
    *,
    xy_tolerance: float = 0.065,
    min_z: float = 0.015,
    max_z: float = 0.14,
) -> SceneVerification:
    """Independently verify the cube's simulated final pose against container bounds."""
    object_name = f"{object_color}_cube"
    destination_name = f"{destination_color}_container"
    if object_name not in env.bodies or destination_name not in env.bodies:
        return SceneVerification(
            False, None, None, "object or destination is missing from the scene"
        )

    obj = tuple(float(v) for v in env.get_position(object_name))
    dst = tuple(float(v) for v in env.get_position(destination_name))
    if len(obj) != 3 or len(dst) != 3:
        return SceneVerification(False, obj, dst, "unexpected position dimensionality")

    inside_xy = (
        abs(obj[0] - dst[0]) < xy_tolerance and abs(obj[1] - dst[1]) < xy_tolerance
    )
    inside_z = min_z <= obj[2] <= max_z
    if inside_xy and inside_z:
        return SceneVerification(
            True, obj, dst, "cube is within the configured container region"
        )
    return SceneVerification(
        False,
        obj,
        dst,
        f"cube is outside container region (xy_ok={inside_xy}, z_ok={inside_z})",
    )
