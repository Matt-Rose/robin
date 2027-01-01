# 98 — He offers to remember somebody's voice and face, and learns them by talking

Status: done
Component: Interface, with a part for Agent
Grade: opus
Size: L
Requires: 42, 56, 57, 99
Gate: none

## Review item

The owner, 31 Dec 2026: "make him offer to remember their voice and face for next time on the second time they meet, like 'oh sorry, yes we met once before. I can try to remember you in future if you'd like but I'll need you to look into my eyes for a moment and also to repeat eight things after me.' In fact that could work for enrolling the family members too instead of the webpage?" It replaces order 46's "Do not learn a visitor's voice", and the page as the place where a lesson is given.

## Goal

Somebody whom he has met before can have him learn their voice and face, by talking with him, and he knows them the next time.

## Settled

- **He offers once, the second time that they meet.** He knows that they've met from what he remembers of the name that they give, and not from their voice or face. A no is remembered, and he doesn't bring it up again. They may, whenever they like.
- **What he says before a yes:** that he'd keep numbers for their voice and face and no recording, that a locked copy leaves the Mac, and that they can have it forgotten whenever they like. In his own words and few of them, but all of that is in it, and a test looks.
- **The program gives the lesson, and not Claude.** He says a short sentence and they repeat it, eight times, so nobody has to read. All eight have to sound like one person, as in order 42. For the face they look at him for a moment, with his watching light on. What's repeated isn't in his record.
- **Anybody can stop it at any time,** and then nothing of it is kept.
- **It counts only once an adult of the household has said yes on their page.** Until then it's only good for that day, as in order 99, and after 7 days without a yes it's gone. He can't tell a child from an adult for certain, so he can't take a child's yes for their parents'. The page says who, when, and that a visiting child's parents have to agree.
- **Whoever is to be known as an adult of the household says yes for themselves, with their own passkey.** Otherwise a child who says "I'm Dad" and repeats eight sentences would be an adult to him from then on, in quiet hours for a start.
- **A visitor is never "an adult" to the program,** however sure he is of the name.
- **The page keeps what a page is good for:** whom he knows and since when, the yes, and having somebody forgotten. The lesson that's there from order 42 stays until this one has been shown to be as good.
- **Each person more makes a wrong name likelier.** Measure again with ten learnt, and keep to order 42's bar.
- **Children are measured against children as well,** which order 42 never did, because it learnt only adults. Order 46's bar holds for them: a name is right at least 19 times in 20, or he says none. **Half of the children's lines are by children whom he never learnt,** as on an afternoon with friends. They get a curve for `sure` of their own, because today's was fitted on adults.

## Your call

- The eight sentences. Short enough for a young child to repeat, and different enough in sound.
- How many looks at a face, and from which sides. Until now faces were learnt from photos, so compare the two.

## Escalate if

- Repeated sentences teach him a voice worse than ones that are read: he then knows them clearly less often at the same bar.

## Done when

- Tests for each rule above: a yes, a no, somebody who stops half way, somebody else who answers in between, no yes from an adult, and "I'm Dad" from somebody who isn't.
- Scenes with the real Claude, of which the cost is asked first: he offers at the second meeting and not at the first, not in the middle of something sad or urgent, and not again after a no.
- The figures with ten people learnt, on open recordings.
- `interface/README.md` and `agent/README.md` say what is built, and `pixi run check` passes.

## Notes

- **Measured before it was begun,** by the interface's chat, 1 Jan 2027, on the same open recordings: 1,500 invented households of two adults and two children, each learnt from two sentences and tried on a third, with today's curve.

  | Bar | A child gets their own name | Another's | A strange child gets a name | A strange adult |
  |---|---|---|---|---|
  | 0.5 | 96% | 0.3% | **30%** | 3.5% |
  | 0.8 | 91% | 0.2% | **16%** | 1.1% |
  | 0.95 | 78% | 0.1% | **6%** | 0.3% |

  So children whom he has learnt are rarely taken for each other, and a friend often gets the name of one of them. With ten learnt, four of them children, a strange child got a name 11% of the time at 0.95. Adults stay as they were. A face beside the voice puts most of that right: order 57.

