# 59 — The Pi's half of driving

Status: done
Component: Pi's side
Grade: opus
Size: L
Requires: none
Gate: owner review

## Review item

The owner, 28 Dec 2026, about the low-battery steps, and then about driving:

> we should build the software now in case that throws up missing parts of the hardware design or incompatible components

> Yes please.

## Goal

The Mac can ask him to move, and the Pi turns that into speeds for the safety controller, stops him when the Mac or Wi-Fi goes quiet, and tells the Mac what his wheels and sensors did. It's built and tried against the simulated safety
controller. It's needed in stage 1b. What it finds missing in the hardware is part of the result.

## Settled

**Who does what**

- **The safety controller stays the only judge of whether the wheels may turn.** This asks, and nothing here weakens or repeats its rules. It clips speeds by itself: 250 mm/s forwards, 100 in reverse, 1 rad/s turning.
- **Finding the way isn't here.** Maps, places and routes come from ROS 2 on the Mac (`decisions.md` 18), and they'll use this message like anything else. So this is plain Python, and needs no ROS 2 to be tested.

**A program of its own on the Pi**

- **The safety controller stops him if it hears nothing for 200 ms, and his main program may stall for 200 ms at worst** (`body/README.md`, "The gate"). Sharing one loop would stop him for no reason, or tempt somebody to raise that limit. So driving gets a
  small process of its own, that does nothing slow, and sends at 20 Hz or faster even while he's parked.
- **Only one program can hold the safety controller's port.** This one does. The fault list, the battery steps (order 51) and the braking recorder (order 45) get its status from here.

**When he stops**

- **A request to move lasts 0.4 s** (*guess*) unless another follows. Then he slows to a stop. That's about 100 mm at full speed, and then his braking. His connection to the Mac counts as lost only after 1.5 s, which is far too long for this.
- **An old request is worse than none.** TCP can hold requests back and deliver them all at once. So each carries the Pi's own time from the newest status that the Mac had seen, and one more than 0.4 s behind is thrown away.
- **Nothing starts him again by itself.** After a gap, a new request may move him. After a stop by the safety controller, somebody has to acknowledge it first.

**Clearing a stop**

- The Mac may ask to clear a bump or a drop, by that stop's number. The button, the charger and faults have to have gone first, as `Link.clear` already has it.
- **`overrule` isn't offered at all.** It can drive him over a real edge, and nothing on the Mac can yet look before it asks.
- `RELAY_LOCKED` goes to the Mac in plain words: only switching him off and on clears it.

**When he may drive.** All of these, asked before he arms and all the time while he runs:

- order 51's battery steps say yes;
- his eyes are lit, so that people can see that he's on. The owner's decision, 28 Dec 2026: "lighting up the eyes to drive makes sense". Lit eyes mean that he's watching, so that means awake, with a camera open;
- no update is going in;
- an adult has allowed driving since he was switched on. In stage 1b he's only on with an adult in the room.

**Arming** takes 1 to 1.5 s, so the Mac can ask for it ahead. After 20 s without moving (*guess*) he parks, which cuts the motors' power and saves the relay's coil.

**What the Mac gets,** stamped with the Pi's steady clock: the state, why he stopped, what's limiting him, both wheels' measured speed and odometer, the nearest obstacle, and the battery. 20 times a second while he's armed, and twice a second when he's parked.

**The three lights that nobody feeds yet.** The safety controller shows Wi-Fi, Mac and Claude on his back, but only if the Pi reports them (`link.report`). This is the program that can. Claude's state has to come from the Mac.

## Your call

- How the two processes talk. Recommended: a local socket with the messages of `wire.py`.
- Where the Pi learns the distance between his wheels. It's in `config.hpp`, and must stay there once.
- A way to drive him by hand from the Mac's keyboard, for the first tests. Recommended: yes, hold a key to move, and it's the first thing to use this.

## Escalate if

- A process of its own still can't keep to 20 Hz in the emulated Pi with the main program busy.
- A second connection to the Mac turns out to be needed, because pictures hold up the requests on the first.

## Done when

- Against the simulated safety controller: he drives, turns and backs; he stops within 0.5 s of the Mac going quiet, of Wi-Fi going, and of either program on the Pi dying; and each of these is shown to fail when it's broken on purpose.
- Requests that arrive late and all together never move him.
- 3,000 random runs, with the Mac, the connection, the battery and both programs failing at random, never leave him moving without a request less than 0.5 s old.
- The braking recorder and the fault list still work.
- `MESSAGES.md` tells hardware what's missing, or that nothing is.

## Do not

- Change `safety-controller/core/`, or any of its limits.
- Read the lidar or the gyro here. They get an order of their own.

## Notes

**From hardware, 28 Dec 2026:**

- One USB lead carries all of it, to `/dev/ttyACM0`. All four USB ports are taken, so there's no room for a second Wi-Fi adapter if his own turns out weak.
- Parked, the relay is open and its coil and both motors draw nothing.
- **The Pi's own Wi-Fi hasn't been tried inside a frame of carbon tubes with a battery beside it.** Measure requests that arrive late with him where he'll live, before trusting 0.4 s.

## Outcome

28 Dec 2026, on Opus 5.6. Built, against the simulated safety controller. How it works is in `body/README.md`, "Driving", and why in `decisions.md` 43.

- **He drives, turns and backs,** and stands still within 0.5 s of the Mac, the Wi-Fi or either program going quiet. Each of those is broken on purpose in `body/sabotage.py`.
- **Changed from the order: a request lasts 0.28 s, not 0.4, and he slows down within it.** With 0.4 he couldn't have stood still after 0.5, because stopping takes about 0.3 in the simulator.
- **The process of its own keeps its pace:** 50 orders a second and at most 55 ms between two, in the emulated Pi with both processors kept busy. So neither thing to escalate came up. Pictures already have a connection of their own.
- **By hand:** `pixi run drive-by-hand`, and `fake-body --wheels` to try it without a robot.
- **The three lights are fed.** Claude's is for the Mac to say.
- **For the owner:** he goes to sleep a minute after anybody last spoke, and that stops a drive too.
- **No part of the hardware is missing.** What to measure is in `MESSAGES.md`.
- **Left for order 62:** starting each braking run beside him and fetching its text, because both need the gyro. The recorder itself is as it was, with `robin-drive` stopped.

## Verdict

The owner has read its report and raised nothing, 28 Dec 2026.
