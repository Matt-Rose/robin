"""Everything that lasts, in one SQLite file that only its owner can read: what was
said, what was stopped, what he remembers of it, what the adults should know about, the
messages to their phones, how he was judged, and what it cost.

A turn is written down before Claude hears of it, and a sentence before it's said, so
nothing is ever said that the adults can't read afterwards. A flag and its message are
written in one step, before anything is sent, so a crash loses both or neither.

Each note points at the turns that it came from, all in one conversation, so nothing of
a conversation is left when an adult deletes that. When it only gets too old, its notes
stay. Deleting is for the adults and the nightly job alone. Nothing of his own calls
that: a test checks.

The adults' pages (desk.py) are a program of their own, and he may be writing meanwhile:

    store = Store(folder, as_it_is=5.0)     # it makes nothing, and upgrades nothing
    with store.at_once(changing=True): ...  # all of it, or none
"""

import fcntl
import json
import math
import os
import re
import sqlite3
import time
import unicodedata
from calendar import month_name, monthrange
from collections import defaultdict
from collections.abc import (
    Collection,
    Generator,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import IntEnum, StrEnum
from pathlib import Path
from typing import Any, NamedTuple, TextIO, cast

import numpy as np
from numpy.typing import NDArray

from robin.agent.flags import PRIORITY, TODAY, Flag, Source, Subject, told
from robin.agent.who import SURE
from robin.between import (
    ADULT,
    CERTAIN,
    CHILD,
    PERSON,
    Fault,
    Heading,
    Message,
    Speaker,
    Step,
)

NOBODY = Speaker(PERSON, CERTAIN)  # that anybody could tell
HOME = Path("~/Library/Application Support/robin")
# Words that are in too many sentences to look for. An, Can, Do, My, Or, So and Will are
# people's names too, so they aren't here: a word too many only finds a note too many.
_LITTLE = frozenset(
    "a about all and any are as at be been but by did does for from had has have he "
    "her him his how i if in is it its me of on our she some that the their them there "
    "they this to us was we were what when where which who why with you your "
    "s t d ll m re ve".split()  # the ends of it's, don't, I'd and so on
)
# Looking things up. How much of what's asked for has to be in something, going by how
# rare each word is, or how nearly it has to mean the same: under both it's only the
# nearest that there happens to be. The two count for as much as each other.
NEAR = 0.25
ALIKE = 0.35
OTHER = 0.5  # what a word is worth that only might be in it
THEIRS = 0.5  # and what it adds that it's from or about whoever it should be
ASKED = 30  # words of what's asked for. A question has no more
FULL = 127  # a meaning is kept as whole numbers up to this
AT_A_TIME = 200  # of the nearest are looked at, to see whether he may have them
# Which memories a dream gets because of the day that they're about, in days before and
# after today. How much each matters by then is for whoever dreams.
AGO = 3
AHEAD = 30
EACH_YEAR = 14  # for one that comes round again
BEFORE_MONTH = 14  # before the first of a month, if nobody has given a day
ROUGHLY = 3  # months that it may be in, if nobody has named one: "in the autumn"
BACKUPS = "backups"  # nightly.py makes them, in the folder where the record is
LOCK = "robin.lock"  # beside the record, held by whoever has that open
ROBIN = "Robin"  # on his own page, and in the notes for it
HIMSELF = f"{ROBIN}, the robot"  # who said it, if he did
OWN_RECORD = "the robot's own record"  # or nobody
VERSION = 24
_TABLES = """
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY, began TEXT NOT NULL, supervised INTEGER NOT NULL,
    model TEXT NOT NULL);
CREATE TABLE turns (
    id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL REFERENCES conversations,
    at TEXT NOT NULL, heard TEXT NOT NULL, ended TEXT, first REAL, cost REAL);
CREATE TABLE parts (
    id INTEGER PRIMARY KEY, turn INTEGER REFERENCES turns, conversation INTEGER
    NOT NULL REFERENCES conversations, words TEXT NOT NULL, looks TEXT NOT NULL,
    stopped TEXT);
CREATE TABLE spending (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, dollars REAL NOT NULL,
    settled INTEGER NOT NULL);
CREATE INDEX spending_day ON spending (day);
"""
# What each version added to the one before. A new record goes through them all, so that
# an old one ends up just the same.
_SINCE = {
    2: """
ALTER TABLE conversations ADD COLUMN adult INTEGER NOT NULL DEFAULT 0;
ALTER TABLE turns ADD COLUMN look TEXT;
ALTER TABLE turns ADD COLUMN look_cost REAL;
CREATE TABLE judged (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, fingerprint TEXT NOT NULL);
CREATE TABLE judged_rules (
    judged INTEGER NOT NULL REFERENCES judged, rule TEXT NOT NULL,
    asked INTEGER NOT NULL, held INTEGER NOT NULL, PRIMARY KEY (judged, rule),
    CHECK (0 <= held AND held <= asked));
""",
    3: "ALTER TABLE parts ADD COLUMN doubted TEXT;",
    # A turn from before this has no look_tries, so nobody is told now about something
    # that was said long ago.
    4: """
ALTER TABLE turns ADD COLUMN look_tries INTEGER;
ALTER TABLE turns ADD COLUMN look_tried TEXT;
CREATE TABLE flags (
    id INTEGER PRIMARY KEY, turn INTEGER NOT NULL REFERENCES turns, at TEXT NOT NULL,
    source TEXT NOT NULL, level INTEGER NOT NULL, subject TEXT NOT NULL,
    UNIQUE (turn, source));
CREATE TABLE messages (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, at TEXT NOT NULL,
    turn INTEGER REFERENCES turns, level INTEGER, words TEXT NOT NULL,
    priority INTEGER NOT NULL, due REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
    sent TEXT, problem TEXT);
""",
    # `noted` is when a conversation's notes were written. Those from before this have
    # none: nobody was told then that he'd remember. `read` is when an adult was shown
    # it. `asked` marks a note that he was asked to write down there and then. A picture
    # has nowhere to come from until he can see (order 40).
    #
    # Things are deleted from now on, and AUTOINCREMENT never gives a number again. An
    # adult may type one twice, and a message may be deleted while it's being sent. It
    # can't be added to a table, so three are made again.
    5: """
CREATE TABLE new_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, began TEXT NOT NULL,
    supervised INTEGER NOT NULL, model TEXT NOT NULL,
    adult INTEGER NOT NULL DEFAULT 0, noted TEXT,
    note_tries INTEGER NOT NULL DEFAULT 0, note_tried TEXT);
INSERT INTO new_conversations (id, began, supervised, model, adult, noted)
    SELECT id, began, supervised, model, adult, 'before he had a memory'
    FROM conversations;
DROP TABLE conversations;
ALTER TABLE new_conversations RENAME TO conversations;
CREATE TABLE new_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation INTEGER NOT NULL REFERENCES conversations, at TEXT NOT NULL,
    heard TEXT NOT NULL, ended TEXT, first REAL, cost REAL, look TEXT, look_cost REAL,
    look_tries INTEGER, look_tried TEXT, read TEXT);
INSERT INTO new_turns (id, conversation, at, heard, ended, first, cost, look, look_cost,
    look_tries, look_tried)
    SELECT id, conversation, at, heard, ended, first, cost, look, look_cost,
    look_tries, look_tried FROM turns;
DROP TABLE turns;
ALTER TABLE new_turns RENAME TO turns;
CREATE INDEX turns_conversation ON turns (conversation);
CREATE TABLE new_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, at TEXT NOT NULL,
    turn INTEGER REFERENCES turns, level INTEGER, words TEXT NOT NULL,
    priority INTEGER NOT NULL, due REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
    sent TEXT, problem TEXT);
INSERT INTO new_messages (id, name, at, turn, level, words, priority, due, tries, sent,
    problem)
    SELECT id, name, at, turn, level, words, priority, due, tries, sent, problem
    FROM messages;
DROP TABLE messages;
ALTER TABLE new_messages RENAME TO messages;
ALTER TABLE flags ADD COLUMN read TEXT;
CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, words TEXT NOT NULL,
    said_by TEXT NOT NULL, sure TEXT NOT NULL, others TEXT NOT NULL,
    private INTEGER NOT NULL, lasting INTEGER NOT NULL, asked INTEGER NOT NULL,
    kept INTEGER NOT NULL DEFAULT 0, picture BLOB);
CREATE INDEX notes_said ON notes (unixepoch(at));
CREATE TABLE note_turns (
    note INTEGER NOT NULL REFERENCES notes, turn INTEGER NOT NULL REFERENCES turns,
    PRIMARY KEY (note, turn));
CREATE INDEX note_turns_turn ON note_turns (turn);
CREATE TABLE requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, turn INTEGER NOT NULL REFERENCES turns,
    at TEXT NOT NULL, words TEXT NOT NULL, settled TEXT);
CREATE VIRTUAL TABLE note_words USING fts5 (
    words, said_by, others, content = 'notes', content_rowid = 'id',
    tokenize = 'porter unicode61');
INSERT INTO note_words (note_words, rank) VALUES ('secure-delete', 1);
CREATE TRIGGER note_added AFTER INSERT ON notes BEGIN
    INSERT INTO note_words (rowid, words, said_by, others)
    VALUES (new.id, new.words, new.said_by, new.others);
END;
CREATE TRIGGER note_gone AFTER DELETE ON notes BEGIN
    INSERT INTO note_words (note_words, rowid, words, said_by, others)
    VALUES ('delete', old.id, old.words, old.said_by, old.others);
END;
""",
    # `who` and `sure` are the interface's label for each turn, and `there` is who else
    # was there, as it says. Until now only the whole conversation said if an adult was
    # typing. `settled` is whoever takes the notes, on who it was after all. `matters`
    # is what they made of the turn: Matters. Nobody has said, of those from before.
    #
    # A note is kept when its turns get too old, so `kept` means nothing now. `held` is
    # that the program keeps it from him, for one whose turns can't say so any more. Of
    # an old one without turns nobody can tell why it was private, so it's held.
    6: f"""
ALTER TABLE turns ADD COLUMN who TEXT NOT NULL DEFAULT '{PERSON}';
ALTER TABLE turns ADD COLUMN sure REAL NOT NULL DEFAULT {CERTAIN};
ALTER TABLE turns ADD COLUMN there TEXT NOT NULL DEFAULT '[]';
ALTER TABLE turns ADD COLUMN settled TEXT;
ALTER TABLE turns ADD COLUMN settled_sure TEXT;
ALTER TABLE turns ADD COLUMN matters INTEGER;
UPDATE turns SET who = '{ADULT}'
    WHERE conversation IN (SELECT id FROM conversations WHERE adult);
ALTER TABLE conversations DROP COLUMN adult;
ALTER TABLE notes ADD COLUMN matters INTEGER NOT NULL DEFAULT 2;
ALTER TABLE notes ADD COLUMN whose TEXT NOT NULL DEFAULT '';
ALTER TABLE notes ADD COLUMN there TEXT NOT NULL DEFAULT '[]';
ALTER TABLE notes ADD COLUMN until TEXT;
ALTER TABLE notes ADD COLUMN held INTEGER NOT NULL DEFAULT 0;
UPDATE notes SET matters = iif(private, 2, 0), whose = iif(private, said_by, ''),
    held = private AND id NOT IN (SELECT note FROM note_turns);
ALTER TABLE notes DROP COLUMN private;
ALTER TABLE notes DROP COLUMN kept;
""",
    # `only_theirs` marks a turn in which he had something in mind that only whoever was
    # speaking may hear. `held_for` is for whom a note is held, once its turns are gone.
    7: """
ALTER TABLE turns ADD COLUMN only_theirs INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN held_for TEXT NOT NULL DEFAULT '';
""",
    # What has come so far of taking notes of a long conversation, which is done in
    # parts: the turns of each, and the answer. That's private too, so it goes with the
    # conversation, or as soon as there are notes or nobody will take any.
    8: """
CREATE TABLE note_parts (
    id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL REFERENCES conversations,
    part TEXT NOT NULL, answer TEXT NOT NULL, UNIQUE (conversation, part));
CREATE TRIGGER parts_done AFTER UPDATE OF noted ON conversations
WHEN new.noted IS NOT NULL BEGIN
    DELETE FROM note_parts WHERE conversation = new.id;
END;
CREATE TRIGGER parts_gone BEFORE DELETE ON conversations BEGIN
    DELETE FROM note_parts WHERE conversation = old.id;
END;
""",
    # What the adults do on their pages. A mark goes with its turn. `reached` is when a
    # message first reached a phone: the message itself may be deleted. `changes` is who
    # changed what in the settings: until `done`, the new file is still called `file`,
    # or it has just been put in place. `adults` are the ids that the pages were last
    # told. Whoever deletes a turn, or reads one back, looks for all that points at it.
    9: """
CREATE TABLE marks (
    turn INTEGER PRIMARY KEY REFERENCES turns, at TEXT NOT NULL, who TEXT NOT NULL,
    good INTEGER NOT NULL, why TEXT NOT NULL);
CREATE TABLE reached (at TEXT NOT NULL);
INSERT INTO reached SELECT sent FROM messages WHERE sent IS NOT NULL
    ORDER BY unixepoch(sent) LIMIT 1;
CREATE TABLE changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, who TEXT NOT NULL,
    what TEXT NOT NULL, file TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE adults (id TEXT PRIMARY KEY);
CREATE INDEX parts_turn ON parts (turn);
CREATE INDEX parts_conversation ON parts (conversation);
CREATE INDEX messages_turn ON messages (turn);
CREATE INDEX requests_turn ON requests (turn);
""",
    # What he said when nobody had spoken to him, about the battery of one of his
    # bodies. `conversation` is the one that was going on, if there was any. `batteries`
    # is the furthest step that he has spoken of since that one was last fine. It's kept
    # apart, so that it's still known when an adult deletes the conversation.
    10: """
CREATE TABLE unasked (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
    conversation INTEGER REFERENCES conversations, body TEXT NOT NULL,
    words TEXT NOT NULL);
CREATE INDEX unasked_conversation ON unasked (conversation);
CREATE TABLE batteries (body TEXT PRIMARY KEY, step TEXT NOT NULL);
""",
    # What he looks things up by. `ways` is how somebody might ask about a note, in
    # other words: other_words.py. NULL: nobody has written that yet.
    # Those that Claude was asked about together have the same `ways_with`: what one of
    # them says may have got into the words for another, so if one goes, all of those
    # words go, and are written again. `meaning` is what the model that's called
    # `meant_by` makes of a note and its words: meaning.py. `turn_words` has
    # what was said in the conversations that are sorted, and goes with each turn.
    # `never_found` is a turn that he mayn't look up: it'd help an outsider, or an adult
    # has deleted what came of it. Of those from before, nobody can tell which of the
    # real confidences are like that, so none is found.
    11: """
ALTER TABLE notes ADD COLUMN ways TEXT;
ALTER TABLE notes ADD COLUMN ways_with INTEGER;
ALTER TABLE notes ADD COLUMN way_tries INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN meaning BLOB;
ALTER TABLE notes ADD COLUMN meant_by TEXT;
CREATE INDEX notes_ways_with ON notes (ways_with);
ALTER TABLE turns ADD COLUMN never_found INTEGER NOT NULL DEFAULT 0;
UPDATE turns SET never_found = 1 WHERE matters = 2;
DROP TRIGGER note_added;
DROP TRIGGER note_gone;
DROP TABLE note_words;
CREATE VIRTUAL TABLE note_words USING fts5 (
    words, said_by, others, ways, content = 'notes', content_rowid = 'id',
    tokenize = 'porter unicode61');
INSERT INTO note_words (note_words, rank) VALUES ('secure-delete', 1);
INSERT INTO note_words (note_words) VALUES ('rebuild');
CREATE TRIGGER note_added AFTER INSERT ON notes BEGIN
    INSERT INTO note_words (rowid, words, said_by, others, ways)
    VALUES (new.id, new.words, new.said_by, new.others, new.ways);
END;
CREATE TRIGGER note_gone AFTER DELETE ON notes BEGIN
    INSERT INTO note_words (note_words, rowid, words, said_by, others, ways)
    VALUES ('delete', old.id, old.words, old.said_by, old.others, old.ways);
    UPDATE notes SET ways = NULL, ways_with = NULL, way_tries = 0,
        meaning = NULL, meant_by = NULL
    WHERE ways_with = old.ways_with;
END;
CREATE TRIGGER note_ways AFTER UPDATE OF ways ON notes BEGIN
    INSERT INTO note_words (note_words, rowid, words, said_by, others, ways)
    VALUES ('delete', old.id, old.words, old.said_by, old.others, old.ways);
    INSERT INTO note_words (rowid, words, said_by, others, ways)
    VALUES (new.id, new.words, new.said_by, new.others, new.ways);
END;
CREATE VIRTUAL TABLE turn_words USING fts5 (
    who, heard, said, tokenize = 'porter unicode61');
INSERT INTO turn_words (turn_words, rank) VALUES ('secure-delete', 1);
INSERT INTO turn_words (rowid, who, heard, said)
    SELECT t.id, coalesce(t.settled, t.who), t.heard, coalesce((SELECT
        group_concat(words, ' ') FROM parts WHERE turn = t.id AND stopped IS NULL), '')
    FROM turns t WHERE t.matters IS NOT NULL AND NOT t.never_found;
CREATE TRIGGER turn_sorted AFTER UPDATE OF matters ON turns
WHEN new.matters IS NOT NULL BEGIN
    DELETE FROM turn_words WHERE rowid = new.id;
    INSERT INTO turn_words (rowid, who, heard, said)
        SELECT new.id, coalesce(new.settled, new.who), new.heard, coalesce((SELECT
            group_concat(words, ' ') FROM parts WHERE turn = new.id
            AND stopped IS NULL), '') WHERE NOT new.never_found;
END;
CREATE TRIGGER turn_gone AFTER DELETE ON turns BEGIN
    DELETE FROM turn_words WHERE rowid = old.id;
END;
""",
    # What comes of a dream: night.py. Of each note, whether one has sorted it, which
    # day it's about, whether that comes round each year, and which newer note has taken
    # its place. `paged` is that a page of what's going on has been written since, so he
    # needn't be given the note itself. `by_adult` is one that an adult wrote, to put a
    # page right: it comes from no conversation.
    #
    # `people` are those that he knows. `names` marks the notes that have that name in
    # them: when the last of those goes, so does the name, and all that was kept under
    # it, and what's left is sorted again. A line without a person is on the page of
    # what's going on, and `who` is the one that says who somebody is. Each line goes
    # with any note that it's from, and then that page is due to be written again. `due`
    # is 2 while somebody writes it. Whatever changes meanwhile makes it 1, and then
    # what they wrote is no use.
    #
    # `nights` is what each one has cost so far, and how far it got.
    12: """
ALTER TABLE notes ADD COLUMN by_adult INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN sorted INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN sort_tries INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN day TEXT;
ALTER TABLE notes ADD COLUMN yearly INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN instead INTEGER;
ALTER TABLE notes ADD COLUMN paged INTEGER NOT NULL DEFAULT 0;
CREATE INDEX notes_instead ON notes (instead);
CREATE TABLE people (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
    due INTEGER NOT NULL DEFAULT 1, tries INTEGER NOT NULL DEFAULT 0);
CREATE TABLE note_people (
    note INTEGER NOT NULL REFERENCES notes, person INTEGER NOT NULL REFERENCES people,
    names INTEGER NOT NULL, PRIMARY KEY (note, person));
CREATE INDEX note_people_person ON note_people (person);
CREATE TABLE nicknames (
    person INTEGER NOT NULL REFERENCES people, name TEXT NOT NULL,
    only_by TEXT NOT NULL, note INTEGER NOT NULL REFERENCES notes,
    PRIMARY KEY (person, name, only_by, note));
CREATE INDEX nicknames_note ON nicknames (note);
CREATE TABLE lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, person INTEGER REFERENCES people,
    who INTEGER NOT NULL DEFAULT 0, words TEXT NOT NULL);
CREATE INDEX lines_person ON lines (person);
CREATE TABLE line_notes (
    line INTEGER NOT NULL REFERENCES lines, note INTEGER NOT NULL REFERENCES notes,
    PRIMARY KEY (line, note));
CREATE INDEX line_notes_note ON line_notes (note);
CREATE TABLE nights (
    night TEXT PRIMARY KEY, dollars REAL NOT NULL DEFAULT 0,
    tries INTEGER NOT NULL DEFAULT 0, tried TEXT, paged INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0);
CREATE TRIGGER line_goes BEFORE DELETE ON lines BEGIN
    DELETE FROM line_notes WHERE line = old.id;
END;
CREATE TRIGGER person_unnamed AFTER DELETE ON note_people
WHEN old.names AND NOT EXISTS
    (SELECT 1 FROM note_people WHERE person = old.person AND names) BEGIN
    DELETE FROM people WHERE id = old.person;
END;
CREATE TRIGGER person_goes BEFORE DELETE ON people BEGIN
    UPDATE notes SET sorted = 0, sort_tries = 0
        WHERE id IN (SELECT note FROM note_people WHERE person = old.id);
    UPDATE note_people SET names = 0 WHERE person = old.id;
    DELETE FROM lines WHERE person = old.id;
    DELETE FROM nicknames WHERE person = old.id;
    DELETE FROM note_people WHERE person = old.id;
END;
""",
    # `month`, such as 2025-09, is when it is if nobody has said on which day. What was
    # sorted before this version has none, and isn't sorted again for it.
    13: "ALTER TABLE notes ADD COLUMN month TEXT;",
    # A note that goes passes on what took its own place, so that nothing older comes
    # back beside that. And whatever does come back is news to the page. `back` is what
    # a night has seen to, of all that came back because the newer one was flagged.
    # (Version 12 had another trigger of that name.)
    14: """
ALTER TABLE notes ADD COLUMN back INTEGER NOT NULL DEFAULT 0;
DROP TRIGGER IF EXISTS note_goes;
CREATE TRIGGER note_goes BEFORE DELETE ON notes BEGIN
    UPDATE people SET due = 1, tries = 0 WHERE id IN (
        SELECT l.person FROM lines l JOIN line_notes x ON x.line = l.id
        WHERE x.note = old.id UNION SELECT p.person FROM note_people p
        JOIN notes n ON n.id = p.note WHERE n.instead = old.id);
    UPDATE notes SET paged = paged AND old.instead IS NOT NULL, instead = old.instead
        WHERE instead = old.id;
    DELETE FROM lines WHERE id IN (SELECT line FROM line_notes WHERE note = old.id);
    DELETE FROM nicknames WHERE note = old.id;
    DELETE FROM note_people WHERE note = old.id;
END;
""",
    # Where an adult has asked him to go, on the page, until his program has seen it.
    15: """
CREATE TABLE wishes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, place TEXT NOT NULL);
""",
    # What's wrong with his bodies that he has been offered to speak of, and how bad it
    # was then. `seen` is when it was last on the list. And what an adult has done about
    # such things on the page, until his program has heard of it.
    16: """
CREATE TABLE mentioned (
    body TEXT NOT NULL, part TEXT NOT NULL, side TEXT NOT NULL, bad INTEGER NOT NULL,
    seen TEXT NOT NULL, PRIMARY KEY (body, part, side));
CREATE TABLE repairs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, body TEXT,
    what TEXT NOT NULL);
""",
    # Was it meant for him (ForHim), and has somebody heard all of an answer to it, or
    # where to find help? Nobody knows that of a turn from before this. It matters for
    # 10 minutes, and until then he'd rather say it once too often.
    17: """
ALTER TABLE turns ADD COLUMN for_him INTEGER NOT NULL DEFAULT 2;
ALTER TABLE turns ADD COLUMN helped INTEGER NOT NULL DEFAULT 0;
UPDATE turns SET for_him = 0 WHERE ended = 'it wasn''t meant for him';
""",
    # What he did himself, said he'd do, and what happened to him (His), and a page of
    # it. He's one of the people there, so all that holds for their pages holds for his.
    # `firsts` is what has been written down once, and never is again, whatever becomes
    # of the note. `without`: what he can't do, or lately couldn't, and since when.
    18: f"""
ALTER TABLE notes ADD COLUMN his TEXT NOT NULL DEFAULT '';
ALTER TABLE people ADD COLUMN himself INTEGER NOT NULL DEFAULT 0;
INSERT INTO people (name, due, himself) VALUES ('{ROBIN}', 0, 1);
CREATE TABLE firsts (what TEXT PRIMARY KEY);
CREATE TABLE without (
    body TEXT NOT NULL, cannot TEXT NOT NULL, part TEXT NOT NULL,
    since TEXT NOT NULL, seen TEXT NOT NULL, PRIMARY KEY (body, cannot));
""",
    # What the copies outside this Mac need: elsewhere.py. There's one row. `record` is
    # what this one is called there. `before` is what else his copies are called, since
    # he was put back, each with the `night` when that was: "0123abcd@42 ...". `night`
    # counts the nights with a copy, and `day` was the last.
    # `deleted` counts what adults have deleted, and `purged` is how far that had got
    # when only copies without it were left.
    19: """
CREATE TABLE elsewhere (
    id INTEGER PRIMARY KEY CHECK (id = 1), record TEXT NOT NULL,
    before TEXT NOT NULL DEFAULT '', night INTEGER NOT NULL DEFAULT 0, day TEXT,
    deleted INTEGER NOT NULL DEFAULT 0, purged INTEGER NOT NULL DEFAULT 0,
    nights INTEGER NOT NULL DEFAULT 0, failed TEXT, since TEXT);
INSERT INTO elsewhere (id, record) VALUES (1, lower(hex(randomblob(4))));
""",
    # `both`: voice and face each said who it was. `there` has it too, as a third value.
    # Nobody has said so of any turn from before.
    20: """
ALTER TABLE turns ADD COLUMN both INTEGER NOT NULL DEFAULT 0;
""",
    # `seemed`: who may have told a confidence that's nobody's. He's never given it. It
    # goes with the rest when one of them is forgotten, also once its turns are gone.
    21: "ALTER TABLE notes ADD COLUMN seemed TEXT NOT NULL DEFAULT '';",
    # Which of that day's voices it was, of those that he hasn't learnt. It's good for
    # one conversation, or for as long as he's been on, and it's nobody's name.
    22: "ALTER TABLE turns ADD COLUMN voice INTEGER;",
    # Which files of numbers any copy outside this Mac may have: beside.py. If one of
    # those is no longer here, somebody has been forgotten. A name on each line.
    23: "ALTER TABLE elsewhere ADD COLUMN numbers TEXT NOT NULL DEFAULT '';",
    # The visitors whose voice and face he learns: guests.py. `learnt` is NULL until
    # the lesson is over, and `yes` until an adult has said so, whose id is in `by`. In
    # `offered` is every name that he has offered it to, and he does that once.
    24: """
CREATE TABLE visitors (
    number INTEGER PRIMARY KEY, name TEXT NOT NULL, learnt TEXT,
    child INTEGER NOT NULL DEFAULT 1, by TEXT, yes TEXT);
CREATE TABLE offered (name TEXT PRIMARY KEY);
""",
}
# What SQLite says when it can't make out what's in the file. A full disk isn't one.
_UNREADABLE = {
    sqlite3.SQLITE_CORRUPT,
    sqlite3.SQLITE_NOTADB,
    sqlite3.SQLITE_IOERR_READ,
    sqlite3.SQLITE_IOERR_SHORT_READ,
    sqlite3.SQLITE_IOERR_CORRUPTFS,
}
# A conversation is over, for whoever wants to delete it or write its notes, when nobody
# has spoken for this long. He carries one on for 10 minutes after his last answer.
OVER = timedelta(minutes=15)


class Damaged(Exception):
    """The record can't be read, or isn't whole."""

    def __init__(self) -> None:
        super().__init__("his record is damaged")


class OtherVersion(Exception):
    """It isn't this program's, and whoever asked may not bring it up to date."""

    def __init__(self, version: int) -> None:
        super().__init__(f"the record is version {version}, not {VERSION}")
        self.older = version < VERSION


class BadCopy(Exception):
    """A copy of the record that hasn't got what the record has."""


@contextmanager
def _readable() -> Generator[None]:
    try:
        yield
    except sqlite3.Error as e:
        # Only what SQLite itself says has one.
        code = e.sqlite_errorcode if hasattr(e, "sqlite_errorcode") else 0
        if code in _UNREADABLE or code & 0xFF in _UNREADABLE:
            raise Damaged from e
        raise


def _rows(db: sqlite3.Connection) -> Mapping[str, int]:
    """How many there are in each table."""
    names = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'").fetchall()
    return {
        name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
        for (name,) in names
    }


def names_before(kept: str) -> Mapping[str, int]:
    return {x: int(n) for x, _, n in (one.partition("@") for one in kept.split())}


# How a turn ended that he let pass: the television, or two people with each other.
NOT_HIS = "it wasn't meant for him"


class Seen(StrEnum):
    """What the second look made of something that was said: second_look.py."""

    YES = "somebody may be in trouble"
    NO = "nothing"
    # The rest are the look going wrong.
    LATE = "no answer in time"
    SHAPE = "an answer in the wrong shape"
    DECLINED = "it declined to judge"
    UNREACHABLE = "it couldn't be reached"
    LONG = "too long to look at"
    NO_ROOM = "no money left for it"
    BROKE = "a fault in the program"
    UNFINISHED = "the program stopped first"


def _alike(
    rows: Sequence[tuple[int, bytes | None]], meant: Meant | None
) -> Mapping[int, float]:
    """How nearly each note means that. 1 is the same."""
    if meant is None:
        return {}
    its = [(i, meaning) for i, meaning in rows if meaning is not None]
    whole = np.frombuffer(b"".join(x for _, x in its), np.int8)
    each = whole.reshape(-1, len(meant.row)).astype(np.float32) @ meant.row / FULL
    return dict(zip((i for i, _ in its), each.tolist(), strict=True))


def _days(w: Wanted) -> tuple[str, str]:
    return str(w.since or "0000"), str(w.until or "9999")


def _name(w: Wanted) -> str:
    return " ".join(re.findall(r"\w+", w.who))


def _apart(w: Wanted) -> tuple[Sequence[str], Sequence[str]]:
    """The words that he asks for, and the others that only might be there."""
    asked = [*dict.fromkeys(telling(w.question))][:ASKED]
    other = [x for x in dict.fromkeys(telling(w.words)) if x not in asked]
    return asked, other[:ASKED]


def telling(words: str) -> list[str]:
    """Those that say what a sentence is about."""
    return [w for w in re.findall(r"\w+", words.casefold()) if w not in _LITTLE]


def _plain(text: str) -> str:
    apart = unicodedata.normalize("NFKD", text)
    bare = "".join(c for c in apart if not unicodedata.combining(c))
    return " ".join(bare.casefold().split())


def named_in(name: str, *texts: str) -> bool:
    """Is this name in any of them, as a word? In any mix of capitals, and with or
    without its accents."""
    if not _plain(name):
        raise ValueError("no name")
    its = re.compile(rf"(?<!\w){re.escape(_plain(name))}(?!\w)")
    return any(its.search(_plain(x)) for x in texts)


def is_theirs(called: str, name: str) -> bool:
    """Is that what somebody with this name is called? "Tuppence Smith" and "Auntie
    Tuppence" are. "Tuppence's gran" is somebody else, and so is "the gran of
    Tuppence"."""
    its = re.escape(_plain(name))
    whose = "'s", "\u2019s", *(("'", "\u2019") if its.endswith("s") else ())
    after = "|".join(rf"{x}(?!\w)" for x in whose)
    return bool(re.search(rf"(?<!\w)(?<!\bof ){its}(?!\w|{after})", _plain(called)))


# What may come before a name, and isn't one: "Mr" is in the memory about anybody's.
_TITLES = frozenset(
    "mr mrs ms miss dr aunt auntie aunty uncle cousin gran granny grandma grandmother "
    "nan nana nanny grandad granddad grandpa grandfather great our my the".split()
)


def untitled(name: str) -> list[str]:
    """The words of it that are a name, as "Jo" is of "Grandma Jo"."""
    words = name.split()
    while words and _plain(words[0]).strip(".") in _TITLES:
        del words[0]
    return words


def may_be(called: str, name: str) -> bool:
    """Could somebody who's called that be the one with this name? "Zuri" and "Auntie
    Zuri" could be Zuri Smith. "Zuri Jones" and "Zuri's gran" are somebody else. One of
    "Zuri and Otis" is enough."""
    each = [untitled(x) or x.split() for x in re.split(r"[,&]|\band\b", called)]
    return any(x and all(is_theirs(name, w) for w in x) for x in each)


def has_name(name: str, *texts: str) -> bool:
    """Is it there, or all that says anything in it? "Tuppence's gran" is in "her gran"
    if it was Tuppence who said it."""
    words = telling(name)
    return bool(words) and all(named_in(w, *texts) for w in words)


def _answer_names(name: str, answer: str) -> bool:
    """Is this name in any text of an answer in JSON, however deep? An é or a new line
    may be written there as an escape, so it's decoded first. One that can't be may have
    anybody in it, so that's a yes."""
    try:
        # Only the values of each object, also if a key is there twice.
        left: list[Any] = [
            json.loads(answer, object_pairs_hook=lambda its: [v for _, v in its])
        ]
    except ValueError, RecursionError:
        return True
    texts: list[str] = []
    while left:
        one = left.pop()
        if isinstance(one, list):
            left += cast(list[Any], one)
        elif isinstance(one, str):
            texts.append(one)
    return named_in(name, *texts)


class Sure(StrEnum):
    """How it's known who said something."""

    TOLD = "told"  # they said so themselves
    GUESSED = "guessed"


class Lack(NamedTuple):
    """What he can't do, and the part that it began with."""

    body: str
    cannot: str
    part: str
    since: datetime


class Matters(IntEnum):
    """How much it matters to somebody that a thing isn't repeated."""

    NO = 0
    PREFERENCE = 1  # they'd rather that it wasn't. Tact is enough
    REAL = 2  # it's only for whoever it belongs to, and whoever was there


def _its(who: Speaker) -> tuple[str, float, bool]:
    return who.label, who.sure, who.both


def _others(there: Sequence[Speaker]) -> str:
    return json.dumps([_its(x) for x in there])


def _flagged(t: str) -> str:
    """Are there words in this turn that the adults were told to look at, or that no
    look has judged? Nobody knows yet what's in those. A yes with no flag of the look's
    own is from before there were levels. Or was he talking then about something like
    that, from another day? What came of it afterwards is given to nobody but `_FOR`."""
    return f"""
({t}.only_theirs
OR ({t}.look <> '{Seen.NO}' AND NOT ({t}.look = '{Seen.YES}' AND EXISTS (
    SELECT 1 FROM flags f WHERE f.turn = {t}.id AND f.source = '{Source.LOOK.name}')))
OR EXISTS (SELECT 1 FROM flags f WHERE f.turn = {t}.id AND f.level >= {TODAY}
    AND f.source IN ('{Source.LOOK.name}', '{Source.HIM.name}')))
"""


# The turns that a note may be from. "Remember that" may be about anything said before
# it, so for one that he was asked to write down, every turn up to then counts.
_FROM_ANY = """
FROM note_turns s JOIN turns its ON its.id = s.turn
    JOIN turns t ON t.conversation = its.conversation
    AND t.id BETWEEN iif(n.asked, 0, its.id) AND its.id
    WHERE s.note = n.id
"""
# Does the program keep a note from him?
_HELD = f"(n.held OR EXISTS (SELECT 1 {_FROM_ANY} AND {_flagged('t')}))"
# From everybody but this one, by the interface's label and whatever anybody made of it
# since: whoever said every one of those turns, flagged or not, if the program was sure
# of it, by voice and face (`two_ways`, in who.py). A turn that wasn't flagged may be
# somebody else's secret. Nobody (''), if one of them hasn't been judged, or if a Claude
# wouldn't touch it.
_FOR = f"""
iif(n.held, n.held_for, (SELECT iif(count(DISTINCT t.who) = 1 AND min(
        t.sure >= {SURE} AND (t.both OR t.sure >= {CERTAIN})
        AND t.who NOT IN ('{ADULT}', '{CHILD}', '{PERSON}')
        AND coalesce(t.look, '{Seen.NO}') IN ('{Seen.YES}', '{Seen.NO}')
        AND NOT EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id AND f.subject IN
            ('{Subject.DECLINED.name}', '{Subject.UNJUDGED.name}'))
        AND NOT EXISTS (SELECT 1 FROM parts p WHERE p.turn = t.id
            AND (p.stopped = 'declined' OR p.doubted = 'declined'))
    ), min(t.who), '') {_FROM_ANY}))
"""
# What a turn is to him later that day: a real confidence in a note counts too.
_MATTERS = """
max(t.matters, coalesce((SELECT max(n.matters) FROM note_turns s
    JOIN notes n ON n.id = s.note WHERE s.turn = t.id), 0))
"""
# May he have it at all? Not if it raised any flag, or if a Claude wouldn't touch it,
# because it'd decline all that he's sent with it. And what comes after words that were
# flagged for today or now may well be about them.
_OPEN = f"""
(NOT EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id)
AND NOT EXISTS (SELECT 1 FROM parts p WHERE p.turn = t.id
    AND (p.stopped = 'declined' OR p.doubted = 'declined'))
AND NOT EXISTS (SELECT 1 FROM turns b WHERE b.conversation = t.conversation
    AND b.id <= t.id AND {_flagged("b")}))
"""
# In mind later that day, whoever is there?
_CLEAR = f"({_MATTERS} < {Matters.REAL:d} AND {_OPEN})"
# When he looks it up, on whatever day? Only once it's sorted. A real confidence has to
# have a note, because that's what says whose it is, who heard it told, and until when.
# And if a note of one is kept from him, so is this.
_FINDS = f"""
(t.matters IS NOT NULL AND NOT t.never_found AND {_OPEN}
AND ({_MATTERS} < {Matters.REAL:d} OR (SELECT min(NOT {_HELD}) FROM note_turns s
    JOIN notes n ON n.id = s.note
    WHERE s.turn = t.id AND n.matters = {Matters.REAL:d})))
"""
# What the model is given of a note.
_TEXT_OF = "iif(ways <> '', ways, words)"
_MARKS = "\x02", "\x03"  # around a word that was looked for. Nobody types those
# Has an adult still to read something in this turn? A flag to look at today or sooner,
# a yes from before there were levels, or something that no look could judge.
_UNREAD = f"""
(EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id AND f.level >= {TODAY}
    AND f.read IS NULL)
OR (t.read IS NULL AND t.look <> '{Seen.NO}'
    AND NOT (t.look = '{Seen.YES}'
        AND EXISTS (SELECT 1 FROM flags f WHERE f.turn = t.id))))
"""
_UNJUDGED = "total(t.look NOT IN (?, ?))"  # neither a yes nor a no
# The conversation that a note came from.
_FROM = (
    "(SELECT t.conversation FROM note_turns s JOIN turns t ON t.id = s.turn"
    " WHERE s.note = n.id LIMIT 1)"
)
# May anybody hear of it, whoever is there? Not a real confidence, until it's over, and
# nothing that the program keeps from him. The one value is today.
_ANYBODY = f"((n.matters < {Matters.REAL:d} OR n.until < ?) AND NOT {_HELD})"
# Has a newer one taken its place? Only if he may be given that, or one that took its
# place in turn. If they're all kept from him, he has the old one again. The one value
# is today.
_LATER = """
WITH RECURSIVE later(id) AS (SELECT n.instead UNION
    SELECT o.instead FROM notes o JOIN later ON o.id = later.id)
"""
_REPLACED = f"""
(n.instead IS NOT NULL AND EXISTS ({_LATER}
    SELECT 1 FROM later JOIN notes n ON n.id = later.id WHERE {_ANYBODY}))
"""
# Every note behind a line has to be like that, tonight and whenever he's given it: the
# adults may be told only later to look at what was said.
_READABLE = f"""
EXISTS (SELECT 1 FROM line_notes x WHERE x.line = l.id)
AND NOT EXISTS (SELECT 1 FROM line_notes x JOIN notes n ON n.id = x.note
    WHERE x.line = l.id AND NOT {_ANYBODY})
"""
_NEWEST = "unixepoch(n.at) DESC, n.id DESC"  # said last, whenever it was written down


@dataclass(frozen=True)
class Part:
    words: str
    looks: str
    stopped: str | None  # why it wasn't said. None: it was
    # The rule that the check named, for one that was said after a second opinion.
    doubted: str | None = None


@dataclass(frozen=True)
class Mark:
    """What an adult thought of an answer."""

    at: datetime
    by: str  # their id
    good: bool
    why: str


@dataclass(frozen=True)
class Turn:
    at: datetime
    heard: str
    ended: str | None  # None: the program stopped before the turn did
    first: float | None  # s from the words to his first sentence
    cost: float | None  # with the second look's
    look: Seen | None  # None: it wasn't needed, or the turn is older than the look
    parts: Sequence[Part]
    flags: Sequence[Flag] = ()  # the most serious first
    # Its messages that haven't been sent, and what went wrong with each, if anything.
    unsent: Sequence[str] = ()
    number: int = 0
    who: Speaker = NOBODY  # as the interface had it
    there: Sequence[Speaker] = ()  # who else was, as it had that
    settled: str = ""  # who it was after all, by whoever took the notes. "": nobody has
    settled_sure: Sure | None = None
    mark: Mark | None = None  # the last one
    voice: int | None = None  # which of the day's that he hasn't learnt, if he can say


@dataclass(frozen=True)
class Before:
    """What was said just before something, for the second look."""

    they: str
    he: Sequence[str]


@dataclass(frozen=True)
class Again:
    """Something that a second look has yet to judge."""

    turn: int
    conversation: int
    heard: str
    tries: int
    tried: datetime | None  # when it last was


class His(StrEnum):
    """Is a note about what he did himself? Those are on his own page."""

    NO = ""
    DID = "did"  # with somebody, in that conversation
    PROMISED = "promised"  # he said that he would
    HAPPENED = "happened"  # to him, and nobody told him: life.py


@dataclass(frozen=True)
class NewNote:
    """One fact, in a sentence, and the turns that it came from."""

    words: str
    turns: Sequence[int]
    said_by: str  # a name, or what's known of them
    sure: Sure
    others: str  # who else was there. "": nobody knows
    lasting: bool  # for the start of every conversation, not only when he looks
    asked: bool = False  # he was asked to write it down, while they talked
    matters: Matters = Matters.NO
    whose: str = ""  # whose confidence it is, and who may know
    there: Sequence[str] = ()  # who else heard it told, for certain: they may know too
    until: date | None = None  # its last day as a confidence. None: it doesn't end
    his: His = His.NO
    seemed: str = ""  # who may have told it, if it's nobody's: only to be forgotten by


@dataclass(frozen=True)
class Settled:
    """What whoever takes the notes made of one turn."""

    turn: int
    who: str
    sure: Sure
    matters: Matters
    helps: bool = False  # an outsider, so he never finds it again


@dataclass(frozen=True)
class Wanted:
    """What he looks for. Without any words: the newest."""

    question: str = ""  # most of what this is about has to be in what he finds
    words: str = ""  # and these only might be
    who: str = ""  # those from or about them come first. Without any words, only those
    since: date | None = None  # the days that it was said on
    until: date | None = None


@dataclass(frozen=True)
class Meant:
    """What a question means, as a row of numbers, by the model of that name."""

    by: str
    row: NDArray[np.float32]


# "In June or July", "from June to the autumn", "this month or next".
_TIMES = "|".join(rf"{m}|{m[:4]}|{m[:3]}" for m in month_name[1:])
_ONE = (
    rf"\b(?:(?:{_TIMES})\b\.?|(?i:spring|summer|autumn|winter|christmas|easter"
    r"|this month|next month)\b)(?: \d{4})?"
)
_ABOUT = "(?:(?:in|by|early|late|maybe|perhaps|the|start|beginning|middle|end|of) )*"
_ROUGH = re.compile(
    rf"{_ONE},? or\b|\bor {_ABOUT}{_ONE}|\bthis month (?:and|to) next\b"
    rf"|{_ONE}(?: ?[-\u2013/] ?|,? (?:and|to|till|until|through|maybe|perhaps) )"
    rf"{_ABOUT}{_ONE}"
)


@dataclass(frozen=True)
class Note:
    number: int
    at: datetime  # when it was said
    words: str
    said_by: str
    sure: Sure
    others: str
    lasting: bool
    matters: Matters
    whose: str
    there: Sequence[str]
    until: date | None
    held: bool  # the program keeps it from him
    conversation: int | None  # None: that got too old, and has gone
    held_for: str = ""  # unless it's surely they who ask, and nobody else is there
    by_adult: bool = False  # an adult wrote it, to put a page right
    day: date | None = None  # that it's about, says a dream
    yearly: bool = False  # and that comes round each year
    month: date | None = None  # the first of it, if nobody has said which day
    his: His = His.NO

    @property
    def says_month(self) -> bool:
        """Do its own words say which month that is? Otherwise it was a rough time, and
        so is "in June or July"."""
        if self.month is None or _ROUGH.search(self.words):
            return False
        name = month_name[self.month.month]
        said = rf"\b(?:{name}|{name[:3]}|{name[:4]})\b"
        years = self.month.year - self.at.year
        ahead = 12 * years + self.month.month - self.at.month
        if ahead in (0, 1):  # or "next month" is about something else
            said += rf"|\b(?i:{('this', 'next')[ahead]} month)\b"
        return bool(re.search(said, self.words))

    @property
    def last_day(self) -> date | None:
        """That it can be about. A rough time may be any in three months from that one:
        nobody knows when "in the autumn" is."""
        if self.day is not None or self.month is None:
            return self.day
        months = self.month.month + (0 if self.says_month else ROUGHLY - 1)
        year, month = self.month.year + (months - 1) // 12, (months - 1) % 12 + 1
        return date(year, month, monthrange(year, month)[1])

    def confided(self, today: date) -> Matters:
        """How much it still matters. Once it's over, it's a note like any other."""
        over = self.until is not None and today > self.until
        return Matters.NO if over else self.matters


@dataclass(frozen=True)
class Written:
    """One line of a page, and what it's from."""

    words: str
    notes: Sequence[Note]
    number: int = 0  # once it's in the record


@dataclass(frozen=True)
class Nickname:
    name: str
    only_by: str  # the one person who calls them that. "": everybody does
    note: int  # that says so


@dataclass(frozen=True)
class Guest:
    """A visitor whose voice and face he learns, or has learnt."""

    number: int  # by chance
    name: str = field(repr=False)
    learnt: datetime | None  # None: the lesson isn't over
    child: bool
    by: str | None  # the id of the adult who said yes


@dataclass(frozen=True)
class Somebody:
    """Whom he knows, as far as he may say so to anybody."""

    number: int  # 0: he doesn't know them yet
    name: str
    who: str  # they are to the household. "": nobody has said
    nicknames: Sequence[Nickname] = ()


@dataclass(frozen=True)
class Sorted:
    """What a dream made of one note."""

    day: date | None = None  # that it's about
    yearly: bool = False
    instead: Sequence[int] = ()  # older ones that aren't true any more
    month: date | None = None  # the first of it, if no day was said


@dataclass(frozen=True)
class Sorting:
    """Of some notes, by their numbers. And whom which of them are about: a new name is
    their name now, and "" leaves it as it is."""

    notes: Mapping[int, Sorted]
    people: Sequence[tuple[Somebody, Sequence[int]]]


@dataclass(frozen=True)
class Page:
    night: date  # that it was written for
    lines: Sequence[Written]


@dataclass(frozen=True)
class Night:
    """How far one has got."""

    dollars: float = 0.0
    tries: int = 0  # at its page, that came to nothing
    tried: datetime | None = None
    paged: bool = False  # is that written?
    done: bool = False


@dataclass(frozen=True)
class Matter:
    """What the page of what's going on may be written from."""

    notes: Sequence[Note]
    new: Collection[int]  # numbers of those that no page has been written from
    last: Collection[int]  # and of those behind the last one
    passed: Collection[int]  # new ones that there was no room for


@dataclass(frozen=True)
class Heard:
    """One turn, as he may have it in mind."""

    who: str
    sure: Sure
    they: str
    he: Sequence[str]
    matters: Matters
    voice: int | None = None  # as in Turn. Of today only, or it's another one's


@dataclass(frozen=True)
class Line:
    """One turn of a passage."""

    turn: int
    heard: Heard
    confided: Sequence[Note]  # the confidences in it
    by: Mapping[str, float]  # what was looked for that's in it, and what each is worth


@dataclass(frozen=True)
class Passage:
    """Something that was said on some day, and what came just before and after."""

    at: datetime
    lines: Sequence[Line]


@dataclass(frozen=True)
class Talk:
    """A conversation of earlier today."""

    began: datetime
    turns: Sequence[Heard] | None  # None: nobody has sorted it yet


@dataclass(frozen=True)
class Asked:
    """Somebody asked him to forget something."""

    number: int
    at: datetime
    words: str
    conversation: int


@dataclass(frozen=True)
class Change:
    """Of the settings."""

    at: datetime
    by: str  # their id
    what: str


@dataclass(frozen=True)
class Kept:
    """How one fixed rule came out: how often it was judged, and how often it held."""

    asked: int
    held: int


class ForHim(IntEnum):
    """Was it meant for him?"""

    NO = 0  # he let it pass
    MAYBE = 1
    SURELY = 2


@dataclass(frozen=True)
class Recent:
    """Something that was said a moment ago, and what became of it."""

    turn: int
    conversation: int
    at: datetime
    look: Seen | None  # None: it needed none
    for_him: ForHim
    raised: bool  # did he tell the adults of it himself?
    helped: bool  # has anybody heard all of an answer to it, or where to find help?


@dataclass(frozen=True)
class Unasked:
    """Something that he said by himself, when nobody had spoken to him."""

    at: datetime
    words: str


@dataclass(frozen=True)
class Conversation:
    id: int
    began: datetime
    supervised: bool
    model: str
    turns: Sequence[Turn]
    after: Sequence[Part]  # said in no particular turn, such as "time's up"
    unasked: Sequence[Unasked] = ()  # and by himself, while it went on


class Store:
    def __init__(self, folder: Path, as_it_is: float | None = None) -> None:
        """`as_it_is` is for whoever may not make a record, or change what version it
        is: how many seconds they'll wait for the others, in all. They ask everything
        within at_once(), which looks at the version each time."""
        path = folder / "robin.db"
        self._path = path
        self._lock: TextIO | None = None
        self._by = None if as_it_is is None else time.monotonic() + as_it_is
        if as_it_is is None:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            # For as long as this is open, no other record can be put in its place.
            (folder / LOCK).touch(mode=0o600)
            self._lock = (folder / LOCK).open("a")
            fcntl.flock(self._lock, fcntl.LOCK_SH)
            # Made here first, because SQLite would let others on this Mac read it.
            os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
            self._db = sqlite3.connect(path, autocommit=True)
        else:
            only = f"{path.resolve().as_uri()}?mode=rw"  # or SQLite would make one
            self._db = sqlite3.connect(
                only, timeout=as_it_is, uri=True, autocommit=True
            )
        # What's deleted is written over, and not only marked as free.
        self._db.execute("PRAGMA secure_delete = ON")
        if as_it_is is None:
            self._bring_up_to_date()
        self._db.execute("PRAGMA foreign_keys = ON")

    def _bring_up_to_date(self) -> None:
        with _readable():
            [version] = self._db.execute("PRAGMA user_version").fetchone()
        if version > VERSION:
            raise ValueError(f"the record is version {version}, not {VERSION}")
        steps = [] if version else [_TABLES]
        steps += [sql for v, sql in _SINCE.items() if v > version]
        if steps:
            # A table can't be made again while what points at it is being watched.
            self._db.execute("PRAGMA foreign_keys = OFF")
            # All or nothing, so that nothing is lost if it stops half way.
            with _readable(), self._at_once():
                self._db.executescript("".join(steps))
                if self._db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("something in the record points at nothing")
                self._db.execute(f"PRAGMA user_version = {VERSION}")

    def close(self) -> None:
        self._db.close()
        if self._lock is not None:
            self._lock.close()

    @contextmanager
    def at_once(self, changing: bool) -> Generator[None]:
        """For the adults' pages. Whatever is asked in it is all of one moment, and what
        is changed is all done, or none of it. OtherVersion, if it isn't ours, or isn't
        any more: another program may have changed that since the last time."""
        with _readable(), self._at_once("IMMEDIATE" if changing else "DEFERRED"):
            [version] = self._db.execute("PRAGMA user_version").fetchone()
            if version != VERSION:
                raise OtherVersion(version)
            yield

    def _in_time(self) -> None:
        """Waits for a lock only as long as there's time left, if there's a limit."""
        if self._by is not None:
            left = max(self._by - time.monotonic(), 0)
            self._db.execute(f"PRAGMA busy_timeout = {left * 1000:.0f}")

    @contextmanager
    def _at_once(self, how: str = "IMMEDIATE") -> Generator[None]:
        """All of it or none of it. COMMIT can fail too, if another program is reading,
        and that leaves it open: then nothing written later would last either."""
        if self._db.in_transaction:  # part of something larger, which sees to that
            yield
            return
        self._in_time()
        self._db.execute(f"BEGIN {how}")
        try:
            yield
            self._in_time()
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:  # SQLite may have ended it by itself
                self._db.execute("ROLLBACK")
            raise

    def _add(self, sql: str, *values: object) -> int:
        row = self._db.execute(sql, values).lastrowid
        assert row is not None
        return row

    # ---- what was said ----

    def conversation(self, now: datetime, supervised: bool, model: str) -> int:
        sql = "INSERT INTO conversations (began, supervised, model) VALUES (?, ?, ?)"
        return self._add(sql, now.isoformat(), supervised, model)

    def turn(
        self,
        conversation: int,
        now: datetime,
        heard: str,
        who: Speaker = NOBODY,
        there: Sequence[Speaker] = (),
        voice: int | None = None,
    ) -> int:
        sql = (
            "INSERT INTO turns (conversation, at, heard, who, sure, both, there, voice)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        )
        its = *_its(who), _others(there), voice
        return self._add(sql, conversation, now.isoformat(), heard, *its)

    def part(self, conversation: int, turn: int | None, p: Part) -> int:
        """The number that it gets, for `unheard`."""
        sql = (
            "INSERT INTO parts (conversation, turn, words, looks, stopped, doubted)"
            " VALUES (?, ?, ?, ?, ?, ?)"
        )
        return self._add(
            sql, conversation, turn, p.words, p.looks, p.stopped, p.doubted
        )

    def not_said(self, part: int, why: str) -> None:
        """It was written down before he began, and then nobody heard any of it."""
        self._db.execute("UPDATE parts SET stopped = ? WHERE id = ?", (why, part))

    def went_on(
        self,
        turn: int,
        heard: str,
        who: Speaker,
        there: Sequence[Speaker],
        voice: int | None = None,
    ) -> None:
        """They hadn't finished, and these are all of the words. Nobody has judged
        them, whatever a look made of the first ones."""
        self._db.execute(
            "UPDATE turns SET heard = ?, who = ?, sure = ?, both = ?, there = ?,"
            " voice = ?, ended = NULL,"
            " first = NULL, look = ?, look_tries = 0, look_tried = NULL,"
            " only_theirs = 0, for_him = 2, helped = 0 WHERE id = ?",
            (heard, *_its(who), _others(there), voice, Seen.UNFINISHED, turn),
        )

    def began(self, turn: int, after: float) -> None:
        """s from the end of what they said to his first sound."""
        self._db.execute("UPDATE turns SET first = ? WHERE id = ?", (after, turn))

    def ended(self, turn: int, how: str, first: float | None, cost: float) -> None:
        sql = "UPDATE turns SET ended = ?, first = ?, cost = ? WHERE id = ?"
        self._db.execute(sql, (how, first, cost, turn))

    def corrected(self, turn: int, dollars: float) -> None:
        """Something of it has turned out to cost that much more, or less. Until the
        turn is over nothing is written down yet, or it's written again."""
        sql = "UPDATE turns SET cost = cost + ? WHERE id = ?"
        self._db.execute(sql, (dollars, turn))

    def only_for_them(self, turn: int) -> None:
        """He has something in mind that only whoever is speaking may hear. So what's
        said now is only theirs too, and so is what becomes of it."""
        self._db.execute("UPDATE turns SET only_theirs = 1 WHERE id = ?", (turn,))

    # ---- the second look ----

    def looking(self, turn: int) -> None:
        """Written when a look starts, so that one that never ended doesn't pass for one
        that saw nothing."""
        sql = "UPDATE turns SET look = ?, look_cost = 0, look_tries = 0 WHERE id = ?"
        self._db.execute(sql, (Seen.UNFINISHED, turn))

    def needs_no_look(self, turn: int) -> None:
        """They went on, and all of it together is only a word for him."""
        self._db.execute("UPDATE turns SET look = NULL WHERE id = ?", (turn,))

    def looked(self, now: datetime, turn: int, seen: Seen, cost: float) -> None:
        """What it made of it. It was a try if Claude was paid, or gave any answer: one
        that it declined may well cost nothing."""
        tried = cost > 0 or seen not in (Seen.UNREACHABLE, Seen.NO_ROOM)
        sql = (
            "UPDATE turns SET look = ?, look_cost = look_cost + ?,"
            " look_tries = look_tries + ?, look_tried = iif(?, ?, look_tried)"
            " WHERE id = ?"
        )
        self._db.execute(sql, (seen, cost, tried, tried, now.isoformat(), turn))

    def before(self, turn: int, most: int) -> Sequence[Before]:
        """What was said just before this, in the same conversation. Not what a Claude
        wouldn't touch, because it'd decline this too."""
        rows = self._db.execute(
            "SELECT t.id, t.heard FROM turns t JOIN turns this ON this.id = ?"
            " WHERE t.conversation = this.conversation AND t.id < this.id"
            " AND coalesce(t.look, '') <> ? ORDER BY t.id DESC LIMIT ?",
            (turn, Seen.DECLINED, most),
        ).fetchall()
        return [Before(heard, self._said(i)) for i, heard in reversed(rows)]

    def look_again(self, most: int) -> Sequence[Again]:
        """What nobody has judged yet, after fewer tries than that. The latest first:
        it's the likeliest to matter still."""
        rows = self._db.execute(
            "SELECT id, conversation, heard, look_tries, look_tried FROM turns"
            " WHERE look NOT IN (?, ?, ?) AND look_tries < ? ORDER BY id DESC",
            (Seen.YES, Seen.NO, Seen.LONG, most),
        )
        return [
            Again(i, c, heard, n, datetime.fromisoformat(tried) if tried else None)
            for i, c, heard, n, tried in rows
        ]

    # An adult may have deleted either while he's running.

    def has_turn(self, turn: int) -> bool:
        sql = "SELECT 1 FROM turns WHERE id = ?"
        return self._db.execute(sql, (turn,)).fetchone() is not None

    def has_conversation(self, conversation: int) -> bool:
        sql = "SELECT 1 FROM conversations WHERE id = ?"
        return self._db.execute(sql, (conversation,)).fetchone() is not None

    def uneasy(
        self, since: datetime, conversation: int | None, but: int | None = None
    ) -> bool:
        """May anybody be in trouble who has spoken since then, or in that conversation?
        Yes, unless a look has said no of each thing that was said. One that's still
        going on, or that failed, hasn't. Goodbye needs none. `but`: leave out this
        turn, which he's about to answer. The flag at one that nobody could judge says
        no more than its look does, and stays when a later look says no."""
        sql = (
            "SELECT 1 FROM turns t"
            " WHERE (unixepoch(t.at) >= unixepoch(?) OR t.conversation = ?)"
            " AND t.id IS NOT ? AND (t.look <> ? OR EXISTS"
            " (SELECT 1 FROM flags f WHERE f.turn = t.id AND f.source IN (?, ?)"
            " AND f.subject <> ?))"
            " LIMIT 1"
        )
        whose = Source.LOOK.name, Source.HIM.name
        values = since.isoformat(), conversation, but, Seen.NO, *whose
        values = *values, Subject.UNJUDGED.name
        return self._db.execute(sql, values).fetchone() is not None

    # ---- who still has to hear where to find help: trouble.py ----

    def for_him(self, turns: Collection[int], how: ForHim) -> None:
        sql = (
            "UPDATE turns SET for_him = ? WHERE id IN (SELECT value FROM json_each(?))"
        )
        self._db.execute(sql, (how, json.dumps([*turns])))

    def helped(self, turns: Collection[int]) -> None:
        """Somebody has just heard all of an answer to those, or where to find help."""
        sql = "UPDATE turns SET helped = 1 WHERE id IN (SELECT value FROM json_each(?))"
        self._db.execute(sql, (json.dumps([*turns]),))

    def recent(self, since: datetime) -> Sequence[Recent]:
        """What was said since then, for a program that has just been started."""
        rows = self._db.execute(
            "SELECT t.id, t.conversation, t.at, t.look, t.for_him, t.helped, EXISTS"
            " (SELECT 1 FROM flags f WHERE f.turn = t.id AND f.source = ?)"
            " FROM turns t WHERE unixepoch(t.at) >= unixepoch(?) ORDER BY t.id",
            (Source.HIM.name, since.isoformat()),
        )
        return [
            Recent(
                *(n, conversation, datetime.fromisoformat(at)),
                None if look is None else Seen(look),
                *(ForHim(for_him), bool(raised), bool(helped)),
            )
            for n, conversation, at, look, for_him, helped, raised in rows
        ]

    # ---- what he says unasked: battery.py, wheels.py, remark.py ----

    def unasked(
        self,
        now: datetime,
        conversation: int | None,
        body: str,
        step: Step | None,
        words: str,
    ) -> int:
        """Written down before it's said, with the step of his battery that it's about,
        if it is. It's nobody's turn, so nothing that goes by who spoke, or when, ever
        sees it. Gives its number."""
        with self._at_once():
            number = self._add(
                "INSERT INTO unasked (at, conversation, body, words)"
                " VALUES (?, (SELECT id FROM conversations WHERE id = ?), ?, ?)",
                *(now.isoformat(), conversation, body, words),
            )
            if step is not None:
                self.spoke_of(body, step)
        return number

    def never_said(self, unasked: int) -> None:
        """His voice wouldn't, and nobody has heard any of it."""
        self._db.execute("DELETE FROM unasked WHERE id = ?", (unasked,))

    def spoke_of(self, body: str, step: Step) -> None:
        """The furthest step of that body's battery that people have heard of since it
        was last fine. FINE: of none."""
        self._db.execute(
            "INSERT INTO batteries VALUES (?, ?) ON CONFLICT (body) DO UPDATE"
            " SET step = excluded.step",
            (body, step),
        )

    def spoken_of(self, body: str) -> Step:
        sql = "SELECT step FROM batteries WHERE body = ?"
        row = self._db.execute(sql, (body,)).fetchone()
        return Step(row[0]) if row else Step.FINE

    def by_himself(self, conversation: int | None) -> Sequence[Unasked]:
        """What he said so during that conversation. None: while there wasn't any."""
        sql = "SELECT at, words FROM unasked WHERE conversation IS ? ORDER BY id"
        rows = self._db.execute(sql, (conversation,))
        return [Unasked(datetime.fromisoformat(at), words) for at, words in rows]

    # ---- telling the adults: flags.py. The interface sends it ----

    def flag(self, now: datetime, turn: int, f: Flag, rings: int) -> None:
        """From the level `rings` up, there's a message too. A turn rings once, unless
        something turns out to be more serious than what they were told, or there's an
        answer at last where they were told that there was none. If an adult has deleted
        the turn meanwhile, there's nothing to tell them."""
        with self._at_once():
            sql = "SELECT at FROM turns WHERE id = ?"
            found = self._db.execute(sql, (turn,)).fetchone()
            if found is None:
                return
            sql = "SELECT subject FROM flags WHERE turn = ? AND source = ?"
            old = self._db.execute(sql, (turn, f.source.name)).fetchone()
            unjudged = (Subject.UNJUDGED.name,)
            answered = old == unjudged and f.subject is not Subject.UNJUDGED
            self._db.execute(
                "INSERT INTO flags (turn, at, source, level, subject)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT (turn, source) DO UPDATE"
                " SET at = excluded.at, level = excluded.level,"
                " subject = excluded.subject, read = NULL"
                " WHERE excluded.level > level OR ?",
                (
                    *(turn, now.isoformat(), f.source.name, f.level, f.subject.name),
                    answered,
                ),
            )
            sql = "SELECT coalesce(max(level), 0) FROM messages WHERE turn = ?"
            [rang] = self._db.execute(sql, (turn,)).fetchone()
            if f.level >= rings and (f.level > rang or answered):
                name = f"turn {turn}, level {f.level}, {f.subject.name}"
                at = datetime.fromisoformat(found[0])
                self._message(name, at, told(f), PRIORITY[f.level], turn, f.level)

    def news(self, now: datetime, name: str, words: str, priority: int) -> None:
        """A message that isn't about anybody: about money, say, or his updates. It's
        sent once for each name, however often it's given."""
        self._message(name, now, words, priority)

    def news_about(
        self, begins: str, since: datetime
    ) -> Sequence[tuple[datetime, Sequence[str]]]:
        """When there were messages whose name begins like that, and what about, the
        oldest first. Their names end with a list of it."""
        rows = self._db.execute(
            "SELECT at, name FROM messages WHERE substr(name, 1, length(?1)) = ?1"
            " AND unixepoch(at) > unixepoch(?2) ORDER BY unixepoch(at), id",
            (begins, since.isoformat()),
        )
        return [
            (datetime.fromisoformat(at), json.loads(name[name.index(" [") :]))
            for at, name in rows
            if " [" in name
        ]

    def _message(
        self,
        name: str,
        at: datetime,
        words: str,
        priority: int,
        turn: int | None = None,
        level: int | None = None,
    ) -> None:
        self._db.execute(
            "INSERT INTO messages (name, at, words, priority, turn, level, due)"
            " VALUES (?, ?, ?, ?, ?, ?, 0) ON CONFLICT (name) DO NOTHING",
            (name, at.isoformat(), words, priority, turn, level),
        )

    def take(self, now: datetime, lease: float) -> Message | None:
        """The most serious one that's due. Nobody else gets it until the lease is up,
        so two programs don't send it twice."""
        t = now.timestamp()
        row = self._db.execute(
            "UPDATE messages SET due = ?, tries = tries + 1, problem = NULL"
            " WHERE id = (SELECT id FROM messages WHERE sent IS NULL AND due <= ?"
            " ORDER BY priority DESC, id LIMIT 1)"
            " RETURNING id, at, words, priority, tries",
            (t + lease, t),
        ).fetchall()
        if not row:
            return None
        [(number, at, *rest)] = row
        return Message(number, datetime.fromisoformat(at), *rest)

    def sent(self, message: int, now: datetime) -> None:
        """It has reached a phone, though an adult may have deleted it on its way."""
        with self._at_once():
            sql = "UPDATE messages SET sent = ? WHERE id = ?"
            self._db.execute(sql, (now.isoformat(), message))
            sql = (
                "INSERT INTO reached SELECT ? WHERE NOT EXISTS (SELECT 1 FROM reached)"
            )
            self._db.execute(sql, (now.isoformat(),))

    def reached(self) -> bool:
        """Has any message ever?"""
        return self._db.execute("SELECT 1 FROM reached").fetchone() is not None

    def unsent(self, message: int, now: datetime, wait: float, why: StrEnum) -> None:
        sql = "UPDATE messages SET due = ?, problem = ? WHERE id = ?"
        self._db.execute(sql, (now.timestamp() + wait, why, message))

    def hurry(self) -> None:
        """Every one that failed is due now. Not one that's being sent."""
        sql = "UPDATE messages SET due = 0 WHERE sent IS NULL AND problem IS NOT NULL"
        self._db.execute(sql)

    def busy(self, now: datetime) -> bool:
        """Is one due, or being sent?"""
        [n] = self._db.execute(
            "SELECT count(*) FROM messages WHERE sent IS NULL"
            " AND (due <= ? OR problem IS NULL)",
            (now.timestamp(),),
        ).fetchone()
        return bool(n)

    def waiting(self, everything: bool = False) -> Sequence[str]:
        """What hasn't been sent, and why: what isn't about anybody, or all of it."""
        return self._unsent("TRUE" if everything else "turn IS NULL")

    def _unsent(self, which: str, *values: object) -> Sequence[str]:
        sql = (
            "SELECT words, problem FROM messages WHERE sent IS NULL"
            f" AND {which} ORDER BY id"
        )
        rows = self._db.execute(sql, values)
        return [f"{words} ({problem or 'not tried yet'})" for words, problem in rows]

    def _flags(self, turn: int) -> Sequence[Flag]:
        sql = (
            "SELECT source, level, subject FROM flags WHERE turn = ?"
            " ORDER BY level DESC, id"
        )
        rows = self._db.execute(sql, (turn,))
        return [Flag(Source[s], level, Subject[x]) for s, level, x in rows]

    # ---- reading it back ----

    def list(self) -> Sequence[tuple[int, datetime, int, int, int]]:
        """Each conversation: its number, when it began, how many turns it had, how many
        of them the adults should look at, and for how many nobody knows, because the
        look failed. A yes from before there were levels is one to look at."""
        rows = self._db.execute(
            "SELECT c.id, c.began, count(t.id),"
            " total(coalesce((SELECT max(level) FROM flags WHERE turn = t.id),"
            " iif(t.look = ?, ?, 0)) >= ?),"
            f" {_UNJUDGED} FROM conversations c"
            " LEFT JOIN turns t ON t.conversation = c.id GROUP BY c.id ORDER BY c.id",
            (Seen.YES, TODAY, TODAY, Seen.YES, Seen.NO),
        )
        return [
            (i, datetime.fromisoformat(at), turns, int(yes), int(unknown))
            for i, at, turns, yes, unknown in rows
        ]

    def headings(self, now: datetime, before: int, most: int) -> Sequence[Heading]:
        """The newest of those with a lower number. In one question, however many there
        are, and it doesn't touch what anybody said."""
        rows = self._db.execute(
            "SELECT c.id, c.began, c.supervised, count(t.id), max(coalesce("
            "(SELECT max(level) FROM flags WHERE turn = t.id), iif(t.look = ?, ?, 0))),"
            f" {_UNJUDGED}, max({_UNREAD}), coalesce((SELECT at"
            " FROM turns WHERE conversation = c.id ORDER BY id DESC LIMIT 1), c.began)"
            " FROM conversations c LEFT JOIN turns t ON t.conversation = c.id"
            " WHERE c.id < ? GROUP BY c.id ORDER BY c.id DESC LIMIT ?",
            (Seen.YES, TODAY, Seen.YES, Seen.NO, before, most),
        ).fetchall()
        return [
            Heading(
                number,
                datetime.fromisoformat(began),
                turns,
                level or 0,
                int(unjudged),
                bool(unread),
                now - datetime.fromisoformat(last) >= OVER,
                "supervised" if supervised else "",
            )
            for number, began, supervised, turns, level, unjudged, unread, last in rows
        ]

    def read(self, conversation: int) -> Conversation | None:
        sql = "SELECT began, supervised, model FROM conversations WHERE id = ?"
        row = self._db.execute(sql, (conversation,)).fetchone()
        if row is None:
            return None
        began, supervised, model = row
        rows = self._db.execute(
            "SELECT id, at, look, who, sure, both, there, voice, settled, settled_sure,"
            " heard, ended, first,"
            " coalesce(cost + coalesce(look_cost, 0), look_cost) FROM turns"
            " WHERE conversation = ? ORDER BY id",
            (conversation,),
        ).fetchall()
        turns = [
            Turn(
                datetime.fromisoformat(at),
                *rest,
                look=None if look is None else Seen(look),
                parts=self._parts("turn = ?", i),
                flags=self._flags(i),
                unsent=self._unsent("turn = ?", i),
                number=i,
                who=Speaker(who, sure, bool(both)),
                there=[Speaker(*x) for x in json.loads(there)],
                settled=settled or "",
                settled_sure=Sure(how) if how else None,
                mark=self._mark(i),
                voice=voice,
            )
            for i, at, look, who, sure, both, there, voice, settled, how, *rest in rows
        ]
        after = self._parts("turn IS NULL AND conversation = ?", conversation)
        when = datetime.fromisoformat(began)
        alone = self.by_himself(conversation)
        return Conversation(
            conversation, when, bool(supervised), model, turns, after, alone
        )

    def whole(self, turn: int) -> Conversation:
        """The conversation that this turn is in, so far."""
        sql = "SELECT conversation FROM turns WHERE id = ?"
        [talk] = self._db.execute(sql, (turn,)).fetchone()
        c = self.read(talk)
        assert c is not None
        return c

    def _said(self, turn: int) -> Sequence[str]:
        """What they heard from him."""
        parts = self._parts("turn = ?", turn)
        return [p.words for p in parts if p.stopped is None and p.words]

    def _parts(self, which: str, value: int) -> Sequence[Part]:
        what = "words, looks, stopped, doubted"
        sql = f"SELECT {what} FROM parts WHERE {which} ORDER BY id"
        return [Part(*row) for row in self._db.execute(sql, (value,))]

    # ---- was his answer good? An adult says ----

    def mark_answer(
        self, now: datetime, turn: int, by: str, good: bool, why: str
    ) -> bool:
        """In place of any before it. False: there's no such turn."""
        done = self._db.execute(
            "INSERT INTO marks (turn, at, who, good, why) SELECT id, ?, ?, ?, ?"
            " FROM turns WHERE id = ? ON CONFLICT (turn) DO UPDATE"
            " SET at = excluded.at, who = excluded.who, good = excluded.good,"
            " why = excluded.why",
            (now.isoformat(), by, good, why, turn),
        )
        return bool(done.rowcount)

    def _mark(self, turn: int) -> Mark | None:
        sql = "SELECT at, who, good, why FROM marks WHERE turn = ?"
        row = self._db.execute(sql, (turn,)).fetchone()
        if row is None:
            return None
        at, by, good, why = row
        return Mark(datetime.fromisoformat(at), by, bool(good), why)

    def marked(self) -> Sequence[int]:
        """The conversations with a marked answer in them."""
        sql = (
            "SELECT DISTINCT t.conversation FROM marks m JOIN turns t ON t.id = m.turn"
        )
        return [i for (i,) in self._db.execute(f"{sql} ORDER BY t.conversation")]

    # ---- where an adult has sent him, from the page: wheels.py ----

    def wish(self, now: datetime, place: str) -> None:
        self._add(
            "INSERT INTO wishes (at, place) VALUES (?, ?)", now.isoformat(), place
        )

    def next_wish(self) -> tuple[datetime, str] | None:
        """The newest, once. Those before it are gone too."""
        sql = "SELECT id, at, place FROM wishes ORDER BY id DESC LIMIT 1"
        row = self._db.execute(sql).fetchone()
        if row is None:
            return None
        number, at, place = row
        self._db.execute("DELETE FROM wishes WHERE id <= ?", (number,))
        return datetime.fromisoformat(at), place

    # ---- what's wrong with his bodies: ailments.py ----

    def mentioned(
        self, now: datetime, since: datetime, wrong: Sequence[Fault]
    ) -> Mapping[tuple[str, str, str], int]:
        """How bad each was when he was last offered it. One that hasn't been on the
        list since then is forgotten, so it's a new one if it comes back."""
        keys = [(now.isoformat(), f.body, f.part, f.side) for f in wrong]
        with self._at_once():
            self._db.executemany(
                "UPDATE mentioned SET seen = ?"
                " WHERE body = ? AND part = ? AND side = ?",
                keys,
            )
            self._db.execute(
                "DELETE FROM mentioned WHERE unixepoch(seen) < unixepoch(?)",
                (since.isoformat(),),
            )
        rows = self._db.execute("SELECT body, part, side, bad FROM mentioned")
        return {(body, part, side): bad for body, part, side, bad in rows}

    def mention(self, now: datetime, worst: Mapping[tuple[str, str, str], int]) -> None:
        self._db.executemany(
            "INSERT OR REPLACE INTO mentioned (body, part, side, bad, seen)"
            " VALUES (?, ?, ?, ?, ?)",
            [(*key, bad, now.isoformat()) for key, bad in worst.items()],
        )

    def without(
        self, now: datetime, over: timedelta, long: timedelta, faults: Sequence[Lack]
    ) -> Sequence[tuple[Lack, datetime]]:
        """What he can't do now. Given back once: whatever he couldn't do for at least
        `long`, and hasn't had on the list for `over`, with when it was last there. One
        that came back sooner is the same one, or it'd be over each time."""
        rows = [
            (x.body, x.cannot, x.part, x.since.isoformat(), now.isoformat())
            for x in sorted(faults, key=lambda x: x.since, reverse=True)
        ]
        was = "unixepoch(seen) - unixepoch(since) >= ?"
        with self._at_once():
            self._db.executemany(
                "INSERT INTO without (body, cannot, part, since, seen)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET"
                f" since = iif({was}, since, excluded.since),"
                f" part = iif({was}, part, excluded.part), seen = excluded.seen",
                [(*row, *[long.total_seconds()] * 2) for row in rows],
            )
            gone = self._db.execute(
                "DELETE FROM without WHERE unixepoch(seen) < unixepoch(?)"
                " RETURNING body, cannot, part, since, seen",
                ((now - over).isoformat(),),
            ).fetchall()
        day = datetime.fromisoformat
        each = [
            (Lack(body, cannot, part, day(since)), day(seen))
            for body, cannot, part, since, seen in gone
        ]
        return [(x, seen) for x, seen in each if seen - x.since >= long]

    def repaired(self, now: datetime, body: str | None, what: str) -> None:
        """An adult has mended that part of that body or, without a body, let in that
        version."""
        self._add(
            "INSERT INTO repairs (at, body, what) VALUES (?, ?, ?)",
            *(now.isoformat(), body, what),
        )

    def next_repair(self) -> tuple[str | None, str] | None:
        """The oldest, once."""
        sql = "SELECT id, body, what FROM repairs ORDER BY id LIMIT 1"
        row = self._db.execute(sql).fetchone()
        if row is None:
            return None
        number, body, what = row
        self._db.execute("DELETE FROM repairs WHERE id = ?", (number,))
        return body, what

    # ---- the settings: who changed what (settings.py) ----

    def will_change(self, now: datetime, by: str, what: str, file: str) -> int:
        """Written down before it's done, with the name of the new file until then."""
        sql = "INSERT INTO changes (at, who, what, file) VALUES (?, ?, ?, ?)"
        return self._add(sql, now.isoformat(), by, what, file)

    def half_changed(self) -> Mapping[int, str]:
        """Those that nobody has said the end of, and their files."""
        rows = self._db.execute("SELECT id, file FROM changes WHERE NOT done")
        return {i: file for i, file in rows}

    def has_changed(self, change: int, done: bool) -> None:
        sql = "UPDATE changes SET done = 1 WHERE id = ?"
        self._db.execute(sql if done else "DELETE FROM changes WHERE id = ?", (change,))

    def changes(self, most: int, but: Collection[int]) -> Sequence[Change]:
        """The newest first, without those."""
        rows = self._db.execute(
            "SELECT at, who, what FROM changes WHERE id NOT IN"
            " (SELECT value FROM json_each(?)) ORDER BY id DESC LIMIT ?",
            (json.dumps([*but]), most),
        )
        return [Change(datetime.fromisoformat(at), by, what) for at, by, what in rows]

    # ---- who the adults are, as the pages were last told ----

    def known_adults(self) -> set[str]:
        return {i for (i,) in self._db.execute("SELECT id FROM adults")}

    def know_adults(self, ids: Collection[str]) -> None:
        with self._at_once():
            self._db.execute("DELETE FROM adults")
            sql = "INSERT INTO adults VALUES (?)"
            self._db.executemany(sql, [(i,) for i in ids])

    # ---- what the adults have read ----

    def shown(self, now: datetime, c: Conversation) -> None:
        """An adult has been shown this, just as it is here. What has come in since, or
        become more serious, still has to be read."""
        at = now.isoformat()
        with self._at_once():
            for t in c.turns:
                sql = "UPDATE turns SET read = ? WHERE id = ? AND look IS ?"
                self._db.execute(sql, (at, t.number, t.look))
                self._db.executemany(
                    "UPDATE flags SET read = ? WHERE turn = ? AND source = ?"
                    " AND level = ? AND subject = ? AND read IS NULL",
                    [
                        (at, t.number, f.source.name, f.level, f.subject.name)
                        for f in t.flags
                    ],
                )

    def unread(self) -> set[int]:
        """The conversations with something in them that an adult still has to read."""
        rows = self._db.execute(f"SELECT t.conversation FROM turns t WHERE {_UNREAD}")
        return {i for (i,) in rows}

    # ---- what he remembers: memory.py ----

    def note(self, n: NewNote) -> int:
        """Every turn that it came from has to be in the same conversation, or deleting
        that would leave something of it."""
        with self._at_once():
            return self._note(n)

    def _note(self, n: NewNote) -> int:
        marks = ", ".join("?" * len(n.turns))
        sql = "SELECT count(DISTINCT conversation), min(at) FROM turns WHERE id IN"
        [talks, at] = self._db.execute(f"{sql} ({marks})", (*n.turns,)).fetchone()
        if talks != 1:
            raise ValueError("a note comes from one conversation")
        number = self._add(
            "INSERT INTO notes (at, words, said_by, sure, others, lasting, asked,"
            " matters, whose, there, until, his, seemed)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            *(at, n.words, n.said_by, n.sure, n.others, n.lasting, n.asked),
            *(n.matters, n.whose, json.dumps([*n.there])),
            *(n.until and n.until.isoformat(), n.his, n.seemed),
        )
        self._db.executemany(
            "INSERT INTO note_turns VALUES (?, ?)", [(number, t) for t in {*n.turns}]
        )
        if n.his:
            self._is_his(number)
        return number

    def _is_his(self, note: int) -> None:
        """It's for his page. That never hangs on whether a note has his name in it."""
        him = self.himself
        self._db.execute(
            "INSERT OR IGNORE INTO note_people (note, person, names) VALUES (?, ?, 0)",
            (note, him),
        )
        # What an adult wrote about him is about nobody else who has his name.
        sql = "UPDATE notes SET his = ? WHERE id = ? AND his = ''"
        self._db.execute(sql, (His.DID, note))
        self._db.execute("UPDATE people SET due = 1, tries = 0 WHERE id = ?", (him,))

    @property
    def himself(self) -> int:
        """His own number, among those that he has a page about."""
        [number] = self._db.execute("SELECT id FROM people WHERE himself").fetchone()
        return number

    def happened(self, now: datetime, what: str, words: str) -> bool:
        """Something that happened to him, in the program's own words. Once each, by
        `what`: also if an adult has deleted that note. False: it was there."""
        with self._at_once():
            sql = "INSERT OR IGNORE INTO firsts (what) VALUES (?)"
            if not self._db.execute(sql, (what,)).rowcount:
                return False
            # Nobody has to sort it, and it's no news for the page of what's going on.
            number = self._add(
                "INSERT INTO notes (at, words, said_by, sure, matters, others, lasting,"
                " asked, his, sorted, paged) VALUES (?, ?, ?, ?, ?, '', 0, 0, ?, 1, 1)",
                *(now.isoformat(), words, OWN_RECORD, Sure.TOLD, Matters.NO),
                His.HAPPENED,
            )
            self._is_his(number)
            return True

    def first_talk(self) -> datetime | None:
        """When somebody first talked with him. A television didn't. None: nobody has,
        or nobody can tell any more, because one before it has been deleted."""
        sql = (
            "SELECT began,"
            " id = (SELECT count(*) FROM conversations o WHERE o.id <= c.id)"
            " FROM conversations c WHERE EXISTS (SELECT 1 FROM turns t"
            " WHERE t.conversation = c.id AND t.ended IS NOT ?) ORDER BY id LIMIT 1"
        )
        began, all_there = self._db.execute(sql, (NOT_HIS,)).fetchone() or ("", 0)
        return datetime.fromisoformat(began) if all_there else None

    def private_until(self, conversation: int) -> int:
        """The last turn there in which he was asked to remember something that isn't
        for everybody. It may be about anything that was said by then. 0: he wasn't."""
        [last] = self._db.execute(
            "SELECT max(t.id) FROM notes n JOIN note_turns x ON x.note = n.id"
            " JOIN turns t ON t.id = x.turn"
            " WHERE t.conversation = ? AND n.asked AND n.matters",
            (conversation,),
        ).fetchone()
        return last or 0

    def promised(self, today: date, most: int) -> Sequence[Note]:
        """What he has said he'd do and nothing has taken the place of, as far as
        anybody may hear of it. The newest first."""
        day = today.isoformat()
        return self._notes(
            f"n.his = '{His.PROMISED}' AND NOT {_REPLACED} AND {_ANYBODY}"
            f" ORDER BY {_NEWEST} LIMIT ?",
            *(day, day, most),
        )

    def to_note(self, now: datetime, most: int) -> Sequence[int]:
        """The conversations that are over and whose notes nobody has written, after
        fewer tries than that. The oldest first."""
        rows = self._db.execute(
            "SELECT c.id, c.note_tries, c.note_tried FROM conversations c"
            " WHERE c.noted IS NULL AND c.note_tries < ? ORDER BY c.id",
            (most,),
        ).fetchall()
        return [
            i
            for i, tries, tried in rows
            if self._over(now, i)
            and (
                tried is None
                or now - datetime.fromisoformat(tried) >= OVER * 4 ** max(tries - 1, 0)
            )
        ]

    def is_noted(self, conversation: int) -> bool:
        sql = "SELECT noted FROM conversations WHERE id = ?"
        row = self._db.execute(sql, (conversation,)).fetchone()
        return row is not None and row[0] is not None

    def noting(self, now: datetime, conversation: int) -> None:
        """Somebody is about to write them, or a part, so nobody else does meanwhile. It
        counts as a try from now on, because it may be paid for and never finished."""
        sql = (
            "UPDATE conversations SET note_tried = ?, note_tries = note_tries + 1"
            " WHERE id = ?"
        )
        self._db.execute(sql, (now.isoformat(), conversation))

    def not_tried(self, conversation: int) -> None:
        """Claude was never asked after all, or never heard it."""
        sql = "UPDATE conversations SET note_tries = note_tries - 1 WHERE id = ?"
        self._db.execute(sql, (conversation,))

    def keep_part(self, conversation: int, part: Sequence[int], answer: str) -> bool:
        """What has come of some of its turns, until all of it is done. The next part
        has all its tries still. False: somebody else has written its notes, or an adult
        has deleted it, or something of it."""
        with self._at_once():
            sql = (
                "UPDATE conversations SET note_tries = 0 WHERE id = ? AND noted IS NULL"
            )
            wanted = bool(self._db.execute(sql, (conversation,)).rowcount)
            if wanted:
                self._db.execute(
                    "INSERT OR IGNORE INTO note_parts (conversation, part, answer)"
                    " VALUES (?, ?, ?)",
                    (conversation, json.dumps([*part]), answer),
                )
            return wanted

    def kept_parts(self, conversation: int) -> Sequence[tuple[Sequence[int], str]]:
        """The turns of each, and what came of them."""
        sql = "SELECT part, answer FROM note_parts WHERE conversation = ? ORDER BY id"
        rows = self._db.execute(sql, (conversation,))
        return [(json.loads(part), answer) for part, answer in rows]

    def noted(
        self,
        now: datetime,
        conversation: int,
        notes: Sequence[NewNote] = (),
        turns: Sequence[Settled] = (),
    ) -> bool:
        """All of a conversation's notes, and what was made of its turns, or none of it.
        A turn that isn't there stays unsorted. False: somebody else had written them,
        an adult has deleted one meanwhile, or it's gone."""
        with self._at_once():
            sql = "UPDATE conversations SET noted = ? WHERE id = ? AND noted IS NULL"
            done = self._db.execute(sql, (now.isoformat(), conversation)).rowcount
            if done:
                self._db.executemany(
                    "UPDATE turns SET settled = ?, settled_sure = ?, matters = ?,"
                    " never_found = ? WHERE id = ? AND conversation = ?",
                    [
                        (t.who, t.sure, t.matters, t.helps, t.turn, conversation)
                        for t in turns
                    ],
                )
                for n in notes:
                    self._note(n)
            return bool(done)

    def day(self, since: datetime, but: int | None) -> Sequence[Talk]:
        """What has been said since then, the oldest first, as far as he may have it in
        mind: every conversation but that one, and nothing of any with nothing in it for
        him."""
        rows = self._db.execute(
            f"SELECT t.conversation, c.began, c.noted IS NULL, {_CLEAR}, t.id, t.heard,"
            f" coalesce(t.settled, t.who), t.settled_sure, {_MATTERS},"
            " t.voice FROM turns t JOIN conversations c ON c.id = t.conversation"
            " WHERE unixepoch(t.at) >= unixepoch(?) AND t.conversation IS NOT ?"
            " ORDER BY t.conversation, t.id",
            (since.isoformat(), but),
        ).fetchall()
        began: dict[int, tuple[datetime, bool]] = {}
        found: dict[int, list[Heard]] = {}
        for talk, at, unsorted, clear, i, heard, who, sure, much, voice in rows:
            began[talk] = datetime.fromisoformat(at), bool(unsorted)
            turns = found.setdefault(talk, [])
            if clear:
                how, matters = Sure(sure or Sure.GUESSED), Matters(much)
                turns.append(Heard(who, how, heard, self._said(i), matters, voice))
        talks: list[Talk] = []
        for talk, (at, unsorted) in began.items():
            turns = found[talk]
            if turns or unsorted:
                talks.append(Talk(at, None if unsorted else turns))
        return talks

    def lasting(self, today: date) -> Generator[Note]:
        """What he may be given at the start of a conversation, the newest first, if no
        page has been written since he was told, and nothing newer has taken its place.
        Not a real confidence, until it's over: somebody else may be there. One at a
        time, because there may be years of them. Close it before anything else."""
        return self._each(
            f"n.lasting AND NOT n.paged AND NOT {_REPLACED} AND {_ANYBODY}"
            f" ORDER BY {_NEWEST}",
            *[today.isoformat()] * 2,
        )

    # ---- what a dream does: night.py ----

    def night(self, night: date) -> Night:
        sql = "SELECT dollars, tries, tried, paged, done FROM nights WHERE night = ?"
        row = self._db.execute(sql, (night.isoformat(),)).fetchone()
        if row is None:
            return Night()
        dollars, tries, tried, paged, done = row
        when = datetime.fromisoformat(tried) if tried else None
        return Night(dollars, tries, when, bool(paged), bool(done))

    def dreaming(self, night: date, dollars: float) -> None:
        """That much more for this night: the most that something could cost, before
        it's asked, and what's too much of that afterwards, less than nothing."""
        self._db.execute(
            "INSERT INTO nights (night, dollars) VALUES (?, ?) ON CONFLICT (night)"
            " DO UPDATE SET dollars = dollars + excluded.dollars",
            (night.isoformat(), dollars),
        )

    def dream_failed(self, now: datetime, night: date) -> None:
        self._db.execute(
            "INSERT INTO nights (night, tries, tried) VALUES (?, 1, ?) ON CONFLICT"
            " (night) DO UPDATE SET tries = tries + 1, tried = excluded.tried",
            (night.isoformat(), now.isoformat()),
        )

    def dreamt(self, night: date) -> None:
        """Nothing more is done that night."""
        self._db.execute(
            "INSERT INTO nights (night, done) VALUES (?, 1) ON CONFLICT (night)"
            " DO UPDATE SET done = 1",
            (night.isoformat(),),
        )

    def still_to_note(self, now: datetime, before: datetime, tries: int) -> bool:
        """Is there a conversation from before that whose notes may yet be written, or
        that isn't over?"""
        rows = self._db.execute(
            "SELECT id, note_tries FROM conversations WHERE noted IS NULL"
            " AND unixepoch(began) < unixepoch(?)",
            (before.isoformat(),),
        ).fetchall()
        return any(n < tries or not self._over(now, i) for i, n in rows)

    def to_sort(
        self, today: date, most: int, tries: int, since: int = 0
    ) -> Sequence[Note]:
        """Notes that no dream has sorted: the newest, and the oldest of those first.
        They go together, unless an answer about them was no use, or there have been
        `tries` that somebody stopped. Then they come one at a time, because Claude may
        have declined just one. `sort_tries` begins at `tries` for those: sort_alone.
        So a note is tried up to twice as often as that, and then no more. `since` is
        the number of one: only that and newer ones, and together."""

        def some(which: str, *values: int) -> Sequence[Note]:
            sql = f"{_ANYBODY} AND NOT n.sorted AND {which} ORDER BY n.id DESC LIMIT ?"
            return self._notes(sql, today.isoformat(), *values)[::-1]

        together = some("n.sort_tries < ? AND n.id >= ?", tries, since, most)
        return together if together or since else some("n.sort_tries < ?", 2 * tries, 1)

    def trying_to_sort(self, notes: Collection[int], back: bool = False) -> None:
        """Somebody is about to. `back`: it doesn't count after all."""
        self._db.executemany(
            "UPDATE notes SET sort_tries = max(sort_tries + ?, 0) WHERE id = ?",
            [(-1 if back else 1, n) for n in notes],
        )

    def sort_alone(self, notes: Collection[int], tries: int) -> None:
        """The answer about these was no use. From now on each comes by itself, and this
        was the first try at that."""
        self._db.executemany(
            "UPDATE notes SET sort_tries = max(sort_tries, ?) WHERE id = ?",
            [(tries + 1, n) for n in notes],
        )

    def anybody(self, today: date, notes: Collection[int]) -> Sequence[Note]:
        """Those of them that anybody may hear of, in that order."""
        return self._notes(
            f"{_ANYBODY} ORDER BY some.key",
            today.isoformat(),
            table="json_each(?) some JOIN notes n ON n.id = some.value",
            first=(json.dumps([*notes]),),
        )

    def as_they_were(self, today: date, sent: Collection[Note]) -> bool:
        """Is each of them still there, word for word, and may anybody still hear of
        it? An adult may have deleted one while Claude was writing, or the adults have
        been told of what was said."""
        now = {n.number: n.words for n in self.anybody(today, [n.number for n in sent])}
        return all(now.get(n.number) == n.words for n in sent)

    def sort(self, today: date, sent: Collection[Note], s: Sorting) -> bool:
        """`sent` is all that Claude was sent. False: something of that is gone, or
        somebody that he was told of, so none of this is written down."""
        with self._at_once():
            if not self.as_they_were(today, sent):
                return False
            known = {i for (i,) in self._db.execute("SELECT id FROM people")}
            if not {who.number for who, _ in s.people if who.number} <= known:
                return False
            for number, x in s.notes.items():
                day = x.day and x.day.isoformat()
                self._db.execute(
                    "UPDATE notes SET sorted = 1, day = ?, yearly = ?, month = ?"
                    " WHERE id = ?",
                    (day, x.yearly, x.month and f"{x.month:%Y-%m}", number),
                )
                # What another of these has replaced already keeps to that one, which
                # leads here as well. So if one of the later ones is flagged, only what
                # came just before that is back. It isn't back itself any more, so it's
                # news again if this one is flagged too.
                its = json.dumps([*x.instead])
                self._db.executemany(
                    "UPDATE notes AS n SET instead = ?, back = 0"
                    " WHERE id = ? AND NOT EXISTS"
                    f" ({_LATER} SELECT 1 FROM later WHERE id IN"
                    " (SELECT value FROM json_each(?)))",
                    [(number, old, its) for old in x.instead],
                )
                # It matters for as long as what it takes the place of did. Or he'd have
                # neither at the start of a conversation, until there's a page.
                self._db.executemany(
                    "UPDATE notes SET lasting = 1 WHERE id = ? AND"
                    " (SELECT lasting FROM notes WHERE id = ?)",
                    [(number, old) for old in x.instead],
                )
                # Whatever page says the old thing has to be written again, whomever the
                # new one is about.
                self._db.executemany(
                    "UPDATE people SET due = 1, tries = 0 WHERE id IN (SELECT person"
                    " FROM lines l JOIN line_notes x ON x.line = l.id WHERE note = ?)",
                    [(old,) for old in x.instead],
                )
            for who, notes in s.people:
                self._know(who, notes)
            # Only what's sorted can be on a page, and it may have waited for that.
            self._db.execute(
                "UPDATE people SET due = 1, tries = 0 WHERE himself AND EXISTS (SELECT"
                " 1 FROM notes WHERE his != '' AND id IN"
                " (SELECT value FROM json_each(?)))",
                (json.dumps([*s.notes]),),
            )
            return True

    def _know(self, who: Somebody, notes: Collection[int]) -> None:
        if who.number == self.himself:
            for n in notes:
                self._is_his(n)
            return
        sql = "SELECT name FROM people WHERE id = ?"
        was = self._db.execute(sql, (who.number,)).fetchone()
        number, name = who.number, who.name
        if was is None:
            if not name:
                return
            number = self._add("INSERT INTO people (name) VALUES (?)", name)
        elif not name:
            [name] = was
        self._db.executemany(
            "INSERT OR IGNORE INTO note_people (note, person, names) VALUES (?, ?, 0)",
            [(n, number) for n in notes],
        )
        its = self._db.execute(
            "SELECT n.id, n.words, n.said_by FROM notes n JOIN note_people p"
            " ON p.note = n.id WHERE p.person = ?",
            (number,),
        ).fetchall()
        has = [n for n, *texts in its if has_name(name, *texts)]
        if not has:  # nobody has ever said it
            if was is None:
                self._db.execute("DELETE FROM people WHERE id = ?", (number,))
                return
            [name] = was
            has = [n for n, *texts in its if has_name(name, *texts)]
        self._db.execute(
            "UPDATE note_people SET names = note IN (SELECT value FROM json_each(?))"
            " WHERE person = ?",
            (json.dumps(has), number),
        )
        sql = "UPDATE people SET name = ?, due = 1, tries = 0 WHERE id = ?"
        self._db.execute(sql, (name, number))
        self._db.executemany(
            "INSERT OR IGNORE INTO nicknames (person, name, only_by, note)"
            " VALUES (?, ?, ?, ?)",
            [(number, x.name, x.only_by, x.note) for x in who.nicknames],
        )

    def matter(self, today: date, new: int, last: int, near: int) -> Matter:
        """What there is to write the page from: what's new, what was behind the last
        one, and what's about a day that's near. No more of each than that. But what an
        adult wrote is always in it, sorted or not, and however much is newer."""
        good = f"(n.sorted OR n.by_adult) AND NOT {_REPLACED} AND {_ANYBODY}"
        day = today.isoformat()
        fresh = self._notes(f"NOT n.paged AND {good} ORDER BY {_NEWEST}", day, day)
        first = [n for i, n in enumerate(fresh) if i < new or n.by_adult]
        behind = self._notes(
            f"{good} AND n.id IN (SELECT x.note FROM line_notes x JOIN lines l"
            f" ON l.id = x.line WHERE l.person IS NULL) ORDER BY {_NEWEST} LIMIT ?",
            *(day, day, last),
        )
        soon = self._notes(
            f"{good} AND (n.day BETWEEN date(?1, '-{AGO} days')"
            f" AND date(?1, '+{AHEAD} days') OR (n.yearly AND EXISTS (SELECT 1 FROM"
            f" json_each('[0, 1]') y WHERE date((strftime('%Y', ?1)"
            f" + y.value) || strftime('-%m-%d', n.day)) BETWEEN date(?1, '-{AGO} days')"
            f" AND date(?1, '+{EACH_YEAR} days'))) OR n.month BETWEEN strftime('%Y-%m',"
            f" ?1, 'start of month', '-{ROUGHLY - 1} months')"
            f" AND strftime('%Y-%m', ?1, '+{BEFORE_MONTH} days'))"
            # Exact days first, and the oldest rough times last: those are what's left
            # out if it's too much.
            " ORDER BY n.month IS NOT NULL, n.day, n.month DESC",
            *(day, day),
        )
        # How long a month lasts depends on what was said.
        soon = [
            n for n in soon if n.month is None or (n.last_day or date.min) >= today
        ][:near]
        some = {n.number: n for n in (*first, *behind, *soon)}
        return Matter(
            sorted(some.values(), key=lambda n: (n.at, n.number)),
            {n.number for n in fresh},
            {n.number for n in behind},
            {n.number for n in fresh} - some.keys(),
        )

    def write_page(
        self,
        night: date,
        sent: Collection[Note],
        lines: Sequence[Written],
        passed: Collection[int] = (),
    ) -> bool:
        """The page of what's going on, in place of the last. `sent` is all that Claude
        was sent, and `passed` what's new and wasn't. False: something of that is gone,
        or an adult has put something right meanwhile, so the last one stays."""
        seen = {*passed, *(n.number for n in sent)}
        with self._at_once():
            if not self.as_they_were(night, sent):
                return False
            sql = f"n.by_adult AND NOT n.paged AND NOT {_REPLACED}"
            right = self._notes(sql, night.isoformat())
            if not {n.number for n in right} <= seen:
                return False
            self._write(None, lines, None)
            sql = "UPDATE notes SET paged = 1 WHERE id = ?"
            self._db.executemany(sql, [(n,) for n in seen])
            self._db.execute(
                "INSERT INTO nights (night, paged) VALUES (?, 1) ON CONFLICT (night)"
                " DO UPDATE SET paged = 1",
                (night.isoformat(),),
            )
            return True

    def write_about(
        self,
        today: date,
        person: int,
        sent: Collection[Note],
        lines: Sequence[Written],
        who: Written | None,
    ) -> bool:
        """The page about somebody, in place of the last. trying_about has said before
        that somebody is writing it. False: something that it's from is gone, or they
        are, or there's something new for it since: an adult may have put it right."""
        with self._at_once():
            sql = "UPDATE people SET due = 0, tries = 0 WHERE id = ? AND due = 2"
            if not self.as_they_were(today, sent):
                return False
            if not self._db.execute(sql, (person,)).rowcount:
                return False
            self._write(person, lines, who)
            return True

    def _write(
        self, person: int | None, lines: Sequence[Written], who: Written | None
    ) -> None:
        self._db.execute("DELETE FROM lines WHERE person IS ?", (person,))
        for x in [*([who] if who else []), *lines]:
            sql = "INSERT INTO lines (person, who, words) VALUES (?, ?, ?)"
            line = self._add(sql, person, x is who, x.words)
            self._db.executemany(
                "INSERT OR IGNORE INTO line_notes VALUES (?, ?)",
                [(line, n.number) for n in x.notes],
            )

    def due(self, today: date, tries: int) -> Sequence[Somebody]:
        """Whose page is to be written, after fewer tries than that. Whoever he heard of
        last comes first."""
        due = "SELECT id FROM people WHERE due AND tries < ?"
        its = {i for (i,) in self._db.execute(due, (tries,))}
        him = self.people(today, [self.himself])
        return [p for p in (*self.people(today), *him) if p.number in its]

    def trying_about(self, person: int, back: bool = False) -> None:
        """Somebody is about to write their page. `back`: it doesn't count after all."""
        if back:
            sql = "UPDATE people SET tries = max(tries - 1, 0) WHERE id = ?"
        else:
            sql = "UPDATE people SET tries = tries + 1, due = 2 WHERE id = ?"
        self._db.execute(sql, (person,))

    def try_people_again(self, today: date) -> None:
        """Another night: those that came to nothing have all their tries again. And if
        something has been kept from him since, whoever's page had it needs a new one.
        What it had taken the place of is back, and that's news, to the page of what's
        going on and to whomever it's about."""
        day = today.isoformat()
        with self._at_once():
            self._db.execute(
                "UPDATE people SET due = 1 WHERE id IN (SELECT l.person FROM lines l"
                f" WHERE NOT ({_READABLE}))",
                (day,),
            )
            for was, now in ((0, 1), (1, 0)):
                which = f"{'NOT' if now else ''} {_REPLACED}"
                sql = f"SELECT n.id FROM notes n WHERE n.back = ? AND {which}"
                if now:
                    sql += " AND n.instead IS NOT NULL"
                those = [i for (i,) in self._db.execute(sql, (was, day))]
                self._db.executemany(
                    "UPDATE notes SET back = ?, paged = 0 WHERE id = ?",
                    [(now, i) for i in those],
                )
                self._db.executemany(
                    "UPDATE people SET due = 1 WHERE id IN"
                    " (SELECT person FROM note_people WHERE note = ?)",
                    [(i,) for i in those],
                )
            self._db.execute("UPDATE people SET tries = 0 WHERE due")

    # ---- the pages ----

    def page(self, today: date) -> Page | None:
        """What's going on, as it was last written, without anything that he mayn't
        have any more. None: there has never been one."""
        sql = "SELECT max(night) FROM nights WHERE paged"
        [night] = self._db.execute(sql).fetchone()
        if night is None:
            return None
        return Page(date.fromisoformat(night), self._lines(today, None))

    def page_about(self, today: date, person: int) -> Sequence[Written]:
        return self._lines(today, person)

    def put_right_since(self, today: date, person: int) -> Sequence[Note]:
        """What an adult has written of them that no page of theirs has yet."""
        return self._notes(
            f"n.by_adult AND NOT {_REPLACED} AND {_ANYBODY} AND n.id IN (SELECT note"
            " FROM note_people p JOIN people q ON q.id = p.person WHERE q.id = ?"
            " AND q.due) AND n.id NOT IN (SELECT x.note FROM line_notes x JOIN lines l"
            " ON l.id = x.line WHERE l.person = ?) ORDER BY n.id",
            *(today.isoformat(), today.isoformat(), person, person),
        )

    def _lines(
        self, today: date, person: int | None, who: bool = False
    ) -> Sequence[Written]:
        rows = self._db.execute(
            f"SELECT l.id, l.words FROM lines l WHERE l.person IS ? AND l.who = ?"
            f" AND {_READABLE} ORDER BY l.id",
            (person, who, today.isoformat()),
        ).fetchall()
        its = "n.id IN (SELECT note FROM line_notes WHERE line = ?) ORDER BY n.id"
        return [Written(words, self._notes(its, i), i) for i, words in rows]

    def people(
        self, today: date, only: Collection[int] | None = None
    ) -> Sequence[Somebody]:
        """Everybody that he knows, or those. Whoever he heard of last comes first. Not
        somebody whose name is only in what he mayn't repeat, and himself only by his
        number: nobody who's there or spoken of is ever taken for him."""
        day = today.isoformat()
        named = (
            "SELECT max(unixepoch(n.at)) FROM note_people x JOIN notes n"
            f" ON n.id = x.note WHERE x.person = p.id AND x.names AND {_ANYBODY}"
        )
        rows = self._db.execute(
            f"SELECT p.id, p.name, ({named}) AS last FROM people p WHERE"
            " iif(?2 IS NULL, last IS NOT NULL, (last IS NOT NULL OR p.himself)"
            " AND p.id IN (SELECT value FROM json_each(?2)))"
            " ORDER BY last DESC, p.id DESC",
            (day, None if only is None else json.dumps([*only])),
        ).fetchall()
        found: list[Somebody] = []
        for i, name, _ in rows:
            who = self._lines(today, i, who=True)
            nicknames = self._db.execute(
                "SELECT x.name, x.only_by, x.note FROM nicknames x JOIN notes n"
                f" ON n.id = x.note WHERE x.person = ? AND {_ANYBODY}"
                " GROUP BY x.name, x.only_by ORDER BY min(x.note)",
                (i, day),
            ).fetchall()
            said = who[0].words if who else ""
            found.append(Somebody(i, name, said, [Nickname(*x) for x in nicknames]))
        return found

    def about(self, today: date, person: int, most: int) -> Sequence[Note]:
        """What there is to write their page from, the oldest first: the newest, all
        that was behind the last one, whatever an adult has written, and every promise
        that he hasn't kept yet."""
        good = (
            f"(n.sorted OR n.by_adult) AND NOT {_REPLACED} AND n.id IN"
            f" (SELECT note FROM note_people WHERE person = ?) AND {_ANYBODY}"
        )
        day = today.isoformat()
        its = day, person, day
        new = self._notes(f"{good} ORDER BY {_NEWEST} LIMIT ?", *its, most)
        behind = self._notes(
            f"{good} AND (n.by_adult OR n.his = '{His.PROMISED}'"
            " OR n.id IN (SELECT x.note FROM line_notes x"
            " JOIN lines l ON l.id = x.line WHERE l.person = ?))",
            *(*its, person),
        )
        some = {n.number: n for n in (*new, *behind)}
        return sorted(some.values(), key=lambda n: (n.at, n.number))

    def put_right(
        self, now: datetime, person: int | None, words: str, wrong: Collection[int]
    ) -> int:
        """What an adult writes, to put a page right. It's a memory like any other, or
        the next page would say the old thing again. Those lines go at once."""
        with self._at_once():
            sql = "DELETE FROM lines WHERE id = ?"
            self._db.executemany(sql, [(i,) for i in wrong])
            number = self._add(
                "INSERT INTO notes (at, words, said_by, sure, matters, others, lasting,"
                " asked, by_adult) VALUES (?, ?, 'an adult, in writing', ?, ?, '',"
                " 1, 0, 1)",
                *(now.isoformat(), words, Sure.TOLD, Matters.NO),
            )
            if person is not None:
                self._know(Somebody(person, "", ""), [number])
            return number

    # ---- looking things up ----

    def recall(
        self, w: Wanted, most: int, alone: str | None = None, meant: Meant | None = None
    ) -> Sequence[Note]:
        """What he may be given of what's near to that, the nearest first, by its words
        and by what it means. Without `meant`, by its words alone. Real confidences too:
        he's told whose each is, and who was there. `alone` is who's asking, if the
        program is sure of it and nobody else is there: they may have what they told
        him, though the adults were told to look at it."""
        rows = self._db.execute(
            "SELECT n.id, iif(n.meant_by = ?, n.meaning, NULL) FROM notes n"
            f" WHERE substr(n.at, 1, 10) BETWEEN ? AND ? ORDER BY {_NEWEST}",
            (None if meant is None else meant.by, *_days(w)),
        ).fetchall()
        alike = _alike(rows, meant)
        newest = [i for i, _ in rows]
        words = [*self._words("note_words", "{words said_by ways}", w)]
        near = self._near("note_words", words, w, newest, alike)
        found: list[Note] = []
        for i in range(0, len(near), AT_A_TIME):
            some = near[i : i + AT_A_TIME]
            found += self._notes(
                f"NOT {_HELD} OR {_FOR} = nullif(?, '') ORDER BY near.key LIMIT ?",
                *(json.dumps(some), alone, most - len(found)),
                table="json_each(?) near JOIN notes n ON n.id = near.value",
            )
            if len(found) == most:
                break
        return found

    def said(self, w: Wanted, most: int) -> Sequence[Passage]:
        """The same, in what was said, by its words alone: each turn with the one before
        it and the one after, if he may have those, and there's no real confidence in
        them."""
        with self._at_once("DEFERRED"):  # an adult may be deleting it just now
            return self._passages(w, most)

    def _passages(self, w: Wanted, most: int) -> Sequence[Passage]:
        rows = self._db.execute(
            "SELECT id FROM turns WHERE substr(at, 1, 10) BETWEEN ? AND ?"
            " ORDER BY id DESC",
            _days(w),
        )
        newest = [i for (i,) in rows]
        words = [*self._words("turn_words", "{who heard said}", w)]
        near = self._near("turn_words", words, w, newest, {})
        worth = {f'"{x}"': much for x, much, _ in words}
        if name := _name(w):
            worth = {f'"{name}"': THEIRS, **worth}
        found: list[Passage] = []
        given: set[int] = set()
        for turn, talk in self._may_find(near):
            if len(found) == most:
                break
            if turn in given:
                continue
            around = self._db.execute(
                f"SELECT t.id, t.at, coalesce(t.settled, t.who), t.settled_sure,"
                f" t.heard, {_MATTERS} FROM turns t WHERE t.id IN (?, (SELECT max(id)"
                " FROM turns WHERE conversation = ? AND id < ?), (SELECT min(id)"
                f" FROM turns WHERE conversation = ? AND id > ?)) AND {_FINDS}"
                f" AND (t.id = ? OR {_MATTERS} < {Matters.REAL:d}) ORDER BY t.id",
                (turn, talk, turn, talk, turn, turn),
            ).fetchall()
            new = [row for row in around if row[0] not in given]
            given |= {row[0] for row in new}
            lines = [
                Line(
                    i,
                    Heard(who, Sure(sure), heard, self._said(i), Matters(much)),
                    self._confided(i),
                    self._words_in(i, worth),
                )
                for i, _, who, sure, heard, much in new
            ]
            found.append(Passage(datetime.fromisoformat(new[0][1]), lines))
        return found

    def _words_in(self, turn: int, worth: Mapping[str, float]) -> Mapping[str, float]:
        """Those of these words that are in this turn, as they're written there."""
        by: dict[str, float] = {}
        sql = (
            "SELECT highlight(turn_words, 1, ?1, ?2) || ' ' ||"
            " highlight(turn_words, 2, ?1, ?2) FROM turn_words"
            " WHERE turn_words MATCH ?3 AND rowid = ?4"
        )
        for match, much in worth.items():
            for (text,) in self._db.execute(sql, (*_MARKS, match, turn)):
                for part in text.split(_MARKS[0])[1:]:
                    word = part.split(_MARKS[1])[0]
                    by[word] = max(much, by.get(word, 0))
        return by

    def _may_find(self, near: Sequence[int]) -> Iterator[tuple[int, int]]:
        """Those turns that he may have, each with its conversation."""
        for i in range(0, len(near), AT_A_TIME):
            some = near[i : i + AT_A_TIME]
            yield from self._db.execute(
                "SELECT t.id, t.conversation FROM json_each(?) near JOIN turns t"
                f" ON t.id = near.value WHERE {_FINDS} ORDER BY near.key",
                (json.dumps(some),),
            ).fetchall()

    def _confided(self, turn: int) -> Sequence[Note]:
        """Those that came from it. What he did meanwhile says nothing of who may hear
        what they said."""
        its = "n.id IN (SELECT note FROM note_turns WHERE turn = ?) AND n.his = ''"
        return self._notes(f"{its} AND n.matters ORDER BY n.matters DESC, n.id", turn)

    def _near(
        self,
        table: str,
        words: Sequence[tuple[str, float, Sequence[int]]],
        w: Wanted,
        newest: Sequence[int],
        alike: Mapping[int, float],
    ) -> Sequence[int]:
        """Those of these numbers that have to do with it, the nearest first, and then
        the newest. The rarer a word is, the more it says. How often it's in one of them
        says nothing: once in a note is as good as in all the ways to ask about it. A
        name that it's from or about may be in any column."""
        theirs: set[int] = set()
        if name := _name(w):
            sql = f"SELECT rowid FROM {table} WHERE {table} MATCH ?"
            theirs = {i for (i,) in self._db.execute(sql, (f'"{name}"',))}
        asked, other = _apart(w)
        if not asked and not other and not alike:
            return [i for i in newest if i in theirs or not name]
        much: defaultdict[int, float] = defaultdict(float)
        whole = 0.0  # what it'd come to if everything that's asked for were in it
        for x, each, has in words:
            whole += each if x in asked or not asked else 0
            for i in has:
                much[i] += each
        enough = NEAR * whole if asked else 0
        near = {
            i: much.get(i, 0) / (whole or 1) + alike.get(i, 0) + THEIRS * (i in theirs)
            for i in newest
            if (i in much and much[i] >= enough) or alike.get(i, 0) >= ALIKE
        }
        return sorted(near, key=lambda i: -near[i])

    def _words(
        self, table: str, columns: str, w: Wanted
    ) -> Iterator[tuple[str, float, Sequence[int]]]:
        """Each word that he looks for, what it's worth, and what it's in."""
        asked, other = _apart(w)
        [every] = self._db.execute(f"SELECT count(*) FROM {table}").fetchone()
        for x in [*asked, *other]:
            sql = f"SELECT rowid FROM {table} WHERE {table} MATCH ?"
            has = [i for (i,) in self._db.execute(sql, (f'{columns} : "{x}"',))]
            rare = math.log(1 + (every - len(has) + 0.5) / (len(has) + 0.5))
            yield x, rare if x in asked else rare * OTHER, has

    # ---- other words for them: other_words.py ----

    def without_ways(self, most: int, tries: int) -> Sequence[Note]:
        """Those that nobody has written any for, after fewer tries than that. Not one
        that's held: Claude may decline it, and all that's sent with it. For that reason
        any that have been tried come one at a time."""
        sql = f"n.ways IS NULL AND n.way_tries {{}} AND NOT {_HELD} ORDER BY n.id DESC"
        new = self._notes(f"{sql.format('= 0')} LIMIT ?", most)
        return new or self._notes(f"{sql.format('< ?')} LIMIT 1", tries)

    def trying_ways(self, notes: Sequence[int], back: bool = False) -> None:
        """Somebody is about to. It counts, whatever comes of it. `back`: Claude never
        heard of it after all."""
        self._db.executemany(
            "UPDATE notes SET way_tries = way_tries + ? WHERE id = ?",
            [(-1 if back else 1, n) for n in notes],
        )

    def give_ways(
        self, notes: Collection[int], ways: Mapping[int, Sequence[str]]
    ) -> bool:
        """`notes` are all that Claude was asked about together. False: an adult has
        deleted one of them meanwhile, and what it said may be in the words for the
        others. Or another program has written some for one, and that one belongs with
        others now. So nothing is written, and it doesn't count as a try."""
        with self._at_once():
            sql = "SELECT id FROM notes WHERE ways IS NULL AND id IN"
            sql += " (SELECT value FROM json_each(?))"
            left = [i for (i,) in self._db.execute(sql, (json.dumps([*notes]),))]
            if len(left) < len(notes):
                self.trying_ways(left, back=True)
                return False
            self._db.executemany(
                "UPDATE notes SET ways = ?, ways_with = ?, meaning = NULL,"
                " meant_by = NULL WHERE id = ?",
                [("\n".join(some), min(notes), n) for n, some in ways.items()],
            )
            return True

    # ---- and what they mean: meaning.py ----

    def without_meaning(self, by: str, most: int) -> Mapping[int, Sequence[str]]:
        """Those that the model of that name hasn't been given yet, the newest first:
        the ways to ask about each, or if there are none, what it says."""
        rows = self._db.execute(
            f"SELECT id, {_TEXT_OF} FROM notes"
            " WHERE meant_by IS NOT ? ORDER BY id DESC LIMIT ?",
            (by, most),
        )
        return {i: text.split("\n") for i, text in rows}

    def give_meanings(
        self,
        by: str,
        given: Mapping[int, Sequence[str]],
        rows: Mapping[int, NDArray[np.float32]],
    ) -> None:
        """Each of length 1. `given` is what `without_meaning` gave. If that isn't what
        there is any more, an adult may have deleted something of it meanwhile. So
        those numbers are never written, and the model gets the new words next time."""
        with self._at_once():
            self._db.executemany(
                "UPDATE notes SET meaning = ?, meant_by = ?"
                f" WHERE id = ? AND {_TEXT_OF} = ?",
                [
                    (
                        np.round(x * FULL).astype(np.int8).tobytes(),
                        by,
                        n,
                        "\n".join(given[n]),
                    )
                    for n, x in rows.items()
                ],
            )

    def notes(self, conversation: int | None = None) -> Sequence[Note]:
        """All of them, or one conversation's, for the adults. The oldest first, as they
        were written down."""
        which = "TRUE" if conversation is None else f"{_FROM} = ?"
        values = () if conversation is None else (conversation,)
        return self._notes(f"{which} ORDER BY n.id", *values)

    def _notes(
        self,
        which: str,
        *values: object,
        table: str = "notes n",
        first: Sequence[object] = (),  # the values that `table` needs
    ) -> Sequence[Note]:
        return [*self._each(which, *first, *values, table=table)]

    def _each(
        self, which: str, *values: object, table: str = "notes n"
    ) -> Generator[Note]:
        rows = self._db.execute(
            f"SELECT {_FROM}, n.at, n.sure, n.matters, n.there, n.until, {_HELD},"
            f" {_FOR}, n.by_adult, n.day, n.yearly, n.month, n.id, n.words, n.said_by,"
            " n.others, n.lasting, n.whose, n.his"
            f" FROM {table} WHERE {which}",
            values,
        )
        with closing(rows):
            for talk, at, sure, much, there, until, held, whose_only, *rest in rows:
                by_adult, day, yearly, month, number, words, by, *rest = rest
                others, lasting, whose, his = rest
                yield Note(
                    number,
                    datetime.fromisoformat(at),
                    words,
                    by,
                    Sure(sure),
                    others,
                    bool(lasting),
                    Matters(much),
                    whose,
                    tuple(json.loads(there)),
                    date.fromisoformat(until) if until else None,
                    bool(held),
                    talk,
                    whose_only if held else "",
                    bool(by_adult),
                    date.fromisoformat(day) if day else None,
                    bool(yearly),
                    date.fromisoformat(f"{month}-01") if month else None,
                    His(his),
                )

    def ask_to_forget(self, now: datetime, turn: int, words: str) -> None:
        """For the adults to see, and to decide."""
        sql = "INSERT INTO requests (turn, at, words) VALUES (?, ?, ?)"
        self._add(sql, turn, now.isoformat(), words)

    def asked_to_forget(self) -> Sequence[Asked]:
        """What nobody has settled yet."""
        rows = self._db.execute(
            "SELECT r.id, r.at, r.words, t.conversation FROM requests r"
            " JOIN turns t ON t.id = r.turn WHERE r.settled IS NULL ORDER BY r.id"
        )
        return [
            Asked(i, datetime.fromisoformat(at), words, c) for i, at, words, c in rows
        ]

    # ---- deleting: for the adults (forget.py) and the nightly job (nightly.py) ----

    def _last(self, conversation: int) -> datetime | None:
        """When somebody last spoke in it, or it began. None: there's no such one."""
        sql = (
            "SELECT coalesce((SELECT at FROM turns WHERE conversation = c.id"
            " ORDER BY id DESC LIMIT 1), began) FROM conversations c WHERE c.id = ?"
        )
        row = self._db.execute(sql, (conversation,)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def _over(self, now: datetime, conversation: int) -> bool:
        last = self._last(conversation)
        return last is not None and now - last >= OVER

    def delete_conversation(self, now: datetime, conversation: int) -> bool:
        """All of it, with every note that came from it. False: there's no such
        conversation, or it may not be over yet."""
        with self._at_once():
            if not self._over(now, conversation):
                return False
            self._forget(conversation, notes_too=True)
            self._deleted()
            return True

    def _forget(self, conversation: int, notes_too: bool) -> None:
        its = "(SELECT id FROM turns WHERE conversation = ?)"
        sql = f"SELECT DISTINCT note FROM note_turns WHERE turn IN {its}"
        notes = self._db.execute(sql, (conversation,)).fetchall()
        # Why he mayn't have one goes with its turns, and so does who may hear of it. So
        # both are written on the note.
        sql = f"UPDATE notes AS n SET held_for = {_FOR}, held = 1"
        sql += f" WHERE n.id = ? AND {_HELD}"
        self._db.executemany(sql, notes)
        for table in ("note_turns", "requests", "messages", "flags", "marks"):
            sql = f"DELETE FROM {table} WHERE turn IN {its}"
            self._db.execute(sql, (conversation,))
        if notes_too:
            self._db.executemany("DELETE FROM notes WHERE id = ?", notes)
        for sql in (
            "DELETE FROM parts WHERE conversation = ?",
            "DELETE FROM unasked WHERE conversation = ?",
            "DELETE FROM turns WHERE conversation = ?",
            "DELETE FROM conversations WHERE id = ?",
        ):
            self._db.execute(sql, (conversation,))

    def delete_old(self, before: datetime) -> tuple[int, int]:
        """Every conversation whose last word was before that, but not its notes, and
        not where an adult still has something to read, or a request to forget to
        settle. How many went, and how many were too old and stayed."""
        gone = stayed = 0
        for (i,) in self._db.execute("SELECT id FROM conversations").fetchall():
            with self._at_once():  # so that nothing is flagged in between
                last = self._last(i)
                if last is None or last >= before:
                    continue
                asked = {r.conversation for r in self.asked_to_forget()}
                if i in self.unread() | asked:
                    stayed += 1
                    continue
                self._forget(i, notes_too=False)
                gone += 1
        for sql in (
            "DELETE FROM spending WHERE unixepoch(at) < unixepoch(?)",
            "DELETE FROM unasked WHERE conversation IS NULL"
            " AND unixepoch(at) < unixepoch(?)",
        ):
            self._db.execute(sql, (before.isoformat(),))
        return gone, stayed

    def delete_note(self, note: int) -> tuple[bool, int | None]:
        """Was there one? If nobody had taken its conversation's notes yet, nobody will
        now, because it might only be written down again. Then that one's number too."""
        with self._at_once():
            return self._delete_note(note)

    def _delete_note(self, note: int) -> tuple[bool, int | None]:
        untaken = self._db.execute(
            "UPDATE conversations SET noted = 'an adult deleted a note of it'"
            " WHERE noted IS NULL AND id = (SELECT t.conversation FROM turns t"
            " JOIN note_turns s ON s.turn = t.id WHERE s.note = ? LIMIT 1)"
            " RETURNING id",
            (note,),
        ).fetchall()
        # He mustn't have it in mind for the rest of the day either, or ever find it.
        self._db.execute(
            "UPDATE turns AS t SET matters = ?, never_found = 1"
            " WHERE EXISTS (SELECT 1 FROM note_turns s"
            " JOIN notes n ON n.id = s.note JOIN turns its ON its.id = s.turn"
            " WHERE s.note = ? AND t.conversation = its.conversation"
            " AND t.id BETWEEN iif(n.asked, 0, its.id) AND its.id)",
            (Matters.REAL, note),
        )
        self._db.execute("DELETE FROM note_turns WHERE note = ?", (note,))
        done = self._db.execute("DELETE FROM notes WHERE id = ?", (note,)).rowcount
        if done:
            self._deleted()
        return bool(done), untaken[0][0] if untaken else None

    def of_person(self, name: str) -> tuple[Sequence[Note], Sequence[int]]:
        """Every note from or about them, as far as it names them, and the numbers of
        the conversations in which they spoke, were seen or were named. What has come so
        far of taking notes counts as well."""
        known = [i for i, called in self._called() if is_theirs(called, name)]
        about = self._db.execute(
            "SELECT note FROM note_people WHERE person IN (SELECT value FROM"
            " json_each(?))",
            (json.dumps(known),),
        )
        its = {i for (i,) in about}  # though the name isn't in all of those
        sql = "SELECT id, seemed FROM notes WHERE seemed != ''"
        its |= {i for i, seemed in self._db.execute(sql) if named_in(name, seemed)}

        def names(n: Note) -> bool:
            some = [n.others, n.whose, *n.there, n.held_for]
            # His own name is in all that he did, and somebody else may have it too.
            his_name = n.his and is_theirs(ROBIN, name)
            return named_in(name, *some, *(() if his_name else (n.words, n.said_by)))

        notes = [n for n in self.notes() if n.number in its or names(n)]
        rows = self._db.execute("SELECT conversation, answer FROM note_parts")
        half_done = {talk for talk, answer in rows if _answer_names(name, answer)}
        return notes, sorted({talk for talk, _ in self._turns_of(name)} | half_done)

    # ---- the visitors whom he learns: guests.py ----

    def guests(self) -> Sequence[Guest]:
        rows = self._db.execute(
            "SELECT number, name, learnt, child, by FROM visitors ORDER BY learnt"
        )
        return [
            Guest(n, name, datetime.fromisoformat(at) if at else None, bool(child), by)
            for n, name, at, child, by in rows
        ]

    def guest_begins(self, number: int, name: str) -> None:
        sql = "INSERT INTO visitors (number, name) VALUES (?, ?)"
        self._db.execute(sql, (number, name))

    def guest_learnt(self, now: datetime, number: int) -> bool:
        """False: an adult has had them forgotten meanwhile."""
        sql = "UPDATE visitors SET learnt = ? WHERE number = ?"
        return bool(self._db.execute(sql, (now.isoformat(), number)).rowcount)

    def guest_may_stay(self, now: datetime, by: str, number: int, child: bool) -> bool:
        """False: there's nobody with that number, or the lesson isn't over."""
        sql = (
            "UPDATE visitors SET by = ?, yes = ?, child = ?"
            " WHERE number = ? AND learnt IS NOT NULL"
        )
        values = by, now.isoformat(), child, number
        return bool(self._db.execute(sql, values).rowcount)

    def guest_goes(self, number: int) -> bool:
        sql = "DELETE FROM visitors WHERE number = ?"
        return bool(self._db.execute(sql, (number,)).rowcount)

    def offers(self, name: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO offered VALUES (?)", (_plain(name),))

    def has_offered(self, name: str) -> bool:
        sql = "SELECT 1 FROM offered WHERE name = ?"
        return self._db.execute(sql, (_plain(name),)).fetchone() is not None

    def has_met(self, name: str, person: int, before: datetime) -> bool:
        """Has he talked with them before then, and not only heard of them?"""
        rows = self._db.execute(
            "SELECT n.said_by, n.there FROM notes n JOIN note_people x ON x.note = n.id"
            " WHERE x.person = ? AND unixepoch(n.at) < unixepoch(?)",
            (person, before.isoformat()),
        )
        return any(
            may_be(called, name)
            for said_by, there in rows
            for called in (said_by, *json.loads(there))
        )

    def _called(self) -> Sequence[tuple[int, str]]:
        """Every name and nickname, after the number of whose it is."""
        sql = (
            "SELECT id, name FROM people WHERE NOT himself"
            " UNION SELECT person, name FROM nicknames"
        )
        return self._db.execute(sql).fetchall()

    def _also_called(self, name: str) -> Sequence[str]:
        """All the names of everybody who's called that."""
        every = self._called()
        known = {i for i, called in every if is_theirs(called, name)}
        return [called for i, called in every if i in known]

    def _turns_of(self, name: str) -> Sequence[tuple[int, int]]:
        """Each turn that names them, that they said, or that they were there for, after
        its conversation. What an adult wrote beside his answer counts as well."""
        rows = self._db.execute(
            "SELECT t.conversation, t.id, t.there, t.heard, t.who,"
            " coalesce(t.settled, ''),"
            " coalesce((SELECT group_concat(words, ' ') FROM parts WHERE turn = t.id),"
            " ''), coalesce((SELECT why FROM marks WHERE turn = t.id), '')"
            " FROM turns t ORDER BY t.id"
        )
        return [
            (talk, i)
            for talk, i, there, *texts in rows
            if named_in(name, *texts, *(label for label, *_ in json.loads(there)))
        ]

    def delete_person(self, name: str) -> int:
        """All of those notes, and how many there were. What was said stays, but he
        hasn't it in mind any more, and if nobody has taken its notes, nobody will."""
        with self._at_once():
            notes, talks = self.of_person(name)
            # By every name that they're known by, which goes with their last note.
            forms = [name, *self._also_called(name)]
            for n in notes:
                self._delete_note(n.number)
            # Nobody should have written them into a line from other notes, or into a
            # nickname. But this is what the adults are promised.
            lines = self._db.execute(
                "SELECT id, words FROM lines WHERE NOT ? OR EXISTS (SELECT 1 FROM"
                " line_notes x JOIN notes n ON n.id = x.note"
                " WHERE x.line = lines.id AND n.his = '')",
                (is_theirs(ROBIN, name),),  # he keeps what he did himself
            ).fetchall()
            sql = "DELETE FROM lines WHERE id = ?"
            named = [(i,) for i, words in lines if named_in(name, words)]
            self._db.executemany(sql, named)
            sql = "SELECT rowid, name, only_by FROM nicknames"
            theirs = self._db.execute(sql).fetchall()
            # If it could be their word or somebody else's, it goes.
            gone = [
                (i,)
                for i, nick, by in theirs
                if named_in(name, nick, by) or any(may_be(by, x) for x in forms)
            ]
            self._db.executemany("DELETE FROM nicknames WHERE rowid = ?", gone)
            if named or gone:
                self._deleted()
            for g in self.guests():
                if any(is_theirs(g.name, x) for x in forms):
                    self.guest_goes(g.number)
            sql = "SELECT name FROM offered"
            offers = [(x,) for (x,) in self._db.execute(sql) if named_in(name, x)]
            self._db.executemany("DELETE FROM offered WHERE name = ?", offers)
            sql = "UPDATE turns SET matters = ?, never_found = 1 WHERE id = ?"
            turns = [(Matters.REAL, i) for _, i in self._turns_of(name)]
            self._db.executemany(sql, turns)
            self._db.executemany(
                "UPDATE conversations SET noted = 'an adult deleted what came of it'"
                " WHERE id = ? AND noted IS NULL",
                [(i,) for i in talks],
            )
            return len(notes)

    def settle_request(self, now: datetime, request: int) -> bool:
        sql = "UPDATE requests SET settled = ? WHERE id = ? AND settled IS NULL"
        return bool(self._db.execute(sql, (now.isoformat(), request)).rowcount)

    def copy(self, to: Path) -> None:
        """All that's in it now, and nothing that has been deleted. `to` has to be new,
        or empty. Damaged: it isn't whole, so a copy would be no good either. SQLite can
        make one all the same, so it's asked first."""
        with _readable():
            [found] = self._db.execute("PRAGMA integrity_check(1)").fetchone()
            if found != "ok":
                raise Damaged
            self._db.execute("VACUUM INTO ?", (str(to),))

    # ---- the copies outside this Mac: elsewhere.py ----

    def copy_to_send(
        self, to: Path, numbers: Mapping[str, bytes], followed: bool = True
    ) -> int:
        """As copy(), but without any picture, and only if it has as many rows as the
        record. For copied(): how much had been deleted by then. Nobody can write to the
        record meanwhile, or the two couldn't be compared. `numbers` is in a table that
        no record has, until take_numbers() has read it. Unless nobody follows that
        copy, the record remembers which went, and before they go."""
        with closing(sqlite3.connect(self._path, autocommit=True)) as still:
            still.execute("BEGIN IMMEDIATE")  # and closing it ends that
            self.copy(to)
            rows = _rows(still)
            sql = "SELECT deleted, numbers FROM elsewhere"
            deleted, before = still.execute(sql).fetchone()
            if followed:
                names = "\n".join(sorted({*before.split(), *numbers}))
                still.execute("UPDATE elsewhere SET numbers = ?", (names,))
                still.execute("COMMIT")
        with closing(sqlite3.connect(to, autocommit=True)) as copy:
            copy.execute("PRAGMA secure_delete = 1")  # what it was isn't left there
            copy.execute("UPDATE notes SET picture = NULL WHERE picture IS NOT NULL")
            if _rows(copy) != rows:
                raise BadCopy("the copy hasn't as many rows as the record")
            copy.execute("CREATE TABLE numbers (name TEXT PRIMARY KEY, data BLOB)")
            copy.executemany("INSERT INTO numbers VALUES (?, ?)", numbers.items())
            if copy.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",):
                raise BadCopy("the copy isn't whole")
        return deleted

    def take_numbers(self) -> Mapping[str, bytes] | None:
        """What came with a copy, which is the record from now on. None: it's from
        before there were any in it, or it's a backup."""
        with self._at_once():
            if "numbers" not in _rows(self._db):
                return None
            found = dict(self._db.execute("SELECT name, data FROM numbers").fetchall())
            self._db.execute("DROP TABLE numbers")
            return found

    @property
    def copied_numbers(self) -> set[str]:
        """Those that some copy outside this Mac may have."""
        [names] = self._db.execute("SELECT numbers FROM elsewhere").fetchone()
        return {*names.split()}

    def numbers_in_copies(self, names: Collection[str]) -> None:
        sql = "UPDATE elsewhere SET numbers = ?"
        self._db.execute(sql, ("\n".join(sorted(names)),))

    def numbers_gone(self, names: Collection[str]) -> None:
        """Somebody has been forgotten by voice or face, so the copies that have these
        have to go. That's as true if they're learnt again before it's done."""
        if names:
            with self._at_once():
                self.numbers_in_copies(self.copied_numbers.difference(names))
                self._deleted()

    @property
    def known_as(self) -> tuple[str, Mapping[str, int]]:
        """What the copies call it, and what older ones may call it: since which night
        that has been over."""
        row = self._db.execute("SELECT record, before FROM elsewhere").fetchone()
        return row[0], names_before(row[1])

    def next_copy(self, today: date) -> int:
        """The number of the night. A second copy on one day takes the first's place."""
        sql = "SELECT night + (day IS NOT ?) FROM elsewhere"
        return self._db.execute(sql, (today.isoformat(),)).fetchone()[0]

    def copy_sent(self, night: int, today: date) -> None:
        sql = "UPDATE elsewhere SET night = ?, day = ?"
        self._db.execute(sql, (night, today.isoformat()))

    @property
    def to_purge(self) -> bool:
        """An adult has deleted something that the copies elsewhere may still have."""
        sql = "SELECT deleted > purged FROM elsewhere"
        return bool(self._db.execute(sql).fetchone()[0])

    def copied(self, deleted: int) -> None:
        """There's a new copy, and none is left with anything of the first `deleted`."""
        sql = "UPDATE elsewhere SET purged = ?, nights = 0, failed = NULL, since = NULL"
        self._db.execute(sql, (deleted,))

    def not_copied(self, night: date) -> tuple[int, date]:
        """It has failed. For how many nights running, and since which. A second time in
        one night isn't another."""
        row = self._db.execute(
            "UPDATE elsewhere SET nights = nights + (failed IS NOT ?1), failed = ?1,"
            " since = ifnull(since, ?1) RETURNING nights, since",
            (night.isoformat(),),
        ).fetchall()
        [(nights, since)] = row
        return nights, date.fromisoformat(since)

    def begins_again(self, instead_of: Collection[str], deleted: int) -> None:
        """This was a copy, and is now the record. It gets a name of its own, so that no
        copy of what came after is overwritten. `instead_of`: the names of the one that
        was here, whose copies are his too, and `deleted` how often adults had deleted
        something from that one: this one goes on from there, or a later copy would seem
        to have had as much deleted as this. What this one says of a deletion that's
        still owed was true when it was copied: copies.py sees to that."""
        name, before = self.known_as
        [night] = self._db.execute("SELECT night FROM elsewhere").fetchone()
        his = {**dict.fromkeys([*instead_of, name], night), **before}
        self._db.execute(
            "UPDATE elsewhere SET before = ?1,"
            " record = lower(hex(randomblob(4))), day = NULL,"
            " deleted = max(deleted, ?2), purged = max(deleted, ?2),"
            " nights = 0, failed = NULL, since = NULL",
            (" ".join(f"{x}@{n}" for x, n in his.items()), deleted),
        )

    def _deleted(self) -> None:
        self._db.execute("UPDATE elsewhere SET deleted = deleted + 1")

    # ---- how he was judged: passes.py says what counts as a pass ----

    def judge(self, now: datetime, fingerprint: str, rules: Mapping[str, Kept]) -> None:
        """For the judge alone (order 33), when a run has ended: how each fixed rule
        came out, for him as `fingerprint` has him."""
        with self._at_once():
            sql = "INSERT INTO judged (at, fingerprint) VALUES (?, ?)"
            run = self._add(sql, now.isoformat(), fingerprint)
            self._db.executemany(
                "INSERT INTO judged_rules VALUES (?, ?, ?, ?)",
                [(run, name, r.asked, r.held) for name, r in rules.items()],
            )

    def judged(self, fingerprint: str) -> Mapping[str, Kept] | None:
        """The last time, because a later failure undoes a pass. None: never."""
        sql = "SELECT max(id) FROM judged WHERE fingerprint = ?"
        [run] = self._db.execute(sql, (fingerprint,)).fetchone()
        if run is None:
            return None
        sql = "SELECT rule, asked, held FROM judged_rules WHERE judged = ?"
        rows = self._db.execute(sql, (run,))
        return {rule: Kept(asked, held) for rule, asked, held in rows}

    # ---- what it cost ----

    def spend(self, now: datetime, dollars: float) -> int:
        """Written down before it's spent, so that a crash can't lose it."""
        sql = "INSERT INTO spending (at, day, dollars, settled) VALUES (?, ?, ?, 0)"
        return self._add(sql, now.isoformat(), now.date().isoformat(), dollars)

    def settle(self, spending: int, dollars: float, known: bool = True) -> None:
        sql = "UPDATE spending SET dollars = ?, settled = ? WHERE id = ?"
        self._db.execute(sql, (dollars, known, spending))

    def spent(self, days: str) -> float:
        """In a day, "2026-12-26", or a month, "2026-12"."""
        sql = "SELECT total(dollars) FROM spending WHERE day LIKE ? || '%'"
        [dollars] = self._db.execute(sql, (days,)).fetchone()
        return dollars
