# 13 — The Pi's side for stage 1a: audio, cameras and the head link

Status: queued
Component: Pi's side (not in CLAUDE.md until the owner sets its tier)
Grade: opus
Size: M
Requires: 06
Gate: owner review

## Review item

Oversight, in `MESSAGES.md`, 24 Dec 2026:

> Stage 1a is the character: he sees, hears, talks and moves his head, and doesn't drive. Stage 1b is
> mobility. [...] Wanted: an order and a recommended tier for the Pi's side (audio, cameras, the head
> link) and for the agent loop with its tool layer, and a list of what you need from the private
> repository.

## Goal

A design for the program on the body's Pi that lets the agent hear, speak, see and move the head,
followed by the orders that build it. Design only.

## Settled

- **The planner recommends tier 1** for stage 1a: one program with a few parts, and it can't move the
  wheels. Driving and mapping would be a good moment to look at the tier again.
- **The Pi streams and the Mac thinks** (`CLAUDE.md`, "What this project does"). The agent loop is order
  14. This one owns the connection between Pi and Mac, and what crosses it.
- **It doesn't drive.** The safety controller may be absent in stage 1a, and nothing here asks it to move.
- **The head link's messages come from order 06.** The wiring is in `HARDWARE.md`, "Pi 5 header" and
  "Head": UART4 for the head, the microphones and speaker on USB 2, a camera on each USB 3 port.
- **Sound and pictures of people at home are private.** Nothing is stored on the Pi or sent beyond the
  Mac by default, only the Mac can connect, and nothing recorded at home goes in this repository, test
  data included.

## Your call

- ROS 2 or a plain Python service. Recommended: weigh both, leaning to plain Python for 1a, since ROS 2
  earns its place with mapping and navigation. Say what switching later would cost.
- The transport between Pi and Mac, and how each knows the other.
- Where speech is detected, and how he avoids hearing himself talk.

## Escalate if

- `CLAUDE.md` doesn't yet give the Pi's side a tier from the owner. **Stop: this can't start until then.**

## Done when

- A design in the component's own folder covers each stream with its format, rate and expected delay,
  what happens when the Mac, Wi-Fi, a camera or the head goes away, start-up, and the privacy rules
  above with how each is enforced.
- It gives a budget for the delay from someone finishing a sentence to the first sound of a reply,
  split between this side and order 14's.
- It says how each part is tested without hardware, starting with a fake Pi that order 14 can use on
  a Mac.
- Questions for hardware are in `MESSAGES.md`, including which microphones, speaker and cameras.
- The building orders are queued, and `CLAUDE.md` has a status row. `pixi run check` passes.

## Do not

- Write the service itself, or anything to do with the wheels.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
