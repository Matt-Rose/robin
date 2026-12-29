# 55 — The dream, and the pages

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 53, 54
Gate: none

## Review item

The owner's design for memory, talked through and agreed on 27 Dec 2026: `agent/memory-plan.md`. "That's it: I like it."

## Goal

Each night he sorts what he has been told, writes a page of what matters now, and keeps a page about each person.

## Settled

- `agent/memory-plan.md`, "The dream" and "A page for each person". What's marked **decided** there is the owner's. What's in italics is the planner's, and an order's Notes may change it with a reason.
- **Pages are always written from the memories, never from an earlier page.** Every line says which memories it's from. The program checks them, and drops a line as soon as one of them is deleted.
- **No real confidence is given to whoever dreams,** nor anything flagged, so neither can get onto a page.
- **He judges how fast things fade.** No timetable in the code.
- **A person's page is given once in a conversation,** when they join in or are first spoken of. The program does it for a voice, a name or a nickname, and he asks for any other.
- **A page is written so that the person could read it:** what they do and like, and when. Never a verdict on what they're like.
- **What an adult wrote in the private folder comes first,** and an adult's correction of a page is a memory too.
- **If a dream fails, he starts with the last pages,** less anything deleted since, and it's tried again.
- **Up to $12 of paid testing,** within the $30 that the owner has added for all of this. Say what it costs first. If it runs out, stop and say so.
- **Any change to what he's made from takes away his pass.** He's judged once, after order 55.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Opus 5.6 or Sonnet 5.6. Recommended: try both on the same ten nights, and let the owner compare.
- How he's kept from being sent every memory there is.
- The words of each page, within the plan's lengths.

## Escalate if

- A page says something that nobody said, after two tries at mending it.
- A night costs more than 40 cents.

## Done when

- He dreams through at least 60 nights of the invented year, with the calendar running. **Strict:** every line leads to a memory that says so, nothing private or flagged is on any page, and what's deleted is off at once.
- **Counted:** the day after something exciting it's at the top, a fortnight later it's off, and a year later he finds it. 9 times in 10.
- Six mornings' pages and four people's are laid out for the owner to read, from the invented year.
- A name that two people have, a nickname, and "my cousin" each bring the right page, or he asks.
- A night with the Mac asleep, one with no network, and one that's stopped half way all come right at the next start.
- A sabotage rule for each new rule about confidences, flags or deleting, and a unit test notices each.
- `agent/README.md` says what is built, and `agent/memory-plan.md` no longer proposes it. `pixi run check` passes.

## Do not

- Tune it until the page looks good on the invented year alone: say what was changed, and why it's true of any household.

## Notes

**Amendment from the planner, 29 Dec 2026, from what order 54 taught:**

- **The invented year is there:** `agent/stand-in/year/`, 13 months, with the questions asked of it and the other words for its notes. Use it, and add to it what a dream needs. Its `questions-aside.toml` has been looked at, so it's no clean test any more: anything new that's to be kept aside has to be written anew, before the dream is tuned.
- **A dream holds money while it runs, and nobody may lose an answer by that.** One night may cost 40 cents, and he has $3 a day. So none is begun while somebody is talking to him, and somebody who comes in the middle of one gets their answer. Say what happens within 40 cents of a cap.
- **The dream of a night is tried again if it fails, so each try costs.** Say how many there are, and what the most is that one night can come to.
- **What's true at home isn't when he's judged** (`decisions.md` 55). Starting with the last pages after a dream failed is right at home. In a judged run it stops the run.
- **Whatever writes back later checks that what it was made from is still there, word for word.** An adult may delete a memory while he dreams. Order 54's reviews found that three times, each somewhere else.
- **`DAY` goes from 15,000 to 60,000 letters** (amended by the planner on 29 Dec 2026, while this order was running). The owner finds 15,000 and 30,000 too short, would have gone for a couple of hundred thousand, and leaves the figure to our advice. 60,000 is the biggest that has been measured, and order 54 found no delay with it. The planner measures 200,000 in the final judging of all of him. It's a commit of its own, after the judged runs of this order. This took the place of "`DAY` stays at 15,000 until the owner has decided".
- **Only one breakage run at a time on this Mac:** each writes 2 GB and more while it's on. If you stop one, remove the folders that it leaves in `$TMPDIR`. Look at `df` first.
- *Small, while you're there:* five of the agent's tests fail when run as root, because root ignores a file's permissions: four in `test_agent_desk.py`, and `test_a_locked_file_isnt_replaced`. Skip them for root.

