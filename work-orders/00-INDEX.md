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

- **1a:** the Pi's side, 20 to 26, once the owner has approved order 13's design (`body/README.md`), and 14 (the agent
  loop). For the Pi's side, 20, 21, 22 come first, because they give 14 a body to talk to. 25 can be done at any point.
- **1b:** the safety controller, from oversight review 1 and the hardware side. A good sequence is 08, 05,
  01, 04, 09, 07, 03, with 10 at any point. Orders 01, 04, 05, 08 and 09 all edit
  `safety-controller/core/config.hpp`, so don't run two at once.
- **Either:** 11, the bench tool.

08 is small and keeps private things out of a public repository, so it needn't wait for 1b.

The agent (14) is at tier 2, so its orders go through `/run-orders`. Every other component is at tier 1,
where one agent works through the orders with `/work-order N` (`decisions.md` 9).
