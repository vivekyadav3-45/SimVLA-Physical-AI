"""Assign a distinct placement position for crowded tabletop containers."""

from collections import defaultdict


# The supplied scene has 140 mm internal container width and 40 mm cubes.
# These 70 mm-spaced positions leave a nominal 15 mm margin to each wall.
FOUR_CUBE_SLOTS = (
    (-0.035, -0.035),
    (-0.035, 0.035),
    (0.035, -0.035),
    (0.035, 0.035),
)


def build_placement_offsets(plan):
    """Keep the proven centre placement for 1–2 cubes; spread 3–4 cubes."""
    by_destination = defaultdict(list)
    for step in plan.steps:
        by_destination[step.destination_color].append(step.object_color)

    offsets = {}
    for colors in by_destination.values():
        if len(colors) >= 3:
            if len(colors) > len(FOUR_CUBE_SLOTS):
                raise ValueError("Container capacity exceeded.")
            offsets.update(zip(colors, FOUR_CUBE_SLOTS))
    return offsets
