# 104 — Whatever he has learnt goes into the copies

Status: queued. After the deep review
Component: Agent, with a small part for Interface
Grade: opus
Size: M
Requires: 72, 97
Gate: none

## Review item

The owner, 2 Jan 2027, asked about voices and faces (order 97): yes, they're backed up, sealed. And as a rule: "In general anything learned that we can't reproduce from the repo", if it would be wanted again after a catastrophic loss of data. It replaces order 97's "Not copied, as before: … the map", and the rest of that order stands.

## Goal

If the Mac is lost, one command puts back everything that he or the household would have to teach, measure or set up again, apart from keys.

## Settled

- **The rule:** was it learnt, measured or set by somebody, can't it be made again from this repository, and would anybody miss it? Then it's in the sealed copies.
- **By that rule these are missing today** (hardware's reading of the code, 2 Jan 2027, at 3c2012d):
  - **The maps,** `*/home.yaml`, `home.pgm`, `floor.json` and `here`: the names of places, where he stands, and above all the marks at the stairs, which his lidar can't see.
  - **What was measured on the real robot:** each eye's lens (`~/.config/robin/lenses`), and what `robin.toml` holds about how his parts were built in, such as `lidar_front` and `gyro_left`.
  - **The wake word,** `hello_robin.onnx`, which was trained once, took paid credit, and isn't in this repository.
- **A map is a plan of somebody's home,** so it's never outside the seal, not even on the way, and never in a log or an error.
- **Never in a copy:** keys, passwords, the Wi-Fi's password, sounds and photos. `robin.toml` lies beside keys, so take its named values and never the folder.
- **What an adult deletes goes from the copies too,** as with a voice or a face. That holds for a floor that's taken away as well.
- **Put back, a map counts as old.** Somebody may have moved house or furniture. He drives by it only once an adult has allowed it on the page, as after any start.
- **A file that can't be read never costs the night's copy.** As in order 97.

## Your call

- Whether these travel as the numbers for voices and faces do (`beside.py`). Recommended.
- The private folder is a repository of its own, so what it holds is off the Mac once it's pushed. But the pages change its settings. Does a change made there ever leave the Mac? If not, take the settings along.
- Anything else that the rule catches. Look through what's in his folder and in `~/.config/robin`, and give each thing a yes or a no with its reason, in `agent/README.md`, "If the Mac is lost".

## Done when

- A test: he has a map with places and stairs, and a measured lens. The Mac is lost, he's put back in empty folders, and has all of them, the stairs' marks included.
- A test: nothing that's a key or a password is in a copy, with such a file beside each thing that is.
- Tests: no map, a damaged one, and a copy from before this order.
- A sabotage rule for each rule above that a program can break. `pixi run check` passes.
