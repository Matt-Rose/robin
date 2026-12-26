# 31 — The motor's voltage sweep

Status: queued
Component: Bench
Grade: opus
Size: S
Requires: 30. Hardware has answered the questions below, in the Notes
Gate: none

## Review item

From the owner, 24 Dec 2026, through the hardware chat:

> The gist is just that I'd like you to be able to run experiments directly.

From hardware, 24 Dec 2026, in order 11's Notes:

> Build first only what the gate tests and the motor's voltage sweep need.

## Goal

One motor, alone on the bench, is run across a range of supply voltages. Split from order 11, because these aren't settled yet.

## For hardware to answer

1. **What does the sweep measure, and what is a pass?** Speed, current and braking at each voltage? From what voltage to what?
2. **Who talks to the motor?** The safety board can't be there above 14.6 V. Recommended: a USB to RS485 adapter on the Mac, or a transceiver on the
   bench Pico.
3. **What stops it?** Without the safety board there's no relay but the supply's. A motor that stops hearing commands may keep turning.
4. **Which are "the gate tests"?** Tests of the relay transistor's gate, or tests that must pass before going further?

## Settled

- The `motor` profile: 19.5 V and 3.2 A at most, somebody at the bench, and a press for each batch.
- Never with the safety board connected.

## Done when

- It runs end to end on the pretend bench, with a motor whose true figures are known.
- `check` passes.

## Notes

**Hardware's answers, 26 Dec 2026.** Voltages are at the motor, not at the supply, which has to be set about 0.5 V higher because of the diode. 250 mm/s is
48 rpm, and 500 mm/s is 95.

**1. What it measures.** The question is whether a 12.8 V battery is enough, or he needs 19.2 V. At 12.0, 12.8 and 14.6 V, and at 11.0 V for information only:

| Step | How | Pass, at 12.0 V and above |
|---|---|---|
| Runs | From rest to 48 and then 95 rpm, wheel free, 10 s each | Within 5% of the speed asked, and no error bits |
| Pulls | Cord round the tyre to a luggage scale fixed to the bench. Ask for 10 rpm, so that it stalls. 3 s, then 10 s of rest. The person reads the scale | 18 N at least: 0.9 Nm at a 50 mm radius, 1.5 times what a 15 mm step should need |
| Brakes | From 48 rpm, 20 times, and from 95 rpm, 5 times | The motor's voltage stays under the trip. Report the time to slowing, the time to stop and the highest voltage |
| Current | From the supply, in all of the above: starting, steady, stalled | Under 3 A, where the motor shuts itself off |
| Noise | The person says whether 48 and 95 rpm would do in a quiet room | Their word |
| Goes quiet | At 48 rpm: stop sending for 3 s, then on another run pull the RS485 cable | None. Report whether it holds its speed, coasts or brakes |
| Wakes | After each power-on, before any command | None. Report the mode it's in, and whether it moves |

- **If 12.0 and 12.8 V pass, stop there.** The battery stays at 12.8 V, and hardware can release the relay, battery and second motor. If either fails, repeat at 19.0 V.
- **Above 14.6 V, never ask for more than 100 rpm.** Braking lifts the voltage, because the diode stops it going back into the supply. From 200 rpm at 19.0 V it could reach
  20.7 V, over the 20 V trip and nearer the motor's limit of 24. From 100 rpm it stays under 19.5. At 14.6 V any speed is fine, 16.1 at worst. Please put that limit in
  `bench/core/`, not only in Python.
- **The motor only reports when it's spoken to.** So while it's quiet, judge by the supply's current and the person's eyes, then ask for its speed again at the end.
- The motor shuts off by itself after about 5 s of stalling, for 5 s. Hence 3 s and a rest. (maker)
- What to expect, from the maker's figures: about 133 rpm flat out at 12.0 V, 142 at 12.8, and close to the full 2.0 Nm at 48 rpm even at 11 V. So a pass is likely.
- The braking rate has no weight on the wheel, so it doesn't go into `config.hpp`. Order 45 measures the real one.

**2. The bench Pico talks to the motor,** through the RS485 board that's already on the list, on GP0, GP1 and GP2. The wiring is in `HARDWARE.md`, "The bench rig". Not a USB adapter on the Mac:
then the only thing that could brake the motor would be the Mac, which is what may have gone quiet. The Mac sends the speed it wants, and the bench Pico makes the frames.

**3. What stops it, quickest first:**

1. The bench Pico sends the brake frame, repeatedly, when a step ends, when a limit is passed, or when the Mac has been quiet for 0.3 s.
2. After 1 s of quiet its relay opens, as now. The capacitor empties in about a tenth of a second with the motor turning, and then the wheel coasts.
3. The hand switch.

The "goes quiet" step switches off the first on purpose. The second and third stay. The motor is clamped with its wheel clear, and nobody touches the wheel until it has stopped.

**4. "The gate tests" are tests of the relay transistor's gate,** not a gate to get through. They go with the safety board (`relay-open`), not with this order: its voltage while
pulsing, with the charger's wire clear and grounded, and how long it takes to fall with the pulse stuck low and stuck high. No motor needed. Expected: 2.8 to 4.6 V while pulsing;
0.65 V at most with the charger in; 13 to 42 ms to fall from low, 104 to 269 ms from high. In the `safety_board` profile a 91 ohm 5 W resistor can stand in for the coil.

**The profiles are right.** In `robot`, the 15 V trip holds only while the wheels stay at 250 mm/s or less, which is his limit anyway.

## Outcome

## Verdict
