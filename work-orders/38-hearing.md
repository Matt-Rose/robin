# 38 — Hearing: speech to text on the Mac

Status: done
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

**From the executor, 27 Dec 2026.** Three calls that the order left open or didn't foresee:

- **Smart Turn was tried and left out.** On the Mac's voices it could hardly tell an end from a pause. A small language model that reads the words does it far better. `agent/README.md`, "Hearing", has the figures.
- **A sentence can be given out too soon, and is then taken back.** Words can't tell "It started to rain." from "It started to rain ... so we came inside", and those cuts alone broke the limit of 1 in 10. So what's said within 1.2 s is joined to what
  came before and given out again, marked `again`. **"He cuts in on at most 1 sentence in 10" holds only if order 40 keeps to the rule in `hearing.py`:** he says nothing while `talking`, drops what a sentence started when its `again` comes, and does nothing that can't be undone until 1.2 s after `ended`.
- **What keeps its meaning is decided by the words, and then by a person,** with `--ask`. For the made-up speech that person was the executor.

**Amended by the planner after the code review, 27 Dec 2026.** Six faults, all mended, each with a test:

1. The first letter was lost if somebody spoke again just after the 1.2 s. Only `forget()` now clears what came before a voice.
2. After a gap in the sound, `ended` could be nearly as late as the end of the gap. The gap's quiet is now counted from its beginning.
3. A sentence said over music could be dropped unread, and music kept `talking` true. Clearness is now judged over a short stretch, in two steps. `talking` therefore comes up to 0.3 s after somebody begins, so there's a new `may_go_on`. **It replaces "until 1.2 s after `ended`" in the note above.**
4. A near miss that's also somebody else's name, part of it, or their near miss, is refused when the people file is read. The owner's folder still loads.
5. With no pauses noted, as in every real recording, cutting in is judged over all the sentences.
6. `agent-hear` says what wasn't tried, and that's never a pass: `--some`, fewer than 50 sentences of a kind, or less than 10 minutes of `nothing/`.

## Outcome

He hears, on made-up speech. `src/robin/agent/hearing.py` gives out what was said, with names put right and when it ended. `agent-fetch`, `agent-hear` and `agent-made-up` go with it. The numbers, what they can't show, and what to record are in `agent/README.md`, "Hearing".
**Every limit that can be tried without real voices is met,** the one on cutting in only as the note above says. The bar on real voices hasn't been tried, so nobody knows whether his hearing is good enough for adults or children.

## Verdict

**Accepted, 27 Dec 2026, on made-up speech only.** Whether it's good enough for the household can't be known before there are real voices and microphones. If it fails then, the escalation above applies.

- **Checked by the planner:** the 758 sentences and the 17 minutes of nothing, run again: 711 kept their meaning, none was cut in on, 0.36 s for half and 0.40 s 19 times in 20, and no words in the 17 minutes. All 65 rulings on meaning, read. Both commits, read.
  600,000 pieces of random sound with gaps, a clock that jumps, and pretend models: nothing broke, nothing was kept for longer than 17 s, and `talking` never stuck.
- **The code review found six faults,** all mended (see Notes).
- **Taken from the executor's report:** the 500 minutes of music, speech over music, very quiet speech, and the 50 lines of sabotage. The whole of `agent-sabotage` hasn't been run on this code.
- **`may_go_on` and `talking` are rules for order 40,** and are in its Notes.
