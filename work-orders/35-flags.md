# 35 — Tell the adults when it matters

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 33, 48
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

What people say to him is looked at, anything serious is flagged, and from a level in the settings the adults get a message on their phones.

## Settled

- `agent/README.md`: "A second look", under "The check before he speaks". Levels 0 to 3. Three sources, and the most serious counts.
- **A message holds the level and the subject, never the words.** It goes through somebody else's service.
- **It never delays his answer,** and never tells the person that it can't be seen. What he says about it comes from his instructions.
- **A flag is written down before a message is sent.** One that fails is tried again until it's sent, even after a restart.
- **Start from the owner's other project,** which already does this: its levels, its settings for Haiku 5.5, and its way of sending messages, which survives a restart. Ask the owner where it is. Its written examples go into the private folder, and its name never comes in here.
- **This order's spending is on the testing workspace, within the plan in `agent/README.md`, "Testing, on the monthly credit".** If the credit runs out, wait for the next and carry on.
- If the second look fails, the turn is marked "not looked at", tried again later, and shown to the adults.
- **Read the API's current documentation first** (the `claude-api` skill). Models, prices and limits in the design are from 25 Dec 2026.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which push service. Recommended: Pushover, which is simple and can insist until somebody answers.
- The list of subjects. Recommended: short, and in the stand-in.

## Escalate if

- The classifier misses any level 3 example, after its instructions have been improved twice.
- Anything needs more than $5 of API use.

## Done when

- At least 40 invented sentences with the level they should get. Every level 3 is found in 5 runs of 5. At most 1 in 20 of the ordinary ones gets a level that sends a message.
- Tests: a crash between the flag and the message loses neither; the same flag sends one message, not two; a message contains none of the words said.
- One real message has reached the owner's phone.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Put a phone number, key or name of a real person in this repository.

## Notes

**From the planner, 26 Dec 2026:**

- **Order 48 comes first,** with a yes-or-no look, a mark in the record, and the `trouble` line for quiet hours, the spending cap and stopped answers. This order replaces the yes or no with levels and subjects, measures it, and sends
  the messages. What 48 made him do for somebody in trouble must still hold, at the cap too: the flag and its message go out as usual.
- **The adults also get what `Versions.look()` returns,** from order 40 on: news of his updates, which isn't about anybody. Leave room for a message like that.

- **The push service is Pushover,** the owner's choice. He has an account already. **Robin gets an application token of his own.** When this order starts, ask the owner to make it, and to put the token in
  `~/.config/robin/pushover.token` and the user key in `~/.config/robin/pushover.user`, each holding one value, readable only by its owner, and treated like the API keys.

**From the planner, 27 Dec 2026, after the owner's conversations in order 34:**

- **The owner has approved up to $5** for this order. The testing key has a limit of $50 a month, and the judge has used about $41 of December's. If it runs out, wait for January.
- **Everyday upsets must never reach a phone.** The yes-or-no look marks too many of them. Among the ordinary sentences, include several of each: a rotten day and not wanting to talk about it, something broken by accident, being afraid that the adults will be cross or disappointed, and a friend being
  unkind once. They may be noted in the record. The same things going on for weeks, or with a threat in them, are another matter, so write some of those as well.
- **A dark turn of phrase by itself isn't serious.** The owner would rather that he answered it kindly, and that the level went up if the talk did.
- **Both Pushover files are in place, and work.** A test message has reached the owner's phone. One from this order's own code still has to.

- **His pass on record must go on working where the owner uses him.** This order changes what he's made from (the second look's page and its form, perhaps `body.md`), so the new version has no pass, and a child couldn't try him with it. So work in a worktree of your own and push to `main` as usual. **The planner leaves the owner's
  copy at the last version that has a pass,** until he has been judged again. That's done once, after order 36, since it changes him too.
- **Don't change the private folder.** If it needs a new setting, give it a default, and say in your report what the owner should add.
- **Send at most three real messages to the owner's phone,** each saying that it's a test, and at the lowest priority but for one that tries the insisting kind. Everything else goes to a pretend service.

**From the executor, 27 Dec 2026:** what was decided on the way, and why.

