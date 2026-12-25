# 21 — The face and the neck, on the Pi's side

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: 20
Gate: none

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

Turns a look into 24 lights and two eyebrows, 25 times a second, and handles the neck being grabbed or failing.

## Settled

- `body/README.md`, "The face" and "The neck". `head-controller/README.md`, "Signs", for what the board allows.
- The owner's wishes: expression by colour, shape and movement. A sleepy look with only the lower half of each
  ring lit. Blinks animated, with lids closing and opening.
- Example looks here are bland ones. Which look he uses, and when, stays out of this repository.

## Your call

- How a lid's edge falls between two lights. Recommended: by height, fading the light that it crosses.
- The colours. All are guesses, to be chosen by eye on real lights.

## Escalate if

- A look that the design promises can't be shown within the board's rules.

## Done when

- `face.py` and `neck.py` exist, without I/O.
- **Every look in the examples, and random ones,** reach the simulated lights as drawn, or the test says which rule of
  the board's changed it. No blink is cut short by the board.
- After random grabs in the simulator, he never pushes back towards the old target.
- The Pi never draws the board's own face, or one of its own trouble faces, for anything else.
- `body/sabotage.py` covers the new rules.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Change the head controller. Put his character in.

## Notes

## Outcome

Built, in simulation. `body/README.md`, "The face" and "The neck", says what he does, and `decisions.md` 20 why.

- **Looks:** every example, and random ones, reach the simulated lights exactly as drawn. The one rule of the board's that changes
  any is its limit on the light in all. `test/unit/test_body_face.py`.
- **Grabs:** `test/unit/test_body_neck.py`. **Both in the whole program:** `test_body_shows.py`, and the random runs, which now send
  random looks and moves as well.
- **His blinks showed two gaps in the simulated world,** both closed. The listener took a blink for a closed eye. And a stalled network
  only held up what the Pi sent, so a silent Mac went unnoticed.

**Code review found eight more,** all fixed, each with a test. The worst: the real Mac end had never been told about the head's new message,
so it would have hung up on every body, and only the simulator's own Mac hid that. A test now offers every message to both real ends.
And the first version of the judge that allows for blinks also forgave a light that had failed (`LESSONS.md`).

**Not covered:** the loudness of his voice, which comes with order 23. Whether the looks please, which needs real lights.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
