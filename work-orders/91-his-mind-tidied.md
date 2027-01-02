# 91 — His mind, laid out for the next person

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 69, 81, 83, 85, 86
Gate: none

## Review item

The owner, 30 Dec 2026, for every part before the review: "My belief in computer programming is that the core skill in the craft is seldom in figuring out how to tell the computer to do something but instead in using the logic of the code to clearly explain to the next person (maybe yourself in six months) why its doing what does."

## Goal

Somebody who has never seen `agent/` and `src/robin/agent/` can find where a rule is, read it by itself, and see why it's there. Nothing that he does changes.

## Settled

- **It's the last of the agent's orders before "it's done" under "For oversight".** The mind itself is order 86, which comes first because others build on it.
- **A reader who knows nothing of it comes first,** the planner's own choice of one read-only agent: it's given five questions of the kind that a reviewer would ask ("where is it decided that a phone rings?"), and says where it got lost. That's the list to begin with, and the same questions are asked again at the end.
- **`store.py` is the first suspect:** 2,885 lines, and it does the tables, their upgrades, and what each part asks of them. An upgrade that has once run on the owner's Mac never changes, not by a letter.
- **No change in what he does, says, asks of Claude or writes down.** The fingerprint of a pass stays the same to the letter. If a prompt could be clearer, it goes into the Notes and not into the code: changing one costs a pass.
- **Small commits, one idea each.** Each breakage moves with its rule and is still noticed. None is dropped.
- **Comments and documents give the reason for what's there now.** The story of how it came about is in `decisions.md` and in git.

## Your call

- What's worth doing. What's clear already is left alone, and "smaller" isn't the aim: a file of 800 lines that does one thing is fine.
- Whether `agent/README.md` is still one document. It has over 1,200 lines.
- The breakage list, `agent/sabotage.py`, has over 7,800 lines. It may be kept beside the rules in several files, if a rule is easier to find that way.

## Escalate if

- Something can only be made clear by changing what he does.

## Done when

- The reader's five questions are answered without getting lost, by one that hasn't seen the first answers.
- `pixi run check`, `test-all` and all of `agent-sabotage` pass, and both fingerprints are unchanged.
- A record from each earlier version is still upgraded to the same tables, to the letter.
- `CLAUDE.md` and `agent/README.md` fit what's there.

## Do not

- Mend a fault on the way without a commit and a test of its own.
- Touch what crosses in `between.py` without the interface's chat.

## Notes

**1 Jan 2027, the first reader** (a helper who had never seen it, with five questions: when a phone rings, who may hear a confidence, what "goodbye" does in the middle of an answer, how an old record is brought up to date, how long transcripts are kept). All five were answered. What it cost them, and what came of it:

- **Nothing said that an upgrade step may never change,** and no test would have noticed. `tables.py` has the steps and the rule now, and a test has the fingerprint of each.
- **The rule about confidences was the hardest:** SQL, Python and two prompts, and no page with the steps in order. `may_have.py` begins with the steps, and has all the SQL of it.
- **Three passages were wrong or led nowhere:** what goes with an old transcript (`nightly.py`), when the look for trouble is done, and where it says what stops him in the middle (both in the README).
- **"Rings" meant two things.** What sends the adults a message is `tells_from` now, and only what really rings is said to.
- **`memory.py` stays in one piece.** Looking things up and taking notes could be two files, but they share the rules for what's nobody's, and their limits are in his fingerprint by the file's name.
- **The README mixed rules with measurements and history.** The old results are in `agent/measured.md` now, word for word, and the README keeps the rule, the latest figure and what it can't show. It had three tables of files, and `beside.py` was in none. Now there's one, at the top, and a test that every file is in it once.
- **Taking notes is out of `mind.py`:** `noting.py`, in the same form as the dream's `night.py`.
- **Names that meant two things:** what's written all at once or not at all is `all_or_none` now, and `at_once` is only the quick rule about what silences him. What he has looked up is `LookedUp`, a look for trouble `_second_look`, and a picture `_takes_picture`.

**1 Jan 2027, the second reader** (another helper, the same five questions). All answered, from 7 to 12 files opened for each. What came of it:

- **A real gap, and no matter of tidiness:** nothing kept the record as it was before an upgrade. That's a change of its own, with `decisions.md` 85.
- **Five statements in the README were false,** mostly left from before he could tell who's speaking. They're corrected.
- **"Four gates" misled.** There are seven steps, three of them judged by Claude after the note is made, and in the same conversation only the last two count. `may_have.py` says so now, and its conditions are named for what they do: `KEPT_FROM_HIM`, `ONLY_FOR`, `IN_HIS_DAY`, `CAN_BE_FOUND`, `UNFLAGGED`. The SQL is the same, letter for letter.
- **Where is it decided?** The README has a table of eleven questions, with the function that answers each.
- **What a deletion takes, and what it leaves,** is one table in the README. `store.py` claimed that nothing is left.
- **"Goodbye" in the middle of an answer** goes through four files. The steps are at the top of `living.py`.

## Outcome

Done by the planner itself, at tier 1, 1 and 2 Jan 2027: 40d5c23 and 2ab6ca5, and a last look at the breakage list. What the two readers found, and what came of each, is in the Notes.

## Verdict

**Accepted, 2 Jan 2027,** by the planner, who also did it.

- **The second reader answered all five questions,** without having seen the first answers.
- **He's judged by exactly the same as before:** both fingerprints, typed to and in his body, are the same before and after each of the two commits. Nothing in an upgrade step has changed, and a test holds the fingerprint of each.
- **Every test there is passes** at 3c2012d, `test-all` with its 3,000 random runs included.
- **The whole breakage list was run on that code, 1,849 rules, and breaking 1,846 was noticed.** The other three are the worth of running it:
  - Two tests of a lesson couldn't tell the rule from its absence. One took it for an answer that his mouth was busy, and the other was content if he fell asleep a minute later. The rules themselves held.
  - The third breakage still named something that had gone from the code, so it broke nothing.
  - A fourth, found on the way, wasn't valid Python, so it had never tested anything.

  All four are mended, and noticed. The list wasn't run a second time as a whole, because only these tests and breakages have changed since.
