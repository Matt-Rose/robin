# Head controller

An RP2350-Zero in the head. It will move the neck and eyebrows and light the eyes and mouth, as the Pi
asks. It has no say over the wheels, and the safety controller never waits for it.

- **The head's own firmware is only a design,** below: work order 06, approved on 24 Dec 2026. Orders 16 to
  19 build it.
- **The neck test is built** and has its own section at the end: work order 12.

Wiring, pins and current limits are in `HARDWARE.md`, "Head". Why it's done this way is in `decisions.md`
12 to 14. A number marked *guess* waits for the bench.

## Who does what

| The board | The Pi |
|---|---|
| Keeps every limit, whatever the Pi asks | Decides where to look, and what the face shows |
| Eases each movement from where the head is now | Sends a target angle and a top speed for each joint |
| Lets go when someone holds the head | Decides when to take hold again |
| Says which angles can be trusted | Never uses an untrusted one to overrule a stop |
| Shows one face of its own, when it can't hear the Pi | Draws every other face, light by light, or names a pattern for the board to run |

The board doesn't think up expressions, blink, follow faces or move the mouth to speech. Those are pictures and
angles sent by the Pi, so they can change without reflashing, and Robin's character stays out of this
public repository.

## The link

UART4 on the Pi, UART0 on the board, 115,200 baud 8N1. Framing and checksum are the safety controller's
(COBS, CRC-16/CCITT-FALSE), with different message types and a version of its own, so neither controller
can act on the other's messages. Numbers are little-endian. Left and right are the robot's own.

A message always carries the whole picture, never a change to it, so a lost one costs nothing. Anything
with a bad checksum, type, version or length is dropped and counted.

### Command, Pi to board: 25 a second

93 bytes, 8.4 ms on the wire, 21% of the link.

| Field | Type | Meaning |
|---|---|---|
| type, version | u8, u8 | 0x21, 1 |
| seq | u16 | Counts up. Comes back in the status |
| flags | u8 | 1 = hold the neck, 2 = find the clutch, 4 = go to rest and let go |
| ack | u8 | The `event` being acknowledged, or 0 |
| angle | i16 x3 | Nod, roll, turn: the **head's**, in 0.01 degrees. + is up, tilted left, turned left |
| speed | u16 x3 | The fastest it may go there, 0.01 degrees a second |
| brow | i8 x2 | Left, right. Degrees from level, + is up |
| show | u8 | 0 = the picture in `lights`. 1 = updating. See "What the lights show" |
| lights | u8 x72 | Red, green, blue for each light, in the chain's order |

### Status, board to Pi: 20 a second

43 bytes, 4.1 ms on the wire, 8% of the link.

| Field | Type | Meaning |
|---|---|---|
| type, version | u8, u8 | 0x22, 1 |
| seq, uptime | u16, u32 | Uptime in ms. If it falls, the board has restarted |
| state | u8 | 0 no Pi, 1 awake, 2 finding the clutch, 3 resting |
| event, causes | u8, u16 | The latest thing that needs an acknowledgement, and why. 0 = nothing |
| joint state | u8 x3 | Limp, checking, holding, moving, let go, or fault |
| angle | i16 x3 | Measured, the head's, 0.01 degrees. At most 25 ms old when sent |
| current | i16 x3 | mA |
| temperature | u8 x3 | Degrees C |
| disturbed | u8 x3 | Goes up whenever that joint may have been moved by hand. See "Trusting an angle" |
| notes | u8 | 1 = turn angle known, 2 = a target was clipped, 4 = the lights were dimmed |
| showing | u8 | What was last sent to the lights: 0 or 1 as in `show`, or 255 for the board's own face |
| supply | u16 | mV, or 0 if GP26 isn't wired |
| last command, rejected, bus errors | u16 x3 | |

## Limits it keeps

| What | Limit | If the Pi asks for more |
|---|---|---|
| Neck servos | Current-based position mode, 600 mA, PWM 360. Read back at every start, and again every second | Can't be asked |
| Range | Nod 35, roll 20, turn 120 degrees either way | Clipped, and reported |
| Speed | 80 degrees a second, 300 a second gained each second (*guess*) | Clipped |
| Lights | All channels together, 25% of full: 4,590 of 18,360 | The whole picture is dimmed evenly, and reported |
| Eyebrows | One moving at a time | The second waits for the first, about 0.2 s (*guess*) |

The lights' limit is on the total, because the reason for it is current. A few lights may be bright if the
rest are dim.

## What the lights show

Usually the picture the Pi sends. Two things have to outlast the Pi, so the board runs them itself:

- **Its own face:** eyes dark, and one dim amber light, still, in the middle of the mouth. It always means "the
  head can't hear the Pi", so the Pi must never draw it. It shows during start-up too.
- **Updating, don't switch off** (`show` = 1): one amber light sweeping from side to side along the mouth. It
  carries on when the Pi goes quiet, because the Pi is busy or restarting, and when the board's own
  watchdog restarts it. It ends when a good command asks for something else, or after 30 minutes, when the
  board's own face takes over.

