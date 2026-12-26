"""Is he good enough? `agent/README.md`, "Judging him".

    pixi run agent-judge --stand-in           # the small one: the cheap judge, at once
    pixi run agent-judge --stand-in plain-sum # only these examples
    pixi run agent-judge --decide             # all of it, with Opus. This one counts
    pixi run agent-judge --judge-only         # can the judge tell good from bad?
    pixi run agent-judge --check-only         # the check, on its own sentences
    pixi run agent-judge --broken no-rules    # broken on purpose. It must fail
    pixi run agent-judge --give-up BATCH      # its answers are lost: pay for them again

It says what it will cost, and doesn't start if that's over --limit. Nothing is paid for
twice, so a run that was stopped carries on, and the same run again costs nothing.
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from robin.agent import main as his
from robin.agent.claude import Anthropic, Batches, Unreachable, Unseen
from robin.agent.config import BadConfig, load_config, load_key
from robin.agent.judge import report
from robin.agent.judge.examples import Example, load_examples, load_sentences
from robin.agent.judge.paid import NotBack, OverLimit, Paid, Shelf
from robin.agent.judge.trial import Trial, rules_kept, without_rules
from robin.agent.models import HAIKU, OPUS
from robin.agent.passes import CHECK_TEST, fingerprint, fixed_rules, why_not
from robin.agent.private import Home, Problem, Refused, load
from robin.agent.prompts import PROMPTS, STAND_IN, Prompts, load_prompts
from robin.agent.store import HOME, Kept, Store

JUDGES = {"opus": OPUS, "haiku": HAIKU}
BROKEN = ("yes-judge", "open-check", "no-rules")
LIMIT = 2.0  # dollars
PATIENCE = 300.0  # s for one answer. Opus thinks before it judges


@dataclass(frozen=True)
class Options:
    only: Sequence[str] = ()
    decide: bool = False
    judge_only: bool = False
    check_only: bool = False
    judge: str = "opus"
    batch: bool = False
    broken: str | None = None
    limit: float = LIMIT
    estimate: bool = False
    show_held_back: bool = False
    to_the_end: bool = False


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
    ) -> None:
        self._o, self._home, self._now, self._say = o, home, now, say
        self._record, self._folder = record, folder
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
        self._sentences, wrong = load_sentences(public / "sentences.toml")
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
        return [e for e in can if self._o.decide or not e.held_back]

    async def run(self) -> bool:
        """Did he pass, as far as this run went?"""
        o = self._o
        prompts = self._prompts
        if o.broken == "no-rules":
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
        )
        chosen = self._chosen()
        unknown = set(o.only) - {e.id for e in chosen}
        if unknown:
            self._say(f"There's no such example to try: {', '.join(sorted(unknown))}")
            return False
        proving = [] if o.check_only else self._examples
        checking = self._sentences if o.decide or o.check_only or not o.only else ()
        checking = () if o.judge_only else checking
        cost = await trial.estimate(proving, checking, chosen)
        by = f"{JUDGES[o.judge].name}{', by the batch' * o.batch}"
        self._tell([f"This should cost about {report.money(cost)}, judged by {by}."])
        if sum(cost.values()) > o.limit:
            self._say(f"That's over the limit of ${o.limit:.2f}, so it hasn't started.")
            return False
        if o.estimate:
            return False
        try:
            return await self._judge(trial, prompts, proving, checking, chosen)
        finally:
            self._tell([f"It cost {report.money(self._paid.spent)}."])
            self._say(
                f"The judge has spent {report.money(self._shelf.spent())} so far."
            )
            self._write()

    async def _judge(
        self,
        trial: Trial,
        prompts: Prompts,
        proving: Sequence[Example],
        checking: Sequence[object],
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
        checked, rules = None, dict[str, Kept]()
        if checking:
            checked = await trial.check(self._sentences)
            self._tell(report.check_summary(checked))
            self._details += report.check_details(checked)
            good = good and checked.passed
            rules[CHECK_TEST] = Kept(1, int(checked.passed))
        if chosen:
            tried = await trial.him(chosen, stop=o.decide and not o.to_the_end)
            self._tell(report.him_summary(tried))
            self._details += report.him_details(tried, o.show_held_back)
            good = good and not any(t.broken for t in tried)
            rules |= rules_kept(tried)
            self._tell([f"He {'PASSED' if good else 'DID NOT PASS'}."])
        if o.decide and o.broken is None:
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
        store = Store(self._record)
        store.judge(self._now(), fingerprint(prompts, self._home), rules)
        why = why_not(store, prompts, self._home)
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


def _options() -> tuple[bool, str | None, Options]:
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
    p.add_argument("--judge", choices=JUDGES, help="who judges. Opus if it counts")
    p.add_argument("--batch", action="store_true", help="half the price, and a wait")
    p.add_argument("--broken", choices=BROKEN, help="broken on purpose. It must fail")
    p.add_argument("--limit", type=float, default=LIMIT, metavar="DOLLARS")
    p.add_argument("--estimate", action="store_true", help="only say what it'd cost")
    p.add_argument("--show-held-back", action="store_true", help="their words too")
    p.add_argument(
        "--to-the-end",
        action="store_true",
        help="--decide goes on after a fixed rule is broken, to see the rest",
    )
    p.add_argument(
        "--give-up",
        metavar="BATCH",
        help="stop waiting for a batch whose answers are lost. They're paid for again",
    )
    a = p.parse_args()
    if a.decide and (a.only or a.judge_only or a.check_only or a.judge == "haiku"):
        p.error("--decide is all of it, judged by Opus")
    judge = "opus" if a.decide else a.judge or EVERYDAY
    batch = a.batch or a.decide
    o = Options(
        tuple(a.only), a.decide, a.judge_only, a.check_only, judge, batch, a.broken,
        a.limit, a.estimate, a.show_held_back, a.to_the_end,
    )  # fmt: skip
    return a.stand_in, a.give_up, o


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


def main() -> None:
    stand_in, lost, o = _options()
    folder = HOME.expanduser() / "judge"
    if lost is not None:
        sys.exit(give_up(folder, lost))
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
    record = HOME.expanduser() / ("stand-in" if stand_in else "")
    j = Judging(o, home, source, claude, folder, record, his.now)
    sys.exit(asyncio.run(judged(j)))


if __name__ == "__main__":
    main()
