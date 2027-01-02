# The body's program: the Pi's side

The program on the body's Raspberry Pi 5. It lets the agent on the Mac hear, speak, see and move the head, and it
decides when sound and pictures may leave. A second, small program passes on where to drive, and the safety controller
decides whether the wheels may turn.

**Status: all of it is built, in simulation. Nothing has run on a Pi.**

- **Built:** when he listens, the gate, the connection and both its ends, going quiet when something goes away, his face,
  how he holds his head, and saying what the Mac gives him to say. It runs against the head controller's real decisions and over real TLS on a Mac.
- **Built, but not tried live:** the fake body to talk to ("Trying him on a Mac"). It works with made-up devices. Nobody has talked to it yet through a real microphone and camera, so whether those work, and the delay with them, are still unknown.
- **Built, but never with the board:** the sound card and its chip (`sound.py`), and his ears and the wake word (`wake.py`). They run
  against pretend devices, and the wake word program on speech that the Mac makes. No real voice has been tried.
- **Built, but never with a real camera:** his eyes (`eyes.py`), and the few of Linux's camera calls that they need (`v4l2.py`). The first runs
  against a pretend Linux. The second has also run on a real Linux kernel, with the kernel's own test camera.
- **Built, but never on a Pi:** the card (`body/system/`), and the program that starts it all (`start.py`). The card has only started in an
  emulator, with Debian's kernel. His tests pass on Linux too, not only on a Mac.
- **Built, but never on a Pi:** updates (`body/system/updater.py`, `update.py`, and `versions.py` for the Mac). They've only run in the same emulator.
- **Built, but only with the simulated safety controller:** driving (`drive.py`), and a way to drive him from the Mac's keyboard.
- **The Mac's side of it all** is the agent's and the interface's: `agent/README.md`, "In his body", and `interface/README.md`.

`pixi run check` includes its tests, `pixi run test-all` adds 3,000 random runs, and `pixi run body-sabotage` breaks each rule to see
that a test notices. *Guess* marks a number that waits for the bench, and *maker* one from a datasheet or maker's page.

## Who does what

| The Pi | The Mac |
|---|---|
| Listens for his name, and nothing else, until it hears it | Turns speech into text, thinks, makes his voice |
| Decides whether sound or a picture may leave, piece by piece | Asks for eyes, a still or more time. Can't open the ears |
| Draws the face from a description of a look, and blinks | Chooses the look |
| Passes on where to turn the head, and handles being grabbed | Chooses where to look |
| Plays his voice, and stops at once when interrupted | Keeps everything that has to last |

One plain Python program, `src/robin/body/`, and a small one beside it that drives ("Driving"). The main one works with the head link that exists already (`head_link.py`). One loop makes
every decision. Threads only fetch sound and pictures and run the wake word, so nothing slow holds up the
head's 25 commands a second. The loop reads the head's answers every 10 ms. If it stalls for 120 ms with something on its way
to the Mac, one more small thread, the deadman, cuts the connection. The program locks the head's port, so a second copy can't start.

## When he listens

| State | What leaves the Pi | How it ends |
|---|---|---|
| **Asleep** | No sound. Pictures only while he's out: see below | His name is heard, and the Mac is connected |
| **Waking** | Nothing yet. The ears' light has been asked for | The light is confirmed, or 1 s passes and he goes back to sleep |
| **Awake** | Sound. Video or a still if the Mac asks, each once its own light is confirmed | Any of the lines below |

He goes back to sleep when:

- the Mac says so;
- the Mac hasn't said `stay` lately. Each one buys at most 30 s, and waking gives the first 10;
- **nobody has spoken for 60 s,** whatever the Mac says. That ends his listening. If he's driving he goes on ("When he's out"). The Pi judges that itself, from the sound chip's own
  speech detector;
- the Mac, the Wi-Fi, the head or the microphones go away.

**Only his name opens the ears.** The Mac can't, so he can speak first but can't hear the answer unless someone
says his name.

**The words straight after his name** would be lost while the light comes on, as in "Hello Robin, what's the time?" In
the simulator the light is confirmed 65 ms after it's asked for, 108 at worst, and the wake word program takes
longer than that to be sure (*guess:* 0.2 to 0.5 s). So the Pi holds sound in memory from the end of his name,
2 s at most, and sends it once the light is confirmed. If the light doesn't come, it's thrown away. Nothing
from before his name is ever sent. The owner agreed, and offered longer (`decisions.md` 17). It wouldn't help yet: the wake
word's 0.5 s and the light's 1 s limit fit inside 2 s. If the bench shows otherwise, it may go up to 5 s.

**To close,** the Pi stops sending, waits for what it has already sent to go, and only then drops the light. If the
light goes first, it cuts the connection and throws away whatever hadn't left.

### When he's out

He may drive although nobody is talking to him: when he has somewhere to go, or in the middle of hide and seek. So **driving and listening are kept apart** (the owner, 28 Dec 2026).

- **He's out from the first `drive` that asks him to move,** if an adult has allowed driving and nothing else speaks against it. He may be asleep. Then the Mac opens an eye with `eyes`, and only when people can see its light does he move. `Wheels.waits` says "his eyes are dark" until then.
- **While he's out he may use his cameras,** for video and stills, each with its light as always. His head is held up, and the lidar may turn.
- **It never opens his ears.** Only his name does, and their light is dark until then. So the Mac can't know whether somebody spoke.
- **It's over once his wheels have stood still for 20 s,** whatever the Mac says, and at once when an adult says no, the Mac says `sleep`, his battery is low, or the Mac, the Wi-Fi or his head goes away. Then his eyes close, unless he's awake.
- **`arm` doesn't send him out,** or keep him out. Nor does a `drive` after a stop that nobody has cleared.
- **No update begins** while he's out.

`Asleep` still says only that he has stopped listening. `Wheels` and `Open` say whether he's out.

## The gate

One module, `gate.py`, decides what may leave, and everything goes out by it. `tls.py` carries it. Every piece of sound, and every 16,000 bytes of a picture,
passes this test there, just before it leaves:

1. He is awake. For pictures, and for what the lidar and the gyro find, being out will do ("When he's out").
2. `link.confirmed()` is true for that piece's own sign: ears, eyes, or a still from that eye.
3. A picture was taken after its light was confirmed.
4. There's room. At most 8 KB of sound or 32 KB of pictures may be on its way, counted until the Mac has it. Anything
   more waits in front of the gate, and is asked about again.

If a piece fails, sound and video are dropped, and a still is abandoned and the Mac told. Sound older than 2 s is dropped too.

**What's on its way still needs its light.** Its sign is held until the Mac has it all. If the light goes first, or it
takes over 1 s, the connection is cut, which throws away whatever the system still held. A crash does the same, because the
system is told to at the start. Only what the Wi-Fi hardware already has can't be called back: a few packets at most (*guess*).

**Accepted: a case where a piece can leave after its light.** If the whole program is frozen, the deadman included, for about half a
second while the link is stalled or slow, the system may still deliver what the gate had already let through: at most 8 KB
of sound, 0.25 s, and 32 KB of pictures, all recorded while the light was on. If the Mac doesn't answer at all, Linux gives
up after a little over 1 s (from its source, not tried yet). If the link is slow but moving, only the amount is limited, not the
time. A shorter limit wouldn't beat the light, and would end conversations at every hiccup of the Wi-Fi ("When the Wi-Fi stands still"). If the real Pi
turns out to freeze like that in ordinary use, lock the program's memory (order 25).

**Accepted: another, if the lights themselves lose power** (order 67). The head's last answer is trusted for 0.3 s, so sound may go on leaving for that long after the lights went dark. The head can't tell the Pi any sooner.

**The deadman's 120 ms:** a confirmation can be 300 ms old already, and the head drops its light after 500 ms without commands. So a
stalled loop has 200 ms at worst. The random runs found this: the first version waited 300.

### When the Wi-Fi stands still

Nothing passes for a while, and then all of it at once. In simulation:

| It lasts | His hearing | Pictures | Driving |
|---|---|---|---|
| Up to about 0.9 s | Nothing is lost. All of it comes late, at most by as long as it lasted | Only the newest waits. The one that was on its way comes late, as a whole | He stands still 0.4 s after it begins, because a request lasts 0.28 s. If the Mac still asks him to, he moves again 0.2 s after it ends |
| Over 1 s | **He hangs up, throws away what was waiting, and goes to sleep.** He calls again within 0.6 s of the Wi-Fi's return, and somebody has to say his name again | None until they're asked for again | He stops the same way, and his eyes close. He doesn't move until the Mac has asked for them again |

The limit is 1 s because his lights have to stay on until what he let through has arrived. Each picture and piece of sound says when it was taken, so the Mac can
tell what's late. If the Wi-Fi where he'll live does this often, there's something to decide: "Where is his Wi-Fi good enough?".

## What crosses

| Stream | Format | Rate | Expected delay, one way |
|---|---|---|---|
| Sound in | 16 kHz, 16 bit, one channel, 20 ms pieces, uncompressed | 256 kbit/s | 85 ms |
| His voice | 48 kHz, 16 bit, one channel, 20 ms pieces, uncompressed | 768 kbit/s | 110 ms |
| Video | The camera's own JPEGs at 1920 x 1080, one eye at a time, 10 a second | About 25 Mbit/s (*guess*) | 100 to 150 ms (*guess*) |
| A still | JPEG at full size: right 3840 x 2160, left 4656 x 3496 | On request, 3 to 5 MB (*guess*) | 1.5 to 2.5 s (*guess*) |
| Looks, movement, state | Small JSON messages | A few kbit/s | 10 ms |
| The lidar and the gyro | Their numbers, in small packets | 130 kbit/s, while he drives | 10 to 35 ms, and each says when it was taken |

- **Sound isn't compressed,** because Wi-Fi has room, and compressing adds delay.
- **Video is passed on as the camera makes it.** The Pi 5 can't compress video in hardware. The right eye's smallest
  widescreen size is 1080p, always at 30 a second (maker), so the Pi sends every third picture. Only the newest
  is ever sent: a slow link means fewer pictures, never late ones.
