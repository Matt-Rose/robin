# 99 — Which voice is which, for today only

Status: queued
Component: Interface, with a part for Agent
Grade: opus
Size: M
Requires: 41, 42
Gate: none

## Review item

The owner, 31 Dec 2026: "how does he know which visitor is speaking after the initial interaction when they have introduced themselves?" He doesn't: until they've been learnt, everybody is "a person" on every line, and he has only what people say to go by. The owner said yes to this order the same day.

## Goal

Somebody tells him their name once, and he knows which lines are theirs for the rest of that day, without having learnt their voice for good.

## Settled

- **Voices that he hasn't learnt are told apart by number,** "voice 1" and "voice 2", in the order in which they came. A label goes with each line, with how sure it is.
- **Claude puts the names to them,** from what's said: "I'm Gran" was voice 2. The program never decides that by itself.
- **Only in memory.** The numbers of such a voice are never written to a file or a copy, and are gone when he's switched off or when the day ends at night, whichever is first.
- **In the record there's only the name that somebody was given,** and that it came from what was said and how it sounded.
- **He may offer to remember somebody for good,** the second time that they meet: order 98.
- **It's a help for conversation, and never proof.** It lets nobody hear a confidence again, and makes nobody an adult.
- **Two numbers may be one person, and Claude is told so.** A number hardly ever covers two people, but one person may get two. The same name given to both puts that right.
- **The number is never in the place of a name.** It crosses in a field of its own, and `who` stays "a person". Otherwise `who.py` would take "voice 1" for somebody who may hear a confidence again. A test on each side.
- **In doubt it's "a person".** Too short, over his own voice, or like two of them: no number.

## Escalate if

- On recordings, two people who aren't related are taken for one more than 1 time in 20, or one person for two so often that he'd keep asking.

## Done when

- Measured on open recordings with two, three and five people who take turns, children among them, with sentences of 1.5 s, 3 s and longer.
- Scenes with the real Claude, of which the cost is asked first: two visitors who introduce themselves, one who comes back in the afternoon, one who never says a name, and one who gives another's name for fun.
- A test that nothing of such a voice is in any file. `pixi run check` passes.

## Notes

- **Measured before it was begun,** by the interface's chat, 31 Dec 2026, on order 42's open recordings: 167 people, about a quarter of them children, sentences of 1.5 to 5 s. In 1,500 pretend talks of each kind, 2 to 4 strangers in random order said up to 5 sentences each. A sentence joined the nearest voice from 0.5 up.

  | | A new voice below 0.3 | with noise | A new voice below 0.2 | with noise |
  |---|---|---|---|---|
  | Talks where two people were taken for one | 0.3 to 1.4% | 0 to 1.5% | not given | not given |
  | Talks where one person got two numbers | 9 to 19% | 26 to 43% | 7 to 8% | 8 to 13% |
  | Sentences left as "a person" | 9 to 11% | 21 to 23% | 14 to 24% | 28 to 35% |
  | Sentences under somebody else's number | 0.1 to 0.2% | 0.1 to 0.2% | 0.1 to 0.2% | 0.1 to 0.2% |

- **These flatter him.** Each person was recorded on one phone, probably at one sitting, and nobody is related. Relatives, a microphone across the room, and somebody who comes back in the afternoon will be harder. Five people haven't been tried.
- **The planner prefers 0.2:** "a person" is honest, and a second number for the same person misleads.

## Outcome

<!-- A short summary, pointing at where the numbers live. -->

## Verdict

<!-- Accepted or not, why, and what was checked. -->
