"""Read Cricbuzz-style English ball commentary ("Starc to Kohli, FOUR, full and wide, driven through extra cover")
and pull out what the Hindi commentator should say: the line/length, the shot, and where the ball went, plus a
direction for the field animation.

Directions are angles on the stream page's ground, seen from behind the bowler for a right-hander:
0 = square on the leg side (screen right), pi/2 = straight back past the bowler, pi = square on the off side.
The feed does not say if the batter is left-handed, so left-handers are drawn as mirrored right-handers.
"""
from __future__ import annotations

import math
import re

PI = math.pi

# (pattern, Hindi, angle, deep by default, fixed fielder on the page)
POSITIONS = [
    (r"third[- ]man", "थर्ड मैन", PI + 0.95, True, None),
    (r"short fine leg", "शॉर्ट फाइन लेग", -PI / 2 + 0.45, False, None),
    (r"fine[- ]leg", "फाइन लेग", -PI / 2 + 0.45, True, None),
    (r"backward square(?:[- ]leg)?", "बैकवर्ड स्क्वेयर लेग", -0.45, False, None),
    (r"short leg", "शॉर्ट लेग", -0.1, False, None),
    (r"square[- ]leg", "स्क्वेयर लेग", -0.15, False, None),
    (r"cow corner", "काउ कॉर्नर", 0.75, True, None),
    (r"mid[- ]?wicket", "मिडविकेट", 0.45, False, None),
    (r"long[- ]on", "लॉन्ग ऑन", PI / 2 - 0.25, True, None),
    (r"mid[- ]on", "मिड ऑन", PI / 2 - 0.35, False, None),
    (r"long[- ]off", "लॉन्ग ऑफ", PI / 2 + 0.25, True, None),
    (r"mid[- ]off", "मिड ऑफ", PI / 2 + 0.35, False, None),
    (r"extra[- ]cover", "एक्स्ट्रा कवर", PI / 2 + 0.75, False, None),
    (r"cover", "कवर", PI - 0.55, False, None),
    (r"backward point", "बैकवर्ड पॉइंट", PI + 0.3, False, None),
    (r"point", "पॉइंट", PI + 0.05, False, None),
    (r"gully", "गली", None, False, "gully"),
    (r"slips?\b", "स्लिप", None, False, "slip1"),
    (r"(?:wicket-?)?keeper", "विकेटकीपर", None, False, "keeper"),
    (r"(?:through|into|towards|to) the off[- ]side", "ऑफ साइड", PI - 0.35, False, None),
    (r"(?:through|into|towards|to) the (?:leg|on)[- ]side", "लेग साइड", 0.3, False, None),
    (r"(?:straight|down the ground|back past the bowler|back to the bowler|bowler's left|bowler's right)",
     "सीधे सामने", PI / 2, False, None),
]
_POS = [(re.compile(r"\b(deep |short )?" + p, re.I), hi, a, deep, fixed) for p, hi, a, deep, fixed in POSITIONS]

# (pattern, Hindi template); {bat} is the batter, {w} is "<position> की तरफ़ " or ""
SHOTS = [
    (r"\b(?:beaten|beats|misses|missed|plays and misses|swing and a miss)\b", "{bat} बीट हो गए"),
    (r"\b(?:slog[- ]?swe(?:pt|eps?)|reverse[- ]swe(?:pt|eps?)|swe(?:pt|eps?))\b", "{bat} ने {w}स्वीप किया"),
    (r"\b(?:lofts?|lofted|slogs?|slogged|heaves?|heaved|smash(?:es|ed)?|launch(?:es|ed)?|tonks?|tonked)\b",
     "{bat} ने {w}बड़ा शॉट खेला"),
    (r"\b(?:edged|edges?|nicks?|nicked|outside edge|inside edge|thick edge)\b", "{bat} के बल्ले का किनारा लगा{e}"),
    (r"\b(?:drives?|driven|drove)\b", "{bat} ने {w}ड्राइव किया"),
    (r"\b(?:pull(?:s|ed)?|hooks?|hooked)\b", "{bat} ने {w}पुल किया"),
    (r"\b(?:cuts?|upper[- ]cut)\b", "{bat} ने {w}कट किया"),
    (r"\b(?:flicks?|flicked|clips?|clipped|whips?|whipped)\b", "{bat} ने {w}फ्लिक किया"),
    (r"\b(?:glances?|glanced|tucks?|tucked|nudges?|nudged|works?|worked)\b", "{bat} ने {w}हल्के से खेला"),
    (r"\b(?:punch(?:es|ed)?)\b", "{bat} ने {w}पंच किया"),
    (r"\b(?:dabs?|dabbed|steers?|steered|guides?|guided|runs it down)\b", "{bat} ने {w}गाइड किया"),
    (r"\b(?:push(?:es|ed)?|taps?|tapped|nurdles?|nurdled)\b", "{bat} ने {w}पुश किया"),
    (r"\b(?:defends?|defended|blocks?|blocked|solid defence|kept out)\b", "{bat} ने {w}डिफेंड किया"),
    (r"\b(?:leaves?|left alone|shoulders arms|lets it go)\b", "{bat} ने गेंद को छोड़ दिया"),
]
_SHOTS = [(re.compile(p, re.I), t) for p, t in SHOTS]

