# 73 — What the depth sensors see, also while he drives

Status: done
Component: Safety controller
Grade: opus
Size: S
Requires: 61
Gate: none

## Review item

The owner, 29 Dec 2026, on hearing that no table lower than 700 mm had been tried in the trial of finding his way (order 65):

> Furniture comes and goes in the house and we should assume worst cases for it. Should we occasionally use the cameras to cross check the lidar mapping?

## Goal

The Pi can be told what's in front of him, and how high it is, while he drives. Today `show_depth` works only while he's parked, so on the move the Mac gets one number, `clear_mm`. The lidar looks only at 186 mm above the floor, so the depth sensors are what knows about a table's top, and nobody downstream can hear it from them. 74 and 75 need this.

## Settled

- **It's for finding the way, and never for stopping.** What stops him stays on the Pico, and works without this, as now.
- **Never at the cost of the main loop.** If there isn't time or room to send something, it's dropped, and nothing waits for it.
- **Height goes with it.** "Something 300 mm ahead" isn't enough: whether it's a leg, a table's edge or a bed's side is the point.

## Your call

- What to send. Recommended: a few points, each with how far ahead, how far to a side and how high, worked out as `controller.cpp` already does. Both whole pictures at 15 Hz are the other way, and heavier.
- Whether nothing in view is said as well. Recommended: yes. "I looked there, and it's open up to 480 mm" is what 75 needs most.

## Escalate if

- The longest loop grows by more than a tenth.

## Done when

- In the pretend room, driving at a table whose top is at 400 mm, the Pi's side of the link is told about its edge, its height within 50 mm, before he has stopped for it.
- Nothing about when he slows or stops has changed: the same runs, with and without it, end in the same places.
- `check`, `test-all`, `sabotage` and `emulate` pass.

## Do not

- Change a limit, or what counts as an obstacle.

## Notes

## Outcome

Done, 29 Dec 2026, in simulation only. `safety-controller/README.md`, "What's in front of him", and `decisions.md` 56.

- **What's sent:** for each of eight columns of each sensor, the nearest obstacle with its height, and from where to where it's open. One message for each picture, parked or driving, and only when the Pi asks.
- **A table with its top at 400 mm** is told more than 200 mm before he's near it, before he has begun to slow for it. The height is within 50 mm, also for tops at 200, 330 and 450.
- **How he drives hasn't changed:** the same six random runs, with and without it, agree in every status, place and speed.
- **The longest loop hasn't grown:** 8.5 ms in the emulator both ways, whose chip is slower than the real one.
- **What 75 has to know:** one `open` proves nothing about a thin top. The Pi's chat found it called open straight through a table that he stood at, so `open` now also ends at what he remembers.
- **The code review found two faults, both mended with tests:** a step down whose lower floor sends an echo was called open, and a thin rug or a rough reading cut `open` short.

## Verdict
