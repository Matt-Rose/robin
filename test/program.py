"""His program on the Mac, read as text. For the tests of what may import what, and of
the one way out for his words. It runs nothing, and works without either layer."""

import ast
from collections.abc import Collection, Iterator
from pathlib import Path

ROOT = Path(__file__).parents[1]
ROBIN = ROOT / "src/robin"

# Every module that his program may import, beyond its own. Anything new is a deliberate
# change here. Those that could carry his words out, or show them, are for one file.
HARMLESS = set(
    "asyncio calendar collections collections.abc contextlib dataclasses datetime enum "
    "functools hashlib hmac itertools json math numpy numpy.typing pathlib re secrets "
    "statistics tomllib typing unicodedata robin.body.wire".split()
)
ONLY = {
    "interface/ahead.py": {"concurrent.futures"},
    "interface/asked.py": {"robin.body.gate", "robin.body.mac"},
    "agent/beside.py": {"io", "os"},
    "agent/claude.py": {"anthropic", "anthropic.types", "httpx2", "logging", "os"},
    "interface/eyes.py": {"robin.body.gate"},
    "interface/faces_models.py": {"PIL", "onnxruntime"},
    "interface/glance.py": {"PIL", "cv2"},
    "interface/hearing_models.py": {"onnxruntime", "sherpa_onnx"},
    "interface/legs.py": {"robin.body.shape"},
    "interface/lessons.py": {"difflib", "socket"},
    "interface/maps.py": {"os", "tempfile"},
    "interface/navigator.py": {
        "os",
        "signal",
        "socket",
        "subprocess",
        "tempfile",
        "threading",
    },
    "interface/kokoro.py": {"io", "mlx.core", "pickle", "zipfile"},
    "interface/pushover.py": {"httpx2", "logging"},
    "agent/meaning.py": {"onnxruntime"},
    "agent/sight.py": {"base64"},
    "agent/sealed.py": {
        "cryptography.exceptions",
        "cryptography.hazmat.primitives.ciphers.aead",
    },
    "agent/elsewhere.py": {"fcntl", "filecmp", "os", "shutil", "threading", "time"},
    "agent/store.py": {"fcntl", "os", "sqlite3", "time"},
    "interface/awake.py": {"os", "subprocess"},
    "interface/kept.py": {
        "robin.body.battery_log",
        "robin.body.faults",
        "robin.body.versions",
        "robin.body.whole",
        "concurrent.futures",
        "threading",
    },
    "interface/reins.py": {"socket"},
    "interface/real.py": {"PIL", "concurrent.futures", "robin.interface.say", "time"},
    "interface/senses.py": {
        "robin.body.gate",
        "robin.body.mac",
        "robin.interface.say",  # to hand the mind its mouth, and never to say anything
    },
    "interface/stills.py": {"PIL", "io"},
    "interface/terminal.py": {"os", "threading"},
    "interface/way.py": {"bisect", "robin.body.shape"},
    "interface/sides.py": {"robin.body.shape"},
    "interface/worst.py": {"robin.body.shape", "robin.safety_link"},
    "interface/voice_models.py": {"ctypes", "espeakng_loader", "threading"},
    "joined.py": {
        "argparse",
        "json",
        "robin.body.faults",
        "robin.body.mac",
        "robin.body.tls",
        "robin.body.versions",
        "sys",
        "tempfile",
        "time",
    },
    "shared/config.py": {"os", "stat"},
    "shared/log.py": {"os", "traceback"},
}
# For the adults, and apart from him: nothing of his may import them. Nor the judge,
# the trials or the adults' pages. But some of them need both layers, so they start in
# joined.py.
APART = {
    "interface/chart.py",
    "interface/coaching.py",
    "interface/enrol.py",
    "interface/fetch.py",
    "interface/measure_lens.py",
    "interface/mapping.py",
    "interface/measure_link.py",
    "interface/record.py",
    "agent/copies.py",
    "agent/desk.py",
    "agent/fetch_meaning.py",
    "agent/folder.py",
    "agent/forget.py",
    "agent/in_place.py",
    "agent/program.py",
    "agent/put_right.py",
    "agent/read.py",
    "agent/settings.py",
    "interface/tell.py",
    "shared/login.py",
}
STARTED = {
    "joined.py": {
        "robin.interface.pages.starting",
        "robin.interface.record",
        "robin.interface.tell",
        "robin.interface.trials.hear",
        "robin.shared.login",
    }
}
MOUTH = "interface/say.py"  # the one way out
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
# What has a body say something. They're harmless in themselves, but only his mouth may
# make one, because it alone asks whether a sentence is signed.
SPEECH = {"Speak", "Voice", "SpeakEnd"}
MAY = {  # which files may use one of those
    "interface/hearing_models.py": {"open"},  # to read a model's words
    "interface/lessons.py": {"save", "write"},  # numbers of a voice, and how it stands
    "interface/link.py": {"open", "write"},  # figures of the connection. No words
    "interface/stills.py": {"open", "save"},  # a picture, in memory. No words
    "interface/maps.py": {"write"},  # places and marks, for their owner only
    "interface/navigator.py": {"open", "write_bytes", "write_text"},  # a map, for ROS 2
    "interface/reins.py": {"write"},  # how he stands, to the adults' pages
    "interface/visitors.py": {"save"},  # numbers of a voice and a face. No words
    "interface/worst.py": {"open"},  # where a depth sensor says that it's open. No file
    "interface/lines.py": {"write_bytes"},  # the fixed lines, for their owner only
    # To see that a copy is on the disk, and to write one that nobody can read.
    "agent/elsewhere.py": {"open", "write_bytes"},
    "agent/beside.py": {"write_bytes"},  # numbers of voices and faces, put back
    "agent/store.py": {"open"},  # to make the file for its owner only, and its lock
    "shared/config.py": {"open"},  # to read a key
    "shared/log.py": {"open", "write"},
}
# All that's used of the two modules that could print anything. sys.exit prints, and is
# for what the program says about itself before he starts, or after he has stopped.
SYSTEM = {
    ("agent/beside.py", "os"): {"access", "W_OK"},
    ("agent/claude.py", "os"): {"environ"},
    ("agent/elsewhere.py", "os"): {"fsync"},
    ("agent/store.py", "os"): {"open", "close", "O_RDWR", "O_CREAT"},
    ("interface/awake.py", "os"): {"getpid"},
    ("interface/maps.py", "os"): {"fdopen", "replace"},
    ("interface/navigator.py", "os"): {"environ", "getpid", "killpg"},
    ("interface/terminal.py", "os"): {"read"},
    ("joined.py", "sys"): {"argv", "executable", "exit"},
    ("shared/config.py", "os"): {"fstat", "getuid"},
    ("shared/log.py", "os"): {"open", "fdopen", "O_WRONLY", "O_CREAT", "O_APPEND"},
}


