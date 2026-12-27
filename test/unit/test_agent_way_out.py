"""There's no way out for his words from his mind, and the log never holds one."""

import logging
from pathlib import Path

import pytest
from agent_sim import World, fails
from program import everything, his, named, no_way_out

from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.shared.log import Event, Log

HIS = his("agent", "shared", "between.py")


@pytest.mark.parametrize("path", HIS, ids=named)
def test_nothing_of_his_can_send_his_words_out(path: Path) -> None:
    no_way_out(path, HIS)


def test_there_is_something_to_look_at() -> None:
    of_it = {"mind.py", "check.py", "claude.py", "whole.py", "log.py", "between.py"}
    assert of_it <= {p.name for p in HIS}
    assert everything("agent/judge") and not {*everything("agent/judge")} & {*HIS}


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
