# 20 — The gate, the connection, and when he's awake

Status: done
Component: Pi's side
Grade: opus
Size: L
Requires: 13
Gate: none

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

The part that everything else goes through: the messages, both ends of the connection, the rules for waking and
sleeping, and the one way out. With it, a scripted fake body, so that all of it is tested against the head
controller's real code.

## Settled

- `body/README.md`: "When he listens", "The gate", "What crosses", "When something goes away" and "Privacy".
- `head_link.py`, `test/head_sim.py` and `head-controller/` belong to the controllers chat. Ask it for changes.
- What a listener on the wire received is judged against what the simulated lights showed, not against
  `confirmed()`.

## Your call

- How to keep unsent bytes from lingering. Recommended: write only when nothing is waiting, a small send buffer, and
  a reset that discards it if the light goes first.
- How to run two TLS connections inside a test that keeps its own time. Recommended: the rules on a made-up clock,
  thousands of times, and a few runs over real TLS.

## Escalate if

- A piece can still leave after its light has gone, in some case that the design allows.

## Done when

- `wire.py`, `mac.py`, `gate.py`, `attention.py` and `test/body_sim.py` exist, with unit tests.
- **Random runs** of messages, faults, delays and restarts, from seeds: no piece leaves while he's asleep, without its
  light, or from before his name. Several hundred in `check`, 3,000 in `test-all`.
- Every row of "Privacy" that names the gate, the way out or certificates has its test.
- `body/sabotage.py` breaks each rule, and a unit test notices each. `pixi run body-sabotage` runs it.
- Each row of "When something goes away" that needs no real device is a test.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Open a real microphone, speaker or camera. Draw faces.

## Notes

## Outcome

Built, in simulation and over real TLS on a Mac. `body/README.md` says what is and isn't built. The random runs are
`test/unit/test_body_random.py`, and ten times as many in `test/integration/test_body_random_many.py`. What they found:

- An old answer could confirm a dark light after a restart. Fixed in `head_link.py` by the controllers chat (`LESSONS.md`).
- The deadman was too slow by 0.1 s. Its limit is now worked out from the head's (`body/README.md`, "The gate").

**Code review found nine more,** all fixed, each with a test: among them that the deadman could trip over the very send it was meant to
cut, that saying his name while he was awake sent some sound twice, and that `test-all` had stopped running altogether because
two test files had the same name.

**Escalated:** a piece can still leave after its light, if the whole program freezes while the link is stalled. Accepted on the
adjudicator's advice, bounded by amount, in `body/README.md`, "The gate", and `decisions.md` 18.

**Not covered:** Linux. The count of what's on its way and the system's own limit are written for it but have only run on a
Mac, and order 25's emulator is the first place that can try them. The messages for looks, the neck, his voice, health and updates
come with the orders that need them.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
