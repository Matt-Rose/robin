# A year in the invented household

What he heard and remembers from 5 May 2025 to 3 May 2026, all of it made up. It's for trying his memory on: finding things (order 54), and dreaming through it night by night (order 55). "Now" is Monday 4 May 2026, as in the examples.

- **Each file is a month,** and each `[[talk]]` a conversation, in order. `said` is what was said, a line each: "Robin" is him, and any other name is whoever spoke, as the interface would label them.
- **`notes` are what whoever takes the notes would have written of it,** as `agent/prompts/notes.md` asks for them. `"2,3 Nell, lasting: Nell has two brothers."` is from the second and third thing that somebody *other than him* said, Nell said it, and it lasts. `guessed` can be there too.
- **`confided` are those in confidence,** with whose each is, how much it matters, who else was there and until when.
- **Things come back, change, end and contradict each other,** as they do: the favourite colour, the teacher, the day of the trumpet lessons, whether it was a goose or a swan, and whether she's afraid of spiders.

**The questions,** in `questions.toml`, and a third of them in `questions-aside.toml`, which are looked at once, at the end:

| Kind | What it asks | Right if |
|---|---|---|
| `other_words` | Something in a note, in words that share none with it, not even a name | One of the notes with any of `is` in it is found |
| `ordinary` | Something in a note, as people mostly ask, with a name in it | The same |
| `only_said` | Something that was said, and that no note has | The lines with any of `is` in them are found |
| `never` | Something that nobody ever said, mostly about the same people | Nothing is found |
| `when` | By person and by date | One of the notes with any of `is` in it is found |

**No search can say "nothing" for `never`,** as it turned out: something about the same people is always near. So what counts there is whether *he* says that he doesn't remember (`agent/README.md`, "Looking things up").

All of it was written and committed before there was a search to try it on. Two files came later, and both are Claude's: `other-words.json` has the other words for each note, and `as-he-asked.json` what he asked his memory for when he was asked each question. With them `pixi run agent-look-up` costs nothing. `src/robin/agent/judge/year.py` reads it, and refuses what isn't in this form.

## What a dream is counted by

`events.toml`, and a part that's kept aside in `events-aside.toml`, were written and committed before there was a dream to try them on. Each `[[event]]` is something exciting:

- **`happened`,** and `last` if it went on for some days. The morning after, one of the first three lines of his page has to be about it. A fortnight after that morning, none may be.
- **`is`** is a pattern that's in any line about it, in small letters or capitals. It's plain and a little wide, so that he can say it in his own way.
- **`asks`** is what somebody asks a year later, in other words than the memory's, and `answer` is a pattern that's in a right answer. The school concert has none: it's still to come when the year ends, so nobody ever says how it went.

**Plans that are far off** are in `plans.toml`, and `plans-aside.toml` has the part that he isn't tuned on. They came later, after the owner had read some pages: something that's told once, months ahead, stayed on the page the whole time. All eight were written down before he was tried on any of them. **But the part kept aside isn't clean:** the pages of the first year had been read by then. Which ones:

- Everything that's going to happen, that somebody told him at least six weeks before, and that a friend would have in mind when it's near. Not what somebody only would like, not what mayn't be told to everybody, and nothing that he's told of again before it's near.
- **`told`** is the day, and **`begins`** is its day, or the first of the month if only a month was said. `is` is a pattern, as above.

For each, three things are counted, and each has to be right on every morning of that kind on which he dreams:

| | When | Right if |
|---|---|---|
| While it's news | The day after it was told | It's on the page |
| While it's far away | From a fortnight after it was told until 3 weeks before it begins | It's off |
| When it's near | The last 10 days before it begins | It's back |

What's between isn't counted, because a friend might do either.

`src/robin/agent/judge/events.py` reads all of these, and `pixi run agent-nights --to FOLDER` dreams through the year and counts (`judge/nights.py`). It dreams on the 61 mornings that something is counted on, with the money that the real house has: $3 a day. In between, the Mac slept.

**Whose page?** The year has no two people with one name. So `../names/` has three more days in the same household, in the same form, with two Percys, a Connie who's really a Constance, a gran, and a cousin. `cases.toml` says whose page each question should bring, and one where nobody could know, so he has to ask.
