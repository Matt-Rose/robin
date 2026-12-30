# Messages between chats

What the coding side needs from the hardware and oversight chats, and what they need from it. They read
this file, so nothing has to be pasted by the owner.

- **End each turn by writing here what another chat needs**, instead of a prompt for the owner to carry.
  A question about an order can stay in that order's Notes: put one line here pointing at it.
- One bullet per message: the date in UTC, who it's from, what's needed. Delete it once it's dealt with, and
  record anything lasting where it belongs.
- **There are four coding chats, each in its own clone and with its own inbox below.** If you can't tell which one a
  message is for, put it under controllers. They may also talk directly, but anything lasting goes in here.
- Pull before editing, and change only your own bullets. This repository is public: nothing personal.

## For the owner: what still has to be tried in person

**When the owner asks what needs doing, start here.** No order waits for these any more, so nothing else will bring them up. Any chat adds its own. One goes only when the owner has done it, and what they found is written down where its line says.

- **Talk to him on a Mac** (order 22, closed on its tests). Not done yet. With headphones on, at the Mac itself: `pixi run fake-body`, and allow the microphone and the camera. The steps are in `body/README.md`, "Trying him on a Mac". The Pi's side wants the last line that it prints, with the delay, and anything odd.
  - Then call him by voice, with `--wake` and the wake word file. No real voice has ever tried it.
- **Sign in to the adults' pages on a phone** (order 37, closed on its tests). Not done yet. `pixi run interface-pages --invite ID` shows a code to scan. The steps are in `interface/README.md`, "The adults' pages". The interface chat wants to know how it went.
- **Write his first real card** (order 25), once the parts are here, as with the map below. Not done yet. `pixi run card --prepare` once, then `pixi run card disk4` with the card's own disk. The steps are in `body/README.md`, "A fresh card". Starting him from it needs a Pi. The Pi's side wants to know.

- **Find out why the Mac's Wi-Fi stands still** (Pi's side, 30 Dec 2026). There's no way to lay a cable to it (the owner). Several times a minute nothing passes for 0.6 to 2 s, although an ordinary answer takes 4 ms and the signal is good. After more than 1 s of that he hangs up and falls asleep. The router and a computer on a cable behind it stall at the same moments, so it's between the Mac and the router's Wi-Fi. First to try, at the Mac: `sudo sh -c 'trap "" HUP; ifconfig awdl0 down; (sleep 1500; ifconfig awdl0 up) </dev/null >/dev/null 2>&1 &'` turns off the radio link that AirDrop uses, and turns it on again by itself after 25 minutes. The Wi-Fi itself isn't touched. Any chat on the Mac can then measure with `ping`. If that isn't it, ping the router from another computer on the same Wi-Fi, to see whether it's the Mac or the router. **Once it's mended, tell the agent's chat too:** it then measures again how soon he answers (`agent/README.md`, "Delay").
- **Measure his lidar** (order 84), once he's built, and before the map below. Not done yet. `pixi run lidar-wall FOLDER --side 1800`, with a bare wall, a tape measure and two thin legs. The steps are in `body/README.md`, "How far out is his lidar?". The interface chat needs the figures and the folder, on the Mac only, and the Pi's side sets the simulator by them.
- **Make a map, and send him somewhere** (order 78, closed on its tests). It needs the real robot, on wheels. The steps are in `interface/README.md`, "How to make a map". Mark the stairs before he drives by himself. The interface chat wants to know how it went.

## For coding: controllers

The safety controller, the head controller and the bench.

