# 88 — His legs tell when he sees no way, and what he tries

Status: done
Component: Interface
Grade: opus
Size: S
Requires: 75
Gate: none

## Review item

The owner, 30 Dec 2026: "ideally he should narrate it via the Claude layer once he realises the way is not clear. Does the navigation library report when it can and can't see an obvious route? If so then as soon as it reports [that it can't see a way and will move around to look for one] then he should start talking about not being sure of the way but trying this and trying that."

This is the interface's half. The mind's is order 85.

## Goal

While he looks for a way, which can take five minutes, the mind knows it, and knows what he's doing about it. So whoever sent him doesn't take him for frozen.

## Settled

- **Facts, and no words.** Claude chooses whether to say something, and what.
- **`Going` gets one more field, `search`.** None: he has a way, or hasn't looked for one yet. Otherwise it has:
  - what he's trying: he waits for it to clear, he backs off or goes on a little to look again, or he goes up to something to see whether he can get under it;
  - how long he has been looking, in seconds;
  - what's in front of him, only if his sensors say so just then: something low, which his lidar looks over or under and his depth sensors see, or something that both see. Otherwise nothing is said of it. Never what kind of thing it is: he can't know.
- **"No way" counts after two tries running without one.** A person in a doorway isn't a search.
- **A Going comes when something changes:** no way, another thing to try, or a way again. What he has tried before is told again after 30 s at the earliest: in the first try he waited and backed off by turns, 26 times in three minutes. A way counts again after 2 s of it, so that he doesn't say yes and no by turns.
- **The five minutes stay,** and so do the stops: his name, a word, the page and the button.

## Your call

- How it's known that there's no way. Recommended: ROS 2 sends each way that it finds, about once a second, and the bridge passes it on, thinned out. A try that failed without one since the last is "no way". One that failed with it is only a way that he couldn't follow. If the way goes through a place that `worst.py` doubts, he's going to look.

## Escalate if

- It would change how he drives. It mustn't.

## Done when

- Without ROS 2: each of the changes above, a person in a doorway for a moment, a way that comes and goes, and a stop in the middle of a search. `test/crossing.py` holds the real legs and the pretend ones to the same.
- With the real ROS 2 in the invented home: a trip with no way, and one where the way is under something, tell what he really did.
- Each new rule has a breakage, and a unit test notices it. `pixi run check` passes.
- `interface/README.md`, "Finding his way", says it.

## Do not

- Say anything out loud here.

## Notes

- **How it's known:** ROS 2 publishes each way that it finds, and says when a step of its plan failed. The bridge passes both on, and `search.py` counts.
- **Its "tries" aren't rounds.** It counts each step: a wait is one, and looking afresh two more. So he has always gone to look at what's doubtful after the first round without a way, and not after two, as order 75 and the README said. The trials ran like that, so only the words are mended.
- **What's ahead of him is within 0.7 m.** At first it was 1.5 m, and then the other wall of the hall counted.
- **What holds him isn't what's told.** While he looks for a way he's mostly standing or backing off, and nothing holds him. So it's what his sensors see.

## Outcome

Done, in simulation. With the real ROS 2 he told of no way after 15 s, and then that he waited, backed off and went to look under something, 14 times in the 169 s until he gave up. Where there was a way he told of nothing, or of a wait at the very beginning. The mind makes nothing of it until order 85.

## Verdict
