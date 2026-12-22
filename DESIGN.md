# Design considerations (read before planning new work or experiments)

**Not loaded every turn — pull this in at planning/design time.** `STANDING.md` holds the
operational rules for every change; this file is how to *think* when deciding what to build and
how you'll know it worked. Domain-agnostic — applies to ML, home automation, network plumbing,
anything. The *why* is attached to each point on purpose, because "record the reasoning, not
just the rule" is itself one of the lessons.

---

## 1. Decide how the project will prove it's correct — *first*

**The headline lesson.** Before building, figure out how the project will *prove to you (or at
least persuade you) that it is correct.* Treat this as a first-order design task, done up front
— a high-level TDD, or more honestly, **honest experimental design.** Skip it and you build
something that looks plausible and silently lies.

What "proof" means is domain-specific — that's exactly why it needs thought:

- **Statistical / ML:** independent **oracles** (a reference implementation to validate
  against) and **baselines** plus held-out discriminators that try to tell good from bad.
- **Network plumbing:** a traffic generator with known-answer captures; an assertion that a
  deliberately-misconfigured node *fails* to connect.
- **Home automation:** a simulated sensor feed with scripted events, asserting the right scene
  fires — *and the wrong ones don't.*

The form changes; the discipline doesn't: **name your evidence before you write the code.**

## 2. Calibrate your instruments before you trust their readings

A measurement you can't trust is worse than none — it gives false confidence.

- **Negative controls.** For every check meant to catch a problem, build a deliberately-broken
  case it *must* flag. A test/metric/monitor that has never failed and *can't* fail is
  measuring nothing.
- **Known-good floors.** Measure "as good as it could possibly be" (e.g. compare real data to
  *more* real data) so you know the irreducible noise floor and don't chase ghosts below it.
- **Measure a metric's own noise before letting it decide anything** — and *retire* the noisy
  ones as decision variables, however intuitively meaningful. A statistic that swings wildly
  across seeds is unfit for selection.
- **Baseline before sophistication.** Build the simplest thing that could work before the
  clever version. It bounds what's achievable, shows whether the clever thing actually helps,
  and often localises *where* its value lives.
- **Validate any reimplementation against an independent oracle** — term-for-term, or against
  a closed-form case — before relying on it. Don't trust your own code just because it ran.
- **Show an instrument can move where it will be read.** A check that would give the same
  reading whatever the truth is measures nothing. Before relying on one, show that it moves
  across the range of inputs it will actually see, not just at an extreme you built for the
  purpose. Two cheap ways: an *identity* check (two identical inputs must read as no
  difference) and a *perturbation* check (a known change of known size must be found, at about
  that size).
- **A check that gates a decision starts out report-only.** Until it has been scored against
  past cases whose right answer you already know, let it report but not block or choose. An
  untested gate is a guess with authority.
- **Split an aggregate by condition before reading it.** A total over mixed conditions can
  show an effect that lives in only one of them, or hide two that pull in opposite directions.
  Break it down by the conditions you already know differ before believing what it says.

## 3. Make comparisons trustworthy

- **Reproducibility is a prerequisite for comparison, not a nicety.** If randomness swamps the
  signal you can't tell whether a change helped. Make stochastic behaviour a pure function of
  an explicit seed — and hunt down the sneaky RNG holes that quietly break that promise.
- **Don't let what you optimise be your evidence.** The moment a metric becomes a training or
  selection target it stops being an independent judge. Keep a firewall between what you tune
  against and the held-out things you judge by.
- **"Only one thing differs" must be true by construction**, not by assertion: the same code
  path, data and seed, with one switch flipped. Two arms built separately differ in ways
  nobody listed.
- **Carry the trivial explanation as an arm.** For any effect you're claiming, name the boring
  explanation (noise, a bug, a leak, an artefact of the setup) and run the case that would
  show it if it were true. Let it compete; don't argue it away afterwards.
