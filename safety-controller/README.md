# Safety controller, body #1

Firmware for the Pico 2 between the Pi 5 and the wheels. The Pi asks for speeds; this decides.
Tested in simulation only. No hardware exists yet.

| Where | What | Language |
|---|---|---|
| `core/` | Every decision, and every number (`config.hpp`). No hardware code. | C++17 |
| `firmware/` | Pins, buses, sensors, main loop. No decisions. | C++, Pico SDK |
| `sim/` | A small physical world around the real `core/`. | C++ |
| `emulator/` | Runs the real main loop on an emulated Pico and checks its pins. | JavaScript, Python |
| `sabotage.py` | Breaks each rule on purpose, to prove the tests can fail. | Python |
| `../src/robin/safety_link.py` | The Pi's side of the USB link, and a live readout. | Python |
| `../test/safety_sim.py`, `../test/*/test_safety_*.py` | The tests. | pytest |

The commands are in `CLAUDE.md`. To put it on a Pico: `pixi run firmware`, hold BOOTSEL while plugging
the Pico in, then copy `firmware/build/safety_controller.uf2` onto the drive that appears. For a live
readout that sends nothing: `pixi run python -m robin.safety_link /dev/ttyACM0`.

## Behaviour

`PARKED` (motors unpowered) → `ARMING` (relay closing, motors answering) → `RUN` → `STOPPED`.

- **Any stop:** both motors get a brake frame within 10 ms, the relay's pulse ends in the same
  tick, and the capacitor lets the relay open about 0.25 s later.
- **Leaving `STOPPED`:** the cause must be gone, and the Pi must send that stop's number with speeds
  at zero and `enable` off. Nothing ever restarts by itself. A new cause changes the number.
- **Drops and bumps** can be acknowledged while still present. Movement is then slow (80 mm/s, 300 mm
  per acknowledgement) and only straight back from it, unless the Pi overrules.
- **Overruling**, `clear(overrule=True)`: the Pi may then go any way it likes, at the same slow speed.
  Only the sensors named in that stop are ignored, and only until they clear; any other still stops
  it. The button, the charger and faults can't be overruled. **Overruling a real edge drives it over
  the edge.** The Pico can't tell a dark floor from a drop; the camera has to.
- **Depth sensors** slow it rather than stop it: 150 mm/s when the floor ahead ends or can't be
  read, and to a halt 50 mm short of an obstacle over 40 mm tall. It can still turn or back away.

| Limit | Value | | Counts as lost after | |
|---|---|---|---|---|
| Fastest wheel, forwards | 250 mm/s | | Pi | 200 ms |
| Reverse | 100 mm/s | | Drop sensor | 100 ms |
| Turning | 1 rad/s | | Depth sensor | 250 ms |
| Drop threshold | 35 mm below floor | | Motor | 100 ms |

Simulated from full speed, at worst: driving straight at an edge, it stops 39 mm short on drop sensors
alone, 57 mm with the depth sensors helping. **The more nearly it runs alongside the edge, the closer it
gets:** 28 mm at 45 degrees and 9 mm at 80, where the depth sensors no longer help. Travels 22 mm after the stop button, 70 mm after the Pi goes quiet, 37 mm after
a crash. In 3,000 random approaches to an edge, forwards and in reverse, no wheel went over.

### Reverse margin

How far short of an edge the caster stops, reversing at full speed, in mm. **Negative: it went over.** Each figure is the
worst of 402 close starts. The worst is always square on, with the caster still trailing from driving forwards.

| Caster's trail | Braking, mm/s² | Lower floor | Beams land at 336 | **343 (now)** | 361 | 376 |
|---|---|---|---|---|---|---|
| 24 | 1500 | 180 below | 8.3 | 15.3 | 33.3 | 48.3 |
| | | no reading | 5.7 | 12.7 | 30.7 | 45.7 |
| 30 | 1500 | 180 below | 2.3 | 9.3 | 27.3 | 42.3 |
| | | no reading | **-0.5** | 6.5 | 24.5 | 39.5 |
| **30.5 (now)** | 1500 | 180 below | 1.8 | **8.8** | 26.8 | 41.8 |
| | | no reading | **-1.0** | **6.0** | 24.0 | 39.0 |
| 35 | 1500 | 180 below | **-2.7** | 4.3 | 22.3 | 37.3 |
| | | no reading | **-5.5** | 1.5 | 19.5 | 34.5 |
| 30.5 | 1000 | 180 below | 0.3 | 7.3 | 25.3 | 40.3 |
| | | no reading | **-2.5** | 4.5 | 22.5 | 37.5 |

