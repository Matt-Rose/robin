# 94: The interface, tidied before the review

Status: done
Component: interface (tier 1)
Size: large
Requires: nothing. 89 and 93 change `worst.py` and `legs.py`, so those two come after them

From the owner, 30 Dec 2026, through the agent chat: each part gets a tidying pass before it goes to
the review. What's clearer in hindsight is laid out more clearly, because code explains to the next
person why it does what it does.

## Settled

- **Nothing that he does changes.** A fault found on the way gets a commit of its own.
- One thing per commit, and small ones. The tests stay as they are, but for what they import.
- Each rule's breakage moves with it, and still has to be noticed.
- Whatever crosses to his mind (`between.py`) changes only if the agent's chat agrees first.
- If finding his way is touched, there's a driving trial at the end.

## To look at

1. `pages/app.py`: one function of 570 lines answers for every page.
2. `worst.py`: what he remembers of a place, which legs belong together, and what follows from it, in one file of 850 lines.
3. `legs.py`: the trip, and what he does when he's stuck.
4. `senses.py`: his ears, voice and eyes, joined up.
5. Comments that tell what used to be, instead of why it is so.
6. `interface/README.md`: is each rule in one place only?

## Notes

- **1 is done.** `door.py` says who may come in, `signing.py`, `his_mind.py` and `driving.py` answer for the pages, `web.py` is what they share, and `app.py` puts them together.
- **4 is done.** `senses.py` read well, but for two jobs on the side: opening the files beside his record (`kept.py`) and waiting for a still (`asked.py`).
- **6:** lines that still spoke of order 40 as to come say now what the code does.
- **2 is done.** `furniture.py` says which legs belong together, and `worst.py` what follows from that. Before and after, he drove 48 random rooms the same way, to the metre.
- **3 is done.** `room.py` asks whether there's room for what's wanted of his wheels, and says what he does if there isn't. `legs.py` keeps the trip. Tried the same way.
- **5:** looked for, and none were left.

## Outcome

Done on 31 Dec 2026. The driving trial at the end took 120 trips on commit 4919cdd, among odd furniture that moves, people, and a connection that stalls. He touched nobody, and one low table that had been moved, 4 mm deep. That's the rare, light bump that the owner accepts, so nothing was changed for it. Where there was a way he got there 47 times of 49 without people about, and 19 of 27 with them. `interface/README.md`, "Finding his way", has the figures.
