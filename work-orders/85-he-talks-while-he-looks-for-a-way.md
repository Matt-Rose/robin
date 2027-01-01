# 85 — He talks while he looks for a way

Status: done
Component: Agent
Grade: opus
Size: S
Requires: 40, 75, 88
Gate: none

## Review item

The owner, 30 Dec 2026, asked whether he looks frozen while he searches for a way, which can take up to five minutes: "ideally he should narrate it via the Claude layer once he realises the way is not clear. Does the navigation library report when it can and can't see an obvious route? If so then as soon as it reports [that it can't see a way and will move around to look for one] then he should start talking about not being sure of the way but trying this and trying that."

## Goal

Whoever sent him, or is near him, hears that he hasn't found a way yet and what he's trying, in his own words.

## Settled

- **The interface sends facts and no words** (agreed with it, 30 Dec 2026): on his way, no way seen and what he's trying now, a way again. Only at a change. "No way" counts after two failed tries. It's `search` in `Going` (order 88): what he's trying, for how long, and what's ahead if his sensors say. One plain `Going` always comes first, so he's off before he sees no way, and the last one of a trip has no `search`. Each thing he tries comes at once the first time, and then at most every 30 s: the same one again means that he's still at it.
- **Claude says it, and decides whether to.** He's told the facts, that he may say nothing, and that he may ask somebody to move something. No fixed line.
- **At most one call in 20 s, and at most 6 on one trip.** What changed in between comes with the next. The figures are guesses. They bound what a search costs, about 10 cents.
- **Also when nobody is talking with him,** because somebody sent him. It doesn't open his ears: he listens only when he's called, as always.
- **In quiet hours he says nothing of it,** unless somebody is talking with him.
- **Whoever speaks comes first.** Their words are answered, and the news of the way goes with them. It never cuts anybody off, and never comes between somebody in trouble and an answer.
- **It goes through the check like everything that he says.**

## Your call

- How the facts are worded for him. Recommended: as his wheels' other news, in words.

## Escalate if

- It can't be told apart from a turn that somebody has asked for, in the record or in his memory. What he said of a chair in the way isn't anything to remember.

## Done when

- With a pretend body: no way, he says something within 5 s of the news; he tries something else, and may say so; a way again, or he gives up and says why.
- Tried, each of these: nobody is talking with him; somebody is; quiet hours; somebody speaks in the middle of it; "stop"; no Claude can be reached; the day's money is spent. In the last two the trip goes on, and he's silent about it.
- With the real Claude, 10 searches of different kinds, for under 50 cents of order 40's money: a person reads all that he said, and none of it claims what he wasn't told.
- Each new rule has a breakage, and a unit test notices it. `pixi run check` passes.
- `agent/README.md`, "Going to a place", says it.

## Do not

- Let what he says change how he drives.

## Notes

**From the executor, 31 Dec 2026:**

- **When he may say something is `no_way.py`, and asking for it is `remark.py`.** The mind says only whether this is a moment for it. A remark is no turn, so the thing to escalate didn't come up: the record has it with what he says by himself, and his notes never see it.
- **Claude gets no conversation with a remark, and nothing that he remembers.** Nobody can tell who's near him then. So he doesn't connect it with what they were just talking about.
- **"Still at it" needs a minute to go by,** besides the 20 s and the 6 times. Otherwise all six would be gone after two minutes of five.
- **"Unless somebody is talking with him", at night,** is taken as it is for his wheels' other news: he says it in an answer, and nothing by himself. A conversation counts for ten minutes after the last word, and by then the house may be asleep.
- **Three rules that the order doesn't have:** once somebody has silenced him, no more of it on that trip. None in the 10 minutes after somebody may have been in trouble, unless a look has cleared it. And none unless 60 cents are left besides, which is what the night's work leaves for whoever speaks next.
- **What the check stops isn't in the record,** only its rule in the log: `unasked` has no place for a stopped sentence. That would need a new version of the record.
- **The paid runs cost $0.63, and the limit was 50 cents.** The executor's own script didn't save what it costs to have his instructions read when somebody calls him, about 7 cents a run, and he went by what was saved. The third run went over it, and the fourth was all over it.
- **The prompt changed after each run.** In the first ten searches he was often silent after the first minute. Told to speak up, he added things: "I'm now close up to whatever's ahead" in the second, and "this gap" in the third. The prompt now says that he knows neither, and that saying little is enough.
- **The random days have searches in them now,** every other one, and their judge looks for a remark after somebody in trouble or before an answer. With the rule taken out, it finds that at once.

**The planner's amendment, 31 Dec 2026:** the wording stays as it is, and there are no more paid runs in this order. The ten searches with the last wording go into the final judging. Four faults from the review of the first commit are mended here, each with a breakage.

