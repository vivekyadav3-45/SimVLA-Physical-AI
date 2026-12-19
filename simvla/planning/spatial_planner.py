"""Phase 13: camera-grounded spatial ranking and validated executable plans."""

from dataclasses import dataclass, replace
import math

from simvla.language.parser import COLORS, InstructionError
from simvla.planning.phase8_planner import build_phase8_plan, validate_phase8_plan
from simvla.visibility_recovery import search_visible_cube


# Estimates within 5 mm are treated as tied; ties use the fixed scene colour order.
TIE_TOLERANCE_M = 0.005


def _xyz(position):
    try:
        point = tuple(float(v) for v in position)
    except (TypeError, ValueError) as exc:
        raise InstructionError("Spatial observation has invalid coordinates.") from exc
    if len(point) != 3 or not all(math.isfinite(v) for v in point):
        raise InstructionError("Spatial observation has invalid coordinates.")
    return point


@dataclass(frozen=True)
class SpatialRanking:
    color: str
    center_xyz_m: tuple[float, float, float]
    score_m: float
    camera_view: str
    method: str


@dataclass(frozen=True)
class SpatialDecision:
    plan: object
    query: object
    reference_xy_m: tuple[float, float] | None
    metric: str
    ranking: tuple[SpatialRanking, ...]
    selected_colors: tuple[str, ...]
    tie_at_cutoff: bool
    observations: tuple[dict, ...]

    def to_dict(self):
        return {
            "phase": 13,
            "planner": "camera_grounded_spatial_ranking",
            "query": self.query.to_dict(),
            "reference_xy_m": self.reference_xy_m,
            "metric": self.metric,
            "ranking": [
                {"rank": i, "color": row.color, "center_xyz_m": row.center_xyz_m,
                 "score_m": row.score_m, "camera_view": row.camera_view,
                 "method": row.method}
                for i, row in enumerate(self.ranking, 1)
            ],
            "selected_colors": list(self.selected_colors),
            "tie_tolerance_m": TIE_TOLERANCE_M,
            "tie_at_cutoff": self.tie_at_cutoff,
            "tie_rule": "Values within 5 mm share a rank; ties ordered red, blue, green, yellow.",
            "observations": list(self.observations),
        }


def _sort_ties(rows, descending):
    """Stable groups anchored on the best score, with no fuzzy comparator."""
    ordered = sorted(rows, key=lambda row: row.score_m, reverse=descending)
    result = []
    while ordered:
        anchor = ordered[0].score_m
        group = [r for r in ordered if abs(r.score_m - anchor) <= TIE_TOLERANCE_M]
        result.extend(sorted(group, key=lambda r: COLORS.index(r.color)))
        grouped = {r.color for r in group}
        ordered = [r for r in ordered if r.color not in grouped]
    return tuple(result)


def resolve_spatial_query(query, env, detector):
    """Rank all four cubes from fresh calibrated camera observations.

    Known static reference geometry (robot base/container centre) is allowed;
    the cube ground-truth poses and sampled spawn positions are never read.
    """
    if query.reference == "robot":
        reference = _xyz(env.arm.base_position)[:2]
    elif query.reference in {"red_container", "blue_container"}:
        if query.reference not in env.bodies:
            raise InstructionError("Requested reference container is missing.")
        reference = _xyz(env.get_position(query.reference))[:2]
    elif query.reference == "primary_camera":
        reference = None
    else:
        raise InstructionError("Unsupported spatial reference.")

    candidates = []
    observations = []
    missing = []
    coordinate_metric = query.relation in {"leftmost", "rightmost"}
    if coordinate_metric != (reference is None):
        raise InstructionError("Invalid spatial relation/reference combination.")
    for color in COLORS:
        name = f"{color}_cube"
        if name not in env.bodies:
            missing.append(color)
            continue
        result = search_visible_cube(env, detector, color, int(env.bodies[name]))
        observations.append(result.to_dict(color))
        if result.detection is None:
            missing.append(color)
            continue
        center = _xyz(result.detection.center_position)
        score = center[0] if coordinate_metric else math.dist(center[:2], reference)
        candidates.append(SpatialRanking(color, center, score, result.view, result.method))
    if missing:
        raise InstructionError(
            "Cannot safely rank all cubes; camera could not reliably detect: "
            + ", ".join(missing) + ". No robot motion was started."
        )
    if len(candidates) != 4 or not 1 <= query.count <= len(candidates):
        raise InstructionError("Spatial ranking requires four distinct detected cubes.")

    descending = query.relation in {"farthest", "rightmost"}
    ranking = _sort_ties(candidates, descending)
    selected = tuple(r.color for r in ranking[:query.count])
    remaining = tuple(r.color for r in ranking[query.count:])
    tie_at_cutoff = query.count < len(ranking) and abs(
        ranking[query.count-1].score_m - ranking[query.count].score_m
    ) <= TIE_TOLERANCE_M
    commands = [f"move the {color} cube to the {query.destination} container" for color in selected]
    if query.remaining_destination:
        commands.extend(
            f"move the {color} cube to the {query.remaining_destination} container"
            for color in remaining
        )
    plan = replace(build_phase8_plan("; ".join(commands)), source_text=query.instruction)
    validate_phase8_plan(plan)
    return SpatialDecision(
        plan, query, reference,
        "world_x_coordinate_m (primary camera left to right)" if coordinate_metric
        else "planar_euclidean_distance_m",
        ranking, selected, tie_at_cutoff, tuple(observations),
    )
