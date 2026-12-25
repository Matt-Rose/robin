"""Hardware tests, run from a Mac beside the bench, never on the robot: README.md."""


class BenchError(Exception):
    """Something isn't as it should be, so the test stops and the power goes off."""


class Refused(BenchError):
    """Asked for something that the bench doesn't allow. Nothing was switched on."""
