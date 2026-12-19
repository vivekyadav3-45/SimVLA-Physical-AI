"""Phase 4 perception and vision-guided manipulation."""

from .vision import ColorObjectDetector, ObjectDetection
from .autonomous import AutonomousResult, VisionGuidedController

__all__ = [
    "ColorObjectDetector",
    "ObjectDetection",
    "AutonomousResult",
    "VisionGuidedController",
]
