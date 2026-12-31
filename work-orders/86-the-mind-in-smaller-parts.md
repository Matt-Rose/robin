# 86 — The mind in smaller parts

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 40
Gate: none

## Review item

The planner, 30 Dec 2026, after four reviews of order 40. They found 43 faults, and most were where parts of `src/robin/agent/mind.py` meet: what silences him, who may be in trouble, and an answer that was cut off. It has about 2,000 lines.

## Goal

What silences him, and who may be in trouble, are two parts by themselves, each of which can be read and tested alone. Nothing that he does changes.

## Settled

- **No change in what he does, says, asks of Claude or writes down,** but for `cut_off` below, where a guess may have been wrong. The fingerprint of a pass stays the same to the letter.
- **First what silences him** (about 130 lines): the list, the goodbyes, what's made of a sentence at once, and what still holds when they go on with it. It needs his wheels, the goodbyes and the answer in progress, and gives back whether he was halted or silenced.
- **`Said.cut_off` replaces what's guessed about it now,** in a commit of its own after the first part, once the interface has it. True: the rule said yes to all of the words, and it wasn't his own voice. It doesn't say that there was anything to silence, so that's still asked here: "goodbye" to a silent Robin gets an answer. "Stop." and then "I'm hurt" is never silence.
- **Then who may be in trouble** (about 250 lines), a commit of its own. Its one rule, `still_to_hear`, is in `src/robin/agent/trouble.py` already, so the rest goes there: the looks, whether anybody is worried, whether they've been told where to go, and whose answer was cut off. It answers one question, "should he say it?", and the mind says the line. It owns what goes back when they go on with a sentence, and when a look is written down.
- **The breakages are the proof,** with the random runs of `test/agent_random.py`. Each breakage for these rules is moved with its rule and still noticed. None is dropped.
- **Before orders 81 and 68,** so that they build on it.

## Your call

- The names of the two files, and what crosses. Recommended: values in and values out, and neither knows of the mind.
- Whether the second is worth it once the first is done. If it only moves the tangle, say so and leave it.

## Escalate if

- A test can only pass if he does something differently.

## Done when

- `mind.py` no longer has either in it, and each has unit tests that need no mind, no pretend Claude and no clock.
- `pixi run check` passes, all breakages of the files that changed are noticed, and the typed fingerprint is unchanged.
- `agent/README.md` has the files in its table.

## Do not

- Mend anything on the way. A fault that you find goes into the Notes, and into a commit of its own afterwards.

## Notes

**From the executor, 30 Dec 2026:**

- **What silences him is `HisSilence` in `src/robin/agent/hush.py`.** It gets the rule for his wheels as a function, and with each word whether he's busy, which the mind knows. It gives back an `Order`: halted, and silenced.
- **How "nothing changes" was tried, besides the tests:** the random days of `test/agent_random.py` go by the seed alone. So 1,500 of them, and 1,500 more in which he also drives and is told to stop or to stay, were run on the code before and after. All that was sent to Claude, all that was heard, the whole record and the log were the same to the letter. So were they before and after who may be in trouble moved.
- **"Stop. Bye." silences nobody,** because it's made of two lists: words for stopping, and goodbyes. It was so before, and it's left so.
- **What changes with `cut_off`:** only what the mind guessed about his own voice. It took a word for somebody else's if nobody had heard any of his answer yet. The interface may still not be sure that it wasn't him, and then he's no longer silenced, but answers. The random days showed that, and one thing more: a word that came in the very moment that he fell silent used to get an answer, and now it doesn't.
- **Who may be in trouble is `HisWorry` in `trouble.py`.** The mind says what happened, in turns' numbers, and asks one question, `should`, with an `Ending`: how he came to the end of the turn. It gets back yes or no, and knows of no look and of nobody who was or wasn't helped. The money for each look, and what the look is sent, went to `second_look.py` (`PaidLooks`), so `trouble.py` knows of neither.
- **It was worth it:** nine pieces of the mind's state, and what of them goes back when somebody goes on, belong to this alone, and each had been put right by itself in order 40's reviews. The waiting has unit tests of its own now, in `test_agent_worry.py`.
- **Found: two numbers of the second look weren't in the fingerprint of a pass,** the letters it reads at most (`second_look.LONGEST`) and those of each thing said before (`second_look.PART`), and no test asked whether they should be. `second_look.EARLIER` was in it, as `mind.EARLIER`.

**The planner's amendment, 31 Dec 2026:** mend that, give `mind.EARLIER` its honest name, and look for more numbers that change what a model is sent or how its answer is judged. The fingerprint may change, because every pass on record is void until the final judging anyway.

- **Nine more numbers count now, besides those two:** the check's `EARLIER` and `LONGEST`, both of `words.py`, which say what's a mark in his answer, the four of `battery.py`, which say for how long news of his battery is news, and in his body `ailments.OVER`, after which he may mention a fault again.
- **The test asks about every module of `robin.agent` now,** and not about a list of them. A module that has nothing to do with a model is named in the test, and so is each number that's left out. A new module or number fails it until somebody has decided.
- **It only knows numbers with a name in capitals.** One inside a line of code, a text or a list goes unseen, as before. How long something may take, and how often it's tried again, are still left out on purpose.

## Outcome

Neither is in `mind.py` any more. What silences him is `hush.py`, and who may be in trouble is `trouble.py`, with the money for each look in `second_look.py`. Each says at its top what goes in and what comes out, and its tests, `test_agent_hush.py`, `test_agent_worry.py` and `test_agent_who_waits.py`, need no mind and no Claude.

He does the same as before, but for what `cut_off` settles, and both are proved by random days compared to the letter (Notes). The three parts left the fingerprints of a pass as they were, and the amendment then changed both on purpose: a pass now also ends when the limits of the check, of the second look, of his marks or of his battery's news change. No breakage was dropped, eleven are new, and each in the files that changed is noticed: `agent/noticed.json` says by which test.

## Verdict

**Accepted,** 31 Dec 2026.

- **Read:** all of the change to `mind.py`, `trouble.py`, `second_look.py` and `hush.py`, against the old code. Nothing that he does changes, but for the two things that `cut_off` settles (Notes), and both are wanted: a "stop" that may have been his own voice gets an answer rather than silence, and his wheels stop either way.
- **Run by the planner, on `1766859`:** the whole check and everything in `test/` outside `test/unit`, the 6,000 random days included. All passed. Then every breakage of his mind, not only those in the files that changed: each one was noticed.
- **The code review** of the three commits found nothing important.
- **The gap in the fingerprint,** which this order found, was mended at once (`7506e8c`), because every pass on record is void until the final judging anyway. Nine more limits like it went in, and a test now asks about each new one.
