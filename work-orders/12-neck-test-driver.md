# 12 — Drive one neck servo through the neck test

Status: done
Component: Head controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

From the hardware side, 24 Dec 2026. The neck joint is tested before the rest of the head is bought:

> Nods ±35°, rolls ±20° and turns ±120° without binding, 500 times, carrying 250 g.

One real servo does all three in turn. Printed blocks stand in for the other two.

## Goal

A small program that moves one XL330-M288-T back and forth between two angles a set number of times,
and records what it felt. It's the first code that talks to a neck servo, so the servo's messages
should be reusable by order 06.

## Settled

- **Never without the limits in `HARDWARE.md`, "Head":** current-based position mode, 600 mA, PWM limit
  about 360 of 885. Set them, read them back, and refuse to move if anything differs.
- Start slowly, and always from the servo's present position, never with a jump.
- **Stop and go limp** on any of: at the current limit for 1 second, more than 10° from where it should
  be for 1 second, an error from the servo, or Ctrl-C.
- After a stop it stays stopped until a person starts it again.
- Angles are at the head. For turning, the servo's angle is the head's. Nod and roll go through a rod
  and an arm: hardware will supply both curves from the 3D model, and until then the angles given are
  the servo's own.
- No hardware has been bought. Build it against a simulated servo.

## Your call

- What it runs on. Recommended: the RP2350-Zero that the head will use, commanded over USB from a Mac.
- Ease in and out of each move. Recommended: 2 seconds from end to end for nod and roll, 4 for turning.

## Escalate if

- The servo's own protocol can't confirm a limit after writing it.

## Done when

- Against the simulated servo, tests show 500 movements, and each of the stops above.
- Each run writes a file with its settings, each movement's peak current and error, and why it ended.
- `pixi run check` passes.

## Do not

- Wait for the bench tool (order 11). A person starts this program and stays with it.

## Notes

**From hardware, 24 Dec 2026.** The servo is on GP4, GP5 and GP6 of the RP2350-Zero, as in `HARDWARE.md`,
"Head controller pins". This test is also the first trial of that one-wire connection, so count and
record communication errors.

**From hardware, 24 Dec 2026, after the program was finished.** Answers to the four requests in `MESSAGES.md`:

1. **Switch and supply:** agreed, as in `HARDWARE.md`, "Head controller pins". The board is fed after the
   switch, so with USB unplugged one switch cuts both. With USB in, the board stays awake and sees the
   servo go silent.
2. **Centring:** a loose servo can be centred with the program as it is, before anything is screwed to it:
   `turn --low -5 --high 5 --seconds 0.5 --times 1` ends at 2048 and goes limp. A `centre` command that does
   the same would be clearer.
3. **Curves:** in `HARDWARE.md`, "Nod and roll: servo angle against head angle". **Please change the
   defaults:** nod runs from -52.6 to 52.0 at the servo and roll from -36.2 to 38.0. At today's -35 to 35 the
   head would only nod about 24° each way, and -20 to 20 would roll it about 11°, and the test would pass without reaching the ends, where binding
   is likeliest. Best of all, take angles at the head and convert.
4. **"500 times"** means 500 there and back, for each of the three. As built.

Also: a finished run ends limp, so a person holds the head as it stops. That goes in the build steps.

**From hardware, 25 Dec 2026.** The turning clutch is gone, so its check is replaced. No change to the program is
needed.

- **Limp:** twist the head by hand 20 times each way, pulling 45 mm from the middle with the luggage scale, up to
  10 N. Note the pull at which it starts to turn.
- **Running:** grab the head a few times during a `turn` run. It should end as `held` or `astray`.
- **Pass:** no clicks or skipped teeth, and the head still comes back straight.
- **The test now carries 350 g, not 250,** to match the drawn head.
- **Pinching:** no gap that closes under power presses with more than 10 N on the scale.
- This test proves the one-wire bus for one servo only. Three servos on the full-length lead come with the head
  on the bench.

## Outcome

Done 24 Dec 2026, by one agent on Opus 5.6 (the Grade says sonnet). `head-controller/README.md` says how to
run it, what it promises and what isn't known yet.

- **Runs on the RP2350-Zero,** started and recorded from a Mac, as recommended. The servo's messages are in
  `head-controller/core/dynamixel.*` for order 06, and match the maker's worked examples.
- **All three joints finish 500 times against the simulated servo.** "Times" means there and back, so each
  run is 1,000 movements. Each stop has a test, and `sabotage` shows that each test can fail.
- **"Escalate if" didn't fire:** every limit can be read back after writing.

Decided along the way:

- **Three stops the order didn't list:** the Mac going quiet, contact with the servo lost, and a limit
  found changed after switching on.
- **A movement isn't over until it arrives.** As first written, a jammed joint was let off by the next
  movement before its second was up, and the run ended "finished".
- **"At the current limit" means 540 mA or more,** 90% of it, because readings wobble. A guess.
- **It also goes limp when it finishes,** in the middle of its range.

`/code-review` found four real faults, all fixed with a test each: the first movement could far exceed the
run's own speed; the program promised "limp" when a dead board leaves the servo holding; the board could
drive on without any readings; and a wrong servo ID locked the board until it was reset.

Afterwards, from hardware's answers in the Notes: the defaults for nod and roll now take the head to its limits.
Before, a run would have nodded it only 24 degrees each way and passed. A test holds the defaults to hardware's
formula. `centre` is new. Angles are still given at the servo: the conversion belongs in the head's own
firmware (order 06), and a second copy here wasn't worth it.

`check`, `sabotage` and `neck-firmware` pass. The firmware has never run, on a board or in an emulator.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
