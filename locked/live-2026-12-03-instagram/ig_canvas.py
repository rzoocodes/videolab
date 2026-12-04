"""Instagram (1080x1920) canvas: crops of the live page (1920x1080) stacked for a phone. Adds/replaces items in the
vertical canvas's scene only; nothing in Main changes. usage: python ig_canvas.py <canvas name>"""
import sys

from videolab import obs

c = obs._client()
cv = next(x for x in c.send("GetCanvasList", raw=True)["canvases"] if x["canvasName"] == sys.argv[1])
W, H = cv["canvasVideoSettings"]["baseWidth"], cv["canvasVideoSettings"]["baseHeight"]
scene = c.send("GetSceneList", {"canvasUuid": cv["canvasUuid"]}, raw=True)["scenes"][0]
SU = scene["sceneUuid"]
SRC = "VideoLab Cricket page"     # the one live page: no second browser, no doubled commentary
GAP, M = 18, 100                  # space between sections, side margin (tall phones crop the sides on Instagram)
# rows of crops (left, top, right, bottom) in page pixels; a row's crops sit side by side, scaled to the row width
ROWS = [
    ([(48, 32, 1012, 208)], W - 2 * M),                         # score
    ([(1012, 32, 1872, 208)], W - 2 * M),                       # chase / projected
    ([(48, 230, 1288, 1048)], W - 2 * M),                       # field view
    ([(1312, 236, 1872, 760)], W - 2 * M),                      # batters + bowler + this over (partnership, runs per over left out)
]
for i in c.send("GetSceneItemList", {"sceneUuid": SU}, raw=True)["sceneItems"]:
    if i["sourceName"] == SRC:
        c.send("RemoveSceneItem", {"sceneUuid": SU, "sceneItemId": i["sceneItemId"]})
plan, y = [], 0
for crops, w in ROWS:
    tw = sum(r - l for l, t, r, b in crops) + GAP * (len(crops) - 1) / 1
    k = (w - GAP * (len(crops) - 1)) / sum(r - l for l, t, r, b in crops)
    h = max(b - t for l, t, r, b in crops) * k
    plan.append((crops, k, w, h))
    y += h + GAP
top = max(M, (H - (y - GAP)) / 2)                              # centre the stack vertically
y = top
for crops, k, w, h in plan:
    x = (W - w) / 2
    for l, t, r, b in crops:
        item = c.send("CreateSceneItem", {"sceneUuid": SU, "sourceName": SRC}, raw=True)["sceneItemId"]
        c.send("SetSceneItemTransform", {"sceneUuid": SU, "sceneItemId": item, "sceneItemTransform": {
            "cropLeft": l, "cropTop": t, "cropRight": 1920 - r, "cropBottom": 1080 - b, "positionX": x, "positionY": y,
            "scaleX": k, "scaleY": k, "boundsType": "OBS_BOUNDS_NONE"}})
        x += (r - l) * k + GAP
    print(f"row at y {y:.0f}: {w:.0f} x {h:.0f}")
    y += h + GAP
print("bottom", round(y - GAP), "of", H)
