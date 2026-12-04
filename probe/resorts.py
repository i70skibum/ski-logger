"""One-off probe (Dec 4): which free feeds carry lift, wait and snow data for the non-core Colorado resorts."""
import json, re, urllib.request, time
UA = {"User-Agent": "ski-dashboard-logger probe (personal project)", "Accept": "application/json, text/html"}
def get(url, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            b = r.read()
            return r.status, (b if raw else b.decode("utf-8", "replace"))
    except Exception as e:
        return getattr(e, "code", "ERR"), str(e)[:200]
print("== 1. Ikon (SkiLynx) view: resorts listed")
st, t = get("https://ikonpass.app.skilynx.com/api/resorts/view/14a04e72-54eb-11e9-835a-9fac828513d2.json")
try:
    d = json.loads(t)
    def walk(o, out):
        if isinstance(o, dict):
            if "name" in o and ("guid" in o or "id" in o or "uuid" in o) and ("lifts" in o or "Lifts" in o or "liftStatus" in o or "lift_status" in o):
                out.append((o.get("name"), o.get("guid") or o.get("id") or o.get("uuid"), len(o.get("lifts") or o.get("Lifts") or [])))
            for v in o.values(): walk(v, out)
        elif isinstance(o, list):
            for v in o: walk(v, out)
    out = []; walk(d, out)
    print("top keys", list(d.keys())[:15] if isinstance(d, dict) else type(d))
    for x in out: print("  ", x)
    if not out: print(json.dumps(d)[:1500])
except Exception as e: print(st, e, t[:300])
print("== 2. mtnpowder feed ids")
for i in range(1, 161):
    st, t = get(f"https://mtnpowder.com/feed?resortId={i}")
    if st == 200 and t.strip().startswith("{"):
        try:
            d = json.loads(t); nm = d.get("Name") or d.get("name") or (d.get("Resort") or {}).get("Name")
            loc = json.dumps(d)[:4000]
            co = "Colorado" in loc or ", CO" in loc
            if co or (nm and any(k in nm for k in ("Steamboat","Aspen","Snowmass","Loveland","Telluride","Purgatory","Monarch","Echo","Granby","Sunlight","Powderhorn","Wolf","Cooper","Crested","Winter Park","Arapahoe","Eldora","Copper","Breck","Keystone","Vail","Beaver"))):
                print(" ", i, nm, "keys:", list(d.keys())[:25])
        except Exception as e: pass
    time.sleep(0.3)
print("== 3. Vail Resorts pages")
for k, host in {"breck":"www.breckenridge.com","keystone":"www.keystoneresort.com","vail":"www.vail.com","beavercreek":"www.beavercreek.com","crestedbutte":"www.skicb.com"}.items():
    for path in ("/the-mountain/mountain-conditions/terrain-and-lift-status.aspx", "/the-mountain/mountain-conditions/snow-and-weather-report.aspx"):
        st, t = get("https://" + host + path)
        marks = [m for m in ("TerrainStatusFeed", "snowReportData", "Lifts", "WaitTime", "liftStatus", "BaseDepth", "__NEXT_DATA__") if m in str(t)]
        print(" ", k, path.split("/")[-1], st, len(str(t)), marks)
        m = re.search(r"FR\.TerrainStatusFeed\s*=\s*(\{.*?\});", str(t), re.S)
        if m: print("    terrain feed head:", m.group(1)[:600])
        m = re.search(r"FR\.snowReportData\s*=\s*(\{.*?\});", str(t), re.S)
        if m: print("    snow head:", m.group(1)[:600])
        time.sleep(1)
print("== 4. Liftie")
for rid in ["breckenridge","keystone","vail","beaver-creek","beavercreek","crested-butte","steamboat","aspen-mountain","aspen-highlands","snowmass","buttermilk","telluride","loveland","monarch","purgatory","wolf-creek","sunlight","powderhorn","echo-mountain","cooper","granby-ranch","winter-park","copper","arapahoe-basin","eldora"]:
    st, t = get(f"https://liftie.info/api/resort/{rid}")
    print(" ", rid, st, str(t)[:220].replace("\n"," "))
    time.sleep(0.5)
print("== 5. Aspen Snowmass")
for u in ["https://www.aspensnowmass.com/our-mountains/lift-and-trail-status", "https://www.aspensnowmass.com/AspenSnowmass/LiftAndTrailStatus/GetLiftsAndTrails", "https://www.aspensnowmass.com/snow-report"]:
    st, t = get(u); print(" ", u, st, len(str(t)), [m for m in ("lift", "Lift", "wait", "__NEXT_DATA__", "json") if m in str(t)][:5])
