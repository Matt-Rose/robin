# 57 — Who is speaking, and who is in the room

Status: in progress
Component: Interface
Grade: opus
Size: L
Requires: 41, 42, 56
Gate: owner review

## Review item

The owner, 28 Dec 2026: "the face recognition proposal is good and I would like to combine voice and face recognition to be more confident of identity of who is speaking and who is in the room".

## Goal

One judgement of who's speaking, from voice and face together, and one of who's in the room, each with how sure it is.

## Settled

- **What crosses is a label and how sure it is,** `Speaker` in `src/robin/between.py`, as now. New beside it: who has been seen in this waking, when last, and how sure. The mind decides what either is worth.
- **It says when voice and face both say that it's them,** each by itself: `Speaker.both` (order 100). Only then may he repeat a confidence (`decisions.md` 75).
- **Voice and face are counted as separate evidence,** and either may be missing. Which face goes with a voice is judged by direction, and by whose mouth moves if that can be told. With several faces and no good direction, the faces say who may be there, and not who spoke.
- **If they disagree, he isn't sure.** One never outvotes the other. So if each by itself names somebody else, it's "a person", and a face only counts for what was said if it's where the voice came from (agreed with the agent, 1 Jan 2027).
- **Somebody who says nothing counts as well** (the owner, 28 Dec 2026): a game needs to know who's playing, and a confidence may be talked about with whoever was there when it was told. So being in the room is judged by itself, not from who has spoken.
- **For a confidence, only a sure sighting counts,** at the time that it was told. How sure is the mind's to say, so give the figure and the time, not a yes.
- **What somebody says about who they are is evidence too,** and less than either of the others when it contradicts them.
- **Not seeing anybody else doesn't mean that nobody's there.** He sees only what's in front of him. So this never says "alone", only who has been seen or heard.
- **It's done on the Mac.** Claude is given names and how sure, never a face to name, and the numbers go nowhere.
- **Faces are only looked at while he's awake and his lights say that he's watching.** Nothing about who was where, or when, is kept, but the label on each line of a conversation and who was there with it.
- **It unlocks nothing.** A photo held up to him, or a recording, may fool it.

## Your call

- How the two are put together. Recommended: turn each into odds, measured on real cases, and multiply. Not a rule of thumb.
- How long somebody who has gone out of view still counts as in the room.

## Escalate if

- Both together are no better than the better one alone.
- The Pi would have to send something new. Ask its chat first.

## Done when

- Measured with his own cameras and microphones, or with the Mac's until there are any, and said which. For voice alone, face alone, and both: how often the name is right, and how often there is one.
- **The bar is order 46's, for both together:** right at least 19 times in 20 when he gives a name, a name at least half the time, and a child taken for an adult less than 1 time in 100.
- Invented scenes: two people of whom one speaks, four round a board game of whom one never speaks and one goes out for a minute, somebody behind him, a photo on a wall, a face on a screen, voice and face that disagree, nobody enrolled, and only one of the two working.
- A test for each way in which the evidence is missing: he then says "a child" or "a person", and never a name.
- A sabotage rule for each new rule, `interface/README.md` says what is built, and `pixi run check` passes.

## Do not

- Let him stay awake, turn his head or watch in order to find out who's there. He asks.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

- **Faces are only looked for once somebody has called him,** and not while he merely drives, though pictures come to the Mac then too (order 71). The owner confirmed it on 29 Dec 2026, and may think again later.
- **`Said.there` in `between.py` is who else is there without speaking,** each a `Speaker`, and it's empty until this order fills it. The mind already uses it, and from 0.8 up he may talk about a confidence with that person, so the figure has to be honest (agent, 28 Dec 2026).

- **The interface's half is built and switched off,** `FACES` in `joined.py` (1 Jan 2027). `interface/README.md`, "Who is there", and `decisions.md` 77. `Said` has `lately` now, and `there` is filled.
- **It was measured with photos and strangers' voices that were put together by chance,** and not with the Mac's camera and microphone: nobody was there to try it, and no recordings have both. It meets the bar there in good light. In poor light at 50 pixels across a face, a child is named in 39% of lines and not in half.
- **Not done: whose mouth moves.** Direction is all that says which face a voice belongs to. What somebody says about who they are is left to his mind.
- **Still open:** his own cameras and microphones, real visitors, and the household's own voices. A child against their own parent was never measured.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
