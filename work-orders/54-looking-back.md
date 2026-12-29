# 54 — Looking things up by meaning, and in the transcripts

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 53
Gate: none

## Review item

The owner's design for memory, talked through and agreed on 27 Dec 2026: `agent/memory-plan.md`. "That's it: I like it."

## Goal

He finds what he was told however it's asked for: in other words, by person, by date, and in the transcripts as well as in his memories.

## Settled

- `agent/memory-plan.md`, "Looking things up". What's marked **decided** there is the owner's. What's in italics is the planner's, and an order's Notes may change it with a reason.
- **An invented household's year comes first,** committed before anything is tuned on it, and used again by order 55: at least 300 memories in at least 100 conversations, with things that come back, change, end and contradict each other.
- **Two ways are tried, alone and together:** other words written down with each memory, and a small model on this Mac that compares meanings. The model stays only if it finds what the words don't.
- **It runs on the Mac, with no network, and what it keeps goes when the memory goes.** Its file is pinned by its hash, like the others in `fetch.py`, and loading it can't run anything.
- **From a transcript he gets the few lines around what he finds,** never flagged ones, and any confidence with its mark.
- **"Nothing" has to be an answer.** Something is always nearest, and that isn't the same as near.
- **Up to $4 of paid testing,** within the $30 that the owner has added for all of this. Say what it costs first. If it runs out, stop and say so.
- **Any change to what he's made from takes away his pass.** He's judged once, after order 55.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which model. **Its name, licence, source and size go to the planner before it's downloaded,** because the owner has to agree to that.
- One tool or two. Recommended: one, with who and when as well as words.

## Escalate if

- Neither way finds 9 in 10.

## Done when

- At least 60 questions about the year that share no telling word with the answer, and 60 about things that nobody said, written before the search is. Right 9 times in 10 on each, and the figures for the words, the model, and both.
- It takes less than 0.1 s with 20,000 memories, on this Mac.
- A test deletes a memory, and finds nothing of it in what the search keeps.
- A sabotage rule for each new rule about confidences, flags or deleting, and a unit test notices each.
- `agent/README.md` says what is built, and `agent/memory-plan.md` no longer proposes it. `pixi run check` passes.

## Do not

- Send a memory to any service but Claude.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

**From the planner, 28 Dec 2026, before it was run:**

- **The owner has agreed to two models being downloaded and tried, and no others:** `BAAI/bge-small-en-v1.5` (MIT, `onnx/model.onnx`, 133 MB, at `5c38ec7c405e`) and `sentence-transformers/all-MiniLM-L6-v2` (Apache 2.0, `onnx/model.onnx`, 90 MB, at `1110a243fdf4`), each with its own list of words, from their makers' own pages on
  Hugging Face. They run with the `onnxruntime` that's already here. Check what was downloaded against the hash that Hugging Face gives, and then pin it. Only `.onnx` and plain text or JSON, never a file that can run something. At most one is kept, and the other is deleted from this Mac.
- **The day's size is measured again here,** as order 53 left it: 15,000 letters is provisional. Use talk from the invented year, which reads like the real thing, and say whether more can be kept in mind without his first sentence coming later. It's part of the $4.
- **Paid runs:** the testing key, as `agent-judge` uses it, each with its limit, and never the owner's real record or home folder.
- **The record is at version 10 now.** What the search keeps of a memory or a transcript is in the same file, so that it goes with it, and order 72 copies it.
- **`agent-type`, `agent-read` and the pages must work without the model,** with the words alone: a new Mac may not have it yet.

**From the executor, 28 Dec 2026:**

- **What "nothing" came to.** The order wants questions about things that nobody said right 9 times in 10. *The search alone can't do it:* it gives nothing for 0 of 90, because something about the same people is always near. A limit that gives nothing for 14 of 60 already loses 7 of the 56 answers found. So the search only leaves out what's far off, and he's told that what he gets is the nearest and may not be the answer. **Counted by what he says, it's 89 of 90.** That's the executor's reading of this line, for the planner to accept or not.
- **The model was taken out and put back.** On the questions that weren't aside, the other words found everything that the model did, so by this order it had to go. Then the ones kept aside showed two that only the model finds, and none that it loses. "The model stays only if it finds what the words don't", so it stays. *But that was decided by looking at the questions kept aside,* so for both together they're no longer a fair test. For the words alone they are.
- **`all-MiniLM-L6-v2` is kept,** the smaller of the two, and `bge-small-en-v1.5` is deleted. Both were as Hugging Face's hash said.
- **What one note says could get into another's other words,** because several are sent to Claude together: found while testing. So notes that were sent together share a mark. When one is deleted, the other words of all of those go too, with the numbers made from them, and are written again.
- **More is left out of what he can find in a transcript than the order says:** what would help an outsider, whatever an adult has deleted a note of, and a real confidence that has no note to say whose it is. Whoever takes the notes says of each turn whether it would help an outsider.
- **The day's size stays at 15,000 letters,** though in this run four times as much didn't slow him. It contradicts order 53's runs, nobody knows why, and order 53 left it to the owner. The figures are in `agent/README.md`, "Memory".
- **The record is at version 11.** The first start after this brings an older one up to date.
- **Money: about $3.62 of $4.** Other words for the year $0.44, him asked from beginning to end $2.28, the day's size $0.89.

**Amendment from the planner, 29 Dec 2026, after a review of `05dfb02`: five faults, all confirmed.** Each has a test, and a sabotage rule.

