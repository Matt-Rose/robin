# 01 — Caster trail in config, and the reverse margin at 24, 30 and 35 mm

Status: done
Component: Safety controller
Grade: sonnet
Size: M
Requires: none
Gate: none

## Review item

R1-4, oversight review 1, 24 Dec 2026, against f432a58:

> Reverse margin: sim.cpp assumes a 24 mm caster trail, and the chosen caster is probably about
> 30.5 mm. Make the trail a config value the sim reads, and report the reverse margin at 24, 30 and
> 35 mm. Hardware will measure it and may move the tail sensors back.

## Goal

One home for the caster's geometry, and three numbers the hardware side can use to decide whether
the tail sensors must move back.

## Settled

- **The trail goes in `core/config.hpp`**, in the geometry block, and `sim/sim.cpp` reads it. The 24
  is written into `lift()` and `move()` (search for `cast_x`). The swivel's position, -277, is beside
  it each time and is caster geometry too, so it moves with it (`decisions.md` 10).
- **The default becomes 30.5**, from the maker's figures, with a comment saying it isn't measured yet.
  Amended 24 Dec 2026: this said 24 until hardware gave a sourced figure (Notes). The controller
  doesn't use the trail, so this changes nothing the robot does.
- **Margin** means how far short of the edge the caster's contact point stays, at its worst: minus the
  largest `caster_overrun`. Negative means it went over.
- **Start close to the edge.** After driving forwards, the caster trails behind its swivel and reaches
  furthest back. In reverse it swings round within a few hundred millimetres, which hides the
  problem. The existing tests start too far away to see it: `test_stops_at_an_edge_behind` starts
  about 360 mm off, and the sweep in `test/integration/` at least 84 mm off.
- **Use an edge whose lower floor returns nothing** (`edge_drop` 2000) as well as the usual one. The
  controller then waits for a second reading (`floor_misses`), so it stops later. This is probably the
  gap between hardware's arithmetic, which allows for it, and the planner's first probe, which didn't
  try it.
- **The tail sensors move back 7 mm**, mounted at -319 and landing at -343, everything else about them
  unchanged. Hardware's decision for the first build (second note, below), and this order makes it,
  because the repo goes first. Change the comments in `config.hpp` and `fx` in `sim.cpp`, or only
  config if order 05 has run. Then leave a message for hardware, who move the 3D model to match.
- **The close-start unit test must pass at the new position.** Don't choose easier starts to make it pass.

## Your call

- How to vary the trail in a test. Recommended: `cfg.caster_trail` in `Sim::set`, like
  `cfg.v_forward`.
- The grid. Recommended at least: tail beam centre 4 to 100 mm from the edge in steps of 2, caster
  0 to 1.6 rad away from trailing straight behind, edges square and up to 45 degrees oblique, several
  seeds, full reverse speed.
- Where the measurement lives. Recommended: a test in `test/integration/` that prints the three
  margins, plus a small close-start case in
  `test/unit/test_safety_rules.py`.

## Escalate if

- The margin at 30.5 mm is negative with the tail sensors 7 mm back. Then the first build's fix isn't
  enough, which is news for the owner and hardware before anything else.

## Done when

- `grep -nE '\b(24|277)\b' safety-controller/sim/sim.cpp` finds no caster geometry.
- `safety-controller/README.md` has the margins at 24, 30, 30.5 and 35 mm in one place, each with the
  tail sensors landing at 336 (the old position), 343, 361 and 376 mm behind the axle, for both kinds
  of edge. It gives the
  braking rate and delays they assume, and repeats the 30.5 mm row at a pessimistic braking rate
  (`brake` 1000).
- The outcome reads the result by this rule: a negative margin means the tail sensors must move back,
  or reverse must be slower, before a caster with that trail is fitted. It also says how far back the
  sensors would have to go to restore the 24 mm margin.
- The config comment on `v_reverse` ("as little as 35 mm") agrees with the trail and the new position.
- `pixi run check`, `pixi run test-all` and `pixi run sabotage` pass.

## Do not

- Change `v_reverse`, or move the tail sensors further than the 7 mm. That waits for hardware's
  measurement and the owner.

## Planner's probe

A quick run on a scratch copy at f432a58 (square edge, one seed per start, close starts) put the
caster 8 mm short of the edge at 24 mm, about 2 mm short at 30 and 30.5, and about 3 mm **over** at
35. A second run, with a lower floor that returns nothing, put it about 1 mm **over** at 30.5 with
today's tail, and well short with the sensors 25 mm further back. These show the question is live. They
aren't the measurement: don't cite them.

## Notes

**From hardware, 24 Dec 2026** (reasons and sources in `HARDWARE.md`, "Body"):

- The trail is 30.5 mm by the maker's figures, not measured. It's the best figure there is, so hardware
  asks for it as the default instead of 24. Whether to amend "The default stays 24" is the planner's call.
- Hardware's own arithmetic puts the margin at +3 mm at 24, −3.5 at 30.5 and −8 at 35: about 5 mm
  worse than the planner's probe. Trust the simulation, and say in the outcome why they differ, if it's
  clear.
- The tail sensors can go back 7 mm in today's tail, 25 mm as planned, about 40 at most. Please also
  report the margins with them 25 and 40 mm further back.

**From hardware, 24 Dec 2026, second note.** Yes: the tail sensors go back 7 mm in the first build,
without waiting for the caster. The tail hasn't been printed, so nothing is lost.

- **New position: 319 mm behind the axle, landing at 343** (now 312 and 336). Height, tilt, sideways
  position and the 119 mm baseline don't change.
- The tail's rear corners must grow 3 mm. Without that the sensor's pocket leaves 0.6 mm of plastic.
  The turning sweep stays at 343 mm, because the middle of the tail still reaches furthest. (model)
- The repo goes first (`decisions.md` 10): once this order has moved the numbers here, hardware moves
  the 3D model to match. The owner has been told, and can object before then.
- **7 mm is the least, not the final answer.** At a 35 mm trail, hardware's arithmetic still puts the
  caster 1 mm over. The move to 25 mm still waits for the real caster, which will be measured before the
  tail is printed.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6, not the Sonnet that the Grade names: the owner asked for orders 08, 05, 01
and 04 in one go. The margins are in `safety-controller/README.md`, "Reverse margin".

- **With the 30.5 mm trail, the old position is not safe and the new one is.** Over a floor that returns nothing, the worst
  goes from 1.0 mm over the edge to 6.0 mm short of it. Braking at 1000 mm/s² instead of 1500 leaves 4.5.
- **By the rule above:** at the old position, trails of 30, 30.5 and 35 mm are all negative, so the tail sensors had to
  move back. At the new one none is. A 35 mm trail would keep only 1.5 mm, which the hand arithmetic below puts at 1 mm
  over, so a caster like that needs them further back still.
- **To restore the margin of a 24 mm trail:** 6.5 mm back for a 30.5 mm trail, so the 7 mm does it. 11 mm for a 35 mm
  trail.
- **Why hardware's arithmetic is 2.5 mm lower:** it adds up every worst delay at once, with 10 ms for the motor to act, and
  the simulator has no such delay. Whole rpm also hold reverse to 95 mm/s, not 100. Its figures come out exactly the
  same when worked again. Where they disagree, plan by the arithmetic: the motor's delay is real, if unmeasured.
- The close-start test, `test_stops_at_an_edge_just_behind`, fails with the tail where it was, and passes now. It's in
  `sabotage` too.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
