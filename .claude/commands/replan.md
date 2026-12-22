---
description: Reconcile the plan with reality - a goals-first re-planning ceremony
argument-hint: "[optional trigger, e.g. 'after phase 2' or 'goals changed']"
context: fork
agent: reviewer
background: false
---

RE-PLAN. (The forward-looking sibling of `/review-ceremony`: that one attacks what you believe;
this one attacks what you intend to do next.)

Trigger/context if given: $ARGUMENTS

You are re-planning against the project's actual goals, not defending the existing plan. The
plan is the hypothesis under test.

If this ceremony specifies a model, state the model you're actually running on — read
from the environment, never inferred — before proceeding.

**Orient first** (you're running without the conversation that asked for this, so the files
are all you have): the plan/roadmap doc and its goals section (the goals are the fixed point;
everything else is negotiable), `decisions.md`, `CLAUDE.md`'s implementation status and its
"Components and tiers" section, and the reports in `reviews/`: the newest re-plan (everything since its
commit is new to this one) and the newest review ceremony. A finding that invalidates a plan
item's premise outranks the plan as written.

**The ceremony:**

1. Restate the goals in plain terms. If anything suggests the goals themselves have drifted,
   say so and stop for confirmation before planning against drifted goals.
2. For each planned item: what does it deliver against the goals, concretely? Has anything
   landed since the last re-plan that changes its value, order, or scope?
3. Look for missing work the goals need that nothing currently covers, and for zombie work
   that survives on momentum or sunk cost rather than remaining value.
4. Propose the amendment: concrete plan edits, queue changes (add / re-gate / retire), and the
   next checkpoint.
5. Check the tiers. For each component in scope, does its declared tier (`STANDING.md`,
   "Tiers, one per component") still fit the work? Say **keep**, or recommend a change with the evidence. Work that no longer
   fits one session without losing the thread, or orders that keep needing a plan above them,
   point up. Machinery that sits unused, or orders too small to be worth handing off, point
   down.

**Output:** start with these lines, filled in, because the report is saved as the record:

    Re-plan: <trigger, or "periodic">
    Date: <YYYY-MM-DD>    At commit: <short hash of HEAD>    Model: <the model you're running on>

Then the goals restatement, a per-item verdict (keep / reshape / defer / kill) with a
one-line reason each, missing/zombie findings, the proposed amendment as a concrete diff, and
a tier verdict per component. Apply nothing until the plan's owner confirms. This ceremony drafts; it
doesn't rewrite the plan, and only the owner changes a tier.

Do not review code correctness here (that's `/review-ceremony`'s job). Do not implement
anything.
