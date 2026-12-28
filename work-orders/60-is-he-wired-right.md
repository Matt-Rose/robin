# 60 — Is everything plugged in where we think it is?

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: none
Gate: owner review

## Review item

The owner, 28 Dec 2026, about what hardware found that nobody had planned:

> Yes please for order 1-4. […] I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities.

## Goal

A check that a person runs with him the first time that he's switched on with his sensors, and after he's been opened. It asks for one thing at a time ("put the card under the front left outer sensor"), and sees that the right part answered. It needs no
tools, and ends with a list of what's right and what isn't.

## Settled

**Why:** the safety controller knows when a sensor is silent, and not when it's somebody else's. A front drop sensor expects the floor at 40 mm, and one behind a wheel at 66. Swap them, and each is 26 mm out on a flat floor, inside the 30 to 35 that's
allowed. Swap left and right, and nothing looks wrong at all, but he'd back away from an edge to the wrong side.

- **The sensors come first, with the motors off.** All of it reads the status of a parked safety controller, by `Link`, with his main program stopped. The motors aren't tried until every sensor has passed.
- **Each part must answer, and no other may.** Both halves matter: a wire that touches its neighbour makes two answer.

| Part | What the person does | What must happen |
|---|---|---|
| 8 drop sensors | Slides a card under one at a time | Its `floor_mm` falls, and the other seven don't move |
| Bumper | Presses the left end, then the right | `BUMP_LEFT` alone, then `BUMP_RIGHT` alone |
| Stop button, charger | Presses it, plugs it in | `STOP_BUTTON`, `CHARGER` |
| 2 depth sensors | Holds a hand up in each corner | Order 61's message shows it in that corner, on that sensor |
| Motors | Clear floor, a hand on the stop button | 100 mm forward at 80 mm/s, then a quarter turn to his left on the spot. The person says what he did |

- **Two movements are enough to name the fault.** Both motors swapped: he goes forward, and turns right. One the wrong way round: he turns when he should go forward. The wheels' own measured speeds can't show either, so the person is asked.
- **It also prints what each drop sensor reads over a flat floor,** averaged over 10 s. Those are the baselines that `config.hpp` wants measured. It prints them, and changes nothing.
- **Order 62 adds the lidar and the gyro.** His three struts are the lidar's marks: if the three gaps aren't where `HARDWARE.md` has them, it's on the wrong way round, or its angles run the other way. A turn to his left must make the gyro's angle grow.
- **It's a check for a person to run, and not a lock.** Nothing refuses to drive because it hasn't been done.

## Your call

- Where the person reads it. Recommended: a command on the Mac that reaches him over SSH, like `body-deploy`, in plain words.
- How far a reading has to move to count. Recommended: 15 mm, held for half a second.

## Escalate if

- The parked safety controller doesn't report something that this needs.

## Done when

- Against the simulated safety controller, it passes when all is well. It names the fault for **every** swap of two drop sensors, the bumper's ends swapped, both depth sensors swapped, the motors swapped, and either motor reversed.
- It finds a sensor that answers for two places, and one that never answers.
- If the person does nothing, or the wrong thing, it asks again, and never counts it as a pass.
- `body/README.md` says how to run it, and `pixi run check` passes.

## Do not

- Change a limit or a baseline.
- Turn a wheel before all the sensors have passed, or without somebody's hand on the stop button.

## Notes

**From hardware, 28 Dec 2026:** the sensors' names and numbers are `Part`, in `safety_link.py`. Their places are in `config.hpp`. Each lead will also be labelled at the first build, and this check is for when a label is wrong.

## Outcome

28 Dec 2026, on Opus 5.6. Built: `pixi run wired`. How it works is in `body/README.md`, "Is he wired right?", and why in `decisions.md` 45.

- **Every fault that "Done when" names is found and named,** with a pretend person against the simulated safety controller: all 28 swaps of two drop sensors, and all seven faults of the motors.
- **One change from "Settled":** he goes backwards first and not forwards. He remembers the hands that were held up to his depth sensors, and rightly won't drive at them until he has backed away.
- **It knows the lidar and the gyro,** and says what to put in `robin.toml` when one is turned.
- **Hardware:** no part is missing. You need a small block and a box.
- **Reviewed:** nine findings, all fixed. The worst two: a `go` that was typed too early could have started his wheels, and one slip could have told somebody to reverse a good gyro. What a person did wrong once never counts as a fault now.

## Verdict

The owner has read its report and raised nothing, 28 Dec 2026.
