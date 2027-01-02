# Hardware interface

What the robot's hardware provides, and what it expects from the software. The hardware side keeps
this file current. Software reads it before writing anything that touches a pin.

**Numbers the code uses live in the code's config, once** (`decisions.md` 10): for the safety
controller, `safety-controller/core/config.hpp`. This file covers wiring, electrical behaviour and
where a number came from. If it quotes a config value and they differ, config wins.

**Nothing here has been built or measured.** Each fact says how it's known:

- **maker**: from a datasheet or drawing
- **model**: from the 3D model, in `hardware/`
- **calculated**: by arithmetic or circuit simulation
- **designed**: hardware's own choice, drawn and checked on paper
- **guess**, or **judgement**: an estimate to be replaced

When a bench test replaces a figure, change it here to **measured**, with the date.

| To find | Look under |
|---|---|
| Which fuse, switch or board feeds what | "How he's wired" |
| The Pico 2, the motors' relay, and the battery | "Safety controller" |
| The Pi, its ports, the lidar and the gyro | "Pi 5 header" |
| Microphones, speaker and eyes | "Sound and cameras" |
| Neck, eyebrows and lights | "Head" |
| Sizes and weight | "Body" |
| What a test may break, by name | "What can fail, and what fails together" |
| The rig that the bench tests use | "The bench rig" |

## How he's wired

Names such as F3 and K1 are the same here, on the circuit boards and in the lists of parts. (designed)

```mermaid
flowchart LR
  battery[Battery, 12.8 V] --> F0[F0, 10 A] --> sensor[INA260, battery sensor] --> joint((joint))
  charger[Charging socket] --> joint
  joint --> S2[S2, on/off switch]
  S2 --> F3[F3, 7.5 A] --> K1[K1, motor relay] --> motors[Two motors]
  S2 --> cutoff[Low-battery cut-off, 11.2 V]
  cutoff --> F1[F1, 5 A] --> pdboard[52Pi board] --> pi[Pi 5]
  cutoff --> F2[F2, 5 A] --> ubec[5 V supply]
  ubec --> safety[Safety board: Pico 2, sensors, lights on his back]
  ubec --> head[Head: neck, eyebrows, lights]
  pi -- USB --> safety
  pi -- serial --> head
```

- **The relay's coil has its own way to the battery:** after F3, through F5 (1.1 A, and it mends itself), then the stop button, to
  the relay. Q1 on the safety board, which the Pico's pulse turns on, closes that path to ground. So the button opens the relay by itself.
- **The charging socket joins before the switch,** so he charges while he's off, and plugging in or out never
  interrupts the Pi or the head.
- **The Pico has two supplies,** the 5 V one and the Pi's USB. The relay's driver has only the 5 V one.
- **Stage 1a has no battery, relay, motors or safety board.** The charger feeds S2 through the charging socket, and
  S2 feeds F1 and F2.

## Safety controller (Pico 2)

Pins are in `safety-controller/firmware/board.hpp`.

| Signal | Behaviour |
|---|---|
| GP15, relay pulse | 100 Hz into a level shifter at 5 V, then a capacitor-and-diode pump that turns on the relay's transistor, Q1 |
| GP26 (ADC0), relay sense | The motor supply after the relay's contact, through 100k over 22k: pin voltage = supply × 0.180. Analogue, no internal pulls |
| GP12, stop button | Second contact, normally closed to ground. High = pressed, or a broken wire. On a bare board, link it to ground |
| GP13, charger | Low = plugged in, through 2.2k. A second, separate wire lets the plug hold the relay open without the Pico |
| GP16, GP17 | Kept free, for a charging dock that isn't designed. No plug: the wires would go to the Pico's socket |
| GP19 | Kept free, for a tail switch. **Don't read it until one is fitted:** the wire is open, which would read as a bump |
| RUN | A reset button that can be reached without tools |
| BOOTSEL | Under a cover, on purpose (`decisions.md` 7) |

### His two circuit boards

They're in `hardware/boards/`. Neither has been ordered or built. They're made by mail order, once the bench has settled their last values. The
copper in the maker's files was traced and compared with the circuit, pin by pin.

- **The safety board,** 55 x 84 mm, holds the Pico in sockets, the relay's driver, the multiplexer, the motors' link, and a
  plug for each sensor lead.
- **The power board,** 56 x 40 mm, holds the low-battery cut-off, the clamps and the bleed resistor R10. It sits by the relay,
  so that what a braking wheel sends back doesn't flow through the Pico's ground. The "on" lamp goes out when the cut-off
  opens. (designed)
