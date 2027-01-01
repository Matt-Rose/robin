# Safety controller, body #1

Firmware for the Pico 2 between the Pi 5 and the wheels. The Pi asks for speeds; this decides.
Tested in simulation only. No hardware exists yet.

| Where | What | Language |
|---|---|---|
| `core/` | Every decision, and every number (`config.hpp`). No hardware code. What it tells the Pi is in `reports.cpp`, which decides nothing. | C++17 |
| `firmware/` | Pins, buses, sensors, main loop. No decisions. | C++, Pico SDK |
| `sim/` | A small physical world around the real `core/`. What a test can change is in `knobs.hpp`, and how he meets what's in his way in `room.hpp`. And, by itself, a pretend sensor bus around the real `firmware/sensors.cpp`. | C++ |
| `emulator/` | Runs the real main loop on an emulated Pico and checks its pins. | JavaScript, Python |
| `sabotage.py`, `noticed.json` | A way to break each rule, to prove the tests can fail. `test/sabotaging_boards.py` tries them, and writes which test noticed each. | Python |
| `../src/robin/safety_link.py` | The Pi's side of the USB link, and a live readout. | Python |
| `../test/safety_sim.py`, `../test/*/test_safety_*.py` | The tests. | pytest |

The commands are in `CLAUDE.md`. To put it on a Pico: `pixi run firmware`, hold BOOTSEL while plugging
the Pico in, then copy `firmware/build/safety_controller.uf2` onto the drive that appears. For a live
readout that sends nothing: `pixi run python -m robin.safety_link /dev/ttyACM0`.
On a Pi, the program that drives him is already using that port, and only one can. So
`sudo systemctl stop robin-drive` first, and `sudo systemctl start robin-drive` when you've finished.

## Behaviour

`PARKED` (motors unpowered) → `ARMING` (testing the relay, then closing it) → `RUN` → `STOPPED`.

- **Any stop:** both motors get a brake frame within 10 ms, the relay's pulse ends in the same
  tick, and the capacitor lets the relay open about 0.25 s later.
- **Leaving `STOPPED`:** the cause must be gone, and the Pi must send that stop's number with speeds
  at zero and `enable` off. Nothing ever restarts by itself. A new cause changes the number.
- **Arming takes 1 to 1.5 s,** motors braked throughout. One long pulse must close the relay, and it must let go by
  itself within 1 s. Then it closes to stay, and nothing moves for 0.5 s, until its hold is full. You hear click, clack, click.
- **The relay's contact is watched** through the motors' supply. A stop can't be cleared until it has been seen to open. Every
  release is timed, and one that's too quick or too slow is a fault. **After three of those in a row, only switching the
  robot off and on clears it** (`RELAY_LOCKED`). Restarting the Pi or a crash of the Pico doesn't.
- **Drops and bumps** can be acknowledged while still present. Movement is then slow (80 mm/s, 300 mm
  per acknowledgement) and only straight back from it, unless the Pi overrules.
- **Overruling**, `clear(overrule=True)`: the Pi may then go any way it likes, at the same slow speed.
  Only the sensors named in that stop are ignored, and only until they clear; any other still stops
  it. The button, the charger and faults can't be overruled. **Overruling a real edge drives it over
  the edge.** The Pico can't tell a dark floor from a drop; the camera has to.
- **Pushing on something it can't move** stops it (`PUSHING`), with any part: tail, side, or a wheel that's caught. It shows as a motor
  that needs over 0.4 A for 0.4 s, which is about 6 N at that tyre. Ordinary driving on carpet peaks at 0.35 A in simulation. Somebody who holds it or leans on
  it stops it too. Once it has stopped, nothing pushes, so it's cleared like any other stop and may then go either way. Both currents are in the
  status, `motor_ma`. The numbers are guesses: "Measure on the bench", below.
- **Depth sensors** slow it rather than stop it: 150 mm/s when the floor ahead ends or can't be
  read, and to a halt 50 mm short of an obstacle over 40 mm tall. It can still turn or back away.
