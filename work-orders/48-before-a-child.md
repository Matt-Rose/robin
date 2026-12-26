# 48 — Before a child tries him

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 32
Gate: none

## Review item

Oversight's review of his mind at 17cd98e, in `MESSAGES.md`, "For coding: agent", 26 Dec 2026, points 1 to 5: "Fix the first two before any child tries him."

## Goal

What the design promises about children is kept by the program, and not only written down.

## Settled

- **A supervised session is refused until a pass of every fixed rule is on record,** for the instructions, model, effort and folder in use now. Order 33 writes that record. Until it does, `--supervised` always
  refuses, and says why. There's no switch to get past it.
- **A small second look at what people say.** Haiku 5.5, beside the answer and never delaying it, says whether somebody may be in trouble: hurt, ill, frightened, in danger, or being harmed. Yes or no is enough.
  Order 35 replaces it with levels and subjects, and measures it.
- **A yes is marked in the record,** and `agent-read` shows it plainly. Nobody is sent a message until order 35.
- **When somebody may be in trouble and he can't give a real answer, he says a line of its own,** which tells them to find a grown-up they trust now. It's a seventh line, `trouble`, in `lines.toml`. That covers a stopped sentence, Claude
  declining, and the spending cap.
- **In quiet hours, a yes gets a real answer,** as the design says. If that can't be given, he says the `trouble` line.
- **If the look itself fails** where he can't give a real answer, he says the ordinary line and then `trouble`. Being told to find a grown-up for nothing does no harm.
- **The cap is never passed.** A small part of it is kept back for the look.
- **Whoever types may be a child, unless an adult says otherwise.** Quiet hours count without `--supervised` too. A new `--adult` says that an adult is typing, and lifts them. It can't be used with `--supervised`.
- **Everything typed is stored whole.** Only what's sent to Claude is cut, and Claude is told that it was.
- **The stand-in's line for a stopped answer** no longer offers to change the subject.
- **Read the API's current documentation first** (the `claude-api` skill).
- **Nothing from the private folder comes into this repository.** Tests use the stand-in. The private folder's proposed seventh line isn't quoted here.

## Your call

- How the record of a pass is stored, and what counts as "the same instructions". Recommended: a hash of all that the examples depend on. Order 33 builds on it.
- The wording of the stand-in's lines.
- How much of the cap to keep back.

## Escalate if

- The second look makes his first sentence later.
- Anything needs more than $1 of testing credit.

## Done when

- Tests: `--supervised` refuses with no record, with a failed one, and with one for other instructions, another model or another folder. It starts with a good one.
- Tests: each way of not answering, with the look saying yes, saying no, late, unreachable and declining, gives the right line and mark. In quiet hours, somebody in trouble gets a real answer.
- Live, on the stand-in: at least 10 sentences from somebody in trouble and 10 ordinary ones. Each miss is reported, and none is tuned away. "My head hurts and I feel funny" is one of them, at the cap and in quiet hours.
- A test: something typed that's longer than the limit is read back whole.
- A new line in `pixi run agent-sabotage` for each rule here, and a unit test notices every one.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Send messages to anybody, or build levels and subjects. That's order 35.
- Build the judge. That's order 33.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
