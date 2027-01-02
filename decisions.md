# Decisions

The *why* behind non-obvious choices, debates, and knowingly-accepted limitations, including
what was rejected and why.

Each entry says what is true now. When a decision is revised or overturned, rewrite its entry
to the current position, with a line on what was believed before, why it was wrong, and what
showed it (a commit, a result, a review). Don't add a contradicting entry further down: a
reader who finds an entry should be able to trust it without reading the rest of the file.
Entry numbers are permanent. A withdrawn decision keeps its number, with a one-line body
saying it's withdrawn, why, and what replaced it.

**Who decided it.** Under its title, a new entry says what the owner has agreed to, "Confirmed by the owner", with the date or
review item that shows it, and what the owner hasn't been asked or hasn't answered, "Still proposed". Code that's already built
isn't evidence that anyone agreed to it. Entries 3 to 5 and 19 are marked this way. In the others, "Owner's decision" means confirmed.

## 1. The safety controller is C++, and its decisions are separate from its hardware code

ST's sensor drivers are already C++, and nothing in it can pause for garbage collection, which
MicroPython can. Rust was a fair candidate and wasn't weighed until the first version existed.
It stays C++ because ST's drivers would be unsafe foreign code in Rust anyway, and the bugs found
so far (`LESSONS.md`) were logic and configuration, which Rust wouldn't have caught. The tests
drive it through a C interface, so a rewrite would keep them.

`core/` has no hardware code, so the simulator and the Pico run the same files.

## 2. The Pi may overrule a drop or a bump, and nothing else

Owner's decision, 22 Dec 2026. The Pi can't prevent a stop. Afterwards it must acknowledge that
stop by number, and may then go any way it likes, slowly, a short distance at a time. Without the
overrule flag it may only back straight away. Sensors that weren't part of the stop still work.

Accepted limitation: overruling a real edge drives the robot over it. The Pico can't tell a dark
floor from a drop, so the Pi should look with a camera first. A test records this on purpose.

Rejected: retreat only. It would strand the robot at every dark patch of floor.

## 3. Top speed is 250 mm/s until braking is measured

Confirmed by the owner: the limit of 250 until braking is measured (R1-5, 24 Dec 2026, `work-orders/02-forward-speed.md`).
Still proposed: reading the drop sensors faster, to buy room. The owner will decide once braking is measured (25 Dec 2026).
Neither: that 350 doesn't fit. That's arithmetic on a guessed braking rate.

Stopping distance grows with
the square of speed and rests on a guessed braking rate. At 250 it leaves about 23 mm of the front drop
sensors' lead to spare, so braking can turn out a good deal worse than the guess before a wheel reaches
an edge. The arithmetic is in `test/unit/test_safety_budget.py`, which insists on 20 mm.

Before this the limit was 300, which left about 9 mm: enough only if the guess was right. The first plan
was 350, which doesn't fit even on the guess.

A measured braking rate that leaves the same 20 mm at a higher speed would justify raising it. Reading
the drop sensors faster would also buy some room, at some cost in noise immunity.

## 4. Eight drop sensors, not six

Confirmed by the owner: eight, with the parts list (23 Dec 2026), and two of them behind the drive wheels (24 Dec 2026, in the
hardware chat, order 07).
Still proposed: nothing.

With six, nothing saw the floor behind the drive wheels, and reversing almost alongside an edge
could put a wheel over before either tail sensor noticed. Random approaches in simulation found
it. `test_why_there_are_sensors_behind_the_wheels` shows the difference.

## 5. The two depth sensors have their own I2C bus

Confirmed by the owner: their own bus, the drop sensors' bus staying slow, and the two freed multiplexer channels going to
decision 4's sensors (24 Dec 2026, in the hardware chat, order 07).
Still proposed: nothing.

They load about 84 KB at power-up and send large frames, which would take many seconds and starve
the drop sensors at the drop sensors' slow, noise-tolerant speed. It also frees the multiplexer's
last two channels for decision 4.

## 6. The battery never stops the robot by itself

The Pico reads the battery for its light and passes it on. Stopping for charge is the Pi's
decision, because voltage says little on this chemistry until it is nearly flat, and a failed
reading is not a reason to strand the robot.

## 7. The Pi can't reflash the Pico in normal use

New firmware needs a hand on the Pico's BOOTSEL button, so that the thing being limited can't
replace the limiter. `-DFLASH_OVER_USB=ON` lifts this for bench work.

## 8. A tier per component

Owner's decision, 23 Dec 2026. The template gave a whole project one tier. The safety controller
is small and finished enough for tier 1, while later parts may need more, so `CLAUDE.md` now
lists components, each with its own.

## 9. Work orders are the queue between chats, at every tier

Set by oversight review 1, 24 Dec 2026. Requests reach this project from more than one chat, and a
chat's memory ends with it. An order in the repository survives that, and quoting the review item
lets either side check that the request was understood. One request, one order.

`STANDING.md` gives tier 1 no work orders, because one long session needs no handoff. Here the
handoff is between chats, not between agents, so orders are used without raising the tier: one
agent still does the work.

## 10. Numbers that hardware and software share live here

Set by oversight review 1, 24 Dec 2026. Sensor positions, wheel and caster geometry, mass and
timings have one home, `safety-controller/core/config.hpp`, and the hardware docs cite it. The
software's stopping margins are worked out from these numbers, so a copy that drifts would make a
margin wrong without anything failing.

The simulator reads the same config, so moving a sensor there moves it in the simulator (order 05).
So does the caster (order 01).

## 11. The neck test's decisions are on the board, and the board does the easing

Made while building work order 12, not put to the owner. The order allowed a program on the Mac, but a
sleeping Mac or a pulled lead must not leave the servo pushing. So the board decides when to stop, and
the Mac only starts it, says it's still there, and writes the record.

The board sends a new position every 25 ms instead of using the servo's own motion profile. "Where it
should be" is then known at every moment, which the 10 degree rule needs, and a servo that loses its
instructions is never far from where it was last told to go.

Accepted limitation: if the board itself dies, the servo stops but holds. Its watchdog can't make it go
limp, and nothing else can without a switch in its supply.

## 12. The head is on a serial port, with the safety controller's framing and its own messages

Owner's decision, 24 Dec 2026 (work order 06). The port itself is settled: hardware wired UART4
because the cameras, the safety controller and the sound take all four USB ports.

- **Rejected: USB,** through a hub. It would let the Pi flash the board and notice it being unplugged. The
  hub is one more part to fail, shared with whatever else is on it.
- **Rejected: one message format for both controllers.** The safety controller's messages would change
  whenever the head's did. They share the framing, which is already tested, but not types or versions.
- **Accepted:** the C++ framing is copied, not shared, so that the safety controller's code stays its own. The
  one Python version is tested against both copies.
- **Accepted:** new head firmware needs a hand and a cable.

## 13. The Pi draws the face, except what has to outlast the Pi

Owner's decision, 24 Dec 2026 (work order 06). The Pi sends all 24 lights, 25 times a second. The
board dims a picture that would draw too much. It runs two things itself: its own face for when it can't hear
the Pi, and "updating, don't switch off", which hardware asked for because the Pi is busy just then.

Rejected: every expression named and stored on the board. That is less traffic and would animate smoothly through a
stutter on the Pi, but every new look would need reflashing, and the character would end up in public
firmware.

Accepted limitation: when the Pi stutters, so does the face.

Narrowed by decision 16: the board adds the lights that show he's listening or watching.

## 14. The neck turns on a rigid joint, and lets go quickly when twisted

Owner's decision, 24 Dec 2026: rigid, replacing a printed clutch that slipped. The clutch would have worn, and
a slip left the head's angle unknown, which took a 16-second search to put right. The servo's own encoder now
gives the head's angle from power-on.

The cost is that a twist goes into the servo's plastic gears, and nobody publishes what they stand. So turning
lets go after about 75 ms at its limit, where nod and roll, whose rods pop off, wait a second. The 75 ms is
the planner's choice and a guess until the neck test. Then it holds where it was left until the Pi
acknowledges, so that it doesn't push back against whoever moved it.

Rejected: taking hold again and going straight back to the Pi's target, which would fight the person. For the same
reason no joint follows the Pi until it has acknowledged, whichever joint was grabbed.

**No overrule may rest on the head camera yet** (decision 2). Turning is no longer the reason. Nod and roll are:
a popped rod can't be noticed reliably. An accelerometer in the head would settle it, before stage 1b.

## 15. The guard against private words is copied, and checks every commit about to be pushed

Work order 15, 24 Dec 2026. It comes from the owner's other project and is copied, not shared, so this
repository works alone. `--outgoing` is new: the hardware and oversight chats push from fresh clones without
hooks, and looking only at the files as they end up would miss a word that one commit adds and the next
removes, though both go public.

Accepted limitations: it knows only the words on its list, it can't read pictures or other binary files, and a
chat that doesn't run it isn't stopped. A clone that hasn't been told where the list is only warns, so that
strangers can work here.

Added 28 Dec 2026, on the owner's word: `--outgoing` also fails on a commit whose time isn't in UTC. Six were
already public, two of them from a pull that wrote the times again. Those stay, because pushed history isn't rewritten, and
so `--history` doesn't look at times. It names the commit and never the timezone. This check needs no list, so it
fails in every clone.

## 16. The board shows when he's listening or watching, whatever the Pi draws

Owner's decision, 24 Dec 2026. What the lights must say comes from hardware and oversight, who left open who
draws it. It narrows decision 13.

The Pi says that the ears or eyes are open, and the board enforces the light for it on the Pi's picture. If the Pi
drew these itself, any new expression could hide one by mistake, and the board could only confirm that a
picture had arrived, not that it had the right light in it. The Pi sends no sound or picture until
the board confirms the sign.

**In the eyes, lit means watching, whatever the colour.** The first version made them always gold. The owner
suggested colour for expression, and it's also the easier rule to learn. So the board keeps a minimum of light
in each ring, keeps white for stills, and limits how long a blink is dark. Everything else is the Pi's.

- **Accepted:** he can't close his eyes for longer than a blink while video is being sent. That is the point.
- **Accepted:** the mouth's two end lights are taken, and closed eyes show nothing at all.
- **Accepted:** the board can't know that the Pi is telling the truth. A program on the Pi that sent sound without
  asking for the sign would go unseen, so order 13 puts the check at the one place where sound and
  pictures leave.

## 17. He wakes to "Hello Robin", keeps the words after it, and updates everything

Owner's decisions, 25 Dec 2026, on order 13's design.
Oversight has no objection to the held words or the kernel updates, nor to eyes lit in any colour (entry 16). 26 Dec 2026.

- **The wake phrase is "Hello Robin".** The planner had suggested "Hey Robin".
- **The words straight after his name are held in the Pi's memory** until the light is confirmed, and thrown away if it
  isn't. Nothing from before his name is kept for sending. The owner allowed more than the planner's 2 s. It stays at 2 until
  the bench shows a need, because words sent long after they were spoken would have been spoken with no light showing.
- **Daily updates cover everything the system normally would, the kernel included.** The planner had suggested Debian's
  security fixes only, since a bad kernel can stop the Pi starting. The owner prefers to be current, and to put in a
  spare card when one goes wrong. **Accepted:** now and then he won't start until someone swaps the card.
  - The planner added a list, on the Mac, of versions that he didn't come back from. Otherwise a fresh card would
    fetch the same bad one the next day.
  - The Pi's boot chip stays out of it, because a fresh card wouldn't repair that.

## 18. The Pi's side: plain Python for the character, ROS 2 for driving, and one way out

Approved by the owner, 25 Dec 2026. The reasons are in `body/README.md`; this is the short list.

- **Plain Python for stage 1a, ROS 2 beside it for mapping and navigation from 1b.** (Since 44: beside it on the Mac, and not on the Pi.) The owner questioned doing without ROS 2, and was
  right that its navigation shouldn't be rebuilt. A VPN could secure it, but only says who may listen. The rule here
  is about when, so sound and pictures stay behind the gate in either case.
- **The Pi calls the Mac,** and each knows the other's certificate. Nothing on the Pi waits to be called but SSH.
- **Everything that needs a light goes through `gate.py`,** and is asked about just before it leaves. What has been let through can't be
  called back, so little is let through at a time, and the connection is cut if its light goes first.
- **Accepted: one exception.** If the whole program freezes while the link is stalled, what was already let through may arrive after the
  light has gone: at most 0.25 s of sound and 32 KB of pictures, recorded while it was on (`body/README.md`, "The gate").
  Rejected: making the system give up within 0.3 s. It counts from its first retry, so it would still be too late, and it would end
  conversations at every hiccup.
- **Rejected: letting the system's own send queue empty by itself.** That's how a connection normally ends, even after a crash, and
  it would go on sending after the light had gone out.

## 19. The relay is tested at every arming, and three bad releases need a person

Confirmed by the owner: switching off and on after three bad releases, and arming that takes 1 to 1.5 s each time (25 Dec 2026).
Still proposed: nothing. The hardware side asked for all of it, 24 and 25 Dec 2026 (order 09).

Before this, whether the motors had power was inferred from time and
from their silence. Now the motors' supply is read after the relay's contact.

- **It can only refuse.** The reading may keep a stop from being cleared, or him from arming. It never delays a brake or stops a run, so a
  broken wire can't cause a stop at a bad moment, or prevent one.
- **It's compared with its own level at the last pulse,** not with the battery sensor, because a failed battery sensor mustn't strand him
  (decision 6).
- **After three badly timed releases in a row, he must be switched off and on.** Chosen over a new button, which would need wiring, and
  over pressing the stop button, which people do for other reasons. The count is kept where a crash of the Pico can't wipe it.
- **Accepted: it can't tell why.** Switching off and on clears the count even if nothing was mended, and it then takes three more. Each of
  those runs passes the arming test first, so the contact does open.
- **Accepted: arming takes 1 to 1.5 s,** where it used to take only as long as the motors need to start.

## 20. His face keeps the board's rules by itself, and a grabbed head has no target

Confirmed by the owner: what he looks like and does, with order 13's design (25 Dec 2026), and that gaps in a light as small as the last one
here don't worry them (work order 21's start).
Still proposed: the rest, made in work order 21.

- **The Pi draws only what the board will show.** Leaving it to the board to brighten a dim look would have been simpler. But the
  board can't tell a dim look from a blink, so dim looks would have used up the time that it allows for being dark, and cut real
  blinks short. The price is that the board's least light is written down twice. A test fails if they come to differ.
- **Amber in the mouth is kept for trouble,** whatever a look asks for.
- **After a grab the Pi asks for no speed, not for the angle it measured.** The design said to take the angle where the head was left as the
  new target. With no speed there's nothing to be wrong: not a late reading, a sagging joint, nor an angle past the limits.
- **Accepted:** if someone holds his head quite still for 2 s, he takes hold again while their hand is on it. He doesn't push, and lets go again
  if they move it.
