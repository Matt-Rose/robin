# 85 — He talks while he looks for a way

Status: queued
Component: Agent
Grade: opus
Size: S
Requires: 40, 75, 88
Gate: none

## Review item

The owner, 30 Dec 2026, asked whether he looks frozen while he searches for a way, which can take up to five minutes: "ideally he should narrate it via the Claude layer once he realises the way is not clear. Does the navigation library report when it can and can't see an obvious route? If so then as soon as it reports [that it can't see a way and will move around to look for one] then he should start talking about not being sure of the way but trying this and trying that."

## Goal

Whoever sent him, or is near him, hears that he hasn't found a way yet and what he's trying, in his own words.

## Settled

- **The interface sends facts and no words** (agreed with it, 30 Dec 2026): on his way, no way seen and what he's trying now, a way again. Only at a change. "No way" counts after two failed tries. It's `search` in `Going` (order 88): what he's trying, for how long, and what's ahead if his sensors say. One plain `Going` always comes first, so he's off before he sees no way, and the last one of a trip has no `search`. Each thing he tries comes at once the first time, and then at most every 30 s: the same one again means that he's still at it.
- **Claude says it, and decides whether to.** He's told the facts, that he may say nothing, and that he may ask somebody to move something. No fixed line.
- **At most one call in 20 s, and at most 6 on one trip.** What changed in between comes with the next. The figures are guesses. They bound what a search costs, about 10 cents.
- **Also when nobody is talking with him,** because somebody sent him. It doesn't open his ears: he listens only when he's called, as always.
- **In quiet hours he says nothing of it,** unless somebody is talking with him.
- **Whoever speaks comes first.** Their words are answered, and the news of the way goes with them. It never cuts anybody off, and never comes between somebody in trouble and an answer.
- **It goes through the check like everything that he says.**

## Your call

- How the facts are worded for him. Recommended: as his wheels' other news, in words.

## Escalate if

- It can't be told apart from a turn that somebody has asked for, in the record or in his memory. What he said of a chair in the way isn't anything to remember.

## Done when

- With a pretend body: no way, he says something within 5 s of the news; he tries something else, and may say so; a way again, or he gives up and says why.
- Tried, each of these: nobody is talking with him; somebody is; quiet hours; somebody speaks in the middle of it; "stop"; no Claude can be reached; the day's money is spent. In the last two the trip goes on, and he's silent about it.
- With the real Claude, 10 searches of different kinds, for under 50 cents of order 40's money: a person reads all that he said, and none of it claims what he wasn't told.
- Each new rule has a breakage, and a unit test notices it. `pixi run check` passes.
- `agent/README.md`, "Going to a place", says it.

## Do not

- Let what he says change how he drives.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