LENGTHS = [
    (r"\byorker", "यॉर्कर"), (r"\bfull[- ]toss", "फुल टॉस"), (r"\bbouncer|\bbumper", "बाउंसर"),
    (r"\bshort of (?:a )?(?:good )?length|\bback of a length|\bhard length", "शॉर्ट ऑफ़ लेंथ"),
    (r"\bshort(?:er)?\b(?! (?:fine|leg|third|cover|mid))", "छोटी लेंथ"), (r"\bgood length|\bon a length|\blength ball", "गुड लेंथ"),
    (r"\bfull(?:er)?\b(?! toss)", "फुल लेंथ"),
]
LINES = [
    (r"\b(?:wide )?outside off|\bwide of off|\baway from the body|\bwide and full|\bfull and wide", "ऑफ स्टंप के बाहर"),
    (r"\bon the pads|\bleg[- ]stump|\bdown (?:the )?leg|\bdrifting in", "लेग स्टंप पर"),
    (r"\bon middle|\bmiddle stump|\bat the stumps", "स्टंप्स पर"), (r"\bon off\b|\boff[- ]stump", "ऑफ स्टंप पर"),
]
TYPES = [(r"\bgoogly|\bwrong'?un", "गुगली"), (r"\bslower (?:one|ball)|\boff[- ]?cutter|\bknuckle", "धीमी रफ़्तार"),
         (r"\btossed up|\bflighted|\bloopy", "हवा में फ्लाइट"), (r"\bcarrom", "कैरम बॉल")]


def _first(table, text):
    for p, hi in table:
        if re.search(p, text, re.I):
            return hi
    return None


def parse(details: str | None) -> dict:
    """-> {delivery, where, deep, angle, pos, shot}; any of them may be missing."""
    text = str(details or "")
    # Cricbuzz starts with "Bowler to Batter, RESULT," : drop that so names never match a field position
    text = re.sub(r"^\s*[A-Za-z .'-]{2,40}? to [A-Za-z .'-]{2,40}?,\s*", "", text, count=1)
    text = re.sub(r"^(?:no run|\d+ runs?|four|six|wide|no ball|\d* ?(?:wides?|byes?|leg byes?)|out)\b[^,]{0,20},\s*", "",
                  text, count=1, flags=re.I)
    out: dict = {}
    bits = [b for b in (_first(TYPES, text), _first(LINES, text), _first(LENGTHS, text)) if b]
    if bits:
        out["delivery"] = ", ".join(dict.fromkeys(bits))
    best = None
    for rx, hi, a, deep, fixed in _POS:
        m = rx.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), m.group(1), hi, a, deep, fixed)
    if best:
        _, mod, hi, a, deep, fixed = best
        mod = (mod or "").strip().lower()
        if mod == "deep":
            deep, hi = True, "डीप " + hi
        elif mod == "short" and not hi.startswith("शॉर्ट"):
            deep, hi = False, "शॉर्ट " + hi
        out.update(where=hi, deep=deep)
        if a is not None:
            out["angle"] = round(a, 3)
        if fixed:
            out["pos"] = fixed
    for rx, tmpl in _SHOTS:
        if rx.search(text):
            out["shot"] = tmpl
            break
    return out


def action(p: dict, bat: str) -> str:
    """The batter's part of the sentence, e.g. 'विराट कोहली ने कवर की तरफ़ ड्राइव किया'."""
    where = p.get("where")
    w = f"{where} की तरफ़ " if where else ""
    e = f", गेंद {where} की तरफ़" if where else ""
    if p.get("shot"):
        return p["shot"].format(bat=bat, w=w, e=e)
    if where:
        return f"गेंद {where} की तरफ़ गई"
    return ""


def direction(p: dict) -> dict | None:
    """What the stream page needs to send the ball the right way."""
    if "angle" not in p and "pos" not in p:
        return None
    return {k: p[k] for k in ("angle", "deep", "pos") if k in p}
