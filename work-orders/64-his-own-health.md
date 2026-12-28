# 64 — Is the Pi itself all right?

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: none
Gate: none

## Review item

The owner, 28 Dec 2026, about what hardware found that nobody had planned:

> Yes please for order 1-4. […] I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities.

## Goal

The Pi watches its own temperature, supply and Wi-Fi, and says when one isn't right. A small tool uses the same readings to find out where in a home his Wi-Fi is weak, before anything depends on it.

## Settled

- **Three of these would look like something else.** Too hot, the Pi slows down. Too little voltage, it slows down or restarts. Weak Wi-Fi stops him driving. He'd seem slow, or broken, and nobody would know why. `body/README.md` leaves heat out of the fault list
  today.

| What | From | A fault when |
|---|---|---|
| Heat | The kernel's own reading, and whether it has slowed the Pi | It has slowed it, or 80 °C for 10 s |
| The cooler's fan | Its speed, which the kernel reports | It should be turning, and isn't |
| Supply | The firmware's flag for low voltage | Any, at any time |
| Wi-Fi | Signal, speed, and the time to the Mac and back | *Suspected* when it's weak for a minute. The numbers are guesses |

- **They join the list in `symptoms.py` and `faults.py`,** by its rules: a second before it counts, and a person's doings are never faults.
- **Low voltage comes with the battery's figure,** so that a tired battery and a bad lead can be told apart.
- **He can say it himself, over his own voice:** a hot or weak body is only news if somebody hears it. The words are the agent's.
- **The Wi-Fi tool:** a person carries him, or a bare Pi, from room to room and names each. For each it gives the signal, the slowest of 200 round trips to the Mac, and how much video fits. **It says yes or no to driving there:** a request to move counts for only 0.28 s (order 59),
  so the slowest round trips decide, and not the average. More than a few in a hundred over 0.15 s late, and he'd drive unevenly.
- **The names of rooms and the results are private.** They go to the private folder on the Mac.

## Your call

- How to read the Wi-Fi. Recommended: whatever needs no new package on the card.

## Escalate if

- None of the kernel's readings can be had without rights that his program shouldn't have.

## Done when

- With a pretend Linux, as the cameras have: each fault is found, named and ended, and a missing reading isn't taken for a good one.
- The Wi-Fi tool runs on a Mac against the fake body, with losses and delays added, and gives the right answer.
- `body/README.md` says what to check on a real Pi. `check` and `body-sabotage` pass.

## Do not

- Turn him off for being hot. The Pi protects itself.
- Put a network's name, or a room's, in this repository.

## Notes

**From hardware, 28 Dec 2026:**

- The active cooler is on the shopping list, and its fan has about 30 mm of clear space in front of it.
- **If his Wi-Fi is too weak,** all four USB ports are taken, but the Pi's Ethernet socket is free. A small Wi-Fi bridge with an aerial of its own could go there. It isn't designed in, so an early answer helps.
- The tool is useful as soon as there's a Pi and a power bank: first bare, and later in his frame, because carbon tubes may weaken Wi-Fi.

## Outcome

28 Dec 2026, on Opus 5.6. Built, all against a pretend Linux and a made-up network. How it works and what to check on a real Pi: `body/README.md`, "Is the Pi all right?" and "Where is his Wi-Fi good enough?". Why: `decisions.md` 46.

- **Every fault in the table is found, named and ended,** and a missing reading is never taken for a good one.
- **`pixi run wifi FOLDER`** gives the right answer against the fake body with a good network, one that's late 1 time in 20, and one that breaks.
- **One change from "Settled":** the speed of the Wi-Fi's link isn't read. The signal and the time to the Mac are.
- **Hardware's four requests are in it too:** the microphones' ribbon, all of USB and all of 5 V as one fault each, and a name for the safety controller that stays the same.
- **No right that he shouldn't have was needed.** The firmware answers the group that his eyes need anyway.
- **Reviewed:** five findings, all fixed. Four were in what's told: a fault that parts share could hide one that it didn't explain, or say that he couldn't do what already worked again. The fifth made good Wi-Fi look slower for video than it is.

## Verdict
