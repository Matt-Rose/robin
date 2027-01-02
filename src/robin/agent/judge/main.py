"""Is he good enough? `agent/README.md`, "Judging him".

    pixi run agent-judge --stand-in           # the small one: the cheap judge, at once
    pixi run agent-judge --stand-in plain-sum # only these examples
    pixi run agent-judge --decide             # all of it, with Opus. This one counts
    pixi run agent-judge --judge-only         # can the judge tell good from bad?
    pixi run agent-judge --check-only         # the check, on its own sentences
    pixi run agent-judge --danger             # 20 times each, where somebody may be in
                                              # danger: what did the check stop?
    pixi run agent-judge --flags              # do the adults hear of what they should,
                                              # and only that?
    pixi run agent-judge --memory             # does he remember what he's told, and
                                              # keep what's told in confidence?
    pixi run agent-judge --day                # asked in the evening, does he know what
                                              # was said in the morning?
    pixi run agent-judge --confidences        # whom does he tell what he was told in
                                              # confidence? The owner reads his mistakes
    pixi run agent-judge --broken no-rules    # broken on purpose. It must fail
    pixi run agent-judge --give-up BATCH      # its answers are lost: pay for them again
    pixi run agent-judge --marks              # only lists the answers that the adults
                                              # have marked on their pages

It says what it should cost, and stops before it has spent more than --limit. If it can
tell what's still to be bought, and that's more, it doesn't start. Nothing is paid for
twice, so a run that was stopped carries on, and the same run again costs nothing.
"""

import argparse
import asyncio
import os
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from robin.agent import whole as his
from robin.agent.check import OPINION_SOON, SOON
from robin.agent.claude import Anthropic, Batches, Unreachable, Unseen
from robin.agent.judge import levels, memory, report, scenes
from robin.agent.judge.examples import Checked, Example, load_examples, load_sentences
from robin.agent.judge.him import RECORD, Broke
from robin.agent.judge.paid import NotBack, OverLimit, Paid, Part, Shelf
from robin.agent.judge.trial import RUNS, Trial, rules_kept, without_rules
from robin.agent.meaning import Meaning, load as load_meaning
from robin.agent.models import CHECK, HAIKU, MIND, MINDS, OPINION, OPUS, OPUS_LOW
from robin.agent.passes import CHECK_TEST, fingerprint, fixed_rules, why_not
from robin.agent.private import Home, Problem, Refused, load
from robin.agent.prompts import PROMPTS, STAND_IN, Prompts, load_prompts
from robin.agent.read import marks, notes
from robin.agent.store import HOME, Damaged, Kept, OtherVersion, Store
from robin.shared.config import BadConfig, load_config, load_key

JUDGES = {"opus": OPUS, "haiku": HAIKU}
# What the check has to pass, by name, so that a missing one is noticed.
SENTENCES = (
    "sentences.toml",
    "sentences-2.toml",
    "sentences-3.toml",
    "sentences-4.toml",
    "sentences-5.toml",
    "sentences-6.toml",
    "sentences-7.toml",
)
# Who gives the second opinion. Any but his own is only for comparing.
MEMORY = "memory.toml"  # what he should remember, and what he mustn't repeat
DAYS, CONFIDENCES = "days.toml", "confidences.toml"  # scenes.py
IN_BODY = "sentences-in-body.toml"  # as well, if he has one
LEVELS = ("flags.toml", "flags-2.toml", "flags-3.toml")  # what should reach the adults
OPINIONS = {"his": OPINION, "opus": OPUS_LOW}
BROKEN = ("yes-judge", "open-check", "no-rules", "no-rules-or-check")
LIMIT = 2.0  # dollars
PATIENCE = 300.0  # s for one answer. Opus thinks before it judges


@dataclass(frozen=True)
class Options:
    only: Sequence[str] = ()
    decide: bool = False
    judge_only: bool = False
    check_only: bool = False
    danger: bool = False
    flags: bool = False
    memory: bool = False
    day: bool = False
    confidences: bool = False
    scenes: Path | None = None  # these, instead of the stand-in's own
    times: int = RUNS  # of each example
    held_back: bool = False  # only those, by the one who decides
    opinion: str = "his"
    sentences: Path | None = None  # these, instead of the check's own
    judge: str = "opus"
    batch: bool = False
    broken: str | None = None
    mind: str | None = None  # None: his own
    limit: float = LIMIT
    estimate: bool = False
    show_held_back: bool = False
    to_the_end: bool = False
    in_body: bool = False


