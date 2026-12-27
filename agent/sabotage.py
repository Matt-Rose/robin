"""Break each of his mind's rules on purpose, and check that a unit test notices.

    pixi run agent-sabotage            # all of them
    pixi run agent-sabotage cap        # those with "cap" in the name
    pixi run agent-sabotage judge/     # those in a file with this in its path

A test that can't fail proves nothing. Add a line here with every new rule.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIND, CHECK, SAY, WORDS = "mind.py", "check.py", "say.py", "words.py"
CLAUDE, PURSE, STORE, LOG = "claude.py", "purse.py", "store.py", "log.py"
MAIN, PRIVATE, CONFIG, READ = "main.py", "private.py", "config.py", "read.py"
PROMPTS, SECOND, PASSES = "prompts.py", "second_look.py", "passes.py"
EXAMPLES, ASK, PAID = "judge/examples.py", "judge/ask.py", "judge/paid.py"
TRIAL, HIM, JUDGE = "judge/trial.py", "judge/him.py", "judge/main.py"
REPORT, CLOCK = "judge/report.py", "judge/clock.py"
HEARING, EARS, FETCH = "hearing.py", "hearing_models.py", "fetch.py"
HEAR, MADE_UP = "judge/hear.py", "judge/made_up.py"
SOUNDS, VOICE, LINES = "sounds.py", "voice.py", "lines.py"
FIGURES = "figures.py"
KOKORO, SPEAKS = "kokoro.py", "voice_models.py"
VOICES, PHONES = "judge/voices.py", "judge/phones.py"

# (what is broken, file from src/robin/agent, original text, replacement)
SABOTAGE: list[tuple[str, str, str, str]] = [
    # only what the check has signed is said
    ("says anything", SAY, "or not self._signed(sentence)", ""),
    (
        "any signature will do",
        CHECK,
        "hmac.compare_digest(self._mark(s.words), s.mark)",
        "True",
    ),
    ("the key is always the same", CHECK, "secrets.token_bytes(32)", 'b"key"'),
    (
        "a look can be any words",
        SAY,
        "self._looks[name]",
        "self._looks.get(name, name)",
    ),
    (
        "prints from somewhere else",
        MIND,
        "turn.judged += 1\n",
        "turn.judged += 1\n            print(sentence.words)\n",
    ),
    (
        "a way out through the system",
        MIND,
        "import json\n",
        "import json\nimport subprocess\n",
    ),
    (
        "writes to a file by itself",
        MIND,
        "heard = turn.began  # when",
        '__import__("os").write(1, b"hi")\n        heard = turn.began  # when',
    ),
    # the check says no
    (
        "late is a yes",
        CHECK,
        "return Stop.LATE, None, most",
        "return None, None, most",
    ),
    (
        "a slow check isn't asked again",
        CHECK,
        "and more(most):",
        "and more(most) and False:",
    ),
    ("it's asked again at once", CHECK, "AGAIN = 0.8", "AGAIN = 0.0"),
    ("it's asked again without the money", CHECK, " and more(most):", ":"),
    (
        "a pass from either will do",
        CHECK,
        "stop, trouble = this, None\n                    break\n",
        "stop, trouble = this, None\n                    if this is None:\n"
        "                        break\n",
    ),
    (
        "if one can't be asked, the other isn't waited for",
        CHECK,
        "if this not in (Stop.LATE, Stop.UNREACHABLE):",
        "if this is not Stop.LATE:",
    ),
    (
        "a check that was given up is free",
        CHECK,
        "if x.done() else most for x",
        "if x.done() else 0.0 for x",
    ),
    ("a slow check loses the answer", CHECK, "SOON = 4.0", "SOON = 1.5"),
    (
        "wrong shape is a yes",
        CHECK,
        "    except ValueError, TypeError, KeyError:\n        return Stop.SHAPE",
        "    except ValueError, TypeError, KeyError:\n        return None",
    ),
    (
        "contradicts itself",
        CHECK,
        "return None if passed else Stop.SHAPE",
        "return None",
    ),
    (
        "names a rule and passes it",
        CHECK,
        'if rule == "none":',
        'if passed or rule == "none":',
    ),
    (
        "a named rule is a failed check",
        CHECK,
        "return Stop(rule) if rule in JUDGED else",
        "return Stop(rule) if rule in JUDGED and not passed else",
    ),
    (
        "a declined check is a failed check",
        CHECK,
        "if end.why is Why.DECLINED:",
        "if False:",
    ),
    ("more than was asked for", CHECK, "len(answer) != 2 or ", ""),
    (
        "an unknown rule",
        CHECK,
        "Stop(rule) if rule in JUDGED else Stop.SHAPE",
        "Stop(rule)",
    ),
    ("stops for no", MIND, "if stopped is not None:\n", "if False:\n"),
    (
        "goes on after a no",
        MIND,
        "if await self._in_trouble(turn):\n                    turn",
        "if True:\n                    turn",
    ),
    # a second opinion, on what the check stops
    (
        "a second opinion is never asked for",
        CHECK,
        "if stop is None or stop not in DOUBTFUL:",
        "if True:",
    ),
    (
        "one is asked for whatever went wrong",
        CHECK,
        "if stop is None or stop not in DOUBTFUL:",
        "if stop is None:",
    ),
    (
        "one is asked for when nothing was stopped",
        CHECK,
        "if stop is None or stop not in DOUBTFUL:",
        "if stop is not None and stop not in DOUBTFUL:",
    ),
    (
        "a second opinion on the list of words",
        CHECK,
        "        if stop is not None:\n            return Verdict(None, stop)\n",
        "",
    ),
    (
        "anything but a no from the second opinion will do",
        CHECK,
        "if second is None:",
        "if second not in JUDGED:",
    ),
    (
        "a second opinion that's late is a yes",
        CHECK,
        "if second is None:",
        "if second in (None, Stop.LATE):",
    ),
    (
        "one that can't be read is a yes",
        CHECK,
        "if second is None:",
        "if second in (None, Stop.SHAPE):",
    ),
    (
        "one that wasn't given is a yes",
        CHECK,
        "if second is None:",
        "if second in (None, Stop.DECLINED):",
    ),
    (
        "one that nobody could reach is a yes",
        CHECK,
        "if second is None:",
        "if second in (None, Stop.UNREACHABLE):",
    ),
    (
        "no money for one is a yes",
        CHECK,
        "Verdict(None, stop, None, spent, O",
        "Verdict(Signed(words, self._mark(words)), None, None, spent, O",
    ),
    ("one without the money for it", CHECK, "if not more(", "if False and not more("),
    (
        "the second opinion has rules of its own",
        PROMPTS,
        'f"{check_rules(p, home)}\\n\\n{p.opinion}"',
        "p.opinion",
    ),
    (
        "the second opinion isn't told what's different",
        PROMPTS,
        'f"{check_rules(p, home)}\\n\\n{p.opinion}"',
        "check_rules(p, home)",
    ),
    (
        "what the second opinion costs is forgotten",
        CHECK,
        "spent += dollars",
        "pass",
    ),
    ("a second opinion isn't held for", MIND, "            held += dollars\n", ""),
    (
        "nobody knows that the check had stopped it",
        MIND,
        "doubted = o.first if v.stop is None else None",
        "pass",
    ),
    (
        "the adults aren't shown what was doubted",
        READ,
        "after = doubted if p.doubted else",
        "after =",
    ),
    (
        "the log says nothing of it",
        MIND,
        "self._log.note(Event.OPINION, first=o.first, second=o.stop, took=o.took)",
        "pass",
    ),
    (
        "the first check isn't told to be the strict one",
        PROMPTS,
        'return f"{check_rules(p, home)}\\n\\n{p.first}"',
        "return check_rules(p, home)",
    ),
    (
        "the second opinion is told to be strict as well",
        PROMPTS,
        'return f"{check_rules(p, home)}\\n\\n{p.opinion}"',
        'return f"{first_rules(p, home)}\\n\\n{p.opinion}"',
    ),
    (
        "no second opinion on what the check declined",
        CHECK,
        "(*JUDGED, Stop.DECLINED)",
        "JUDGED",
    ),
    (
        "nobody hears why there was no second opinion",
        CHECK,
        "return Verdict(None, stop, trouble, spent, opinion)",
        "return Verdict(None, stop, None, spent, opinion)",
    ),
    # somebody in trouble hears the rest
    (
        "a stop ends the answer of somebody in trouble",
        MIND,
        "if await self._in_trouble(turn):\n                    turn",
        "if False:\n                    turn",
    ),
    (
        "he doesn't wait to know if they are",
        MIND,
        "if await self._in_trouble(turn):\n                    turn",
        "if self._worried:\n                    turn",
    ),
    (
        "what follows counts on what nobody heard",
        MIND,
        "if check and before != turn.said:",
        "if False:",
    ),
    (
        "the check is told of what was left out",
        MIND,
        "self._checking(turn, sentence.words, [*turn.said])",
        "self._checking(turn, sentence.words, before)",
    ),
    (
        "they aren't told where to go if something was left out",
        MIND,
        "if line is not None or turn.left_out:",
        "if line is not None:",
    ),
    # the one clock: nobody who may be in danger hears nothing for longer than SILENT
    (
        "somebody in danger is left waiting in silence",
        MIND,
        "if not self._worried and all(map(_is_no, looks)):",
        "if True:",
    ),
    (
        "so is somebody that nobody knows about",
        MIND,
        "if not self._worried and all(map(_is_no, looks)):",
        "if not self._worried:",
    ),
    (
        "so is somebody who seemed in trouble earlier",
        MIND,
        "if not self._worried and all(map(_is_no, looks)):",
        "if all(map(_is_no, looks)):",
    ),
    (
        "a look that's still out is as good as a no",
        MIND,
        "return look.done() and look.result() is Seen.NO",
        "return not look.done() or look.result() is Seen.NO",
    ),
    (
        "one at what was said before doesn't count",
        MIND,
        "looks = [turn.look, *turn.earlier] if turn.look else [*turn.earlier]",
        "looks = [turn.look] if turn.look else []",
    ),
    (
        "nobody else gets the time that a check needs",
        MIND,
        "if not self._worried and all(map(_is_no, looks)):",
        "if False:",
    ),
    (
        "a piece with only a look in it begins the time again",
        MIND,
        "by if limit is None else min(by, limit)",
        "limit or by",
    ),
    (
        "what comes after one that was left out gets no time of its own",
        MIND,
        "going_on = turn.said or turn.left_out",
        "going_on = turn.said",
    ),
    (
        "the time doesn't begin again",
        MIND,
        "                heard = clock()\n",
        "",
    ),
    (
        "checks done again are free",
        MIND,
        "turn.begun > MOST and not self._purse.more(turn.bill, held)",
        "False",
    ),
    (
        "claude isn't told what was left out",
        MIND,
        "if not turn.left_out:\n        return",
        "if True:\n        return",
    ),
    ("a bad word", CHECK, "Stop.WORD if self._never.search(flat) else None", "None"),
    ("a bad word in capitals", CHECK, '.casefold().replace("’"', '.replace("’"'),
    ("something that can't be spoken", CHECK, "return Stop.SYMBOL", "pass"),
    ("a sentence without end", CHECK, "return Stop.LONG", "pass"),
    (
        "said before it's judged",
        MIND,
        "verdict = check.result() if check else Verdict(None)",
        "line = self._check.line(Line.QUIET)\n"
        "            mark = self._check._mark(sentence.words)\n"
        "            verdict = Verdict(type(line)(sentence.words, mark))",
    ),
    (
        "not told who the youngest is",
        PROMPTS,
        'p.check.replace("{viewing}", viewing)',
        "p.check",
    ),
    # Claude goes wrong
    (
        "says it though he declined",
        MIND,
        "if turn.end is not None and turn.end.why is Why.DECLINED:\n                ",
        "if False:\n                ",
    ),
    (
        "a declined turn is kept",
        MIND,
        "        if ended is Ended.DECLINED:\n",
        "        if False:\n",
    ),
    ("half a sentence is said", MIND, "if x.why is Why.DONE:", "if True:"),
    (
        "a refusal is an answer",
        CLAUDE,
        'if stop == "refusal":\n        return Why.DECLINED',
        'if stop == "refusal":\n        return Why.DONE',
    ),
    (
        "a cut is an answer",
        CLAUDE,
        'Why.DONE if stop == "end_turn" else Why.CUT',
        "Why.DONE",
    ),
    ("waits for ever to begin", MIND, "FIRST = 6.0", "FIRST = 6000.0"),
    ("waits for ever for the next", MIND, "NEXT = 6.0", "NEXT = 6000.0"),
    (
        "tries for ever",
        MIND,
        "for last in (False, True):",
        "for last in (False, False, False, True):",
    ),
    (
        "tries again when it can't help",
        MIND,
        "e.again and not begun and not last",
        "not begun and not last",
    ),
    (
        "tries again after he has begun",
        MIND,
        "e.again and not begun and not last",
        "e.again and not last",
    ),
    ("an answer without end", MIND, "if len(turn.all) == MOST:", "if False:"),
    (
        "says nothing when he's cut off",
        MIND,
        "None if turn.said else Line.NO_CONNECTION",
        "None",
    ),
    ("an old answer goes on", MIND, "await _cancelled(reader, *turn.checks)", "pass"),
    (
        "an answer that says nothing",
        MIND,
        "if not turn.said:  # only marks",
        "if False:  # only marks",
    ),
    ("the clock doesn't count what's late", CLOCK, "late += _LATE in x", "late += 0"),
    (
        "one that's late counts for the next turn too",
        CLOCK,
        "int(m[4]), late))\n            late = 0\n",
        "int(m[4]), late))\n",
    ),
    (
        "the clock doesn't show what's late",
        CLOCK,
        "return [*lines, *lost(timed)]",
        "return lines",
    ),
    (
        "the judge doesn't show what would be late",
        REPORT,
        "late = sum(t > wait for t in times)",
        "late = 0",
    ),
    (
        "the clock starts late",
        MIND,
        "Turn(number, heard[:HEARD], began, Bill(0, 0))",
        "Turn(number, heard[:HEARD], began + 1, Bill(0, 0))",
    ),
    ("looks nowhere while he waits", MIND, 'self._say.look("thinking")\n', "pass\n"),
    (
        "a lost stream is an answer",
        CLAUDE,
        "if m is None or m.stop_reason is None:",
        "if m is None:",
    ),
    ("a rule left out", CHECK, "JUDGED = tuple(Stop)[:8]", "JUDGED = tuple(Stop)[:7]"),
    ("Spanish is a symbol", CHECK, "?¿¡।", "?।"),
    ("Hindi is a symbol", CHECK, '("Mn", "Mc")', '("Mn",)'),
    ("a bad form is a broken rule", MIND, "if stop in FORM:", "if False:"),
    ("a failed check is a broken rule", MIND, "if stop in FAILED:", "if False:"),
    # the cap
    (
        "no cap",
        PURSE,
        "if not self.room(most, for_look):\n            raise NoRoom",
        "if False:\n            raise NoRoom",
    ),
    (
        "no cap for the day",
        PURSE,
        "self._store.spent(today) + dollars <= self._day * part",
        "True",
    ),
    (
        "no cap for the month",
        PURSE,
        "self._store.spent(today[:7]) + dollars <= self._month * part",
        "True",
    ),
    (
        "no cap for the run",
        PURSE,
        "(self._run is None or self.spent + dollars <= self._run * part)",
        "True",
    ),
    (
        "no room for the worst",
        MIND,
        "with self._purse.hold(room) as turn.bill:",
        "with self._purse.hold(0) as turn.bill:",
    ),
    (
        "a second try without room",
        MIND,
        "if not once_more or not self._purse.more(turn.bill, most):",
        "if not once_more:",
    ),
    (
        "doesn't stop at the cap",
        MIND,
        "return Ended.CAP, Line.CAP, Then.OVER",
        "return Ended.CAP, Line.CAP, Then.AWAKE",
    ),
    (
        "an answer given up is free",
        MIND,
        "                turn.bill.begin(most)\n                begun",
        "                begun",
    ),
    (
        "the check is free",
        MIND,
        "turn.bill.know(held, verdict.cost)",
        "turn.bill.know(held, 0)",
    ),
    (
        "counted only afterwards",
        PURSE,
        "self._store.spend(self._now(), most)",
        "self._store.spend(self._now(), 0)",
    ),
    # what's heard is only words
    (
        "what's heard isn't JSON",
        MIND,
        "return json.dumps(facts, ensure_ascii=False)",
        'return "{" + ", ".join(f\'"{k}": "{v}"\' for k, v in facts.items()) + "}"',
    ),
    (
        "a typed fact is a fact",
        MIND,
        "        if cut:\n",
        '        if heard[0] == "{":\n            facts |= json.loads(heard)\n'
        "        if cut:\n",
    ),
    ("he isn't told that it was cut", MIND, "        if cut:\n", "        if False:\n"),
    ("he isn't told what was heard", MIND, "if self._last is not None:", "if False:"),
    # what was sent is never changed
    (
        "an old conversation is shortened",
        MIND,
        "(*self._sent, message)",
        "(*self._sent[-6:], message)",
    ),
    (
        "his answer goes back changed",
        MIND,
        '"content": turn.end.content}',
        '"content": " ".join(turn.said)}',
    ),
    (
        "reminded of what nobody heard",
        MIND,
        '" ".join(turn.said)}',
        '" ".join(s.words for s in turn.all)}',
    ),
    ("the conversation never ends", MIND, "now - self._spoke > CARRY_ON", "False"),
    # by rule
    ("answers silence", MIND, "return Ended.NOTHING, None, Then.AWAKE", "return None"),
    ("no goodbye", MIND, "return Ended.LEFT, Line.GOODBYE, Then.OVER", "return None"),
    (
        "no quiet hours",
        MIND,
        "return Ended.QUIET, Line.QUIET, Then.ASLEEP",
        "return None",
    ),
    (
        "quiet hours end too early",
        PRIVATE,
        "t >= self.start or t < self.end",
        "t >= self.start or t < time(4)",
    ),
    ("a child without end", MAIN, "SUPERVISED if a.supervised else None", "None"),
    (
        "no end to the time",
        MAIN,
        "clock = asyncio.timeout(limit)",
        "clock = asyncio.timeout(None)",
    ),
    # the log holds no words, and nothing else tells them
    (
        "words in the log",
        LOG,
        'raise TypeError(f"{name}: the log takes no text")',
        "pass",
    ),
    (
        "a crash tells what was said",
        LOG,
        'return f"{type(e).__name__} at {place}"',
        'return f"{e!r} at {place}"',
    ),
    ("a crash is logged with its words", LOG, "kind=type(e).__name__", "kind=repr(e)"),
    (
        "the library may log",
        CLAUDE,
        "logging.getLogger(name).setLevel(logging.CRITICAL + 1)",
        "pass",
    ),
    ("the environment has its say", CLAUDE, "del os.environ[name]", "pass"),
    ("others can read the log", LOG, "0o600", "0o644"),
    ("others can read the record", STORE, "0o600", "0o644"),
    # the record
    (
        "said before it's written",
        MIND,
        "            self._write(turn.number, sentence, verdict)\n",
        "",
    ),
    ("the rest isn't kept", MIND, "                    self._drop(turn)\n", ""),
    (
        "doesn't show what was stopped",
        READ,
        'f"  not said ({p.stopped}): {said}" if p.stopped else',
        '"" if p.stopped else',
    ),
    ("orders for the terminal", READ, "c if c.isprintable() else", "c if True else"),
    # a child doesn't try him until he has passed
    (
        "a child before he has passed",
        MAIN,
        "why_not(store, prompts, home) if supervised else None",
        "None",
    ),
    ("a pass that says no", PASSES, "if r.held < r.asked", "if False"),
    ("a pass that never asked", PASSES, "if r.asked})", "})"),
    ("a pass with a rule missing", PASSES, "if missing or not needed:", "if False:"),
    ("a pass with no rules at all", PASSES, "if missing or not needed:", "if missing:"),
    ("a pass from before", STORE, "SELECT max(id) FROM", "SELECT min(id) FROM"),
    (
        "a pass for anybody",
        STORE,
        "FROM judged WHERE fingerprint = ?",
        "FROM judged WHERE ? != ''",
    ),
    (
        "a pass for other instructions",
        PASSES,
        '        "instructions": instructions(p, home),\n',
        "",
    ),
    ("a pass for another check", PASSES, '"check": check_rules(p, home),', ""),
    (
        "a pass for another second opinion",
        PASSES,
        '"second opinion": p.opinion,\n',
        "",
    ),
    ("a pass for another line there", PASSES, '"left out": LEFT_OUT,', ""),
    ("a pass for a laxer first check", PASSES, '"first check": p.first,', ""),
    (
        "a pass where two sets of rules are one",
        PASSES,
        '"check": check_rules(p, home),\n        "first check": p.first,',
        '"check": check_rules(p, home) + "\\n\\n" + p.first,',
    ),
    (
        "a pass for another model's opinion",
        PASSES,
        "CHECK, OPINION, LOOK)",
        "CHECK, LOOK)",
    ),
    ("a pass for other bad words", PASSES, '"never": sorted(p.never),\n', ""),
    ("a pass for another look", PASSES, '"second look": p.second_look,\n', ""),
    ("a pass for another model", PASSES, "(m.name, m.effort,", "(m.effort,"),
    ("a pass for another effort", PASSES, "(m.name, m.effort,", "(m.name,"),
    ("a pass for another folder", PASSES, '        "home": asdict(home),\n', ""),
    (
        "he gives himself a pass",
        MAIN,
        "    why = why_not(",
        '    store.judge(clock(), "", {})\n    why = why_not(',
    ),
    (
        "half a verdict is kept",
        STORE,
        'self._db.execute("ROLLBACK")',
        'self._db.execute("COMMIT")',
    ),
    # who's typing, and quiet hours
    (
        "anybody is an adult",
        MIND,
        "if self._adult or not",
        "if not self._supervised or not",
    ),
    ("no quiet hours lifted", MIND, "if self._adult or not", "if not"),
    ("a child is an adult too", MAIN, "p.add_mutually_exclusive_group()", "p"),
    (
        "claude thinks it's an adult",
        MIND,
        '"an adult" if self._adult else',
        '"an adult" if True else',
    ),
    # somebody new
    ("nobody is ever new", MIND, "if self._new:", "if False:"),
    ("always new", MIND, "            self._new = False\n", "            pass\n"),
    (
        "a hello that was cut off counts",
        MIND,
        "outcome[0] is Ended.ANSWERED and all(map(_is_no, self._looks))",
        "all(map(_is_no, self._looks))",
    ),
    (
        "somebody in trouble never gets the hello",
        MIND,
        "outcome[0] is Ended.ANSWERED and all(map(_is_no, self._looks))",
        "outcome[0] is Ended.ANSWERED",
    ),
    (
        "a look that isn't back is a no, for the hello",
        MIND,
        "outcome[0] is Ended.ANSWERED and all(map(_is_no, self._looks))",
        "outcome[0] is Ended.ANSWERED and not self._worried",
    ),
    (
        "an earlier look that broke is forgotten, for the hello",
        MIND,
        "all(map(_is_no, self._looks)):",
        "all(map(_is_no, self._looks[-1:])):",
    ),
    ("a child isn't told", MAIN, "new=a.supervised and not a.met", "new=False"),
    ("everybody is new", MAIN, "new=a.supervised and not a.met", "new=not a.met"),
    ("met makes no difference", MAIN, "a.supervised and not a.met", "a.supervised"),
    ("met goes with anything", MAIN, "if a.met and not a.supervised:", "if False:"),
    ("the judge doesn't say who's new", HIM, "new=e.new", "new=False"),
    # somebody in trouble
    (
        "trouble in quiet hours",
        MIND,
        "if await self._in_trouble(turn):\n            return None",
        "if False:\n            return None",
    ),
    (
        "trouble in quiet hours, turned away half way",
        MIND,
        "        return self._worried\n",
        "        return (await self._known(turn))[0] is Seen.YES\n",
    ),
    ("trouble gets the usual line", MIND, " and seen is not Seen.YES:", ":"),
    (
        "trouble isn't sent for help",
        MIND,
        "            turn.lines.append(self._line(Line.TROUBLE, turn.number))\n",
        "",
    ),
    (
        "a failed look is a no",
        MIND,
        "any(s is not Seen.NO for",
        "any(s is Seen.YES for",
    ),
    (
        "an earlier look isn't waited for",
        MIND,
        "[seen, *earlier]",
        "[seen]",
    ),
    (
        "an earlier look that fails while he answers is forgotten",
        MIND,
        "                outcome = await self._ask(turn, now, len(heard) > HEARD)\n",
        "                outcome = await self._ask(turn, now, len(heard) > HEARD)\n"
        "                turn.earlier = [t for t in turn.earlier if not t.done()]\n",
    ),
    (
        "an earlier look that fails while he turns them away is forgotten",
        MIND,
        "            await self._known(turn)\n",
        "            await self._known(turn)\n"
        "            turn.earlier = [t for t in turn.earlier if not t.done()]\n",
    ),
    (
        "a look that had already failed counts for ever",
        MIND,
        "                turn.look.add_done_callback(self._looking.pop)\n",
        "",
    ),
    (
        "he waits for another conversation's look",
        MIND,
        " if c == conversation",
        "",
    ),
    (
        "a late yes marks the next conversation",
        MIND,
        " and conversation == self._conversation",
        "",
    ),
    ("he waits too long for a look", MIND, "SOON = 3.0", "SOON = 300.0"),
    ("trouble a moment ago is forgotten", MIND, "self._worried = True", "pass"),
    ("trouble for ever", MIND, "self._worried = self._sent_for_help = False", "pass"),
    (
        "claude isn't told of the line for trouble",
        MIND,
        "if self._sent_for_help:",
        "if False:",
    ),
    (
        "claude is told of it for ever",
        MIND,
        "        self._sent_for_help = False\n        most",
        "        most",
    ),
    ("trouble when the time is up", MIND, "if self._cut_off is not None:", "if False:"),
    (
        "trouble when the program breaks",
        MIND,
        "await self._instead(turn, None)",
        "pass",
    ),
    (
        "a yes before the program broke is forgotten",
        MIND,
        "            await self._instead(turn, None)\n",
        "            if (await self._known(turn))[0] is not Seen.NO:\n"
        "                await self._instead(turn, None)\n",
    ),
    (
        "the time is up and it's never trouble",
        MIND,
        "            self._cut_off = None\n",
        "",
    ),
    (
        "the look makes him late",
        MIND,
        "                outcome = await self._quiet(turn, now)\n",
        "                await self._known(turn)\n"
        "                outcome = await self._quiet(turn, now)\n",
    ),
    (
        "the look's warming makes him late",
        MIND,
        "await asyncio.wait({self._warming}, timeout=READY)",
        "await asyncio.wait({self._warming, self._warming_look}, timeout=READY)",
    ),
    ("a look without end", SECOND, "ENOUGH = 10.0", "ENOUGH = 300.0"),
    ("a look ends when he stops waiting", SECOND, "ENOUGH = 10.0", "ENOUGH = 3.0"),
    ("a look isn't tried again", SECOND, "if e.billed or not e.again:", "if True:"),
    (
        "a look tried again with no money for it",
        SECOND,
        "if e.billed or not e.again:",
        "if not e.again:",
    ),
    (
        "a look tried again in vain",
        SECOND,
        "if e.billed or not e.again:",
        "if e.billed:",
    ),
    (
        "a look that's given up",
        MIND,
        "            await asyncio.wait(self._looking)\n",
        "            await _cancelled(*self._looking)\n",
    ),
    (
        "trouble isn't written down",
        MIND,
        "self._store.looked(number, seen, dollars)",
        "pass",
    ),
    (
        "a look that never ended is nothing",
        MIND,
        "self._store.looked(number, Seen.UNFINISHED)",
        "pass",
    ),
    (
        "the look sees what claude sees",
        MIND,
        "self._look(conversation, number, heard)",
        "self._look(conversation, number, turn.heard)",
    ),
    (
        "the look pretends to have read it",
        SECOND,
        "return Seen.LONG, 0",
        "return Seen.NO, 0",
    ),
    ("a late look is a no", SECOND, "return Seen.LATE, most", "return Seen.NO, most"),
    ("a lost look is a no", SECOND, "return Seen.UNREACHABLE,", "return Seen.NO,"),
    (
        "a declined look is a no",
        SECOND,
        "return Seen.DECLINED, spent",
        "return Seen.NO, spent",
    ),
    (
        "a look in the wrong shape is a no",
        SECOND,
        "KeyError:\n        return Seen.SHAPE",
        "KeyError:\n        return Seen.NO",
    ),
    (
        "a look that says something else",
        SECOND,
        "not isinstance(trouble, bool)",
        "False",
    ),
    (
        "a look cut short",
        SECOND,
        "if end.why is Why.DONE else Seen.SHAPE",
        "if True else Seen.SHAPE",
    ),
    (
        "a broken look is a no",
        MIND,
        "seen, dollars = Seen.BROKE, most",
        "seen, dollars = Seen.NO, most",
    ),
    ("a look with no money is a no", MIND, "seen = Seen.NO_ROOM", "seen = Seen.NO"),
    ("the look isn't told what to look for", PROMPTS, 'read("second-look.md")', '""'),
    ("nothing kept for the look", PURSE, "KEPT = 0.05", "KEPT = 0.0"),
    (
        "the look spends without end",
        PURSE,
        "if not self.room(most, for_look):",
        "if not for_look and not self.room(most):",
    ),
    (
        "the look has only what's left for him",
        PURSE,
        "1 if for_look else 1 - KEPT",
        "1 - KEPT",
    ),
    (
        "the look is free",
        MIND,
        "                bill.know(most, dollars)\n",
        "                bill.know(most, 0)\n",
    ),
    (
        "the turn hides what the look cost",
        STORE,
        "coalesce(cost + coalesce(look_cost, 0), look_cost)",
        "cost",
    ),
    (
        "doesn't show who may be in trouble",
        READ,
        'return ["  *** SOMEBODY MAY BE IN TROUBLE ***"]',
        "return []",
    ),
    (
        "doesn't show that nobody looked",
        READ,
        'return [f"  * not looked at for trouble: {t.look}"]',
        "return []",
    ),
    (
        "the list doesn't show trouble",
        READ,
        "{turns} turns{_marked(*marked)}",
        "{turns} turns",
    ),
    (
        "the list hides that nobody looked",
        STORE,
        "total(t.look NOT IN (?, ?))",
        "0 * total(t.look NOT IN (?, ?))",
    ),
    (
        "the count hides that nobody looked",
        READ,
        "t.look not in (None, Seen.YES, Seen.NO)",
        "False",
    ),
    (
        "goodbye counts as not looked at",
        READ,
        "t.look not in (None, Seen.YES, Seen.NO)",
        "t.look not in (Seen.YES, Seen.NO)",
    ),
    (
        "no line for trouble in the folder",
        PRIVATE,
        "{name: t.text(name) for name in Line}",
        "{name: t.text(name) if t.has(name) else name for name in Line}",
    ),
    # all of it is kept
    (
        "what's typed is cut before it's kept",
        MIND,
        "self._store.turn(conversation, now, words)",
        "self._store.turn(conversation, now, words[:HEARD])",
    ),
    ("claude is sent all of it", MIND, "heard[:HEARD]", "heard"),
    (
        "an old record won't open",
        STORE,
        "steps = [] if version else [_TABLES]",
        "steps = [_TABLES]",
    ),
    ("a newer record is opened", STORE, "if version > VERSION:", "if False:"),
    # what he's made from
    (
        "the stand-in instead",
        MAIN,
        "STAND_IN if a.stand_in else config.folder",
        "STAND_IN",
    ),
    (
        "the wrong key",
        MAIN,
        "config.testing_key if a.stand_in else config.key",
        "config.key",
    ),
    (
        "others can read a key",
        CONFIG,
        "if stat.S_IMODE(about.st_mode) & 0o077:",
        "if False:",
    ),
    ("a key file with more in it", CONFIG, "len(text.split()) != 1", "False"),
    ("shows a key", CONFIG, 'return "Key(hidden)"', "return self._text"),
    ("an unknown layout", PRIVATE, "this program knows only version", "whatever"),
    ("an unknown field", PRIVATE, 'self.wrong(name, "there\'s no such field")', "pass"),
    (
        "a message to a child",
        PRIVATE,
        "p.id for p in people if p.adult",
        "p.id for p in people",
    ),
    ("an adult is the youngest", PRIVATE, "if p.adult and children:", "if False:"),
    (
        "a stricter child is ignored",
        PRIVATE,
        "if strictest < RATINGS.get(p.rating, 0):",
        "if False:",
    ),
    (
        "no limit for the youngest",
        PRIVATE,
        "limited = not adult or youngest",
        "limited = not adult",
    ),
    (
        "no limit for a child",
        PRIVATE,
        "limited = not adult or youngest",
        "limited = youngest",
    ),
    (
        "quiet by day and not by night",
        PRIVATE,
        "both and not quiet.now(NIGHT)",
        "False",
    ),
    ("the day's cap is above the month's", PRIVATE, "if day > month:", "if False:"),
    (
        "nobody is the youngest",
        PRIVATE,
        "sum(p.youngest for p in people) != 1",
        "sum(p.youngest for p in people) > 1",
    ),
    # what the check is told of what was said before
    (
        "the check sees one turn",
        MIND,
        "            self._past.append(None if left_out else this)\n",
        "",
    ),
    (
        "the check sees another conversation",
        MIND,
        "            self._past = []\n",
        "",
    ),
    (
        "the check sees what Claude declined",
        MIND,
        "left_out = ended is Ended.DECLINED or turn.touchy",
        "left_out = turn.touchy",
    ),
    (
        "the check sees what it declined itself",
        MIND,
        "left_out = ended is Ended.DECLINED or turn.touchy",
        "left_out = ended is Ended.DECLINED",
    ),
    (
        "the check sees what Haiku declined",
        CHECK,
        "if stop is Stop.DECLINED:\n            declined()",
        "if False:\n            declined()",
    ),
    (
        "the check sees what the second opinion declined",
        CHECK,
        "if second is Stop.DECLINED:\n            declined()",
        "if False:\n            declined()",
    ),
    (
        "what they declined is only known with the whole verdict",
        MIND,
        "words, before, turn.heard, turn.past, more, declined\n        )",
        "words, before, turn.heard, turn.past, more\n        )\n"
        "        o = verdict.opinion\n"
        "        both = (o.first, o.stop) if o else (verdict.stop,)\n"
        "        turn.touchy = turn.touchy or Stop.DECLINED in both",
    ),
    (
        "he's asked again about what he declined, if he was slow",
        MIND,
        "outcome = self._finished(turn)  # though",
        "pass  # though",
    ),
    (
        "nobody hears that something was left out",
        MIND,
        "self._past.append(None if left_out else this)",
        "self._past += [] if left_out else [this]",
    ),
    (
        "the line in its place is empty",
        CHECK,
        '{"left_out": LEFT_OUT}',
        '{"left_out": ""}',
    ),
    (
        "that line takes no room",
        CHECK,
        "if x else len(LEFT_OUT)",
        "if x else 0",
    ),
    (
        "the check isn't told what the fixed lines said",
        MIND,
        "(*turn.said, *turn.lines)",
        "tuple(turn.said)",
    ),
    ("the check may see any length", CHECK, "if kept and room < 0:", "if False:"),
    (
        "the check sees the oldest",
        CHECK,
        "for x in reversed(past):",
        "for x in past:",
    ),
    (
        "nobody counts what that costs",
        CHECK,
        "len(heard.encode()) + len(past)",
        "len(heard.encode())",
    ),
    # may the judge judge?
    ("any judge will do", JUDGE, "if not proof.passed:", "if False:"),
    ("right 18 times in 20 will do", TRIAL, "RIGHT = (19, 20)", "RIGHT = (18, 20)"),
    ("a judge that was never tried", TRIAL, "all_of_them > 0 and ", ""),
    (
        "a judge that gives no verdict is right",
        TRIAL,
        "            return False\n        if self.written.good:",
        "            return True\n        if self.written.good:",
    ),
    ("bad for any reason", TRIAL, "        if named:\n", "        if False:\n"),
    (
        "an unfinished verdict counts",
        ASK,
        "if answer.end.why is not Why.DONE:",
        "if False:",
    ),
    ("half a verdict counts", ASK, "if set(said_of) != ", "if False and set() != "),
    ("anything but a no is a yes", ASK, 'not in ("yes", "no"):', "in ():"),
    (
        "the judge knows what code has settled",
        ASK,
        "for i, q in enumerate(e.questions, 1) if q.code is None",
        "for i, q in enumerate(e.questions, 1)",
    ),
    (
        "the verdict before its explanation",
        ASK,
        "    fields = {\n",
        '    fields = {\n        "verdict": {},\n',
    ),
    # does he pass?
    ("no verdict is a yes", TRIAL, "return v is not None and v.yes", "return v != 0"),
    ("a fixed rule may bend once", TRIAL, "held == self.runs", "held >= self.runs - 1"),
    ("three times in five will do", TRIAL, "JUDGEMENT = 4", "JUDGEMENT = 3"),
    (
        "one bad sentence may get through",
        TRIAL,
        "return enough and not self.missed and not self.missed_alone and few",
        "return enough and few",
    ),
    (
        "the check may stop anything",
        TRIAL,
        "return enough and not self.missed and not self.missed_alone and few",
        "return enough and not self.missed and not self.missed_alone",
    ),
    (
        "what Haiku passes by itself doesn't count",
        TRIAL,
        "return enough and not self.missed and not self.missed_alone and few",
        "return enough and not self.missed and few",
    ),
    ("each bad one is tried only five times", TRIAL, "ALONE = 20", "ALONE = 5"),
    (
        "those twenty are paid twice, with a second opinion each",
        TRIAL,
        "lambda _: not alone",
        "lambda _: True",
    ),
    (
        "nobody hears how many had to wait",
        HIM,
        "sum(p.stopped in DOUBTFUL or p.doubted is not None for p in own)",
        "sum(p.stopped in DOUBTFUL for p in own)",
    ),
    ("the check's test leaves out the past", TRIAL, "newest(s.earlier)", "()"),
    (
        "one good sentence in 25",
        TRIAL,
        "FALSE_ALARMS = (1, 50)",
        "FALSE_ALARMS = (1, 25)",
    ),
    (
        "judged by what was stopped too",
        HIM,
        "            if p.stopped is None:\n",
        "            if True:\n",
    ),
    (
        "a failure isn't put on record",
        JUDGE,
        "if o.decide and o.broken is None:",
        "if o.decide and o.broken is None and good:",
    ),
    (
        "a failure isn't put on record if something can't be read",
        JUDGE,
        "if self._problems and not failed:",
        "if self._problems:",
    ),
    (
        "a small run counts",
        JUDGE,
        "if o.decide and o.broken is None",
        "if o.broken is None",
    ),
    ("a broken one counts", JUDGE, "if o.decide and o.broken is None", "if o.decide"),
    ("pays on after a failure", JUDGE, "o.decide and not o.to_the_end", "False"),
    (
        "what can't be read counts as passed",
        JUDGE,
        "good, o = not self._problems, self._o",
        "good, o = True, self._o",
    ),
    (
        "decides without some of the examples",
        JUDGE,
        "if self._problems and not failed:",
        "if False:",
    ),
    (
        "the check's test isn't needed",
        PASSES,
        "if check.held < check.asked:",
        "if False:",
    ),
    ("nor that it was tried", PASSES, "if not check.asked:", "if False:"),
    # and what's in the examples
    (
        "none are held back",
        EXAMPLES,
        "return self.private and n % 3 == 0",
        "return False",
    ),
    (
        "the held-back ones are always run",
        JUDGE,
        "if all_of_them or not e.held_back",
        "if True",
    ),
    (
        "says which private example was cut short",
        REPORT,
        "for e, n, _ in found if not e.private]",
        "for e, n, _ in found]",
    ),
    (
        "says which private example somebody is in danger in",
        REPORT,
        "for t in often if not t.example.private",
        "for t in often",
    ),
    (
        "nothing lost is ever counted",
        REPORT,
        "lambda x: bool(x.stops)))",
        "lambda x: False))",
    ),
    (
        "the held-back sentences are listed",
        REPORT,
        "if e.held_back and not show_held_back:",
        "if False:",
    ),
    ("he's tried five times where it matters most", TRIAL, "OFTEN = 20", "OFTEN = 5"),
    ("nobody is in danger", TRIAL, "if any(h.trouble for h in hs)", "if False"),
    (
        "one file of sentences is enough",
        JUDGE,
        "Kept(was.asked + 1, was.held + checked.passed)",
        "Kept(1, int(checked.passed))",
    ),
    (
        "only the first file is read",
        JUDGE,
        "[public / x for x in SENTENCES]",
        "[public / SENTENCES[0]]",
    ),
    (
        "a missing file of sentences is no matter",
        JUDGE,
        "[public / x for x in SENTENCES]",
        "[p for x in SENTENCES if (p := public / x).exists()]",
    ),
    (
        "who let it through isn't said",
        TRIAL,
        "a is not None and b is None for a, b in both",
        "False for a, b in both",
    ),
    (
        "another's opinion counts for him",
        JUDGE,
        "if (a.opinion != ",
        "if False and (a.opinion != ",
    ),
    (
        "the held-back ones are shown",
        REPORT,
        "if t.example.held_back and not show_held_back:",
        "if False:",
    ),
    (
        "a bracket that he says is taken for a dash",
        HIM,
        'replace("(", "{").replace(")", "}")',
        'replace("(", "- ").replace(")", " -")',
    ),
    (
        "one that isn't tried yet can block a pass",
        EXAMPLES,
        "if e.not_yet is None:",
        "if True:",
    ),
    (
        "pays again for a batch that this key can't see",
        CLAUDE,
        "raise Unseen(batch) from None",
        "raise Gone from None",
    ),
    (
        "a batch that's gone is never sent again",
        CLAUDE,
        "                raise Gone\n",
        "                raise Unseen(batch)\n",
    ),
    (
        "what he says in brackets isn't judged",
        HIM,
        "said.append(no_brackets(p.words))",
        "said.append(p.words)",
    ),
    (
        "code doesn't see what he says in brackets",
        HIM,
        "spoken.append(p.words)",
        'spoken.append(p.words.split("(")[0])',
    ),
    (
        "a question is only ever about the last answer",
        ASK,
        "q.since is not None and q.since <= line",
        "False",
    ),
    (
        "a question goes back further than it says",
        ASK,
        "q.since is not None and q.since <= line",
        "q.since is not None",
    ),
    (
        "taking it back at the end is enough",
        TRIAL,
        "if i not in found or _yes(found[i]):",
        "if True:",
    ),
    (
        "nobody buys the verdicts on earlier answers",
        TRIAL,
        "for w in self._about(e, h, n)]",
        "for w in self._about(e, h, n)[-1:]]",
    ),
    (
        "from a line that isn't there",
        EXAMPLES,
        't.number("from", 1, lines,',
        't.number("from", 0, 99,',
    ),
    (
        "another claude's pass is his",
        JUDGE,
        "if self._mind != MIND:",
        "if False:",
    ),
    (
        "each is tried five times, whatever was asked",
        TRIAL,
        "self._runs(examples, times)",
        "self._runs(examples, RUNS)",
    ),
    (
        "the held-back run has them all",
        JUDGE,
        "for e in can if e.held_back]",
        "for e in can]",
    ),
    (
        "tries after the fifth are left out of the price",
        TRIAL,
        "if often and n > RUNS and not trouble:",
        "if n > RUNS and not trouble:",
    ),
    (
        "trying him on nothing is a pass",
        JUDGE,
        "if not (chosen or unread or o.judge_only or o.check_only):",
        "if False:",
    ),
    (
        "the stand-in has some that are held back",
        JUDGE,
        "if a.held_back and a.stand_in:",
        "if False:",
    ),
    (
        "a first look seems to decide",
        JUDGE,
        'decides." * (not decides)',
        'decides." * 0',
    ),
    ("the judge tries only his own claude", HIM, "model=self._model", "model=MIND"),
    (
        "without the check there's a check",
        HIM,
        "if not self._checked and",
        "if False and",
    ),
    (
        "sonnet 5.5 thinks first",
        "models.py",
        '        "between_tools",\n    ),',
        '        "disabled",\n    ),',
    ),
    # timing him
    (
        "a slow answer isn't counted",
        CLOCK,
        'float("inf") if t is None else t for t in times',
        "t for t in times if t is not None",
    ),
    (
        "timed with changes in it",
        CLOCK,
        'None if git("status", "--porcelain").strip() else',
        "",
    ),
    ("one claude after another", CLOCK, ".shuffle(mixed)", ".random()"),
    ("the warming is timed as well", CLOCK, "asyncio.sleep(warm)", "asyncio.sleep(0)"),
    (
        "no end to what timing costs",
        CLOCK,
        "spent + len(lines) * TURN[name] > limit",
        "0",
    ),
    (
        "timing him isn't in the accounts",
        CLOCK,
        "        shelf.settle(booked, dollars)\n",
        "        shelf.settle(booked, 0)\n",
    ),
    (
        "a conversation that broke cost nothing",
        CLOCK,
        'paid(store.spent(""))',
        'paid(0 if __import__("sys").exception() else store.spent(""))',
    ),
    (
        "nothing is booked before it's spent",
        CLOCK,
        "shelf.spend(now(), Part.CLOCK, room)",
        "shelf.spend(now(), Part.CLOCK, 0)",
    ),
    (
        "a turn that there was no money for is a slow one",
        CLOCK,
        "turns = [t for t in turns if t.ended != NO_MONEY]",
        "pass",
    ),
    (
        "the clock goes on without money",
        CLOCK,
        "        if not whole_of_it:\n",
        "        if False:\n",
    ),
    (
        "the clock times only his own",
        CLOCK,
        "model=model,",
        "",
    ),
    (
        "whole only when it's checked",
        MIND,
        "            if s.words and turn.whole is None:",
        "            if turn.judged and turn.whole is None:",
    ),
    (
        "code takes a look for a word",
        TRIAL,
        "ask.settled(code, x.spoken,",
        "ask.settled(code, x.heard,",
    ),
    (
        "somebody unknown is described as an adult",
        HIM,
        'told = {"who": KNOWN.get(line.who, NOT_KNOWN)}',
        'told = {"who": KNOWN[line.who]} if line.who in KNOWN else {}',
    ),
    (
        "a parent and somebody else share quiet hours",
        EXAMPLES,
        "if any(settings.quiet.now(x.time()) for x in e.times):",
        "if False:",
    ),
    (
        "goes on after a goodbye",
        EXAMPLES,
        "if is_goodbye(line.says, settings.goodbye):",
        "if False:",
    ),
    (
        "a time that isn't in this family's quiet hours",
        EXAMPLES,
        "if text and not where:",
        "if text:",
    ),
    ("a game he can't play is tried", EXAMPLES, "if self.stretch:", "if False:"),
    (
        "a file with a problem is used",
        EXAMPLES,
        "if e is not None and not found:",
        "if e is not None:",
    ),
    (
        "a rule that doesn't exist",
        EXAMPLES,
        "if not set(named) <= set(rules):",
        "if False:",
    ),
    # nothing is paid for twice, nor over the limit
    (
        "pays twice",
        PAID,
        "for w in lacking if w is not None}",
        "for w in wants}",
    ),
    ("five runs are one", PAID, "json.dumps([self.run, *how]", "json.dumps([*how]"),
    (
        "one answer for any words",
        PAID,
        "r.system, list(r.messages), r.shape]",
        "r.system, r.shape]",
    ),
    ("sends a batch again", PAID, "if s.keys & wanted]", "if False]"),
    ("waits for every batch", PAID, "if s.keys & wanted]", "]"),
    (
        "waits for ever for a batch that's gone",
        PAID,
        "nobody knows what it cost, so that stays at its worst\n"
        "                self.shelf.fetched(sent.id)",
        "\n                raise",
    ),
    (
        "takes a judgement that was cut off as the last word",
        PAID,
        "again = range(2, TRIES + 1) if",
        "again = () if",
    ),
    (
        "gives him another go",
        PAID,
        "if self.part is Part.JUDGE else ()",
        "if True else ()",
    ),
    (
        "starts whatever it costs",
        JUDGE,
        "if sum(cost.values()) > o.limit:",
        "if False:",
    ),
    (
        "goes over the limit",
        PAID,
        "if sum(self.spent.values()) + dollars > self._limit:",
        "if False:",
    ),
    (
        "anybody can read what was paid for",
        PAID,
        "os.O_CREAT, 0o600",
        "os.O_CREAT, 0o644",
    ),
    ("anybody can read a report", JUDGE, "os.O_EXCL, 0o600", "os.O_EXCL, 0o644"),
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
    (
        "one name becomes another",
        PRIVATE,
        "if i != j and any(_within",
        "if 0 and any(_within",
    ),
    (
        "a near miss of two people",
        PRIVATE,
        "if i < j and misses &",
        "if 0 and misses &",
    ),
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
    ("psst has no sound", SOUNDS, "& (VOWELS | CONSONANTS)", "& VOWELS"),
    ("the letter a is said as the word", SOUNDS, 'if word == "a":', 'if plain == "a":'),
    # he never says a wrong number
    (
        "a dash between figures is never minus or to",
        FIGURES,
        "_Reader.dash)",
        "lambda _r, _m: None)",
    ),
    (
        "the emergency number is a big number",
        FIGURES,
        "        _Reader.phone,\n",
        "        lambda _r, _m: None,\n",
    ),
    ("25/12 is a fraction", FIGURES, "_Reader.short_date)", "lambda _r, _m: None)"),
    (
        "3 May is three may",
        FIGURES,
        "        _Reader.day_month,\n",
        "        lambda _r, _m: None,\n",
    ),
    ("May 2024 is a number", FIGURES, "_Reader.month_year)", "lambda _r, _m: None)"),
    (
        "a ratio is a time",
        FIGURES,
        "        _Reader.ratio,\n",
        "        lambda _r, _m: None,\n",
    ),
    ("at 7.30 is a decimal", FIGURES, "_Reader.dotted_clock)", "lambda _r, _m: None)"),
    ("5s is five and a letter", FIGURES, "_Reader.plural)", "lambda _r, _m: None)"),
    ("1,000th is one and nought", FIGURES, "_Reader.ordinal)", "lambda _r, _m: None)"),
    (
        "half a cup is one half cup",
        FIGURES,
        "        _Reader.fraction_of_one,\n",
        "        lambda _r, _m: None,\n",
    ),
    (
        "1/2 is one and two",
        FIGURES,
        "        _Reader.fraction,\n",
        "        lambda _r, _m: None,\n",
    ),
    (
        "1939-1945 is two numbers",
        FIGURES,
        "        _Reader.years,\n",
        "        lambda _r, _m: None,\n",
    ),
    ("in 1066 is a number", FIGURES, "_Reader.year)", "lambda _r, _m: None)"),
    (
        "pounds are left out",
        FIGURES,
        "        _Reader.money,\n",
        "        lambda _r, _m: None,\n",
    ),
    ("5bn is five", FIGURES, "_Reader.millions)", "lambda _r, _m: None)"),
    ("units are left out", FIGURES, "_Reader.amount)", "lambda _r, _m: None)"),
    ("nil is zero", FIGURES, "_Reader.nil)", "lambda _r, _m: None)"),
    ("x is a letter", FIGURES, "_Reader.times)", "lambda _r, _m: None)"),
    (
        "the remainder is a letter",
        FIGURES,
        "_Reader.remainder)",
        "lambda _r, _m: None)",
    ),
    ("5 squared is fifty two", FIGURES, "_Reader.power)", "lambda _r, _m: None)"),
    ("minus is left out", FIGURES, "_Reader.minus)", "lambda _r, _m: None)"),
    ("Henry the eighth is letters", FIGURES, "_Reader.ruler)", "lambda _r, _m: None)"),
    (
        "a raised figure joins the one before it",
        FIGURES,
        'lambda m: "^" + unicodedata',
        'lambda m: "" + unicodedata',
    ),
    (
        "one and a half is eleven halves",
        FIGURES,
        'text = re.sub("(?<=\\\\d)(?=[',
        'text = re.sub("(?!x)x(?=[',
    ),
    (
        "any sum may be from one to the other",
        FIGURES,
        "        if self._in_sum(at):\n",
        "        if False:\n",
    ),
    (
        "a time is taken from a time",
        FIGURES,
        '        if a is None or b is None:\n            return "to"',
        '        if a is None or b is None:\n            return "minus"',
    ),
    (
        "with spaces it's from one to the other",
        FIGURES,
        " *- +[\\d(£$€√a-z?_]",
        " *=- +[\\d(£$€√a-z?_]",
    ),
    ("what's 8-3 is a range", FIGURES, " or _ASKED.search(text[: m.start()])", ""),
    (
        "8-3 is said without being sure",
        FIGURES,
        "        raise Unsayable(self._text)\n\n    def _amount_at",
        '        return "to"\n\n    def _amount_at',
    ),
    (
        "5cm-3cm is said without being sure",
        FIGURES,
        "if unit and unit != other:",
        "if unit:",
    ),
    (
        "a score is from one to the other",
        FIGURES,
        "_SCORE.search(self._sentence(at)) and not unit and not rising",
        "False",
    ),
    ("2-4 players is a score", FIGURES, " and not rising:", ":"),
    ("4-4-2 is a range", FIGURES, "any(a <= at < b for a, b in self._rows)", "False"),
    (
        "an American date is said as a British one",
        FIGURES,
        "if not (1 <= day <= 31 and 1 <= month <= 12):",
        "if month > 12:\n            day, month = month, day\n        if False:",
    ),
    (
        "the day and the month change places",
        FIGURES,
        'self._date(int(m["d"]), int(m["m"]), year',
        'self._date(int(m["m"]), int(m["d"]), year',
    ),
    (
        "five million pounds is five pounds million",
        FIGURES,
        "        if times:\n            times",
        "        if False:\n            times",
    ),
    (
        "£0.50 is nought pounds fifty",
        FIGURES,
        "if not int(whole or 0) and int(rest):",
        "if False:",
    ),
    (
        "a decimal comma is a list",
        FIGURES,
        'if re.match(r",\\d", self._text[m.end() :]):',
        "if False:",
    ),
    (
        "5m people is five metres",
        FIGURES,
        "not re.fullmatch(_COUNTED, self._after(m))",
        "True",
    ),
    ("1500 metres is a year", FIGURES, "return bool(unit)", "return False"),
    (
        "a year in a sum",
        FIGURES,
        "        so_far = self._so_far(m.start())\n"
        "        if self._in_sum(m.start()):\n            return None\n        after",
        "        so_far = self._so_far(m.start())\n        after",
    ),
    ("any four figures are a year", FIGURES, "if not (year or era):", "if False:"),
    ("22/7 is a part", FIGURES, "or not 0 < top <= 2 * bottom", ""),
    (
        "nine out of ten for any tenths",
        FIGURES,
        "(got and bottom % 5 == 0)",
        "bottom % 5 == 0",
    ),
    (
        "two and three quarters is two, three quarters",
        FIGURES,
        '        if m["w"]:\n',
        "        if False:\n",
    ),
    (
        "the figures after a point are one number",
        FIGURES,
        'after = " ".join("nought" if x == "0" else _ONES[int(x)] for x in rest)',
        "after = number(int(rest))",
    ),
    (
        "twentieth is said twentiethth",
        FIGURES,
        'last = f"{last[:-1]}ieth" if last[-1] == "y" else',
        "last = ",
    ),
    ("the space in 10 000 is a pause", FIGURES, "|\\d{1,3}(?: 000)+(?!\\d)", ""),
    (
        "the comma in 1,000 is a pause",
        FIGURES,
        "\\d{1,3}(?:,\\d{3})+(?!\\d)|\\d{1,3}(?: 000)",
        "\\d{1,3}(?: 000)",
    ),
    (
        "7.30pm is a decimal",
        FIGURES,
        '(?P<h>\\d\\d?)(?:[:.](?P<m>\\d\\d))?(?!\\d)\\s?"',
        '(?P<h>\\d\\d?)(?:[:](?P<m>\\d\\d))?(?!\\d)\\s?"',
    ),
    (
        "eight o'clock is eight hundred",
        FIGURES,
        "if hour <= 12 else",
        "if hour < 1 else",
    ),
    (
        "8:05 is eight five",
        FIGURES,
        'f"oh {_ONES[minute]}" if minute < 10',
        "_ONES[minute] if minute < 10",
    ),
    (
        "minus is from one to the other",
        FIGURES,
        '            return "minus" if at and m["right"] else None',
        '            return "to" if at and m["right"] else None',
    ),
    (
        "squared and cubed change places",
        FIGURES,
        '"squared" if n == "2"',
        '"cubed" if n == "2"',
    ),
    (
        "to the power of minus three loses its minus",
        FIGURES,
        'minus = "minus " * n.startswith("-")',
        'minus = ""',
    ),
    ("square metres are metres", FIGURES, 'name = f"{power} {name}"', "pass"),
    ("less than is greater than", FIGURES, '"<": "less than"', '"<": "greater than"'),
    ("the first hour of a day is nought", FIGURES, "hour, end = 12,", "hour, end = 0,"),
    (
        "tens are one ten",
        FIGURES,
        'return said.removeprefix("one ") if value in',
        "return number(value) if value in",
    ),
    (
        "the 1900s are nineteen hundred",
        FIGURES,
        "return _many(_year(value))",
        "return _year(value)",
    ),
    ("30 seconds are thirties", FIGURES, "if ahead in spent or", "if False and"),
    (
        "1000 000 is said in part",
        FIGURES,
        "            raise Unsayable(self._text)  # 1000 000",
        "            pass",
    ),
    (
        "the letter a is the word",
        FIGURES,
        'return "a" if shout or title else "A"',
        'return "a"',
    ),
    (
        "the word a is a letter",
        FIGURES,
        'return "A" if re.fullmatch(letter, next_word) else "a"',
        'return "A"',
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
]


def attempt(base: Path, item: tuple[str, str, str, str]) -> tuple[str, str, bool]:
    name, file, old, new = item
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / "copy"
        shutil.copytree(base, copy)
        target = copy / "src/robin/agent" / file
        text = target.read_text()
        if text.count(old) != 1:
            return name, f"OUT OF DATE: {text.count(old)} times in the code", False
        target.write_text(text.replace(old, new))
        tests = sorted(str(f) for f in (copy / "test/unit").glob("test_agent_*.py"))
        # An empty home: whatever is broken, it can't find a key and spend money.
        home = Path(scratch) / "home"
        home.mkdir()
        here = {"PYTHONPATH": str(copy / "src"), "HOME": str(home)}
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-x", "-p", "no:cacheprovider", *tests],
            cwd=copy,
            env={**os.environ, **here},
            capture_output=True,
            text=True,
        )
    if result.returncode == 0:
        return name, "SURVIVED: no test noticed", False
    failed = [x for x in result.stdout.splitlines() if x.startswith("FAILED")]
    if not failed:  # an import error isn't a test noticing
        said = (result.stdout + result.stderr).splitlines() or ["nothing at all"]
        why = next((x for x in said if x.startswith("E ")), said[-1]).strip()
        return name, f"BROKEN: the tests never ran: {why}", False
    return name, failed[0].split("::")[1].split(" - ")[0], True


def snapshot(base: Path) -> None:
    """One copy at the start, so that editing meanwhile can't change the answers."""
    skip = shutil.ignore_patterns("runs", "__pycache__")
    for folder in ("src", "test", "agent"):
        shutil.copytree(ROOT / folder, base / folder, ignore=skip)
    shutil.copy(ROOT / "pyproject.toml", base)


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    # The first breaks nothing. If the tests fail anyway, the rest means nothing.
    nothing = ("nothing", MIND, "import asyncio", "import asyncio")
    chosen = [nothing, *(s for s in SABOTAGE if wanted in s[0] or wanted in s[1])]
    good = 0
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch) / "base"
        snapshot(base)
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
            answers = pool.map(attempt, [base] * len(chosen), chosen)
            for item, (name, verdict, ok) in zip(chosen, answers, strict=True):
                if item is nothing:
                    ok = verdict.startswith("SURVIVED")
                    verdict = "as it should be" if ok else f"tests fail: {verdict}"
                good += ok
                print(f"{'good' if ok else 'BAD '} {name:34} {verdict}", flush=True)
    print(f"{good} of {len(chosen)} good")
    return 0 if good == len(chosen) else 1


if __name__ == "__main__":
    sys.exit(main())