- **A still is slow** because the camera has to change size. It stops video from that eye while it does, and the left
  eye focuses first. The still's white light stays on until the picture has gone.
- **The right eye's picture is strongly curved.** The Mac straightens it.
- **A camera is only opened while its eye is open.** A closed eye isn't just unsent: the camera isn't running. A still
  that's given up closes its camera at once. If this program hangs, a camera may run on with the light off, but nothing leaves.
- **Each piece of sound carries what the chip had just said** when it ended: whether somebody is speaking, and where from. Either may be missing,
  and the sound is sent all the same. An answer more than 0.25 s old isn't used. The chip is asked every 50 ms, so neighbouring pieces share one, and
  how far it lags behind the sound is for the bench. While he speaks, the voice it hears may be his own.
- **The direction of a voice** comes from the sound chip. `woken` has the middle of what it said during his name. It's measured from the
  body, which holds the microphones, so the head's angle isn't added. A voice behind him
  can look like one in front, so if he turns and sees nobody, the mirrored angle is the next to try (`HARDWARE.md`).

### The connection

- **The Pi calls the Mac.** Two TLS 1.3 connections: one for sound and messages, one for pictures, so that a picture
  never holds up a word. Nothing on the Pi listens except SSH, which takes the Mac's key only.
- **Each knows the other by its key.** The card is written with the Pi's own certificate and the Mac's, and each side
  refuses any other. When it's the Mac that refuses, the Pi sees only that it hung up. The Pi's certificate names the body, so one Mac can tell several apart.
- It finds the Mac by its `.local` name. If the connection is lost it tries again after 0.5 s, then every 2 s.
- **Messages** have a 16-byte header: kind, version, length, and the time on the Pi's clock. A wrong version is refused
  with a reason. The Mac is told if the Pi is running an older program.

| From the Pi | From the Mac |
|---|---|
| `hello`: body, versions, what it has | `welcome`, or why not |
| `woken`: someone said his name, asleep or awake: direction, score. `asleep`: why | `stay`: seconds. `sleep`. `rest`: an adult has turned him off ("The neck") |
| `open`: which signs are confirmed | `eyes`: right, left or none. `still`: which eye |
| `pose`: when it was so, the head's angles and joints, whether the angles can be trusted, whether someone has just moved it | `look`: see "The face". `move`: angles and speeds |
| `speaking`: which sentence, when it started, ended or was stopped, how much was heard, and the delay | `speak`: its number, which moment it answers, and whether his name is in it. The sound, `speak_end`. `hush` |
| `trouble`: all that's wrong with him, now and since he started ("What's wrong with him"). `no still`: why | |
| `update`: what the installing program is doing, which versions, why not, which one went in last, and which card it is | `updates`: which versions to leave out, whether it may go in now, and which one it has written down |
| `charge`: the step that his battery has come to, how much is left, whether he's plugged in, and what the Mac is to keep for him ("His battery") | `counted`: what it kept, once, when he has just started |
| `wheels`: what the safety controller says, and why he may not drive ("Driving") | `drive`: speed and turn. `arm`. `clear`: which stop. `allow`: an adult's yes or no. `claude`: for the light on his back |
| Parts of a turn of the lidar, and the gyro's readings, each with its time ("What he senses around him"). Not JSON: 108 bytes and 28 | |
| `pong`: the same number, and the time on the Pi's clock | `ping`: a number. It's answered at once, awake or asleep, to time the connection and compare the clocks |

## Delay: from the end of a sentence to his first word

**Proposed: 2.0 s typically, and under 3.0 s 19 times in 20.** This side may use 0.25 s of it, and 0.4 at worst.
**Measured since, he takes about twice as long,** and nearly all of that is on the Mac: `agent/README.md`, "Delay". The table is the plan that this side was built to.

| Step | Typical, ms | From |
|---|---|---|
| Sound chip cleans up the voice | 50 | maker |
| Filling a 20 ms piece, and USB | 25 | calculated, *guess* |
| Wi-Fi to the Mac | 10 | *guess* |
| **Order 14:** sure that they've finished | 500 | *guess* |
| **Order 14:** the last words as text | 150 | *guess* |
| **Order 14:** Claude's first sentence | 750 | *guess* |
| **Order 14:** checking it before it's spoken | 150 | *guess* |
| **Order 14:** the start of his voice | 200 | *guess* |
| Wi-Fi to the Pi | 10 | *guess* |
| Waiting for 60 ms of voice before starting, against Wi-Fi hiccups | 60 | chosen |
| The sound card's own queue, and the chip | 40 | *guess* |
| **Total** | **1,945** | The Pi 195, the Mac 1,750 |

- **The Pi's part is small.** Order 14's figures only divide up what's left, and it should replace them.
- **The wait needn't look like one.** His face can change as soon as the Mac thinks that they've finished, about 0.6 s in.
- **Measuring it takes one clock.** Each piece of sound carries the Pi's time. The Mac says which piece ended the
  sentence, and the Pi reports how long after that the first sound was played.

## His voice

- **The Mac may send a sentence faster or slower than he can say it.** He starts once he has 60 ms of it, and waits for
  60 ms again if it runs out. One sentence follows another without a gap.
- **His name, `hush`, or losing the microphone board stops him at once,** and everything still waiting is forgotten. The Mac hears how
  much of each sentence was heard, and always hears that his name was said. Only the Mac can keep back a sentence that it hasn't sent yet.
  If the Mac goes, he finishes what has come, and the next Mac to answer hears nothing about that.
- **At most 60 s may wait to be said.** More, and he gives it all up. So the Mac sends at about the speed of talking.
- **He can speak while asleep.** Nothing leaves the Pi for that, so it needs no light.

## Hearing

- **Everything he says is played through the microphone board,** on the left channel, because that's the one that its echo
  canceller listens to (maker). No other output is ever used.
- **The board's 48 kHz version, first.** The 16 kHz one would make his voice sound like a telephone. The Pi turns
  the microphones' 48 kHz into 16. It's changed over USB if the board comes with the other.
- **The board is found by its name, "3800 Flex"** (maker). If it isn't there, no other device is used, and he shows that he's deaf. If it falls
  silent for 1 s, it counts as gone, and is opened again every 2 s.
- **Only the left channel is used, both ways.** Coming in, that's the sound that the chip has cleaned (maker). The other one is cleaned less,
  which may suit the wake word better: compare them on the bench.
- **The chip is asked 20 times a second, over USB, whether somebody is speaking and where from** (`DOA_VALUE`, as in the maker's own
  program). Where from is the middle of what it said during his name. If it doesn't answer, the Mac is told, there's no direction, and
  loudness has to tell whether anybody's speaking.
- **For the bench:** the maker doesn't say which way the angles run for microphones in a line. `direction()` takes 90 as straight ahead,
  which follows from how they stand, and 0 as his right, which is a guess. If he turns the wrong way, change its sign.
- **The left eye's camera has a microphone in it.** Hardware will take it off if it can. The card is set up so that Linux
  never uses it, whether or not it's there.

**The wake word program: LiveKit WakeWord.** It's Apache-licensed, runs entirely on the Pi, needs no account there, and
runs on this project's Python. Training a new phrase costs about $1.60, which a new account's free credit covers. Only the
phrases are sent to them (maker). **The phrase is "Hello Robin",** the owner's choice. "Robin" alone comes up in ordinary
talk about him.

- Its makers' test found 89% of wake words at one false alarm every 2 hours of constant talk and television. That's
  their own test, of a different phrase. **They don't mention children, whose voices are harder.**
- **It's accepted if,** with the household's own voices, on the real microphones, it hears at least 9 in 10 from 3 m away,
  counted separately for adults and for children, and wakes wrongly at most once a day over 3 ordinary days. If it
  fails, retrain with more voices, then try openWakeWord. Recordings for this stay in the private folder.
- **Rejected: openWakeWord first.** On Linux it needs a package that has no build for this Python, and it did worse in
  LiveKit's test. **Rejected: Porcupine,** which needs an account key on the Pi.

**His ears keep a lock of their own,** apart from the gate's. While nobody has called him, the last 0.3 s of sound is all that exists, and
`wake.py` gives out none of it, whatever it's asked. When the program is sure that it heard his name, he takes it that the name ended 0.3 s
before. With the Mac's own voices the program was sure between 0.02 s before the end and 0.12 after, and now and then up to 0.7 after. The
quickest of them says "Hello Robin" in 0.57 s, so going back 0.3 s can't reach what was said before it. Usually it starts inside his name,
and a little of "Robin" may be sent. When the program is slow to be sure, the first word after his name can be lost.

**Training it:** put the account's three values in `~/.config/robin/livekit.env`, and run `pixi run train-wake` (`body/train_wake.sh`). It
takes about an hour and a half, and leaves about 12 GB in `~/.cache` (`robin/train`, `livekit-wakeword`, `huggingface`). All of it can go afterwards
except `livekit-wakeword/lkwb/tts`: that's 55 MB, and it's the speech that cost the credit. The rest is fetched again. The result is `~/.config/robin/hello_robin.onnx`. It isn't in this
repository, and the card (order 25) takes it from there. Close names, such as "Hello Robert", are in the script as things to ignore.

**The first one,** trained on 25 Dec 2026 (SHA-256 `d73b59b2...`), on 12 of the Mac's own voices, in a quiet room and in steady noise, at a
certainty of 0.5. These are artificial voices, all adult and close up, so they say nothing about the rule above:

| Said | Woke him |
|---|---|
| "Hello Robin", slowly, normally and fast | 11, 11 and 12 of 12, all the British ones included |
| "Hello Robin" straight after another sentence | 11 of 12 |
| "Hello Robert" | 3 or 4 of 12. At 0.8, 1 or 2 |
| "Hello Ruben", "Hello Rob" | 1 or 2, and 0 or 1. At 0.8, none |
| "Hello robot", "There's a robin in the garden", "Is Robin asleep?", other talk | None |

