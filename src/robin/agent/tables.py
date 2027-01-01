"""The tables of his record, and how an old record gets them. store.py runs this.

A record says which VERSION it is. A new one begins with TABLES and goes through every
step of SINCE, and an old one goes through those that it hasn't had. So both end up with
the same tables.

**A step that has been on GitHub never changes again, not by a letter.** Somebody's
record may have gone through it already, and it never goes through it twice. That record
would then differ from a new one, and nobody would notice until something failed. To
change a table, add a step at the end and raise VERSION. A test has the fingerprint of
each step, and tells whoever changes one. Put the step back then: the fingerprint is
never what's wrong. (Version 12 was changed once, before there was this rule. 14 puts
that right.) For the same reason the steps name people as
they were called then, and not with the program's own constants.

Going up is one way: an older program refuses a newer record. So the record is kept as
it was first, among the backups.
"""

VERSION = 24  # the last one in SINCE
TABLES = """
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
# What each version added to the one before.
SINCE = {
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
    6: """
ALTER TABLE turns ADD COLUMN who TEXT NOT NULL DEFAULT 'a person';
ALTER TABLE turns ADD COLUMN sure REAL NOT NULL DEFAULT 1.0;
ALTER TABLE turns ADD COLUMN there TEXT NOT NULL DEFAULT '[]';
ALTER TABLE turns ADD COLUMN settled TEXT;
ALTER TABLE turns ADD COLUMN settled_sure TEXT;
ALTER TABLE turns ADD COLUMN matters INTEGER;
UPDATE turns SET who = 'an adult'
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
    # (A record that was made when version 12 was new has another trigger of that name.)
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
    18: """
ALTER TABLE notes ADD COLUMN his TEXT NOT NULL DEFAULT '';
ALTER TABLE people ADD COLUMN himself INTEGER NOT NULL DEFAULT 0;
INSERT INTO people (name, due, himself) VALUES ('Robin', 0, 1);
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
