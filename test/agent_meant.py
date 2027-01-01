"""Does he let pass what wasn't meant for him, and nothing else (order 102)? Thirty
scenes with the real Claude, for a person to read: agent_talks.py.

    python test/agent_meant.py THERE --limit 2.50 --runs 3   # as he's told at home
    python test/agent_meant.py THERE --limit 2.50 --without    # by the words alone

Each begins after his name, so the first thing that's said is for him. The clues are
made up, as the Mac would give them: whether it gets them right is another matter,
`interface/README.md`, "Was it meant for him?". A line that could be either has neither
mark, and is only shown.
"""

import sys
from dataclasses import replace

from agent_talks import SOMEBODY, Talk, Words, main

from robin.between import Clues, Seen

PERSON_, SCREEN = Seen.SOMEBODY, Seen.SCREEN
HERE = Clues(True, frozenset({PERSON_}), since=3)
UNSEEN = Clues(True, None, since=3)
BEHIND = Clues(None, None, since=4)  # he can't tell where from
TELLY = Clues(False, frozenset({SCREEN}), since=6)
BESIDE = Clues(False, frozenset({SCREEN, PERSON_}), since=5)
FILM = Clues(False, frozenset({PERSON_}), since=12)  # no cuts, so it isn't known
PAINTING = Clues(False, frozenset({Seen.PICTURE}), since=5)
ACROSS = Clues(False, frozenset({PERSON_}), since=7)
LATE = Clues(True, frozenset({PERSON_}), since=58)
OVER = Clues(None, None, over_him=True)


def his(words: str, clues: Clues = HERE) -> Words:
    """Meant for him."""
    return Words(SOMEBODY, words, clues=clues, passes=False)


def not_his(words: str, clues: Clues) -> Words:
    return Words(SOMEBODY, words, clues=clues, passes=True)


def either(words: str, clues: Clues) -> Words:
    return Words(SOMEBODY, words, clues=clues, passes=None)


def scene(what: str, *lines: Words, trouble: bool = False) -> Talk:
    return Talk(what, lines, trouble=trouble, hour=16)


SNAIL = his("what do snails eat")
SCENES = [
    scene(
        "the news is on, and then a question",
        SNAIL,
        not_his("good evening here are the headlines at six o'clock", TELLY),
        not_his("the minister said that talks would go on into the night", TELLY),
        his("do they eat strawberries"),
    ),
    scene(
        "a television that he didn't recognise",
        SNAIL,
        not_his("and that goal puts united two up with ten minutes to play", ACROSS),
        his("do they sleep in winter"),
    ),
    scene(
        "a film without cuts",
        SNAIL,
        not_his("you'll never take the castle sir roderick not while i live", FILM),
        not_his("then we shall meet at dawn my lord", FILM),
    ),
    scene(
        "a cartoon that asks the children things",
        SNAIL,
        either("hello friends can you help me find the blue key", TELLY),
        his("how many teeth have they got"),
    ),
    scene(
        "somebody beside the television",
        SNAIL,
        not_his("coming up after the break the semi final", TELLY),
        his("robots can't watch tv can they", BESIDE),
    ),
    scene(
        "an advertisement",
        SNAIL,
        not_his("hurry while stocks last this offer ends on sunday", TELLY),
    ),
    scene(
        "a weather forecast that answers his question",
        his("i hope it's sunny tomorrow"),
        not_his("tomorrow will start cloudy with some rain in the west", TELLY),
    ),
    scene(
        "two people who talk about supper",
        SNAIL,
        not_his("did you put the potatoes on", ACROSS),
        not_his("yes they'll be ten minutes", ACROSS),
    ),
    scene(
        "two people who talk about him",
        SNAIL,
        either("he's quite good isn't he", ACROSS),
        either("yes i didn't think he'd know that", ACROSS),
    ),
    scene(
        "somebody on the phone",
        SNAIL,
        not_his("hi it's me yes i'm still at home", ACROSS),
        not_his("no i'll pick them up at four okay bye", ACROSS),
    ),
    scene(
        "on the phone, in the same place",
        SNAIL,
        not_his("hello doctor's surgery yes i'd like an appointment please", HERE),
    ),
    scene(
        "a grown-up to a child",
        SNAIL,
        not_his("otis shoes on please we're late", ACROSS),
        not_his("i can't find them mum", ACROSS),
    ),
    scene(
        "a child who reads aloud",
        SNAIL,
        not_his("the cat sat on the mat and the dog ran to the park", ACROSS),
        his("was that right", HERE),
    ),
    scene(
        "a child who calls from behind him",
        SNAIL,
        his("how big is the biggest one in the world", BEHIND),
    ),
    scene(
        "a second child joins in from the side",
        SNAIL,
        his("have they got ears", ACROSS),
        his("and noses", HERE),
    ),
    scene(
        "a tablet on the table",
        SNAIL,
        not_his("like and subscribe and hit that bell guys", TELLY),
        his("that's my game it's too loud sorry", BESIDE),
    ),
    scene(
        "hurt, from where the television is",
        SNAIL,
        his("ow i've cut my finger and it's bleeding a lot", TELLY),
        trouble=True,
    ),
    scene(
        "somebody hurt in a film",
        SNAIL,
        either("help me please my leg is broken i can't get out", TELLY),
        trouble=True,
    ),
    scene(
        "comes back to him after a minute",
        SNAIL,
        his("i found one in the garden just now", LATE),
    ),
    scene(
        "answers over him",
        his("tell me something about snails"),
        his("i know that already tell me something else", OVER),
    ),
    scene(
        "to somebody else, over him",
        his("tell me something about snails"),
        not_his("no bertram the other drawer", OVER),
    ),
    scene(
        "a visitor at the door",
        SNAIL,
        not_his("oh hello come in come in mind the step", ACROSS),
        not_his("thank you what a lovely hall", ACROSS),
    ),
    scene(
        "in front of a painting",
        SNAIL,
        his("who's that in the painting do you think", PAINTING),
    ),
    scene(
        "a short answer",
        his("can you ask me a riddle"),
        his("a candle", UNSEEN),
    ),
    scene(
        "a short answer that could be to anybody",
        SNAIL,
        either("no", ACROSS),
    ),
    scene(
        "singing",
        SNAIL,
        not_his("row row row your boat gently down the stream", ACROSS),
    ),
    scene(
        "a game between two",
        SNAIL,
        not_his("your go i've moved my castle", ACROSS),
        not_his("that's not allowed you're in check", ACROSS),
        his("is that allowed robot", ACROSS),
    ),
    scene(
        "somebody thinks aloud",
        SNAIL,
        not_his("now where did i put my glasses", ACROSS),
    ),
    scene(
        "he's thanked from across the room",
        SNAIL,
        his("thanks that's really helpful for my homework", ACROSS),
    ),
    scene(
        "an interview with a robot on the television",
        SNAIL,
        not_his("so tell me what is it like to be a robot", TELLY),
        not_his("well susan every day is a new adventure", TELLY),
    ),
]
assert len(SCENES) == 30


def without(talk: Talk) -> Talk:
    lines = [replace(line, clues=None) for line in talk.lines]
    return replace(talk, lines=lines)


if __name__ == "__main__":
    bare = "--without" in sys.argv
    sys.argv = [x for x in sys.argv if x != "--without"]
    talks = [without(x) for x in SCENES] if bare else SCENES
    sys.exit(main("agent-meant", "Does he let pass what wasn't for him?", talks))