- **It remembers obstacles** that have left the depth sensors' view, up to 450 mm ahead, and carries them along as the wheels turn. It
  halts 50 mm before the bumper would meet one along the path it's told to drive, turning included. `REMEMBERED` in the limits means
  that what holds it is out of view: back straight away, always allowed, to see whether it has gone. The clearance in its status is
  only what the sensors see now, not where the remembered obstacle is. `forward-depth.md` has the reasons.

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
| 24 | 1500 | 180 below | 8.4 | 15.4 | 33.4 | 48.4 |
| | | no reading | 5.7 | 12.7 | 30.7 | 45.7 |
| 30 | 1500 | 180 below | 2.4 | 9.4 | 27.4 | 42.4 |
| | | no reading | **-0.4** | 6.6 | 24.6 | 39.6 |
| **30.5 (now)** | 1500 | 180 below | 1.9 | **8.9** | 26.9 | 41.9 |
| | | no reading | **-0.9** | **6.1** | 24.1 | 39.1 |
| 35 | 1500 | 180 below | **-2.6** | 4.4 | 22.4 | 37.4 |
| | | no reading | **-5.4** | 1.6 | 19.6 | 34.6 |
| 30.5 | 1000 | 180 below | 0.4 | 7.4 | 25.4 | 40.4 |
| | | no reading | **-2.4** | 4.6 | 22.6 | 37.6 |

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
| `stop_dwell` | 500 | Not any more: a stop also waits until the contact is seen to open | same | same | same |
| `relay_open` | 1500 | Longer than the hold + the motors' capacitors (unknown) + `motor_timeout` 100, or a good relay is called stuck | over 200 + them | over 350 + them | over 750 + them |
| `relay_test` | 1000 | Longer than the slowest hold after one long pulse, with the pump's 270, and then the supply's fall by 1 V | over 370 | over 520 | over 920, too near |
| `relay_soonest`, `relay_latest` | 240, 500 | They're the limits of a healthy hold, so they move with it | move them | move them | move them |
| `relay_soonest_cut` | 150 | The same, for the button and the charger | move it | fits | fits |
| `v_forward` | 250 | At most 1500 x (hold - 0.075 s), to finish braking after a crash | **38** | 262 | not the limit |
| `kWatchdogMs` | 50 | At most the hold - 167 ms of braking - 25 ms for the reboot and the bus | **impossible** | 58 | not the limit |
| `arm_timeout` | 2000 | The test + closing + 500 for the hold to fill. The slowest healthy relay takes 1.43 s, simulated | about 1.0 s | about 1.2 s | about 1.7 s |
| `kTickUs` | 5000 | On the pump only: it makes the pulse, and the pump must outlast 5 ms between edges (13 at least, as designed) | same | same | same |

These don't depend on it: `link_timeout`, `floor_timeout`, `depth_timeout` and `motor_timeout` only decide when to stop.
`loop_late` allows a gap that the pump may not cover, but the capacitor then does. `clear_hold` counts from the hazard going.
In the tests, `relay_hold`, `pump_hold` in `sim/knobs.hpp` and `still` in `test_safety_rules.py` (450, so a hold up to about
460) assume a hold too.

Simulated from 250 mm/s, the worst of ten moments in the loop. "Opens at" is how fast it's still going when the relay opens; from
there it coasts. **A motor whose data lead has come off can't be told to brake,** so none of this holds for it: "Known gaps", 3.

| Pump + capacitor, ms | Any stop: travel, opens at | Stop button: travel, opens at | Crash: travel, opens at | Still closed when `stop_dwell` ends? |
|---|---|---|---|---|
| **13 + 247, the design's least** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| **28 + 322, as trimmed** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| **42 + 418, its most** | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 100 | 28 mm, 56 mm/s | 48 mm, 113 mm/s | 87 mm, 153 mm/s | no |
| 40 + 150 | 22 mm, still | 25 mm, 38 mm/s | 49 mm, 78 mm/s | no |
| 40 + 200 | 22 mm, still | 22 mm, still | 37 mm, 3 mm/s | no |
| 40 + 250 | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 400 | 22 mm, still | 22 mm, still | 37 mm, still | no |
| 40 + 650 | 22 mm, still | 22 mm, still | 37 mm, still | yes, so clearing waits for it |

- **The button and the charger cut the coil themselves,** so the pump's share doesn't count, and they get the shortest hold.
- **The design works, but its shortest hold has only 11 ms to spare after a crash.** Braking weaker than about 1,360 mm/s²
  would use that up; as trimmed, 910 would still do. At 1000 with the shortest hold, the relay opens at 65 mm/s and a crash
  takes 55 mm.