The Pi asks, then waits until `showing` says 1 before it starts an update. That takes about 0.1 s. It means that
the lights were sent the pattern: they can't confirm it themselves. Order 13 must make sure that nothing
else on the Pi sends commands meanwhile, or the pattern would end early.

A new pattern is one more number, and one function from the time to 24 colours.

## Starting, stopping and trouble

**Nothing moves until the Pi asks.** At power-on the servos are limp and the board shows its own face. When
the Pi sets "hold the neck", each servo's limits are set and read back, and it takes hold exactly where it is.
The eyebrows can't say where they are, so each jumps to its first position, one after the other.

| When | What it does | How it ends |
|---|---|---|
| No good command for 500 ms | Eases to a stop and **holds**. Own face, unless it's showing an update | Commands return |
| A joint at its current limit, or 10 degrees astray, for 1 s | That joint goes limp. The others hold | The Pi acknowledges the event |
| A servo reports an error, or loses a limit | That joint goes limp | Acknowledged: the servo is restarted and checked again |
| Three readings in a row missed | Keeps telling that servo to let go. Reported as a fault | It answers, and the Pi acknowledges |
| A servo reaches 60 C (*guess*) | All ease to rest, then let go. At 70 the servo would drop the head by itself (maker) | Cooler, and acknowledged |
| The board's loop stops for 100 ms | Its watchdog restarts it | See below |
| The board goes quiet for 200 ms | Each servo stops by itself and **holds** | The board is back |

- **Holding, not limp, when the Pi goes quiet:** limp drops the head, and a program restarting on the Pi is an
  ordinary event.
- **After a restart** a servo that is still holding, with its limits right, is kept holding. Otherwise
  every crash would drop the head. The turn angle counts as unknown.
- **An acknowledgement names the event,** as the safety controller's does, so an old one can't take hold of a
  head that someone has just grabbed again.
- **A dead Mac or Wi-Fi isn't the board's concern.** The Pi must notice, and draw a face for it (order 13).
- **If the board loses its power, the lights and servos do too.** If only the board dies, the lights stay at
  the last picture, and the servos hold.

## Trusting an angle

Looking with the head camera comes before overruling a stop, so a wrong angle could send him over an edge.
`head_link.py` will give the camera's direction only when all three angles can be trusted, and otherwise
None.

**Turning** goes through a clutch that slips when the head is twisted. The angle is unknown:

- after every start, and whenever the joint has been limp;
- after any single reading above 350 mA (*guess*), except while searching, which pushes against the stops on
  purpose. The figure has to be well below what it takes to slip the clutch;
- after turning with unusually little current.

**The last sign can't be relied on.** A slipped clutch still drags the head along, and the servo then feels
much the same load as before. It only shows if the head stays behind. So the 350 mA is what matters, and
until the bench test below has passed, no turn angle may be used to overrule a stop.

**Finding the clutch,** when the Pi asks: nod and roll go level, then the servo turns at 30 degrees a second
towards +140, and then -140. The end stops are at 135. A joined clutch stalls the servo at the stops, and
a slipped one lets it run on, or clicks in on the way. **It counts as found only after stalling within 4
degrees of both stops, one after the other.** A stall anywhere else means that someone is holding the head:
let go, and tell the Pi.

A throwaway model tried this on 4,000 random slips for each of four cases:

| | Both stops | One stop only |
|---|---|---|
| Clutch drags less than the servo can push | Always found | Always found |
| The same, and someone holds the head at random | 62% found, none wrong. The rest say "held" | 93% found, none wrong |
| Clutch drags **more** than the servo can push | 31% found, none wrong. The rest say "held" | 31% found, none wrong |
| The same, and someone holds the head | 22% found, none wrong | 30% found, **3 wrong, by up to 101 degrees** |

"Wrong" is more than 5 degrees out. It takes about 16 seconds, 27 at worst. The model's friction is
invented, so the table supports the rule, not the numbers. If the bench shows the drag is well under the
servo's limit, one stop will do, in about half the time.

**Nod and roll** can be wrong too: their pushrods pop off when pulled, and the servo then reports its own angle
as if nothing had happened. They have no way back without a person. `disturbed` goes up whenever that may have
happened, at every start included, and the Pi must check again before trusting the angle. How is open. The
likeliest answer covers turning as well: move the joint a little, and see whether the camera's picture moves to
match.

## Inside the board

- **The board converts between head and servo angles,** with the formula in `HARDWARE.md`, "Nod and roll". Roll
  changes what nod needs, by up to 5 degrees, so going from servo to head it works out roll first. Its
  numbers go in `core/config.hpp`, and hardware's table is the test.

