# 77 — His ears, voice and eyes, for his mind to use

Status: done
Component: Interface
Grade: opus
Size: L
Requires: 38, 39, 50
Gate: none

## Review item

The interface's half of order 40, divided by the agent's planner on 29 Dec 2026. The design is `agent/README.md`, "One turn", "What the Pi needs from this program", "When something goes wrong" and "Delay", and `body/README.md`, "What order 14 must do".

## Goal

A body on the Mac's network can be talked to by anything that keeps to `between.py`. Here that's a pretend mind, which answers with ready-made sentences. Order 40 puts the real one in its place.

## Settled

- **He joins through `Mac` in `src/robin/body/mac.py`.** Nothing under `src/robin/body/` changes: ask the Pi's side through `MESSAGES.md`.
- **The interface decides nothing about what's said.** It says only what's signed, as now, and to whom he listens is the mind's.
- **Sound becomes words with `hearing.py`, and words sound with `voice.py`,** each kept to the rule at its top.
- **What only the interface does:** `stay` every 10 s while the mind has a conversation, and never otherwise; `Claude(health)` from what the mind says of its health, whenever it changes, on each connection and within 10 minutes; an answer to every `Update`, from `Versions`, and `look()` every minute; every
  `Trouble` to `Faults`, and every `Charge` to `BatteryLog`, with its answer sent back; `Link`, for the figures of the connection; keeping the Mac awake.
- **`Allow` and `Clear` aren't sent by anything here.** Order 78 says who may ask for them.
- **Only stills go to the mind, and only when it asks.** A picture that came from video never crosses. It's made smaller first, and dropped as soon as the mind has it.
- **No sound and no picture is written down.**

## What crosses, in `between.py`

This is what the mind needs. The names are the interface's to choose, and the planner agrees the file before it's pushed.

- **To the mind:**
  - He was called, and has gone to sleep or gone away, with the body's name and why.
  - `Said`, now with a number, whether it's `again`, so that it takes the place of the last one, and whether his name was in it.
  - Whether somebody is `talking`, and whether they `may_go_on`: both asked for, at any moment.
  - **How much of his answer was heard:** which sentences whole, which one was cut, and whether somebody stopped him.
  - A still when it asks for one, or why there's none.
  - What's wrong with him, as `Fault`, which is there already, and `Battery`, as now, for every `Charge`.
- **From the mind:**
  - Sentences and looks, as now. With each sentence, the number of what it answers. A figure that can't be spoken comes back as `Unsayable`, before there's any sound.
  - Whether there's a conversation, as `Then` says now.
  - How Claude is: fine, in trouble or down.
  - That he's to stop altogether: whatever is being said is finished, and the program ends.

## Your call

- The size of a still. Recommended: about 1,600 tokens, or bigger if the mind says that there's something to read.
- The rules for the ordinary looks, for listening, thinking and speaking.
- What restarts him at login and after a crash. Recommended: a launch agent of macOS, which runs one command. **Whether he may start is the mind's to say, every time.**

## Escalate if

- Something needed isn't in the messages that a body sends or takes, and the Pi's side can't add it.
- It needs a permission that the owner has to give in macOS. Then say exactly which.

## Done when

- With the pretend mind and a simulated body, he's called, spoken to, answers, looks, takes a still and goes to sleep. `pixi run fake-body` does it live with the pretend mind.
- Called by name in the middle of an answer, he stops within 0.3 s, and the mind is told what was heard.
- Somebody who goes on after a pause: the mind gets it `again`, and nothing of the first answer is heard after that.
- A sentence with `Unsayable` in it is never heard, in part either, and the word gets no further than the log.
- **Hearing or the voice crashes:** it's restarted, he looks sleepy meanwhile, and the mind is told. The body goes away and comes back.
- Tests: an `Update` in the middle of an answer, one while he's asleep, `look()` with no body connected, and a versions file that can't be read, which is still there unchanged afterwards. "Updates" and the list of faults, below.
- A goodbye before the battery's `sleep` is heard whole, also when it cuts off an answer.
- 3,000 random runs, from seeds, say nothing unsigned, send no `stay` outside a conversation, and give the mind no picture that came from video.
- **His own part of the delay is measured,** over at least 100 made-up sentences: from the end of somebody's words to `Said`, and from a signed sentence to its first sound.
- Everything here can be started by another program, with its clock, its folder and its body passed in: order 68 needs that.
- `test/crossing.py` holds the pretend mind to what crosses, `interface/README.md` says what's built, and `pixi run check` and `interface-sabotage` pass.

## Do not

- Change anything under `src/robin/agent/`. Order 40 does that.
- Let the owner's real record or private folder be opened by a test, or the Mac's microphone by anything but `fake-body`.

## Notes

*These came with order 40, and belong to this side:*

- **His updates depend on this** (order 26, and `body/README.md`, "Updates"). Every `Update` from a body is answered straight away with what `Versions.hear(body.name, update)` returns, in a conversation or not. What `Versions.look()` returns goes to the adults, through `Post.news`. Its file is kept beside the record. If it can't be read, `Versions` raises:
  he starts all the same and the adults are told, but **no `Update` is answered, and no new file is made,** until an adult mends it or decides to start afresh.
- **The list of what's wrong with him** (order 29): every `Trouble` goes to `Faults.hear(body.name, trouble)`, and `Faults.wrong(body.name)` is the list, which also answers when no body is connected. If its file can't be read, it's put aside, a new one is started, and the adults are told.
- **With "USB" gone he can't hear, see or speak,** so only his face and the adults' phones can say so. It's one message, not five.
- **What he hears can come again** (order 38). `forget()` is called when he falls asleep.
- **Being switched off is how he'll be turned off every day,** so it comes in the middle of a sentence. The mind is told, and what was said is kept by it.

## Outcome

**His ears, voice and eyes are one thing that any mind can use,** if it keeps to `between.py`. With the pretend mind, the Pi's real program and a real encrypted connection, he was called, heard a sentence, answered it, and stopped when he was called by name in the middle.

- **What it does, who may speak when, and what it cost:** `interface/README.md`, "All of it together". Why: `decisions.md` 57.
- **To use it:** `HisSenses` in `senses.py`, with `real_parts` from `real.py`. `test/interface_senses.py` runs it on a pretend clock, and `ASenses` in `test/crossing.py` is what any pretend senses have to do as well.
- **3,000 random runs** found one fault, a body that never says that a sentence has ended. It's mended. The real voice found another, at its first sentence.
- **Left to order 40:** the command that starts all of him, and starting it at login. That's a launch agent of macOS, and putting one in place needs the owner's yes.
- **Never with** a real body, a real microphone or a person's voice.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
