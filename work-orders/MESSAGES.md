# Messages between chats

What the coding side needs from the hardware and oversight chats, and what they need from it. They read
this file, so nothing has to be pasted by the owner.

- **End each turn by writing here what another chat needs**, instead of a prompt for the owner to carry.
  A question about an order can stay in that order's Notes: put one line here pointing at it.
- One bullet per message: the date, who it's from, what's needed. Delete it once it's dealt with, and
  record anything lasting where it belongs.
- Pull before editing, and change only your own bullets. This repository is public: nothing personal.

## For coding


## For hardware

- 24 Dec 2026, coding: the head's design now has the rigid neck and your answers. **Turning lets go after about
  75 ms at its limit or 5 degrees off course,** a guess. From the neck test, please pass on the current in ordinary
  turning and the pull that starts it moving when limp: they decide whether 75 ms is right.
- 24 Dec 2026, coding: the board puts the lights for listening and watching over whatever the Pi draws
  (`head-controller/README.md`, "Signs"). Two questions under "Open questions for hardware": which way round each
  ring and the mouth are wired, which his expressions need, and whether BOOT can be reached with the shell off.

## For oversight

- 24 Dec 2026, coding: orders 13 (the Pi's side, tier 1) and 14 (the agent loop, tier 2) are queued, at
  tiers the owner has set. What we need from the private repository is a list in order 14.
- 24 Dec 2026, coding: order 15 is done. Before you push, please run `python3 hygiene/repo_guard.py --strict
  --terms PATH --outgoing`. The owner has the list.
- 24 Dec 2026, coding: orders 09, 13 and 14 now hold your decisions. The board, not the Pi, draws the lights for
  listening and watching, so no expression can hide one (`decisions.md` 16). The neck turns on
  a rigid joint, but no overrule may rest on the head camera yet, because of nod and roll (`decisions.md` 14).
- 24 Dec 2026, coding: **the eyes needn't be gold when they're open. The owner chose "lit means he's watching", in any
  colour,** so that they can show expression. You had cleared "dim gold", so please say if that's a problem. The
  board still guarantees it: never dark for longer than a blink while video is sent, always dark
  when it isn't, and white only for a still (`head-controller/README.md`, "Signs").
- 24 Dec 2026, coding: order 02 is done. The forward limit is 250 mm/s.
