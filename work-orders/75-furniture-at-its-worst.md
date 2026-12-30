# 75 — Finding his way among furniture at its worst

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 65, 73, 74
Gate: owner review

## Review item

The owner, 29 Dec 2026, on hearing that no table lower than 700 mm had been tried in the trial of finding his way (order 65):

> Furniture comes and goes in the house and we should assume worst cases for it. Should we occasionally use the cameras to cross check the lidar mapping?

## Goal

He finds his way in a home where furniture comes and goes, without being told about any of it. A low table, a bed on legs or a chair that wasn't there yesterday costs him a detour, and not a try after try at the way under it.

## Settled

- **The worst is assumed. The lidar seeing a way isn't enough.** It sees at 186 mm, and he's 450 mm tall at most (`HARDWARE.md`). A gap between two thin things, as between a table's legs, counts as shut until his depth sensors have looked into it and found it open up to `obstacle_high`.
- **Any sense may shut a way. Only the depth sensors may open one that the lidar can't judge.**
- **Both fade.** "Open" wears off, because somebody may have moved a table there. "Shut" is looked at again when he next passes near, and never by touching.
- **Nobody measures furniture or marks it by hand.** An adult only marks where he may never go, as before: a step down.
- **What stops him is still the safety controller.** This only saves him from asking for what it will refuse.

## Your call

- Which gaps count as doubtful. Recommended: between two uprights under 100 mm thick that stand free of a wall, up to 2 m apart. A door's frame belongs to walls on both sides.
- How long "open" lasts. Recommended: that outing.
- What he does when the only way is doubtful. Recommended: drives up to it slowly, looks, and then decides.

## Escalate if

- He can't get about an ordinary furnished room any more, because too much counts as shut.

## Done when

- `test/interface_home.py` has a low table with its top at 400 mm and its legs 1 m apart, a bed that's open underneath, a chair with its seat at 450 mm, and a thin top, 15 mm. Between trips, some of them move, come or go, by seed.
- The ten trips of order 65, from 20 seeds: he arrives 19 times in 20 where there's a way, and says that there isn't one where there isn't. No part of him touches anything, and he asks for the same way under a table no more than twice in one trip.
- The figures are in `interface/README.md`, beside the first trial's.
- `check` and `interface-sabotage` pass.

## Do not

- Lower `obstacle_high`, or ask for it.
- Use the cameras. That's 76.

## Notes

