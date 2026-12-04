"""Field-view thumbnail for a match (design A, approved in Experiments): team names stacked on the left, the stream's
own field view on the right, caught mid-six in the two teams' colours.

The field is drawn by the stream page itself (live.html + fieldview.js) in a headless browser, fed a made-up
scoreboard for the match, so it works a day ahead with no scoreboard running."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import cricket_thumb as ct

STATIC = Path(__file__).resolve().parent / "live" / "static"
W, H = 1280, 720
YEL = (250, 204, 21)


def field_shot(bat: str, bowl: str, names: dict, out: Path, zoom: bool = False) -> Path:
    """PNG of the field view mid-six: `bat` team batting, `bowl` team fielding (codes as Cricbuzz gives them)."""
    from playwright.sync_api import sync_playwright
    from .cricket_replay import CHROME
    state = {"mode": "live", "layout": "dark wide", "title": f"{names.get(bat, bat)} vs {names.get(bowl, bowl)}",
             "teams": {bat: names.get(bat, bat), bowl: names.get(bowl, bowl)}, "batting": bat, "battingName": names.get(bat, bat),
             "score": {"runs": 0, "wickets": 0, "overs": "0.0"}, "batsmen": [], "bowlers": [], "thisOver": [], "recent": [],
             "overs": [], "innings": [], "shots": [], "field": json.loads((STATIC / "thumb_field.json").read_text())}
    types = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json",
             ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    def serve(route):
        path = route.request.url.split("thumb.local", 1)[1].split("?")[0]
        if path == "/":
            return route.fulfill(status=200, content_type="text/html",
                                 body=(STATIC / "live.html").read_text(encoding="utf-8").replace("__HANDLE__", ""))
        if path == "/api/state":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(state))
        if path.startswith("/static/"):
            f = (STATIC / path[len("/static/"):]).resolve()
            if f.parent == STATIC and f.is_file():
                return route.fulfill(status=200, body=f.read_bytes(), headers={"content-type": types.get(f.suffix, "application/octet-stream")})
        return route.fulfill(status=404, body="")

    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=str(CHROME) if CHROME.exists() else None, args=["--hide-scrollbars", "--mute-audio"])
        try:
            for attempt in range(3):     # the six is sometimes fired before the page has the match: check and retry
                pg = br.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
                pg.route("http://thumb.local/**", serve)
                pg.goto("http://thumb.local/?preview=1&demo-off" + ("&zoom=1" if zoom else ""), wait_until="load")
                pg.wait_for_function("window.fieldView && document.querySelector('#fv svg')", timeout=20000)
                pg.wait_for_function("t => (document.querySelector('#teamname') || {}).textContent === t", arg=state["battingName"], timeout=20000)
                pg.evaluate("st => render(st)", state)   # again, now the field view is surely there: team colours
                pg.wait_for_timeout(1500)
                # the big "SIX!" word never belongs in the thumbnail (it covered the field when the shot came late)
                pg.add_style_tag(content="#burst{display:none!important}")
                pg.evaluate("""() => onEvent({kind: "six", dir: {angle: 1.25, deep: true},
                               ball: {batsman: "", bowler: "", runs: 6, details: "six"}, text: ""})""")
                # the ball lands over the rope: the "6" bubble and the fielder's tag are both drawn
                # the six's purple "6" bubble is on the field (made when the ball lands, gone when the play is cleared)
                six = """() => [...document.querySelectorAll('#fv svg circle')].some(c => c.getAttribute('fill') === '#9333ea')"""
                try:
                    pg.wait_for_function(six, timeout=15000, polling=50)
                    pg.wait_for_timeout(200)
                    # freeze the page here (the bubble lasts about a second; the 2x screenshot takes longer)
                    pg.evaluate("""() => { window.requestAnimationFrame = () => 0; let i = setTimeout(() => {}, 0);
                                           while (i--) clearTimeout(i); window.setTimeout = () => 0; }""")
                    pg.locator("#fv").screenshot(path=str(out))
                    if pg.evaluate(six):                 # still there after the shot: the picture has it
                        break
                except Exception:  # noqa: BLE001
                    pass
                pg.close()
            else:
                raise RuntimeError("the field view didn't draw the six")
        finally:
            br.close()
    return out


def _cover(im: Image.Image, w: int, h: int, cx=.5, cy=.5) -> Image.Image:
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = int((im.width - w) * cx), int((im.height - h) * cy)
    return im.crop((x, y, x + w, y + h))


def _chip(d, text, x, y, fill=YEL, fg=(10, 12, 20), size=28, right=True):
    f = ct._font(ct.BLACK, size)
    tw = d.textlength(text, font=f)
    x0 = x - tw - 36 if right else x
    d.rounded_rectangle([x0, y, x0 + tw + 36, y + size + 26], radius=10, fill=fill)
    d.text((x0 + 18 + tw / 2, y + (size + 26) / 2), text, font=f, fill=fg, anchor="mm")


DESIGNS = {"A": "Names left, whole ground right", "B": "Close-up six, names on top"}


def _event(info: dict) -> str:
    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", str(info.get("series") or "")).strip()
    desc = str(info.get("desc") or "").split(",")[0].strip()
    big = re.search(r"final|semi|qualifier|eliminator", desc, re.I)
    return (desc if big or not series else desc or series).upper() or "LIVE CRICKET"


def _live(d, badge: str = "LIVE") -> None:
    lf = ct._font(ct.BLACK, 40)
    if badge != "LIVE":                                # a recorded video (highlights): no red dot
        tw = d.textlength(badge, font=lf)
        d.rounded_rectangle([32, 30, 32 + tw + 48, 94], radius=12, fill=(220, 38, 38))
        d.text((56, 62), badge, font=lf, fill="white", anchor="lm")
        return
    tw = d.textlength("LIVE", font=lf)
    d.rounded_rectangle([32, 30, 32 + tw + 84, 94], radius=12, fill=(220, 38, 38))
    d.ellipse([52, 50, 76, 74], fill="white")
    d.text((90, 62), "LIVE", font=lf, fill="white", anchor="lm")


def make(info: dict, out: Path, tag: str = "HINDI COMMENTARY", work: Path | None = None, design: str = "A",
         badge: str = "LIVE") -> Path:
    """info: Cricbuzz match info (teams {code: name}, series, desc). Writes a 1280x720 JPEG.
    design A: names stacked left, the whole ground right. B: the close-up six fills the frame, names across the top."""
    teams = info.get("teams") or {}
    codes, fulls = list(teams.keys())[:2], list(teams.values())[:2]
    if len(codes) < 2:
        raise ValueError("no teams yet")
    if design == "B":
        return _make_b(info, out, tag, work, codes, fulls, badge)
    shot = field_shot(codes[0], codes[1], teams, (work or out.parent) / f".field-{codes[0]}-{codes[1]}.png")

    img = Image.new("RGB", (W, H), (10, 14, 24))
    img.paste(_cover(Image.open(shot).convert("RGB"), 760, H, .5, .45), (520, 0))
    shot.unlink(missing_ok=True)
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([(0, 0), (640, 0), (520, H), (0, H)], fill=255)
    img.paste(Image.new("RGB", (W, H), (10, 14, 24)), (0, 0), m.filter(ImageFilter.GaussianBlur(2)))
    d = ImageDraw.Draw(img)

    names = [ct._names(f, c).upper() for f, c in zip(fulls, codes)]
    size = min(ct._fit(d, n, ct.IMPACT, 470, 150, 60).size for n in names)       # same size for both teams
    f = ct._font(ct.IMPACT, size)
    for i, (name, code) in enumerate(zip(names, codes)):
        c = ct._rgb(ct.colours(code)[0])
        if sum(c) < 150:                                                       # black kit: show its second colour
            c = ct._rgb(ct.colours(code)[1]) if sum(ct._rgb(ct.colours(code)[1])) > 150 else (200, 200, 210)
        y = 250 + i * 230
        d.rectangle([40, y - 78, 54, y + 78], fill=c)
        ct._outlined(d, (78, y), name, f, anchor="lm", stroke=6)
    ct._outlined(d, (80, 365), "VS", ct._font(ct.IMPACT, 64), fill=YEL, anchor="lm", stroke=5)

    lf = ct._font(ct.BLACK, 40)
    tw = d.textlength("LIVE", font=lf)
    d.rounded_rectangle([32, 30, 32 + tw + 84, 94], radius=12, fill=(220, 38, 38))
    d.ellipse([52, 50, 76, 74], fill="white")
    d.text((90, 62), "LIVE", font=lf, fill="white", anchor="lm")
    _chip(d, tag, W - 30, 30)
    _chip(d, "LIVE FIELD VIEW", W - 30, H - 84, fill=(147, 51, 234), fg="white")

    series = re.sub(r",?\s*20\d\d(-\d\d)?", "", str(info.get("series") or "")).strip()
    desc = str(info.get("desc") or "").split(",")[0].strip()
    big = re.search(r"final|semi|qualifier|eliminator", desc, re.I)
    ev = (desc if big or not series else desc or series).upper() or "LIVE CRICKET"
    d.text((40, H - 50), ev, font=ct._fit(d, ev, ct.BLACK, 460, 34, 22), fill=YEL, anchor="lm")

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=92, optimize=True)
    return out


def _make_b(info: dict, out: Path, tag: str, work: Path | None, codes: list, fulls: list, badge: str = "LIVE") -> Path:
    teams = info.get("teams") or {}
    shot = field_shot(codes[0], codes[1], teams, (work or out.parent) / f".fieldz-{codes[0]}-{codes[1]}.png", zoom=True)
    img = _cover(Image.open(shot).convert("RGB"), W, H, .5, .6)
    shot.unlink(missing_ok=True)
    g = Image.new("L", (1, H))                       # darken the top and bottom so the text reads
    for y in range(H):
        g.putpixel((0, y), int(max(200 * max(0, 1 - y / (H * .45)), 170 * max(0, (y - H * .55) / (H * .45)))))
    img.paste(Image.new("RGB", (W, H), (6, 8, 14)), (0, 0), g.resize((W, H)))
    d = ImageDraw.Draw(img)
    names = [ct._names(f, c).upper() for f, c in zip(fulls, codes)]
    line = f"{names[0]}  vs  {names[1]}"
    ct._outlined(d, (W / 2, 170), line, ct._fit(d, line, ct.IMPACT, W - 120, 130, 60), stroke=7)
    _live(d, badge)
    _chip(d, tag, W - 30, 30)
    ev = _event(info) + "  ·  EVERY BALL ON THE FIELD"
    d.text((W / 2, H - 52), ev, font=ct._fit(d, ev, ct.BLACK, W - 100, 38, 24), fill=YEL, anchor="mm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=92, optimize=True)
    return out
