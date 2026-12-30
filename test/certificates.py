"""Certificates for tests, new each time."""

import subprocess
import sys
from pathlib import Path

from robin.body.tls import Identity


def certificate(
    folder: Path, name: str, days: tuple[int, int] = (2020, 2050)
) -> Identity:
    """A new one, made with the environment's own openssl. The days are years."""
    me = Identity(folder / f"{name}.pem", folder / f"{name}.key")
    command = f"{sys.prefix}/bin/openssl req -x509 -newkey ec -noenc -subj /CN={name}"
    command += " -pkeyopt ec_paramgen_curve:prime256v1"
    command += f" -not_before {days[0]}0101000000Z -not_after {days[1]}0101000000Z"
    files = ["-out", str(me.certificate), "-keyout", str(me.key)]  # may have spaces
    subprocess.run([*command.split(), *files], check=True, capture_output=True)
    return me
