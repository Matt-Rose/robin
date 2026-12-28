#!/usr/bin/env python3
"""Stops private words (names, places) from getting into this public repository.

The words are in a file that is never in here: one term a line, # for comments. Before
pushing, from any clone, with nothing but Python 3.9 or later:

    python3 hygiene/repo_guard.py --strict --terms PATH --outgoing

    --outgoing      every commit not yet on a remote: its files and its message. A term
                    that a later commit removes is still pushed, so it's still caught.
                    Also that their times are in UTC: a timezone says where someone is
    --history       the same for every commit there is
    --staged        what is about to be committed (the pre-commit hook)
    --message FILE  a commit message (the commit-msg hook)
    --all           every file here that git doesn't ignore

The path comes from --terms, or $ROBIN_PRIVATE_TERMS, or, set once for a clone:

    git config robin.privateTerms PATH

Exit 0 is clean, 1 is a term found, 2 is a guard that couldn't do its job. With no path
set it warns and passes, so that a stranger's clone works. --strict makes that a
failure, and an empty list too. A path that is set but can't be read always fails.

Case doesn't matter, and terms match whole words only: "_", "-", "." and "/" separate
words, so a term is caught in term_notes.md but not inside a longer word. Any run of
spaces or line breaks matches a space in a term.

The output may end up in a public log. It gives the file, the line and the term's number
in the list, never the term, and never where the list is. Nor does it give a timezone.

It doesn't look inside binary files (their names only), or at who a commit is from.
"""

import argparse
import bisect
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, TextIO

ENV = "ROBIN_PRIVATE_TERMS"
GIT_KEY = "robin.privateTerms"
MASK = "[redacted]"
CLEAN, FOUND, BROKEN = 0, 1, 2

# Not \w, so that "_" separates words: snake_case names must not hide a term.
_LETTER = r"[^\W_]"


class GuardError(Exception):
    """The guard can't do its job. The message never says where the list is."""


@dataclass(frozen=True)
class Text:
    name: str
    content: bytes


@dataclass(frozen=True)
class Hit:
    name: str  # already masked
    line: Optional[int]  # None: the term is in the name itself
    term: int  # 1 is the first in the list

    def __str__(self) -> str:
        if self.line is None:
            return f"{self.name}: private term #{self.term} in the name"
        return f"{self.name}:{self.line}: private term #{self.term}"


# ---------------------------------------------------------------- deciding


def _nfc(text: str) -> str:
    """One spelling for accents. macOS can write them as two characters."""
    return unicodedata.normalize("NFC", text)


def parse_terms(text: str) -> list[str]:
    lines = (line.strip() for line in text.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def compile_term(term: str) -> "re.Pattern[str]":
    words = _nfc(term).split()
    if not words:
        raise ValueError("a blank term would match everything")
    body = r"\s+".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!{_LETTER}){body}(?!{_LETTER})", re.IGNORECASE)


def scan(texts: Iterable[Text], terms: Sequence[str]) -> list[Hit]:
    patterns = [compile_term(term) for term in terms]
    hits: list[Hit] = []
    for item in texts:
        name = shown = _nfc(item.name)
        for pattern in patterns:
            shown = pattern.sub(MASK, shown)
        for number, pattern in enumerate(patterns, start=1):
            if pattern.search(name):
                hits.append(Hit(shown, None, number))
        if b"\0" in item.content[:8000]:  # binary, by git's own rule
            continue
        text = _nfc(item.content.decode("utf-8", errors="replace"))
        starts = [0, *(m.end() for m in re.finditer("\n", text))]
        for number, pattern in enumerate(patterns, start=1):
            found = pattern.finditer(text)
            lines = {bisect.bisect_right(starts, m.start()) for m in found}
            hits.extend(Hit(shown, line, number) for line in sorted(lines))
    return hits


