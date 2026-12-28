# 71 — He may drive without anybody talking to him

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: 59, 62
Gate: none

## Review item

The owner, 28 Dec 2026, asked whether he should be able to drive on after a minute without speech:

> I think so although I'm wondering why he would need to be driving for 60s after someone spoke to him. If he feels he needs to drive somewhere then that's fine, whether or not anyone is talking. I suppose a game of hide and seek or something?

And about his cameras meanwhile:

> Yes, he can use them while driving.

## Goal

Driving doesn't depend on anybody talking to him. Mapping (65), hide and seek, and going somewhere by himself all need it.

## Settled

- **Listening stays as it is.** Only his name opens his ears, and they close after 60 s without speech.
- **He may set off by himself, and go on after his ears have closed.**
- **He may use his cameras whenever he drives.**
- **His eyes are lit before he moves, and at least half open while the lidar turns,** as before.
- **Everything that stops him still does.** An adult has to have allowed driving at all.

## Your call

- When it's over. Recommended: when his wheels have stood still for a while, judged by the Pi.

## Escalate if

- It needs any change to the safety controller.

## Done when

- Tests: he sets off asleep, sends pictures and no sound, and goes on when nobody has spoken for a minute. Standing still ends it, whatever the Mac says, and so does each thing that ends it at once.
- The random drives begin without his name half of the time, and a listener on the wire finds nothing wrong.
- `check`, `body-sabotage` and `test-all` pass.

## Do not

- Let the Mac open his ears.
- Decide here when he should want to go somewhere. That's his mind's.

## Notes

## Outcome

28 Dec 2026, on Opus 5.6. Built, in simulation. How it works: `body/README.md`, "When he's out". Why: `decisions.md` 50.

- **"Out" is kept apart from "awake",** and ends when his wheels have stood still for 20 s.
- **Messages didn't change.** The by-hand tool can send him off without his name too.
- **Reviewed:** two findings, both fixed. When his head fell silent and came back, he would have driven on. And when he lost the Mac while driving by himself, his face didn't show it.
- **For his mind, later:** when he may want to go somewhere by himself, and whether quiet hours count, isn't decided here.

## Verdict
