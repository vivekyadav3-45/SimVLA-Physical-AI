from . import __doc__


def verify_execution_report(report) -> bool:
    """Trust only the explicit success flag returned by the Phase 4 controller."""
    return bool(getattr(report, "success", False))
