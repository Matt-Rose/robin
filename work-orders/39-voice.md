# 39 — His voice

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 14
Gate: owner chooses by ear

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Text goes in, and his voice comes out as 48 kHz sound for `Voice` in `src/robin/body/wire.py`, soon, in a British voice, with every name said right.

## Settled

- `agent/README.md`, "Hearing and voice". It must run on the Mac, be British, start within about 0.2 s, and take a spelling of the sounds.
- **A word that it can't say is found before anything is spoken, never dropped.** Kokoro leaves such words out silently.
- **To qualify:** 19 sentences in 20 start within 0.3 s on a Mac that isn't busy, and speech to text hears back every word of 50 sentences, names and hyphenated words included. **Of those that qualify, the owner chooses by ear.**
- Fixed lines are made beforehand, so that they need neither this program's voice nor a network.
- Only voices whose licence allows this use, with the licence noted.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which candidates. Recommended: Kokoro on the graphics chip, in an environment of its own if its libraries need an older Python; Piper's British voices; the Mac's own voices, called directly.
- What to do with an unknown word. Recommended: guess its sounds, and list it for the adults to correct.

## Escalate if

- Nothing qualifies.

## Done when

- `pixi run agent-voices` plays the same ten sentences in each voice that qualifies, for the owner.
- A table of the candidates is in `agent/README.md`: start, speed, words lost, licence.
- A test shows that a sentence with an unknown word is never sent with the word missing.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Use a voice made from a real person without their say, or one that needs a service.

## Notes

**From the planner, 26 Dec 2026:** a fixed line may have his wake phrase in it, and a private one does. So **fixed lines are marked `named` too,** by looking for the phrase in the words, as for Claude's own sentences. Otherwise
he could wake himself. A test for each.

**From order 14:** through `sherpa-onnx` on the processor of a very busy Mac, Kokoro took 0.9 s for a 1.1 s sentence. A line in its dictionary fixed a name.

**From the owner, 27 Dec 2026: what to aim for.** A slightly fussy British man with a clipped accent, and a little robotic: a clear, warm "I'm a robot", as in a film, and not a flat screen reader. The owner was still thinking aloud, so it guides the
candidates, and the choice is still made by ear. What the planner adds:

- **Candidates:** Kokoro's British men first, then any others that qualify. Try the more expressive open voices too (Chatterbox, Qwen3-TTS), if they can be British, start in time and take a spelling of the sounds. If one can't, say which it failed and leave it.
- **The robotic part is an effect put on afterwards,** so that it works with any voice. Offer the likeliest voices plain, with a light effect and with a stronger one. **What goes for a plain voice goes for these:** speech to text hears back every word, and it starts in time with the effect counted.
- **It mustn't imitate** a known character or actor, nor be cloned from a real person.
- **One voice for all his bodies and for the fixed lines,** named once, in the settings. Changing it makes the fixed lines again.
- **Among the ten sentences that the owner hears,** have a joke, a long explanation, names, and something kind said to somebody upset. The voice has to suit all of them.

**From the hardware side, 27 Dec 2026, asked by the owner.** Its whole message is in `git show 9a53267:work-orders/MESSAGES.md`, and the speaker's figures are in `HARDWARE.md`, "Sound and cameras". **Where this differs from the note above, this wins:**

- **What to look for:** a light tenor, about 135 to 155 Hz on average, with plenty of rise and fall. Late thirties. Modern, clear southern British, crisp, with a smile in it, about 150 words a minute. **Careful, not fussy:** a fussy British robot in gold is a famous film character already.
- **Two women's voices as well,** by the same rules. The owner has agreed. If one of them is the kindest and clearest, she should win.
- **How robotic: about a fifth of the way,** always the same amount. A short, faint resonance, as from inside a small brass and wooden case, and a slightly steadier pitch than a person's. Between about 300 and 3,000 Hz. No buzz, no vocoder, no echo that's noticed, no blurred consonant.
  So the light effect is this one. Still offer a stronger one beside it, for the owner to compare.
- **Every candidate is played twice: plain, and through a filter that stands for his chest,** a second-order high-pass at 209 Hz with a Q of 0.77. **To qualify, a voice passes the speech-to-text test through that filter too,** with its effect on. He may have up to 6 dB of lift around 150 Hz, and nothing below 100 Hz.
  All of this is calculated, so the filter is a setting, to be corrected when he has a chest.
- **If only one of the ten sentences can be right,** it's the kind one to somebody upset.

**The owner can't listen on the Mac that makes them.** So the candidates are also written as files that any phone plays, plain and through the filter, all at the same loudness, with an `index` that says which is which. They go in a
folder outside this repository, and the planner gets them to the owner. The sentences use invented names only.

**From the executor, 27 Dec 2026: what was done differently, and why.**

- **"Speech to text hears back every word" is judged by two listeners.** Parakeet by itself misses 3 or 4 sentences of 50 from the best voices, mostly by spelling a name otherwise. A word that it misses counts as heard only if a second listener, which writes down sounds and knows no words, hears each of its sounds. `agent/README.md`,
  "Was it the voice, or the listener?", has the figures for Parakeet alone, and for a voice of the Mac's that's surely clear.
- **The steadier pitch is made inside the model,** and only the resonance is put on afterwards. Done afterwards it blurs.
- **Kokoro runs in a program of our own,** since its makers' needs PyTorch. Three of the four voices on offer are blends, so that they're nobody's.
- **Chatterbox and Qwen3-TTS weren't run.** Their makers' pages show no way to give a spelling of the sounds, which rules them out.
- **`mlx` is a new dependency,** and pixi has to be told that the Mac's system is at least 14.5 for it.

