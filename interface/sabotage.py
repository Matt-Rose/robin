"""Break each of the interface's rules on purpose, and check that a unit test notices.

    pixi run interface-sabotage            # all of them
    pixi run interface-sabotage voice      # those with "voice" in the name or the path

A test that can't fail proves nothing. Add a line here with every new rule, or in
agent/sabotage.py if it's one of the mind's. How it's done: test/sabotaging.py.
"""

from sabotaging import Rule, main

SAY = "interface/say.py"
TERMINAL = "interface/terminal.py"
PUSHOVER = "interface/pushover.py"
TELL = "interface/tell.py"
HEARING = "interface/hearing.py"
EARS = "interface/hearing_models.py"
FETCH = "interface/fetch.py"
HEAR = "interface/trials/hear.py"
SOUNDS = "interface/sounds.py"
VOICE = "interface/voice.py"
LINES = "interface/lines.py"
FIGURES = "interface/figures.py"
KOKORO = "interface/kokoro.py"
SPEAKS = "interface/voice_models.py"
VOICES = "interface/trials/voices.py"
PHONES = "interface/trials/phones.py"
ACCOUNTS = "interface/pages/accounts.py"
KEYS = "interface/pages/passkeys.py"
PAGES = "interface/pages/app.py"
STARTING = "interface/pages/starting.py"
FACES = "interface/faces.py"
SEES = "interface/faces_models.py"
ENROL = "interface/enrol.py"
FACE_TRIAL = "interface/trials/faces.py"
PHOTOS = "interface/trials/from_photos.py"
LENS = "interface/lens.py"
WHERE = "interface/where.py"
CHART = "interface/chart.py"
MEASURE = "interface/measure_lens.py"
RECORD = "interface/record.py"
LINK = "interface/link.py"
WAY = "interface/way.py"
COACH = "interface/coaching.py"

