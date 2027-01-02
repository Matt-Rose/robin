# Robin's body, in 3D

![The whole robot: a green frame of tubes on two driven wheels and a caster, and a beige head with two porthole eyes](robin-body.png)

> **Nothing here has been printed, built or tested.** The strength figures come from a simulation, and are estimates. Some
> sizes are guesses until the real parts can be measured. It's a robot with motors, a battery and a head that moves, meant
> for a home with people in it. Have somebody qualified check the design before you build it, and don't rely on it to keep anybody safe.

| Folder | What | To open in any CAD program |
|---|---|---|
| `body/` | The whole robot: 473 mm wide, 433 mm long, 442 mm tall, and about 6 kg | `robin-body.step.zip` |
| `feet/` | Three feet and a rear panel, for when he stands still without his wheels | `robin-feet.step` |
| `boards/` | The safety board and the power board, drawn by scripts, with the makers' files | the `.kicad_pcb` files, in KiCad 7 |
| `neck-test/` | A stand to try the neck on, before the rest of the head is made, with steps to build and test it | `robin-neck-test.step` |

**The folders are the source.** Each part is a text file, `main.asm.txt` puts them together, and each `.test.txt` is a strength test. They were drawn in
Claude's 3D Builds, which can open them. The STEP files are made from them at milestones, so they can be older than the text. These are from
1 Jan 2027, just before the holes for M3 inserts went from 4.2 to 4.4 mm and the right motor got a plug of its own
(the safety board, its cover and a wire): take those from the text.

## Before you use any of it

- **`body/` is the master.** The other two hold copies of some of its parts, and the feet's copies of the frame are older.
- **Bought parts are simple shapes,** drawn from their makers' published sizes, to see if things fit. They aren't the makers' own models. Take those from the makers.
- **Positions that the program needs** are in `safety-controller/core/config.hpp`, which wins if a model differs. The wiring is in `HARDWARE.md`.
- **The two circuit boards** are in `boards/`, with what a board maker needs. Some of their parts are still to be chosen on the bench, so don't order them yet. The model shows only their outlines.
- **How screws hold:** heat-set brass inserts where a joint carries load or comes apart (M4 in 5.6 mm holes, M3 in 4.4, as
  CNC Kitchen's M4 x 8.1 and M3 x 5 x 4 ask for, and no M3 insert longer than 4 mm),
  loose nuts on the clamps that grip the tubes, and screws straight into the plastic for light things that stay put.
- **In the part files,** a note that starts with `why:` says what goes wrong if you change that, and one that starts with `rough:` is a guess to measure first.
- **It's drawn for** a printer with a 256 mm bed and PETG, on 12 mm carbon tube. Sawing carbon tube makes dust that's bad for lungs and conducts electricity: wear a mask, and keep the cut wet.

## Licence

CERN Open Hardware Licence version 2, strongly reciprocal (`CERN-OHL-S-2.0`), like `HARDWARE.md`. The boards' parts have the shapes that come with KiCad. If you pass on a changed design, or a robot made from it, pass on its source too, or say
where it is: for this one, this repository. There is no warranty of any kind. `LICENSING.md` has the rest.
