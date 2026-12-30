# 40 — All of him, in the body on the Mac

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 22, 34, 35, 36, 37, 38, 39, 55, 77
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Say "Hello Robin" to the fake body, talk with him, and see him look at things. The whole of stage 1a's conversation, but for the hardware.

## Settled

- **It was divided on 29 Dec 2026.** His ears, voice, eyes and the connection to a body are the interface's: order 77, which says what crosses. This order is his mind's half, and putting the two together in `src/robin/joined.py`.
- `agent/README.md`: "One turn", "Looks and movement are marks", `take_picture`, "When something goes wrong", and "Delay".
- **Until order 41,** every sentence while he's awake is taken as meant for him unless Claude lets it pass.
- **What's wrong with him:** "What he says is wrong with him", from the list that crosses. The check fails a sentence that makes a fault up.
- Pictures are dropped at the end of the conversation, and none is kept unless somebody asked him to remember it.
- **The delay is measured, not added up:** from the end of a sentence to his first sound, as `body/README.md` says.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- How he's told what was heard of his last answer, and what's in a picture that he has asked for.

## Escalate if

- Something needed doesn't cross in `between.py`, and the interface can't add it.
- The measured delay is over 3.0 s, 19 times in 20, once the design's list of remedies has been tried.

## Done when

- `pixi run fake-body` finds this program, and a whole conversation with a simulated body passes: called, spoken to, answered aloud, and asleep again.
- At least 100 made-up exchanges give the delay's median and 19-in-20 figure, and they replace the guesses in `agent/README.md`.
- A simulated run of each line in "When something goes wrong" does what the table says.
- When he was stopped in the middle of an answer, Claude is told at the next turn what was heard.
- Every real call to Claude ends in his health being told to the interface, so that the last light on his back is right: fine, in trouble or down. (hardware, 28 Dec 2026: this is the only part of the three lights still missing)
- Tests: a new fault is offered to him once, then only if it gets worse, and the whole list if he's asked how he is.
- Started by the Mac at login or after a crash (order 77), he goes on only if the settings say `commissioned` and he has his pass. Otherwise he ends at once, and isn't started again and again. Before that he starts only by hand, and stops after 30 minutes if it's `--supervised`. The pass is asked for as well, because a later change of settings can cost the pass and leave the other on (order 58).
- **An adult who turns him off on the pages stops him then,** and not only from his next start: he says goodbye and closes within a minute. If he was started by hand, he goes on.
- Every `Battery` that crosses reaches `mind.battery`, those that say the same again too, and with a simulated body his goodbye is heard whole before it switches off (order 52).
- He starts with the search's model: whatever joins the parts passes `meaning=` to `build()`.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Let a child talk to him, except in a supervised experiment: `agent/README.md`, "How we'll know it's good".
- Spend more than $5 of testing credit. The owner said yes to that on 29 Dec 2026, as the planner told the executor: Notes.

## Notes

**From the Pi's side, 28 Dec 2026 (order 64):** `Faults.wrong` can name more parts now: the Pi's heat, speed, fan and supply, his Wi-Fi, the microphones' ribbon, and "USB", "5 V supply" and "floor sensors' wire" when everything on one of those goes together. The words come with them. With "USB" he can't hear, see or speak, so only the adults' phones can say it.

**The owner's own try of him isn't needed to close this** (the owner, 29 Dec 2026). It comes before version 1.0, and after the review that lets parts be ordered, because it can't change the choice of hardware: `agent/README.md`, "How we'll know it's good".

**From the interface, 29 Dec 2026, about order 77, which this builds on:**

- `HisSenses(parts, folder, bodies, looks, made, post)` in `src/robin/interface/senses.py` is `Senses`. `senses.mouth(signs, looks)` gives the one mouth, `senses.run(mac.next)` runs until `senses.stop()`, and `await senses.ready()` waits until he can hear and speak. `real_parts(called, HIS, log.crash)` in `interface/real.py` makes the real models. `made` is the fixed lines by their words, so that they work when his voice has crashed.
- **Read `news()` in a task of its own, and answer in another.** After 10 s without coming back for the next one, it's as if `stays(False)` had been said.
- An answer doesn't begin while somebody talks. Once some of it has been heard he goes on, and what's said meanwhile comes as a `Said` after it. If they say something else before he has begun, that answer is dropped. After `hush()` a fixed line may still be said with the same `answers`.
- Hold any pretend senses to `ASenses` in `test/crossing.py`. `Trial` in `test/interface_senses.py` has all of it on a pretend clock.

