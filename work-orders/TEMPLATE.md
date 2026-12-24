# NN — <title>

Status: queued
Component: <name, as in CLAUDE.md>
Grade: sonnet
Size: M
Requires: none
Gate: none

<!--
Copy this file to NN-slug.md, replace every <…>, and delete this comment.
Header lines stay one per line, exactly in this form, because the planner greps them:
  Status    queued | done | stopped | failed. The executor sets it when it finishes.
  Component which component this belongs to. An order belongs to one.
  Grade     the model the executor runs at: haiku | sonnet | opus.
  Size      S | M | L, by how much the executor will have to write. Split anything bigger.
  Requires  orders that must be done, with an accepted verdict, first (by number), or none.
            Only real dependencies.
  Gate      what this order's dependents must also wait for, if anything, e.g. "owner
            review". It holds back its own dependents only.
-->

## Review item

<The item this order came from: its number (R1-4), the review and its date, and its words, quoted.
For a request that didn't come from a review, quote the request.>

## Goal

<What this order delivers, and which part of the plan it serves. One paragraph.>

## Settled

<Decisions already made, each with its reason or a pointer to it (a decisions.md entry, a
review, a result). Not to be reopened.>

## Your call

<Choices left to the executor, each with the planner's recommendation.>

## Escalate if

<Concrete triggers: "if X turns out to be Y, stop and report". More than about two means
this order is under-planned.>

## Done when

<Criteria a cold reader can check: commands that pass, files that exist, numbers recorded and
where. For an order that measures something, how the result will be judged, fixed now.>

## Do not

<What's out of scope, and what must not change.>

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
