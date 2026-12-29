# 78 — He finds his way, in the real program

Status: done
Component: Interface
Grade: opus
Size: L
Requires: 65, 77
Gate: none

## Review item

The owner, 29 Dec 2026, asked what still has to be built. Order 65 showed in a trial that he can find his way, and nothing put that into his program, though order 69 needs it. The agent's chat agreed on the same day that this order was missing.

## Goal

Somebody tells him to go to a place by its name. He goes there, or says why he can't.

## Settled

- **What order 65 tried is used as it stands:** `way.py`, `interface/way/` and its settings. `interface/README.md`, "Finding his way: the trial".
- **The safety controller still decides whether the wheels turn.** Nothing here loosens a limit, and nothing here makes him wander: he goes only where he was sent.
- **Anybody in the room may send him, a child too** (the owner, 29 Dec 2026: "I'm ok for children to ask him to move around. They'll love that."). The mind writes down who did, as far as it knows. **But he drives only once an adult has given `Allow`,** and that lasts until he's switched off.
- **No words can ever give `Allow` or `Clear`,** also after order 42 (`body/README.md`). They come from an adult who has signed in to the page. `Clear` is only offered once they've said that they have looked.
- **Anybody may stop him, a child too.** The mind calls `stop()` by a rule of its own as soon as the words come, with no label and without Claude.
- **His name stops him as well.** His ears shut after a minute without a word, although he drives on (`decisions.md` 50). So if he's called while he's on his way, the wheels stop at once on `Woken`, before the mind has heard anything. He goes on only if the mind says `go` again. The page has a stop too, and the button on his back always works.
- **After any stop he doesn't set off again by himself** (`body/README.md`, "Driving").
- **When he's lost he stands still and says so.** `Plan.knows` decides it, and ROS 2 doesn't notice by itself. The same if ROS 2 stops answering: his last request runs out after 0.28 s.
- **Each floor is a map of its own,** and he can't use stairs. His lidar can't see a step down, so an adult marks where he may not go. The marks are for finding the way, and his drop sensors remain what stops him.
- **A map is a plan of somebody's home.** Maps, marks and the names of places are kept beside his record, for the owner's account only. None is in this repository, a log or an error message, and tests use invented ones. Claude is given the names, and never the map.

## What crosses to the mind

For `src/robin/between.py`. Agreed with the agent's chat on 29 Dec 2026.

```python
class Why(StrEnum):
    """Why he isn't going, or didn't arrive. The mind puts it in his own words."""

    NO_MAP = "he has no map of this floor"
    LOST = "he doesn't know where he is"
    NOT_ALLOWED = "no adult has said that he may drive"
    BATTERY = "his battery is too low"
    STOPPED = "something stopped him, and somebody has to look"
    IN_THE_WAY = "something was in the way, and he couldn't get round it"
    TOLD = "somebody told him to stop"
    CALLED = "somebody called his name"
    PAGE = "an adult stopped him from the page"
    BUTTON = "somebody pressed the button on his back"
    BROKEN = "a part that he needs for driving isn't working"


@dataclass(frozen=True)
class Going:
    """How it goes. At each change, and never more often."""

    place: str  # one of `places`
    there: bool
    why: Why | None  # None, and not there: he's on the way


class Legs(Protocol):
    """All that the mind may ask of his wheels. No speeds, and no directions."""

    def places(self) -> Sequence[str]: ...

    def cant(self) -> Why | None:
        """Why he can't go anywhere now. None: he can."""
        ...

    def go(self, place: str) -> Why | None:
        """None: he's on the way. KeyError, if there's no such place. The mind has
        already decided to."""
        ...

    def stop(self) -> None: ...
```

- **The mind is given one as it's built, and has `went(going)`,** which is called for each `Going`.
- **`Why` is a fixed list,** so that nothing from ROS 2, and nothing about the home, reaches Claude by accident.
- **For the agent's side:** one tool, with the places as its choices, and what he says on the way, on arriving and on giving up.