def named(path: Path) -> str:
    """As it's written in these tables."""
    return path.relative_to(ROBIN).as_posix()


def everything(*where: str) -> list[Path]:
    """Every file in these: a folder of src/robin, or a file there."""
    found = [q for w in where for q in [ROBIN / w, *(ROBIN / w).glob("**/*.py")]]
    return sorted(q for q in found if q.is_file())


def his(*where: str) -> list[Path]:
    """Those of them that are him, and not his mouth or something for the adults."""
    apart = APART | {MOUTH}
    return [
        p
        for p in everything(*where)
        if named(p) not in apart
        and not {"judge", "pages", "trials"} & {*p.parent.parts}
    ]


def _module(path: Path) -> str:
    parts = path.relative_to(ROBIN.parent).with_suffix("").parts
    return ".".join(parts).removesuffix(".__init__")


def imports(path: Path) -> set[str]:
    """Every module that it imports, wherever in it that is. `from robin import x` is
    robin.x, if that's a module."""
    return {name for _, name in _imports(ast.parse(path.read_text()), path)}


def _imports(tree: ast.AST, path: Path) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        match node:
            case ast.Import():
                yield from ((node.lineno, a.name) for a in node.names)
            case ast.ImportFrom():
                assert node.level == 0, f"{path.name}:{node.lineno}: say it in full"
                assert node.module
                for a in node.names:
                    file = ROBIN.parent / node.module.replace(".", "/") / a.name
                    inner = file.is_dir() or file.with_suffix(".py").is_file()
                    yield (
                        node.lineno,
                        f"{node.module}.{a.name}" if inner else node.module,
                    )
            case _:
                pass


def no_way_out(path: Path, ours: Collection[Path]) -> None:
    """It imports nothing that could carry his words out, and uses nothing that could
    print them. `ours` are the files of his that it may import."""
    name = named(path)
    allowed = HARMLESS | {_module(p) for p in ours}
    allowed |= ONLY.get(name, set()) | STARTED.get(name, set())
    may = MAY.get(name, set())
    tree = ast.parse(path.read_text())
    for line, module in _imports(tree, path):
        assert module in allowed, f"{name}:{line}: {module}"
    for node in ast.walk(tree):
        match node:
            case ast.ImportFrom():
                assert "Terminal" not in {a.name for a in node.names}
                if node.module == "robin.body.wire":
                    assert not SPEECH & {a.name for a in node.names}, name
                assert node.module not in ("os", "sys")
            case ast.Name():
                assert node.id not in FORBIDDEN, f"{name}:{node.lineno}"
            case ast.Attribute():
                where = f"{name}:{node.lineno}"
                assert node.attr not in WAYS_OUT - may, where
                match node.value:
                    case ast.Name(id="wire"):
                        assert node.attr not in SPEECH, where
                    case ast.Name(id="os" | "sys" as module):
                        assert node.attr in SYSTEM[name, module], where
                    case _:
                        pass
            case _:
                pass
