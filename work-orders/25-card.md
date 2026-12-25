# 25 — The card: one command, and a read-only system

Status: queued
Component: Pi's side
Grade: opus
Size: L
Requires: 13
Gate: owner review

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

`pixi run card /dev/diskN` builds the Pi's system, writes it to a card and checks it. In use, the card is never
written to.

## Settled

- `body/README.md`, "The Pi's system" and "A fresh card".
- No secret in this repository, and no API key on the card.
- The boot chip's updater isn't installed. Neither eye's camera may be used as a microphone: the left one has one.
- `usb_max_current_enable=1` is set (`HARDWARE.md`, "Pi 5 header").
- The kernel's module for the read-only layer is always put in the starting image, by name. Leaving it to be guessed is
  what broke in recent reports.

## Your call

- Installing Lima on the owner's Mac: ask first.
- How to start the system in an emulator. Recommended: `qemu` with its general-purpose machine and Debian's own
  kernel. It can't be a Pi 5, so say what that leaves out.

## Escalate if

- The maker's image tool can't be made to work on the Mac.

## Done when

- The command builds an image twice with the same list of packages, and refuses: a disk that isn't removable or is too
  big, a secrets folder inside this repository, and going ahead without a yes.
- **In the emulator:** it starts, this program runs, and after 100 power cuts at random moments, the card's contents are
  the same byte for byte and it still starts.
- **Broken on purpose:** with the read-only layer off, that test fails.
- `test/unit/test_body_tls.py` passes there, and so on Linux: counting what's on its way has only run on a Mac.
- This program can't reach an address outside the home network. SSH refuses passwords and other keys.
- `pixi run card --last` writes the last image again without building it.
- `body/README.md` says how to make a card, in steps that the owner can follow.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Write to a real disk without the owner there. Commit an image, a key or a password.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
