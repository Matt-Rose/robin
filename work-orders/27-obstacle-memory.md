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
- **A code review found six more, all fixed.** Three could make him forget a thing that was still there: a wall close behind it, an echo that
  the sensor doesn't trust, and a table top or bar leaving by the top of the view. The last failed in the simulator at most speeds. The
  others: the sensors' looks counted together, the Pi told "out of view" of something in plain view, and a thing's end moving in when two
  sights were merged.
- **Why the grid hadn't shown them:** it had only tall, lone posts in open space, and a tall post is saved by its upper part. There are now tests
  with low things, thin things, walls, bad echoes and overhead bars, and a random mix of 4,000.
- **The firmware** now tells "no echo" from "an echo that it doesn't trust" (`kUnsure`). That line has only been compiled.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. In simulation only.

- **The grid:** 0 hit of 317 seen in time. **Other cases:** 1 of 280. As the prototype, and never trapped. Floor edges are seen on both sides.
- **A random mix:** about 1% hit of those seen in time, and none that he had remembered.
- **One cost grew:** when something tall straight ahead goes away, such as a person stepping aside, he must back up about 35 mm to see that.
  The prototype needed nothing.
- **On the Pico:** about 125,000 instructions in the slowest loop, counted on an emulated Cortex-M33: 0.8 to 1.6 ms of 5.
- `test/unit/test_safety_memory.py` has the rules, `test/integration/test_safety_obstacle_memory.py` the grid, and `sabotage.py` 35 new entries.
- The Pi's side gets `Limit.REMEMBERED` in the status. The message's layout hasn't changed.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