- `interface/README.md`, "All of it together", says how it starts. Left to this order: the one command that starts all of him, and starting it at login. **The launch agent isn't put in place on the owner's Mac without their yes:** build it, try it with the stand-in in a folder of its own, and leave it off.
- Order 78 gives `HisSenses` one more argument, `legs`. `Going` comes through `legs.tells(mind.went)`.
- `HisLegs(maps.floor, navigate, clock, keep, crashed)` makes the legs. `maps` is `Maps(<the record's folder>/maps)`, and `keep` is `lambda s: maps.change(maps.here, stands=s)`. `test/interface_legs.py` has a pretend body and finder with no ROS 2, and `test_interface_walking.py` joins them to `HisSenses`.
- **His first trip takes some 15 s to begin,** while he looks round. So he says something first. `Going` with no `why` comes when he really sets off.
- **Its part of the delay,** over 110 made-up sentences on a busy Mac, 29 Dec 2026 (half, 19 in 20, worst): from the end of the words to `Said` 0.58, 0.86 and 1.45 s, where 0.40 was expected; from `say` to the first sound 0.34, 0.42 and 0.48 s, the Pi's program included; both 0.93, 1.23 and 1.76 s. No Wi-Fi, microphone or speaker. **With Claude and the check, that's about 3.0 s typically, so the 3.0 s for 19 in 20 will be missed** unless the remedies in "Delay" help. Measure it on a quiet Mac too.

**Sending him somewhere** (order 78, `Legs` and `Going` in `between.py`):

- One tool, with `places()` as its choices, and what he says on the way, on arriving and on giving up. Anybody may ask. "Stop" is a rule of the program, with no Claude and no label, as soon as the words come.
- **`Desk.go` and `Desk.drove` only refuse until this order builds them.** `go` raises `Cant` for a place that isn't in `places()`, and otherwise writes the request down. The mind looks about once a second, drops one that's older than 30 s (*guess*) or from before the last stop, and otherwise calls `Legs.go`. `Going.place` is "" for a stop while he wasn't going anywhere, so that every stop is heard of. `drove` writes down who pressed stop, allow, forbid or clear, once it has happened.

**What went to order 77:** the connection's figures, his updates, and keeping the list of what's wrong with him.

**What he hears can come again** (order 38; the rule is at the top of `hearing.py`). A sentence is given out as soon as it could be whole. If they go on, it comes again with the rest, marked `again`. So:

- **Say nothing while somebody is `talking`.**
- **When one with `again` comes, drop whatever the first one started:** the answer, and its place in the conversation.
- **Do nothing that can't be undone while they `may_go_on`:** a fixed line, a message to an adult, a setting, something remembered. It lasts 1.2 to 2.2 s after `ended`.
- Tests: somebody who goes on after a pause, with an answer already begun, with a tool already asked for, and with a fixed line due.

**The delay:** `agent/README.md`, "Delay", now holds what order 32 measured, and when he says "Hmm".

**What his voice refuses** (order 39, and `agent/README.md`, "How he says a word"). `say()` raises `Unsayable` before there's any sound, mostly for a figure that isn't in a plain form:

- **He's told that the sentence was in a form that can't be spoken,** and says it again in words. Nobody hears the refused one. If the second one is refused as well, treat it as you would a sentence that the check stopped.
- **`Unsayable.word` goes no further than the log.** It's a piece of what he was about to say, so not to the console, to an error message or to the adults.
- Tests: a refused sentence at the start of an answer and in the middle of one, one that's refused twice, and a log that has the word while nothing else does.

**Since this was written** (28 Dec 2026):

