# 23 — Sound, and his name

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: 20
Gate: owner review

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

The real microphones, voice and wake word, as far as they can be built without the board.

## Settled

- `body/README.md`, "Hearing" and "Delay", with its rules for accepting the wake word and for hearing himself. Those
  rules were fixed before anything was measured, so don't change them to fit a result.
- LiveKit WakeWord, unless it fails that rule. The phrase is "Hello Robin" (`decisions.md` 17).
- All sound out goes through the microphone board, on the left channel.
- His voice, once it reaches the Pi, is built: `src/robin/body/voice.py`, with his mouth following it, `while_speaking`, and his name
  stopping him. What's missing is a real `Speaker` (`voice.py`) and real `Microphones` (`main.py`).
- Where the microphones and speaker are, and what feeds the board: `HARDWARE.md`, "Sound and cameras".

## Your call

- The sound library. Recommended: `sounddevice`, which works on both the Pi and the Mac.
- How to read the chip's direction and speech detector. Recommended: a few lines over USB, following the maker's
  own Python tool.

## Escalate if

- The wake word program can't run in this project's environment on both the Mac and 64-bit Linux.

## Done when

- `sound.py` and `wake.py` exist. Sound from before his name can't get out of `wake.py` at all, and a test shows it.
- The published "Hey Jarvis" model is heard in speech that the Mac makes itself, and not heard in other speech.
  The model is fetched and checked by its hash, not committed.
- Steps for training his own phrase are written down, and tried once if the owner has an account.
- A test for judging the wake word reads recordings from a private folder, counts adults and children separately, and
  prints only totals.
- Unplugging and plugging in again is tested with a pretend device.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Commit a recording or a voice. Open an account or spend money: ask the owner.

## Notes

**From order 22:** `test/fake_devices.py` has both for a Mac, over `sounddevice`: a start for `sound.py`. Not built: the Mac's mark on a
sentence with his name in it, which stops the wake word from hearing him say it. It needs a field in `Speak`. If the speaker stops
playing without an error, `voice.py` waits for it for ever.

## Outcome

Done on 25 Dec 2026, without the board. `sound.py` is the board and its chip, and `wake.py` his ears, with a lock of their own.
The fake body runs on both. "Hello Robin" is trained, and hears nearly all of the Mac's own voices. The numbers, and how to train
and judge it, are in `body/README.md`, "Hearing". The choices are in `decisions.md` 23.

Only the bench can show: real voices, above all children's, the echo canceller, the chip's angles, and the board's name.
Nothing has run on Linux. What starts it all on the Pi is order 25's, in its Notes.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
