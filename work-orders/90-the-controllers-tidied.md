# 90 — The controllers, tidied before the review

Status: done
Component: Safety controller
Grade: opus
Size: L
Requires: none
Gate: none

## Review item

The owner, 30 Dec 2026, through the agent chat, for every chat: "There's been a huge amount of really good work over the last couple of
weeks in the repo but there are bound to be things that, in hindsight, could be more clearly laid out." It goes before each chat says
that it's ready for the review. The whole request is in `MESSAGES.md`.

## Goal

The safety controller, the head controller and the bench say more clearly why they do what they do. Nothing that he does changes.
It covers all three components, because what's untidiest is what they share: each part of it is a commit of its own.

## Settled

- **What decides that the wheels may turn gets the most care and the fewest changes.** No rule is reworded because it could be.
- **Shown, not assumed:** the simulated robot does exactly the same before and after, to the last byte that he sends, in 1,200 random
  runs with edges, legs, walls, dead sensors, a stuck program and dips in his 5 V.
- Each breakage moves with its rule, and is still noticed.
- What's clear already is left alone. A fault found on the way gets its own commit.

## What's to be done

1. **Breakages:** one file of 2,331 lines holds those of three components. A list for each, and one program that runs them.
2. **The simulators are compiled by four copies of the same lines,** which don't agree on when to do it again. And the emulator checks
   of the head and the bench each have the same program to break their firmware.
3. **The simulator:** what each knob means is far from the knob, and the room's geometry is in the middle of the robot.
4. **The core:** where a depth sensor's zone looks is worked out in three places, and the rule about his own bumper is written twice.
   What he reports to the Pi is mixed with what he decides.
5. **The Pico's sensor program** keeps what it knows of each sensor in eight arrays.
6. **The bench:** its tests are described by bare `True, None`, and one file both fits curves and judges stops.

## Done when

`check`, `sabotage`, `test-all`, `emulate`, `emulate-head` and `emulate-bench`, both with `--sabotage`, and all three firmwares pass on
what lands, and the 1,200 runs give the same answers as before.

## Do not

Change what crosses to the Pi, any number in `config.hpp`, or another chat's files.

## Outcome

Done on 30 Dec 2026, in five commits. Nothing that he does changed, and no fault was found on the way.

1. **Breakages:** `sabotage.py` and `noticed.json` for each of the three, and `test/sabotaging_boards.py` runs them. The old file had put 13
   rules of `ahead.cpp` with the head's, because "ahead" has "head" in it. They ran all the same. The runner now asks that the text it
   breaks is there exactly once. The type checker had never looked at `head-controller/`, and now does.
2. **One way to compile,** `test/compiled.py`, **and one program for the emulator checks,** `test/emulated.py`. `bench/simulated.py` keeps its own copy
   of the first, because the bench also runs outside the tests.
3. **The simulator:** each knob says what it means where it's declared (`sim/knobs.hpp`), and the room's geometry is by itself (`sim/room.hpp`).
4. **The core:** where a zone looks, and what's his own bumper, are each written once (`core/view.hpp`). What he tells the Pi is in
   `core/reports.cpp`. Both builds take their list of the core's files from one place.
5. **The sensor program:** one record for each sensor.
6. **The bench:** what each test needs is named, and finding steady braking is in `slowing.py`.

Left alone, because they were clear: `neck.cpp`, `relay.cpp`, `lights.cpp`, `protocol.cpp`, `main.cpp` and `safety_link.py`.

**Shown by:** the 1,200 runs are the same to the last byte, and so are 250 random runs of the sensor program, with dips, stuck wires and
restarts. 484 of 484 breakages noticed. `check` and `test-all` pass (8,305 tests), and `emulate`, `emulate-head` and `emulate-bench`, the last two with
`--sabotage` too, 18 of 18 and 34 of 34. All the firmwares build without a warning. Every setting of every bench test is what it was. Nothing
here has run on a real board.

**Noticed:** `test-all` took 47 minutes, because it runs every test on one core. That's to be mended by itself.
