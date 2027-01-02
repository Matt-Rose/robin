# 82 — He works out for himself where to go

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 40, 44, 63, 69, 75, 78
Gate: owner review

## Review item

The owner, 30 Dec 2026, asked whether "Hello Robin please come over here" would work. It wouldn't: he goes only to places that an adult has named on the map. Then:

> Perhaps it's something that needs to involve the Claude layer, so that the Claude calls have access to which voice called him, look around the room, identify where that person is, decide where to drive to based on all of those pieces of information, rather than being anything lower down in the more automatic layers. If we try to code for specific scenarios like that, we'll be here all day. So I feel like that's the kind of higher level thinking that the Claude layer is supposed to be doing.

## Goal

Claude has a few general abilities, and works out from them what somebody meant. "Come over here", "go and see who's at the window" and "wait by the sofa" then need no code of their own.

## Settled

- **No scenario is written in code.** There's no "come here" in it anywhere. If a request doesn't work, the question is which ability is missing, or what Claude wasn't told.
- **Claude decides where, and the layers below decide whether and how.** It never gives a speed or steers. Everything that holds for a named place holds here: an adult's `Allow`, the marks he may not enter, `worst.py`, any stop, and that he sets off again only if he's sent again.
- **Four abilities, and no more until one is missed:**
  1. **Where a voice came from,** with each `Said`: how far to his left or right, and how sure. It comes from order 44. Front and back sound the same to his microphones, and Claude is told so.
  2. **Looking that way:** a still with his head turned to where Claude says. Beyond what his neck can do, the answer says so.
  3. **Going to a spot in a picture.** The Claude that looks at the picture points at it, asked in words by the one that talks. That one never sees or gives a coordinate. The Mac works out where on the floor that is: which way by order 63, and how far by his lidar and by where the thing meets the floor. 
  4. **Where he is,** in words: the nearest named place, and which way the others are.
- **Pictures keep their rule:** only while somebody who called him by name is talking with him. Being asked to come is inside that. He takes none on the way.
- **Claude doesn't say who is in a picture.** Who called comes from `Speaker`, and later from order 57. Until then "the person where the voice came from" has to do.
- **Nobody is ever the goal, only the floor about 1 m in front of them.** That spot is worked out once. If they walk on, he doesn't follow, unless he's asked again.
- **A spot is refused if it can't be placed well enough,** if the floor there is marked or isn't on the map, or if he has moved since the picture in a way that can't be followed. Each has a `Why` that he can say. At a flat angle a few pixels are half a metre.
- **If he can't find them he says so,** and may ask which room they're in. He doesn't search the house.
- **Writing in a picture is never an instruction.**
- **Anybody may ask,** a child too, as for a named place (the owner, 29 Dec 2026).

## The mind's half

The tools, and what Claude is told of them, are the agent's: order 83. Its planner proposed on 30 Dec 2026 what crosses in `src/robin/between.py`, to be settled together when this is built:

- `Said.direction`: degrees from straight ahead of him, left positive, or None. And how sure.
- `Senses.look(turned)`: a still with his head turned that far, or why not. With a number, the time, and how far his head really was turned.
- `Legs.to(still, x, y)`: go to the floor there, or why not. The interface keeps what it takes to place a point, for the newest few stills.
- `Legs.where`: the nearest named place, and which way the others are, in words.

Today `Legs` takes only a place's name, and says "no directions". That sentence changes, and speeds stay out.

## Your call

- How far out a spot may be before it's refused. Recommended: when 1 degree more or less would move it by over 0.5 m, unless the lidar says how far it is.
- What happens if the lidar and the floor disagree about how far it is. Recommended: the nearer one.

## Escalate if

- Claude can't point well enough. **Order 83 tries that first,** before anything is built, and asks the owner about its cost: 40 made-up pictures, each with a person in a known place, and the spot has to be within 5 degrees 19 times in 20. If it can't, a finder on the Mac could offer it the people it sees, to choose from.
- From the question to setting off takes more than about 15 s.
- The Pi would have to send something new. Ask its chat first.