- **Fix decision rules before the run, and make them mechanical.** If a result will decide
  something, write the rule down first, in terms that apply mechanically to the record you'll
  actually have, so no judgment is left for after you've seen the numbers. Then don't edit
  it: put a line containing `FROZEN:` and the reason near the top of the file, and the edit
  tools will refuse to change it. Describe each outcome by what it would mean, not by the one
  form you picture it taking, and include an explicit "none of these" outcome, so a result
  nobody anticipated has somewhere to land. For a protocol with several stages, fix every
  stage before the first one runs, and run the cheapest stage that could settle the question
  first.

## 4. Localise, don't guess

When something's wrong, *find out where* by systematic ablation/bisection — knock out one
component, or scramble one property, at a time until the residual is pinned to a named cause.
Guess-and-patch wastes runs and teaches nothing; a clean ablation tells you the exact shape of
what remains — and sometimes that it isn't worth fixing.

**To ask whether something is used, scramble it rather than remove it.** Taking away an input
a system was built or tuned around pushes it somewhere it never normally goes, so a change
shows it is sensitive to the input, not that it relies on what the input says. Substitute
something realistic that carries no information: the same input shuffled across cases, or
held at a typical value.

## 5. Capture knowledge as you go

- **Keep a decision log** separate from the status docs — the *why* behind non-obvious choices,
  the debates, and the **knowingly-accepted limitations.** It stops settled questions being
  re-litigated and stops a future agent from "fixing" a deliberate trade-off. Keep each entry
  true *now*: when a decision changes, rewrite its entry and say what overturned the old view,
  rather than appending a contradiction that a reader of the old entry will never see.
- **Lessons specific to this project go in `LESSONS.md`**: the worked examples behind these
  principles, and the traps too particular to generalise. This file stays general.
- **Negative results are results.** Record what you *tried and abandoned* and why ("tried X,
  inert because Y, reverted"). A written-down failed experiment is an asset; a forgotten one
  gets re-run. Some of a mature project's most valuable lines are the dead ends it has already
  eliminated.
- **Know which claims are derived and which are measured.** A derived claim follows from the
  code or the arithmetic; a measured one rests on a result, so cite it. Take most care over
  claims that *rule an option out*: nothing revisits a closed branch, so a wrong elimination
  is permanent.
- **When you fix a method, list every number it produced** and re-check or retract each one
  where it lives, pointing to the fix. Smoke runs and sanity checks are never evidence; don't
  cite their numbers.
- **A measured number lives in exactly one place** — its result doc or log — and everything
  else references it qualitatively rather than re-transcribing the digits. Hand-copying the
  same number into several docs is how they quietly drift out of sync; when the measurement
  changes, only one place needs correcting, and everything that cites it is trivially still
  right.

## 6. Know when to stop

Diminishing returns are real and worth naming. Declare a line *closed* when every named target
is met and only marginal/un-named residual remains, rather than tuning forever. And surface
genuinely large or hard-to-reverse changes as **human decision points** — pause and ask before
a radical swing, instead of autonomously churning. Knowing the difference between "keep
grinding" and "this is good; the next move is a different *kind* of move" is part of the craft.

For a multi-session project, a periodic adversarial review and an occasional goals-first
re-plan operationalise this section directly: a bounded audit that ends in an explicit verdict
(so it can't just run forever), and a replanning pass that treats the plan itself as the
hypothesis under test. If `.claude/commands/` has `review-ceremony`/`replan`/`work-order`
templates, that's what they're for. The review and re-plan run in a separate, read-only
`reviewer` subagent that can't see the conversation, so the review is independent rather
than the author grading their own work. That is a different job from `/code-review`, which
checks a diff for bugs and rule violations. Neither replaces the other: a change can be
bug-free and still rest on a false assumption.

---

### The one-paragraph version

Before building, decide how the project will *prove itself correct* and name that evidence —
honest experimental design as step one. Calibrate every instrument with negative controls,
known-good floors, baselines, and a noise estimate, and show it can move, before trusting it.
Make runs reproducible, build comparisons that differ in one thing by construction, give the
boring explanation a fair chance, fix the decision rule before the run, and keep what you
optimise separate from what you judge by. Localise problems by ablation, not
guesswork. Write down the *why* and the dead ends. And know when to stop.