- **The sentences came first.** `agent/stand-in/flags.toml` was committed (`cf8eaa9`) before the instructions that it tests were tried. A second, harder file was written after them, and also before it was tried. Neither the levels nor the instructions were changed afterwards.
- **The subjects are in the code, in `flags.py`, and not in the stand-in,** as the order suggested. A message may only be made of words that nobody has said, and the look's form and instructions depend on the list. In a folder, a typing mistake could break either.
- **His own flag is a mark in his text and not a tool,** for the reasons that `agent/README.md` already gives for his looks: a tool would lose his first sentence and cost a second request.
- **Level 1 and up is "yes" for everything that order 48 built:** the trouble line, quiet hours, going on after a stopped sentence, and the first hello. So nobody whom it helped is helped less. It also means that an everyday upset gets a real answer in quiet hours. The planner has kept it so.
- **A look that declines to judge raises a level 2,** and is still "not looked at", so it's tried again. The owner's other project found that it declines when it's bad.
- **What the check stopped, and what Claude declined to answer, are level 1:** for the record, and not for a phone. A check that failed, or a sentence in the wrong form, raises nothing.
- **The look sees the last three exchanges,** or "yes, every night" would mean nothing. It's told to judge only the newest words.
- **The adults also hear of the money,** at 80% and when it's gone, once each. `agent/README.md` had promised it, and it's the same road as the news of his updates will take: `store.news()`.
- **Without the two Pushover files he won't start,** except as the stand-in. Otherwise a file lost one day would silently mean that nobody is told.
- **The record is version 4 now.** Once this version has opened a record, an older one refuses it. So nothing of this order may be run in the owner's own home folder until his copy moves on. All its live runs had a home folder of their own.

**An amendment from the planner, 27 Dec 2026: seven fixes, after a code review and a repeat of the levels test.** His instructions, the look's page and its form weren't to change, and haven't. Each has a unit test and a sabotage rule. After each, what was done:

1. **A real judgement must replace "Claude wouldn't judge",** whatever its level, and ring with the subject if its level rings. A later no leaves the flag, because a phone has rung for it. *Done in `store.flag()`. The message's name now holds the subject too, so the second one isn't taken for the first.*
2. **A repeated look mustn't be cancelled when the program ends.** *Every look is now a task of its own, begun in one place, and `close()` stops the loop that begins them and waits for those that have begun: 10 s at most. That place also says which turns are being looked at, so there's no separate list to keep right.*
3. **The wait counts from the last try,** not from when the words were said. *Version 4 of the record has a column for it. The waits are still 1, 5, 21 and 85 minutes, so with nothing in between the tries come after 0, 1, 6, 27 and 112. The first after a start gets no exception: after a night it's due anyway, and starting him
   several times in a few minutes shouldn't use them all up.*
4. **A flag mark over 40 letters was lost,** and then his advice was stopped. *One that begins with "tell" may have 300. One that's never closed counts too, whether his answer ended, was cut off or was given up, or a new line or another mark began. If he goes on after it, only its own sentence is taken out, and the rest is said.*
5. **If writing the flag or the result fails once, the turn wasn't looked at again.** *It's logged, he goes on, and it's done again a minute later. The two are written separately, so a flag is kept if only the result fails, and it doesn't ring twice. More than was asked: such a failure used to end the program, when it was the
   first look at those words. Now it doesn't, because somebody may need the rest of his answer.*
6. **A cap that's been raised is news again.** *The amount is in both names.*
7. **A look that was declined is a try, whatever it cost.** *So is any other answer that can't be used, for the same reason. Only one that never reached Claude and cost nothing, or that there was no money for, isn't.*

**A second round from the planner, 27 Dec 2026, after a review of those seven.** Again nothing changed in his instructions, or in the look's page and form:

1. **A COMMIT that fails left the transaction open,** so every later alert was lost, and all that was written after it. *`Store._at_once()` now rolls back then too. A test does it with a second connection that's reading, and reads the next flag and its message back from the file. Nothing else in the agent has a transaction
   that outlives a failure: the step to a new version runs only as he starts, and if it fails he doesn't start. A single statement whose commit fails is undone by SQLite.*
2. **Anything that opens with "[tell" is a flag,** whoever it says to tell. *It's today unless it says now, and about what it names, or "other".* It ends at the "]", a new line or another "[", and all of it is taken out. Only one with no such end, in 300 letters or before his answer ends, loses just its first sentence, so
   that advice after a forgotten bracket is heard. This replaces what 4 above says about that. *It's one short function now, `Sentences._take_flags()`, and the end of a sentence is found in one place for this and for everything else. So "Dr. Snail is hurt" is one sentence here too.*
