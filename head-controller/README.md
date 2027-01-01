# Head controller

An RP2350-Zero in the head. It will move the neck and eyebrows and light the eyes and mouth, as the Pi
asks. It has no say over the wheels, and the safety controller never waits for it.

- **Everything it decides is built, in simulation:** the link and lights (work order 16), and the neck and eyebrows
  (work order 17). The firmware around it runs in an emulator (work order 18). Nothing has run on a real board.
- **The neck test is built** and has its own section at the end: work order 12.

Wiring, pins and current limits are in `HARDWARE.md`, "Head". Why it's done this way is in `decisions.md`
12 to 14 and 16. A number marked *guess* waits for the bench.

| Where | What |
|---|---|
| `core/link.*` | The messages below |
| `core/face.*` | The lights: signs, limits, and the board's own patterns |
| `core/neck.*` | The three servos: easing, limits, letting go |
| `core/linkage.*` | Head angles against servo angles |
| `core/brows.*` | The eyebrows, and when they may move |
| `core/board.*` | Joins them. Pure logic, called every millisecond |
| `firmware/head.cpp` | Pins, serial ports, lights' signal, main loop. No decisions |
| `emulator/` | Runs that on an emulated board, and checks what its pins do |
| `sabotage.py`, `noticed.json` | A way to break each rule, to prove the tests can fail. `test/sabotaging_boards.py` tries them |
| `sim/head.cpp`, `../test/head_sim.py` | A head that isn't there, with weight, hands and wires that lose bytes. For order 13 too |
| `../src/robin/head_link.py` | The Pi's side. `confirmed()` says whether sound or pictures may leave |

## Who does what

| The board | The Pi |
|---|---|
| Keeps every limit, whatever the Pi asks | Decides where to look, and what the face shows |
| Eases each movement from where the head is now | Sends a target angle and a top speed for each joint |
| Lets go when someone holds the head | Decides when to take hold again |
| Says which joints may have been disturbed | Never overrules a stop on an angle in doubt |
| Shows when he's listening or watching, over any picture | Sends no sound or picture until that light is confirmed |
| Shows one face of its own, when it can't hear the Pi | Draws every other face, light by light, or names a pattern for the board to run |

The board doesn't think up expressions, blink, follow faces or move the mouth to speech. Those are pictures and
angles sent by the Pi, so they can change without reflashing, and Robin's character stays out of this
public repository.

## The link

UART4 on the Pi, UART0 on the board, 115,200 baud 8N1. Framing and checksum are the safety controller's
(COBS, CRC-16/CCITT-FALSE), with different message types and a version of its own, so neither controller
can act on the other's messages. Numbers are little-endian. Left and right are the robot's own.

A message always carries the whole picture, never a change to it, so a lost one costs nothing. Anything
with a bad checksum, type, version, length or `show` is dropped and counted.

### Command, Pi to board: 25 a second

94 bytes, 8.5 ms on the wire, 21% of the link.

| Field | Type | Meaning |
|---|---|---|
| type, version | u8, u8 | 0x21, 1 |
| seq | u16 | Counts up. Comes back in the status |
| flags | u8 | 1 = hold the neck, 2 = go to rest and let go. With neither, it stays as it is: holding still, or limp |
| signs | u8 | 1 = ears open, 2 = eyes open, 4 = still from the left eye, 8 = still from the right. See "Signs" |
| ack | u8 | The `event` being acknowledged, or 0 |
| angle | i16 x3 | Nod, roll, turn: the **head's**, in 0.01 degrees. + is up, tilted left, turned left |
| speed | u16 x3 | The fastest it may go there, 0.01 degrees a second |
| brow | i8 x2 | Left, right. Degrees from level, + is up |
| show | u8 | 0 = the picture in `lights`. 1 = updating. See "What the lights show" |
| lights | u8 x72 | Red, green, blue for each light: right eye, left eye, mouth. An eye goes clockwise from the top, seen from in front of the robot. The mouth goes from his right to his left |

### Status, board to Pi: 20 a second

44 bytes, 4.2 ms on the wire, 8% of the link.

