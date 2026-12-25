# 09 — See the relay's contact, and test it at every arming

Status: done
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
  high: the first edge closes it, and it lets go within 0.1 to 0.75 s. So hold GP15 high with the motors
  braked and wait for GP26 to fall. If it hasn't by 1.0 s, refuse to arm.
- **Then pulse,** expect GP26 to rise again, and wait 0.5 s before moving, so that the hold is full. At
  worst about 1.6 s in all, inside `arm_timeout`.
- **A stop can't be cleared until GP26 shows the contact open,** whatever `stop_dwell` says. Hardware
  asks for this because the relay's slowest opening is only 40 ms inside it.
- **Time every release** when the relay had been closed for at least 0.5 s. From the last pulse to GP26
  starting to fall, under 0.24 s or over 0.50 s refuses the next arming. When the stop button or the
  charger cut the coil, time it from the cut, and the lower limit is 0.15 s. Provisional until the relay
  is measured.
- **A badly timed release is a fault that the Pi can't overrule.** The first and second in a row are cleared by an
  acknowledgement and a fresh arming test that passes. After three in a row, only a person at the robot can
  clear it. A well-timed release starts the count again.

## Your call

- What counts as "leaving the battery's voltage". Recommended: 1 V below it, as a config value.
- Whether `kRelayStuck` stays as a second check. Recommended: yes. The motors may answer briefly during
  the arming test's click, and that mustn't trip it.

- What the person does to clear three bad releases. Recommended: switch the robot off and on, which needs no new
  wiring. Say so in what the controller reports.

## Escalate if

- The arming sequence can't fit in `arm_timeout` with the slowest relay.
- A failed GP26 reading could keep the robot moving, or could block a stop.

## Done when

- The simulator models the contact, its voltage after opening, and these faults: contact welded, pump
  capacitor shorted, hold capacitor open, the pump's bleed resistor open, GP26 falling slowly, and the
  sense wire reading 0 V and full scale. It also models the hold building up over 0.5 s. Each has a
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
- **Refusing to arm needs a way back.** Say what clears a refusal for a badly timed release. Recommended:
  an acknowledgement, then a fresh arming test that must pass.

**From hardware, 24 Dec 2026.** Yes: the hold capacitor still holds the relay when the button or the
charger cuts in, so the simulator is right. (calculated, not measured)

- The capacitor and the coil form their own loop, below the button and above the transistor. Neither
  the button nor the transistor is in it, so opening either one leaves the coil fed. The charger's wire
  only turns the transistor off. A pulse that is still running makes no difference.
- **From the cut to the contact opening: 0.24 to 0.39 s**, 0.32 s nominal, with supply, temperature and
  ageing. That is the normal release without the pump's 13 to 42 ms. The brake needs 0.17 s from
  250 mm/s at the assumed 1.5 m/s², so it fits. At a pessimistic 1.0 m/s² it needs 0.25 s, just over
  the shortest hold.
- **Limits for these releases: under 0.15 s or over 0.50 s.** The lower one is looser than for a normal
  release because the button's two contacts, and the plug's two pins, don't act at the same instant. It
  still catches an open hold capacitor, which lets go within about 20 ms. Ageing shows up in the
  normal releases.
- The simulator gives the full hold as soon as the relay closes. The real one builds up over 0.5 s.
- **Don't sample GP26 once at 0.7 s in the arming test.** Wait for it to fall, and fail at 1.0 s. The
  slowest healthy case is about 0.27 s for the pump, stuck high, plus up to 0.46 s. With the 0.5 s wait
  afterwards that is still inside `arm_timeout`. (This replaces 0.7 s in "Settled".)
- **Two more faults for the simulator:** the pump's bleed resistor open, so that it lets go far too
  late, and GP26 falling slowly because the motors are lightly loaded.

**From hardware, 25 Dec 2026,** after oversight's review of the notes above (planner: now in "Settled"):

- The limits for the button and charger, under 0.15 s or over 0.50 s, are accepted.
- Any "0.2 to 0.6 s" for the arming test's click is out of date: it's 0.1 to 0.75 s (`HARDWARE.md`).
- **A badly timed release is a fault, which the Pi can't overrule.** After three in a row, clearing it should need
  a person at the robot, not an acknowledgement from the Pi.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. The rules are in `safety-controller/README.md`, "Behaviour", the reasons in
`decisions.md` 19, and the limits in `config.hpp`, "The relay's contact". `core/relay.*` watches the contact.

- **Arming fits.** The slowest healthy relay in the design's range takes 1.43 s in the simulator, and 1.5 s if the hold is trimmed
  up to 0.53. `arm_timeout` is 2 s.
- **A failed GP26 can't keep him moving or block a stop.** Three stops with the wire at 0 V and at full scale come out the same as with a
  good one, and after either he won't arm again.
- **"Leaving the battery's voltage"** is 1 V below its level at the last pulse. Each reading is the middle one of three, so a
  single bad one means nothing. The release is timed to where the
  fall began. That needs the supply to fall by more than about 7 V/s; slower, a healthy relay is refused.
- **`kRelayStuck` stays,** and now also covers a contact seen closed for 1.5 s. The arming test's click can't trip it.
- **To clear three bad releases: switch the robot off and on.** The status says `RELAY_LOCKED`. The count survives a crash.
- **The link's version is now 3.** The status also carries the supply, the last release's time and the count.
- **Two old tests went,** because what they tested can't happen any more: a relay that takes 0.3 to 1.5 s to close is now refused, and
  nothing moves before the hold is full. New tests cover both.

**The code review found two faults, both fixed.** A single high reading could pass for a release, and count as a bad one. And the Pi's
`clear()` acknowledged whatever stop was newest, so clearing a bump could also have cleared a bad release, or overruled a drop, that came
up while it waited. It now clears only the stop it was called for, and returns False if another comes.

Everything here is simulated or emulated. The limits are guesses until the relay is measured.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