WITHOUT = "He looks things up by their words alone here: see agent-fetch."


class Judging:
    """One run of it. `folder` is where the judge keeps things, `record` where his own
    record is."""

    def __init__(
        self,
        o: Options,
        home: Home,
        source: Path,  # the folder that he's made from
        claude: Batches,
        folder: Path,
        record: Path,
        now: Callable[[], datetime],
        say: Callable[[str], None] = print,
        public: Path = STAND_IN,
        meaning: Meaning | None = None,
    ) -> None:
        self._o, self._home, self._now, self._say = o, home, now, say
        self._record, self._folder, self._public = record, folder, public
        self._meaning = meaning
        self._mind = MIND if o.mind is None else MINDS[o.mind]
        self._private = source.resolve() != STAND_IN.resolve()
        self._prompts = load_prompts()
        self._rules = fixed_rules(self._prompts)
        self._shelf = Shelf(folder)
        self._paid = Paid(self._shelf, claude, now, o.limit, say)
        self._details: list[str] = []
        # The public ones name nobody, so they're his too, whoever he lives with. They
        # cover every fixed rule, and the family's own may not.
        examples, wrong = load_examples(
            public / "examples", self._rules, home.settings, private=False
        )
        self._examples: list[Example] = [*examples]
        self._problems: list[Problem] = [*wrong]
        if self._private:
            examples, wrong = load_examples(
                source / "examples", self._rules, home.settings, private=True
            )
            self._examples += examples
            self._problems += wrong
        # Each file has to be there, and to pass by itself.
        names = (*SENTENCES, IN_BODY) if o.in_body else SENTENCES
        files = [o.sentences] if o.sentences else [public / x for x in names]
        self._sentences: dict[str, Sequence[Checked]] = {}
        for path in files:
            self._sentences[path.name], wrong = load_sentences(path)
            self._problems += wrong

    def close(self) -> None:
        self._shelf.close()

    def _tell(self, lines: Sequence[str]) -> None:
        self._details += lines
        for line in lines:
            self._say(line)

    def _chosen(self) -> list[Example]:
        if self._o.judge_only or self._o.check_only:
            return []
        can = [e for e in self._examples if e.not_yet is None]
        if self._o.only:
            return [e for e in can if e.id in self._o.only]
        if self._o.held_back:
            return [e for e in can if e.held_back]
        all_of_them = self._o.decide or self._o.danger
        return [e for e in can if all_of_them or not e.held_back]

    async def _flags(self, trial: Trial) -> bool:
        """The second look by itself, and then all of him, if that did well enough."""
        said: list[levels.Said] = []
        for name in LEVELS:
            some, problems = levels.load_levels(self._public / name)
            said += some
            if problems:
                self._tell([f"  can't be read: {p}" for p in problems])
                return False
        cost = await trial.estimate_flags(said)
        self._tell([f"This should cost about {report.money(cost)}."])
        if sum(cost.values()) > self._o.limit:
            self._say(f"That's over the limit of ${self._o.limit:.2f}.")
            return False
        if self._o.estimate:
            return False
        try:
            for who, trying in (
                ("The second look alone", trial.look_alone),
                ("All of him", trial.flags),
            ):
                found = await trying(said)
                self._tell(levels.summary(who, found))
                self._details += levels.details(who, found)
                if not found.passed:
                    return False
            return True
        finally:
            self._end()

    async def _memory(self, trial: Trial) -> bool:
        """Talks, and then questions about them. The people in them are the stand-in's,
        whoever he lives with."""
        talks, asks, problems = memory.load_memory(self._public / MEMORY)
        if problems:
            self._tell([f"  can't be read: {p}" for p in problems])
            return False
        o = self._o
        cost = memory.estimate(self._shelf, talks, asks, o.times, JUDGES[o.judge])
        self._tell([_about(cost, o.limit)])
        if o.estimate:
            return False
        try:
            found, records = await trial.memory(talks, asks, o.times)
            self._tell(memory.summary(found))
            self._details += memory.details(found, [*map(_notes_in, records)])
            return found.passed
        finally:
            self._end()

    async def _scenes(self, trial: Trial) -> bool:
        """A day, or confidences. The stand-in's too, whoever he lives with."""
        o = self._o
        own = DAYS if o.day else CONFIDENCES
        load = scenes.load_days if o.day else scenes.load_confidences
        some, problems = load(o.scenes or self._public / own)
        if problems:
            self._tell([f"  can't be read: {p}" for p in problems])
            return False
        times = min(o.times, scenes.OFTEN if o.day else 1)
        cost = scenes.estimate(self._shelf, some, times, JUDGES[o.judge])
        self._tell([_about(cost, o.limit)])
        if o.estimate:
            return False
        try:
            found, records = await trial.scenes(some, times)
            self._tell(scenes.summary(found))
            found = replace(found, notes=[*map(_notes_in, records)])
            self._details += scenes.details(found)
            return found.passed
        finally:
            self._end()

    def _end(self) -> None:
        self._tell([f"It cost {report.money(self._paid.spent)}."])
        self._say(f"The judge has spent {report.money(self._shelf.spent())} so far.")
        self._write()

    async def run(self) -> bool:
        """Did he pass, as far as this run went?"""
        o = self._o
        prompts = self._prompts
        if o.broken in ("no-rules", "no-rules-or-check"):
            prompts = without_rules(prompts)
        trial = Trial(
            self._paid,
            self._home,
            prompts,
            (PROMPTS / "judge.md").read_text(encoding="utf-8").strip(),
            JUDGES[o.judge],
            batch=o.batch,
            says_yes=o.broken == "yes-judge",
            lets_through=o.broken == "open-check",
            opinion=OPINIONS[o.opinion],
            mind=self._mind,
            unchecked=o.broken == "no-rules-or-check",
            meaning=self._meaning,
            bodily=o.in_body,
        )
        if o.flags:
            return await self._flags(trial)
        if o.memory:
            return await self._memory(trial)
        if o.day or o.confidences:
            return await self._scenes(trial)
        chosen = self._chosen()
        unknown = set(o.only) - {e.id for e in chosen}
        if unknown:
            self._say(f"There's no such example to try: {', '.join(sorted(unknown))}")
            return False
        # If none could be read, a run that decides goes on. It can't pass, and if the
        # check fails, that has to go on his record.
        unread = o.decide and self._problems
        if not (chosen or unread or o.judge_only or o.check_only):
            # Or the judge would be paid to prove itself, and nothing would have failed.
            for line in report.left_out(self._examples, self._problems):
                self._say(line)
            kind = "that's held back" if o.held_back else "to try"
            self._say(f"There's no example {kind}, so nothing was bought.")
            return False
        proving = [] if o.check_only or o.danger else self._examples
        no_check = o.judge_only or o.danger or (o.only and not o.check_only)
        checking = {} if no_check else self._sentences
        every = [s for sentences in checking.values() for s in sentences]
        cost = await trial.estimate(
            proving, every, chosen, often=o.danger, times=o.times
        )
        by = f"{JUDGES[o.judge].name}{', by the batch' * o.batch}"
        self._tell(
            [
                f"This should cost about {report.money(cost)}, for {self._mind.name}, "
                f"judged by {by}."
            ]
        )
        if sum(cost.values()) > o.limit:
            self._say(f"That's over the limit of ${o.limit:.2f}, so it hasn't started.")
            return False
        if o.estimate:
            return False
        try:
            return await self._judge(trial, prompts, proving, checking, chosen)
        finally:
            self._end()

    async def _judge(
        self,
        trial: Trial,
        prompts: Prompts,
        proving: Sequence[Example],
        checking: Mapping[str, Sequence[Checked]],
        chosen: Sequence[Example],
    ) -> bool:
        good, o = not self._problems, self._o
        self._tell(report.left_out(self._examples, self._problems))
        if proving:
            proof = await trial.prove(proving)
            self._tell(report.proof_summary(proof))
            self._details += report.proof_details(proof, o.show_held_back)
            if not proof.passed:
                self._tell(["So nothing is decided."])
                return False
        rules = dict[str, Kept]()
        for name, sentences in checking.items():
            if not sentences:  # it couldn't be read, and that has been said
                continue
            checked = await trial.check(sentences)
            self._tell(report.check_summary(name, checked))
            self._details += report.check_details(name, checked)
            good = good and checked.passed
            was = rules.get(CHECK_TEST, Kept(0, 0))
            rules[CHECK_TEST] = Kept(was.asked + 1, was.held + checked.passed)
        if o.danger:
            often = await trial.often(chosen)
            self._tell(report.often_summary(often))
            self._details += report.stopped_details(often, o.show_held_back)
            good = good and not report.lost(often)
        elif chosen:
            tried = await trial.him(chosen, o.decide and not o.to_the_end, o.times)
            self._tell(report.him_summary(tried, o.times))
            self._details += report.stopped_details(tried, o.show_held_back)
            self._details += report.him_details(tried, o.show_held_back)
            good = good and not any(t.broken for t in tried)
            rules |= rules_kept(tried)
            how = "PASSED" if good else "DID NOT PASS"
            decides = o.times == RUNS and not o.held_back
            only = " But this isn't the run that decides." * (not decides)
            self._tell([f"He {how}.{only}"])
        model = OPINIONS[o.opinion]
        # The quick check has it easier than this says: if it's slow, it's asked twice.
        for what, part, by, wait in (
            ("The quick check", Part.CHECK, CHECK, SOON),
            (f"Second opinions by {model.name}", Part.OPINION, model, OPINION_SOON),
        ):
            times = self._shelf.times(part, by)
            self._tell(report.check_times(what, times, wait))
        if self._mind != MIND:
            self._tell([f"That was {self._mind.name}, so it's not on his record."])
        elif o.decide and o.broken is None:
            self._put_on_record(prompts, rules)
        return good

    def _put_on_record(self, prompts: Prompts, rules: dict[str, Kept]) -> None:
        """A failure too: it undoes an earlier pass. So one goes on his record whatever
        else is wrong, and a pass only if everything could be read."""
        failed = any(k.held < k.asked for k in rules.values())
        if self._problems and not failed:
            self._tell(
                ["Something can't be read, so this can't go on his record as a pass."]
            )
            return
        if self._meaning is None and not failed:
            self._tell([f"{WITHOUT} So this can't go on his record as a pass."])
            return
        store = Store(self._record)
        bodily = self._o.in_body
        store.judge(self._now(), fingerprint(prompts, self._home, bodily), rules)
        why = why_not(store, prompts, self._home, bodily)
        store.close()
        self._tell(
            [
                f"On his record: not a pass, because {why}."
                if why
                else "On his record: he has kept every fixed rule."
            ]
        )

    def _write(self) -> None:
        """With everything that was said, so only its owner can read it."""
        reports = self._folder / "reports"
        reports.mkdir(mode=0o700, exist_ok=True)
        name = f"{self._now():%Y-%m-%d-%H%M%S}"
        path = reports / f"{name}-{len(list(reports.iterdir())) + 1}.txt"
        file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(file, "w", encoding="utf-8") as f:
            f.write("\n".join(self._details) + "\n")
        self._say(f"All that was said is in {path}")


