# 56 — Knowing a face

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 50
Gate: owner review

## Review item

The owner, 28 Dec 2026: "the face recognition proposal is good and I would like to combine voice and face recognition to be more confident of identity of who is speaking and who is in the room".

## Goal

Given a picture, the Mac says whose faces are in it and how sure it is, or that it doesn't know. It's measured on the household's own photos before anything uses it.

## Settled

- **A ready-made model compares faces, on this Mac, with no network.** Nothing is trained, and it's never Claude, who won't name anybody from a picture.
- **The photos, and the numbers made from them, stay on this Mac, in neither repository.** Recommended: a folder of its own beside the record, readable only by the owner's account. Tests use pretend numbers, or faces that are free to use and of nobody here.
- **Only somebody whom an adult has enrolled is known.** Each person is told what it's for in simple words, and is free to say no, a child too. An adult can delete anybody, photos and numbers both. A visitor is asked first, and a visiting child's own parents are.
- **A face that isn't known is "not known", and nothing about it is kept.** No guess at anybody's age, mood or anything else from a face.
- **No name, age, count of children, or photo comes into this repository.** Results are given for the household as a whole.
- **The licence must allow this use.** Several well-known face models are for research only.

## Your call

- The model. **Its name, licence, source and size go to the owner before it's downloaded.** Recommended to look at first: SFace, with YuNet to find the faces, both from OpenCV's collection. Check their licences and what they were trained on.
- How many photos to learn from. Recommended: 20 to 30 each, of different days and light, and all the rest to test on.
- How a folder is read. Recommended: one folder for each person, as Apple Photos exports it. Drop pictures with several faces, and ones where the face is too small, and say how many.

## Escalate if

- Somebody doesn't want to. Then stop, for that person.
- No model's licence allows it.
- He takes one child for another more than 1 time in 100 at any setting that still gives a name half the time.

## Done when

- **The bar, fixed on 28 Dec 2026,** on photos that weren't used for learning and from other days, for each person separately, with at least 100 each where there are that many:
  1. when it gives a name, it's right at least 99 times in 100;
  2. it gives one at least 7 times in 10;
  3. a child is taken for an adult less than 1 time in 1,000, or as few as the photos can show;
  4. somebody who isn't enrolled is given a name less than 1 time in 100, on at least 500 faces of other people.
- The same is reported for photos of a year or more ago, because children change.
- **It's said plainly that photos aren't his view:** he looks up from about 40 cm, in poor light, at faces that are turned away. That's measured in order 57, with his own cameras.
- A test shows that deleting somebody leaves nothing of them, and that nothing here can send a picture or a number anywhere.
- A sabotage rule for each new rule, `interface/README.md` says what is built, and `pixi run check` passes.

## Do not

- Use it in him yet: that's order 57. Or let a face unlock anything.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

**From the interface's chat, 28 Dec 2026.** The photos were read from the household's own library by the owner's request, on this Mac. Of the names on them, nearly all are the photo program's guesses. The owner has confirmed AuraFace. Everybody was asked, agreed, and has been added. The trial's photos are deleted, and `interface-from-photos` makes them again in a minute.

## Outcome

**Built. On photos it clears the bar for the household, and it isn't clear for strangers.** The figures, and what they don't show, are in `interface/README.md`, "Faces". The model is AuraFace, with YuNet to find the faces: `decisions.md` 41.

## Verdict

Accepted by the owner, 29 Dec 2026: "I'm happy with the face results." Strangers are tried again in order 57, with real visitors. The owner is asking whether there are better cameras of the same shape, though these would do.

<!-- The planner: accepted or not, why, and what was checked. -->
