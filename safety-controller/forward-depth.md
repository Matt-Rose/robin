# Remembering an obstacle that has left the view

**Built:** the memory, in `core/memory.cpp` (work order 27). The owner accepted it on 25 Dec 2026, from the comparison of four ways that
order 03 asked for. All figures are simulated, at 250 mm/s. Those for the memory are the real controller's, printed by
`pixi run pytest -s test/integration/test_safety_obstacle_memory.py`. Those for the other three ways are the prototype's. Its
branch was deleted on 26 Dec 2026, once the memory was built, so they can't be rerun. Its last commit was `417730f`, which GitHub may have discarded.

## In short

**He remembers obstacles in software, and the sensors stay where they are.** Without a memory he drove into about two thirds of the
posts that his depth sensors had seen in good time. With it he hits none of 317 on the order's grid, and 1 of 280 in cases that
weren't used to tune it. In a random mix of thin, low and shiny things, noise and slip, he hits about 1%, against 74% without. Those were
last seen beyond the memory's reach. In 4,000 random runs he never hit anything that he had remembered.

It costs three things:

- **He refuses tight gaps.** A post that he'd have missed by less than about 30 mm now stops him.
- **He can be held up by something that has gone,** such as a foot. If it was off to one side, he has to back up about half a metre
  to see that it's gone.
- **It doesn't help with what he never saw.** On a curve, a post on the inside can swing in from outside the view. The bumper is still
  the only thing that notices.

## The problem

The two sensors sit about 114 mm behind the bumper's face and see 45 degrees. At the bumper's face that's about 47 mm either
side of the middle, and the bumper reaches 236. The controller worked only from the latest picture, so a chair leg near the
bumper's end was seen from a metre away, slipped out of view, and was hit at full speed.

There's a second fault, which the review didn't mention: **an obstacle only takes away his forward speed.** On a curve he stops going
forwards but goes on turning, and swings the bumper's end into it. A memory that only asked "is something ahead?"
still hit 57 of the 84 posts due on one of the curves, against 64 today.

## The four ways, compared

One upright post, 20, 60 or 150 mm wide, every 20 mm across his path, driving straight and on curves of 1 m and 0.5 m radius
each way. "Seen in time" is first seen at least 200 mm ahead of the bumper. The last row is a different set: other widths,
positions and curves, with 15 mm of noise on every distance.

| | Latest picture only | **Memory (built)** | Splay | Both |
|---|---|---|---|---|
| Hit, of those seen in time: straight | 45 of 83 | **0 of 83** | 27 of 83 | 0 of 83 |
| Hit, of those seen in time: curves | 173 of 234 | **0 of 234** | 187 of 297 | 0 of 297 |
| Hit, of every post in his way | 309 of 423 | 91 of 423 | 247 of 423 | 30 of 423 |
| ...of which never seen | 89 | 89 | 24 | 24 |
| Held up by a post he'd have missed | 0 of 102 | 16 of 102 | 0 of 102 | 22 of 102 |
| Slows for a floor edge he can see, both sides | yes | **yes** | not at 60° on the left | not at 60° on the left |
| Can always back away 150 mm | no: twice he was still turning, and touched it | **yes** | no, the same | yes |
| Other cases, seen in time | 177 of 280 | **1 of 280** | 178 of 320 | 0 of 320 |

By the order's rule, the simplest that has no contacts for what was seen in time, sees floor edges on both sides and can always get away,
**memory alone wins.** Both together misses fewest overall, but fails on the floor.

**Splaying** means one sensor turned 20° left and the other 20° right. 20 is the angle hardware worked with. One of them looks up and the
other down, so the left side loses sight of the floor: at an edge 60° across his path he was still at full speed when the drop
sensors stopped him. They did stop him, at least 24 mm short whatever the angle, against 31 as now. The order's arithmetic holds too: to see the bumper's ends, each sensor would
have to turn about 42°, and that leaves about 19° either side of straight ahead unseen. Splaying would need new mounts, and two more
sensors to do it properly.

## How the memory works

- **It keeps the nearest 32 points** where a zone saw an obstacle within 450 mm of the bumper, and moves them as his wheels turn.
- **It looks along the path he's been told to drive,** 240 mm of it, and slows him so that he stops 50 mm short of the
  bumper meeting any point. That includes turning on the spot. The present rule stays as it is, underneath.
- **It forgets a point** when he sees the thing afresh, when one sensor sees at least 100 mm past it in three pictures running, after
  1.5 m without a sight of it, or when it's behind the axle.
- **When in doubt, it keeps it.** None of these shows that a thing has gone: a wall close behind it, an echo that the sensor doesn't trust,
  something as near in the next zone, or a picture that has it at the edge of the view. A table top leaves by the top edge, for example.
- **It can only slow him.** It never causes a stop that must be acknowledged, and backing straight away is always allowed.
- **The Pi is told** when what holds him has left the view (`Limit.REMEMBERED`), because only backing away will show whether it's gone.
- **It's kept through a stop, and while he's parked,** but not through a crash or a restart of the Pico.
- **After an acknowledged drop or bump it isn't used,** until that has cleared. He's then slow, and going the way he was let.

## What it costs

**When the wheels slip,** the memory is wrong about where things are:

| Slip, whole run | Hit, of 317 seen in time | Held up, of 102 |
|---|---|---|
| None | 0 | 16 |
| Both wheels turn 10% further than he moves | 0 | 16 |
| Both turn 10% less than he moves, as when he's pushed or slides | 2 | 16 |
| One wheel 10% too far | 0 | 18 |
| One wheel 25% too far | 3 | 20 |

**When the obstacle goes away** after he has stopped for it, a 60 mm post here:

| Post's distance to the side, mm | 0 | 40 | 80 | 120 | 160 to 240 |
|---|---|---|---|---|---|
| Before he can go on | nothing, or back up 35 mm if it was tall | 50 mm | 130 to 280 mm | 270 to 370 mm | 450 to 530 mm |

The Pi has to do that backing.

**If he's picked up, or pushed far while his motors are off,** he remembers things where they no longer are. The same backing clears it.

**Turning on the spot close to something** is refused where he'd touch it. He has to back up first.

**Work on the Pico:** the slowest loop, with 32 points and a new picture from both sensors, is about 125,000 instructions, against 27,000
before. Counted on an emulated Cortex-M33 (QEMU). At 150 MHz that's 0.8 ms of the loop's 5, or 1.6 if each takes two cycles. Nothing has been
measured on a real Pico.

## What the simulator can't say

- A post counts as seen if it fills a quarter of a zone's width. That's a guess. Thin, dark or shiny chair legs may be seen later or not at all.
- Only the bumper's bar can touch anything. The wheels, sides and tail aren't modelled.
- Real echoes are messier. A thing so dark that it gives no echo at all looks just like open space, and is forgotten.
- Nothing moves except him. People do.

## If it turns out to hold him up too often

- **Forget after a few seconds as well.** He'd free himself, but would also forget a chair leg that's still there, and nudge it.
- **The owner's two ideas, for then and not now:** let the lidar's map add to the memory or clear it, or give the head a sensor he can point.
  A map from the Mac may safely add caution. Letting it clear a point would let the Mac overrule the Pico, which needs more thought.
