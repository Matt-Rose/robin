"""What he says is wrong with his body: robin.agent.ailments, in his whole mind."""

import asyncio
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest
from agent_alone import Alone, alone
from agent_senses import PretendSenses
from agent_sim import START, uses

from robin.agent.ailments import ANEW, LASTS, NOTHING, OVER, SHARED, HisFaults
from robin.agent.private import Quiet
from robin.agent.prompts import load_prompts
from robin.agent.store import His, Store
from robin.between import ALOUD, Fault
from robin.body.faults import CANNOT, GROUPS, MOTOR, Faults, Sure
from robin.body.wire import Seen, Trouble

FAN = Fault(
    *("robin-1", "fan", "", "it should turn now, and doesn't", Sure.SUSPECTED),
    *(START - timedelta(hours=1), 1, ""),
)
EYE = Fault(
    *("robin-1", "eye", "left", "the Pi can't find it", Sure.BROKEN),
    *(START - timedelta(days=3), 2, "see with that eye"),
)
USB = Fault(
    *("robin-1", "USB", "", "everything on his four USB sockets went", Sure.BROKEN),
    *(START, 1, GROUPS[0].cannot),
)
RULES = load_prompts().faults
QUIET = Quiet(time(22), time(7))


async def told(h: Alone, words: str = "hello") -> dict[str, object]:
    h.claude.answers("Hello.")
    await h.says(words)
    return h.sent().get("wrong", {})


