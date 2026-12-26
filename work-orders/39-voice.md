# 39 — His voice

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 14
Gate: owner chooses by ear

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Text goes in, and his voice comes out as 48 kHz sound for `Voice` in `src/robin/body/wire.py`, soon, in a British voice, with every name said right.

## Settled

- `agent/README.md`, "Hearing and voice". It must run on the Mac, be British, start within about 0.2 s, and take a spelling of the sounds.
- **A word that it can't say is found before anything is spoken, never dropped.** Kokoro leaves such words out silently.
- **To qualify:** 19 sentences in 20 start within 0.3 s on a Mac that isn't busy, and speech to text hears back every word of 50 sentences, names and hyphenated words included. **Of those that qualify, the owner chooses by ear.**
- Fixed lines are made beforehand, so that they need neither this program's voice nor a network.
- Only voices whose licence allows this use, with the licence noted.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which candidates. Recommended: Kokoro on the graphics chip, in an environment of its own if its libraries need an older Python; Piper's British voices; the Mac's own voices, called directly.
- What to do with an unknown word. Recommended: guess its sounds, and list it for the adults to correct.

## Escalate if

- Nothing qualifies.

## Done when

- `pixi run agent-voices` plays the same ten sentences in each voice that qualifies, for the owner.
- A table of the candidates is in `agent/README.md`: start, speed, words lost, licence.
- A test shows that a sentence with an unknown word is never sent with the word missing.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Use a voice made from a real person without their say, or one that needs a service.

## Notes

**From the planner, 26 Dec 2026:** a fixed line may have his wake phrase in it, and a private one does. So **fixed lines are marked `named` too,** by looking for the phrase in the words, as for Claude's own sentences. Otherwise
he could wake himself. A test for each.

**From order 14:** through `sherpa-onnx` on the processor of a very busy Mac, Kokoro took 0.9 s for a 1.1 s sentence. A line in its dictionary fixed a name.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
