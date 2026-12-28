# 51 — Stop driving before the battery is flat

Status: done
Component: Pi's side
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

The owner, 28 Dec 2026, about the low-battery cut-off:

> Can we disable the motors at a slightly higher level so he can still say that he needs charging before fully switching off?

`HARDWARE.md` has given these levels since 24 Dec, but nothing acts on them: the safety controller only lights a lamp and passes the reading on.

## Goal

His battery runs down in steps, so that he can still ask for a charge long after he has stopped driving. He needs it only in stage 1b, but **it's built now, against the simulated
safety controller,** as the owner asked on 28 Dec 2026: "we should build the software now in case that throws up missing parts of the hardware design or incompatible components". So
anything that the hardware can't do or doesn't say is a result, not a nuisance: write it under "For hardware" in `MESSAGES.md`. Order 52 gives him the words.

## Settled

| Step | When | What he does |
|---|---|---|
| Ask | about 25% left, by counting charge | Carries on, and asks to be charged |
| Stop driving | under 12.5 V, or about 10% left | Stops, disarms, and won't drive again until he's charged. Still sees, hears and talks |
| Sleep | under 12.0 V | Says goodbye, and the Pi shuts down cleanly |
| Cut-off | about 11.5 V | A circuit of its own removes the power, whatever the software is doing |

- **The Pi decides, not the safety controller** (`decisions.md` 6): a failed battery reading mustn't strand him. If the reading is missing he carries on, and the fault list says so.
- **Disarm, don't just send a speed of zero.** That opens the motors' relay, whose coil alone takes well over a watt.
- **Once stopped, he stays stopped until he's been charged.** The voltage rises when the motors stop, so without that he'd start and stop over and over. Charged means that about 1.5 Ah has gone back in, a
  fifth of the battery, by adding up `battery_ma` while `Hazard.CHARGER` is there. That works even when the count is unknown.
- **Use the safety controller's own levels,** `Battery.LOW` and `Battery.EMPTY` in its status. The voltages stay in `config.hpp`, once.
- **Judge `LOW` at rest.** Driving pulls the battery's voltage down by about 0.2 V at 3 A and 0.4 V at 5 A (calculated, from its 60 mohm at most and the fuse), so a long pull would look like a flat battery. If
  `LOW` comes while he's driving, he stops and waits 10 s. If it's still `LOW`, that step has come. If not, he may go on, and takes it as the first step.
- **Plugged in, the steps are suspended.** He may be switched on with a flat battery and the charger in, and mustn't go straight back to sleep.
- **Waking him takes a person, and that's accepted:** plug him in, then switch him off and on. Once the Pi has shut down with its power still there, only its own button or a new supply starts it again, so the charger alone won't.
  The same two steps also reset the cut-off, so there's only one thing to remember. The switch is beside the socket.
- **Between his sleep and the cut-off,** the safety controller, sensors and head stay powered for an hour or more. Stop the lidar's motor, and leave the head limp and dark, before the Pi shuts down.
- **His goodbye mustn't need the Mac.** His voice is made there, so keep the sleep line, and the one for "I can't drive until I'm charged", as recordings on the card. They're played only when the Mac can't be reached.
- **He has no order for driving yet.** So this gives a yes or no, "may he drive", for the driving program to ask before it arms and while it runs.
- **What crosses to the Mac:** the step, the charge left or that it's unknown, and whether he's charging. Settle that message first, because order 52 is waiting for it.
- **With no safety controller, as in stage 1a, none of this runs.** He's on the mains then.
- **Both ways of judging are needed.** This battery's voltage hardly moves until it's nearly flat, so counting charge gives the early warning. The voltage is the one to trust at the end.
- **The count is the Mac's to keep,** because nothing is written to the Pi's card. The current is in the same status. A charge with his switch off isn't seen, so after
  that the count is unknown until he has been seen to fill up, and only the voltage counts.

## Your call

- The two percentages. They're guesses: 10% of the battery is roughly an hour of listening (calculated). Set them after watching one battery run down.
- How long to wait between his goodbye and the shutdown. Recommended: until he has finished speaking, 20 s at most.

## Escalate if

- The Pi's program can't be given the right to shut the Pi down without loosening the locked card.

## Done when

- With the simulated safety controller, a battery running down goes through the steps in order, and each step happens once.
- Tests: the voltage springing back doesn't let him drive; a missing reading doesn't stop him; plugging in the charger at any step lets him start again; an unknown count leaves
  the voltage steps working; a long pull while driving doesn't end his driving for good; being switched on flat with the charger in doesn't send him back to sleep; the goodbye plays with no Mac.
- `MESSAGES.md` says what hardware has to change or measure, or that nothing turned up.

## Do not

- Change what the safety controller does with its battery reading.

## Notes

**From hardware, 28 Dec 2026, from walking through the steps against the wiring:**

- Everything these steps need is already in the status: `battery_mv`, `battery_ma`, the level, and `Hazard.CHARGER`. The current sensor is on the battery's side of the charging socket, so it sees charge going in as well as out.
  Which sign means charging depends on how it's soldered: make it a setting, and hardware will report it.
- Full can be recognised: about 14.2 V or more, with the current down to a few tenths of an amp.
- The cut-off sits after the switch, so it sees 0.02 to 0.13 V less than the sensor reads (calculated). With untrimmed parts it could open just as he reaches 12.0 V, before he has said goodbye. So hardware will trim it to between 11.4
  and 11.6 V on the bench: that's required now, not optional.
- The Pi draws 1 to 1.4 W even when it's shut down (one supplier's figure). Leave that setting alone: turning it off fully would leave the head, the lidar and the safety controller driving the pins of an unpowered Pi.

## Outcome

Done, 28 Dec 2026, in simulation, by Opus in the Pi's side session, where the order asked for Sonnet. How it works: `body/README.md`, "His battery". Why: `decisions.md` 39.

- **He goes through the steps in order, each once,** against the simulated safety controller. Charging is only tried with a made-up battery, because the simulator's current is fixed.
- **Added: the Mac remembers that he owes a charge,** because switching him off and on makes the Pi forget it. He won't drive until the Mac has answered.
- **Added: 13.2 V at rest counts as a charge while he was off.** A guess.
- **The rest that the order names is for others:** stopping the lidar's motor is order 62's, and disarming is order 59's, which asks `may_drive`.
- **Reviewed:** six findings, all fixed. The worst could have wiped the Mac's note that he owes a charge.
- **Added: if the battery's sensor is silent, 3 hours on the charger count as a charge,** so that a broken sensor can't strand him.
- **Nothing is missing in the hardware.** What to measure is in `MESSAGES.md`.

## Verdict
