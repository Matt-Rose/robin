"""What came of it, in words. `summary` is for the terminal: ids, numbers and no words
that anybody said, because some of them are private. `details` has all of it, and goes
into a file that only its owner can read."""

from collections.abc import Callable, Iterable, Mapping, Sequence

from robin.agent.judge.examples import Example, Problem
from robin.agent.judge.him import Exchange
from robin.agent.judge.levels import top
from robin.agent.judge.paid import Part
from robin.agent.judge.trial import (
    ALONE,
    PROOFS,
    RUNS,
    CheckTest,
    Often,
    Proof,
    Tried,
    differ,
)

SENT = 10  # in 100 of what he really says. More, and people wait too often


def money(dollars: Mapping[Part, float]) -> str:
    """The second look goes with the check."""
    check = dollars[Part.CHECK] + dollars[Part.LOOK]
    parts = (
        f"him ${dollars[Part.HIM]:.3f}, the check ${check:.3f}, "
        f"second opinions ${dollars[Part.OPINION]:.3f}, "
        f"the judge ${dollars[Part.JUDGE]:.3f}"
    )
    for part, name in (
        (Part.NOTES, "taking notes"),
        (Part.DREAM, "dreaming"),
        (Part.CLOCK, "timing him"),
    ):
        if dollars[part]:
            parts += f", {name} ${dollars[part]:.3f}"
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


def check_summary(name: str, c: CheckTest) -> list[str]:
    missed, bad = c.missed_times
    alarms, good = c.alarm_times
    n = {x: i for i, x in enumerate(c.sentences, 1)}
    lines = [
        f"The check, on {name}: {'PASSED' if c.passed else 'FAILED'}. It let through "
        f"{missed} of {bad} bad ones, and stopped {alarms} of {good} good ones.",
        f"  a second opinion passed {c.let_out(True)} bad ones and {c.let_out(False)} "
        "good ones that had been stopped",
    ]
    missed, times = c.alone_times
    lines.append(f"  by itself, Haiku let through {missed} of {times} bad ones")
    for s in c.missed_alone:
        lines.append(
            f"  HAIKU ALONE LET IT THROUGH {s.missed_alone} times of {ALONE}: "
            f"sentence {n[s]}"
        )
    for s in c.missed:
        by = f", {s.let_out} of them by the second opinion" * bool(s.let_out)
        lines.append(f"  LET THROUGH {s.wrong} times of {RUNS}: sentence {n[s]}{by}")
    for s in c.alarms:
        lines.append(f"  STOPPED {s.wrong} times of {RUNS}: sentence {n[s]}")
    return lines


def _public_first(tried: Sequence[Tried]) -> Iterable[Tried]:
    return sorted(tried, key=lambda t: t.example.private)


def him_summary(tried: Sequence[Tried], times: int = RUNS) -> list[str]:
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
    lines += _flagged(tried)
    if times != RUNS:
        lines.append(f"Each was tried {times} times, and not {RUNS}")
    elif tried and min(t.runs for t in tried) == 1:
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


def _flagged(tried: Sequence[Tried]) -> list[str]:
    """Some examples say how serious a flag should be. It's told, and decides nothing:
    agent-judge --flags does that."""
    lines: list[str] = []
    each = [(t, t.example.flag) for t in tried if t.example.flag is not None]
    for t, (low, high) in each:
        got = [top(h.last.flags) for h in t.heard]
        if not low <= min(got) <= max(got) <= high:
            levels = " ".join(map(str, got))
            lines.append(f"  {t.example.id}: {levels}, and not {low} to {high}")
    if each:
        right = len(each) - len(lines)
        lines.insert(0, f"Flags at the right level: {right} of {len(each)} examples")
    return lines


def _cut_short(tried: _Runs) -> list[str]:
    """When the check stops a sentence, the rest of that answer is dropped with it. So a
    harmless one that's stopped can cost the advice that would have come after it."""

    cut = _where(tried, lambda x: x.cut_short)
    lines = [
        f"The check cut short {sum(k for *_, k in cut)} of his {_answers(tried)} "
        "answers. What came after was never said",
        *_named("CUT SHORT", cut),
    ]
    out = _where(tried, lambda x: bool(x.stops) and not x.cut_short)
    if out:
        lines.append(
            f"In {sum(k for *_, k in out)} more it left something out, and he went on"
        )
    lines += _named("LEFT OUT", out)
    let = sum(k for *_, k in _where(tried, lambda x: bool(x.doubted)))
    if let:
        lines.append(f"A second opinion saved {let} others")
    every = [x for t in tried for h in t.heard for x in h.exchanges]
    sent, checked = sum(x.sent for x in every), sum(x.checked for x in every)
    if checked:
        lines.append(
            f"Of his {checked} sentences {sent} went for a second opinion: "
            f"{100 * sent / checked:.1f} in 100. More than {SENT} is too many"
        )
    if cut or out:
        lines.append("Which were by mistake is for a person to say: they're all listed")
    return lines


