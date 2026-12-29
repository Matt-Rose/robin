# 74 — The Pi passes on what the depth sensors see

Status: done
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

**Did it make requests to his wheels later?** No. Eight simulated drives over poor Wi-Fi, each with it and without: how old the requests were changed by 2 ms at most, in the middle and at the worst.

**It goes by the lidar's rule about lights,** though "Settled" doesn't ask for that. It's only sent when the lidar's is, so the effect is the same, and one rule is simpler to keep.

**For 75:** `InFront` in `src/robin/body/wire.py`, and "What he senses around him" in `body/README.md`. One look that says "open" proves nothing about a thin edge.

## Outcome

29 Dec 2026, on Opus 5.6. Built, in simulation. How it works: `body/README.md`, "What he senses around him".

- **The Mac hears of the edge of a low table before he has stopped for it,** in the right place while he drives. The lidar doesn't see that table at all.
- **It comes about 15 times a second from each sensor.** It's the first thing to go when the Wi-Fi is poor. The first limit that I chose for that lost all of it at an ordinary delay of 20 ms, and a comparison found that before anything was pushed.
- **Found while trying it with 73:** the way under a thin table top was called open right up to its edge. 73 now ends "open" at whatever the Pico remembers there.
- **Reviewed:** nothing found. All 553 breakages of the Pi's side are noticed, and `test-all`'s slow tests pass.
- **Never with a real sensor.**

## Verdict