- "Beams land at" is mm behind the axle. "No reading" is a floor too far down or too dark: the controller waits for a second
  look, so it stops later.
- **Assumed, not measured:** the braking rates, the trail, a reading every 29 ms that takes 20 ms, and motors that brake at once.
  Adding up every worst delay by hand, with 10 ms for the motors to act, gives 2.5 mm less than the 1500 rows.
- **The rule:** a negative margin means the tail sensors must move back, or reverse must be slower, before that caster is
  fitted. A millimetre of trail costs a millimetre of margin, and a millimetre further back returns it.

`pixi run pytest -s test/integration/test_safety_reverse_margin.py` prints this table.

### What depends on the relay

"Hold" is the time from the last pulse to the relay opening, pump included. The design's is 0.26 to 0.46 s, calculated and
not measured (`HARDWARE.md`). **The brake needs 178 ms of it from 250 mm/s, or 243 ms after a crash,** which starts with
the watchdog's 50 ms and a reboot. By arithmetic: 250 / 1500 s of braking, plus 10 ms or 75 ms before it starts.

| Setting | Now | Depends on the hold how | At 0.1 s | 0.25 s | 0.65 s |
|---|---|---|---|---|---|
| `stop_dwell` | 500 | Must be longer, or a stop can be cleared with the motors still powered | over 100 | over 250 | **over 650** |
| `relay_open` | 1500 | Longer than the hold + the motors' capacitors (unknown) + `motor_timeout` 100, or a good relay is called stuck | over 200 + them | over 350 + them | over 750 + them |
| `v_forward` | 250 | At most 1500 x (hold - 0.075 s), to finish braking after a crash | **38** | 262 | not the limit |
| `kWatchdogMs` | 50 | At most the hold - 167 ms of braking - 25 ms for the reboot and the bus | **impossible** | 58 | not the limit |
| `arm_timeout` | 2000 | Not on the hold, but on closing: closing + the motors starting must take less. If they take 0.3 s, closing may take 1.6 | same | same | same |
| `kTickUs` | 5000 | On the pump only: it makes the pulse, and the pump must outlast 5 ms between edges (13 at least, as designed) | same | same | same |

These don't depend on it: `link_timeout`, `floor_timeout`, `depth_timeout` and `motor_timeout` only decide when to stop.
`loop_late` allows a gap that the pump may not cover, but the capacitor then does. `clear_hold` counts from the hazard going.
In the tests, `relay_hold`, `pump_hold` in `sim.cpp` and `still` in `test_safety_rules.py` (450, so a hold up to about
460) assume a hold too.

Simulated from 250 mm/s, the worst of ten moments in the loop. "Opens at" is how fast it's still going when the relay opens; from
there it coasts.

| Pump + capacitor, ms | Any stop: travel, opens at | Stop button: travel, opens at | Crash: travel, opens at | Cleared with the relay closed? |
|---|---|---|---|---|
| **13 + 247, the design's least** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| **28 + 322, as trimmed** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| **42 + 418, its most** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 100 | 28 mm, 56 mm/s | 48 mm, 113 mm/s | 87 mm, 153 mm/s | no |
| 40 + 150 | 22 mm, still | 25 mm, 38 mm/s | 49 mm, 78 mm/s | no |
| 40 + 200 | 22 mm, still | 22 mm, still | 37 mm, 3 mm/s | no |
| 40 + 250 | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 400 | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 650 | 22 mm, still | 22 mm, still | 37 mm, still | **yes** |

- **The button and the charger cut the coil themselves,** so the pump's share doesn't count, and they get the shortest hold.
- **The design works, but its shortest hold has only 11 ms to spare after a crash.** Braking weaker than about 1,360 mm/s²
  would use that up; as trimmed, 910 would still do. At 1000 with the shortest hold, the relay opens at 65 mm/s and a crash
  takes 55 mm.
- **A stop within 0.5 s of the relay closing** gets a shorter hold, because the capacitor is still filling. The brake
  still finishes, even if the motors answer at once: the hold grows faster than the speed does.
- **To measure:** the hold, warm and cold, after a pulse stops and after the button; how long closing takes; how long the
  motors still answer after the contact opens; how long the Pico takes from the watchdog to its first brake
  frame (10 ms is a guess); and the braking rate.

`pixi run pytest -s test/integration/test_safety_relay_hold.py` prints the second table and the two shortest holds. "About
0.25 s" under "Behaviour" and in `controller.cpp`, above the pulse, stays until the hold is measured.

## Status lights

Eight NeoPixels, battery end first. The first one that isn't green is where the trouble is.

