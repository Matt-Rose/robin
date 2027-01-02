# Robin's two circuit boards

Drawn in December 2026, and reviewed on 2 January 2027. **Neither has been ordered or built,** and some parts are still to be chosen on the bench: see the end. Have
somebody qualified check them before you make one. They decide whether a robot's wheels may turn. What each pin does, and why, is in the repository's `HARDWARE.md`.

| | Size | What it does |
|---|---|---|
| `safety-board/` | 55 x 84 mm | Holds the Pico that decides whether the wheels may turn, the relay's driver, the link to the motors and the sensors' plugs |
| `power-board/` | 56 x 40 mm | Cuts off a low battery at 11.2 V, and takes what a braking wheel sends back |

## What's here

| File | |
|---|---|
| `safety_board.py`, `power_board.py` | **The source.** Every part, where it is, what it's joined to, and why |
| `board.py` | What those two draw with |
| `*/*.ses` | The router's copper. It gives a different answer each time, so this one is kept, and the scripts use it. In the safety board's, GP8's track beside J13 was then moved 0.3 mm towards the edge by hand |
| `make.sh` | Writes all the rest, then checks it |
| `check_circuit.py` | Is every pin joined to what it should be, and to nothing else? It follows the copper in the maker's files |
| `check_guard.py` | Does only ground lie near the relay's gate, and nothing that solder could reach near its coil and the stop button? |
| `check_cut_off.py` | Does the battery's cut-off open at the right voltage and stay open? It simulates what the maker's files say |
| `maker_files.py`, `parts_list.py`, `picture.py` | Read the maker's files, and write the lists and pictures |
| `*/*-gerbers.zip`, `*/*-parts.csv` | What a board maker needs, and what to buy |

## To change one

1. Change its script, and run it. If a part or a net has moved, add `--afresh` to route it again.
   The router is a gamble, and often leaves a connection out. The script then stops and says so, and you run it again.
2. If the circuit has changed, change the list in `check_circuit.py` too, **from the circuit and not from the script.** Typed twice is the point of it.
3. Run `./make.sh`. It stops at the first thing that's wrong.

Some of the safety board's tracks are drawn by hand, in `guarded_tracks`, `bumper_tracks`, `motor_tracks`, `coil_tracks` and `lights_tracks`. If you move a part that they join, move them too.

It needs KiCad 7 with its Python, `gerbv`, `ngspice`, NumPy, SciPy, Pillow and OpenCV. To route afresh it also needs Java, `xvfb-run` and
Freerouting 1.9: say where its `.jar` is in the setting `FREEROUTING`.

## What KiCad still complains about, and why that's right

- **Parts that overlap:** the four plugs along the safety board's side stand 0.6 to 0.7 mm apart, where KiCad likes 1.0. They fit. So does the right motor's plug beside R1 and R2, with a third of a millimetre from its body to their pads.
- **Q1's legs** are 1.3 mm apart once its pads are cut back. Everything else round the relay's wiring keeps 1.0 mm.
- **Lettering** that touches other lettering, or the edge. It's clipped where it would land on a pad.
- **Shapes that aren't in its library:** the scripts load them from KiCad's own folder, which it doesn't recognise.

## When you build one

- **Before the Pico goes in: give the board 5 V and 12 V, with the relay plugged in. The relay must stay open.** If it closes, something
  bridges its coil to ground. Later, with his wheels off the floor and the relay closed, press stop: it must open.
- **Solder R1 and R2 before J13,** the right motor's upright plug: its body ends 0.34 mm from their pads. With its lead plugged in it stands 8 mm high, by its maker's
  drawing, and the cover's roof is 21 mm above the board. That leaves 12.8 mm for the lead to bend, and then it leaves through the slot beside it. Nothing else is above it: the Pico's end is 1 mm to one side.
- Clean the flux off from C1 to Q1, both sides, then lacquer it. A leak of under about 2 megohms there could keep a closed relay from opening.
- U4's legs, with its flat side towards you, left to right, are reference, anode, cathode. Check that in the datasheet of the one you have.
- Q2's tab is joined to the battery: a nylon screw and nut.
- The power board's terminal takes 1.5 mm2 wire if it's stranded.
- Three pads sit in ground copper and need a hot iron: both clamps' and the terminal's.

## Plugs that fit in each other's sockets

| Mixed up | What happens |
|---|---|
| Left motor and right motor (3-way) | Nothing at all: each motor knows its own number |
| Lights and a motor (3-way) | No lights, and that motor doesn't answer, so he won't drive. Its lead gets 5 V on A and the lights' data on B. That's inside the -7 to 12 V that an RS485 chip has to bear by its standard, but the motor's maker doesn't say which chip it has, so try that motor again before trusting it |
| Battery sensor and bumper (4-way) | Nothing breaks. The bumper reads as pressed, so he won't drive. **Never join the bumper's two ground wires at the bumper:** then this mix-up would short the sensors' 3.3 V |
| Look up and look down (5-way) | Nothing breaks, and nothing looks wrong. **`pixi run wired` finds it** |

## Still to choose, on the bench

C3 and R6 (how long the real relay holds), U3 (what the sensors draw), R14B (trims the cut-off to 11.2 V), R10B (if the motors' supply falls too
slowly). If the motors' link makes mistakes, 120 ohms fits across U5's pins 6 and 7.

## A plug for each motor

Both motors share one link, so a short in either lead used to silence both. Now each lead has its own plug and 47 ohms in each of its two
data wires (R25 to R28). With one lead shorted, the other motor still gets and sends about 0.8 V or more, where 0.2 V is enough. (calculated from the
least that U5's maker promises, and with the motors' own chips taken to be as strong) With one pulled out, nothing changes for the other. What both still share is U5 and three pins
of the Pico. A lead shorted to the motors' 12 V isn't covered.

The right motor's plug, J13, stands up, and its lead goes out through a slot in the cover's inner side. There was no room left on the edges. To make room, a socket for a charging dock
one day (J10) and a place for a resistor (R23) have gone. GP16 and GP17 are still free, at the Pico.

**Holes between the layers** are 0.6 mm across with a 0.3 mm drill on the safety board, because it's full, except the 13 that were drawn by hand: U3's eleven, which cool it, and two on
the coil's wiring are 0.8 and 0.4. The power board has none.

## Whose work is in here

The parts' shapes are from [KiCad's footprint library](https://gitlab.com/kicad/libraries/kicad-footprints), which is under CC BY-SA 4.0 with an exception that lets any board use them. Only C3's, in
`robin.pretty/`, is our own. The rest is under the CERN Open Hardware Licence version 2, strongly reciprocal (CERN-OHL-S-2.0). The lines on the back of the safety board are Shakespeare's.
