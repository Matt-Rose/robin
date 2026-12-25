# 07 — Mark what the owner has confirmed in decisions 3 to 5

Status: done
Component: Safety controller
Grade: sonnet
Size: S
Requires: 02
Gate: none

## Review item

R1-16, oversight review 1, 24 Dec 2026, against f432a58:

> decisions.md 3–5: mark which points the owner has confirmed and which are still proposals.

## Goal

A reader of decisions 3 to 5 can tell a settled point from one the owner hasn't agreed to yet.

## Settled

- **Confirmed needs evidence**: a review item, a commit message or an entry that says the owner decided
  it. Everything else is a proposal, however sensible it looks. Don't infer consent from the code
  having been built.
- **The marks.** Amended 24 Dec 2026, when the owner confirmed every point in 4 and 5 through the
  hardware chat (Notes):

| Point | Mark |
|---|---|
| 3: the forward limit is 250 until braking is measured | Confirmed, R1-5, 24 Dec 2026 |
| 3: 350 doesn't fit the sensors' lead | Neither: arithmetic, on a guessed braking rate |
| 3: reading the drop sensors faster to buy room | Proposal |
| 4: eight drop sensors, not six | Confirmed, 23 Dec 2026 |
| 4: two of them behind the drive wheels | Confirmed, 24 Dec 2026 |
| 5: the depth sensors get their own I2C bus | Confirmed, 24 Dec 2026 |
| 5: the drop sensors' bus stays at the slow speed | Confirmed, 24 Dec 2026 |
| 5: the two freed multiplexer channels go to decision 4's sensors | Confirmed, 24 Dec 2026 |

## Your call

- The form. Recommended: a line under each title, "Confirmed by the owner: …" and "Still proposed: …",
  and a sentence in the file's introduction saying what they mean.

## Escalate if

- The text of an entry contradicts the table, or `config.hpp`.

## Done when

- Entries 3, 4 and 5 carry the marks above, each confirmed point naming its evidence.
- The introduction says that new entries need the same marking.
- The outcome lists the open proposals as questions the owner can answer yes or no.
- `pixi run check` passes.

## Do not

- Change what any entry decides, or mark a point confirmed without evidence.

## Notes

**From the owner, 24 Dec 2026**, in the hardware chat, asked about each point by name. All five are
confirmed:

| Point | Mark |
|---|---|
| 4: eight drop sensors, not six | Confirmed 23 Dec 2026, with the parts list |
| 4: two of them behind the drive wheels | Confirmed 24 Dec 2026 |
| 5: the depth sensors get their own I2C bus | Confirmed 24 Dec 2026 |
| 5: the drop sensors' bus stays at the slow speed | Confirmed 24 Dec 2026 |
| 5: the two freed multiplexer channels go to decision 4's sensors | Confirmed 24 Dec 2026 |

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. Entries 3 to 5 of `decisions.md` carry the marks, and the introduction explains them. Entry 19,
which is newer than this order, has them too.

One proposal is open in entries 3 to 5, and two in 19. Each can be answered yes or no:

1. **Entry 3:** once braking has been measured, may the drop sensors be read four times faster if that would allow a higher speed? It
   would save about 8 mm of stopping distance, and the readings may be noisier. Nothing changes until then.
2. **Entry 19:** after three badly timed relay releases in a row, must he be switched off and on before he'll drive again?
3. **Entry 19:** may arming take 1 to 1.5 s, so that the relay can be tested each time?

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
