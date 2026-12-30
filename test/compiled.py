"""Compiles a C++ simulator on first use, and again whenever anything that it's
made of has changed."""

import ctypes as C
import os
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

Number, Text, Whole = C.c_double, C.c_char_p, C.c_int
Handle = C.c_void_p  # one simulator, or whatever else a function works on

# By a function's name: what it's given, and what it returns.
type Functions = Mapping[str, tuple[list[Any], Any]]


def compiled(
    out: Path, sources: Iterable[Path], used: Iterable[Path], *options: str
) -> Path:
    """`used`: whatever else it's made of. SIM_FLAGS in the environment adds compiler
    flags, such as sanitizers. Each set of those gets a file of its own."""
    sources = list(sources)
    flags = os.environ.get("SIM_FLAGS", "").split()
    suffix = "".join(flags).replace("=", "-").replace(",", "-")
    out = out.with_stem(out.stem + suffix)
    newest = max(f.stat().st_mtime for f in (*sources, *used))
    if out.exists() and out.stat().st_mtime >= newest:
        return out
    out.parent.mkdir(exist_ok=True)
    how = "-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC"
    # Swapped in whole, because another test process may be loading it.
    part = out.with_suffix(f".{os.getpid()}")
    compiler = os.environ.get("CXX", "c++")
    command = [compiler, *how, *flags, *options, "-o", part, *sources]
    subprocess.run(command, check=True)
    part.replace(out)
    return out


def load(path: Path, functions: Functions) -> C.CDLL:
    library = C.CDLL(str(path))
    for name, (given, returned) in functions.items():
        function = getattr(library, name)
        function.argtypes, function.restype = given, returned
    return library