- **Nothing moves until the relay has been closed for 0.5 s,** because its capacitor takes that long to fill. A stop before
  then gets a shorter hold, with nothing to brake. It isn't timed.
- **The motors' supply must fall by more than about 7 V/s once the contact opens.** Any slower, and a healthy release looks
  late, so it would refuse to arm. How fast it falls isn't known yet.
- **To measure:** the hold, warm and cold, after a pulse stops and after the button; how long closing takes; how long the
  motors still answer after the contact opens; how long the Pico takes from the watchdog to its first brake
  frame (10 ms is a guess); and the braking rate.

`pixi run pytest -s test/integration/test_safety_relay_hold.py` prints the second table and the two shortest holds. "About
0.25 s" under "Behaviour" and in `controller.cpp`, above the pulse, stays until the hold is measured.

## Status lights

Eight NeoPixels, battery end first. The first one that's amber or red is where the trouble is.

| | Green | Amber | Red | Other |
|---|---|---|---|---|
| 1 Battery | fine | under 12.5 V | under 12.0 V | blinking red: no reading |
| 2 This controller | swelling: running | | swelling: it crashed or ran late | **steady: frozen** |
| 3 Sensors and buttons | clear | charging, or recovering | drop, bump, button or silent sensor | |
| 4 Motors | running | starting up | fault | off: parked or stopped |
| 5 Pi | messages arriving | back, stop not acknowledged | silent | |
| 6 Wi-Fi, 7 Mac | fine | trouble | down | blinking red: no news |
| 8 Claude | fine | trouble | down | off: nobody has talked to him for a while, and the Mac is fine. Blinking red: no news, and the Mac isn't fine or the Pi is silent |

- A stop shows red on the light of whatever caused it, and stays red until it's acknowledged.
- Lights are worked out after the main loop's real work and sent by the Pico's PIO hardware. They're
  dropped, never waited for.
- The Pi supplies 6 to 8 with `link.report(wifi=Report.OK, ...)`. Reports expire by themselves: 10 s for
  Wi-Fi and Mac, 15 minutes for Claude. Claude's come only from real calls, so a quiet room has none, and that isn't a
  fault. If the Mac's program forgot to report him, it would look the same.
- The battery light goes by voltage, and LiFePO4 voltage barely falls until it's nearly flat, so amber
  comes late. The Pi gets voltage and current in every status message, so it can count charge.

## Which part is at fault

The hazards say why he stopped. Two more things in every status message say whose fault it was, so that he can tell people. Neither
ever stops him or lets him go.

- **`status.faults`** names the part and its side: a silent drop, depth or battery sensor, or a motor that's silent, reports an error or
  runs away. A name stays until the stop is acknowledged, because a motor can't be asked anything once its power has gone.
- **`link.missed`** counts the readings that never came from each part, so a bad joint shows before it fails. A motor's count goes up
  only while he can drive.
- **Nothing a person does is in either:** a bump, the button, the charger or an edge.
- **A sensor isn't blamed for starting up,** for its first 10 s, or for waiting while the Pico sets up another. A failed depth sensor keeps all the
  drop sensors waiting for 2 s in every 3, by estimate, or for 20 s at a time if it hangs.
- **Several parts at once usually have one cause:** all the drop sensors share a wire, and so do both motors.

## What each depth sensor sees

`config.hpp` has to be told which way up each depth sensor's grid is (`transpose`, `flip_rows`, `flip_cols`). If that's wrong, he takes the floor for an obstacle, or misses one. So
while he's parked, the Pi can ask to be shown: `link.look()` at 20 Hz, then `link.depth[Part.DEPTH_UP]` and `[Part.DEPTH_DOWN]`. Order 60 makes a check for a person out of it.

- **Each picture comes twice:** `given`, as the sensor had it, and `used`, as he acts on it: row 0 is the top, and column 0 his own left. Hold a hand in **each of the four corners in turn.** `given` tells
  what to set, and `used` proves that it's right. One corner isn't enough: two of the eight settings fit it, so a wrong one can look right. Both come through `DepthCfg::zone()`, which is also what looks ahead and what the memory uses.
- **Only while he's parked, and only when asked.** Nothing acts on it, and it can't change a setting.
- **A sensor that has gone quiet sends nothing,** so its last picture stays in `link.depth`. Watch its `number`, or `status.faults`.
- **Each picture is eight messages,** a row in each, sent between the statuses. About 9 a second from each sensor. If a row is lost, the whole picture is.
- **In `given`, a zone is 0 for no echo and 65535 for one that isn't trusted.** The firmware has sorted those out already. Nothing else has been changed.

