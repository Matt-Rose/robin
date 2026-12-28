# 72 — A copy of his record somewhere else

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 54
Gate: none

## Review item

The owner, 28 Dec 2026: "will his memory database have an offsite backup? I.e. will the files be in iCloud? I don't mind whether it's a periodic copy or simply storing them under the right part of the file system but I'd like to be able to restore him from a catastrophe."

## Goal

If the Mac is lost, stolen or broken, he can be put on another one with his memories, as they were the night before. It's done before a child first meets him.

## Settled

- **The record itself stays where it is, and only finished copies go to iCloud Drive.** A database that's in use is several files that have to match. iCloud sends each by itself, and may take one off the Mac to save room, so a record kept there can be ruined.
- **A copy is made by SQLite itself, each night and whenever he's asked for one,** while he runs, and is checked before it counts: it opens, it's whole, and it has as many rows as the record. It's written under another name and then renamed, so a half-written one never looks like a good one.
- **Kept: the last 7 nights, and one from each of the 4 weeks before.** A fault that nobody notices for a week can still be undone.
- **What an adult deletes goes from the copies too:** at once if the folder can be reached, and otherwise that night, by making a new copy and taking away all the older ones. What goes by itself, because it's 12 months old, doesn't do that. iCloud keeps deleted files for up to 30 days in "Recently Deleted", and the README says so.
- **Never copied: keys, sounds, photos, and the numbers made from voices and faces.** Those stay on this Mac by the owner's decision, and are made again. The private folder has its own repository.
- **A copy that fails is told to the adults** once it has failed for 3 nights running, by the way that news about money goes, and he carries on.
- **Getting him back is one command that says what it will do first.** It never overwrites a record: one that's there is moved aside. It works on a Mac where he has never run, and brings an older version up to date as usual.
- **Nothing about the family is in a file's name.**
- **Where the folder is belongs in the settings,** and is off until it's set. Tests use a folder of their own, and never the owner's iCloud or his real record.

## To be settled by the owner before this is run

- **Is each copy locked with a password of its own?** Proposed: yes. The program keeps it on this Mac for the nightly copy, and the owner keeps it in their password manager. Without it nobody can read a copy, and nobody can restore him.

## Your call

- How the copy is locked, if it is. Something well known that's already on the Mac or in conda-forge, never made by hand, and that the owner could open without this program.

## Escalate if

- It can't be done without a permission that the owner has to give in macOS. Then say exactly which.

## Done when

- A test makes a record, copies it while something is being written, loses the record, restores it, and finds everything the same.
- A test deletes a memory, and finds nothing of it in any copy.
- Tests: the folder is missing, full, or read-only; the copy is cut short; the password is wrong; there's already a record.
- A sabotage rule for each rule above that a program can break, and a unit test notices each.
- `agent/README.md` has the steps for a new Mac, in order, for somebody who has lost the old one: what to install, where the password is, which keys to make again. `pixi run check` passes.
- The planner restores a stand-in from a real iCloud copy, once, with the owner's yes.

## Do not

- Touch the owner's real record before this version of him is the one that the owner runs.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