At 0.8 it still heard 9 to 12 of 12, so that may turn out to be the better setting.

**Judging it:** `pixi run judge-wake FOLDER --model FILE`, by the rule above. `FOLDER` is private and holds `adults/`, `children/` and `ordinary/`:
16-bit WAV files from the real microphones, one "Hello Robin" in each of the first two's. It prints totals for each level of certainty, and the lowest
that passes. That number then replaces `SURE` in `wake.py`. It wants 20 recordings of each and 3 days, or it won't judge.

**So that he doesn't hear himself:**

1. The chip removes his voice from what the microphones hear (maker). It has to learn the room first, so his
   first words after starting may leak through.
2. While he speaks, sound sent to the Mac is marked `while_speaking`, so that the Mac can doubt it.
3. If someone says "Hello Robin" while he's talking, the Pi stops his voice at once, without asking the Mac. The Mac marks a
   sentence that has his name in it (`named` in `speak`), and the Pi ignores the wake word during that one, and for 0.3 s after.
4. **The test:** he talks for 10 minutes at normal loudness in a quiet room. If the Mac makes more than one word
   out of it, the Pi sends silence while he speaks, and only his name can interrupt him.

## Seeing

`eyes.py` runs a thread for each eye, which does what's slow. The loop says which eye is wanted, and fetches what there is.

- **A camera is known by the sizes that it can make,** not by its number, which can change. Only the left can do 4656 x 3496, and of
  the others only the right can do 3840 x 2160. A camera that can do neither is left alone.
- **Linux's own interface is used directly** (`v4l2.py`): no library, nothing decoded. The left eye's microphone is never touched.
- **A picture counts as 0.1 s older than its time stamp** (*guess*). Linux stamps it when it begins to arrive, and by then it has been
  taken and packed. The gate must never think that one is younger than it is.
- **The first two pictures after opening are thrown away** (*guess*). A camera may hand over one from the last time, with a new stamp.
- **A still waits until the camera has settled:** 0.5 s on the right and 1.2 s on the left, which also focuses (*guesses*).
- **Damaged pictures are dropped.** After 2 s without a good one the camera counts as gone, and is looked for every 2 s.
- **While a picture waits, the loop asks the gate every 2 ms.** At every 10 ms, video could never have passed 26 Mbit/s. What limits it now is the
  32 KB that may be on its way: about 50 Mbit/s if the network answers in 5 ms, and 26 if it takes 10.

**What to check on each real camera,** on the Pi. `v4l2-ctl` is from Debian's `v4l-utils`:

1. **Formats, sizes and speeds:** `v4l2-ctl --list-formats-ext`. Both need `MJPG` at 1920 x 1080, the right at 3840 x 2160 and the left at 4656 x 3496.
   He won't find an eye that lacks its big one. Write down the size of a picture at 1080p too: 25 Mbit/s is a guess.
2. **Its age:** film a running stopwatch, and compare it with `taken`. If a picture is ever more than 0.1 s older than its stamp, raise `LATE`.
3. **Old pictures:** cover the lens while it's closed, uncover it and open it. If a third dark one comes, raise `OLD`.
4. **Time to a still:** from the request until all of it is at the Mac, in good light and in the evening. 1.5 to 2.5 s is a guess.
5. **Settling:** is a still as bright, and its colours as good, as one taken 5 s later? If not, raise `settle`.
6. **Focus,** left only: does it focus by itself, and within 1.2 s, on something near and then far? Is the focus setting (`FOCUS_AUTO`) taken?
7. **Opening and closing:** how long each takes, and whether the camera has a light of its own that stays on after closing.
8. **Unplugging,** while he watches and while he doesn't, and swapping the two USB ports.
9. **Both together:** each works while the other is plugged in, and neither is slowed by the sound board.

## The face

The Mac sends a look, and the Pi draws it 25 times a second until the next one. A look is only numbers, so his
character stays out of this repository:

| Part | What it says |
|---|---|
| Each eye | Colour, brightness, how far the upper and lower lids are closed, which way it glances, how soft the edges are |
| Movement | Steady, breathing or shimmering, and how fast. How long to take changing from the last look |
| Blinks | How often, how much that varies, quick or slow, one eye or both |
| Mouth | Shape and colour of the six middle lights |
| Eyebrows | An angle for each |

- **The Pi keeps to the board's rules by itself,** so what it draws is what people see. An open eye always has the board's least
  light, in its own colours, except when it's black in a blink. The board changes a look for one reason only: too much light in
  all, which it dims evenly. The tests compare every picture with the lights, for the example looks and for random ones.
- **Sleepy** is the upper lid half closed: the lower half of the ring lit, and the two lights at the sides at half strength, because
  the lid's edge crosses them.
- **Lids never shut completely while he watches,** except in a blink. A look that asks for it gets a slit of the brightest
  lights that make up the least light: two in gold, three in pure red.
- **A quick blink is five pictures,** 200 ms: closing, black for three, opening. Closing and opening keep the least light, so it's
  black for 120 ms, inside the board's 200 even if a command is lost. Blinks are at least 1 s apart, because the board wants 0.8 s of
  light in between. The timing is random, from a seed, so tests can repeat it. A new look can bring the
  next blink forward, but never puts it off.
- **Closed eyes are dark.** The board insists, so his eyes only have expression while video is being sent.
- **Movements are held to 2 a second,** because faster flashing can harm some people. That's a careful *guess*, and it's no limit on
  his eyebrows or head.
- **The mouth, unless the look says otherwise:** steady blue while listening, and a warm flicker that follows the
  loudness of what's being played.
- **What the Pi draws by itself:** six dim amber lights, breathing slowly, mean "I can't reach the Mac". They show for
  10 s when he loses it in a conversation, or when someone says his name while it's away. Two still ones mean that
  the microphones aren't working. The board's own face is one still light, so they differ.
- **Amber in the mouth is kept for trouble.** If a look asks for it there, it comes out a little pink.
- **A look lasts until the next one,** through sleep and a lost connection too.

## The neck

- **`move` goes to the board as it comes.** The board limits and eases it. Until the first one, he takes hold where his head is.
- **After someone moves his head,** the Pi waits until it has been still for 2 s, and only then acknowledges. It has forgotten
  where he was going, and asks for no speed at all, so his head stays wherever it was left. The Mac is told at once, and again
  when he'll follow. A `move` that arrives in between is ignored, because the Mac may not have known.
- **After the head restarts, or isn't heard for 1 s,** he stays put in the same way, because it may have been limp.
- **After a fault,** the Pi acknowledges after 5 s, 30 s and 2 minutes. If it's still there, it stops trying.
  He tries again when he's next called, and once more, 2 minutes after a silent joint starts to answer again. The Mac has known since the first second ("What's wrong with him"). A minute without a fault starts the count again. If the
  joint is only silent, the others go on following the Mac meanwhile, and can still be moved by hand.
- **He holds his head up** while awake, and for 10 minutes after, or until the Mac has been gone for 60 s. Then it goes to rest.
- **Turned off by an adult, he lays his head down at once,** because without power it would drop, and they may be on their way to the
  switch. The Mac says so with `rest`. He sleeps, says his goodbye to the end, and then his head goes to rest: 1.2 to 2.1 s in
  simulation, from every corner of its range. It stays down until he's called, or sent for a drive. An ordinary `sleep` doesn't do this.
  Taking hold again needs about 2 s, so his lights answer first and his head follows.

## When something goes away

