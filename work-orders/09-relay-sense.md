# 09 — See the relay's contact, and test it at every arming

Status: queued
Component: Safety controller
Grade: opus
Size: M
Requires: 04
Gate: none

## Review item

R1-1, oversight review 1's reply of 24 Dec 2026 to the hardware schematic:

> A divider from K1's pin 87 to a spare Pico pin. A welded contact is then seen directly, and every
> release can be timed. [...] An arming test in the code: hold GP15 steady high and expect the relay to
> stay open.

## Goal

The controller knows whether the motors have power instead of inferring it, so that a stop can't be
cleared, or the robot armed, while the contact is closed when it shouldn't be.

## Settled

- **The input is GP26, analogue** (`HARDWARE.md`, "Safety controller"). Compare it with the battery
  reading. After the contact opens it falls slowly, so look for it leaving the battery's voltage.
- **The review's arming test needs one change.** A healthy relay doesn't stay open when GP15 is held
  high: the first edge closes it, and it lets go within 0.2 to 0.6 s. So hold GP15 high with the motors
  braked and check at 0.7 s. If GP26 still shows the battery's voltage, refuse to arm.
- **Then pulse,** expect GP26 to reach the battery's voltage, and wait 0.5 s before moving, so that the
  hold is full. About 1.3 s in all, inside `arm_timeout`.
- **A stop can't be cleared until GP26 shows the contact open,** whatever `stop_dwell` says. Hardware
  asks for this because the relay's slowest opening is only 40 ms inside it.
- **Time every release,** from the last pulse to GP26 starting to fall. Under 0.24 s or over 0.50 s,
  refuse the next arming. Provisional until the relay is measured.

## Your call

- What counts as "leaving the battery's voltage". Recommended: 1 V below it, as a config value.
- Whether `kRelayStuck` stays as a second check. Recommended: yes. The motors may answer briefly during
  the arming test's click, and that mustn't trip it.

## Escalate if

- The arming sequence can't fit in `arm_timeout` with the slowest relay.
- A failed GP26 reading could keep the robot moving, or could block a stop.

## Done when

- The simulator models the contact, its voltage after opening, and these faults: contact welded, pump
  capacitor shorted, hold capacitor open, and the sense wire reading 0 V and full scale. Each has a
  unit test, and each new rule has a `sabotage` entry.
- `board.hpp` and `safety-controller/README.md` list GP26.
- `pixi run check`, `test-all`, `sabotage` and `emulate` pass.

## Do not

- Let GP26 delay or prevent braking. It may only refuse to clear or to arm.

## Notes

**From the planner, 24 Dec 2026,** after checking the order against the code. These amend "Settled":

- **Don't depend on the battery reading.** If the INA260 fails, a comparison with it would refuse every
  arming, and `decisions.md` 6 says a failed battery reading mustn't strand the robot. Compare GP26 with
  its own level at the last pulse instead, and use the battery reading only as a cross-check.
- **Only time a release when the relay had been closed for at least 0.5 s.** A stop sooner than that has
  a shorter hold by design (`HARDWARE.md`), so timing it would refuse the next arming on a healthy
  relay. The arming test's own click isn't timed either.
- **The button and the charger cut the coil directly,** so the pump's 13 to 42 ms isn't part of those
  releases. A healthy relay could then come in under 0.24 s. Don't apply the lower limit to them until
  hardware has answered: does the hold capacitor still hold the relay when they cut the coil? The
  simulator assumes it does.
- **Refusing to arm needs a way back.** Say what clears a refusal for a badly timed release. Recommended:
  an acknowledgement, then a fresh arming test that must pass.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
