"""Break each rule of the Pi's side on purpose, and check that a unit test notices.

    pixi run body-sabotage            # all of them
    pixi run body-sabotage light      # those with "light" in the name

A test that can't fail proves nothing. Add a line here with every new rule.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from cores import side_by_side

ROOT = Path(__file__).resolve().parent.parent
KEPT = ROOT / "body/noticed.json"  # which test noticed each rule the last time
GATE, TLS, WIRE, MAC = "gate.py", "tls.py", "wire.py", "mac.py"
BOARD, LOOKING, LEAVE, REPORTS = "board.py", "looking.py", "leave.py", "reports.py"
ATTENTION, MAIN = "attention.py", "main.py"
FACE, NECK, MOUTH = "face.py", "neck.py", "voice.py"
SOUND, WAKE = "sound.py", "wake.py"
EYES, V4L2 = "eyes.py", "v4l2.py"
CARD = "../../../body/system/card.py"
WRITE = "../../../body/system/write_card.py"
UPDATE, VERSIONS = "update.py", "versions.py"
SYMPTOMS, FAULTS = "symptoms.py", "faults.py"
DRIVE = "drive.py"
LIDAR, GYRO, AROUND = "lidar.py", "gyro.py", "around.py"
REINS = "reins.py"
BRAKING, RUNS = "braking.py", "../../../body/system/braking.py"
HEALTH, WIFI = "health.py", "wifi.py"
WIRED, WIRES = "wired.py", "../../../body/system/wired.py"
WALL, WALL_LOOK = "wall.py", "wall_look.py"
BATTERY, GOODBYE, LOG = "battery.py", "goodbye.py", "battery_log.py"
UPDATER, DEPLOY, CHECK = (
    f"../../../body/system/{x}" for x in ("updater.py", "deploy.py", "check-card")
)

# what is broken, file from src/robin/body, original text, replacement
type Rule = tuple[str, str, str, str]

SABOTAGE: list[Rule] = [
    # the gate's four rules
    (
        "sent while asleep",
        GATE,
        "        if not may(taken):  # 1\n            return Verdict.DROP\n",
        "",
    ),
    (
        "sent from before his name",
        ATTENTION,
        "self.state is State.AWAKE and taken >= self.since",
        "self.state is State.AWAKE",
    ),
    (
        "held words not kept",
        GATE,
        "return Verdict.WAIT  # his ears'",
        "return Verdict.DROP  # his ears'",
    ),
    ("sent without its light", GATE, "if not self._showing(sign):  # 2", "if False:"),
    (
        "picture older than its light",
        GATE,
        "if sign is not Sign.EARS and taken < self._lit[sign]:  # 3",
        "if False:",
    ),
    (
        "too much on its way",
        GATE,
        "if line.waiting + size > line.room:  # 4",
        "if False:",
    ),
    ("old sound sent", GATE, "if piece.taken < now - HELD:", "if False:"),
    # when a light goes first
    (
        "light lost, not cut off",
        GATE,
        "if signs and not self._showing(signs):",
        "if False:",
    ),
    ("stuck, not cut off", GATE, "if line.oldest() < now - STUCK:", "if False:"),
    ("light dropped too soon", GATE, "        self.holding = signs\n", ""),
    ("deadman asleep", GATE, "if self.holding and self._clock()", "if 0 and 0"),
    ("deadman too slow", GATE, "STALLED = 0.12", "STALLED = 0.3"),
    ("cut leaves the rest to go", TLS, 'struct.pack("ii", 1, 0)', "bytes(8)"),
    # who's there
    (
        "any Mac will do",
        TLS,
        "if self._tls.getpeercert(True) != self._pin:",
        "if False:",
    ),
    ("strangers welcome", TLS, "ssl.CERT_REQUIRED", "ssl.CERT_NONE"),
    ("another body's name", MAC, "name is None or name != hello.body", "False"),
    ("a dead Mac not noticed", GATE, "if now - line.heard >", "if 0 >"),
    ("its first call again is late", GATE, "SOON, LATER = 0.5,", "SOON, LATER = 2.0,"),
    # when he's awake
    ("awake without a light", ATTENTION, "if lit:", "if True:"),
    ("stay without end", ATTENTION, "min(seconds, STAY)", "seconds"),
    ("the Mac wakes him", MAIN, "attention.stay(m.seconds)", "attention.name(now)"),
    (
        "awake though nobody speaks",
        ATTENTION,
        "now - self._speech >= QUIET",
        "False",
    ),
    ("awake though the Mac is quiet", ATTENTION, "now >= self._until", "False"),
    (
        "old stay counts again",
        ATTENTION,
        "self._lit, self._until = now, now + FIRST",
        "self._lit = now",
    ),
    ("name long ago", ATTENTION, "max(min(ended, now), now - HELD)", "ended"),
    # the loop
    (
        "awake without the Mac",
        MAIN,
        'self.attention.rest("the Mac has gone")',
        "pass",
    ),
    ("awake without microphones", MAIN, 'self.attention.sleep("microphones")', "pass"),
    (
        "camera left on",
        LOOKING,
        "if self._showing(Sign.EYES) else None",
        "or Eye.RIGHT",
    ),
    (
        "eyes stay open while asleep",
        LOOKING,
        "if not may or self.video in missing:",
        "if self.video in missing:",
    ),
    (
        "camera runs before its light",
        LOOKING,
        "self.video if self._showing(Sign.EYES) else None",
        "self.video",
    ),
    (
        "still taken before its light",
        LOOKING,
        "elif self._showing(sign):",
        "elif True:",
    ),
    ("still waits for ever", LOOKING, "now - self._asked > LONGEST", "False"),
    ("sound sent twice", MAIN, "if piece.taken > self._offered:", "if True:"),
    ("a late still answers", LOOKING, "and p.taken >= self._began", ""),
    ("a still's camera left on", LOOKING, "self._cameras.give_up()", "pass"),
    (
        "a nap goes untold",
        MAIN,
        "state is State.AWAKE and slept != self.attention.slept",
        "state is State.AWAKE and now is not State.AWAKE",
    ),
    ("eyes open across a nap", LOOKING, "may = False  # for this once", "pass  #"),
    (
        "silent head untold",
        BOARD,
        "return self.here and self._clock() - self.heard <= SILENT",
        "return self.here",
    ),
    ("deaf head untold", BOARD, "and s.state is not State.NO_PI", ""),
    ("stops without hanging up", MAIN, 'body.gate.hang_up("stopping")', "pass"),
    (
        "deadman not told first",
        GATE,
        "self.holding |= Sign.EARS  # first, for the deadman to see",
        "pass",
    ),
    ("deadman not told of pictures", GATE, "self.holding |= p.sign", "pass"),
    (
        "deadman trips over a send",
        TLS,
        """            self._socket.close()
        except OSError:""",
        """            self._unsent.clear()
            self._socket.close()
        except OSError:""",
    ),
    # the face
    ("too little light", FACE, "_enough([_tint(x) for x in ring])", "ring"),
    ("least light too low", FACE, "LEAST = 8 * (40 + 28)", "LEAST = 8 * (40 + 20)"),
    ("nearly white", FACE, "    most = max(x) / 2\n", "    most = max(x)\n"),
    ("black for too long", FACE, "CLOSED = 3", "CLOSED = 6"),
    ("blinks too soon", FACE, "EARN = 1.0", "EARN = 0.3"),
    ("blinks in a still", FACE, "seen and Sign.EYES in signs and not white", "seen"),
    ("blinks after a short still", FACE, "STILL = 1.1", "STILL = 0"),
    ("blinks before he's seen", FACE, "lit[eye] = seen and", "lit[eye] ="),
    ("glances the other way", FACE, "math.atan2(left, up)", "math.atan2(-left, up)"),
    ("lids upside down", FACE, "math.cos(a)) / 2, 9)", "-math.cos(a)) / 2, 9)"),
    ("both eyes wink", FACE, "closed if eye in self._eyes else 0.0", "closed"),
    ("looks jump", FACE, "self._drawn, self._mouth\n", "None, None\n"),
    ("a look shows trouble", FACE, "_not_amber(_colour(x))", "_colour(x)"),
    ("trouble like the board's", FACE, "if i in (1, 4) else", "if i == 2 else"),
    ("mouth lit while asleep", FACE, "Sign.EARS not in signs and not", "not"),
    ("trouble not shown", MAIN, "            self._shown,\n", ""),
    ("trouble shown for ever", MAIN, "now < self._away_until", "self._away_until > 0"),
    (
        "silent when called without the Mac",
        MAIN,
        "self._away_until = now + AWAY  # it's all",
        "pass  # it's all",
    ),
    ("a new look puts off a blink", FACE, "min(due, self._next)", "self._next"),
    ("colours past the end", FACE, "    return _clip(x, 0, 255)\n", "    return x\n"),
    # an adult turns him off
    ("turned off, his head stays up", MAIN, "self._neck.turned_off()", "pass"),
    (
        "every sleep lays his head down",
        NECK,
        "            or self._off\n",
        "            or not awake\n",
    ),
    ("his head drops during his goodbye", NECK, "and not talking  # his", "#"),
    (
        "sent off, he still counts as turned off",
        NECK,
        "self._off = self._off and not awake\n",
        "pass\n",
    ),
    ("called, he lies down first", MAIN, "self._neck.called()", "pass"),
    (
        "turned off, he goes on listening",
        MAIN,
        "case Rest():\n                self._good_night()",
        "case Rest():\n                pass",
    ),
    # the neck
    ("numbers past the end", NECK, "max(-most, min(most, v))", "v"),
    (
        "a dead joint ends it all",
        NECK,
        "may = not fault",
        "may = Joint.FAULT not in s.joints",
    ),
    (
        "goes back after a silence",
        NECK,
        "self._target = None  # anything",
        "pass  # anything",
    ),
    ("the Mac refuses a message", MAC, "case _ if is_news(m):", "case Speaking():"),
    (
        "goes back after a grab",
        NECK,
        "        if s.event:\n            self._target = None\n",
        "",
    ),
    (
        "obeys while he's held",
        NECK,
        "if self._hold and not self._event:",
        "if self._hold:",
    ),
    ("acknowledges at once", NECK, "STILL = 2.0", "STILL = 0.0"),
    ("doesn't see it move", NECK, "MOVED = 1.0", "MOVED = 1000.0"),
    ("goes back after a restart", NECK, "if s.uptime_ms < self._uptime:", "if False:"),
    ("tries a fault at once", NECK, "if now < self._try_at:", "if False:"),
    ("tries a fault for ever", NECK, "return self._tries < len(TRIES)", "return True"),
    ("never forgives a fault", NECK, "if now - self._ill_at >= WELL:", "if False:"),
    (
        "never tries again",
        NECK,
        "    def woken(self) -> None:\n",
        "    def woken(self) -> None:\n        return\n",
    ),
    (
        "never rests",
        NECK,
        "now - self._awake_at >= HOLD\n            or now",
        "now",
    ),
    ("no rest without the Mac", NECK, " or now - self._mac_at >= AWAY", ""),
    (
        "remembers through a rest",
        NECK,
        "        if rest:\n            self._target = None\n",
        "",
    ),
    ("a grab goes untold", REPORTS, "board.sure, moved)", "board.sure, False)"),
    ("a call isn't another try", MAIN, "self._neck.woken()", "pass"),
    # the messages
    ("endless numbers", WIRE, " and math.isfinite(x):", ":"),
    ("wrong version", WIRE, "if version != VERSION and", "if False and"),
    ("huge message", WIRE, "if length > LONGEST:", "if False:"),
    ("extra fields", WIRE, "x.keys() != names.keys()", "False"),
    ("half a picture", MAC, "if c.picture != self._number:", "if False:"),
    ("sound as a message", GATE, "if isinstance(m, Sound | Chunk):", "if False:"),
    # only one way out
    ("a second way out", MAIN, "import time\n", "import socket\nimport time\n"),
    (
        "a second user of the connection",
        MAIN,
        "from robin.body.symptoms import (\n",
        "from robin.body.tls import Dialler\nfrom robin.body.symptoms import (\n",
    ),
    (
        "the gate opens one itself",
        GATE,
        "import secrets\n",
        "import secrets\nimport ssl\n",
    ),
    # his voice
    ("starts without waiting", MOUTH, "waiting >= READY * VOICE_RATE", "waiting > 0"),
    (
        "waits for the next sentence",
        MOUTH,
        "for s in self._sentences if s.whole]",
        "for s in self._sentences if self._open is None]",
    ),
    ("hush lets it finish", MOUTH, "        self._speaker.stop()\n", ""),
    (
        "a stopped sentence goes on",
        MOUTH,
        "self._open, self._given, self._played = None, 0, 0",
        "self._given = self._played = 0",
    ),
    ("no limit on what waits", MOUTH, "> MOST * VOICE_RATE", "> math.inf"),
    (
        "a new sentence cuts the last",
        MOUTH,
        "        self.end()\n        start",
        "        self.hush()\n        start",
    ),
    (
        "a speaker that's gone",
        MOUTH,
        "        if played is None:\n            self.hush()\n            return\n",
        "        played = played or 0\n",
    ),
    (
        "delay forgets the question",
        MOUTH,
        "None if s.answers is None else began - s.answers",
        "None if s.answers is None else 0.0",
    ),
    (
        "delay from when it was noticed",
        MOUTH,
        "self._clock() - (self._played - s.start) / VOICE_RATE",
        "self._clock()",
    ),
    ("his own voice isn't marked", MAIN, "replace(piece, while_speaking=his)", "piece"),
    ("marked long after", MOUTH, "<= taken <= self._to", "<= taken"),
    (
        "his name doesn't stop him",
        MAIN,
        "        if heard.name is not None:\n            self._mouth.hush()\n",
        "",
    ),
    (
        "speaks without the board",
        MAIN,
        "            self._mouth.hush()  # the speaker is on the same board\n",
        "",
    ),
    (
        "waits for a mac that's gone",
        MAIN,
        "self._mouth.alone()",
        "pass",
    ),
    (
        "the mac isn't told",
        MAIN,
        "            *self._mouth.news(),\n",
        "",
    ),
    (
        "his mouth stays shut",
        MAIN,
        "            self._mouth.loudness,\n",
        "            0,\n",
    ),
    (
        "gone before it has begun",
        MAIN,
        "if not self.gate.calling:",
        "if not self.gate.connected:",
    ),
    (
        "tells the next mac",
        MOUTH,
        "            s.number = None\n",
        "            pass\n",
    ),
    ("old news for the next mac", MOUTH, "        self._news.clear()\n", ""),
    (
        "the mac doesn't hear his name",
        MAIN,
        "if self.attention.state is State.AWAKE:  # or",
        "if False:  # or",
    ),
    ("half a sample", WIRE, "        if len(body) % 2:\n", "        if False:\n"),
    # his ears
    (
        "sound from before his name given",
        WAKE,
        "            self._drop(ended)\n            self._open = True",
        "            self._open = True",
    ),
    (
        "ears open without his name",
        WAKE,
        "            if self._open:\n",
        "            if awake:\n",
    ),
    (
        "ears stay open when he sleeps",
        WAKE,
        "                if name is None:\n                    self._open = False\n",
        "                if name is None:\n                    pass\n",
    ),
    (
        "ears stay open without the card",
        WAKE,
        "            self._open, self._name, self._speech = False, None, False\n",
        "",
    ),
    ("what was kept isn't forgotten", WAKE, "            self._kept.clear()\n\n", "\n"),
    ("between sleep and his name given", WAKE, "self._drop(name[0])", "pass"),
    ("deaf while a named one waits", MOUTH, "s.started and heard:", "s.started:"),
    (
        "one failed start ends it",
        SOUND,
        "        with suppress(Exception):",
        "        with suppress(KeyError):",
    ),
    ("too much kept", WAKE, "(MOST if self._open else BACK)", "60"),
    ("goes back too far", WAKE, "BACK = 0.3", "BACK = 1.5"),
    (
        "doesn't go back at all",
        WAKE,
        "self._named(end - BACK, score)",
        "self._named(end, score)",
    ),
    (
        "not reset after his name",
        WAKE,
        "                self._spotter.reset()\n        self._round",
        "                pass\n        self._round",
    ),
    ("a hung thread not noticed", WAKE, " or now - self._round > STUCK", ""),
    (
        "one fault ends the thread",
        WAKE,
        "except Exception as e:",
        "except KeyError as e:",
    ),
    ("a silent chip not told", WAKE, "chip = False", "chip = True"),
    (
        "the chip not believed",
        WAKE,
        "                speech = told\n",
        "                pass\n",
    ),
    ("chip's trouble not passed on", MAIN, "if not heard.chip:", "if False:"),
    ("he wakes himself", MAIN, "self._mouth.naming(heard.name)", "False"),
    ("he hears nobody's name but once", MOUTH, "at <= until + ECHO", "at"),
    (
        "every sentence has his name",
        MOUTH,
        "if s.named and s.started",
        "if s.started",
    ),
    # the board
    ("another device used", SOUND, '"device": w.device,', '"device": None,'),
    (
        "the wrong channel heard",
        SOUND,
        "x = every[:, 0]",
        "x = every[:, 1]",
    ),
    (
        "speaks on the wrong channel",
        SOUND,
        "all_of_them[: len(data) // 2, 0]",
        "all_of_them[: len(data) // 2, -1]",
    ),
    (
        "silence isn't noticed",
        SOUND,
        "bool(streams) and lately and",
        "bool(streams) and",
    ),
    (
        "the library isn't made to look again",
        SOUND,
        "            self._sd._initialize()\n",
        "            pass\n",
    ),
    (
        "too high is folded in",
        SOUND,
        'np.convolve(longer, self._taps, "valid")',
        "longer[52 : 52 + len(x)]",
    ),
    (
        "sound younger than it is",
        SOUND,
        "taken = now - age - self._thinner.late",
        "taken = now",
    ),
    # its chip
    (
        "not ready isn't asked again",
        SOUND,
        "                if a[:1] != bytes([_AGAIN]):\n",
        "                if True:\n",
    ),
    (
        "a lost chip isn't looked for",
        SOUND,
        "        except Exception:\n            found.clear()\n",
        "        except Exception:\n",
    ),
    ("behind isn't folded", SOUND, "(angle if angle <= 180 else 360 - angle)", "angle"),
    (
        "directions of noise",
        SOUND,
        "if speech and 0 <= angle < 360 else",
        "if 0 <= angle < 360 else",
    ),
    (
        "an impossible direction",
        SOUND,
        "if speech and 0 <= angle < 360 else",
        "if speech else",
    ),
    (
        "an old answer believed",
        SOUND,
        "(speech, where) if when - t < late else (None, None)",
        "(speech, where)",
    ),
    (
        "an answer from later",
        SOUND,
        "            if t <= when:",
        "            if True:",
    ),
    (
        "a piece without its direction",
        WAKE,
        "p = replace(p, speech=said, direction=where)",
        "p = replace(p, speech=said)",
    ),
    (
        "a silent chip hides the sound",
        WAKE,
        "                self._kept.append(p)\n",
        "                if p.speech is not None:\n"
        "                    self._kept.append(p)\n",
    ),
    ("no answer sent as silence", WIRE, " if flags & _ASKED else None", ""),
    ("no direction sent as ahead", WIRE, " if flags & _DIRECTED else None", ""),
    # his eyes
    ("picture looks younger than it is", EYES, "min(f.stamp, now) - LATE", "f.stamp"),
    ("time in the future believed", EYES, "min(f.stamp, now)", "f.stamp"),
    ("camera's old picture given", EYES, "OLD = 2 ", "OLD = 0 "),
    (
        "camera left running",
        EYES,
        "while self._wanted() is wanted:",
        "while self._wanted() or not self._over:",
    ),
    ("camera not closed", EYES, "            camera.close()\n", "            pass\n"),
    ("still before it has settled", EYES, "now - first < lens.settle", "False"),
    (
        "still at video's size",
        EYES,
        "lens.still if still else",
        "lens.video if still else",
    ),
    (
        "still given after giving up",
        EYES,
        "self._asked = self._still = None",
        "self._asked = None",
    ),
    (
        "giving up doesn't stop the camera",
        EYES,
        "            self._asked = self._still = None",
        "            self._still = None",
    ),
    (
        "old frame kept when his eye closes",
        EYES,
        "                self._watch = on\n                self._frame = None\n",
        "                self._watch = on\n",
    ),
    ("every picture sent", EYES, "EVERY = 0.1 ", "EVERY = 0.0 "),
    ("a stall not noticed", EYES, "if now - good > STALL:", "if False:"),
    ("half a picture passed on", EYES, " and end > 0 else", " else"),
    ("eyes swapped", EYES, "for eye in (Eye.LEFT, Eye.RIGHT):", "for eye in Eye:"),
    (
        "each camera asked every time",
        EYES,
        "sorted(here - self._known.keys())",
        "sorted(here)",
    ),
    ("lost camera not looked for", EYES, "AGAIN = 2.0 ", "AGAIN = 60.0 "),
    ("damaged picture passed on", V4L2, 'b"" if flags & _BAD else ', ""),
    ("another clock believed", V4L2, "if not flags & _MONOTONIC:", "if False:"),
    ("another size accepted", V4L2, "if got != [*size, packed]:", "if False:"),
    (
        "a failed start leaves it open",
        V4L2,
        "            self.close()\n            raise\n",
        "            raise\n",
    ),
    ("left eye not focused", V4L2, "        if focus:\n", "        if False:\n"),
    ("settling counted from opening", EYES, "if count == 1:", "if False:"),
    (
        "a passing failure believed",
        V4L2,
        "if e.errno in (errno.EINVAL, errno.ENOTTY):",
        "if True:",
    ),
    (
        "gate asked only at each tick",
        MAIN,
        "        if self.gate.waiting:\n",
        "        if False:\n",
    ),
    # the card
    ("a fixed disk erased", CARD, 'if not info.get("RemovableMedia"):', "if False:"),
    ("part of a disk erased", CARD, 'if not info.get("WholeDisk"):', "if False:"),
    ("this Mac's own erased", CARD, 'if info.get("SystemImage") or', "if False and"),
    ("too big a disk erased", CARD, "if not SMALLEST <= size <= BIGGEST:", "if False:"),
    (
        "erased without a yes",
        CARD,
        'if input(f"To go ahead, type {disk}: ").strip() != disk:',
        "if False:",
    ),
    ("a swapped card erased", CARD, "if about(disk) != info:", "if False:"),
    ("a bad card not noticed", WRITE, "if there != data:", "if False:"),
    (
        "secrets in public",
        CARD,
        "if folder.resolve().is_relative_to(ROOT):",
        "if False:",
    ),
    ("a bad card not told", CARD, "== write_card.DIFFERENT", "== 99"),
    ("made-up card kept as his", CARD, "else folder.parent", "else CACHE"),
    ("another wake word", CARD, " or sha256(wake) != p.wake_sha256", ""),
    (
        "the Wi-Fi's file for all",
        CARD,
        "settings.touch(0o600)",
        "settings.touch(0o644)",
    ),
    # updates
    (
        "installed without its light",
        UPDATE,
        "            if lit and now",
        "            if now",
    ),
    (
        "installed while he's awake",
        UPDATE,
        "        if f and may and asleep:",
        "        if f and may:",
    ),
    (
        "light only once it's begun",
        UPDATE,
        "if self.busy or may and asleep:",
        "if self.busy:",
    ),
    (
        "installed without a note",
        UPDATE,
        " and self._mac is not None and self._mac.noted == f.id",
        "",
    ),
    (
        "installed too soon",
        UPDATE,
        "self._mac.now or now - self._asleep >= ASLEEP",
        "True",
    ),
    (
        "old word from the Mac",
        UPDATE,
        "self._mac = self._told = None",
        "self._told = None",
    ),
    (
        "his name stops it halfway",
        MAIN,
        "if self._updating.busy:\n            heard",
        "if False:\n            heard",
    ),
    ("a moment without the light", UPDATE, "if self._clock() - self._gave <", "if 0 <"),
    ("deaf for ever", UPDATE, "if lit and now < self._given + IGNORED:", "if lit:"),
    (
        "light out before it's locked",
        UPDATE,
        "if self._after and self._job.locked():",
        "if 1:",
    ),
    (
        "light left on for ever",
        UPDATE,
        "if silent or f is not None",
        "if f is not None",
    ),
    ("light cut by the restart", BOARD, "now >= self._found + LISTEN", "True"),
    ("a card half locked", UPDATE, "mounts, re.M):\n", "mounts) and False:\n"),
    ("a bad one not held", VERSIONS, 'if now - b["at"] >= BACK and', "if False and"),
    ("a fresh card tells nothing", VERSIONS, 'u.card != b["card"]', "False"),
    ("a good one held", VERSIONS, 'elif u.last == b["id"]:', "elif False:"),
    (
        "one that never began is held",
        VERSIONS,
        'if b["applied"] and not',
        "if not",
    ),
    ("nobody told of no updates", VERSIONS, "if now - at >= LOOKED", "if False"),
    ("an old answer lets it begin", UPDATER, "0 <= now - float", "0 * float"),
    ("anything into apt's settings", UPDATER, 'r"[a-z0-9][a-z0-9+.-]*"', 'r"(?s).*"'),
    ("a version that isn't one", UPDATER, 'r"[A-Za-z0-9.+:~ -]+"', 'r"(?s).*"'),
    ("later versions held too", UPDATER, "Pin: version {}", "Pin: version *{}"),
    (
        "a half-written note",
        UPDATER,
        "suppress(OSError, ValueError)",
        "suppress(OSError)",
    ),
    ("a package missed", UPDATER, r"(?:\[(\S+)\] )?", r"\[(\S+)\] "),
    (
        "version before the program",
        DEPLOY,
        "cat > part\n",
        "echo 0 v > program.version; cat > part\n",
    ),
    ("sent to any Pi", DEPLOY, "StrictHostKeyChecking=yes", "StrictHostKeyChecking=no"),
    ("no lock for a new kernel", CHECK, "local-premount/robin-lock ", ""),
    ("no layer for a new kernel", CHECK, "in /overlay.ko ", "in "),
    ("no repair for a new kernel", CHECK, "sbin/e2fsck;", ";"),
    ("half-installed is good", CHECK, '$(chroot "$root" dpkg --audit)', ""),
    (
        "starts the old kernel",
        CHECK,
        'cmp "$root/boot/vmlinuz',
        'true "$root/boot/vmlinuz',
    ),
    ("an old kernel is newest", CHECK, "| sort -V", "| sort"),
    ("the boot chip's updater", CHECK, "in rpi-eeprom flashrom", "in flashrom"),
    ("no light means never again", UPDATE, "if now >= self._not_before:", "if False:"),
    ("begins to begin while awake", UPDATE, "if not self._sleeping:", "if False:"),
    ("the Mac hears it only once", UPDATE, "and now < self._told_at + REPEAT", ""),
    (
        "a week that never ends",
        VERSIONS,
        "            noted = u.id",
        "            noted = u.id; self._ready.pop(body, None)",
    ),
    ("only slow, but held", VERSIONS, "self._held[x].discard(body)", "pass"),
    (
        "a failure without a note",
        VERSIONS,
        "if u.stage is Stage.TROUBLE and id and",
        "if u.stage is Stage.TROUBLE and body in self._begun and",
    ),
    ("the owner nagged", VERSIONS, "self._failed[body] = id", "pass"),
    ("his own program held", VERSIONS, 'if p["name"] != PROGRAM', "if True"),
    ("a bad one begun elsewhere", VERSIONS, "if not bad or", "if True or"),
    (
        "left unlocked",
        UPDATER,
        "            self.lock()  # Python",
        "            pass  # Python",
    ),
    ("dpkg goes on alone", UPDATER, "os.killpg(p.pid, signal.SIGKILL)", "p.kill()"),
    ("a removal left halfway", UPDATER, 'if s[0] in "rp" and', 'if s[0] in "x" and'),
    ("half a program", DEPLOY, "sha256sum -c --quiet", "cat > /dev/null"),
    ("old kernels pile up", UPDATER, "(?:Remv|Purg)", "Remv"),
    ("a card written again", VERSIONS, 'if b["applied"] and', "if False and"),
    (
        "blamed without beginning",
        VERSIONS,
        'elif u.id == b["id"] and u.stage in',
        "elif not u.id and u.stage in",
    ),
    (
        "let in though it failed elsewhere",
        VERSIONS,
        "if not self._held[x]:",
        "if True:",
    ),
    ("a hung installer", VERSIONS, "now - u.looked)", "now)"),
    (
        "noted too late",
        UPDATER,
        'save(KEPT / "begun.json", json.dumps(begun))  # before',
        "pass  # before",
    ),
    (
        "old packages come along",
        UPDATER,
        'shutil.rmtree(KEPT / "debs", ignore_errors=True)\n            shutil',
        "shutil",
    ),
    (
        "a good program called bad",
        UPDATER,
        '(KEPT / "failed.json").unlink()  # this',
        "pass  # this",
    ),
    (
        "a new program deleted",
        UPDATER,
        "st_mtime_ns < made",
        "st_mtime_ns < VERSION.stat().st_mtime_ns",
    ),
    # what's wrong with him
    (
        "a silent head not told",
        MAIN,
        'found.there.add((HEAD, "", "no answer"))',
        "pass",
    ),
    ("the neck not looked at", MAIN, "look_at_neck(self._board.status, found)", "pass"),
    (
        "the neck well when the head's silent",
        MAIN,
        "found.unsure |= BEHIND_HEAD",
        "pass",
    ),
    (
        "the chip well when the board's gone",
        MAIN,
        "found.unsure |= {CHIP, RIBBON}",
        "pass",
    ),
    ("no controller listened to", MAIN, "self._safety.look(found)", "pass"),
    (
        "a limp servo's silence missed",
        SYMPTOMS,
        "is Joint.FAULT and not known",
        "is Joint.FAULT and False",
    ),
    (
        "an error taken for silence",
        SYMPTOMS,
        "is Joint.FAULT and not known",
        "is Joint.FAULT",
    ),
    ("wrong joint", SYMPTOMS, 'JOINTS = ("nod", "tilt"', 'JOINTS = ("tilt", "nod"'),
    (
        "wrong side",
        SYMPTOMS,
        'Part.MOTOR_LEFT: (MOTOR, "left")',
        'Part.MOTOR_LEFT: (MOTOR, "right")',
    ),
    (
        "its parts well when it's silent",
        SYMPTOMS,
        "found.unsure |= BEHIND_SAFETY\n",
        "pass\n",
    ),
    (
        "a silent controller not told",
        SYMPTOMS,
        'found.there.add((SAFETY, "", "no answer"))',
        "pass",
    ),
    (
        "a gone controller stops him",
        SYMPTOMS,
        "except OSError, ValueError:",
        "except KeyError:",
    ),
    (
        "a strange status ends the driving program",
        "drive.py",
        "except OSError, ValueError:",
        "except OSError:",
    ),
    (
        "a dead sensor's misses counted",
        SYMPTOMS,
        "if not s.faults & 1 << part:",
        "if True:",
    ),
    ("the button's release noted", SYMPTOMS, "if not self._by_hand:", "if True:"),
    (
        "at fault until acknowledged",
        SYMPTOMS,
        "if s.state is not State.STOPPED or",
        "if True or",
    ),
    ("a motor well once it's off", SYMPTOMS, " or p >= Part.MOTOR_LEFT:", ":"),
    (
        "mended only with the last one",
        SYMPTOMS,
        "return still and now - self._rose.get(p, now) < RISING",
        "return still",
    ),
    (
        "never worked, so well",
        SYMPTOMS,
        "self._rose.get(p, now)",
        "self._rose.get(p, 0)",
    ),
    ("locked is two faults", SYMPTOMS, "why &= ~Hazard.RELAY_TIMING", "pass"),
    ("one bad reading", SYMPTOMS, "now - k.since >= LASTS and", ""),
    (
        "said while he's starting",
        SYMPTOMS,
        "if now < self._ready:",
        "if False:",
    ),
    ("a loose wire, a hundred times", SYMPTOMS, "now - k.fine >= MENDED", "True"),
    ("never mended", SYMPTOMS, "k.there, k.since = False, None", "pass"),
    ("the unknown well", SYMPTOMS, "if x[0] in found.unsure:", "if False:"),
    (
        "not told again on calling",
        SYMPTOMS,
        "            self._told = None\n",
        "            pass\n",
    ),
    ("counts sent all the time", SYMPTOMS, "now < self._told_at + COUNTS", "False"),
    ("counts never sent", SYMPTOMS, "now < self._told_at + COUNTS", "True"),
    ("a restart is another fault", FAULTS, "if more > 0 and k.carried:", "if False:"),
    (
        "lost in a restart",
        FAULTS,
        "k.heard, k.carried = 0, k.there",
        "k.carried = k.there",
    ),
    ("the unknown mended", FAULTS, " and key[0] not in m.unsure:", ":"),
    (
        "what they share is never mended",
        FAULTS,
        "or any(g.explains(*key) for g in shared):",
        "or False:",
    ),
    (
        "a shared repair mends too much",
        FAULTS,
        "& self.needs and what in QUIET",
        "& self.needs",
    ),
    (
        "a shared repair mends half",
        FAULTS,
        "bool(by_wire) or (part, what) in self.also",
        "bool(by_wire)",
    ),
    ("mended, and still there", FAULTS, "k.there = k.carried = False", "pass"),
    (
        "a suspicion is certain",
        FAULTS,
        "sure = k.there and what not in DOUBTFUL",
        "sure = True",
    ),
    ("suspected at once", FAULTS, "OFTEN = 3", "OFTEN = 1"),
    (
        "suspected for ever",
        FAULTS,
        "for t in k.times if t > now - DAY]",
        "for t in k.times]",
    ),
    (
        "times from long ago",
        FAULTS,
        "sum(t > now - KEEP for t in k.times)",
        "len(k.times)",
    ),
    (
        "can't, though it works",
        FAULTS,
        'CANNOT.get(part, "") if k.there else ""',
        'CANNOT.get(part, "")',
    ),
    ("no repair helps", FAULTS, "k.times = [k.began] if k.there else []", "pass"),
    (
        "the old relay's times",
        FAULTS,
        "            b.releases = []\n",
        "            pass\n",
    ),
    ("both twins suspected", FAULTS, "n >= MANY and n >= MORE * twin", "n >= MANY"),
    (
        "one miss, and suspected",
        FAULTS,
        "n >= MANY and n >= MORE * twin",
        "n >= MORE * twin and n",
    ),
    (
        "misses from days ago",
        FAULTS,
        "if hour * 3600 > now - DAY:\n            missed",
        "if True:\n            missed",
    ),
    ("broken and suspected", FAULTS, "if (w.part, w.side) not in named]", "]"),
    ("a slow relay is fine", FAULTS, "DRIFT = 0.25", "DRIFT = 25"),
    ("eight faults for one wire", FAULTS, "if len(same) < how_many:", "if True:"),
    (
        "one wire for seven",
        FAULTS,
        "if len(same) < how_many:",
        "if len(same) < how_many - 1:",
    ),
    (
        "nothing kept on the Mac",
        FAULTS,
        "        self._write(self._file, json.dumps(x, indent=1))\n",
        "        pass\n",
    ),
    ("sure at once", SYMPTOMS, "if now - at < SETTLES", "if now - at < 0.005"),
    ("starting is health", SYMPTOMS, "found.unsure |= _unnamed(s)", "pass"),
    ("timed before it let go", SYMPTOMS, " and s.relay_mv < OPEN:", ":"),
    ("tried for ever after all", NECK, " and not self._once_more", ""),
    (
        "a clock that steps back",
        FAULTS,
        "min(max(b.heard_at, now - m.up), now)",
        "max(b.heard_at, now - m.up)",
    ),
    ("only the first crash", SYMPTOMS, "self._crashed = True", "pass"),
    (
        "every release by hand",
        SYMPTOMS,
        "self._by_hand = True, False",
        "self._by_hand = True, True",
    ),
    ("same release, not told", SYMPTOMS, "m.unsure, m.releases", "m.unsure, m.release"),
    ("a release twice", FAULTS, "if m.releases > b.released:", "if m.releases:"),
    (
        "all of it just now",
        FAULTS,
        "(now - x for x in reversed(ago))",
        "(k.began for x in ago)",
    ),
    ("all missed just now", FAULTS, "min(max(b.heard_at, now - m.up), now)", "now"),
    ("missed before it started", FAULTS, "max(b.heard_at, now - m.up)", "b.heard_at"),
    ("given up on for ever", NECK, "if s.causes & SILENT and", "if False and"),
    (
        "a pulled plug stops him",
        DRIVE,
        "except termios.error as e:",
        "except KeyError as e:",
    ),
    (
        "an old card refuses him",
        "start.py",
        'safety: str = "/dev/ttyACM0"',
        "safety: str",
    ),
    # his battery
    (
        "drives before the Mac answers",
        BATTERY,
        "known and not self.charging",
        "not self.charging",
    ),
    (
        "drives while it's low",
        BATTERY,
        "and not self._pause and not self.low",
        "and not self._pause",
    ),
    (
        "drives on while it looks flat",
        BATTERY,
        "and not self._pause and not self.low",
        "and not self.low",
    ),
    ("drives on the charger", BATTERY, "known and not self.charging", "known"),
    (
        "believes a pull",
        BATTERY,
        "            if not rested:\n",
        "            if False:\n",
    ),
    ("a pull is no sign", BATTERY, "new = _later(new, Step.ASK)", "pass"),
    (
        "stops for good at a pull",
        BATTERY,
        "self._pause = False\n            new",
        "new",
    ),
    ("springs back", BATTERY, "self.step = _later(self.step, new)", "self.step = new"),
    (
        "owes nothing",
        BATTERY,
        "            self._owed = OWED",
        "            self._owed = 0",
    ),
    ("never sleeps", BATTERY, "new = Step.SLEEP", "new = Step.PARKED"),
    ("the count says nothing", BATTERY, "if share < STOP or", "if"),
    ("never asks", BATTERY, "if share < ASK:", "if False:"),
    (
        "the steps go on, plugged in",
        BATTERY,
        "        if plugged:\n            self._pause",
        "        if False:\n            self._pause",
    ),
    ("the count outlasts the switch", BATTERY, "if s.boot == kept.boot and 0", "if 0"),
    (
        "the count is lost with a restart",
        BATTERY,
        "if s.boot == kept.boot and 0",
        "if False and 0",
    ),
    (
        "charged unseen, not noticed",
        BATTERY,
        "self._owed, self._unseen = 0, False\n            if",
        "pass\n            if",
    ),
    (
        "the charger's voltage believed",
        BATTERY,
        "if plugged or self.charging or _moving(status)",
        "if _moving(status)",
    ),
    ("full too soon", BATTERY, "if not full or going_in > FULL_MA:", "if not full:"),
    ("counts through a long silence", BATTERY, "if passed > BLIND:", "if False:"),
    ("the wrong way round", BATTERY, "out = self._out *", "out = 1 *"),
    (
        "the count grows old",
        BATTERY,
        "if same and now < self._told_at + AGAIN:",
        "if same:",
    ),
    ("a new Mac isn't told", BATTERY, "        self._told = None\n", "        pass\n"),
    (
        "the Mac forgets the battery",
        LOG,
        "self._write(self._file, json.dumps(x))",
        "pass",
    ),
    ("the Mac keeps a question", LOG, "if m.asking:", "if False:"),
    ("head still up", GOODBYE, "(limp or now - self._gone_at >= LIMP)", "True"),
    (
        "waits for ever for his head",
        GOODBYE,
        "(limp or now - self._gone_at >= LIMP)",
        "limp",
    ),
    ("off during an update", GOODBYE, " and not busy:", ":"),
    ("off though plugged in", GOODBYE, "        if not due:\n", "        if False:\n"),
    (
        "says it though the Mac can",
        "main.py",
        "if not self.gate.connected and not self.battery.charging:",
        "if True:",
    ),
    (
        "any charge will do",
        BATTERY,
        "self._owed = min(max(self._owed + out, 0), OWED)",
        "self._owed = 0",
    ),
    (
        "no charge will do",
        BATTERY,
        "self._owed = min(max(self._owed + out, 0), OWED)",
        "pass",
    ),
    (
        "use between charges forgotten",
        BATTERY,
        "self._owed = min(max(self._owed + out, 0), OWED)",
        "self._owed = max(self._owed + min(out, 0), 0)",
    ),
    (
        "a restart forgets what he owes",
        BATTERY,
        "        if kept.owed > 0:",
        "        if False:",
    ),
    (
        "owes, and may drive for a moment",
        BATTERY,
        "            self.step = _later(self.step, Step.PARKED)",
        "            pass",
    ),
    (
        "charged without the Mac, not counted",
        BATTERY,
        "max(kept.owed + self._used, 0)",
        "max(kept.owed, 0)",
    ),
    (
        "full without the Mac, not counted",
        BATTERY,
        "        if self._was_full:",
        "        if False:",
    ),
    (
        "full, not noticed",
        BATTERY,
        "self._left, self._owed, self._unseen = HOLDS, 0, False",
        "pass",
    ),
    ("a silent sensor strands him", BATTERY, "OWED * passed / BLINDLY", "0"),
    ("goodbye cut short", GOODBYE, "        if quiet and", "        if"),
    ("goodbye without end", GOODBYE, " or waited >= MOST:", ":"),
    ("no time for the Mac to begin", GOODBYE, "waited >= BEGIN)", "waited >= 0)"),
    ("no recorded goodbye", GOODBYE, "            if play():", "            if False:"),
    (
        "the recording as well",
        GOODBYE,
        "if not (connected or self._recorded)",
        "if not self._recorded",
    ),
    (
        "takes anything for a goodbye",
        GOODBYE,
        "self._since, self._said = now, said",
        "self._since, self._said = now, 0",
    ),
    (
        "an update on a flat battery",
        "main.py",
        "            and self.battery.may_update,",
        "            and True,",
    ),
    (
        "an update at the first low reading",
        BATTERY,
        "return not (low or self.low)",
        "return not self.low",
    ),
    (
        "an update when he owes a charge",
        BATTERY,
        "return not (low or self.low)",
        "return not low",
    ),
    (
        "an update before he knows",
        BATTERY,
        "return self._clock() >= self._waits_until",
        "return True",
    ),
    # driving
    ("a late one will do", DRIVE, "if not 0 <= now - m.seen <= LATE or", "if"),
    (
        "needs no permit to move",
        DRIVE,
        "min(self._until, self._permit) - now",
        "self._until - now",
    ),
    (
        "asked without a permit, and it counts later",
        DRIVE,
        "<= LATE or now >= self._permit:",
        "<= LATE:",
    ),
    (
        "asked while stopped, and goes afterwards",
        DRIVE,
        "            self._forget()  # nothing asked",
        "            # nothing asked",
    ),
    (
        "a new port keeps what the old one said",
        DRIVE,
        "        self.pico = Protocol(self._clock)\n        self._clear",
        "        self._clear",
    ),
    (
        "a request lasts for ever",
        DRIVE,
        "self._until = m.seen + LASTS",
        "self._until = math.inf",
    ),
    (
        "a request lasts too long",
        DRIVE,
        "self._until = m.seen + LASTS",
        "self._until = m.seen + 0.5",
    ),
    (
        "a permit lasts for ever",
        DRIVE,
        "min(m.until, now + LASTS)",
        "math.inf if m.until else 0",
    ),
    (
        "his motors keep their power",
        DRIVE,
        "enable=now < self._armed_until",
        "enable=self._armed_until > 0",
    ),
    (
        "holding still keeps his motors on",
        DRIVE,
        "if isinstance(m, Arm) or m.speed or m.turn:",
        "if m:",
    ),
    (
        "keeps his power without a permit",
        DRIVE,
        "if now - self._permitted > GRACE:",
        "if False:",
    ),
    (
        "a hiccup takes his power",
        DRIVE,
        "if now - self._permitted > GRACE:",
        "if True:",
    ),
    (
        "doesn't slow down in time",
        DRIVE,
        "min(BRAKES * left_over / fastest, 1) if fastest else 0",
        "1",
    ),
    (
        "held up, and brakes gently",
        DRIVE,
        "if held_up and told >",
        "if False and told >",
    ),
    (
        "held up a little, and loses his power",
        DRIVE,
        "(left_over + SPARE)",
        "(left_over - SPARE)",
    ),
    (
        "clears before the button is let go",
        DRIVE,
        "stop == s.stop_id and not s.blocking",
        "stop == s.stop_id",
    ),
    (
        "clears by itself",
        DRIVE,
        "ready = now < until and self._clears(stop)",
        "ready, stop = True, s.stop_id if s else 0",
    ),
    (
        "an old clear will do",
        DRIVE,
        "late = not 0 <= now - m.seen <= LATE or",
        "late =",
    ),
    (
        "turns the wrong way",
        DRIVE,
        "speed - turn, speed + turn",
        "speed + turn, speed - turn",
    ),
    (
        "doesn't say that it's alive",
        DRIVE,
        "if (beat := now >= self._told_at + BEAT) or",
        "if (beat := False) or",
    ),
    (
        "a lost port ends it",
        DRIVE,
        "        except OSError, ValueError:",
        "        except ValueError:",
    ),
    ("the light on his back stays green", DRIVE, "mac=REPORTS[m.mac]", "mac=Report.OK"),
    (
        "drives in the dark",
        LEAVE,
        'return "" if self._showing(Sign.EYES) else DARK',
        'return ""',
    ),
    (
        "drives without an adult's word",
        LEAVE,
        'return "" if self.allowed else',
        'return "" if True else',
    ),
    ("drives on a flat battery", LEAVE, "if not self._battery.may_drive:", "if False:"),
    (
        "isn't told that he's asleep",
        LEAVE,
        "if not self._attention.looking:\n            return",
        "if False:\n            return",
    ),
    (
        "isn't told of an update",
        LEAVE,
        'if self._updating.busy:\n            return "an',
        'if False:\n            return "an',
    ),
    (
        "orders go before the permit",
        LEAVE,
        "        if now >= self._tell_at or self.waits != was:",
        "        for m in orders:\n            link.say(m)\n        orders = []\n"
        "        if now >= self._tell_at or self.waits != was:",
    ),
    (
        "the Mac hears too seldom",
        REPORTS,
        "ROLLING, STANDING = 0.05, 0.5",
        "ROLLING, STANDING = 0.2, 0.5",
    ),
    (
        "a stop isn't told at once",
        REPORTS,
        "return w.state, w.waits, w.stop, w.because, w.needs",
        "return 0",
    ),
    (
        "a locked relay isn't explained",
        REPORTS,
        "Hazard.RELAY_LOCKED in s.hazards | s.causes:",
        "False:",
    ),
    (
        "the Mac's time is this program's",
        "reins.py",
        "                self.at = at",
        "                self.at = self._clock()",
    ),
    (
        "its parts well when his own program is silent",
        SYMPTOMS,
        "found.unsure |= BEHIND_SAFETY | {SAFETY, LIDAR, GYRO}",
        "pass",
    ),
    (
        "the wrong program is blamed",
        SYMPTOMS,
        "now - self.link.alive > SILENT:",
        "False:",
    ),
    (
        "a socket from before stops him",
        "reins.py",
        "        mine.unlink(missing_ok=True)",
        "        pass",
    ),
    (
        "a key that's let go still moves him",
        "by_hand.py",
        "self._held.discard(key)",
        "pass",
    ),
    (
        "a clear outlives the pico's restart",
        DRIVE,
        "            self._boot = s.boot, self._clock()\n"
        "            self._clear = 0, -math.inf",
        "            self._boot = s.boot, self._clock()",
    ),
    (
        "a clear from before the restart will do",
        DRIVE,
        "<= LATE or m.seen < self._boot[1]",
        "<= LATE",
    ),
    (
        "a clear outlives the port",
        DRIVE,
        "        self.pico = Protocol(self._clock)\n        self._clear = 0, -math.inf",
        "        self.pico = Protocol(self._clock)",
    ),
    (
        "claude is said once",
        LEAVE,
        "self._claude if now < self._claude_until else None",
        "None",
    ),
    (
        "an adult's yes waits for him",
        "by_hand.py",
        'case "a" if self.wheels:',
        'case "a":',
    ),
    (
        "keys count on the next connection",
        "by_hand.py",
        "        self._wishes = []\n        self.let_go()",
        "        pass",
    ),
    (
        "a ping isn't answered",
        GATE,
        "line.send(encode(pong, now), now)",
        "pass",
    ),
    (
        "full is more than the charger gives",
        BATTERY,
        "FULL_MV, FULL_MA = 14_000",
        "FULL_MV, FULL_MA = 14_200",
    ),
    # what's around him
    (
        "the lidar while asleep",
        GATE,
        "if not self.connected or not a.may_see(m.at):",
        "if not self.connected:",
    ),
    (
        "sensed or seen before he woke",
        ATTENTION,
        "self.state is State.AWAKE and taken >= self.since",
        "self.state is State.AWAKE",
    ),
    ("behind him is ahead of him", "shape.py", r"(-?[\d.]+)", r"-?([\d.]+)"),
    # out, though nobody has talked to him
    (
        "being out opens his ears",
        GATE,
        "may = a.may_hear if sign is Sign.EARS else a.may_see",
        "may = a.may_see",
    ),
    ("sent from before he went out", ATTENTION, " and taken >= self._out_since", ""),
    (
        "pictures while he's neither",
        ATTENTION,
        "return self.may_hear(taken) or self.out and taken >= self._out_since",
        "return True",
    ),
    (
        "he can't set off by himself",
        ATTENTION,
        "return self.state is State.AWAKE or self.out",
        "return self.state is State.AWAKE",
    ),
    (
        "he's out for ever",
        ATTENTION,
        "not may or now - self._moved >= STANDS",
        "not may",
    ),
    ("he's out whatever speaks against it", ATTENTION, "if not may or now", "if now"),
    (
        "he goes out though he may not",
        ATTENTION,
        "if may and asked and",
        "if asked and",
    ),
    (
        "driving doesn't keep him out",
        ATTENTION,
        "        if moving:\n            self._moved = now\n",
        "",
    ),
    (
        "rest leaves him out",
        ATTENTION,
        "        self._come_in()\n        self.sleep(why)",
        "        self.sleep(why)",
    ),
    (
        "his eyes stay open when he comes in",
        ATTENTION,
        "self.shut += self.state is not State.AWAKE",
        "pass",
    ),
    (
        "his ears close his eyes on the way",
        ATTENTION,
        "self.shut += not self.out",
        "self.shut += 1",
    ),
    (
        "a silent head leaves him out",
        MAIN,
        "self._leave.go_out(self._board.answers and",
        "self._leave.go_out(self._board.here and",
    ),
    (
        "lost while he's out, he doesn't show it",
        MAIN,
        "if self.attention.state is not State.ASLEEP or self.attention.out:",
        "if self.attention.state is not State.ASLEEP:",
    ),
    (
        "a stop can't keep him in",
        LEAVE,
        "asked and state is not State.STOPPED",
        "asked",
    ),
    (
        "standing counts as driving",
        LEAVE,
        "moving=speed > MOVING",
        "moving=True",
    ),
    (
        "an old request sends him out",
        LEAVE,
        "0 <= self._clock() - m.seen <= LASTS",
        "True",
    ),
    (
        "asking for no speed sends him out",
        LEAVE,
        "if isinstance(m, Drive) and (m.speed or m.turn):",
        "if isinstance(m, Drive):",
    ),
    (
        "he drives on after good night",
        MAIN,
        'self.attention.rest("the Mac said so")',
        'self.attention.sleep("the Mac said so")',
    ),
    (
        "an update begins while he's out",
        MAIN,
        "            and not self.attention.out\n",
        "",
    ),
    (
        "he hangs his head while he's out",
        MAIN,
        "            self.attention.looking,\n            self.gate",
        "            self.attention.state is State.AWAKE,\n            self.gate",
    ),
    (
        "the by-hand tool waits for his name",
        "by_hand.py",
        "if (speed or turn) and w.waits == DARK:",
        "if 0:",
    ),
    (
        "the lidar with dark eyes",
        GATE,
        "        if not self._showing(sign):\n            return\n",
        "",
    ),
    ("the lidar crowds out sound", GATE, "<= share * line.room:", "<= 1 << 30:"),
    (
        "sensing past its door",
        GATE,
        "if isinstance(m, Slice | Gyro | InFront):",
        "if 0:",
    ),
    ("the lidar turns uninvited", DRIVE, "now < self._look_until and now -", "now -"),
    ("it outlasts his permission", DRIVE, " and now - self._allowed_at <= GRACE", ""),
    (
        "a no takes its time",
        DRIVE,
        "                    self._look_until = -math.inf",
        "                    pass",
    ),
    (
        "sleepy eyes hide it",
        FACE,
        "if self._sensing:\n            eyes",
        "if 0:\n            eyes",
    ),
    ("an old look hides it", FACE, "if sensing and not self._sensing:", "if 0:"),
    (
        "a checksum isn't checked",
        LIDAR,
        "or _sum(b[2:SIZE]) != (b[0] & 15 | (b[1] & 15) << 4)",
        "",
    ),
    (
        "a gap isn't noticed",
        LIDAR,
        "if abs(went - self._step) > UNEVEN * self._step:",
        "if last and 0:",
    ),
    (
        "it turns the wrong way",
        LIDAR,
        "wrap(self._front - was), -went",
        "wrap(was - self._front), went",
    ),
    ("its front is forgotten", LIDAR, "wrap(self._front - was)", "wrap(-was)"),
    ("his struts are walls", LIDAR, "hidden(wrap(start + i * step))", "0"),
    (
        "late bytes make late times",
        LIDAR,
        "return min(self._late) +",
        "return self._late[-1] +",
    ),
    (
        "it isn't stopped at the start",
        LIDAR,
        "            yield STOP\n",
        "            yield b''\n",
    ),
    ("one lost answer is a fault", LIDAR, "TRIES = 3", "TRIES = 1"),
    (
        "a stalled one is well",
        LIDAR,
        "                self._quiet = True\n",
        "                self._quiet = False\n",
    ),
    (
        "one that protects itself is well",
        LIDAR,
        "self._works = answer[0] != BROKEN",
        "self._works = True",
    ),
    (
        "one that won't listen seems still",
        LIDAR,
        "self._stopped_at = None  # it's still scanning",
        "pass",
    ),
    ("two faults for one", LIDAR, "self._quiet = False  # that's explained", "pass"),
    ("the gyro turns the wrong way", GYRO, "self._left * r.yaw / 100", "r.yaw / 100"),
    (
        "a speaking gyro is reset",
        GYRO,
        "self._until = clock() + SILENT",
        "self._until = clock()",
    ),
    ("a silent gyro is well", GYRO, 'self.fault = "silent"', "pass"),
    ("its lost ones shift the times", GYRO, "max(after, 1))", "1)"),
    (
        "an unplugged lidar ends the program",
        AROUND,
        'return self._port.read(4096) if self._port else b""\n        except OSError:',
        'return self._port.read(4096) if self._port else b""\n        except KeyError:',
    ),
    (
        "their faults are kept quiet",
        SYMPTOMS,
        'found.there |= {(part, "", what) for part, what in both if what}',
        "pass",
    ),
    (
        "unheard sensors seem well",
        SYMPTOMS,
        "found.unsure |= BEHIND_SAFETY | {SAFETY, LIDAR, GYRO}",
        "found.unsure |= BEHIND_SAFETY | {SAFETY}",
    ),
    (
        "what's around never leaves the first program",
        REINS,
        "self.around.append(m)",
        "pass",
    ),
    ("he sets off with a silent gyro", BRAKING, 'raise NotReady("his', 'print("his'),
    (
        "an unfinished recording is kept",
        RUNS,
        ' or not done.stdout.endswith("\\n")',
        "",
    ),
    ("anything typed starts him", RUNS, 'if said.strip() in ("", "l"):', "if 1:"),
    ("a serial port is off", CHECK, "for port in 2 3 4; do", "for port in 4; do"),
    # what the review of all that found
    (
        "the lidar's last word needs no light",
        GATE,
        "by_ears = isinstance(m, Gyro) and a.may_hear(m.at)",
        "by_ears = a.may_hear(m.at)",
    ),
    # what's in front of him
    (
        "a table needs no light",
        GATE,
        "by_ears = isinstance(m, Gyro) and",
        "by_ears = isinstance(m, Gyro | InFront) and",
    ),
    ("a table crowds out the lidar", GATE, "share = 0.4 if", "share = 0.5 if"),
    ("an ordinary delay hides a table", GATE, "share = 0.4 if", "share = 0.25 if"),
    (
        "nobody asks what's in front",
        DRIVE,
        "self.pico.tell_ahead = self.looks",
        "self.pico.tell_ahead = False",
    ),
    (
        "it's asked for all day",
        DRIVE,
        "self.pico.tell_ahead = self.looks",
        "self.pico.tell_ahead = True",
    ),
    (
        "one look is told again and again",
        REINS,
        "if seen is self._looked.get(sensor):",
        "if 0:",
    ),
    (
        "a late read makes a late time",
        REINS,
        "return min(self._began) +",
        "return self._began[-1] +",
    ),
    ("an old look seems new", REINS, "if came - at < LATE:", "if 1:"),
    (
        "up is down",
        REINS,
        "sensor is Part.DEPTH_UP",
        "sensor is Part.DEPTH_DOWN",
    ),
    ("unknown is open", WIRE, "Place(x1, y1, 0)) if x1 else None", "Place(x1, y1, 0))"),
    (
        "nothing is a thing",
        WIRE,
        "Place(ahead, left, up) if up else None",
        "Place(ahead, left, up)",
    ),
    (
        "the deadman isn't told of the room",
        GATE,
        "            self.holding |= sign  # first",
        "            pass  # first",
    ),
    (
        "his eyes can't close while it turns",
        MAIN,
        "if self._looking.video or awake and isinstance(reading, Gyro):",
        "if 1:",
    ),
    (
        "a lost answer about its ways is a fault",
        LIDAR,
        "for _ in range(TRIES):\n            answer = yield from self._ask(asks",
        "for _ in range(1):\n            answer = yield from self._ask(asks",
    ),
    (
        "one that heard nothing seems still",
        LIDAR,
        "return stopped is None or not self._heard or",
        "return stopped is None or",
    ),
    (
        "a gap leaves the times wrong",
        LIDAR,
        "        if last is None:\n            self._steady.begin()\n",
        "",
    ),
    (
        "a wrong angle ends the program that drives",
        AROUND,
        "if not is_angle(his.lidar_front):",
        "if 0:",
    ),
    ("a gyro may count any way", AROUND, "if his.gyro_left not in (1, -1):", "if 0:"),
    (
        "a card with a wrong angle",
        CARD,
        "not is_angle(p.lidar_front) or p.gyro_left not in (1, -1)",
        "p.gyro_left not in (1, -1)",
    ),
    (
        "a card with a gyro that counts wrongly",
        CARD,
        "not is_angle(p.lidar_front) or p.gyro_left not in (1, -1)",
        "not is_angle(p.lidar_front)",
    ),
    (
        "he drives on when the Mac has gone",
        BRAKING,
        "and not stdin.read(1)",
        "and stdin.read(1)",
    ),
    ("the Mac seems gone at once", RUNS, "stdin=ours, ", "stdin=-3, "),
    (
        "nobody is told that he's still stopped",
        DEPLOY,
        "    print(f\"He can't be reached, and",
        "    (f\"He can't be reached, and",
    ),
    # how far out is his lidar?
    ("a bent wall is a spread", WALL, "r: d - usual[a] for", "r: d for"),
    (
        "a passer-by is a spread",
        WALL,
        "wall.beyond(r)) <= STRAY",
        "wall.beyond(r)) <= 9999",
    ),
    (
        "he may be moved meanwhile",
        WALL,
        "MOVED, TURNED = 10, 1",
        "MOVED, TURNED = 99, 9",
    ),
    ("any distance will do", WALL, "if abs(wall.mm - said) >", "if 0 >"),
    ("he may stand askew", WALL, "if abs(wall.angle) > ASKEW:", "if 0:"),
    (
        "he's turned the wrong way",
        WALL,
        "if wall.angle > 0 else",
        "if wall.angle < 0 else",
    ),
    ("any furniture is a wall", WALL, "if len(near) < 0.95", "if len(near) < 0.0"),
    ("what's beyond the wall counts", WALL, "(slant)) <= tangent", "(slant)) <= 99"),
    ("a bad lidar is only unsure", WALL, "if j.spread >= BAD:", "if 0:"),
    ("neighbours are never together", WALL, "mean(pairs) / varies", "0 * varies"),
    ("noise is a leg", WALL, "wall.beyond(r)) > LEG:", "wall.beyond(r)) > 0:"),
    (
        "his lidar turns on without the Mac",
        WALL_LOOK,
        "        if gone:",
        "        if 0:",
    ),
    ("his lidar turns on afterwards", WALL_LOOK, "        him.rest()", "        pass"),
    # is he wired right?
    ("a slip counts", WIRED, "if found == only or found and found == before:", "if 1:"),
    ("a neighbour may answer too", WIRED, "if found == only:\n", "if name in found:\n"),
    ("any flicker is an answer", WIRED, "elif now - since >= HELD:", "elif 1:"),
    (
        "one that sees no floor is well",
        WIRED,
        "elif part in DROPS and len(read",
        "elif 0 and len(read",
    ),
    ("one that's silent is well", WIRED, "if looks[-1].faults & 1 << part:", "if 0:"),
    (
        "one that always answers is well",
        WIRED,
        "        for name in sorted(self",
        "        for name in 0 * sorted(self",
    ),
    (
        "either depth sensor will do",
        WIRED,
        "elif all(s.best is not part for s in found.values()):",
        "elif 0:",
    ),
    (
        "one corner shows a swap",
        WIRED,
        "elif all(s.best is not part for s",
        "elif any(s.best is not part for s",
    ),
    (
        "it says well what only the other saw",
        WIRED,
        "elif any(s.part is not part for s",
        "elif any(0 for s",
    ),
    ("an arm hides the hand", WIRED, "wanted if wanted in seen else best", "best"),
    ("one bad reading is blindness", WIRED, "BLIND = 0.1", "BLIND = 0.0"),
    (
        "a floor like an edge is well",
        WIRED,
        "Hazard(1 << part) in looks[-1]",
        "0 and looks[-1]",
    ),
    (
        "he sees the person's legs",
        WIRED,
        '"Press Enter when nothing is near him. "',
        '""',
    ),
    ("a box may stand wrongly once", WIRED, "elif slipped:", "elif 1:"),
    (
        "a turn to the wrong side counts",
        WIRED,
        "if turned < 0 and not slipped:",
        "if 0:",
    ),
    (
        "a stopped movement tells nothing",
        WIRED,
        "if said in WENT:",
        "if said in WENT and not why:",
    ),
    (
        "an Enter from before is an answer",
        WIRED,
        "termios.tcflush(sys.stdin, termios.TCIFLUSH)",
        "pass",
    ),
    (
        "a stop halfway is left",
        WIRES,
        "    try:\n        if subprocess.run([*ssh, f",
        "    if 1:\n        if subprocess.run([*ssh, f",
    ),
    (
        "a picture may be turned",
        WIRED,
        "elif all(s.used == corner for",
        "elif all(1 for",
    ),
    ("three corners are enough", WIRED, "if len(found) < len(shown):", "if not found:"),
    ("what to set is wrong", WIRED, "((j, i) if swap else (i, j))", "(i, j)"),
    (
        "the motors turn whatever is wrong",
        WIRED,
        "        if self.report.wrong:\n",
        "        if 0:\n",
    ),
    ("he sets off without being told to", WIRED, 'if said != "go":', "if 0:"),
    ("every motor is right", WIRED, "elif why := MOTORS[did]:", 'elif why := "":'),
    ("he goes on after a stop", WIRED, "if s.state is not State.RUN:", "if 0:"),
    ("he goes too far", WIRED, "if max(gone) >= mm:", "if max(gone) >= 2 * mm:"),
    (
        "the lidar turns in the dark",
        WIRED,
        "self._sensors.tick(looks and lit)",
        "self._sensors.tick(looks)",
    ),
    (
        "it turns while a question waits",
        WIRED,
        "while self._sensors.devices.turning and",
        "while 0 and",
    ),
    ("the lidar may point anywhere", WIRED, "elif abs(off) > EXACT:", "elif 0:"),
    (
        "the lidar is turned further",
        WIRED,
        "right = (front - off) % 360",
        "right = (front + off) % 360",
    ),
    (
        "its angles may run either way",
        WIRED,
        "elif not wants or abs(wrap(",
        "elif 1 or abs(wrap(",
    ),
    ("his struts stay hidden", LIDAR, "not self._whole and hidden", "hidden"),
    (
        "the gyro may count either way",
        WIRED,
        "            if turned < 0:\n",
        "            if 0:\n",
    ),
    (
        "it waits for ever",
        WIRED,
        "if heard is None and self._clock() > began + GONE:",
        "if 0:",
    ),
    ("his programs stay stopped", WIRES, "deploy.again(ssh, HIS)", "pass"),
    # is the Pi itself all right?
    ("it may be as hot as it likes", HEALTH, "HOT, LONG = 80.0", "HOT, LONG = 800.0"),
    (
        "one hot moment counts",
        HEALTH,
        '"too hot"), _over(r.heat, HOT), LONG',
        '"too hot"), _over(r.heat, HOT)',
    ),
    ("slow from a low supply is heat", HEALTH, " and not said & LOW", ""),
    ("old flags count", HEALTH, "said & (CAPPED | THROTTLED | TOO_HOT)", "said"),
    (
        "only the kernel sees a low supply",
        HEALTH,
        "None if said is None else said & LOW",
        "None",
    ),
    (
        "only the firmware sees a low supply",
        HEALTH,
        "for x in (alarm, None",
        "for x in (None, None",
    ),
    ("a refused question is an answer", HEALTH, "if code != _ANSWERED:", "if 0:"),
    (
        "another cooler is taken for the fan",
        HEALTH,
        "if path.read_text().strip() == name:",
        "if 1:",
    ),
    (
        "nothing joined is a strong signal",
        HEALTH,
        "if -120 < level < 0 else None",
        "if level > -120 else -40",
    ),
    (
        "an old reading still counts",
        HEALTH,
        "if self._clock() - at < OLD else",
        "if 1 else",
    ),
    (
        "it reads only once",
        HEALTH,
        "while not self._over.wait(self._every):",
        "while 0:",
    ),
    (
        "what can't be read is well",
        HEALTH,
        "            found.unsure.add(x[0])",
        "            pass",
    ),
    (
        "a fan that stands still is well",
        HEALTH,
        "gone, still = False, True",
        "gone = still = False",
    ),
    ("a fan that isn't found is well", HEALTH, "gone = warm or None", "gone = None"),
    (
        "cooling down mends the fan",
        HEALTH,
        "elif wanted:",
        "elif not wanted:\n            gone = still = False\n        else:",
    ),
    (
        "a tired battery isn't told apart",
        HEALTH,
        "r.low and flat is which",
        "r.low and not which",
    ),
    ("one weak moment counts", HEALTH, '"weak"), weak, MINUTE', '"weak"), weak'),
    (
        "late answers don't matter",
        HEALTH,
        "if trip is not None and trip > SLOW:",
        "if 0:",
    ),
    (
        "losing the Wi-Fi starts the minute anew",
        HEALTH,
        "            found.unsure.add(x[0])",
        "            found.unsure.add(x[0])\n            self._since.pop(x, None)",
    ),
    ("no word about the Pi", MAIN, "        self._look_at_the_pi(found)\n", ""),
    ("the ribbon isn't looked at", MAIN, "if heard.flat:", "if 0:"),
    ("he doesn't show that he's deaf", MAIN, ', (RIBBON, "", "flat")}:', "}:"),
    ("a quiet room is a fault", SOUND, "rough=1)", "rough=0)"),
    (
        "a ribbon that's off isn't noticed",
        SOUND,
        "time.monotonic() - self._moved > FLAT",
        "0",
    ),
    (
        "a board that's gone is flat too",
        SOUND,
        "return self.here and time.monotonic() - self._moved",
        "return time.monotonic() - self._moved",
    ),
    (
        "what shares a supply is many faults",
        FAULTS,
        "    for g in GROUPS:\n",
        "    for g in ():\n",
    ),
    ("one part is enough for all", FAULTS, "if not g.needs <= {", "if not g.needs & {"),
    ("what the supply upsets is told too", FAULTS, " and w not in also", ""),
    (
        "a shared fault now and then is broken",
        FAULTS,
        "in g.needs and w.sure is sure and",
        "in g.needs and",
    ),
    (
        "a ping may ask for anything",
        GATE,
        "min(m.more, MORE)",
        "m.more",
    ),
    (
        "a pong without its signal",
        GATE,
        "Pong(m.number, now, self.signal)",
        "Pong(m.number, now, None)",
    ),
    ("a pose says when it was sent", REPORTS, "Pose(board.heard,", "Pose(now,"),
    (
        "what a ping asks for waits for a tick",
        GATE,
        " or bool(self._filler)",
        "",
    ),
    ("pings pile up", GATE, "deque(maxlen=FILLER)", "deque()"),
    (
        "a supply hides every fault of its parts",
        FAULTS,
        "if (w.part, w.what) in g.also]",
        "if w.part in {part for part, _ in g.also}]",
    ),
    (
        "he can't do what works again",
        FAULTS,
        'one = Wrong(g.name, "", seen, sure, since, times, "")',
        'one = Wrong(g.name, "", seen, sure, since, times, g.cannot)',
    ),
    (
        "the last look at a box doesn't count",
        WIRED,
        "            if slipped:  # twice",
        "            if 0:  # twice",
    ),
    (
        "the safety controller by its number",
        CARD,
        '"/dev/robin-safety"',
        '"/dev/ttyACM0"',
    ),
    # where is his Wi-Fi good enough?
    ("the usual answer decides", WIFI, "self.late <= FEW", "self.late <= TRIPS / 2"),
    ("one late answer is too many", WIFI, "self.late <= FEW", "self.late < 1"),
    ("a broken line is good", WIFI, "return not self.gone and", "return"),
    (
        "answers that never came aren't late",
        WIFI,
        "for t in self._took) + missing",
        "for t in self._took)",
    ),
    (
        "nothing is sent meanwhile",
        WIFI,
        "            if self._filling:\n                self._fill()",
        "            if 0:\n                self._fill()",
    ),
    (
        "rooms may be named in public",
        WIFI,
        "if folder.resolve().is_relative_to(ROOT):",
        "if 0:",
    ),
    ("a result isn't kept", WIFI, 'f.write(json.dumps(line) + "\\n")', "pass"),
    (
        "a lost connection ends the walk",
        WIFI,
        "            while not body.gone:",
        "            while True:",
    ),
]


def noticed(copy: Path, tests: list[str]) -> tuple[str, str]:
    """The first of these tests to fail, or "". If they never ran, why not."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-x", "-p", "no:cacheprovider", *tests],
        cwd=copy,
        env={**os.environ, "PYTHONPATH": str(copy / "src"), "ROBIN_WORKERS": "2"},
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return "", ""
    for line in result.stdout.splitlines():
        if line.startswith("FAILED "):
            name = line.removeprefix("FAILED ").split(" - ")[0].split("[")[0]
            return name.removeprefix("test/unit/"), ""
    # An import error isn't a test noticing.
    last = (result.stdout + result.stderr).strip().splitlines()[-1:]
    return "", f"exit {result.returncode}, {last}"


