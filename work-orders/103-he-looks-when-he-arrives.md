# 103 — He looks again when he has arrived

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 83
Gate: none

## Review item

The owner, 1 Jan 2027, when told that order 83 leaves out errands of several steps: "Would "can you find The Hobbit" on that bookcase? Count as a two step errand if he had to move closer in order to see the spines?"

## Goal

Somebody asks him something that he can only answer from closer by. He goes, looks, and answers, and nobody has to ask twice.

## Settled

- **Not before the deep review** (the owner, 1 Jan 2027).
- **Arriving belongs to the same request.** When he gets there, or as far as he can be sure, Claude gets one turn of its own, with what was asked and how the trip ended, and may take a picture and answer.
- **Only while whoever asked is still in that conversation.** If it's over, if somebody has silenced or stopped him, if anybody has spoken since about something else, or in quiet hours, he only says that he's there, as now.
- **At most two trips for one request.** So he can't creep through the house by himself.
- **Somebody who speaks comes first,** as with what he says while he sees no way (order 85).
- **It's no errand.** Going away from whoever asked and coming back to tell them stays out. So does setting off by himself.
- Every rule about pictures, driving, trouble and quiet hours stays as it is.

## Your call

- Whether it's a turn like any other, or like the remarks of `remark.py`. A turn has the conversation, which this needs.

## Done when

- With the real Claude: "go and see what the cat's doing", "can you find The Hobbit on that bookcase?" with the book there and with it gone, and somebody who walks off while he's on his way. Ask the owner about the cost first.
- **If he can't find something, he says where he has looked,** and never that it isn't there.
- Each new rule has a breakage, and a unit test notices it.
- `agent/README.md` says what's built, and `pixi run check` passes.

## Do not

- Claim that he can read a book's spine from there. Nobody knows until it has been tried with his own camera: his eyes are 386 mm up, they nod 35 degrees at most, and he stops about a metre short.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
