# 87 — What cuts him off, and what doesn't

Status: done
Component: Interface
Grade: opus
Size: S
Requires: 40, 77
Gate: none

## Review item

The agent's planner, 30 Dec 2026, from its reviews of order 40, and agreed between the two chats:

> `Said.cut_off`: true only if the interface really silenced him because `at_once`'s rule said so. [...] While `Senses.stop()` waits, his name doesn't cut his last words off, but still stops his wheels at once.

And hardware, the same day: `test_allow_forbid_and_clear` fails every time on Linux ("he doesn't answer").

## Goal

The mind knows whether somebody silenced him, and nobody misses where to find help because he was called in the middle of it. No test fails because a computer is busy.

## Settled

- **`cut_off` goes by all of the words.** "Stop." silences him, and if "I'm hurt" follows, the joined Said has it False. The mind reads it as "nothing here to answer", and somebody who's hurt has to get an answer.
- **It doesn't say that there was anything to silence.** It's also True between two sentences, or when he had nothing left to say.
- **During `stop()` the sentence that his name broke off comes once more from its beginning, only once,** and then the rest. The Pi stops his voice by itself, before the Mac knows of it, so it can't be saved. Rejected: marking his last words so that the Pi doesn't hear his name in them. Then it wouldn't stop his wheels either.
- **Only for his name.** What the microphone board, the connection or his body ended isn't said again.
- **There's no Woken then,** because nobody would listen.

## Done when

- `test/crossing.py` holds both sides to all of that, the real senses and the pretend ones.
- `check` and `interface-sabotage` pass, and `test/integration/test_agent_random_many.py`.

## Notes

- **The failure on Linux was the tests' own clock,** as hardware thought. It jumps whenever nothing is left to do, and so it ran through the 1 s that he waits, while a real thread was still beginning. With a thread that begins 50 ms late it failed on a Mac too. Now the clock runs at real speed while a real thread is busy (`test/clockwork.py`).
- **Two tests had limits of 0.09 s and 1 s of real time,** and would have failed on a slow computer. Now they go by what waits for what.

## Outcome

Done. `interface/README.md`, "All of it together". His name in the middle of his last words has never been tried on a real Pi. In simulation it takes both orders in which the Pi may tell of it.

## Verdict