def ordered(copy: Path, file: str) -> list[str]:
    """The broken file's own tests come first. The random runs come last, because
    they're slow, and the faults before them, unless it's their own rules that are
    broken."""
    own = f"test_body_{file.removesuffix('.py')}.py"
    late = "random", "fake", "tls", *(["faults"] * (file not in (SYMPTOMS, FAULTS)))
    tests = [f"test/unit/{f.name}" for f in (copy / "test/unit").glob("test_body_*.py")]
    return sorted(
        tests,
        key=lambda f: (own not in f, [x in f for x in late], "faults" not in f, f),
    )


def attempt(base: Path, item: Rule, last: str | None) -> tuple[bool, str]:
    """Did a test notice? Which, or what went wrong. `last` is the one that noticed the
    last time, and it's tried first."""
    _, file, old, new = item
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "copy"
        shutil.copytree(base, copy)
        target = copy / "src/robin/body" / file
        text = target.read_text()
        if text.count(old) != 1:
            return False, f"OUT OF DATE: {text.count(old)} times in the code"
        target.write_text(text.replace(old, new))
        if last and (copy / "test/unit" / last.split("::")[0]).exists():
            again, _ = noticed(copy, [f"test/unit/{last}"])
            if again:
                return True, again
        test, why = noticed(copy, ordered(copy, file))
    if test:
        return True, test
    return False, f"BROKEN: {why}" if why else "SURVIVED: no test noticed"


