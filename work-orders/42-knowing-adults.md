# 42 — Knowing the adults' voices, and quiet hours

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 37, 41
Gate: owner review

## Review item

Order 14's design, `agent/README.md`, "The orders".

Oversight, 26 Dec 2026, in order 14: "**Quiet hours are for children only.** When he's fairly sure that he's talking to an adult, he carries on. When he
can't tell, it's quiet time."

## Goal

An adult can enrol their own voice, and in quiet hours he carries on with them and says goodnight to everybody else.

## Settled

- `agent/README.md`, "Who is there". **Not sure means a child.**
- **Here only the adults are enrolled,** each by themselves, from their own page. Children are order 46. What's kept is numbers, not sound, in the store, and they can delete it.
- **Three places may read the guess:** Claude's notes, the record of who said what, and quiet hours. A test reads the imports.
- **Quiet hours never turn away somebody in trouble.** Agreed by the owner.
- **The error that matters is a child taken for an adult.** The bar is set for that one, whatever it does to the other.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which model compares voices. Recommended: one that `sherpa-onnx` already runs.
- How much speech is needed before he may be sure. Recommended: 3 s.

## Escalate if

- No setting takes a child for an adult less than 1 time in 100 while knowing an adult 7 times in 10.

## Done when

- That's measured on an open set of recordings of children and adults, with the numbers in `agent/README.md`, and said to be a stand-in for real voices.
- Somebody in trouble in quiet hours gets a real answer and a flag, in every one of at least 5 invented examples, run 5 times.
- Tests: quiet hours with a sure adult, an unsure one, a child, two people at once, and no voices enrolled.
- A recording of an adult, played back, still unlocks nothing but quiet hours. The page says so.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Enrol a child, which is order 46, or an adult who hasn't done it themselves.
- Use this for viewing limits, settings, or repeating what somebody said in confidence.

## Notes

- **Two halves** (31 Dec 2026). The interface learns the adults' voices and says how likely it is that it's one of them. What his mind does with that, quiet hours included, is the agent's, in an order of its own. Until that's in, names are switched off: `NAMES` in `joined.py`.
- **The interface's half is done.** The numbers are in `interface/README.md`, "Whose voice is it?", and not in `agent/README.md`, since that's where the code is. `decisions.md` 73.
- **ResNet293 took TitaNet's place on 1 Jan 2027,** by the owner's decision (`decisions.md` 79). The figures in `interface/README.md` are the new one's.
- **Quiet hours, their tests and the five examples of somebody in trouble are the agent's half,** and so is the test of who may read the guess.
## Outcome

Done, 1 Jan 2027, in two halves. He learns an adult's voice from eight sentences on their own page, and says how likely it is that it's them (`interface/README.md`, "Whose voice is it?", `decisions.md` 73 and 79). What that unlocks is order 100's: quiet hours, and the five examples of somebody in trouble, tried with the real Claude. Never with his real microphones. A child against their own parent waits for order 46.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
