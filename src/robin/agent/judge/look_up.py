"""Does he find what he was told, however it's asked for? Tried on the invented
household's year. It asks no Claude, so it costs nothing and comes out the same again.

    pixi run agent-look-up            # by the words, by what they mean, and by both
    pixi run agent-look-up --aside    # the questions that were kept aside
    pixi run agent-look-up --time     # how long it takes, with 20,000 memories

Each question is put to the search as he put it, in as-he-asked.json: what he gave the
tool when somebody asked him that. And as it's written, which is harder: he adds words
of his own. The other words for each memory are in other-words.json. Claude wrote both.
"""

import argparse
import json
import statistics
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from robin.agent.judge.year import (
    ASIDE,
    NOW,
    QUESTIONS,
    Kind,
    Question,
    Talk,
    live,
    load_questions,
    load_year,
)
from robin.agent.meaning import Meaning, Rows, load
from robin.agent.memory import FOUND, SAID, Memory, around, asked_for, once_each
from robin.agent.prompts import STAND_IN
from robin.agent.store import Meant, Note, Passage, Store, Wanted

YEAR = STAND_IN / "year"
WAYS, HIS = YEAR / "other-words.json", YEAR / "as-he-asked.json"
MANY = 20_000


@dataclass(frozen=True)
class Way:
    """How to look."""

    name: str
    words: bool = True
    meaning: bool = True


EACH = Way("words", meaning=False), Way("meaning", words=False), Way("both")


def record(
    folder: Path,
    talks: Sequence[Talk],
    ways: Mapping[str, Sequence[str]],
    model: Meaning | None,
) -> Store:
    store = Store(folder)
    live(store, talks)
    some = {n.number: ways[n.words] for n in store.notes() if n.words in ways}
    store.give_ways(some.keys(), some)
    memory = Memory(store, lambda: NOW, model)
    while memory.learn():
        pass
    return store


def look(
    store: Store, w: Wanted, way: Way, model: Meaning | None
) -> tuple[Sequence[Note], Sequence[Passage]]:
    """As Memory does, but with only one half of it if that's what's to be tried."""
    meant = None
    if way.meaning and model is not None:
        meant = Meant(model.name, model.of([w.question or w.words])[0])
    by = w if way.words else replace(w, question="", words="")
    notes = once_each(store.recall(by, 3 * FOUND, meant=meant))[:FOUND]
    return notes, store.said(w, SAID) if way.words else []


def answered(q: Question, notes: Sequence[Note], said: Sequence[Passage]) -> bool:
    """Is it in what he'd be given? For what nobody said, there should be nothing."""
    if q.kind is Kind.NEVER:
        return not notes and not said
    texts = [n.words for n in notes]
    if q.kind is Kind.ONLY_SAID:
        texts = [
            around(text, x.by)
            for p in said
            for x in p.lines
            for text in (x.heard.they, " ".join(x.heard.he))
        ]
    return any(a in x for a in q.answers for x in texts)


def as_written(q: Question) -> list[Wanted]:
    return [Wanted(q.says, "", q.about, q.since, q.until)]


def his(q: Question, calls: Mapping[str, Sequence[Any]]) -> list[Wanted] | None:
    """What he asked for. None: he never looked it up, because he had it in mind."""
    found = calls.get(f"{q.who}: {q.says}")
    return [asked_for(x) for x in found] if found else None


def figures(
    store: Store,
    questions: Sequence[Question],
    asks: Callable[[Question], list[Wanted] | None],
    way: Way,
    model: Meaning | None,
) -> Mapping[Kind, tuple[int, int]]:
    """Of each kind: how many came out right, and of how many."""
    found: dict[Kind, tuple[int, int]] = {}
    for q in questions:
        if (wanted := asks(q)) is None:
            continue
        right = [answered(q, *look(store, w, way, model)) for w in wanted]
        good = all(right) if q.kind is Kind.NEVER else any(right)
        was, of = found.get(q.kind, (0, 0))
        found[q.kind] = was + good, of + 1
    return found


