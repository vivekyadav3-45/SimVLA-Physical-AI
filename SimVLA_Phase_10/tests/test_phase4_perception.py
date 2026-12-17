import numpy as np
import pytest

from simvla.perception.vision import ColorObjectDetector


class DummyFrame:
    width = 64
    height = 48
    near = 0.05
    far = 2.0
    view_matrix = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    proj_matrix = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)

    def __init__(self):
        self.rgb = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        self.depth_buffer = np.full((self.height, self.width), 0.5, dtype=np.float32)
        self.segmentation = np.full((self.height, self.width), -1, dtype=np.int32)


def test_detector_rejects_invalid_min_area():
    with pytest.raises(ValueError):
        ColorObjectDetector(min_area=0)


def test_detector_rejects_invalid_frame_shape():
    frame = DummyFrame()
    frame.rgb = np.zeros((10, 10), dtype=np.uint8)
    with pytest.raises(ValueError):
        ColorObjectDetector().detect(frame)


def test_depth_conversion_is_finite_and_in_range():
    z = ColorObjectDetector._depth_to_meters(0.5, 0.05, 2.0)
    assert np.isfinite(z)
    assert 0.05 <= z <= 2.0


def test_unproject_returns_finite_xyz():
    frame = DummyFrame()
    point = ColorObjectDetector._unproject(20, 20, 0.5, frame)
    assert point.shape == (3,)
    assert np.all(np.isfinite(point))


def test_find_color_selects_requested_body_not_largest_same_color(monkeypatch):
    from simvla.perception.vision import ObjectDetection

    detector = ColorObjectDetector()
    container = ObjectDetection(
        color="red", pixel=(20, 20), bbox=(1, 1, 30, 30), area=800.0,
        body_id=2, surface_position=(0.0, 0.0, 0.1),
        center_position=(0.0, 0.0, 0.08),
    )
    cube = ObjectDetection(
        color="red", pixel=(40, 20), bbox=(35, 10, 10, 10), area=90.0,
        body_id=6, surface_position=(0.2, 0.0, 0.1),
        center_position=(0.2, 0.0, 0.08),
    )
    monkeypatch.setattr(detector, "detect", lambda frame, allowed_body_ids=None: [d for d in [container, cube] if allowed_body_ids is None or d.body_id in allowed_body_ids])

    selected = detector.find_color(object(), "red", body_id=6)
    assert selected is cube
