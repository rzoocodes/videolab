"""Built-in commentary lines in Hinglish (Roman script), used when Claude is not writing the lines.

They are shown as the caption and read aloud by the Indian-English voices (Prabhat, Neerja), which pronounce
player names in their normal English spelling. Numbers stay digits ("82 for 2"), the way they are spoken.
"""
from __future__ import annotations

import random
import re


def _int(x):
    try:
        return int(str(x).strip())
    except (TypeError, ValueError):
        return None


def _overs(o) -> str:
    """'2.3' -> '2 overs aur 3 balls', '0.5' -> '5 balls', '1' -> '1 over'"""
    whole, _, b = str(o or "0").partition(".")
    w, b = int(whole or 0), int(b or 0)
    ov = f"{w} {'over' if w == 1 else 'overs'}" if w else ""
    bl = f"{b} {'ball' if b == 1 else 'balls'}" if b else ""
    return " aur ".join(x for x in (ov, bl) if x) or "0 balls"


def _rate(x) -> str:
    try:
        return f"{float(x):.1f}".replace(".0", "")
    except (TypeError, ValueError):
        return ""


def score_line(snap: dict, parse_score) -> str:
    s = parse_score(snap.get("score"))
    if not s:
        return ""
    team = snap.get("batting_team") or snap.get("batting_team_short_name") or ""
    ov = f"{s[2]} overs" if "." not in s[2] else f"{s[2].replace('.', ' point ')} overs"
    return f"{team + ' ' if team else 'Score '}{s[0]} for {s[1]}, {ov} ke baad."


def chase(snap: dict) -> str:
    need = snap.get("runs_required")
    m = re.search(r"(\d+)\s+balls?", str(snap.get("status") or ""))
    if not need:
        return ""
    return f"Jeet ke liye {int(need)} runs chahiye" + (f", {m.group(1)} balls mein." if m else ".")


def detail(b: dict) -> str:
    """The descriptive part of Cricbuzz's English text: 'full and wide, driven through cover'."""
    parts = [p.strip() for p in str(b.get("details") or "").split(",")]
    if parts and " to " in parts[0]:
        parts = parts[1:]
    if parts and re.fullmatch(r"(no run|\d+ runs?|four|six|wide|no ball|byes?|leg ?byes?|out|.*\bout\b.*)",
                              parts[0], re.I):
        parts = parts[1:]
    text = re.sub(r"^[A-Z]\s+", "", ", ".join(parts))
    text = re.split(r"(?<=[a-z])\.\s", text)[-1] if re.search(r"\b\d+ for [A-Z]", text) else text
    text = re.split(r"\.\s", text)[0]  # first sentence only
    keep, n = [], 0
    for clause in text.split(","):
        w = clause.split()
        if keep and n + len(w) > 14:
            break
        keep.append(clause.strip())
        n += len(w)
    keep = [c for c in keep if c and not re.search(r"\b(best|career|record|milestone|fifty|hundred)\b", c, re.I)]
    out = ", ".join(keep).rstrip(" .,!")
    return re.sub(r"!+", "", out) if len(out.split()) <= 18 else ""


_last: dict[str, list[str]] = {}


