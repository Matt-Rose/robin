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