- **Two legs from 0.4 to 2 m apart are doubtful.** Closer than that he doesn't fit through anyway. Two that are both on the map as part of something large aren't, nor are two with a wall between them.
- **"That outing" became 10 minutes for open, and one trip for shut.** Longer, and he stayed away from where a table had been.
- **"Drives up to it slowly" is done by planning:** everything doubtful is shut until ROS 2 has found no way and he has waited 3 s (the plan was "twice", but `TRIES` counts ROS 2's own steps, and it takes three for each round). Then he may go as near as 0.75 m, where both depth sensors see into it.
- **Found on the way:** among strange furniture ROS 2 stayed 10 cm out about where he was, so he thought that he was lost. He now looks for himself (`Plan.near`). And with a chair close behind him he couldn't get away, so he also tries forwards.
- **He touched a wall on two trips,** 59 and 9 mm deep, with his tail or side. Order 78's code, on main since then, had the same gap. `sides.py` now checks every movement by the lidar. Its first version still let him touch something on 3 trips of 200, and its second on 1: he crept nearer a little at a time, a strut hid a chair's leg, his lidar looked under a bed, and a wall seen along its edge ended later than its last reading.
- **"Lost" was mostly the trial's own fault.** Two runs side by side shared one file of where Robin stands, so one was told that he stood where the other did. Each now has a copy. But once ROS 2 really hadn't started, and he said that he was lost: now it's started afresh.
- **The fifth trial failed by one touch,** at about 131 trips: the corner of his bumper went 55 mm over the edge of a thin table. Nobody had looked at that edge, and it counted as open once he came within 3 cm of it, or drove along it. Now nothing is open before he has really been through it, and his sides are told of every place that isn't known to be open. A pretend him, driven past such a table at many angles, touched it on 4 of 132 passes before, and on none of 412 since.
- **The sixth failed too,** by a little: 121 of 129 there where there was a way (94%), and one touch, 9 mm. A pretend wall had no thickness, so along its end the lidar saw nothing of it, and his tail met it in a doorway. The pretend inside walls are 100 mm thick now, as real ones are. And he had become too careful: where he had looked through the middle of a gap and found it open, its ends still held his sides back. A table's edge goes from leg to leg, so now the whole gap is open then.
- **Pushing on something that he can't see, he tried the same again on each new trip,** and lost six trips by it. Now he doesn't repeat that movement until he's 10 cm away or has turned, and goes another way.
- **Two runs heard each other's lidar** when their numbers for ROS 2's network fell together, so both were lost. That was the trial's fault, and could only happen with several at once. Now each holds its number while it runs.
- **Trials one to six all had seeds 41 to 60,** and each mend was made for what they showed. So since then only a trial with 20 new ones counts (the agent's planner asked for that).
- **The seventh got there often enough, and touched a table once:** 115 of 119 where there was a way (97%), and 18 mm over the edge of a low table, in a gap too tight to count either way. He took a table's edge to run from leg to leg, and its top sticks out past them, by 20 mm here. Now he allows 40 mm (`OVER`, a guess).
- **Not tried: tops that stick out farther, and tables on one leg in the middle.** All the pretend tops stick out by the same 20 mm, so this trial says nothing about others. Past 40 mm only his depth sensors, and stopping when he pushes on something, are left. That's the next trial, and matters before parts are ordered.
- **One of its trips ended as "broken" after a second,** because the Mac was too busy with tests to send his wheels' figures for 1.5 s. Slow Wi-Fi could do the same to a real trip. It's to become 5 s, in a change of its own.
- **The eighth failed clearly,** on seeds 81 to 100: 101 of 117 where there was a way (86%), and 19 mm over the edge of a bed. He gave up beside a chair in the hall, and then on the next trips from the same spot. The 40 mm weren't the cause: nothing held his sides. His own marks had filled the way. ROS 2's place for him wobbles, by 36 mm half of the time and up to 100, so his depth sensors marked one chair in many places, and the wall too. At the bed he was 7 cm from where he thought he was.
- **So now what he sees of the walls says where he is,** more exactly than ROS 2 does (`Plan.closer`): 10 mm out half of the time, and 24 at most, apart from a shift that the whole map has. All that he remembers of things close by goes by that, and ROS 2 plans by it too. Its own finder now only says roughly where he is.
- **Then the seven worst sets were tried over and over,** and each miss was looked into, until 40 of 43 got there and nothing was touched. They had been 28 of 44. What was wrong:
  - **A chair in front of him was taken away between two trips,** and the safety controller remembers it until it sees past it, which it can't from so near. So he took empty floor for shut. Now he steps back 0.25 m and looks again before he decides.
  - **He looked for half as long as he should have,** because some places were counted twice for one picture.
  - **His tail was 7 mm from the frame of the door that he had come through,** so he couldn't turn, and stood there wanting to. Now he turns as he creeps on.
  - **Things were drawn too wide.** From 1.3 m a depth sensor's column is 115 mm wide, and all of it was marked. And a table's edge was drawn by squares of 50 mm. So a gap of 600 mm closed.
  - **Something remembered from an earlier trip was 6 cm in front of his bumper,** too near to be looked at, so he was shut in. Now he steps away from it.
  - **ROS 2 gave up while he was still finding out what was open.** Now it's asked once more.
- **The ninth, on seeds 101 to 120, touched nothing in 200 trips, and still failed:** 113 of 123 there where there was a way (92%). His own marks weren't at fault this time. What was:
  - **ROS 2's own check of whether he'd touch something** (4 misses). It reckons in squares of 30 mm, so a bed 11 mm from his tail counted as touching him, and it refused every movement, straight away from the bed too. `sides.py` checks the same thing exactly, for every request to his wheels, and always lets him move away. So ROS 2 doesn't check it any more.
  - **On the same squares a radius of 0.25 m comes to 0.27** (2 misses), which shut gaps of 600 mm. It's 0.238 m now.
  - **Hemmed in between a wall and a bed that had been taken away** (seen when one of those sets was tried again). His own mark held him from ahead, the wall from behind, and he can't look at anything so near. But the safety controller had been held up there, and from the same spot now saw far ahead. So it's gone.
  - **A rounding error held him,** also seen then. Nearer than 10 mm to something he may only move away, or straight along it. But straight along, the distance came out smaller in the last decimal, so now and then he couldn't leave.
  - **He was only ever asked for what he had no room for.** Now, after 5 s of that, he does 2 s of anything that he has room for, each time something else first.
  - **Something stood on the very place, or beside it** (4 misses). Within 0.3 m counts as there, but only if ROS 2 said so, and it said that there was no way. Now his own place decides.
- **Trying those sets again he touched a chair, by 1 mm.** Its legs are 0.37 m apart, and nothing under 0.4 m counted as doubtful, because he doesn't fit through. The corner of his bumper does, and it met the seat. So his sides are told of a seat between such legs too (`SEAT`), and nobody has to look there. It was in all nine trials, and ROS 2's own check had hidden it.
- **The tenth, on seeds 121 to 140, got there often enough, and touched two things:** 123 of 126 where there was a way (98%), and 9 mm over the edge of a bed and 21 over a table's. Both stood against a wall. A leg 5 cm from a wall didn't stand clear, so it wasn't one, and he didn't know of the edge that goes to it. Now something thin that stands out from a wall is a leg too, together with one straight out from there. (The second half of that was the twelfth's touch.)
- **The same bed once more, 10 mm:** all four legs known, but a dot on the map lay between two of them, from a table that had stood there when the map was made. That counted as a wall. Now only something large does.
- **An hour's trial finds a touch or two, so there's a faster way now:** `pixi run interface-reckless`. Nothing but the lidar and the two files that keep him off things, no ROS 2, no depth sensors and no safety controller, and somebody reckless steers him past the edges of furniture that has just been put down round him. It takes 2 to 4 s for a round of 50. It found the seat of a chair, which had taken a whole trial, in the first minute, and then: a leg between a far thing and a near one, a leg 2 cm from a wall, one at the end of a wall, and a corner that a wall hid. The rules for beds at a wall and for the fourth corner come from there. **The one at the end of a wall isn't mended:** with a wall behind it on one side only, it's no leg.
- **At first it was too kind.** He knew where he was at once, and stopped at once, and 500 rounds couldn't tell the new rules from the old. With the trial's delays, breaks and wheels, it soon found him in walls that he saw perfectly well.
- **The lidar sees the front of a leg, and that was taken for its middle.** Seen from the other side of a table, its edge was up to 2 cm out, which is all that there was to spare.
- **A bed right across a doorway, 4 cm behind the wall, can't be known from the lidar,** and he may back into it. Ahead of him the depth sensors see it. Nothing stands within 0.7 m of a door in the fast test.
- **The eleventh, on seeds 141 to 160, got there often enough, and touched one thing:** 123 of 128 where there was a way (96%), and a table's top, which he pushed on until he was stopped. He'd looked there on earlier trips, when it was empty, and a look counted for 10 minutes. Then the table was put there. Now a look counts only if it's newer than the legs on both sides of it. A leg that he loses sight of for less than a minute is still the same one. The fast test below can't show this: it was given looks from before, and in 240 rounds the old rules touched nothing either. A test of `worst.py` alone does.
- **On that trip his depth sensors had seen the edge as well,** but his sides were told of the middle of its square, which was 1 cm farther off. Now they're told of the place itself.
- **The pretend table didn't push back as it should,** so he got 36 mm into it before the stop, and deeper each time he was sent again. The safety controller's simulator now pushes square to what he's touching. So how deep he was in the trials before that is no guide.
- **Four of its five misses were one set, where marks up to half an hour old held him fast.** Tables and chairs had been there on earlier trips. Their legs had all gone, but what he'd seen between them was still doubtful, and too near to be looked at. Now that goes when the legs do, unless he saw it on this same trip.
- **The twelfth, on seeds 161 to 180, got there nearly always, and touched one thing:** 113 of 114 where there was a way (99%), and a table's top, which he turned into. He knew both legs of that edge. But a box stood 11 cm behind one of them, and seen at a slant it ran straight on to both sides of that leg, like a wall. A leg at a wall counted only together with one straight out from there, to spare him pipes, so there was no edge. That rule has gone: nothing beside a leg says any more that there's no edge.
- **The thirteenth, on seeds 181 to 200, got there often enough, and touched one thing:** 118 of 122 where there was a way (97%), and a table's top, 5 mm deep, while he backed. He stopped by himself. On that trip he had seen most of that edge. But earlier his depth sensors had missed 20 cm in the middle of it, in ten pictures from each, so that part counted as open. The table's top is 15 mm thick. **Now a gap that he doesn't fit through isn't one beside a part that he has seen.** That can't cost him a way.
- **Three of the four that didn't get there were one thing, and it's left as it is.** He had driven in beside a bed, and by his own reckoning stood so near to it that any move might touch it. So he stayed there, trip after trip, until the bed was moved. That's safe, and somebody can push him away.
- **The fast test leaves boxes beside furniture now.** At first it didn't show the fault, with 600 rounds. It does since they're left where people leave them, alongside a table and a little behind the line of its edge.
- **Tried again on six sets, he touched nothing, but asked 12 times for the same way under a table.** It stood in a doorway that he only fits through with nothing to spare. He crept up to it, the safety controller held him, he waited and crept again, for five minutes. Now he asks twice from one spot, and no more on that trip.
- **Programs left over from a broken-off trial ran on for over an hour,** and slowed the ones after it. If Robin's own program is killed, ROS 2 now ends with it.
- **The trial was run fourteen times.** The first two failed. The third and fourth were stopped, because one of ROS 2's programs went deaf in the middle of a run and every trip after that failed: `decisions.md` 64 says why, and what it uses now. In the same logs, one "forget what you saw" that wasn't answered in time ended a trip with all of its tries left. Now it can't.
- **Shut for having stood there:** nearer than 0.41 m his upper depth sensor sees nothing, so whatever he stood in front of could never come open, and he hemmed himself in. A test beside the depth sensors' own now holds the two together.
- **Hemmed in by furniture put down beside him,** he now turns and looks at it.

## Outcome

The fourteenth trial, on seeds 201 to 220, passed: there 119 times of 119 where there was a way, "no" all 60 times that there was none, 5 of 21 ways that were too tight to count, nothing touched, and never more than one try under the same table in a trip. The thirteen before it all fell short or were stopped, six of them only by a touch or two. So he's good at this, and one good trial isn't proof that he'll never touch anything.

**Left for orders of their own:** tables whose tops stick out farther than 20 mm or that stand on one leg, beds with a headboard, people who run or step out in front of him, and a connection that stalls for 2 s. `interface/README.md`, "Finding his way", has the rules and the figures, and `decisions.md` 64 the reasons. Never with a real lidar, table or floor.

## Verdict
