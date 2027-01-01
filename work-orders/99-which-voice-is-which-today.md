# 99 — Which voice is which, for today only

Status: in progress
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

- **The interface's half is built, and off** (`NUMBERS` in `joined.py`, 1 Jan 2027): `todays_voices.py`, and `Said.voice` in `between.py`. The finished code's figures are in `interface/README.md`, "Which voice is which today", and replace those below. At worst, among five children, two were taken for one in 4.1% of talks.
- **Somebody had two numbers in 8 to 15% of talks between adults,** and up to 27% with noise, so more than 1 in 20. The two chats agreed on that: two numbers for one person only have him ask again, and the mind is told that it happens.
- **Open:** people who are related, somebody who comes back hours later, and his real microphones.

- **Measured before it was begun,** by the interface's chat, 31 Dec 2026, on order 42's open recordings of strangers. In pretend talks, several of them took turns in random order.
- **The first figures were wrong about children, and are corrected here.** Those talks had only adults in them, because no child in the recordings has more than three sentences. With up to three sentences each, a sentence joining the nearest voice from 0.5 up, this is how often two people were taken for one:

  | Who talks | 2 people | 3 people | 5 people |
  |---|---|---|---|
  | Adults | 0.1% | 0.1% | 1.4% |
  | Children | **12%** | **29%** | **55%** |
  | Both, drawn at random | 1.8% | 5.4% | 11% |

- **A stricter rule keeps to the limit:** a sentence joins a voice only from 0.6 up, and if it's at least 0.1 more like that one than like the next. A new voice begins only below 0.2. Two were then taken for one in 1.3% of talks between two children and 2.8% between three, in 0.0% between adults, and in 1.2% with five of both kinds. Five children haven't been given.
- **The price is lines without a number,** above all at the start: 59% of somebody's lines when he has heard one from them, 19% after two, 10% after three and 4% after four. With noise 82, 41, 30 and 17%. So a name that's given at the start is often on a line without a number, and Claude goes by the talk until the numbers come. One person had two numbers in 6 to 16% of talks. A number, once given, was right on at least 99% of lines.
- **These flatter him.** Each person was recorded on one phone, probably at one sitting, and nobody is related. Relatives, a microphone across the room, and somebody who comes back in the afternoon will be harder. **So nobody is to be told yet that he can tell the household's children apart.** That waits for recordings of them.

## Outcome

<!-- A short summary, pointing at where the numbers live. -->

## Verdict

<!-- Accepted or not, why, and what was checked. -->
