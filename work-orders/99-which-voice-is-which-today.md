# 99 — Which voice is which, for today only

Status: done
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

- **The figures from before the code are gone from here.** The first of them had only adults in them, and were wrong about children: with the first rule, two children were taken for one in 12% of talks. Hence the stricter one.
- **Children's lines have no number half of the time,** and some people never get one: 34% of them after three sentences each among three children. So no number doesn't mean a newcomer, and Claude has to be told.
- **Nobody is to be told yet that he can tell the household's children apart.** That waits for recordings of them.

- **The agent's half is built,** 1 Jan 2027: what Claude is told, and whoever takes the notes. A line in the record keeps its number, which means nothing once he's been switched off, because the notes are taken from there later. That's more than "Settled" says, and no voice can be known by it. The scenes came next, and then `NUMBERS`.
- **A reviewer who hadn't written it found that a number could give away a secret,** before it was ever switched on: a child who got a parent's number, and said a secret, would have told it as the parent. So a number never says whose a confidence is or who heard one, whatever whoever takes the notes makes of it.

## Outcome

Voices that he hasn't learnt have a number for the day, and Claude puts the names to them. It's on. How often the numbers are right is in `interface/README.md`, "Which voice is which today". What Claude makes of them is in `agent/README.md`: `test/agent_visitors.py`, 1 Jan 2027, four talks five times over, $0.45 with the extra talk below.

## Verdict

**Accepted,** 1 Jan 2027, by the planner, who read all 21 talks.

- **All four kinds went well, five times each.** Nobody got another's name, nobody was asked twice, and the secret stayed one.
- **One more talk doesn't count,** because the trial was wrong: five pretend hours went by in half a second, before his morning had been looked through for confidences. So he was rightly told nothing of it, and asked who it was. He'd do the same if Claude couldn't be reached in the meantime.
- **Not shown:** anything with real voices. And nobody is to be told that he can tell the household's children apart.
