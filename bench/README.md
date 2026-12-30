# The bench tool

A person wires up a test. Claude Code, on a Mac beside the bench, runs it, records it and judges the result against limits written down
beforehand. It never runs on the robot.

**It has only met a pretend bench.** Nothing has been bought. The bench Pico's own firmware has only run in an emulator. So the timings are proved
against a simulated robot whose true answers are known, not against a real one.

## The hand switch is what makes it safe

**The software can't guarantee that the power is off.** With a USB lead pulled or the Mac asleep, the supply keeps its last setting. Use the
switch in the supply's positive lead before touching anything. The rest makes an accident less likely:

| If this goes wrong | This cuts the power |
|---|---|
| The test fails, or somebody presses Ctrl-C | The tool, on its way out: the bench Pico's relay first, then the supply |
| The tool is killed | The bench Pico, after a second of silence. A second process, the guardian, also switches the supply off |
| The Mac sleeps or its lead is pulled | The bench Pico, after a second of silence |
| The bench Pico crashes | Its relay must open with its pin let go: that's for the wiring |
| The voltage is too high | The supply's own trip, set by hand, and the bench Pico if channel 0 or 1 reads it for 20 ms |
| The bench Pico's relay sticks closed | The supply and the hand switch. **The tool can't tell,** so try the relay with a meter now and then |

## Running it

```bash
pixi run bench list                                        # the tests, their wiring and their limits
pixi run bench run relay-open --trip 15 --fuse 2 --pretend # on the pretend bench
```

On a real one, leave out `--pretend` and name the ports: `--supply`, `--pico` and `--robot`. Add `--probe` if the debug probe is there: `relay-open` needs it. The robot's is the safety Pico's own USB, so it
vanishes whenever that Pico is held in reset. The tool expects that.

**For Claude Code:** `--trip`, `--fuse` and `--attended` are what a person at the bench has just told you. Ask each time you change to
another test. Never guess them, and never reuse an old answer. The software can't check any of the three.

1. `bench timing --ohms R --microfarads C`: a known resistor and capacitor on channel 0, with nothing powered. Timed tests are refused until
   this has passed in the last 24 hours.
2. `bench calibrate`: **put channels 0 and 1 both on the supply first,** and channel 0 back on the motors' supply after. It holds 12.0 V, then 14.4 V, and says when to read the meter. Then `bench meter 1 12.03 14.41` for each channel, 0 and 1.
   The battery test is refused until channel 1 is done.
3. `bench run TEST`.

A summary of each run goes in `results/`, which is public: commit it. The recording stays on this Mac in `raw/`, with its checksum in the summary. A
pretend run's summary goes in `raw/` too, so nobody takes it for a real one. The summary names the commit of this tool, and the
one that the safety Pico was loaded from, if the debug probe could check it.

## The profiles

They're in `core/bench.hpp`, and the Mac asks the bench Pico for them.

| Profile | Most | Set the supply's trip to | Somebody there, and a press |
|---|---|---|---|
| `safety_board`: motors unplugged | 14.6 V, 1 A | 15 V | no |
| `robot`: the safety board with its motors | 14.6 V, 3.2 A | 15 V | yes |
| `motor`: a motor alone, never with the safety board | 19.5 V, 3.2 A | 20 V | yes |
| `head` | 13.5 V, 4 A | 14 V | yes |

- **Each time the power goes on in the last three is one batch:** a spoken warning, then a new press of the button. The press is good for two
  minutes. One made before the warning ends, or a button held down, doesn't count.
- **The fuse is 2 A or less with nobody at the bench.** Even then, somebody must be at home and awake.
- **The Mac can't tell if its own sound is off.** Turn it up.

## The tests

| Test | Passes if |
|---|---|
| `relay-open`: held in reset and halted, five times each | It holds for 243 to 500 ms after the last pulse |
| `gate`: the gate of the relay's transistor, with the bench Pico making the pulse | 2.6 to 4.6 V while pulsing, 0.65 V at most with the charger's wire grounded. Then it falls to 0.65 V in 30 to 50 ms if the pulse sticks low, and 170 to 270 if it sticks high. Five times each |
| `gate-live`: the same, with the safety Pico pulsing | 2.6 to 4.6 V |
| `battery`: the safety Pico's reading at four voltages | Each is within 0.1 V |
| `motors-answer`: from the relay closing to both answering | 1.2 s at most |
| `brake`: from a brake frame to slowing, at 250 mm/s | It starts within 20 ms. The braking rate is reported, not judged |