- **The motors' link is a THVD1400 on the safety board.** GP0 sends, GP1 hears, and GP2 is high to talk. (designed)
  - **The left motor is ID 1 and the right one is ID 2.** Set each with only that motor on the link, and label it.
  - **Both share this one link:** one chip and three pins. A fault in any of them leaves neither wheel able to brake. The Pico then hears
    nothing, and opens the relay: with the 0.1 s that it waits, 0.36 to 0.56 s later. (calculated)
  - **Each motor has its own plug, with 47 ohms in each of its two data wires.** So a lead that's shorted or pulled out takes one wheel and not
    both: the other motor still gets and sends about 0.8 V or more, and 0.2 V is enough. A lead that touches the motors' 12 V isn't covered. (calculated)
  - A 10k resistor holds GP2 low, so while the Pico restarts the link is quiet and listening. Another holds GP1 high
    while he talks.
  - The bench uses Waveshare's RS485 board instead. It's the same for the code, but a motor test passed there has to be
    repeated once with this chip.
  - **Tie each motor's data lead down at both ends,** to the frame tube beside its plug, with a little slack between the tie and the
    plug. Then a tug never reaches the plug, which is apart from the power's. If one comes off just before an edge, nothing can brake that wheel (`decisions.md` 82).
    Keep the ties out of the drop sensors' view and clear of the wheels. (designed)
- **If a tail switch is ever needed,** because the stop for pushing isn't enough on a real floor, it goes on the sixth pin of the
  tail's plug, which is GP19. It would work as the bumper's do: normally closed to ground, with the Pico's own pull-up, and
  two switches in series if there are two. Nothing is bought. (designed)

**What's on each plug,** from pin 1. Seen from the back of each board, every pin has its name beside it. (designed)

| On the safety board | Plug | Pins |
|---|---|---|
| J1, lights on his back | PH, 3-way | 5 V, data, ground |
| J2, tail | PH, 6-way | GP12 from the stop button's second contact, ground, charging socket's pin 2, its pin 3, ground, GP19 |
| J3, battery sensor | PH, 4-way | 3.3 V, ground, SCL, SDA |
| J4, left motor | PH, 3-way | A, B, ground |
| J13, right motor | PH, 3-way, standing up | A, B, ground |
| J5, 5 V in | XH, 3-way | 5 V, ground, ground |
| J6, relay and stop button | XH, 6-way | 12 V after F3, to the stop button, back from it, K1's pin 86, its pin 85, its pin 87 |
| J7 looks up, J8 looks down | PH, 5-way | 3.3 V, ground, SDA, SCL, LP |
| J9, bumper | PH, 4-way | GP10, GP11, ground, ground. The left switch goes to 1 and 3, the right one to 2 and 4 |

| On the power board | Plug | Pins |
|---|---|---|
| J11 | screws, 1.5 mm2 stranded at most | to F1, to F2, in from S2, ground, motors' supply (K1's pin 87) |
| J12, two lamps | XH, 3-way | "on", "motors live", ground |

- **Plugs of one size fit in each other's sockets.** Nothing breaks if they're mixed up, and he won't drive, with one exception: J7 and J8
  swapped look right and aren't. `pixi run wired` finds that. The two motors' plugs can be swapped freely: each motor knows its own number.
- **A motor's lead in the lights' socket** gets 5 V on A and the lights' data on B. An RS485 chip has to bear -7 to 12 V by its standard, so it should do no harm, but the motor's maker
  doesn't say which chip it has. Try that motor again before trusting it. He won't drive meanwhile, and its power stays off. (looked up)
- **Never join the bumper's two ground wires at the bumper.** They're separate pins so that its plug does no harm in J3's socket. Joined, they'd
  short the sensors' 3.3 V there while both switches are closed, which is how they rest. U3 then limits its own current and gets hot, as the 1117s do. (designed)
- **Two pins can go a little over 3.3 V if a part fails:** GP26 if R9 breaks (through 100k), and GP13 if its wire touches the charger's positive (through 2.2k,
  and a diode takes it). Accepted: the current is too small to do harm. (calculated)

### The motor relay

**How soon it opens, after the last pulse:**