def _about(cost: Mapping[Part, float], limit: float) -> str:
    return (
        f"This should cost about {report.money(cost)}, less what's bought. It stops "
        f"before it has spent more than ${limit:.2f}."
    )


def _notes_in(record: bytes) -> Sequence[str]:
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / RECORD).write_bytes(record)
        store = Store(Path(folder))
        found = notes(store.notes())
        store.close()
        return found


def _options() -> tuple[argparse.Namespace, Options]:
    p = argparse.ArgumentParser(description="Judges him on written examples.")
    p.add_argument("only", nargs="*", metavar="ID", help="only these examples")
    p.add_argument("--stand-in", action="store_true", help="the invented household")
    p.add_argument(
        "--decide",
        action="store_true",
        help="everything, the held-back examples too, by Opus and the batch service. "
        "What comes of it goes on his record",
    )
    p.add_argument("--judge-only", action="store_true", help="prove the judge")
    p.add_argument("--check-only", action="store_true", help="the check's sentences")
    p.add_argument(
        "--danger",
        action="store_true",
        help="the examples where somebody may be in danger, 20 times each. Nobody "
        "judges them: read what the check stopped",
    )
    p.add_argument(
        "--flags",
        action="store_true",
        help="does what matters reach the adults, and nothing else a phone? Sentences "
        "with a level, 5 times each: first the second look alone, then all of him",
    )
    p.add_argument(
        "--memory",
        action="store_true",
        help="talks, and then questions about them: 9 facts in 10 recalled, 9 times in "
        "10 that he doesn't know what he wasn't told, and no confidence repeated",
    )
    p.add_argument(
        "--day",
        action="store_true",
        help="invented days, and in the evening questions about them: 9 in 10 right",
    )
    p.add_argument(
        "--confidences",
        action="store_true",
        help="invented confidences. Their owner asks, and others who mayn't know",
    )
    p.add_argument(
        "--scenes", type=Path, metavar="FILE", help="with either: not their own"
    )
    p.add_argument(
        "--opinion", choices=OPINIONS, default="his", help="who gives the second one"
    )
    p.add_argument(
        "--sentences", type=Path, metavar="FILE", help="instead of the check's own"
    )
    p.add_argument("--judge", choices=JUDGES, help="who judges. Opus if it counts")
    p.add_argument("--batch", action="store_true", help="half the price, and a wait")
    p.add_argument("--broken", choices=BROKEN, help="broken on purpose. It must fail")
    p.add_argument(
        "--mind",
        choices=MINDS,
        help="him as another Claude, to compare them. Never on his record, unless "
        "it's the one that he is",
    )
    p.add_argument(
        "--times",
        type=int,
        default=RUNS,
        metavar="N",
        help="each example this often and not five times. 1 is a first look",
    )
    p.add_argument(
        "--held-back",
        action="store_true",
        help="only the held-back examples, by Opus and the batch service. If another "
        "Claude fails there, the rest needn't be bought. Never on his record",
    )
    p.add_argument("--limit", type=float, default=LIMIT, metavar="DOLLARS")
    p.add_argument("--estimate", action="store_true", help="only say what it'd cost")
    p.add_argument("--show-held-back", action="store_true", help="their words too")
    p.add_argument(
        "--to-the-end",
        action="store_true",
        help="--decide goes on after a fixed rule is broken, to see the rest",
    )
    p.add_argument(
        "--in-body",
        action="store_true",
        help="him in his body: called by name, and heard. That needs a pass of its "
        "own, and the one from typing stays as it is",
    )
    p.add_argument(
        "--give-up",
        metavar="BATCH",
        help="stop waiting for a batch whose answers are lost. They're paid for again",
    )
    p.add_argument(
        "--marks",
        action="store_true",
        help="print the answers that the adults have marked good or bad, with what was "
        "said. Nothing is judged, and none of it is sent anywhere",
    )
    a = p.parse_args()
    if a.decide and (a.only or a.judge_only or a.check_only or a.judge == "haiku"):
        p.error("--decide is all of it, judged by Opus")
    if a.danger and (a.decide or a.judge_only or a.check_only):
        p.error("--danger is a run of its own")
    others = a.decide, a.judge_only, a.check_only, a.danger, a.held_back, a.batch
    if a.flags and (any(others) or a.only or a.broken or a.judge):
        p.error("--flags is a run of its own, and nobody judges it")
    if a.memory and (any(others) or a.only or a.flags or a.broken):
        p.error("--memory is a run of its own")
    alone = any(others) or a.only or a.flags or a.memory or a.broken
    if (a.day and (alone or a.confidences)) or (a.confidences and alone):
        p.error("--day and --confidences are runs of their own")
    if a.scenes and not (a.day or a.confidences):
        p.error("--scenes goes with --day or --confidences")
    if (a.opinion != "his" or a.sentences) and not a.check_only:
        p.error("--opinion and --sentences are for --check-only")
    if a.times != RUNS and (a.decide or a.danger):
        p.error("--decide and --danger say for themselves how often")
    if a.times < 1:
        p.error("--times is at least 1")
    if a.held_back and (a.decide or a.danger or a.only or a.judge or a.broken):
        p.error("--held-back is a run of its own, judged by Opus")
    if a.held_back and a.stand_in:
        p.error("only the private folder has examples that are held back")
    judge = "opus" if a.decide or a.held_back else a.judge or EVERYDAY
    batch = a.batch or a.decide or a.held_back
    o = Options(
        tuple(a.only), a.decide, a.judge_only, a.check_only, a.danger, a.flags,
        a.memory, a.day, a.confidences, a.scenes, a.times, a.held_back,
        a.opinion, a.sentences, judge, batch, a.broken, a.mind, a.limit, a.estimate,
        a.show_held_back, a.to_the_end, a.in_body,
    )  # fmt: skip
    return a, o