def load_terms(path: str) -> list[str]:
    file = Path(path).expanduser()
    if not file.exists() and (file.parent / f".{file.name}.icloud").exists():
        raise GuardError("the terms file is in iCloud and hasn't been downloaded")
    try:
        return parse_terms(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as trouble:
        kind = type(trouble).__name__
        raise GuardError(f"the terms file can't be read ({kind})") from None


def run(
    path: Optional[str],
    strict: bool,
    read: Callable[[], Iterable[Text]],
    out: TextIO,
) -> int:
    def say(what: str) -> None:
        print(f"repo-guard: {what}", file=out)

    try:
        if path is None:
            if strict:
                raise GuardError("no terms file given. Use --terms PATH")
            say(f"WARNING: NOT CHECKED. Run once: git config {GIT_KEY} PATH")
            return CLEAN
        terms = load_terms(path)
        if not terms:
            if strict:
                raise GuardError("the terms file lists no terms")
            say("WARNING: NOT CHECKED. The terms file lists no terms")
            return CLEAN
        texts = list(read())
    except GuardError as trouble:
        say(f"ERROR: {trouble}")
        return BROKEN
    hits = scan(texts, terms)
    for hit in hits:
        print(hit, file=out)
    if hits:
        say(f"{len(hits)} found. Don't push. The numbers count the terms in the list")
        return FOUND
    say(f"OK ({len(terms)} terms, {len(texts)} texts)")
    return CLEAN


# ---------------------------------------------------------------- asking git


def _git(where: Path, *args: str) -> bytes:
    done = subprocess.run(["git", *args], cwd=where, capture_output=True)
    if done.returncode:
        raise GuardError(f"git {args[0]} failed")
    return done.stdout


def _names(output: bytes) -> list[str]:
    return list(dict.fromkeys(os.fsdecode(n) for n in output.split(b"\0") if n))


def _blob(repo: Path, which: str) -> bytes:
    """Empty for a submodule, which has none."""
    asked = ["git", "cat-file", "blob", which]
    done = subprocess.run(asked, cwd=repo, capture_output=True)
    return b"" if done.returncode else done.stdout


def staged(repo: Path) -> Iterator[Text]:
    """The index, not the files on disk: that is what will be committed."""
    changed = _git(repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=d")
    for name in _names(changed):
        yield Text(name, _blob(repo, f":0:{name}"))


def on_disk(repo: Path) -> Iterator[Text]:
    """Files not yet added count too. A link's content is where it points."""
    ask = ("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for name in _names(_git(repo, *ask)):
        file = repo / name
        if file.is_symlink():
            yield Text(name, os.fsencode(os.readlink(file)))
        else:
            yield Text(name, file.read_bytes() if file.is_file() else b"")


def commits(repo: Path, *which: str) -> Iterator[Text]:
    """Every version of every file that these commits bring, and their messages."""
    changes = ("diff-tree", "--root", "-m", "-r", "-z", "--no-commit-id", "--name-only")
    for commit in _git(repo, "rev-list", *which).decode().split():
        short = commit[:9]
        message = _git(repo, "log", "-1", "--format=%B", commit)
        yield Text(f"{short} message", message)
        for name in _names(_git(repo, *changes, "--diff-filter=d", commit)):
            yield Text(f"{short} {name}", _blob(repo, f"{commit}:{name}"))


def not_in_utc(repo: Path, *which: str) -> list[str]:
    """The commits with a time, the author's or the committer's, in another timezone."""
    ask = ("log", "--no-show-signature", "--date=raw", "--format=%H %ad %cd")
    found: list[str] = []
    for line in _git(repo, *ask, *which).decode().splitlines():
        commit, _, written, _, committed = line.split()
        if int(written) or int(committed):
            found.append(commit[:9])
    return found


def check_times(read: Callable[[], Sequence[str]], out: TextIO) -> int:
    """It needs no list, so it never passes for want of one."""
    try:
        wrong = read()
    except GuardError as trouble:
        print(f"repo-guard: ERROR: {trouble}", file=out)
        return BROKEN
    for commit in wrong:
        print(f"{commit}: its time isn't in UTC", file=out)
    if wrong:
        print(
            f"repo-guard: {len(wrong)} not in UTC. Don't push. This gives every commit "
            "that isn't pushed yet a new time, in UTC:\n"
            "    TZ=UTC git rebase --reset-author-date @{upstream}",
            file=out,
        )
    return FOUND if wrong else CLEAN


def find_path(
    given: Optional[str], env: Mapping[str, str], where: Path
) -> Optional[str]:
    if given is not None:
        return given
    if env.get(ENV):
        return env[ENV]
    ask = ["git", "config", "--get", GIT_KEY]
    done = subprocess.run(ask, cwd=where, capture_output=True)
    return os.fsdecode(done.stdout).strip() or None


def main(
    argv: Optional[Sequence[str]] = None,
    env: Mapping[str, str] = os.environ,
    where: Optional[Path] = None,
    out: Optional[TextIO] = None,
) -> int:
    parser = argparse.ArgumentParser(description="Find private words before a push.")
    parser.add_argument("--terms", metavar="PATH", help="the list of private terms")
    parser.add_argument("--strict", action="store_true", help="no list is a failure")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--outgoing", action="store_true", help="commits not yet pushed")
    what.add_argument("--history", action="store_true", help="every commit")
    what.add_argument("--staged", action="store_true", help="what's about to go in")
    what.add_argument("--all", action="store_true", help="the files on disk")
    what.add_argument("--message", metavar="FILE", help="a commit message")
    args = parser.parse_args(argv)
    here = where or Path.cwd()

    outgoing = ("HEAD", "--not", "--remotes")

    def read() -> Iterable[Text]:
        if args.message is not None:
            # Whole, comments too: git strips those only after the hook has run.
            return [Text("commit message", (here / args.message).read_bytes())]
        repo = Path(os.fsdecode(_git(here, "rev-parse", "--show-toplevel").strip()))
        if args.staged:
            return staged(repo)
        if args.all:
            return on_disk(repo)
        if args.history:
            return commits(repo, "--all")
        return commits(repo, *outgoing)

    say = out or sys.stdout
    code = run(find_path(args.terms, env, here), args.strict, read, say)
    if args.outgoing:
        # Not for --history: what's pushed stays as it is, and some of it isn't in UTC.
        code = max(code, check_times(lambda: not_in_utc(here, *outgoing), say))
    return code


if __name__ == "__main__":
    sys.exit(main())