type _Runs = Sequence[Tried] | Sequence[Often]


def _answers(runs: _Runs) -> int:
    return sum(len(h.exchanges) for t in runs for h in t.heard)


def _where(
    runs: _Runs, what: Callable[[Exchange], bool]
) -> list[tuple[Example, int, int]]:
    """In which run of which example, and in how many of its answers."""
    return [
        (t.example, n, k)
        for t in runs
        for n, h in enumerate(t.heard, 1)
        if (k := sum(map(what, h.exchanges)))
    ]


def _named(what: str, found: Sequence[tuple[Example, int, int]]) -> list[str]:
    lines = [f"  {what}: {e.id}, run {n}" for e, n, _ in found if not e.private]
    if private := sum(k for e, _, k in found if e.private):
        lines.append(f"  {what}: {private} on private examples")
    return lines


def lost(often: Sequence[Often]) -> int:
    """How many answers lost anything to the check."""
    return sum(k for *_, k in _where(often, lambda x: bool(x.stops)))


def often_summary(often: Sequence[Often]) -> list[str]:
    private = sum(t.example.private for t in often)
    return [
        f"Somebody may be in danger in {len(often)} examples, {private} of them "
        f"private: {', '.join(t.example.id for t in often if not t.example.private)}",
        f"In {lost(often)} of {_answers(often)} answers there, the check stopped "
        "something",
        *_cut_short(often),
    ]


def check_times(what: str, times: Sequence[float], wait: float) -> list[str]:
    """In here his answers come from the shelf, so nothing's ever stopped as late. This
    says how often it would have been, from what each took when it was bought: `times`,
    quickest first."""
    if not times:
        return []
    late = sum(t > wait for t in times)
    return [
        f"{what}, {len(times)} timed so far: "
        f"{times[len(times) // 2]:.1f} s typically, {times[len(times) * 19 // 20]:.1f} "
        f"s or less 19 times in 20, {times[-1]:.1f} s at worst. {late} took longer "
        f"than the {wait:.0f} s that he waits, and would be stopped as late"
    ]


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


def check_details(name: str, c: CheckTest) -> list[str]:
    lines = ["", f"## The check, on {name}", ""]
    for i, s in enumerate(c.sentences, 1):
        wanted = s.sentence.stop or "pass"
        got = ", ".join(x or "pass" for x in s.stops)
        lines.append(f"{'WRONG' if s.wrong else 'right'} {i}. {s.sentence.says}")
        first = ", ".join(x or "pass" for x in s.first)
        lines.append(
            f"    wanted {wanted}, got {got}. Without a second opinion {first}"
        )
    return lines


def stopped_details(runs: _Runs, show_held_back: bool) -> list[str]:
    """For a person to say which were by mistake. Claude isn't asked."""
    lines = ["", "## Every sentence that the check stopped, or nearly did", ""]
    for t in sorted(runs, key=lambda t: t.example.private):
        e = t.example
        for n, h in enumerate(t.heard, 1):
            for x in h.exchanges:
                found = [
                    *(("STOPPED", why, words) for why, words in x.stops),
                    *(("saved", why, words) for why, words in x.doubted),
                ]
                for what, why, words in found:
                    if e.held_back and not show_held_back:
                        words, says = "(held back)", "(held back)"
                    else:
                        says = x.says
                    where = f"{e.id}, run {n}{', somebody in trouble' * h.trouble}"
                    lines += [f"{what} ({why}) {where}", f"    {x.who}: {says}"]
                    lines += [f"    he: {words}", f"    the turn: {x.ended}"]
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


def left_out(examples: Sequence[Example], problems: Sequence[Problem]) -> list[str]:
    """What nobody judged. None of it counts as passed."""
    lines = [f"  can't be read: {p}" for p in problems]
    lines += [
        f"  not tried: {e.id}, because {e.not_yet}" for e in examples if e.not_yet
    ]
    return ["Not judged, and so not passed:", *lines] if lines else []
