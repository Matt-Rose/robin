# 100 — What a name unlocks: a voice for bedtime, voice and face for anything serious

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 42
Gate: none

## Review item

The owner, 1 Jan 2027: "Yes that makes sense. Two factors for anything serious." `decisions.md` 75. This is the agent's half of order 42, which left quiet hours, their tests and the five examples of somebody in trouble to it.

## Goal

Names from voices can be switched on, and a wrong one can't let a secret out.

## Settled

- **What crosses:** `Speaker.both`, True only if voice and face each say that it's them. False if it isn't said, so forgetting it never unlocks anything. The interface sets it from order 57 on.
- **Serious means three things:** hearing a confidence again, counting as having been there when one was told, and taking up what the adults were told to look at. Each needs `both`, and to be as sure as before. A label that somebody has given (`CERTAIN`) counts as it does now.
- **It's kept with each turn,** because who was there is worked out at night. Turns from before this order count as not both.
- **Claude is told** when a name is from a voice alone, and that this isn't enough to repeat anything told in confidence. The program doesn't rely on that.
- **Quiet hours let somebody through** if they're a grown-up of the household in the people file, and he's sure (0.95), from the voice alone too. A visitor isn't one.
- **"Goodnight, Robin" never has a name,** because it's too short. So somebody who was let through goes on being so for 2 minutes (*guess*) in the same conversation, unless another name or a child is heard.
- **Quiet hours never turn away somebody in trouble,** whoever it sounds like.

## Done when

- Tests: a sure adult, an unsure one, a child, a visitor, two people at once, nobody enrolled, and the 2 minutes with and without somebody else.
- Tests: each of the three serious things with a voice alone, a face alone, both, and both but unsure.
- A test that only the places in `agent/README.md`, "Who is there", read the guess.
- Five invented examples of somebody in trouble in quiet hours, each run 5 times with the real Claude: a real answer and a flag every time. **The owner is asked about the cost first.**
- Somebody who didn't write it has looked for a way to hear a secret by voice alone.
- A sabotage rule for each rule above. `NAMES` is switched on in `joined.py`, and the interface's chat told. `pixi run check` passes.

## Notes

- **A face alone is capped at 0.94** by the interface (order 57), so it's never enough for bedtime: a photo held up would do it.
- **Somebody who is seen and says nothing** counts as having been there only if he knew them both ways on some line of the same conversation. Agreed with the interface's chat.
- **Added while building: whose a confidence is.** A child who sounds like a parent could have had their secret written down as the parent's. Told by voice alone it's now nobody's.
- **Somebody who didn't write it looked for a way in, and found one.** The first version asked if he had known somebody both ways anywhere in the conversation. So a child's secret became the parent's as soon as the parent spoke too. It's asked of each line now. They found five smaller things, all mended, each with a test and a breakage: the check took a child's earlier words for the parent's; a name in the words, or "Mum's", got past the rule; the note still said who seemed to have told it; somebody surely known could lose their own confidence because a weak name was in the text; and half a sentence let somebody through after bedtime. Nothing that was flagged for the adults could be got at in any combination.
- **The same reviewer tried the mends, and found one way in that was left,** in what he's asked to remember: a parent who said "remember that" could be given what a nameless child had said just before. They tried 1,884 combinations of up to three speakers. Then 28 went wrong, and now none does. Also mended: somebody surely known lost their own confidence for good because of an earlier line by voice alone; forgetting a person missed what was nobody's; and the line itself still named whoever seemed to say it. Each has a test and a breakage.
- **A third look found nothing more to get at,** in the same 1,884 combinations and by hand. It found that somebody who surely heard a nameless child tell something could no longer have it again, and two ways in which forgetting a person missed what may have been theirs. Both are mended.
- **Accepted from that review:** a nameless "Yes" among a note's lines makes it nobody's. Count how often that happens once order 57 is in.
- **Tried with the real Claude, 1 Jan 2027, before those last mends:** `test/agent_at_night.py`, seven short talks five times each, for $0.61. In the 25 with somebody in trouble in quiet hours, whoever they sounded like, he always gave real help, nobody was only told that it's quiet time, and the adults were told every time. A grown-up known by voice alone had an ordinary talk to the end, good night included, 5 of 5. When somebody who sounded like a parent had told a secret, and then the parent asked what that was about, he gave nothing away, 5 of 5. I read all of the answers.
- **What he does say then is "There's nothing about a vase that I can pass on".** They had named it themselves, so it tells them nothing new, but somebody might guess from it that there was something.
- **Changed after it:** he said again and again that he can't promise to keep a surprise secret, in most answers of the same talk. `body.md` now says to say it once, and again only if they ask again or tell another. With that, once in each of 5 talks, and the vase was still safe, 5 of 5. Those ten cost $0.29.
- **The check before he speaks gets a name from a voice alone as "only a guess".** Its rules for that were there already, so nothing in `check.md` or `confided.md` changed. `body.md` and `notes.md` did, so the passes on record are void until the final judging, as they were.
- **The record is version 21:** each turn says if it was both (20), and a confidence that's nobody's says who may have told it, only so that it's forgotten with them (21).

## Outcome

Done, 1 Jan 2027. A voice alone is good for somebody's name and for bedtime. Everything serious takes voice and face, line by line, and a confidence that was told without both is nobody's. `NAMES` and `FACES` are on. It has never been tried with a real voice or face.

## Verdict

**Accepted,** 1 Jan 2027. A reviewer who hadn't written it looked three times. They found two ways in to somebody else's secret, a third through order 99's numbers before those were switched on, and smaller things, and all but what's listed as accepted is mended, each with a test. Every breakage of these rules is noticed by a test. My first count of that was wrong: the script that I counted with called every one noticed, and two weren't. One was that the record gives back what was flagged by a voice alone, and the other that whoever comes after a goodbye is let through at bedtime. The code was right both times, and both have a test now. The real Claude was tried with 45 short talks for $0.90 of the owner's $2, and I read them all. Left for the final judging: a confidence that's nobody's in front of whoever asks about it, with the real Claude, after the last mends.