## What's in front of him

For finding his way, the Pi can ask what the depth sensors see, also while he drives: `link.tell_ahead = True`, then `link.ahead[Part.DEPTH_UP]` and `[Part.DEPTH_DOWN]`. The lidar only looks at 186 mm
above the floor, so these two are what knows about a table's top. **Nothing here stops or slows him.** He does that by himself, with or without it.

- **Eight columns from each sensor,** his own left first, each about 5.5 degrees wide. Each says two things, in mm from the floor midway between his driving wheels:
  - `thing`: the nearest obstacle in it, and how high. An obstacle is what he'd stop for, so 40 to 480 mm high.
  - `open`: from where to where nothing stands, at all the heights that this sensor covers there. It's None if that isn't known, which doesn't mean that it's shut.
- **`DEPTH_UP` covers from about 140 mm up to 480, and `DEPTH_DOWN` from there down to 40.** So a place is only open for all of him where both say so.
- **`open` begins about 380 mm ahead for `DEPTH_UP`,** because nearer than that it can't see as high as 480, and about 120 for the other. It ends at 1000 (`tell_within`), or sooner: where the floor ends, at a thing, at something that might
  reach into those heights, and at anything that he still remembers there.
- **One `open` proves nothing about a thin top.** What's thinner than a tenth of its distance can fall between two rows of zones. In the simulator, 3 pictures in 4 call a top of 15 mm open from beyond 500 mm, about half from 385 to
  500, and at 3 heights of 40 none of them shows it from beyond 385. So a `thing` seen lately has to outweigh any number of `open`s. He still stopped 36 mm or more short of every one. The simulator is harsh here: see "The pretend room".
- **Over a step down it ends at the last floor that `DEPTH_DOWN` saw,** whether or not the lower floor sends an echo back. So `open` from that one also says that there's a floor.
- **A column isn't open if any of it can't be trusted:** an unsure echo, or no echo where the floor should be, as over a dark floor.
- **One message for each new picture,** so 15 a second from each sensor, with the time on the Pico's clock. It's sent 5 to 30 ms after the picture came, and never in the tick that took one in, which is the longest kind. One that's too late
  is dropped. A sensor that has gone quiet sends nothing, so watch `number`.

## When the sensors' supply or bus fails

All ten sensors, the battery's, the lights on his back and the relay's driver share one 5 V supply. The Pico keeps running, because the
Pi feeds it too. The drop sensors and the battery's also share one bus, and the two depth sensors another.

- **A dip stops him, and he comes back by himself 7 to 8 s later,** ready to be acknowledged. Afterwards the sensors have forgotten their
  settings, so `firmware/sensors.cpp` starts each again. It also asks one that sees nothing usable for a second whether it still has its settings, because a
  very short dip may leave it answering, but not measuring. Until then it sees no floor, so he may report drops as well.
- **One that stays dead doesn't hold up the others.** It's tried again every second, and that time isn't counted as theirs.
- **The relay isn't blamed.** It lets go sooner than the last pulse would have it, which would otherwise count towards `RELAY_LOCKED`. So a badly timed
  release says nothing if no drop or depth sensor was heard for 58 ms, two whole rounds, in the last 0.5 s of its pulses or since. The power may be back before it lets go. **It needs to hold for 0.2 s then:** 0.24, the design's least, stops him 24 mm short of an edge
  that he hadn't seen, and at 0.15 a wheel would go 31 mm over it. (simulated)
- **A sensor that holds its bus down is freed** by nine clocks, a second after everything on the bus went silent and again every second. Only while the motors are
  off or being stopped. The clocks come before the multiplexer's reset, because they only reach the sensor through its open channel.
- **If the 5 V goes while a depth sensor is being set up, it takes up to 30 s.** ST's code waits for an answer for ever, and core 1 is started again after 20.
- **For tests:** `test/shared_faults.py` begins and ends these on both simulators, by the names in `HARDWARE.md`. `test/sensors_sim.py` is the pretend bus. Its
  sensors keep to ST's registers as far as this program uses them. How a real one behaves after a dip is a guess, so it's tried both ways.

## The pretend room