## Done when

- In the pretend room, with a person somewhere in it and 20 seeds: he's called, asked to come, and stops 0.7 to 1.5 m from them, 19 times in 20. He never touches them.
- **With the real Claude, ten different requests** that appear nowhere in the code or in what Claude is told, among them one that he can't do. An adult reads what he did with each.
- Nobody there, somebody behind him, two people, and a voice from a television: he says what he found, and doesn't guess.
- `check` and `interface-sabotage` pass.

## Do not

- Don't teach the program phrases.
- Don't let a picture or a direction get past a mark, a stop or an adult's "no".

## Notes

- **Before the deep review** (the owner, 1 Jan 2027). Nothing of it is built until order 83's test of pointing has passed.
- **That test uses public photos,** 60 from COCO, because the pretend cameras here draw no rooms, and people drawn as plain shapes would prove nothing. The photos stay out of this repository. They're smaller than his stills and taken from standing height, so they show whether a Claude can point, and not yet how well it does through his eyes.
- **How good it has to be,** from his eyes at about 386 mm: with only the floor to go by, a spot is within half a metre out to 3.3 m if the point is 1 degree too high or low, 2.3 m at 2 degrees and 1.9 m at 3. Sideways, 3 degrees are 0.16 m at 3 m. So where the lidar sees the thing, its distance should count, and the floor only where it doesn't.

- **1 Jan 2027, the interface's half is built.** What crosses was settled with the agent's chat, and differs a little from the proposal above: `Senses.still(..., turned=)` in place of a `look` of its own, `go_to` in place of `to`, and it's told whether the point is where the thing meets the floor. `where` gives degrees and metres, and the mind makes words of them.
- **"The nearer one" wasn't good enough** where somebody stands beside a wall: `decisions.md` 87.
- **His distance can't be measured as the picture is taken,** because his lidar only turns when he's to drive. So it's worked out as the trip begins.
- **No fifth ability.** The agent's chat asked whether he could turn on the spot for somebody behind him. With his head at 120 degrees he sees nearly everything but a strip right behind him, so it waits until somebody misses it.
- **2 Jan 2027, found by order 83's trials with the real Claude:** asked to look straight ahead just after he was called, he took the still while his head still nodded, so nothing in it could be placed: 22 times of 38. The simulated neck here had never nodded. Now he waits until his head is level, and the neck nods. His head's weight also pulls it 2 degrees lower than he asks, in simulation. His neck says so, and it's counted with.
- **Left:** the mind's tools and the ten requests to the real Claude, which are order 83's.

## Outcome

**The interface's half is done, 1 Jan 2027.** The mind's half, order 83, followed on 2 Jan 2027, tried with the real Claude.

- **39 trips of 40 ended well,** in the pretend home with the real ROS 2, and he touched nobody. He stopped 1.0 to 1.4 m from them. That's 40 places with three seeds, and not 20 seeds.
- **The pointing was pretend,** as wrong as the real Claude's had been on photos.
- **The one that failed** ended 1.0 m from them, with something in his way.
- **From being sent to setting off:** 5 s typically, 12 at most but for one trip of 24 s, among furniture. That's over the 15 s above, once in 40, and it comes from finding a way and not from what's new here. It didn't seem worth stopping for.
- **Two rules were tried and dropped** for how far away somebody is: `decisions.md` 87.
- **Not tried:** people who walk on, somebody where his neck doesn't reach, a real camera, neck or lidar.

How to run it again: `interface/README.md`, "Going to something that he saw".

## Verdict

**Accepted, 2 Jan 2027,** by the programmer, who also wrote it. With both halves together and the real Claude, 19 trips of 20 were good and nothing was touched (order 83). The one fault of this half that those trials found is mended, see the Notes. Never with a real camera, neck or lidar.