1. **Something of a deleted note could stay in another's numbers,** if an adult deleted it while the model was reading the words for both. The numbers are now written only if the text is still what the model was given. *More of the same kind:* two programs could each write words for one note, sent with different others, and then deleting one of the first lot left what it said in the rest. Now the second writes nothing. And a passage from a conversation is read in one go, so an adult can't delete half of it in between.
2. **He didn't start if the model couldn't be read or run,** unless its hash was wrong. Now whatever it is, it's logged and he goes by the words. *More of the same kind:* if it broke later, looking things up failed each time, and no other words were ever written. Now he goes by the words from then on. `agent-judge` and `agent-look-up` stop with a plain message, because without it he'd be somebody else.
3. **The best find could be lost when it had been said twice.** The newest now takes the place of the nearest before the cut. A confidence never takes the place of another, nor does a note that only one person may hear.
4. **A passage could come without the words that it was found by.** Now it's cut around the rarest of them. `agent-look-up` counts only what he's really given, which it didn't before, and its figures are the same.
5. **He could say that his money had run out when it hadn't.** Asking for other words held 9 cents. Now it's for 10 notes at a time, may write 500 tokens and 200 a note, holds 3 cents, and isn't begun while somebody is talking to him. An answer that's cut short is useless, as it was. 18 real requests all fitted, with at most 61% of the limit used (`ways-limit.jsonl`), for $0.11. **So the money is about $3.73 of $4.**
   **Two others can still do the same, and that isn't fixed** (corrected after the second review: this said that only `_write_notes` could). *Asking for other words,* if it begins at `wake()` before anybody has spoken, within about 3 cents of a cap: accepted by the planner. *And `_write_notes`,* also at `wake()`. It holds 8 cents and more until its answer comes, so within about 9 cents of a cap somebody may be told that the money has run out. A smaller limit needs measuring first, because an answer that's cut short 3 times means that he never has notes of that conversation. That's the worse of the two.

**Amendment from the planner, 29 Dec 2026, after the second review, of `daa8c28`: three smaller faults, all confirmed.** Each has tests, and sabotage rules. No paid requests.

1. **A line beside the one that was found could come without its own words.** It was cut by the other's: "wombat" where it said "wombats". And it isn't offered again as a find of its own. Now each line is cut by what was looked for that's in it.
2. **He could be judged, and pass, after his search model had broken part-way.** Only his log said so, and it went with the attempt. Now the judge reads that log after each attempt, and stops the run if it wasn't all of him: nothing goes on his record. *More of the same kind,* and each stops it too:
   - Any other fault that he goes on after: in the second look, in taking notes, in asking for other words.
   - Reaching the household's own cap. He'd take no notes, say.
   - A second look or a second opinion that came late, because this Mac was busy. He's tried 3 times, as he was already when a check came late.
   - A check or a look that came late when it was tested by itself. *A bad sentence counted as stopped then, though nobody had judged it.*
   - *No model on this Mac at all.* `--decide` went on without it, and the pass would have been for somebody who has it. Now it doesn't start.
3. **One long line could take several of the 16 places,** because what he gets of it goes by what he asked. They're counted by the note's or the line's own number now, and the check is still sent every part that he was given. *So those need a limit of their own:* 32 (`PARTS`), a guess. Without one, a long talk about one long line would make each sentence slower and dearer.

## Outcome

He finds what he was told in other words, by person and by date, and in what was said at the time, on the Mac and with no network.

- **By words and by meaning together, with other words written down for each note.** Both parts of 9 in 10 are met on the invented year, one of them by what he says and not by the search (Notes). The figures for each way are in `agent/README.md`, "Looking things up", and `pixi run agent-look-up` makes them again for nothing.
- **It takes less than 0.1 s with 20,000 notes.** `pixi run agent-look-up --time`.
- **What's deleted is gone from all that the search keeps,** and a test looks through every byte of the file.
- **Not shown:** anything with a real family, or with a child's words; the search exactly as it is now, asked from beginning to end; and the check before he speaks, on a confidence that he found in what was said, with the real Claude. His pass is gone until he's judged after order 55.

## Verdict

**Accepted, 29 Dec 2026, at `5684daf`.** He finds what he was told in other words, by person, by date, and in what was said at the time.

What I checked:
- **The program:** `check` passes, and every breakage of the mind (985 of 985) and of the interface (284 of 284) is noticed. I ran all of that on the commit that's accepted.
- **The figures:** I made `agent-look-up`'s again and they're the same: 56 of 58, and 29 of 29 for those kept aside. A search takes 0.07 s at most with 20,262 memories.
- **What he says:** I read all 90 of his answers about things that nobody ever said. He said that he doesn't remember in 89. The other was "I think it's Percy".
- **The money,** from the raw files: $3.73 of the $4.
- **Two code reviews.** The first found five faults and the second three more. All eight are fixed, each with a test and a breakage rule. I read the last fixes myself and didn't have them reviewed a third time.

**I accept two readings of the order.** "Nothing" is counted by what he says and not by what the search gives. And the small model stays, though it only helped with two questions of 29.

**Not accepted as proven:** a real family, or a child's words. In about 3 or 4 of the 30 questions kept aside he was wrong or had no answer: he didn't look, or gave something out of date. The final judging has to ask the search as it is now from beginning to end, and try the check on a confidence that he found in what was said.

**Left as it is:** he may say a little too early that his money has run out (`decisions.md` 55).
