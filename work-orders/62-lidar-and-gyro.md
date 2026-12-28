# 62 — Reading the lidar and the gyro

Status: done
Component: Pi's side
Grade: opus
Size: L
Requires: none
Gate: owner review

## Review item

The owner, 28 Dec 2026, about what hardware found that nobody had planned:

> Yes please for order 1-4. […] I'm keen to write anything that can be written now before we order components so that we shake out incompatibilities.

## Goal

The Pi reads the lidar and the gyro and passes both to the Mac with good times on them, along with his wheels. That's everything that mapping needs from his body. It's built now against pretend devices that speak the real ones' language.

## Settled

**The gyro**

- **It runs in serial mode,** decided by hardware, 28 Dec 2026. It sends its angles and acceleration 100 times a second by itself, on one wire. The other mode, I2C, gives turn rates too, but this chip is known for I2C timing that a Pi copes with badly. Mapping needs his heading, and a
  rate can be had from two headings. Both modes are wired, so this can be changed without opening him.
- **`src/robin/braking_run.py` reads it already.** Use that, once.
- **GPIO17 goes high, then GPIO27 pulses low,** to choose the mode. Keep I2C1 off, because the gyro drives that wire.
- Its heading drifts slowly, and starts anywhere. So it's for how much he turned, and never for which way is north.

**The lidar, an RPLIDAR C1**

- 460800 baud, about 5,000 readings and 10 turns a second (maker). It's told to start and stop by messages: there's no wire for its motor.
- **It turns clockwise, seen from above.** Here left is positive, so its angles are the other way round.
- **Leave out what his struts hide.** `HARDWARE.md`, "Pi 5 header", has the three arcs. What's in them is him.
- **Stop its motor when he's parked.** It wears, and it whirrs just below his microphones.
- **It never turns unless his eyes are lit,** at least half open. The owner's decision, 28 Dec 2026: people should be able to see that he's sensing the room.
- A reading of 0 means that nothing came back. That's not the same as nothing there: black and shiny things and glass do it too.

**Both**

- **Every reading carries the Pi's steady clock,** from when it was taken. A turn of the lidar takes 0.1 s, and at full speed he turns nearly 6 degrees in that time, so it needs the time of its first reading and its last.
- **The card needs `uart2-pi5` and `uart3-pi5`.** Only `uart4-pi5` is switched on today.
- **Lost, they're faults** for the list, "lidar" and "gyro", like his other devices.
- **They stop nothing.** Every stop works without the Pi. Without them he only can't find his way.
- **Where people are in a room is private too.** Nothing is sent while he's asleep, and nothing is written down on the Pi.

## Your call

- **Whether ROS 2 goes on the Pi at all. Recommended: no.** Read both in plain Python, send them over the connection that he has, and let one adapter on the Mac turn them into ROS 2's messages. `decisions.md` 18 put ROS 2 beside this program, for its lidar driver
  and for sending. But the lidar's messages are simple, it's about 25 KB a second (*calculated*), and it would keep 659 packages off a card that's read-only and has to be updated. Order 65 runs ROS 2 on the Mac in either case. If you take it, amend decision 18.
- Whether this shares order 59's process. Recommended: yes if it still keeps to its 20 Hz, because the wheels' figures have to go with these.

## Escalate if

- Plain Python can't read the lidar without losing data in the emulated Pi, with his main program busy.

## Done when

- A pretend lidar and a pretend gyro on real serial ports, speaking the makers' formats, in a made-up room. He drives round it in simulation, and what reaches the Mac matches the room and his path.
- Bytes lost, bytes damaged, a lead pulled out and put back, the lidar's motor stalled: each is noticed, and no wrong reading gets through.
- The lidar stops when he's parked and when the program dies.
- Order 60's check knows both.
- `body/README.md` lists what to check on the real ones. `check`, `body-sabotage` and `try-card` pass.

## Do not

- Make maps here.
- Use either to stop him, or to overrule the safety controller.

## Notes

**From hardware, 28 Dec 2026** (from the model; not built). Forwards, left and up from the point on the floor midway between the driving wheels, in mm:

- **Lidar's middle:** -92, 0, 186. **Gyro:** -41, 0, about 123.
- So when he turns on the spot, the lidar swings on a circle of 92 mm. Mapping has to know that.
- Which way the lidar's 0 points isn't settled: the maker's drawing gives it, and the struts will prove it.
- Its supply is the Pi's 5 V, and must be measured at the lidar at the first start: at least 4.8 V, with 0.8 A as it starts.

## Outcome

28 Dec 2026, on Opus 5.6. Built, against pretend devices written from the makers' formats. How it works is in `body/README.md`, "What he senses around him", and why in `decisions.md` 44.

- **He drives round a made-up room, and the room can be drawn from what reaches the Mac,** with his wheels and the gyro: half of the points are within 15 mm of a wall, and 95 in 100 within 60.
- **No ROS 2 on the Pi.** It shares order 59's process, which still keeps its pace.
- **Its dense mode, not the plain one,** because only that has a checksum.
- **Damaged and lost bytes, a pulled lead, a stalled motor and silence** are each noticed, and none made a wrong reading.
- **It also has what 59 left:** `pixi run braking` starts each stop on the floor and fetches its recording.
- **For the owner:** he can't look round with the lidar unless he may drive.
- **Its review** found seven things, all mended: above all, what was on its way when his eyes closed could still have left, and Ctrl-C on the Mac didn't stop a run that was being recorded.
- **Hardware:** no part is missing. What to check on the real ones is in the README.

## Verdict

The owner has read its report and raised nothing, 28 Dec 2026.
