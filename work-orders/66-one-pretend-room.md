# 66 — One pretend room for all his senses

Status: done
Component: Safety controller
Grade: opus
Size: M
Requires: 62
Gate: none

## Review item

Oversight, 28 Dec 2026, with the owner's agreement, about the test that ends step 1 of the owner's road:

> **A drive** (stage 1b). He's sent across a pretend room and arrives. An edge and something in his way each stop him.

## Goal

The safety controller's simulator takes a whole room, with walls on every side and furniture, so that his bumper, depth sensors and drop sensors meet the same things as the pretend lidar of order 62.

## Settled

- **Today it can't.** It has one flat wall, one straight edge and one round post, each a knob. With order 62's room around him, his lidar would see furniture that his bumper drives through, and the drive would prove little.
- **One description of the room, and both read it.** Two would drift apart. It's small and plain: walls and boxes as straight pieces with a bottom and a top, round legs, and edges with a drop.
- **Heights matter.** The lidar sees only at 186 mm above the floor, the bumper touches from 39 to 59, and the depth sensors see from the floor upwards. A table is four legs and a top.
- **The knobs that exist stay,** and mean the same. Hundreds of tests rest on them.
- **The format, agreed with the Pi's side, 28 Dec 2026.** `test/room.py`: plain Python that imports nothing of ours, so that anything can read it without starting a simulator.
  - On one floor plan, in mm. Both sides measure alike already: the point between his wheels, x ahead when his heading is 0, y to the left, and headings in radians, counterclockwise.
  - A `Wall` is a straight piece, with two ends, a bottom and a top. A `Leg` is upright and round: a middle, a radius, a bottom and a top. A `Step` is an edge of the floor: two ends, and how far down it is on the right of the way from the first to the second.
    A box is four walls, and a table's top is four thin ones.
  - A `Room` holds them by name. They can be added, moved and taken away at any moment, so whoever reads it looks again each time.
  - `room.at(height)` gives the walls and legs that cover that height. The lidar asks for 186 mm (`shape.LIDAR`).
- **The first room is the Pi's side's `ROOM`,** from `test/room_sim.py`, with heights. This order changes `PretendLidar` and `test_body_around.py` to read it, in the same commit, with the Pi's side's agreement.
- **Things may come and go while he drives,** by name: a person steps in his way, a chair has moved.

## Your call

- How the room reaches the simulator, which is C++: `core/` isn't touched, and the simulator is told whenever the room changes.

## Escalate if

- It makes the simulator so slow that `check` takes noticeably longer.

## Done when

- In a room with four walls, a table and a step down, driving at each of them stops him, and the bumper, the depth sensors and the drop sensors each notice what they should, from every side.
- A test compares the distance to the nearest thing at the lidar's height, worked out from the room by itself, with what the pretend lidar reports.
- `check`, `sabotage` and `test-all` pass, and none of the present tests has changed.

## Do not

- Put a real room in it. This repository is public, and every room in it is invented.
- Change anything in `core/`.

## Notes

## Outcome

Done, 28 Dec 2026. `test/room.py`, `safety-controller/README.md`, "The pretend room", and `decisions.md` 49.

- **One room for all his senses:** `robot.room = room` for the simulator, and `PretendLidar(room=room)` for the lidar. Give both the same one.
- **He stops for all of it, from every side:** legs, boxes, tables, walls and a step. A person who appears right in front of him is felt on the right side of the bumper.
- **The lidar agrees with the room** to within 40 mm, worked out separately.
- **It costs little:** 20 s in a room of 58 pieces takes 0.34 s, against 0.14 s with none.
- **The review found eight faults in it,** all mended and each with a test: two steps down where only the first counted, a bumper that let go of somebody who moved, and a graze that was counted as a crash, among others.
- **Changed with the Pi's side's agreement:** `test/room_sim.py`, `off()` in `test_body_around.py`, and `test_body_wired.py`, which puts its box into the room by name. No other test changed.
- **Not covered:** his sides, his tail and his head aren't solid. Order 69 has to know if he touches a person, so it needs his outline from hardware.

## Verdict