| Field | Type | Meaning |
|---|---|---|
| type, version | u8, u8 | 0x22, 1 |
| seq, uptime | u16, u32 | Uptime in ms. If it falls, the board has restarted |
| state | u8 | 0 no Pi, 1 awake, 2 resting |
| event, causes | u8, u16 | The latest thing that needs an acknowledgement, and why. 0 = nothing. `Cause` in `head_link.py` lists the bits |
| joint state | u8 x3 | Limp, checking, holding, moving, let go, or fault |
| angle | i16 x3 | Measured, the head's, 0.01 degrees. At most 25 ms old when sent |
| current | i16 x3 | mA |
| temperature | u8 x3 | Degrees C |
| disturbed | u8 x3 | Goes up whenever that joint may have been moved by hand. See "Trusting an angle" |
| notes | u8 | 1 = a target was clipped, 2 = the lights were dimmed |
| showing | u8 | What was last sent to the lights: 0 or 1 as in `show`, or 255 for the board's own face |
| signs | u8 | The signs in what was last sent to the lights, numbered as in the command |
| supply | u16 | mV, or 0 if GP26 isn't wired |
| last command, rejected, bus errors | u16 x3 | The first is the command whose picture was last sent to the lights |

**The Pi's program starts its count at a random number,** and an answer only counts if it was read after the command was
sent. Otherwise, after a restart, the board's answers to the last program could confirm a light that is dark.

## Limits it keeps

| What | Limit | If the Pi asks for more |
|---|---|---|
| Neck servos | Current-based position mode, 600 mA, PWM 360. Read back at every start, and again every second | Can't be asked |
| Range | Nod 35, roll 20, turn 120 degrees either way | Clipped, and reported |
| Speed | 80 degrees a second, 300 a second gained each second (*guess*) | Clipped |
| Lights | All channels together, 25% of full: 4,590 of 18,360 | The whole picture is dimmed evenly, and reported |
| Eyebrows | Both together only while the neck is still. Otherwise one at a time, and the neck waits for a pair to finish | The later one waits, about 0.2 s (*guess*) |

The lights' limit is on the total, because the reason for it is current. A few lights may be bright if the
rest are dim. Signs are never dimmed, nor is a ring below its
minimum: everything else is dimmed to make room for them.

## What the lights show

Usually the picture the Pi sends, with the signs on top. Two things have to outlast the Pi, so the board runs
them itself, and neither has signs:

- **Its own face:** eyes dark, and one dim amber light, still, in the middle of the mouth. It always means "the
  head can't hear the Pi", so the Pi must never draw it. It shows during start-up too.
- **Updating, don't switch off** (`show` = 1): one amber light sweeping from side to side along the mouth. It
  carries on when the Pi goes quiet, because the Pi is busy or restarting, and when the board's own
  watchdog restarts it. It ends when a good command asks for something else, or after 30 minutes, when the
  board's own face takes over. A Pi that has been away for 500 ms and asks again gets the 30 minutes afresh.

The Pi asks, then waits until `showing` says 1 before it starts an update. That takes about 0.1 s. It means that
the lights were sent the pattern: they can't confirm it themselves. Order 13 must make sure that nothing
else on the Pi sends commands meanwhile, or the pattern would end early.

A new pattern is one more number, and one function from the time to 24 colours.

### Signs: listening and watching

People must be able to see when sound or pictures leave the robot. The Pi says what is open, and **the board
enforces the sign on the Pi's picture, so no expression can hide one, or show one that isn't true:**

| Sign | While it's on | While it's off |
|---|---|---|
| Ears open: sound goes to the Mac | The mouth's two end lights are soft blue | Those two are dark |
| Eyes open: video goes to the Mac | Both rings are lit, in any colour and shape but white | Both rings are dark |
| A still goes to Claude | That eye's ring is white, at half brightness, for at least 1 second | |

- **The light comes first.** The Pi asks for a sign and sends nothing until a status says that it's showing, in answer
  to a command sent less than 300 ms ago. Counting from the command, not from reading the status, means that
  a status which waited unread proves nothing. If the sign goes, or the statuses stop, the Pi stops sending. To close, it stops sending
  first and then drops the sign. Order 13 must put that check where the sound and pictures leave, not in
  whatever asks for them.
- **The board counts the second for a still,** so the Pi can't cut it short. It's finished even under an update, or
  the board's own face, but the status then no longer claims it. With both eyes at once each ring
  is a third as bright as full, to stay inside the limit.
- **Lit eyes mean that he's watching, whatever their colour.** So an expression may use colour, shape and
  movement, and the board keeps only these rules:
  - Each ring has at least as much light in total as eight dim gold ones. Some may be off: only the lower half lit
    looks sleepy, and one bright side looks sideways. A ring with too little is brightened in its own
    colours. If that isn't enough, or it's black, its darkest lights turn dim gold.
  - **A blink may be fully dark for 200 ms,** which then takes 0.8 s of lit eyes to earn again. It starts with
    none, so eyes always open lit. The Pi animates the lids: about five pictures for a quick blink. A slow,
    sleepy one can take as long as it likes above the minimum.
  - White is only for a still. In a paler light, the weakest colour is cut to half the strongest.