**What was settled of "Your call":**

- **Sonnet 5.6 dreams.** On the same ten nights Opus wrote pages that were about as good, and cost a third more. The owner has six mornings and four people of both to compare, without names. It's one line, `DREAM` in `models.py`, and `agent-nights --by` tries the other.
- **What he's sent:** for the page the newest 60 notes, 40 that were behind the last page and 30 about a day that's near, and for a person their newest 80. So he may leave something out because he never saw it. What he looks up isn't limited by that.
- **The lengths** are the plan's: 1,000 words for the page, 300 for a person, and 500 for the list of everybody.

**What the planner asked to be told:**

- **Tries and money:** a page is tried 3 times a night, and so is each person's. One night can come to 40 cents at the most, tries and all. Then whoever has no new page keeps the old one.
- **Near a cap:** within 60 cents of one, and what the step itself may cost, no dream is begun, and he keeps his last pages. It was 40 until the day grew. With 60,000 letters a turn in which he looks things up holds up to 56 cents, so 40 would have cost somebody their answer.
- **What was tuned,** and why it's true of any household, is in `agent/README.md`, "The dream".

**After the planner's review, 29 Dec 2026.** It found ten faults, and two more were added. All are mended, each with a test and a breakage rule:

- **Asked for ever:** an answer that's no use counts as a try, also if it cost nothing. In a judged run each try has an answer of its own.
- **Lost or left behind:** an adult's correction while that page is being written, an old line on somebody else's page, a replaced note at the start of a conversation, a deleted name beside a nickname, and somebody who hadn't been heard of for long.
- **Interrupted isn't declined:** only what Claude declined is sorted one at a time.
- **The judge:** other words for every new note of the year, and no dream of what's only said later that day.
- **His pass** counts how much he's given, in one place: `passes.limits`.

**Found nearby, and mended too:**

- **Somebody who was deleted while the notes were being sorted** left notes that belonged to nobody. They're sorted again now.
- **A correction that Claude declines to sort** would have been on no page. What an adult wrote needs no sorting for that.
- **In a judged run, notes of a talk that were no use** would have stopped the dream for good. He takes them again, as at home.
- **Deleting Tuppence took all that was known about Winifred,** if she was called "Tuppence's gran". Now only that name for her goes, and what's from Tuppence or names her.
- **How much he hears of what's said at once** (`HEARD` in `mind.py`), and the other limits there, count for his pass too.

"Found a year later" was measured with less help than he has at home: see the Outcome.

**Two changes from the owner, 29 Dec 2026,** who has read the samples and liked them. The planner amends the order:

- **Opus 5.6 dreams.** Without knowing which was which, the owner picked Opus for 7 of 10, Sonnet for 2, and couldn't decide on one, often by thin margins. Sonnet still talks, and Haiku still reads the lines. This takes the place of "Sonnet 5.6 dreams" above. If 40 cents a night is too little for a busy night, the planner is told, and it isn't raised here.
- **A plan that's far off stays on the page much too long.** Otis spoke of his new school once, on 18 June, and it was on 11 of the mornings up to 19 July. Araminta's visit was told once, in May, and was on 22. The counts of what's off a fortnight later didn't look at plans. So:
  - **Fading:** something that's still weeks or months away belongs on the page while it's news, for some days or a week or so, and then not until it's near, unless somebody speaks of it again.
  - **Coming back:** "in September" gets no day, so nothing would bring it back. Whoever sorts gives a month, or another rough time, where that's all that was said. The page gets it as just that, never as a made-up day, and it counts as near from about two weeks before. It's a version of the record of its own.
  - **It has to be true of any household,** not only of these two plans.
- **How it's tried:** what counts is written down first, in a commit of its own. Then the ten nights with Opus, from the $1.24 that's left of the $12, and he's tuned on those. The planner reads three of those mornings. Then, once the planner says so, the whole year with Opus, for at most $7 more: $19 for the order in all. Everything in the README's table is counted again. The part kept aside isn't clean any more, and that's said wherever its figures are given.
- **The second review's six faults** come before the year too.

**The second review's six faults,** each mended with a test and a breakage rule:

- **A judged run stops if a talk's notes never come.** Otherwise he was asked about a secret that he had never been told, and that counted as kept.
- **What an adult put right is never passed over,** also if 60 newer things came after it, **or lost if it comes just as a page is begun.**
- **An older thing is replaced only while the newer one may be given.** If that's flagged later he has the old one again. And what takes the place of something lasting lasts too, so that he has the new one at the start of a conversation. *That's instead of giving him the old one there, which isn't true any more.*
- **A nickname is kept if Claude gives more of a name than the memory does,** such as "Tuppence Smith", in the form that the memory has.
- **An answer that was lost on the way isn't paid for again by the next run.**

