# 27 — Remember obstacles that have left the view

Status: done
Component: Safety controller
Grade: opus
Size: M
Requires: 03
Gate: none

## Review item

R1-6, oversight review 1, 24 Dec 2026: "Forward depth: clearance resets every frame, and the sensors see ±47 mm at the bumper face. Propose a
way to remember an obstacle that has left view, and say whether splaying the sensors would do better." Order 03 proposed. The owner accepted
on 25 Dec 2026.

## Goal

Move order 03's prototype into the controller, so that he stops short of a chair leg he has seen and can no longer see.

## Settled

- Memory in software, sensors where they are, and its costs (`decisions.md` 22).
- It can only slow him. It never causes a stop, and backing straight away is always allowed.
- The rule that works from the latest picture stays, underneath.

## Your call

- Where the code goes. Recommended: a class of its own in `core/`, so that each rule can be tested by itself.

## Escalate if

- The real controller does worse than the prototype on the grid.
- It needs more than half of the loop's 5 ms.

## Done when

- None of the grid's posts that were seen in time is hit, and at most 1% of those in the cases that weren't used for tuning.
- He can always back away, and still slows for floor edges on both sides.
- Each rule has a unit test and a sabotage that it catches.
- The Pi is told when what holds him is out of view.
- Its time on the Pico is measured as well as it can be without one.

## Do not

- Add the lidar's map, a sensor in the head, or forgetting by time.

## Notes

- **A fault in the prototype, fixed here:** a new picture from one sensor made it use the other sensor's old picture again. That put
  points back where they had been, and counted "three pictures running" about twice as fast as meant.
- **A rule left out:** the prototype wouldn't call a thing gone if a neighbouring zone still saw something as near. Without that rule
  every figure is the same.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. In simulation only.

- **The grid:** 0 hit of 317 seen in time. **Other cases:** 1 of 280. As the prototype, and never trapped. Floor edges are seen on both sides.
- **One cost changed:** something 40 mm to the side that goes away now needs 45 mm of backing up before he sees that. The prototype needed none.
- **On the Pico:** about 120,000 instructions in the slowest loop, counted on an emulated Cortex-M33: 0.8 to 1.6 ms of 5.
- `test/unit/test_safety_memory.py` has the rules, `test/integration/test_safety_obstacle_memory.py` the grid, and `sabotage.py` 24 new entries.
- The Pi's side gets `Limit.REMEMBERED` in the status. The message's layout hasn't changed.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