## From the page to him

The pages are a program of their own. Agreed with the agent's chat, which writes the `Desk` side:

- **Stop, `Allow` and `Clear` go straight to his program, over a local socket.** It's in a folder that only the owner's account can open, and his program takes nothing from it but those three. Both ends are the interface's, so a stop waits for no record, no mind and no Claude. **It takes 1 s at most from the press to his wheels being told 0,** and a test measures that with the record locked and the Mac busy.
- **`Allow` and `Clear` are sent only for somebody who's signed in as an adult,** and the page checks that at that moment.
- **"Go" is asked through `Desk`,** as `go(by, place)`, because the mind does the sending, and writes down who asked. It looks for one about once a second, and drops one older than 30 s (a guess), so that he never sets off long after somebody asked.
- **A `go` from before a stop is never carried out after it,** also one that's still waiting in the record.
- **Every stop reaches the mind through `went`,** and says whether it was a word, his name, the page or the button. Otherwise the mind would think that he's still on his way.
- **If his program doesn't answer, the page says so in big letters,** and says to press the button on his back. It never looks as if he had been stopped when he hasn't.
- **Who allowed him to drive, and who cleared a stop, is written down through `Desk` too, afterwards.** That never holds either up, and if it can't be written the page says so.

## Your call

- How he's walked round for the first map. Recommended: an adult steers him with `drive-by-hand`, and the plan grows on the screen.
- How places are named and marks are drawn. Recommended: on the adults' pages, on the plan. A page that shows it asks for a recent sign-in.
- How he knows where he is when he starts. Recommended: from his charger, whose place is on the map, and otherwise an adult shows him on the plan.
- When ROS 2 runs. Recommended: only while he may drive, for the memory.

## Escalate if

- With his hearing, voice, faces and mind it leaves less than 3 GB of the Mac's memory free.
- Something needs a new message from the Pi. Ask its chat first.

## Done when

- In the invented home, mapped and named as an adult would do it, he's sent by a `Legs` call and arrives 19 times in 20, over at least 40 trips.
- Tests: each `Why`, from its cause. A stop in the middle of a trip, by word, by name, by page and by button, after which he stays where he is. ROS 2 killed in the middle of a trip. A wrong idea of where he is.
- Tests: nothing that's said can give `Allow` or `Clear`. His name, said while he's on his way, stops him before the mind has heard a word, and he stays there. A stop from the page takes 1 s at most, also when the record is locked. A `go` that was waiting when he was stopped does nothing.
- A marked place is never entered, in all of those trips.
- Nothing about the home is in a log, an error message or a `repr`.
- Each new rule has a line in `interface/sabotage.py`, `interface/README.md` says what is built and how to make a map, and `CLAUDE.md`'s status row is right.
- `pixi run check` passes, and doesn't need ROS 2.

## Do not

- Let him set off without having been asked, or follow somebody. Those are for later.

## Notes

**It needn't wait for orders 73 to 75.** Until 75, he keeps asking for the way under a low table and is stopped short of it, as order 65 left him.

## Outcome

**He goes where he's sent by name, in simulation: 53 trips of 54,** with the real ROS 2, 30 of them with moved chairs and somebody walking. The one that failed said why. He never entered the marked half of the hall, and touched nothing.

- **What a trip is, how to make a map, and the figures:** `interface/README.md`, "Finding his way". Why: `decisions.md` 58.
- **Added to what crosses,** agreed with the agent's chat: `Going.place` is "" for a stop while he wasn't going anywhere, `Order`, and `go` and `drove` in `Desk`. `RealDesk` refuses both until order 40, and the page says so.
- **Found on the way:** the Mac's `sleep` also ends his being out, so the end of a conversation would have stopped him. It's held back until he's there.
- **Left to order 40:** giving `HisSenses` its `legs`, with `navigate` from `navigator.py` and `Maps` beside the record.
- **Never tried:** the window of `interface-map`, by a person. Its map-making was, with a pretend one steering. And nothing of it with a real body.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