- **The Pi draws the mouth's other six lights:** steady blue while listening, a warm flicker while speaking.
- **Asleep** is every light dark.
- A sign says what was sent to the lights. They can't confirm it, so a dead light isn't noticed.
- Gold is his usual colour. Blue is best kept out of the eyes, because it means listening. Both are for his
  character to follow, and the board doesn't enforce them.
- Colours are *guesses*, to be chosen by eye. Blue 60, dim gold 40 red and 28 green, white 127, each of 255.

## Starting, stopping and trouble

**Nothing moves until the Pi asks.** At power-on the servos are limp and the board shows its own face. When
the Pi sets "hold the neck", each servo's limits are set and read back, and it takes hold exactly where it is.
That takes about 2 seconds.
The eyebrows can't say where they are, so each jumps to its first position, one after the other.

**An eyebrow lets go once it's still.** Small servos often buzz while they hold, so its pulses stop 0.5 s after a move began: 0.2 s to get
there and 0.3 s to spare (*guesses*). Its own friction keeps it there, and the next move starts from where it was left. If somebody
moves one by hand nothing can feel it, so it stays wrong until its next move, or until he's called: when his ears open, both are placed
again, one after the other.

| When | What it does | How it ends |
|---|---|---|
| No good command for 500 ms | Eases to a stop and **holds**. Own face, unless it's showing an update | Commands return |
| Nod or roll at its current limit, or 10 degrees astray, for 1 s | That joint goes limp. The others hold | The Pi acknowledges the event |
| **Turn** at its current limit, or 5 degrees astray, for three readings running, about 75 ms (*guess*) | It goes limp. Once it has been still for 0.5 s it holds where it was left, and ignores targets | The Pi acknowledges the event |
| A servo reports an error, or loses a limit | That joint goes limp | Acknowledged: the servo is restarted and checked again |
| Three readings in a row missed | Keeps telling that servo to let go. Reported as a fault | It answers, and *then* the Pi acknowledges |
| A servo won't switch off when told | Keeps telling it. Reported as a fault, not as limp | It switches off, and the Pi acknowledges |
| A servo reaches 60 C (*guess*) | All ease to rest, then let go. At 70 the servo would drop the head by itself (maker) | Cooler, and acknowledged |
| The board's loop stops for 100 ms | Its watchdog restarts it | See below |
| The board goes quiet for 200 ms | Each servo stops by itself and **holds** | The board is back |

- **Holding, not limp, when the Pi goes quiet:** limp drops the head, and a program restarting on the Pi is an
  ordinary event.
- **After a restart** a servo that is still holding, with its limits right, is kept holding. Otherwise
  every crash would drop the head. It says nothing on the servos' wire for the first 10 ms, because one may still be
  answering what it asked before.
- **Turning lets go much sooner than nod and roll,** because a twist goes straight into the servo's plastic gears.
  The other two have rods that pop off first. Letting go is also cheap: turning doesn't drop the head.
  Ordinary movement shouldn't come near it. Speeding the head up takes less than 0.01 Nm (estimated
  from its weight and size), and the servo gives about 0.2 at its limit. The neck test will show what friction adds.
- **Rest** is 14 degrees of nod up with roll level, where the head's weight balances (calculated). The servos'
  own friction should then hold it. If the neck test shows that it doesn't, rest is 35 degrees down, which
  leaves the least to fall.
- **While an event waits for its acknowledgement, no joint follows the Pi.** The others hold still: someone may have
  their hands on the head.
- **"Astray" allows for catching up.** It's measured from where the servo has been told to be in the last 0.1 s, so a
  servo that follows a little late isn't astray.
- **Rest is finished once it's asked for,** even if the Pi goes quiet. It ends when the Pi asks to hold. It waits
  for the acknowledgement if someone has just moved the head, unless a servo is hot.
- **One silent servo doesn't hide trouble in the others.** It gets a turn on the wire every 0.1 s, and they keep theirs.
  When it comes back it raises a new event, so that it can't move while someone is still plugging it in.
- **A restart forgets none of this:** the event, its causes and the joints that wait for it are kept, as the
  updating light is. A power cut does forget it, and leaves everything limp.
