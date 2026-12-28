"""What the Mac remembers about the bodies' batteries, for the agent. Never on the Pi.

    log = BatteryLog(Path("battery.json"))
    async for event in body:
        if isinstance(event, Charge) and (answer := log.hear(body.name, event)):
            body.say(answer)

Without that answer he never drives. The rest of a Charge is for him to talk about: its
step, how much is left, and whether he's plugged in.
"""

import json
from dataclasses import asdict
from pathlib import Path

from robin.body.wire import Charge, Counted, Kept


class BatteryLog:
    def __init__(self, file: Path) -> None:
        self._file = file
        self._kept: dict[str, Kept] = {}
        if file.exists():
            x = json.loads(file.read_text())
            self._kept = {body: Kept(**k) for body, k in x.items()}

    def hear(self, body: str, m: Charge) -> Counted | None:
        """The answer to send, if he wants one."""
        if m.asking:  # and so knows nothing worth keeping
            return Counted(self._kept.get(body))
        self._kept[body] = m.kept
        part = self._file.with_suffix(".part")
        part.write_text(json.dumps({b: asdict(k) for b, k in self._kept.items()}))
        part.replace(self._file)
        return None