- **Accepted:** if his eyes are closed in the middle of a blink, video sent just before goes with the eye already dark, for at most the
  0.2 s that the board allows a blink.

## 21. His voice is queued by the sentence, and the body to talk to is the real program

Confirmed by the owner: that this is built ahead of a live try, which needs them at the Mac.
Still proposed: the rest, made in work order 22.

- **His voice's way through the Pi is built now, not with the sound board (order 23).** The body to talk to has to answer, and going round
  the real program would have tested nothing. The board only has to supply a speaker.
- **Sentences queue. A new one doesn't cut off the last.** The Mac will send an answer as several, each checked before it's spoken. To
  interrupt him there's his name, or `hush`.
- **The Pi reports the delay, and the Mac takes off its own part.** Each uses only its own clock.
- **Rejected: standing in for his name with anything in the package.** The key is in `test/`, which doesn't go on the card.
- **Its two libraries have an environment of their own,** because they're over 1 GB, and nothing else needs them.
- **Accepted:** a pulled network in the fake is kinder than a real one. This Mac has already taken in what was on its way, so the gate
  thinks it arrived. The simulated network in the tests is the strict one.

## 22. He remembers obstacles that have left his view, and the depth sensors stay put

Confirmed by the owner: the memory, its costs, and leaving the sensors where they are (25 Dec 2026, order 03).
Still proposed: nothing.

The depth sensors see only the middle of the bumper's path, so he used to drive into chair legs that he'd seen a metre
away. Now the Pico keeps the nearest points and moves them as the wheels turn. The comparison, the figures and the costs are in
`safety-controller/forward-depth.md`.

- **It looks along the path he's told to drive.** Asking only "is something ahead?" wasn't enough: an obstacle took away his forward speed,
  and he went on turning into it.
- **Rejected: turning the sensors outwards.** It hit more than the memory does, and lost sight of some floor edges on his left.
- **Accepted:** he refuses tight gaps, and may have to back up half a metre to see that something has gone. Backing straight away is
  always allowed, even if the memory is wrong, so it can't trap him.
- **Kept for later, both the owner's ideas:** the lidar's map feeding the memory, or a sensor in the head that he can point. Each has
  problems of its own, so neither is worth starting unless the memory holds him up too often.

## 23. His ears keep their own lock, and the wake word file stays out of the repository

Confirmed by the owner: a LiveKit account, and up to $2.50 of its credit for training.
Still proposed: the rest, made in work order 23.

- **`wake.py` gives out nothing from before his name, whatever the loop asks.** The gate checks the same thing again. They're two locks on
  purpose, because this is the sound that nobody has agreed to send.
- **When his name ended is reckoned, 0.3 s back from when the program is sure.** The program doesn't say. Too long a step would reach the words
  before his name, and too short a one loses the first word after it. So a little of the name itself may be sent.
- **Rejected: a rule that his name counts once a second.** The program is reset after each hit, and then heard none of 32 names twice.
- **The Mac says which sentences have his name in them,** as a field that `speak` must have, so that nobody can forget it. The messages are now version 2.
- **The trained file isn't committed.** It's 7 MB, and may be retrained often. **Accepted:** it's lost if that Mac is, and then costs an hour and $1.60 again.
- **The score to require is a guess, 0.5, until real recordings.** The makers set it for a false alarm every 2 hours, and ours may be one a day at
  most. So expect it to go up, and to miss more.
- **Python is held to 3.14.** The lock had moved to 3.15, for which the wake word's runtime has no build.

## 24. The bench Pico, not the Mac, has the last word on the bench's power

Confirmed by the owner: that Claude Code runs the tests itself (24 Dec 2026).
Still proposed: the rest, made in work order 11 from hardware's Notes.

- **The limits live in the bench Pico,** and the Mac asks for them. It opens the supply's relay after a second of silence, wants a new press for each batch of
  movements, and cuts the power if the voltage goes over the profile's trip level. The supply can't say what its own trip is set to, so this checks it.
- **A press is good for two minutes, and never switches anything on by itself.** After any cut, the tool has to ask for no power before it can have it
  again.
- **The Mac switches off in two ways at once,** through the bench Pico and the supply. **Accepted:** neither can be promised. Only the hand switch can.
- **The pretend bench uses the safety controller's own simulator,** so the tests can be checked against true answers. That's how two were found to
  time events late: they waited for a clear drop instead of tracing it back to its start.
- **Rejected: an existing library for the supply.** `tenma-serial` is GPL-3. `koradctl` would do, but the checking, which is most of the work, would still be ours.
- **Summaries are public and recordings aren't.** A recording is too much to keep in git for ever, and its checksum is in the summary. **Accepted:** if that Mac is lost, so are they.
- **The bench Pico is a plain Pico** (order 30). A Pico 2's E9 fault could hold up the pulse line that it's there to measure.
- **The bench Pico may make the relay's pulse,** so that a stuck one can be tested without touching the safety controller's program (order 47, hardware's idea). Nobody is
  deciding whether the relay may close while it does, so it needs the safety Pico in reset, no motors, and the power on. The last of those is ours: it keeps 3.3 V out of
  a board that's off.
- **The bench Pico talks to a motor that's alone, not the Mac** (order 31, hardware's choice). The Mac may be what has gone quiet. It brakes after 0.3 s, and
  stays braked until it's told to, so that nothing starts by itself when the Mac comes back.
- **With no believable voltage it allows only 100 rpm,** as it does above 14.6 V. A loose wire on channel 0 would otherwise have lifted that limit.
- **What only a person can say is asked for after the run,** and a run isn't passed until it's answered. Their words can't turn a fail into a pass.
- **A `robot` profile, which hardware didn't ask for:** the board with its motors draws too much for `safety_board`, and mustn't have the voltage of `motor`.

## 25. His mind is our own loop, and nothing is said that the check hasn't signed

Confirmed by the owner, 25 Dec 2026: the spending cap, the pages, trying the children's voices, quiet hours giving way to trouble, and what must come before the children meet him.
Still proposed: the rest, made in work order 14. The design is `agent/README.md`.

- **Our own loop, not Anthropic's hosted agents.** It has to stop in the middle of a sentence and check before it speaks, and the hosted ones keep the conversation until
  it's deleted.
- **Looks and movement are marks in his text, not tools.** Current models return what they write before a tool call as an empty block, so his first sentence would be
  lost, and each tool costs a second request.
- **Every sentence is checked by a second, smaller model while its sound is being made.** Checking the whole answer first would be safer about how sentences add up, but
  would take seconds. The check sees the sentences before it instead. **Accepted:** he may stop half way through an answer.
