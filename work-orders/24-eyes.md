# 24 — The cameras

Status: queued
Component: Pi's side
Grade: opus
Size: S
Requires: 20
Gate: none

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

Video and stills from the two USB cameras, passed on as the cameras make them.

## Settled

- `body/README.md`, "What crosses". A camera is open only while its eye is.
- `give_up()` closes a still's camera at once, even halfway through focusing (`Cameras` in `src/robin/body/main.py`).
- A picture may leave only if it was taken after its light was confirmed. The camera's own time stamp decides.

## Your call

- How often to ask the gate. It lets out 32 KB of pictures at a time and the loop asks every 10 ms, so 26 Mbit/s at most, which
  is about what video is guessed to need. Recommended: ask more often while a picture waits.
- How to reach the cameras. Recommended: `linuxpy`, straight to Linux's own camera interface, with nothing decoded.
- How many pictures to throw away while the camera settles, for a still. A guess until there is one.

## Escalate if

- None expected.

## Done when

- `eyes.py` exists, with a pretend camera that can be slow, stall, send broken pictures and be unplugged.
- Tests: only the newest picture is sent, a slow link never delays one, and a still's light stays until it has gone.
- A list of what to check on each real camera is in `body/README.md`: formats, sizes, speeds, time to a still, focus.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Look for faces, or straighten the curved picture. Those are the Mac's.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