- **For the final judging:** `python test/agent_searches.py THERE --limit 0.30`, by the testing key. With the last wording only the first remark of each search has been seen, and a second one once. **What the ten still have to show** is the later ones, above all in search 9, which is five minutes long: that he says nothing of how close he is, or of a gap, that he doesn't fall silent, and that he asks for something to be moved once at most. The script is a new one. It counts every call before it's made, his instructions too, and never goes over its limit, with earlier runs in the same folder. That's `Kept`, which `agent-delay` had already, and it's in `test/agent_kept.py` now.
- **Nothing in `hear` waits before the look at what they said has begun.** It waited for a remark to be dropped, and if he was stopped in that moment, nobody ever found out that somebody was in trouble. Dropping one needs no waiting any more, here or anywhere else.
- **An older fault of that kind, from order 40, is mended with it.** If somebody went on with a sentence and something else came in the same moment, all of what they had said was lost, and it wasn't even in the record. `hear` had waited there for the look at the half to stop.
- **The random days didn't find either,** because their judge knew of trouble only from the looks. Now it also asks whether each thing that was said has been looked at. With the old order of the lines it finds both.
- **One sentence of a remark at a time goes to his mouth,** and before each of the others he asks again whether he may. The pretend senses now keep back what somebody says while he says something himself, as the real ones do, and `crossing.py` holds both to it.
- **"A way again" is news only if people have heard that there was none:** a remark counts for that once it's said, and not if nobody heard it. It's offered to him once, whatever comes of it.
- **A remark that's dropped, or takes over 8 s, is read to its end,** 20 s at most, and so is its check. Then it counts as what it cost. Until then, and if his program stops first, it counts at its worst.

**The planner's second review, 31 Dec 2026,** found two smaller faults in those mends:

- **If he said the same sentence twice and only the second was lost,** he forgot that people had heard the first, and so never told them of a way again. What went unheard is always the last one, because his mouth never has more than one of these, and now that one is taken back.
- **After a sentence that was cut off or that nobody heard, he said the next one all the same.** Now the rest of a remark is only said if the sentence before was heard whole.

**The breakage list showed seven rules that his own tests didn't notice,** 31 Dec 2026, though he kept each of them. (Each of those runs was stopped before all of the agent's other tests had been tried, so one of them might have.)

- *The check's cost, a remark that's dropped by "be quiet", his last words, a trip that he was asked for, and an answer that nobody heard* each have a test now. For the last words and the trip there was one, but it couldn't tell.
- *Never two remarks at once* only mattered in 0.05 s between two sentences, so no test could reach it. `no_way.py` holds it now, and a test does too: while anything may still come of one remark, no other is due.
- *He says that he's off before he talks of his way* was asked twice. The order in which things get their turn already sees to it, so the second one is gone, with its breakage.

**A third gap of that kind, 31 Dec 2026,** found by the Reflex chat in 6,000 random days, five of which failed. It's older than this order. Whatever was in his program's hand or queue when it was stopped was lost, and so was whatever somebody said while he said goodbye. A review of the mend then found the largest one: what the interface keeps until he has finished speaking.

- All of it is now in the record and looked at. `Senses.unread` is new for that, and the interface's part of it is the Senses chat's.
- The review found eight faults in the first mend. Seven are put right, each that can be broken with a test and a breakage. The eighth is accepted: if somebody goes on with a sentence during his goodbye, the adults may be told of both halves.
- A sixth random day failed because its judge took a later answer to "wait" for an earlier one. The judge was wrong, and is mended.

## Outcome

While he sees no way, he says by himself that he isn't sure of it and what he's trying, soon after the news of it, and then now and again until he sees one or gives up. Whoever speaks to him first gets it with their answer instead. How it works is in `agent/README.md`, "While he sees no way". When he may speak is tested by itself in `test_agent_no_way.py`, and the rest with a whole mind in `test_agent_remark.py`, and once with his real legs in `test_joined_trip.py`.

With the real Claude he looked for a way ten times, in three whole runs and part of a fourth. The planner has read what he said and accepted it. The last wording gets its ten in the final judging, with `test/agent_searches.py` (Notes). The figures, all guesses, are at the top of `no_way.py` and `remark.py`.

## Verdict

**Accepted,** 1 Jan 2027. Two reviews, and a third of what was lost when he's stopped. I read what he said in every search with the real Claude. At 55037e2 the whole check, the random runs and every breakage of his mind, 1,640 of them, came out right. Left for the final judging: ten searches with the last wording. With this the agent's part is at tier 1 (`decisions.md` 68).
