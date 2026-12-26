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
| `battery`: the safety Pico's reading at four voltages | Each is within 0.1 V |
| `motors-answer`: from the relay closing to both answering | 1.2 s at most |
| `brake`: from a brake frame to slowing, at 250 mm/s | It starts within 20 ms. The braking rate is reported, not judged |

**The braking rate is with the wheels off the ground,** so it's better than he'll manage with his weight on them. If a wheel stops within
about 20 ms, the rate is the slowest that it can have been. Don't put it in `config.hpp`.

When the relay opens, the motors' supply may take a second to fall. When a wheel brakes, its speed arrives in whole rpm every 10 ms. So both
are timed by following the slope back to where it began. Waiting for a clear drop instead would have hidden a hold that's too short.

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
| GP9 | Its GP15, the relay's pulse | Listens. Not GP15 here: the first Picos borrow that one while USB starts |
| GP1, GP5 | Its GP0 and GP1, the motors' line | Listens, to the motors and from them |
| GP26, GP27 | Channels 0 and 1, through 100k over 15k | 10 nF across each lower resistor |
| GP28 | Channel 2, the relay transistor's gate | Through an op-amp follower, then 10k over 10k and 10 nF |
| GP19 | The button, to ground | |
| GP20 | Charges the timing capacitor to 3.3 V, then lets go | |

- **Tie the two grounds together.**
- **GP10 to GP14 need 10k up to the safety Pico's 3.3 V each.** A Pico that's being reset pulls its own pins gently down, and against the safety Pico's
  equally gentle pull-ups that could look like a released button. The supply's relay is open by then in any case.
- **Each reading is the mean of four of each channel,** spread over its 100 microseconds, and stamped with the middle.
- **It cuts the power a little early:** it reads the voltage as high as resistors 1% out could make it. With the worst of them, a supply set to the very top of a
  profile may be cut off for nothing.
- **It restarts, with everything off,** if its program hangs, if a debugger halts it, or if its readings stop.

## The debug probe

It's a Raspberry Pi Debug Probe on the safety Pico's SWD pins, on the bench only. **The tool has never met one.** It needs Raspberry Pi's own OpenOCD, from the
releases of `raspberrypi/pico-sdk-tools`, on the `PATH`, with `OPENOCD_SCRIPTS` set to its `scripts` folder. The release that Homebrew has doesn't know the Pico 2.

- **`bench load --pico PORT`** builds the safety Pico's firmware from here, loads it and remembers the commit. It needs the bench Pico, which otherwise
  holds the safety Pico in reset, where the probe can't reach it. Do it with the supply's hand switch off.
- **`bench run TEST --probe`** first checks that the same firmware is still there, and writes its commit in the result. Otherwise the result says "unknown".
- **Halting it is brief:** its watchdog restarts it 50 ms later, as it should. That's long enough, because the test times the relay from the last pulse.