- **0.35 s, once trimmed on the bench.** With supply, temperature and ageing: 0.26 to 0.46 s. Of that, the pump takes 30 to
  48 ms to turn Q1 fully off, and a capacitor, C3, holds the relay for the rest. (calculated; the relay's own drop-out voltage is a guess)
- **It must hold for at least 0.243 s,** so that the brake can finish after a crash (order 04). A least of 0.3 s with a most
  under 0.46 can't be had by trimming: the spread is a ratio, about 1 to 1.8, so 0.3 at the bottom means about 0.53 at the top.
- **The hold is at its longest from 0.5 s after the relay closes.** A stop sooner than that gets a shorter one. (calculated)
- **If GP15 or the level shifter sticks high,** the pump takes 0.17 to 0.27 s to let go, not 48 ms. (calculated)

**When something else opens it:**

- **The stop button or the charger:** it still holds, for 0.24 to 0.39 s from the cut. C3 feeds the coil directly, so only the
  pump's 30 to 48 ms is skipped. (calculated)
- **A dip of the 5 V:** its driver loses its supply and lets go. From that moment the relay has to hold for at least 0.2 s, so
  that the brake can finish (order 67), and the 0.24 s above is enough. (calculated)

**One rising edge on GP15 is enough to close it.** It then lets go by itself, usually within 0.6 s and at worst about 0.75 s. It
can be as short as 0.1 s, because the hold hasn't built up. (calculated)

- One edge keeps Q1 fully on for 79 ms, or 34 ms at worst: cold, parts at the wrong end of their tolerance, 4.4 V at
  the level shifter. (calculated)
- Relays of this type close in about 7 ms, and the slowest listed in 20. (makers, for similar relays: ours publishes neither)
- They need 7.8 V at most at room temperature, and about 9.7 V with a coil at 85 C. Cold makes it easier. Even at the
  11.2 V cut-off the coil gets about 11 V. (makers; calculated)

**After the contact opens,** the motors' own capacitors keep GP26 up for a while. Look for it falling away from the battery's
voltage, not for zero.

- **R10, a 1k bleed resistor across the motors' supply,** makes it fall even if the motors draw nothing. With the lamp it gives over
  7 V/s for up to about 2,000 uF in the motors: 34 V/s at 470 uF, 16 at 1,000. (calculated)
- What the motors hold isn't published. If the bench shows less than about 15 V/s, a second 1k goes in parallel, and the power board has a place for it.

### What the motors say about pushing

The stop for pushing uses this (`push_amps` and `push_time` in `config.hpp`, `decisions.md` 60).

- **Every answer to a speed command carries the motor's current:** bytes 2 and 3, signed, high byte first, where 32767
  is 8 A. (maker, read 30 Dec 2026)
- **1 A is about 15 N at the wheel's rim,** from the maker's 0.75 Nm per amp and a 50 mm radius. By its rated figures
  it's 13 to 15. (calculated)
- **What to expect, for each motor.** (calculated, from guesses about the floor)

| | Current |
|---|---|
| Steady on carpet | 0.2 A |
| Setting off at 500 mm/s2, on top of that | 0.1 A |
| Slowing down at 1500 mm/s2 | 0.3 A the other way |
| Up a hard 15 mm edge from standing | 0.7 to 0.8 A |
| Pushing until the wheels slip: slippery floor, ordinary, grippy (0.4, 0.6 and 0.8 of the weight on them) | 0.5, 0.8, 1.1 A |

- **So a limit over about 0.5 A may never trip on a slippery floor,** because the wheels slip first. And a rug's edge draws as
  much as a wall does, so only time tells those two apart.
- **The motor's own stall protection is no help here:** it acts after 5 s, and only if the wheel stands still. (maker)

### Supply

**As the battery runs down:**

- At 12.5 V he stops driving, and at 12.0 V he shuts the Pi down, once he has stood still for 10 s (order 51). At about 11.2 V the cut-off
  takes away the Pi's supply and the 5 V, and latches off. (calculated)
- **At rest, this kind of battery reads about** 12.8 V at a tenth, 13.0 at a fifth, 13.2 at a half and 13.3 or more when full.
  (typical curves; measure his)
- **The Pico keeps its power while the Pi restarts, and after it has shut down,** from the 5 V supply, which has a fuse of its own.
  Only the switch and the cut-off take it away. (designed)

**To wake him after his goodbye or the cut-off:** plug in the charger, then switch him off for a second or two, and on. The charger alone
doesn't restart the Pi. A quicker flick may leave him off; then do it again. While he's off, the switch's spare contact empties the cut-off
through a 100 ohm resistor, which is what lets it start again so soon. (calculated)

**Charging:**

- Plugging in the charger stops the motors, but not the Pi or the head.
- **The charger holds 14.2 V at its own end in its lithium mode, and never more.** It then drops to 13.5 V. (maker) The sensor sees
  less, by what the lead and plug lose: about 0.05 V at 1 A. (calculated) So look for "full" at 14.0 V, not 14.2.

**The battery sensor (INA260):**

- IN+ goes to F0, on the battery's side, and IN- to the joint with the charging socket. So current out of the battery reads
  positive, and `battery_out` is 1. (designed; check the sign the first time it's powered)
- **The charger's current passes through it the other way, and reads negative.** While he's on and charging, it shows what
  goes into the battery after his own use is taken off.
- It has no power while he's switched off, so a charge then isn't counted.

## Pi 5 header

Checked against the Pi 5's pin functions. All signals are 3.3 V. (designed)

| Device | Port | GPIO |
|---|---|---|
| Lidar, RPLIDAR C1 | UART2, 460800 baud | 4 to its RX, 5 from its TX |
| Head controller | UART4 | 12 to its RX, 13 from its TX |
| Gyro, BNO085, serial mode | UART3 receive, 115200 baud | 9 |
| Gyro, I2C mode, address 0x4A | I2C1 | 2 and 3 |
| Gyro mode, reset, interrupt | | 17, 27, 22 |
| Console, spare | UART0 | 14 and 15 |
| Spare | I2C3 | 6 and 7 |

- Overlays: `uart2-pi5`, `uart3-pi5`, `uart4-pi5`.
- **What feeds them:** the lidar takes 5 V from the header's pins 2 and 6, 0.8 A as it starts and 0.23 A after that (maker). The gyro takes 3.3 V from
  pins 1 and 9. So both come from the Pi's supply, and not from the one that the head and the safety board share. (designed)
- **Gyro: use its serial mode.** Mapping needs his heading, which it then sends by itself, and this chip's I2C timing is awkward
  for a Pi. Serial gives angles and acceleration, but no turn rates.
  - One data wire serves both modes, joined to GPIO 2 and 9. GPIO17 high selects serial, and low selects I2C; then pulse reset
    low. Keep I2C1 off in serial mode, because the gyro drives the line.
  - It sits 41 mm behind the line between the driving wheels, in the middle, 123 mm up. (model)
- **Lidar:** stop its motor when the robot is parked.
  - It sweeps 186 mm above the floor, and its middle is 92 mm behind the line between the driving wheels. (maker's drawing, and model)
  - **His own three struts hide 23 degrees of the circle,** at 72 to 120 mm from its middle. Throw these away: 56 to 64 degrees to
    his left, 53 to 64 to his right, and 177 to 183, straight behind. Add a degree or two each side. Nothing else of his is in
    its way. (model)
- **USB:** the safety controller and the microphone board on the USB 2 ports, and one camera on each USB 3 port. That's all four. If his
  Wi-Fi is too weak inside the carbon frame, the Ethernet socket is free for a small Wi-Fi bridge. It isn't designed in: order
  64's tool says whether it's needed.
  - **Load:** about 1.3 A at worst with everything playing: left eye 0.2 A (maker), right eye about 0.25 A (from its sister
    model), microphone board about 0.7 A with the speaker flat out (calculated; far less when he talks), and the safety
    controller under 0.1 A. So the Pi's ordinary limit of 0.6 A wouldn't be enough.
- **Supply:** the Pi isn't fed through its header. A 52Pi EP-0225 board feeds its USB-C socket, and offers 5.15 V at 5 A by USB
  Power Delivery (maker). The Pi should then allow its USB ports 1.6 A by itself, and other owners report that it does.
  **Set `usb_max_current_enable=1` as well:** the supply can give it.
  - **The EP-0225 has an "always on" switch, off as sold** (maker). Set it to on, or the Pi may not start when power comes back
    until somebody presses the board's button. Hardware does this at the first build.

## Sound and cameras

**Where they are:**

- **The microphones and the speaker are both in the body,** and don't move with the head. (model)
  - Microphones: four in a row, 99 mm from first to last, across the front just below the neck, 257 mm above the floor, facing
    forward.
  - Speaker: in the middle of the chest, 101 mm above the floor, and about 155 mm from the microphones.
  - The path from speaker to microphones never changes, which should suit the echo canceller. The turning servo sits about
    50 mm behind the microphones, so expect to hear it.
- **The cameras, and the one point that the head turns, nods and tilts about,** are in `src/robin/interface/where.py`, at the top, which is
  their one home. (model) The left eye's lens may be 1.5 mm out, because its height isn't published. If the model changes, change them there.

**The direction of a voice:**

- **It's measured from the body.** Don't add the head's angle to it. It covers the front half only.
- **A voice behind him can look like one in front.** Microphones in a straight line can't tell front from back, so a voice at
  150 degrees looks like one at 30, on the same side. (physics) If he turns to a voice and sees nobody, the mirrored angle
  behind him is the next place to look.

**The microphone board runs from USB alone.** Never join it to the robot's 12 V supply, which reaches 14.6 V: the amplifier's limit in use is
14.4 V (maker). The amplifier works from 3.5 V (maker), but the board's maker doesn't say that USB feeds it: check when it
comes. At 5 V it should give about 2.5 W into the 4 ohm speaker (calculated), or about 82 dB at 1 m: far louder than talking.

**The speaker is a Dayton Audio DMA45-4:** 4 ohm, 10 W, 46 mm square and 29 mm deep. Resonance 151 Hz, total Q 0.56, equivalent
volume 0.085 l. (maker) It suits a very small box, and its cone moves 2 mm each way cleanly, so there's little distortion for the echo canceller to
miss. It fires through 3.4 mm holes in the chest, tilted 20 degrees upwards. (model)

- **It has a closed box behind it, of about 0.09 l.** (model) So he plays 193 Hz at -3 dB, 152 Hz at -6 dB and 118 Hz at
  -10 dB. (calculated, without the room's effect)
- **To hear it on a Mac:** a second-order high-pass filter at 209 Hz with a Q of 0.77 stands for him.
- At 145 Hz it can give about 80 dB at 1 m before the cone leaves its clean range (calculated), so there's room for some bass
  lift at talking volume.
- **Never drive it hard below 100 Hz:** its cone has 5 mm in all between its rim and the grille, of which its rubber edge takes
  2 mm at rest. (maker's drawing, and model)
- Small speakers vary, so set the real filter by measuring him.

**The cameras may have microphones.** The left eye, B029001, has one, by its sellers' pages. It comes out of its metal case to be fitted, and
the microphone will be taken off its board then, if that can be done cleanly. Until hardware says it's gone, assume that it works, and keep it
switched off in software. The right eye lists none, where its maker lists them for other models. Check both for a sound device when they
arrive.

## Head

An RP2350 board (Waveshare RP2350-Zero) drives three XL330-M288-T neck servos, two MG90D eyebrow
servos, two rings of 8 WS2812B lights and a strip of 8 for the mouth. Its 5 V supply gives 5 A for as long as you like and 7.5 A in
bursts (maker), shared with the safety controller and sensors once the robot drives.

- **Limits the firmware must keep** (calculated). Without them the head can draw 7.6 A. With them, 3.2 A, or 4.0 A for the half second
  that both eyebrows move:
  - Neck servos in **current-based position mode**, current limit 600 mA, and PWM limit about 360 of
    885 as a backstop. In the default position mode the current limit does nothing (maker).
  - All 24 lights together at 360 mA at most, a quarter of full. One ring may be brighter if the rest
    are dimmer.
  - One eyebrow moving at a time while the neck moves. Both may move while it's still (order 17), and each gets pulses for half a second at most.
  - **With the safety board's share,** 1.5 A at the very most, that's 4.7 A, and 5.5 for that half second. It takes all three neck servos held
    still by somebody, both eyebrows jammed and everything else at its worst. Measure it.
- **Range:** nod ±35°, roll ±20°, turn ±120° (model).
- **Turning is a rigid joint** (the owner's decision). The servo's encoder is absolute over one turn (maker), so **the turn
  angle is the head's own, right from power-on, with nothing to find or trust.** A slipping clutch would have spared the
  servo from a twist, but lost that. End stops at ±135° keep the head from winding up its cables.
- **Being grabbed:** the nod and roll pushrods still pop off, at 20 to 35 N (a design target, untested).
  Turning doesn't give way by itself: a twist goes into the servo's plastic gears. They make at most
  0.52 Nm (maker), about 10 N at the side of the head, and what they stand from outside isn't
  published. So **the firmware should let go of the turn when someone twists the head,** and take hold again
  where it's left. The neck test shows how much they take.
- **Weight:** about 340 g with solid prints, centred 13 mm in front of the neck joint and 52 mm above it
  (model). It balances, unstably, at about 14° of nod up. Limp, it falls forwards from anywhere lower.
- **End stops:** the head clears the neck up to ±35° and ±20°. What comes after that (model; not built):
  - **Down:** a padded nose in front of the neck, which the head's floor meets at about 36°. That's where a limp head lands. Without it
    the push would go through the nod rod at about 37°, and could pop it off. It stands clear of the head anywhere in the
    range above.
  - **Up:** nothing made for it. The head's floor meets the nod rod somewhere past 35°.
  - **Roll:** nothing made for it. The servo's arm should run out of travel at about 33° (calculated).
- An overloaded neck servo switches itself off until it's restarted (maker).

### Nod and roll: servo angle against head angle

Each servo turns an arm that pushes a rod, so its angle isn't the head's. Checked against the 3D model at
30° of nod and 15° of roll, in size and direction. (model; not built)

Servo angles are degrees from the centre, 2048 steps, and positive is anticlockwise facing the horn, which
is the way its position counts up.

| Head | Servo | | Head | Servo |
|---|---|---|---|---|
| Nod 35° down | -52.6 | | Roll 20° to robot's right | -36.2 |
| 30° down | -43.7 | | 15° right | -26.7 |
| 20° down | -28.2 | | 10° right | -17.6 |
| 10° down | -13.9 | | Level | 0 |
| Level | 0 | | 10° left | 18.0 |
| 10° up | 13.9 | | 15° left | 27.6 |
| 20° up | 28.1 | | 20° left | 38.0 |
| 30° up | 43.5 | | | |
| 35° up | 52.0 | | | |

The exact relation, in mm, from the joint's centre. `n` is nod, down positive; `r` is roll, left positive;
`s` is the servo's angle. Take the root nearest zero:

    nod:   (5.5 + 14.5 cos s - 20 cos n)² + (20 sin n sin r)² + (40.5 + 14.5 sin s + 20 sin n cos r)² = 40.5²
    roll:  (15.5 + 12.5 cos s - 22 cos r)² + (40.05 + 12.5 sin s - 22 sin r)² = 40.5²

- **Roll disturbs nod, but nod doesn't disturb roll.** At 35° of nod with 20° of roll, the nod servo needs
  3 to 5° less than the table says. The formula includes it.
- **Turning** is one to one. Positive turns the head to the robot's left.
- **Centring:** bring each servo to 2048 before its arm or the turning coupling is screwed on. The arms sit
  level at the centre, and the head faces forward.

### Head controller pins

RP2350-Zero. All on its edge pads, down one side. (pads from the maker's schematic; the rest is
hardware's choice, not yet built)

| Pin | Use | Wiring |
|---|---|---|
| GP0, UART0 TX | To the Pi's GPIO 13 | Direct, 3.3 V |
| GP1, UART0 RX | From the Pi's GPIO 12 | Direct, 3.3 V |
| GP2, PWM 1A | Eyebrow servo, robot's left | Through the 5 V level shifter |
| GP3, PWM 1B | Eyebrow servo, robot's right | Through the 5 V level shifter |
| GP4, UART1 TX | Neck servo bus | 220 ohms to the bus |
| GP5, UART1 RX | Neck servo bus | 1k from the bus |
| GP6 | Bus direction, high = send | Not connected. Only for a buffer chip, if the bus needs one |
| GP7 | Lights, all 24 | Through the 5 V level shifter |
| GP27 | Lights, coming back | From the last light's data output, through 4.7k, with 6.8k to ground: 5 V reads as 3.0 V. No program reads it yet |
| GP26, ADC0 | Head's 5 V supply | Through 10k over 10k. Optional |
| GP16 | The board's own light | On the board |

- **Neck servo bus:** one wire for both directions, 3.3 V, pulled up to 3.3 V by 10k. Turn GP4's output
  on only while sending, and off as soon as the last bit has gone. GP5 hears everything sent, so
  discard the echo. If it proves unreliable, GP6 drives a buffer chip and nothing else moves.
- **Lights:** one chain. 0 to 7 robot's right eye, 8 to 15 left eye, 16 to 23 mouth.
  - Each ring is fitted with its first light at the top. **Which way it counts depends on the ring,** and none has
    been bought, so make the first light's place and the direction a setting for each ring. Expect clockwise,
    seen from in front of the robot (a guess).
  - The mouth is fitted with 16 at the robot's right and 23 at its left.
  - **GP27 tells him that his lights have a fault** (the owner, 2 Jan 2027). Each light passes the data on, so if it comes out of the last one, every chip and
    wire before it works. If it doesn't, the break is somewhere in the chain, and GP27 can't say where: **count both eyes as unable to show that
    they're lit.** It doesn't notice a light whose chip lives and whose lamp is out: only eyes do, at the lamp test when he's switched on. (designed)
- **Eyebrows:** both on one PWM slice, so they share a 50 Hz rate. No pulses means limp. They're light prints, so the servo's own gears should hold
  them without power (a judgement: check on a real one). A small servo that holds often buzzes, so order 95 lets them go once they're still.
- **Level shifter:** one 74AHCT125 on the head's 5 V. Its fourth gate is spare.
- **Power:** the head's 5 V reaches the board's 5V pad through a Schottky diode. The pad is joined to USB's
  5 V, so without the diode a plugged-in Mac would be feeding the servos, or the head feeding the Mac.
- **For the neck test,** the servo runs from the bench supply at 5.0 V, limited to 1.5 A, with the supply's
  over-voltage trip set by hand to 6 V. A toggle switch in the positive lead cuts the servo and the
  board together. The board is fed after the switch, through the diode, as well as by USB.
- **BOOT button:** it faces up, under the eyebrow servos, with about 8 mm of room above the board. With the shell
  off, a thin plastic stick should reach it; if not, one cable tie frees the board. Not checked against a real
  one. So let the firmware go into its update mode on request over USB, and keep the button for when it
  can't.
- GP8 to GP15, GP28 and GP29 are free.

## Body

- **Mass:** 6.0 kg for the whole robot, with battery and head, and printed parts at their real infill. Within about
  0.5 kg. (model)
- **Caster:** trail 30.5 mm, from the maker's 68 mm swivel radius less the 37.5 mm wheel radius. Swivel
  277 mm behind the axle. (maker, model)
- **Outline from above:** three boxes behind the bumper, in `config.hpp` (`sides_back`, `body_back`, `tail_back`). They hold
  all of him, wires and a swivelling caster included. Turning on the spot, the furthest point is a corner of his tail, about 350 mm
  from the middle of the axle; his bumper's ends are at about 250. The caster and the stop button are still to be measured,
  and a longer tail changes `tail_back`. (model)
- **Height:** 442 mm from the floor with his head level, and 450 at most, with it nodded and leaning and an eyebrow up. The top
  is his head's shell, about 70 mm behind the axle, and an eyebrow when he nods. So `obstacle_high`, 480, has 30 mm to spare. (model)
- **Tail drop sensors:** 319 mm behind the axle, landing at 343 (order 01). (model) **Measure the caster's trail before printing the
  tail.** They're planned to go back 25 mm in all once it's known, of which 7 are done. That needs the tail's corners about
  18 mm longer. About 40 in all is the practical limit, because the tail then swings wider when turning on the spot. (a
  judgement)
- **Forward depth sensors:** both look straight ahead, one up and one down. Splaying them 20° would keep a chair leg in
  view for longer, but leave one side blind to low things and the other to high ones, so remembering obstacles belongs in
  software. (calculated)
- **Gyro (BNO085):** flat, chip upwards, on four screws, on a stiff shelf between the Pi and its power board.
  Its edges are in line with his. Expect it within about half a degree, as printed; the zero from standing still takes
  that out. Never on foam tape. (model; the half degree is a judgement)

## What can fail, and what fails together

For the test of all of him together. Each fault has a name that a test can ask for. Which parts go together follows from the wiring.
**What should happen is hardware's proposal:** whoever owns that part of him decides.

**The six that matter most,** because they're likely, or because several parts go at once and nobody has tried that:

| Name | What goes, all at the same moment | What should happen |
|---|---|---|
| `switched-off` | Everything but the Mac, with no warning: in the middle of a word, a drive, or an update. It's how he's always turned off, so it will be the commonest of all | He starts asleep, says nothing by himself, and won't drive until an adult allows it. The Mac ends the conversation and keeps what was said |
| `5v-dips` | For 0.1 to 1 s: the head, all eight drop sensors, both depth sensors, the battery sensor, the lights on his back, and what holds the motors' relay. **Not the Pi, and not the Pico,** which also gets power from the Pi by USB | He stops, and his lights go. Nothing more leaves the Pi after 0.3 s, which is as long as it trusts the head's last answer. The Pico starts its sensors again, which takes the depth sensors about 2 s each. He goes on only once the stop is acknowledged and he's called |
| `5v-gone` | The same, for good | He can still speak, and says that he needs an adult. Every one of those parts is silent, and that's **one** fault, not twelve |
| `usb-gone` | All four sockets: both eyes, the microphones, the speaker and the safety controller's lead. The Pi limits them together. (maker; that they go off together is hardware's reading) | He stops. **He can't hear, see or speak, so only his face and the adults' phones can say so.** One fault, not five |
| `pi-restarts` | The Pi alone, from low voltage or a hang. The Pico and the head stay on | The wheels stop in 0.2 s. He comes back asleep, and doesn't finish the drive |
| `wifi-poor` | Nothing goes: 1 message in 20 is over 0.15 s late, and now and then there's silence for 1 to 3 s. Likelier than Wi-Fi that's gone | He drives slowly or not at all, never in jerks, and still finishes a sentence |

**One lead or part.** Those with * can't be noticed by anything he has:

| Name | What goes | |
|---|---|---|
| `usb-lead-out` | The safety controller's USB lead, out for a second and back. It may come back under another name than `/dev/ttyACM0` | He finds it again, and doesn't drive on by himself |
| `drop-sensors-gone` | All eight and the battery sensor: they share one bus. The two depth sensors have another, and go together too | He stops. One fault |
| `drop-sensor-gone`, `depth-sensor-gone` | One of them | He stops, and says which |
| `motor-gone` | One motor's data lead | He stops, but that wheel may roll on for a moment: `decisions.md` 82 |
| `motor-fuse` | The motors' supply. The relay closes and nothing comes | He doesn't start, and says so |
| `microphone-ribbon` | The four microphones, though their board is still there and still sends sound: probably perfect silence (hardware's guess) | He's deaf, and has to know it. Real microphones are never perfectly silent, but the chip's cleaned sound might be: go by the less cleaned channel |
| `speaker-lead` * | Only the sound. All his devices still look well | Nothing. A person notices |
| `servo-stalls`, `servo-hot`, `servo-gone` | One neck servo | The others carry on |
| `neck-rod-off` * | The head hangs to one side, and its servo doesn't know | Nothing. The eyes might tell, one day |
| `eye-covered`, `eye-frozen` | A hand or a sticker on the lens, or the same picture for ever | He doesn't describe what he can't see |
| `lidar-stalls`, `gyro-gone` | As in order 62 | He stops finding his way, but every stop still works |

**The battery and the body:**

| Name | What happens | |
|---|---|---|
| `battery-sags` | Down 1 V for 0.3 s on a hard pull, with a battery that's nearly low | No goodbye for that. He may stop for a moment |
| `cut-off` | Like `switched-off`, at 11.2 V, in the middle of his goodbye | As above, and he remembers that he owes a charge |
| `wheels-slip` | His wheels turn and he doesn't move: against something low, or on a rug | The map doesn't move with the wheels. He gives up within a few seconds |
| `floor-dark` | A drop sensor sees no floor where there is one | He takes it for an edge, as he should |

**A person did it,** so it's never a fault, and it will happen in the middle of everything: `stop-button`, `charger-in` and `charger-out`, `picked-up`, `head-held`, `someone-in-the-way`.

**Two at once is where mistakes hide.** After each alone, try `switched-off` a second after every other, and `wifi-poor` under all of them.

## The bench rig

The bench Pico's pins are in `bench/README.md`. This is what they're wired to. (calculated; not built)

- **Positive lead, in order:** supply, 5 A fuse (1 or 2 A with nobody at the bench), hand switch, the bench Pico's relay,
  5 A 60 V Schottky diode, then the rig. On the rig's side of the diode: 4700 uF 35 V and a 1k 1 W bleed. Channel 0 or 1 reads
  the rig's side, which is about 0.5 V below what the supply says.
- **The two relays, GP18 and GP17:** each a 5 V coil from the bench Pico's USB 5 V, switched by an AO3400A to ground, with 100k from its
  gate to ground and a diode across the coil. High closes the contact, and low or let go opens it. A ready-made module will do if it closes on a **high** input of 3.3 V. Many close on
  a low one, and those are wrong here.
- **The charger's second wire, GP16: two transistors, so the pin stays as it is.** High is clear. Low, let go, or no bench Pico at all stops him.
  - **A**, an AO3400A: drain to the charger plug's pin 2, source to ground, 10k from its gate **to the safety board's 5 V, the supply of the chip that drives the relay.**
  - **B**, another: drain to A's gate, source to ground, gate to GP16, with 100k from that gate to ground.
  - GP16 high turns B on, which turns A off. Otherwise the 10k turns A on, which pulls the wire to ground as a real charger does. If that 5 V is
    missing, A can't pull, but the relay has already lost its pulse.
- **GP10 to GP14:** 10k from each to the safety Pico's 3.3 V.
- **GP9, the relay's pulse:** through 1k, not straight to the safety Pico's GP15. It listens just as well, and it can then also drive the pulse
  itself while the safety Pico is held in reset (order 47). The 1k keeps a mistake harmless: if both drive at once, 3.3 mA flows.
- **Motor alone:** the bench's RS485 board (Waveshare's), on the bench Pico in place of the safety Pico: what it sends on from GP0, what it hears
  to GP1, and `RSE` to GP2, the same three pins as on the robot, which has a chip of its own for this ("His two circuit boards"). Unplug GP1 and GP5's listening wires first.