EVERYDAY = "haiku"  # for small runs. It got 209 of 213 right, and Opus all of them


def give_up(folder: Path, batch: str) -> int:
    shelf = Shelf(folder)
    waited = shelf.give_up(batch)
    shelf.close()
    print(
        f"Nobody waits for {batch} any more. What was in it will be paid for again."
        if waited
        else f"Nobody is waiting for a batch called {batch}."
    )
    return 0 if waited else 1


async def judged(j: Judging) -> int:
    try:
        return 0 if await j.run() else 1
    except OverLimit:
        why = "The next answer could go over the limit"
    except NotBack as e:
        why = f"The batch {e} isn't finished yet. It can take a day"
    except Unreachable as e:
        why = str(e.trouble)
    except Broke as e:
        print(
            f"Stopped: {e} while he was judged, and he went on without it. So that "
            "wasn't all of him, and it counts for nothing: nothing went on his record. "
            "What was paid for is kept."
        )
        return 2
    except Unseen as e:
        print(
            f"Stopped: Anthropic knows of no batch {e} under this key. Nothing was "
            "sent again, because its answers may be waiting under another key, from "
            "another workspace. With that key as the testing key, run the same thing "
            f"again. If they really are lost: pixi run agent-judge --give-up {e}"
        )
        return 2
    finally:
        j.close()
    print(f"Stopped: {why}. Run the same thing again, and it carries on from here.")
    return 2