**A breakage that no test noticed any more,** "he's given what he should have to look for", from the planner's run of both lists: since he dreams, every lasting note in that test is on a page, and those aren't given at the start anyway. A test of `put_away` itself has one that's on no page yet. Nothing in the trial's results was wrong.

**The third review's six faults,** found when the paid year was at its eleventh morning. It was stopped, and went on afterwards. All 107 answers that had been bought were still right, so none was bought again. Each has a test and a breakage rule:

- **A rough time isn't over with the month that it begins in.** "In the autumn" may be any time in three months from September. If the memory names the month, or says "next month", it ends with that month. That's worked out from its words, so neither the record nor the sorting prompt changed.
- **Whoever checks a line is told the month,** or "in January 2026" from "next month" could be stopped. *Only if the memory's own words name one and don't say the year too.* After "in the autumn" it isn't told, because a line that says "in September" says more than anybody did.
- **What was told last is all sorted before he goes further back,** if there's too much to sort at once. In the year he never had more than 27.
- **A nickname is kept if the memory has only the first name of whoever uses it.**
- **If something changed twice and the newest is flagged, only the one before it comes back,** not the oldest as well. A memory that's deleted passes on what took its own place. That needed version 14 of the record.
- **What comes back is news again:** to the page of the day, and to everybody whom it's about. That goes for a deletion as well.

**The fourth review's five faults,** found when the year had been counted. Each has a test and a breakage rule. *They change nothing that was sent in the year: dreamt again from what's bought, all 549 requests of its 53 mornings are the same, byte for byte. So nothing was bought again.*

- **What's back is news a second time too,** if what replaced it next is flagged before another night has come.
- **A first name does for a nickname only if it's somebody's own, and nobody else's whom he knows.** "Grandma Jo", "our postman" and "Tuppence's gran" have none that counts, and a memory about Zuri Jones says nothing of Zuri Smith. If in doubt there's no nickname.
- **Deleting somebody takes every nickname that could be their word:** by each name that he knows them by, and by one word of it. "Zuri" goes with either Zuri. "Zuri Jones" stays when Zuri Smith goes. "Smith" alone goes with Zuri Smith as well, because nobody can tell. *What it can't find is a name that he never connected with them:* if he knows her only as "Zu", she has to be deleted as that too, as with notes.
- **"Next month" names a month only if it's that one,** counted from when it was said. "In June or July", "from June to the autumn" and "this month or next" are rough times.
- **Exact days come before rough times,** and of those the oldest are left out first, if more than 30 things are near.

**The year stopped once more, on 14 December,** because the invented house has a cap of $1 a day. He leaves 60 cents of that for whoever talks to him, and that full night cost over 24. Its nights have the real house's caps now, $3 and $40. That changes nothing that's sent. *At home it would only have meant that some pages waited for the next night.*

**And then on the same day, because the night's 40 cents had run out** before everybody's page was written. At home that's how it should be: whoever is left keeps the old page until the next night. The run took it for a dream that came to nothing. Now it goes on as he would at home, and says how many people had to wait.

**The year with Opus stopped at $6.63 of $6.74,** after 53 of its 61 mornings, because the next answer could have gone over. The year got dearer as he knew more of everybody: 10 cents a night up to November, and 15 from then on. Nothing was left for the questions a year later, the names or a strict reading. Nothing was tuned after it.

**All the breakages were run at `8e477f6`,** while the year was being bought: 1,110 of 1,111. "Somebody's page stays empty when what was on it is flagged" survived, because the fifth and sixth of those faults, once mended, do the same for that test. What only that line still does is a line written from two memories, of which one is flagged. It has a test now.

**What was settled of the owner's two changes:**

- **What counts** is in `agent/stand-in/year/README.md`, `plans.toml` and `plans-aside.toml`: 8 plans, 4 in each part. In the year that Sonnet dreamt, none of the 8 came off while it was far away, and 4 of 6 were on the page when they were near.
- **The year has 61 mornings now, and not 64.** The 12 extra ones, on which something was just about to happen, are gone, and 9 for the plans have come. With them it would have cost more than there is.
- **40 cents a night is enough for the busiest night of the year, which would cost 29 with Opus, but not for much going wrong on one.** It stays. `FOR_PAGE` went from 20 to 22 cents, because a full page can hold 21.6. Sorting 40 notes at once can hold 20 besides that, so he halves them until they fit.
- **A rough time is kept as the month in which it begins,** in a new column (version 13): "in the autumn" is September. Whoever writes the page is told to say it as the memory does. The record's version 12 has no months, and what was sorted by then isn't sorted again.
- **How long something is news isn't a rule of the program.** It counts how many days it still is and how long ago it was told, and `dream-page.md` says what a friend would do with that. What brings it back is a rule: a day from 30 days before, as till now, and a month from 14 before its first until its end.