| What | What happens | When it's back |
|---|---|---|
| **The Mac, or Wi-Fi** (no message for 1.5 s; both sides send one every 0.5 s) | Ears and eyes close. His voice finishes what has already arrived. "Can't reach the Mac". The head holds, and rests after 60 s | Connects by itself, and stays asleep until he's called |
| **The head** (no fresh answer, it says it can't hear, or its port gives an error) | No light can be confirmed, so nothing leaves. The Mac is told after 2 s. He can still speak | Asleep until he's called |
| **A camera** | Its eye closes and the Mac is told. The rest carries on | Found again within 2 s, and opened if asked |
| **The microphones** | He goes to sleep and can't wake. No voice either: it's the same board. Two still lights | Found again within 2 s |
| **The program that drives** | The safety controller stops the wheels within 0.2 s. Sound and pictures carry on | He may be asked to drive again |
| **This program crashes** | He stops driving within 0.5 s. Its connections close with it. The board shows its own face within 0.5 s | Restarted within 2 s, asleep |
| **This program freezes whole,** deadman and all | The board shows its own face after 0.5 s. A little may leave after the light: "Accepted", under "The gate" | Asleep until he's called |
| **The Pi hangs** | The same. Its watchdog restarts it within 15 s | As at the start |
| **The power** | Everything stops. The card was read-only | As at the start |

**Starting:** the lights show the board's own face at once, and go dark, which is asleep, once the program has the
head. Then the microphones and wake word, then the Mac. Expected: 20 to 30 s from the switch (*guess*). Nothing depends on what
happened last time, because the Mac keeps all of that.

## What's wrong with him

So that he can say what's wrong with him, and be right about it. **The Pi says what it sees. The Mac keeps the history, and decides what's broken and what's only suspected.** What he says about
it, and how he feels about it, is the agent's.

**Each entry has** the part and its side, what was seen, *broken* or *suspected*, when it began, how often it has happened in 30 days, and what he can't do because of it.

| The Pi hears it from | Parts |
|---|---|
| The head | Itself. Each neck servo (nod, tilt, turn): silent, an error of its own, or a lost limit. The neck too hot |
| The safety controller | Itself, and whether its program crashed or ran late. Each drop sensor, each depth sensor and the battery sensor: silent. Each motor: silent, an error, or running away. The motors' relay |
| Its own devices | The microphones (with the speaker), their ribbon, the sound chip, each eye |
| Its own kernel and firmware | The Pi's heat, speed, fan, supply and Wi-Fi: "Is the Pi all right?" |
| The driving program | The lidar: silent, an error of its own, or no readings when it should turn. The gyro: silent |

- **What the safety controller says comes through the program that drives.** If that program goes quiet, it's named, and not the safety controller.
- **It's a fault after 1 s, and over after 5 good seconds.** So one bad reading is nothing, and a loose wire is one fault and not a hundred. For the first 15 s after his program starts he says nothing, because the cameras and the rest are still being opened.
- **What a person does is never a fault:** the stop button, the charger, a bump, an edge, holding him back (`pushing`), or a hand on his head.
- **Not being able to ask isn't a sign of health.** If the safety controller goes quiet, its sensors and motors stay as they were last known. The same goes for its sensors while it knows that one is silent and doesn't say which, as after it starts, for the neck behind a silent head, and for a body that isn't connected.
- **While he's stopped, the safety controller goes on naming a part until somebody acknowledges the stop.** A sensor comes off the list as soon as its readings are back. A motor can't, because it has no power then.
- **Stop the driving program before using the safety controller's port for anything else:** `sudo systemctl stop robin-drive`. Only one program can have the port. Another is refused while it runs, and if the other was first, he reports that the safety controller doesn't answer.
- **Parts that share a wire are one fault when they're all silent at once:** the eight drop sensors, both depth sensors, both motors, the three neck servos.

- **So are different parts that go together:** everything on his USB sockets (both eyes, the microphones and the safety controller), everything on the 5 V supply (the head and every floor, depth and battery sensor), and the eight drop sensors with the battery sensor, which share a wire. If even one of them still answers, it isn't that, and each is told by itself. Such a fault hides only what it explains: a relay that sticks is still told.
- **Perfect silence from the microphones for 2 s means that their ribbon is off.** Real ones are never so quiet. It goes by the channel that the chip cleans less, because the other may well be silent in a quiet room. He shows that he's deaf, and can still speak.

**Suspected** means one of these. The numbers are guesses until there's a real robot.

| | |
|---|---|
| It came and went | Three times in a day |
| It missed far more readings than its twin on the other side | 1,000 in a day, and 10 times as many as the twin |
| The relay takes longer or less long to let go than it used to | Its last 5 releases are 25% off its first 20 |
| Something that may happen once to a healthy part | Weak Wi-Fi, the neck too hot, one badly timed release of the relay, a crash or a late round of the safety controller's program |

A suspicion ends by itself after a day without news. After a repair, `Faults.mended` ends it at once, and the relay is measured afresh.

**A restart of the Pi doesn't lose or repeat anything.** The Pi counts from its own start, with a number for each start, and the Mac adds the counts together. One that was there before the restart and
still is, is the same one. What happens while the Mac is away is told when it's back, with the times of the last 10, and missed readings are spread over that time. Only what happens while it's away *and* before a restart is lost.

**Not on the list:** a low battery, which is no fault ("His battery"), updates that failed (`Versions.look` tells the owner), and a neck rod that has popped off, which nothing can feel.

## Is the Pi all right?

Too hot, the Pi is slow. With too little voltage it may restart. With weak Wi-Fi he won't drive. Each would look like something else, so each is on the list above under its own name. **Nothing here switches him off or changes what he does:** the Pi protects itself.

| Part | A fault when | Read from |
|---|---|---|
| Pi's heat | 80 °C or more for 10 s | `/sys/class/thermal/thermal_zone0/temp` |
| Pi's speed | The firmware has slowed it, and the supply isn't low | The firmware, through `/dev/vcio` |
| Pi's fan | It should turn and doesn't, or can't be found at 55 °C or more, for 10 s | `pwmfan` and `pwm-fan` under `/sys/class` |
| Pi's supply | Too little voltage, once | `rpi_volt` under `/sys/class/hwmon`, and the firmware |
| Wi-Fi | *Suspected:* -75 dBm or weaker, or 0.15 s to the Mac and back, without one good second in a minute (guesses) | `/proc/net/wireless`, and Linux's own timing of the connection |

- **They're read once a second, in a thread of their own,** by the program that hears and sees. It needs no new package and no new right: the firmware answers the group `video`, which he's in for his eyes. That group may also ask the firmware for other things. His program only ever asks this one.
- **What can't be read is never taken for good.** Each reading is a part of its own, so one that's missing hides nothing about the others, and a fault stays until it's seen to be over. A fan that needn't turn now can't be judged, so cooling down doesn't mend it.
- **A low supply says whether his battery is low too.** If it is, charge him first. If it isn't, it's likelier to be a lead or the 5 V converter.
- **A dip of any length shows,** because the kernel keeps its flag for 2 s. One that restarts the Pi can't be told.
- **Not a fault of its own: the speed of the Wi-Fi's link.** Linux doesn't tell it without another tool, and the signal and the time to the Mac say what matters.

**To check on a real Pi,** with `python -m robin.body.health` as the user `robin`, which prints each reading, or `None`:

1. Is there one of each? With the fan's lead out, and started that way, is `fan` `None`?
2. Does `cooling` go up from 0 at 50 °C, and do the turns follow within 10 s?
3. With a thin USB lead and all of him running, does `low` become `True`?
4. What's the time to the Mac and back while nothing much is sent? A Mac may wait up to 0.1 s before it confirms a small packet, and then 0.15 s is too close.

## Where is his Wi-Fi good enough?

    pixi run wifi FOLDER

For before anything depends on it. A bare Pi with a power bank will do. Later, do it again with him whole, because his carbon tubes may weaken it. Nothing else may be answering him meanwhile: it takes the Mac's place.

1. Carry him to a place, type its name and press Enter. Leave him still for 10 s.
2. It says whether he can drive there, the weakest signal, the slowest of 200 answers, how many were late, and how much video fits.
3. Go to the next place. Only Enter ends it.

- **The slowest answers decide, and not the usual ones.** He's told to move many times a second, and each request counts for only 0.28 s. **Yes** means that at most 6 of 200 took longer than 0.15 s, and that the connection held. An answer that never came is late.
- **They're timed while as much is sent as his video would,** because that's how he'd drive.
- **Little video isn't a no.** He'd send fewer pictures. Ten a second take about 25 Mbit/s (guess).
- **FOLDER is private,** and it refuses one in this repository. Each result is added to `wifi.jsonl` in it before the next is asked for.
- **Does it stand still now and then?** The slowest answer shows it: over 1 s, and he'd have hung up and gone to sleep ("When the Wi-Fi stands still"). One place takes only 10 s, and a
  stall may come less often than that, so type the same place at least six times running. Measure with the Mac on a cable, or it may be the Mac's own Wi-Fi that you see: that's what stalled on 30 Dec 2026.
  **To decide from these figures, by the owner and oversight:** may he pick up a conversation by himself after such a stall, without being called again? Until then he may not, and the limit stays 1 s, because it's what makes his lights honest.
- **If the answer is no,** `HARDWARE.md` has room for a small Wi-Fi bridge on the Pi's Ethernet socket. It isn't designed in, so an early answer helps.

## His battery

`battery.py` decides, `goodbye.py` switches him off, and `battery_log.py` is what the Mac remembers. Only a body with a safety controller has any of this: in stage 1a he's on the mains.

| Step | When | What he does |
|---|---|---|
| `ask` | A quarter left, by counting. Or his voltage looked low while he drove, and recovered | Carries on. The Mac asks for a charge |
| `parked` | A tenth left, or `Battery.LOW` | Won't drive until he's charged. Still sees, hears and talks. No update begins, nor before the first reading after a start |
| `sleep` | `Battery.EMPTY` | Says goodbye, lets his head down, and shuts the Pi down |

- **`Body.battery.may_drive` is the yes or no** for driving. It's asked before arming, and all the while.
- **A low voltage is believed once he has stood still for 10 s,** because driving pulls it down. Meanwhile he may not drive.
- **A step is never taken back,** except by a charge: 1.5 Ah have to go in, or he has to be seen to be full (14.0 V or more, and 0.4 A or less, for a minute). What he uses in between is added back. If the battery's sensor is silent, 3 hours on the charger will do. The charger suspends every step.
- **A missing reading stops nothing.** The fault list has it.
- **The Pi remembers nothing, so the Mac keeps the count, and what he still owes.** He won't drive until the Mac has answered, because he may owe a charge from before. The count holds through a restart of the Pi. After he has been
  switched off it's unknown until he's full, because he may have been charged with nobody counting.
- **Charged while he was off,** he can't have seen it. So if he owes a charge from before, and stands at 13.2 V or more for a minute, that counts as one.
- **His goodbye** is the Mac's to say. It has 8 s to begin, whatever he was saying before, and may choose to say nothing. Only if it can't be reached does he play `sleep.wav`, and at the step before, `parked.wav`. Both come from the card's private folder: one channel,
  16 bits, 48,000 a second. Without them he goes quietly.
- **He can't shut the Pi down, only ask.** He makes the file `/run/robin/off`, and `robin-off.path` does that one thing. Plugged in before that, he stays. He never does it while an update is going in.
- **Then the head can't hear the Pi, so it shows its one dim amber light,** until the cut-off or the switch.

**To measure on the real one:** which way round the sensor counts (`battery_out` in `robin.toml`), how much the battery really holds (7.5 Ah here), what it reads at rest at a tenth and at half, and that he can say goodbye and be off before the cut-off at 11.2 V.

## Driving

`drive.py` is a program of its own, `robin-drive.service`. It alone has the safety controller's port, and sends it an order every 20 ms, even while he's parked. The main program may stall for 200 ms, which is just
what the safety controller stops him for. They talk over two local sockets (`reins.py`), with the messages of `wire.py`.

**He moves only while two things are fresh:** a `Drive` from the Mac, and a `Permit` from the main program, which it renews every 50 ms while all of these hold:

- the safety controller answers, no update is going in, and his battery is good;
- he's awake or out ("When he's out"), and the head says that his eyes are lit;
- an adult has allowed it. That's forgotten whenever the main program starts.

**A request lasts 0.28 s** (*guess*), counted from the wheels' message that the Mac had last seen (`seen`), by the Pi's clock. So one that was held up on the way is already old when it comes, and does nothing.

- **He slows down before the end of it,** so that he's told 0 as it runs out. In simulation he then stands still within 0.5 s of the last request that counted. A pause in the Wi-Fi costs him a little speed, and the next request gives it back.
- **If this program was itself held up,** it may be too late to slow down gently. Then it takes away his motors' power, which brakes hard, and he has to be armed again.
- **Both wheels slow by the same share,** so he stays on his curve.

**Arming** takes the safety controller 1 to 1.5 s, so the Mac can ask ahead with `Arm`. Asking to move does it too. After 20 s without moving he parks, and 1 s after the permit goes.

**Nobody has to talk to him for it.** A `Drive` that asks him to move is enough, and he goes on when his ears close after a minute without a word. That's "When he's out".

**After a stop** nothing starts him again by itself, and nothing asked before it was cleared counts. `Clear` names the stop by its number, and does nothing while the cause is still there: a pressed button has to be let go first, and then
cleared. A real edge can't be cleared, because overruling isn't offered. A locked relay is told in plain words: only switching him off and on helps.

**`Wheels` tells the Mac** his state, why he may not drive (`waits`), why he stopped, what holds him back, both wheels' speed and odometer, the nearest thing ahead, and the battery. 20 times a second while he's armed, twice a second
otherwise, and at once when something changes.

**His shape is read from `safety-controller/core/config.hpp`** (`shape.py`), which goes on the card, so that it's still written once.

**The lights on his back** for Wi-Fi, the Mac and Claude are fed from here. Claude's comes from the Mac.

### By hand

    pixi run drive-by-hand        # on the Mac: a small window. It takes the agent's place
    pixi run fake-body --wheels --port 4747 --keys DIR        # in another terminal: a pretend robot to try it on
    pixi run drive-by-hand --port 4747 --keys DIR

Press A and hold an arrow. Nobody has to say his name. Letting go stops him, and so does clicking on another window. What he owes his battery is kept beside the keys. **A means that an adult is in the room with him.** The keys are the card's, in `~/.config/robin/card`, unless `--keys` says otherwise.

**To measure on the real one:** how late requests come, where he'll live. `seen` in `Drive`, against the clock when it arrives, says so. And how soon he stands still after the last one, because the simulator's motors are only a guess.

## What he senses around him

An RPLIDAR C1 turns ten times a second and measures how far away things are, all round, 186 mm above the floor. A BNO085 says how he's turned and tilted, 100 times a second. With his wheels' figures
that's all that mapping needs from his body. **Neither stops him,** and he can drive without them: he only can't find his way.

**The driving program reads both** (`around.py`), because it keeps the best pace, and passes them to the main one, which sends them on. Plain Python is enough: see "Trying a card".

**The lidar turns** from the first `drive` or `arm` until he has stood still for 20 s, and only while he may drive. A stop doesn't end it: he still has to know where he is.

- **So it never turns unless his eyes are lit, and they're at least half open,** whatever look he was given: the owner's choice, so that people can see that he senses the room. He still blinks. It stops at once if his eyes close or an adult says no.
- **If the main program hangs,** the driving one stops it after 1 s.
- **It's told to stop however the driving program ended,** by systemd (`ExecStopPost`), because its motor has no switch of its own. The program also stops it when it starts. **Accepted:** if all of Linux hangs, it turns until the power goes or the watchdog restarts the Pi.
- **Its "dense" way of scanning is used,** because each packet of 40 readings has a checksum there. In the plain one a reading has only three bits to check it by. A packet that's damaged is left out, with the one before it, whose angles depend on it.
  A second check is that each packet has to begin 28.8 degrees after the last, within 15%.
- **It counts as turning until it has answered again,** because a stop that never reached it changes nothing. So if its lead comes off while it turns, his eyes stay half open.
- **Left out:** what his three struts hide, marked as himself (`HIMSELF`). **Nothing came back** (`NOTHING`) is not the same as nothing there: black and shiny things and glass do that too.

**The gyro** is told to use its serial mode by two of the Pi's pins, only if it says nothing by itself, because that starts its heading afresh. Its heading starts anywhere and drifts, so it's for how much he turned, and never for which way is north. After a gap of more than 0.1 s, don't compare across it.

**Times** are the Pi's clock when each reading was taken, to about 2 ms in simulation. Each reading of the lidar has its own, because at full speed he turns nearly 6 degrees during one turn of it. The program looks every 19 ms and not 20, so that it isn't always late by the same.

**Where people are in a room is private.** Both leave through the gate (`Gate.sense`), only while he's awake or out, and the lidar's only while his eyes are lit. The gyro's goes by his ears' light, or by his eyes' when he isn't listening. They stay lit until the Mac has what was on its way, and if it's stuck the connection is cut, as with pictures. Nothing waits for its turn: on a slow link readings are lost before a word is late. Nothing is written down on the Pi.

**What's in front of him, up to his own height** (`InFront`, orders 73 and 74). The lidar only knows about 186 mm above the floor. His two depth sensors, which stop him by themselves on the Pico, also see the rest, such as the top of a low table. What each makes of a picture goes to the Mac, up to 15 times a second, for finding the way and never for stopping.

- **It's asked for, and sent, exactly when the lidar turns:** only while he may drive, so with his eyes lit. It goes through the same door (`Gate.sense`). No light is strictly needed, because a few points of furniture don't tell anybody who's there, but one rule for both is simpler and safer.
- **When the Wi-Fi is poor it's the first to go,** before the lidar's, and nothing of it waits. With an ordinary delay of 20 ms each way almost all of it arrives. At 40 ms none does, and four in ten of the lidar's readings are lost too.
- **It makes nothing else later.** On eight simulated drives over poor Wi-Fi, how old the requests to his wheels were changed by 2 ms at most.
- **Its time is the Pi's,** worked out from the Pico's own clock, so it doesn't matter how late the Pi read it. The picture itself was taken some 30 ms before that (*guess*, until the bench).
- **Open means that both sensors say so,** and then the lower one has seen a floor all the way, so a step down isn't open either. Where one says nothing, nobody knows. **And one look can miss a thin edge,** in the simulator at least: from more than half a metre away, 3 looks in 4 call the way under a top 15 mm thick open. So anything seen there lately counts for more than any number of them (order 75).

**For whoever makes the map** (order 65):

- `Slice` has 40 distances, with the time and direction of the first and the step to the next. `Gyro` has his heading. `InFront` has eight columns, each with the nearest thing in it and how far it's open, seen from the point between his wheels. In all of them, left is positive.
- **The lidar's are seen from its own middle,** which is 92 mm behind the point between his wheels: `shape.LIDAR`. So when he turns on the spot it swings round on a circle.
- To keep the lidar turning while he stands, send `arm` every few seconds. It also keeps his motors on.

**Settings in the private `robin.toml`,** for how they were built in: `lidar_front`, the degrees clockwise from its own 0 to his front, `gyro_left`, which is -1 if it counts to the right, and `lidar` and `gyro`, their ports. `""` means that he has none, for a body without wheels. "Is he wired right?" says what the first two should be. If one makes no sense, no card is built with it, and he drives without that sensor.

**To check on the real ones:**

1. **5 V at the lidar as it starts,** at least 4.8, and while his speaker plays too. Too little and it protects itself: "it reports an error of its own".
2. Are they on `/dev/ttyAMA2` and `/dev/ttyAMA3`?
3. **Which way its 0 points.** Put him in front of a wall, and see where the nearest thing is. His own struts prove it: with `lidar_front` right, nothing nearer than 130 mm is left. If something is, the arcs in `lidar.py` are wrong too.
4. **Which way the gyro counts.** Turn him to his left by hand: its heading should grow.
5. How long the lidar takes to start, and how long it turns on after it's told to stop. 5 s and 1 s are guesses.
6. **Do the times agree?** Spin him on the spot at full speed beside a wall. If the wall seems to turn, one of them is late.
7. Can he be heard over it? It whirrs just below his microphones.
8. What it makes of his black cable covers, glass doors and the bottom of a curtain.

### Recording how he brakes

    pixi run braking FOLDER --still                              # which way round the gyro is, once for each session
    pixi run braking FOLDER --floor A --battery full             # stops at full speed. Then --speed -100

How to do a session is in `bench/README.md`, "Braking on the floor". Each stop is started by somebody beside him who presses Enter, on a laptop or over SSH from a phone, with the other hand on his stop button. It's in FOLDER on the Mac before the next can start.
Meanwhile `robin-drive` is stopped, so nothing else can drive him, and it's started again at the end.

While he drives, he stops within 0.2 s if the connection to the Mac goes, or if you press Ctrl-C there. If `robin-drive` can't be started again, you're told.

## Is he wired right?

    pixi run wired

For the first time that he's switched on with his sensors, and after he's been opened. It asks for one thing at a time, on a laptop beside him or over SSH from a phone, and sees that the right part answers and no other. It ends with a list of what's right and what isn't.
You need a small block 2 or 3 cm high, a box taller than his body, and a flat, plain floor with a metre clear. Both of his programs are stopped meanwhile.

- **Why it's needed:** his safety controller knows when a sensor is silent, but not when it's in another one's place. With the left and right ones swapped nothing looks wrong, and he'd back away from an edge to the wrong side.
- **What it tries:** the 8 drop sensors, both ends of the bumper, the stop button, the charger, all four corners of both depth sensors, the lidar and the gyro.
- **It says what to change:** the leads to swap, or the values for `config.hpp` or the private `robin.toml`. It changes nothing itself. It also prints what each drop sensor reads over a flat floor, which `config.hpp` wants for `baseline_mm`.
- **The motors come last, and only if all of that was right.** He goes 15 cm backwards, and then turns a quarter to his left, each time only after you've typed `go` with a hand on his stop button. What you saw him do names the fault. His wheels' own figures can't show it.
- **Backwards and not forwards,** because he remembers the hands that were held up in front of him, and won't go there until he has backed away and seen that they've gone.
- **Doing nothing, or the wrong thing, never counts as a pass,** and one slip never counts as a fault. It's asked again, three times, and then it's wrong.
- **What you typed before a question is no answer to it.** So an Enter or a `go` from earlier can't start his wheels.
- **If he goes the wrong way, press the stop button,** and then say what he did. That's enough to name the fault.
- **It's no lock.** Nothing refuses to drive because it hasn't been done.
- **The lidar turns only with his eyes lit,** here too, and never while it waits for you. His struts show which way round it is, to a degree, but they're almost evenly spaced. So you also stand a box in front of him.

**To check on the real ones:** is 15 mm enough for a drop sensor to notice, and a hand 4 cm nearer than the floor enough for the lower depth sensor? Does the box show, or does it need to be nearer?

## How far out is his lidar?

    pixi run lidar-wall FOLDER --side 1800

Once, when he's built and "Is he wired right?" has passed, and **before he first finds his own way** (order 84). In simulation his lidar is 5 mm out, each reading by itself. The maker only promises 30 mm at most. The interface's rules for table legs hold at 5 mm, and from about 10 mm on they see legs along bare walls that aren't there.

**What you need:** a plain, bare wall, 3.5 m long if you can, with 4 m of floor in front of it, a tape measure, and two thin sticks or legs, 2 to 4 cm wide: one of light wood, one dark or shiny. `--side` says how many mm of the wall are bare to each side of his middle. If that's less than 1700, it can't say how he sees a wall at 70 degrees, and says so.

It asks for six things, of half a minute each: him square to the wall at four distances, and then a leg in front of it, twice. No wheel turns, his eyes are lit while his lidar turns, and both of his programs are stopped meanwhile. If he was moved, stands askew, or something was in the way, it says so and asks again.

- **Spread:** how much one direction differs from turn to turn. That's what the simulator's 5 mm stands for.
- **Bent:** how far a direction's average is from a straight wall. It's the same in every turn, so taking many together doesn't help.
- **Neighbours together:** near 0, each reading is out by itself. Near 1, a few in a row are out the same way, which looks just like a leg.
- **Missing, and far off** by more than 100 mm.
- **Where the wall is by the tape** is said by itself. If it's all nearer or further, that does no harm.

**The limits are the interface's guess:** a spread up to 5 mm is fine, from 5 to 10 mm the interface has to try its rules on the recording, and from 10 mm on they have to change.

**He isn't turned to see a wall at a slant.** The lidar sees all round, so the ends of the same wall are at a slant already: at 45 degrees from 0.7 m and 1.4 m away, and at 70 degrees from 1.5 m.

**The recordings are private.** They're a plan of somebody's home. Every turn is kept in FOLDER on the Mac, one `Slice` to a line, and nothing on the Pi. Only the figures come in here.

**This is the one other way out for what his lidar sees,** beside the gate. A person beside him starts each recording from the Mac that holds his key, it comes back over that same SSH connection, and his eyes have to be lit for all of it. If the Mac goes, the lidar stops and nothing is kept.

## Privacy: each rule, what enforces it, and its test

| Rule | Enforced by | Tested by |
|---|---|---|
| No sound leaves before he's woken | The gate, rule 1. The Mac has no message that opens the ears | Random sequences of every message and fault: a listener on the wire counts each piece sent while asleep. It must be none |
| No picture leaves unless he's awake or out, and he's only out while he drives | The gate, rule 1. The Pi judges it from his wheels | The same, and random drives that begin without his name |
| Nothing leaves without its light, but for the two cases accepted under "The gate" | The gate, rules 2 to 4, against the board's real code | The same runs check each piece against what the simulated **lights** showed when it left, not what the Pi believed |
| Nor does what the lidar and the gyro find | The gate, again, for each reading. The lidar only turns while he may drive. The one exception is "How far out is his lidar?", which somebody beside him starts | The same runs. They watch the pretend lidar's motor against the lights too |
| There's only one way out | Only `tls.py` may import anything that can open a connection, and only `start.py` may use it, to give it to the gate | A test reads every module's imports |
| Only our Mac | Certificates on both sides | A stranger's certificate, an expired one, none, and another body's name, are each refused |
| Nothing reaches the internet | Linux blocks this program from every address outside the home network. Only the updater, a separate program, can reach out | On the card, in an emulator: it tries and fails |
| Nothing is stored | The card is read-only, except while an update is installed, and then he isn't listening or watching. No swap, no crash dumps, no sound or pictures in logs | The card's contents are the same, byte for byte, after a day of use |
| Nothing recorded at home gets in here | Tests make their own sounds and pictures. `body/runs/` is ignored by git | |

**Each check is itself tested:** `body/sabotage.py` breaks each rule on purpose, and a unit test must notice.

**What this doesn't protect against:** someone who holds the Mac's key or the card, and a changed program on the Pi. The
board can't know that the Pi is truthful (`decisions.md` 16).

## The Pi's system

Raspberry Pi OS Lite, 64-bit, Debian 13.

- **Read-only, except during an update.** The card is mounted read-only with a layer in memory on top (`overlayroot`, which is what Raspberry
  Pi's own setting uses). Everything written is gone at the next start.
- **Locked by the kernel too.** Before anything uses the card, the starting image tells the kernel to refuse every write to it, from any program.
  The layer alone wasn't enough, and once failed without a word (`decisions.md` 27).
- **He doesn't run on a card that can be written to.** `journalctl -u robin` then shows him being started again every second.
- **Logs stay in memory,** 64 MB of them, and are gone when he restarts. From the Mac: `ssh -i ~/.config/robin/card/keeper keeper@robin-1.local
  journalctl -u robin`. The design had them sent to the Mac. That isn't built, and `trouble` already tells the Mac what matters.
- **He runs as a user of his own,** `robin`, who may use the head's serial port, the sound board and the cameras, and can't write to anything. If
  he stops, he's started again after 1 s. If the whole Pi hangs, its own watchdog restarts it after 15 s.
- **No device but the microphone board may have sound.** Any other one's is switched off as it's plugged in, the left eye's microphone too.
- **The clock** is wrong until the network sets it. Certificates are dated from well before the card was made, and the update
  check waits for the right time.

### Updates

- **It looks 2 minutes after every start, and then every 24 hours.** So a day on which it was off needs no special
  treatment. It can't use Linux's own "catch up on missed runs", which relies on a file that a read-only card
  loses. The Mac records the last look, and says so if there hasn't been one for 7 days, with the reason if he gave one.
- **It installs everything that the system normally would:** Debian's and Raspberry Pi's packages, with the kernel and the
  firmware that's on the card. That's the owner's choice (`decisions.md` 17). A bad one may stop him starting, and then the
  spare card goes in.
- **A fresh card mustn't fetch the same bad update the next day.** Before it begins, the Mac writes down what's going in, old and new
  versions. If he isn't back within 30 minutes, comes back on a fresh card, or says that it failed, the Mac tells the owner and holds those
  versions. If he was only slow, it lets them in again, unless they failed on another body too. The Pi asks for that list before every look, and fetches nothing without it. A later version goes in as usual, and the
  owner can lift a hold.
- **The boot chip is still never touched,** and its updater can't be installed. It isn't on the card, so a fresh card
  wouldn't repair it.

**Two programs do it,** and they only talk through two small files in memory. `updater.py` may write to the card and reach the internet. Robin's own
program may do neither. It says which versions to leave out, and when to begin. That word counts for 2 s only, so if his program stops, nothing begins.

How one is applied:

1. **Fetch** into memory while everything runs normally. The card isn't touched.
2. **Wait** until he has been asleep for 10 minutes, or the Mac says "now". One that has waited 7 days goes in as soon as he's asleep.
3. **Light.** The Mac writes the versions down, he asks for the updating light, and the head says that it shows. **No light, no update:** the Mac
   is told, and he tries again after 10 minutes. From here on his name doesn't wake him.
4. **Install.** Unlock the card, note on it what's about to be done, keep the packages there, and install. What the Pi starts from is changed in a copy.
5. **Check** that it would start, with the same check as a new card gets (`check-card`): above all, that each kernel's starting image holds what locks
   the card. If something is missing, it's made again. If it still is, he doesn't restart, and says that he needs a fresh card.
6. **Finish.** Put what the Pi starts from in place, lock the card, and restart. All of it is stopped after 20 minutes. Then it has 8 more to save the card, inside the head's 30.
7. **After the restart** the light stays until his program has seen for itself that the card is locked.

**If the power goes during step 4 to 6,** the next start mends the disk before locking it, puts the light back on and finishes the job from the packages
that were kept on the card, without a network. It tries that three times. In the emulator the power was cut at 50
random moments, 40 of them after the light was asked for: 16 cards then started normally, 34 finished the update by themselves, and none needed a fresh card.

**What can still spoil the card:** the power going in the second or so in which the files that the Pi starts from are swapped, or an update that's bad in itself. The spare is
for that. **Rejected for now:** two copies of the system on one card, which would survive it. That needs a layout and an updater of our own, to protect against a
few minutes a week.

**New versions of this program go the same way:** `pixi run body-deploy` on the Mac sends what was last committed, with the same light. The Mac needn't agree to
that, because a new program may be what mends the connection. One that can't start with this card's settings, or couldn't install the one after it, is refused. It goes in by itself, so that nothing else is
blamed for it, and never as half a file. What's in
`body/system/image/` doesn't go along: that needs a fresh card.

`pixi run try-update` tries all of this in an emulator, with the head's real decisions on the serial port and the Mac's real end of the connection:

- an old package is replaced and an old kernel cleared away, with nothing written before the light. A new kernel goes in and starts;
- a new program goes in, and one that can't start is refused, with the Mac away when he says so;
- without a light, a network or the right time, nothing is written and the Mac is told;
- an update that stops him is held by the Mac, and a fresh card leaves it out and takes the next version;
- broken on purpose: an update that loses the read-only layer's module is noticed, and he doesn't restart;
- the power is cut at 50 random moments.

It uses Debian's kernel. What a Pi 5 itself starts from is compared, not started.

### A fresh card

**The first time,** on the Mac:

1. `pixi run card --prepare`. It asks for the country and the Wi-Fi's name and password, makes the keys and certificates, and puts them all in
   `~/.config/robin/card`. Keep a copy of that folder somewhere safe: a card made with other keys can't talk to the Mac that has these.
2. The wake word file must be in `~/.config/robin` already.

**Each time:**

1. Put a card in the Mac: 8 to 128 GB. Everything on it will be lost.
2. `diskutil list` shows its name. It's the `external` or `internal` one of the card's size, such as `disk4`.
3. `pixi run card disk4`. It builds the system, in about 5 minutes. Then it shows what's on that disk, and waits until you type the
   disk's name again. macOS asks for the Mac's password, because writing to a whole disk needs it.
4. It reads the card back before macOS can touch it, compares it, and ejects it. If it says that the card is bad, use another one.
5. Put it in the Pi and switch it on. He calls the Mac within a minute (*guess*).

The Wi-Fi has changed? Edit `robin.toml` in that folder, and build another card.

`pixi run card --build` only builds. `pixi run card disk4 --last` writes the last one again.

**How it's made, and why:**

- It's built with Raspberry Pi's own tool, `rpi-image-gen`, in a small Debian machine on the Mac. That runs in `qemu`, which was there already (`brew
  install qemu`), so Lima wasn't needed. The machine is made once, about 2 GB in `~/.cache/robin/card`. Each build works in a copy of it that is then
  deleted, because the copy has held the Wi-Fi password.
- It's a finished system, so the first start needs no network and is like every other.
- **It won't finish** if the read-only layer's module is missing from the starting image, if Linux couldn't keep him to the home network, or if
  the boot chip's updater is there.
- **Rejected:** the standard system, which sets itself up at the first start. It can't be tested before it's in the robot,
  and it's writable while it does so.
- **Wi-Fi password, keys and certificates** come from a private folder on the Mac, and it refuses one inside this
  repository. No API key is on the card.
- It only writes to a removable disk of a card's size. It shows what's on the disk, and asks first.
- The program's version is the date and the commit, and he tells the Mac when he calls. It keeps the last two images on the Mac, where only your
  account can read them, because they hold the Wi-Fi password. **Keep a spare card
  written.** Then a bad update costs one card swap, and `pixi run card disk4 --last` writes the next spare without building.

### Trying a card without a Pi

`pixi run try-card` builds one with made-up secrets and tries it in an emulator:

- **He starts, and calls the Mac,** over the real connection, and says what's missing: everything, in there. Killed, he comes back.
- **Only the Mac's key gets in over SSH.** Nothing else answers from outside, but for finding him by name.
- **He can't reach the internet.** The same question outside his part of the system gets an answer.
- **Whatever is written is gone after a restart,** and the card is the same byte for byte after 100 power cuts at random moments.
- **The driving program keeps its pace** with both processors kept busy. A pretend port notes when each order comes.
- **It loses nothing of the lidar's or the gyro's** meanwhile, from two pretend serial ports. When it's killed, the lidar is told to stop.
- **What a person starts beside him stops when they go.** A closed connection reaches the program, even through `sudo`. If the Wi-Fi goes without a word, both ends give up after 15 to 20 s.
- **He may use the gyro's two pins,** on the pretend board's own chip of pins.
- **Only the microphone board may have sound.** Another USB sound device is silenced, and the board isn't.
- **Nobody can write to it,** not even the system's own administrator, and not straight to the disk either.
- **Broken on purpose:** unlocked and without the read-only layer, one start is enough to change the card. It's noticed, and he doesn't run.
- **All of his tests, on Linux,** and the camera calls against the kernel's own test camera.

**What that leaves out,** because a Pi 5 can't be emulated: its own kernel and how it starts from a card, Wi-Fi, its serial ports, USB, the
watchdog, and every device. For the bench:

1. Does it start, and how long until he calls the Mac?
2. Is the head on `/dev/ttyAMA4`? If not, set `head` in the private folder's `robin.toml`. Is there a `/dev/robin-safety`, and is it still there after the safety controller's lead was out and in again?
3. `vcgencmd get_config usb_max_current_enable` should say 1. `journalctl -u iwd | grep -i driver` should name one that starts with `brcm`, or power saving is still on.
4. `arecord -l` should list the microphone board and nothing else, with both eyes plugged in.
5. `sudo sh -c 'echo c > /proc/sysrq-trigger'` crashes Linux on purpose. Does the watchdog restart it?
6. `sudo touch /left-behind`, restart, and it should be gone.
7. Writing the first card is itself a test: nothing has been written to a real one. macOS shouldn't touch the card before it's been compared.

## ROS 2 or plain Python

**Plain Python on the Pi, and ROS 2 on the Mac for mapping and finding his way, from stage 1b.** Nothing in ROS 2's mapping
or navigation is to be rebuilt here.

| Job | In ROS 2 already | Plan |
|---|---|---|
| Mapping, finding a way, avoiding things, joining wheels and gyro | Yes, and years of work: `slam_toolbox`, Nav2, `robot_localization` | **Use them,** in stage 1b |
| Recording and replaying, seeing what he senses | Yes: `rosbag2`, Foxglove | Use them with the above |
| Opening a camera or a microphone | Yes, thin wrappers | A few lines each here, because each must close with its light |
| Reading the lidar | Yes, the maker's driver | 300 lines here (order 62), because its motor must stop when his eyes close |
| Wake word, removing his own voice | Wrappers around the same programs and the same chip | The same programs, directly |
| The gate, his lights, his face, being grabbed, the card and its updates | No | Ours either way |

**None of ROS 2 goes on the Pi** (order 62). An adapter on the Mac turns his messages into ROS 2's. His own connection carries the lidar easily, the gate already asks about the light, and it keeps 659 packages off a card that's read-only and has to be updated.

**It could have been secured.** A VPN such as WireGuard between the Pi and the Mac, with ROS 2 kept to it, would keep the rest of the
network out. SSH tunnels carry only TCP, so they suit ROS 2's Zenoh transport and not its usual one. Zenoh also has TLS of its own.

**What a tunnel doesn't settle is the light.** It decides who may listen, and our rule is about when. Sound published in ROS 2 is
open to every program inside the tunnel, and may wait in a queue and leave after the light has gone out. So sound and
pictures would need this same gate and connection in front of ROS 2, and in stage 1a that's nearly all there is.

**If mapping wants the head's angles,** they're in the messages above. If it wants a camera, that goes through the gate too, with the eye lit.

**Installing it isn't an obstacle.** An earlier version of this page said that it would have to be built from source, which was wrong.
RoboStack has it ready-made for the Pi and the Mac, as pixi packages. On 25 Dec 2026, ROS 2 Lyrical with Nav2,
`slam_toolbox`, `robot_localization`, Zenoh and Foxglove resolved for both with this project's Python 3.14. For the Pi it's 659
packages, a 665 MB download. It hasn't been run.

## Trying him on a Mac

    pixi run fake-body            # with this Mac's microphone, speaker and camera
    pixi run fake-body-pretend    # with made-up ones. Works from anywhere, SSH too

- **The first time, start it at the Mac itself.** macOS asks whether the terminal may use the microphone and the camera, on
  the Mac's own screen only. Where nobody could see the question, it says so and stops.
- **Any Mac with an Apple chip will do,** with macOS 15 or later, pixi, Apple's command line tools (`xcode-select --install`) and 2 GB
  of room. Clone this repository there and start it. It answers itself, so it needs no other computer, no key and no private folder.
- **Wear headphones.** Nothing cancels the echo.
- **To call him by voice,** add `--wake FILE`, with a wake word file: `pixi run fake-body --wake ~/.config/robin/hello_robin.onnx`. The key works too.
- **Press space for "Hello Robin",** wait for the blue lights, and say something. His eyes open, he says it back, and he changes his look.
  The other keys take a still, or pull the network, the head's cable, the camera or the sound. The same key puts it back.
- **Each answer prints its delay:** from the end of your sentence to his first sound, and how much of that was this side.
  When you stop it with `q`, it compares them with the 0.25 s and 0.4 s under "Delay".
- **macOS shows its microphone dot all the time,** because he always listens for his name. The camera is open only while his eyes are.
- **For work on the Mac's side:** `pixi run fake-body --port N --keys DIR` calls a Mac end that's already running on this machine. The
  first run makes the certificates in `DIR`: `mac.*` for the Mac end, `robin-1.pem` for it to know the body by. It never replaces one that's there. Not inside this repository.
- **What it can't tell you:** how the real lights look, how well his voice is removed from what he hears, and the real
  delays. A pulled network is a little kinder here, because this Mac takes in what was already on its way.

### Faults by name, and speech from a file

For the tests of all of him together (orders 68 and 69), and for any other. All of it is in `test/`, and in real time:

    room = Room(folder, port=N, wheels=LiveWheels())     # fake_room.py. Without `port`, he's answered by a parrot
    ends = room.sd.hear(speech(Path("said.wav")))        # fake_devices.py. When it will have ended, on time.monotonic()
    room.fake.faults.begin("usb-gone")                   # fake_faults.py, in which every name is
    room.fake.faults.end("usb-gone")

- **The names are `HARDWARE.md`'s and order 68's.** `NOT_YET` has those that can't be tried here, and why. New ones are `battery-empty` and
  `main-program-` and `driving-program-`, each with `hangs` or `stops`.
- **Several may be on at once.** Ending one leaves the others.
- **His pretend eyes send real JPEGs,** in the sizes of the real ones, which any program can open. On grey, the right eye sees a red square and the left a blue disc, and
  16 blocks along the bottom, light or dark, count the pictures. `look(jpeg)` in `test/fake_pictures.py` says which it is, also after it was made smaller for Claude.
  `eye-covered` makes them all black, and `eye-frozen` repeats the first one after it begins, both for both eyes. For one eye, set `covered` or `frozen` on
  `room.camera.linux.right` or `left`. **Nothing on the Pi notices either,** so he doesn't say that something is wrong with him: it's his mind that mustn't describe what it can't see.
- **`wifi-stalls` is a real Mac's Wi-Fi, as measured on 29 and 30 Dec 2026:** nothing passes either way for 0.6 to 2.3 s, and then all of it at once. The first comes
  after 0.5 s, and then one every 17 s. `room.mac.stalls_last(0.7, 0.7)` sets how long they take, and `room.mac.blocked` says whether nothing passes now. While it's blocked, he's told that nothing has arrived, as on a real network.
- **After `switched-off`, `cut-off` and `pi-restarts` the Mac isn't told that he has gone,** as when the power goes. After `main-program-stops` it is, because Linux closes the connection.
- **What's said comes from a WAV file:** 16 bits, mono, 16,000 a second, as `interface-made-up` makes. `fake-body-pretend --speech FILE` says it after each press of the space bar.
- **The room is solid:** `LiveWheels(room)` takes any from `test/room.py`, and he bumps into what his lidar sees. So he does in `World`, if he has a lidar.
- **A Mac that's very busy can cut him off by itself:** if his loop stands still for 0.12 s, he hangs up, as he should. `fake.held_up` is the longest that it did in this run. Look there first if a run fails
  that passed before.

## How it's tested without hardware

**A fake body, first,** because the Mac's side can use it straight away. It's the real program, with the simulated head
(`test/head_sim.py`, which runs the board's real code). Only the devices are different:

- **Scripted,** for tests: made-up sound and pictures, a wake word on cue, a network that drops and delays. It runs
  faster than real time, from a seed.
- **Live, on a Mac:** `pixi run fake-body`. The Mac's microphone, speaker and camera, his face drawn in the terminal, and a
  key instead of the wake word. Wear headphones, because nothing cancels the echo. **The key exists only in the fake,** which
  isn't in the package that goes on the card.

| Part | Without hardware | Only hardware can show |
|---|---|---|
| Gate, waking, sleeping | All of it, with random faults | |
| Connection | Real TLS on one machine, with losses and stalls | The house's Wi-Fi |
| Face and neck | All of it, against the board's real code | Whether the looks please |
| Sound | Pieces, queues, resampling, unplugging | The board, its echo cancelling, every delay |
| Wake word | The program, on speech that the Mac makes | Real voices, above all children's |
| Cameras | Choosing and dropping pictures, stalls, unplugging. The calls to Linux, on a real kernel with a pretend camera | The list under "Seeing" |
| Lidar and gyro | All of it, in a made-up room, with pretend ones that speak the makers' formats. Bytes lost and damaged, leads pulled out, a motor that can't turn | The list under "What he senses around him" |
| How he's wired | Every swap of two drop sensors, and every other fault that order 60 names, with a pretend person who also makes mistakes | The list under "Is he wired right?" |
| The Pi's own health | Each fault from a pretend Linux, and what a missing reading does. The Wi-Fi tool with delays, losses and a broken connection | The two lists under "Is the Pi all right?", and the numbers for Wi-Fi |
| Driving | All of it, against the safety controller's real decisions, with 3,000 random runs | How late the Wi-Fi is, how soon he stops, the real port |
| Card and updates | Started in an emulator, with the power cut at random times, idle and in an update | The Pi's own starting, its devices, and how long an update takes there |

## What the Mac must do

- Say `stay` at least every 30 s, and only while there's a conversation.
- **Only stills go to Claude, never a frame of video.** The Pi can't see what the Mac does with one, and the white light
  only means something if this holds.
- Mark sentences that contain his name, with `named`. A person can't interrupt one of those by saying it, so keep them short. Say which piece of sound ended each sentence.
- **When an adult turns him off, send `rest` in place of the last `sleep`,** once all of his goodbye has been sent, to every body that's
  connected, asleep or not. Not when he only starts again, as after an update. Once `pose` says `limp` for all three joints, his switch may
  be used. If a joint has a fault it may never say so, so don't wait for it without an end.
- Keep the Mac awake, and be ready to be called: the Mac listens, the Pi connects.
- Answer every `update` with what `Versions.hear` returns, and tell the owner what `Versions.look` returns: call it every minute or so. What the owner lets in again reaches him within the hour. It keeps the list of
  versions that he didn't come back from. Without the answers, he's never updated ("Updates").
- Give every `trouble` to `Faults.hear`, and ask `Faults.wrong` for the list whenever he may speak of it. When somebody has repaired a part, `Faults.mended` forgets its past. It takes the name that's on the list, also for what several parts share, such as `USB`, and then forgets only what that explains.
- Give every `charge` to `BatteryLog.hear`, and send back what it returns, if anything. **Without that he never drives.** When the step is `sleep`, he waits up to 8 s for a goodbye to begin, and 20 s at most for all of it.
- **To drive him,** answer every `wheels` with a `drive` that has its `at` as `seen`. Ask with `arm` a second or two ahead. **Send `allow` only when an adult says so, and `clear` only when somebody has looked.** Never let what he hears decide either. He also needs his eyes open.
- Expect about 225 small messages a second from his lidar and gyro while he drives, and pass over those that you don't need.
- Say how Claude is, with `claude`, whenever that changes and on each connection, and again within 10 minutes: it's believed for 15.
- Expect him to have no expression in his eyes unless he's watching.
- On `woken`, stop whatever he was going to say next. The Pi has already stopped what it had.
- Send his voice at about the speed of talking: at most 60 s of it may wait ("His voice").
- When `pose` says that someone has moved his head, wait until it says that he'll follow again, and then choose where to look afresh.

## Where things are

| Where | What |
|---|---|
| `src/robin/body/wire.py` | The messages, used by both sides. Each order adds its own |
| `src/robin/body/mac.py` | The Mac's end of the connection. Only for the Mac |
| `src/robin/body/gate.py` | The one way out: what may leave, and when |
| `src/robin/body/tls.py` | The encrypted connection that it leaves by |
| `src/robin/body/attention.py` | Asleep, waking, awake. No I/O |
| `src/robin/body/face.py`, `neck.py` | Looks into lights. Being grabbed. No I/O |
| `src/robin/body/voice.py` | When he speaks, and how far he has got. No I/O |
| `src/robin/body/sound.py`, `wake.py`, `eyes.py` | The devices |
| `src/robin/body/v4l2.py` | Linux's camera calls, for `eyes.py` |
| `src/robin/body/update.py` | When he may be updated |
| `src/robin/body/versions.py` | Which versions the Mac holds back. Only for the Mac |
| `src/robin/body/symptoms.py` | What the Pi can see is wrong, and what it hears from the safety controller |
| `src/robin/body/faults.py` | The list of what's wrong with him. Only for the Mac |
| `src/robin/body/health.py` | The Pi's own heat, fan, supply and Wi-Fi |
| `src/robin/body/wifi.py` | Where is his Wi-Fi good enough? Only for the Mac |
| `src/robin/body/battery.py`, `goodbye.py` | How flat is he, and what must he stop doing? Switching himself off. No I/O |
| `src/robin/body/battery_log.py` | What the Mac remembers about his battery. Only for the Mac |
| `src/robin/body/whole.py` | Saves those two whole, or not at all. His program on the Mac does it in a thread of its own, `kept.py` in the interface |
| `src/robin/body/start.py` | Joins the real devices to the program, and runs it. Only on the Pi |
| `src/robin/body/main.py` | Joins them: the list of what happens in each round of the loop |
| `src/robin/body/devices.py` | What the loop asks of his microphones and cameras |
| `src/robin/body/board.py` | The head's board: found, heard and told |
| `src/robin/body/looking.py` | Which camera may run, and what becomes of a still |
| `src/robin/body/leave.py` | May he drive? Tells the other program |
| `src/robin/body/reports.py` | What the Mac is told of his wheels and head, and how often. No I/O |
| `src/robin/body/drive.py` | The other program: it alone has the safety controller's port |
| `src/robin/body/around.py` | The lidar and the gyro, in the driving program |
| `src/robin/body/lidar.py`, `gyro.py`, `pins.py` | What each one says and is told. No I/O. The Pi's own pins |
| `src/robin/body/braking.py`, `body/system/braking.py` | One recorded stop on the floor: the Pi's half and the Mac's |
| `src/robin/body/wired.py`, `body/system/wired.py` | Is he wired right? The Pi's half and the Mac's |
| `src/robin/body/wall_look.py`, `wall.py`, `body/system/lidar_wall.py` | How far out is his lidar? The Pi's half, the sums and the Mac's half |
| `src/robin/body/reins.py`, `shape.py` | How the two programs talk. His shape, from `config.hpp` |
| `src/robin/body/by_hand.py` | Drives him from the Mac's keyboard. Only for the Mac |
| `body/system/` | The card, and what installs updates (`updater.py`) |
| `body/sabotage.py` | Breaks each rule, to test the tests |
| `test/fake_cameras.py` | A pretend Linux with his two cameras |
| `test/body_sim.py` | The fake body for tests: the real program in a made-up world |
| `test/listener_sim.py` | Someone on the wire who can also see the lights, and judges each byte as it leaves |
| `test/mac_sim.py`, `devices_sim.py` | Its made-up network and Mac, and its devices |
| `test/random_sim.py` | Anything, at any time: messages, names and faults at random |
| `test/room_sim.py` | A made-up room, with a pretend lidar and gyro |
| `test/drive_sim.py` | Random drives, with everything failing at random, and what must never happen |
| `test/fake_body.py`, `fake_mac.py`, `fake_screen.py`, `fake_devices.py` | The live one: his body, the network and a parrot at the Mac's end, his face in the terminal, and a Mac's devices |
