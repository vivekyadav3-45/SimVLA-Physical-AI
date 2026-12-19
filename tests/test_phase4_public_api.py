def test_phase4_controller_is_exported():
    from simvla.perception import VisionGuidedController
    assert VisionGuidedController.__name__ == 'VisionGuidedController'
