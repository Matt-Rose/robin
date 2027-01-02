# 96: His head goes down as soon as an adult turns him off

Status: done
Component: Pi's side (tier 1)
Size: small
Requires: none. The agent's chat then sends the message, in a change of its own

From the owner, 31 Dec 2026, through the hardware chat. He asked if Robin's head flops when he sleeps, and
said yes to lowering it as soon as an adult turns him off.

## Goal

His head goes gently to rest before somebody reaches for his switch. Without power the neck's servos go limp at once, and from anywhere below 14
degrees of nod up his head falls forwards. There's a padded stop for that now (`HARDWARE.md`, "Head"), but it's better not to need it.

As it is, his head stays up for 10 minutes after he falls asleep, or until the Mac has been gone for 60 s (`neck.py`: `HOLD`, `AWAY`). So
an adult who turns him off on the page and then goes to the switch is likely to find it still up.

## Settled

- **The Mac says that he's off for now, and he goes to rest at once,** as he does before he shuts down with an empty battery (`leaving` in `neck.py`). His goodbye is finished first.
- **He goes on resting until he's next called.** Nothing else about falling asleep changes: after an ordinary conversation his head stays up for its 10 minutes.
- **If the message is lost,** the 60 s without the Mac still do it.
- Rest waits while somebody has just moved his head, as now.

## Your call

- **What carries it.** Recommended: a message of its own in `wire.py`, sent once his last words are out, and not a `sleep` with a new meaning.
- **Whether the Mac hears that his head is down.** Recommended: yes, if the head's status says so already, so that the page can say that he may be switched off now.

## Done when

- In simulation the head is at rest and limp within a few seconds of the message, from every corner of its range.
- Tests show that it isn't taken for an ordinary falling asleep, and that a call wakes him as before. Breaking either on purpose is noticed.
- `check` and `body-sabotage` pass, and the agent's chat is told in `MESSAGES.md` what to send, and when.

## Not covered

Somebody who uses the switch without the page, or a power cut. That's what the stop is for.

## Notes

- **A message of its own, `rest`,** as recommended. It includes falling asleep, so that one can't arrive without the other.
- **The Mac hears that his head is down** already: `pose` says `limp` for each joint, asleep or awake. Nothing was added for that.
- **Being sent for a drive ends it too,** and not only a call, because he holds his head up while he's out.
- The version of the messages went from 11 to 12.
- **The Mac's side is in,** 2 Jan 2027 (interface): `Senses.stop(off=True)` sends `Rest` to every body, and `living.py` says so when an adult has turned him off. Tried with a simulated body. Left for after the deep review: "you can switch him off now" on the page.

## Outcome

Done, 2 Jan 2027, on the Pi's side. His head is at rest and limp 1.2 to 2.1 s after the message, from all eight corners of its range, and where it
balances. Ordinary falling asleep leaves it up. He says his goodbye to the end first. A call wakes him as before, and during his goodbye it
keeps his head up. Six broken rules are new, and all are noticed. `check` and `body-sabotage` pass: 578 of 578 with the control row, in two parts, because the Mac was needed for
something else in between. Only in simulation: how a real head comes to rest isn't known.

**The Mac sends it since 2 Jan 2027.** What it has to send, and when, is in `body/README.md`, "What the Mac must do", and the agent's and the interface's
chats have been told.
