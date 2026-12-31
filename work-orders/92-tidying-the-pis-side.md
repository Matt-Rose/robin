# 92 — Tidying the Pi's side before the review

Status: done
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

**Read, all of his files, and what was found:**

- **`faults.py`: changed.** It decided what goes together by looking for the sentences that people read, so rewording one could have broken it. It now goes by the symptom's own name.
- **`test/fake_body.py`: divided,** like `body_sim.py`. The network and the parrot are in `fake_mac.py`, and his face in the terminal in `fake_screen.py`.
- **`neck.py`, `sound.py`, `update.py`, `voice.py`, `wire.py`, `updater.py`: only comments,** which the formatter had split over several lines.
- **`body/README.md`:** its status was from order 23, it didn't say that the delay's target was missed, and its table lacked eight files.
- **Left alone, because they read well as they are:** `symptoms.py`, `face.py`, `eyes.py`, `wake.py`, `drive.py`, and what `sound.py`, `voice.py`, `neck.py`, `update.py` and `updater.py` do. `updater.py` stays one file of 600 lines, because it has to run by itself from the card. `wired.py` is long, but it's one check after another, in the order in which a person does them. `sabotage.py` is a list.

**A mistake of this order's first move, mended in a commit of its own:** `body-sabotage` begins with a row that breaks nothing, to see that the tests pass. It "replaced" `import ssl` in `gate.py`, which had moved to `tls.py`. So that row failed from cd7afb8 on. It didn't hide anything: each broken rule was still tried.

**The rewrite of the gate's verdict lost a broken rule's only witness.** "Being out opens his ears" had been noticed by luck, in another rule's test. It has a test of its own now. So has "sent from before his name", the rule that nothing said before it leaves: with the
rule in one place, his words' own test could no longer see it break, and only a test about the lidar did.

**Found on the way, and mended by itself:** `try-card` and `try-update` said PASS when `--only` matched none of their
trials. They now refuse, and list the names.

## Outcome

Done, 31 Dec 2026. `main.py` reads as the list of what happens in each round, and its other jobs have files of their own. So do the
encrypted connection, and each part of the simulated and the fake body. Three rules that were written twice are written once.
`body/README.md`, "Where things are", names every file.

**Shown by:** 300 random runs, 100 of them drives, send the same as before to the Mac, to the head and between his programs, byte for byte.
On 480 random histories the list of what's wrong with him is the same too. 572 of 572 breakages noticed. `check` and every slow
test pass, and so do `try-card`, with 100 power cuts, and `try-update`, with 50. In `try-card` a download broke off, so his
tests on Linux were run again by themselves, and passed. Nothing here has run on a real Pi.

## Verdict
