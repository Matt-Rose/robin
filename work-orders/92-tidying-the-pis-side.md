# 92 — Tidying the Pi's side before the review

Status: queued
Component: Pi's side
Grade: opus
Size: L
Requires: none
Gate: none

## Review item

The owner, 30 Dec 2026, to every chat, before it says that its part is ready: a code smell and refactoring pass, "like army recruits tidying barracks before the drill sergeant comes round for inspection". "There's been a huge amount of really good work over the last couple of weeks in the repo but there are bound to be things that, in hindsight, could be more clearly laid out." The core skill is "using the logic of the code to clearly explain to the next person (maybe yourself in six months) why its doing what does".

## Goal

Somebody who has never seen the Pi's side can read it from the top and follow it. Nothing that he does changes.

## Settled

What a first reading found, the worst first:

1. **`main.py` does several jobs.** One class of 490 lines makes the decisions, runs the cameras and stills, works out what to say about his wheels and head and how often, and talks to the head. It has been mended 22 times, more than any other part of his program. The jobs become files of their own. The loop stays in one place, and reads as the list of what happens in each 10 ms.
2. **`gate.py` holds two things:** the decision about what may leave, and the encrypted connection that it leaves by. The second becomes `tls.py`. The test that nothing else can open a connection stays as strict, and names the new file.
3. **One rule in two places:** which light a still needs (`Picture.sign` and `_still_sign`), when a sound may leave (`Attention.may_hear` and `Gate._verdict`), and what each side may send (the types at the end of `wire.py`, and lists in `gate.py` and `mac.py`).
4. **`test/body_sim.py` is 1,000 lines:** the network, the Mac, the devices, the listener and the world. The listener judges everything else, so it has to be the easiest to find and to read.
5. **Comments that went stale,** such as cameras that "come with work order 24", and pointers to an order where the reason belongs.

The order in which things happen in one tick is part of what he does. So is what's sent, and when.

## Your call

- The rest of his files haven't been read for this yet: `symptoms.py`, `faults.py`, `updater.py`, `update.py`, `wired.py`, `face.py`, `sound.py`, `wake.py`, `fake_body.py`, and the README. Read each, and change it only if it gets clearer. Write below what was found, and what was left alone and why.
- `body/sabotage.py` is long, but it's a list. Leave it as one, unless a move makes it worse.

## Escalate if

- What crosses to the Mac or to either controller would have to change: agree on it with that chat first.

## Done when

- `pixi run check`, `test-all` and all of `body-sabotage` pass, with no fewer broken rules than before (570).
- 200 random runs of the simulator do the same before and after, byte for byte: what's sent to the Mac, and what the head is told.
- `try-card` and `try-update` pass, if anything that they cover was touched.
- `CLAUDE.md` and `body/README.md` name the files as they now are.

## Do not

Change what he does, or a number. Mend a fault in the same commit as a move: it gets its own. Edit another chat's files without asking. Weaken a test, or drop one, to make a move easier.

## Notes

## Outcome

## Verdict
