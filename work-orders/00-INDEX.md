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

Oversight review 1: one order per item. Only 02 changes how the robot behaves, because only that item
was decided. The rest move numbers to one home, measure, propose or tidy, and leave decisions to the
owner.

The safety controller is at tier 1, so one agent works through these with `/work-order N`, not
`/run-orders` (`decisions.md` 9). A good sequence is 02, 08, 05, 01, 04, 07, 03, with 06 at any
point. Orders 01, 02, 04, 05, 08 and 09 all edit
`safety-controller/core/config.hpp`, so don't run two at once.

Orders 09 to 11 came from the hardware side on 24 Dec 2026, with notes added to 01, 04, 05, 06 and 07.
10 is small and can go at any point. 09 follows 04. 11 is a new component, the bench, also at tier 1.
12 is small, can go at any point, and is what the first hardware test of the head waits for.
