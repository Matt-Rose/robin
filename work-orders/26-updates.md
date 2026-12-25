# 26 — Security updates, with the light on

Status: queued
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

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
