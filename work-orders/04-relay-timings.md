# 04 — Which timings depend on the relay, and what they need to be

Status: done
Component: Safety controller
Grade: sonnet
Size: M
Requires: 02
Gate: none

## Review item

R1-1, oversight review 1, 24 Dec 2026, against f432a58:

> The relay hardware will change: a series resistor on the hold-in capacitor (slower to arm), and a
> hold time anywhere from 0.1 to 0.65 s until measured. Say which timings in config.hpp depend on
> it.

## Goal

A table that says, for each timing, how it depends on the relay's hold and arming times, and what it
would need to be at each end of the range. No value changes: the hold isn't measured yet.

## Settled

- **The hold time is what the brake has to work with.** At the assumed 1500 mm/s², stopping from
  250 mm/s takes about 167 ms plus the time to reach the motors. After a crash there is also the
  watchdog (`kWatchdogMs`, 50 ms) and the reboot. A hold shorter than that lets go while
  the robot is moving, and it coasts.
- **Starting list, from reading the code.** Check it and add to it:

| Timing | Where | Why it depends |
|---|---|---|
| `stop_dwell` 500 | `config.hpp` | A stop can be cleared after this. Its comment assumes a 250 ms hold |
| `relay_open` 1500 | `config.hpp` | Must outlast the hold, or a good relay is called stuck |
| `arm_timeout` 2000 | `config.hpp` | Includes the relay closing, which gets slower |
| `v_forward` 250 | `config.hpp` | Not a timing, but a short hold lengthens every stop from it |
| `kWatchdogMs` 50, `kTickUs` 5000 | `firmware/main.cpp` | Crash braking must fit in the hold; the tick sets the pulse |
| `relay_hold` 250, `pump_hold` 40 | `sim/sim.cpp` | The simulated relay |
| `still` 450 | `assert_stops` in `test_safety_rules.py` | Assumes the relay is open by then |

- `link_timeout`, `floor_timeout`, `depth_timeout`, `motor_timeout`, `loop_late` and `clear_hold` look
  independent of it. Confirm each in a line.

## Your call

- The simulated relay closes at once. Recommended: add a knob for a closing delay, 0 by default, so
  that slower arming can be tried.

## Escalate if

- A timing has to be both above and below the same limit somewhere in 0.1 to 0.65 s, so that no value
  works. Report it as a requirement on the relay hardware.

## Done when

- `safety-controller/README.md` has the table: each timing, how it depends, and the value or formula
  it needs at 0.1, 0.25 and 0.65 s. Each line in `config.hpp` that depends on the relay says so in its
  comment.
- The table and the simulation also cover the relay as now designed (Notes): 0.26, 0.35 and 0.46 s from
  the last pulse to opening, pump included. Those are the cases to judge by. The review's 0.1 and
  0.65 s show what happens if the design's hold isn't achieved.
- It gives the shortest hold that still lets the brake finish from `v_forward`, for an ordinary stop
  and for a crash, by arithmetic and by simulation (`relay_hold` at 100, 150, 200, 250, 400 and 650).
- For each of those holds it reports the distance travelled after the stop button and after a crash,
  the speed at which the relay opened, and whether a stop could be cleared with the contact still
  closed.
- It lists what hardware should measure, and what a stop within 0.5 s of the relay closing does, when
  the hold is shorter (Notes).
- The other places that state 0.25 s are listed: README "Any stop", the comment in `controller.cpp`
  above the pulse. They stay until it's measured.
- `pixi run check` passes, with every value in `config.hpp` unchanged.

## Do not

- Change any timing. Recommend values instead.

## Planner's probe

A quick run on a scratch copy at f432a58, at 250 mm/s. With a 100 ms hold the relay opened at about
113 mm/s, and travel after the stop button roughly doubled. With 650 ms, a stop was cleared while the
contact was still closed, because `stop_dwell` is 500. A sign of what to look for, not the
measurement: don't cite it.

## Notes

**From hardware, 24 Dec 2026** (`HARDWARE.md`, "The motor relay"). Simulated circuit, not measured:

- The hold can be kept between 0.25 and 0.5 s, and that's now the design. The relay opens 0.35 s after
  the last pulse once trimmed, 0.26 to 0.46 s with tolerances. In `sim.cpp`'s terms, `pump_hold` 13 to
  42 ms and `relay_hold` 250 to 420 ms. Please add 0.26 and 0.46 s in total to the cases.
- The upper end is only 40 ms below `stop_dwell`. Order 09 removes the need to rely on time there.
- Yes, a stop soon after arming gets a shorter hold: the capacitor needs 0.5 s after the relay closes.

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6, not the Sonnet that the Grade names: the owner asked for orders 08, 05, 01
and 04 in one go. Both tables are in `safety-controller/README.md`, "What depends on the relay". No value changed.

- **The relay as designed works with today's settings,** at 0.26, 0.35 and 0.46 s. The brake finishes in every kind of stop,
  and no stop can be cleared with the contact closed.
- **Shortest hold that will do,** from 250 mm/s: 178 ms for any stop, 176 from the button's own cut, 243 after a crash.
  Arithmetic gives 177, 177 and 242.
- **A requirement on the hardware:** at 0.1 s nothing in config can help. A crash would need a watchdog of less than no time, or
  a top speed of 38 mm/s. So the relay must hold for at least 243 ms after the last pulse, and more if braking proves weaker
  than 1500 mm/s².
- **Recommended, once braking is measured:** if it's below about 1,400 mm/s², trim the hold so that its least is 0.3 s, or shorten
  `kWatchdogMs`. If the hold can pass 0.46 s, raise `stop_dwell` with it, unless order 09's sensing has replaced it.
- The simulator has two new knobs, both off by default: `relay_close`, and `hold_builds` for the capacitor filling
  after arming. That it fills evenly is a simplification.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
