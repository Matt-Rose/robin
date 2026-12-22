# Lessons

What this project has learned the hard way. `DESIGN.md` holds the general principles; this
file holds this project's worked examples of them, and the traps too particular to
generalise. Read it with `DESIGN.md` before planning.

Add an entry when something cost real time or produced a wrong result: what happened, how it
was caught, and the rule it taught. Point at where any numbers live rather than copying them.
Keep each entry true now, the way `decisions.md` does.

## A refusal test can pass for the wrong reason

Two tests checked that a wrong acknowledgement number is refused. They passed, but because the
simulated Pi was still asking for speed, which is refused whatever the number. Deleting the number
check changed nothing, which is how `sabotage.py` caught it. When testing a refusal, make
everything else about the attempt valid, and include the case that must succeed.

## The simulator can't see the plumbing

Every simulated test passed while the Pi would never have received a single status: the Pico
SDK's USB buffer was smaller than one message, and the "only send if there's room" check never
found room. Running the real main loop in an emulator found it at once. Decisions are tested in
the simulator, plumbing in the emulator, and the sensor code only by hardware.

## A stopping distance must count every wait

The first estimate left out that the sensor core reads everything in turn, so a depth frame delays
the drop sensors. It made 350 mm/s look borderline when it doesn't fit. List every step between
the event and the brake, including waiting for a turn.

## Warnings differ between compilers

GCC accepted three conversions that clang rejects under the same flags. The Mac uses clang, so
check C++ changes with both.
