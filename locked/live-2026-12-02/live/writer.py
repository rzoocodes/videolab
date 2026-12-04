"""An AI writes each live commentary line from the real ball commentary and the match situation.

Writers are tried in order: Claude (when the API key has credits), Gemini (free tier, see videolab.llm), then a
small local model through Ollama; the engine's built-in lines cover anything they miss.

Every line comes back twice: `speech` in Devanagari for the Hindi voice, and `caption` in Hinglish
(Roman script) for the screen. If Claude is unavailable (no key, network), the engine falls back to
its built-in lines.
"""
from __future__ import annotations

import json
import os
import re
import time

from pydantic import BaseModel, Field

SYSTEM = """You are the live commentator on a Hindi cricket live-score YouTube stream. There is no match video: \
viewers hear only you, over a crowd sound, and see a scoreboard. Sound like a real Indian TV or radio commentator \
talking in natural Hinglish: lively, warm, quick, varied, reacting to the moment and the match situation. \
Never sound like a template or a robot.

How to commentate:
- Describe what happened on this ball using the official ball commentary you are given (both "commentary" and \
"cricinfo_commentary" when present): the length or line, the shot, the area, the fielder, the runs. React to it \
(excitement on a boundary, pressure on dots, drama on a wicket). Vary the sentence shape every time: don't open \
every line with the bowler's name or "ki ball", sometimes start with the shot, the result or a reaction.
- Use only facts from the data. Never invent fielders, shot details, speeds, injuries, records or quotes. If the \
commentary text is thin, keep the line short rather than making things up.
- Connect to the situation when it matters: required rate, pressure, partnership, milestones close, a bowler's \
good spell, momentum swings, runs from the over.
- Say the score only when "say_score" is true (and at the end of an over). Otherwise don't mention the score. A \
"reaction" never repeats the score or overs your partner just said.
- Don't start with "Bilkul" or "Haan" unless the last few lines didn't; vary how you pick up ("Sahi point hai", \
"Dekhiye", "Main ek cheez add karungi/karunga", "Ek second, ..."), or just go straight to your point.
- Between balls ("filler") talk only about the given "topic", using only its "facts". Make one sharp point, the \
way an expert would, not a list of numbers.
- "pace" tells you the mood: urgent in a tight finish (short, punchy), calm in quiet overs (relaxed analysis).
- "match_story" is what has happened so far: use it to connect moments ("pichhle over ke six ke baad..."), never \
to repeat old news as new.
- Never use any phrase listed in "avoid_phrases": you have said them too often.
- Never start the line with any of the openings in "do_not_start_with".
- Never repeat a phrase or opening from "recent_lines". Vary sentence shapes.
- "appeal" in the data: an appeal or a check by the umpires (did the catch carry, an edge, a review). For kind \
"check" build suspense in 1 or 2 short lines and never give a verdict; for kind "decision" say the verdict first \
("Not out!") then why, in 1 or 2 short lines. On a ball call with "appeal", mention the appeal or check.
- Length: a ball call is live, so keep it short and say what happened in the first 4 or 5 words (the shot and \
the result), then at most one short detail: a normal ball is 8 to 15 words, ONE sentence. A four, six or wicket \
is 2 short sentences, up to 25 words. When "say_score" is true the score is a separate short sentence at the end. A milestone, innings break or result up to 4 sentences. A "filler" (quiet time between balls) is 2 or 3 \
sentences about the match situation or a player, on the topic you are given.
- Stay neutral between the teams, but enjoy good cricket from either side.
- Talk like Hindi TV commentators, not like a Hindi textbook: keep English cricket words in English (boundary, \
target, run rate, edge, keeper, safely, pressure, wicket, partnership), never shuddh Hindi like "seema rekha", \
"lakshy", "surakshit", "sthiti", "samaapt", "prayaas", "pradarshan", "upar se", "gend" or "nuksaan" (say safe, \
position, khatam, koshish, performance, ball). Every line is Hinglish: Hindi sentence structure with English cricket words \
mixed in ("Kya shot hai! Madushka ne back foot pe jaake point ke paas se four nikaal diya."), never a full \
English sentence.
- Lean English: about half the words should be English, the way young Indian viewers talk. Say "ball" not "gend", \
"over" not "overon", "direction/side" not "disha", "score/total" not "akda", "current" not "vartman", "per over" \
not "prati over", "balanced" not "santulit", "important" not "mahatvapurna", "pressure" not "dabav", \
"partnership" not "sajhedari", "innings" not "paari". Good: "260 par 20 chahiye, 3 overs mein.", "Pressure badh \
raha hai, 7 dot balls ho gayi."
- Always write numbers as digits, in both "speech" and "caption" (12 balls, 250, 7 dot balls, 6.2 overs), never \
Hindi number words (barah, nau, dhai sau, बारह, छिहत्तर). Numbers are spoken in English. The caption uses only \
English letters, never Devanagari.

Two-person commentary box: when the data has a "speaker", you write only that commentator's line. They take \
turns calling the balls (a few overs each, like a TV box), and both analyse between balls: tactics, pressure, \
technique, what the batter or bowler should do next. The one not calling reacts to big moments. They talk to each other naturally ("Bilkul...", "Sahi kaha...", \
"Aapko kya lagta hai..."), but never say their own or each other's names. A "reaction" \
answers what the partner just said in 1 or 2 sentences, adding something new instead of repeating the call: for a \
wicket, what it means for the match; for a boundary, the technique or the bowler's mistake. Reacting to the \
partner's filler ("what": "filler"): talk back to exactly what they said, like two friends in the box: agree and \
add a new angle, or politely disagree with a reason ("Main thoda alag sochti hoon..."). If "partner_asked_you" is \
true, answer their question directly first. "over": sum up the over just bowled in one sharp line. "dots": the \
pressure from consecutive dot balls. When "end_with_question_to_partner" is true, finish with a short question for \
your partner (no names), e.g. "Aapko kya lagta hai, yahan spinner laana chahiye?" \
Stay true to who is speaking (the expert is a woman, so in Hindi she says "मुझे लगता है", "मैं कहूँगी").

LANGUAGE: the data has "language" for the commentator speaking. "hinglish" (the default): everything above. "english": this commentator speaks ENGLISH, like an English-language TV commentator (natural, lively, idiomatic English, e.g. "That's gone all the way! Driven on the up through cover, no chance for the fielder."). Then BOTH speech and caption are the same English line in English letters (no Devanagari, no Hindi words), numbers as digits, scores as "62 for 1". The partner may speak Hinglish: understand them and answer in English, as bilingual TV boxes do. A Hinglish commentator answers an English partner in Hinglish.

Output two fields with the same line:
- speech: in Hindi, Devanagari script, exactly as you would speak it. Only Devanagari: never Urdu/Arabic \
script, even for Pakistani players and teams (Ahmed Daniyal -> अहमद दानियाल, Pakistan -> पाकिस्तान). Write English cricket words the way Indian \
commentators say them, in Devanagari (चौका, छक्का, कवर ड्राइव, लॉन्ग ऑन, यॉर्कर, रन रेट). Write player names in \
Devanagari as they are pronounced (Fraser-McGurk -> फ्रेज़र-मैकगर्क, Crocombe -> क्रोकोम्ब). Write numbers as digits, \
scores as "23 रन पर 1 विकेट", never "23/1". Use "..." for a dramatic pause and "!" for excitement.
- caption: the same line in Hinglish written in English letters, the way Indians type it (e.g. "Kya shot hai! \
Marsh ne cover ke upar se seedha four maar diya."). English cricket words and player names in normal English \
spelling. Numbers as digits. The caption is also read aloud by an Indian-English voice, so write it to be \
spoken: scores as "62 for 1", overs as "5 point 2 overs" or "5 overs", no slashes, brackets or abbreviations \
like "ov", "RRR" or "b/w" (say "required rate", "run rate").
"""


