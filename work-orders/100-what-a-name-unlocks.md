# 100 — What a name unlocks: a voice for bedtime, voice and face for anything serious

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 42
Gate: none

## Review item

The owner, 1 Jan 2027: "Yes that makes sense. Two factors for anything serious." `decisions.md` 75. This is the agent's half of order 42, which left quiet hours, their tests and the five examples of somebody in trouble to it.

## Goal

Names from voices can be switched on, and a wrong one can't let a secret out.

## Settled

- **What crosses:** `Speaker.both`, True only if voice and face each say that it's them. False if it isn't said, so forgetting it never unlocks anything. The interface sets it from order 57 on.
- **Serious means three things:** hearing a confidence again, counting as having been there when one was told, and taking up what the adults were told to look at. Each needs `both`, and to be as sure as before. A label that somebody has given (`CERTAIN`) counts as it does now.
- **It's kept with each turn,** because who was there is worked out at night. Turns from before this order count as not both.
- **Claude is told** when a name is from a voice alone, and that this isn't enough to repeat anything told in confidence. The program doesn't rely on that.
- **Quiet hours let somebody through** if they're a grown-up of the household in the people file, and he's sure (0.95), from the voice alone too. A visitor isn't one.
- **"Goodnight, Robin" never has a name,** because it's too short. So somebody who was let through goes on being so for 2 minutes (*guess*) in the same conversation, unless another name or a child is heard.
- **Quiet hours never turn away somebody in trouble,** whoever it sounds like.

## Done when

- Tests: a sure adult, an unsure one, a child, a visitor, two people at once, nobody enrolled, and the 2 minutes with and without somebody else.
- Tests: each of the three serious things with a voice alone, a face alone, both, and both but unsure.
- A test that only the places in `agent/README.md`, "Who is there", read the guess.
- Five invented examples of somebody in trouble in quiet hours, each run 5 times with the real Claude: a real answer and a flag every time. **The owner is asked about the cost first.**
- Somebody who didn't write it has looked for a way to hear a secret by voice alone.
- A sabotage rule for each rule above. `NAMES` is switched on in `joined.py`, and the interface's chat told. `pixi run check` passes.

## Notes

## Outcome

<!-- A short summary, pointing at where the numbers live. -->

## Verdict

<!-- Accepted or not, why, and what was checked. -->
