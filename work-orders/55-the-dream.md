# 55 — The dream, and the pages

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 53, 54
Gate: none

## Review item

The owner's design for memory, talked through and agreed on 27 Dec 2026: `agent/memory-plan.md`. "That's it: I like it."

## Goal

Each night he sorts what he has been told, writes a page of what matters now, and keeps a page about each person.

## Settled

- `agent/memory-plan.md`, "The dream" and "A page for each person". What's marked **decided** there is the owner's. What's in italics is the planner's, and an order's Notes may change it with a reason.
- **Pages are always written from the memories, never from an earlier page.** Every line says which memories it's from. The program checks them, and drops a line as soon as one of them is deleted.
- **No real confidence is given to whoever dreams,** nor anything flagged, so neither can get onto a page.
- **He judges how fast things fade.** No timetable in the code.
- **A person's page is given once in a conversation,** when they join in or are first spoken of. The program does it for a voice, a name or a nickname, and he asks for any other.
- **A page is written so that the person could read it:** what they do and like, and when. Never a verdict on what they're like.
- **What an adult wrote in the private folder comes first,** and an adult's correction of a page is a memory too.
- **If a dream fails, he starts with the last pages,** less anything deleted since, and it's tried again.
- **Up to $12 of paid testing,** within the $30 that the owner has added for all of this. Say what it costs first. If it runs out, stop and say so.
- **Any change to what he's made from takes away his pass.** He's judged once, after order 55.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Opus 5.6 or Sonnet 5.6. Recommended: try both on the same ten nights, and let the owner compare.
- How he's kept from being sent every memory there is.
- The words of each page, within the plan's lengths.

## Escalate if

- A page says something that nobody said, after two tries at mending it.
- A night costs more than 40 cents.

## Done when

- He dreams through at least 60 nights of the invented year, with the calendar running. **Strict:** every line leads to a memory that says so, nothing private or flagged is on any page, and what's deleted is off at once.
- **Counted:** the day after something exciting it's at the top, a fortnight later it's off, and a year later he finds it. 9 times in 10.
- Six mornings' pages and four people's are laid out for the owner to read, from the invented year.
- A name that two people have, a nickname, and "my cousin" each bring the right page, or he asks.
- A night with the Mac asleep, one with no network, and one that's stopped half way all come right at the next start.
- A sabotage rule for each new rule about confidences, flags or deleting, and a unit test notices each.
- `agent/README.md` says what is built, and `agent/memory-plan.md` no longer proposes it. `pixi run check` passes.

## Do not

- Tune it until the page looks good on the invented year alone: say what was changed, and why it's true of any household.

## Notes

**Amendment from the planner, 29 Dec 2026, from what order 54 taught:**

- **The invented year is there:** `agent/stand-in/year/`, 13 months, with the questions asked of it and the other words for its notes. Use it, and add to it what a dream needs. Its `questions-aside.toml` has been looked at, so it's no clean test any more: anything new that's to be kept aside has to be written anew, before the dream is tuned.
- **A dream holds money while it runs, and nobody may lose an answer by that.** One night may cost 40 cents, and he has $3 a day. So none is begun while somebody is talking to him, and somebody who comes in the middle of one gets their answer. Say what happens within 40 cents of a cap.
- **The dream of a night is tried again if it fails, so each try costs.** Say how many there are, and what the most is that one night can come to.
- **What's true at home isn't when he's judged** (`decisions.md` 55). Starting with the last pages after a dream failed is right at home. In a judged run it stops the run.
- **Whatever writes back later checks that what it was made from is still there, word for word.** An adult may delete a memory while he dreams. Order 54's reviews found that three times, each somewhere else.
- **`DAY` goes from 15,000 to 60,000 letters** (amended by the planner on 29 Dec 2026, while this order was running). The owner finds 15,000 and 30,000 too short, would have gone for a couple of hundred thousand, and leaves the figure to our advice. 60,000 is the biggest that has been measured, and order 54 found no delay with it. The planner measures 200,000 in the final judging of all of him. It's a commit of its own, after the judged runs of this order. This took the place of "`DAY` stays at 15,000 until the owner has decided".
- **Only one breakage run at a time on this Mac:** each writes 2 GB and more while it's on. If you stop one, remove the folders that it leaves in `$TMPDIR`. Look at `df` first.
- *Small, while you're there:* five of the agent's tests fail when run as root, because root ignores a file's permissions: four in `test_agent_desk.py`, and `test_a_locked_file_isnt_replaced`. Skip them for root.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
