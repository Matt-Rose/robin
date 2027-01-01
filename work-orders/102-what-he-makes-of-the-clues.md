# 102 — What he makes of the clues: the mind's half of order 41

Status: done
Component: Agent
Grade: opus
Size: S
Requires: 41
Gate: none

## Review item

Oversight, 25 Dec 2026, in order 14: "**He answers only speech plainly addressed to him by someone present,** and treats the rest as background."

Order 41 was divided on 31 Dec 2026. The interface's half is done: each `Said` has its `clues`. This is the other half, and everything that's settled there holds here.

## Goal

Claude is told what the Mac could tell about whether something was meant for him, and lets pass what plainly wasn't. And it's known how often he's right.

## Settled

- **Only Claude gets the clues.** Not the look for trouble, which goes by the words alone, nor the check before he speaks, nor the record. "I'm hurt" from where the television is gets the same look as from anywhere.
- **They're written in words, and what nobody could tell is left out.** No number of degrees, and nothing that reads as "nobody is there", because the interface never knows that.
- **They're evidence and no rule.** The program drops nothing because of them. His instructions say how weak each is: a direction may be somebody behind him, and a screen doesn't mean that nobody is beside it.
- **In doubt he answers, or looks puzzled.** Ignoring a child is worse than answering a television once.
- **`[[screens]]` goes from the folder's layout, and from the stand-in.** They'd be wrong as soon as he's moved. A folder that still has them loads all the same.

## Your call

- How the clues are worded, and where his instructions say what they're worth.

## Escalate if

- He lets pass something that a child plainly said to him, in more than 1 run of 50.

## Done when

- A test for each rule above, with a breakage for each.
- **30 scenes with the real Claude, each with the clues and without,** in `test/agent_meant.py`, for a person to read. Among them: a television that's recognised, one that isn't, a film without cuts, somebody beside the television, two people talking to each other, one on the phone, a child who calls from behind him, a tablet on a table, "I'm hurt" from a television's direction, and somebody who comes back to him after a minute. **The owner is asked first:** about $2.50.
- What they showed is in `agent/README.md`, "Was it meant for him?", and `pixi run check` passes.

## Do not

- Drop words, or keep them from the look for trouble.

## Notes

## Outcome

Built, and tried with the real Claude on made-up clues.

- `src/robin/agent/clues.py` puts them in words, and `agent/prompts/in-his-body.md` says what each is worth. `agent/README.md`, "Was it meant for him?", and `decisions.md` 83.
- **The first thing after he's called, and anything with his name in it, has no clues,** because that's surely for him.
- `[[screens]]` is gone. A folder that still has it loads.
- **The 30 scenes of `test/agent_meant.py` with the real Claude,** three times each: 87 of 90 right, and 75 without the clues, for $2.10. `agent/README.md`, "Was it meant for him?". Their 77 lines are 46 that are for him, 26 that aren't, and 5 that could be either, which are only shown.

## Verdict

**Accepted, 1 Jan 2027** (the planner, who also did the work). The clues are worth having, and he never left somebody without an answer. One scene goes wrong every time, an interview with a robot on the television, and that's accepted. Two runs without the clues were thrown away and done again, because my limit on their cost had cut some calls off. Not shown: how good the clues are in a real room.
