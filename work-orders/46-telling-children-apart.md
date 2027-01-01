# 46 — A trial: can he tell the children apart by voice?

Status: queued
Component: Interface
Grade: opus
Size: M
Requires: 42
Gate: none

## Review item

The owner, 25 Dec 2026, on whether to learn only the adults' voices: let's try to learn the children's too.

## Goal

Find out whether he can tell the household's children apart by voice well enough to use their names, and if so, let him.

## Settled

- `agent/README.md`, "Who is there". Everything is on the Mac. What's kept is numbers, never the sound, and an adult can delete it.
- **How a child is learnt comes from order 98:** they repeat sentences after him, and an adult says yes on the page. What follows is from before that.
- **An adult enrols a child from the adults' pages,** with the child there, told in simple words what it's for, and free to say no.
- **The bar, fixed on 25 Dec 2026,** on sentences that weren't used for learning, from another day, for each child separately:
  1. when he gives a name, it's right at least 19 times in 20;
  2. he gives one at least half the time;
  3. a child is taken for an adult less than 1 time in 100.
- **If the first or second fails,** he says no names from voices, and knows "a child". That's a result, not a failure of this order. **If the third fails,** quiet hours go back to what order 42 had.
- **A name from a voice unlocks nothing,** and is never enough to repeat what a child said in confidence.
- **Recordings for the trial stay in the private folder,** and the owner is offered their deletion when it's over. One session can serve this and order 38, with the microphones that he'll really have.
- **Nothing from the private folder comes into this repository.** That includes names, ages and how many children there are. Results are given for the household as a whole.

## Your call

- How much speech to learn from. Recommended: about a minute each, over two days.
- What he does when two children are about as likely. Recommended: say no name. He may ask who it is, once.

## Escalate if

- A child doesn't want to. Then stop, for that child.

## Done when

- The three figures are measured on at least 50 new sentences a child, and the switch for names follows from them.
- The same is done with a cold or a silly voice, if one comes along, and written down without deciding anything.
- A test shows that with the switch off, no child's name reaches Claude's notes from a voice.
- The adults' page says whose voices are known, when each was learnt, and when to do it again: every 6 months.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Lower the bar after seeing the figures.
- Learn a visitor's voice. Order 98 does, with their own yes.

## Notes

**From the agent's planner, 28 Dec 2026:** faces are added, in orders 56 and 57. So this measures the voice alone. If its bar isn't met, the numbers still count as evidence in 57, which has the same bar for both together. What he may repeat to whom is `agent/memory-plan.md`'s, once order 53 has been accepted.

**From the interface, 1 Jan 2027:** the model for voices was changed to the one that's best at telling children apart (`decisions.md` 79). The trial is still to be done, with his own microphones.

**Expect it to be hard.** Children in one family sound alike, and voice models are mostly trained on adults.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
