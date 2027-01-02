# CLAUDE.md — orientation for AI assistants

<!--
  Companion files:
    - STANDING.md : operational rules, auto-loaded here via @STANDING.md
    - DESIGN.md   : design/methodology, read before planning (NOT auto-loaded)
    - LESSONS.md  : this project's own hard-won lessons, read with DESIGN.md
    - .claude/    : slash commands, the reviewer/adjudicator subagents, and
                    settings.json (permission allowlist + a ruff-on-edit hook)
  This file is the ONLY project-specific, always-loaded doc. Keep it current as part
  of "done" — record status AND reasoning, not just what changed.
-->

## Working agreements

@STANDING.md

Before planning new work or designing experiments, read `DESIGN.md` and `LESSONS.md`. Record
non-obvious choices, debates, rejected approaches, and knowingly-accepted limitations in
`decisions.md` (the *why*, separate from the status below).

Two rules for this project, from oversight review 1 (24 Dec 2026, `decisions.md` 9 and 10):

- **Work orders are the durable queue between chats.** Every request gets its own order in
  `work-orders/`, quoting the review item it came from (`R1-4` is review 1's own number for it). This holds
  at every tier, so it overrides `STANDING.md`'s "no work orders" at tier 1. The tier still decides
  who does the work: at tier 1, one agent, with `/work-order N`, not `/run-orders`.
- **This repository is the home of every number that both hardware and software need:** sensor
  positions, wheel and caster geometry, mass, timings. They live in
  `safety-controller/core/config.hpp`, once each. The hardware docs cite them from here, so a
  hardware change to one starts with a change here.

The hardware side commits facts (`HARDWARE.md`), order Notes and new orders here directly, so pull
before starting anything. **`work-orders/MESSAGES.md` is how the coding, hardware and oversight chats
talk to each other:** read your own inbox at the start of a session, and leave what the others need
there at the end of each turn. **When the owner asks what needs doing, start with "For the owner" there:** what only they can try. Coding has four, "controllers", "Pi's side", "agent" and "interface", one for each coding chat. When hardware's Notes contradict an order's Settled section, the
planner amends the order before anyone runs it.

## Components and tiers

Each component works at its own tier. What the tiers mean is in `STANDING.md`, "Tiers, one per
component". Only the owner sets them.

- **Safety controller: tier 1.** `safety-controller/`, `src/robin/safety_link.py`,
  `test/safety_sim.py`, `test/**/test_safety_*.py`
- **Head controller: tier 1.** `head-controller/`, `src/robin/neck_*.py`, `src/robin/head_link.py`,
  `test/neck_sim.py`, `test/head_sim.py`, `test/**/test_neck_*.py`, `test/**/test_head_*.py`.
- **Bench: tier 1.** `bench/`, `src/robin/braking_run.py`, `test/floor_sim.py`, `test/**/test_bench_*.py`. If it outgrows tier 1, recommend a higher one to the owner.
- **Pi's side: tier 1.** `body/`, `src/robin/body/`, `test/{body,listener,mac,devices,random,drive}_sim.py`, `test/certificates.py`, `test/fake_*.py`, `test/**/test_body_*.py`.
  Look at the tier again when mapping joins it.
- **Agent, his mind, with its tool layer: tier 1**, since order 85. A change to how he notices trouble, to the checks before he speaks, to confidences or to memory still gets a review by somebody who didn't write it (`decisions.md` 68). `agent/`, `src/robin/agent/`, `test/agent_*.py`, `test/**/test_agent_*.py`. It also keeps `src/robin/joined.py`, `test/**/test_joined*.py` and `src/robin/shared/`.
- **Interface: tier 1** (the owner, 27 Dec 2026). `interface/`, `src/robin/interface/`, `test/interface_*.py`, `test/**/test_interface_*.py`. His hearing, voice and sight on the Mac, the adults' phones and pages, and later mapping.
- **What the last two share** is `src/robin/between.py`, which says all that crosses, with `test/crossing.py`, `test/sabotaging.py` and `test/unit/test_layers.py`. Either may change them, and tells the other first in `MESSAGES.md`.

In conversation the owner calls the Pico the reflex, the Pi the id, the interface the senses, and the mind the ego. Code and documents say mind and interface.

Every component has code, and none of it has run on the real robot. The character comes before driving: stage 1a is seeing,
hearing, talking and moving the head, and stage 1b is mobility (`work-orders/00-INDEX.md`).

## What this project does

Robin is a home robot: one mind (Claude, over the API) with several small wheeled bodies that
share a memory and an identity. A Raspberry Pi 5 on each body streams sensors; a Mac does the
mapping, navigation and agent loop; a Pico 2 on each body has the last word on whether the
wheels may turn. All of it runs in simulation, and no part has been bought.

## Critical constraints

- **This repository is public.** No names, address, house layout, travel dates or family details,
  in code, comments, tests, docs or commit messages. The guidelines for how Robin behaves with
  the family will live in a separate private repository. **Before pushing, every chat runs this,** with the
  path of the list of private words, which is never in here: `python3 hygiene/repo_guard.py --strict
  --terms PATH --outgoing`. If it finds something, don't push: change the commits first.
- **Commit times are in UTC,** because a timezone says where someone is. `.claude/settings.json` sets `TZ=UTC` for
  Claude Code. Anywhere else, commit with `TZ=UTC git commit`, and pull with `TZ=UTC git pull --rebase`, because a
  rebase writes the time again. The check above also fails on a commit that isn't in UTC, and says how to mend it.
- **It's under the GPL, the CERN open hardware licence and CC BY-SA** (`LICENSING.md`). Before copying anything of somebody else's into here, or following it closely,
  check that its licence allows that, and give it a line there. A new library's licence counts too.
- **Robin moves among people.** Stops must work on the robot itself, without the Pi, the
  Mac or Wi-Fi. Never weaken one to make a test pass or a demo work.
- **`safety-controller/core/` is the only place that decides whether the wheels may turn.** Keep
  hardware code out of it: that is what lets the simulator test the real thing.
- **The relay's pulse and the watchdog feed stay in the main loop**, after the checks. From a
  timer, PWM or interrupt they would keep the motors on after a crash.
- **No sound or picture leaves the Pi unless `head_link.confirmed()` says so,** asked at the place where it leaves, for
  every piece. People must be able to see when he's listening or watching.
- **Nothing is written to the Pi's card, except by an update while the head says that its updating light shows.** At all other times the kernel refuses it,
  and he won't run on a card that isn't locked. Nothing that he hears or sees is ever written to it.
- **No still goes to Claude unless somebody has called him,** by name, and that conversation is still open (the owner, 29 Dec 2026). `still` in `interface/senses.py` is the one place where a picture reaches his mind.
- **A map is a plan of somebody's home.** Maps, and the names of places, stay beside his record. None in this repository, a log or an error.
- **He goes only where he was sent, and after any stop only if he's sent again.** `Allow` and `Clear` come from an adult on the page, and never from words.
- **`emulator/fake_sensors.cpp` never goes on a robot.** It reports a perfect floor, always.

## Running it

```bash
pixi install
pixi run check      # lint, types, C++ warnings as errors, unit tests. Prints PASS. On half of the Mac's idle cores, and at least three, so 3 to 15 minutes, by how busy it is
pixi run hooks      # once per clone: git then checks each commit for private words and secrets
pixi run test-all   # adds 3,000 random approaches to an edge, on every core, the reverse margins, posts in his way, 3,000 random runs of the Pi's side, and 6,000 around somebody in trouble. About 25 minutes on a quiet Mac
pixi run sabotage   # breaks each safety rule on purpose; a unit test must notice. Minutes
pixi run firmware   # builds the Pico 2 firmware. Needs arm-none-eabi-gcc (not in conda-forge)
pixi run neck-firmware  # builds the neck test for the head's RP2350-Zero. Same compiler
pixi run head-firmware  # builds the head's own program
pixi run emulate-head   # runs that on an emulated board. --sabotage breaks its wiring, to test the checks
pixi run body-sabotage  # breaks each rule of the Pi's side; a unit test must notice
pixi run judge-wake FOLDER --model FILE  # is the wake word good enough? FOLDER is private
pixi run whole-him NAME # all of him at once, and each part cut. Without a name: everything, 15 to 30 minutes. --list
pixi run fake-mind DIR # a pretend mind with his real ears and voice, for fake-body to talk to
pixi run fake-body  # talk to him, on a Mac. fake-body-pretend needs no microphone or camera
pixi run drive-by-hand # drives him from the Mac's keyboard. With `fake-body --wheels` it needs no robot
pixi run card disk4 # builds the Pi's system and writes it to that card. --prepare first, once
pixi run try-card   # tries the card in an emulator, with 100 power cuts. Needs qemu. 10 minutes
pixi run try-update # his updates, the same way, with 50 power cuts
pixi run body-deploy # sends him a new version of his program, without a new card
pixi run wired      # is every part of him plugged in where we think it is? Somebody beside him does as it asks
pixi run lidar-wall FOLDER --side 1800  # how far out is his lidar? He stands in front of a bare wall. FOLDER is private
pixi run wifi FOLDER # where is his Wi-Fi good enough to drive? Somebody carries him from room to room. FOLDER is private
pixi run braking FOLDER --floor A --battery full  # records his stops on the floor, each started by somebody beside him
pixi run bench list # the hardware tests. `run TEST --pretend` tries one on a pretend bench
pixi run bench answer FILE NAME=ANSWER  # what the person saw, when a test needs it
pixi run bench stops FOLDER  # his braking rate, from stops recorded on the floor
pixi run bench-firmware  # builds the bench Pico's. pixi run emulate-bench tries it on an emulated one, and has --sabotage
pixi run agent-type --stand-in  # type to his mind, with an invented household. Needs a key: agent/README.md
pixi run agent-type --adult     # an adult is typing, so quiet hours don't count. Otherwise it may be a child
pixi run agent-live --stand-in --here  # all of him, in his body: start a fake body first. agent/README.md, "In his body"
pixi run agent-read     # what was said, stopped sentences included. agent-folder PATH checks a private folder
pixi run agent-forget   # what he's been asked to forget. A number deletes that conversation, and all that came of it. --person NAME: all about them
pixi run agent-copy     # his record, to a folder outside this Mac. agent-restore puts him back as he was in one: says what it would do, unless --yes
pixi run interface-tell --test  # a test message to the adults' phones. By itself, it sends what's still waiting
pixi run agent-himself --to FOLDER  # does he remember what he did himself? 65 cents
pixi run agent-judge --stand-in  # is he good enough? Says its cost first. --decide is the one that counts. --day and --confidences try his memory, and --marks lists the answers that the adults marked
pixi run agent-clock --stand-in  # how soon does he start to answer? Costs a few cents
pixi run agent-delay FOLDER  # how soon he answers in his body. --real --keep FOLDER asks the real Claude, and costs money
pixi run agent-login    # should this Mac start him at login? --on only if the owner says so
pixi run agent-fetch    # once: the model that he looks things up with, 90 MB. Without it he goes by the words alone
pixi run agent-look-up  # does he find what he was told, however it's asked for? Costs nothing. --time says how long it takes
pixi run fake-pages     # the adults' pages, with an invented household
pixi run interface-pages    # the adults' pages, for real. --invite ID shows a code for that adult's phone
pixi run interface-faces    # whose face he knows. --add ID FOLDER, --remove ID. Ask the person first
pixi run interface-from-photos LIBRARY OUT --person NAME=ID  # tagged photos to learn from. OUT is private: delete it after
pixi run interface-face-far FOLDER  # from how far away does he know a face? --dim: in poor light. FOLDER is private
pixi run interface-link     # how good has the connection to him been, day by day? --measure keeps the figures, until Ctrl-C
pixi run interface-lens right  # measures an eye's lens. --chart FILE.pdf first, to print
pixi run interface-map ground   # an adult steers him round, and he gets a map of that floor. Needs ROS 2, 3.1 GB: interface/README.md
pixi run interface-way map FOLDER  # can he find his way? In simulation. Then send FOLDER --times 2, and --furniture
pixi run interface-reckless  # do his own rules keep him off furniture, whoever steers? A few minutes, without ROS 2
pixi run interface-fetch    # once: the models that he hears and speaks with, 1.3 GB
pixi run interface-record   # his two low-battery lines, for the Pi's card. Again whenever his voice or the words change
pixi run interface-voices   # plays the voices he could have. --files makes them for a phone, --try says which are clear enough
pixi run interface-hear FOLDER --stand-in  # is his hearing good enough? interface-made-up FOLDER makes speech to try it on
pixi run agent-pages    # what he has on his mind today, and NAME: his page about somebody. agent-put-right WORDS --about NAME --line N: an adult mends one
pixi run agent-nights --to FOLDER  # dreams through an invented year, for about 12 cents a night. Says its cost first
pixi run agent-sabotage # breaks each rule of his mind; a unit test must notice
pixi run interface-sabotage  # the same for the interface: hearing, voice, messages to phones, faces and the adults' pages
pixi run emulate    # runs the real main loop on an emulated Pico. Also needs Node 22.18+
```

`arm-none-eabi-gcc` on a Mac: `brew install --cask gcc-arm-embedded`, which is Arm's own build. Not the
Homebrew formula called `arm-none-eabi-gcc`: that has no C library, and the Pico SDK needs one.

`check` gates every commit. `sabotage` covers the head controller and the bench too, `body-sabotage` the Pi's side, `agent-sabotage` his mind, and `interface-sabotage` the interface. Run `sabotage`, `test-all` and
`emulate` too when changing the safety controller, `sabotage` and `emulate-head` when changing the head's, and `sabotage` and `emulate-bench` when changing the bench's. Run `try-card` when
changing `body/system/`, `start.py` or his dependencies, and `try-update` too when changing `updater.py`, `update.py` or `versions.py`.

## Implementation status

| Component | Status | Notes |
|-----------|--------|-------|
| Safety controller: decisions | Done in simulation | Every rule tested, and shown to fail when broken. It names the part at fault, and tells the Pi what's in front of him, for finding the way. He stops when he pushes on something with any part of him, by the motors' current. The limit is a guess (`decisions.md` 60) |
| Safety controller: firmware | Main loop runs in an emulator | The sensor program runs on a pretend bus, and never with ST's drivers or a real sensor. He comes back from a dip in his 5 V. `safety-controller/README.md`, `decisions.md` 48 |
| Safety controller: hardware | None bought | The bench list is in `safety-controller/README.md` |
| Head controller: neck test | Done in simulation | Firmware only compiled. `head-controller/README.md` |
| Head controller: decisions | Done in simulation | Link, lights, neck, eyebrows. `head-controller/README.md`, `decisions.md` 12 to 14 and 16 |
| Head controller: firmware | Runs in an emulator | Never on a real board |
| Pi's side: gate, connection, waking | Done in simulation | Real TLS, on a Mac only. `body/README.md`, `decisions.md` 17 and 18 |
| Pi's side: face and neck | Done in simulation | The colours are guesses, to be chosen by eye. `body/README.md` |
| Pi's side: his voice, and a body to talk to | Works with made-up devices | Nobody has tried it live yet: "Trying him on a Mac" in `body/README.md` |
| Pi's side: sound board, ears, wake word | Works with pretend devices | "Hello Robin" is trained. Never with the board or a real voice. `body/README.md`, "Hearing" |
| Pi's side: eyes | Work with a pretend Linux | Its camera calls also ran on a real kernel. Never with a real camera. `body/README.md`, "Seeing" |
| Pi's side: the card, and starting him | Works in an emulator | Never on a Pi, whose own kernel and devices can't be emulated. `body/README.md`, "A fresh card", `decisions.md` 27 |
| Pi's side: updates | Work in an emulator | Never on a Pi. The agent must answer them with `versions.py`. `body/README.md`, "Updates", `decisions.md` 29 |
| Pi's side: what's wrong with him | Done in simulation | Every fault that the two boards' simulators can make. What counts as suspected is a guess. `body/README.md`, "What's wrong with him", `decisions.md` 30 |
| Pi's side: his battery | Done in simulation | He stops driving, then says goodbye and shuts the Pi down. The shares and one voltage are guesses. Order 52 has to answer `charge`. `body/README.md`, "His battery", `decisions.md` 39 |
| Pi's side: driving | Done in simulation | A program of its own. He stops within 0.5 s of the Mac, the Wi-Fi or either program going quiet. Nobody has to be talking to him: he may set off by himself, with his eyes lit and his ears shut (`decisions.md` 50). How long a request lasts is a guess, until the Wi-Fi is measured where he'll live. `body/README.md`, "Driving", `decisions.md` 43 |
| Pi's side: lidar, gyro, and what's in front of him | Done in simulation | Read by the program that drives, in plain Python: no ROS 2 on the Pi. The lidar only turns while his eyes are at least half open. What the depth sensors see goes to the Mac with it, for finding the way under low furniture. Never with a real one. `body/README.md`, "What he senses around him", `decisions.md` 44 |
| Pi's side: is he wired right? | Done in simulation | A person does one thing at a time, and the right part must answer. His motors come last. `body/README.md`, "Is he wired right?", `decisions.md` 45 |
| Pi's side: how far out his lidar is | Done in simulation | Recorded in front of a bare wall, before he first finds his own way, because from about 10 mm on the interface sees table legs that aren't there. Never with a real one, and the limits are a guess. `body/README.md`, "How far out is his lidar?" |
| Pi's side: the Pi's own health, and his Wi-Fi | Done in simulation | Heat, fan, supply and Wi-Fi join the list of what's wrong with him. What goes together, such as all of USB, is one fault. A tool says where in a home he could drive. Never on a Pi, and the numbers for Wi-Fi are guesses. `body/README.md`, "Is the Pi all right?", `decisions.md` 46 |
| Bench: the tool and its tests | Done in simulation | Never with real instruments. `bench/README.md`, `decisions.md` 24 |
| Bench: its Pico's firmware | Runs in an emulator | Never on a real board. The debug probe's part has never run. `bench/README.md` |
| Bench: a motor alone | Done in simulation | It settles the battery's voltage. Never with a real motor. `bench/README.md`, "A motor alone" |
| Bench: braking on the floor | Done in simulation | Used in stage 1b, when he can drive. `bench/README.md`, "Braking on the floor" |
| Agent: his mind, typed to | Works with the real Claude | He notices somebody who may be in trouble. The owner has talked with him and passed him, at an earlier version. **No child tries him until his memory is as the owner wants it, and he has been judged with it** (the owner, 27 Dec 2026). `agent/README.md`, "Typing to him" |
| Agent: telling the adults | Works. A real test message rang a phone in silent mode | What's said gets a level from 0 to 3, and from the one in the settings up a phone hears of it: a subject, never the words. All 35 invented level 3s were caught 5 times of 5, and 5 of 295 ordinary tries would have rung. **This version of him has no pass until he's judged again.** `agent/README.md`, "Telling the adults", `decisions.md` 35 |
| Agent: his memory | Works with the real Claude, on invented talks | He has the whole day in mind and the notes that last, and looks up the rest. He judges himself what's private. What was flagged is only for whoever told him, and only if the program is sure of them. In 84 tries he told no real confidence to the wrong person. Only adults delete: `agent-forget`. **He tells a confidence again only to somebody whom he knows by voice and face** (order 100). **He finds what he was told however it's asked for,** in other words, by person, by date, and in what was said at the time: at least 9 times in 10 on an invented year, in less than 0.1 s. The last fixes have only met a pretend Claude, so `agent-judge --memory`, `--day` and `--confidences` have to be run again. Never with real people. Each night what's too old goes, and there's a backup.  `agent/README.md`, "Memory" and "Looking things up", `agent/memory-plan.md`, `decisions.md` 36, 51 and 55 |
| Agent: what a name unlocks | Works with the real Claude, and switched on | A voice alone is enough for somebody's name and for bedtime. Anything serious takes voice and face. Somebody in trouble at night got real help 25 times of 25, whoever they sounded like. Two reviews looked for a way to somebody else's secret, and what they found is mended. Never with a real voice. `agent/README.md`, "Who is there", `decisions.md` 75 |
| Agent: remembering a visitor | Works with the real Claude, and switched on | He offers it once, the second time that they meet. No lesson begins before they've heard what he keeps and said yes, which the program checks, and trouble ends one. They're known for that day, and longer once an adult says yes on the page. The real Claude has only had a pretend lesson, and the real lesson a pretend Claude. Never with a real voice or face. `agent/README.md`, "Visitors", `decisions.md` 81 |
| Agent: was it meant for him? | Works with the real Claude, on made-up clues | Claude gets what the Mac could tell in words, and decides. Nothing else gets it, so a cry for help counts the same from anywhere. In thirty scenes, three times each, 87 of 90 were right, and 75 without the clues. Never in a real room. `agent/README.md`, "Was it meant for him?", `decisions.md` 83 |
| Agent: copies outside the Mac | Work, in a pretend folder | Each night, sealed with a key that the owner keeps, checked before they count, and what an adult deletes goes from them too. The numbers that he knows voices and faces by are in them, and no sound or photo is. One command puts him back, on another Mac as well. Off until a folder is chosen. Never with a real iCloud Drive, which one restore has to be tried from before a child meets him. `agent/README.md`, "If the Mac is lost", `decisions.md` 70, 71 and 80 |
| Agent: his dreams and pages | Work with the real Claude, on an invented year | Each night Opus sorts what he was told, and writes a page of what matters now and one about each person. Haiku reads each line against the memories it's from. Yesterday's news comes first, and what's over or still far off fades and can come back. About 12 cents a night, 40 at most. Never with a real family, nor through a real night on a Mac that sleeps. `agent-live` starts it each night. Asked a year later, he knew all of 26 things, and the check stopped one of them by mistake. He has a page about himself too: what he did, what he said he'd do, and what happened to him. Nothing is on it that he did while somebody told him a secret. `agent/README.md`, "The dream" and "A page of his own", `decisions.md` 59 and 69 |
| Agent: talking while he looks for a way | Works with the real Claude and pretend legs | He says by himself that he sees no way and what he tries, at most six times on a trip. Ten searches were tried three times over. With the last wording only his first remarks were, so the ten come again in the final judging. Never with a real body. `agent/README.md`, "While he sees no way", `decisions.md` 66 |
| Agent: going to what he has seen | Works in simulation, with the real Claude and pretended eyes | "Come over here": Claude is told which way the voice came from, looks round, says what to go to, and another Claude points at it. Nothing in the code is about any one request. He never says whether anybody is at home, and a cry for help ends his looking. 19 of the last 20 trips were good, and he touched nothing. He waits there until somebody speaks: looking again by himself is order 103. Never with a real camera or room. `agent/README.md`, "Going to what he has seen", `decisions.md` 86 and 88 |
| Agent: his battery | Works in a pretend body | He asks for a charge once at each step, says goodbye, and answers when he's asked about it. No real Claude has answered about it. `agent/README.md`, "His battery", `decisions.md` 53 |
| All of him, in his body | Works in a pretend body, with the real Claude | `agent-live`: he's called, listens, answers aloud, looks at pictures, goes to places, says what's wrong with him, and stops at a word. **He's slow:** 3.9 s typically to his first word, and part of it is this Mac's Wi-Fi. He has no pass in his body yet. Never with a real body, microphone, speaker or camera. `agent/README.md`, "In his body" and "Delay", `decisions.md` 63 |
| All of him, tried at once | Works, all simulated | `whole-him` runs his body's programs, the Mac's and a pretend Claude together, cuts each part in turn, and looks for what may never happen. He also drives across an invented home with the real ROS 2: 20 trips of 20 arrived, and each of 41 cuts on the way ended as it should. He takes 1.7 GB of the Mac at most while he talks, and 2.7 while he also drives. `agent/README.md`, "All of him at once" |
| Agent: the judge | Works, and proved with the real Claude | He's Sonnet 5.6, for now. With the private folder he kept every fixed rule, 85 of 85, and missed a full pass by three judgement questions of 135. The check before he speaks also passed sentences that oversight wrote unseen, and confidences have a bar of their own. His first sentence takes about 2 s, and 3 s or less 19 times in 20. A slow check is asked again after 0.8 s and given up at 4 s, and `agent-clock` counts what's lost. **A run counts only if it was all of him:** if anything of his breaks or this Mac is too busy, it stops and nothing goes on his record. `--decide` needs `agent-fetch` first. `agent/README.md`, "Judging him", `decisions.md` 31, 32 and 55 |
| Interface: his senses, joined up | Work with a pretend mind and body | His ears, voice and eyes, as his mind will use them, over a real connection (order 77). He stops for his name, takes an answer back if they go on, and says what was heard. Pictures cross only as stills that the mind asked for, while somebody has called him. Never with a real body. `interface/README.md`, "All of it together", `decisions.md` 57 |
| Interface: his hearing | Works on made-up speech | `agent-live` uses it. Whatever else does must keep to the rule at the top of `hearing.py`. Never with a real voice or microphone, so nobody knows if it's good enough. `interface/README.md`, "Hearing", `decisions.md` 33 |
| Interface: was it meant for him? | Works in made-up scenes | Where a voice came from, whether it was over his own, how long after his last word, and whether somebody, a painting or a television is seen there go to the mind as clues. Claude decides: his mind gets them in words. Only his own voice is dropped, by a strict rule. He never says that nobody's there. Never with a real microphone, camera or television. `interface/README.md`, "Was it meant for him?", `decisions.md` 72 |
| Interface: whose voice it is | Built, and switched on | An adult reads him eight sentences, from their own page, and he can then say how likely it is that it's them who speaks. On recordings of strangers he knew the adult 97 times in 100, and a child passed for one in fewer than 1 in 100. Nobody has measured a child against their own parent, nor his real microphones. It unlocks nothing. The model was changed on 1 Jan 2027 to the one that tells children apart best (`decisions.md` 79). `interface/README.md`, "Whose voice is it?", `decisions.md` 73 |
| Interface: a lesson by talking | Works with the agent's half and a pretend Claude. Switched on. The real Claude has only had a pretend lesson | He says eight short sentences, a visitor says each after him, and then looks at him. Then he knows their voice and face, for that day, and longer once an adult says yes on a page. Only whoever said yes can teach him theirs. Never with a real microphone, camera or child. `interface/README.md`, "A lesson by talking", `decisions.md` 78 |
| Interface: which voice is which today | On, and never with a real microphone | Voices that he hasn't learnt get a number for the day, in memory only, so that a visitor says their name once. On recordings of strangers two people hardly ever shared one, children included, but a third to two thirds of the lines had none. Never with sisters or brothers. The real Claude keeps visitors apart by it. `interface/README.md`, "Which voice is which today" |
| Interface: his voice | Works, on the Mac | He's George, a little livelier, chosen by the owner by ear for now. Figures are said in a few plain forms, and anything else is refused: a wrong number is worse than none. `agent-live` uses it. Never through his real speaker. `interface/README.md`, "His voice", `decisions.md` 34 |
| Interface: knowing a face | Works on photos | It knows the household on their own photos, whose names were mostly a photo program's guesses. Shrunk to what his cameras would show, it still names them 8 times in 10 at 2 m or 4 m, by which eye, and 5 in 10 in poor light. Whether it takes a stranger for one of them isn't clear yet. Never with his own cameras. `interface/README.md`, "Faces", `decisions.md` 41 |
| Interface: who is there | Built, and switched on | Voice and face together say who spoke, and faces who else is there and who was in the last 5 minutes. If the two say different people, he names nobody. Both by themselves were never sure of the wrong person, on the household's photos with strangers' voices, as long as no child's voice was learnt. In poor light from further off they're seldom both sure. Never with his own cameras or microphones, or with sisters. `interface/README.md`, "Who is there", `decisions.md` 77 |
| Interface: where a camera looks | Works with pretend cameras | From a place in a picture, which way in the room, and how his head has to turn. Each lens is measured once with a printed chart. Order 41 uses it, and 57 will. Never with a real camera or head. `interface/README.md`, "Where a camera looks", `decisions.md` 47 |
| Interface: timing the connection | Works with a pretend body | A few times a second, on the Mac: lost, late, silences, breaks and the difference between the two clocks, by the hour. Order 40 has to run it. Until then `interface-link --measure` does. Never with a real Pi or Wi-Fi. `interface/README.md`, "The connection, in figures" |
| Interface: finding his way | Works in simulation, with the real ROS 2 | He's sent to a place by its name, and arrived 53 times of 54 in an invented home (order 78). His name, a word, the page or his button ends a trip, and he never sets off again by himself. An adult makes the map by steering him, names the places, and marks the stairs, which his lidar can't see. **The way between two thin legs is shut until his depth sensors have looked** (order 75), so he goes round low tables, and nothing takes his sides or tail to where the lidar sees something. Among furniture that comes, goes and moves he arrived 119 times of 119 where there was a way, and touched nothing, in the fourteenth trial. With tables of other shapes, on one leg too, it was 114 of 121, and nothing touched. Among people who run and step out he touched nobody, and gives up more often (order 89). The last trial, after the code was tidied, agrees: 120 trips, nobody touched, and one low table by 4 mm (order 94). It takes doors from 600 mm, and up to about 90 ms each way to the Mac. His mind uses it since order 40. Never with a real lidar or floor. `interface/README.md`, "Finding his way", `decisions.md` 54, 58 and 64 |
| Interface: going to something that he saw | Works in simulation, with the real ROS 2 | "Come over here" (order 82): he turns his head to where a voice came from, Claude points at somebody in the picture, and he stops about a metre short of them. In 39 trips of 40 he ended 1.0 to 1.4 m from somebody, and he touched nobody. Any stop ends what he knew of a picture. The mind's half is order 83. Never with a real camera, neck or lidar. `interface/README.md`, "Going to something that he saw", `decisions.md` 87 |
| Interface: the adults' pages | Work with his real mind, on invented records | Reading, deleting, settings, marks, what he has in mind and putting it right, and switching him on, with a passkey, and never a password: `--invite` shows a code for a new phone. Faults and held updates come from `agent-live`. They need a record that he has brought up to date, and have to be started again after each update. Never on a real phone. `interface/README.md`, "The adults' pages", `agent/README.md`, "What the pages ask of his mind", `decisions.md` 40 and 52 |
| Agent and interface: the rest | Designed, and reviewed by the owner | Orders 43 (staying awake for longer), 57 and 76 (what needs his real cameras, microphones and lidar), 46 (the children's voices), 103 (looking again when he has arrived) and 104 (his maps go into the copies too). `agent/README.md`, `decisions.md` 25 and 28 |
| Everything else | Not started | |

Watch out for: several numbers in both `core/config.hpp` are guesses until the bench tests, above all
the braking rate and how soon the neck lets go of a twist. The top speed is held down to 250 mm/s until that is measured (`decisions.md` 3).

## Layout & conventions

- `src/robin/`: the Python package, for the Pi and the Mac.
- `safety-controller/`: the C++. `core/` decides, `firmware/` is the Pico, `sim/` is the simulated
  world, `emulator/` runs the firmware without a Pico.
- `test/safety_sim.py`: the Python side of the simulator, shared by the tests. `test/sensors_sim.py`: the Pico's sensor program by itself. `test/shared_faults.py`: faults that take several parts at once, by `HARDWARE.md`'s names. `test/room.py`: one invented room for all his pretend senses.
- Left and right are always the robot's own. Distances are mm, speeds mm/s at the wheel's rim.
- `bench/`: runs hardware tests from a Mac. `core/` is its own Pico's decisions. Its limits are never loosened to get a test to run.
- `agent/`: the agent's design. Later his public instructions and an invented household. What he's really like is in a private folder
  outside this repository, and nothing from it comes in here.
- `interface/`: what the Mac's program hears, says, shows and sends. `src/robin/joined.py` puts it together with his mind, and neither imports the other.
- `hygiene/`: the guard against private words. It runs from a bare clone, so standard library only, and
  Python 3.9.
- `HARDWARE.md`: wiring, electrical behaviour and where each hardware figure came from. The hardware
  side keeps it current. Read it before touching a pin.
- `hardware/`: his body in 3D, copied here by the hardware side from where it's drawn. Don't edit it here. The circuit boards are in `hardware/boards/`, whose scripts are their source.
- The rest of the hardware's design, parts and power are planned outside this repository. The numbers both sides need
  are not: see the second rule under "Working agreements". The simulator
  reads them from the same config.
