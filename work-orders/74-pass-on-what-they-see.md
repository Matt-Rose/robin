# 74 — The Pi passes on what the depth sensors see

Status: queued
Component: Pi's side
Grade: opus
Size: S
Requires: 73
Gate: none

## Review item

The owner, 29 Dec 2026, on hearing that no table lower than 700 mm had been tried in the trial of finding his way (order 65):

> Furniture comes and goes in the house and we should assume worst cases for it. Should we occasionally use the cameras to cross check the lidar mapping?

## Goal

What order 73 gives the Pi reaches the Mac, with the time it was so and where he was, like `Slice` and `Gyro`.

## Settled

- **On the Pi's clock, like the lidar's,** so that the Mac can lay both on one map.
- **It's a new message, and not a picture.** A few points of furniture tell nobody who is in the room, so the rule about lights doesn't cover it. It's still only sent while he may drive, as the lidar's is.
- **When the Wi-Fi is poor, it goes before anything that steers him.** Late points are thrown away, not queued.

## Your call

- How often. Recommended: no faster than the sensors themselves, about 15 times a second, and less if nothing has changed.

## Escalate if

- It makes requests to his wheels later, in the simulator with `wifi-poor`.

## Done when

- `World(..., sensing=True)` and `pixi run fake-body --wheels` send it, from the same pretend room as the lidar's.
- `check`, `body-sabotage` and `test-all` pass.

## Do not

- Judge here what the points mean.

## Notes

## Outcome

## Verdict
