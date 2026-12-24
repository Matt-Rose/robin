# 13 — The Pi's side for stage 1a: audio, cameras and the head link

Status: done
Component: Pi's side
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

- **It's at tier 1** for stage 1a, set by the owner on 24 Dec 2026: one program with a few parts, and it can't move the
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
- Which wake word program, and how he avoids hearing himself talk.

## Escalate if

- The delay budget under "Done when" can't be met by any arrangement you can find.

## Done when

- A design in the component's own folder covers each stream with its format, rate and expected delay,
  what happens when the Mac, Wi-Fi, a camera or the head goes away, start-up, and the privacy rules
  above with how each is enforced.
- It gives a budget for the delay from someone finishing a sentence to the first sound of a reply,
  split between this side and order 14's.
- It says how each part is tested without hardware, starting with a fake Pi that order 14 can use on
  a Mac.
- **Nothing leaves before he's woken.** The wake word runs on the robot, and until it's heard no sound or picture
  leaves the Pi. The design says how that's enforced and tested.
- **Nothing leaves without its light.** No sound or picture leaves until the head controller confirms the matching
  sign, and sending stops if the confirmation does (`head-controller/README.md`, "Signs"). One check, at the
  place where sound and pictures leave.
- It covers the read-only system, the daily update check with its light, and the one command that writes a fresh
  card (Notes, "Requirements on the Pi's system").
- Any further questions for hardware are in `MESSAGES.md`. The parts are chosen (Notes).
- The building orders are queued, and `CLAUDE.md` has the component's paths and a status row. `pixi run check` passes.

## Do not

- Write the service itself, or anything to do with the wheels.

## Notes

**From hardware, 24 Dec 2026.** The parts, all chosen and none bought:

- **Microphones:** Seeed reSpeaker Flex XVF3800, Linear-4, 100099135, the version that comes set up for USB.
  **It cancels the speaker's sound itself** (maker), and reports the direction of speech, for the front half
  only. The cancelling needs to hear what is being played, so play everything through its own USB audio
  output, never another. Its processing runs at 16 kHz, and the chip's datasheet gives its delay as
  typically 50 ms: put that in the delay budget and measure it.
- **Speaker:** Visaton FRS 5 X, 8 ohm, driven by the microphone board's own amplifier.
- **Right eye:** Waveshare IMX678 8MP USB camera (B), SKU 35931. Wide, fixed focus, good in low light. The
  picture is strongly curved at the edges.
- **Left eye:** Arducam 16MP autofocus USB, B029001. 60° across. 10 frames a second at full size, 30 at
  1080p (maker).
- Both are meant to work with the standard USB camera driver. Not tried.

**Requirements on the Pi's system,** from oversight and the owner, 24 Dec 2026:

- **The off switch cuts its power at once,** with no warning to the Pi, and may do so at any moment. So the
  system is read-only in normal running, and lasting state lives on the Mac.
- **It looks for security updates every day that it's on.** It's often off, so a missed check runs at the
  next start.
- **It's writable only while an update is applied.** The head's lights show that window (order 06, third
  note). A power cut inside it is the one case that can spoil the card.
- **One command on the Mac builds and writes a fresh card,** from a script in this repository. There will
  be two cards, so the last good one is kept.
- **Leave the Pi's boot chip out of the automatic updates.** A power cut there needs more than a new card.
- **No secrets in this repository, and no API key on the Pi.** The Mac makes the API calls.

Oversight's three additions of 24 Dec 2026 are in "Done when".

**From the owner, 24 Dec 2026:** the eyes should show expression with colour, shape and movement. A sleepy look, with
only the lower half of each ring lit, is a favourite, and blinks should be animated, with the lids closing and opening.
The Pi draws both, inside the board's rules (`head-controller/README.md`, "Signs"). How to draw a look belongs
here. When to use it is his character, and stays out of this repository.

## Outcome

The design is `body/README.md`, and the building orders are 20 to 26. They wait for the owner's review, and so do the
three questions marked in the design: the words straight after his name, what the daily updates cover, and the
wake phrase. The delay budget is met, by the design's own estimates. The one figure there that was tried is how soon a light is
confirmed, in the simulator. When the owner approves, the main choices go into `decisions.md`.

An order for the bench comes when the parts are bought.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