- **An event never takes a number that the Pi is already acknowledging,** which may be left from before a restart.
- **An acknowledgement names the event,** as the safety controller's does, so an old one can't take hold of a
  head that someone has just grabbed again.
- **A dead Mac or Wi-Fi isn't the board's concern.** The Pi must notice, and draw a face for it (order 13).
- **If the board loses its power, the lights and servos do too.** If only the board dies, the lights stay at
  the last picture, and the servos hold.

## Trusting an angle

Looking with the head camera comes before overruling a stop, so a wrong angle could send him over an edge.
`head_link.py`'s `direction` gives where the camera points only when all three angles can be trusted, and otherwise
None. For nod and roll that means that something has called `checked()` since the last disturbance.

- **Turning can always be trusted.** The joint is rigid, and the servo knows its own angle within one turn from
  the moment it has power. The end stops keep the head well inside that turn.
- **Nod and roll can't, after a disturbance.** Their pushrods pop off when pulled, and the servo then reports
  its own angle as if nothing had happened. That can't be noticed reliably, and only a person can put it right.
  `disturbed` goes up whenever it may have happened: at every start, and whenever the joint has been limp or
  at its current limit. A sharp enough pull could still be missed.

**So until nod and roll can be checked, no overrule may rest on the head camera** (`decisions.md` 14). That
matters only from stage 1b. Two ways to check: a small accelerometer in the head, which hardware has left two
pins for (GP8 and GP9), or moving the joint a little to see whether the camera's picture moves to match.

## Inside the board

- **The board converts between head and servo angles,** with the formula in `HARDWARE.md`, "Nod and roll". Roll
  changes what nod needs, by up to 5 degrees, so going from servo to head it works out roll first. Its
  numbers go in `core/config.hpp`, and hardware's table is the test.

- **Neck bus at 115,200 baud,** not the factory's 57,600. Every 25 ms it sends three targets and reads three
  servos: 11 ms, or 20 at the slower rate. The rest is for one servo's temperature, limits and errors in
  turn, which wouldn't fit at 57,600. If the neck test shows an unreliable wire, stay slow and do this
  every 50 ms.
- **Servo IDs** 1 nod, 2 roll, 3 turn. They all leave the factory as 1, so "Numbering the servos", below, sets each
  one's ID and speed, one servo at a time, before the head is built.
- **Bytes from the Pi arrive by interrupt or DMA.** The chip holds only 32, 2.8 ms' worth, and sending to the
  servos may take as long. Only the byte moving happens there. Every decision stays in the main loop.
- **`core/` decides, `firmware/` moves bytes,** as in the safety controller. `core/dynamixel.*` is there
  already.
- **New firmware goes in by hand,** over the board's own USB socket, with the head's shell off. The Pi can't do
  it. Logs come out there too.

## How it will be shown to work

Without hardware, in this order. Each check needs a sabotage that it catches.

1. **Messages:** Python and C++ each read what the other wrote, for random contents. Each controller refuses
   the other's messages.
2. **Rules,** in a simulator around the real `core/`, with three of the neck test's imaginary servos, end stops for
   turning, and rods that pop off. Everything in the tables above is a test. Limits are judged by
   what the imaginary servos and lights received, not by what the board reports.
3. **Thousands of random grabs, twists, restarts and lost messages:** the turn angle is always the imaginary
   head's own, turning never resists a twist for longer than the rule allows, and ordinary movement never
   sets the rule off. No picture the Pi can send hides or fakes a sign.
4. **Plumbing,** on an emulated board: both serial ports at full rate together, nothing lost. The emulator only
   understands the older RP2040, so the program is built for that there. "The firmware", below, says what that leaves out.
5. **For orders 13 and 14:** the simulator speaks the real link, so the Pi's program can run on a Mac with a
   head that isn't there.

Only the bench can show:

- What turning feels like to the servo in ordinary movement, and what its gears take from outside. The neck test
  measures both, and the 75 ms rests on them.
- Whether the head stays put at rest, the currents and temperatures of a real head, and the one-wire bus at
  115,200 with three servos on the full-length lead.

## Settled with hardware

The answers are in order 17's Notes and `HARDWARE.md`, and built into the design above. Two to remember:

- **Which way a ring counts isn't known until one is bought.** It's a setting for each eye (`FaceCfg`, `RingCfg`),
  and the board does the turning round, so the Pi's pictures don't change.
- **BOOT is hard to reach,** so the firmware must go into its update mode on request over USB (order 18).

## The firmware

