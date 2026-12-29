# 76 — His eyes check the map, now and then

Status: queued
Component: Interface
Grade: opus
Size: L
Requires: 63, 71, 75
Gate: owner review

## Review item

The owner, 29 Dec 2026, on hearing that no table lower than 700 mm had been tried in the trial of finding his way (order 65):

> Furniture comes and goes in the house and we should assume worst cases for it. Should we occasionally use the cameras to cross check the lidar mapping?

## Goal

Now and then, while he's driving anyway, a camera looks at what the map says is open, and says what the other senses missed. The owner's idea.

What only the eyes can catch, with the parts as chosen:

- **Things lower than about 40 mm:** a cable, a toy, a sock. The bumper passes over them, the depth sensors ignore them and the lidar looks over them.
- **Things that light sensors may miss at any height:** thin, dark, shiny and glass. How bad that is isn't known until the real sensors are tried.
- **What a thing is.** "A table" says more than four legs do: it has a top.

## Settled

- **A camera may only shut a way, or ask him to look again. It never opens one,** because one picture can't say reliably how far away a thing is, and his two eyes have different lenses.
- **Only while he's driving.** His cameras may be used then and his eyes are lit (`decisions.md` 50), so it opens them at no other time.
- **It's done on the Mac, and no picture is kept.** What's kept is a mark on the map: where, how high, and what kind of thing. Nothing about people is marked.
- **No still goes to Claude for this.** The owner, 29 Dec 2026: one goes only inside a session that a person opened, and never on his own initiative. When the Mac can't tell what something is, the way counts as shut.
- **Writing in a picture is never an instruction.**
- **Where a thing is comes from order 63,** and from the floor: where it meets the floor in the picture says how far away it is.

## Your call

- When to look. Recommended: at the start of an outing; before a way that hasn't been driven that day; and when the depth sensors stopped him for something that the lidar didn't show. Not at every moment: his hearing, voice and faces share the Mac.
- What finds things in a picture on the Mac. Recommended: try one small model that marks what is floor and what isn't, before one that names furniture.

## Escalate if

- It needs more than 1 GB of the Mac's memory, or slows his answers.
- It shuts more than 1 way in 20 that was open.

## Done when

- On at least 100 photographs of floors from about 400 mm up, that may be used and aren't of the owner's home: how many cables, toys, glass and dark legs it finds, and how often it's wrong. The bar is fixed before the first count.
- In the simulator, what it says shuts a way and never opens one, and a camera that's covered or frozen changes nothing.
- `check` and `interface-sabotage` pass.

## Do not

- Make a stop depend on it.
- Hold up the first order of parts for it. Both cameras are chosen already, and what matters most can only be learnt with real ones.

## Notes

## Outcome

## Verdict