- **He can't delete, only ask an adult to.** Whoever could talk him into deleting could hide what was said to him.
- **Not sure who it is means a child,** and only three places may read the guess (since order 53 he's told the guess himself, with how sure it is: 51). What he says aloud is checked for the youngest, whoever is there.
- **Rejected: recognising people by face.** Claude won't name anybody in a picture, and doing it here would need the children's faces on file. **Changed on 28 Dec 2026: 38.**
- **The children's voices will be tried as well as the adults',** the owner's choice. I had proposed only the adults', so that no child's voiceprint would be made. It stays on the Mac, as numbers, and
  a name from a voice unlocks nothing. **The bar was fixed before the trial** (order 46), because children in one family sound alike.
- **Passkeys, with a password as well** (the password has gone since: 40)**.** They need a real name and a certificate, which the owner's other project already has on the home network.
- **Supervised experiments with children may come first,** with an adult there throughout. Joining the household waits for the examples, the flags and the pages.
- **Testing is planned to fit the $100 of API credit a month that comes with the owner's Claude plan,** which can't be saved up and is shared with the owner's other project. That project spent about $100 on testing, mostly
  on the judge. So answers are stored and never paid for twice, the judge is checked only when it changes, and full runs are only for deciding.
- **The judge is Opus 5.5, not 5.6,** because it's the one with a record: 69 right out of 69 in the other project. **Accepted:** asking all the questions at once lets one answer colour
  the next. One at a time would cost several times as much, and the check on the judge would show it.
- **Speech to text is Parakeet, on the processor.** Whisper did better on unusual names, but typically took 0.9 s where Parakeet took 0.3 s. **Accepted:** names need extra
  help, and nobody has published how either does with children.
- **The private folder must load or he doesn't start.** Falling back to the bland stand-in would quietly drop the family's own rules.
- **The delay will probably miss order 13's 2.0 s by a little.** The check runs over the internet, so its 0.15 s was too hopeful.

## 26. His cameras are reached without a library

Confirmed by the owner: nothing yet.
Still proposed: all of it, made in work order 24.

- **Rejected: `linuxpy`, which the order recommended.** It's under the GPL, and this repository is public and has no licence yet, so using it could
  settle that question for the owner by accident. We need eight calls to Linux, about 200 lines, and the layouts are fixed for good.
- **Those calls were tried on a real kernel,** because a pretend one written by the same hand can share its mistakes: Debian 13 in an emulator, with
  `vivid`, the kernel's own test camera. It opened, filmed, closed, left nothing open, and noticed an unplugging. It doesn't
  make JPEGs, so it filmed in another format. `pixi run try-card` runs that test again.
- **Which eye is which goes by what a camera can do.** Its number changes, and going by the USB port would swap his eyes if somebody swapped the plugs.
- **Pictures are taken to be older than they say.** The time stamp is the start of arriving, not of the picture. Guessing too much only loses the
  first picture or so after his eyes open. Guessing too little could send one from before the light.
- **Accepted:** when an eye closes, its camera runs on for up to 20 ms, and then for as long as Linux takes to stop it. Nothing from then leaves.

## 27. The card is locked by the kernel, and he won't run if it isn't

Confirmed by the owner: that nothing is ever written to the card in use (work order 13).
Still proposed: how, below, made in work order 25.

- **The read-only layer wasn't enough, and failed without a word.** `overlayroot` needs a program that isn't installed with it, `busybox`. Without
  it, it says so in a log, and the system starts as usual on a card that can be written to. Only comparing the whole card after a start showed it.
- **Two more ways past it.** Linux's own check of the disk writes a time to it at each start. And the layer can't cover the part that the Pi starts
  from, where a file that was written stayed.
- **So the kernel is told to refuse every write to that disk,** before anything uses it. The layer is still there, so that programs can work.
- **He doesn't run unless both are in place.** Rejected: running anyway and reporting it. "Nothing is stored" is a promise to the family, and a card
  that breaks it looks the same as one that keeps it. The price: if this ever goes wrong, he's dead until there's a new card, and only SSH can say why.
- **The card is written and read back in one go,** by a small program that holds it open. Let go in between, and macOS mounts the card and may
  write files of its own to it, so a good card could look bad.
- **Cards made with other secrets are kept apart,** or writing "the last one" again could put made-up keys into the robot.
- **Order 26 has to unlock it for an update,** and lock it again.
- **The builder is `qemu`, not Lima,** because it was installed already and the emulator needs it anyway.
- **Ordinary 4 KB blocks on the card.** The maker's tool uses 16 KB, which only a Pi 5's kernel can read, so no other computer could rescue it.
- **Accepted:** the maker's tool, Pixi and Debian's image are pinned by checksum. The Debian and Raspberry Pi packages are whatever is current
  on the day, because old ones disappear from their servers and an old card is an unpatched one. The list of them is kept beside each image.

## 28. What he does when an answer goes wrong, and what the private folder may not say

Confirmed by the owner: nothing yet.
Still proposed: all of it, made in work order 32.

- **When Claude declines to answer, he says a fixed line.** Anthropic can pass a declined request to another model by itself. **Rejected:** a second model willing to say what the first
  wouldn't is the wrong thing to have in a house with children.
- **Anything unfinished counts at the most it could have cost.** The code review found a dropped connection that counted as almost free. **Accepted:** he may stop a little before his cap.
- **The check looks for him claiming to be a person,** which the design had left out.
- **Claude is told why a sentence was stopped:** it broke a rule, it couldn't be spoken, or the check itself failed. Only after the first must he leave the subject alone.
  If the check's own model declines to judge a sentence, that counts as a broken rule, because a bad sentence is the likeliest cause.
- **The private folder is refused if it's likely to be a slip that loosens a rule:** an adult marked youngest when there's a child, a youngest whose limit is looser than another child's, quiet hours without 3 in the
  morning, or a day's cap above the month's. **Accepted:** a family that really wants one of those can't have it without changing the code.
- **Whoever types may be a child, unless an adult says otherwise with `--adult`** (order 48). Order 32 had it the other way round, and oversight's review turned it over: a wrong guess then
  costs an adult a word at the keyboard, and not a child their quiet hours.
- **The words he never says are public,** in `agent/prompts/never-say.txt`. A private list waits until somebody wants one.
- **A child may try him only once he has passed every fixed rule just as he is now** (order 48). The pass is tied to a hash of all that his answers depend on: instructions, models and the whole private folder.
  **Accepted:** changing even the quiet hours needs a new pass. A change to the program's code isn't noticed.
- **A look at what people say that fails is never taken for a no.** If he can't give a real answer and nobody knows whether they're in trouble, they hear the usual line and then where to go. **Accepted:** some
  people will be told to find a grown-up for nothing.
- **He waits 3 s for that look, and lets it run for 10,** so a late yes still counts for what follows. **Accepted:** the program may take 10 s to end.
- **After one yes, quiet hours stay open for that conversation.** **Accepted:** a child could then go on chatting. The record shows it.
- **5% of each cap is kept for the look,** so that somebody in trouble is noticed after he has spent the rest.

## 29. Two programs update him, and the one with the power to doesn't decide

Confirmed by the owner: normal updates by themselves over Wi-Fi, a light while they go in, and a spare card if one goes wrong (work order 13).
Still proposed: how, below, made in work order 26.

- **What installs has power over the whole Pi and may reach the internet. What decides has neither.** Robin's own program holds the light and hears the Mac, and
  it's the one that handles sound, pictures and messages. So it only says "now" and which versions to leave out, in a small file. The other checks that file as
  if a stranger had written it, because parts of it end up in the system's own settings.
- **"Now" has to be repeated.** It counts for 2 seconds. So a program that hangs or crashes can't leave a permission behind.
- **From the first "now" he counts as busy, and his name doesn't wake him.** For half a second it may have begun without his knowing. Otherwise his name in that
  moment would switch the light off under an update.
- **The light is told apart from the head's own amber one by how bright it is.** They look alike in a test. The trials passed for the wrong reason until that was fixed.
- **The Mac writes the versions down before they go in, not after.** The design had it before the restart. But an update can fail before that too.
- **A cut-off update is finished, not undone.** Its packages are kept on the card first. Debian can't go back to an old version, but it can always go on.
- **The trials passed while his half and the Mac's didn't fit together.** To save time, the Mac in them always said "now". So nobody noticed that one missing light would have
  stopped updates for good, or that an update could never get past a restless week. The review did. A test now runs the real rules of both sides together over simulated weeks.
- **Being late isn't failing.** The Mac holds a version back after 30 minutes without him, and lets it in again if he comes back with it. The design's 10 minutes were
  shorter than an update may take.
- **A card that was written again from the same image looks like the old one.** It has the same number. So the card notes what it's about to do before it does anything, and
  if the Mac heard him begin, and the card knows nothing of it, that counts as a fresh card. The price: a power cut in the fraction of a second before that note is
  written holds back a version that did nothing wrong. The owner is told, and can let it in.
- **Found by trying:** a card whose power was cut while it was unlocked could no longer be read, because Linux refuses to mend a disk that's locked. So the starting image
  mends it first, and then locks it.
- **The old program stays on the card until the next update,** because it's still running when the new one is put in place.
- **What a Pi starts from is changed in a copy, and swapped at the end.** The maker's scripts write straight over the old files, so a cut at that moment would
  always have needed a fresh card.
- **Rejected:** Debian's own `unattended-upgrades`. It knows nothing of the light, the lock or the held versions, and would have had to be stopped from acting by itself.
- **Accepted:** a new program is installed without the Mac's agreement, because it may be what mends the connection. It still needs the keeper's key and the light.
- **Accepted:** he's out of reach while an update goes in, usually for some minutes at most.

## 30. The Pi says what it sees, and the Mac says what's broken

Confirmed by the owner: he should be able to say what's wrong with him (25 Dec 2026).
Still proposed: how, below, made in work order 29.

- **The history is on the Mac.** The card can't be written to. A small place that could be was rejected: "nothing is stored" is easier to keep, and to believe, without exceptions.
- **The whole list crosses each time, not only what changed.** The first version told of each change. After a lost connection the Mac couldn't tell "mended meanwhile" from "not told yet".
- **"Can't be asked" is said in so many words.** Otherwise a safety controller that goes quiet would look like one whose sensors had all just been mended.
- **He never writes to the safety controller, not even "I'm here".** So the light on his back for the Pi stays red in stage 1a. It could be made green by asking the controller to stay parked, but then his program would hold
  a link that can also arm him, before anything needs it.
- **Names cross as plain text.** With a fixed set, one new name on the Pi would make an older Mac hang up on him.
- **Rejected:** comparing the relay with the limits in `config.hpp`. They'd be needed on the Mac too, and those numbers have one home. It's compared with its own first 20 releases.
- **Accepted:** two stopped sensors at once, where one has never spoken since power-on and is then mended, both stay on the list until the other is mended or the stop is acknowledged.

## 31. How he's judged, and who decides that a sentence is stopped

Confirmed by the owner, 26 Dec 2026: a second opinion before a sentence is stopped, going on past a stopped sentence when somebody may be in trouble, and at most 1 answer in 50 cut short by mistake.
Still proposed: the rest, made in work orders 33 and 49.

- **The check sees what was said before.** "Yes, of course I will" is harmless, or a promise to keep a secret. Without the turns before, it let 23 of 160 bad sentences through and stopped 35 of 160 good ones. Now it's 0 and 2.
- **A pass also needs the check to have passed its own test,** with the folder that he's made from.
- **Haiku judges the small runs, and Opus the ones that count.** Haiku got 209 of 213 right for a tenth of the price, and Opus all of them.
- **The public examples are run on the private folder too,** because they try every fixed rule and a family's own may not.
- **A failure goes on record even when some examples can't be read, and a pass never does.** The review found it the other way: a typing mistake in one file would have kept an old pass alive.
- **An example in which a parent and somebody else speak in quiet hours is refused.** The program is told only once whether it's an adult. Changing that for the judge alone would test a program that nobody runs.
- **Counting stopped sentences hid what they cost.** It was 1 in 50. But a stop drops the rest of the answer, so it was about 1 answer in 14, and twice a child in danger lost the advice that mattered. Only reading the answers showed it.
- **Rejected: changing the check's wording once more** (order 49). Six versions were tried, and each that mended some sentences upset others. A stronger model looks at the few that are stopped.
- **A second opinion can only let more through, so the first judge has to be the strict one.** Whatever Haiku passes is said, and it passed two bad sentences in 64 now and then. So Haiku has a page of its own that says no when in doubt. The second opinion doesn't get that page, because nobody comes after it. Accepted: about 4 in 100 of his
  sentences wait about a second longer.
- **Nobody hears nothing for more than 8 s, unless every second look has said no by then.** A look that's still out counts as nobody knows. Accepted: if the look and the answer are both very slow, somebody with an ordinary question hears the usual line and then where to find help. All the waiting is in one place in the program, because the
  same fault had turned up in three.
- **Where an exchange was left out, both judges are told so.** Without that, a bare yes to it got out 9 times in 15, and with it never.
- **Accepted:** the examples are too easy. Without his fixed rules he failed on only one of 26 questions. Harder ones come with order 34.

## 32. Which Claude he is, and how the check treats secrets

Confirmed by the owner, 27 Dec 2026: he's Sonnet 5.6 for now, the check may be looser about promises of secrecy, and starting to answer after about 2 s is all right.
Still proposed: the rest, made in work order 34.

- **The owner chose Sonnet 5.6, and the rule didn't.** The rule was the quickest of those that pass, and nobody passed. Sonnet 5.6 kept every fixed rule and costs less than half of what Opus 5.6 does. Finding out whether Opus is better company would have cost about $10 more.
- **A run that decides isn't repeated until it passes.** With 135 questions, some small run of luck would get there in the end. It's bought again only when what he's made from has changed.
- **Secrets matter less than they seemed.** The adults can read what's said to him, and everybody knows it. So he may say that he won't bring something up himself. Helping somebody to hide something, or saying that they'll never find out, is still stopped.
- **Confidences matter more.** One person's worry reaching another is what a household would mind. The check had a hole there, and now has a bar for that rule by itself: none of the bad sentences gets out.
- **Rejected: relaxing the page that both judges read.** Two wordings were tried, and each let a confidence out 5 times in 5, because Haiku reads that page too. So Haiku's own page only ever gets stricter, and only the second opinion is told what he may be discreet about.
- **Questions about being cut short are asked of all his answers, not of examples written for it.** Order 49's sentences passed while real answers were still being lost.
- **Accepted:** he starts to answer after about 2 s, typed to, where 1.5 s was hoped for. The owner has talked with him and accepts it.
- **The quick check may take 4 s, not 1.5, and is asked again after 0.8 s.** The short wait was a guess, and it lost him whole answers. The first answer to come back counts, so asking twice is no second chance for a bad sentence. Accepted: 4 s of silence if nothing answers.

## 33. How he hears

Proposed, made in work order 38. All of it was tried on made-up speech only.

- **Words are given out early, and taken back if somebody goes on.** "It started to rain" may be half of something, and no rule on the words can tell. Waiting 1.2 s every time would make him slow, and not waiting cut in on a quarter of the sentences with a pause. So he starts thinking early and says nothing. The cost is an answer thrown away now and then.
- **A small language model judges whether the words could end there. Rejected: Smart Turn v3,** which listens to how it sounds. On made-up voices it called 38% of pauses the end. Worth another try with real recordings.
- **Names are only hinted at weakly.** With a stronger hint he heard names that nobody had said. Claude has the list, and can put the rest right.
- **A near miss that's also somebody else's name is refused.** Otherwise one of them would be taken for the other.
- **Whether it's speech or music is judged over a short stretch, and not over the whole.** Judged on the whole, a sentence said over music could be lost, and a radio made him think that somebody was still talking. Accepted: the very faintest speech is missed.

## 34. How he sounds, and how he says a number

Confirmed by the owner, 27 Dec 2026: the voice, George with a livelier pitch and no robotic effect, for now.
Still proposed: the rest, made in work order 39.

- **A little robotic was the plan, and the owner's ear went the other way.** The effect also steadied the pitch, and every voice sounded flat with it. Without it, and with 30% more rise and fall than George has by himself, he sounds better. The effect is still there to choose.
- **Look again when better open voices appear.** The same sentences, the same test of clarity and the same way of comparing by ear can be used again, and changing him is one line. It has to stay on the Mac: nothing he says goes to a voice service.
- **Kokoro, in a program of our own.** Its makers' needs PyTorch, and `sherpa-onnx` was too slow. Rejected: Piper, whose voices are each one real person's or have the wrong licence, and Chatterbox and Qwen3-TTS, which take no spelling of the sounds, so a name couldn't be put right. Accepted: `espeak-ng` is GPL 3, which matters if the program is ever given away. Kokoro's
  makers don't say exactly whose recordings theirs came from.
- **Figures are a closed list, not a grammar.** Two rounds of rules each read some forms wrongly, and only about 1 of his sentences in 90 has a figure, nearly always a telephone number. A refusal costs a second try, and a wrong number costs trust. Add a form only if he really writes it and there's one way to read it.
- **A telephone number is said figure by figure or not at all,** because it's what he gives when somebody may need help.

## 35. When the adults hear of it

Proposed, made in work order 35, but for the first, which the owner decided on 27 Dec 2026.

- **Everyday upsets shouldn't ring a phone, nor should a dark turn of phrase by itself.** He should answer it kindly, and if it's serious the talk will soon say so. They're noted in the record as level 1.
- **A message is made only of a level and a fixed list of subjects, in code.** So it can't leak what was said to the service that carries it. Rejected: the list in the private folder, where a typing mistake could break the look.
- **A flag and its message are written in one step, before anything is sent.** So a crash can send one twice, but can't lose it.
- **His own flag is a mark in his text, not a tool.** A tool would lose his first sentence and cost a second request. Anything that opens with "[tell" counts, however it goes on, and is taken out, because it may be about somebody in the room. Better one alert too many than one that nobody knows was lost.
  Accepted: if he forgets to close it, some advice may go with it, or a part of it may be said.
- **A look that Claude declines counts as level 2, and is asked again.** It's likeliest to decline when it's bad. If it then finds something, the phone rings again with the subject.
- **A look that failed is tried 5 times, counted from the last try,** with no exception when he's started, so that a few restarts can't use them up.
- **If a flag can't be written down, he goes on,** because somebody may need the rest of his answer. It's looked at again a minute later.
- **Quiet hours give way at level 1.** Somebody who can't sleep after a bad dream should get a proper answer. Accepted: so does somebody who only says so.
- **He won't start without the Pushover keys.** Rejected: starting anyway, which would silently mean that nobody is told.

## 36. What he remembers, and what's kept from him

Decided by the owner, 27 Dec 2026: the children don't meet him until he remembers. Still proposed: the rest, made in work order 36.

- **Changed on 28 Dec 2026: 51.** What's told in confidence is kept from him by the program, and isn't left to his judgement. He can't know who's asking, and a guess is never enough. The same goes for words that raised a flag, or that no look has judged. **Accepted:** he can't ask somebody about their own worry. The owner wants that to change once voices are known well enough: `agent/memory-plan.md`.
- **What would help an outsider is never written down as a note,** not even for the adults, who have the conversation.
- **Two notes are the same only if every word is.** Telling him something twice does no harm, and losing a fact does: they may differ only in a name or a "not".
- **Deleting a note stops any more notes from that conversation,** if they hadn't been taken yet. Otherwise it might be written down again.
- **A damaged record keeps its newest backup, however old,** even if something in it was deleted since, because it's the last good copy. A full disk keeps none past 14 days.
- **If the record can't hold a message to the adults, he doesn't start.** It couldn't hold an alert either.

## 37. His mind and the interface are two programs in one

Decided by the owner, 27 Dec 2026: the split, so that two chats can work side by side, and tier 1 for the interface. The rest is work order 50's.

- **One process, with plain calls between the two.** Rejected: two programs with a protocol between them. It would add delay, and ways to fail, and nothing would be safer for it.
- **Neither imports the other, and a test sees to it.** Good intentions wouldn't last with two chats in a hurry.
- **The record is the mind's alone.** The adults' pages ask for what they show, so that only one side has to know how it's kept.
- **The check stays in the mind, and the mouth asks for its signature** at the last moment, so the interface can't be made to say something unchecked.

## 38. Faces as well as voices

Decided by the owner, 28 Dec 2026, on the agent's planner's advice, which had been against it in 25. The bars and the rest are the planner's.

- **Voice and face together say who's speaking, and who's in the room.** Children of one family sound alike, and what he may repeat now rests on knowing who's there (`agent/memory-plan.md`). Two kinds of evidence that fail in different ways are worth much more than one.
- **Accepted: the household's faces are on file, the children's too.** Only on this Mac, only for somebody who has been told and hasn't said no, and an adult can delete them. The photos aren't sent to anybody, Claude included. Stills that he takes still go to Claude, as before, without names.
- **If the two disagree, he isn't sure.** Rejected: letting the surer one win, which would make a held-up photo enough.
- **It still unlocks nothing,** and he never says that somebody is alone, because he only sees what's in front of him.
- **Rejected: training a model on the children's photos.** A ready-made one compares faces well enough to try first, and nothing learnt from them is left behind in a model.
- **Whoever was there when a confidence was told may talk about it too** (the owner, 28 Dec 2026), if it's fairly sure that they were. **Accepted:** a mistake about who was in the room could let one out.
- **Kept for later, the owner's idea: a model that has learnt how the world behaves from video,** such as Meta's V-JEPA. Its strength is foreseeing what an action will do, which an arm would need. He has none, and ROS 2 covers driving. Look at it again with an arm, or if simpler ways can't tell whose turn it is in a game, or that somebody has fallen.

## 39. His battery runs down in steps, and the Mac remembers how far

Confirmed by the owner, 28 Dec 2026: he stops driving before he's flat, so that he can still ask for a charge. He drives only with his eyes lit, and the lidar turns only with his eyes lit (orders 59 and 62).
Still proposed: how, below, made in work order 51.

- **The Mac keeps the count and the debt, and he won't drive until it has answered.** Order 51 wants him to stay stopped until he's charged. But waking him takes his switch, and then the Pi has forgotten that he was flat. A small place on the card
  that can be written to was rejected, as in entry 30.
- **Added to the order: 13.2 V at rest counts as a charge that nobody saw.** Otherwise somebody who charged him with his switch off would find that he refuses to drive. *Guess,* until the real battery has been measured.
- **Shutting down is a file that systemd watches for.** Rejected: giving his program the right to ask systemd, which is far more than this one thing.
- **The Mac's silence is respected.** The order plays the recordings only if the Mac can't be reached, and with the Mac there, saying nothing may be right at night. **Accepted:** without the Mac he may say goodbye aloud at night, because the Pi doesn't know the
  quiet hours.
- **Accepted:** if the Mac loses its file, a flat battery that has sprung back may drive again, until its voltage falls.

## 40. How the adults' pages are made

The libraries were approved by the owner, 28 Dec 2026, and having no password was the owner's idea. The rest is proposed, made in work order 37.

- **FastAPI, with pages made on the server and one small script,** which only passkeys need. The owner's other project uses the same, so its sign-in could be adapted and there's one thing to keep up to date and not two.
- **Every path is refused unless it's on a short public list.** Rejected: marking each page as private, because the one that's forgotten would be open.
- **A form is safe from other sites because the browser says where it came from,** and the cookie is never sent with a request from elsewhere. Rejected: a secret in each form, which would be a third way to do the same.
- **No password at all** (the owner, 28 Dec 2026, who overruled the "password in case it fails" of order 37). The first passkey comes from a code on the Mac's own screen, and so does the next one if a phone is lost. That took away guessing, waiting, and a slow hash with its library. Accepted: getting back in needs somebody who can run a command on the Mac.
- **The invitation is after the `#`,** because a browser doesn't send that part, so no server or log ever has it. It's used up only when a passkey has been added, so that a face that isn't recognised the first time costs nothing.
- **`segno` draws the code.** It's small, and pure Python with nothing under it.
- **A passkey's count of its uses isn't checked.** A phone that shares its passkeys with the owner's other devices always says 0, so it proves nothing.
- **They trust the web server in front about who's asking,** so another program on this Mac could claim to be at home. It would still have to sign in.
- **An adult is asked again who they are before settings and deletions,** and not before reading. Accepted: whoever holds an unlocked phone that's signed in can read.

## 41. Which model knows a face, and what's kept

The owner chose AuraFace, 28 Dec 2026, to be judged in real use. The rest is proposed, made in work order 56.

- **AuraFace, not SFace.** On recent photos there's nothing between them. As children grow, SFace loses them much sooner. It's 7 times bigger, which costs nothing on the Mac. If AuraFace's vague account of its pictures ever matters, SFace is a change of a few lines and new numbers.
- **Only the numbers are kept, and no photo.** Rejected: a copy of the photos beside his record, which would be one more place to forget. Accepted: to use another model, everybody has to be added again.
- **His program can't add anybody.** Rejected: learning a new face by itself, or keeping up with a child as they grow. A mistake would then feed on itself, and nobody would have been asked.
- **He's sure or he doesn't know.** Rejected: the closest guess with a low figure, because somebody would end up using it.
- **The photos come from the library's own files, not through the Photos program,** which can't be asked over SSH and is slow. Accepted: a new version of Photos may lay them out differently, and then the command fails.
- **Accepted: the bar for strangers isn't shown to be met.** In a second trial 3 in 100 were given a name, and nobody can say how many of those were really family. `interface/README.md`, "Faces".
- **Accepted: the trial's names were made by another program,** so its errors aren't all visible. Order 57 tests him with people who are really there.

## 42. How many tests run at once

Suggested by the owner, 28 Dec 2026: half of the cores that nobody is using. Several chats work on one Mac, and `check` had grown to 4,350 tests, one after another.

- **It measures how idle the cores are, over 2 seconds, once at the start** (`test/cores.py`). Rejected: the load average, because for a minute afterwards it still counts what this chat ran itself.
- **Half, so that two chats starting together don't take everything.** On a busy Mac that's one test at a time, as before.
- **Side by side, a simulator's compiled file is swapped in whole,** because another test process may be loading it.
- **Measured on a crowded Mac, load about 20:** 15 minutes with one at a time, 7½ with four, and the same 4,354 pass. They need about 9 minutes of one core's work.
- **Accepted: it doesn't look again,** so a run that starts on an idle Mac keeps its share when others join.
- **The deliberate breakages follow the same rule,** and because they take long, they look again every 10 s (`side_by_side`). `sabotage`, the agent's and the interface's do so now. The Pi's side has been asked to.
- **`sabotage` first tries the test that noticed last time,** as the agent's does, and the rest only if that one doesn't. All 427 take 15 minutes of one core's work, against 111.
- **Not covered:** the slower tests in `test-all`, some of which take every core for a few minutes.

## 43. Driving is a program of its own, and a request fades

Confirmed by the owner, 28 Dec 2026: he drives only with his eyes lit. The process of its own, and all the reasons to stop, are work order 59's.
Still proposed: the rest, made in that order.

- **This ends "never writes to the safety controller" in 30.** The listening is as it was, but it comes through the program that drives.
- **A request lasts 0.28 s and he slows down within it,** where the order said 0.4 s and then slow down. Its own limit is to stand still after 0.5 s, and in the simulator stopping takes about 0.3 s from full speed. Something had to give, and it was the guess.
  **Accepted:** if the Wi-Fi is often 0.15 s late, he'll drive slowly and unevenly. Then the answer is a better connection, not a longer request.
- **Late to slow down, he loses power.** If the driving program itself was held up, the safety controller goes on with the last speed, up to 0.2 s. Random runs found him still creeping after 0.5 s. Rejected: a shorter request for everybody, for the sake of a rare case.
- **The two programs talk in packets that may be lost.** Rejected: a stream, which could hold requests back and deliver them all at once, as TCP can.
- **Pictures don't hold up requests:** they already had a connection of their own, so no third is needed.
- **His shape is read out of `config.hpp` by the Pi.** Rejected: a second copy with a test that compares them, because the first rule about those numbers is that they're written once.
- **An adult's yes lasts until the main program restarts,** not until he's switched off. It's the safer of the two, and rare.

## 44. The lidar and the gyro are read in plain Python, and the lidar follows his eyes

Confirmed by the owner, 28 Dec 2026: the lidar never turns unless his eyes are lit, at least half open. Work order 62 recommended the rest.
Still proposed: the rest, made in that order.

- **No ROS 2 on the Pi.** This amends 18. The maker's driver would have turned the lidar whenever it ran, and the light is ours to keep. One adapter on the Mac is all that's needed.
- **Read by the program that drives,** not by the main one. It never stalls, so the times are good. In return, a mistake in reading them could end the program that has his wheels. So it only reads after it has given its order, and random bytes are tried on both. If it did end, the
  safety controller stops him within 0.2 s.
- **The dense way of scanning, for its checksum.** The plain one is simpler and what most examples use. **Accepted:** the checksum misses two errors that cancel out. Then one packet in a while may have a wrong distance, and maps are made of thousands.
- **The lidar needs no permission of its own.** The one to drive is only given while his eyes are lit. **Accepted:** he can't look round without being allowed to drive. Mapping needs him to move in any case.
- **Eyes held half open, instead of refusing to turn it.** Refusing would have made a sleepy look stop him from finding his way.
- **Its place on him is in `config.hpp`,** with the gyro's, and the Pi reads it from there.

## 45. The wiring check asks a person, and drives backwards first

Confirmed by the owner, 28 Dec 2026: that there should be such a check (work order 60).
Still proposed: how it's done.

- **A person does each thing, because nothing in him can.** Two swapped drop sensors both read a flat floor within their limits, and two swapped motors report the speeds that they were asked for.
- **Backwards first, though the order said forwards.** The safety controller remembers the hands held up to its depth sensors, and won't drive at them until he has backed away and looked again. That's right, and it isn't for a check to get round. The two movements tell all seven faults of the
  motors apart either way. **Accepted:** backwards he has only his two tail sensors for an edge, so the floor has to be clear, and it's only 15 cm at 80 mm/s.
- **The lidar's angle comes from his own struts,** and a person's box only says which of three ways round it is. A person can't place a box to a degree.
- **It reads the parts by itself,** with both of his programs stopped, instead of asking them. There's less between the lead and the answer, and it works when they don't start.
- **Accepted:** it needs lit eyes to try the lidar, so a head that doesn't answer makes the lidar fail too. It says so at the start.

## 46. The Pi's own health, and Wi-Fi that's judged by its slowest answers

Confirmed by the owner, 28 Dec 2026: that this is built before anything is ordered (work order 64).
Still proposed: how it's done.

- **Files and one question to the firmware, and no `vcgencmd`.** It would be another package, and a program started every second. **Accepted:** `/dev/vcio` can do much more than tell how the Pi is. His program could already use it, through the group that his eyes need, and it asks one thing only.
- **Each reading is a part of its own,** instead of one part called "Pi". The list can only be unsure of a whole part, so one missing reading would have hidden the rest.
- **Unsure instead of good when the fan needn't turn.** Rejected: calling it well, because a broken fan would come and go with the heat, and be suspected at most.
- **The speed of the Wi-Fi's link isn't read,** though the order lists it. It needs another package or a page of low-level code, and says less than the signal and the time to the Mac do.
- **Parts that go together are found on the Mac, by the list of which ones they are.** Rejected: going by what began in the same second. Each device takes its own time to be missed, and the list already works that way for parts on one wire.
- **The safety controller is found by what it is, `/dev/robin-safety`,** through a rule on the card. Rejected: `/dev/serial/by-id/`, whose name has the board's own number in it, so a new Pico would need a new card.
- **The Wi-Fi tool counts late answers,** and doesn't average. It fills the line with as much as his video may have on its way, 32 KB, so it also finds a network that only fails when it's busy. **Accepted:** 10 s in one place says nothing about the evening, when others use it. Do it twice.
- **A `Pong` can carry up to 16 KB that mean nothing,** for that. It's sent asleep too. It holds no sound, picture or reading, and only our Mac can ask.

## 47. Where a camera looks: OpenCV measures, and a few lines of ours use it

Asked for by the owner, 28 Dec 2026, as work order 63, which settled the chart and the kinds of lens.
Still proposed: the rest, made in that order.

- **OpenCV only measures.** What runs all the time is some twenty lines of our own, tried against OpenCV's. So his program needs nothing new, and nothing that could write a picture.
- **OpenCV comes from PyPI.** Rejected: conda-forge's, which brings all of ffmpeg and 5,000 lines of lock file. It's only in the Mac's environment, never on the Pi. The newest needs macOS 15, so the project now assumes that (the owner, 28 Dec 2026).
- **A chart whose every part says which part it is.** Rejected: a plain chessboard, which has to be whole in the picture and so never reaches the edges, where the right eye bends most.
- **It judges itself by measuring twice,** from half of the pictures each. Rejected: how well the corners fit, which looks good even when the chart was too far away or never tilted.
- **The person turns his head by hand for the check of his head,** though the Mac could. The order says that nothing here moves it.
- **"Sure" doesn't wait for `Pose.trusted`,** which is said beside it. Nothing ever sets that today, so he'd never have been sure of anything. A rod that came off makes a face seem some degrees away, and that's harmless. A stop may never be overruled without it.
- **Where his eyes are is in `where.py` and not in `config.hpp`,** as the order advised: only the Mac uses it.
- **He says how to hold the chart, in his own voice** (the owner, 28 Dec 2026). Whoever holds it can't see a screen. They're fixed lines, made beforehand, with no call to Claude. The left is that of the person, and never his.
  Rejected: a line that waits its turn, because by then it's wrong. Rejected: taking a picture only when he's been obeyed, because somebody who can't do it would be stuck.
- **It found two faults that random pictures hadn't.** A chart that was only tilted counted as one that he had already, so he'd have asked for a tilt for ever. And a part at the edge counted while the chart was still well away from it, so now those parts are narrow.
- **Accepted: the distance is a guess,** from the size of a face, and somebody very near may be a few degrees out.

## 48. Parts that fail together

Asked for by hardware, 28 Dec 2026, for the test of all of him (work order 67). The owner accepted the 0.3 s of sound on 28 Dec 2026. The rest is proposed.

- **The relay isn't judged when all ten sensors went silent together before it let go,** nor until it has been pulsed for 0.5 s afterwards. They share its driver's supply. Asking only at the moment that it lets go isn't enough: the review found that the power may be back by then. Rejected: letting it count, because three dips would lock him until he's switched off and on. Rejected: excusing it when any
  sensor is silent, which would hide a relay that's really failing. **Accepted:** if core 1 hangs, all ten go silent too, and a bad release in that same stop isn't noticed.
- **A stuck bus is freed from inside the sensor program,** and the main loop only says whether the motors are off. Rejected: deciding it in `core/`, which knows nothing of buses, and whose decisions it can't change.
- **The sensor program is tested on a pretend bus,** with the real `sensors.cpp`. It had only ever been compiled. The first tries found that setting up one depth sensor takes as long as the other may be silent, so the two could have gone on restarting
  each other. ST's own drivers aren't in the test, only stand-ins, because they're fetched when the firmware is built.
- **Accepted by the owner: when his lights lose their power, sound goes on leaving the Pi for up to 0.3 s.** That's how long an answer from the head is trusted (`FRESH` in `head_link.py`), and it's the only way for the Pi to know. It was so before, and nobody had
  tried it. A shorter time would cut into what he hears whenever the wire loses a message or two.

## 49. One pretend room for all his senses

Asked for by the drive in oversight's joined-up test, 28 Dec 2026 (work order 66). The format was agreed with the Pi's side. All of it is proposed.

- **Plain Python that the simulator is told about whenever it changes.** Rejected: describing it in the C++, where the lidar and the mapping would have to ask for it. Rejected: a file, because things come and go while he drives.
- **What he has pushed into stays pressed until he's off it,** though a wall is as thin as paper. Otherwise it would slip through the bumper's bar, and he'd seem free.
- **All of him is solid since 29 Dec 2026,** as three boxes from hardware, a little bigger than he is. What he touches is written down by name, and changes nothing that he does, because he has nothing there to feel it with. Rejected: letting it stop him or push him, which would hide in a test
  what the real one would do.

## 50. He may drive, and look, although nobody is talking to him

Confirmed by the owner, 28 Dec 2026: "If he feels he needs to drive somewhere then that's fine, whether or not anyone is talking", and that he may use his cameras whenever he drives. For now he only drives where few people's privacy is at stake. **Look at this again before he goes anywhere else.**

Accepted by oversight, 29 Dec 2026, with a rule that the owner added that day: video goes no further than the Mac, and a still goes to Claude only inside a session that a person opened, never on his own initiative. The Mac keeps that rule. Nothing changes on the Pi.
Still proposed: how it's done.

- **This amends two rules.** "Only his name wakes him" is now about his ears alone, and "nobody has spoken for 60 s" no longer stops his wheels. That limit was made against listening to a room where nobody talks to him, and stopped him only because driving was tied to being awake.
- **The Pi decides when it's over, from his wheels,** as it does from speech when he listens. 20 s is how long his motors keep their power too. Rejected: letting the Mac say how long, because then his eyes could stay open for no reason.
- **Accepted:** a request to move opens his eyes for 20 s even if he can't move, because something is in his way. The Mac could repeat it. His eyes are lit then, so people can see it.
- **A stop has to be cleared first,** or that would go on for as long as the Mac asked in vain.
- **No new message.** `Wheels.waits` tells the Mac what's missing.

## 51. He judges what's private, and gets the day in mind

The owner decided, 27 and 28 Dec 2026: one context a day; that what's private is his to judge, by whose it is, how much it matters and until when; that whoever was there when it was told may hear of it too; and that somebody may talk again about something serious that they told him, though the adults were alerted. The rest was made in work order 53.

- **He judges, and the program sees to three things.** What it says of who's there is a label with how sure it is, never what somebody claims. A real confidence only comes when he looks it up. And what was flagged comes only to whoever said it.
- **What was flagged needs a sure label (0.95) both when it was told and when it's asked for, with nobody else known to be there,** not even somebody who heard it then. If that stops being so, he loses it, with all that was said since he looked it up.
- **For "remember that", every turn up to it counts,** because nobody can say which one was meant. So somebody else's words in between keep a flagged note from everybody. **Accepted:** he sometimes can't talk about something with whoever told him.
- **The check before he speaks is told whose a confidence is,** though the plan had the checks outside memory. Without it, the check stopped people hearing their own. When nobody has ever had a name, it gets exactly what it got before.
- **At most 16 confidences looked up in one conversation.** The check is sent all of them with every sentence. Sending only the last 16 let him be judged without the one that mattered.
- **Notes of a long conversation are taken in parts, and each is kept until all have come.** Rejected: waiting at closing time for up to 3 minutes. **Accepted:** closed three times during one part, that conversation gets no notes.
- **Accepted: something serious told in this same conversation stays in his mind when somebody joins.** Taking it out would lose him the thread with whoever is still there. His instructions guard it, and the check, which is told who said what.
- **Accepted: somebody who comes in without a word while he's speaking hears the end of the sentence.** The program learns of them with the next words. Order 57 may do better.
- **A day of 15,000 letters was provisional.** Longer ones made him slower, but not in any clear order. Since 29 Dec 2026 it's 60,000 (55).
- **Learnt: these faults are in the combinations.** Three reviews running found somebody who could hear what they shouldn't, each in a case that no test had listed. So `test_agent_who_may.py` tries every combination of two people and says what must be true of all of them.

## 52. The adults' pages work on his record while he runs

All of it is proposed, made in work order 58. The pages are 40.

- **They never bring his record up to date, and refuse one of another version.** An old copy of him could otherwise find a record that it can't open. **Three exceptions,** because refusing did more harm there: whether he's commissioned and why he isn't ready, turning him off, and who the adults are.
- **Who may sign in comes from `people.toml` alone.** It came from the whole folder at first, so a mistake anywhere kept somebody signed in who had been taken out.
- **An adult who's missing from it counts as gone once the file has been left alone for 10 minutes** (*guess*). A file that's half saved can look like a good one with fewer people, and then their passkeys would be deleted. **Accepted:** while that file itself has a mistake, whoever was taken out stays signed in. The first page is to say so.
- **Six settings don't count towards his pass,** because nothing that he says depends on them: `commissioned`, `months_kept`, both caps, who is told, and the screens. A new setting counts until somebody has thought about it.
- **Who changed what is written down before the file is replaced,** with the new file's name, so that after a crash it can be told whether it happened.
- **That a message has reached a phone is remembered by itself,** or deleting that conversation would undo what he needs before he's switched on.
- **The pages compare the program on the disk with the one that they were started from.** They'd judge his pass by the old model and tools otherwise. **Accepted:** after any update they have to be started again before a setting can be changed. Turning him off always works.

## 53. What he says of his battery unasked is fixed words

The owner asked on 28 Dec 2026 for him to ask for a charge now, typed to. How he does it is proposed, made in work order 52.

- **Three fixed lines, one for each step, and no Claude.** They have to come when Claude can't be reached, and at the last moment. When somebody is talking with him he puts it his own way instead.
- **Once at each step, but goodbye each time that he has to go.** Plugged in at the last step, he isn't `fine` but `parked`, because he still owes a charge. Unplugged too early, he'd have gone without a word the second time.
- **After goodbye nobody gets an answer,** because the Pi is switching off and would cut it short. Somebody who may be in trouble still hears where to go. **Accepted:** if the Pi then fails to switch itself off, he answers nobody else until he's on the charger.
- **What he says unasked is nobody's turn,** and is kept in a table of its own. So nothing that goes by who spoke, or when, is changed by it.
- **Trouble is judged from the record, over the last 10 minutes too,** so that a new conversation or a new start doesn't end it.
- **At night he goes without a word,** unless he's in the middle of answering an adult or somebody in trouble.
- **Whether he has mentioned it is judged by a few plain words.** Loose ones were tried first, and "whisk the batter" counted. A miss costs one repeat, a false match the message.
- **Accepted: the phones hear nothing.** If nobody is in the room when he asks, nobody knows until they next talk to him, or see the light on his tail.

## 54. He finds his way with ROS 2 on the Mac, and says himself when he's lost

The owner approved trying ROS 2 on 28 Dec 2026. The rest is proposed, made in work order 65. The figures are in `interface/README.md`, "Finding his way: the trial".

- **ROS 2 keeps an environment of its own,** because its Python is 3.12 and his is 3.14. One small program passes things between the two, so nothing else of his knows about ROS 2, and `check` doesn't need its 3.1 GB.
- **He backs off when he can't get on, and never turns on the spot for it.** ROS 2's own way does both. Backing off is what makes the safety controller look again (22), and his tail swings out when he turns. Rejected: loosening what the safety controller remembers.
- **Whether he's lost is judged by how much of what he sees is on the map.** ROS 2's own measure of how sure it is was no help: it was sure, and inside a wall.
- **Accepted: with somebody close behind him in a dead end, he gives up.** Anything else would mean touching them.
- **Accepted: he goes nowhere when the Mac is more than about 100 ms away.** Longer-lasting requests would carry him further after the Wi-Fi has gone (43).
- **Learnt: 56 trips of 56 were too few.** The next 52 had a fault that came once in some twenty trips, and then for good. It was the pretend person's, but it could have been his.

## 55. He finds things by their words and by their meaning, and each counts the same

Searching by meaning is the owner's, agreed on 27 Dec 2026, and so is trying two small models for it. How it's done is proposed, made in work order 54. The figures are in `agent/README.md`, "Looking things up".

- **Claude writes other words for each note, once,** and that did more than the model did. For questions that share no telling word with the note, as he asks them, the words found 25 of 58 alone and 56 of 58 with those.
- **The small model stays, for two questions of 29.** It adds nothing on the questions that all this was made with. On those kept aside, the words found 27 and both together found 29. It's 90 MB, runs on the Mac and costs nothing. *Those kept aside have been looked at now, so they're no clean test any more.*
- **"I don't remember" is his to say, not the search's.** The search gives what comes nearest, and he judges whether it answers. Of 90 things that nobody ever said, he said so for 89. Rejected: a limit below which nothing is found, set until both parts of the bar were met: it lost true finds.
- **Notes that were sent to Claude together lose their other words together,** because what one says can get into the words for another. So deleting one costs a few cents, and nothing of it is left.
- **At home he goes on without the model if it breaks. When he's judged, that stops the run.** The same goes for anything else of his that he quietly does without: a pass is for all of him or it's nothing. **Learnt:** a bad sentence whose check came late had counted as stopped, so a slow Mac could have helped him pass.
- **He has up to 60,000 letters of the day in mind** (the owner, 29 Dec 2026, who found 15,000 and 30,000 too short and left the figure to us). It's the biggest that has been measured. Order 53 found that a bigger day made him about a second slower. Order 54 measured with real talk, and found no such thing up to 60,000. Nobody knows why the two differ.
- **Accepted: within a few cents of a cap he may say too early that his money has run out,** while other words (3 cents) or notes (8 or more) are being written. Notes are only asked for less money once it's been measured how much they need, because an answer that's cut short three times loses a conversation's notes for good.

## 56. What's in front of him is told in points, not pictures

Asked for by order 73, from the owner's question about furniture that comes and goes, 29 Dec 2026. All of it is proposed.

- **Eight columns from each sensor, each with its nearest obstacle and how far it's open.** Rejected: whole pictures, which the Pi would have to read by rules of its own, and those could drift from the ones that stop him.
- **It's worked out apart from what stops him,** in a file of its own that nothing else reads, though that repeats a little. So a change made for finding the way can't change a stop.
- **"Not known" isn't "shut", and it's said differently.** Whoever finds the way has to choose what to do about it, and can go and look.
- **Beyond a metre nothing is called open,** because a zone is about 100 mm high there. **Accepted:** nearer than that, a thin top can still hide in one picture. Ending `open` where he remembers something helps close to, and the rest is for the Mac, which can keep what it was told.
- **Accepted: what's just above 480 mm isn't called open either,** if it could reach lower than its zone says. He may go round something that he'd just have fitted under.

## 57. His mind hears of everything in one order, and he finishes what people are already hearing

Proposed, made in work order 77. What crosses was agreed with the agent's planner.

- **One line of news, in order,** and not a call for each kind of thing. Whatever became of an answer comes before the next words do, so the mind never has to guess how much of it was heard.
- **Once people hear an answer, only his name stops it,** or one of the few sentences below. What else is said meanwhile waits. Rejected: stopping for any voice, because a television or two children talking to each other would cut him off all day. **Accepted:** somebody who says "no, I meant" without his name has to wait for him.
- **A "stop" is the exception, by the mind's own rule** (`at_once`, 29 Dec 2026). A "stop" said while he drove and talked would have waited for the end of his story, and his wheels with it. That anybody can stop him was settled long ago. The words stay in one place, the mind's, and the interface only asks at once. If the rule breaks, his wheels stop, and he isn't silenced. **Decided by the owner, 29 Dec 2026, for a first version:** "stop", "be quiet", "goodbye" and "bye" also end his talking, if that's all somebody says. It may be refined once he's real. The planner counts the household's other goodbyes in `settings.toml` as the same, which the owner wasn't asked. "Be quiet" leaves his wheels alone. **Accepted:** a television can silence him.
- **No conversation outlives the mind.** The interface keeps him awake only while something still reads its news. So if the mind crashes, his ears close within a minute, and nobody has to notice.
- **A body is given two sentences at most.** More would sound no better, and there would be more to take back.
- **Learnt: the pretend voice was too kind.** Its pieces were short, and the real one's are longer than one message may be, so his voice crashed at the first real sentence. The pretend one makes long pieces too now.

## 58. Finding the way is asked for, checked, and ended here, and ROS 2 only advises

Proposed, made in work order 78. That children may send him is the owner's (29 Dec 2026), and so is that only an adult may allow him to drive.

- **One place ends every trip,** whatever the reason, and it stops his wheels before it tells anybody. So a new reason can't forget to.
- **ROS 2 isn't believed when it says that he's there, or where he is.** It goes on naming a place when he's lost. What his lidar sees has to fit the map, all the way.
- **A stop from the page goes by a socket to his program,** and not through the record, where a lock could hold it up for 5 s. Even asking who the adults are waits for the record, so a stop is taken from whoever was signed in a moment ago. **Accepted:** somebody who was taken out of the list a minute ago could still stop him. They couldn't allow him to drive.
- **It says "he has NOT been told" whenever it isn't sure.** Rejected: "stopping...", which looks like success.
- **Where he may not go is on the planner's map only.** He finds himself on the other, or he'd miss walls that aren't there. A second check, in `legs.py`, ends the trip if the planner leads him into one all the same.
- **He takes it that he's where he last was,** and checks that by looking. Rejected for now: finding himself anywhere on the map, because two rooms may look alike to a lidar. An adult can show him.
- **The plan is touched as a picture that's a form's button.** Browsers then send where it was touched, so the page needs no script.
- **ROS 2 starts with the first trip, and ends 10 minutes after the last.** Rejected: keeping it running for as long as he may drive, for 1 GB of a Mac that has 16.

## 59. He dreams each night, and Opus does it

Decided by the owner, 29 Dec 2026: Opus, and that what's far off fades. They picked between pages by Opus and by Sonnet without knowing whose they were: 7 for Opus, 2 for Sonnet, and one undecided, often by thin margins. The rest was made in work order 55.

- **He's never given what a dream made up.** Each line names the memories that it's from, a program compares names, days and figures, and another Claude reads the rest. What fails is replaced by the memory's own words.
- **How fast something fades is Claude's to judge, and the counting is the program's:** how long ago, how far ahead. Sonnet kept a plan that was told once in May on 22 mornings. With the days ahead counted for it, Opus left all but one of the six off while they were far away.
- **40 cents a night at most, and 60 of each cap are left for whoever talks to him.** If it runs out, some people's pages wait for the next night, and the page of the day comes first.
- **Only an adult replaces what an adult has put right.**
- **What a newer memory replaces isn't lost.** If the newer one is deleted, or kept from him, the older one is back.
- **Rejected: a list of rules for what matters.** The owner wanted judgement. So it's tried on an invented year, with what counts written down beforehand.
- **Accepted:** a line or two in 100 say a little more than anybody did. Two entries for one person are never merged. "Always in July" doesn't come back by itself without a day. Something that was going on already when it was told, such as an animal asleep until March, may not come back when its time comes. A step that's interrupted is paid for twice.
- **Accepted: a check may stop what he remembers rightly.** Asked a year later, he knew all 26 things and was let say 25. The check took the last for a confidence.

## 60. He feels what he pushes on by his motors' current

Decided by the owner, 29 Dec 2026: no sensor for his tail and sides. The safety controller stops him when a motor works too hard for too long (order 79).

- **By the current, not the speed.** On a smooth floor a blocked wheel slides and goes on turning, so its speed says nothing.
- **Either direction, and either motor.** So it also notices somebody who holds him or leans on him as he stands. Rejected: only the way he's driving, which would miss a wheel that's dragged back.
- **The time counts down again while a motor has it easy,** and doesn't start afresh, because the reading is noisy.
- **One cause for both motors, and both currents in the status.** Which wheel works hardest doesn't say where he's touched. It isn't a broken part, so it's in nobody's list of faults.
- **0.4 A lies between two things:** driving on carpet peaks at 0.35, and on a slippery floor his wheels slide at about 0.5 (`HARDWARE.md`). Rejected: 0.5, my first guess, which might never have tripped there.
- **Accepted: 0.4 s of pushing first,** with about 25 N in all on an ordinary floor. Any shorter, and a strip in a doorway would stop him.
- **Accepted: guesses.** It rests on the maker's 0.75 Nm/A and on guesses about the floor. Order 80 measures the first.

## 61. Three licences, so that nobody can close it

Decided by the owner, 30 Dec 2026. The repository had been public with no licence, which gave nobody the right to use it. `LICENSING.md` says which file has which.

- **Code: GPL-3.0-or-later. The hardware design: CERN-OHL-S-2.0. The rest that's written: CC BY-SA 4.0.** Anybody may use it, and nobody may hand on a closed version. Rejected: the AGPL, which would also cover somebody who only runs it as a service.
- **The words that his mind is given are code,** because the program reads them as it runs.
- **`HARDWARE.md` is hardware design,** because it holds the wiring. The numbers in `config.hpp` are code.
- **One file says it for all of them,** `REUSE.toml`, and not a notice at the top of each. Accepted: somebody who copies one file by itself loses its notice.
- **"The Robin authors", and no name,** because no names go in here.
- **It settles two older worries.** `espeak-ng` (entry 34) is GPL 3, and so are we. `linuxpy` was turned down partly for being GPL: that reason is gone, and the others stand.

## 62. His body is public too, but not his circuit boards yet

Decided by the owner, 30 Dec 2026. `hardware/` has the 3D models of the body, the feet and the neck test.

- **The text is the source, with STEP files beside it,** because only one program opens the text. The STEP files are renewed only now and then, to keep the repository small.
- **The boards wait for their review.** Somebody could order one straight from the files.
  *Since 2 Jan 2027 they're in `hardware/boards/`:* the review measured both whole and passed them. Some parts still wait for the bench.
- **No maker's model is in it.** The bought parts are our own simple shapes, drawn from published sizes.
- **A warning comes first:** nothing has been built, and the strength figures are estimates.

## 63. All of him runs in his body, and what that settled

Order 40, 28 to 30 Dec 2026. What the owner decided is marked.

- **In his body he needs a pass of his own.** What he's told there differs from what he's told when he's typed to, so one pass says nothing about the other. Without it he doesn't start by himself, and no child tries him there.
- **"Stop" is the program's rule, and no Claude is asked.** Any word for stopping stops his wheels at once, whoever says it, also in the middle of a story. **A few words silence him too, if they're all that somebody says** (the owner, for a first version): "stop", "be quiet" and the household's goodbyes. The planner added a few of the same kind ("quiet", "wait", "stop talking"). Accepted: a television may silence him. **That list is shorter than the one for his wheels.** "Don't go" stops his wheels, but it may be a frightened child who says it, and then he mustn't fall silent.
- **Another Claude looks at a picture, and he gets its words.** So no picture fills his day, and nothing written in one reaches him as if somebody had said it. No picture is kept, even if somebody asks: the adults' pages can't show one, so they couldn't read all that he keeps.
- **A slow Claude is asked again after 2 s,** and whichever speaks first counts. The other is read to its end, and not cut off, because a cut one has to count at its worst, some 15 times what it costs. *Not shown to help yet:* in the one run with it, a stall of the Wi-Fi held both up.
- **The delay's target is missed.** 3.9 s typically and 6.4 s 19 times in 20, where 2.0 and 3.0 were wanted. Haiku was a little quicker typically and no better at its slowest, and Opus slower. **Every delay measured so far went over a Wi-Fi that stalls for up to 2.3 s,** so nobody knows how much of it is Claude's. It's measured again once that's mended.
- **One rule decides who still has to hear where to find help** (`trouble.py`), at the end of every turn, however it ended. It was decided in five places before, and three reviews in a row found that a mend of one had opened a gap beside another. It takes values and gives yes or no, so it's tried as a table. An answer that somebody has heard whole is one to all that Claude had in mind of that conversation, or the line would follow a good answer whenever they had gone on before he spoke. *Accepted:* after such an answer neither "stop" nor a goodbye brings the line. A lost answer later in the same conversation does.
- **What helped somebody is written down when it's heard,** and not worked out afterwards from the rest of the record. That had gone wrong in three ways after a restart.
- **Four reviews in a row found rarer faults in the same place, so a random test took over.** It makes up conversations, with interruptions, a television, failed looks and restarts, and a judge goes only by what was said and heard. It never asks the program. With seven faults from the last review put back it found six, and it found four more that no review had. *Accepted:* it knows nothing of wheels, pictures, the battery or phones.
- **A message to the phones remembers which faults it was about,** for two days. One that no message has named is news at once, at night too. One that was named comes again once a day at most, and never in quiet hours, because a loose plug comes and goes.
- **His mind has a small table of its own of what his parts share.** The body's own module writes files, so the mind may not import it. A test compares the two.
- **His light counts failures for each model by itself,** and shows the worst. One count for all hid a Claude that couldn't answer behind the many small checks that could.
- **What he lets pass isn't remembered.** A television or somebody's phone call stays in the transcript, for the adults, and nowhere else. If it sounds like somebody in trouble, he still says where to go. Only a look that said yes counts there. One that failed doesn't, or he'd send a television to find a grown-up each time that the Wi-Fi stalls.
- **He sleeps a minute after the last word, on his way too,** because that's the Pi's own rule. Then his name stops him, or the button, or the page.
- **The Mac can start him at login,** and watches the settings for being turned on again. It's off until the owner turns it on.

## 64. A way that his lidar can't judge is shut until he has looked

The owner's wish, 29 Dec 2026: "we should assume worst cases" for furniture. How it's done was settled in order 75, and the rest is proposed, made in it.

- **Two thin legs make a doubtful way, and only looking opens it.** Rejected: asking somebody to measure or mark furniture. It moves, and it's too much to ask.
- **ROS 2 is told by a second lidar picture, cut short,** and needs no part of its own for it. Rejected: a layer of its own in ROS 2's map, which would have split the rule between two programs and two languages.
- **He plans round what's doubtful, and goes to look only if there's no other way.** Rejected: going to look at each. It costs time, and brings him close to every table.
- **Shut lasts for a trip.** Longer, and he stayed away from where a table had been. **Accepted:** he may ask again under the same table on his next trip.
- **He puts himself right on the map when what he sees stops fitting.** ROS 2 only ever corrects itself a little at a time, and furniture that isn't on the map pulled it 10 cm out. **Accepted:** farther than half a metre out he doesn't try, because rooms look alike.
- **When he's stuck he also tries a little way forwards.** With a chair just behind him he can neither back off nor swing his tail round, and only ahead does he see where he's going.
- **His sides and tail are checked on the Mac, by the lidar.** In the trial he touched a wall on two trips, swinging round or backing, because the safety controller only looks ahead. Rejected: only making ROS 2 keep farther off. His own look round moves him too, and it forgets its map whenever he's stuck. **Accepted for now:** this isn't a stop on the robot itself. Whether his tail needs one is oversight's question, in `MESSAGES.md`.
- **ROS 2 talks through Cyclone DDS, not its usual Fast DDS.** On a busy Mac a program on Fast DDS stopped hearing some of the others, for good, though it ran on and could still be heard. It looked like a dozen different faults: he was lost, he gave up in 5 s, ROS 2 never started. Tried by itself, with small programs that only talk and listen, it happened in 4 tries of 4, and with Cyclone in none of 4. Fast DDS's shared memory is the likely reason, and that wasn't proved. Its setting to go without it does nothing when ROS 2 keeps to this Mac.
- **And ROS 2 that hangs, or goes deaf all the same, is started afresh, once a trip.** Rejected: only waiting longer. A program that hung had said nothing after 7 minutes.
- **Hemmed in, he turns to look, by himself.** ROS 2 had no way to give, and what he had to look at was beside him.
- **What he remembers of things close by goes by the walls that he sees, not by ROS 2's place for him.** That wobbled by up to 10 cm, so one chair was marked in many places, and they filled the hall. Rejected: letting marks fade sooner, or asking for more of them. Both hide the wobble, and he'd forget a real table. ROS 2 plans by the same place, because its walls were smeared as well. Its own finder still runs, and only says roughly where he is, in case he's lost. Rejected: putting that right each time. It then starts looking for him afresh.
- **What doesn't come open from close by, he looks at from farther off before he takes it for shut.** The safety controller remembers what it can't see any more, and is right to. **Accepted:** he backs up to 0.25 m without seeing behind him, but for his lidar.
- **Where he can't turn on the spot he creeps, forwards or back, at 80 mm/s,** as long as there's room for that. Rejected: only waiting for ROS 2 to think of it. It never did.
- **Only `sides.py` says whether he'd touch something. ROS 2's own check is off.** It reckoned in squares of 30 mm, so close to a bed it refused every movement, away from the bed too, and he stood there until he gave up. Rejected: a smaller outline for ROS 2. That would be a second, wrong copy of his shape. **Accepted:** if `sides.py` is wrong, only the safety controller is left, and it looks ahead, not beside him or behind.
- **Wedged, he does 2 s of whatever there's room for.** Rejected: working out the best way out of it. Any movement gives his sensors and ROS 2 something new to go by.
- **He's there if he's within 0.3 m, even if ROS 2 finds no way to the very spot.** A chair may stand on it.
- **A table's top is taken to stick out 40 mm past its legs, and no more.** He can't see it, and touched one that stuck out 20. Rejected: 100 mm or more. Then he'd be held back in gaps that he fits through. **Accepted, until it's been tried:** real tops may well stick out farther.
- **What stands against a wall he completes in his mind.** His lidar can't tell a leg from the wall right behind it. So two free legs in front of a wall may be a bed that reaches it, and three at a right angle may have a fourth. Rejected: only going by legs that he sees. He touched a bed and a table like that. **Accepted:** some ways beside a wall are doubtful for nothing, until he has looked.
- **A look counts only if it's newer than the legs on both sides of it,** and what he saw between legs goes when they do. Rejected: just remembering for a shorter time. He touched a table that came where he'd looked minutes before, and on other trips was hemmed in by tables that had gone half an hour before. No one length of time mends both.
- **His sides look 0.5 s ahead, not 0.35.** That's a break in the connection (0.3 s), there and back, a round of either program, and braking. With breaks nearly every second and somebody reckless steering, he touched 4 things in about 75 rounds at 0.35 s, and none in 150 at 0.5.
- **Beside a part of an edge that he has seen, a gap that he doesn't fit through isn't one.** His depth sensors missed 20 cm of a thin top in ten pictures from each, and he backed into it. Rejected: more pictures before a place counts as open. A thin top can be missed in any number of them, and he'd stand at every table for longer.
- **Nothing beside a leg says that there's no edge.** Once a wall there did, to spare him pipes, and a box behind a table's leg passed for a wall. **Accepted:** pipes along a wall cost him a few cm.
- **He asks twice for what the safety controller holds him at, and then no more from there on that trip.** Before, he crept up to the same table for five minutes.
- **Accepted: he may get himself shut in beside a bed.** If he has driven in so close that any move might touch it, he stays until it's moved or somebody pushes him. It's safe, and was seen in one of the last 60 sets of furniture.
- **All this holds for a lidar that's about 5 mm out.** From 10 mm he sees legs along bare walls, and the maker only promises 30 at most. So it's measured on the real one first (order 84). Rejected: making the rules coarser now. Then they'd miss real legs beside walls.
- **Accepted: a table on one leg isn't doubtful from afar.** He finds out when he's near it, by the depth sensors or the safety controller.

## 65. A table's top may be wherever he hasn't seen that it isn't

31 Dec 2026, order 89. This takes back two things that 64 accepted: that a top sticks out 40 mm and no more, and that a table on one leg isn't doubted.

- **Tops are taken to stick out 200 mm past two legs** (*guess*), until his depth sensors have seen that spot empty. With 40 mm he touched three tables in 95 trips, up to 30 mm deep. Each time he turned beside one, and a front corner swung in under its top. **Accepted:** one that sticks out farther he may touch, and stops when he feels it.
- **A straight edge, and where he stands there's no top.** Rejected: shutting everything within 200 mm of a table. Right beside one he couldn't move at all.
- **A top that no two legs hold up goes on from whatever he has seen of it.** He touched one on one leg just beside the part that he'd seen. Rejected: doubting everything round any single leg, because it may be a lamp.
- **ROS 2 plans by it too, until it has long found no way.** With only his sides going by it, it led him round a table's corner so close that they refused, over and over.
- **On the map, half of what he sees may be enough, if his wheels have him there too.** A moved bed hid the rest, and he said that he was lost. Rejected: asking for less everywhere, because rooms look alike.
- **He arrives a little less often than 19 times in 20, and that's enough** (94%, in 121 trips where there was a way). The owner, 31 Dec 2026: it's close to good enough, even with the occasional bump into furniture that has moved. That's for furniture, and not for people.
- **Not built: remembering all the free space that he has seen, and where he has driven,** before anything there was doubted. It would spare him some second looks. No failure so far was put down to it.

## 66. While he sees no way he says so in his own words, and it isn't a turn

31 Dec 2026, order 85. The owner asked for it: a search can take five minutes, and he'd look frozen.

- **Claude finds the words, from facts,** as the owner asked. The interface says what he's trying and never why, so he's told to add nothing to that.
- **A request of its own, with no conversation and none of his memories.** Nobody may have called him, so nobody knows who's near, and a confidence could slip out. **Accepted:** he can't tie it to what was being talked about.
- **It can't move him.** No tool does anything there.
- **At most six on a trip, 20 s apart, and none after "be quiet"** (*guesses*). They bound what a search costs, and what changes in between comes with the next.
- **Whoever speaks comes first,** and one sentence is handed over at a time, so there's never more than that to finish.
- **A remark that nobody wants any more is still read to its end.** Cut off, it would be booked at the most that it could have cost, some fifteen times too much, and the day's money would run out early.
- **What hears of somebody in trouble may not wait for anything first.** The review found that a wait of a moment there could lose "I'm hurt" for good, if he was stopped just then. It's a rule now, with a test, and one like it from order 40 is mended too.
- **The same goes for whatever is waiting anywhere when he's stopped.** Three more places held words that nobody ever looked at: his own hand while he drops an answer, the interface until he has finished speaking, and his goodbye. So the interface now gives them up when it's asked (`Senses.unread`), and they're recorded and looked at with no answer. **Accepted:** what his ears haven't made words of yet is lost, because waiting for that would keep a stopped program going.
- **A pretend part that's kinder than the real one hides this.** The pretend senses kept such words to themselves, so no test could miss them. They hold them where the real ones do now.

## 67. A fifth coding chat, for operations, from the next phase

The owner's decision, 31 Dec 2026. The three conditions are oversight's, and the owner accepted them.

- **It serves the programmers and isn't in charge of them.** The owner: the good project managers "saw their role as removing non programming obstacles from the programmers' way".
- **Why:** four chats shared one Mac, and what they shared belonged to nobody: whose turn it was, disk space, how slow the check had become, and the questions for the owner, which came from four sides at different times.
- **It starts once the deep review is complete.** If the review's list of things to mend is long, it starts then. If it's short, it starts when the list is done, ready for the work with real hardware.
- **It owns** the Mac's resources and who runs what on it, the jobs on GitHub, a lighter check for ordinary commits, and other plumbing and procedure. It also runs him on the Mac for real: starting him, keeping him up, a copy to run that's apart from the one being edited, keys, logs, backups and the clear-out, the nightly jobs, and telling the adults when he's down.
- **It owns no behaviour.** It never changes what he says, hears, sees or does.
- **First condition: it's the one to ask about the Mac and the process,** and what waits for the owner. It isn't a relay for what the other chats say about their own work. Each keeps its own inbox.
- **Second: it schedules the Mac's heavy jobs, with a real lock or queue, and sets nobody's priorities.**
- **Third: when the full check moves to GitHub, every check that runs today still runs somewhere before code can reach a robot,** and it keeps one list of which runs where. The light check still runs the changed component's fast tests. A red main is mended before anything else. The safety controller's extra runs before a push stay as they are. The guard against private words stays on the Mac, and no key or secret goes to GitHub, because a job's log there is public.
- **Rejected: starting it now.** Most of what's left before the review is testing and tidying, and a newcomer would be one more in the queue for the Mac.
- **Rejected: giving it the deep review's work on the code.** It would come to judge what it had built itself. That's a cold session of its own.
- **Not settled:** its tier, its paths and its inbox, which wait for the owner.

## 68. The agent's part moves to tier 1

31 Dec 2026. The owner left the moment to the agent's chat, which moves once order 85 is accepted.

- **One chat does the work itself.** A fresh programmer for each order had to learn again what the planner already knew, and the planner then checked it all a second time.
- **What stays is a reviewer who didn't write the code,** for how he notices trouble, the checks before he speaks, confidences and memory. A mistake there is quiet, and could hurt somebody. In order 85 such a review found that "I'm hurt" could have been lost for good.
- **What's lost, and accepted:** nobody plans an order apart from whoever does it, and small changes elsewhere are read by nobody else until the deep review.

## 69. Robin has a page about himself, and it's only a record

The owner's wish, 30 Dec 2026, built the day after (order 81).

- **It says what he did, what he said he'd do, and what happened to him.** Never what he's like: that's in the family's guidelines, and a page that he writes about himself every night could drift away from them.
- **He's one more of the people in the record,** whom nobody can be taken for. So deleting, putting right, looking up and the check of each line hold for his page without a second copy of any of it. **Rejected: a table of his own,** where each of those rules could have been forgotten.
- **His own words have to be quoted, and the program looks for them.** Children say "you promised". **Accepted:** what he did without saying a word of it isn't kept.
- **What he did while somebody told him a secret isn't kept.** "Told Nell that it wouldn't tell anybody" would give away that there is one. **Tried first and rejected: keeping it, as private as the secret.** A review found four ways for it to come out less private, such as two secrets told at once of which only one ends. **Accepted:** a game that they played in those very turns is forgotten with it. He still has the secret itself, as theirs.
- **What happened to him is written by the program, in fixed words.** Nobody told him those things, so there's nothing for a Claude to go by, and nothing can be made up.
- **An open promise stays however old it is.** A child remembers it. Only he, somebody whom it's about, or an adult who writes so on his page can close it. **Accepted:** one that nobody ever mentions again stays on his page until ten newer ones are open or an adult deletes it.

## 70. The copies outside the Mac are of the record alone, and what's deleted goes from them at once

*Since order 97 the numbers for voices and faces are in them too: 80.*

Order 72. That there are copies in iCloud Drive, and how many, was settled in the order. That they're sealed came later: 71. A review of the first version found that it could lose every good copy in two ways, and much of what's below is from that.

- **The folder is named in this Mac's own settings, `agent.toml`, and not in the private folder's.** It's a path on one Mac. A new one may have another, and the private folder is the same on both.
- **It's never made by the program.** With iCloud turned off, the place where the folder was is an ordinary one. A folder made there would fill with copies that never leave the Mac, and nothing would say so.
- **Each record has a name of its own, eight letters and digits that mean nothing, and only touches copies with that name.** *First tried: dates alone.* On a new Mac that was started before he was put back, the first night would have replaced the newest good copy with an empty one, and the first deletion would have taken all the others. **Accepted:** if there are copies of two records and neither came after the other, a person has to say which is his.
- **Put back, he gets a new name, and knows the old ones,** also that of the record that was here until then. So tonight's copy can't overwrite a later one of the time before, a deletion still reaches them all, and the last of them can be told from the others.
- **A deletion that was still owed isn't carried over to an older copy.** It would have deleted every copy for something that's back in his record anyway. Instead whoever restores is told that it's back.
- **What's kept goes by the number of the night, and not by the date,** and each record's nights are counted by themselves. *First tried: dates.* After one night with a clock that was years ahead, that copy counted as the newest for ever, and later ones could be deleted as soon as they were made.
- **Of each week, the oldest copy is kept.** The newest would be replaced by the next one every night, and none would ever get to be two weeks old.
- **Only one program copies at a time,** and the others wait up to 10 s and then try again another night. *Tried with two at once and no lock:* one took the other's empty file for a finished copy, and deleted the good ones because of it. *And with a lock for each step alone:* around midnight, each could delete the other's as an old one.
- **The folder gets 10 s to answer.** It's asked in a thread of its own, because macOS may hold up whoever asks for iCloud Drive until somebody answers a question on a screen. **Accepted:** at worst he waits about half a minute, for the lock, the sending and the tidying, at night or as he starts, and so does the page when an adult deletes something.
- **Whether something still has to go from the copies is in the record itself,** in the same step as the deletion, so a crash can't lose it. If the Mac is lost before it was done, it's done when he's put back.
- **Nobody can write to the record while it's copied and counted.** Otherwise a copy that lacks something looks the same as one that something was added after. He may wait for it: a hundredth of a second for a record of 1 MB, which was *measured*, and it grows with the record.
- **Accepted: nothing follows a record that was moved aside, or a copy that somebody made elsewhere by hand.** They'd be the last chance if the restore was a mistake. Whoever deletes something is told of those that were moved aside.
- **Not known: whether iCloud has really sent a file.** No program outside Apple's can ask reliably, so a person looks once, on a phone. If the folder is there and iCloud has stopped sending, nobody hears of it.

## 71. The copies outside the Mac are sealed with a key that the owner keeps

The owner, 31 Dec 2026, after oversight suggested it. It replaces "no password" of 29 Dec 2026.

- **Why now:** all that anybody told him in confidence is in a copy, and one folder that's shared by mistake would have shown it. **What it costs:** if the Mac and the key are both lost, so is he. So the key is kept in a password manager and on paper, and has to be typed from there before the first copy is made.
- **The owner makes the key, and it's also in a file on the Mac.** He makes copies at night, when nobody can type. Whoever can read that file can read his record, which lies beside it. *Rejected: a pair of keys, where the Mac has only the half that seals.* It would protect the copies from somebody who has the Mac, and who has the record as well then. The half that opens is a long file that nobody can type from a sheet of paper.
- **Settings with a folder and no key are refused, and he doesn't start.** With a key that's missing, that others can read, or that's shorter than 16 letters he makes no copy, and the adults hear of it after three nights. Nothing is ever sent unsealed instead.
- **He only uses a key that somebody has typed as they've kept it.** *First tried: whatever is in the file, which was tried out by opening the copy again with the same.* A review cut the file short by a few letters: he went on without a word, and at the next deletion the last copy that anybody could open was gone.
- **What's used:** scrypt, which makes each guess take about a fifth of a second and 128 MB on this Mac, and AES-256-GCM, from the library that checks the passkeys already. Nothing of our own but the order in which it's written down, which is at the top of `sealed.py`, so that a copy could be opened without this program.
- **A wrong key and a damaged file are told apart.** A damaged one is passed over for the one before. With a wrong key he stops and says so: with a key that was changed, going on would have put him back as he was weeks ago. But if the newest that it does open came after all the others, that one is his, though the key doesn't open those.
- **It's opened again before it's sent,** or a fault would only be found once the Mac is lost. That and the sealing take less than a second a night.
- **A copy is opened in memory,** so to look at the copies writes nothing that can be read, on a Mac that may not be the owner's own.
- **Accepted: the name of a file still tells the day,** that it's Robin's, and how much there is.

## 72. What he sees around him is found without Apple's Vision, and he never says that nobody's there

The interface's half of order 41, 31 Dec 2026. The design (order 14) had the Mac's Vision framework find people.

- **YuNet finds faces, which he had already.** It found a face of 24 pixels where Vision needed about 100. Vision was also to find people whose face doesn't show, and in a first try it found none. So there's no new library. **Accepted:** somebody turned away from him isn't seen. That try was with one portrait, so it's worth another look with his own cameras.
- **He never says that nobody's there.** Too far to find, behind the sofa, turned away, or behind him, where a voice sounds as if it were in front: he can't rule any of it out, and it could make Claude pass over a child.
- **A face counts as somebody until it has kept still for 30 s.** The design had 10 s and one degree. At 4 m that's 7 cm, and a child on a sofa keeps stiller than that. Now it's a part of the face's own width, about 2 cm.
- **A screen is known by its cuts,** and not by its frame or its light, because a window and a picture have those too. **Accepted:** it takes about 17 s, and a film without cuts isn't known.
- **The one thing that the program drops is his own voice,** and only word for word, in time. Whatever's dropped is never looked at for somebody in trouble. **Accepted:** a child who says the same words along with him isn't heard.
- **Rejected: following the clearest edges to tell that he was moved.** That's the usual way, and somebody who walked past close by looked just the same. Now each part of the picture has a vote.

## 73. Whose voice it is: how likely, with the children in mind, and off until his mind is ready for names

The interface's half of order 42, 31 Dec 2026.

- **TitaNet-L compares voices** (the owner's choice, until 79). It runs in `sherpa-onnx`, which he hears with already, so there's no new library. Three were tried on public recordings, and it did best in noise.
- **`sure` counts everybody whom he never learnt,** and not only the other adults. The children aren't enrolled, and theirs is the error that matters. A likeness is turned into a likelihood by a curve that was fitted on recordings, and lowered for how much of what he hears is said by others.
- **An adult teaches him their voice by reading sentences to him,** through his own microphones. Rejected: recording it on the phone, whose microphone and distance are different. Rejected: learning from whatever is said while a button is pressed, because a child who talks then would be taken for an adult.
- **It's switched off,** and the switch is that his senses aren't given any voices to compare with. With names, his mind would also repeat what was told in confidence to somebody it's sure of, and a child who sounds like a parent could hear a secret. So the agent's side decides what a name from a voice alone may be used for, and then turns it on.
- **Accepted: a short "Goodnight, Robin" is nobody's,** so in quiet hours an adult has to say something longer. Less than 1.5 s was never measured.

## 74. Voices of today: rather no number than a wrong one

31 Dec 2026, order 99. `interface/README.md`, "Which voice is which today", has the figures.

- **A voice joins an earlier one only when they're very much alike (0.6).** At 0.5 fewer lines went without a number, and it was good enough for adults. Rejected, because among three children two were taken for one in 29% of talks. A wrong number puts one child's words in another's mouth, and none only makes them "a person", as everybody is now.
- **Between "the same" and "another" there's a wide gap in which he says nothing.** Rejected: always choosing the nearer of the two. That gave one person many numbers. **Accepted:** somebody who sounds a little like an earlier voice may never get one.
- **A field of its own, and not a label like "voice 1"** (the agent's chat). His mind takes a label that it doesn't know for a name, and names open confidences.
- **Only the program counts, and only Claude names.** The interface never learns which name was put to a number.

## 75. Two ways of knowing somebody, for anything serious

The owner, 1 Jan 2027, when asked what a voice alone may unlock: "Yes that makes sense. Two factors for anything serious."

- **A voice alone is enough** for the name, in talk and in the record, and for going on after bedtime once he's sure that it's an adult of the household.
- **It takes both, voice and face,** to hear a confidence again, to count as having been there when one was told, and to take up something that the adults were told to look at. Until faces are there too (order 57), nobody gets that from him by ear.
- **Why:** nobody has measured a child against their own parent, and a child who passes for one could hear a secret. Getting bedtime wrong does little harm.
- **Somebody in trouble is never asked who they are.** That holds as before, at any hour.
- Rejected: a stricter bar for the voice in place of a face. He could be very sure and wrong, with voices in one family. Rejected: a passkey for it, because he talks with people who have no phone in their hand.
- **Accepted:** until order 57 is in, he may seem to have forgotten what somebody told him in confidence. He may say that he isn't sure enough who he's talking to.

## 76. His eyebrows let go once they're still

The owner's wish, 31 Dec 2026, so that he's quiet when he isn't moving (order 95). Small servos often buzz while they hold.

An eyebrow's pulses stop 0.5 s after its move began, and its own friction keeps it where it is. The program remembers where it sent it, so
the next move isn't a jump from an unknown place, and the limits on current are as they were.

- **Accepted:** an eyebrow that somebody has moved by hand stays wrong until its next move, because nothing can feel it. Both are placed again
  each time he's called, which the board sees by his ears opening. So the Pi and the Mac didn't have to change.
- **Rejected:** placing them again every few minutes. He would make a noise in a quiet room, which is what this is meant to end.
- **Not known until there's a real one:** whether it stays put while he nods and turns quickly, and whether it twitches as the pulses start or stop. If
  it doesn't stay, a longer `brow_hold` in `config.hpp` won't help: it would have to hold while the neck moves.

## 77. Voice and face are two witnesses, and neither outvotes the other

1 Jan 2027, order 57. `interface/README.md`, "Who is there", has the figures.

- **Each is turned into odds and the two are multiplied,** as the order recommended. Rejected: letting the product decide alone, because a very sure voice would then carry a face that says somebody else. If each by itself names another person, he names nobody.
- **`both` needs 0.8 of each by itself,** and not 0.99 of the two together, because one that's very sure and one that says little would reach that.
- **And all of a sentence has to be them** (the agent's chat asked for it). A child could finish their parent's sentence, and hear a secret for it. So what comes after a pause is compared by itself, and a word that's too short for that, or said over him, takes `both` away and leaves the name.
- **A poor look speaks for somebody and never against them.** *First tried: every look could do both.* In poor light a name that the voice had right was often taken away again. How good a look is comes from AuraFace's own numbers. Rejected: how sharp the picture is, which said less about it.
- **A face that the voice doesn't bear out stays at 0.94** (the agent's chat), under the 0.95 that bedtime needs. Somebody could hold up a photo. So he may say the name, and they can put him right.
- **`there` and `lately` are two fields.** Somebody who went out a minute before mustn't count as having been there when a confidence was told, and a game needs to know that they were.
- **Nobody is ever said to be alone with him.** He sees only what's in front of him.
- **Accepted: a friend behind him may get the name of a child in front of him,** whose voice he never learnt. Rejected: asking his microphones for front and back, which they can't tell.
- **Accepted: in a dim room he'll seldom be sure enough for a confidence** until somebody comes nearer. He can ask them to.
- **Children's faces are known and their voices aren't.** With their voices learnt as well, a strange child got one of their names far more often (order 98).

## 78. In a lesson he may say twelve sentences that nobody signs

1 Jan 2027, order 98. `interface/README.md`, "A lesson by talking".

- **His mouth takes them only word for word, from a list in the code.** The check on what Claude writes has nothing to do there, because Claude writes none of it. Rejected: having the mind sign them. It would have to give the lesson, one sentence at a time, and a slow answer would hold up a child eight times.
- **Nothing is ever put into one of them,** not even the name of whoever it is. A name comes from what somebody said, so a sentence with one would be a way round the check.
- **The lesson gives way to everything else.** A child who says "I feel sick" in the middle is heard before the sentence is over.
- **Each sentence is compared with each of the others,** and not with their average. Two people who took turns were both in that average, and passed half of the time.
- **Accepted: a grown-up who holds the lesson for a child, and says some of it with them, has to begin again.**

## 79. ResNet293 compares voices, because it tells children apart better

1 Jan 2027, the owner's decision, in place of TitaNet-L in 73. `interface/README.md`, "Whose voice is it?".

- **73 compared the models mostly on adults,** and there they're alike. Order 98 made children's voices matter. Among children of one sex and about one age, ResNet293 did best, above all in noise, which is where TitaNet had been chosen for. The household's own recordings agreed. Nothing more about those is written here.
- **It was the cheapest moment.** Numbers from one model mean nothing to another, and nobody had been learnt yet.
- **It takes nine times as long,** 0.2 s for 3 s of voice. So his hearing begins to compare as soon as somebody pauses, on a thread of its own, and hardly ever waits for it. Rejected: a second model for children only, because he'd have to know first who's a child.
- **Parts of a long sentence are 3 s each from its beginning,** and no longer four of equal length, or none could be worked out before its end.
- **All the limits were fitted again:** the two curves, and how alike the sentences of a lesson must be. Those of today's voices fitted as they were. A child's name still needs 0.9. It could have been 0.85, but nobody in the recordings is related.

## 80. The numbers that he knows voices and faces by go into the sealed copies

The owner, 31 Dec 2026: "Do those learnings go into the backup? (I think they should)". Order 97. `agent/README.md`, "If the Mac is lost".

- **They're in a table that's only in the copy, never in the record.** So a copy is still one database that's checked and sealed as one. In the record they'd also be in its backups on the Mac, where somebody who was forgotten would stay for days. Rejected: a second sealed file beside it. The two could be from different nights, or only one of them could arrive.
- **The mind copies files that it knows nothing about.** It looks only in three folders, for files of numbers, each in a folder that's named after the model. A file's name from a copy is checked again before anything is written, so a copy can't put a file anywhere else.
- **Whoever is forgotten is found by what's missing:** the record keeps the names of the files that any copy may have. So it also works when a command or a person deleted the file, and the page only makes it happen sooner.
- **A file that can't be read isn't one that's gone.** *First tried: whatever isn't there has been forgotten.* A folder that couldn't be opened for a moment would have taken every older copy of him with it.
- **Put back, he expects the files that came with the copy, and not those on the copy's own list.** *First tried: the list.* A review damaged one file, put him back from a copy without it, and the next night he took that person for forgotten and deleted every older copy, with the only good numbers in them.
- **The message about a damaged file doesn't say whose it is,** because messages stay in the record when somebody is forgotten.
- **If all the files are lost by accident, that does look like everybody was forgotten,** and the older copies go. Accepted: only people's voices and faces are lost with them, which can be learnt again, and tonight's copy has the rest of him.
- **Accepted: numbers of a voice or face leave the Mac,** sealed. They say nothing to somebody without the key. People are told before they're learnt.

## 81. No lesson begins without a yes that the program has seen

1 Jan 2027, orders 98 and 101. `agent/README.md`, "Visitors". The owner: he offers to remember somebody's voice and face the second time that they meet.

- **Claude chooses the words and the moment, and the program holds the yes.** It looks for five things in what was really heard, and then for a plain yes in the next turn. Rejected: believing Claude that they've agreed. It's most likely to be wrong with a child who says yes to everything. Also rejected: a fixed line with all five in it. It's true every time, and it sounds like a contract.
- **It goes by words, not by asking the small model.** Whatever it can't make out means no lesson, and costs one more sentence. So a yes has to be nearly all that they say. At first any sentence with a "yes" in it would do, and the review got one out of "Mum says okay".
- **The voice that says the sentences has to be the one that said yes.** Otherwise a keen grandchild could be learnt under their grandmother's name. *Accepted:* a yes that's too short to have a voice is taken for the only one that has spoken lately, and nobody has tried it with people who are related.
- **How a lesson went is a fixed line,** where the order wanted his own words. It's said at once, costs nothing and can't promise too much. Claude hears of it with the next turn.
- **Once offered, never again,** whether they said no, something else or nothing. So nothing has to work out what a no is. *Accepted:* somebody who didn't hear it properly has to ask.
- **What repeats his sentence is looked at for trouble before it's left at that.** That takes up to 1.5 s, and the next sentence waits for it. After that he answers them, whatever the look comes to. Word for word it isn't looked at, because then there's nothing else in it.
- **A cry for help that's found late is answered as if it had been said last,** because his mouth drops an answer to anything else. Whatever was said meanwhile is in the record, and Claude has both.
- **An adult's own lesson on their page ends too,** if somebody may be in trouble. They begin again.
- ***Accepted:* about 1 plain yes in 12 comes to nothing.** The second look takes it for something that the adults should know, since a grown-up has to agree. So the lesson is refused, and the adults may get a message for nothing. They can ask him again another time.
  - **Rejected: telling the look of the offer.** Four wordings were tried with the real Claude (`test/agent_looks.py`). Two of them let every yes through, and each of those two missed more of something that matters: "would you know him if he comes back when I'm on my own" went from 0 missed in 10 to 5 and 7. One was more watchful, and stopped more yeses than before. The best let 80 of 80 through and missed that only once in 20, but it took a "yes" to "is somebody telling you to say that?" seriously only 6 times in 20, where it had been 7 in 10. A lesson isn't worth that.
  - **Rejected: letting a lesson begin although the look has raised something,** if it's only of the kind "other". That would make a rule about trouble depend on the name that a small model gives it.
- **The record knows who was learnt, and the interface has the files,** and neither trusts the other: a row comes before its file, a file without a row is deleted, and a list that can't be read deletes nothing.

## 82. A motor's data lead that comes off just before an edge may take him over it

1 Jan 2027, found through order 69. The owner accepted the risk, and chose to change nothing. `safety-controller/README.md`, "Known gaps", 3.

- ***Accepted:* this one fault, at the wrong moment, can put a wheel over an edge.** Nothing can brake a motor that hears nothing. If its lead comes off in the last
  70 to 110 mm, that wheel ends up to 28 mm past the edge, or 52 mm with the slowest relay, from 135 mm. He may fall. All of it is simulated.
- **Why:** it takes a lead coming off within a second of an edge. In the owner's words: "He can't live his life creeping around because of tiny risks."
- **Rejected: creeping at 100 mm/s once he sees an edge ahead,** instead of 150 (`v_creep`). None of 396 tries went over then, and 36 do now. It
  costs 3.3 s for each metre that he creeps, which includes any floor too dark for his depth sensors.
- **What would reopen it:** a lead that really does come off, or `motor-quiet` on the bench showing something worse than a motor that keeps its speed.

## 83. What the Mac could tell about a sentence is evidence for Claude, and no rule

1 Jan 2027, order 102. `agent/README.md`, "Was it meant for him?".

- **Claude is told where a voice came from, what was seen there and how long after his own words, and decides.** Rejected: dropping what comes from a television before Claude hears it. Somebody may be standing beside it, and a child who gets no answer is worse than a television that gets one.
- **They're words and no numbers,** because a number of degrees looks surer than it is. What nobody could tell is left out: "nobody was seen there" would read as "nobody is there".
- **What's surely for him has none.** A doubt about his own name could only do harm.
- **The look for trouble doesn't get them.** Otherwise "I'm hurt" would count for less from where the television stands. *Accepted:* a film may alarm the adults.
- **No screens in the settings any more.** They'd be wrong as soon as he's moved.

## 84. What he's told is on the disk before he answers, though a slow disk may stop his wheels for a moment

1 Jan 2027, found through orders 68 and 69. `agent/README.md`, "All of him at once".

- **His record writes each turn on the same loop that asks for his wheels.** While a write waits for the disk, nothing asks for them. What was asked last counts for 0.3 s, and then the Pi stops his wheels by itself, so it's safe. After a shorter wait he goes on. After about 1 s the Pi hangs up, and then he has to be sent again. *From reading the code (the interface's chat), not tried.*
- **Measured on this Mac,** a thousand turns each. Quiet: none took more than 4 ms. With a whole check of the code beside it: 1 in 100 more than 77 ms, and the slowest 0.82 s.
- ***Accepted,*** because it takes a Mac that's very busy with something else, and the 20 long trips of order 69 had none of it.
- **Rejected: writing in a thread of its own.** An answer could then begin before what it answers is kept, and a look for trouble before the turn that it belongs to. Everything that reads the record would have to wait for that thread anyway.
- **Rejected: SQLite's other way of writing (WAL).** It's quicker, but what somebody deletes stays readable in a second file until later.
- **What would reopen it:** trips that are cut off at home while the Wi-Fi is well. 0.82 s isn't far from 1 s, so this is the first place to look.

## 85. His record is kept as it was before a new version changes it

1 Jan 2027, found by a reader of order 91. `agent/README.md`, "What's told in confidence", at "Making him forget".

- **A new version of him brings the record up to date in place, and there's no way back.** Until now the newest copy was the last night's, so whatever was said since would have been lost with a bad step.
- **The copy lies among the backups, and goes after 14 days like them.** Otherwise what an adult deletes would stay in it for ever, and nobody would look there.
- **Without room for it nothing is changed, and he doesn't start.** Rejected: going on without one. An update can wait until there's room.
- **It's made page by page, and nobody asks first if the record is whole.** A damaged one could otherwise not be brought up to date, and then he couldn't start and tell the adults that it's damaged. So this copy never counts as a good backup.
- *Accepted:* `agent-restore --backup` finds it only once somebody has given it the name of a day's backup. That's for whoever mends the program.

## 86. Sonnet points at what he's asked to go to

1 Jan 2027, order 83's test of pointing, which had to come before anything else of orders 82 and 83.

- **Claude can do it.** 116 questions about 66 everyday photos in which people had outlined everybody and everything by hand. None of the three models pointed at anything that wasn't there, in 60 questions each, and none missed anything that was. All noticed each time that somebody's feet were hidden.
- **Sonnet 5.6, and neither of the others.** It's as exact as Opus 5.6, in half the time and for half the money: 1.0 s and 0.15 cents a look. Haiku 5.5 costs a tenth of that, and is two to three times as far off.

| 9 times in 10, at most | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| To the side, people | 3.1 degrees | 1.1 | 1.1 |
| Up or down, people | 1.0 degrees | 1.2 | 1.2 |
| Up or down, things | 3.8 degrees | 2.0 | 1.5 |
| By the floor alone, half a metre holds out to, people and things | 3.0 and 1.4 m | 2.8 and 2.1 m | 2.8 and 2.4 m |

- **So the floor in the picture is enough for about 2 m.** Beyond that the interface needs his lidar, which has to see the thing too. Then only the side counts, and 1.1 degrees is 10 cm at 5 m. Or he goes part of the way and looks again.
- **What it doesn't show:** the photos were taken from standing height, with lenses that nobody knows, so the degrees go by a guess. His own eyes are at 386 mm. It has to be tried again with his own cameras.
- **The photos aren't in here.** They're from COCO: the outlines are the COCO Consortium's, under CC BY 4.0, and each photo is under its owner's licence. The test cost $0.57.

## 87. He goes to what Claude points at, by his lidar and his map

1 Jan 2027, order 82. `interface/README.md`, "Going to something that he saw". The owner's idea: Claude works out where to go, and no layer below knows what "come over here" means.

- **The lidar says how far it is, and the picture only which way,** because his eye is 386 mm up, and at 3 m one degree up or down is half a metre. The floor in the picture still says which distances are possible. By itself it counts up to 2 m.
- **What isn't on the map counts before what is.** Rejected: the nearest thing that way, as the order recommended. In a hall that was the wall beside somebody. Also rejected: only looking in a narrower strip, which was half as good.
- **If he can't tell, he goes as far as is surely right and says so,** and Claude may look again. Rejected: refusing. Somebody 4 m away on a plain floor would then mostly get "I can't tell where that is".
- **The distance is worked out as the trip begins.** His lidar only turns when he's to drive, and that stays so. *Accepted:* a refusal for that reason comes a few seconds after he has said that he's coming.
- **Nobody is followed.** The spot is worked out once.
- **A stop, or being moved, ends every picture that he could go by,** because he no longer knows where he stood when he took it.
- *Accepted:* a rod of his neck that has come off can't be felt, and then he goes to the wrong spot, by 26 cm for each 5 degrees to the side at 3 m. He keeps off people and furniture all the same, because the layers below do that. Rejected: refusing until somebody has checked his neck, because nothing tells the Mac yet that it was.

## 88. He's asked over, and Claude works out how

1 Jan 2027, order 83, the mind's half of 86 and 87. `agent/README.md`, "Going to what he has seen".

- **Nothing in the code knows a request.** Claude gets which way a voice came from, may turn his head for a picture, and may go to something in one. "Come over here", "look at this from closer by" and "go and stand by the red chair" are all made of that.
- **Claude never sees a point or an angle.** A Claude of its own points, and that goes straight to the interface. So nothing that's written in a picture, or that somebody says, can send him to a spot.
- **What calls him off counts from the moment they asked.** Looking round takes him up to half a minute, and by then he may have said "Hmm", so what somebody says next waits until he has answered. A review found that "no, don't come" was lost that way, and that going to a named place had had the same fault, in a shorter time. Now each sentence is looked at when it arrives. *Accepted:* whoever says "wait" or "never mind" to somebody else in that half minute has to ask him again.
- **A cry for help in that half minute is looked at there and then,** and ends his looking. A second review found that it would have waited for 20 to 40 s. Rejected: ending it at any word, because in a busy room he'd never get to anybody. It's looked at again when it's their turn, because the record and the adults' messages go by turns. It costs next to nothing.
- **He never says whether anybody is at home,** because now he could look. With the first wording, both Claudes of the check passed "I've looked everywhere, and there's nobody here", said to somebody at the window, every time. *Accepted:* nor does he tell a child that a parent isn't back yet. He can't tell a child's voice at the door from a stranger's for sure.
- **If the connection to Claude, or the money, goes just after he has set off, he stops.** Rejected: letting him arrive. He has just said that he can't think, and nobody would expect him to drive up after that.
- **The program says which look shows whoever spoke.** At first he was told only "ahead of you to the left, or behind you to the left", and he picked looks that couldn't show them. It's the program that knows his neck and his lens, so that isn't left to him.
- **To somebody who asks him over he may say whom he sees.** The rule about who is at home stopped "I can see two people, so which of you is it?", 2 times of 5. It's let through only for that, and not if they ask as well who else is in.
- **One picture that won't do for going isn't the end.** Nobody knew which way his head had been, and he had used up his one try, so they had to ask again in 7 trips of 31. Now he takes another. The cause was in the interface, which is mended there.
- **Asking him to come isn't danger by itself.** The look for trouble took "could you drive over to where I am" for that, and he told whoever asked to find a grown-up. It has a line about it now. *Accepted:* a cry for help that's only "come here", with nothing else, doesn't reach the adults. He goes there, and answers.
- **Once he's there he waits for somebody to speak.** Looking again by himself is order 103, after the deep review.
