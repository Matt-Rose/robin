# Head controller

So far only the **neck test** (work order 12): it works one neck servo back and forth, to find out whether
the printed joint survives. The head's own firmware is work order 06, and should reuse `core/dynamixel.*`.
Tested against an imaginary servo only. No hardware has been bought.

| Where | What |
|---|---|
| `core/dynamixel.*` | The servo's messages. Checked against the maker's own examples |
| `core/neck_test.*` | Every decision. No hardware code |
| `core/config.hpp` | Every number: limits, timeouts, bounds |
| `firmware/` | Pins, USB, main loop, for the RP2350-Zero. No decisions |
| `sim/` | An imaginary XL330 that keeps to the maker's rules, wrapped around the real `core/` |
| `../src/robin/neck_test.py` | The Mac's side: starts a run, stays with it, writes the record |

## Running a neck test

1. `pixi run neck-firmware`, hold BOOT while plugging the board in, then copy
   `firmware/build/neck_test.uf2` onto the drive that appears.
2. Wire **one** servo, as in `HARDWARE.md`, "Head controller pins". It must be as it left the factory: ID 1,
   57,600 baud. Fit its horn so that the joint is centred at 2048 steps, the middle of its turn, or pass
   `--zero`.
3. `pixi run python -m robin.neck_test /dev/cu.usbmodem… nod` (or `roll`, `turn`). Try `--times 2` first.

500 times means there and back: about 40 minutes for nod or roll and 70 for turn. **Stay with it, and
keep a switch in the servo's supply within reach.** The record goes in `head-controller/runs/`, which git
ignores. `short_by_deg` is how far from its target each movement came to rest, so that is where binding
shows, along with `peak_ma`.

Angles are the servo's own. For nod and roll that isn't the head's angle until hardware supplies the
curves for the rod and arm.

## What it promises

- **No torque until the servo has confirmed every limit:** current-based position mode, 600 mA, PWM 360.
  Read back before switching on and again after. Changing the mode resets the PWM limit, so the
  order matters.
- **The first movement starts from where the servo is,** at half the run's speed or slower, however far
  it has to go.
- **It goes limp,** and the servo confirms it, on any of these:

| `why` | What happened |
|---|---|
| `held` | At the current limit (540 mA or more) for 1 second |
| `astray` | More than 10° from where it should be for 1 second |
| `servo_error`, `servo_refused` | The servo reported a fault, or turned down a request |
| `asked` | Ctrl-C |
| `host_silent` | Nothing from the Mac for half a second: a crash, sleep, or a pulled USB lead if the board has other power |
| `lost_contact` | Three requests, or three readings, in a row with no good answer |
| `finished` | All done, and back in the middle |

- **A movement isn't over until it arrives.** Otherwise a jammed joint would be let off by the next
  movement each time, and the test would grind on to "finished".
- **Nothing restarts by itself.** Only a person running the program again does that.

## Known gaps

1. **If the board dies, the servo holds; it doesn't go limp.** Its own watchdog stops it after 0.2 s, but
   leaves the torque on. **Pulling the USB lead does this too, if USB is the board's only supply,** so feed
   the board from the servo's 5 V as well (`HARDWARE.md`: through the Schottky diode). The board lets go of
   the servo as soon as it restarts. Whenever contact is lost, the program says to cut the servo's power.
   Hence the switch.
2. **Limp means that whatever it's holding up drops.** That goes for a finished run too.
3. **The one-wire connection has never been tried.** Failed and garbled requests are counted in every
   record, and `heard_self` says whether the board could hear its own words: 0 points at the wiring.
4. **The firmware has only been compiled.** The simulator can't see pins, the serial port or USB
   (`LESSONS.md`).
5. **How the imaginary servo moves is a guess,** so its currents and errors say nothing about a real one.
   The 540 mA threshold in particular needs checking: this servo measures current at its supply.