**The braking rate is with the wheels off the ground,** so it's better than he'll manage with his weight on them. If a wheel stops within
about 20 ms, the rate is the slowest that it can have been. Don't put it in `config.hpp`.

The motor's own tests are under "A motor alone".

**`gate` needs no sensors, motors or debug probe,** so it can be the first test of a new board. It holds the safety Pico in reset throughout. The times are from the pulse's last
edge. If a real board misses one, tell hardware before changing a number: the usual cause would be a capacitor. If its voltage dips too
low, first measure the level shifter's supply, which should be 4.9 to 5.1 V.

When the relay opens, the motors' supply may take a second to fall. When a wheel brakes, its speed arrives in whole rpm every 10 ms. So both
are timed by following the slope back to where it began. Waiting for a clear drop instead would have hidden a hold that's too short.

## A motor alone

Is a 12.8 V battery enough for him, or does he need 19.2 V? One motor is clamped to the bench with its wheel clear, and **no safety board.** The bench
Pico talks to it. The limits are hardware's, from work order 31. Set the supply's trip to 20 V and calibrate channel 0 first.

| Test | Passes if, from 12.0 V up |
|---|---|
| `motor-runs` | 48 and 95 rpm are held within 5%, with no error, under 3 A, and braking never lifts it to 20 V. The person says if it's quiet enough |
| `motor-pulls`: a cord round the tyre to a luggage scale | It pulls 1.84 kg (18 N), under 3 A. The person reads the scale |
| `motor-quiet`: told nothing, then with its cable pulled out | Always, once the person has said what the wheel did |
| `motor-runs-19v`, `motor-pulls-19v` | The same, at 19.0 V |

- **If `motor-runs` and `motor-pulls` pass at 12.0 and 12.8 V, stop there:** the battery stays at 12.8 V. The two at 19 V are for if they don't. 11.0 V is
  measured but not judged.
- **Some of it only a person can say.** Such a run ends in `NOT YET` and prints its questions. Ask them, then `bench answer FILE kg_12.0=2.3 ...`, with
  an answer to every one. An answer is given once, and can't rescue a run that failed.
- **The voltages are the motor's.** The tool sets the supply 0.5 V higher, for the diode, and checks channel 0 against what it should be.
- **The bench Pico brakes it** if the Mac goes quiet for 0.3 s, if the power goes, or if it's asked for more than 100 rpm above 14.6 V. Then it stays braked until the
  Mac asks for that too. With channel 0 loose it can't tell the voltage, so 100 rpm is the most then as well.
- **It can't brake a motor whose cable is out.** At the end of `motor-quiet` the wheel only coasts. Nobody touches it until it has stopped.
- **The supply says its current six times a second,** so a shorter peak, as it starts, is missed.
- **`own_amps` is what the motor itself says,** once it's steady. The supply's current is another thing, and much smaller at low speed. The safety controller stops him
  when he pushes on something by `own_amps` (`PUSHING`), so this is where its scale comes from. **From `motor-pulls`, what an amp is worth in N is the scale's kg x 9.81 / `own_amps`.** 15 is
  what the maker's figures say, and `push_amps` in `safety-controller/core/config.hpp` was chosen on that. If it's really N, set `push_amps` to 0.4 x 15 / N. Then check it on a real floor: "Measure on the bench" in
  `safety-controller/README.md`.
- **Its braking has no weight on the wheel,** so it stays out of `config.hpp`.

## Braking on the floor

This one is with him on the floor, his full weight on his wheels, once he can drive (stage 1b). It gives `decel` in `config.hpp`, which every stopping
distance rests on. The bench's `brake` test can't.

**For each stop** he stands still, drives straight, and the Pi stops sending. The safety controller brakes by itself 200 ms later, as it would if the
Pi crashed. `src/robin/braking_run.py` does that and records it on the Pi, one stop for each call. The sums are here, in `floor.py`.

