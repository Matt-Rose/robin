# The interface: his ears, his voice, and the way to the adults' phones

The half of the program on the Mac that touches the world. It takes in what's said to him, speaks and shows what his mind answers, and sends the adults what his mind tells them. **It doesn't decide what he says, or whom to tell:** that's his mind, `agent/README.md`.

**Status:** he can be typed to, and the adults' pages work. **His hearing, his voice and his eyes are joined up for his mind to use** (order 77), and `agent-live` runs all of him (order 40). He goes to a place that he's sent to, in simulation (65 and 78). He can also learn an adult's voice (42) and tell whose face is in a photo (56): nothing uses those two yet. Nothing here has met a real body, a real voice or a real microphone.

*Guess* marks a number that nobody has measured, and *tried* one from a quick trial.

## What crosses

**`src/robin/between.py` says all of it, and it's the place to look.** Neither side imports the other, and `test/unit/test_layers.py` fails if one does. `src/robin/joined.py` puts them together, and is the only file that may. Whoever changes `between.py` tells the other side first (`work-orders/MESSAGES.md`).

- **To the mind:** what somebody said, with a label for who it was and how sure that is: a name, "a child" or "a person". Today only the terminal gives one, from the switches that he was started with. `--adult` gives a fourth label, "an adult", because it doesn't say which one.
- **From the mind:** his sentences and his looks, through `say.py`. **It says nothing that the mind's check hasn't signed.** It's given something that knows a signature, and asks it about every sentence at the moment it would be said. Nobody can hand it words in any other way, and a test reads every file here for another way out.
- **What happens to him,** in order, through `Senses.news`: he was called, what was said, what became of each sentence of his, and that he has gone. Below, "All of it together".
- **What's to be sent,** one message at a time. The record is the mind's: nothing here opens it or knows how it's kept.
- **The adults' pages** (below) ask for everything through `Desk`: conversations, notes, flags, deletions, settings, faults and held updates. The mind answers, or raises `Cant` with words for an adult. **The pages open neither the record nor the private folder,** and know no setting by name: they draw whatever `Setting`s they're given.
  The real `Desk` is `agent/desk.py`, and the tests here use the pretend one in `test/interface_desk.py`. `ADesk` in `test/crossing.py` holds both to the same tests. Reading is a button, because a browser may fetch a page that nobody looks at.
- **When he starts,** the fixed lines, and for each person their name, how it sounds, and what it may be misheard as. Nothing else about anybody.

**To work on this side alone:** its tests need nothing of the mind's, and use the pretend one in `test/interface_sim.py`. `test/crossing.py` holds that to what the real one does.

| In `src/robin/interface/` | |
|---|---|
| `say.py` | The only way out for his words. Takes only what's signed. Printed, or in his own voice through a body |
| `senses.py`, `real.py` | All of it together, for his mind to use. The real models behind it, each in a thread of its own |
| `kept.py`, `asked.py` | Two pieces of that: his updates, faults and battery, kept beside his record, and the stills that his mind asks for |
| `stills.py`, `awake.py` | A picture made small enough for Claude. Keeping the Mac awake |
| `legs.py`, `navigator.py`, `maps.py`, `mapping.py`, `reins.py`, `way.py` | Finding his way: below |
| `spot.py` | Going to something that he saw: below |
| `terminal.py` | Somebody who types to him |
| `hearing.py`, `hearing_models.py` | What was said, and when it ended. The models that it asks |
| `voice.py`, `voice_models.py`, `kokoro.py` | His voice: which it is, and the effect. The models that make it |
| `sounds.py`, `figures.py` | How a word is said, and a figure |
| `lines.py` | The fixed lines, made beforehand |
| `pushover.py`, `tell.py` | Messages to the adults' phones, and sending them by hand |
| `unlearn.py` | Has him forget a voice or a face, from the folder of every model that he ever had |
| `faces.py`, `faces_models.py`, `enrol.py` | Whose face it is. The two models that find and measure one. Adding somebody, and removing them |
| `pages/` | The adults' pages, a program of its own. `door.py` says who may come in, for every page at once, with `accounts.py` and `passkeys.py`. `signing.py`, `his_mind.py` and `driving.py` answer for the pages, `app.py` puts them together, and `starting.py` starts them |
| `fetch.py` | Fetches the models that he hears and speaks with, once. `--faces` fetches only those that know a face |
| `trials/` | Not part of him. `hear.py` scores his hearing, and `made_up.py` makes speech for it. `voices.py` tries his voices, with `phones.py` to listen. `faces.py` tries whether he knows a face, and `faces_far.py` from how far away |

| Elsewhere | |
|---|---|
| `interface/made-up-speech.toml`, `voice-sentences.toml` | What the Mac's voices say for a trial of his hearing, and what the candidates for his voice say |
| `interface/sabotage.py` | Breaks each rule here on purpose, and a unit test must notice: `pixi run interface-sabotage`, under a minute. `noticed.json` beside it is written by each run |
| `src/robin/shared/` | What both sides use: `agent.toml` and the keys, and the log without words |
| `test/interface_*.py`, `test/**/test_interface_*.py` | A pretend mind, pretend models, and the tests |

## All of it together

`senses.py` is what `Senses` in `between.py` says, over a body's real connection. His mind reads `news()`, says things through the one mouth, and asks for a still. Everything else goes on by itself.

```bash
pixi run fake-mind DIR      # a pretend mind, with the real ears and voice. It says what to type in another terminal, for fake-body
```

**To start it from another program,** as orders 40 and 68 do: `HisSenses` takes its clock, its folder, its models and its bodies from outside, and `real_parts` in `real.py` makes the real ones. `test/interface_senses.py` starts it with pretend ones, on a pretend clock.

**Who may speak, and when:**

- **He doesn't begin an answer while somebody is talking.** Once some of it has been heard, he goes on. What's said meanwhile reaches the mind when he has finished.
- **But the mind's own rule sees every sentence as soon as it's understood** (`at_once`), also while he talks. So a "stop" reaches his wheels then, and not when a story is over. If the rule says so he falls silent as well, as for his name. The mind is told of that with the words (`Said.cut_off`), and it goes by all of them: "Stop." and then "I'm hurt" isn't one. If the rule itself breaks, his wheels stop, and he goes on speaking.
- **His own voice may stop his wheels, but not his talking.** Nobody can tell yet whether his microphones hear him, so words that are in what he's saying, or said up to 3 s ago, don't cut him off. For his wheels a stop too many only means that he's asked again. If the Pi has to send silence while he speaks (`body/README.md`, "Hearing"), only his name and his button stop him then.
- **What the mind hasn't had when he's stopped isn't lost:** `unread` gives it every sentence that still waits, so that it can look whether somebody is in trouble. What's still in his ears then, not yet understood, is.
- **If they hadn't finished, the answer is taken back:** he stops, and the mind gets all of it as one, marked `again`.
- **If somebody says something else before he has begun,** that answer is dropped, and he answers the new thing.
- **His name stops him at once.** The Pi does that by itself, and the mind hears which sentences were heard whole, which in part and which not at all.
- **But not his last words,** when his program is ending: they may be where to find help. The sentence that his name broke off comes once more from its beginning, only once, and then the rest. His wheels stop at his name all the same. What ended with his body or its microphone board isn't said again.
- **If an adult has turned him off, he lays his head down,** in every body that's connected (order 96): `stop(off=True)` sends `Rest` once his last words are out, so that it doesn't fall when somebody uses his switch. If he only starts again it stays up. He hangs up 0.3 s later, because on poor Wi-Fi his last message would be lost otherwise. The page doesn't say yet when he may be switched off.
- **At most two sentences are with a body at a time,** so little has to be taken back.

**What he does by himself,** in a conversation or not:

| | |
|---|---|
| Stays awake | `Stay` every 10 s, only while the mind says that there's a conversation **and still reads the news.** If the mind has died, he falls asleep |
| How Claude is | To every body, when it changes, when one calls, and every 9 minutes. Not once the mind has stopped reading: a dead mind is no sign that Claude is well |
| Updates | Each is answered at once. What the adults should hear goes to their phones, silently |
| Battery, faults, the connection | Each `Charge` is answered and passed on, each `Trouble` goes on the list, and the connection is timed |

- **If the list of versions can't be read, it's left as it is and no update is answered,** because an empty list would let in again what once stopped him. The adults are told, and somebody has to look at `versions.json`. A list of faults, or his battery's notes, is put aside and begun again.
- **A slow disk doesn't hold him up for the lists that this part keeps.** His record still can, because what he's told has to be on the disk before he answers: 4 ms at most on a quiet Mac, and up to 0.8 s on a very busy one. He stands still meanwhile. The lists of his faults and his battery are saved in a thread of their own (`Writer` in `kept.py`), and if several are waiting, only the newest counts. A version is the exception: it's on the disk before the answer goes, or a crash could let in again what stopped him. If a file can't be saved, the next one that should be says so, as loudly as before.
- **His hearing or his voice crashes:** it's started again after a second, then after twice as long each time, up to a minute. He looks sleepy meanwhile, whatever else he'd show, and the mind is told. The fixed lines still work without his voice.
- **A body that never says how a sentence ended holds nothing up:** 3 s after it should have, it counts as unknown.

**Pictures.** A still is taken only when the mind asks, **and only while he's awake because somebody said his name.** So none goes to Claude when he drives by himself. That's `still` in `senses.py`, the only place where a picture crosses. His video is looked at on the Mac for who is where ("Was it meant for him?"), and dropped. A still is made
smaller first, to the 1,568 tokens that every model takes (about 1460 × 820), or up to 4,784 if there's something to read in it. Whatever the camera wrote beside the picture is left out, and nothing is kept.

**His own part of the delay is about 0.9 s,** and Claude's comes between its two halves. Measured on 29 Dec 2026 over 110 made-up sentences, with his real ears and voice, a real encrypted connection and the Pi's real program, on a Mac that four other programs kept busy:

| | half of them | 19 in 20 | worst |
|---|---|---|---|
| from the end of their words until the mind has them | 0.58 s | 0.86 s | 1.45 s |
| from a checked sentence to its first sound | 0.34 s | 0.42 s | 0.48 s |
| together | 0.93 s | 1.23 s | 1.76 s |

Most of the first is waiting to be sure that they've finished. `pixi run fake-mind DIR --measure FOLDER` does it again. Never with the Wi-Fi, a real microphone or a real speaker.

**Tried in 3,000 random runs,** with bodies that come and go, people who talk at any moment, and crashes: nothing unsigned was heard, no `stay` was sent outside a conversation, no picture from his video crossed, and every sentence got its answer, in order. `test-all` does them again.

## Somebody who types

`pixi run agent-type` starts him: `agent/README.md`, "Typing to him". His words are printed as they pass the check, with his looks in brackets, and at the end the seconds until his first sentence.

- **A line typed at a Mac's terminal can't be longer than 1,023 bytes.** Past that the terminal beeps, and even Return does nothing until some of it is deleted. What does arrive goes to the mind whole.

## Messages to the adults' phones

