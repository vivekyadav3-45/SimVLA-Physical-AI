"""Synthetic RGB-D and fake-camera tests; requires only NumPy."""
import unittest
from types import SimpleNamespace

import numpy as np

from simvla.visibility_recovery import (
    ALTERNATE_VIEWS, recover_body_cube, search_visible_cube,
)


def frame(*, visible=True, color=(230, 205, 25), body_id=7, narrow=False):
    width = height = 200
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    depth = np.ones((height, width), dtype=float)
    seg = np.full((height, width), -1, dtype=np.int64)
    if visible:
        # With the orthographic projection below, 16 pixels span 40 mm.
        ys, xs = slice(92, 108), slice(92, 96 if narrow else 108)
        rgb[ys, xs] = color
        depth[ys, xs] = 0.52  # top z = 0.04 m
        seg[ys, xs] = (3 << 24) | body_id
    view = np.eye(4)
    proj = np.diag([4.0, 4.0, 1.0, 1.0])
    return SimpleNamespace(
        width=width, height=height, rgb=rgb, depth_buffer=depth, segmentation=seg,
        view_matrix=tuple(view.flatten(order="F")),
        proj_matrix=tuple(proj.flatten(order="F")),
    )


class FakeEnvironment:
    def __init__(self, frames):
        self.frames = frames
        self.called = []

    def capture(self, *, view="primary"):
        self.called.append(view)
        return self.frames.get(view, frame(visible=False))

    def get_position(self, name):
        raise AssertionError("Visibility recovery must never read a ground truth pose")


class FakeDetector:
    cube_half_height = 0.02

    def __init__(self, detection=None):
        self.detection = detection

    def find_color(self, frame, color, body_id=None):
        return self.detection


class VisibilityRecoveryTests(unittest.TestCase):
    def test_recovers_known_yellow_rgbd_pixels(self):
        detection = recover_body_cube(frame(), "yellow", 7)
        self.assertIsNotNone(detection)
        self.assertEqual(detection.body_id, 7)
        np.testing.assert_allclose(detection.center_position, (0, 0, 0.02), atol=1e-6)

    def test_wrong_body_is_rejected(self):
        self.assertIsNone(recover_body_cube(frame(body_id=8), "yellow", 7))

    def test_wrong_color_is_rejected(self):
        self.assertIsNone(recover_body_cube(frame(color=(25, 25, 220)), "yellow", 7))

    def test_occluded_sliver_is_rejected(self):
        self.assertIsNone(recover_body_cube(frame(narrow=True), "yellow", 7))

    def test_no_pixels_is_rejected(self):
        self.assertIsNone(recover_body_cube(frame(visible=False), "yellow", 7))

    def test_invalid_depth_is_rejected(self):
        f = frame()
        f.depth_buffer[:] = np.nan
        self.assertIsNone(recover_body_cube(f, "yellow", 7))

    def test_primary_detector_is_preserved(self):
        primary = SimpleNamespace(color="yellow", body_id=7, center_position=(0,0,0.02))
        env = FakeEnvironment({"primary": frame()})
        result = search_visible_cube(env, FakeDetector(primary), "yellow", 7)
        self.assertIs(result.detection, primary)
        self.assertEqual(env.called, ["primary"])
        self.assertEqual(result.method, "original_color_detector")

    def test_recovers_same_frame_when_contours_fail(self):
        env = FakeEnvironment({"primary": frame()})
        result = search_visible_cube(env, FakeDetector(), "yellow", 7)
        self.assertEqual(result.view, "primary")
        self.assertEqual(result.method, "body_mask_rgb_depth")
        self.assertEqual(env.called, ["primary"])

    def test_alt_camera_recovers_occluded_yellow(self):
        env = FakeEnvironment({"primary": frame(visible=False), "negative_y": frame()})
        result = search_visible_cube(env, FakeDetector(), "yellow", 7)
        self.assertEqual(result.view, "negative_y")
        self.assertEqual(result.detection.body_id, 7)
        self.assertEqual(env.called, ["primary", "positive_y", "negative_y"])

    def test_reject_mismatched_primary_and_recover_correct_id(self):
        wrong = SimpleNamespace(color="yellow", body_id=1, center_position=(0,0,0.02))
        env = FakeEnvironment({"primary": frame(body_id=7)})
        result = search_visible_cube(env, FakeDetector(wrong), "yellow", 7)
        self.assertEqual(result.detection.body_id, 7)

    def test_stops_after_bounded_search_when_invisible(self):
        env = FakeEnvironment({})
        result = search_visible_cube(env, FakeDetector(), "yellow", 7)
        self.assertIsNone(result.detection)
        self.assertEqual(env.called, ["primary", *ALTERNATE_VIEWS])
        self.assertFalse(result.to_dict("yellow")["found"])


if __name__ == "__main__":
    unittest.main()
