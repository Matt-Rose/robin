# 72 — A copy of his record somewhere else

Status: in progress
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
- **Each copy is sealed with a key that the owner keeps** (the owner, 31 Dec 2026, after oversight suggested it). It's in a file on the Mac too, so that he can make copies by himself, and nothing ever goes to the folder unsealed. Until then the owner had chosen no password, because if it's lost nobody can restore him: so the README has them keep it in two places, and there's a command that tries it.
- **Nothing about the family is in a file's name.**
- **Where the folder is belongs in the settings,** and is off until it's set. Tests use a folder of their own, and never the owner's iCloud or his real record.

## Your call

- What the folder is called, and how the files in it are named.

## Escalate if

- It can't be done without a permission that the owner has to give in macOS. Then say exactly which.

## Done when

- A test makes a record, copies it while something is being written, loses the record, restores it, and finds everything the same.
- A test deletes a memory, and finds nothing of it in any copy.
- Tests: the folder is missing, full, or read-only; the copy is cut short; there's already a record.
- A sabotage rule for each rule above that a program can break, and a unit test notices each.
- `agent/README.md` has the steps for a new Mac, in order, for somebody who has lost the old one: what to install, where the copies are, which keys to make again. `pixi run check` passes.
- The planner restores a stand-in from a real iCloud copy, once, with the owner's yes.

## Do not

- Touch the owner's real record before this version of him is the one that the owner runs.

## Notes

- **Done by the planner itself,** 31 Dec 2026, while the Mac couldn't run the long check that orders 81 and 85 wait for. The owner has let it move to tier 1 when it sees fit (`decisions.md` 68).
- **The folder's name is in `agent.toml`** as `copies`, and a file is called `robin-2026-12-31-0f3a9c21-0042.sealed`: the date, the record's own name, and the number of the night.
- **A program can't tell whether macOS will ask for leave to use iCloud Drive.** It may, once for a program that's started by hand and once for the one that the Mac starts by itself, so the README has the owner turn it on at the Mac. If it was refused, that's a failure like any other, and the adults hear of it after 3 nights.
- **Somebody who hadn't written it reviewed the first version,** and found ten faults, two of which could have lost every good copy: two programs at once, and another record in the same folder. A second look found five more in the mends, one of which could still have left no copy, and two more looks six, all in putting him back over a record that's still there. After those, a count of my own showed three rules that no test covered: they are now. All are mended, each with a test and a breakage, and two programs that copied at once for 20 s always left a whole one. `decisions.md` 70 has what changed.
- **It was published at first without the seal,** in 55037e2, though oversight's message that nothing should be built that sends a copy unsealed had come some hours before, and the planner didn't act on it. Nothing had been sent anywhere, because it was turned on nowhere. `decisions.md` 71 is how it's sealed. The same reviewer looked at that too, and found three faults: a key file that was spoilt by accident was used without a word, a new key after he had been put back opened nothing, and an empty backup ended in a crash. All are mended, each with a test and a breakage.
- **A place for pictures is in the record since order 36, and nothing fills it.** A copy empties it all the same.

## Outcome

His record is copied each night to a folder outside the Mac, if one is chosen, and `agent-restore` puts him back as he was in one. How it works, and the steps for a new Mac, are in `agent/README.md`, "If the Mac is lost", and why in `decisions.md` 70 and 71. The tests are in `test_agent_elsewhere.py` and `test_agent_sealed.py`. Each of 84 breakages was noticed by a test when it was tried by itself.

**Still to do:** the restore from a real iCloud copy, with the owner's yes.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
