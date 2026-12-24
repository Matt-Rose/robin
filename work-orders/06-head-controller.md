# 06 — Head controller: component, tier and link from the Pi

Status: queued
Component: Head controller (not in CLAUDE.md until the owner picks its tier)
Grade: opus
Size: M
Requires: none
Gate: owner review

## Review item

R1-15, oversight review 1, 24 Dec 2026, against f432a58:

> A head controller (an RP2350 in the head: three XL330 neck servos, two eyebrow servos, eye rings,
> mouth LEDs) needs a component, a tier and a link from the Pi. Nothing is in the repo yet.

## Goal

Give the head controller a place in the repository: its entry in `CLAUDE.md`, and a design for the
link from the Pi that firmware can later be built against. Design only, no firmware.

## Settled

- **The owner sets the tier** (`STANDING.md`, "Tiers, one per component"). The planner recommends
  tier 1: it's small, one agent can hold it, and it can't move the wheels.
- **It's separate from the safety controller**: its own chip, its own folder, its own link. It has no
  say over the wheels, and the safety controller never waits for it or depends on it.
- **The hardware is as the review item says.** The eyebrow servos' type, the number of LEDs, the pins and
  the power supply aren't given, so list them as questions for hardware. Don't choose them.
- **Shared numbers live in this repository** (`decisions.md` 10): servo limits and centre positions,
  once known, go in the head controller's own config here.

## Your call

- Name and paths. Recommended: `head-controller/` for the C++ and `src/robin/head_link.py` for the
  Pi's side.
- The link. Recommended: USB serial, with the framing and checksum the safety controller already uses
  (`core/protocol.cpp`, `safety_link.py`) but its own message types and version number, so neither
  controller can act on the other's messages.
- What it does when the Pi goes quiet. Recommended: the neck eases to a stop and holds, and the face
  shows something that can't be mistaken for normal.
- What it reports. Recommended to include the neck's actual angles: overruling a stop relies on
  looking with the head camera first (`Link.clear()`), so the Pi must know where it points.

## Escalate if

- `CLAUDE.md` doesn't yet give the head controller a tier from the owner. **Stop: this order can't
  start until then.**

## Done when

- `CLAUDE.md` lists the component with the owner's tier and its paths, no longer lists it under
  "Expected next", and has a status row for it ("Design only").
- `head-controller/README.md` covers what it does and doesn't do, the messages each way with fields,
  units and rates, timeouts and what happens at each, start-up and crash behaviour, how it will be
  tested without hardware, and the open questions for hardware.
- `decisions.md` records the link choice with what was rejected, marked as a proposal until the owner
  confirms it.
- `pixi run check` passes.

## Do not

- Write firmware, or change anything in `safety-controller/`.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