**From the planner, 27 Dec 2026, after the code review: how he reads figures is done again.** The review found 12 faults and the planner 2 more, nearly all of them figures read wrongly: "5 - 3 = 2" was "five to three", 5² was "fifty two", "£5m" was "five pounds M". **He helps children with sums, so a wrong number said with
confidence is worse than a sentence that isn't said.** The planner also asked that a changed rule makes the fixed lines again. What was done:

- **`figures.py` is new and replaces the old rules, instead of mending them.** The old ones ran one after another, each over what the last had made. Now each figure is read once. What could be two things is refused.
- **The table came first:** 326 ways of writing figures, with the words for them, in `test/agent_written.py`. The old rules got 204 of them wrong, and refused 39 of those. Some of the 204 were only stiff, like "zero point five".
  Another 440 or so were then read through. They showed more faults, in the new rules too, and 55 rows were added.
- **The table found one that nobody had reported:** "the 20th" was said "twentiethth", and so were the 30th to the 90th.
- **`named` goes by sound as well as by spelling,** in Claude's sentences, in fixed lines and across two sentences.
- **A fixed line's file is named after the programs that made it too,** so any change to them makes it again.
- **None of the 60 trial sentences changed its sounds,** nor any other sentence in `agent/`. So the voices on offer weren't tried again, and the owner's files weren't touched.

**From the owner, through the planner, 27 Dec 2026: he's George, with no resonance and a livelier pitch, for now.** They listened to all four, found them all a little flat, and thought that less effect helped, so first it was George plain. Then the planner played them George with a pitch that rises and falls 30% more, and they
liked that better. So there's a new effect, `LIVELY`, and `HIS` is george with it. The other voices and effects stay available. The choice may still change, and it's one line. He was tried again as he is now, and all is well but for one private name in one sentence of 84: `agent/README.md`, "The candidates".

**From the planner, 27 Dec 2026, after a second code review: a closed list of figures, and not more rules.** The review found 15 more wrong readings in the 1,036 lines of `figures.py`, such as "100 200 300" as a hundred million. The planner counted what he really writes: about 1 sentence in 90 has a figure, nearly
all of them telephone numbers, and none has a sum, a sign, a fraction, money or a date. **So `figures.py` was to get much smaller, not better.** This replaces what the first review's note above says about how figures are read. What was done:

- **It's 249 lines.** A figure is said only if the whole of it, with what touches it, is one of a few plain forms. Everything else is refused.
- **Telephone numbers follow one general rule,** by their own shape and the words just before them. No number is listed anywhere.
- **The table in `test/agent_written.py` is now two lists,** what's said and what must be refused. Nearly three quarters of the old one moved to the second.
- **Stricter than the planner asked, since the shelf showed telephone numbers with no "ring" or "call" before them:** a number of three figures or more is refused if nothing says what it is, so "It's 555." is too. So are 7.30 and 3.14, which look the same.
- **A name of two words no longer cuts a sentence** into pieces that are read apart.
- **None of the 60 trial sentences changed its sounds.** What a refusal costs is for order 40: see its Notes.

## Outcome

He has a voice, and the owner has something to choose from. `voice.py`, `sounds.py`, `lines.py`, `kokoro.py` and `voice_models.py` make it, `pixi run agent-voices` plays the ten sentences, and `--files` has written 120 files and `index.json` to `~/Library/Application Support/robin/voices`, about 11 minutes.
**Four voices are on offer: arthur (plain, light and stronger), george, clara and edith (light). Each starts within 0.2 s, 19 times in 20, and had all 50 sentences heard back, plain and through the filter for his chest with its effect on.** The table, those that failed, and what isn't known are in `agent/README.md`, "His voice".
**The owner has listened, and chose George with a livelier pitch and no resonance, for now.** `HIS` in `voice.py` names him, and he passed as he is: 50 of 50 sentences, plain and through the filter. Figures are said by a closed list of plain forms, `figures.py`, and anything else is refused.

## Verdict

**Accepted, 27 Dec 2026.** He has a voice, and the owner chose it by ear: George, livelier than by himself, with no resonance. "For now": all the voices on offer sounded a little flat to them, so it's to be looked at again when better open ones appear.

- **"Heard back by speech to text" is judged by two listeners,** and I accept that. His own ears alone miss 2 or 3 sentences of 50 from the best voices, mostly by spelling a name otherwise.
- **Two code reviews found 27 wrong readings of figures,** and I found 2 more. Mending them made the rules longer and still wrong. Then I counted: of about 20,600 sentences that he really wrote, 238 had a figure, nearly all of them telephone numbers, and none a sum. So figures are now a closed list, and everything else is refused.
- **Checked by me:** `figures.py`, `voice.py`, `lines.py` and the loaders, read; 46 forms tried on the final program, with every telephone number right or refused; the owner's samples, made again from the same code; the pass on record, which still holds; the downloads, which are pinned and whose files can't run anything.
- **Accepted:** a bare number of three figures or more is refused, because it may be a telephone number. That's about 1 sentence in 1,000, mostly the answer to a sum, and it costs a second try once order 40 is there. One private name is lost in one sentence without the filter, and is heard with it.
- **Not checked:** his real speaker, how long he takes beside his hearing and the check, and the last version of `figures.py` by a code review.