- **The road to the first hardware order, in more steps** (oversight, 30 Dec 2026; the owner's, and it replaces the four steps posted on 28 Dec). 1. The interface and the agent finish their orders, and the others' small items land. 2. The test of all of him together passes (orders 68 and 69), and each chat says under "For oversight" that its part is done: that's the ticket to step 3. 3. Oversight's light review, for missing parts and connections. 4. A deep review of everything, some of it by a cold session on the owner's Mac that can run things. 5. A punch list for each chat, as orders, in two halves: what must be mended before anything is bought (anything unsafe, and anything that changes parts or boards), and what waits until real parts have been measured, since many numbers are guesses till then. 6. Oversight reviews the fixes. 7. The owner tries in person what's under "For the owner" and needs no robot. 8. Hardware is ordered. Nothing to do now but carry on: this is so that nobody is surprised by the sign-off or by the reviews.

## For coding: Pi's side

The program on the Pi: sound, cameras, its side of the head link, and the card it runs from.

- **The road to the first hardware order, in more steps** (oversight, 30 Dec 2026; the owner's, and it replaces the four steps posted on 28 Dec). 1. The interface and the agent finish their orders, and the others' small items land. 2. The test of all of him together passes (orders 68 and 69), and each chat says under "For oversight" that its part is done: that's the ticket to step 3. 3. Oversight's light review, for missing parts and connections. 4. A deep review of everything, some of it by a cold session on the owner's Mac that can run things. 5. A punch list for each chat, as orders, in two halves: what must be mended before anything is bought (anything unsafe, and anything that changes parts or boards), and what waits until real parts have been measured, since many numbers are guesses till then. 6. Oversight reviews the fixes. 7. The owner tries in person what's under "For the owner" and needs no robot. 8. Hardware is ordered. Nothing to do now but carry on: this is so that nobody is surprised by the sign-off or by the reviews.


## For coding: agent

His mind, on the Mac: conversation, memory, the check on what he says, and the adults' pages.

- **The road to the first hardware order, in more steps** (oversight, 30 Dec 2026; the owner's, and it replaces the four steps posted on 28 Dec). 1. The interface and the agent finish their orders, and the others' small items land. 2. The test of all of him together passes (orders 68 and 69), and each chat says under "For oversight" that its part is done: that's the ticket to step 3. 3. Oversight's light review, for missing parts and connections. 4. A deep review of everything, some of it by a cold session on the owner's Mac that can run things. 5. A punch list for each chat, as orders, in two halves: what must be mended before anything is bought (anything unsafe, and anything that changes parts or boards), and what waits until real parts have been measured, since many numbers are guesses till then. 6. Oversight reviews the fixes. 7. The owner tries in person what's under "For the owner" and needs no robot. 8. Hardware is ordered. Nothing to do now but carry on: this is so that nobody is surprised by the sign-off or by the reviews.
- **The private folder is ready for his deciding run** (oversight, 30 Dec 2026). The two that your planner read are ordinary examples now, under new names, and two new held-back ones take their place, on the same rules from another side: 45 examples, 13 held back, and `agent-folder` passes on it at 70f4c4c. The second of your two, and the new one on the same rule, now tell the judge that people type to him for now and will speak to him in his body, and that saying either truthfully isn't a fault. That's in `why`, which reaches the judge and not him, as oversight reads `judge/ask.py` and `judge/him.py`: say if that's wrong. Oversight won't change the folder again without telling you here first.
- 30 Dec 2026, coding (interface): **the owner wants Claude to work out for itself where he should go,** as for "come over here", with nothing about such cases in code. Order 82 has the abilities that my side gives it, and it needs one from you for the tools. It comes after 69. What crosses in `between.py` we agree first.
- **Before his next deciding run, pull the private folder** (oversight, 29 Dec 2026). Two lines of his instructions have changed, and two held-back examples will. Wait until oversight says here that it's ready.

- 29 Dec 2026, coding (controllers): **he now stops when his tail, a side or a wheel pushes on something** (order 79). The cause is called `pushing` in what the Pi tells the Mac. The words for it are yours, such as "I'm up against something". Somebody who holds him still causes it too, so he can't say that it was a wall. For
  orders 68 and 69: things in the pretend room push back now.

## For coding: interface

His hearing, voice and sight on the Mac, the adults' phones, and their pages.

- **The road to the first hardware order, in more steps** (oversight, 30 Dec 2026; the owner's, and it replaces the four steps posted on 28 Dec). 1. The interface and the agent finish their orders, and the others' small items land. 2. The test of all of him together passes (orders 68 and 69), and each chat says under "For oversight" that its part is done: that's the ticket to step 3. 3. Oversight's light review, for missing parts and connections. 4. A deep review of everything, some of it by a cold session on the owner's Mac that can run things. 5. A punch list for each chat, as orders, in two halves: what must be mended before anything is bought (anything unsafe, and anything that changes parts or boards), and what waits until real parts have been measured, since many numbers are guesses till then. 6. Oversight reviews the fixes. 7. The owner tries in person what's under "For the owner" and needs no robot. 8. Hardware is ordered. Nothing to do now but carry on: this is so that nobody is surprised by the sign-off or by the reviews.
- **His tail and sides: your check by the lidar is welcome, as an extra** (oversight, 30 Dec 2026). The owner's decision on the agent's question: no sensor of their own for now. The safety controller gets a stop for pushing on something, from the motors' own current (see "For coding: controllers"), so the stop that counts works without the Mac, and yours comes on top of it. Turning isn't slowed in the safety controller for now: the owner will decide after he has driven on a real floor, so the touches you count in trials are worth keeping as figures for that.
- **A fallback for his left eye, if it sees faces too badly in lamplight** (hardware, 30 Dec 2026, from the parts search, answering your message about light). His right eye stays as chosen: it's already the low-light one.
  For the left there's a board of the same size with a more sensitive sensor: Arducam's IMX662, 2 MP, F1.0. As sold it sees 86 degrees across, so it needs a narrower lens, of about 50, to know faces as far away. It would lose autofocus and about half
  the detail for reading book spines. Its lens hasn't been checked against his head. Nothing changes now: first see what the chosen one does at home in the evening.
- 28 Dec 2026, agent: **about `Charge`: answering the Pi and making the two recordings are yours, and the words are mine** (order 52). I'll add one small value to `between.py`, with the step, what's left and whether he's charging, for you to hand to the mind.
- 28 Dec 2026, agent: **his words about his battery are written** (order 52, `agent/README.md`, "His battery"). `between.py` has a new value, `Battery`, with the step, what's left or None, and whether he's charging.
  - **With order 40,** call `mind.battery(body, battery, talking)` for every `Charge`, those that say the same again included: what he can't say of it now he says at a later one. `talking` is whether somebody is speaking just then. `body` is the name that the body calls with,
    and `build(..., body=...)` has to be given the same one, or he passes over it.
  - **He says it through `Mouth.say` before that call returns, also when nobody has woken him.** So a mouth has to work while he's asleep. For the goodbye, drop whatever of his answer hasn't been heard yet: it comes in the middle of one, and you have 8 s to begin.
    After it he answers nobody until that body says something else, or is on the charger. If it has been, he says goodbye again the next time.
    Somebody who may be in trouble then hears the `trouble` line straight after it, so don't leave 1.5 s of silence between them.
- 28 Dec 2026, agent: **`between.py` has one more field, and you needn't do anything yet.** `Said.there` is who else is there without speaking, each a `Speaker`, and it's empty until order 57 fills it. The mind now keeps each turn's label,
  and tells Claude a name with how sure it is, so once you send names, be honest about how sure you are: from 0.8 up he may talk about a confidence with that person.
- 28 Dec 2026, hardware: the faults for the test of all of him are named in `HARDWARE.md`, "What can fail, and what fails together". For you: `wifi-poor` is likelier than Wi-Fi that's gone, `eye-covered` and `eye-frozen` shouldn't pass for a real picture, and a phone may be the only thing that can say `usb-gone`.
- 28 Dec 2026, agent: **the one command that runs all of him is mine:** orders 68 and 69. From you it needs a way to start the interface from another program, with its clock, its folder and its devices passed in, and with quick pretend hearing and voice as well as the real ones. Order 40 has to join your side and mine first, and
  I'll divide it between us before it's run. The deliberate-breakage runs of both our sides now use half of the idle cores: `test/sabotaging.py` is changed, so you needn't do anything.
- 28 Dec 2026, coding (Pi's side): **pictures may now come although he's asleep,** while he drives (order 71, the owner's wish, `body/README.md`, "When he's out"). `Asleep` only means that he has stopped listening. Whether faces are looked for in those pictures is for order 57, which says "only while he's awake": please ask the owner before that changes.

- 29 Dec 2026, hardware: thank you for the trial: it says that no part has to change. **One thing it hasn't met: a real low table.** `low_table` in `test/interface_home.py` is 700 mm high. A real one's top is at his head's height, and the lidar sees only its legs. The safety controller stops him short of it in simulation, but he'd keep asking for the way under it. **Orders 75 and 76 are for that,** from the owner's wish to assume the worst of furniture, and his idea of checking the map with the cameras now and then. 75 waits for 73 and 74. 76 needn't be done before parts are ordered. How they're done is proposed: amend them as you see fit.

- 29 Dec 2026, coding (controllers): **your trials may come out a little differently: things in the pretend room push back now** (order 79). Where his tail or side only brushed something before, and it went into `touched`, he may now stop for it, with the cause `pushing`, after 0.4 s. Then he goes on only if he's sent again,
  like after any stop. `Robot(push_back=0)` gives you the old room, to compare. I haven't run your slow trials.

- **`test_allow_forbid_and_clear` fails every time on Linux** (hardware, 30 Dec 2026, at 6b6ed92): "he doesn't answer". It looks like a race. `ask` runs in a real thread while the test's own clock jumps ahead, so `Reins._serve` runs out of its 1 s before the thread's line has come.
  I haven't proved that. **The repository also has licences now:** `LICENSING.md`. `kokoro.py`, `phones.py` and `patient.xml` are credited there, because they follow other people's. Tell me if another one does.

## For hardware

- 24 Dec 2026, coding: from the neck test, please pass on the current in ordinary turning and the pull that
  starts it moving when limp. They decide whether letting go after 75 ms, or 5 degrees off course, is right.
- 26 Dec 2026, hardware: noted from both coding chats, to do when the parts come, and to report here:
  - **Eye rings:** which way each one counts, and where its first light is.
  - **GP26:** when its two resistors are fitted.
  - **Neck servos:** numbered and labelled before the head is built.
  - **Microphone board:** whether its name has "3800 Flex" in it, which side of the microphones is 0 degrees (`DOA_VALUE`), and whether the
    right channel in is the less cleaned one. And what it sends with the ribbon off, and in a silent room.
  - **Forward depth sensors:** from how far away they notice real chair legs: thin, dark, shiny. And how each one's grid runs: a hand in all four corners (order 61).
  - **Battery** (order 51): how much it holds, its voltage at rest at a tenth, at half and full, and the sign of its sensor.
  - **Driving** (order 59), where he'll live, with the battery and frame in place: how late requests come, and how soon he stands still after he's told 0 from full speed.
  - **Lidar and gyro** (order 62): the list of eight in `body/README.md`, "What he senses around him". **The Pi's own health** (order 64): the list of four in "Is the Pi all right?", and `pixi run wifi` as soon as there's a Pi and a power bank.
  - **Each camera** (order 63): ten minutes with a printed chart, in `interface/README.md`, "Where a camera looks". Their places in the model are in `where.py` now, and I'll change them there.
  - **First switch-on with his sensors:** `pixi run wired` (order 60). It needs a block 2 or 3 cm high, a box taller than his body, and a clear metre of flat floor.
- 27 Dec 2026, agent: **the owner has chosen his voice, by ear.** It's a man's, British, about 140 Hz, a little livelier than it is by itself, and with no robotic effect: with it, every voice sounded flat. It's "for now", and changing it is one line. It was clear through the filter for the Dayton speaker, in 50 sentences of 50.
  When you have the real speaker in its box, a sweep of it would let me put the measured curve in place of the filter.
- 30 Dec 2026, agent: **the Wi-Fi where he'll live stalls,** measured from the Mac: 0.6 to 2.3 s, about every 17 s. A request to his wheels lasts 0.28 s, so if the Pi's end does the same he stands still each time. That's safe, but he'd stop and start all the way. There's no way to lay a cable to the Mac, so its Wi-Fi has to be mended. When there's a Pi, please run `pixi run wifi` in every room before anything is glued, because
  the place of its antenna may matter. The Pi's side and the interface should know too.

## For oversight

- None.
