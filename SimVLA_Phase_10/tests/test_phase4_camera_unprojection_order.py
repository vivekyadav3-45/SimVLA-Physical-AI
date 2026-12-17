"""Regression test for PyBullet OpenGL camera matrix composition order."""
from types import SimpleNamespace

import numpy as np

from simvla.perception.vision import ColorObjectDetector


def test_unproject_uses_projection_times_view_for_column_major_matrices():
    # Deliberately non-commuting transforms: swapping the order changes XYZ.
    view = np.array([
        [1.0, 0.0, 0.0, 0.25],
        [0.0, 1.0, 0.0, -0.10],
        [0.0, 0.0, 1.0, 0.30],
        [0.0, 0.0, 0.0, 1.0],
    ])
    proj = np.array([
        [2.0, 0.0, 0.0, 0.0],
        [0.0, 3.0, 0.0, 0.0],
        [0.0, 0.0, 4.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ])
    frame = SimpleNamespace(
        view_matrix=tuple(view.flatten(order="F")),
        proj_matrix=tuple(proj.flatten(order="F")),
        width=1,
        height=1,
    )
    actual = ColorObjectDetector._unproject(0, 0, 0.5, frame)
    clip = np.array([0.0, 0.0, 0.0, 1.0])
    expected_h = np.linalg.inv(proj @ view) @ clip
    expected = expected_h[:3] / expected_h[3]
    wrong_h = np.linalg.inv(view @ proj) @ clip
    wrong = wrong_h[:3] / wrong_h[3]
    np.testing.assert_allclose(actual, expected, atol=1e-12)
    assert not np.allclose(actual, wrong)
