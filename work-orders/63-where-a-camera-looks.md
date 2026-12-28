# 63 — Where in the room is that?

Status: done
Component: Interface
Grade: opus
Size: M
Requires: none
Gate: owner review

## Review item

The owner, 28 Dec 2026, about what hardware found that nobody had planned:

> Yes please for order 1-4. […] I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities.

## Goal

Given a place in a picture from either eye, say which direction that is from his body, and which way his head has to turn to look at it. Everything that looks at someone needs this: turning to a face, knowing whose voice came from where (order 57), and
finding screens (order 41).

## Settled

**Nobody has planned it.** `agent/README.md` says that the Mac turns a face into a direction, using the head's angles, and nothing says how. It has two halves.

**1. Each lens, measured once with a printed chart**

- **The right eye is strongly curved:** 125 degrees across and 68 up and down (maker). Taking its picture as flat would be many degrees out towards the edges. It needs the fisheye kind of lens model.
- **The left eye** is 60 degrees across, and focuses by itself, which changes its figures a little. Measure it focused at about 1.5 m, and say how far out it is near and far.
- **A tool that a person can use:** it shows the chart to print, takes 20 to 30 pictures through his own connection with his light on, says which parts of the view still need one, and gives the error. OpenCV has all the maths.
- The result goes in a private folder with his other settings. It belongs to one camera, not to every Robin.

**2. From the camera to his body.** From the 3D model, not built. Forwards, left and up, in mm:

| | Place, with his head level and facing ahead |
|---|---|
| Where the head's three movements meet | 0, 0, and 330 above the floor. The same place for all three |
| Front of the right eye's lens | 59 forwards, 24 to the right, 57 up from there |
| Front of the left eye's lens | 50 forwards, 24 to the left, 55 up |
| Both look | Straight ahead, and 10 degrees up |

- **The order of the movements matters:** his neck turns first, carrying the nod, which carries the tilt. `Pose` has the angles: up, tilted left and turned left are positive.
- That meeting place is 92 mm behind the line between his driving wheels, right above the lidar's middle.
- **The left eye's lens is up to 1.5 mm out,** because its height isn't published.
- **A direction, and not a place.** One eye can't tell how far. The eyes sit about 60 mm in front of where the head turns, so for somebody 0.5 m away that's worth a few degrees: guess the distance from the size of the face.
- **Match the picture to the moment.** His head turns at up to 80 degrees a second, so an angle from 0.1 s later is 8 degrees out. Pictures and poses both carry the Pi's clock. When his head was moving fast, say that it isn't sure.

## Your call

- How to check the real head. Recommended: he looks at the chart from several angles without the chart moving. The direction should come out the same each time, and what's left over is how far the printed parts are from the model.
- Where these numbers live. Recommended: once, beside the code that uses them, and `HARDWARE.md` points there.

## Escalate if

- The Pi would have to send something new. Ask its chat first.

## Done when

- **With pretend cameras:** pictures of the chart are made with a known lens, and the tool finds that lens again. Then random places, head angles and both eyes: within 1 degree in the middle of the picture, and 3 at its edges.
- Every sign is tested: a face to his left makes him turn left, with his head already nodded, tilted and turned.
- A picture taken while the head moved fast is said to be unsure.
- Nothing here needs a real camera. `interface/README.md` says what to do with one, in ten minutes.
- A sabotage rule for each new rule, and `pixi run check` passes.

## Do not

- Move his head. This says where, and something else decides whether.
- Put a picture of a real person or room in this repository.

## Notes

**From the interface's chat, 28 Dec 2026.**

- **One thing was asked of the Pi's side, and it's there:** `Pose.at`, when his head was so. Pictures are matched to it.
- **`Pose.trusted` is always false today,** because nothing on the Pi ever says that the head was checked. So it's said beside "sure" and not as part of it.
- **OpenCV was added to the Mac's environment,** and the assumed macOS raised to 15 for it, with the owner's yes.
- **28 Dec 2026, after the owner's review:** they asked what tells them how to move the chart. It was only text, after each picture. Now he says it out loud (`coaching.py`), and the README's steps say so.

## Outcome

**Built, with pretend cameras.** It's within the order's limits when the distance is known: 0.1 degrees at worst. With the distance guessed a fifth wrong, somebody half a metre away may be 1.8 degrees out in the middle of the picture, where the order allows 1. The figures, and the ten minutes with a real camera, are in `interface/README.md`, "Where a camera looks". Why it's done this way: `decisions.md` 47. The owner's review is still to come.

## Verdict
