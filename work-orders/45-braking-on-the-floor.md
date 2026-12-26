# 45 — Measure his braking on the floor

Status: done
Component: Bench
Grade: opus
Size: M
Requires: none
Gate: none

## Review item

The owner, 25 Dec 2026, after asking how braking force will be measured:

> Yes please. Can the gyroscope help too?

They agreed that it comes after 28 and 30.

## Goal

A program that runs stops on the floor and works out how quickly he slows, written and tried in simulation now, and used for real in stage 1b. It gives `decel` in
`config.hpp`, which is a guess of 1,500 mm/s² today. His top speed and every stopping distance rest on it. The bench's `brake` test can't give it, because the wheels
are off the ground.

## Settled

- **The rate is what we need, not the force.** The force is his mass times the rate: about 9 N for 6 kg at 1,500 mm/s². Weigh him first all the same.
- **How a stop is made:** he drives straight at a steady speed, then the Pi stops sending. The safety controller brakes by itself 200 ms later, so
  nobody touches him. Nothing in the safety controller changes for this.
- **Three measurements of each stop:**
  1. **The wheels:** speed and distance from the safety controller's status. A wheel that slides says he has stopped when he hasn't.
  2. **The BNO085,** which is the planned gyroscope. It also measures acceleration, so it feels him slow even if the wheels slide. In serial mode it sends angles and
     acceleration, about 100 times a second by secondary sources: about 17 readings in a stop from 250 mm/s.
  3. **A film of a ruler on the floor,** in slow motion. At 240 frames a second he moves about 1 mm a frame. It checks the sensor on the first stops of each session
     and each floor. Once they agree, the rest need no filming.
- **Take his tilt out of the acceleration.** He nods as he brakes, and 1 degree reads as about 170 mm/s², over a tenth of the answer. The sensor's own pitch angle
  gives the correction, and standing still before and after gives its zero.
- **The heading shows one wheel gripping less than the other:** he turns as he stops. Report it for each stop.
- **What to vary:** forwards and in reverse; each kind of floor he'll drive on, and dusty wheels; a battery nearly full and nearly empty. Ten stops each, from a low speed
  first. Reverse is probably worse, because stopping takes weight off the driven wheels.
- **The answer is from the worst stops, with a margin,** not the average.
- **Keeping it safe:** well away from any edge, nobody in his way, somebody with a hand on the stop button, and each run started by that person.
- **The sensor is for measuring, not for stopping him.** It's wired to the Pi, and stops must work without the Pi.

## Your call

- The margin. Recommended: the slowest stop on the worst floor, less a tenth.
- Where the recorder lives. The sensor and the drive commands are on the Pi, so agree with the Pi's side who reads them. Recommended: a small recorder on the Pi, and the
  sums here.
- Which mode the sensor runs in. Recommended: serial. The other mode adds turn rates, which this doesn't need.

## Escalate if

- The film and the sensor disagree by more than a tenth once tilt is taken out.
- The rate is under 1,500. The top speed then has to come down, which is the owner's decision (`decisions.md` 3).

## Done when

- In simulation, with known braking, sliding, tilt and sensor noise, it finds the true rate to within 5%, and says when the wheels slid.
- A test shows that the wheels alone get a sliding stop wrong.
- The steps for a person are written in `bench/README.md`.
- `check` passes.

## Do not

- Change `decel` from a simulation.

## Notes

**From the Pi's side, 25 Dec 2026:**

- Serial mode is fine for the BNO085. It and the safety controller's status are both stamped with the Pi's steady clock (`CLOCK_MONOTONIC`) as they arrive.
- **The recorder can only write to memory,** because the Pi's card can't be written to (`decisions.md` 27). So the Mac has to fetch each run before he's
  switched off.
- The card doesn't turn on UART3 for this sensor yet. That comes when driving joins the Pi's side.

## Outcome

Done by one agent on Opus 5.6, 26 Dec 2026, in simulation only. The steps for a person are in `bench/README.md`, "Braking on the floor". `decel` hasn't changed.

- **It finds the true rate to within 4% for each stop,** forwards and in reverse, and says when the wheels slid. With sliding wheels, they alone give over twice the
  true rate. The simulator can now make either wheel slide (`grip_left`, `grip_right`).
- **Weaker with uneven grip:** up to 6% too kind forwards and 10% in reverse, which the margin of a tenth covers. The rate given is the worse wheel's.
- **From the maker's datasheet (CEVA 1000-3927, 1.2.5.2):** 100 readings a second, in thousandths of g with gravity included. It doesn't say which way is positive. In its
  own example the forward axis goes with the angle called roll. So each session begins by raising his nose, to learn which is which.
- **Your call, decided:** the slowest stop on any floor, less a tenth. Serial mode. The recorder is `src/robin/braking_run.py`, for the Pi's side to call.
- **Fewer kinds of stop than every mixture:** 40 on each floor, and 20 more with a low battery on one of them.
- **The film counts only forwards at full speed,** averaged over three. The others are over within a few millimetres.
- **The code review found six faults, all fixed.** Two would have given too high a rate: a floor where every stop was rejected was left out without a word, and a wheel
  that slid on long after the other was cut short, by up to 28%.
- **Left for stage 1b:** a way for a person to start each stop, and to fetch the recordings.

## Verdict
