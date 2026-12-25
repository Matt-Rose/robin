# 25 — The card: one command, and a read-only system

Status: done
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

**From order 23,** for the program that starts it all, `SoundCard(sounddevice, BOARD)`, `Chip(chip(usb.core, backend))` and
`Ears(card, LiveKit(file), chip)`, each started:

- The wake word file comes from `~/.config/robin/hello_robin.onnx` on the Mac. Check its hash, and refuse to build without it.
- The chip answers only if this program may open the USB device 2886:001a: a `udev` rule. The maker says nothing about it.
- Nothing else may hold the sound card, so no PipeWire or PulseAudio.
- `usb` looks for its library by itself, and may not find conda's. Then hand it a backend: `usb.backend.libusb1.get_backend(find_library=...)`.
- **From order 24,** the cameras are `Eyes(Linux())`, from `eyes.py` and `v4l2.py`. This program must be allowed to open `/dev/video*`: the group `video`.
  Nothing else may hold them.
- **The camera calls can be tested there without a camera.** Debian's ordinary kernel has `vivid`, a test camera (`modprobe vivid`). Its cloud kernel doesn't.
  It can't make JPEGs, so hand `Camera` and `sizes` its own format, `YUYV`. Unplug it through `/sys/bus/platform/drivers/vivid/unbind`.
- Try all of `test_body_sound.py` and `test_body_wake.py` there too. So far they've only run on a Mac.

## Outcome

Done, 25 Dec 2026, in simulation. `pixi run card` makes the card, and `pixi run try-card` tries it in an emulator. No card has been written, and
nothing has run on a Pi: that waits for the owner and the parts.

- **Everything under "Done when" passes there:** 100 power cuts, one start with the protection off that is noticed, SSH, the internet, and two builds
  with the same packages. All of his tests pass on Linux, with the camera calls against the kernel's test camera.
- **The read-only layer had failed quietly,** and wasn't enough even when it worked. The kernel now refuses every write to the card (`decisions.md` 27).
- **Lima wasn't needed.** `qemu` was on the Mac already.
- **Not as designed:** logs stay in memory and are read over SSH, and nothing sends them to the Mac. The disk is named again when writing the last
  image: `pixi run card disk4 --last`.
- **The review found six faults,** all fixed. One would have silenced his own microphone board, and only on a real Pi. A seventh was found while fixing them.
- **For the bench:** `body/README.md`, "Trying a card without a Pi".

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
