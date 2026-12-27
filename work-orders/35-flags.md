# 35 — Tell the adults when it matters

Status: queued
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

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
