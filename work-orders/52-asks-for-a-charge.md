# 52 — He asks to be charged

Status: done
Component: Agent
Grade: opus
Size: S
Requires: 51, or at least its message to the Mac
Gate: none

## Review item

The owner, 28 Dec 2026, about the low-battery cut-off:

> Can we disable the motors at a slightly higher level so he can still say that he needs charging before fully switching off?

## Goal

He says that he needs charging, in his own way, at each of the steps in order 51. He needs it only in stage 1b, because in stage 1a he runs from the mains, but **it's built now, typed to,** as the owner asked on 28 Dec 2026. It doesn't
wait for order 40: that one connects it to his real voice.

## Settled

- **Three things to say:** at the first step, that he'd like a charge soon. When he stops driving, that he can't move until he's charged. Before he sleeps, goodbye, and that he's all right and just
  needs charging. A child mustn't think that something bad has happened to him.
- **What the Pi sends is settled** (order 51): `Charge`, in `src/robin/body/wire.py`, with the step (`fine`, `ask`, `parked`, `sleep`), `left` from 0 to 1 or None, and `charging`. At `sleep` the Pi waits 8 s for a goodbye to begin, and 20 s at most until it's over. Saying nothing, as at night, is allowed.
- **The interface talks to the Pi, and the mind chooses the words.** Giving every `Charge` to `BatteryLog.hear`, and sending back its answer, is the interface's (without that answer he never drives). It hands the mind the same three things, as a value in `between.py`. This order adds that value and nothing else there, and tells the interface's chat in `MESSAGES.md`.
- **He says how to wake him:** plug him in, then switch him off and on. The charger alone doesn't wake him once he's asleep (order 51).
- **He never says it's a child's job to plug him in.** An adult is there when he charges.
- **He doesn't nag.** Once at each step, again when somebody starts talking to him, and whenever he's asked.
- **Quiet hours hold.** He doesn't speak up about it at night, and the light on his tail shows it anyway.

## Your call

- Whether the adults' phones hear of it too, at the step where he stops driving. Recommended: no, unless the owner asks for it.
- The wording of the two lines that are recorded onto the Pi's card for when the Mac can't be reached: "I can't drive until I'm charged", and the goodbye. This order writes the words, and the interface's chat records them in his voice, as `parked.wav` and `sleep.wav` for the Pi's card.

## Escalate if

- He can't be told of the step in time to speak before the Pi shuts down.

## Done when

- With an invented household, he says the right thing once at each step, stays quiet in quiet hours, and answers truthfully when he's asked how his battery is, including when he doesn't know.

## Do not

- Decide the levels here. They're in order 51.

## Notes

**From the planner, 28 Dec 2026, before it was run.** The Grade is opus now, because this adds a way to speak without being spoken to, in the part of `mind.py` that decides who may hear what.

