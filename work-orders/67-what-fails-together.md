# 67 — Parts that fail together, and a sensor bus that sticks

Status: done
Component: Safety controller
Grade: opus
Size: M
Requires: none
Gate: none

## Review item

Hardware, 28 Dec 2026, for oversight's test of all of him:

> **`5v-dips` takes the head, all ten sensors, the battery sensor and the relay's driver together,** while the Pico stays on by USB: can your two simulators do that at the same moment, and does he come back from it? And `drop-sensors-gone` takes all eight and
> the battery sensor. A question too, not urgent: the nine clocks that free a stuck sensor bus run only when the program starts. If one ever sticks later, only switching him off and on clears it. Is that what you want?

## Goal

The faults that several parts share can be asked for by name, he's shown to come back from them, and a sensor bus that sticks is freed without a person.

## Settled

- **The names are `HARDWARE.md`'s,** "What can fail, and what fails together": `5v-dips`, `5v-gone`, `drop-sensors-gone`, and both depth sensors at once.
- **In a dip, the relay's driver loses its power,** so the relay may open by itself, with less time to brake first. How long it holds is still being measured, so try the whole range that `config.hpp` allows for.
- **Afterwards the sensors have forgotten their settings,** and the depth sensors take about 2 s each to start. The simulator has to take as long.
- **One cause should read as one fault.** The safety controller names each silent part, and the Pi draws the conclusion. If the Pi lacks something for that, add it here.
- **A stuck bus is freed by the nine clocks, tried again** when every sensor on that bus has gone silent. Only while he's stopped.

## Your call

- How long to wait before freeing a bus, and how often to try.

## Escalate if

- After a dip, he goes further past an edge than the margins allow.

## Done when

- In simulation, each of those faults is one knob, on both simulators at the same moment. From a dip of 0.1 to 1 s, at rest and at full speed, he stops, says why, and can be cleared and driven again with nobody switching him off.
- The emulator, or a test of its own, shows that a bus held low is freed later than at the start.
- Each new rule has a test that fails without it. `check`, `sabotage`, `test-all` and `emulate` pass.

## Do not

- Let anything start him again without an acknowledgement.

## Notes

## Outcome

Done, 28 Dec 2026, in simulation only. `safety-controller/README.md`, "When the sensors' supply or bus fails", and `decisions.md` 48.

- **Each fault is one name,** `begin(name, robot, head)` and `end(...)` in `test/shared_faults.py`: `5v-dips`, `5v-gone`, `drop-sensors-gone` and `depth-sensors-gone`.
- **From a dip of 0.1 to 1 s, at rest and at both top speeds,** he stops, doesn't blame the relay, and can be cleared about 7 s later. It never starts him again.
- **At an edge:** 24 mm short of it at worst, for the relay's whole designed range. Outside that, at 0.15 s, a wheel goes 31 mm over. That's below what an ordinary stop would already report as a fault.
- **The nine clocks:** they now come again, once a second, while a bus is silent and the motors are off. At the start they came after the multiplexer's reset, and couldn't have reached a sensor behind it.
- **Found on the way, and mended:** the two depth sensors could have restarted each other for ever, a drop sensor could have forgotten its settings without anyone noticing, and the battery's could have stopped averaging.
- **The review found two more, both new, and both mended:** one dead depth sensor kept all the others from coming back after a dip, and a dip of 80 to 230 ms could still be blamed on the relay.
- **Not changed:** the Pi trusts the head's last answer for 0.3 s, so sound leaves for that long after his lights lose their power.

## Verdict
