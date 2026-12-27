"""There's only one way out for his words, and the log never holds one."""

import ast
import logging
from pathlib import Path

import pytest
from agent_sim import World, fails

from robin.agent import main
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.shared.log import Event, Log

# Every module that his program may import, beyond its own. Anything new is a deliberate
# change here. Those that could carry his words out, or show them, are for one file.
HARMLESS = set(
    "asyncio calendar collections collections.abc contextlib dataclasses datetime enum "
    "functools hashlib hmac json numpy numpy.typing pathlib re secrets statistics "
    "tomllib typing unicodedata robin.between robin.body.wire".split()
)
ONLY = {
    "claude.py": {"anthropic", "anthropic.types", "httpx2", "logging", "os"},
    "config.py": {"os", "stat"},
    "hearing_models.py": {"onnxruntime", "sherpa_onnx"},
    "kokoro.py": {"io", "math", "mlx.core", "pickle", "zipfile"},
    "log.py": {"os", "traceback"},
    "main.py": {"argparse", "os", "sys", "threading"},
    "pushover.py": {"httpx2", "logging"},
    "store.py": {"os", "sqlite3"},
    "voice_models.py": {"ctypes", "espeakng_loader", "threading"},
}
# For the adults, and apart from him: nothing of his may import them, or the judge.
APART = {"fetch.py", "folder.py", "forget.py", "read.py", "tell.py"}
# Ways to print, or to get at one without an import.
FORBIDDEN = set(
    "print input open eval exec compile __import__ getattr globals vars breakpoint "
    "Terminal".split()
)
WAYS_OUT = set(
    "open write writelines write_text write_bytes out _screen Terminal open_connection "
    "create_connection create_subprocess_exec create_subprocess_shell "
    "connect_write_pipe tofile save savez savez_compressed savetxt memmap dump "
    "write_wave".split()
)
MAY = {  # which files may use one of those
    "config.py": {"open"},  # to read a key
    "hearing_models.py": {"open"},  # to read a model's words
    "lines.py": {"write_bytes"},  # the fixed lines, for their owner only
    "log.py": {"open", "write"},
    "store.py": {"open"},  # to make the file for its owner only
}
# All that's used of the two modules that could print anything. sys.exit prints, and is
# for what the program says about itself before he starts, or after he has stopped.
SYSTEM = {
    ("claude.py", "os"): {"environ"},
    ("config.py", "os"): {"fstat", "getuid"},
    ("log.py", "os"): {"open", "fdopen", "O_WRONLY", "O_CREAT", "O_APPEND"},
    ("main.py", "os"): {"read"},
    ("main.py", "sys"): {"exit"},
    ("store.py", "os"): {"open", "close", "O_RDWR", "O_CREAT"},
}

ROBIN = Path(main.__file__).parents[1]
BETWEEN = ROBIN / "between.py"
HIS = [
    BETWEEN,
    *(
        p
        for folder in ("agent", "shared")
        for p in sorted((ROBIN / folder).glob("**/*.py"))
        if p.name not in APART | {"say.py"} and p.parent.name != "judge"
    ),
]


@pytest.mark.parametrize("path", HIS, ids=lambda p: p.name)
def test_nothing_but_say_can_send_his_words_out(path: Path) -> None:
    ours = {f"robin.{p.parent.name}.{p.stem}" for p in HIS} | {"robin.agent.say"}
    allowed = HARMLESS | ours | ONLY.get(path.name, set())
    may = MAY.get(path.name, set())
    for node in ast.walk(ast.parse(path.read_text())):
        match node:
            case ast.Import():
                names = [a.name for a in node.names]
            case ast.ImportFrom():
                assert node.level == 0
                names = [node.module or ""]
                assert "Terminal" not in {a.name for a in node.names}
                assert node.module not in ("os", "sys")
            case ast.Name():
                assert node.id not in FORBIDDEN, f"{path.name}:{node.lineno}"
                continue
            case ast.Attribute():
                where = f"{path.name}:{node.lineno}"
                assert node.attr not in WAYS_OUT - may, where
                match node.value:
                    case ast.Name(id="os" | "sys" as module):
                        assert node.attr in SYSTEM[path.name, module], where
                    case _:
                        pass
                continue
            case _:
                continue
        assert set(names) <= allowed, f"{path.name}: {set(names) - allowed}"


def test_there_is_something_to_look_at() -> None:
    assert Path(main.__file__).with_name("judge").is_dir()
    assert {"mind.py", "check.py", "claude.py", "main.py"} <= {p.name for p in HIS}


# ---- the log ----


def test_the_log_of_a_whole_conversation_holds_no_word_of_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    w = World(tmp_path)
    w.claude.judge = fails("zucchini")
    w.claude.answers("[curious] Aubergine wombat. [grumpily] Quokka!")
    w.claude.answers("Marmalade zucchini. Rutabaga.")
    w.claude.answers("Bollocks.")
    w.talk("Xylophone kumquat", "Tuppence says bandicoot", "ocelot", "goodbye")
    w.close()
    log = w.logged.lower()
    assert log.count(" turn ") == 4 and log.count("sentence_stopped") == 2
    told = "xylophone kumquat tuppence bandicoot ocelot goodbye aubergine wombat "
    told += "grumpily quokka marmalade zucchini rutabaga bollocks curious nice"
    home = load(STAND_IN)
    told += " " + " ".join(p.name for p in home.people)
    for word in told.lower().split():
        assert word not in log and word not in caplog.text.lower()


def test_the_log_takes_no_text(tmp_path: Path) -> None:
    w = World(tmp_path)
    with pytest.raises(TypeError):
        w.log.note(Event.TURN, heard="hello")
    assert "hello" not in w.logged
    w.close()


def test_a_crash_is_logged_without_what_it_says(tmp_path: Path) -> None:
    w = World(tmp_path)
    log: Log = w.log
    try:
        raise ValueError("somebody said rhubarb")
    except ValueError as e:
        told = log.crash(e)
    assert "ValueError at test_agent_way_out.py" in told
    assert "rhubarb" not in told + w.logged
    w.close()
