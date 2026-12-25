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

## An answer must be younger than its question

The head repeats the number of the last command it showed, and `confirmed()` matched that number. After the Pi's program
restarted and counted from 1 again, an old answer to an earlier command 17 confirmed a new command 17, with the lights dark. Each
part was right on its own. What found it was a listener on the simulated wire that compares what leaves with what the lights
show, and never asks the program what it believes. When matching a number, also check that the answer came after the
question, and start each run's numbers somewhere new.

## Don't edit the tests while a sabotage run is reading them

A half-written test failed for its own reasons, and the run counted that as noticing a dozen broken rules. Only the odd
test names gave it away. `body/sabotage.py` now copies everything once at the start, and first checks that the tests pass
with nothing broken.

## A judge that learns an exception needs the failure it could now miss

Blinks made the eyes go dark for good reasons, so the simulated world's judge was taught to allow it. It then also forgave a light that
had failed, because after both the program drops the sign. All 3,000 random runs passed, and proved less than before. When loosening a
check, break the thing it guards on purpose, in the way closest to the exception, and see that it's still caught.

## A stand-in for the other end hides what the real one refuses

The Pi gained a message, and so did the simulator's Mac. The real Mac end didn't, and would have hung up on every body. Where the tests
use a stand-in, also run everything that can cross through both real ends.

## A random test that never dawdles proves less than it says

The ears promise that nothing from before his name gets out, whatever happens, and 300 random runs agreed. But the test always read straight
after each event. The fault needed two events before one read: he was told to sleep, and then called. Real loops are held up. So let a
random test skip its turn to look, and let several things happen in between.