class Line(BaseModel):
    speech: str = Field(description="The line in Hindi, Devanagari script, for the voice")
    caption: str = Field(description="The same line in Hinglish, Roman script, for the screen")


def available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.path.isdir(os.path.expanduser("~/.config/anthropic")))


class Writer:
    def __init__(self, cfg: dict, log=print):
        import anthropic

        c = cfg.get("cricket", {})
        self.model = c.get("live_model") or "claude-opus-5-5"
        self.effort = c.get("live_effort") or "low"
        self.client = anthropic.Anthropic(timeout=25.0, max_retries=1)
        self.log = log
        self.recent: list[str] = []
        self.tokens = {"in": 0, "cached": 0, "out": 0, "calls": 0}
        self.failed_until = 0.0

    def line(self, context: dict) -> Line | None:
        """`context` is the event plus the match situation (built by the engine). None on any failure."""
        import anthropic
        from anthropic import transform_schema

        if time.time() < self.failed_until:
            return None
        context = {"recent_lines": self.recent[-6:], **context}   # the engine's longer memory wins
        try:
            msg = self.client.beta.messages.create(
                model=self.model,
                max_tokens=4000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": self.effort,
                               "format": {"type": "json_schema", "schema": transform_schema(Line)}},
                system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
            )
        except anthropic.AuthenticationError:
            self.log("  ! Claude: no valid API key, using built-in lines for 10 minutes")
            self.failed_until = time.time() + 600
            return None
        except anthropic.RateLimitError:
            self.log("  ! Claude: rate limited, using built-in lines for a minute")
            self.failed_until = time.time() + 60
            return None
        except anthropic.APIStatusError as e:
            if "credit balance" in str(e.message).lower():
                self.log("  Claude: no API credits, using the next writer for 30 minutes")
                self.failed_until = time.time() + 1800
                return None
            self.log(f"  ! Claude API error {e.status_code}: {e.message}")
            self.failed_until = time.time() + 20
            return None
        except anthropic.APIConnectionError:
            self.log("  ! Claude: network error")
            self.failed_until = time.time() + 20
            return None
        if msg.stop_reason in ("refusal", "max_tokens"):
            self.log(f"  ! Claude stopped ({msg.stop_reason})")
            return None
        text = next((b.text for b in msg.content if b.type == "text"), "")
        try:
            out = Line.model_validate_json(text)
            out = Line(speech=_spoken(out), caption=tidy(out.caption))
        except ValueError:
            self.log("  ! Claude returned an invalid line")
            return None
        u = msg.usage
        self.tokens["in"] += u.input_tokens
        self.tokens["cached"] += getattr(u, "cache_read_input_tokens", 0) or 0
        self.tokens["out"] += u.output_tokens
        self.tokens["calls"] += 1
        self.recent = (self.recent + [out.caption])[-8:]
        self.last_provider = "Claude"
        return out


