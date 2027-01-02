# Work orders

The queue for this project's planned work. Each order is one file, `NN-slug.md`, copied from
`TEMPLATE.md`. The order's own header lines are the record of its state, so this index
carries no status. To see the queue:

    grep -H '^Status:' work-orders/[0-9]*.md

`/phase-plan` writes orders, `/run-orders` runs them in executor subagents, and
`/work-order N` runs one by hand.

Messages between the coding, hardware and oversight chats are in `MESSAGES.md`.

An order quotes the review item it came from. `R1-4` is item 4 in oversight review 1's own
numbering, and `R1` is the review of 24 Dec 2026 against f432a58.

## What the queue is for now

Two stages, as oversight set out on 24 Dec 2026. **Stage 1a, the character, comes first:** he sees, hears,
talks and moves his head, and doesn't drive. Stage 1b is mobility.

- **1a:** the Pi's side, 21 to 26, building the design in `body/README.md`, and 32 to 43, building the agent's in
  `agent/README.md`. For the Pi's side, 21 and 22 come first, because they give the agent a body to talk to. 25 can be done at any point.
  **The owner has accepted 14's design.** 32, 48, 33, 49 and 34 come first: someone to type to, what must hold before a child tries him, a judge, a check that doesn't cut him short by mistake, and the choice of model. All five are done, and the owner finds him good
  company, so the rest is worth building. 38 (hearing), 39 (his voice), 35 (telling the adults, on their phones) and 36 (memory) are done too. 50 divided the agent's program in two, the mind and the interface, so that a chat can work on each. 37, 42 and 46 are the interface's now, and so is 41, his own half of "was it meant for him?". 43 needs both. 40, all of him in a pretend body, is done, and so is 77, the interface's half of it. 86 takes his mind apart into smaller pieces, and comes next. 68 and 69 run all of him at once, first talking and then driving: 69 is done, and 68 has its 20 runs to come. 91, which tidied his mind up before the review, is done. 53, 54 and 55, his day, his searching and his nightly dream, are done. 56 (knowing a face) and 57 (voice and face together, and who's in the room) are the interface's too. 58, the mind's half of 37, is done. 72 puts a copy of his record somewhere else, so that he can be got back. 81, a page of his own, of what he did and said he'd do, is done. 53 to 55 then build what his memory grows into, as agreed with the owner in `agent/memory-plan.md`. **The children don't meet him until he has it** (the owner, 27 Dec 2026). 46, the children's
  voices, comes last. The agent's paid testing is spread over three months' API credit: `agent/README.md`, "Testing, on the monthly credit".
  97 to 99 are the owner's, from 31 Dec 2026: voices and faces go into the sealed copies too, he offers to remember somebody and learns them by talking, and until then he tells voices apart for that day only.
  100 comes before names from voices are switched on: a voice is enough for bedtime, and anything serious takes voice and face. It's done. 101 is the mind's half of 98. 102 is the mind's half of 41: what he makes of the clues.
  44, on the Pi's side, comes before 41.
- **1b:** the safety controller, from oversight review 1 and the hardware side. Those are done, and so is 27, the
  memory of obstacles that came out of 03. 51 (stopping before the battery is flat) and 52 (asking for a charge) are built now, in simulation, to show what the hardware is missing. So is 59, the Pi's half of driving.
  60 to 65 came out of a search for what depends on the hardware and nobody had planned, and can all be done before anything is bought. 60 checks that he's wired right, with 61, which is done, to show what the depth sensors see. 62 reads the lidar and the gyro,
  63, which is done with pretend cameras, says where in the room a camera is looking (for 1a too), 64 watches the Pi's own heat, supply and Wi-Fi (for 1a too), and 65, which is done in simulation, tries finding his way on the Mac. 66, one pretend room round all his senses, is done: the drive in oversight's joined-up test needs it. 67, parts that fail together and a sensor bus that sticks, is done. 79, a stop for pushing on something with his tail or side, is done in simulation, and so is 80, which has the bench measure the current that it goes by. 70, which is done, keeps Claude's light dark when nobody is talking to him. 71, which is done, lets him drive without anybody talking to him. 78, which is done, put finding his way into the interface: he goes to a place by its name. 69 needs it, and 40 gives it to his mind. 73 to 76 are for furniture that comes and goes: the depth sensors tell the Mac what they see on the move (73, 74), a way under a table counts as shut until they've looked (75), and later his eyes check the map (76). 73 to 75 are done, in simulation. **Step 1 of the owner's road to real hardware ends with 68 and 69:** one command that runs all of him on pretend hardware, first a conversation with every link cut, then a drive.
  87, what cuts him off while he talks, is done (for 1a too). So is 88: while he sees no way his mind is told what he tries, and 85 lets him talk about it. 89, tables of other shapes and people who run, is done: he touched nobody, and a light table twice, which the owner accepts. 93 is done: when the Wi-Fi drops on a drive he says that, and not that something in him is broken. 94 is done: the interface's code is tidied, and the driving trial after it touched nobody.
  82, with 83, comes before the deep review (the owner, 1 Jan 2027): Claude is told where a voice came from, looks round, and works out for itself where to go. The owner's idea. Both are done. 103, looking again by himself once he has arrived, waits until after that review. So does 104, the owner's from 2 Jan 2027: his maps, and what was measured on him, go into the sealed copies too.
- **Either:** 11, the bench tool, and 30, its Pico's firmware, are done, and have never met real hardware. So are 31, the motor's voltage
  sweep, which settles the battery, and 47, which tests the relay transistor's gate.
  45 measures his braking on the floor. It's written, and is used in stage 1b.
- **Either:** 28 is done. Then 29: a list of what's wrong with him, so that he can say so. The owner's idea. 40 gives him the words.

Every component is at tier 1, where one agent works through the orders with `/work-order N`
(`decisions.md` 9, and 68 for the agent, which was at tier 2 until order 85).
