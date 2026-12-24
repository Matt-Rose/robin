# 15 — A guard against private strings, and a secret scanner

Status: queued
Component: Safety controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

Oversight, 24 Dec 2026, checked at fa9929e: this repository is public and nothing guards it against private
strings. The owner's decision: bring over the guard from the owner's other project.

## Goal

Stop anything private from being pushed here, whoever is pushing: this repository's own sessions, and
the hardware and oversight chats working from a fresh clone.

## Settled

- **Bring over what already works.** The owner's other project has `hygiene/repo_guard.py`, wired through
  pre-commit, and gitleaks for secrets. Copy it, don't share it. If you can't reach that project from
  here, ask the owner for the file.
- **The list of private terms is never in this repository.** The guard is given its path.
- **It must also run as a plain script, with no install step,** taking the path of the terms file, so that
  a chat with nothing but a clone and Python can run it before pushing.
- **It needs a strict mode, in which a missing or empty terms file is a failure,** not a warning. The chats
  use that mode.
- **It never prints the term it found,** only the file and line, because its output can end up in a public
  log.

## Your call

- Whether it checks commit messages too. Recommended: yes, they're as public as the files.
- What a run without strict mode does with no terms file. Recommended: warn, so that a stranger's clone
  still works.

## Escalate if

- The guard finds something in what has already been pushed. Tell the owner, privately. Don't fix it with a
  commit that points at it.

## Done when

- Tests with invented terms show it catching one in a file, in a file's name and in a commit message, and
  failing in strict mode when the terms file is missing or empty.
- `CLAUDE.md` has the one-line command for the chats.
- `pixi run check` passes, and the pre-commit hook runs both the guard and gitleaks.

## Do not

- Put a real private term in a test, an example, a commit message or this file.
- Rewrite pushed history.

## Notes

**From hardware, 24 Dec 2026.** The component is a stand-in, as in order 08: this is for the whole
repository, which has no component of its own.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
