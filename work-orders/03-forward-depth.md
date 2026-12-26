# 03 — Propose how to remember an obstacle that has left view

Status: done
Component: Safety controller
Grade: opus
Size: L
Requires: 02
Gate: owner review

## Review item

R1-6, oversight review 1, 24 Dec 2026, against f432a58:

> Forward depth: clearance resets every frame, and the sensors see ±47 mm at the bumper face. Propose
> a way to remember an obstacle that has left view, and say whether splaying the sensors would do
> better.

## Goal

A written proposal, backed by simulation, that the owner can accept or refuse. Nothing in the
controller changes under this order.

## Settled

- **The problem, derived from the code.** `look_ahead()` sets `clearance_` back to "far" on every
  frame. The two sensors sit about 114 mm behind the bumper's face, both facing straight ahead, with
  a 45 degree view, so they see about ±47 mm there. The bumper is ±236.5.
- **It bites early.** From 250 mm/s the limit in `set_speeds()` starts slowing about 112 mm out
  (62 to brake at `approach_decel`, plus the 50 standoff). There the view is roughly ±95 to ±110 mm.
  An obstacle further out than that is never slowed for, although it was seen from further back.
- **Splaying has a cost.** Sensor 0 looks up and sensor 1 looks down (`DepthCfg`). Turn one left and
  one right, and each side loses either the floor or the higher obstacles.
- **Splaying alone can't cover the bumper.** Seeing its corner from there takes about 63 degrees off
  straight ahead. A 45 degree view turned that far starts at about 18 degrees, which leaves a gap in
  the middle. Check this arithmetic before relying on it.
- **The simulator can't show the problem yet.** Its wall is infinitely wide. It needs an obstacle with
  a width and a sideways position, seen by `read_depth()`, felt by the bumper switches and counted in
  `hit`.

## Your call

- The form of the memory. Recommended starting point: keep the nearest few obstacle points in the
  robot's frame, move them by the motors' own odometry each tick, and drop them once they are behind
  the bumper, seen to be gone, or after a set distance travelled.
- Where the prototype lives. Recommended: a pushed branch, `proposal-forward-depth`, not merged. The
  simulator's new obstacle can go on `main`, off by default, with its own test.

## Escalate if

- No option meets the rule under "Done when". Report the best one and what it misses.

## Done when

- `safety-controller/forward-depth.md` compares four arms, the same code with one switch between them:
  as now, memory only, splay only (say which angle and why), and both.
- Each arm runs the same grid at `v_forward`: obstacles 20, 60 and 150 mm wide, sideways positions
  from -230 to +230 mm in steps of 20 or less, driving straight and on two curves each way.
- Each arm reports contacts (`hit` above 0), false slowdowns for obstacles the body would have missed,
  and what it does when a remembered obstacle is taken away. It also reports whether
  `test_slows_before_an_edge_it_can_see` still passes, on both sides of the robot.
- The recommendation follows this rule: the simplest arm that has no contacts for obstacles first
  seen at least 200 mm ahead of the bumper, still sees floor edges on both sides, and always
  lets the robot turn or back away.
- It says what remembering costs when odometry is wrong (wheel slip), and what hardware must change
  if the answer includes splaying.
- `pixi run check` passes on `main`, with `core/` unchanged there.

## Do not

- Merge any change to `safety-controller/core/`, or move a sensor. The owner decides on the proposal.

## Notes

**From the planner, 24 Dec 2026:** `HARDWARE.md`, "Body", now says the depth sensors stay where they are.
By its arithmetic, splaying them 20° keeps a chair leg in view for longer but leaves each side blind to
either low or high things, so it wants the memory in software. Use 20° for the splay arms. They are here
to answer the review's question, not to move the sensors.

**The owner's decision, 25 Dec 2026** (carried here by hardware): **accepted. He gets the memory, and the sensors stay put.** He was told
that it refuses some tight gaps, and sometimes makes the robot back up to see that something has gone. Building it needs an order of its own,
as `safety-controller/forward-depth.md`, "If it's accepted", says.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. **It waits for the owner's decision.** The proposal, with every figure, is
`safety-controller/forward-depth.md`. The prototype and the comparison were on the branch `proposal-forward-depth`, never merged.
The owner had it deleted on 26 Dec 2026, after order 27 built the memory. Its last commit was `417730f`.

- **Recommended: memory alone,** and the sensors stay put. It's the only arm that meets the rule under "Done when".
- **Not in the order: memory isn't enough by itself.** An obstacle takes away only his forward speed, so on a curve he goes on turning into
  it. The prototype's memory therefore looks along the path he's been told to drive.
- **Splaying fails** `test_slows_before_an_edge_it_can_see` on the left, with the edge at 60° across his path. The order's arithmetic on it holds.
- **On `main`:** the simulator has a round post, off by default, with its own tests. `core/` is unchanged by this order.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