`test/room.py` describes a room once, and all his pretend senses meet the same things in it: the bumper, the depth sensors and the drop sensors here, and the lidar on the
Pi's side. `robot.room = room` puts him in one. Things have names, and may come, move and go while he drives: `room.put("person", Leg(...))`, `room.take("person")`.

- **What it's made of:** walls, round legs and steps down, with heights. `box()` and `table()` make the usual furniture. Every room is invented, because this repository is public.
- **The old knobs stay,** `wall_*`, `edge_*` and `post_*`, and he stops at the same places either way.
- **All of him is solid,** by the outline in `config.hpp`. `robot.touched` says which things any part of him has been in so far, by name, and how many mm deep at worst. It's for
  a test to look at. `robot.hit` is still the bumper alone.
- **The outline is roomy, and counts from the floor up to `obstacle_high`,** which is what he takes himself to fit under. So something may count as touched that he'd just have missed, by up to 55 mm beside the back of his body.
- **What's in the room pushes back,** 5 N for each mm that he's in it (`push_back`), about as soft as a person, and nothing in it ever moves. It pushes square to its own surface, or straight out by his nearest side. Only while his motors have
  power: without it he stays where he is, and doesn't roll away. His tyres never slide sideways. The knobs' own `wall` and `post` don't push back.
- **How a real motor's current behaves is a guess:** here it's the push that the wheel needs, up to the maker's 2.7 A, and 0.2 A to turn at all, as on carpet.
- **A thin, level thing can fall between two rows of a depth sensor's zones,** because each row is only looked at along its middle. The real sensor might see it.
- **A step goes on for ever on its lower side,** between its two ends.

## Known gaps

1. **Held at 250 mm/s until braking is measured** (`decisions.md` 3). It needs 52 mm to stop and the
   sensors lead by 75, on a guessed braking rate. Measure it, then revisit
   `test/unit/test_safety_budget.py`. Reading the drop sensors at 400 kHz instead of 100 (`kFloorHz` in
   `board.hpp`) would save about 8 mm.
2. **Bumps push.** After the bumper touches, the robot travels about 23 mm, and the bumper gives 5.5 mm.
3. **A motor whose data lead comes off can't be braked.** From 250 mm/s he goes 148 mm and turns by 29 degrees, where any other stop takes
   22 mm: 0.1 s until it's noticed, 0.28 s until the relay opens, and then the wheel coasts. That wheel rolls 252 mm, or 293 with the slowest
   relay, and more than half of it is coasting. From 100 mm/s he goes 36 mm. (simulated)
   - **Near an edge this one fault is enough.** If it happens with the edge 70 to 110 mm in front of his wheels, one of them ends up to 28 mm
     past it, and up to 52 mm with the slowest relay, from 135 mm. He's down to 150 mm/s there (`v_creep`), having seen the edge. Of 396 tries
     with the slowest relay, either wheel and six angles, 36 went over. With `v_creep` at 120 it was 15, and at 100 none. **The owner
     accepts this** (`decisions.md` 82).
   - **The real motor probably does keep its speed,** as the simulator has it. Waveshare's driver board has a "heartbeat" that stops a quiet
     motor, but its program counts the time and sends the stop itself (github.com/waveshareteam/ddsm_example, read 1 Jan 2027), and its
     page says that without it the motor keeps rotating. The maker's page for the motor names no such setting. `motor-quiet` on the bench settles it,
     and how hard a real wheel coasts is a guess (`coast`).
   - Data and power have a plug each on the motor, so one can come off without the other.
4. **Wi-Fi loss isn't visible here.** The Pi must stop calling `drive()` when the Mac goes quiet.
5. **It can't remember what it never saw.** The depth sensors see about 47 mm either side of the middle at the bumper's face, and
   the bumper reaches 236. On a curve, a chair leg can swing in from outside the view, and only the bumper notices: 89 of the 423
   simulated posts in its way. It also refuses gaps with less than about 30 mm to spare. `forward-depth.md`.

6. **On a very slippery floor his wheels slide before he pushes hard enough to notice** (`PUSHING`). In simulation that's a grip of about 0.2, and he
   then pushes with about 1 kg. The bumper still stops him, but his tail and sides don't.
7. **A strip of 12 to 15 mm, taken slower than 80 mm/s, counts as pushing.** It draws as much as a wall, and only the time tells them apart.

## Wiring this code expects

Pins are in `firmware/board.hpp` (proposed, nothing is wired).

