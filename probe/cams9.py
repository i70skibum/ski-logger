import io, os, re, sys, time, json, urllib.request
sys.path.insert(0, os.getcwd())
from PIL import Image
from crowd_count import count_people
UA = {"User-Agent": "ski-logger (github.com/i70skibum/ski-logger)"}
def get(url, t=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t) as r:
        return r.read()
SNOW = "https://common.snow.com/Mtncams/"
C = []
for n in ["peak8base", "10milestation", "peak8", "peak7", "peak9", "peak9base", "quicksilver", "beaverrun", "breckgondola", "peak8vista",
          "midvail", "wildwood", "twoelk", "buffalos", "TOVVailVillage", "TOVCoveredBridge", "lionshead", "gondolaone", "eaglebahn",
          "bcvillage", "spruce", "keystonebase", "riverrun", "mountainhouse", "cbbase", "crestedbutte"]:
    C.append(("snow", n, SNOW + n + ".jpg"))
for n in ["vailch2", "vailch11", "vailsnowsummit", "keystonebergman", "keystonenorthpeak", "breckenridge8", "breckenridge6", "breckpeak8", "vailgondola", "vaillionshead"]:
    C.append(("brownrice", n, f"https://player.brownrice.com/snapshot/{n}"))
for n in ["plazacam", "bonvivant", "jointpoint", "powcam"]:
    C.append(("ipcam", n, f"https://g1.ipcamlive.com/player/snapshot.php?alias={n}"))
C += [("tsr", "netcam", "https://tellurideskiresort.com/wp-content/uploads/netcam.jpg"),
      ("breck", "southcam", "http://www.brecklivecam.com/BreckenridgeSouthcamera.jpg")]
for n in ["Little_Nell", "SM_1", "Aspen_View", "Bumps", "SM_2", "SM_3", "Highlands_1", "Buttermilk_1", "Gondola", "Silver_Queen"]:
    C.append(("aspen", n, f"https://www.aspensnowmass.com/CamImages/{n}.jpg"))
for yid in ["2UJDLWcSADk", "Vz_BJ5NJOM0", "lKc9xwndUK4", "nfTQNv3jdSQ", "uqKAHvYsMGQ", "VQ37fu8sd9M", "KJka6pGArbc", "PD9MoCKRwCA", "PinqovlSY-o", "evs4diWVKiY", "Zf21nwFUyUs", "nuCNVEHvrHQ", "SH63YaIWyK0", "kf3a0ZCbyL8", "fnuxkE6_54w", "mHTTPNYltZo"]:
    C.append(("yt", yid, f"https://i.ytimg.com/vi/{yid}/maxresdefault_live.jpg"))
for slug in ["breckenridge", "vail", "telluride", "steamboat", "beaver-creek", "keystone"]:
    try:
        t = get(f"https://www.onthesnow.com/colorado/{slug}/webcams").decode("utf-8", "replace")
        latest = {}
        for rid, cid, ts in re.findall(r"ots-webcams\.s3\.amazonaws\.com/(\d+)/(\d+)/([0-9_-]+)/xl\.jpg", t):
            latest[cid] = max(latest.get(cid, ""), ts)
        names = {}
        for cid in set(c for _, c, _ in re.findall(r"ots-webcams\.s3\.amazonaws\.com/(\d+)/(\d+)/([0-9_-]+)/xl\.jpg", t)):
            i = t.find(f"/{cid}/"); seg = t[max(0, i - 700):i]
            m = re.findall(r'"(?:title|name)":"([^"]{2,60})"', seg); names[cid] = m[-1] if m else ""
            if slug == "breckenridge" and cid == "25015": print("CTX", seg[-700:].replace("\n", " "))
        for cid, ts in latest.items():
            C.append(("ots-" + slug, f"{cid}-{names.get(cid, '')[:30]}", f"https://ots-webcams.s3.amazonaws.com/{rid}/{cid}/{ts}/xl.jpg"))
    except Exception as e:
        print("ots", slug, e)
os.makedirs("out", exist_ok=True)
model = "models/yolov8n.onnx"
for src, n, url in C:
    t0 = time.time()
    try:
        b = get(url)
        img = Image.open(io.BytesIO(b)).convert("RGB")
        k = len(count_people(img, model))
        fn = re.sub(r"[^A-Za-z0-9_-]", "_", f"{src}-{n}")[:60] + ".jpg"
        img.thumbnail((1280, 1280)); img.save("out/" + fn, quality=70)
        print(f"OK   {src:16} {n:36} {img.size} people={k:3} {time.time()-t0:4.1f}s {url}")
    except Exception as e:
        print(f"FAIL {src:16} {n:36} {str(e)[:70]}")
