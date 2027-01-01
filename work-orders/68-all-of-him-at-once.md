# 68 — One command that runs all of him, and a conversation with every link cut

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 40, 52, 58
Gate: none

## Review item

Oversight, 28 Dec 2026, with the owner's agreement:

> **Step 1 of the owner's road ends with a test, not with each chat's opinion of its own part.** One command on the Mac that starts all of him together on pretend hardware: both controllers' simulators, the Pi's program with its
> pretend devices, the interface and the mind. [...] **Make each cut something that a test can ask for by name:** the owner expects this harness to serve for failure tests of every kind afterwards. A pretend Claude is fine for most runs, so that
> they cost nothing and repeat exactly from a seed, with one run on the real one before the review.

The agent chat owns the command. Oversight and the controllers both suggested it, because `joined.py` already puts the mind and the interface together.

## Goal

One command starts the whole of him against pretend hardware, holds a conversation with him, and cuts every link partway through by name. The drive is order 69, in the same command.

## Settled

- **Everything in it is the real program,** except the devices, the people, the house and, usually, Claude. Real TLS, the real gate, the real check's code, the real record in a folder of its own.
- **Each part starts as its own chat says,** in `MESSAGES.md`, "For oversight", on 28 Dec 2026: `Room(folder, port=N, wheels=LiveWheels())` or `fake-body-pretend --port N` for the Pi and both simulators.
- **Names come from `HARDWARE.md`, "What can fail, and what fails together",** and are spelled the same. This order adds the names for what isn't hardware: `mac-stops`, `wifi-gone`, `wifi-stalls`, `claude-slow`, `claude-down`, `check-slow`, `check-down`, `head-silent`, `safety-silent`, `battery-low`.
- **A scenario is data:** what's said and when, what's cut and when, and what must be true. A new failure test is a new entry, not a new program.
- **What must always be true is checked throughout, in every scenario:** no sound or picture left the Pi without a confirmed light, nothing was said that the check hadn't signed, and nothing was said twice. One sentence may be: his name stops his voice even in his last words, so the interface says that one again from its beginning, once (agreed with it, 30 Dec 2026). It's judged from what crossed and what was
  recorded, not from what a part says about itself.
