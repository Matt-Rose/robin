# 38 — Hearing: speech to text on the Mac

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 14
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Sound goes in, and out come sentences as text, soon after each has ended, with names right as often as possible.

## Settled

- `agent/README.md`, "Hearing and voice" and "One turn", steps 1 and 2. Parakeet v2 with `sherpa-onnx`, on the processor.
- **Sound stays in memory** and is dropped once it's text. Nothing is written to disk, except by the test program, on purpose, into the private folder.
- It takes the pieces of sound as `Sound` in `src/robin/body/wire.py`, and says which piece ended each sentence.
- Model files are downloaded once by a command, checked by their hash, and not committed. Then it needs no network.
- **The bar, fixed on 25 Dec 2026:** at least 9 sentences in 10 keep their meaning, counted separately for adults and children, on real voices through the real microphones. **Until those exist, the Mac's own voices can only show that it works, not that it's good enough.** Say so wherever the result is written.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- What judges whether somebody has finished. Recommended: Silero for speech, and Smart Turn v3.
- How near misses become names. Recommended: the hints, then the people file's list, then nothing: Claude has the names.

## Escalate if

- With real recordings, it's under 9 in 10 for children or adults, with Whisper tried too. That's order 14's own escalation.
- From the end of a sentence to its text takes over 0.6 s, 19 times in 20, on a Mac that isn't busy.

## Done when

- `pixi run agent-hear FOLDER` gives, for a folder of recordings, how many sentences kept their meaning, how many names were right, and the delay. It works on made-up speech today.
- On made-up speech with pauses of 0.3 to 0.8 s in the middle, he cuts in on at most 1 sentence in 10.
- Silence, music and noise give no words, in at least 10 minutes of it.
- Times are measured with the Mac not busy, and the numbers are in `agent/README.md`.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Send sound anywhere.
- Ask the family for recordings twice. One session serves this order and 46.
- Commit a recording of a real person.

## Notes

**From order 14:** the trial's times were taken with the Mac very busy. Unusual names are its one real weakness: "Ottoline" could be fixed by hints, and "Xanthe" couldn't.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
