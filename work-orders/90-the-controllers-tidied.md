# 90 — The controllers, tidied before the review

Status: in progress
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
