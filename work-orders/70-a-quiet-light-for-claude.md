# 70 — Nobody asking isn't a fault

Status: done
Component: Safety controller
Grade: opus
Size: S
Requires: none
Gate: none

## Review item

The owner, 28 Dec 2026, about oversight's note that nothing supplies status lights 6 to 8:

> Shall we just fix it before the review?

## Goal

When nobody has talked to him for a while, Claude's light on his back is dark. Today it blinks red all day, on a Robin with nothing wrong.

## Settled

- **What's already done:** order 59 feeds all three lights from the Pi. Wi-Fi's and the Mac's are finished. Claude's waits for the Mac to say how he is, which is in order 40.
- **What's wrong:** Claude's health comes only from real calls, and it's forgotten after 15 minutes. Then `lights.cpp` shows "no news", which blinks red. A Robin asleep in a quiet room makes no calls, so that's most of the day. A light that's usually red is one that people stop believing.
  `wire.py` already says that it "goes dark".
- **The rule:** if the Pi is heard, the Mac is reported fine and there's no news of Claude, his light is off, as the motors' is when he's parked. In every other case it stays as it is: no news blinks red.
- **Not a call to Claude every ten minutes just to keep it green.** It would cost money and send something for nothing.
- **Accepted:** if the Mac's program forgot to report him, that would look like quiet. Order 68 tries it: after a conversation the light has to be green.
- Wi-Fi's and the Mac's lights keep blinking red without news, because something is always there to report those.

## Your call

- Nothing.

## Escalate if

- The change needs more than the drawing of the lights.

## Done when

- Tests: no news of Claude with the Mac fine is dark. With the Mac in trouble, down or unknown, or the Pi silent, it blinks red. Said fine, in trouble or down, it's green, amber or red as now.
- The table in `safety-controller/README.md` says it.
- `check`, `sabotage`, `test-all` and `emulate` pass.

## Do not

- Change what stops him, or any other light.

## Notes

**From hardware, 28 Dec 2026:** the strip hangs on the Pico, so in stage 1a, without the safety board, these lights are dark altogether.

## Outcome

Done, 28 Dec 2026, in simulation only. One line in `lights.cpp`, the table in `safety-controller/README.md`, and four deliberate breakages.
`check`, `sabotage`, `test-all` and `emulate` pass. Claude's light is dark only while the Pi is heard, the Mac is reported fine and there's no news of Claude.

## Verdict
