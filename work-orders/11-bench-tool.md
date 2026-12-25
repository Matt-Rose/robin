# 11 — A bench tool, so that Claude Code can run the hardware tests

Status: done
Component: Bench (tier 1, set by the owner 24 Dec 2026)
Grade: opus
Size: L
Requires: none
Gate: owner review

## Review item

From the owner, 24 Dec 2026, through the hardware chat:

> The gist is just that I'd like you to be able to run experiments directly.

## Goal

A person wires up a test; Claude Code, on a Mac beside the bench, runs it, records it and judges the
result. This order covers the design and a first version **against simulated instruments: no hardware
has been bought.** If it's too big for one order, split it before starting.

## Settled

- **It runs on a Mac, natively, never on the robot.** `pixi run check` covers it.
- **The supply** is a Tenma 72-2540, a rebadged Korad KA3005P, 30 V 5 A, over USB serial. Its remote
  commands only switch the over-voltage and over-current trips on and off. The over-voltage level is
  set by hand on its front panel, so ask for it once a session and record the answer. The over-current
  trip can fire on inrush, so the current limit is the cap at switch-on and the trip comes on after
  settling. It takes about 15 commands a second, and replies have no line ending.
- **The bench Pico** is a second Pico that fakes the robot's inputs and records on the same clock.
  - Outputs, open-drain, never driven high: stop (GP12), bumpers (GP10, GP11), charger (GP13), the
    safety Pico's RUN. Two more switch a transistor (the charger's second wire) and a relay (the stop
    button's coil contact). Each defaults to the state that would stop the robot.
  - Inputs: three analogue channels at 10,000 readings a second or better, through 100k over 15k (25 V
    full scale), and time-stamped edges on GP15 and both sides of the motor serial line.
  - If the USB link is quiet for 1 second, it returns to the defaults.
  - It's calibrated from two voltages read off a handheld meter.
- **The debug probe** halts, resets and loads the safety Pico, on the bench only, and never connects to
  the robot's Pi (`decisions.md` 7). The watchdog doesn't pause for a debugger, so a halted Pico resets
  after 50 ms. That is a useful test, not a fault.
- **The tool must:**
  1. take limits from a named profile, under hard caps of 20 V and 5 A. To start: `safety_board` 14.6 V
     1 A, `motor` 19.5 V 3.2 A, `head` 13.5 V 4 A. Never above 14.6 V with the safety board connected:
     its clamps conduct at about 17 V.
  2. before switching on: output off, set voltage and current, over-voltage protection on, read back
     what can be read, and refuse if anything differs.
  3. wait for the reading to settle before recording.
  4. switch the output off on normal exit, error, Ctrl-C and a killed process, with a guardian process
     for the last.
  5. refuse any profile that moves something or exceeds 1 A unless someone pressed the bench Pico's
     button in the last 15 minutes. No flag overrides it.
  6. write each run to a file with time, profile, firmware commit, settings, raw data, and a pass or fail
     against a limit fixed beforehand. Nothing personal in it.
- **The software can't guarantee that the power is off.** With a USB lead pulled or the Mac asleep, the
  supply keeps its last setting. A hand switch in the positive lead is the real cut-off, and the README
  must say so.

## Your call

- An existing library for the supply (`koradctl` and `tenma-serial` exist) or our own. Check the licence
  and the quality.
- Where results live, and how much raw data belongs in a public repository.

## Escalate if

- The supply's replies can't confirm its settings and output state well enough for point 2.

## Done when

- These four run end to end against the simulated instruments, from "Measure on the bench" in
  `safety-controller/README.md`: the relay opening with the Pico held in reset and halted; the battery
  reading against a calibrated voltage; the relay closing to the motors answering; a brake frame to
  braking.
- Tests show that the tool refuses an over-limit setting, switches off after a crash, and won't move
  anything without the button.
- `CLAUDE.md` lists the component with its tier. `pixi run check` passes.

## Do not

- Change the safety controller to make a test easier.

## Notes

**From hardware, 24 Dec 2026,** after oversight's review of the bench. These amend "Settled". The rule
behind them: a limit that matters is enforced by the wiring or the bench Pico, never only by Python on
the Mac.

- **A relay in the supply's positive lead,** held closed by the bench Pico only while the tool keeps
  talking to it. If the link is quiet for 1 second it opens. The hand switch stays.
- **Each profile carries its own voltage ceiling,** and a person sets the supply's over-voltage level on
  its panel to match. Ask for it at each change of profile, not once a session.
- **Fuse by profile:** 1 or 2 A when nobody is at the bench, 5 A otherwise. The tool asks which is
  fitted. Nobody at the bench still means someone at home and awake.
- **Before anything moves:** a spoken warning from the Mac, and a new press of the button for each
  batch of movements. This replaces the 15 minutes.
- **Third analogue channel:** the relay transistor's gate, through an op-amp follower and then 10k over
  10k. The gate is too weak to read directly. The other two stay 100k over 15k. All three get 10 nF
  across the lower resistor.
- **Second channel by test:** the coil's supply (relay pin 86) when timing the button, because the relay
  module that fakes it adds 5 to 10 ms and bounce; the transistor's drain for the drop-out voltage.
  Time from the measured contact, never from the command.
- **Check the timing first:** record a known resistor and capacitor discharging and compare with the
  sum. Refuse timing tests until that has passed.
- **Build first only what the gate tests and the motor's voltage sweep need.**

**From hardware, 25 Dec 2026,** after order 10: the bench Pico must hold GP12 low for "released". Left open, it means pressed.

**From coding, 25 Dec 2026,** before running it. Hardware's Notes above replace the points in "Settled" that they contradict: the 15 minutes, and
asking for the trip level once a session. The order was too big, so it's split: this one is the Mac's side and the bench Pico's decisions, 30 is
the bench Pico's firmware, and 31 is the motor's voltage sweep, which needs an answer from hardware first.

## Outcome

Done by one agent on Opus 5.6, 25 Dec 2026, in simulation only. The design, wiring and limits are in `bench/README.md`, and the choices in
`decisions.md` 24.

- **All four tests run end to end** on a pretend bench that uses the bench Pico's real decision code and the safety controller's own simulator. Each finds
  the simulated robot's true figure: the relay's hold to within 3 ms, the braking rate to within 5%.
- **The supply can confirm enough for point 2,** with one gap. It can't say what its over-voltage level is. A person confirms it, and the bench Pico cuts the
  power itself if the voltage goes over.
- **A fourth profile, `robot`:** the safety board with its motors needs more than `safety_board`'s 1 A, but must never go over 14.6 V.
- **Our own supply driver,** about 100 lines. `tenma-serial` is GPL-3. `koradctl` is sound and freely licensed, but it leaves the checking of each setting to
  the caller, which is most of the work. Its author has this model, and that settled which status bit shows the trips. The driver accepts either.
- **The code review found eight faults, all fixed.** The worst: the tool would have stopped as soon as the safety Pico was held in reset, because its serial port
  vanishes then. The pretend bench now does the same.
- **Not done:** loading the safety Pico, and halting a real one through the debug probe. Both are in order 30.


## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
