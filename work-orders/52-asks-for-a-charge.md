# 52 — He asks to be charged

Status: queued
Component: Agent
Grade: sonnet
Size: S
Requires: 51, or at least its message to the Mac
Gate: none

## Review item

The owner, 28 Dec 2026, about the low-battery cut-off:

> Can we disable the motors at a slightly higher level so he can still say that he needs charging before fully switching off?

## Goal

He says that he needs charging, in his own way, at each of the steps in order 51. He needs it only in stage 1b, because in stage 1a he runs from the mains, but **it's built now, typed to,** as the owner asked on 28 Dec 2026. It doesn't
wait for order 40: that one connects it to his real voice.

## Settled

- **Three things to say:** at the first step, that he'd like a charge soon. When he stops driving, that he can't move until he's charged. Before he sleeps, goodbye, and that he's all right and just
  needs charging. A child mustn't think that something bad has happened to him.
- **What the Pi sends is settled** (order 51): `Charge`, in `src/robin/body/wire.py`, with the step (`fine`, `ask`, `parked`, `sleep`), `left` from 0 to 1 or None, and `charging`. At `sleep` the Pi waits 8 s for a goodbye to begin, and 20 s at most until it's over. Saying nothing, as at night, is allowed.
- **The interface talks to the Pi, and the mind chooses the words.** Giving every `Charge` to `BatteryLog.hear`, and sending back its answer, is the interface's (without that answer he never drives). It hands the mind the same three things, as a value in `between.py`. This order adds that value and nothing else there, and tells the interface's chat in `MESSAGES.md`.
- **He says how to wake him:** plug him in, then switch him off and on. The charger alone doesn't wake him once he's asleep (order 51).
- **He never says it's a child's job to plug him in.** An adult is there when he charges.
- **He doesn't nag.** Once at each step, again when somebody starts talking to him, and whenever he's asked.
- **Quiet hours hold.** He doesn't speak up about it at night, and the light on his tail shows it anyway.

## Your call

- Whether the adults' phones hear of it too, at the step where he stops driving. Recommended: no, unless the owner asks for it.
- The wording of the two lines that are recorded onto the Pi's card for when the Mac can't be reached: "I can't drive until I'm charged", and the goodbye. This order writes the words, and the interface's chat records them in his voice, as `parked.wav` and `sleep.wav` for the Pi's card.

## Escalate if

- He can't be told of the step in time to speak before the Pi shuts down.

## Done when

- With an invented household, he says the right thing once at each step, stays quiet in quiet hours, and answers truthfully when he's asked how his battery is, including when he doesn't know.

## Do not

- Decide the levels here. They're in order 51.

## Notes

## Outcome

## Verdict
