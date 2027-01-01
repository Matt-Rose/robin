# 95: Eyebrows that let go once they're still

Status: done
Component: head controller (tier 1)
Size: small
Requires: none

From the owner, 31 Dec 2026, through the hardware chat. He asked what makes a noise when Robin isn't moving, and
said yes to eyebrows that let go when they're still.

## Goal

He's quiet when he's still, above all asleep in a room at night. Small servos often buzz or twitch while they hold, and `Brows` never
stops their pulses once an eyebrow has been placed, also while he sleeps. The neck's servos already let go at rest.

## Settled

- **Once an eyebrow has had time to arrive, its pulses stop,** and it stays where it is by its servo's own friction. No pulses means limp (`HARDWARE.md`).
- **It starts again for its next move,** from where it was left. The program still knows where that is, so it isn't a jump from who knows where.
- The limits on current stay as they are: both together only while the neck is still, and otherwise one at a time.
- Nothing about where the eyebrows go, or when, changes for the Pi or the Mac.

## Your call

- **How long to hold after a move.** Recommended: `brow_ms` and about 300 ms more, a guess in `config.hpp`.
- **An eyebrow that somebody has moved by hand** stays wrong until its next move, because nothing can feel it. Recommended: accept that, and set both again when he's called.

## Watch out for

- `pulse_us` of 0 now means two things in `brows.cpp`: never placed, and off. Where it was last sent needs a place of its own, or the
  two would take turns for ever, and each would be sent again as soon as it let go.
- The emulator should measure that the pulses stop, and that the first one after a pause is whole.

## Done when

- Tests show that the pulses stop, that they come back for a move, and that both limits on current still hold. Breaking each on purpose is noticed.
- `check`, `sabotage` and `emulate-head` pass.

## To measure, on a real one (hardware)

- Does an eyebrow stay where it was left without power, also while he nods and turns quickly?
- Does it twitch as the pulses start or stop?
- Is he quieter for it?

## Notes

## Outcome

Done 1 Jan 2027, by one agent on Opus 5.6.

- **Each eyebrow's pulses stop 0.5 s after its move began:** `brow_ms` and the recommended 300 ms, `brow_hold` in `config.hpp`. They come back for
  its next move only.
- **Both are placed again when he's called,** one after the other, as recommended. The board sees that by his ears opening, so nothing
  changed for the Pi or the Mac. He's asleep with his ears shut, and they stay open for the whole conversation, so it's once for each call.
- **Both limits on current still hold:** both together only while the neck is still, and the neck waits for a pair.
- **The emulated board sends 25 whole pulses for each move,** 20 ms apart, the first and last included, and none after that.
- Five new breakages of the rules and two of the firmware, all caught. The simulated eyebrow stays where its last pulse sent it, and a hand can move it.

Hardware's three questions above still need a real eyebrow. `decisions.md` 76 says what to change if one doesn't stay put.