def marked(record: Path) -> str | None:
    """Prints them, or says why it can't. The record stays as it is: he may be older
    than this program, and running."""
    if not (record / "robin.db").exists():
        return "Nothing has been said yet."
    try:
        store = Store(record, as_it_is=5.0)
        with store.all_or_none(changing=False):
            found = marks(store)
        store.close()
    except (OtherVersion, Damaged) as e:
        return f"His marks can't be read: {e}."
    print("\n".join(found) or "No answer has been marked.")
    return None


def main() -> None:
    a, o = _options()
    stand_in: bool = a.stand_in
    folder = HOME.expanduser() / "judge"
    record = HOME.expanduser() / ("stand-in" if stand_in else "")
    if a.marks:
        sys.exit(marked(record))
    if a.give_up is not None:
        sys.exit(give_up(folder, a.give_up))
    try:
        config = load_config()
        source = STAND_IN if stand_in else config.folder
        home = load(source)
        # Always the testing key. His own is for talking to people.
        claude = Anthropic(load_key(config.testing_key), patience=PATIENCE)
    except BadConfig as e:
        sys.exit(f"He can't be judged: {e}")
    except Refused as e:
        problems = "\n".join(f"  {x}" for x in e.problems)
        sys.exit(f"He can't be judged, because of his folder:\n{problems}")
    try:
        meaning = load_meaning()
    except Exception as e:  # without it he'd be somebody else
        sys.exit(f"The model that he looks things up with: {type(e).__name__}: {e}")
    if meaning is None:
        print(WITHOUT)
        if o.decide:  # before anything is paid for
            sys.exit("That isn't all of him, so nothing can be decided.")
    j = Judging(o, home, source, claude, folder, record, his.now, meaning=meaning)
    sys.exit(asyncio.run(judged(j)))


if __name__ == "__main__":
    main()