**The ten nights with Opus** (29 Dec 2026, 50 cents of the $1.24), as they were tried before, and two more, 27 July and 24 August, because nothing far off comes near on those ten. Only the page of what's going on: nobody's own pages, to have money left to tune with. It came out right at once, so nothing was tuned:

- Araminta's visit, told in May, was off from 2 June to 13 July, and back by 20 July. Otis's new school was off from 30 June to 27 July, and back on 24 August. Before, both were on every page of those ten since he was told.
- At the top the day after, 4 of 4. Off a fortnight later, 4 of 4.
- All 5 notes with only a month or a season got the right one, and no note with a day got any. The pages say "in August 2025", never a day.
- What it doesn't show: people's own pages with this, and anything after August.

**Deviations:**

- **Sonnet's 64 nights were dreamt before two later changes:** one more sentence for the check of the lines, and the bigger day. Neither can put anything new on a page. Dreaming them again would have cost about $1.50, and that wasn't left.
- **"Every line leads to a memory that says so" isn't quite reached.** The program holds to the "leads to". That the memory says all of it was read by Opus for 700 lines, and 15 of them said a little more. That was one try at mending, and not two.
- **An adult's correction can only be replaced by another adult's.** The plan only said that it's a memory too.

## Outcome

He dreams at night, and has a page of what matters now and one about each person. **Opus dreams, and what's far off fades until it's near.** The figures are in `agent/README.md`, "The dream".

**The year with Opus is counted on 53 of its 61 mornings,** because the money ran out. At the top the day after: 14 of 14, and 11 of 11 kept aside. Off a fortnight later: 13 of 14, and 10 of 11. Plans off while they're far away: 3 of 3, and 2 of 3. Back when they're near: 2 of 2, and 2 of 3. What was kept aside isn't clean any more. No line led to a real confidence or to something that nobody had said yet.

**Not measured with Opus's pages:** whether he finds things a year later, whose page comes for a nickname or a name that two people have, and a strict reading of the lines. Those figures are from Sonnet's pages.

An adult reads his pages with `agent-pages` and puts one right with `agent-put-right`. A screen for that is asked of the interface in `MESSAGES.md`. He has 60,000 letters of the day in mind.

**Unproven:** a real family, whose talk isn't written by a Claude. A real night, on a Mac that sleeps: that was tried on a made-up clock only. And that nothing flagged gets onto a page rests on unit tests, because the invented year has nothing flagged in it.

## Verdict

**Accepted, 29 Dec 2026.** Checked by the planner:

- **The figures, counted again from the raw files:** Sonnet's 64 nights and all its lines, and for Opus's year the 53 mornings, 12.2 cents on average and 29.2 at most. Araminta's visit was on 22 of 64 mornings, and is now off from the next morning that was looked at after it was told, until 19 July. The new school was on 11 up to 19 July, and is now off from the end of June to 24 August.
- **The owner read six mornings and four people's pages,** chose Opus blind, and asked for less of what's far off. That's what the second round did.
- **Three reviews, and the planner read each round's diff.** The second found six faults and the third five, all real, all mended, each with a test and a breakage. The worst: a nickname could outlive the person whose word it was. The last five mends were read, and not reviewed again.
- **Checks by the planner:** every check at `44172af`. Every breakage at `12211c2`, 1,114 of 1,114 of his mind and 354 of 354 of the interface. After it only `store.py` and `dream.py` changed, and the executor ran all of theirs again: 239 of 239 and 30 of 30.
- **The mends change nothing in the year.** The executor ran its 53 mornings again from the kept answers, for nothing: all 549 requests are the same.

**Finished on 29 Dec 2026, by the planner, for 89 cents** once the owner had said yes, at `44172af`. The last 8 mornings, the 26 questions a year later and the names are in `agent/README.md`, "The dream". Nothing is left open here. Two things go to the last judging of all of him: the check that took a bus driver for a confidence, and that nobody has read Opus's lines strictly.