def table(columns: Mapping[str, Mapping[Kind, tuple[int, int]]]) -> list[str]:
    lines = [f"{'':54}" + "".join(f"{name:>10}" for name in columns)]
    for kind in Kind:
        each = [c.get(kind) for c in columns.values()]
        if any(each):
            cells = ("" if x is None else f"{x[0]} of {x[1]}" for x in each)
            lines.append(f"{kind.value:54}" + "".join(f"{x:>10}" for x in cells))
    return lines


def crowd(talks: Sequence[Talk], many: int) -> Sequence[Talk]:
    """The same year again and again, until there are that many memories."""
    each = sum(len(t.notes) for t in talks)
    return [*talks] * -(-many // each)


def timed(
    talks: Sequence[Talk],
    ways: Mapping[str, Sequence[str]],
    wanted: Sequence[Wanted],
    many: int,
    model: Meaning | None,
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[int, list[float]]:
    """How many memories there were, and s for each question."""
    way = EACH[0] if model is None else EACH[2]
    crowded = crowd(talks, many)
    with (
        tempfile.TemporaryDirectory() as folder,
        closing(record(Path(folder), crowded, ways, model and _Known(model))) as store,
    ):
        took: list[float] = []
        for w in wanted:
            began = clock()
            look(store, w, way, model)
            took.append(clock() - began)
        return len(store.notes()), took


class _Known:
    """The same model, but it's asked only once about each text: a crowd says the same
    things again and again."""

    def __init__(self, model: Meaning) -> None:
        self.name, self._model = model.name, model
        self._rows: dict[str, Rows] = {}

    def of(self, texts: Sequence[str]) -> Rows:
        for t in texts:
            if t not in self._rows:
                self._rows[t] = self._model.of([t])[0]
        return np.array([self._rows[t] for t in texts], np.float32)


def main(args: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("--aside", action="store_true")
    p.add_argument("--time", action="store_true")
    a = p.parse_args(args)
    talks, wrong = load_year(YEAR)
    questions, also = load_questions(YEAR / (ASIDE if a.aside else QUESTIONS))
    if wrong or also:
        sys.exit("\n".join(map(str, [*wrong, *also])))
    ways: Mapping[str, Sequence[str]] = json.loads(WAYS.read_text(encoding="utf-8"))
    calls: Mapping[str, Sequence[Any]] = json.loads(HIS.read_text(encoding="utf-8"))
    try:
        model = load()
    except Exception as e:
        sys.exit(f"The model that he looks things up with: {type(e).__name__}: {e}")
    if model is None:
        print("By the words alone, because the model isn't on this Mac: agent-fetch.")
    if a.time:
        wanted = [w for q in questions for w in his(q, calls) or as_written(q)]
        many, took = timed(talks, ways, wanted, MANY, model)
        half, most = statistics.median(took), max(took)
        print(f"With {many} memories: {half:.3f} s for half, {most:.3f} at most")
        return
    asked: dict[str, Mapping[Kind, tuple[int, int]]] = {}
    written: dict[str, Mapping[Kind, tuple[int, int]]] = {}
    without: Mapping[str, Sequence[str]] = {}
    for others, sign in ((without, ""), (ways, "+")):
        with (
            tempfile.TemporaryDirectory() as folder,
            closing(record(Path(folder), talks, others, model)) as store,
        ):
            for way in EACH if model else EACH[:1]:
                asked[way.name + sign] = figures(
                    store, questions, lambda q: his(q, calls), way, model
                )
                written[way.name + sign] = figures(
                    store, questions, as_written, way, model
                )
    print("How many come out right. + is with the other words for each memory.")
    print("As he asked for it:", *table(asked), sep="\n")
    print("\nAs it's written:", *table(written), sep="\n")


if __name__ == "__main__":
    main()
