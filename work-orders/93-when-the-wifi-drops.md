# 93 — When the Wi-Fi drops on a drive, he says so

Status: done
Component: Interface
Grade: opus
Size: S
Requires: 78
Gate: none

## Review item

The agent's chat, 30 Dec 2026, in `MESSAGES.md`: "the Wi-Fi where he'll live stalls, measured from the Mac: 0.6 to 2.3 s, about every 17 s." On a drive that ended the trip with `BROKEN`, so he said that something in him isn't working.

## Goal

After a gap in the Wi-Fi he says what really happened. Short gaps don't end a trip.

## Settled

- **`Why.CUT_OFF`:** his wheels couldn't be reached. It's said when the connection goes, when nothing has come from his wheels for 1.5 s, and when somebody asks him to go while there's no connection. If his legs' own program breaks, that's still `BROKEN`.
- **It ends the trip,** and he sets off again only if he's sent again. The Pi has hung up by then, closed his eyes and parked him.
- **The 1.5 s stay.** The two chats had agreed on 5 s. But after 1 s without Wi-Fi the Pi hangs up by itself, because his lights may not promise more than that, and nothing on the Mac can save the trip. A longer wait would only tell his mind later.

## Escalate if

- His lights would have to stay on for longer than the Pi knows that they're true.

## Notes

- **In the Pi's simulator:** after 0.5, 0.8 and 0.95 s of silence he drove on within 0.25 s of its end. After 1.1, 1.5 and 2.3 s he had hung up, and was parked with his eyes dark.
- **So with the Wi-Fi as it was measured hardly any trip would last,** because most of those gaps are longer than 1 s. It has to be mended at the Mac or the router. That's under "For the owner" in `MESSAGES.md`.
