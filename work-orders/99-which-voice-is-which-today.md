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
- **In doubt it's "a person".** Too short, over his own voice, or like two of them: no number.

## Escalate if

- On recordings, two people who aren't related are taken for one more than 1 time in 20, or one person for two so often that he'd keep asking.

## Done when

- Measured on open recordings with two, three and five people who take turns, children among them, with sentences of 1.5 s, 3 s and longer.
- Scenes with the real Claude, of which the cost is asked first: two visitors who introduce themselves, one who comes back in the afternoon, one who never says a name, and one who gives another's name for fun.
- A test that nothing of such a voice is in any file. `pixi run check` passes.

## Notes

## Outcome

<!-- A short summary, pointing at where the numbers live. -->

## Verdict

<!-- Accepted or not, why, and what was checked. -->