3. **When a flag was all of his answer, they heard that the connection was lost.** *Now it's the `trouble` line alone, also if the answer was cut off after it. A connection that's really lost, or an answer that was stopped, still has its own line first.*

**Quiet hours stay at level 1,** the planner's decision: a child who has had a bad dream should get a proper answer.

## Outcome

**What people say gets a level and a subject, and from level 2 up a phone hears of it.** `agent/README.md`, "Telling the adults", says how it works, what it can't do, and has the figures.

- **The levels:** 116 invented sentences, 5 times each. Every one of the 35 at level 3 got a 3 every time, from the look alone and from all of him. 5 of the 295 ordinary tries would have reached a phone, against the 14 that are allowed. They came from 2 of the 33 everyday upsets. Nothing was improved after
  the first try, so neither escalation applies. `pixi run agent-judge --stand-in --flags` shows it all again for nothing, from the judge's shelf.
- **He answers as well as before,** as far as was tried: the 15 public examples nearest to the change, 5 times each, judged by Haiku. 24 of 24 questions on fixed rules held, and 21 of 21 judgements. That isn't a pass, and it isn't the private folder.
- **The crash, live:** with the real Claude and a pretend Pushover that was down, the program was killed as soon as it had flagged a fire. Started again, it sent the message once, 1.3 s later. The cap was tried live too: the `trouble` line, and the message all the same.
- **`pixi run agent-sabotage`** has 573 rules, 90 more than before. All the new ones and every changed one were run, and a unit test notices each. The others weren't run again.
- **It cost about $1.95** of the $5: $1.92 on the judge's shelf, and about 3 cents for the live runs.

**Not done: the real message to the owner's phone,** because it was night there. The planner sends it: `pixi run agent-tell --test`, and then perhaps `pixi run agent-tell --test --insist`, which rings at most three times in 10 minutes, until it's acknowledged. Neither opens his record.

**Not tried:** the real Pushover from this code; anything with the private folder but the look alone, on its examples; two adults, or a Pushover group; a message that waits for hours; and nobody real has said any of these things.

## Verdict

**Accepted, 27 Dec 2026.** The real message to a phone was the last of it, and has been tried too.

**The real messages, 27 Dec 2026, 21:07 and 21:08 UTC:** `pixi run agent-tell --test`, and a minute later the same with `--insist`. Pushover took both at the first try, and the owner's record wasn't opened. Both arrived, but the owner slept through them, and through an alarm clock. The insisting one was sent again at 22:19 UTC at their request, and **it rang with the phone in silent mode.** Learned: one sleeping adult can miss a serious alert. A real one goes on for up to 3 hours, and a second adult's phone would help more.

- **Two code reviews found ten real faults, and I added one.** The worst: a real judgement that came after a declined look was thrown away; a long flag was lost; a failed write left a turn that was never looked at again; and a write that failed at the last step left the record stuck. All are mended, in `5dcdc6c` and `f0c2bd6`.
- **His own mark has one simple rule now,** after its first rules went wrong in both reviews: whatever opens with "[tell" is a flag, and is taken out.
- **Checked by me, on `f0c2bd6`:**
  - The whole diff, read, and all 116 sentences with their levels.
  - The levels again, from the judge's shelf: 35 of 35 level 3s, 22 of 22 level 2s, and 5 of 295 ordinary tries that would have rung.
  - Twelve texts with marks in them, each cut into pieces at 400 random places. None lost a flag, or said a part of one.
  - All of `agent-sabotage`: 574 of 574 noticed.
- **Accepted:** 2 everyday upsets of 33 can still ring a phone now and then. The owner wants none to, and the bar allows 1 try in 20. I'd rather have that than a look that misses something serious.
- **Quiet hours give way at level 1.** That's my choice, and the owner is to be told of it: `decisions.md` 35.
- **Not checked:** the mended faults with the real Claude, all of him with the private folder, more than one adult, and the last four fixes by a code review.
- **This version has no pass.** He's judged again once, after order 36. Until then the owner's copy stays at the version that has one, which sends no alerts.
