# CLAUDE.md — orientation for AI assistants

<!--
  Fill the <…> placeholders. Companion files:
    - STANDING.md : operational rules, auto-loaded here via @STANDING.md
    - DESIGN.md   : design/methodology, read before planning (NOT auto-loaded)
    - LESSONS.md  : this project's own hard-won lessons, read with DESIGN.md
    - .claude/    : slash commands, the reviewer/adjudicator subagents, and
                    settings.json (permission allowlist + a ruff-on-edit hook)
  This file is the ONLY project-specific, always-loaded doc. Keep it current as part
  of "done" — record status AND reasoning, not just what changed.
-->

## Working agreements

@STANDING.md

Before planning new work or designing experiments, read `DESIGN.md` and `LESSONS.md`. Record
non-obvious choices, debates, rejected approaches, and knowingly-accepted limitations in
`decisions.md` (the *why*, separate from the status below).

Project tier: 2

(What the tier means is in `STANDING.md`, "Project tiers". Only the owner changes it.)

## What this project does

<One or two sentences. If there's a `plan.md`, point to it for architecture/rationale.>

## Critical constraints

<Anything an agent must NOT do, and the consequence/why. Delete this section if none.>

## Running it

```bash
<how to install and run it; pixi run check is the one-shot lint+typecheck+test gate>
```

## Implementation status

<!-- The live picture: what's done, what's in flight, what to watch out for. -->

| Component | Status | Notes |
|-----------|--------|-------|
| <…>       | <…>    | <…>   |

## Layout & conventions

<Key directories, data/file formats, and house style — only the non-obvious bits an agent
couldn't infer from the code.>