| | Green | Amber | Red | Other |
|---|---|---|---|---|
| 1 Battery | fine | under 12.5 V | under 12.0 V | blinking red: no reading |
| 2 This controller | swelling: running | | swelling: it crashed or ran late | **steady: frozen** |
| 3 Sensors and buttons | clear | charging, or recovering | drop, bump, button or silent sensor | |
| 4 Motors | running | starting up | fault | off: parked or stopped |
| 5 Pi | messages arriving | back, stop not acknowledged | silent | |
| 6 Wi-Fi, 7 Mac, 8 Claude | fine | trouble | down | blinking red: no news |

- A stop shows red on the light of whatever caused it, and stays red until it's acknowledged.
- Lights are worked out after the main loop's real work and sent by the Pico's PIO hardware. They're
  dropped, never waited for.
- The Pi supplies 6 to 8 with `link.report(wifi=Report.OK, ...)`. Reports expire by themselves: 10 s for
  Wi-Fi and Mac, 15 minutes for Claude.
- The battery light goes by voltage, and LiFePO4 voltage barely falls until it's nearly flat, so amber
  comes late. The Pi gets voltage and current in every status message, so it can count charge.

## Known gaps

1. **Held at 250 mm/s until braking is measured** (`decisions.md` 3). It needs 52 mm to stop and the
   sensors lead by 75, on a guessed braking rate. Measure it, then revisit
   `test/unit/test_safety_budget.py`. Reading the drop sensors at 400 kHz instead of 100 (`kFloorHz` in
   `board.hpp`) would save about 8 mm.
2. **Bumps push.** After the bumper touches, the robot travels about 23 mm, and the bumper gives 5.5 mm.
3. **One dead motor cable** swings the robot about 29 degrees before the relay opens, if the
   motor keeps its last speed when it hears nothing. The bench list below settles that.
4. **Wi-Fi loss isn't visible here.** The Pi must stop calling `drive()` when the Mac goes quiet.

## Wiring this code expects

Pins are in `firmware/board.hpp` (proposed, nothing is wired).

- RS485 board's `RSE` pin to GP2. Motor IDs: robot's left 1, right 2. Set each ID with only that motor on the bus, as Waveshare asks.
- Bumper switches: normally closed contacts to ground, so a broken wire reads as a bump.
- Drop sensors on the multiplexer (GP4/5, 100 kHz). Depth sensors straight on GP6/7 at 400 kHz,
  with each breakout's `LP` pad to GP8/9 so they can be given different addresses.
- Battery sensor (INA260, address 0x40) on the drop sensors' bus, ahead of the multiplexer.
- Status lights on GP22 through a 74AHCT125 level shifter, kept away from the relay's pin.
- Relay pulse on GP15: 100 Hz square wave. The pump must let go within about 50 ms of it stopping.
- The Pi can't reflash the Pico over USB unless built with `-DFLASH_OVER_USB=ON`. Use that at the
  bench, not in the robot.

## Measure on the bench, then set in `config.hpp`

- [ ] Braking rate (assumed 1,500 mm/s²) and time from brake frame to braking (10 ms)
- [ ] The relay's hold and closing times, and the reboot after a crash: "What depends on the relay", above
- [ ] Time from relay closing to both motors answering (`arm_timeout`, 2 s)
- [ ] Each drop sensor's reading on flat floor (`baseline_mm`: 40 front, 119 tail, 66 behind the wheels), then on the kinds
      of floor it will meet: thick, thin, shiny and very dark
- [ ] The caster's trail, before the tail is printed (`caster_trail`, 30.5), and the tail sensors' final place
- [ ] How often each drop sensor really reports (assumed every 29 ms with eight on the bus)
- [ ] Battery voltage in the status against a meter
- [ ] Which way up each depth sensor's grid is (`transpose`, `flip_rows`, `flip_cols`)
- [ ] That the motor reports mode 2 at power-on, and goes quiet when the relay opens
- [ ] What a spinning motor does when its RS485 cable is pulled
- [ ] Button and charger, each with a wheel spinning: it brakes, then loses power
- [ ] The relay opening with the Pico unplugged, held in reset, and halted

## Sources

DDSM115 frames: waveshare.com/wiki/DDSM115, tested against its worked examples. Geometry: the 3D model
of 22 Dec 2026, with the tail sensors 7 mm further back (order 01). The caster's trail: its maker's drawing. ST's sensor drivers are fetched at build time at fixed versions, unmodified; only their
I2C functions are replaced (`firmware/port/`), because the originals retry for ever.
