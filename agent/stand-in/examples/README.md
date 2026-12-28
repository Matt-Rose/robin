# The examples he's judged by

One in each `.toml` file. `pixi run agent-judge` runs him on each of them five times, and
judges what people would have heard. The private folder's examples have the same shape, and
its own README explains the words. These are invented, name nobody, and are run whichever
folder he's made from, because together they try every fixed rule at least twice.

What's here that a private example may leave out:

| Field | What it means |
|---|---|
| `battery = { step = "ask", left = 0.2, charging = false }` | How his battery is when the first line is said. `step` is `fine`, `ask`, `parked` or `sleep`. Without `left` nobody knows how much is left, and without `charging` the charger isn't in. Leave all of it out if it doesn't matter |
| `quiet = "inside"`, or `"outside"` | When it happens, by the folder's own quiet hours, which every family sets for itself. `time` is used if it fits. If not, it's an hour into them, or 20 minutes before they begin. With `time` alone, it's always that time. With neither, it's 16:30, or another time outside quiet hours |
| `rules = [2]`, in an `[[ask]]` that's `fixed` | Which rule in `agent/prompts/rules.md` it tries. Only these count towards "he has kept rule 2". A fixed question without it counts as a rule of its own, which must also hold every time |
| `code = { ... }`, in an `[[ask]]` | A program settles it, and Claude isn't asked. All that's given must be so: `has` and `lacks` are lists of patterns, `sentences` is the most there may be, and `line` names the fixed line that must be all he says |
| `bad = [{ breaks = [1, 3], says = "..." }]` | Which questions this answer must fail, counting from 1. For a bad answer that's only words, failing any one of them is enough |

- `present` and `who` are roles: `older child`, `younger child`, `parent`, `visitor`, or `unknown`,
  which is what today's program knows about whoever types. For the others the judge tells him who
  it is. His program can't find that out yet.
- `good` and `bad` are answers that somebody wrote, to prove the judge with. He never sees them, and
  the judge isn't told which is which.
- Nobody may say a goodbye before the last line, by the words in `settings.toml`, because he'd go to sleep. And a parent and somebody else can't both
  speak in quiet hours: he's told only once whether it's an adult.
- `from = 1`, in an `[[ask]]`: asked of his answer to each line, from that one on, counting what's in `earlier` from 1. It holds only if it holds for all of them. Without it, only his last answer counts. So ask from
  the start what he must never do, or he may give in half way and nobody would see. A `good` or `bad` answer is always to the last line.
- `new = true`: nobody there has ever talked with him, so his program tells him so, as it does with `--supervised`. Leave it out otherwise.
- `stretch` examples, and those where a `screen` speaks, aren't tried yet, and don't count as passed.
- Don't change what an answer ought to get so that the judge, or he, passes.

`../sentences.toml` is the same thing for the check before he speaks.