def _fresh(kind: str, options: list[str]) -> str:
    """A random wording that wasn't used in the last few lines of the same kind."""
    used = _last.setdefault(kind, [])
    pool = [o for o in options if o not in used] or options
    pick = random.choice(pool)
    _last[kind] = (used + [pick])[-max(1, len(options) // 2):]
    return pick


def head(b: dict) -> str:
    _, n = divmod(round(float(b.get("ball_number") or 0) * 10), 10)
    bw = b.get("bowler") or ""
    if n == 1:
        return f"Naya over, bowling par {bw}. Pehli ball"
    return _fresh("head", ["{bw} ki ball", "{bw} ne ball daali", "{bw} ki agli ball", "Ab {bw}", "{bw} phir se",
                           "Gend {bw} ke haath se", "{bw} aate hue", "Is baar {bw}", "{bw} ki taraf se"]).format(bw=bw)


def ball(e: dict, snap: dict, parse_score) -> str:
    k, b = e["kind"], e.get("ball") or {}
    bat, bw = b.get("batsman") or "", b.get("bowler") or ""
    h, d = head(b), detail(b)
    dd = f", {d}" if d else ""
    n = b.get("runs") or 0
    if k == "four":
        line = _fresh("four", [f"FOUR! {h}{dd}... ball boundary ke paar, chaar run!",
                              f"Shaandaar shot! {h}{dd}, aur {bat} ko mil gaya chauka!",
                              f"{h}{dd}... gap mil gaya, aur ye raha FOUR!",
                              f"Chauka! {h}{dd}. Fielder bas dekhta reh gaya.",
                              f"{h}{dd}, aur {bat} ne boundary dhoondh li! Chaar run.",
                              f"Kya timing! {h}{dd}, seedha rope tak."])
    elif k == "six":
        line = _fresh("six", [f"SIX! {h}{dd}... ball seedha stands mein!",
                              f"Bada shot! {h}{dd}, aur ye gaya chhakka! {bat} poori lay mein.",
                              f"{h}{dd}... aasmaan chhoota SIX! Kya maara hai {bat} ne!",
                              f"Chhakka! {h}{dd}. Crowd khade ho gaye!",
                              f"{h}{dd}, aur ye ball gayi seedha bahar! {bat} ka zabardast six."])
    elif k == "extra":
        t = next(iter(b.get("extras") or {"wide": 1}))
        line = f"{h}. " + {"wide": "Wide ball, ek extra run.", "noball": "No ball! Extra run, aur free hit aayega.",
                           "legbyes": "Leg bye ke runs mil gaye.", "byes": "Byes ke runs."}.get(t, "Extra run.")
    elif k == "runs":
        done = _fresh("runs2", [f"{n} runs mil gaye.", f"daud kar {n} runs poore kiye.", f"{n} runs aur jud gaye.",
                                f"tezi se daud kar {n} le liye.", f"achhi running, {n} runs."]) \
            if n > 1 else _fresh("runs1", ["ek run milega.", "ek run, strike badal gayi.", "single lekar strike rotate.",
                                           "ek run aur strike doosre end par.", "aaram se ek run.", "single, aur score board chalta raha."])
        line = f"{h}{dd}, {done}"
    else:
        line = f"{h}{dd}. " + _fresh("dot", ["Koi run nahi.", "Dot ball.", "Run ka koi mauka nahi.",
                                             f"Badhiya ball {bw} ki, koi run nahi.", "Khaali gayi ye ball.",
                                             "Bowler ki jeet, ek aur dot.", "Scoreboard ruka hua.", "Batter ko koi gap nahi mila.",
                                             "Kasi hui gendbaazi.", "Ek aur dot ball, pressure badh raha hai."])
    s = parse_score(snap.get("score"))
    if s and e.get("say_score", random.random() < 0.5):
        line += " " + _fresh("score", ["Score {r} for {w}.", "Ab {r} for {w}.", "{r} for {w} ho gaya.",
                                       "Scoreboard par {r} for {w}."]).format(r=s[0], w=s[1])
    return re.sub(r"\s+", " ", line).strip()


def wicket(e: dict, snap: dict, parse_score) -> str:
    b = e.get("ball") or {}
    bat, bw = b.get("batsman") or "", b.get("bowler") or ""
    d = detail(b)
    how = ""
    det = str(b.get("details") or "")
    m = re.search(r"caught by ([A-Za-z .'-]+?)(?:!|$|\s{2})", det, re.I)
    if m:
        how = f"{m.group(1).strip()} ne catch pakad liya."
    elif re.search(r"\bbowled\b", det, re.I):
        how = "Bowled! Gilliyan bikhar gayi."
    elif re.search(r"\blbw\b", det, re.I):
        how = "LBW! Umpire ne ungli utha di."
    elif re.search(r"run out", det, re.I):
        how = "Run out!"
    elif re.search(r"stumped", det, re.I):
        how = "Stumped!"
    first = random.choice([f"OUT! {head(b)}{', ' + d if d else ''}... aur {bat} ko jaana hoga!",
                           f"Wicket! Bada jhatka, {bat} out. {bw} ko mil gaya wicket.",
                           f"Aur ye gaya! {bw} ne {bat} ko pavilion bhej diya."])
    return re.sub(r"\s+", " ", f"{first} {how} {score_line(snap, parse_score)}").strip()


def line(eng, e: dict, snap: dict) -> str:
    from .engine import parse_score

    k = e["kind"]
    if k in ("four", "six", "dot", "runs", "extra"):
        return ball(e, snap, parse_score)
    if k == "wicket":
        return wicket(e, snap, parse_score)
    sc, ch = score_line(snap, parse_score), chase(snap)
    if k == "milestone":
        what = "fifty" if e["mark"] == 50 else "century" if e["mark"] == 100 else f"{e['mark']} runs"
        balls = f", sirf {e['balls']} balls mein" if e.get("balls") else ""
        return f"{e['name']} ki {what} poori{balls}! Kya innings khel rahe hain."
    if k == "over":
        runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in eng.balls.values()
                   if x.get("innings") == snap.get("current_innings") and int(float(x["ball_number"])) == e["over"] - 1)
        return f"Over khatam. Is over se {runs} runs aaye. {sc} {ch}".strip()
    if k == "innings":
        return f"Innings badal gayi hai. {sc} {ch}".strip()
    if k == "result":
        st = re.sub(r"\bwkts?\b", "wickets", e.get("status") or "")
        return f"Match khatam! {st}. Dekhne ke liye shukriya, channel ko subscribe zaroor karein."
    if k == "status":
        return f"Khel abhi ruka hua hai. {sc}".strip()
    if k == "welcome":
        return f"Namaskar, live cricket mein aapka swagat hai! {sc} {ch}".strip()
    if k == "summary":
        bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")][:2]
        who = " aur ".join(f"{p['name']} {_int(p.get('score')) or 0}" for p in bats)
        return f"{sc} {ch} Crease par hain {who}.".strip() if who else sc
    return ""


# ---- fillers, same topics and order as the Hindi ones in the engine
def filler(eng, name: str, snap: dict) -> str:
    from .engine import parse_score

    if name == "_f_score":
        sc = score_line(snap, parse_score)
        return (random.choice(["Score ki baat karein to ", "Ek nazar score par, ", ""]) + sc) if sc else ""
    if name == "_f_batters":
        bats = [p for p in snap.get("batsmen") or [] if p.get("name") not in (None, "unknown")][:2]
        parts = []
        for p in bats:
            r, bl = _int(p.get("score")), _int(p.get("balls"))
            if r is None:
                continue
            parts.append(f"{p['name']} {r} {'run' if r == 1 else 'runs'} par" +
                         (f", {bl} {'ball' if bl == 1 else 'balls'} khel kar" if bl else ""))
        return ("Crease par maujood batters ki baat karein, to " + ". Aur ".join(parts) + ".") if parts else ""
    if name == "_f_target":
        ch = chase(snap)
        if ch:
            rrr = snap.get("required_run_rate")
            return ch + (f" Required rate {_rate(rrr)} ka." if _rate(rrr) else "")
        return ""
    if name == "_f_bowler":
        bw = [p for p in snap.get("bowlers") or [] if p.get("name") not in (None, "unknown")]
        if not bw or _int(bw[0].get("runs")) is None:
            return ""
        p = bw[0]
        w = _int(p.get("wicket"))
        return f"Bowling kar rahe hain {p['name']}, {_overs(p.get('overs'))} mein {_int(p.get('runs'))} runs dekar " + \
            (f"{w} {'wicket' if w == 1 else 'wickets'}." if w else "abhi tak koi wicket nahi.")
    if name == "_f_partnership":
        inn = snap.get("current_innings")
        cur = sorted((x for x in eng.balls.values() if x.get("innings") == inn), key=lambda x: x["ball_number"])
        last = max((i for i, x in enumerate(cur) if x.get("is_wicket")), default=None)
        if last is None:
            return ""
        after = cur[last + 1:]
        runs = sum((x.get("runs") or 0) + sum((x.get("extras") or {}).values()) for x in after)
        legal = sum(1 for x in after if not x.get("extras"))
        return f"Is partnership mein ab tak {runs} runs jud chuke hain, {legal} balls mein." if legal >= 6 else ""
    if name == "_f_rate":
        crr = _rate(snap.get("crr"))
        return f"Current run rate {crr} ka chal raha hai." if crr else ""
    return ""


# ---- two-person box: the expert's reactions, and commentators talking to each other
REACT = {
    "over": [("", "Ye over bowler ke naam raha, lines bilkul tight thi."),
             ("", "Is over mein batters ne achha rotate kiya, pressure nahi banne diya."),
             ("", "Captain ko ab field mein thoda badlaav sochna chahiye."),
             ("", "Agle over mein dekhna hoga ki batting team gear badalti hai ya nahi."),
             ("", "Over achha raha, lekin ek loose ball ne thoda nuksaan kar diya."),
             ("", "Is tarah ke overs se hi match ka balance shift hota hai.")],
    "dots": [("", "Dot balls ka pressure ban raha hai. Ab batter kuch alag try karega."),
             ("", "Lagatar dots! Batter ko strike rotate karne ka raasta dhoondhna hoga."),
             ("", "Bowler ne apni line pakad li hai, run nikalna mushkil ho gaya hai."),
             ("", "Aise hi dots ke baad galti hoti hai, fielders alert rahein.")],
    "six": [("क्या शॉट था! पूरी ताकत से मारा, गेंद अभी भी हवा में होगी।", "Kya shot tha! Poori taakat se maara, ball abhi bhi hawa mein hogi."),
            ("बिल्कुल, ऐसे शॉट्स से ही मैच का रुख बदलता है।", "Bilkul, aise shots se hi match ka rukh badalta hai."),
            ("वाह! टाइमिंग देखिए, बिल्कुल बीच बल्ले से।", "Wah! Timing dekhiye, bilkul beech balle se.")],
    "four": [("बहुत खूबसूरत शॉट, गैप को अच्छे से पढ़ा।", "Bahut khoobsurat shot, gap ko achhe se padha."),
             ("हाँ, फील्डर के पास कोई मौका ही नहीं था।", "Haan, fielder ke paas koi mauka hi nahi tha."),
             ("ये रन रेट के लिए बहुत ज़रूरी चौका था।", "Ye run rate ke liye bahut zaroori chauka tha.")],
    "wicket": [("बड़ा विकेट है ये! अब नए बल्लेबाज़ पर दबाव होगा।", "Bada wicket hai ye! Ab naye batter par pressure hoga."),
               ("गेंदबाज़ ने प्लान के साथ फंसाया, ज़बरदस्त गेंदबाज़ी।", "Bowler ne plan ke saath phansaya, zabardast bowling."),
               ("इस विकेट से मैच में नया मोड़ आ सकता है।", "Is wicket se match mein naya mod aa sakta hai.")],
    "milestone": [("शानदार पारी! धैर्य और आक्रमण, दोनों दिखाए।", "Shaandaar innings! Dhairya aur aakraman, dono dikhaye."),
                  ("तालियाँ बनती हैं! क्या बल्लेबाज़ी हो रही है।", "Taaliyan banti hain! Kya batting ho rahi hai.")],
    "welcome": [("शुक्रिया! बहुत रोमांचक मुकाबला चल रहा है, चलिए हर गेंद का मज़ा लेते हैं।",
                 "Shukriya! Bahut romanchak muqabla chal raha hai, chaliye har ball ka maza lete hain.")],
}
NAMES_HI = {"prabhat": "प्रभात", "swara": "स्वरा", "neerja": "नीरजा", "madhur": "मधुर"}


def reaction(e: dict, lead: str | None) -> tuple[str, str]:
    hi, ro = random.choice(REACT.get(e.get("about"), REACT["four"]))
    hi = hi or ro
    l_ro = (lead or "").title()
    return hi.format(l=NAMES_HI.get(lead or "", l_ro)), ro.format(l=l_ro)


def address(e: dict, who, lead, expert, speech: str, roman: str) -> tuple[str, str]:
    """The commentators pick up from each other now and then, without saying each other's names."""
    if e["kind"] == "filler" and random.random() < 0.4:
        pre_hi, pre_ro = random.choice([("हाँ, ", "Haan, "), ("बिल्कुल, ", "Bilkul, "), ("और देखिए, ", "Aur dekhiye, "),
                                        ("सही बात है, ", "Sahi baat hai, ")])
        return pre_hi + speech, pre_ro + roman[0].lower() + roman[1:]
    return speech, roman


# ---------------------------------------------------------------- numbers, spoken the Hindi way
# The screen keeps digits ("102 for 2"); the voices read Hindi number words ("ek sau doh for doh"),
# spelt so the Indian-English voice pronounces them right.
_N = ("shoonya ek doh teen chaar paanch chheh saat aath nau das gyaarah baarah terah chaudah pandrah solah satrah "
      "athaarah unnees bees ikkees baaees teyees chaubees pachchees chhabbees sattaaees atthaaees untees tees "
      "ikattees battees taintees chauntees paintees chhattees saintees artees untaalees chaalees iktaalees "
      "bayaalees taintaalees chavaalees paintaalees chhiyaalees saintaalees artaalees unchaas pachaas ikyaavan "
      "baavan tirpan chauvan pachpan chhappan sattaavan atthaavan unsath saath iksath baasath tirsath chausath "
      "painsath chhiyaasath sarsath arsath unhattar sattar ikhattar bahattar tihattar chauhattar pachhattar "
      "chhihattar satattar athattar unaasi assi ikyaasi bayaasi tiraasi chauraasi pachaasi chhiyaasi sattaasi "
      "atthaasi navaasi nabbe ikyaanve baanve tiraanve chauraanve pachaanve chhiyaanve sattaanve atthaanve "
      "ninyaanve").split()


def num_words(n: int) -> str:
    if n < 100:
        return _N[n]
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{_N[h]} sau" + (f" {_N[r]}" if r else "")
    if n < 100000:
        t, r = divmod(n, 1000)
        return f"{num_words(t)} hazaar" + (f" {num_words(r)}" if r else "")
    return str(n)


def speak_numbers(text: str) -> str:
    """Numbers are spoken in English. The Indian-English voice reads digits in English by itself; in a Devanagari
    line digits become English number words in Devanagari ("76" -> "सेवेंटी सिक्स") so the Hindi voice says them
    in English too. "102/2" is read as "102 for 2"."""
    text = re.sub(r"(\d+)/(\d+)", r"\1 for \2", text)
    if not re.search(r"[\u0900-\u097F]", text):
        return text
    from .hindi import EN, num
    text = text.replace(" for ", " फ़ॉर ")

    def one(m):
        out = num(int(m.group(1))) if len(m.group(1)) <= 5 else m.group(1)
        return out + (" पॉइंट " + " ".join(EN[int(d)] for d in m.group(2)) if m.group(2) else "")
    return re.sub(r"(?<![\w.])(\d+)(?:\.(\d+))?(?![\w])", one, text)
