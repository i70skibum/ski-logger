"""How often do the camera images change? Poll each one every 60 s for 16 minutes and log when the bytes change.
Winter Park: YouTube live thumbnails (hq and maxres). For comparison: a Copper hdrelay poster and A-Basin's base cam."""
import os, sys, time, hashlib, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_img", exist_ok=True)
yt = wp_youtube()
print(json.dumps(yt, indent=1)[:2500])
urls = {}
for e, v in yt.items():
    for vid in v.get("ids", [])[:2]:
        urls[f"wp_{vid}_hq"] = f"https://i.ytimg.com/vi/{vid}/hqdefault_live.jpg"
        urls[f"wp_{vid}_max"] = f"https://i.ytimg.com/vi/{vid}/maxresdefault_live.jpg"
urls["copper_cv"] = "https://watch.hdrelay.io/api/public/poster/cam_copper_mountain___center_village_1791904709663"
urls["abasin_base"] = "https://dirigo-resorts-f4e2bde5azc2cne6.z02.azurefd.net/arapahoe/images/medium/webcams/abasincam1001m.jpg"
hist = {k: [] for k in urls}
saved = {k: 0 for k in urls}
for i in range(17):
    t0 = time.time()
    for k, u in urls.items():
        try:
            st, hd, b = get(u + ("&" if "?" in u else "?") + f"cb={int(t0)}", binary=True, timeout=20)
            h = hashlib.sha1(b).hexdigest()[:10]
            prev = hist[k][-1][1] if hist[k] else None
            hist[k].append((time.strftime("%H:%M:%S"), h, len(b), hd.get("Last-Modified", ""), hd.get("Age", ""), hd.get("Cache-Control", "")[:40]))
            if h != prev and saved[k] < 3 and len(b) > 2000:
                open(f"probe_img/{k}_{saved[k]}.jpg", "wb").write(b); saved[k] += 1
        except Exception as ex:
            hist[k].append((time.strftime("%H:%M:%S"), "ERR " + str(ex)[:40], 0, "", "", ""))
    time.sleep(max(0, 60 - (time.time() - t0)))
print("=" * 30, "CHANGES")
for k, rows in hist.items():
    changes = [r[0] for j, r in enumerate(rows) if j and r[1] != rows[j - 1][1]]
    print(k, "polls", len(rows), "changes", len(changes), changes, "| first", rows[0][1:], "| last", rows[-1][1:])