def snapshot(base: Path) -> None:
    """One copy at the start, so that editing meanwhile can't change the answers.
    `build` goes too, dates and all, so that nothing is compiled again."""
    skip = shutil.ignore_patterns("firmware", "emulator", "runs", "__pycache__")
    for folder in ("src", "test", "head-controller", "safety-controller", "body"):
        shutil.copytree(ROOT / folder, base / folder, ignore=skip)
    shutil.copy(ROOT / "pyproject.toml", base)


def keep(noticed_by: dict[str, str]) -> None:
    names = {s[0] for s in SABOTAGE}
    kept = {k: v for k, v in sorted(noticed_by.items()) if k in names}
    KEPT.write_text(json.dumps(kept, indent=1) + "\n")


# The first breaks nothing. If the tests fail anyway, the rest means nothing.
NOTHING: Rule = ("nothing", GATE, "class Gate:", "class Gate:")


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    chosen = [NOTHING, *(s for s in SABOTAGE if wanted in s[0])]
    last: dict[str, str] = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    now: dict[str, str] = {}
    writing = threading.Lock()
    good = 0
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch) / "base"
        snapshot(base)

        def one(item: Rule) -> tuple[bool, str]:
            ok, said = attempt(base, item, last.get(item[0]))
            if ok:
                with writing:  # at once, so that a run that's stopped was some use too
                    now[item[0]] = said
                    keep({**last, **now})
            return ok, said

        answers = side_by_side(one, chosen)
        for item, (ok, said) in zip(chosen, answers, strict=True):
            if item is NOTHING:
                ok = said.startswith("SURVIVED")
                said = "as it should be" if ok else f"tests fail: {said}"
            good += ok
            said = said.split("::")[-1]
            print(f"{'good' if ok else 'BAD '} {item[0]:34} {said}", flush=True)
    print(f"{good} of {len(chosen)} good")
    return 0 if good == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
