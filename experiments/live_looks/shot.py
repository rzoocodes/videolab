import json,sys,re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from videolab.cricket_replay import CHROME
S="/private/tmp/claude-501/s/462035996817/scratchpad/lv/"; ST=Path("videolab/live/static")
def page(p,theme,state):
    b=p.chromium.launch(executable_path=str(CHROME),args=["--hide-scrollbars"]); g=b.new_page(viewport={"width":1920,"height":1080}); er=[]; g.on("pageerror",lambda e:er.append(str(e)[:200]))
    def h(r):
        u=urlsplit(r.request.url)
        if u.hostname!="vl.test": return r.continue_() if "fonts.g" in (u.hostname or "") else r.abort()
        if u.path=="/":
            t=(ST/"live.html").read_text().replace("__HANDLE__","@rzoolive")
            if theme: t=t.replace("</body>",f'<script>window.LOOK="{theme}"</script><script>{Path("videolab/catalog/worlds.js").read_text()}</script><script>{(Path(S)/"livelook.js").read_text()}</script></body>')
            return r.fulfill(body=t,content_type="text/html")
        if u.path=="/api/state": return r.fulfill(json=state)
        if u.path.startswith("/static/"): return r.fulfill(path=str(ST/u.path[8:]))
        r.abort()
    g.route("**/*",h); g.goto("http://vl.test/?preview=1"); g.wait_for_timeout(2500); return b,g,er
if __name__=="__main__":
    st=json.load(open(S+"st.json"))
    with sync_playwright() as p:
        for th in sys.argv[1].split(","):
            b,g,er=page(p,"" if th=="now" else th,st)
            g.screenshot(path=S+f"live-{th}.png"); print(th,er)
            b.close()
