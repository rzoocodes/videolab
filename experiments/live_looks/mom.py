import json,sys
sys.path.insert(0,"/private/tmp/claude-501/s/462035996817/scratchpad/lv")
import shot
from playwright.sync_api import sync_playwright
S=shot.S; st=json.load(open(S+"st.json"))
with sync_playwright() as p:
    for th in sys.argv[1].split(","):
        b,g,er=shot.page(p,th,st); g.screenshot(path=S+f"live-{th}.png")
        for ev in ("six",):
            g.goto("http://vl.test/?preview=1&test="+ev); ok=False
            for i in range(160):
                if g.evaluate("document.querySelector('#burst').classList.contains('on')"): ok=True; g.wait_for_timeout(650); break
                g.wait_for_timeout(100)
            g.screenshot(path=S+f"live-{th}-{ev}.png"); print(th,ev,ok,er)
        b.close()
