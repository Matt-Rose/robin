# Work orders

The queue for this project's planned work. Each order is one file, `NN-slug.md`, copied from
`TEMPLATE.md`. The order's own header lines are the record of its state, so this index
carries no status. To see the queue:

    grep -H '^Status:' work-orders/[0-9]*.md

`/phase-plan` writes orders, `/run-orders` runs them in executor subagents, and
`/work-order N` runs one by hand.

## What the queue is for now

Empty. The only component so far, the safety controller, is at tier 1, which doesn't use
work orders. Orders start when a component at tier 2 or 3 does.
