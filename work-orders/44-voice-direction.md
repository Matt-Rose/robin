# 44 — Where the voice came from, all the time

Status: done
Component: Pi's side
Grade: opus
Size: S
Requires: 23
Gate: the owner's go-ahead

## Review item

The agent's planner, 25 Dec 2026: "please send the direction of the voice, and whether the chip hears somebody speaking, on every
piece of `Sound`". `agent/README.md`, "Was it meant for him?".

## Goal

The Mac knows where each piece of sound came from and whether the chip heard somebody speaking, so that it can judge whether a sentence was
meant for him.

## Settled

- Both go on each `Sound`, so they carry the Pi's clock and line up with the words. Either may be missing.
- The angle is as in `woken`: degrees from the front of the body, left is +.
- They're sent for sound taken while he speaks too. The Mac allows for that.
- It changes the messages, so their version goes up.

## Your call

- Which of the chip's answers belongs to a piece. Recommended: the newest from before the piece ended. The chip is asked every 50 ms and a piece
  is 20 ms, so neighbours share one. How far the chip's answer lags is for the bench.

## Escalate if

- None expected.

## Done when

- Both cross the real connection, and a test shows each lined up with the sound that it's about.
- When the chip doesn't answer, both are missing, and the sound is sent all the same.
- `body/README.md`, "What crosses", says so, and `pixi run check` passes.

## Do not

- Decide on the Pi whether somebody meant him. That's the Mac's.

## Notes

Needed before order 41.

## Outcome

Every `Sound` now has `speech` and `direction`, and each may be `None`. The messages are version 3. A piece takes the newest answer from before
it ended, and none more than 0.25 s old (a guess). The rules are in `body/README.md`, "What crosses". Nobody has tried it on the real chip: whether left
and right are the right way round, and how far its answers lag, are for the bench.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