- **Being switched off is how he'll be turned off every day,** so it comes in the middle of a sentence, a game or a confidence (hardware; `HARDWARE.md`, "What can fail, and what fails together"). The conversation ends and what was said is kept.
- **`usb-gone`:** he can't hear, see or speak, so his face and the adults' phones are all that can say so. It's one message, not five.
- **Who may send him somewhere:** anybody, a child too. The owner, 29 Dec 2026: "I'm happy for the children to ask him to move around." An adult has to have allowed driving first, on the page. Nothing that's said can allow it, and anybody can stop him.
- **Driving** is order 78, with the mind's part of it.
- **All of him together is tried in order 68,** which cuts every link by name. So whatever joins the parts here has to be startable by another program, with its clock, its Claude and its folder passed in.

**From the executor, while it was built** (29 Dec 2026):

- **It's pushed in pieces, as the planner asked:** first the one command, `agent-live`, and `run_him` in `joined.py` for another program. Then going to a place. Then the rest.
- **In his body he needs a pass of his own.** His instructions, his tools and the check's page differ there, so the fingerprint does too. What he's sent when he's typed to is the same to the letter, so the pass that he has from typing still counts there, and only there.
- **How he's told what was heard:** the next message says how many of his sentences were, whether the last of them was cut off, and why he stopped. Claude keeps all that it had written, and the check and the record get only what was heard.
- **All that can't be undone waits until they can't go on any more:** notes, requests to forget, flags, fixed lines, goodbye. An answer doesn't wait.
- **The first time in the record is to his first sound** in his body, and to his first whole sentence when he's typed to, as before.
- **Quiet hours count for everybody in his body,** until he knows voices (order 42).
- **The owner has said yes to $5,** all runs together, on the testing key (the planner's message of 29 Dec 2026, in place of "nothing at all until…"). In this order: a whole conversation with the real Claude, then the delay beside the interface's own part, then the remedies in "Delay". Only the stand-in, in a folder of its own, and every raw answer is kept outside the repository.
- **The planner, while it was built:** turning him off on the pages has to stop a running Robin, which the owner has been promised (third piece). Only what one whole `pixi run check` has passed is pushed. The older breakages of every changed file are tried again before the order is done, those that had to be repaired above all.
- **"Stop" needs him to be listening.** Once nobody has spoken for a minute he sleeps, even on his way, and then his name stops him, or the button, or the page. Up to then a bare "stop" stops his wheels about 0.3 s after the word, on the pretend clock.
- **`go` keeps the places that there were at the start of a conversation.** A new tool in the middle of one would have Claude read everything again.
- **A request from the page is good for 30 s** (*guess*), and any stop after it ends it. `Desk.go` goes through his record, and the page's stop straight to his program, as before; `Desk.drove` then writes down who did it, in the list of changes.
- **At night he drives without a word** if an adult sends him.
- **Another Claude looks at each picture,** and he gets its words. So no picture fills his conversation, and nothing written in one reaches him as if somebody had said it. A still goes to Claude from one file, `sight.py`, which keeps oversight's rule of 29 Dec 2026.
- **No picture is kept, even if somebody asks him to remember it.** The settled text allows for that, but the adults' pages can't show a picture yet, so they couldn't read all that he keeps. `memory-plan.md` has it as something to grow into.
- **"Hmm" comes 2 s after he has their words,** so about 2.5 s after they finished. The time in the record is still to his answer.
- **Asking how he is gives him the whole list by a tool,** and otherwise he's told only how many faults there are. So they don't come up in every answer.
- **The Mac watches the settings' file,** so turning him on again on the pages starts him. Nothing else would, before the next login.
- **What an adult says is repaired, or lets in, goes through his record,** as `Desk.go` does, to `Senses.mended` and `Senses.let_in` (the interface, `2a0e700`). A group's name, such as "USB", is passed on as the page shows it, and the Pi's side knows those too (`bc0e412`).
- **`Why.BROKEN` can come up to 90 s after `go`** (the planner, the same day). Nothing here gives up sooner, and a test waits that long.
- **He goes on sleeping a minute after the last word, on his way too.** The planner has told the owner, and it stays: it's the Pi's own rule, so that he never listens on by mistake.
- **The judge can judge him in his body,** with `--in-body`. Nobody has paid for that yet, so he has no pass there, and neither `--supervised` nor starting by himself can work until then.

**"Stop" and "goodbye" cut in** (the planner, 29 Dec 2026). In the first whole talk with the real Claude a goodbye waited 27 s for the end of a story. And a "stop" said while he drives and talks waits as well, by reading the code. The interface gives `Senses.at_once(rule)`: the rule gets the words of each sentence as soon as they're known. The mind's rule stops his wheels at once by `wheels.py`'s own words, always. It returns True, and so cuts him off, only for a sentence that's nothing but a stop or a goodbye, and while he only talks not before the owner has agreed.

**An amendment by the planner** (29 Dec 2026), from reading the code of `dcd2acc..913c088`. Sixteen mends, each with a test that fails without it and a breakage in `agent/sabotage.py`:

1. **What he lets pass may still be somebody in trouble.** If the second look says yes to it, or never comes, they hear where to go.
2. **Turned off by an adult, he owes whoever waits for an answer the same** as when the time is up. The README said that he finishes the answer first. He doesn't, and it says so now.
3. **His last line was dropped if somebody had called him just before,** because it still had the number of an answer that was too late.
4. **Two lines had the same name** (`stopped`, `sleep`), so two of the household's were never made beforehand. They go by their words now.
5. **A picture gave him no more time** once he had said something in the same turn.
6. **If they go on, what he was told of his battery and his wheels is told again,** because the first answer never was.
7. **A line about his battery that nobody heard** was given to Claude as said. *Settled here:* when he last tried is kept, or he'd try every minute while his voice is unwell.
8. **News of a sentence is only believed of that sentence.**
9. **An adult's wish isn't taken by a program without his legs.**
10. **A part with two things wrong** came up in every answer.
11. **"Hmm" only if he was surely meant.** *Settled here:* they've just called him, or said his name, or he answered what was said just before, one person has said all of it as far as anybody knows, and nobody else is there.
12. **A phone made a sound at midnight.** The first message comes at once. *Settled here:* also at night, because then nobody can talk with him. Those after it come a day apart, and never in quiet hours. After two days without one it's a first one again.
13. **His light counts each model by itself,** and shows the worst. *Settled here:* a failure counts for 10 minutes (*guess*), or a model that's asked only at night would keep the light on all day.
14. **What he let pass isn't in his notes,** and so he can't look it up either. It stays in the record.
15. **The last picture goes** once nobody can carry on with that conversation, and not only when somebody next speaks.
16. **`Senses.at_once`,** as the owner has settled it since (the planner's message of 29 Dec 2026): he's silenced by nothing but a word for stopping, "be quiet" or one of the household's goodbyes, each with or without "Robin". Any word for stopping stops his wheels there and then, whatever else is said with it, and "be quiet" doesn't. After a stop or "be quiet" that only silenced him he says nothing, and stays awake. Where to go in trouble is still said. `CUTS_OFF` in `mind.py` is the constant.
    - *Settled here:* "only silenced" means that he was speaking, or thinking of an answer. Otherwise "stop" and "be quiet" go to Claude, as before.
    - *Settled here:* the words of `wheels.py` for "nothing but a stop" are used as they were, so "stop right there, please" silences him too. "Stop talking" and "be quiet, please" didn't, and the planner added them on 30 Dec 2026, with "quiet": people will say those more often.
    - *Settled here:* `is_goodbye` takes a goodbye with or without his name, so typing "bye bye Robin" ends a conversation as well.

**Another, after the delay was measured** (the planner, 29 Dec 2026). He misses 3.0 s by far: `agent/README.md`, "Delay". The mends come first, then `at_once`, then this:

- **Find why Claude's first sentence comes 0.6 s later in his body** than when he's typed to. *Found:* it doesn't: typed to just afterwards, he was as slow. But this Mac's Wi-Fi stalls for a second or two, about every 17 s, and all of it was measured over that: `agent/README.md`, "Delay".
- **A second try for his answer:** if nothing has come after a set time, the same is asked again, and whichever speaks first counts. Only before the first piece of an answer, and a tool is only ever used from the one that won. Both are paid for, the cancelled one at its worst, and there's no second try without room for it. At most one for each request, and none once Claude has said that it's overloaded or limits him. What goes back next time is the winner's, and his light counts it as one call.
    - *Changed, and the planner agreed:* the one that isn't used is read to its end and thrown away, not cancelled. At its worst it would count about 4 cents instead of about 0.3, and some 25 of those a day would use up a small cap and silence him. At most one is ever open, for 20 s at most.
    - *Settled here, by the planner's rule:* after 2.0 s, not 1.5: the latest that keeps most of the gain. The table is in "Delay".
- **Then 40 exchanges again,** on a quiet Mac, when the planner has arranged one. "Hmm" and Sonnet stay as they are. *Done:* no quicker, and that showed the stalls.

**And after that** (the planner, 30 Dec 2026, who saw the same stalls):

- **The delay isn't measured again in this order,** because the Mac can't have a cable (the owner). It's to be measured again once its Wi-Fi no longer stalls. "Delay" says that the target isn't met and what has to be measured again. The second try stays in, marked as not yet shown to help. Nothing on the Mac's network is changed.
- **`agent-delay` pings the router all through a run** and says how much of each wait was stalled. Without `ping` it goes on.

**Eleven mends after a second review** (the planner, 30 Dec 2026, who compared them with the code). Each has a test that fails without it, and a breakage.

*Whoever may be in trouble:*

- **Where to find help counts as said only if all of it was heard,** not after a syllable.
- **Once he's leaving, no word cuts off his last words.** It still stops his wheels.
- **Silenced in the middle of a goodbye, he still says where to go:** he asks the record, as he does before he speaks of his battery.
- **His last words are where to find help only while that conversation goes on,** and not hours later.
- **What he let pass:** only a yes counts, or a failed look if somebody was in trouble already. He waits until a late look is known, and says nothing if anybody has spoken since.

*What silences him:*

- **A list of its own,** the planner's. The wide one stays for his wheels. *Settled here:* said three times, or two of them together ("wait, stop"), counts as well, and "please" may go with a goodbye too.
- **Silenced only if he really was:** the interface cut him off, or his answer was dropped before anything of it was heard.
- **"Stop!" and then "Stop!" is still only that,** also when it stopped his wheels, and when the interface gives him both as one.
- **"Robyn" is his name too,** everywhere, and so is whatever the interface took for it.

*The rest:*

- **Deaf again the same day, a phone hears of it,** but not within an hour of the last message. The hour is a guess.
- **A turn that was asked twice** gets its real price in the record too, once the unused answer has ended.

**Eight more after a third review** (the planner, 30 Dec 2026). They replace what the eleven say of the same things.

- **One rule for who still has to hear where to find help,** in `trouble.py`, asked at the end of every turn, however it ended. It takes values and gives back yes or no, and `test_agent_who_waits.py` tries it as a table. `agent/README.md`, "Somebody in trouble", has it in words. It puts right "don't move" from somebody in trouble, a yes that came while he waited for another look, a lost answer that letting it pass made up for, and a television's failed look.
    - *Settled here:* "an answer to it" is one to all that Claude had in mind of that conversation, or the line would follow a good answer whenever somebody had gone on before he spoke.
    - *And so:* once they've heard all of an answer, a "stop" to the next story brings no line, and nor does a goodbye. If he then loses an answer in the same conversation, it does, as in the table.
    - *And also asked before his last words,* and of what was said in the 10 minutes before the program was started again.
- **"Be quiet" between two sentences silences him too.** `Said.cut_off`, after order 75, will say it better.
- **Whoever speaks next doesn't wait** for the look at something that he let pass, also if he had said "Hmm".
- **Each message to the phones remembers which faults it was about.** One that no message has named is news at once, also if it was there before but too young, or only suspected. One that a message has named comes again once a day, and never in quiet hours.

**Eight more after a fourth review, and a random test** (the planner, 30 Dec 2026). The rule stays as it is. What it was told was wrong.

- **"Helped" is written down for each turn when it becomes true,** and so is whether it was meant for him. The record is version 17. That replaces a query that worked it out again after a restart, and got it wrong three ways: an answer that nobody heard was help, a later whole answer didn't cover the turn before it, and his last words covered nobody.
    - *Settled here:* nobody knows it of the turns in an older record, so those count as not helped, for the 10 minutes that it matters.
- **A television that talks over its own words** isn't somebody in trouble, once he has let any of it pass. *Settled here:* that goes for whatever before it only might have been for him, and it stays so.
- **USB that splits into its parts** is no news, nor the other way round, unless it was well in between. *Settled here:* the parts have to have been told of by name, so if the microphones were, went well and then all of the USB goes, that's news only the next day, as with any loose plug. Which of his parts share what is in `ailments.py` too, because `robin.body.faults` writes files and so his mind may not import it. A test compares the two.
- **A look that was stopped is one that never finished.** It broke the turn of whoever spoke next.
- **What Claude has to forget for somebody else's sake** no longer makes him forget all the turns before it, and if they go on, that's put back too.
- **What a turn is about goes by its number,** not by the look at it, which may be asked again.
- **The random test:** `test/agent_random.py`, 300 runs in `check` and 6,000 more in `test-all`. `agent/README.md`, "Somebody in trouble", says what isn't in it. *It found four more by itself, all mended:*
    - Two things said in the same instant: the first was stopped before it was in the record, and nobody looked at it.
    - After a goodbye and something that he let pass, his body fell asleep before he had said where to go.
    - Turned off while he waited for the look at what he had let pass, he took it for an answer that somebody had lost, and said the line for no reason.
    - Somebody heard all of an answer, but the line after it was for somebody else and was cut off. That took the answer's help away too.
- **Two older breakages were no longer noticed** once that was mended: that hours later his last words still belong to somebody's old turn. Nobody would hear a difference any more, because what's older than 10 minutes is now left out in one place. But his goodbye would be in the record as an answer to them, so the test looks there too.
- **Its judge and the program differed in no case that the rule doesn't settle.** *Settled here:* if the program falls over just as an answer has been heard, and it isn't written down yet, he may say it once too often.

**He says that he's off once on each trip** (the planner, 30 Dec 2026). The interface will soon send several `Going`s that say he's on his way, while he looks for a way round something (orders 85 and 88). Another one like it, to the same place on the same trip, changes nothing now. Sent there again, also before he has arrived, he says it again.

## Outcome

**Built, and tried with the real Claude.** `pixi run agent-live` starts all of him, and another program can too (`run_him` in `joined.py`). A whole conversation passes with a pretend body and Claude, and with the real Claude and made-up speech: called, spoken to, answered aloud, a picture looked at, and asleep again. `agent/README.md`, "In his body", says what's built and what isn't.

- **The delay's target isn't met:** 3.9 s typically and 6.4 s 19 times in 20, from the end of a sentence to his first sound, where 2.0 and 3.0 were wanted. This Mac's Wi-Fi stalls for up to 2.3 s, and nobody knows how much of the delay that is. "Delay" in `agent/README.md` has the figures, the remedies that were tried, and what's to be measured again once the Wi-Fi no longer stalls.
- **A second try for a slow answer is in, and not yet shown to help.**
- **Spent:** about $1.32 of the $5. Every answer is kept outside the repository.

**Left, and why:**

- The delay again, once the Mac's Wi-Fi no longer stalls.
- A pass of his own in his body, `agent-judge --in-body --decide`. Without it he doesn't start by himself, and no child can try him there. It waits until orders 68 and 69 are done.
- Starting him at login is built, tried and off: `agent-login --on` waits for the owner.
- Never with a real body, microphone, speaker or camera.

## Verdict

**Accepted, 30 Dec 2026, with one target missed: how soon he answers.** All the rest of "Done when" is met, with a pretend body and made-up speech.

**What the planner checked, at `4cab839`:**

- Read every diff, and worked the delay out again from the raw files: 3.9 s typically and 6.4 s 19 times in 20, as reported, where 2.0 and 3.0 were wanted. All of it went over a Wi-Fi that stalls, so it's measured again once that's mended. That's a job of its own, and doesn't hold up the orders after this one.
- Lint, types, C++ and all unit tests passed in a second copy, and so did the 6,000 random conversations.
- All 1,429 breakages of his mind were noticed, not only the 651 in the files that changed. The interface's 493 were run by its own chat, on `8e82ef4`.
- `9ba43aa` (he says that he's off once on each trip) came after that. Its diff was read, its own whole check passed, and its 24 breakages were noticed.

**Four reviews found 43 faults, all mended.** That they kept coming from the same places is why order 86 takes the mind apart, and why a random test now does what a fifth review would have.

**Not shown here:** a real body, voice, speaker or camera; a whole night in a running Robin (order 68); and that he may do this at all. In his body he has no pass, so he starts only by hand, and no child tries him.
