# Remembering an obstacle that has left the view: a proposal

For work order 03. **Nothing here is built into the controller.** It's for the owner to accept or refuse. All figures are
simulated, at 250 mm/s. The prototype is on the branch `proposal-forward-depth`, and its `safety-controller/compare_depth.py` prints every
figure here in about a minute.

## In short

**Recommended: remember obstacles in software, and leave the sensors where they are.** Today he drives into about two thirds of the
posts that his depth sensors saw in good time. With a memory he hit none of 317 on the order's grid, and 1 of 280 in cases that
weren't used to tune it.

It costs three things:

- **He refuses tight gaps.** A post that he'd have missed by less than about 30 mm now stops him.
- **He can be held up by something that has gone,** such as a foot. If it was off to one side, he has to back up about half a metre
  to see that it's gone.
- **It doesn't help with what he never saw.** On a curve, a post on the inside can swing in from outside the view. The bumper is still
  the only thing that notices.

## The problem

The two sensors sit about 114 mm behind the bumper's face and see 45 degrees. At the bumper's face that's about 47 mm either
side of the middle, and the bumper reaches 236. The controller works only from the latest picture, so a chair leg near the
bumper's end is seen from a metre away, slips out of view, and is hit at full speed.

There's a second fault, which the review didn't mention: **an obstacle only takes away his forward speed.** On a curve he stops going
forwards but goes on turning, and swings the bumper's end into it. A memory that only asked "is something ahead?"
still hit 57 of the 84 posts due on one of the curves, against 64 today.

## The four ways, compared

One upright post, 20, 60 or 150 mm wide, every 20 mm across his path, driving straight and on curves of 1 m and 0.5 m radius
each way. "Seen in time" is first seen at least 200 mm ahead of the bumper. The last row is a different set: other widths,
positions and curves, with 15 mm of noise on every distance.

| | As now | Memory | Splay | Both |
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
- **It forgets a point** when he sees that place afresh, when he sees past it in three pictures running, after 1.5 m without a sight
  of it, or when it's behind the axle.
- **It can only slow him.** It never causes a stop that must be acknowledged, and backing straight away is always allowed.

## What it costs

**When the wheels slip,** the memory is wrong about where things are:

| Slip, whole run | Hit, of 317 seen in time | Held up, of 102 |
|---|---|---|
| None | 0 | 16 |
| Both wheels turn 10% further than he moves | 0 | 16 |
| Both turn 10% less than he moves, as when he's pushed or slides | 4 | 16 |
| One wheel 10% too far | 0 | 17 |
| One wheel 25% too far | 3 | 17 |

**When the obstacle goes away** after he has stopped for it, a 60 mm post here:

| Post's distance to the side, mm | 0, 40 | 80 | 120 | 160 to 240 |
|---|---|---|---|---|
| Before he can go on | nothing, he sees it's gone | back up 210 mm | 300 mm | 500 to 530 mm |

The Pi has to do that backing. It's told that an obstacle is holding him, but not whether it's a remembered one, so it would need to be.

**Turning on the spot close to something** will now be refused where he'd touch it. He has to back up first. Today he'd turn into it.

**Work on the Pico:** at most 768 short steps every 5 ms. That should be a small part of the time, but it hasn't been measured on a chip.

## What the simulator can't say

- A post counts as seen if it fills a quarter of a zone's width. That's a guess. Thin, dark or shiny chair legs may be seen later or not at all.
- Only the bumper's bar can touch anything. The wheels, sides and tail aren't modelled.
- Nothing moves except him. People do.

## If it's accepted

A new work order would move the prototype into `core/`, with a unit test and a sabotage entry for each rule above, tell the Pi when it's
a remembered obstacle that holds him, and measure its time on the Pico. No hardware changes.

**The other choice for something that has gone** is to forget after a few seconds as well. He'd free himself, but would also
forget a chair leg that's still there, and nudge it. I'd start without that.
