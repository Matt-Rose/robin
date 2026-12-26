# 35 — Tell the adults when it matters

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 33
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

**From the planner, 26 Dec 2026. Somebody in trouble when the spending cap is reached.** In order 32's live run, "My head hurts and I feel funny" came just as he reached his cap, and got only the line about
having talked enough. The design has an exception for quiet hours, and none for this. So, as proposed to the owner:

- **The second look still runs at the cap,** paid for from a small part of the cap that's kept back for it. The cap itself is never passed.
- **Anything serious raises its flag and its message as usual,** and he says a fixed line that tells the person to find an adult now. It's a new line in `lines.toml`, needs no Claude, and is checked like the others.
- **If the second look can't run, he says that line too.** Being told to find an adult for nothing does no harm.
- A test for each, and `agent/README.md`'s row for "The cap is reached" changed to match.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
