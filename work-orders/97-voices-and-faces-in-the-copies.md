# 97 — Whose voice and face is whose goes into the copies too

Status: done
Component: Agent, with a small part for Interface
Grade: opus
Size: M
Requires: 42, 56, 72
Gate: none

## Review item

The owner, 31 Dec 2026: "Do those learnings go into the backup? (I think they should)", and yes to this: the numbers for voices and faces go into the sealed copies, and the photos stay out. It replaces order 72's "never copied: the numbers made from voices and faces", which was from before the copies were sealed.

## Goal

If the Mac is lost, he comes back knowing by ear and by sight everybody whom he knew the day before.

## Settled

- **Only the numbers, and whose they are.** No photo and no sound. If the program that makes the numbers is changed later, they can't be made again from a copy, and people have to be learnt again. The copy says which model they're from.
- **Never unsealed, not even on the way:** they go inside the same sealed file as the record, and not beside it.
- **Whoever has their voice or face forgotten is out of the copies too, at once,** as with a deleted memory: `store.to_purge`, and the page says the same about iCloud's 30 days.
- **People are told before they're learnt.** Wherever somebody teaches him, on a page or by talking (order 98), they're told that a sealed copy leaves the Mac each night. Nobody has been enrolled yet.
- **A copy without them is still a good copy.** A file with numbers that can't be read is told to the adults and never costs the night's copy of the record.
- **Put back, what's here isn't overwritten.** It's moved aside with the record.
- **Not copied, as before:** keys, sounds, photos, the map.

## Your call

- How they travel. Recommended: a table that's only in the copy, never in the record, with each file's name and what's in it, so that a copy stays one database that's checked as one. The interface says which files, through `joined.py`, and what's in them is nothing to the mind.

## Done when

- A test: he learns a voice and a face, the Mac is lost, he's put back in an empty folder, and knows both.
- A test: somebody's voice is forgotten, and it's in no copy. The same for a face, and with the folder out of reach.
- Tests: no such file, one that's damaged, and a copy from before this order.
- A sabotage rule for each rule above that a program can break. `agent/README.md`, "If the Mac is lost", says what's in a copy, and that nobody has to be learnt again. `pixi run check` passes.

## Notes

- 1 Jan 2027: the record is version 23. `Desk.forgotten(by)` is new, for the pages to call when they've deleted a voice or face. Until the interface does, those go from the copies the next night.
- The interface's part, for the Senses chat: call it, and tell people before they're learnt that a sealed copy leaves the Mac.
- 1 Jan 2027, the interface's part is done. After a voice, or a visitor, has been forgotten, the page calls `forgotten` and shows what it says. If it can't, the page says that the copies still have it until tonight. The voice page, the visitors page and `interface-faces` say beforehand that a sealed copy leaves the Mac, if the household keeps any. What a visitor is told before their yes is in orders 98 and 101. **Accepted:** `interface-faces --remove` doesn't call it. If the same person is added again that day, their older numbers stay in the copies until those go by age, at most five weeks.

## Outcome

`src/robin/agent/beside.py` finds the files and puts them back, and `elsewhere.py`, `copies.py` and `store.py` take them along. `decisions.md` 80 has the why, and `agent/README.md`, "If the Mac is lost", what's in a copy. 34 tests in `test_agent_beside.py`, one in `test_joined.py` that goes through the interface's own code from learning somebody to knowing them on a new Mac, and 25 breakages.

Somebody who didn't write it reviewed it before it was committed, and found six real faults, each shown by running the code. All are mended, with a test and a breakage for each that a program can break:

1. One wrong byte in a file of numbers could raise an error that nothing caught. Then no copy was made on any night, and a deletion didn't reach the copies.
2. Put back from a copy that had left out a damaged file, he took that person for forgotten the next night, and deleted every older copy.
3. Put back from a backup, he didn't know what the copies had, and could say that somebody was out of them who wasn't.
4. Nobody was told that somebody who had been forgotten by hand was back.
5. The message about a damaged file kept the person's id in the record for good.
6. The voice page and `interface-faces` still promised that the numbers never leave the Mac.

## Verdict

Accepted, 1 Jan 2027, by the planner, who wrote it. All the breakages about the copies were noticed, each by itself. Not tried: a real iCloud folder, a real voice or face, and the page's own call of `Desk.forgotten`, which the interface adds next.