`pixi run head-firmware` builds `firmware/build/head.uf2`. `pixi run emulate-head` runs the same `head.cpp` and `core/`
in an emulator, with a Pi, three servos, a Mac and the lights around it, and takes about 10 seconds. With `--sabotage`
it breaks the wiring in 20 ways, and each must be caught.

**To put new firmware in,** plug the board's own USB socket into a Mac, then either:

- `stty -f /dev/cu.usbmodem… 1200`. A drive called RP2350 appears: copy `head.uf2` onto it. Or
- hold BOOT while plugging it in, if that doesn't work. The first time, it's the only way.

The servos hold through this, and the new program takes over from the old without letting go. Once a second the same USB port says how long the board has been up, whether it had crashed,
how many bytes it has lost, and its slowest loop.

**Only a real board can show:**

- Anything special to the RP2350, its own pins and clocks included.
- The electrical side: the one-wire bus letting go in time, the level shifter, noise.
- That the lights and eyebrows like the signals they get. The emulator only measures them.
- Whether an eyebrow stays where it was left while the head nods and turns, and whether it twitches as its pulses start or stop.
- Interrupts under real load. The chip gathers a few bytes before each one, and the emulator doesn't.
- `HEAD_SUPPLY_WIRED` in `head.cpp` is 0 until the resistors on GP26 are fitted, so the status says 0 V.

# Neck test

Works one neck servo back and forth, to find out whether the printed joint survives. Tested against an
imaginary servo only. No hardware has been bought.

| Where | What |
|---|---|
| `core/dynamixel.*` | The servo's messages. Checked against the maker's own examples |
| `core/neck_test.*` | Every decision. No hardware code |
| `core/number.*` | Gives a servo its ID and speed. Part of the same program |
| `core/config.hpp` | Every number: limits, timeouts, bounds |
| `firmware/` | Pins, USB, main loop, for the RP2350-Zero. No decisions |
| `sim/` | An imaginary XL330 that keeps to the maker's rules, wrapped around the real `core/` |
| `../src/robin/neck_test.py` | The Mac's side: starts a run, stays with it, writes the record |
| `../src/robin/neck_number.py` | The Mac's side of the numbering |

### Running a neck test

1. `pixi run neck-firmware`, hold BOOT while plugging the board in, then copy
   `firmware/build/neck_test.uf2` onto the drive that appears.
2. Wire **one** servo, as in `HARDWARE.md`, "Head controller pins". A new one is ID 1. If it has been
   numbered, add `--servo 2` or whatever it is. Either speed will do. Power it as `HARDWARE.md` says there, so that one switch cuts the servo and the board.
3. **Centre it before screwing anything to it:** `pixi run python -m robin.neck_test /dev/cu.usbmodem… centre`.
   It moves 5 degrees each way, then goes limp at about 2048 steps, the middle of its turn. Friction may leave it a
   fraction of a degree out. If a joint is already
   built off-centre, pass `--zero`.
4. `pixi run python -m robin.neck_test /dev/cu.usbmodem… nod` (or `roll`, `turn`). Try `--times 2` first.

5. **For turn, also try the gears** (order 12's Notes). Limp: twist the head by hand 20 times each way, pulling 45 mm
   from the middle with a luggage scale, up to 10 N, and note the pull at which it starts to turn. Running: grab
   it a few times, and the run should end as `held` or `astray`. It passes with no clicks or skipped teeth,
   and a head that still comes back straight.

The joint carries 350 g, to match the drawn head. 500 times means there and back: about 40 minutes for nod or roll and 70 for turn. **Stay with it, and
keep the switch within reach.** A finished run ends limp, so hold the head as it stops. The record goes in `head-controller/runs/`, which git
ignores. `short_by_deg` is how far from its target each movement came to rest, so that is where binding
shows, along with `peak_ma`.

Angles are the servo's own, in the record and in `--low` and `--high`. For nod and roll the head turns less: the
defaults, about 52 and 37 degrees, take it to its limits of 35 and 20. For other angles use the table in
`HARDWARE.md`, "Nod and roll".

### Numbering the servos

Before the head is built, on the same board and wiring, with **one servo connected at a time**:

    pixi run python -m robin.neck_number /dev/cu.usbmodem… nod      (then roll, then turn)

It takes about 6 seconds, and the servo stays limp. It finds the servo whatever its number and at either speed, makes it
1, 2 or 3 at 115,200 baud, finds it again and says so. Label each one. Running it twice does no harm, and if the
power goes halfway, run it again. It refuses if more than one answers. Two that
share a number answer together, so it can only tell by their garbling each other. Connect just one all the same.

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
