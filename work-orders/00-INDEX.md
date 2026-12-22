# Work orders

The queue for this project's planned work. Each order is one file, `NN-slug.md`, copied from
`TEMPLATE.md`. The order's own header lines are the record of its state, so this index
carries no status. To see the queue:

    grep -H '^Status:' work-orders/[0-9]*.md

`/phase-plan` writes orders, `/run-orders` runs them in executor subagents, and
`/work-order N` runs one by hand.

## What the queue is for now

<The goal the queued orders serve, in a paragraph, and anything about their sequence that
the numbers and `Requires:` lines don't already say. The planner keeps this current.>
