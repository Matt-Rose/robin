---
description: Run queued work orders one at a time in fresh executor subagents, checking each result before the next
argument-hint: "[an order number, or 'all' to run until the queue is done; default: the next one]"
---

RUN THE QUEUE.

Which: $ARGUMENTS (with nothing given, run the next runnable order only)

You are the planner. Each order runs in a fresh `executor` subagent; you check what comes back
and write the verdict. Starting those executors is what the component's tier is for: 2 or 3, never 1 (see
`STANDING.md`, "Multi-agent work costs real money"). Start nothing else.

**For each order, in turn:**

1. **Pick** the lowest-numbered queued order whose `Requires:` are all done with an accepted
   verdict (`grep -H '^Status:' work-orders/[0-9]*.md`). If a required order has a `Gate:`,
   that gate must be met too (an owner review that has happened, say). Until it is, leave its
   dependents queued and carry on with orders that don't depend on it. If none can run, say
   why and stop.
2. **Preflight:** the tree is clean, everything is pushed, and `pixi run check` is green. The
   executor starts from what's committed, nothing else.
3. **Start one executor** with the Agent tool: `subagent_type: executor`, with `model:` set to
   the order's Grade. The prompt names the order file and anything the order can't know,
   such as what else is running and which directories to leave alone. Don't restate the
   order: the file is the contract, and a prompt that adds to it is an amendment nobody
   recorded. Run one executor at a time.
4. **While it runs**, send any correction or extension to that executor with SendMessage,
   and make sure the amendment ends up in the order's Notes. Don't start a second executor to
   fix the first one's work. A message to an executor that has already reported wakes it with
   its context intact. Its reply doesn't come back as the SendMessage result: it arrives
   later, as a notification, so wait for that before deciding nothing came back.
5. **When it reports:**
   - `STOPPED` with a question: if it's about execution, answer it with SendMessage to the
     same executor, which still has its context, and let it carry on. If it's about goals or
     scope, it belongs to the owner: stop and ask them.
   - `STOPPED` because a job it launched is still running: the order isn't finished, and
     nothing that needs the job's output starts yet. Wait for the job yourself, with the
     `Monitor` tool on the status file the report names or one blocking wait with a timeout,
     not a poll loop. When it has finished, tell the same executor with SendMessage, and it
     carries on from there.
   - `DONE`: verify before you believe it. Read the diff. Recompute the numbers that matter
     from the raw outputs, not from the report. Run `/code-review` on its commits at the
     default level. Send fixes back to the same executor while it has the context, or write
     a follow-up order.
   - `FAILED`: find out why from the report and the repository before deciding whether to fix
     the order and run it again, or to re-plan.
6. **Write the verdict** in the order's Verdict section: accepted or not, why, and what you
   checked. Then update what you own: `decisions.md`, `CLAUDE.md`'s status, the plan. Commit
   and push.

**Stop** when what was asked is done, at any question about goals or scope, when something you
verified contradicts a standing claim, or when the queue is empty. When a phase's queue
empties, review it before planning the next phase, and save and apply the report as
`STANDING.md` says. At tier 3, that means writing the brief's Phase-end report and running
`/phase-close`; otherwise, `/review-ceremony` scoped to the phase.

**Report to the owner** in plain language: what got done, what you checked and how, anything
that changed a standing claim or decision, what's next, and anything waiting on them. Name
things by what they are, not only by order number.
