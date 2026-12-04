"""Hindi for the live commentator: numbers as words and player names in Devanagari.

The Kokoro Hindi voice reads Latin text with English sounds, so names are converted first:
1. names_hi.json in the project (yours to edit; unknown names are added there for you to fix),
2. a built-in list of current players,
3. a rough rule-based transliteration.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

ONES = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस "
        "इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस "
        "छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस "
        "उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ "
        "छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी "
        "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे "
        "चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
assert len(ONES) == 100


# Numbers are spoken in English, the way Indian TV commentators say them ("seventy six", "two hundred and
# seventeen"), written in Devanagari so the Hindi voice pronounces them.
EN = ("ज़ीरो वन टू थ्री फ़ोर फ़ाइव सिक्स सेवन एट नाइन टेन इलेवन ट्वेल्व थर्टीन फ़ोर्टीन फ़िफ़्टीन सिक्सटीन "
      "सेवनटीन एटीन नाइनटीन").split()
EN_TENS = {2: "ट्वेंटी", 3: "थर्टी", 4: "फ़ोर्टी", 5: "फ़िफ़्टी", 6: "सिक्सटी", 7: "सेवेंटी", 8: "एटी", 9: "नाइंटी"}


def num(n: int) -> str:
    n = int(n)
    if n < 0:
        return "माइनस " + num(-n)
    if n < 20:
        return EN[n]
    if n < 100:
        t, r = divmod(n, 10)
        return EN_TENS[t] + (f" {EN[r]}" if r else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{EN[h]} हंड्रेड" + (f" {num(r)}" if r else "")
    if n < 100000:
        t, r = divmod(n, 1000)
        return f"{num(t)} थाउज़ंड" + (f" {num(r)}" if r else "")
    return str(n)


def score(runs: int, wickets: int) -> str:
    return f"{num(runs)} पर {num(wickets)}" if wickets else f"{num(runs)} रन, बिना विकेट खोए"


def overs(o: str | float) -> str:
    """'15.2' -> 'पंद्रह ओवर और दो गेंद'"""
    s = str(o)
    whole, _, balls = s.partition(".")
    out = f"{num(int(whole or 0))} ओवर"
    return out + (f" और {num(int(balls))} गेंद" if balls and balls != "0" else "")


# --------------------------------------------------------------------------- names
KNOWN = {
    # India
    "Rohit Sharma": "रोहित शर्मा", "Virat Kohli": "विराट कोहली", "Shubman Gill": "शुभमन गिल",
    "Yashasvi Jaiswal": "यशस्वी जायसवाल", "KL Rahul": "केएल राहुल", "Rishabh Pant": "ऋषभ पंत",
    "Shreyas Iyer": "श्रेयस अय्यर", "Suryakumar Yadav": "सूर्यकुमार यादव", "Hardik Pandya": "हार्दिक पंड्या",
    "Ravindra Jadeja": "रवींद्र जडेजा", "Axar Patel": "अक्षर पटेल", "Jasprit Bumrah": "जसप्रीत बुमराह",
    "Mohammed Siraj": "मोहम्मद सिराज", "Mohammed Shami": "मोहम्मद शमी", "Kuldeep Yadav": "कुलदीप यादव",
    "Ravichandran Ashwin": "रविचंद्रन अश्विन", "Washington Sundar": "वॉशिंगटन सुंदर",
    "Arshdeep Singh": "अर्शदीप सिंह", "Sanju Samson": "संजू सैमसन", "Tilak Varma": "तिलक वर्मा",
    "Abhishek Sharma": "अभिषेक शर्मा", "Rinku Singh": "रिंकू सिंह", "Dhruv Jurel": "ध्रुव जुरेल",
    "Nitish Kumar Reddy": "नीतीश कुमार रेड्डी", "Akash Deep": "आकाश दीप", "Prasidh Krishna": "प्रसिद्ध कृष्णा",
    "Varun Chakaravarthy": "वरुण चक्रवर्ती", "Ravi Bishnoi": "रवि बिश्नोई", "Shivam Dube": "शिवम दुबे",
    "Sai Sudharsan": "साई सुदर्शन", "Devdutt Padikkal": "देवदत्त पडिक्कल", "Sarfaraz Khan": "सरफ़राज़ ख़ान",
    "Harshit Rana": "हर्षित राणा", "Anshul Kamboj": "अंशुल कंबोज", "Gurnoor Brar": "गुरनूर बराड़",
    "Mukesh Kumar": "मुकेश कुमार", "Ishan Kishan": "ईशान किशन", "Jitesh Sharma": "जितेश शर्मा",
    "Ruturaj Gaikwad": "ऋतुराज गायकवाड़", "Yuzvendra Chahal": "युजवेंद्र चहल", "Bhuvneshwar Kumar": "भुवनेश्वर कुमार",
    # New Zealand
    "Kane Williamson": "केन विलियमसन", "Tom Latham": "टॉम लैथम", "Devon Conway": "डेवन कॉनवे",
    "Rachin Ravindra": "रचिन रवींद्र", "Daryl Mitchell": "डैरिल मिचेल", "Glenn Phillips": "ग्लेन फिलिप्स",
    "Tom Blundell": "टॉम ब्लंडल", "Matt Henry": "मैट हेनरी", "Kyle Jamieson": "काइल जेमिसन",
    "Nathan Smith": "नेथन स्मिथ", "Henry Nicholls": "हेनरी निकोल्स", "Mitchell Santner": "मिचेल सैंटनर",
    "Trent Boult": "ट्रेंट बोल्ट", "Tim Southee": "टिम साउदी", "Will Young": "विल यंग", "Jacob Duffy": "जैकब डफी",
    "Will O'Rourke": "विल ओ'रूर्क", "Ajaz Patel": "एजाज़ पटेल",
    # Australia
    "Pat Cummins": "पैट कमिंस", "Steven Smith": "स्टीव स्मिथ", "Steve Smith": "स्टीव स्मिथ",
    "Travis Head": "ट्रैविस हेड", "Marnus Labuschagne": "मार्नस लाबुशेन", "Usman Khawaja": "उस्मान ख़्वाजा",
    "Mitchell Starc": "मिचेल स्टार्क", "Josh Hazlewood": "जोश हेज़लवुड", "Nathan Lyon": "नेथन लायन",
    "Glenn Maxwell": "ग्लेन मैक्सवेल", "Mitchell Marsh": "मिचेल मार्श", "Alex Carey": "एलेक्स कैरी",
    "Cameron Green": "कैमरन ग्रीन", "Adam Zampa": "एडम ज़ैम्पा", "Josh Inglis": "जोश इंग्लिस",
    # England
    "Joe Root": "जो रूट", "Ben Stokes": "बेन स्टोक्स", "Harry Brook": "हैरी ब्रूक", "Jos Buttler": "जोस बटलर",
    "Zak Crawley": "ज़ैक क्रॉली", "Ben Duckett": "बेन डकेट", "Jofra Archer": "जोफ्रा आर्चर",
    "Mark Wood": "मार्क वुड", "Jamie Smith": "जेमी स्मिथ", "Ollie Pope": "ओली पोप", "Adil Rashid": "आदिल रशीद",
    # Pakistan
    "Babar Azam": "बाबर आज़म", "Mohammad Rizwan": "मोहम्मद रिज़वान", "Shaheen Afridi": "शाहीन अफ़रीदी",
    "Fakhar Zaman": "फ़ख़र ज़मान", "Naseem Shah": "नसीम शाह", "Haris Rauf": "हारिस रऊफ़",
    "Shadab Khan": "शादाब ख़ान", "Saim Ayub": "सैम अयूब", "Salman Agha": "सलमान आग़ा",
    # South Africa
    "Temba Bavuma": "टेम्बा बावुमा", "Aiden Markram": "एडेन मार्करम", "Kagiso Rabada": "कगिसो रबाडा",
    "Heinrich Klaasen": "हेनरिक क्लासेन", "David Miller": "डेविड मिलर", "Marco Jansen": "मार्को यानसन",
    "Keshav Maharaj": "केशव महाराज", "Quinton de Kock": "क्विंटन डी कॉक",
}

_V = {"aa": "ा", "ee": "ी", "ii": "ी", "oo": "ू", "uu": "ू", "ai": "ै", "au": "ौ", "ay": "े", "ey": "े",
      "a": "", "e": "े", "i": "ि", "o": "ो", "u": "ु"}
_VI = {"aa": "आ", "ee": "ई", "ii": "ई", "oo": "ऊ", "uu": "ऊ", "ai": "ऐ", "au": "औ", "ay": "ए", "ey": "ए",
       "a": "अ", "e": "ए", "i": "इ", "o": "ओ", "u": "उ"}
_C = {"ksh": "क्ष", "chh": "छ", "sh": "श", "ch": "च", "kh": "ख", "gh": "घ", "th": "थ", "dh": "ध", "bh": "भ",
      "ph": "फ", "jh": "झ", "ck": "क", "b": "ब", "c": "क", "d": "ड", "f": "फ़", "g": "ग", "h": "ह", "j": "ज",
      "k": "क", "l": "ल", "m": "म", "n": "न", "p": "प", "q": "क", "r": "र", "s": "स", "t": "ट", "v": "व",
      "w": "व", "x": "क्स", "y": "य", "z": "ज़"}


def _word(w: str) -> str:
    w = re.sub(r"([^aeiou])\1", r"\1", w.lower().replace("'", ""))  # doubled consonants -> one
    out, i, prev_cons = "", 0, False
    while i < len(w):
        for L in (3, 2, 1):
            seg = w[i:i + L]
            if len(seg) < L:
                continue
            end = i + L == len(w)
            if seg == "y" and end and prev_cons:  # Henry -> हेनरी
                out += "ी"
                prev_cons, i = False, i + 1
                break
            if seg in _C:
                if prev_cons:
                    out += "्"
                out += _C[seg]
                prev_cons, i = True, i + L
                break
            if seg in _V:
                if end and seg == "a":
                    out += "ा" if prev_cons else "आ"
                else:
                    out += _V[seg] if prev_cons else _VI[seg]
                prev_cons, i = False, i + L
                break
        else:
            i += 1
    return out


def transliterate(name: str) -> str:
    return " ".join(_word(p) for p in re.split(r"\s+", name.strip()) if p)


class Names:
    """Latin name -> Devanagari, with a per-project file you can correct."""

    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()
        self.user: dict[str, str] = {}
        if path and path.exists():
            try:
                self.user = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass

    def _lookup(self, name: str) -> str | None:
        for table in (self.user, KNOWN):
            if name in table:
                return table[name]
        # Cricbuzz commentary often uses the surname only ("Bumrah to Latham")
        for table in (self.user, KNOWN):
            for full, hi in table.items():
                if full.split()[-1].lower() == name.lower():
                    return hi.split()[-1]
        return None

    def hi(self, name: str | None) -> str:
        if not name:
            return ""
        name = re.sub(r"\s*\((c|wk|c & wk)\)\s*", "", name).strip()
        found = self._lookup(name)
        if found:
            return found
        guess = transliterate(name)
        if self.path:
            with self.lock:
                self.user[name] = guess
                self.path.write_text(json.dumps(self.user, ensure_ascii=False, indent=1, sort_keys=True),
                                     encoding="utf-8")
        return guess


def dec(x) -> str:
    """'8.40' -> 'आठ दशमलव चार शून्य'; whole numbers stay whole."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    whole, frac = f"{v:.2f}".split(".")
    frac = frac.rstrip("0")
    return num(int(whole)) + (" पॉइंट " + " ".join(EN[int(c)] for c in frac) if frac else "")