`pushover.py` sends them, through [Pushover](https://pushover.net), and only there does anything go to a phone. **What they may say, and when, is the mind's:** `agent/README.md`, "Telling the adults". It has written each one down before the interface hears of it.

```bash
pixi run interface-tell                    # sends what's still waiting, now
pixi run interface-tell --test             # one that says it's a test, silently
pixi run interface-tell --test --insist    # and one that rings until somebody answers
```

**Before the first time,** the owner does this once: make an account at [pushover.net](https://pushover.net), put its app on the phone, and make an "application" there. Save the application's token as `~/.config/robin/pushover.token` and the
user key as `~/.config/robin/pushover.user`, the same way. For more than one adult, make a Pushover group and use the group's key as the user key. Then `pixi run interface-tell --test`.

- **Sent until it has gone.** With no connection it's tried after 30 s, then twice as long each time, up to every half hour, and at once when he's started again. If Pushover itself refuses it, a key is probably wrong: then once an hour, because they block whoever goes on asking.
  He only sends while he's running, and for up to 10 s after the last words. For what's left: `pixi run interface-tell`.
- **Two programs at once don't both send it. It can come twice in one case:** if he crashes in the moment between Pushover taking it and his writing that down.
- **He won't start without the two key files,** except as the stand-in, because then nobody could be told.

## The adults' pages

Where the adults read what was said to him, deal with flags and requests, delete, change settings, and mark an answer good or bad. **It's a program apart from him,** so either may be up when the other is down.

```bash
pixi run fake-pages     # with an invented household, on this Mac: http://localhost:8791
```

```bash
pixi run interface-pages    # the real ones, with his mind. Through joined.py
```

**He has to have been started once** since the last update, so that his record is up to date. Until then every page says so, but the one that turns him off. **After an update, start the pages again.** Their name and certificate come from the web server that already serves the owner's other project.

Then, once: `~/.config/robin/pages.toml` says their name and port (the top of `starting.py` has an example). For each adult, and later for each new device, `pixi run interface-pages --invite ID` shows a code in the terminal. They scan it with their phone, press one button, and from then on their face or finger signs them in.

**Who gets in:**

- **Nobody who isn't signed in,** to any page. It's decided in one place, for every path but the six that sign somebody in or take an invitation, so a page that's forgotten is refused. A test tries every path there is.
- **Only an adult of the household,** as the mind names them. Whoever isn't one any more is out within a minute, and what they signed in with is deleted. If his mind can't answer, those that it named last still count, and the first page says so and why.
- **Only from the home network.** The program answers only this Mac, so everything comes through the web server, which says where it came from. **That server must pass on the address** (Caddy does by default): if it said nothing, or a tunnel on this Mac stood before it, everybody would look as if they were at home. A phone that comes by an IPv6 address that the whole internet can see is refused too, so their name should lead only to the Mac's private IPv4 one.
- **A passkey** needs a face, a finger or the phone's code each time, and works only for the name that it was made for. If the pages get another name, everybody has to add theirs again.
- **There's no password.** The first passkey comes from an invitation that's made at the Mac: 256 random bits, for one adult, good once and for 10 minutes. A new one ends the one before. **Whoever scans it first gets in as that adult,** so don't leave it on a screen. It's after the `#` of the address, which a browser never sends by itself, so it's in no server's log.
- **A device that's signed in can add itself** under "Signing in". The last passkey can't be removed there: add another first.
- **What can't be undone, "I've read this" and "It's settled" included, and settings, need a sign-in of the last 15 minutes.** So a phone that's left on the table can be read, but not used to change much. A sign-in ends after a week without use, and after 30 days in any case.
- **An adult's own voice** is on `/voice`: "Whose voice is it?", below.
- **Visitors whose voice and face he knows** are on `/visitors` (order 98): who, since when, and the yes that he needs to go on knowing them. The adult has to say whether it's a child, because a child's voice is harder to tell, and a child's parents have to be asked first. The first page says so when somebody waits for a yes. Forgetting one deletes the files at once. What they told him stays, and the page says where to delete that.
- **If a phone is lost,** removing its passkey signs out all of that adult's devices but the one in use, at once. If it was their only one, make an invitation for the new phone first.

**What they show:**

- **Everything, what he was stopped from saying included,** and that's marked "Never said aloud".
- **Each part of the first page stands by itself.** One that can't be shown says so at the top, and hides none of the others. Once his record has been slow to refuse, the rest that need it aren't asked for: each would wait 5 s.
- **What's still to be read comes first,** however old it is. Opening it isn't reading it: there's a button.
- **Deleting says when the last backup goes,** and asks first.
- **What he has in mind** (`/knows`): his page of what's going on, whom he knows, and his page about each of them. Each line links to the notes that it's from, and says so if somebody would rather that it wasn't spread.
- **An adult can put a page right.** They tick the lines that are wrong and write how it really is. The lines go at once, and he goes by the new words from the next conversation on. No note is deleted. It needs a recent sign-in, because he believes an adult's word before anybody else's. If he has written the page again meanwhile nothing is done, and their words are still in the form.
- **Settings are drawn from what the mind gives.** Only what was changed is sent, so saving an untouched page can't cost him his pass.
- **Nothing that anybody said, no name and no address is in their log,** `pages/pages.log` beside his record, or in an error. `pages/accounts.db` holds who may sign in and nothing of his.

*Tried:* a real Chrome, at a phone's size and with a pretend passkey device, used an invitation, signed out and signed in with its passkey. A guessed invitation and a used one were refused. **Never with a real phone.** With his real mind only `test_joined.py` has opened them, over an invented record. Safari is known only from its documents.

## Who is there

Who spoke, by voice and face together, and who else was there (order 57). `together.py` weighs the two, and `company.py` knows who's there. It's switched on (`FACES` in `joined.py`), and no numbers are made of anybody's face while he has learnt none.

- **Each is turned into odds,** by how often a voice or a face as much alike as that was really theirs, and the two are multiplied. So two that are half sure make him surer, and a voice that isn't somebody's takes back what the face gave.
- **If each by itself says somebody else, he doesn't know.** Neither outvotes the other.
- **`both` is True only if each by itself is at least 0.8 sure that it's the same person.** That's what his mind needs for a confidence (`decisions.md` 75).
- **A face counts for what was said only if it's the only one within 20 degrees of the voice.** With two side by side, or no direction, the faces say who was there, and not who spoke.
- **A poor look never speaks against anybody.** In the dark nobody looks like themselves. AuraFace's own numbers say how good a look is: they're long when it got a lot of a face. Under 14.5 a face may only speak for somebody.
- **A face that the voice doesn't bear out is never more than 0.94,** so a photo that's held up doesn't open bedtime, which needs 0.95.
- **All of a sentence has to be them, or `both` is False.** Somebody may finish what another began. So what comes after a pause is compared by itself, and if it's less than 1.5 s, or some of it was said over him, he may still say whose it is, but not both ways. **Accepted:** a few words by somebody else without a pause aren't noticed.
- **His last 8 looks at a face count together,** about 2 s of them, because each has something of its own. If two looks in a row are less than 0.3 alike, two people have probably crossed, and he begins again.
- **Paintings, and faces on a television, are nobody,** as far as he can tell ("Was it meant for him?").

**Three things go to his mind with each line:** who said it, who else was seen while it was being said (`there`, give or take 2 s, by face alone, so never `both`), and who was there in the 5 minutes before (`lately`, for a game). **He never says that somebody is alone with him.** It's all in memory, and forgotten when he falls asleep. Faces are only looked for once somebody has called him.

**A friend behind him may be taken for a child in front of him,** if that child's voice was never learnt: his microphones can't tell front from back. It's only a wrong name, never `both`.

**What it did, with faces and voices that were put together by chance.** These figures are from before the model for voices was changed (`decisions.md` 79), and can't be repeated, because the photos are deleted. By itself the new one does as well for adults, and better for children. No recordings have both. So the household's own photos, shrunk and darkened as his video would show them, were given the voices of strangers (Samrómur, as above). He had learnt everybody's face, and the voice of the adult only, as it will be. The shares are of all that each said:

| | Good light, 85 pixels | Poor light, 85 pixels | Poor light, 50 pixels |
|---|---|---|---|
| The adult is named, 0.5 or more | 99% | 95% | 93% |
| By the voice alone, for comparison | 96% | 92% | 93% |
| `both`, for the adult | 70% | 47% | 6% |
| A child is named, by face alone | 84% | 71% | 39% |
| A strange child gets a name | 3.8% | 1.4% | not counted |
| Of all names, right, if half of what children say is by friends | 95.7% | 98.0% | not counted |

- **`both` was never the wrong person,** as long as no child's voice was learnt. With children's voices learnt too, it was once, in some 72,000 tries.
- **85 pixels is 1.4 m from his right eye, or 2.7 m from his left,** and 50 is 2.5 m or 4.7 m. So in a dim room somebody will often have to come nearer before he takes up a confidence.
- **It flatters him.** The limits were chosen on these same photos and recordings. Photos are taken from a grown-up's height, and the poor light is a made-up one. The voices aren't the household's, and **nobody has measured a child against their own parent, or sisters against each other.**

**For the bench:** all of it with his own cameras and microphones, and with real visitors. The bar is order 46's: right 19 times in 20, a name at least half the time, and a child taken for an adult less than once in 100.

## Faces

Given a picture, the Mac says whose faces are in it, or that it doesn't know. He himself only goes by it together with voices ("Who is there"). By itself it never unlocks anything, because a photo that's held up would pass for the person.

```bash
pixi run interface-fetch --faces                    # once: the models, 260 MB
pixi run interface-faces --add marigold FOLDER      # 10 photos or more of one person, alone in each, as JPEG
pixi run interface-faces --remove marigold
pixi run interface-faces                            # who is known
```

**Ask the person before you add them,** a child too, and tell them what it's for, and that a sealed copy of the numbers leaves this Mac each night. They can say no. With a child, do it again each year.

- **How:** YuNet finds a face and its eyes, nose and mouth. It's turned and scaled until they're in the usual places, and AuraFace makes 512 numbers of it. Those are compared with the average of each person's photos. It has to be enough like one of them and clearly less like the rest, or he doesn't know.
- **What's kept:** only the numbers, in `faces/known` beside his record, for the owner's account only. The photos stay where they were. The numbers go into his sealed copies as well, never the photos. Removing somebody deletes the numbers here, and that night from the copies, but a backup such as Time Machine may still have them.
- **His own program can only read them.** Adding and removing is a command for an adult. Nothing here can send a picture or a number anywhere, and a test reads each file for a way out.
- **Nothing is said about somebody who isn't known,** and nothing is kept.

**On photos he's good enough at everything but strangers, and there it isn't clear.** *Measured* on 28 Dec 2026 with the household's own, for everybody together. He learnt from 25 photos each and was asked about other days, ten times over with other photos. The second time there were more photos, picked in another way:

| | The bar | First | Second |
|---|---|---|---|
| Right, when he gives a name | 99 in 100 | every time | every time |
| Gives a name at all, for whom he does it least | 7 in 10 | 8.5 in 10 | 7.9 in 10 |
| A child taken for an adult | under 1 in 1,000 | never | never |
| A stranger given a name | under 1 in 100 | never, of 737 faces | **3 in 100, of 557** |
| Children, seen 1 to 2 years after he learnt them | | named 8.8 in 10, always right | 8.9 in 10, right 99.7 in 100 |
| 3 to 4 years after | | named 7.8 in 10, right 99.5 in 100 | 7.9 in 10, right 98.2 in 100 |

**About those 3 in 100:** the second time, a "stranger" was anybody in a photo where nobody from the household was tagged. All that he named were recent, and nearly all were in photos with no names on them, so some or all may be the household itself, missed by the photo program. Nobody has looked. **Until order 57 has tried him on real visitors, don't count on his knowing a stranger from a child of the house.** A stricter setting didn't settle it: at a likeness of 0.55, not 0.43, it was still 1.4 in 100, and he named the household much less.

**What that doesn't show:**

- **The names were a photo program's own guesses,** and hardly any had been checked by a person. So it says that the two agree. The hardest faces may be missing, because nobody had named them.
- **Photos aren't what he sees.** He looks up from about 40 cm, in poor light, at faces that are turned away. That's order 57, with his own cameras.
- **1 face in 40 wasn't found at all,** and isn't in the table.

**From how far away?** *Measured* on 29 Dec 2026: 124 of the household's faces and 155 strangers, each shrunk to the size that his video would show. How far that is comes from the makers' angles and a face 140 mm wide (*guess*), so it's calculated.

| Pixels across the face | Right eye | Left eye | Named in good light | Named in poor light |
|---|---|---|---|---|
| The whole photo | | | 89 in 100 | |
| 112 | 1.1 m | 2.1 m | 88 | 79 |
| 85 | 1.4 m | 2.7 m | 89 | 71 |
| 60 | 2.1 m | 3.9 m | 82 | 53 |
| 50 | 2.5 m | 4.7 m | 77 | 37 |
| 40 | 3.1 m | 5.8 m | 69 | 16 |
| 30 | 4.1 m | 7.8 m | 55 | 2 |
| 20 | 6.2 m | 11.6 m | 16 | 0 |

- **He gets quieter with distance, and not wrong.** One wrong name in all of it, and never a child taken for an adult. Strangers were given a name no more often when small: 0 to 3 of 155.
- **Both eyes will do, and light matters more than pixels.** Beyond about 1.5 m, look with the left. A still has 2 to 2.4 times the video's pixels each way, and so works from further away.
- **"Poor light" is a made-up one:** soft, moved by a pixel or so, and grainy. And these are photos, taken from a grown-up's height. What he makes of a face from below, in lamplight, is still for order 57.
- **YuNet is given pictures 1,024 pixels wide,** which is about half of the video's. At full size it found more faces under 40 pixels, but took longer, and those are mostly too small to name. So that hasn't changed.

To try it again: `pixi run interface-face-far FOLDER --child ID`, and `--dim`.

**Photos to learn from** can come straight from an Apple Photos library where people are already tagged. It works over SSH, only ever reads the library, and took 47 s for 2,900 photos. Look at the top of `trials/from_photos.py` for how. Delete what it makes afterwards.

```bash
pixi run interface-from-photos LIBRARY OUT --person "Marigold Snail=marigold" --alone --since 2026
```

**The other one tried was SFace,** at 39 MB instead of 261. It was as good on recent photos, but it lost children as they grew: after 3 to 4 years it named some of them only half the time, and was wrong up to 1 time in 10.

| | Licence | Learnt from |
|---|---|---|
| [YuNet](https://github.com/opencv/opencv_zoo), 2026may | MIT | WIDER FACE |
| [AuraFace v1](https://huggingface.co/fal/AuraFace-v1), the 100-layer one | Apache 2.0 | "Commercially and publicly available" pictures, as its makers say. They don't say which |

InsightFace's models are better known, but they're for research only, and so is the finder that comes with AuraFace. That's why YuNet does the finding.

To try it again: `pixi run interface-face-trial FOLDER --child ID`. The top of `trials/faces.py` says what has to be in the folder. The bar is order 56's.

## Where a camera looks

Given a place in a picture from either eye, `where.py` says which way that is from his body, and how his head would have to be to look at it. `eyes.py` uses it, to tell whether a voice was meant for him and to match a voice to a face. It never moves his head.

**Each lens is measured once,** because no two are quite alike and the right one is strongly curved. Taken as flat, it would be over 10 degrees out. It takes about ten minutes for each eye, once he has cameras:

1. `pixi run interface-lens --chart chart.pdf`. Print it on A4 at its real size, and glue it to stiff card. A chart that bends spoils it.
2. Stop whatever else on the Mac answers him. Run `pixi run interface-lens right`, and say "Hello Robin". His eyes light up as always when he's watching. **From here he tells you what to do, out loud.** The same is printed, and `--silent` only prints it.
3. Hold the chart up, 30 to 50 cm away, and do as he says: "A bit to your left." "Tip the top towards me." "Now hold it still." "Got it." **Left and right are yours, and not his.** He says one thing at a time, and nothing new until he has said it and looked again. He also says when he can't see the chart.
   It takes 20 to 40 pictures. Tilting the chart tells most about a lens, so in each part of his view he wants one picture held anyhow and one tilted. He falls asleep after a minute in which nobody speaks, whatever the Mac says, so now and then he asks you to say something. A map on the screen shows what's still missing, as you face him.
4. It says how far out the lens may be. It measures it twice, from half of the pictures each, and compares. If they differ by more than a degree, it asks for more.
5. The same for `left`, but **at about 1.5 m,** because that eye focuses by itself and its figures change with the distance. Then `pixi run interface-lens left --compare` twice, at about 0.5 m and 3 m: it says how many degrees they differ, and changes nothing.
6. `pixi run interface-lens right --head`, to check his head. Leave the chart standing about a metre away, and turn his head by hand to eight positions. The chart should seem to stay where it is. What it seems to move by is how far his printed parts are from the drawing.

The lens is kept in `~/.config/robin/lenses/`, one folder for each body. Measure again if a camera is changed, or if the size of its video is: another size gets no answer. No picture is written down.

**How good it is,** *measured* with pretend cameras only, whose lenses were known:

| At worst, in degrees | Middle of the picture | Edges |
|---|---|---|
| The order allows | 1 | 3 |
| The lens alone, found from 20 to 29 pictures | 0.1 | 0.1 |
| Then 1,500 random places from 0.5 to 4 m away, any way his head goes, with the distance known | 0.1 | 0.1 |
| The same, with the distance guessed a fifth too near | **1.8** | 2.3 |
| Or a quarter too far | **1.4** | 2.0 |

**With his directions,** 60 pretend people who only listened, and moved the chart clumsily, all got there. It took them 36 to 39 lines on average, and 48 at most. The lens was then 0.3 degrees out at worst in the middle, and 0.4 at the edges. (The table is from before he gave any, with the chart held at random.) No real person has tried it.

So a poor guess of the distance goes over the order's 1 degree in the middle, for somebody about half a metre away.

- **How far away something is has to be guessed.** His eyes are in front of the point that his head turns about, so for somebody half a metre away it matters by a few degrees. `far` guesses it from the width of the face (*guess*: 140 mm).
- **A picture is matched to how his head was at that moment.** If it turned by more than 2 degrees (*guess*) in the 0.16 s in which the picture may have been taken (0.1 on the Pi's word, *guess*, and a little on either side), or a joint didn't answer, the direction says that it isn't `sure`. Take the next picture.
- **`checked` is another matter, and today it's always false.** It's `Pose.trusted`: whether anybody has seen that his nod and tilt are right, because a rod that has come off can't be felt. Nothing on the Pi says so yet. A face doesn't need it. **Overruling a stop does.**
- **Not known until he's built:** whether his cameras and head are as drawn, how much the left eye's figures change as it focuses, and how late a picture's time really is.

## Hearing

`hearing.py` takes the Pi's pieces of sound and gives out what was said, once somebody has finished saying it. It's built (order 38), and tried only on made-up speech.

```bash
pixi run interface-fetch                       # once: the models, 900 MB, into ~/.cache/robin/hearing. After that he needs no network to hear
pixi run interface-hear FOLDER                 # is his hearing good enough? FOLDER is private, never in here
pixi run interface-hear FOLDER --ask           # it shows you each sentence that came out differently, and you say whether it means the same
pixi run interface-hear FOLDER --some 70 --live    # 70 of them, no faster than they were said
pixi run interface-made-up FOLDER              # makes a folder of speech, music and noise with the Mac's own voices
```

| Model, all on the processor | What it does | Licence | Size |
|---|---|---|---|
| Parakeet TDT 0.6B v2, by NVIDIA, as made smaller by the makers of `sherpa-onnx` | Sound to words, with the names as hints | CC BY 4.0. `sherpa-onnx` itself is Apache 2.0 | 661 MB |
| Silero VAD v6.3 | Is there a voice in this 32 ms? | MIT | 2 MB |
| SmolLM2 135M Instruct, by Hugging Face | Could a sentence end after these words? | Apache 2.0 | 139 MB |
| ResNet293, by WeSpeaker, trained on VoxCeleb | What does this voice sound like? "Whose voice is it?", below | CC BY 4.0 | 109 MB |

Together they take 2.5 GB of memory at most.

**When somebody has finished.**

- **At the first 0.2 s of quiet the words are written down, and the language model is asked how likely they are to end there.** "Can you tell me about the" is waited for, 1.2 s. "It started to rain" is given out at once.
- **"It started to rain" may be half of something,** and no rule on the words can know. So whatever is said within 1.2 s of the last word is joined to it, and the whole comes again, marked `again`. **Whoever uses `hearing.py` must therefore
  say nothing while `talking` is true, and drop what a sentence started when its `again` comes.** Nobody hears the difference: they go on within 0.9 s of the text, and in 156 timed turns his first checked sentence came sooner than 1.5 s once. It costs an answer that's thrown away. **Order 40 must keep to this, and
  anything that acts at once, such as a fixed line or a tool that can't be undone, must wait until `may_go_on` is false.** That's 1.2 s after `ended`, and up to 1 s more if there's a sound that may turn out to be them.
- **Music isn't somebody talking.** Silero takes some of it for a voice, but is seldom sure for long. So `talking` is true only once it has been 85% sure on average over a third of a second, and the words are written down only if it was 90% sure over half a second. A short word is judged whole.
  It's any such stretch, and not the whole: judged on the whole, a sentence said over music could be lost, and a radio kept `talking` true for up to 30 s at a time. **So `talking` comes 0.2 to 0.3 s after somebody begins.** A television is a real voice, and telling it from a person is order 41's.
- **A short word is easily lost, and "stop" was** (found on 1 Jan 2027, when somebody said it while he drove and told a story). It had two causes:
  - **The rule against music threw it away.** Any word begins and ends with a step or two that Silero doubts, and in "stop" they were a third of it. So something shorter than half a second also counts if its middle is 94% sure (`CERTAIN`).
  - **Parakeet heard "stock" or "star".** It needs quiet around a word, and got 0.3 s before and 0.2 s after. So a sound of less than 2 s gets 0.7 and 0.8 s more (`roomy`). That takes 50 ms. Longer ones don't need it: on 304 sentences it made no clear difference.

  With the Mac's own voices, "Stop." by itself now gets past the first rule in 33 of 35, where it was 23, and with more noise in 31 instead of 19. Through all of his hearing, ten short phrases in 12 voices came out right 109 times of 120, and 96 before. **So about 1 in 10 is still misheard,** and some are still lost: whoever acts on "stop" should know that "stopped" and "stock" may be one. Of 100 whole sentences, 91 were right both ways.
  **What it costs:** music may pass for a short word a little more often. In 240 minutes that the limit wasn't set on, he wrote down three words, and three before. In the 260 that it was set on, at most four instead of two. No real voice has said any of these to him.
- **Rejected: Smart Turn v3, which listens for how a sentence sounds.** On the Mac's voices it called 65% of real ends finished, and 38% of pauses. Adding it to the language model spared few pauses and made a third of the ends slower. Its makers
  report 94% on English, some of it real people, so it may be worth another try when there are recordings: how a voice falls is the one thing that could tell the two kinds of "It started to rain" apart.
- **He follows one way of writing it down at a time,** and not four, which is usual (`WIDTH`). With four, the speech model sometimes wrote nothing at all for several seconds of clear speech, when several people talked at once. His mind would have ignored whoever it was. With one it always found words. **Nobody has checked that they're the right words.**
  It costs a little. On 758 made-up sentences 92.1% kept their meaning instead of 93.8%, where 24 that differ were counted as lost because nobody has ruled on them, and 94 names of 124 were right instead of 97. Rejected: a second model that's only asked when the first finds nothing, for 1.1 GB of memory. Rejected: asking again for each half, which still missed some.
- **Somebody who talks for 20 s without a pause of 1.2 s** is taken at the next short quiet, and at 30 s whatever happens, because the model gets worse and slower with long sounds.

**Names,** in this order: the names in the people file, as hints; then its `near_misses`; then Claude, who has the list. What was heard before the near misses were put right is kept as `heard`, because "two pence" isn't always Tuppence. **To find near misses,** run
`interface-hear FOLDER --show` and add what it shows to the people file. One that's also another person's name, or part of it, or their near miss, is refused when the file is read: one of them would be taken for the other. The hints are kept weak on purpose: at 5 instead of 2, he heard 242 names in 451 sentences where nobody had said one.

**The bar, fixed on 25 Dec 2026:** with the household's real voices, through the real microphones, at least 9 sentences in 10 keep their meaning, counted separately for adults and children. Nobody publishes figures for children on any of these. **It hasn't been tried.** Recordings stay in the
private folder, as for the wake word. **If it fails, that's the order's escalation:** the next step on the Mac is Whisper, and never a service.

**What it did on 27 Dec 2026,** on an M4 with 16 GB. **These are eight of the Mac's own voices, all adult, close up and in a silent room. They show that it works, and not that it's good enough.** 758 sentences of 1 to 4 s, 342 of them with a pause of 0.3 to 0.8 s in the middle:

| | |
|---|---|
| The same words | 682 of 758 (90%) |
| Kept their meaning | 698 of 758 (92%). 24 of the other 60 nobody has read, so they count as lost. The rest were read by the Claude that built this, and by no person |
| Names right, with a hint and before Claude | 94 of 124 (76%), and none that nobody said. "Tuppence" comes out as "Tuppens" |
| Cut in on, if his mind keeps to the rule above | None |
| Given out in the middle of a sentence, and taken back | 75 of 342 (22%). Where the first part couldn't stand alone, 20 of 242. Where it could, 55 of 100 |
| From the end of a sentence to its words | 0.36 s for half, and 0.41 s or less 19 times in 20. At the speed of talking, 70 of them: 0.40 and 0.45 s |
| 17 minutes of music, noise and silence | No words |
| Another 500 minutes of music | Words in 5 places: "Mm-hmm" twice, "Yeah", "So" and "Bye bye". 2 of them were in the 200 minutes that none of his numbers were set on |
| 150 of the sentences said over music, 20 to 5 dB quieter than the voice | 136, 133, 133 and 127 the same words, and none missed. Without music, 138 |

- **Some of his numbers were set on these sentences, so they flatter him a little.** The limits that keep music out (`CLEAR`, `STRETCH`, `SURE`, `LONGER`, `LEAST`) were set on 200 of them and on 400 minutes of music, 300 of them among those above. All the others were set before these were written. On 748 other sentences, which none of
  those limits were set on, 680 had the same words (91%), and none was missed.
- **Keeping music out costs the very quietest speech.** At a hundredth of its loudness, 8 sentences of 250 weren't heard at all. At a thirtieth, none.
- **The times are of hearing alone,** with nothing else running but the Mac's own programs and an idle browser. The Pi and the network come on top.
- **A longer sentence takes longer:** the words of 5 s of sound take 0.18 s, of 15 s 0.47 s, and of 30 s 0.98 s. So past about 10 s the text comes later than 0.6 s after the end.
- **Without the joining up, the order's limit of 1 cut-in in 10 can't be met on these sentences.** The first set of rules, which had none, cut in on 85 of 333 such sentences.

**Not known until there are real voices and microphones:** everything about children, distance, a room's echo, a television, two people at once, and his own voice leaking in. Also how long people really pause, and whether a quiet voice far away passes the limits
that keep music out.

**What to record, once,** for this, for order 46 and for the wake word: in `adults/` and `children/`, one ordinary sentence to a file, at least 50 of each, with at least 0.3 s of the room before it and its own pauses left in. `said.toml` lists what was said. `nothing/` is ordinary
sound without speech, at least 10 minutes of it. `src/robin/interface/trials/hear.py` says it exactly. It isn't a pass until all of that has been tried. Nobody notes the pauses in real speech, so there he may cut in on 1 in 10 of all the sentences.

**Nothing is kept.** A sound is dropped 1.2 s after its last word, or up to 1 s later if something follows it at once. While nobody speaks he holds the last 1.6 s, for the quiet beginning of a first word. `forget()` drops all of it at once: it must be called when he falls asleep. The test that reads every file of his for a way out covers these files too.

## Was it meant for him?

With a television on, or people talking to each other, he ought to keep quiet. Claude decides that, because it's better than a rule at telling "pass the salt" from a question. The Mac collects what it can tell, and each `Said` carries it as `clues`: `turns.py` what he hears, and `eyes.py` what he sees. Nothing reads them until the agent's half is built.

| Clue | What it says | When nobody can tell |
|---|---|---|
| `same_place` | It came from within 20 degrees (*guess*) of whoever he's talking to: who called him, and then whoever he last answered. Not a television that he let pass | `None`: no direction, or he has rolled since |
| `seen` | All that he finds within 20 degrees (*guess*) of there: somebody, a picture, a screen | `None`: nothing found, no direction, or his lens was never measured |
| `over_him` | It began while he was speaking | |
| `since` | Seconds since his last word | `None`: he has said nothing since he woke up, or it began over him |

- **None of it keeps words from the mind, or from the look for trouble.** `same_place` is weak: his microphones can't tell front from back, and nobody has tried them yet.
- **What his microphones hear while he speaks has no direction,** because it may be his own loudspeaker's. If somebody goes on after a pause, the last part says where they are.
- **One thing is dropped here: his own voice.** What's dropped is never looked at for trouble, so the rule is strict. Every word has to be his, in that order, at the time when he said it to within 0.7 s (*guess*), and at least three of them. One word more and the mind gets all of it, with `over_him`. **If he says "tell somebody if you're hurt" and a child says "I'm hurt", it arrives.**
- **Never dropped:** a sentence that `at_once` acts on, one that he was stopped in, and anything while that rule is broken.
- **Accepted: somebody who says the same words along with him, in time, isn't heard,** as when a child joins in with a rhyme. If they say anything of their own, all of it arrives.

**What he sees.** Four times a second, while he's awake because somebody said his name, a picture of his video is looked at on the Mac and dropped. `glance.py` finds the faces, without comparing them with anybody's, and what changed since the last one. `eyes.py` turns that into directions, by his lens and his head, and `around.py` follows it. It takes about 30 ms a picture.

- **He never says that nobody's there.** A child across the room can be too small to find, behind the sofa or turned away, and a voice behind him sounds like one in front.
- **A picture is a face that hasn't moved for 30 s** (*guess*), by 15% of its width, about 2 cm. A still face seemed to move by 1.5% in good light and by 10% in very poor light. Until then it counts as somebody, and once it has moved it always does: he'd better answer a painting once than ignore a person.
- **A screen is known by its cuts:** a whole rectangle changes at once, three times in 30 s in the same place. In made-up scenes a television was known in 20 runs of 20, half of them within 17 s, and people who walk about, a swinging arm and a lamp never passed for one. **A film without cuts isn't known, and nor is one in its first half minute.** Then its faces count as people, and Claude has only the words and the direction to go by.
- **Faces on a screen don't count, and whoever is in front of it does.** A face on it jumps at a cut. A person's doesn't, or they came from beside it.
- **If he's carried off, he forgets all of it,** directions included. He sees that himself: his head was still, and nearly every part of the view shifted. Nobody who walks past close by can cause that. Being turned by less than about 1.5 degrees between two looks isn't noticed. If his wheels roll, he forgets it too.
- **While his head moves he can't say where anything is,** so those pictures are passed over.
- **It needs `pixi run interface-fetch`** for the model that finds faces, and his lens measured with `pixi run interface-lens`. Without them, or if it crashes, he goes by ear.
- **Apple's Vision framework was meant to do this, and doesn't.** Tried on one public portrait at 1920 x 1080, it needed a face of about 100 pixels, where YuNet, which he had already, finds one of 24. And it found nobody whose face was hidden, which would have been the reason to have both.

**For the bench, with his real parts:** which way the microphones' angles run, and how far they lag. Whether his own voice reaches his microphones at all, and if its words come within 0.7 s of when he said them. A real television in a real room, by day and by lamplight. How much a real face moves when somebody sits still. Everything here has only met made-up scenes.

## Whose voice is it?

He can learn an adult's voice and say how likely it is that somebody who speaks is them (order 42). It's switched on (`NAMES` in `joined.py`), but until somebody has had a lesson everybody is "a person", and no numbers are made of anybody's voice.

**An adult teaches him their own,** from their own page, `/voice`, after proving with their passkey that it's them. The page shows eight sentences, one at a time, and they read each to him, not to the phone, because he has to know it through his own ears. Children are order 46.

- **Only the sentence that he was waiting for is learnt from,** so a child who talks in between isn't taken for the adult, and his mind hears that as always. **A sentence is only kept from his mind if it's word for word what he was waiting for,** or the beginning of it. If anything is different, or more was said, it goes there, marked `repeats`: "help me" at the end of it mustn't be missed.
- **All eight have to sound like one person.** If one doesn't, it's to be read again. Each has to be like at least half of the others. In recordings, an adult's own sentence passed 98 times in 100, and 93 in noise. If one sentence of six was another adult's, that one passed 1 or 2 times in 100. By likeness to the average of the others, as it was at first, that was half of them. **If somebody else reads all eight, he takes them for the adult.** The page says so.
- **What's kept is 256 numbers for each sentence,** beside his record, for the Mac's owner only, and never the sound. A lesson that isn't finished within 10 minutes leaves nothing. An adult can have theirs forgotten at any time, whether or not he's running, and it goes from the folder of every model that he ever learnt them with. **The numbers go into his sealed copies too** (order 97), and the page says so before anybody begins. What's forgotten goes from them at once, or that night if they can't be reached. A backup of the whole Mac keeps it.

**`sure` is how likely he is to be right, with everybody in mind whom he never learnt.** The error that matters is a child who's taken for an adult. So it isn't how much more it's like one adult than another, but how often a voice that's as much like theirs is really somebody else's. It assumes that an adult whom he has learnt says a quarter of all that he hears (*guess*).

- **Under 0.5 the mind only hears "a person",** and it's never more than 0.98.
- **A sentence of more than 4.5 s is compared in parts of 3 s,** because somebody else may have said the end of it. The least sure part counts, and if two parts are two adults', it's nobody's. **Accepted:** a few words by somebody else in the middle of a long sentence aren't noticed.
- **Less than 1.5 s of voice is nobody's,** and nor is what was said while he was speaking. So "Goodnight, Robin" by itself never says who it was.
- **It takes 0.2 s for 3 s of voice, so he begins before he needs it** (`ahead.py`): as soon as somebody pauses, while he waits to see if that was all. At real speed, on this Mac, that made his hearing typically 23 ms later for each sentence. Begun only once he had the words, it was 0.2 to 0.9 s.

**What it did, on public recordings of strangers** (Samrómur, 69 adults and 97 children who read aloud in Icelandic, up to 3 s at a time, two adults learnt from a few sentences each):

| How sure he says he is | The adult's own voice gets that | A child's does | The same with noise, 10 dB below the voice |
|---|---|---|---|
| 0.5 or more | 97% | 1.8% | 94%, and 0.6% |
| 0.8 or more | 96% | 0.8% | 84%, and 0.2% |
| 0.95 or more | 94% | 0.3% | 70%, and 0.05% |

- **He was right about as often as he said.** Of what he called 0.8 to 0.95, 89% was right, and of 0.5 to 0.8, 73%. On people whom the curve hadn't been fitted on, it held as well.
- **These are a stand-in, and flatter him.** They were read aloud, close to a phone, by people who aren't related. **Nobody has measured a child against their own parent,** who may well sound more alike, nor anybody through his own microphones from across a room.
- **It isn't proof of who somebody is.** A recording passes, and so may somebody who sounds alike. So by itself it only lets an adult go on talking in quiet hours. Anything serious takes their face as well (`decisions.md` 75).
- *Tried* once with the real models, with five of his own made-up voices: both "adults" were learnt from eight sentences. One of the three "strangers" passed for one of them at 0.94. Those voices come from one program and are more alike than people, but it's what a wrong name looks like.
- **Three models were compared, and the owner chose ResNet293,** in place of TitaNet, because it's the best at telling children apart (`decisions.md` 79). Each was tried against others of the same sex, and children against those of about the same age. This is how often somebody was known if 1 in 100 of the others passes:

  | | TitaNet | ResNet293 | CAM++ |
  |---|---|---|---|
  | Children | 60% | 70% | 45% |
  | Children, in noise | 33% | 53% | 43% |
  | Adults | 94% | 94% | 92% |
  | Adults, in noise | 91% | 89% | 87% |

  There were only about 45 children, so how much better it is isn't certain: in noise, between 1 and 32 points.

**For the bench:** an adult and their own children through his real microphones, near and across the room, and with a cold.

- **About a third of a child's lines have no name by voice alone,** and that's on purpose. Children sound alike, so a child's name needs a likelihood of 0.9, by a curve of their own. At less, friends whom he has never learnt would get one of their names too often. Seeing their face puts that right. With this model, in 3,000 invented households:

  | Learnt | A child gets their own name | A strange child gets one | Children's names that are right | The same in noise |
  |---|---|---|---|---|
  | 2 adults, 2 children | 69% | 0.7% | 98.9% | 63%, 0.1% and 99.8% |
  | 6 adults, 4 children | 69% | 1.3% | 98.0% | 62%, 0.2% and 99.7% |

### A lesson by talking

**An adult of the household can have one too,** instead of reading: "I'll say it after him" on `/voice`. He begins once he's called, says thank you at the end, and the page shows how far he is, or why it came to nothing. It learns only their voice, because the household's faces were learnt from photos. Whether it teaches him a voice as well as reading does isn't known, so both are there. A child of the household has none yet: whether he can tell them apart is order 46's trial, with his own microphones.

He can learn a visitor's voice and face by talking with them (order 98, `repeating.py`). He says a short sentence and they say it after him, eight times, and then they look at him for a moment. So nobody has to read, and a young child can do it. **It works, and it's switched on** (`VISITORS` in `joined.py`). The real Claude has only had a pretend lesson, and the real lesson only a pretend Claude. Whether to offer one, and to whom, is for the mind.

- **The program gives the lesson, and not Claude.** All that he can say in it is twelve sentences in `repeating.py`, which people have read. His mouth takes those word for word, and nothing else that isn't signed. So no name is ever in one.
- **Whatever else is said reaches his mind, at once.** He stops in the middle of his sentence for it. If the mind says something, the lesson waits, and then he says that sentence again. Nothing that the mind says is lost by that, which it was at first: of two sentences in a row, the lesson took the first one with it. The agent's chat found that. Only what's word for word the sentence, or its beginning, is kept from the mind.
- **Nothing is kept before the end, and nothing if it's stopped:** by the mind, by a goodbye, by his falling asleep, or because they say nothing three times.
- **All eight have to sound like one person,** as in the lesson on the page. If they don't, the odd ones are said again, once. After that nobody is learnt.
- **And like whoever said yes.** Otherwise somebody beside them could say all eight, a keen grandchild for instance, and he'd call the child by their name. The mind gives the number of today's voice that said yes, and the sentences have to be as much like it as they are like each other. On the public recordings the right person passed 96 times in 100, and 90 in noise. Of strangers of the same sex and age, 1 in 80 did. **He can't tell without that number,** and a short "yes" has none. In any case nobody is learnt as a visitor if he'd mostly take them for somebody else whom he has learnt.
- **Their face is learnt only if it's the only one that he sees,** from 12 clear looks that are like each other. A face that never moves is a picture, and isn't learnt. If he can't see one well enough he has their voice, and that's something.
- **The files are in `visitors/` beside his record,** named by a number. Whose it is, only the mind knows. It gives him a list of those whom he may know, and the files of anybody who isn't in it are deleted.
- **Until an adult has said yes on their page,** he never counts as sure of a visitor by voice and face both, so nothing serious goes by it. After the day of the lesson he doesn't know them at all before that yes.
- **Not known:** whether sentences that are said after him teach a voice as well as sentences that are read. The open recordings have only read ones. And nothing of it has met a real microphone, camera or child.

### Which voice is which today

Voices that he hasn't learnt get a number, in the order in which they come, with each line that they say (order 99, `todays_voices.py`). So a visitor says their name once, and his mind can put it to their later lines. `NUMBERS` in `joined.py` switches it, and it's on since the real Claude was tried with visitors on 1 Jan 2027.

- **It's in memory only,** and gone when he's switched off or his day is over, whether or not anybody speaks. Then the numbers begin at 1 again.
- **A number is in a field of its own, `Said.voice`, and never in the speaker's label,** because his mind takes any label that it doesn't know for somebody's name.
- **Whoever he can name has no number.** It's a help for conversation, and proves nothing.
- **A voice joins an earlier one if they're at least 0.6 alike,** and at least 0.1 more than with the next. It's a new one below 0.2. In between, or under 1.5 s, or over his own voice, it gets no number.
- **He knows 20 at once,** because a television has many. The one that was silent for longest is forgotten, and its number isn't given again.

**What it did, on the same recordings,** in 500 pretend talks of each kind, with everybody's sentences in any order. They have 2 to 6 sentences each, of 1.5 to 5 s:

| Who talks | Two people under one number | Somebody with two numbers | Lines without a number |
|---|---|---|---|
| 2 adults | 0.0% of talks | 5% of talks | 26% |
| 3 adults | 0.0% | 7% | 33% |
| 5 adults | 0.8% | 11% | 42% |
| 2 children | 0.4% | 5% | 43% |
| 3 children | 1.2% | 5% | 52% |
| 5 children | 1.8% | 5% | 62% |
| 5 of both | 0.6% | 10% | 41% |

- **With noise, 10 dB below the voice,** no kind had two people under one number in more than 0.8% of talks. Somebody had two numbers in up to 20%, and 43 to 66% of lines had none.
- **He knows somebody better with every line.** After one line of theirs, 53% of what they say next gets no number, and after four or more 2%. In noise it's 77% and 15%. So a name is often given on a line without one.
- **Some never get one.** After three sentences each, that was 9% of people with two adults, and 27% with three children: a voice that's a little like an earlier one is neither that nor new.
- **At 0.5 instead of 0.6 it failed for children:** in 11% of talks among three of them, two were taken for one. They sound more alike than adults do.
- **It flatters him.** The limits were chosen on these recordings. Each person was recorded on one phone, mostly at one sitting, and nobody is related. **Nobody has tried sisters,** nor somebody who comes back in the afternoon.

## His voice

`voice.py` takes a sentence and gives out sound for `Voice` in `src/robin/body/wire.py`, a piece at a time. It's built (order 39).

**He's george, with no resonance and a livelier pitch, for now.** The owner listened to the four on offer on 27 Dec 2026 and chose him by ear. They found all four a little flat, and thought that less of the robot helped. Then they heard george's voice rise and fall 30% more than it does by itself, and liked that better.
Better open voices are to be looked for later. The effects and the other voices are still there.

```bash
pixi run interface-fetch                    # once: his voice too, 330 MB, into ~/.cache/robin/voice. After that he needs no network to speak
pixi run interface-voices                   # plays the ten sentences in each voice on offer, 5 to 6 minutes
pixi run interface-voices kind --voice george --effect light --chest    # one sentence of one voice, as through his own speaker
pixi run interface-voices --files           # all of them as files for a phone, with index.json, into ~/Library/Application Support/robin/voices
pixi run interface-fetch --trial            # 1.3 GB more: a listener that only --try needs
pixi run interface-voices --try --control   # which voices qualify? About 10 minutes, and it plays nothing
```

| What | Licence | Size |
|---|---|---|
| Kokoro 82M, by hexgrad: the model and eight British voices | Apache 2.0 | 331 MB |
| misaki, by hexgrad: its British dictionary | Apache 2.0 | 7 MB |
| espeak-ng, through `espeakng-loader`: guesses how a word is said that the dictionary lacks | GPL 3. It's only a dependency, and nothing of it is copied into here. If this program is ever given to anybody with it inside, that matters | 20 MB |
| Only for the trial: wav2vec2, by Facebook, which writes down sounds | Apache 2.0 | 1.3 GB |

**Kokoro runs on the Mac's graphics chip, in a program of our own** (`kokoro.py`, with Apple's MLX). Its makers' needs PyTorch, and took 1.0 s for a sentence of 7 s on the processor. Ours is as quick as theirs on the graphics chip, and can also start before the whole sentence is made, raise a voice and steady it.
Compared with theirs on three sentences, each sound lasts exactly as long, and the two differ no more than theirs does from one run to the next. A test keeps it so. **MLX keeps 11 GB of memory for itself if nobody stops it:** `kokoro.py` allows it 0.5 GB.

### The candidates

**To qualify,** a voice starts within 0.3 s, 19 times in 20, on a quiet Mac, and speech to text hears back every word of the 50 sentences in `interface/voice-sentences.toml`, plain, and again through the filter that stands for his chest with the effect on. Names, hyphens and numbers are among them.

| Voice | Hz, words a minute | Starts, s: typically, and 19 times in 20 | Sentences with every word, of 50: plain, and as through his chest | |
|---|---|---|---|---|
| **arthur:** George and Daniel, half each, raised by 8% | 141, 152 | 0.12, 0.15 | 50, 50 | **On offer** plain, light and stronger. All three pass |
| **george** | 140, 142 | 0.12, 0.15 | 50, 50 | **Chosen,** livelier: see below |
| **clara:** Isabella, Lily and Daniel, a third each, raised by 20% | 202, 153 | 0.12, 0.16 | 50, 50 | **On offer,** light |
| **edith:** Isabella and Daniel, half each, raised by 15% | 186, 152 | 0.12, 0.16 | 50, 50 | **On offer,** light |
| daniel, raised by 14% | 138, 160 | 0.12, 0.15 | 50, 50 | Qualifies. Left out because he's half of arthur, and his voice rises and falls the least |
| emma | 180, 158 | 0.12, 0.16 | 49, 49 | **Fails:** "Xancy" for Xanthe |
| isabella | 204, 154 | 0.12, 0.16 | 49, 49 | **Fails:** the same |
| lily | 183, 156 | 0.12, 0.15 | 49, 49 | **Fails:** the same |
| alice | 213, 157 | 0.12, 0.15 | 48, 48 | **Fails:** the same, twice |
| fable, raised by 16% | 142, 151 | 0.12, 0.16 | 47, 46 | **Fails:** the same, twice, and "we can" for "we could". It rises and falls the most of all the men |
| lewis | 102, 142 | 0.12, 0.22 | 49, 49 | **Fails:** papier-mache. And he's far too deep for what was asked |

All are Kokoro's own voices or blends of them, so the licence is the same, and every one makes 18 s of speech in a second. "As through his chest" is with the light effect.

**george, livelier, was tried by himself afterwards,** once figures were read by new rules: 50 of 50 sentences as he is, and 50 of 50 as through his chest. **Of 84 sentences with the names in the people file, neither listener heard the name in one,** as he is. As through his chest they heard all 84, and george plain lost none either way.
It's on the edge, and not because he's livelier: the same sentence is lost at some pitches on either side, and heard at others. He started in 0.23 s, and 0.25 s or less 19 times in 20, but the Mac was busy with other things. On the same busy Mac the old program and the other effects took as long, so the 0.12 s above is still what to expect on a quiet one.

**Failed before they were tried:**

| Voice | Why |
|---|---|
| Piper's eight British ones | alan: "All rights reserved". cori: made from a volunteer's recordings of books, who never agreed to be a voice. alba, jenny and northern_english_male: not southern. semaine: no commercial use. vctk (109 people), southern_english_female and aru: the licence allows it, and Piper starts sooner than Kokoro. **But each voice in them is one real person's, and he mustn't be cloned from one.** 14 of vctk and 10 of southern_english_female were tried before that was settled: flatter than Kokoro, mostly quicker than 170 words a minute, and at least 4 sentences in 50 weren't heard back at the first go |
| Chatterbox (MIT) | It takes no spelling of the sounds, so a name can't be put right. And its voice is cloned from a recording |
| Qwen3-TTS (Apache 2.0) | It takes no spelling of the sounds, and none of its ready voices is British. By its page: it wasn't run |
| Kitten TTS 2, Pocket TTS, NeuTTS Air | No spelling of the sounds, or a voice cloned from a recording. By their pages: they weren't run |
| The Mac's own | They start at once, 0.02 s. But only the oldest Daniel is really installed here: the five other British names that were tried gave exactly his sound. He's the "flat screen reader" that the owner doesn't want. Apple's licence wasn't checked |

**Where Kokoro's voices come from.** Its maker says that they learnt from recordings in the public domain or freely licensed, and from the speech of big companies' own programs, with "no custom voice clones". It doesn't name anybody, and nobody here can check. **That's why arthur, clara and edith are blends:** nobody speaks like them. george isn't one.

### Was it the voice, or the listener?

**Parakeet, which he hears with, misses words that were said well.** So "every word is heard back" can't be met by asking it alone: the best voices get 47 of 50 from it. This is how the two were told apart:

1. **It's compared by sound, and not by spelling.** "Tuppens" is Tuppence. Nobody can hear how a name is spelt.
2. **Whatever Parakeet still misses, a second listener listens for.** It writes down sounds and knows no words, so it can't mislead itself about a name, and doesn't mend one either. The word counts as heard only if each of its sounds is there, in order. Its American ear is allowed for: `trials/phones.py` lists how.
3. **A word that neither heard is lost, and the voice fails.**

**On a voice that's surely clear,** the Mac's own Daniel, the two together lost 3 sentences of 50, and those were his mistakes: he wasn't told how Xanthe is said, or papier-mache, and both listeners heard what he said instead. So with the words that he did say right, they lost none.
The rules were settled during the first trials. The last change was to listen for a word with a hyphen as one word, since its halves are said otherwise by themselves. It cleared papier-mache for some voices, so all of them were tried again after it. The table has only that last trial.

**What it found was real.** Most of Kokoro's voices now and then say the "th" of Xanthe as an "s". In 14 sentences written to be hard in that way, george did so in none, played plain, arthur in one, and Isabella and Lily by themselves in 4 or 5. clara did so in none and edith in one, but they were picked from about 50 recipes for that. **So 50 of 50 doesn't mean never.**
Making that sound longer cured the sentence in the test and spoilt others, so it was taken out again.

### How he says a word

- **`sounds.py` turns the whole sentence into sounds before anything is spoken.** First come the names, as the people file spells them, then the dictionary, then its endings, then a guess. If even the guess has no sound for something, **`say()` raises `Unsayable`, and there's no sound at all.** No word is dropped.
- **"Hmm" and "Mm" have no vowel,** since with one they were "hem" and "um". **"Twenty" and "seventy" have a mark, ʔ, that stops his voice before the T,** which he swallowed: "twenny", and "seventy" more often than not. The dictionary's own sounds for them are right, and it's the voice that does it. Both by the owner's ear, 28 Dec 2026, then measured
  in the sound itself: neither listener notices a swallowed T. "Ninety", "plenty", "winter" and "centre" don't need it. **"Shh" still ends in a vowel, "shuh",** and nobody has looked at that yet.
- **A guessed word is said, and listed** in `Saying.guessed`, for the adults to put right. A spelling given to `load_sounds()` with the names wins over everything. **Where the adults' corrections are kept is for order 37.**
- **`figures.py` turns figures into words first, and it's a closed list.** A figure is said only if the whole of what's written, with whatever touches it, is one of a few plain forms. Anything else is `Unsayable`, because **a wrong number is worse than a sentence that isn't said.**
  A refusal costs little: he's told, and says it again in words. He's asked to write numbers as he'd say them, and of his sentences on the judge's shelf only about 1 in 90 has a figure. Every form is in `test/interface_written.py`, with those that are refused.
  - **Said:** whole numbers, 2.5, 21st, 7:30, 7.30pm, £2.50, 50p, £5 million, 50%, 20°C, "10-15 minutes", A4, and years where something says so, as "in 1945".
  - **Refused:** sums and signs, fractions, powers, scores, slashes, dates in figures, short units such as "5 km", decades, figures in a row with only spaces between, a time with a point and no "pm", so 3.14 as well, and "a £5 note", which would be "a five pounds note".
- **Telephone numbers are said figure by figure,** grouped as written, with a short pause between the groups. It goes by the number's own shape and by the words just before it in the same sentence: ring, call, phone, dial, text, "on". One that starts with 0 is never an amount.
- **A number of three figures or more, with nothing to say what it is, is refused:** "It's 555." could be either. It's an amount if it's a round hundred, has a comma, or if something from a short list is counted: "365 days".
- **"A" is the letter** at the end of a sentence, in A4, in "seven A M", and after vitamin, letter, level, grade or "an". Everywhere else it's the word.
- **`Saying.named` says whether "Hello Robin" is in it,** by its spelling or by its sound ("Hello, Robyn!"), also where it runs over from the sentence before. It goes into `Speak`, so that nobody can wake or stop him by his own words.

### The effect, his chest, and how loud

- **Light is about a fifth of the way:** five faint resonances between 450 and 2,700 Hz, as inside a small case of brass and wood, all over within 30 ms, and a pitch a fifth steadier than the voice's own. No buzz, no vocoder, no echo. **Stronger** has over twice as much resonance, and only half of the rise and fall.
- **Livelier has no resonance at all,** and a pitch that rises and falls 30% more than the voice's own.
- **The steadier or livelier pitch is made in the model, and not put on afterwards:** done afterwards it blurs. The resonance is put on afterwards, and works with any voice.
- **His chest is a filter,** `CHEST` in `voice.py`: a second-order high-pass at 209 Hz with a Q of 0.77, as the hardware side calculated. Correct it when he has a chest. What's sent to him has 3 dB of lift at 150 Hz, at most 6 are allowed, and nothing below 100 Hz.
- **Every voice is as loud as the next,** -20 LUFS over the ten sentences.
- **A sentence longer than 3 s comes in pieces,** cut where he's quietest, so nobody waits for its end.

### One voice for all his bodies

**`HIS` in `voice.py` is the one place that names it.** It's george, livelier.

**The fixed lines are made beforehand** (`lines.py`), and kept outside this repository for their owner only. After that they need no network, no Claude, and none of the models. If the voice, the effect, the words or how a name is said change, he makes them again when he next starts. **And so he does after any change to the programs that make his voice** (`PROGRAMS`), so a line can't go on being said by an old rule. Only a new version of a library isn't noticed: raise `LIBRARIES` then. They're marked `named` as well.

**Two lines are recorded for the Pi's card,** for when his battery runs out and the Mac can't be reached (`record.py`). The words are the mind's, in `agent/prompts/unasked.toml`:

```bash
pixi run interface-record   # parked.wav and sleep.wav, into ~/.config/robin/card
```

**Run it again whenever his voice or those words change,** then make him a new card. Nothing notices that they're old. One that would wake him, or that's longer than the 20 s that the Pi gives it, is refused, and then neither is written.

**Order 40 must:** give `load_sounds()` the names in the people file. Load his voice when the program starts, which takes 3 s. Stop the sentence, as the check would, if it raises `Unsayable`. Tell `say()` what he said just before. Send the pieces at about talking speed. And write down `guessed`.

**Not known:** how it sounds through his real speaker, how it's timed with his hearing and the check at work on the same Mac, and whether a word is said right that the dictionary has wrong. `interface/voice-sentences.toml` was the whole test.

## The connection, in figures

Mapping and driving will be steered from the Mac in stage 1b. The owner wants weeks of figures from the real rooms before then, so they're kept from the first day that there's a Pi.

```bash
pixi run interface-link             # what there is so far, day by day
pixi run interface-link --measure   # measures until Ctrl-C. He does nothing else meanwhile
```

- **What's sent:** a small numbered message, 4 times a second, which the Pi sends straight back. It waits in the same queue as his voice.
- **What's kept,** a line for each hour in `~/Library/Application Support/robin/link`, for its owner only: how many were sent, lost and late (over 0.15 s, as `pixi run wifi` counts it), the middle, the 99th in a hundred and the worst, the signal, the breaks, the longest silence and the longest absence. Numbers and times, and nothing that was said or seen.
- **Lost** means that the connection broke first. Until it does, TCP sends again whatever the Wi-Fi drops, so poor Wi-Fi shows as late and not as lost.
- **An absence may only mean that he was switched off.** The Mac can't tell.
- **If this Mac was held up itself,** the report says so, because that looks like a silence.
- **The two clocks:** `Link.difference()` says how far his is ahead, and by how much that may be wrong, for whatever puts the lidar's and gyro's times beside the Mac's. It isn't kept, since both clocks start again.
- **If the program is killed,** the hour that it was in is lost.

**Order 40 must** run it in his own program: the top of `link.py` says what to call. Different from `pixi run wifi`, which somebody carries him round for, and which loads the connection as his video would.

## Finding his way

**Somebody tells him to go to a place by its name, and he goes there, or says why he can't** (order 78). It works in simulation, with the real ROS 2. Never with a real lidar, floor or home. What his mind does with it is in `agent/README.md`, "Going to a place".

| | |
|---|---|
| `legs.py` | A trip, from `go` to its end. All that his mind may ask, `Legs` in `between.py` |
| `furniture.py` | Which legs the lidar sees, and which of them belong together: a table, a bed or a chair |
| `worst.py` | What may stand in his way that his lidar can't see, going by those legs |
| `search.py` | What his mind is told while he sees no way |
| `sides.py` | Whether there's room beside him and behind for what he's about to do |
| `room.py` | What he does if there isn't |
| `navigator.py`, `interface/way/` | ROS 2, which finds the way, in processes of its own |
| `maps.py` | The maps, one for each floor, with the places and marks on it |
| `mapping.py` | How an adult makes a map |
| `reins.py` | Stop, allow and clear, straight from the adults' pages |
| `pages/plan.py` | The plan on a page, to be touched |

**What a trip is:**

1. He opens an eye, and looks to each side until what his lidar sees fits the map. ROS 2 starts meanwhile, so the first trip takes 15 s to begin, and the next ones about 1 s. ROS 2 ends 10 minutes after the last trip, for the memory: about 1 GB.
2. He goes. Every message from his wheels is answered with what ROS 2 wants of them, if it's less than 0.3 s old, no faster than he may, and not into a marked place.
3. It ends, for good. He's told to stand still before anybody hears of it, and only another `go` begins one. **He never sets off again by himself.**

**What ends it, besides being there:** each is a `Why` in `between.py`, and `test_interface_legs.py` has a test for each.

- **His name,** said near any of his bodies, before his mind has heard a word. A word to stop, by the mind's own rule. The page. The button on his back.
- **He's lost:** for 10 s nothing that he saw fitted the map. After 1.5 s of that he already stands still and looks round.
- **ROS 2 gave up, died, or says that he's there when he isn't.** It's never simply believed.
- **ROS 2 says that he's there, and he's more than 1 m off.** That's never true. When readings come late, as over poor Wi-Fi, it can't convert the goal, and takes the place where his reckoning began for it. He still stands there when he sets off, so it says "Goal succeeded". He told everybody then that something was in the way, in an empty hall. Now the goal is given again after a second, for up to 20 s, and the same if ROS 2 drops it without having looked for a way. If that doesn't help he says that he lost the connection, if readings did come late, and otherwise that a part isn't working. **He only says that something is in the way after ROS 2 has looked.**
- **It never started, or one of its programs no longer hears the others.** The bridge asks each of them every 5 s. Three times without an answer, or 40 s without starting, and all of it is started afresh, once a trip, and he goes on from where he stands. If that fails too he says that a part isn't working, not that he's lost.
- **Its programs talk through Cyclone DDS, not Fast DDS,** which is ROS 2's usual one. On a busy Mac, those on Fast DDS went deaf to some of the others, for good: in 4 tries of 4, and in none of 4 with Cyclone.
- **His body:** a stop, a flat battery, no permission, or silence for 1.5 s.

**The end of a conversation doesn't stop him.** On the Pi, `sleep` also ends his being out, so it's held back until he's there. His ears shut by themselves meanwhile.

**Where he may not go is marked by an adult.** His lidar looks 186 mm above the floor, so it can't see a step down. ROS 2 plans round the marks as if they were walls, and `legs.py` ends the trip if he'd get into one all the same. **Neither is what keeps him from falling:** that's his drop sensors, on the Pico, always.

**Furniture is taken at its worst** (order 75, `worst.py`). His lidar looks at 186 mm, and he's 450 mm tall, so it looks straight under a coffee table. Nobody has to measure or mark any.

- **The way between two thin legs counts as shut until his depth sensors have looked into it and found it open.** Thin is under 100 mm, clear on both sides, and up to 2 m from the next. The ends of a wall aren't legs, so doorways stay open.
- **Anything may shut a way:** what a depth sensor sees three times, and the safety controller, when it won't go on. After a refusal he may look once more, because it remembers people after they've gone. After a second one, not on that trip. That goes for something within 0.45 m of his bumper. If he sees farther than that, it's holding him at something beside him that has left his view, and it can't say where. Then he backs off, and it forgets it.
- **Only looking opens one:** ten pictures running from each of the two sensors, without anything in them. A thin top shows in one of four, so one open look proves nothing.
- **A table's top may stick out 200 mm past its legs** (a guess), until his depth sensors have seen that spot empty (order 89). They only look ahead, so without that rule he turned on the spot beside a table and swung a front corner in under its top. Its edge is straight, and where he stands there's no top, so it's no nearer to him anywhere else along that side. That's why he can still drive along a table. ROS 2 plans round such a top too, or it leads him so close round a table's corner that his sides refuse, over and over. If it has long found no way, or says that it's there and he's still 0.3 m off or more, it may plan right along the table, and only his sides go by it.
- **A top that no two legs hold up goes on for 200 mm from whatever he has seen of it,** in every direction, until he has seen that spot empty. That's a table on one leg. He touched one with a corner, just beside the part of its edge that he'd seen. Before he has seen any of it he knows nothing: one leg may be a lamp.
- **Where he has stood for 3 s there's no table's edge.** If a line from leg to leg runs 15 mm or more inside him, it's open. Otherwise it held him fast until he gave up.
- **Open in the middle is open to both ends.** A table's edge goes the whole way from leg to leg. So 0.3 m of it in one piece is enough. **But beside a part that he has seen, a gap that he doesn't fit through isn't one:** his depth sensors can miss a thin top in ten pictures, and take that part of it for open.
- **It goes by a place that's right to 1 or 2 cm** (`Plan.closer`): the lidar's last turn is matched with the map, ten times a second, and ROS 2 plans by it too (`fix`). Its own place for him wobbles by several cm, and only says roughly where he is.
- **It wears off.** Open lasts 10 minutes. What was shut has to be looked at again on the next trip.
- **If there's no other way, he goes and looks.** He plans round everything doubtful first. When ROS 2 has found no way, and a wait of 3 s hasn't helped, he may drive up to 0.75 m from a doubtful place. If it doesn't come open in 3 s there, he steps back 0.25 m and looks again, and only then is it shut. A chair that was in front of him may have been taken away, and his safety controller can't see that from there. Nearer than 0.41 m the upper sensor sees nothing, so there he doesn't count the time, and steps away from anything doubtful that's left from an earlier trip.
- **A leg close to a wall counts too:** beds and tables mostly stand like that. **A wall beside it never says that there's no edge:** a box that somebody left just behind a table's leg looks like one, and in one trial he turned into the edge that he'd ruled out by it. So pipes along a wall count as a table too, and he keeps 25 cm away from them unless there's no other way.
- **Two free legs in front of a wall may be a bed that reaches it.** Its head may be a board, or its legs too close to the wall for any lidar. So the ways from both to the wall are doubted, up to 2.1 m, unless a leg that stands clear of the wall ends the table first.
- **Three legs at a right angle have a fourth,** until his lidar has once seen past where it would be. The end of a wall often hides one.
- **All this goes by a lidar that's 5 mm out at random, as in the simulation.** From about 10 mm on he sees legs along bare walls that aren't there, and doubts ways that are open. The maker only says 30 mm at most, so it has to be measured on the real one before he drives: `pixi run lidar-wall`, in `body/README.md`, "How far out is his lidar?".
- **Between legs less than 0.4 m apart there's a seat.** He doesn't fit through, but the corner of his bumper does. So his sides keep out of there, and he never goes to look.
- **What the safety controller has seen past is gone.** If it was held up by something just ahead, and from the same spot sees nothing there now, then a mark from an earlier trip doesn't count any more. Only that change proves anything: it doesn't remember what it never saw.
- **If furniture was put down beside him, he turns and looks at it.** When there's no way, and something doubtful is close by but not in front of him, he turns to it by himself. Nothing doubtful is ever within reach of his tail when he does. If he has no room to turn where he stands, he creeps out of it, turning if he can.
- **ROS 2 gets it as a second picture from the lidar,** cut short at whatever is shut (`cut`, beside `scan`). It finds the way with that one, and himself with the real one.

- **When he's stuck he also tries a little way forwards** (`patient.xml`). With a chair just behind him he can neither back off nor swing his tail round.
- **It costs time to be sure that there's no way.** He looks at each doubtful place first, and gives up after 5 minutes at the latest.

**While he looks for a way, his mind knows it** (order 88, `search.py`), so that he can say so and doesn't seem frozen. It gets facts and no words: that he waits, that he goes back or on a little, or that he goes up to something to see whether he fits; for how long he has been looking; and whether something low or something taller is just in front of him, if his sensors say so.

- **ROS 2 says each time whether it found a way.** Twice running without one counts, so somebody in a doorway for a moment doesn't. A way that leads through somewhere doubtful isn't one yet: he's going to look.
- **Each thing he tries is told at once the first time, and after that at most every 30 s.** He waits and backs off by turns, about every 4 s, and nobody wants to hear that thirty times. A way counts again after 2 s of it.
- **It changes nothing of how he drives.**

**If the Wi-Fi drops on the way, he says so** (order 93): "I lost touch with my wheels". Up to about 0.95 s he only stands still, and drives on 0.25 s after it's back. After 1 s his body hangs up, closes its eyes and parks, so the trip is over, and somebody has to send him again.

**Nothing takes his sides or tail to where the lidar sees something** (`sides.py`). The safety controller only looks ahead, and in the first trials with furniture he touched a wall on two trips, 59 and 9 mm deep, swinging round or backing. Now every movement, ROS 2's or his own, is checked against the last scan: whole, half, a quarter or not at all, so that he can always stop 20 mm short.

- If there's no room for what he's asked for, for 5 s in all, he does a little of anything that there is room for, for 2 s.
- **What the safety controller has held him at twice, he doesn't ask for again** from that spot on the same trip. Once more is allowed, because it remembers people after they've gone.
- It's the only check of that on the Mac. ROS 2 has one too, which is off: on its squares of 30 mm, a bed 11 mm from his tail kept him from moving at all.
- Each thing is judged by itself, and closer than 10 mm he may only move away from it. Before, he crept nearer a little at a time.
- He remembers for 30 s what one of his own struts now hides, such as a chair's leg. Not where a table's top may be: that's guessed anew each time, and guesses from where he stood before would hem him in.
- An open door seen along its edge may go on 40 mm past the last reading of it.
- If he was stopped for pushing on something, he doesn't do the same again when he's sent again, until he's 10 cm from there or has turned.
- Whatever `worst.py` doesn't know to be open counts too, such as the edge of a table that nobody has looked at. That holds also where ROS 2 isn't told of it, because he's so near or dares to go and look.
- **It has to be quick, because his legs and his connection share one thread with it.** Point by point, in plain Python, it held them up so long on a real trip in simulation that he stopped. So `worst.py` works out where tables' tops may be once for each turn of the lidar, with arrays, and `beside` uses the same. In rooms crowded with tables and chairs, `cut` takes up to 7 ms 19 times in 20, and up to 18 ms at worst. It was 37 and 68. The answers are the same as before on more than 45,000 turns of the lidar, side by side.

**This runs on the Mac, and isn't a safety stop:** without the Mac he stands still anyway, and what the lidar can't see at 186 mm it doesn't know of either.

**He looks for himself, too.** With strange furniture close by, ROS 2 could stay 10 cm out and never notice. So when what he sees stops fitting the map, `Plan.near` tries every place within half a metre and 20 degrees, in 5 to 9 ms, and tells ROS 2 the one that fits. Tried 1,200 times in the invented home, from up to 0.5 m off it was right to within 6 cm 98 times in 100, and said that it didn't know the other times. From 1 to 3 m off it never named a place. **Each new ROS 2 is told where he is,** also when he knows it himself. He looks first where his wheels say that he has come to since he last was sure, because ROS 2's own idea may have wandered off meanwhile. That's also what he keeps at the end of every trip, even if he has got lost.

**A bed in a new place doesn't make him lost.** It can hide half of what's on the map. So where his wheels have him too, within 0.3 m, half of what he sees has to fit instead of 87%, if hardly any of it would be seen through a wall. Tried 2,880 times among moved furniture, he then knew where he was 2,860 times instead of 2,756, and was never wrong. **If somebody carries him somewhere else, he may take it for another place:** he did 6 times in 2,880, and 4 times by the old rule.

**From the page to his wheels** (`/drive`): stop, allow and clear go over a socket that only the owner's account can open, and his program takes nothing else from it. A stop waits for no record and no mind, tested with the record locked. If he doesn't answer, the page says in big letters that he has NOT been told, and to press the button on his back. Who did it is written down afterwards. "Go" is asked of his mind instead, which sends him if the request is still fresh and nobody has stopped him since.

**The map stays at home.** It's in `maps/` beside his record, for the owner's account only. Nothing here puts it, or the name of a place, in a log, an error or a `repr`, and what ROS 2 prints is thrown away. His mind is given the names, and never the plan.

### Going to something that he saw

**"Come over here" has no code of its own** (order 82). Claude is told where a voice came from, asks for a picture with his head turned that way, and another Claude points at whoever is meant. This part works out where on the floor that is. Claude never gives a speed or steers. What the mind does with it is order 83.

| In `between.py` | |
|---|---|
| `Said.direction` | Degrees from straight ahead, left positive. Front and back sound the same to his microphones |
| `Senses.still(..., turned=)` | His head goes there first, up to 120 degrees, and back to whoever speaks 4 s later. `Still` says how far it really was turned, its size, and its `number`. It's taken once his head is level too: while it nods nothing in a picture can be placed. If somebody holds it, he waits 1 s |
| `Legs.go_to(still, x, y, what, floor)` | To a pixel of that still. `floor`: that's where it meets the floor, and not a guess |
| `Legs.where()` | The places on this floor, which way each is and how far. 0 m: he's at it |

- **How far it is, is the hard part** (`spot.py`). His eye is 386 mm up, so at 3 m one degree is half a metre. The lidar says it, if it sees something that way and the floor in the picture allows that distance. By the floor alone he goes up to 2 m.
- **What isn't on his map counts first,** and of two such things the nearer. People aren't on it, and the wall that they stand beside is. At first the nearest thing counted, and in 5 trips of 40 he took a wall for them and stopped up to a metre too soon.
- **If he can't tell, he goes only as far as is surely right,** and the end of that trip says `part`. Then Claude may look again from there.
- **It's worked out as the trip begins, and not as the picture is taken,** because his lidar stands still until he's to drive. So "I can't tell where that is" may come a few seconds later. It's worked out once: if they walk on, he doesn't follow.
- **Nobody is ever the goal,** only the floor a metre short of them, on his side. If something stands there, then somewhere else round them.
- **Everything that holds for a named place holds here:** an adult's `Allow`, the marks, furniture, any stop.
- **A still counts for 2 minutes, and until the conversation ends,** the newest four. Any stop, or somebody moving him, ends them all, because he no longer knows where he stood.
- **Nothing in the left eye's pictures can be placed.** They're of another shape than the video that its lens was measured with, and nobody knows what its camera leaves out. The right eye's are taken for the same view as its video, twice as large. Look at that on the real camera.
- **His head's angle has to be right.** 1.5 degrees out, and 93 in 100 end well instead of 99 (by geometry alone, without ROS 2, in 61 places). `interface-lens right --head` checks it.

**In simulation, with the real ROS 2, 39 trips of 40 ended well** (1 Jan 2027, seeds 12 to 14). Somebody stood 1.4 to 5 m away in the invented home, and the pointing was as wrong as the real Claude's had been in its test (`decisions.md` 86). He stopped 1.0 to 1.4 m from them, and touched nobody.

- **The one that failed** ended 1.0 m from them too, but among furniture, and he said that something was in his way.
- **He usually set off within 5 s** of being sent, and once after 24, because there was little room and his first way didn't work out. What the two Claudes take comes on top.
- **Nobody moved, and nobody stood where his neck doesn't reach.** If he ends up where that leaves no place for anybody, the trial stops early, and its `of` says after how many.

```bash
pixi run interface-way map FOLDER                        # once
pixi run interface-way come FOLDER --hard ordinary --seed 12 --trips 20   # about 15 minutes
```

### How to make a map

At the Mac, with him switched on and nothing else answering him:

```bash
pixi install --manifest-path interface/way/pixi.toml    # once: ROS 2, 3.1 GB
pixi run interface-map ground                           # any name for the floor
```

1. Wait until it no longer says that the map isn't ready. Press A: he may drive.
2. Hold an arrow, and steer him slowly through every room and back to where he began. The plan grows in the window. Doors stand as they usually do, and people keep out of his way.
3. Press S.
4. On the adults' pages: Driving, then the plan. **Mark every step down and the top of every staircase first,** with half a metre to spare: touch two opposite corners. Then name the places.

**If he's put down somewhere else** while he's off, show him on the plan: touch where he stands, and then what he's looking at. Otherwise he takes it that he's where he last was, looks round for 40 s, and says that he's lost.

### Tried by name

**53 trips of 54 arrived,** on 29 Dec 2026, in the invented home of the trial below, with everything that made it difficult there. Half of the hall was marked, and he never went into it: his middle stayed 242 mm from it or more, and his bumper reaches 237. He touched nothing. Six of them were on a map that `mapping.py` had made. Half of the trips took 50 s or less, and the longest 112 s. On the one that failed, somebody walking in the hall was in his way, and he said so.

    pixi run interface-way map FOLDER      # makes the map with mapping.py's own code
    pixi run interface-way send FOLDER --surprises --times 2

**With furniture that comes, goes and moves:** **he got there 119 times of 119 where there was a way,** on 30 Dec 2026, in 200 trips from 20 sets of furniture that he had never met (seeds 201 to 220). He touched nothing. All 60 times that there was no way he said so, after 3 minutes half of the time and 5 at most. Of 21 ways too tight to count either, he took 5. No trip took him to ask under the same table twice. Half of the trips took 38 s or less, and the longest 112 s. It was the fourteenth trial: order 75 says what was wrong in the others. In the one before it, on other furniture, he touched a table's top by 5 mm. So nothing touched in 200 trips doesn't mean never.

**With tables and beds of other shapes as well** (order 89, 31 Dec 2026): tops that stick out by up to 200 mm, tables on one leg, and beds with a board at the head. On 20 sets that he had never met (seeds 421 to 440) he touched nothing in 200 trips, and **got there 114 times of 121 where there was a way (94%).** Half of those trips took 38 s or less, and the longest 224 s. All 59 times that there was no way he said so. In the trial before it he touched a table on one leg, 6 mm deep, and that's mended. The owner accepts a rare, light bump into furniture that has moved, and none into people.

    pixi run interface-way send FOLDER --furniture --odd --times 2 --seed 421

**Among people who don't watch out for him** (order 89, 31 Dec 2026): about every 35 s somebody runs past at 2.5 m/s, steps out in front of him at 1.2 m/s, or runs up to him and stops right there. In 180 trips they came 596 times, and **he touched nobody.** They never walk into him in it, so it says nothing about a child who does. Arriving isn't promised there: he got there 35 times of 40 with nothing else changed (seeds 302 to 305), and 18 of 27 with odd furniture as well (seeds 311, 312, 314 and 316). Before one mend it was 18 of 38 without the furniture, because he took the spot where somebody had stood for shut, on the whole trip. One pretend person also stood there for ever then, which was the trial's fault.

**With a connection that stalls,** and odd furniture (seeds 321 to 324): there 30 times of 30 where there was a way.

**He did touch a light table in these two, once in each,** in 220 trips: he pushed it 16 mm as he crept backwards at 50 mm/s, and 1 mm forwards at 100 mm/s. Only the stop for pushing on something ended it. That's the bump that the owner accepts.

    pixi run interface-way send FOLDER --people --times 2 --seed 302

**The last trial before the review** (order 94, 31 Dec 2026), after the code was tidied: 120 trips, in 12 homes that he had never met, all with odd furniture that comes, goes and moves. **He touched nobody, in 147 times that somebody came. He touched one low table, 4 mm deep,** which had been moved since his map was made.

| Seeds | Besides the furniture | There, where there was a way |
|---|---|---|
| 441 to 444 | people who run and step out | 19 of 27 |
| 445 to 448 | nothing | 28 of 28 |
| 449 to 452 | a connection that stalls | 19 of 21 |

Of 11 ways too tight to count, he took one. All 10 times that he gave up although there was a way, he had tried for between 4 and 5 minutes. 32 times of 33 that there was no way he said so, and once he got there after all.
    pixi run interface-way send FOLDER --furniture --odd --people --times 2 --seed 311
    pixi run interface-way send FOLDER --furniture --odd --hard stalls --times 2 --seed 321

    pixi run interface-way send FOLDER --furniture --times 2 --seed 201
    pixi run interface-reckless --rounds 25    # first, after any change to worst.py or sides.py

- **What moves:** between two trips, by seed, a table 400 mm high with its legs 1 m apart, one 450 mm high with a top of 15 mm, a bed that's open underneath and two chairs. Each may stay, go, or stand anywhere in the home, in the hall and in front of doors too.
- **Whether there is a way** is worked out from the invented home itself: there is one if something 600 mm wide gets through, and none if 472 mm doesn't. In between, either answer is right.

**Learnt: the trial can outrun ROS 2.** At five times real speed on a busy Mac he took four minutes for a few metres, and gave up once. At twice real speed the same trips took 45 s. So use `--times 2`, or nothing that it says about time counts.

**What it can't do yet:** go to his charger by himself. Climb stairs, ever.

## Finding his way: the trial (order 65)

Can ROS 2 map a home and drive him in it, on the owner's Mac, with this lidar and this body? **Yes, in simulation.** He has never done it with a real lidar, floor or home. What it became is above, "Finding his way".

**Three jobs, and only the first is done once:**

1. **Mapping.** Somebody walks him round, and `slam_toolbox` draws a plan of the walls and furniture.
2. **Knowing where he is on it.** His wheels and gyro say how he moved, which drifts, and what his lidar sees is matched to the plan, which corrects that. Nav2's `amcl` does it, 10 cm or 6 degrees at a time, and `OnTheMap` in `way.py` fills in between.
3. **Going somewhere.** Nav2 chooses a way on the plan, and steers along it round whatever the lidar sees now that isn't on the plan. It only asks: the safety controller still decides whether the wheels turn.

**What's there:**

- **`way.py`** does the sums and needs no ROS 2: where his wheels and gyro say that he is, each turn of the lidar as if it was all taken at once, where he is on the map at any moment, and whether he's lost.
- **`interface/way/`** is ROS 2 in an environment of its own, 3.1 GB, with its own Python. `bridge.py` passes things between the two over a local socket. `mapping.yaml` and `finding.yaml` are its settings, and `patient.xml` says what he does when he can't get on. To install it: `pixi install --manifest-path interface/way/pixi.toml`. `pixi run check` doesn't need it.
- **`test/interface_home.py`** is an invented home, 9 m by 7, with a hall and four rooms, and `test/interface_way_trial.py` tries him in it:

```bash
pixi run interface-way map FOLDER                         # walks him round once. A minute
pixi run interface-way drive FOLDER --surprises --seed 2  # ten trips, on the map in FOLDER
pixi run interface-way lose FOLDER                        # can he tell that he's lost?
```

**What it was tried with, unless it says otherwise,** which is what the order asked for: wheels that turn 5% too far on rugs, one of them 3% more than the other; a gyro that drifts 1 degree a minute and is 1% wrong on turns; 30 ms each way to the Mac, and gaps of up to 0.3 s; 780 mm doors. On the trips, two chairs had been moved since the map was made, and somebody walked up and down the hall.

**Measured on 29 Dec 2026,** with ROS 2 at 3 or 4 times real time:

| | |
|---|---|
| **Trips where he got there,** to within 0.3 m | **108 of 108,** at least 18 to each of five places. Each began where the last one ended. He ended 170 mm off at worst |
| What any part of him touched on those trips | Nothing |
| Time for a trip | 47 s for half, and up to 156 s with somebody in the way |
| Marks on the map, off anything real | 10 mm in the middle, 30 mm for 95 in 100, 50 mm at worst. With nothing against him, no better |
| His own reckoning at the end of the walk round | 340 mm and 5 degrees out. The map had put it right |
| Twice as hard: 10% and 6% slip, 3 degrees a minute, 2%, 60 ms, gaps of 0.6 s | 7 trips of 7, and the map as good |
| Doors | 700 mm: 6 of 6. 650: 7 of 7. **600: 13 of 13. 560: 2 of 7.** At 530 he can't be driven through by hand either |
| Delay to the Mac, each way | 60 ms: 6 of 6. **90 ms: 9 of 11, and slowly.** From 110 ms he hardly moves, and at 140 he doesn't set off |
| Navigation's share of the Mac, at real speed | 0.6 GB, 0.9 at most, and 0.4 of a core. Making the map: 51 MB |
| His hearing beside it | The words 0.38 s after a sentence for half, and 0.49 s for 19 in 20. Alone: 0.38 and 0.42 |
| His voice beside it | The first sound after 0.22 s for half, and 0.36 s at worst. Alone: 0.23 and 0.29 |

The map is laid over the home as well as it goes before it's measured, because where it has its zero says nothing about how good it is.

**The delay isn't navigation's limit but his own.** Each request to his wheels lasts 0.28 s, so that he stops when the Mac goes quiet. **So the 0.3 s of delay in the order can't work, and shouldn't.** Gaps that long do: he pauses, and goes on.

**What went wrong most, and what was done:**

- **He stood still for good after somebody had stood close to him.** The safety controller remembers them, and won't go there until he has backed off and seen that they've gone (`decisions.md` 22). So `patient.xml` waits 3 s, then backs off 30 cm, by turns. Now it's 18 times at most, and it also tries forwards.
- **He thought that he was somewhere else, and nothing in ROS 2 said so.** Told wrongly where he was by 14 degrees, he settled on a place inside a wall. Now `Plan.knows` compares what he sees with the map. In 90 tries with a wrong idea of it: where 88% or more of it fitted he was at most 110 mm out, and from 190 mm out it was 85% or less.
- **After 20 s of standing still he isn't out any more,** so his lidar stops and he loses his place. While he waits he looks a little to each side every 8 s.
- **One of ROS 2's programs answered too late when the Mac was busy, and it doesn't try again by itself.** The trial asks it to.
- **Just started, beside a way between two thin legs, he may not get going.** He hasn't looked there yet, so he takes it for a table's top. If he can't turn without his tail crossing that line, he can't turn to look either. He goes to and fro and gives up after 5 minutes at the latest. Seen from one starting place in the invented home, beside the bed, and there each time that he was sent off. How often it would happen in a real home, nobody has measured. Once he has looked, it's open for 10 minutes.
- **Somebody right behind him in a dead end, who waits for him to move, keeps him there.** He won't touch them, there's no room to turn, and after a minute or two he gives up. His mind hears of it, so that he can say so.
- **One stop is unexplained** (1 Jan 2027). Over pretend poor Wi-Fi, one trip of 245 ended with STOPPED in an empty hall, about 4 s after he was sent, while he still looked round. He stood still until an adult cleared it, as he should. The safety controller's reason wasn't printed, and it didn't come again. Four simulations shared the Mac, so a sensor's reading may have come late, but nobody has shown that. Since then `whole-him` prints the reason each time.

**What the trial can't say:**

- Its lidar sees every chair leg. Thin, dark, shiny and glass things are for a real one.
- The doors were bare openings, and the floor was flat, without thresholds. A real door that stands open takes some of its frame's width.
- Somebody told him roughly where he was at the start, to about 10 cm and 6 degrees. Starting from his charger would do the same.
- One home, invented, on one floor, and one walk round it.

## Hearing and voice: the trial

**Tried on 25 Dec 2026,** on the owner's Mac (M4, 16 GB) while it was busy with other work, so the times are at the slow end. Ten sentences, four of the
Mac's own adult voices, clean sound. It says nothing about children, distance or noise.

| Speech to text | Per sentence, typically | Unusual names right, of 8 |
|---|---|---|
| **Parakeet 0.6B v2, on the processor** (`sherpa-onnx`) | 0.08 to 0.3 s | 0. Every other word was right |
| The same, given the names, strongly | not timed | 4 |
| Parakeet on the graphics chip (`parakeet-mlx`) | 0.2 s | 0 |
| Whisper large v3 turbo, given the names | 0.9 s | 7, but two ordinary words wrong |

- **Chosen: Parakeet with `sherpa-onnx`.** It's fast enough to run at every pause, runs on this project's Python 3.14, and leaves the
  graphics chip free. The same library can compare voices and make them.
- **Rejected: Whisper** as the main one, for its time. **Rejected: Apple's `SpeechTranscriber`,** which takes no list of names, by its makers' own account, and can only be
  reached from Swift.

**His voice was tried too:** Kokoro through `sherpa-onnx` took 0.9 s for a 1.1 s sentence on the busy Mac, and **silently left out any word that wasn't in its dictionary.** "Shall I ask Xanthe?" became "Shall I ask?", and "grown-ups" became "grown".
Order 39 cured both: "His voice", above.
