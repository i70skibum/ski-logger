import json, re, urllib.request, time
UA = {"User-Agent": "ski-dashboard-logger probe (personal project)", "Accept": "application/json, text/html"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return getattr(e, "code", "ERR"), str(e)[:200]
print("== A. Ikon view structure")
st, t = get("https://ikonpass.app.skilynx.com/api/resorts/view/14a04e72-54eb-11e9-835a-9fac828513d2.json")
d = json.loads(t)["info"]
print("info keys:", list(d.keys()))
for s in d.get("statuses", []):
    print("  status", s["resort_guid"], s.get("info"), s.get("open_lifts"), "/", s.get("total_lifts"), "waits shown:", s.get("show_liftwaittime"))
for k, v in d.items():
    if isinstance(v, list) and v and k != "statuses":
        print("  list", k, len(v), json.dumps(v[0])[:400])
print("== B. mtnpowder ids 161-420")
for i in range(161, 421):
    st, t = get(f"https://mtnpowder.com/feed?resortId={i}")
    if st == 200 and t.strip().startswith("{"):
        try:
            nm = json.loads(t).get("Name"); print(" ", i, nm, len(t))
        except Exception: pass
    time.sleep(0.25)
print("== C. Steamboat feed detail")
st, t = get("https://mtnpowder.com/feed?resortId=6"); d = json.loads(t)
print(" SnowReport:", json.dumps(d.get("SnowReport"))[:700])
ma = d.get("MountainAreas") or []
print(" areas", len(ma), "first lift:", json.dumps((ma[0].get("Lifts") or [None])[0])[:400] if ma else None)
print(" Parking:", json.dumps(d.get("ParkingLots"))[:300]); print(" Roads:", json.dumps(d.get("Roads"))[:200])
print("== D. Aspen snow-report page")
st, t = get("https://www.aspensnowmass.com/snow-report")
for m in re.finditer(r'<script[^>]*(?:type="application/json"|id="__NEXT_DATA__")[^>]*>(.{0,400})', t): print("  json script:", m.group(1)[:400])
for kw in ("lifts", "liftStatus", "waitTime", "openLifts", "api/"):
    i = t.find(kw); print(" ", kw, i, t[max(0,i-150):i+200].replace("\n"," ") if i >= 0 else "")
print("== E. Other resort pages")
for k, u in {"loveland": "https://skiloveland.com/conditions/", "telluride": "https://tellurideskiresort.com/snow-report/", "purgatory": "https://www.purgatory.ski/mountain/snow-report/", "monarch": "https://skimonarch.com/snow-report/", "wolfcreek": "https://wolfcreekski.com/snow-report/", "sunlight": "https://sunlightmtn.com/conditions/", "powderhorn": "https://powderhorn.com/conditions/", "cooper": "https://skicooper.com/conditions/", "echo": "https://echomtn.com/conditions/", "granby": "https://granbyranch.com/winter/snow-report/"}.items():
    st, t = get(u); print(" ", k, st, len(t), [m for m in ("lift", "Lift", "base", "Base", "24", "Open") if m in t][:6])
    time.sleep(0.5)