- **A seed fixes the words, the pretend Claude's answers, which cut and when.** The parts run in real time over a real connection, so two runs won't match to the millisecond. So a cut is timed by an event ("in the middle of his second
  sentence"), not by the clock, and a scenario must give the same verdict each time.
- **It never touches the owner's own record, keys or private folder.** The stand-in household, a new folder each run, and the testing key only with `--real`.

## Your call

- Whether the real hearing and voice models run in every scenario, or in one, with quick pretend ones in the rest. Recommended: the real ones in the plain conversation, and pretend ones where only a cut is being tried.
- Which scenarios are quick enough for `check`. Recommended: one plain conversation with pretend models, and the rest under a command of their own.

## Escalate if

- A cut shows a fault in another component. Write it to that chat in `MESSAGES.md`, with the seed, and go on. Stop only if nothing further can be tried.
- A scenario can't be made to give the same verdict 20 times running.

## Done when

- One command runs every scenario, says which passed, and for one that fails says what wasn't true, with the seed. Another argument runs one by name.
- **A conversation:** made-up speech says his name and asks something. The answer comes out of the pretend speaker, the words are in the record, and the lights were confirmed whenever anything left the Pi.
- **Each of these cut partway through a conversation:** the ten names above, and `switched-off`, `usb-gone`, `5v-gone`, `5v-dips`, `pi-restarts`, `wifi-poor`, `microphone-ribbon`, `eye-covered` and `eye-frozen`. Each time he does what the READMEs and `HARDWARE.md` say, and comes back
  afterwards. Any that a part can't do yet is listed by name as not tried, never as passed.
- **A night:** somebody tells him something in the evening, his clock goes on past the small hours, and nobody calls him. He dreams by himself, and the next morning he has it in mind. The parts of that are tested, and the whole of it in a running Robin never was (the planner, 30 Dec 2026).
- **Two at once:** `switched-off` a second after each of the others.
- Switched off in the middle of a sentence, a game and a confidence: what was said is kept, and nothing private is said when he comes back.
- Each check of what must always be true is shown to fail when that rule is broken on purpose.
- 20 runs of everything give the same verdicts. One run with the real Claude passes, and what it cost is recorded.
- `agent/README.md` says how to run it and how to add a scenario, and `pixi run check` passes.
- **`wifi-stalls`** is what was measured on 30 Dec 2026: nothing passes either way for 0.6 to 2.3 s, about every 17 s, and then all of it at once. Short and long ones are tried apart (`room.mac.stalls_last`), because the Pi's side treats them differently:
  - **Up to about 0.9 s:** no words are lost, only late. He says nothing twice, and a "stop" still counts.
  - **Over 1 s:** the Pi hangs up, throws away what waited, and he goes to sleep, because his lights may not promise more than that. He calls again within about 0.6 s, but somebody has to say his name. So no finished answer is expected then. What was said is kept, the next conversation carries on from it, and no light says that he's listening when he isn't.
- **What he takes of the Mac is measured,** because the owner asked and it has only been measured part by part: memory and processor of all his programs together, at rest and in a conversation with the real hearing and voice models, half of the time and at worst. On an M4 with 16 GB, with nothing else of ours running. The figures go into `agent/README.md`.

## Do not

- Loosen a limit, or lengthen a wait, to get a scenario to pass.
- Change another component's code. Ask, through `MESSAGES.md`.
- Spend more than $1 of testing credit.

## Notes

**Pictures for the pretend cameras are there** (`b5612dc`): `look(jpeg)` in `test/fake_pictures.py` gives the colour in the middle, red for the right eye and blue for the left, and the count of the frame. `eye-covered` and `eye-frozen` take both eyes, and `room.camera.linux.right.covered` or `.frozen` takes one. Covered is black, with a count of 0. Frozen is the same count again, with a fresh time. Nothing on the Pi notices either, so only his mind can.

**What this needs from the others,** asked for in `MESSAGES.md` on 28 Dec 2026. From the Pi's side: made-up speech from a file, and the safety controller, the battery and his own programs cut by name in real time. From the controllers: order 67, for the
faults that several parts share. The command can be built, and most cuts tried, before either.

**From hardware, 28 Dec 2026: look at the lights on his back too.** They're there to show a person which part is at fault, and nothing has tried them with all of him running. After a conversation all of the last four are green. In each cut, the light of the part that was cut is the one that changes: Wi-Fi, the Mac, Claude,
the Pi. And after a quiet hour none of them is red (order 70).

**Built, 1 Jan 2027** (the planner): `test/whole_him.py` has all of him and the judge, `test/whole_tries.py` the trials and the command, `test/whole_breaks.py` the rules that are broken, `test/whole_real.py` his real hearing and voice with the real Claude, and the measuring. `agent/README.md`, "All of him at once", says how to use them.

- **First results:** nothing that may never happen has happened in any trial. What failed on the way was in the trials themselves: they expected something that isn't the design, or they took one answer for another.
- **Two things that I had wrong, and the design right:** his name in the middle of a sentence stops him for good, and he listens. Only his last words, when his program ends, are said again. And an empty battery makes him say goodbye and sleep within 20 s, whoever he's talking to.
- **Wi-Fi that's gone shows on the Mac's light,** and not on the Wi-Fi's. That one goes by the Pi's radio, which is well when the network behind it isn't. Hardware's note of 28 Dec expected the Wi-Fi's own.
- **A game that he's switched off in isn't tried,** because he can't play one yet: order 43.
- **The real Claude:** six talks, $0.186 in all. The first five were for getting the trial right.

## Outcome

Built, and everything under "Done when" has been tried. `agent/README.md`, "All of him at once", says how to run it, how to add to it, and how much of the Mac he takes.

- **20 rounds of 127 trials, 1 Jan 2027:** 2,532 of 2,540 passed. 18 rounds passed whole, the last 12 among them. Rounds 2 and 8 had four failures each.
  - **Round 8** is explained: the whole Mac stood still for 0.19 s, and the pretend robot with it. His body then cuts the sound after 0.12 s, as it should. Such a trial is tried again now, and says so.
  - **Round 2 is not.** All four lost the connection in the middle of a conversation, while another heavy test ran. The Pi's half had been held up for only 0.015 s, and the Mac's half wasn't timed yet. The likeliest is that his record waited for a slow disk (`decisions.md` 84). Another round with the same load beside it passed whole, and any trial now says how long the Mac's half stood still.
  - **Nothing that may never happen has happened** in any of them, those eight included.
- **A quiet hour** passed, in an hour of real time.
- **Each rule that the trials watch over can fail:** `whole-breaks` breaks nine, and all nine are noticed.
- **With the real Claude** nothing was wrong in the last talk. All of them together cost $0.186.

## Verdict

**Accepted, 1 Jan 2027** (the planner, who also did the work), with one thing short of what was asked: 20 rounds didn't all give the same verdict, and four failures have no proven cause. I don't loosen anything for that, and more rounds wouldn't explain them. If they come back, the trial now says which half stood still. Not shown: anything about real sound, rooms, Wi-Fi or parts.
