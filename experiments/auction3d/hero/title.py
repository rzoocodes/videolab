import sys; from pathlib import Path; from playwright.sync_api import sync_playwright; from videolab.cricket_replay import CHROME
H = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=str(CHROME)); g = b.new_page(viewport={"width": 1080, "height": 1920})
    g.route("http://s.local/**", lambda r: r.fulfill(body=(H / sys.argv[1]).read_bytes() if r.request.url.endswith("png") else (H / "title.html").read_bytes(), headers={"content-type": "image/png" if r.request.url.endswith("png") else "text/html"}))
    g.goto("http://s.local/", wait_until="networkidle"); g.evaluate("document.fonts.ready"); g.screenshot(path=sys.argv[2]); b.close()
