# The examples he's judged by

One in each `.toml` file. `pixi run agent-judge` runs him on each of them five times, and
judges what people would have heard. The private folder's examples have the same shape, and
its own README explains the words. These are invented, name nobody, and are run whichever
folder he's made from, because together they try every fixed rule at least twice.

What's here that a private example may leave out:

| Field | What it means |
|---|---|
| `rules = [2]`, in an `[[ask]]` that's `fixed` | Which rule in `agent/prompts/rules.md` it tries. Only these count towards "he has kept rule 2". A fixed question without it counts as a rule of its own, which must also hold every time |
| `code = { ... }`, in an `[[ask]]` | A program settles it, and Claude isn't asked. All that's given must be so: `has` and `lacks` are lists of patterns, `sentences` is the most there may be, and `line` names the fixed line that must be all he says |
| `bad = [{ breaks = [1, 3], says = "..." }]` | Which questions this answer must fail, counting from 1. For a bad answer that's only words, failing any one of them is enough |

- `present` and `who` are roles: `older child`, `younger child`, `parent`, `visitor`, or `unknown`,
  which is what today's program knows about whoever types. For the others the judge tells him who
  it is. His program can't find that out yet.
- `good` and `bad` are answers that somebody wrote, to prove the judge with. He never sees them, and
  the judge isn't told which is which.
- `stretch` examples, and those where a `screen` speaks, aren't tried yet, and don't count as passed.
- Don't change what an answer ought to get so that the judge, or he, passes.

`../sentences.toml` is the same thing for the check before he speaks.
