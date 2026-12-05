import re, json, urllib.request, time
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)", "Accept": "text/html,application/json,*/*"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except Exception as e:
        return getattr(e, "code", "ERR"), "", str(e).encode()[:200]
print("== OpenSnow all cams")
st, ct, b = get("https://opensnow.com/explore/regions/coskiresorts/all-cams"); t = b.decode("utf-8", "replace")
print(st, len(t))
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
if m:
    d = json.loads(m.group(1)); s = json.dumps(d)
    cams = re.findall(r'\{[^{}]*"image"[^{}]*\}', s)
    print("cam-ish objects:", len(cams))
    for c in cams[:200]: print("  ", c[:330])
else:
    for u in sorted(set(re.findall(r'https?://[^"\'\s]+\.(?:jpg|jpeg|png)[^"\'\s]*', t)))[:200]: print("  ", u)
print("== Brownrice embeds")
for cam in ["breckenridge7", "breckenridge9", "breckenridge10", "vailch11", "vaileaglesnest", "vailch2"]:
    st, ct, b = get(f"https://player.brownrice.com/embed/{cam}"); t = b.decode("utf-8", "replace")
    urls = sorted(set(re.findall(r'(?:https?:)?//[^"\'\s<>]+\.(?:jpg|jpeg|png|m3u8)[^"\'\s<>]*', t)))
    print(" ", cam, st, len(t), urls[:6])
    for guess in [f"https://player.brownrice.com/snapshot/{cam}", f"https://cdn.brownrice.com/snapshots/{cam}.jpg", f"https://snapshots.brownrice.com/{cam}.jpg"]:
        st2, ct2, b2 = get(guess); print("     ", guess, st2, ct2, len(b2))
print("== Telluride")
st, ct, b = get("https://tellurideskiresort.com/wp-content/uploads/tweb/00/netcam.jpg"); print(st, ct, len(b))