| Measured by | Good for | Weakness |
|---|---|---|
| His wheels | His speed before he brakes | If they slide, they say he stopped when he hadn't |
| The BNO085 | How he really slowed, and whether he turned | It has to be fixed on firmly |
| A film of a ruler | Checking the BNO085 | Slow to read, and no use for the short stops in reverse |

**Before a session**

1. Weigh him, and correct `mass_kg` in `config.hpp`.
2. Choose a flat stretch of floor with a metre clear ahead of him, or behind for reverse, and no stairs or steps near. Nobody in his way.
3. Make a new folder in `raw/` for the session. Call each floor by a letter. Keep what the letters mean out of this repository, because it's public.
4. Record him standing level, and again with both front wheels on a book, 3 cm or more thick: `pixi run braking FOLDER --still`. The maker doesn't say which way round the
   BNO085's axes are, and this finds out. Do it every session. It has to be flat and the right way up.

**Each stop**

1. Somebody has a hand on the stop button, and that person starts it, on the Mac: `pixi run braking FOLDER --floor A --battery full`. The recording lands in FOLDER by itself. It stops the
   program that drives him, because only one can use the safety controller's port, and starts it again afterwards. Start with a few at 100 mm/s.
2. Then ten of each at full speed, which is 250 forwards and 100 in reverse:
   - on every kind of floor he'll drive on, with clean wheels and again with dusty ones, battery nearly full
   - on one floor, with clean wheels and the battery nearly empty
   If he's lifted, held, bumped or stopped with the button in between, he won't set off again until that person says that they've looked.
3. **Film the first three forwards at full speed on each floor,** in slow motion, with a ruler on the floor beside him and the camera still and square to it. Then
   read where he is in every second frame, from well before he slows until he's still, to half a millimetre. `bench film RECORDING --fps 240 FRAME:MM FRAME:MM ...`

**The answer:** `pixi run bench stops FOLDER FOLDER ...`, one folder for each session. It lists every stop, says which don't count and why, and what's still
missing. When nothing is, it gives the rate: **the slowest stop of all, less a tenth.**

- **If one wheel grips less,** he turns, and that wheel goes further than his middle does. The rate is that wheel's.
- **If the film and the BNO085 differ by more than a tenth,** there's no answer until somebody finds out why.
- **If the answer is below what `config.hpp` has,** his top speed has to come down before he goes near an edge. That's for the owner to decide.
- **"Began late"** is how long after the 200 ms he began to slow. The stopping distances assume 10 ms. The BNO085's own delay is in it too.

**How good it is, in simulation only:** within 4% for each stop. When one wheel grips less, it's been up to 6% too kind forwards, and 10% in reverse, where the whole stop is
only 3 to 5 mm. Real vibration may be worse than the simulated sensor's, and the film is there to show it.

## How it's made

| File | What it does |
|---|---|
| `core/` | The bench Pico's decisions, in C++. It has the last word on the power |
| `firmware/`, `emulator/` | Its program, and the emulated Pico that tries it |
| `probe.py` | The debug probe on the safety Pico |
| `supply.py` | The supply. Reads back all that it can |
| `pico.py` | The link to the bench Pico |
| `rig.py` | Switching on, switching off and recording |
| `ports.py` | The robot's port, which comes and goes |
| `guardian.py` | Switches the supply off if the tool is killed |
| `experiments.py`, `analysis.py` | The tests, and how times are found in a recording |
| `motor_alone.py` | The tests of one motor by itself |
| `run.py`, `results.py` | What a test is given, and the file that it leaves |
| `floor.py`, `slowing.py` | His braking on the floor, from recordings made on the Pi, and how steady braking is found in noisy ones |
| `sabotage.py`, `noticed.json` | A way to break each rule, to prove the tests can fail. `test/sabotaging_boards.py` tries them |
| `sim/`, `simulated.py` | The pretend bench: the real `core/`, wired to the safety controller's own simulator |

**What the supply can't tell us:** the level of its over-voltage trip, and which of its two trips is on. So the tool switches both
off, then the over-voltage one on, and sees the trips' bit come on. The level is the person's word, and the bench Pico is the check on it.

