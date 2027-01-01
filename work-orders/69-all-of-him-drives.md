# 69 — All of him, driving across a pretend room

Status: done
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
- **Whoever asks may send him,** a child too. That's tried in his mind alone (`test_whoever_asks_may_send_him`), because nobody's voice is learnt in a whole trip.
- **With poor Wi-Fi under them, all 38 cuts ended as they should.** He hardly moves then, 13 to 640 mm in up to three tries, as `HARDWARE.md` allows. Once he gave up because something was in the way, in an empty hall. The interface has been told.
- **The run with the real Claude failed at first, and it was a real fault:** "Stop.", said while he told a story on his way, was heard as "stock" or not at all. His hearing threw short words away as music, and Parakeet had too little quiet around them. The interface mended both. In his body "Stop." and "Robin, stop." were then heard 8 times of 8, and 0 of 6 before.
- **What's still misheard stops his wheels too,** if it's all that was said on his way (`agent/wheels.py`).
- **Then it passed:** to the end of the hall, a story on the way, "Stop.", on to the kitchen, and "I'm in the kitchen now". $0.13 for both runs.

## Outcome

All of it is built, and every "Done when" has passed, all simulated. `whole-him` has the trips beside order 68's trials, and `whole-real` has the drive with the real Claude and the measuring. The figures are in `agent/README.md`, "All of him drives".

## Verdict

**Accepted, 1 Jan 2027** (the planner, who also did the work). What I checked:

- **Trips:** 20 of 20 arrived. An edge, a table and a person stopped him. 41 of 41 cuts on the way, and 38 of 38 with poor Wi-Fi under them.
- **The trials themselves can fail:** each of the nine rules that `whole_breaks.py` breaks is seen, and the edge trial, which was wrong at first, now fails if he never gets near the edge.
- **"Stop":** 0.62 s from the end of the word.
- **Not shown:** anything about real wheels, floors, voices or Wi-Fi. He drove with pretend senses, and nobody's voice was a real person's.
- **Left open:** a wheel may pass an edge if its motor's lead comes off just before it (`decisions.md` 82, accepted by the owner), and a slow disk on a busy Mac can still hold up his program.
