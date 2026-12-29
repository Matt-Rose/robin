# 75 — Finding his way among furniture at its worst

Status: queued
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

## Outcome

## Verdict
