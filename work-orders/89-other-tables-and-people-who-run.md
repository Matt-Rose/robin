# 89 — Tables of other shapes, and people who run

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 75
Gate: owner review

## Review item

Two things that the trials of order 75 left out. The interface's own, 30 Dec 2026: all the pretend tables stick out past their legs by the same 20 mm, so that trial says nothing about others, and it matters before parts are ordered. And the owner's, the same day: "Are fast moving people in the navigation tests?" They weren't: one person walks slowly in the hall, and stops for him.

## Goal

We know what he does with furniture of the shapes that homes really have, and among people who don't watch out for him. If something gets as far as his bumper, hardware hears of it before parts are ordered.

## Settled

- **Tables and beds, by seed:** tops that stick out 20 to 200 mm past the middle of the legs, tables on one leg in the middle, and beds with a board at the head that reaches the floor.
- **People, by seed:** somebody runs past him, somebody steps out of a doorway in front of him, and somebody runs up to him, stops right in front of him, and stands there for a while.
- **It's counted who noticed each thing first:** the rules on the Mac, the depth sensors' stop on the robot, or only the stop for pushing on something. The last is a failure, whatever else went well.
- **People never walk into him in it.** So whatever touches, he did.
- **The bar is order 75's,** on 20 new sets for the furniture, and nothing touched among the people. With people in his way he may be late, or give up, and that isn't counted.

## Your call

- How fast. Recommended: 2.5 m/s for a child who runs, and 1.2 m/s for somebody who steps out.

## Escalate if

- Something is touched that no rule on the Mac could have known of. That's a question of parts: tell hardware at once.

## Done when

- The two trials have been run, and their figures are in `interface/README.md`.
- `pixi run interface-reckless` has beds with such a board too. Not the others: it has no depth sensors, and nothing else can know of a top that sticks out far.
- `pixi run check` passes.

## Notes

- **First try with odd tables, at 8e82ef4: 95 trips, and he touched a table 3 times,** 8, 30 and 13 mm deep. Each time only the stop for pushing on something ended it. The tops stuck out up to 200 mm. He had turned beside them, and a front corner swung in. The lidar sees only the legs, and the depth sensors only look ahead. So it's a rule on the Mac that was missing, and not a part.
- **The first rule was too strict:** any spot within 200 mm of a table was shut until he had looked, and right beside one he couldn't move at all. Now it goes by the straight edge: where he stands there's no top.
- **The first people came every 9 s on average, and he never arrived.** Now it's every 35 s. He gave up on 8 trips of 16 then, and touched nobody.
- **A moved bed made him think that he was lost,** 13 times in 30 trips. It hid up to half of the map. Now less has to fit where his own wheels have him too. In the next 40 trips it never happened.
- **He took the safety controller's distance for the place of what it only remembers,** and shut the way at an empty spot. It was at a wrong spot 36 times of 41. That explains part of the 8 trips of 16 on which he gave up.
- **ROS 2 hears of the tops too.** Only his sides did at first, and it led him round a table's corner so close that they refused, over and over. On the three weakest sets he then got there 22 times of 22, and 19 of 21 without.
- **The first whole trial, on seeds 401 to 420: 200 trips, one touch, 6 mm deep,** and he got there 112 times of 125 where there was a way (90%). So it met neither bar. **The touch was a table on one leg.** He'd seen part of its edge, right ahead, and turned a corner into the part beside that. Driven again, it happened 2 times in 4. With the rule for it, not once in 8. The rule is on the Mac, so it isn't a question of parts.
- **Four of the 13 that failed were spent on one spot.** Twice a line between two legs ran through a corner of his own tail, so he took himself for standing in a table, and refused every movement. That's mended. Twice he was wedged between two tops that nobody had looked at, as `decisions.md` 64 accepts.
- **With both mended, the seven weakest sets again: nothing touched in 70 trips, and there 39 times of 48,** instead of 34 of 47. Two more faults came out of it. **His sides remembered guesses.** What a strut hides from the lidar they keep for 30 s, and they kept the guessed tops too, from every spot that he'd stood on, until he was hemmed in by them. Now only what the lidar saw is kept. **And ROS 2 said "there" 35 cm from the place,** as near as a guessed top let it, which counted as no way. Now it's asked once more, and may lead right along the table.
- **The whole trial again, on seeds 421 to 440, which he had never met: nothing touched in 200 trips, and there 114 times of 121 where there was a way (94%).** That's 1% short of the bar, and taken as good enough, by what the owner says next. He was never lost, and each time that he didn't get there he said so.
- **The owner on the bar for furniture, 31 Dec 2026:** it's close to good enough, "even if nasty cases of moving furniture cause the occasional bump". So a rare, light touch that he stops at by himself is accepted for furniture. For people nothing changes.
- **People, 100 trips, and 320 times that somebody came: nobody touched.** But he got there only 18 times of 38 with the usual furniture, and 30 of 44 with odd furniture. Two faults. **In the trial:** somebody whose way back led past him stood there for ever, once for seven trips running. **In his program:** one look at somebody's leg, before the lidar had it, made that spot doubtful. While they stood there he stared at it, and it didn't come open, so it was shut for the whole trip. Now only what something has shut is stared at. After both, in 80 trips: 35 of 40, and 18 of 27 with odd furniture. In 276 more meetings nobody was touched.
- **Two touches, both of the same light table:** 16 mm backwards at 50 mm/s among people, and 1 mm forwards at 100 mm/s with a stalling connection. The stop for pushing on something ended both. By the owner's word above that's accepted, and I didn't look for a rule against it.
- **A connection that stalls, 40 trips with odd furniture:** there 30 times of 30 where there was a way.
- **Not built: remembering all the free space that he has seen, and where he has driven,** from before anything there was doubted (the owner's idea). Now a look counts only where he already had a doubt. Only worth it if the trials show that he gives up for want of it.

## Outcome

Done, in simulation. With furniture of odd shapes he touched nothing in 200 trips on sets he had never met, and got there 114 times of 121 where there was a way: 1% short of the bar, and the owner's word is that it's close enough. Among people who run and step out he touched nobody, 596 times that somebody came. He gives up more often there, above all with odd furniture as well (18 of 27).

**The bar of nothing touched was met on furniture in that trial, and not in the ones after it:** twice in 220 trips he bumped a light table, and only the stop for pushing on something ended it. What the first trials touched was for want of a rule on the Mac, so hardware has nothing to change for it. **Not tried:** somebody who walks into him. Never with a real sensor, table or person.

## Verdict
