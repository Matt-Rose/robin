# The bench tool

A person wires up a test. Claude Code, on a Mac beside the bench, runs it, records it and judges the result against limits written down
beforehand. It never runs on the robot.

**It has only met a pretend bench.** Nothing has been bought, and the bench Pico's own firmware is order 30. So its timings are proved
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

On a real one, leave out `--pretend` and name the ports: `--supply`, `--pico` and `--robot`. The robot's is the safety Pico's own USB, so it
vanishes whenever that Pico is held in reset. The tool expects that.

**For Claude Code:** `--trip`, `--fuse` and `--attended` are what a person at the bench has just told you. Ask each time you change to
another test. Never guess them, and never reuse an old answer. The software can't check any of the three.

1. `bench timing --ohms R --microfarads C`: a known resistor and capacitor on channel 0, with nothing powered. Timed tests are refused until
   this has passed in the last 24 hours.
2. `bench calibrate`: **put channels 0 and 1 both on the supply first,** and channel 0 back on the motors' supply after. It holds 12.0 V, then 14.4 V, and says when to read the meter. Then `bench meter 1 12.03 14.41` for each channel, 0 and 1.
   The battery test is refused until channel 1 is done.
3. `bench run TEST`.

A summary of each run goes in `results/`, which is public: commit it. The recording stays on this Mac in `raw/`, with its checksum in the summary. A
pretend run's summary goes in `raw/` too, so nobody takes it for a real one. The summary names the commit of this repository, not what's loaded
on the safety Pico: loading it from the tool is part of order 30.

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
| `supply.py` | The supply. Reads back all that it can |
| `pico.py` | The link to the bench Pico |
| `rig.py` | Switching on, switching off and recording |
| `ports.py` | The robot's port, which comes and goes |
| `guardian.py` | Switches the supply off if the tool is killed |
| `experiments.py`, `analysis.py` | The tests, and how times are found in a recording |
| `sim/`, `simulated.py` | The pretend bench: the real `core/`, wired to the safety controller's own simulator |

**What the supply can't tell us:** the level of its over-voltage trip, and which of its two trips is on. So the tool switches both
off, then the over-voltage one on, and sees the trips' bit come on. The level is the person's word, and the bench Pico is the check on it.

## The bench Pico's wiring

For order 30, from `work-orders/11-bench-tool.md`. The pins aren't chosen yet.

- **Outputs to the safety Pico,** open-drain and never driven high: GP12 (held low means released), GP10, GP11, GP13 and RUN. Two more switch a
  transistor, for the charger's second wire, and a relay, for the stop button's coil contact. Let go, each one stops him.
- **A relay in the supply's positive lead,** open unless its pin is driven.
- **Channels 0 and 1** through 100k over 15k. **Channel 2,** the relay transistor's gate, through an op-amp follower and then 10k over 10k. Each has
  10 nF across the lower resistor.
- **The button,** and an output that charges the timing capacitor to 3.3 V.
- **Edges** on GP15 and both sides of the motors' line.
