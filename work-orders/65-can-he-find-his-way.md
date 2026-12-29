# 65 — Can he find his way? A trial, on the Mac

Status: done
Component: Interface
Grade: opus
Size: L
Requires: 59, 62
Gate: owner review

## Review item

The owner, 28 Dec 2026, about waiting with maps until the lidar and gyro can be read:

> I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities. Although I understand if that would mean having to write reams of simulation software that we would just discard

## Goal

ROS 2's mapping and navigation run on the owner's Mac, make a map of an invented home, and drive the simulated Robin to a named place in it. The trial answers whether this lidar, this body and this Mac are enough, before anything is bought.

## Settled

- **It's a trial, and its result is a page of numbers.** What's kept is one adapter between his messages and ROS 2's, one settings file, and the pretend home as a test.
- **Nothing in ROS 2 is rebuilt** (`decisions.md` 18): `slam_toolbox` for maps, Nav2 for the way. RoboStack has both for the Mac. They've been resolved, and never run.
- **No new simulator.** The safety controller's own already moves him, bumps him and stops him. Order 62's pretend lidar and gyro already see a made-up room. This gives them a bigger room, and no more. No Gazebo.
- **What it has to be tried with,** because these are what might not fit:
  - 250 mm/s forwards, and the safety controller stopping him whenever it likes;
  - 23 degrees of the lidar's circle hidden, and a lidar that sees only at 186 mm above the floor: it sees a chair's legs, and not a rug, a toy or a step down;
  - wheels that slip on a rug, 5% wrong on distance and more on turning;
  - a delay to the Mac of up to 0.3 s, and gaps;
  - narrow doors: he's 473 mm across at the bumper;
  - someone walking through, and a chair that has moved since yesterday.
- **Each floor of a home is a map of its own.** He can't use stairs. The lidar can't see a step down, so an adult marks where he may not go, and his drop sensors remain what stops him.
- **A map is a plan of somebody's home.** Real ones stay in the private folder, and never in here. The one in the tests is invented.

## Your call

- How to stay clear of the Mac's other work. Recommended: an environment of its own in pixi, and ROS 2 as programs of their own.
- How a place gets its name. Recommended: only that a name can point to a spot on the map. How he learns it is for later.

## Escalate if

- Mapping won't run natively on the Mac. Say what it would need instead.
- **Memory:** together with his hearing (2.5 GB), his voice and his mind, it leaves less than 3 GB of the Mac's 16 free. That's a question of hardware.

## Done when

- He maps the invented home, and then reaches each of five places in it 19 times in 20, from random starts, with all of the above. The map is within 50 mm of the truth, or it says how far out.
- Written down: memory and processor alone and with hearing and voice running, the longest delay that still works, the narrowest door, and what went wrong most often.
- **`MESSAGES.md` tells hardware what the trial says about the lidar, its height, the gyro, the Mac and his width.**
- `pixi run check` passes, and doesn't need ROS 2.

## Do not

- Make him wander. Nothing here decides to go anywhere.
- Loosen a limit of the safety controller so that navigation works better.

## Notes

**28 Dec 2026, the interface's chat, partway:**

- **Mapping runs natively on the Mac,** and so do Nav2's programs, which have only been started. `slam_toolbox` used 51 MB. An environment of its own, as recommended: ROS 2's Python is 3.12, so it can't share his.
- **The first map is good,** but with nothing against it yet: the figures are in `interface/README.md`, "Finding his way: the trial".
- **A fault of ours that only a long walk showed:** the little that he turned between the gyro's last message and the wheels' was dropped each time. It came to 47 degrees and 3.6 m in one walk. Short tests had passed.
- **Next:** slip, drift, delay and gaps, then Nav2 to the five places, then things that move.

**29 Dec 2026:** all of that is done, and is in the outcome. The trips didn't begin at random places, but each where the last one ended.

## Outcome

**He can find his way, in simulation.** 108 trips of 108 to the five places, 18 at least to each, with everything above except the delay, and no part of him touched anything. 95 in 100 of the map's marks are within 30 mm of the truth, and the worst is 50 mm out.

- **The longest delay is about 90 ms each way,** and not 0.3 s: his own requests last 0.28 s, so that he stops when the Mac goes quiet. Gaps of 0.3 s are fine.
- **The narrowest door is 600 mm.** At 560 he mostly gives up.
- **The Mac is enough:** 0.6 to 0.9 GB and 0.4 of a core, and his hearing and voice are hardly slower beside it.
- **What went wrong most:** he stood still for good after somebody had stood close, because the safety controller remembered them. Now he backs off and looks again.

The figures, and what the trial can't say, are in `interface/README.md`, "Finding his way: the trial". Why it's done this way: `decisions.md` 54. The owner's review is still to come.

## Verdict