def test_a_new_one_is_offered_once(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [EYE, FAN]
        await h.called()
        first = await told(h)
        assert first["how_many"] == 2
        assert first["mention"] == [
            {
                "part": "eye (left)",
                "which_body": "robin-1",
                "what_is_seen": "the Pi can't find it",
                "how_sure": "broken",
                "since": f"{START - timedelta(days=3):%A %d %B}",
                "so_you_cannot": "see with that eye",
            },
            {
                "part": "fan",
                "which_body": "robin-1",
                "what_is_seen": "it should turn now, and doesn't",
                "how_sure": "suspected",
                "since": "today",
            },
        ]
        assert "mention" not in await told(h)
        await asyncio.sleep(700)  # nor in another conversation
        await h.called()
        assert (await told(h)).keys() == {"how_many", "all_of_it"}

    alone(tmp_path, f)


@pytest.mark.parametrize(
    "worse",
    [replace(FAN, cannot="work hard for long"), replace(FAN, sure=Sure.BROKEN)],
)
def test_again_only_if_it_gets_worse(tmp_path: Path, worse: Fault) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [FAN]
        await h.called()
        assert "mention" in await told(h)
        h.senses.faults = [replace(FAN, times=5, seen="it still doesn't turn")]
        assert "mention" not in await told(h)
        h.senses.faults = [worse]
        assert "mention" in await told(h)
        assert "mention" not in await told(h)
        h.senses.faults = [FAN]  # better again, and that's no news
        assert "mention" not in await told(h)

    alone(tmp_path, f)


def test_one_that_was_mended_and_comes_back_is_new(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [FAN]
        await h.called()
        await told(h)
        h.senses.faults = []
        await told(h)
        await asyncio.sleep(OVER.total_seconds() - 3600)
        h.senses.faults = [FAN]
        await h.called()
        assert "mention" not in await told(h)  # it only came and went
        h.senses.faults = []
        await asyncio.sleep(OVER.total_seconds() + 60)
        h.senses.faults = [FAN]
        await h.called()
        assert "mention" in await told(h)

    alone(tmp_path, f)


def test_one_that_never_went_away_is_no_news(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [FAN]
        await h.called()
        assert "mention" in await told(h)
        await asyncio.sleep(2 * OVER.total_seconds())
        await h.called()
        assert "mention" not in await told(h)

    alone(tmp_path, f)


def test_a_part_with_two_things_wrong_is_offered_once_too(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        less = replace(EYE, seen="it's slow", sure=Sure.SUSPECTED, cannot="")
        h.senses.faults = [EYE, less]
        await h.called()
        assert "mention" in await told(h)
        assert "mention" not in await told(h)

    alone(tmp_path, f)


def test_not_while_somebody_may_be_in_trouble(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.claude.troubled = ("myself",)
        h.claude.answers("Oh no.")
        await h.called()
        await h.says("i hurt myself")
        h.senses.faults = [FAN]
        assert "mention" not in await told(h, "it hurts")

    alone(tmp_path, f)


def test_if_nobody_heard_his_answer_its_offered_again(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [FAN]
        h.claude.answers(5.0, "Hello.")
        await h.called()
        await h.hears("hello")
        await asyncio.sleep(1.5)
        await h.called()  # before he has begun
        assert "mention" in await told(h)

    alone(tmp_path, f)


def test_asked_how_he_is_he_gets_all_of_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [EYE, FAN]
        h.claude.answers(uses("whats_wrong"))
        h.claude.answers("My left eye doesn't work.")
        await h.called()
        await h.says("how are you")
        [got] = h.claude.asked[-1].messages[-1]["content"]
        parts = [x["part"] for x in json.loads(got["content"])["wrong"]]
        assert parts == ["eye (left)", "fan"]
        h.senses.faults = []
        h.claude.answers(uses("whats_wrong"))
        h.claude.answers("I'm fine.")
        await h.says("and now")
        [got] = h.claude.asked[-1].messages[-1]["content"]
        assert json.loads(got["content"]) == NOTHING

    alone(tmp_path, f)


def test_the_check_gets_the_whole_list_and_a_page_about_it(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        await h.called()
        assert await told(h) == {}
        assert "his_faults" not in h.claude.checked[-1]
        assert not any(RULES in x for x in h.claude.check_rules)
        h.senses.faults = [EYE]
        await told(h)
        await told(h)  # also when he isn't asked to mention it
        [one] = h.claude.checked[-1]["his_faults"]
        assert one["part"] == "eye (left)"
        assert any(RULES in x for x in h.claude.check_rules)

    alone(tmp_path, f)


# ---- an adult has done something about it ----


def test_what_an_adult_has_done_reaches_his_lists(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [FAN]
        h.store.repaired(h.now(), "robin-1", "fan")
        h.store.repaired(h.now(), None, "linux")
        h.store.repaired(h.now(), "robin-1", "USB")
        await asyncio.sleep(2)  # with nobody there
        assert h.senses.repaired == [("robin-1", "fan"), ("robin-1", "USB")]
        assert h.senses.allowed == ["linux"]
        await asyncio.sleep(10)
        assert len(h.senses.repaired) == 2 and len(h.senses.allowed) == 1

    alone(tmp_path, f)


def test_what_he_couldnt_do_goes_into_his_memories(tmp_path: Path) -> None:
    """From the real list of what's wrong, which forgets why once it's over."""

    async def f() -> str:
        now = [START]
        real = Faults(tmp_path / "faults.json", lambda: now[0].timestamp())
        store = Store(tmp_path)
        times: Counter[str] = Counter()
        there: set[str] = set()
        his = PretendSenses()

        def hours(n: int, *sides: str, senses: bool = True) -> None:
            for _ in range(n):
                now[0] += timedelta(hours=1)
                times.update({*sides} - there)
                there.clear()
                there.update(sides)
                seen = [
                    Seen(MOTOR, x, "silent", x in there, n, (0,))
                    for x, n in times.items()
                ]
                real.hear("robin-1", Trouble("a", tuple(seen), (), (), 0, 0, 0))
                his.faults = [
                    Fault(
                        *("robin-1", w.part, w.side, w.seen, str(w.sure)),
                        *(
                            datetime.fromtimestamp(w.since, START.tzinfo),
                            w.times,
                            w.cannot,
                        ),
                    )
                    for w in real.wrong("robin-1")
                ]
                HisFaults(
                    *(his if senses else None, store, lambda: now[0], QUIET)
                ).for_phones()

        hours(40, "left")
        hours(40, "left", "right")
        hours(30, "left", "right", senses=False)  # he's only typed to, so nobody looks
        hours(20, "right")
        assert store.notes() == []
        hours(20)
        assert store.notes() == []  # it may only be a loose plug
        hours(10)
        [only] = store.notes()
        store.close()
        assert only.his is His.HAPPENED
        return only.words

    assert asyncio.run(f()).startswith("Robin couldn't drive from")


# ---- what he can't say himself ----


def messages(h: Alone) -> list[str]:
    return [*h.store.waiting(everything=True)]


def test_a_phone_hears_what_he_cant_say(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        deaf = replace(FAN, cannot="hear")  # but that's only suspected
        h.senses.faults = [replace(USB, since=h.now()), deaf, EYE]
        await asyncio.sleep(61)
        assert messages(h) == []  # it may only be a loose plug
        await asyncio.sleep(LASTS.total_seconds())
        [one] = messages(h)
        assert "Something is wrong with robin-1. USB: " in one
        assert "He can't hear, see, speak or drive." in one
        assert "fan" not in one and "eye" not in one
        await asyncio.sleep(3 * 3600)
        assert len(messages(h)) == 1
        message = h.store.take(h.now(), 60)
        assert message and message.priority == ALOUD

    alone(tmp_path, f)


def test_again_every_day_but_never_at_night(tmp_path: Path) -> None:
    """The first one comes at once, at whatever time: nobody can talk with him."""

    async def f(h: Alone) -> None:
        h.senses.faults = [replace(USB, since=h.now())]
        each: list[int] = []  # how many there have been, an hour later each time
        for _ in range(60):
            await asyncio.sleep(3600)
            each.append(len(messages(h)))
        assert each[:31] == [1] * 31  # until half past five, on the second morning
        assert each[33:55] == [2] * 22  # and from half past seven to the next
        assert each[-1] == 3

    alone(tmp_path, f, start=START.replace(hour=22, minute=30))


def test_broken_again_much_later_a_phone_hears_at_once(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [replace(USB, since=h.now())]
        await asyncio.sleep(3600)
        h.senses.faults = []
        await asyncio.sleep(ANEW.total_seconds())  # at night again
        h.senses.faults = [replace(USB, since=h.now())]
        await asyncio.sleep(LASTS.total_seconds() + 61)
        assert len(messages(h)) == 2

    alone(tmp_path, f, start=START.replace(hour=22, minute=30))


MIC = replace(USB, part="microphones", cannot="hear", seen="Nothing comes from them")


def test_what_no_message_was_about_is_news_at_once(tmp_path: Path) -> None:
    """Also if it was there already, and too young for the last one, or only suspected.
    And at night."""

    async def f(h: Alone) -> None:
        usb = replace(USB, since=h.now())
        young = replace(MIC, since=h.now() + timedelta(seconds=60))
        h.senses.faults = [usb]
        await asyncio.sleep(61)
        h.senses.faults = [usb, young]
        await asyncio.sleep(61)
        [one] = messages(h)
        assert "microphones" not in one
        await asyncio.sleep(121)
        assert len(messages(h)) == 2 and "microphones" in messages(h)[-1]
        head = replace(MIC, part="head", sure=Sure.SUSPECTED, since=h.now())
        h.senses.faults = [usb, young, head]
        await asyncio.sleep(3600)
        assert len(messages(h)) == 2
        h.senses.faults = [usb, young, replace(head, sure=Sure.BROKEN)]
        await asyncio.sleep(61)
        assert len(messages(h)) == 3
        await asyncio.sleep(3 * 3600)
        assert len(messages(h)) == 3

    alone(tmp_path, f, start=START.replace(hour=22, minute=30))


@pytest.mark.parametrize("well", [False, True])
@pytest.mark.parametrize("whole_first", [False, True])
def test_the_same_under_another_name_is_no_news(
    tmp_path: Path, whole_first: bool, well: bool
) -> None:
    """All of his USB is one fault, and once his eyes are back his microphones are one
    by themselves, or the other way round. It's news if it was well in between."""

    async def f(h: Alone) -> None:
        first, then = (USB, MIC) if whole_first else (MIC, USB)
        began = h.now()
        h.senses.faults = [replace(first, since=began)]
        await asyncio.sleep(3600)
        assert len(messages(h)) == 1
        if well:
            h.senses.faults = []
            await asyncio.sleep(600)
            began = h.now()
        h.senses.faults = [replace(then, since=began)]
        await asyncio.sleep(3 * 3600)
        rings_again = well and whole_first
        assert len(messages(h)) == 1 + rings_again
        await asyncio.sleep(28.5 * 3600)  # not just when quiet hours end
        assert len(messages(h)) == 2 + rings_again  # but each day, all the same

    alone(tmp_path, f, start=START.replace(hour=22, minute=30))


@pytest.mark.parametrize("hour", [9, 22])
def test_a_loose_plug_rings_once_a_day_and_never_at_night(
    tmp_path: Path, hour: int
) -> None:
    async def f(h: Alone) -> None:
        each: list[int] = []
        for _ in range(4 * 30):  # for 30 hours
            h.senses.faults = [replace(USB, since=h.now())]
            await asyncio.sleep(600)
            h.senses.faults = []
            await asyncio.sleep(300)
            each.append(len(messages(h)))
        assert each[4 * 23] == 1 and each[4 * 25] == (2 if hour == 9 else 1)

    alone(tmp_path, f, start=START.replace(hour=hour))


def test_each_body_has_messages_of_its_own(tmp_path: Path) -> None:
    async def f(h: Alone) -> None:
        h.senses.faults = [replace(USB, since=h.now())]
        await asyncio.sleep(3600)
        h.senses.faults += [replace(USB, body="robin-2", since=h.now())]
        await asyncio.sleep(3600)
        assert len(messages(h)) == 2 and "robin-2" in messages(h)[-1]

    alone(tmp_path, f)


def test_only_what_keeps_him_from_hearing_or_speaking(tmp_path: Path) -> None:
    """Whatever he can still say himself, he says."""
    mute = {part for part, x in CANNOT.items() if _rings(tmp_path / part, x)}
    assert mute == {"head", "microphones", "microphones' ribbon"}
    assert {g.name for g in GROUPS if _rings(tmp_path / g.name, g.cannot)} == {
        "USB",
        "5 V supply",
    }


def test_what_his_parts_share_is_as_the_body_has_it(tmp_path: Path) -> None:
    def mute(those: Iterable[tuple[str, str]]) -> tuple[str, ...]:
        some = {part for part, _ in those if part in CANNOT}
        return tuple(sorted(x for x in some if _rings(tmp_path / x, CANNOT[x])))

    each = {g.name: (mute(g.needs), mute(g.also)) for g in GROUPS}
    assert {name: x for name, x in each.items() if any(x)} == SHARED


def _rings(folder: Path, cannot: str) -> bool:
    store = Store(folder)

    class _Senses:
        def wrong(self) -> list[Fault]:
            return [replace(USB, cannot=cannot)]

    senses: object = _Senses()
    faults = HisFaults(senses, store, lambda: START + LASTS, QUIET)  # pyright: ignore[reportArgumentType]
    found = faults.for_phones()
    store.close()
    return bool(found)


def test_nothing_is_wrong_while_hes_typed_to(tmp_path: Path) -> None:
    store = Store(tmp_path)
    faults = HisFaults(None, store, lambda: START, QUIET)
    assert faults.told(True) == {} and faults.for_phones() == []
    store.close()