- **What crosses is written** (agreed with the agent, 1 Jan 2027): `Learning`, `Visitor`, `LessonOver` and `Visitors` in `between.py`. The agent's half is an order of its own. A visitor has a number that's drawn by chance, and never a counted one: put back from a copy, a counter would give somebody the number of another. Two visitors may not have the same name, because his rules for confidences go by it. Files go only when the mind gives a list that they aren't in.
- **The household's own lessons begin on the page,** so "I'm Dad" can't begin one at all.
- **The spoken lesson is built** (`repeating.py`, `visitors.py`), with a pretend mind. The page for the visitors is built too (`pages/visitors.py`). An adult of the household begins the same lesson on their own page, or reads as before. **Nothing is left for the interface** until the agent's half is in, and then the two together. The household's children wait for order 46's trial. The agent's half is its own.
- **Looks at a face:** 12, about 3 s of them, each as clear as order 57 found to be good enough. They're from the front, because that's where he asks them to look. Whether photos from other sides would do better can't be tried before there's a camera.
- **Repeated against read sentences** can't be compared on the open recordings, where everybody reads. It's for the first real microphone.
- **Two people who take turns in a lesson** passed for one in half of the lessons, by likeness to the average of the others. Now each sentence has to be like at least half of the others: 4 in 1,000 for adults. It costs a little: an adult reads one of their own sentences again 2 times in 100, and before that it was 1. The text of commit 346c370 says that it's no worse than before, which is wrong.
- **A curve of their own for children,** 1 Jan 2027, on the same recordings. It was fitted on half of the children and tried on the others, twenty times over. Each was learnt from two sentences, and half of the children's lines are by children whom he never learnt:

  | Learnt | Bar for a child's name | A child gets their own | A strange child gets one | Children's names that are right | With noise |
  |---|---|---|---|---|---|
  | 2 adults, 2 children | 0.8 | 69% | 2.4% | 96.5% | 95.9% |
  | 2 adults, 2 children | 0.9 | 56% | 1.0% | 98.1% | 98.0% |
  | 6 adults, 4 children | 0.8 | 67% | 4.5% | 93.2% | 93.4% |
  | 6 adults, 4 children | 0.9 | 54% | 1.8% | 96.5% | 96.3% |

  **So a child's name needs 0.9,** by voice alone, and that's order 46's bar with ten learnt too. It costs names: about half of a child's lines have none, and a face puts that right. An adult keeps theirs in 94% of lines or more. Two sentences are few, and a lesson has eight. Nobody in it is related.
- **The table above is TitaNet's.** ResNet293 took its place the same day (`decisions.md` 79), and the limits in this order were fitted again: `interface/README.md`, "Whose voice is it?". With it a child gets their own name in about two thirds of their lines instead of half.
- **From the planner, 31 Dec 2026:** the yes on the page is an addition of the planner's, and the owner has been told of it and why.
- **Found by the cold review of order 101, 1 Jan 2027:** one person could say yes and another the eight sentences, and he learnt the second by the first one's name. `learn` now takes the number of the voice that said yes. The limit is the lesson's own, 0.4, measured with two to five sentences against one that was said before them (the public recordings have no more). Nobody in those is related.

## Outcome

**He learns a visitor's voice and face by talking with them, and it's switched on** since the mind's half, order 101, was tried. How it goes and its figures are in `interface/README.md`, "A lesson by talking", and why in `decisions.md` 78 and 81. The real Claude has only had a pretend lesson, and the real lesson only a pretend Claude. Nothing of it has met a real microphone, camera or child.

## Verdict

<!-- Accepted or not, why, and what was checked. -->
