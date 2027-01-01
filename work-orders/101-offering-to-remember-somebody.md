# 101 — Offering to remember somebody: the mind's half of order 98

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 57, 98, 99, 100
Gate: none

## Review item

Order 98, which quotes the owner. It's split because the two halves belong to two components. Everything that's settled there holds here.

## Goal

He offers at the second meeting, asks for a yes, has the interface give the lesson, and keeps who was learnt and which adult said yes.

## Settled

- **The record has the list of visitors:** a number, the name, when they were learnt, whether a child, and which adult said yes and when. The number is drawn by chance. The row is written before `learn` is called, so no file can be there without one.
- **`may_know` is called when he starts, and whenever the list changes,** and the list is read again at least once a minute, because the page is another program. **If it can't be read, nothing is called:** the interface deletes the files of whoever isn't on it.
- **A name is only ever one person's,** among the household, its nicknames and the visitors. If it's taken, he asks for another way to call them.
- **Standing:** a name for the day of the lesson, then nothing until an adult says yes, and after 7 days without one the row goes. The days turn when his does, at 4 in the morning.
- **A visitor is never an adult to him,** in quiet hours or anywhere else, also if the page says that they aren't a child.
- **Trouble comes before the lesson.** Everything that's said in one is looked at for trouble first, `repeats` or not. If there may be any, the lesson is over at once and it's an ordinary turn. What only `repeats` a sentence and has none is neither answered nor written down.
- **The offer is Claude's to make, and the program says when it may:** somebody gives a name that he remembers from another day, who isn't learnt and hasn't said no. Once in a conversation, and never while anybody may be in trouble.
- **A no is remembered with the name,** and he never brings it up again. They may.
- **The yes comes from the person themselves, in a turn of their own, after he has said all of it:** that he keeps numbers and no recording, that a locked copy leaves the Mac, that an adult has to say yes, and that they can have it forgotten. The program checks that he has said that before it lets a lesson begin.
- **Forgetting somebody,** by the page or `agent-forget`, takes the row as well. `forget_visitor` takes only the row: what they told him stays, as the page says.
- **`LessonOver` joins `News` here,** and he says how it went in his own words.

## Your call

- How the offer and the four things are worded in his instructions.
- Whether the four things are checked by the words or by a small question to the checking model. By words first.

## Escalate if

- He can't be brought to say all four things without it sounding like a contract.

## Done when

- A test for each rule above, with a breakage for each, and somebody who didn't write it has looked for a way to have a voice learnt without a yes, or a cry for help lost in a lesson.
- Together with the interface's half, once, from "I'm Gran" on two days to her name on the third.
- Scenes with the real Claude, **of which the owner is asked the cost first:** he offers at the second meeting and not at the first, not in something sad or urgent, not again after a no, and a child's yes isn't an adult's.
- `agent/README.md`, the steps for a new Mac among them, and `pixi run check` passes.

## Do not

- Let Claude choose the sentences, or say them.
- Open the owner's own record with new code.

## Notes

**From Senses, 1 Jan 2027, with their half on main** (`2b2c0e5`):
- `pages(...)` takes `visitors=`, which makes a `Visitors` in a thread of its own. Until `starting.main` and `joined.py` pass one, that page doesn't exist.
- `Listed.by` is the adult's name and not their id, because the page shows it.
- `say_yes` and `forget_visitor` come only after a recent sign-in. `forget_visitor` goes first, and if it raises `Cant` no file is deleted.
- **Call `learn_no_more` whenever somebody may be in trouble, whether or not the mind began a lesson.** An adult may have begun their own on the page, and he'd go back to "Say each of these after me". That lesson gives no `LessonOver`.

## Outcome

Built, tried with the real Claude, and switched on.

- `src/robin/agent/guests.py` has the rules, `store.py` two tables (version 24), and `mind.py` and `living.py` what happens in a lesson. `agent/README.md`, "Visitors", and `decisions.md` 81.
- **Not as settled above:** how it went is a fixed line and not in his own words, and a no isn't noted, because he never offers it twice anyway. The five things are checked by words.
- **Both halves together:** `pixi run whole-him a-visitor`, in `test/whole_visitor.py`. On pretend hardware she says who she is on two days, he learns her voice with the real lesson, an adult says yes, and on the third day he's told that it's her.
- **A cold review found ten things,** all mended and each with a test. The worst: one misheard word ended any lesson in silence, and a cry for help could go unanswered if somebody spoke right after it. `test_joined_lesson.py` tries those with both halves together.
- **The seven talks with the real Claude,** three times each, and two of them four times more with a wording that was then given up. The lesson in them is pretended. He offered only when he should. `agent/README.md`, "In his body", has the figures.
- **They found one fault, which stays:** the second look takes about 1 plain yes in 12 for something that the adults should know, and then the lesson is refused. Four ways to tell it of the offer were tried, and each made it less watchful, or stopped more yeses. `decisions.md` 81.
- **A reviewer** of the first wording named the sentences that showed it. They're in `test/agent_looks.py`. All of it cost $1.19.

## Verdict

**Accepted, 1 Jan 2027** (the planner, who also did the work). I read all 29 talks. After a no he never offered it again, and he sometimes asked once more to be sure of a yes. `whole-him a-visitor` passes with the switch on. Not shown: the real Claude in the middle of a real lesson, and anything with a real voice or face.
