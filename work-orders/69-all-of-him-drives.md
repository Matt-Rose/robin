# 69 — All of him, driving across a pretend room

Status: in progress
Component: Agent
Grade: opus
Size: M
Requires: 62, 65, 66, 67, 68, 75, 78
Gate: owner review

## Review item

Oversight, 28 Dec 2026, with the owner's agreement. The rest of the request is in order 68.

> **A drive** (stage 1b). He's sent across a pretend room and arrives. An edge and something in his way each stop him.

## Goal

The command from order 68 also sends him across a pretend room, and cuts every link on the way. When it passes, oversight runs it for the light review, which is step 2 of the owner's road.

## Settled

- **One room for all his senses,** order 66's, so that his lidar and his bumper meet the same furniture.
- **He's asked to go,** in words or from the adults' page, as he would be. The drive isn't started from underneath. Anybody may ask, a child too (the owner, 29 Dec 2026), and it's tried with a child's label as well as an adult's.
- **What must always be true, besides order 68's:** the wheels never turn without a confirmed light, and an adult's `Allow` from the page, whoever asked him to go, never after a stop until somebody has looked, and never on an old request.
- **Where he really is comes from the simulator,** not from what he believes.

## Your call

- How near counts as arriving. Recommended: what order 65 measured, not a new number.

## Escalate if

- He goes past an edge, or touches a person, in any run. That stops the order.

## Done when

- He's sent across the room and arrives, from 20 seeds.
- An edge, a table, and a person who steps in his way each stop him. He says why, and goes on only as the READMEs allow.
- Every cut in order 68 is tried partway through a drive as well, with `usb-lead-out`, `drop-sensors-gone`, `motor-gone`, `lidar-stalls`, `gyro-gone`, `wheels-slip`, `picked-up` and `stop-button`. `wifi-poor` is tried under all of them.
- One run of the whole command with the real Claude passes. `pixi run check` passes, and "For oversight" says that it's ready.
- **The same figures as order 68's for the Mac, while he drives and talks:** memory and processor of all his programs together, half of the time and at worst.
- **He drives with the Wi-Fi as it was measured** on 30 Dec 2026: nothing passes for 0.6 to 2.3 s, about every 17 s. A request to his wheels lasts 0.28 s, so he stands still each time. He never touches anything, and never takes it for a broken part.
  - **Up to about 0.95 s** he goes on and arrives. How much longer a trip takes is written down.
  - **Over about 1 s** the trip is over, because the Pi hangs up, closes his eyes and parks (measured by the interface, 30 Dec 2026, order 93). He says so once, when the connection is back, and goes when he's asked again. How many trips of 5 m end that way with this Mac's Wi-Fi is written down: the owner should know it.
- **"Stop" said while he drives and talks:** his wheels are told at once, and not when he has finished his sentence or his story. How long it takes from the end of the word is measured. Found by reading, 29 Dec 2026: what's said while he speaks waited until he had finished.

## Do not

- Change anything in `safety-controller/core/`, or loosen a limit there.
- Spend more than $1 of testing credit.

## Notes

**From the controllers' chat, 28 Dec 2026:** the room is one object for all his senses (`w.pico.room = w.lidar.room`), and `room.put("person", Leg(...))` lets somebody step in his way. The faults by name are in `test/shared_faults.py`. **All of him is solid since 29 Dec 2026:** `w.pico.touched` has the name of everything that any part of him has touched, with how deep in mm, so `"person" not in w.pico.touched` is the proof that this needs. It keeps what a bump touched too. His outline is roomy, by up to 55 mm beside the back of his body, so a near miss there may count: ask hardware for a closer one before allowing it.

**Built and tried, 1 Jan 2027** (the planner): `agent/README.md`, "All of him drives", has the results.

- **My first trial of an edge was wrong,** and passed: the drop was on the near side, so he stopped where he stood. Trials now also fail if he never got near it, and every trip looks itself for a wheel past an edge.
- **Five more failures were mistakes of the trials.** They cleared a stop before his sensors were back, for example, or sent him off before he had noticed that his battery was full again.
- **One wheel can't be told to brake if its lead comes off.** He goes 145 mm instead of 22. That's the controllers' to weigh, and the owner has accepted it (`decisions.md` 82).
- **Still to do:** each cut with poor Wi-Fi all the way, one run with the real Claude, and a child's label on whoever sends him.

## Outcome

## Verdict
