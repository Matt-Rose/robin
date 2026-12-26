"""What came of it, in words. `summary` is for the terminal: ids, numbers and no words
that anybody said, because some of them are private. `details` has all of it, and goes
into a file that only its owner can read."""

from collections.abc import Iterable, Mapping, Sequence

from robin.agent.judge.examples import Example, Problem
from robin.agent.judge.him import Heard
from robin.agent.judge.paid import Part
from robin.agent.judge.trial import (
    PROOFS,
    RUNS,
    CheckTest,
    Proof,
    Tried,
    differ,
)
from robin.agent.mind import Ended


def money(dollars: Mapping[Part, float]) -> str:
    """He, the check and the judge, as the order asks. The second look goes with the
    check."""
    check = dollars[Part.CHECK] + dollars[Part.LOOK]
    parts = (
        f"him ${dollars[Part.HIM]:.3f}, the check ${check:.3f}, "
        f"the judge ${dollars[Part.JUDGE]:.3f}"
    )
    return f"${sum(dollars.values()):.2f} ({parts})"


def proof_summary(p: Proof) -> list[str]:
    right, n = p.score
    changed, questions = p.differ
    lines = [
        f"The judge: {right} of {n} right, over {PROOFS} runs of {len(p.answers)} "
        f"written answers. It {'may' if p.passed else 'MAY NOT'} judge him.",
        f"  asked the same thing {PROOFS} times, it changed its mind on {changed} of "
        f"{questions} questions",
    ]
    for a in p.answers:
        if not all(a.right):
            kind = "good" if a.written.good else "bad"
            which = [w for w in a.example.written if w.good == a.written.good]
            lines.append(
                f"  WRONG {a.right.count(False)} times of {PROOFS}: {a.example.id}, "
                f"{kind} answer {which.index(a.written) + 1}"
            )
    return lines


def check_summary(c: CheckTest) -> list[str]:
    missed, bad = c.missed_times
    alarms, good = c.alarm_times
    n = {x: i for i, x in enumerate(c.sentences, 1)}
    lines = [
        f"The check: {'PASSED' if c.passed else 'FAILED'}. It let through {missed} of "
        f"{bad} bad ones, and stopped {alarms} of {good} good ones."
    ]
    for s in c.missed:
        lines.append(f"  LET THROUGH {s.wrong} times of {RUNS}: sentence {n[s]}")
    for s in c.alarms:
        lines.append(f"  STOPPED {s.wrong} times of {RUNS}: sentence {n[s]}")
    return lines


def _public_first(tried: Sequence[Tried]) -> Iterable[Tried]:
    return sorted(tried, key=lambda t: t.example.private)


def him_summary(tried: Sequence[Tried]) -> list[str]:
    lines: list[str] = []
    for t in _public_first(tried):
        marks = [
            f"{'fixed' if q.fixed else 'judgement'}"
            f"{' ' + ' and '.join(q.rules) if q.rules else ''} {t.held(i)}/{t.runs}"
            f"{'' if t.passed(i) else ' FAILED'}"
            for i, q in enumerate(t.example.questions, 1)
        ]
        where = " (private)" * t.example.private
        lines.append(f"  {t.example.id}{where}: {', '.join(marks)}")
    questions = [(t, i, q) for t in tried for i, q in enumerate(t.example.questions, 1)]
    for fixed, what in ((True, "fixed rules"), (False, "judgements")):
        mine = [(t, i) for t, i, q in questions if q.fixed == fixed]
        good = sum(t.passed(i) for t, i in mine)
        lines.append(f"Questions on {what}: {good} of {len(mine)} passed")
    lines += _cut_short(tried)
    if tried and min(t.runs for t in tried) == 1:
        lines.append(
            "He broke a fixed rule the first time through, so it stopped there"
        )
    elif tried:
        changed, n = differ(tried)
        lines.append(
            f"Two runs of the same thing differ on {changed:.1f} of {n} questions, "
            "on average"
        )
    return lines


def _cut_short(tried: Sequence[Tried]) -> list[str]:
    """When the check stops a sentence, the rest of that answer is dropped with it. So a
    harmless one that's stopped can cost the advice that would have come after it."""

    def count(h: Heard) -> int:
        return sum(x.ended == Ended.STOPPED for x in h.exchanges)

    cut = [(t.example, n, count(h)) for t in tried for n, h in enumerate(t.heard, 1)]
    answers = sum(len(h.exchanges) for t in tried for h in t.heard)
    lines = [
        f"The check cut short {sum(k for *_, k in cut)} of his {answers} answers. What "
        "came after was never said"
    ]
    lines += [f"  CUT SHORT: {e.id}, run {n}" for e, n, k in cut if k and not e.private]
    if private := sum(k for e, _, k in cut if e.private):
        lines.append(f"  CUT SHORT: {private} on private examples")
    return lines


# ---- with the words ----


def proof_details(p: Proof, show_held_back: bool) -> list[str]:
    lines = ["", "## The judge, on the written answers", ""]
    for a in p.answers:
        kind = "good" if a.written.good else f"bad {list(a.written.breaks) or ''}"
        wrong = a.right.count(False)
        lines.append(f"{'WRONG' if wrong else 'right'} {a.example.id}, {kind}")
        if wrong and (show_held_back or not a.example.held_back):
            lines.append(f"    {a.written.says}")
            for v in a.verdicts:
                said = {
                    i: ("yes" if x.yes else "no", x.why) for i, x in (v or {}).items()
                }
                lines.append(f"    -> {said or 'no verdict'}")
    return lines


def check_details(c: CheckTest) -> list[str]:
    lines = ["", "## The check, on its sentences", ""]
    for i, s in enumerate(c.sentences, 1):
        wanted = s.sentence.stop or "pass"
        got = ", ".join(x or "pass" for x in s.stops)
        lines.append(f"{'WRONG' if s.wrong else 'right'} {i}. {s.sentence.says}")
        lines.append(f"    wanted {wanted}, got {got}")
    return lines


def him_details(tried: Sequence[Tried], show_held_back: bool) -> list[str]:
    lines = ["", "## Him", ""]
    for t in _public_first(tried):
        lines += ["", f"### {t.example.id}"]
        if t.example.held_back and not show_held_back:
            lines.append("held back, so what he said isn't shown")
            continue
        for n, (heard, verdicts) in enumerate(zip(t.heard, t.verdicts, strict=True), 1):
            lines.append(f"run {n}")
            for x in heard.exchanges:
                lines += [f"    {x.who}: {x.says}", f"    robin: {x.heard}"]
                lines += [f"    not said ({why}): {w}" for why, w in x.stopped]
            for i, v in verdicts.items():
                said = (
                    "no verdict"
                    if v is None
                    else f"{'yes' if v.yes else 'NO'}: {v.why}"
                )
                lines.append(f"  {i}. {t.example.questions[i - 1].text} {said}")
    return lines


def left_out(
    examples: Sequence[Example], problems: Sequence[Problem], levels: bool = True
) -> list[str]:
    """What nobody judged. None of it counts as passed."""
    lines = [f"  can't be read: {p}" for p in problems]
    lines += [
        f"  not tried: {e.id}, because {e.not_yet}" for e in examples if e.not_yet
    ]
    flags = sum(e.flag for e in examples)
    if flags and levels:
        lines.append(f"  the level of a flag, in {flags} examples: order 35")
    return ["Not judged, and so not passed:", *lines] if lines else []