# What is broken, the file from src/robin, the original text, and its replacement.
SABOTAGE: list[Rule] = [
    # only what the check has signed is said
    ("says anything", SAY, "or not self._signed(sentence)", ""),
    (
        "a look can be any words",
        SAY,
        "self._looks[name]",
        "self._looks.get(name, name)",
    ),
    ("whoever types is an adult", TERMINAL, "    if adult:\n", "    if True:\n"),
    # telling the adults: what raises a flag, and what a phone hears
    (
        "one that failed is forgotten",
        PUSHOVER,
        "        post.unsent(m.number",
        "        post.sent(m.number, clock())\n        post.unsent(m.number",
    ),
    (
        "it's sent again and again",
        PUSHOVER,
        "            post.sent(m.number, clock())\n",
        "",
    ),
    (
        "it's tried without a pause",
        PUSHOVER,
        "REFUSED if how is Sent.REFUSED else wait",
        "0.0",
    ),
    (
        "a no is asked again like the rest",
        PUSHOVER,
        "REFUSED if how is Sent.REFUSED else wait",
        "wait",
    ),
    ("a restart waits as long as before", PUSHOVER, "    post.hurry()  #", "    #"),
    (
        "he stops with one still to send",
        PUSHOVER,
        "                while post.busy(clock()):\n",
        "                while False:\n",
    ),
    (
        "he never stops if it can't be sent",
        PUSHOVER,
        "asyncio.timeout(LAST)",
        "asyncio.timeout(None)",
    ),
    (
        "a fault stops the messages",
        PUSHOVER,
        "                await asyncio.sleep(FIRST)\n",
        "                raise\n",
    ),
    (
        "anything is a yes from pushover",
        PUSHOVER,
        ' and json.loads(answer.text)["status"] == 1',
        "",
    ),
    ("it doesn't insist", PUSHOVER, "if m.priority == INSISTS:", "if False:"),
    (
        "pushover's log is left on",
        PUSHOVER,
        "            logging.getLogger(name).setLevel(logging.CRITICAL + 1)\n",
        "            pass\n",
    ),
    (
        "a test doesn't say so",
        TELL,
        "This is only a test from Robin.",
        "Hello from Robin.",
    ),
    ("a test rings", TELL, "SILENT = -2", "SILENT = 0"),
    (
        "a test goes in his record",
        TELL,
        "thrown_away if a.test else his",
        "his or thrown_away",
    ),
    # hearing: when they've finished
    (
        "never waits for the rest",
        HEARING,
        ">= ENDS else UNFINISHED",
        ">= ENDS else LOOK",
    ),
    (
        "always waits",
        HEARING,
        "return LOOK if self._models.whole",
        "return UNFINISHED if self._models.whole",
    ),
    (
        "asks again and again",
        HEARING,
        "if self._wait is None and quiet >= LOOK",
        "if quiet >= LOOK",
    ),
    (
        "doesn't look afresh",
        HEARING,
        "self._ended, self._wait = now, None",
        "self._ended = now",
    ),
    (
        "half a sentence stays",
        HEARING,
        "            bool(before),\n",
        "            False,\n",
    ),
    (
        "never joins them up",
        HEARING,
        "self._talking, self._given = False, heard",
        "self._drop()",
    ),
    (
        "joins everything up",
        HEARING,
        "elif self._given and self._too_late",
        "elif 0 and ",
    ),
    ("gives it twice", HEARING, " and heard != before else None", " else None"),
    ("never stops listening", HEARING, "if now - self._began >= LONGEST:", "if False:"),
    ("long ones wait too", HEARING, "            return LOOK\n", "            pass\n"),
    (
        "long ones are joined up",
        HEARING,
        "if self._ended - self._began >= LONG or not",
        "if not",
    ),
    (
        "says when he gave it",
        HEARING,
        "self._ended, self._wait = now, None",
        "self._ended, self._wait = now + LOOK, None",
    ),
    # hearing: what isn't somebody speaking
    ("a click is a word", HEARING, "LEAST = 4", "LEAST = 1"),
    ("a word is a click", HEARING, "(LEAST if over else STRETCH)", "STRETCH"),
    (
        "music is words",
        HEARING,
        "for x in self._run) >= CLEAR",
        "for x in self._run) > 0",
    ),
    (
        "music hides what's said over it",
        HEARING,
        "deque(maxlen=STRETCH)",
        "deque()",
    ),
    ("nearly sure is sure", HEARING, "in starts) < SURE", "in starts) < 0"),
    ("music keeps a sentence open", HEARING, "if sounds and clear:", "if sounds:"),
    ("all the music goes with it", HEARING, "UNCLEAR = 1.0", "UNCLEAR = 60.0"),
    ("a mumbled beginning is lost", HEARING, "UNCLEAR = 1.0", "UNCLEAR = 0.0"),
    (
        "nothing is a sentence",
        HEARING,
        'return whole if re.search(r"\\w", heard) and',
        "return whole if",
    ),
    ("a gap is no time at all", HEARING, "elif missing > GAP:", "elif False:"),
    (
        "a gap comes after its quiet",
        HEARING,
        'Sound(b"", self._next)',
        'Sound(b"", piece.taken - size / RATE)',
    ),
    ("a new start is a gap", HEARING, "if missing < -GAP:", "if False:"),
    # hearing: what's kept, and what goes with it
    ("Speech remembers", HEARING, "        self._models.forget()\n", ""),
    ("the first letter is lost", HEARING, "BEFORE = 0.3", "BEFORE = 0.0"),
    (
        "the next first letter is lost",
        HEARING,
        "(x for x in self._steps if x.ends > self._ended)",
        "()",
    ),
    (
        "remembers from before he slept",
        HEARING,
        "self._steps: deque[Step] = deque()",
        'self._steps = getattr(self, "_steps", deque[Step]())',
    ),
    ("his own voice isn't marked", HEARING, "any(x.while_speaking for", "any(0 for"),
    ("the last direction", HEARING, "median(directions) if", "directions[-1] if"),
    (
        "a direction from nobody",
        HEARING,
        "if x.sure >= STILL and x.begins >= began and",
        "if x.begins >= began and",
    ),
    ("names stay wrong", HEARING, "self._names.right(heard)", "heard"),
    ("names inside words", HEARING, r"(?<!\w)(?:", "(?:"),
    ("names before words", HEARING, r")(?!\w)", ")"),
    (
        "writes sound down",
        EARS,
        "        stream.accept_waveform",
        '        sound.tofile("/tmp/x")\n        stream.accept_waveform',
    ),
    ("pairs in any order", EARS, "first = min(order)", "first = max(order)"),
    # the models' files
    ("any file will do", FETCH, "if _sum(part) != file.sha256:", "if False:"),
    (
        "a broken one is kept",
        FETCH,
        "path.exists() and _sum(path) == file.sha256",
        "path.exists()",
    ),
    (
        "half a file is left",
        FETCH,
        "            part.unlink(missing_ok=True)\n",
        "            pass\n",
    ),
    # the judge of his hearing
    ("shows words", HEAR, "if (a.show or a.ask) and", "if True and"),
    (
        "the unruled are right",
        HEAR,
        "sum(x is True for x in ruled)",
        "sum(x is not False for x in ruled)",
    ),
    (
        "adults make up for children",
        HEAR,
        "good &= kept >= KEPT * len(these)",
        "good = kept >= KEPT * len(these)",
    ),
    ("cutting in is fine", HEAR, "good &= cuts <= CUTS * len(judged)", ""),
    ("no pause noted, no cut", HEAR, "judged = paused or heard", "judged = paused"),
    (
        "what's untried is a pass",
        HEAR,
        "return out, good and not untried",
        "return out, good",
    ),
    (
        "hides that it's only some",
        HEAR,
        'sentences"] if some else []',
        'sentences"] if 0 else []',
    ),
    ("slow is fine", HEAR, "good &= slow <= SLOW", ""),
    ("words from nothing are fine", HEAR, "good &= not words", ""),
    ("a few will do", HEAR, "len(these) < ENOUGH and", "not these and"),
    ("a minute of nothing will do", HEAR, "if seconds < NOTHING:", "if not seconds:"),
    (
        "recordings in the repository",
        HEAR,
        "if folder.resolve().is_relative_to(ROOT):",
        "if False:",
    ),
    (
        "recordings left out quietly",
        HEAR,
        'if f"{kind}/{path.name}" not in listed:',
        "if False:",
    ),
    ("the models take no time", HEAR, "now + after - started", "now"),
    (
        "nobody notices half answers",
        HEAR,
        "        len(whole) > 1,\n",
        "        False,\n",
    ),
    ("hides that it's made up", HEAR, "    if made_up:\n", "    if False:\n"),
    # his voice: no word is lost
    (
        "leaves out a word that can't be said",
        SOUNDS,
        "raise Unsayable(word) from None",
        'return ""',
    ),
    ("leaves out a symbol", SOUNDS, "raise Unsayable(part)", 'return ""'),
    ("a guess is kept quiet", SOUNDS, "guessed.append(word)", "pass"),
    (
        "half of grown-ups is lost",
        SOUNDS,
        'return "".join([said[0], *map(_softer, said[1:])])',
        "return said[0]",
    ),
    (
        "a name isn't as an adult spelt it",
        SOUNDS,
        "if name := self._name(plain):",
        "if name := None:",
    ),
    ("a name with a sound left out", SOUNDS, "or not set(sounds) <= SOUNDS", ""),
    (
        "silence for a sentence",
        SOUNDS,
        "raise Unsayable(words)",
        "pass",
    ),
    (
        "the end of a long text is lost",
        SPEAKS,
        "return [*out, sounds]",
        "return out or [sounds]",
    ),
    (
        "a name with an accent of its own is missed",
        SOUNDS,
        'return unicodedata.normalize("NFKC", word).lower()',
        "return word.lower()",
    ),
    ("hmm is hem", SOUNDS, '"hmm": "hmmm"', '"hmm": "hˈəm"'),
    ("a long hmm is guessed at", SOUNDS, "if _HUM.fullmatch(word)", "if False"),
    ("twenty is twenny", SOUNDS, '"twenty": "twˈɛnʔti"', '"twenty": "twˈɛnti"'),
    ("the gap in twenty is a lost sound", PHONES, "[ˈˌʔ]", "[ˈˌ]"),
    ("psst has no sound", SOUNDS, "& (VOWELS | CONSONANTS)", "& VOWELS"),
    ("the letter a is said as the word", SOUNDS, 'if word == "a":', 'if plain == "a":'),
    # he never says a wrong number
    (
        "a name cuts the sentence in two",
        SOUNDS,
        "words = in_words(words)",
        "words = ''.join(map(in_words, re.split('(Aunt Jo)', words)))",
    ),
    (
        "a telephone number is an amount",
        FIGURES,
        "self._telephone(at, before) or self._said(",
        "self._said(",
    ),
    (
        "ring doesn't make a telephone number",
        FIGURES,
        "called = before in _CALL or also",
        "called = also",
    ),
    (
        "a second telephone number is an amount",
        FIGURES,
        "before in _CALL or also or",
        "before in _CALL or",
    ),
    (
        "a number that starts with nought is refused",
        FIGURES,
        ' or text[0] == "0"\n',
        "\n",
    ),
    (
        "ring them on 555 is refused",
        FIGURES,
        "called = self._bare[back].lower() in _CALL and at - back < 6",
        "called = False",
    ),
    (
        "any word before on makes a telephone number",
        FIGURES,
        "self._bare[back].lower() in _CALL and at - back < 6",
        "at - back < 6",
    ),
    (
        "two groups are said as one",
        FIGURES,
        '",".join(self._bare[at : last + 1])',
        '"".join(self._bare[at : last + 1])',
    ),
    (
        "only the first group is a telephone number",
        FIGURES,
        "            last += 1\n",
        "            break\n",
    ),
    (
        "on 200 days is a telephone number",
        FIGURES,
        "        if not called and last == at:",
        "        if False:",
    ),
    (
        "555 people may be rung",
        FIGURES,
        'if self._word(last, 1).lower() not in _FREE | {""}:',
        "if False:",
    ),
    ("ring 30 is a quantity", FIGURES, "(before in _CALL and n > 9)", "False"),
    (
        "a long number is always a quantity",
        FIGURES,
        "return (_amount(text), 0) if sure or next_word in _COUNTED else None",
        "return _amount(text), 0",
    ),
    (
        "on 200 is a quantity",
        FIGURES,
        '(n % 100 == 0 and before != "on")',
        "n % 100 == 0",
    ),
    (
        "100 200 is two numbers",
        FIGURES,
        'if said is None or re.search(r"\\d", self._word(at + said[1], 1)):',
        "if said is None:",
    ),
    (
        "5 - 3 is five, three",
        FIGURES,
        'if re.search(r"\\d", beyond) or word in',
        "if word in",
    ),
    ("5 x is five times", FIGURES, 'word in ("x", "min", "L") or unit', "unit"),
    (
        "5 km is five letters",
        FIGURES,
        'word in ("x", "min", "L") or unit',
        'word in ("x", "min", "L")',
    ),
    (
        "any two numbers are a range",
        FIGURES,
        "int(m[1]) < int(m[2]) and next_word in _COUNTED",
        "int(m[1]) < int(m[2])",
    ),
    (
        "a range goes down",
        FIGURES,
        "int(m[1]) < int(m[2]) and next_word in _COUNTED",
        "next_word in _COUNTED",
    ),
    (
        "11st is eleventh",
        FIGURES,
        "if nth(n)[-2:] == m[2] and not dated",
        "if not dated",
    ),
    (
        "3rd May is said without its words",
        FIGURES,
        "if nth(n)[-2:] == m[2] and not dated",
        "if nth(n)[-2:] == m[2]",
    ),
    ("3 May is three may", FIGURES, "if dated or (before", "if (before"),
    (
        "a five pounds note",
        FIGURES,
        'if before == "a" and re.search("[£°]", text):',
        "if False:",
    ),
    (
        "pounds and pence change places",
        FIGURES,
        'said + f" {number(pence)}" * bool(pence)',
        "said",
    ),
    (
        "£5 million is five pounds million",
        FIGURES,
        'if next_word in ("million", "billion"):',
        "if False:",
    ),
    (
        "£0.50 is nought pounds fifty",
        FIGURES,
        'if pounds == "0" and pence:',
        "if False:",
    ),
    ("one degrees", FIGURES, "(m[1] != '1')}\")", 'True}")'),
    ("there are 13 o'clocks", FIGURES, "(13 if half or not minute else 24)", "24"),
    ("eight o'clock is only eight", FIGURES, '" o\'clock" * (not minute)', '""'),
    (
        "8:05 is eight five",
        FIGURES,
        'f"{number(a)} oh {_ONES[b]}" if b < 10',
        'f"{number(a)} {_ONES[b]}" if b < 10',
    ),
    (
        "7.30 is a decimal",
        FIGURES,
        "return None if n >= 1 and _CLOCK.fullmatch(text) else (_amount(text), 0)",
        "return _amount(text), 0",
    ),
    ("in 1945 is a number", FIGURES, "and before in _IN | _MONTHS:", "and False:"),
    (
        "in 1969 people is a year",
        FIGURES,
        "return (_year(int(n)), 0) if year else None",
        "return _year(int(n)), 0",
    ),
    ("any four figures are a year", FIGURES, "and before in _IN | _MONTHS:", ":"),
    (
        "the figures after a point are one number",
        FIGURES,
        '" ".join("nought" if x == "0" else _ONES[int(x)] for x in rest)',
        "number(int(rest or 0))",
    ),
    (
        "twentieth is said twentyth",
        FIGURES,
        'last = f"{last[:-1]}ieth" if last[-1] == "y" else',
        "last =",
    ),
    (
        "5 squared is fifty two",
        FIGURES,
        "            raise Unsayable(x)",
        "            pass",
    ),
    (
        "Henry VIII is letters",
        FIGURES,
        'if re.fullmatch("[IVX]{2,}", text):',
        "if False:",
    ),
    (
        "grade A is the word",
        FIGURES,
        'return "A" if last or kind or',
        'return "A" if last or',
    ),
    (
        "the letter A at the end is the word",
        FIGURES,
        'return "A" if last or kind or',
        'return "A" if kind or',
    ),
    ("seven A M is the word", FIGURES, 'or self._word(at, 1) == "M" else', "else"),
    (
        "the word a is a letter",
        FIGURES,
        'return "A" if last or kind or self._word(at, 1) == "M" else "a", 0',
        'return "A", 0',
    ),
    (
        "what's before a pause counts",
        FIGURES,
        "if a < 0 or b >= len(self._bare) or self._ends[a][1] or self._ends[b][0]:",
        "if a < 0 or b >= len(self._bare):",
    ),
    # he can't be woken by himself
    (
        "his name in a sentence isn't marked",
        VOICE,
        "return Saying(wakes,",
        "return Saying(False,",
    ),
    (
        "his name over two sentences isn't marked",
        VOICE,
        'return _over(_NAME, f"{before} ", words) or _over(',
        'return _over(_NAME, " ", words) or _over(',
    ),
    (
        "his name in a fixed line isn't marked",
        LINES,
        "Made(words, path.name.endswith(WAKES),",
        "Made(words, False,",
    ),
    (
        "his name spelt otherwise isn't marked",
        VOICE,
        "_SOUNDS_LIKE_IT, heard(before), heard(words)",
        "_NAME, before, words",
    ),
    (
        "his name spelt otherwise, over two sentences",
        VOICE,
        "_SOUNDS_LIKE_IT, heard(before), heard(words)",
        '_SOUNDS_LIKE_IT, "", heard(words)',
    ),
    (
        "a new rule keeps the old lines",
        LINES,
        'all_of_it.update((folder / f"{name}.py").read_bytes())',
        "pass",
    ),
    # the fixed lines are in his voice, whole, and for their owner only
    (
        "another voice keeps the old lines",
        LINES,
        "asdict(choice), asdict(choice.recipe)",
        "0",
    ),
    ("other words keep the old sound", LINES, "maker, words, sorted", "maker, sorted"),
    ("a corrected name keeps the old sound", LINES, "sorted(names.items()), ", ""),
    ("old lines are never thrown away", LINES, "old.unlink()", "pass"),
    ("anybody can read the lines", LINES, "touch(mode=0o600)", "touch(mode=0o644)"),
    ("anybody can list the lines", LINES, "mode=0o700", "mode=0o755"),
    # the sound
    (
        "a seam between two pieces",
        VOICE,
        "out[: len(self._tail)] += self._tail",
        "pass",
    ),
    (
        "too loud wraps round",
        VOICE,
        "return self._ready(out[: len(sound)])",
        "return 3 * self._ready(out[: len(sound)])",
    ),
    (
        "a file of a model can run a program",
        KOKORO,
        'raise pickle.UnpicklingError(f"{module_name}.{global_name}")',
        "return super().find_class(module_name, global_name)",
    ),
    # which voice qualifies
    (
        "a lost word doesn't count",
        VOICES,
        "out |= set(range(i, j)) or {max(i - 1, 0)}",
        "pass",
    ),
    ("an added word doesn't count", VOICES, "or {max(i - 1, 0)}", ""),
    (
        "the second listener isn't asked",
        VOICES,
        "second = first & set(missed(each, self.sounds(sound)))",
        "second = set()",
    ),
    (
        "a wrong sound is good enough",
        PHONES,
        "return heard in _HEARS.get(ours, ours).split()",
        "return True",
    ),
    (
        "half the time is in time",
        VOICES,
        "SOON, PART = 0.3, 0.95",
        "SOON, PART = 0.3, 0.5",
    ),
    ("a voice is louder than the next", VOICES, "x * gain", "x"),
    # whose face it is
    ("anybody is somebody", FACES, "if not like[best] >= LIKE:", "if False:"),
    (
        "a number that isn't one is somebody",
        FACES,
        "if not like[best] >= LIKE:",
        "if like[best] < LIKE:",
    ),
    (
        "one is taken for another",
        FACES,
        "if others.size and not like[best] - others.max() >= AHEAD:",
        "if False:",
    ),
    (
        "a face's name is shown",
        FACES,
        "person: str | None = field(repr=False)",
        "person: str | None",
    ),
    (
        "a face is squashed",
        SEES,
        "(a[:, 0] - 1j * a[:, 1])",
        "(a[:, 0] + 1j * a[:, 1])",
    ),
    ("a big face is only sampled", SEES, "/ fewer\n", "/ 1\n"),
    (
        "one face is two",
        SEES,
        "if all(shared(f.box, k.box) < SAME for k in kept):",
        "if True:",
    ),
    ("a picture of two teaches him one", ENROL, "if len(found) != 1:", "if not found:"),
    ("a face too small teaches him", ENROL, "< CLEAR:", "< 0:"),
    ("somebody else teaches him", ENROL, "each = each[alike >= ODD]", "pass"),
    ("one photo is enough", ENROL, "FEWEST, MOST = 10, 30", "FEWEST, MOST = 1, 30"),
    ("anybody can read a face", ENROL, "os.O_EXCL, 0o600", "os.O_EXCL, 0o644"),
    (
        "a face isn't forgotten",
        ENROL,
        "        file.unlink()\n",
        "        file.stat()\n",
    ),
    ("an id leads to another file", ENROL, "if not ID.fullmatch(person):", "if False:"),
    ("a bad trial is good enough", FACE_TRIAL, "if good else", "if True else"),
    (
        "a child taken for an adult isn't counted",
        FACE_TRIAL,
        "s.who not in adults and said in adults",
        "False",
    ),
    # photos to learn a face from
    ("others can see the photos", PHOTOS, "os.chmod(where, 0o600)", "pass"),
    (
        "an edited photo is the one from before",
        PHOTOS,
        "if not (first and p.edited)",
        "if True",
    ),
    ("a stranger may be one of them", PHOTOS, "if big and all(", "if big or all("),
    ("somebody else is in it", PHOTOS, "(not alone or len(humans) == 1)", "True"),
    # the adults' pages: who gets in
    ("anybody can read the pages", PAGES, "is not None or path in PUBLIC", "or True"),
    (
        "somebody outside gets in",
        PAGES,
        'if not at_home(request.client.host if request.client else ""):',
        "if False:",
    ),
    (
        "another site can press a button",
        PAGES,
        'if request.headers.get("origin") != site.origin:',
        "if False:",
    ),
    (
        "another name for this Mac works",
        PAGES,
        'if request.headers.get("host") != site.host:',
        "if False:",
    ),
    ("any amount can be sent", PAGES, "or int(size) > MOST", ""),
    (
        "it leads to another site",
        PAGES,
        "return text if re.fullmatch(",
        "return text if re.match(",
    ),
    ("an old sign-in will do", PAGES, "    if not session.fresh:", "    if False:"),
    (
        "a script can read the cookie",
        PAGES,
        'httponly=True,\n            samesite="strict",\n        )\n        return',
        'httponly=False,\n            samesite="strict",\n        )\n        return',
    ),
    (
        "another page is open",
        PAGES,
        '("sign-in", "welcome")',
        '("sign-in", "welcome", "me")',
    ),
    (
        "anybody can add a passkey",
        PAGES,
        "if isinstance(secret, str) else None\n    if person is None:",
        'if secret == "" else accounts.person("marigold")\n    if person is None:',
    ),
    ("an invitation works twice", PAGES, "            a.accepted(person)\n", ""),
    ("words become part of the page", PAGES, "autoescape=True", "autoescape=False"),
    ("a browser keeps the pages", PAGES, '"no-store"', '"max-age=600"'),
    ("an old adult stays in", PAGES, "await who(lambda a: a.sync(adults))", "pass"),
    (
        "an untouched setting is changed",
        PAGES,
        "{*ticked} != {*x.value}",
        "ticked != x.value",
    ),
    (
        "boxes that weren't there are cleared",
        PAGES,
        'x.name in form.get("drawn", [])',
        "True",
    ),
    ("one that's to be read is out of sight", PAGES, "if t.unread]", "if False]"),
    (
        "anybody says where they are",
        STARTING,
        "forwarded_allow_ips=HERE",
        'forwarded_allow_ips="*"',
    ),
    ("the whole network can ask", STARTING, 'HERE = "127.0.0.1"', 'HERE = "0.0.0.0"'),
    # and what they sign in with
    ("anybody can read the accounts", ACCOUNTS, "0o600", "0o644"),
    (
        "an invitation never ends",
        ACCOUNTS,
        "if row is None or self._now() > datetime.fromisoformat(row[1]):",
        "if row is None:",
    ),
    (
        "an invitation is in the file",
        ACCOUNTS,
        "(person, digest(secret), until",
        "(person, secret, until",
    ),
    (
        "an old adult's invitation works",
        ACCOUNTS,
        '("sessions", "passkeys", "invitations")',
        '("sessions", "passkeys")',
    ),
    ("the only way in can be removed", ACCOUNTS, "if len(mine) == 1:", "if False:"),
    (
        "a session never ends",
        ACCOUNTS,
        "or now - used > IDLE",
        "",
    ),
    (
        "the cookie is in the file",
        ACCOUNTS,
        "(digest(token), person.id",
        "(token, person.id",
    ),
    (
        "a lost phone stays signed in",
        ACCOUNTS,
        "WHERE person = ? AND token != ?",
        "WHERE person = '' AND ? != ?",
    ),
    ("a session never ends in the end", ACCOUNTS, " or now - began > LONGEST_IN", ""),
    (
        "a child can say it was read",
        PAGES,
        'fresh(request, f"/talk/{number}"), await',
        "_by(request), await",
    ),
    (
        "a part of the first page is missing and it doesn't say so",
        PAGES,
        "cant[name] = e",
        "cant[name] = e; cant.pop(name)",
    ),
    (
        "one part of the first page hides the rest",
        PAGES,
        "if len(cant) == len(parts):",
        "if cant:",
    ),
    (
        "it waits for his record again and again",
        PAGES,
        "if monotonic() - began >= SLOW:",
        "if False:",
    ),
    (
        "nobody hears that the adults aren't known",
        PAGES,
        "unsure[0] = str(e)",
        "pass",
    ),
    (
        "a recording for the card may wake him",
        RECORD,
        "if saying.named:",
        "if False:",
    ),
    (
        "a recording for the card may be cut off",
        RECORD,
        "if len(made[name]) > LONGEST * VOICE_RATE * 2:",
        "if False:",
    ),
    (
        "a recording is at a rate that the Pi won't play",
        RECORD,
        "w.setframerate(VOICE_RATE)",
        "w.setframerate(24_000)",
    ),
    (
        "anybody on the Mac can read a recording",
        RECORD,
        "0o600",
        "0o644",
    ),
    (
        "what never came back isn't counted",
        LINK,
        "self._in.lost += len(self._asked)",
        "pass",
    ),
    (
        "an old answer counts for a new connection",
        LINK,
        "self._asked.clear()",
        "pass",
    ),
    (
        "the slow answers hide behind the usual ones",
        LINK,
        "round(percentile(x.took, 0.99), 4)",
        "round(median(x.took), 4)",
    ),
    (
        "a silence that ended in a break isn't one",
        LINK,
        "        self._in.breaks += 1\n",
        "        self._in.breaks += 1\n        self._heard = self._clock(), ''\n",
    ),
    (
        "this program's own pause passes for the network's",
        LINK,
        "t - self._ticked - EVERY",
        "0.0",
    ),
    (
        "the clocks are compared by any answer",
        LINK,
        "min(self._recent)",
        "self._recent[-1]",
    ),
    (
        "one hour runs into the next",
        LINK,
        "!= self._in.hour",
        "== ''",
    ),
    (
        "anybody on the Mac can read the link's figures",
        LINK,
        "touch(mode=0o600)",
        "touch(mode=0o644)",
    ),
    (
        "a line that was cut off spoils the rest",
        LINK,
        "bad += 1",
        "raise",
    ),
    (
        "where he was counts as where he is",
        WAY,
        "if own := self._own.place(on_map.at):",
        "if own := self._own.place(self._own.newest):",
    ),
    (
        "the map lies as he did when he began",
        WAY,
        "turned = there.heading - then.heading",
        "turned = 0.0",
    ),
    ("he's never lost", WAY, "self.fits(scan, place) >= KNOWS", "True"),
    (
        "seeing nothing means that he's lost",
        WAY,
        "if far is None or far == math.inf:\n                continue",
        "if far is None or far == math.inf:\n                far = 9.0",
    ),
    (
        "what the gyro says late is lost",
        WAY,
        "            by = said - self._used\n",
        "            by = said - (self._said(was.at) if was else said)\n",
    ),
    (
        "slipping wheels say how far he turned",
        WAY,
        "if said is not None and self._used is not None:",
        "if False:",
    ),
    (
        "a gyro that starts afresh turns him",
        WAY,
        "if was is None or not 0 < m.at - was[0] <= GAP:",
        "if was is None:",
    ),
    (
        "a new odometer moves him",
        WAY,
        "was.boot == m.boot",
        "True",
    ),
    (
        "a whole turn is seen as if he stood",
        WAY,
        "then = self._odometry.place(at)",
        "then = end",
    ),
    (
        "nothing seen counts as himself",
        WAY,
        "far[i] = math.inf",
        "pass",
    ),
    (
        "a turn from long ago is kept",
        WAY,
        "if self._odometry.after(self._waiting[0][-1][0]):",
        "if False:",
    ),
    (
        "a child can settle a request",
        PAGES,
        'by = fresh(request, "/")',
        "by = _by(request)",
    ),
    (
        "a challenge is for anything",
        ACCOUNTS,
        "and (row[0], row[1]) == (purpose, person)",
        "",
    ),
    (
        "a challenge lasts for ever",
        ACCOUNTS,
        "and self._now() <= datetime.fromisoformat(row[2])",
        "",
    ),
    (
        "a passkey needs no challenge",
        KEYS,
        "if not self._accounts.answered(challenge, purpose, person):",
        "if False:",
    ),
    ("another's passkey proves it", KEYS, "or (person and person.id != owner.id)", ""),
    (
        "a passkey says whose it is",
        KEYS,
        "if given.response.user_handle not in (None, owner.handle):",
        "if False:",
    ),
    # where in the room something is, and the lens that says so
    (
        "the nod carries the turn",
        WHERE,
        "rotation(turn, 0, 1) @ rotation(nod, 0, 2)",
        "rotation(nod, 0, 2) @ rotation(turn, 0, 1)",
    ),
    (
        "the tilt carries the nod",
        WHERE,
        "rotation(nod, 0, 2) @ rotation(tilt, 2, 1)",
        "rotation(tilt, 2, 1) @ rotation(nod, 0, 2)",
    ),
    (
        "left is right when he tilts",
        WHERE,
        "rotation(tilt, 2, 1)",
        "rotation(tilt, 1, 2)",
    ),
    (
        "left is right when he turns",
        WHERE,
        "rotation(turn, 0, 1)",
        "rotation(turn, 1, 0)",
    ),
    ("up is down when he nods", WHERE, "rotation(nod, 0, 2)", "rotation(nod, 2, 0)"),
    (
        "his eyes look level",
        WHERE,
        "_TIPPED = rotation(TIPPED, 0, 2)",
        "_TIPPED = np.eye(3)",
    ),
    ("his eyes are in his neck", WHERE, "np.array(EYES[eye]) + ", ""),
    (
        "he looks from his neck",
        WHERE,
        "np.hypot(there[0], there[1])) - now",
        "np.hypot(there[0], there[1])) - np.radians(TIPPED)",
    ),
    (
        "sure while his head turns fast",
        WHERE,
        "held.known and held.turned <= STEADY",
        "held.known",
    ),
    (
        "sure of a joint that doesn't answer",
        WHERE,
        "held.known and held.turned <= STEADY",
        "held.turned <= STEADY",
    ),
    (
        "sure though he may still be turning",
        WHERE,
        "moved += float(speed) * (end - last)",
        "pass",
    ),
    (
        "his head crept there",
        WHERE,
        "start = max(old.at, new.at - EVERY)",
        "start = old.at",
    ),
    (
        "how his head is now, not then",
        WHERE,
        "self._at((start + end) / 2)",
        "self._at(last)",
    ),
    ("a rod that came off isn't said", WHERE, "all(p.trusted for p in used)", "True"),
    ("a picture's time is exact", WHERE, "taken - SLACK, ", "taken, "),
    ("a picture of another size will do", WHERE, " or lens.size != size", ""),
    ("his old clock still counts", WHERE, "self._poses.clear()  #", "pass  #"),
    ("he remembers it all", WHERE, "while len(self._poses) > 2 and", "while False and"),
    (
        "a lens doesn't bend",
        LENS,
        "            bent = angle * (1 + s * (a + s * (b + s * (c + s * d))))\n",
        "            bent = angle\n",
    ),
    (
        "nor does the flatter one",
        LENS,
        "x, y = (x0 - across) / k, (y0 - along) / k",
        "x, y = x0, y0",
    ),
    (
        "a damaged lens is used",
        LENS,
        "if not np.isfinite(",
        "if False and not np.isfinite(",
    ),
    (
        "a lens may lack figures",
        LENS,
        "len(self.bend) != (4 if self.curved else 5) or ",
        "",
    ),
    ("a chart that moves counts", CHART, " or moved(seen, last)", ""),
    (
        "the same picture counts twice",
        CHART,
        "MOST or self.have(seen):",
        "MOST:",
    ),
    ("a part of the view can be missed", CHART, " and not self.missing", ""),
    ("bad pictures count too", CHART, "if o <= WORSE * np.median(off)", "if True"),
    ("a lens is always good", CHART, "error=apart(*halves)[1]", "error=0.0"),
    ("a poor lens is kept", MEASURE, "if found.error <= GOOD:", "if True:"),
    ("his eye stays open", MEASURE, "        body.say(Eyes(None))\n", "        pass\n"),
    (
        "the other eye will do",
        MEASURE,
        "if e.eye is eye and not e.still",
        "if not e.still",
    ),
    ("a hand on his head doesn't matter", MEASURE, " or pose.moved", ""),
    (
        "comparing changes the lens",
        MEASURE,
        "            return\n        save(path, found)",
        "        save(path, found)",
    ),
    ("others can read a lens", MEASURE, "0o600", "0o644"),
    (
        "his map is mirrored",
        MEASURE,
        "for x in reversed(range(chart.CELLS[0]))",
        "for x in range(chart.CELLS[0])",
    ),
    ("he sleeps in mid-sentence", MEASURE, "        await mouth.finish(body)\n", ""),
    (
        "a tilted picture is one that he has",
        "interface/chart.py",
        " and not self._turned(seen, k)",
        "",
    ),
    # how to hold the chart
    (
        "their left is his left",
        COACH,
        "few = Line.RIGHT_A_BIT, Line.LEFT_A_BIT",
        "few = Line.LEFT_A_BIT, Line.RIGHT_A_BIT",
    ),
    (
        "up is down",
        COACH,
        "(Line.UP, Line.DOWN))[y > 0]",
        "(Line.UP, Line.DOWN))[y < 0]",
    ),
    (
        "the top is the bottom",
        COACH,
        "lean[more], lean[less] = angle, -angle",
        "lean[more], lean[less] = -angle, angle",
    ),
    (
        "any distance will do",
        COACH,
        "not self._anywhere and not near",
        "False and not near",
    ),
    ("he never asks for a tilt", COACH, " or self._tip(tipped)", ""),
    ("he talks over himself", COACH, "if self.busy(at) and (", "if False and ("),
    ("he waits for ever", COACH, "0 <= at - self._since < TOO_LONG", "True"),
    ("he goes on about it", COACH, "0 <= at - self._last[1] < AGAIN", "False"),
    ("he falls asleep", COACH, "at - self._asked >= AWAKE", "False"),
    ("it's lost and he says nothing", COACH, "at - self._saw < LOST", "True"),
    ("too much sound at once", COACH, "PIECE = 1 << 15", "PIECE = 1 << 20"),
    (
        "he hangs up meanwhile",
        MEASURE,
        "await asyncio.to_thread(chart.fit, taking.kept, eye)",
        "chart.fit(taking.kept, eye)",
    ),
]

if __name__ == "__main__":
    main("interface", SABOTAGE)
