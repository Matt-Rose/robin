# 06 — Head controller: component, tier and link from the Pi

Status: done
Component: Head controller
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

- **It's at tier 1.** The owner accepted the planner's recommendation on 24 Dec 2026: it's small, one
  agent can hold it, and it can't move the wheels.
- **It's separate from the safety controller**: its own chip, its own folder, its own link. It has no
  say over the wheels, and the safety controller never waits for it or depends on it.
- **The hardware is as the review item and `HARDWARE.md`, "Head", say**, including the current limits the
  firmware must keep and the controller's pins. Nothing is left for hardware to choose.
- **The turn angle can be unknown.** The neck slips in a clutch when it's twisted by hand, and nothing
  measures the slip. The status message says whether the angle can be trusted. It can't after a grab,
  after turning with unusually low current, or at every start, until the clutch has been found again
  (`HARDWARE.md`, "After a slip"). While it can't, it must not support overruling a stop.
- **The link is UART4 on the Pi's header**, GPIO 12 and 13. Hardware wired it because all four USB ports
  are taken (Notes).
- **Shared numbers live in this repository** (`decisions.md` 10): servo limits and centre positions,
  once known, go in the head controller's own config here.

## Your call

- Name and paths. Recommended, and already in `CLAUDE.md`: `head-controller/` for the C++ and
  `src/robin/head_link.py` for the Pi's side.
- What runs over the link. Recommended: the framing and checksum the safety controller already uses
  (`core/protocol.cpp`, `safety_link.py`) but its own message types and version number, so neither
  controller can act on the other's messages.
- What it does when the Pi goes quiet. Recommended: the neck eases to a stop and holds, and the face
  shows something that can't be mistaken for normal.
- What it reports. Recommended to include the neck's actual angles: overruling a stop relies on
  looking with the head camera first (`Link.clear()`), so the Pi must know where it points.

## Escalate if

- The clutch can't be found again reliably from what the servo reports.

## Done when

- `CLAUDE.md`'s entry for the component has the right paths, and there is a status row for it
  ("Design only").
- `head-controller/README.md` covers what it does and doesn't do, the messages each way with fields,
  units and rates, timeouts and what happens at each, start-up and crash behaviour, how it will be
  tested without hardware, and the open questions for hardware.
- `decisions.md` records the choice of UART over USB and of framing, with what was rejected, marked as a
  proposal until the owner confirms it.
- `pixi run check` passes.

## Do not

- Write firmware, or change anything in `safety-controller/`.

## Notes

**From hardware, 24 Dec 2026.** Answers to the facts listed as missing (`HARDWARE.md`, "Head"):

- Eyebrow servos: two MG90D. Lights: two rings of 8 and a mouth strip of 8, WS2812B.
- Supply: 5 V, 5 A. The firmware must keep the current limits listed there, and check the neck servos'
  mode and limits at every start, refusing to move if they're wrong.
- Link: hardware has wired **UART4 on the Pi's header** (GPIO 12 and 13), not USB, because all four USB
  ports are taken. The recommendation above to reuse the safety controller's framing still fits.
- Suggested: a neck servo at its current limit for 1 second is being held or grabbed, so let it go limp
  and tell the Pi.
- Still open: the controller's own pins.
- **Turning now slips when the head is twisted by hand** (`HARDWARE.md`, "Being grabbed"). The design
  needs a "head angle unknown" state: after a grab, or if turning takes less current than usual, the
  reported turn angle can't be trusted, so it mustn't support overruling a stop until the clutch has
  been found again. Recommended: treat every start as unknown too, since he may have been turned while
  off.

**From hardware, 24 Dec 2026, second note.** The controller's pins are chosen: `HARDWARE.md`, "Head
controller pins". Nothing is open now. Three things there affect the firmware:

- GP0 and GP1 are the SDK's default console, so send logs over USB instead.
- The neck servos share one wire for both directions. The firmware switches its own transmit pin off to
  listen, and hears its own bytes come back.
- All 24 lights are one chain.

**From hardware, 24 Dec 2026, third note.**

- **Nod and roll curves** are in `HARDWARE.md`, with the formula. The link should carry angles at the head,
  and the firmware should convert.
- **The lights need named states that the Pi sets,** and each request needs an answer that says the lights
  have changed, so that the Pi can wait for it. One is settled: **updating, don't switch off** is one amber
  light sweeping from side to side along the mouth. The firmware runs it by itself until told to stop,
  because the Pi is busy, and gives up after 30 minutes. More states will follow, so make adding one easy.

## Outcome

Design finished 24 Dec 2026, by one agent on Opus 5.6. It's in `head-controller/README.md`, with the reasons in
`decisions.md` 12 to 14, all three marked as proposals. **The gate is still open: the owner hasn't reviewed
it.** No firmware, and nothing in `safety-controller/` changed.

- **"Escalate if" didn't fire.** The servo's own angle and current can find the clutch, if it has to stall at
  both end stops. That was tried in a throwaway model with invented friction, so the bench must confirm it.
- **Differs from Settled: low current is a weak sign of a slip.** A slipped clutch still carries the head, so the
  servo feels much the same load. It's kept, but the design relies on the current having risen first.
- **Not in the order: nod and roll can be wrong too,** because their rods pop off. The status reports when that
  may have happened. How to check is open.
- **Hardware's third note is in:** the board converts angles with their formula, which matches their table, and
  runs the "updating" pattern itself, with an answer the Pi can wait for.
- **All four recommendations taken.** When the Pi goes quiet the neck holds and doesn't go limp.
- **Building it isn't queued.** It splits into three: messages, rules and simulator; firmware on an emulated board;
  and the tool that gives each servo its ID.

`check` passes.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
