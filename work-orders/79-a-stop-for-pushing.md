# 79 — He stops when he pushes on something he can't move

Status: done
Component: Safety controller
Grade: opus
Size: M
Requires: none
Gate: none

## Review item

Oversight, 29 Dec 2026, with the owner's decision on the agent's question about his tail and sides: "No new sensor is bought. Instead `core/` stops him when either motor's reported current says that he's pushing on something he can't move: his tail or side against a wall or a person, a wheel caught on a rug's edge, somebody holding him. It has to be the current, not the wheels' speed: on a smooth floor the wheels slip and keep turning."

## Goal

His tail and sides have no sensor. After this, pushing on something with any part of him stops him, on the Pico alone.

## Settled

- **The motor's answer does carry its current,** which oversight asked to have checked first. Bytes 2 and 3 are the "torque current", signed, high byte first, in every answer to a speed or a brake (the maker's page, DDSM115, "Protocol 1", read 29 Dec 2026). 32767 is 8 A. The page I read gives that scale only for commands, and hardware reads it for answers too (`HARDWARE.md`). Order 80 measures it.
- **A limit and a time in `config.hpp`,** guesses until the bench and a real floor say otherwise, loose enough for setting off, a doorway's strip and a rug's edge.
- **The simulator pushes back,** and `sabotage` breaks the rule.
- **It has a name of its own.**
- Turning stays at 1000 mrad/s. No tail switch until `HARDWARE.md` gives it a pin.

## Your call

- Whether it's one hazard or one for each side. Recommended: one, and the two currents in the status.
- Whether it can be overruled like a bump. Recommended: no need. Once he has stopped, nothing pushes, so it clears like a motor's fault, and he may go any way he's sent.

## Escalate if

- Ordinary driving needs so much current that no limit tells it from pushing.

## Done when

- Tests show him stopping with his tail, his side and one wheel against something fixed, and not stopping for setting off, turning, braking, or a strip in a doorway.
- `check`, `sabotage`, `test-all` and `emulate` pass.
- What he can't notice is written in the README.

## Do not

- Weaken or replace any other stop.
- Call it a broken part: something in his way isn't one.

## Notes

- 29 Dec 2026: hardware's figures came after the first version, whose limit was 0.5 A. It was changed to 0.4 A for 0.4 s before anything was pushed. GP19 is kept free for a tail switch, in `board.hpp`, and nothing reads it.

## Outcome

Done in simulation, 29 Dec 2026. `PUSHING`: over 0.4 A at either motor for 0.4 s, `push_amps` and `push_time` in `config.hpp`.

- **He stops** with his tail against a wall or a leg, straight or swinging, with either side, with either wheel caught, and when somebody leans on him as he stands. `test/unit/test_safety_pushing.py`.
- **He doesn't stop** for setting off, turning or changing direction, which need 0.35 A at most on carpet, nor for a strip of up to 15 mm from 80 mm/s.
- **What it can't notice** is in the README, "Known gaps" 6: on a floor as slippery as a grip of 0.2, his wheels slide first.
- The room in the simulator pushes back now, with 5 N for each mm, unless `push_back` is 0.
- The status has both currents, `motor_ma`, so the link is version 7: the Pico and the Pi have to be updated together.
- Passed before it was pushed: the slow safety tests, `emulate`, the firmware build, and the breakages of this rule.
- **Correction, 30 Dec 2026:** this said that `check` had passed too. The one before the commit ran out of its 10 minutes and let it through. `check` first passed with this in it two hours later, at 23:12 UTC, with nothing to mend. All 481 breakages were caught as well.
- **The simulator's push was wrong in two ways, mended 30 Dec 2026.** The interface found the first in its furniture trials. The stop itself hasn't changed.
  - An edge that lay slantwise across a corner of him pushed him only sideways, so he drove on into it: 36 mm deep, and now 19.
  - A thin leg never counted as deeper than its own radius, nor pushed harder. Reversing into one, he was really up to 84 mm in, and the simulator said 10. Now it's 31 at most, in 1,000 random tries at up to 100 mm/s, and what it says is true.

## Verdict