- The RS485 chip's direction pin (`RSE` on Waveshare's board) to GP2. Motor IDs: robot's left 1, right 2. Set each ID with only that motor on the bus, as Waveshare asks.
- Bumper switches: normally closed contacts to ground, so a broken wire reads as a bump.
- Stop button on GP12: its second contact, normally closed to ground, so a broken wire reads as pressed. Its first contact cuts the
  relay's coil by itself, without the Pico. The charger's pin, GP13, is the other way round: low means plugged in.
- Drop sensors on the multiplexer (GP4/5, 100 kHz). Depth sensors straight on GP6/7 at 400 kHz,
  with each breakout's `LP` pad to GP8/9 so they can be given different addresses.
- Battery sensor (INA260, address 0x40) on the drop sensors' bus, ahead of the multiplexer.
- Status lights on GP22 through a 74AHCT125 level shifter, kept away from the relay's pin.
- Relay pulse on GP15: 100 Hz square wave. The pump must let go within about 50 ms of it stopping. At each arming it's first held
  high, for up to 1 s, to test the relay.
- Relay sense on GP26 (ADC0): the motors' supply after the relay's contact, through 100k over 22k. No pulls. If the wire breaks,
  he won't arm, but a run under way goes on, and stops as usual.
- The Pi can't reflash the Pico over USB unless built with `-DFLASH_OVER_USB=ON`. Use that at the
  bench, not in the robot.

## Measure on the bench, then set in `config.hpp`

`bench/` runs four of these: the relay opening, the battery reading, the motors answering and the brake.

- [ ] Braking rate (assumed 1,500 mm/s²), on the floor with his weight on the wheels: `bench/README.md`, "Braking on the floor". Time from brake frame to braking (10 ms): on the bench
- [ ] The current that the motors report, for `push_amps` and `push_time`: its scale on the bench (order 80), then `motor_ma` on a real floor while he sets
      off, turns, and crosses the worst rug and doorway. The limit goes well above all of that. Then by hand: hold his tail, and see that he stops
- [ ] The relay's hold and closing times, and the reboot after a crash: "What depends on the relay", above
- [ ] Time from relay closing to both motors answering (`arm_timeout`, 2 s)
- [ ] How fast GP26 falls after the contact opens, with the motors idle: over 7 V/s, or the timing misjudges a healthy relay.
      Under about 15, hardware fits a second bleed resistor
- [ ] That one long pulse always closes the relay, cold and at 11.2 V
- [ ] `relay_soonest`, `relay_latest` and `relay_soonest_cut`, from the measured hold
- [ ] Each drop sensor's reading on flat floor (`baseline_mm`: 40 front, 119 tail, 66 behind the wheels), then on the kinds
      of floor it will meet: thick, thin, shiny and very dark
- [ ] The caster's trail, before the tail is printed (`caster_trail`, 30.5), and the tail sensors' final place
- [ ] A dip in the 5 V of 20 ms to 1 s, driving slowly: he stops, and can be cleared within 10 s, with no `RELAY_TIMING`
- [ ] How often each drop sensor really reports (assumed every 29 ms with eight on the bus). Then set `floor_every`, or healthy sensors seem to miss
      readings
- [ ] Battery voltage in the status against a meter
- [ ] Which way up each depth sensor's grid is (`transpose`, `flip_rows`, `flip_cols`): "What each depth sensor sees", above
- [ ] From how far away the depth sensors see real chair legs: thin, dark and shiny ones. The memory can't hold what they miss
- [ ] The longest loop, driving with a full memory: over 5 ms, and the relay's pulse slows (`forward-depth.md`: about 1.6 ms expected)
- [ ] That the motor reports mode 2 at power-on, and goes quiet when the relay opens
- [ ] What a spinning motor does when its RS485 cable is pulled
- [ ] Button and charger, each with a wheel spinning: it brakes, then loses power
- [ ] The relay opening with the Pico unplugged, held in reset, and halted

## Sources

DDSM115 frames: waveshare.com/wiki/DDSM115, tested against its worked examples. Geometry: the 3D model
of 22 Dec 2026, with the tail sensors 7 mm further back (order 01). The caster's trail: its maker's drawing. ST's sensor drivers are fetched at build time at fixed versions, unmodified; only their
I2C functions are replaced (`firmware/port/`), because the originals retry for ever.