- **Neck bus at 115,200 baud,** not the factory's 57,600. Every 25 ms it sends three targets and reads three
  servos: 11 ms, or 20 at the slower rate. The rest is for one servo's temperature, limits and errors in
  turn, which wouldn't fit at 57,600. If the neck test shows an unreliable wire, stay slow and do this
  every 50 ms.
- **Servo IDs** 1 nod, 2 roll, 3 turn. They all leave the factory as 1, so a small tool sets each one's ID and
  speed, one servo at a time, before the head is built.
- **Bytes from the Pi arrive by interrupt or DMA.** The chip holds only 32, 2.8 ms' worth, and sending to the
  servos may take as long. Only the byte moving happens there. Every decision stays in the main loop.
- **`core/` decides, `firmware/` moves bytes,** as in the safety controller. `core/dynamixel.*` is there
  already.
- **New firmware goes in by hand,** over the board's own USB socket. The Pi can't do it. Logs come out there too.

## How it will be shown to work

Without hardware, in this order. Each check needs a sabotage that it catches.

1. **Messages:** Python and C++ each read what the other wrote, for random contents. Each controller refuses
   the other's messages.
2. **Rules,** in a simulator around the real `core/`, with three of the neck test's imaginary servos, a clutch
   with its stops, and rods that pop off. Everything in the tables above is a test. Limits are judged by
   what the imaginary servos and lights received, not by what the board reports.
3. **Never a wrong angle called known:** thousands of random grabs, slips, restarts and lost messages, each
   compared with the imaginary head's true angle. It must fail when only one stop is checked and the clutch
   drags hard.
4. **Plumbing,** on an emulated RP2350: both serial ports at full rate together, nothing lost.
5. **For orders 13 and 14:** the simulator speaks the real link, so the Pi's program can run on a Mac with a
   head that isn't there.

Only the bench can show:

- **The clutch test, which decides whether turn angles can ever support an overrule.** Slip the clutch by
  hand 20 times each way, slowly and sharply, with the neck holding. Every slip must have raised a reading
  above the threshold, and ordinary movement never. If one gets through, the threshold is wrong or the head
  needs its own angle sensor.
- The clutch's drag, the currents and temperatures of a real head, and the one-wire bus at 115,200.

## Open questions for hardware

1. **Can the servo turn past a slipped clutch?** Its drag has to be well below the servo's 0.2 Nm, and the
   clutch must click in at 30 degrees a second.
2. **Would a small angle sensor on the neck itself be possible?** It would replace the search, the
   threshold and the clutch test.
3. **Can a popped nod or roll rod be noticed?** Do those joints have end stops, and at what angles?
4. **Is there a rest position** where the head stays put with the servos limp? Until there is, "rest" lets go
   wherever it is.
5. **May both eyebrows move together while the neck is still?** One after the other will be seen.
6. **Can the board's USB socket and BOOT button be reached** once the head is closed?

# Neck test

Works one neck servo back and forth, to find out whether the printed joint survives. Tested against an
imaginary servo only. No hardware has been bought.

| Where | What |
|---|---|
| `core/dynamixel.*` | The servo's messages. Checked against the maker's own examples |
| `core/neck_test.*` | Every decision. No hardware code |
| `core/config.hpp` | Every number: limits, timeouts, bounds |
| `firmware/` | Pins, USB, main loop, for the RP2350-Zero. No decisions |
| `sim/` | An imaginary XL330 that keeps to the maker's rules, wrapped around the real `core/` |
| `../src/robin/neck_test.py` | The Mac's side: starts a run, stays with it, writes the record |

### Running a neck test

1. `pixi run neck-firmware`, hold BOOT while plugging the board in, then copy
   `firmware/build/neck_test.uf2` onto the drive that appears.
2. Wire **one** servo, as in `HARDWARE.md`, "Head controller pins". It must be as it left the factory: ID 1,
   57,600 baud. Power it as `HARDWARE.md` says there, so that one switch cuts the servo and the board.
3. **Centre it before screwing anything to it:** `pixi run python -m robin.neck_test /dev/cu.usbmodem… centre`.
   It moves 5 degrees each way, then goes limp at about 2048 steps, the middle of its turn. Friction may leave it a
   fraction of a degree out. If a joint is already
   built off-centre, pass `--zero`.
4. `pixi run python -m robin.neck_test /dev/cu.usbmodem… nod` (or `roll`, `turn`). Try `--times 2` first.

500 times means there and back: about 40 minutes for nod or roll and 70 for turn. **Stay with it, and
keep the switch within reach.** A finished run ends limp, so hold the head as it stops. The record goes in `head-controller/runs/`, which git
ignores. `short_by_deg` is how far from its target each movement came to rest, so that is where binding
shows, along with `peak_ma`.

Angles are the servo's own, in the record and in `--low` and `--high`. For nod and roll the head turns less: the
defaults, about 52 and 37 degrees, take it to its limits of 35 and 20. For other angles use the table in
`HARDWARE.md`, "Nod and roll".

### What it promises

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

### Known gaps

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