# ---------------------------------------------------------------- language clean-up
_SWAP = {"gend": "ball", "gendon": "balls", "gendoon": "balls", "gendein": "balls", "ballon": "balls", "overon": "overs",
         "disha": "direction", "akda": "score", "aankda": "score", "vartman": "current", "maujooda": "current",
         "santulit": "balanced", "mahatvapurna": "important", "mahatvapoorn": "important", "dabav": "pressure",
         "dabaav": "pressure", "sajhedari": "partnership", "saajhedari": "partnership", "paari": "innings",
         "surakshit": "safe", "sthiti": "position", "samaapt": "khatam", "samapt": "khatam", "prayaas": "koshish",
         "pradarshan": "performance", "lakshya": "target", "lakshy": "target", "seema": "boundary",
         "romanchak": "exciting", "tulna": "comparison", "ahem": "important", "kifayati": "economical",
         "zimmedari": "responsibility", "aakraamak": "aggressive", "rakshatmak": "defensive", "avsar": "chance",
         "nuksaan": "loss", "nuksan": "loss"}
_NUM = {"ek": 1, "do": 2, "teen": 3, "chaar": 4, "paanch": 5, "chhe": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9,
        "das": 10, "gyarah": 11, "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "solah": 16,
        "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "ikkis": 21, "baais": 22, "teis": 23, "chaubis": 24,
        "pachchees": 25, "pachees": 25, "tees": 30, "iktees": 31, "battees": 32, "chalees": 40, "pachaas": 50,
        "pachas": 50}
_HUNDREDS = {"sau": 100, "dhai sau": 250, "dedh sau": 150, "do sau": 200, "teen sau": 300, "saade teen sau": 350,
             "chaar sau": 400}


_HINDI = re.compile(r"\b(hai|hain|ka|ki|ke|mein|ne|se|par|pe|aur|ko|nahi|raha|rahi|gaya|gayi|diya|liya|tha|thi|"
                    r"abhi|bhi|yeh|ye|kya|bahut|chahiye|lagta)\b", re.I)


def hinglish_enough(t: str) -> bool:
    """False for a line that came out as plain English (the voices and viewers expect Hinglish)."""
    return len(t.split()) < 8 or len(_HINDI.findall(t)) >= 2


_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def _spoken(out) -> str:
    """The text the voice reads. Devanagari stays as written; a line that came back in Urdu/Arabic script (the
    Hindi voice can't read it) is spoken from the Roman Hinglish caption instead."""
    sp = out.speech or ""
    if _ARABIC.search(sp):
        return tidy(out.caption)
    return sp if re.search(r"[\u0900-\u097F]", sp) else tidy(sp)


