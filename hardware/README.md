# Robin's body, in 3D

![The whole robot: a green frame of tubes on two driven wheels and a caster, and a beige head with two porthole eyes](robin-body.png)

> **Nothing here has been printed, built or tested.** The strength figures come from a simulation, and are estimates. Some
> sizes are guesses until the real parts can be measured. It's a robot with motors, a battery and a head that moves, meant
> for a home with people in it. Have somebody qualified check the design before you build it, and don't rely on it to keep anybody safe.

| Folder | What | To open in any CAD program |
|---|---|---|
| `body/` | The whole robot: 473 mm wide, 436 mm long, 445 mm tall, and about 6 kg | `robin-body.step.zip` |
| `feet/` | Three feet and a rear panel, for when he stands still without his wheels | `robin-feet.step` |
| `neck-test/` | A stand to try the neck on, before the rest of the head is made, with steps to build and test it | `robin-neck-test.step` |

**The folders are the source.** Each part is a text file, `main.asm.txt` puts them together, and each `.test.txt` is a strength test. They were drawn in
Claude's 3D Builds, which can open them. The STEP files are made from them now and then, so they can be older than the text. These are from 30 Dec 2026, before the neck got its padded stop for a limp head.

## Before you use any of it

- **`body/` is the master.** The other two hold copies of some of its parts, and the feet's copies of the frame are older.
- **Bought parts are simple shapes,** drawn from their makers' published sizes, to see if things fit. They aren't the makers' own models. Take those from the makers.
- **Positions that the program needs** are in `safety-controller/core/config.hpp`, which wins if a model differs. The wiring is in `HARDWARE.md`.
- **The circuit boards aren't here yet:** they're waiting for a review. The model shows only their outlines.
- **It's drawn for** a printer with a 256 mm bed and PETG, on 12 mm carbon tube. Sawing carbon tube makes dust that's bad for lungs and conducts electricity: wear a mask, and keep the cut wet.

## Licence

CERN Open Hardware Licence version 2, strongly reciprocal (`CERN-OHL-S-2.0`), like `HARDWARE.md`. If you pass on a changed design, or a robot made from it, pass on its source too, or say
where it is: for this one, this repository. There is no warranty of any kind. `LICENSING.md` has the rest.
