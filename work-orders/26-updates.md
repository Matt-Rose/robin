# 26 — Security updates, with the light on

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: 21, 25
Gate: none

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

The daily check, applying what it finds, and sending a new version of this program to the Pi.

## Settled

- `body/README.md`, "Updates". No light, no update.
- All the system's normal updates, with the kernel and the firmware on the card (`decisions.md` 17). Never the boot chip.
- Versions that he didn't come back from are held, so that a fresh card doesn't fetch them again.

## Your call

- How this program asks for an update without being given more power. Recommended: it may start one fixed job and
  nothing else.

## Escalate if

- An update can't be applied through the read-only layer without a second restart.

## Done when

- **In the emulator:** an old package is found and replaced, with nothing written before the light is confirmed.
- A new kernel goes in and starts, with the read-only layer working. **Broken on purpose:** with its module left out of the
  starting image, the check before restarting notices.
- A made-up update that stops it starting is held by the Mac, and a fresh card then skips it and takes the next version.
- After the restart, the light stays until the card is seen to be read-only.
- **The power is cut at 50 random moments of an update.** The result is recorded as a count: starts normally, starts and
  repairs itself, or needs a fresh card. The first two must be all of them outside step 4.
- With no head, no network or the wrong time, nothing is applied and the Mac is told.
- `pixi run body-deploy` puts in a new version the same way.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Touch the boot chip, or install its updater.

## Notes

**From order 25,** which made the card (`decisions.md` 27):

- The kernel refuses every write to the card, from `scripts/local-premount/robin-lock` in the starting image. To update: `blockdev --setrw` on the disk and its
  partitions, then `overlayroot-chroot`, which gives a system that can be written to. Lock them all again afterwards.
- `/boot/firmware` isn't under the layer, so mount it for writing by itself. A new kernel goes there.
- After an update, `inspect()` in `card.py` has the checks that a card must pass: the layer's module, `busybox` and the lock in the starting image. Use the same ones.
- He won't start on a card that isn't locked. That's the check in step 5 of the design already, but it means that he's silent until it's right.
- His part of the system can't reach the internet (`robin.slice`), so the updater needs a service of its own, outside it. The boot chip's updater was
  removed after the maker's tool installed it, so an update must not bring it back.
- `body/system/try_card.py` starts a card in an emulator. Its `Card.machine()` and `pull_the_plug()` are what the power cut in an update needs.

## Outcome

Done, 26 Dec 2026, in an emulator. `pixi run try-update` tries it there, with the head's real decisions on the serial port and the Mac's real end of the
connection. Nothing has run on a Pi. How it works and what was tried: `body/README.md`, "Updates". Why: `decisions.md` 29.

- **Everything under "Done when" passes there.** Of 50 power cuts, 16 cards started normally, 34 finished the update by themselves, and none needed a fresh card.
- **One restart is enough,** so nothing had to be escalated.
- **A power cut while the card was unlocked made it unreadable,** until the starting image learned to mend it before locking it.
- **The installer deleted the program that it was running from,** and accepted a new one that couldn't install the next. Both were found in the emulator, and fixed.
- **Not as designed:** the Mac writes down what goes in before it begins, not before the restart. A new program doesn't need the Mac's agreement. One that has
  waited 7 days goes in as soon as he's asleep, not only at a start.
- **The review found 13 faults,** all fixed. A second one, of the fixes, found 10 more in rarer cases, fixed too. Most were where his half and the Mac's meet: the trials had skipped that by always saying "now". One missing light would
  have stopped updates for good. Two more turned up while fixing them: old kernels were never cleared away, and a card that was written again from the same image was
  taken for the old one, which let the bad update back in.
- **For the agent:** nothing is fetched until the Mac answers each `update` with `Versions.hear` (`src/robin/body/versions.py`).
- **For the bench:** how long an update takes on a Pi, and a Pi 5 starting from a kernel that was put in this way.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