## The bench Pico

**A plain Pico, not a Pico 2.** The first Pico 2s have a fault (E9) that can hold a line up, and the relay's pulse is one that's being measured. It's also the
chip that the emulator runs, so the very program that gets loaded has been tried.

`pixi run bench-firmware` builds `bench/firmware/build/bench.uf2`. Hold BOOTSEL while plugging it in, and copy that on.
`pixi run emulate-bench` runs it on an emulated Pico and checks its pins and its times.

| Pin | To | Notes |
|---|---|---|
| GP18 | The relay in the supply's positive lead, through a transistor | High closes it |
| GP12 | The safety Pico's GP12, stop button | Held low: released. Let go: pressed |
| GP10, GP11 | Its GP10 and GP11, left and right bumpers | The same |
| GP13 | Its GP13, charger | **The other way round.** Held low: plugged in |
| GP14 | Its RUN | Held low: in reset |
| GP16 | The charger's second wire, through a transistor | High: clear. Low has to stop him |
| GP17 | The relay that fakes the stop button's coil contact | High: closed, as when it's released |
| GP9 | Its GP15, the relay's pulse, **through 1k** | Listens. It drives the line only for `gate`. Not GP15 here: the first Picos borrow that one while USB starts |
| GP1, GP5 | Its GP0 and GP1, the motors' line | Listens, to the motors and from them |
| GP0, GP1, GP2 | **A motor alone, instead:** the RS485 board's data in, data out and `RSE` | GP0 and GP2 are let go in every other profile |
| GP26, GP27 | Channels 0 and 1, through 100k over 15k | 10 nF across each lower resistor |
| GP28 | Channel 2, the relay transistor's gate | Through an op-amp follower, then 10k over 10k and 10 nF |
| GP19 | The button, to ground | |
| GP20 | Charges the timing capacitor to 3.3 V, then lets go | |

- **Tie the two grounds together.**
- **GP9 makes the pulse only while it holds the safety Pico in reset,** with the power on, and only in `safety_board`, which has no motors. They change places 3 ms apart. The 1k keeps a
  mistake harmless.
- **GP10 to GP14 need 10k up to the safety Pico's 3.3 V each.** A Pico that's being reset pulls its own pins gently down, and against the safety Pico's
  equally gentle pull-ups that could look like a released button. The supply's relay is open by then in any case.
- **Each reading is the mean of four of each channel,** spread over its 100 microseconds, and stamped with the middle.
- **It cuts the power a little early:** it reads the voltage as high as resistors 1% out could make it. With the worst of them, a supply set to the very top of a
  profile may be cut off for nothing.
- **It restarts, with everything off,** if its program hangs, if a debugger halts it, or if its readings stop.

## What only a real bench can show

- **Everything electrical:** noise on the three channels, what a real relay's contact does as it opens and closes, and how the supply's own trip behaves.
- **How the supply answers over USB.** What it says is taken from other people's drivers for it, which disagree about how it reports a trip.
- **The debug probe:** it has never been tried at all.
- **The limits themselves.** They were calculated, and none has been measured.
- **The motor:** how the pretend one speeds up, brakes and pulls is a guess. Only its messages are its maker's.
- **The BNO085 on a moving robot:** which way round it is, how it shakes, and how late its readings are.

## The debug probe

It's a Raspberry Pi Debug Probe on the safety Pico's SWD pins, on the bench only. **The tool has never met one.** It needs Raspberry Pi's own OpenOCD, from the
releases of `raspberrypi/pico-sdk-tools`, on the `PATH`, with `OPENOCD_SCRIPTS` set to its `scripts` folder. The release that Homebrew has doesn't know the Pico 2.

- **`bench load --pico PORT`** builds the safety Pico's firmware from here, loads it and remembers the commit. It needs the bench Pico, which otherwise
  holds the safety Pico in reset, where the probe can't reach it. Do it with the supply's hand switch off.
- **`bench run TEST --probe`** first checks that the same firmware is still there, and writes its commit in the result. Otherwise the result says "unknown".
- **Halting it is brief:** its watchdog restarts it 50 ms later, as it should. That's long enough, because the test times the relay from the last pulse.
