"""The steps that bring an old record up to date: robin.agent.tables."""

from hashlib import sha256

from robin.agent.tables import SINCE, TABLES, VERSION

# The fingerprint of each step that has been on GitHub. Somebody's record may have gone
# through it, so none of these ever changes. A new step gets a line of its own.
SHIPPED = {
    1: "f5d8aa7b1ae5865d",
    2: "2b5e607828a6521b",
    3: "c75cb0d3d6c63589",
    4: "f66eca7865fd1255",
    5: "6548a327bf5b0501",
    6: "273db74f7f86c9ee",
    7: "9a88c89a6caae270",
    8: "8ed4d558f5ee0b5f",
    9: "60f271985b9e3aee",
    10: "cabe45857c528410",
    11: "c0219a71f60b67d2",
    12: "b3f8414e3dac3e23",
    13: "6a5d592c5e1fe2ac",
    14: "6dfe88fdd1865f57",
    15: "ede9090a0238fcb8",
    16: "5683174017d0310f",
    17: "30e049db2c7cd2de",
    18: "22ddd62b738d3c79",
    19: "ec7b1dbbc07aea4d",
    20: "366b0ac5d547a8c8",
    21: "a827c8c53c2d151b",
    22: "aa3b86b0bc04a022",
    23: "b83bfb54d648c485",
    24: "199d59bcb10650ef",
}


def test_no_step_that_anybody_may_have_gone_through_ever_changes() -> None:
    """If this fails, put the step back as it was, and add another at the end."""
    steps = {1: TABLES, **SINCE}
    assert {v: sha256(x.encode()).hexdigest()[:16] for v, x in steps.items()} == SHIPPED


def test_the_version_is_that_of_the_last_step() -> None:
    assert [*SINCE] == [*range(2, VERSION + 1)]