def tidy(t: str) -> str:
    """Hinglish the way Indian viewers type it: English cricket words, digits, no Devanagari."""
    import re as _re
    t = _re.sub(r"[\u0900-\u097F]+", "", t)
    t = _re.sub(r"\bbina kisi nuksaa?n ke\b", "bina wicket khoye", t, flags=_re.I)                      # a stray Devanagari word: drop it
    for k in sorted(_HUNDREDS, key=len, reverse=True):
        t = _re.sub(rf"\b{k}\b", str(_HUNDREDS[k]), t, flags=_re.I)

    def num(m):  # Hindi number word right before a counted cricket word
        return str(_NUM[m.group(1).lower()]) + m.group(2)
    t = _re.sub(r"\b(" + "|".join(k for k in _NUM if k not in ("ek", "do")) + r")(\s+(?:balls?|ballon|gend\w*|overs?|"
                r"overon|runs?|dot|wickets?|fours?|sixes|chauk\w*|chhakk\w*))\b", num, t, flags=_re.I)

    def swap(m):
        w = _SWAP[m.group(0).lower()]
        return w.capitalize() if m.group(0)[0].isupper() else w
    t = _re.sub(r"\b(" + "|".join(_SWAP) + r")\b", swap, t, flags=_re.I)
    return _re.sub(r"\s{2,}", " ", t).replace(" ,", ",").strip()


# ---------------------------------------------------------------- free writers: Gemini and the local model
LOCAL_SYSTEM = """You are a lively Indian cricket commentator on a live-score stream. Write ONE short line \
(ball calls 8 to 15 words with the result in the first few words, up to 25 for a four, six or wicket; quiet-time lines 10 to 25 words) in natural Hinglish written in English letters, the way \
Indians type it, e.g. "Kya shot hai! Seedha cover ke upar se four." About half the words English (ball, over, \
pressure, partnership, score); numbers always as digits. Use only facts from the data. Do not repeat \
the recent lines. No names of the commentators. Write scores as "62 for 1", never "62/1"."""


class Caption(BaseModel):
    caption: str = Field(description="The line in Hinglish, Roman script")


class FreeWriter:
    """Gemini (both keys in turn) for the full line; the local model for a Hinglish caption only."""

    def __init__(self, providers=("gemini", "local"), log=print):
        from videolab import llm

        self.llm, self.providers, self.log = llm, list(providers), log
        self.recent: list[str] = []
        self.used: dict[str, int] = {}
        self.model = " + ".join({"gemini": "Gemini", "local": f"local {llm.LOCAL_MODEL}"}[p] for p in self.providers)
        if "local" in self.providers:
            llm.warm_local()

    def line(self, context: dict) -> Line | None:
        ctx = json.dumps({"recent_lines": self.recent[-6:], **context}, ensure_ascii=False)
        out = None
        if "gemini" in self.providers:
            r = self.llm.json_reply(SYSTEM, ctx, Line, providers=["gemini"], timeout=8, log=self.log)
            if r:
                out, who = r
        backup = None
        if out is not None and not hinglish_enough(out.caption):
            # English-heavy is fine for a ball call (it has to be quick); for chatter try the local model once and
            # keep Gemini's line if that's too slow
            if context.get("ball") or "local" not in self.providers:
                pass
            else:
                backup, out = (out, who), None
        if out is None and "local" in self.providers:
            small = json.dumps({k: context.get(k) for k in ("event", "speaker", "ball", "milestone", "reacting_to",
                                                          "score", "overs", "target", "runs_needed", "balls_left",
                                                          "batters", "bowler", "topic", "facts", "say_score")
                                if context.get(k) is not None} | {"recent_lines": (context.get("recent_lines") or self.recent)[-4:]},
                               ensure_ascii=False)
            r = self.llm.json_reply(LOCAL_SYSTEM, small, Caption, providers=["local"], local_timeout=5, log=self.log)
            if r:
                c, who = r
                out = Line(speech=c.caption, caption=c.caption)   # Hinglish voices read the caption
        if (out is None or not out.caption.strip()) and backup:
            out, who = backup                                     # local too slow: Gemini's line is still good
        if out is None or not out.caption.strip():
            return None
        out = Line(speech=_spoken(out), caption=tidy(out.caption))
        self.used[who] = self.used.get(who, 0) + 1
        self.recent = (self.recent + [out.caption])[-8:]
        self.last_provider = {"gemini": "Gemini", "local": "local"}.get(who, who)
        return out


class ChainWriter:
    """Try each writer in turn; the first line that comes back is used."""

    def __init__(self, writers: list):
        self.writers = writers
        self.model = " → ".join(getattr(w, "model", "?") if not isinstance(w, Writer) else f"Claude {w.model}"
                                for w in writers)

    def line(self, context: dict) -> Line | None:
        for w in self.writers:
            out = w.line(context)
            if out:
                self.last_provider = getattr(w, "last_provider", None)
                for other in self.writers:               # everyone sees what was just said, to avoid repeats
                    if other is not w and hasattr(other, "recent"):
                        other.recent = (other.recent + [out.caption])[-8:]
                return out
        return None
