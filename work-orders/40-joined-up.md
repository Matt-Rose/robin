# 40 — All of him, in the body on the Mac

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 22, 34, 35, 36, 37, 38, 39
Gate: owner review

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Say "Hello Robin" to the fake body, talk with him, and see him look at things. The whole of stage 1a's conversation, but for the hardware.

## Settled

- `agent/README.md`: "One turn", "Looks and movement are marks", `take_picture`, "What the Pi needs from this program", "When something goes wrong", and "Delay".
- He joins through `Mac` in `src/robin/body/mac.py`. Nothing under `src/robin/body/` changes: ask the Pi's side, through `MESSAGES.md`.
- **Until order 41,** every sentence while he's awake is taken as meant for him unless Claude lets it pass.
- **What's wrong with him:** "What he says is wrong with him", from `Faults` in `src/robin/body/faults.py`, which order 29 built. The check fails a sentence that makes a fault up.
- Pictures are made smaller before they're sent, and dropped at the end of the conversation.
- **The delay is measured, not added up:** from the end of a sentence to his first sound, as `body/README.md` says.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The size of a still. Recommended: about 1,600 tokens, or bigger if he's asked to read something.
- The rules for the ordinary looks.

## Escalate if

- Something needed isn't in the messages that cross, and the Pi's side can't add it.
- The measured delay is over 3.0 s, 19 times in 20, once the design's list of remedies has been tried.

## Done when

- `pixi run fake-body` finds this program, and the owner has talked with him.
- At least 100 made-up exchanges give the delay's median and 19-in-20 figure, and they replace the guesses in `agent/README.md`.
- A simulated run of each line in "When something goes wrong" does what the table says.
- Called by name in the middle of an answer, he stops within 0.3 s, and Claude is told at the next turn what was heard.
- 3,000 random runs, from seeds, send nothing unsigned, no `stay` outside a conversation, and no picture that came from video.
- Every real call to Claude ends in `Claude(health)` to the body, so that the last light on his back is right: fine, in trouble or down. (hardware, 28 Dec 2026: this is the only part of the three lights still missing)
- Tests: a new fault is offered to him once, then only if it gets worse, and the whole list if he's asked how he is.
- Once the settings say `commissioned`, restarted at login and after a crash, by the Mac. Before that he starts only by hand, and stops after 30 minutes if it's `--supervised`.
- Whatever starts him by itself asks for his pass as well as `commissioned`, because a later change of settings can cost the pass and leave the other on (order 58).
- **An adult who turns him off on the pages stops him then,** and not only from his next start: he says goodbye and closes within a minute. If he was started by hand, he goes on.
- Every `Charge` that a body sends reaches `mind.battery`, those that say the same again too, and his goodbye is heard whole from a simulated body before it switches off, also when it cuts off an answer (order 52).
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Let a child talk to him, except in a supervised experiment: `agent/README.md`, "How we'll know it's good".
- Spend more than $5 of testing credit.

## Notes

**From the Pi's side, 28 Dec 2026 (order 64):** `Faults.wrong` can name more parts now: the Pi's heat, speed, fan and supply, his Wi-Fi, the microphones' ribbon, and "USB", "5 V supply" and "floor sensors' wire" when everything on one of those goes together. The words come with them. With "USB" he can't hear, see or speak, so only the adults' phones can say it.

**From the interface, 28 Dec 2026:** `Link` in `interface/link.py` times the connection, and his program has to run it. The top of that file says what to call.

**From the planner, 26 Dec 2026. His updates depend on this program** (order 26, and `body/README.md`, "Updates"). It's all in `src/robin/body/versions.py`, and used as it stands:

- **Every `Update` from a body is answered straight away** with what `Versions.hear(body.name, update)` returns, in a conversation or not. Without that he never gets a security update.
- **`Versions.look()` is called every minute,** whether or not a body is connected. What it returns goes to the adults.
- **Its file is kept beside the record.** If it can't be read, `Versions` raises. He starts all the same and the adults are told, but **no `Update` is answered, and no new file is made,** until an adult mends it or
  decides to start afresh. An empty one would forget which versions are held, and let one in again that had stopped him. Unanswered, he fetches nothing and otherwise works as usual.
- Tests: an `Update` in the middle of an answer, one while he's asleep, `look()` with no body connected, and a file that can't be read, which is still there unchanged afterwards.

**The list of what's wrong with him** (order 29): every `Trouble` goes to `Faults.hear(body.name, trouble)`, and `Faults.wrong(body.name)` is the list, which also answers when no body is connected. "Suspected" rests on limits that are guesses,
so he speaks of those less surely than of what's broken. Its file is kept beside the record. **If it can't be read,** it's put aside, a new one is started, and the adults are told: only the history of suspicions is lost. That's unlike
the list of updates, above.

**What he hears can come again** (order 38; the rule is at the top of `hearing.py`). A sentence is given out as soon as it could be whole. If they go on, it comes again with the rest, marked `again`. So:

- **Say nothing while `hearing.talking`.**
- **When one with `again` comes, drop whatever the first one started:** the answer, and its place in the conversation.
- **Do nothing that can't be undone while `hearing.may_go_on`:** a fixed line, a message to an adult, a setting, something remembered. It lasts 1.2 to 2.2 s after `ended`.
- **Call `forget()` when he falls asleep.**
- Tests: somebody who goes on after a pause, with an answer already begun, with a tool already asked for, and with a fixed line due.

**The delay:** `agent/README.md`, "Delay", now holds what order 32 measured, and when he says "Hmm".

**What his voice refuses** (order 39, and `agent/README.md`, "How he says a word"). `say()` raises `Unsayable` before there's any sound, mostly for a figure that isn't in a plain form:

- **He's told that the sentence was in a form that can't be spoken,** and says it again in words. Nobody hears the refused one. If the second one is refused as well, treat it as you would a sentence that the check stopped.
- **`Unsayable.word` goes no further than the log.** It's a piece of what he was about to say, so not to the console, to an error message or to the adults.
- Tests: a refused sentence at the start of an answer and in the middle of one, one that's refused twice, and a log that has the word while nothing else does.

**Since this was written** (28 Dec 2026):

- **Being switched off is how he'll be turned off every day,** so it comes in the middle of a sentence, a game or a confidence (hardware; `HARDWARE.md`, "What can fail, and what fails together"). The conversation ends and what was said is kept.
- **`usb-gone`:** he can't hear, see or speak, so his face and the adults' phones are all that can say so. It's one message, not five.
- **Driving** (`body/README.md`, "Driving", and "What order 14 must do"): pass `Allow` on only from an adult, and `Clear` only once somebody has looked. Say how Claude is with `Claude`, for the light on his back. Only one Mac program can have him at a time.
- **All of him together is tried in order 68,** which cuts every link by name. So whatever joins the parts here has to be startable by another program, with its clock, its Claude and its folder passed in.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
