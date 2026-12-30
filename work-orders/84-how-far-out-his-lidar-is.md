# 84 — How far out his lidar is

Status: done
Component: Pi's side
Grade: opus
Size: S
Requires: 60, 62
Gate: none

## Review item

The interface chat, 30 Dec 2026, from its trials of order 75:

> his lidar in the simulation is 5 mm out at random. The maker of the RPLIDAR C1 only promises 30 mm at most. From about 10 mm on my rules see table legs along bare walls that aren't there. So the real one's spread has to be measured before he drives: standing still in front of a plain wall, at 0.5, 1 and 2 m, a few hundred turns each.

## Goal

A tool that somebody runs once beside him, before he first finds his own way: he stands still in front of a plain wall, near and far, straight and at a slant, and it says how far out his lidar's readings are, and in what way. The interface then knows whether its rules for table legs hold with the real one, and the simulated lidar gets the real figures instead of a guess.

## Settled

- **He stands still, and no wheel turns.** The safety controller is told to stay parked, as in "Is he wired right?" (order 60). Meanwhile `robin-drive` is stopped, and it's started again however the tool ends.
- **His eyes are lit and at least half open while it turns,** as always (`body/README.md`, "What he senses around him").
- **It tells apart four things,** because one figure would hide which of them makes a leg out of a wall:
  1. How much one direction differs from turn to turn. That's what the simulator's 5 mm stands for.
  2. How far the average of each direction is from a straight wall. That stays the same however many turns are taken together.
  3. Whether neighbouring readings are out together. A few that are out the same way look like a leg, and single ones don't.
  4. How many readings are missing or far off.
- **An error that's the same all along the wall is said by itself.** It moves the wall, and doesn't put a leg on it.
- **Every turn is kept, in a folder on the Mac,** so that the interface can try its rules on the real thing. What a lidar sees is a plan of somebody's home, so the folder is private, nothing is written to the Pi's card, and only figures come into this repository.

- **Where he stands** (the interface's answer, 30 Dec 2026): straight on at 0.5, 1, 2 and 4 m, because it looks for legs that far, and at 45 and 70 degrees from straight on at 1 m, because he passes most walls at a slant.
- **Then a thin leg,** 2 to 4 cm wide, 5 cm in front of the wall, at 1 m, and once more with a dark or shiny one. The rules take what stands out by more than 3 cm for a leg, so this shows whether he'd see it at all.
- **The limits, which are the interface's guess, and the tool says so.** For the spread from turn to turn: up to 5 mm is fine, from 5 to 10 mm the interface has to run its rules on the recording, and from 10 mm on they have to change. They come from simulated readings that were each out independently, the same at every distance. An error of 20 mm that was the same all round made no false legs.
- **The turns are kept as `Slice`, one to a line, in JSON.**

## Your call

- A command of its own, or a part of `pixi run wired`. Recommended: its own, because it needs a free wall and takes longer, and `wired` is run again after every repair.
- How many turns at each distance. Recommended: 300, which is 30 s.

## Escalate if

- The lidar can't be read for that long without the motors' relay being on.

## Done when

- `pixi run check` and `pixi run body-sabotage` pass.
- On the pretend lidar it gives back what was put in, for each of the four by itself: a spread of 5 and of 15 mm, a bent wall, neighbours that are out together, and missing readings.
- It refuses to judge if he was moved, or if what's in front of him isn't one plain wall, and says so.
- `body/README.md` says how to do it, and it's on the list of what the owner has to try once he's built, before "Make a map".
- With a leg in front of the wall, it says in how many turns the leg stood out by more than 3 cm, and by how many readings.

## Do not

- Turn a wheel.
- Change the simulated lidar's 5 mm, or the interface's rules. The first waits for the real figures, and the second belongs to the interface.
- Put a recording in this repository.

## Notes

- The real measurement can't be done until there's a robot. This order is done when the tool works on the pretend lidar.

- **He isn't turned for the slants,** a change from "Settled". The lidar sees all round, so the ends of the same wall are at a slant already: 45 degrees from 0.7 m and 1.4 m away, 70 degrees from 1.5 m. That needs 1.7 m of bare wall to each side, and with less it says that it wasn't measured.

## Outcome

The tool is `pixi run lidar-wall`: `body/system/lidar_wall.py` on the Mac, `wall_look.py` on the Pi, and the sums in `wall.py`. On made-up readings each of the four comes out as it went in, and a recording from the whole pretend robot gives back the simulator's 5 mm. How to do it is in `body/README.md`, "How far out is his lidar?". The real measurement is on the owner's list, for when he's built. The recordings are a second way out for what the lidar sees: the same section says why, and what limits it.
