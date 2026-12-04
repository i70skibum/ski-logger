import json, re, urllib.request, io, zipfile
UA = {"User-Agent": "ski-dashboard-logger probe (personal project)", "Accept": "application/json"}
def get(url, raw=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        b = r.read(); return b if raw else b.decode("utf-8", "replace")
CO = {"steamboat": "90152d1e-b978-11e5-a3bd-8cd177ddee12", "aspenmountain": "0e5ed02c-6ba4-11e9-bf6f-bee43c80cd85",
      "snowmass": "17bbd138-6ba4-11e9-bf6f-bee43c80cd85", "highlands": "2134f9ec-6ba4-11e9-bf6f-bee43c80cd85",
      "buttermilk": "2dbc2b04-6ba4-11e9-bf6f-bee43c80cd85"}
info = json.loads(get("https://ikonpass.app.skilynx.com/api/resorts/view/14a04e72-54eb-11e9-835a-9fac828513d2.json"))["info"]
deps = {d["resort_guid"]: d for d in info["resort_deployments"]}
names = {}
for k, g in CO.items():
    want = {l["obj_guid"] for l in info["lift_info"] if l["resort_guid"] == g}
    ch = (deps.get(g) or {}).get("channels") or {}
    prod = ch.get("prod") or ch.get("production") or next(iter(ch.values()), {})
    url = (prod.get("data") or {}).get("url")
    print(k, "lifts in view:", len(want), "channels:", list(ch), "data:", url)
    if not url: continue
    z = zipfile.ZipFile(io.BytesIO(get(url, raw=True)))
    found = {}
    for n in z.namelist():
        s = z.read(n).decode("utf-8", "replace")
        for gid in want:
            i = s.find(gid)
            if i < 0: continue
            ctx = s[max(0, i - 400): i + 400]
            m = re.search(r'"(?:name|title)"\s*:\s*"([^"]{2,60})"', s[i: i + 600]) or re.search(r'"(?:name|title)"\s*:\s*"([^"]{2,60})"[^{}]{0,300}$', s[max(0, i - 400): i])
            if m and gid not in found: found[gid] = m.group(1)
    print("  names found", len(found), "of", len(want), list(found.values())[:12])
    names[k] = found
print("NAMES_JSON", json.dumps(names))
d = json.loads(get("https://mtnpowder.com/feed?resortId=6"))
l = d["MountainAreas"][0]["Lifts"][0]; print("steamboat lift keys:", list(l.keys()))
print("snow keys:", list(d["SnowReport"].keys()))
print("parking lot keys:", list((d.get("ParkingLots") or [{}])[0].keys()))