- **What he says unasked is fixed words,** in his public instructions beside the other files there: one line for each of the three steps. They have to work when Claude can't be reached or the day's money is gone, they cost nothing, and a goodbye that waits for Claude and the check could miss the Pi's 8 s. The two lines for the Pi's card are the same words as his own at those steps. They can't go in the private folder's `lines.toml`, which doesn't change now.
- **When somebody is talking with him, he puts it in his own way.** He's told the step, how much is left, whether the charger is in, or that he doesn't know, with the other facts of the turn. That's also how he answers when he's asked.
- **He never interrupts.** Something due while somebody is speaking or he's answering waits for the end of that answer. The goodbye at `sleep` is the exception: it can't wait, so it cuts off what he was saying.
- **He never says it over trouble.** While somebody may be in trouble, by a rule or a look, nothing is said unasked but the goodbye.
- **A step that goes back** (he's charging, or the reading wavers) is said again only once he has been `fine` in between. A new start of his program doesn't make him say it twice for the same step.
- **What he says unasked is in the record** like everything else that he says, with nobody as the speaker, and it neither begins a conversation nor makes one last longer.
- **The value in `between.py` is the interface's too.** It carries the step, how much is left or None, and whether he's charging, and nothing of the Pi's wire. Keep the names of the steps the same.
- **More than one body:** each has its own battery, and he speaks of it only where that body is.
- **Tests go through the combinations:** every step, with him asleep, listening, answering and closing, in quiet hours or not, with Claude reachable or not, charging or not, known or not.
- **No paid calls.** How he puts it in his own words is looked at in the final judging: write three or four examples for that with the stand-in.
- **The phones hear nothing of it.** Say in the Outcome if that looks wrong once it's built.

**From whoever ran it, 28 Dec 2026: what the order didn't settle.**

- **At night he does say goodbye to somebody that he's in the middle of answering:** an adult, or somebody in trouble. Quiet hours don't count for them, and otherwise he'd stop in the middle of a word. In every other case at night he goes without one.
- **After a goodbye that cuts off his answer, the `trouble` line still comes** if somebody may be in trouble. "Nothing but the goodbye" is about what he says unasked, and that line is part of the answer.
- **A look that's still out, or that failed, counts as "may be in trouble",** as it does everywhere else in the mind. So if Claude can't be reached while somebody talks with him, `ask` and `parked` wait until 10 minutes after the last word.
- **The check before he speaks has one more page of rules,** sent only when he has a battery. Without it "my battery is low" could be stopped as a made-up fault.
- **While the charger is in, nothing is said unasked,** whatever the step.
- **If he puts it his own way in an answer, the fixed line isn't said as well.**

**Two amendments from the planner, 28 Dec 2026, after the review of `7360be5`:**

- **Goodbye is due again whenever that body has since been at any other step, or on the charger.** This replaces "only after `fine` in between" for `sleep` alone. Plugged in at `sleep`, a body goes to `parked` and not to `fine`, so he'd have gone without a word the second time. The record knows it too, because he may be switched off and on in between.
- **`ask` or `parked` that comes back within 10 minutes** of his last having spoken of that step, or a further one, isn't said yet. If it still holds after that, it is. In memory only. This is for a plug that's loose.

**And from the same review:** once he has said goodbye nobody gets an answer, whoever speaks and whenever, for as long as that body is at `sleep` without a charger. Before that, words that came just after it got an ordinary turn while the Pi was switching off.

## Outcome

Whatever a body says of its battery, he says the right line once at each step, and answers with what's known when he's asked. It's tried with a pretend Claude only, and nothing calls it before order 40.

- **What's built, and the three lines:** `agent/README.md`, "His battery".
- **Every combination in the Notes is one test,** `test_he_says_it_once_when_he_may`: 5,760 of them, with the rule for each written down a second time in the test. Six moments, because "somebody is speaking" and "he has closed" are moments of their own, somebody in trouble as well as a child and an adult, and five things that the body may have said before: nothing, goodbye, goodbye and then a charger in either way, and a loose plug.
- **4,000 random turns with a battery that runs down at any moment of them,** in `test_agent_silence.py`: goodbye is heard at the moment that the step comes, each time that it does, whoever speaks after it gets no answer, nobody who may be in danger is left without the `trouble` line, and the other two never come over an answer or over trouble.
- **The review found six faults,** all put right. The two tests above now go through what found the first two: a charger that comes and goes, and words after a goodbye.
- **In his voice the lines take 5.3, 5.6 and 10.5 s,** and none has what wakes him in it. Goodbye and the stand-in's `trouble` line are 18.4 s of the Pi's 20, and with the private one 17.1 s.
- **Every rule has a breakage that a test notices:** all 916 of the list, 81 of them new. At `7e013bf` one wasn't noticed, for want of a test, which the next commit adds.
- **He needs a new pass,** because his instructions changed. Four examples with the stand-in are written for it (45 to 48), and none has been judged.
- **That the phones hear nothing looks right for now.** What it costs: he asks once, and if nobody is in the room, nobody knows until they next talk to him, or see the light on his tail.
- It cost nothing.

## Verdict

**Accepted, 28 Dec 2026, at `ec2f5fb`.**

- **Checked by the planner, not taken from the report:** the diff of both rounds, and in another worktree lint, types, all unit tests, `agent-sabotage` (918 of 918 noticed) and `interface-sabotage` (244 of 244).
- **An independent review found six faults in the first round,** each confirmed against the code and the Pi's battery rules. The two worst: no word at a second goodbye, and an ordinary answer begun while the Pi was already switching off. The fixes were read by the planner, without a second review.
- **Goodbye and the private `trouble` line together were timed in his voice:** 17.1 s, and the Pi allows 20.
- **Not proven:** what the real Claude says about his battery, or how the check takes it. Both belong to the final judging. Nothing calls this before order 40, and no real battery has been near it.
