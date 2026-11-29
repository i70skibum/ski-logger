"""Round 6 (Nov 29 AM): where Copper/Eldora's site gets waitTime.waitTimeSecs (follow the lifts action in the bundle),
then hit every candidate endpoint and report which lift fields carry values. Also Mtn Powder wait fields."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out", exist_ok=True)
def ctx(b, i, a=500, z=500): return unesc(b[max(0, i - a):i + z]).replace("\n", " ")
found = {}
for site, host in [("https://www.coppercolorado.com/the-mountain/trail-lift-info/winter-trail-report/", "coppercolorado.com"),
                   ("https://www.eldora.com/the-mountain/conditions-weather/current-conditions-forecast", "eldora.com")]:
    h = text(site); base = re.match(r"https?://[^/]+", site).group(0)
    for s in re.findall(r'<script[^>]+src="([^"]+)"', h):
        u = s if s.startswith("http") else base + s
        b = text(u)
        if "waitTimeSec" not in b: continue
        print("=== BUNDLE", u, len(b))
        # 1) every place an object gets a waitTime / waitTimeSecs key built (the producer, not the table)
        for pat in [r"waitTimeSecs?\s*:", r"waitTime\s*:\s*\{", r"wait_time", r"lift[_-]?wait", r"skilynx|liftlines?|lineCam|waitTimes?Url|waitTimes?Api"]:
            for m in list(re.finditer(pat, b, re.I))[:5]:
                print(f"PROD[{pat[:14]}]", ctx(b, m.start(), 400, 300))
        # 2) the lifts action the lift table dispatches ($b.Rj in round 5): find the module export and its body
        for m in list(re.finditer(r"\bRj\s*:\s*\(\)\s*=>\s*([A-Za-z_$][\w$]*)", b))[:6]:
            fn = m.group(1)
            print("EXPORT Rj ->", fn, "|", ctx(b, m.start(), 150, 150))
            for d in list(re.finditer(r"(?:const |let |var |,|;)\s*" + re.escape(fn) + r"\s*=", b))[:3]:
                print("  DEF", fn, ctx(b, d.start(), 50, 900))
        # 3) template strings / literals that build API urls
        for m in sorted(set(re.findall(r"[`\"']([^`\"'\s]{0,60}(?:/dor/|/lifts|/lift-|wait)[^`\"'\s]{0,80})[`\"']", b)))[:80]:
            print("LIT", m)
        for m in list(re.finditer(r"https://api\.", b))[:6]:
            print("APIBASE", ctx(b, m.start(), 200, 250))
        for m in list(re.finditer(r"[\"'`]/api/v[12]", b))[:20]:
            print("APIV", ctx(b, m.start(), 120, 200))
        for m in list(re.finditer(r"graphql", b, re.I))[:6]:
            print("GQL", ctx(b, m.start(), 200, 400))
    # 4) candidate endpoints, report lift keys and any non-empty wait-ish value
    api = "https://api." + host
    cands = ["/api/v1/dor/drupal/lifts", "/api/v2/dor/drupal/lifts", "/api/v1/dor/lifts", "/api/v2/dor/lifts", "/api/v1/lifts", "/api/v2/lifts",
             "/api/v1/dor/drupal/lifts?waitTimes=1", "/api/v1/dor/wait-times", "/api/v1/dor/drupal/wait-times", "/api/v1/dor/lift-wait-times",
             "/api/v2/dor/wait-times", "/api/v1/wait-times", "/api/v1/dor/agent-friendly/lifts", "/api/v1/dor/sierra/lifts", "/api/v1/dor/skilynx/lifts",
             "/api/v1/dor/drupal/lift-wait-times", "/api/v1/dor/conditions", "/api/v2/dor/conditions", "/api/v1/dor/drupal/trails?type=lift"]
    for g in cands:
        try:
            st, hd, body = get(api + g, timeout=20, headers={"Accept": "application/json", "Origin": "https://www." + host, "Referer": "https://www." + host + "/"})
            j = None
            try: j = json.loads(body)
            except Exception: pass
            keys, waits = "", []
            if isinstance(j, list) and j and isinstance(j[0], dict):
                keys = sorted(j[0].keys())
                for x in j:
                    for k, v in x.items():
                        if re.search(r"(?i)wait|occup|capac|line", k) and v not in ("", None, "--", 0, {}, []):
                            waits.append((x.get("name"), k, v))
            elif isinstance(j, dict):
                keys = sorted(j.keys())[:30]
                waits = re.findall(r'"[A-Za-z_]*[Ww]ait[A-Za-z_]*"\s*:\s*[^,}\]]{1,40}', body)[:12]
            print("GET", st, len(body), api + g, "KEYS", keys, "WAITS", waits[:12])
            open("probe_out/r6_" + re.sub(r"[^A-Za-z0-9]+", "_", host + g)[-90:] + ".txt", "w").write(body[:300000])
        except Exception as e:
            print("GETERR", api + g, str(e)[:90])
print("=== MTN POWDER (Winter Park 5, A-Basin 93, Copper 55, Eldora 56)")
for rid in (5, 93, 55, 56):
    try:
        st, hd, body = get(f"https://mtnpowder.com/feed?resortId={rid}", timeout=20)
        j = json.loads(body); vals = {}
        for a in j.get("MountainAreas") or []:
            for l in a.get("Lifts") or []:
                vals[l.get("Name")] = (l.get("StatusEnglish"), l.get("WaitTime"), l.get("WaitTimeString"), l.get("WaitTimeStatus"))
        print("MTNP", rid, j.get("Name"), j.get("LastUpdate"), "lifts", len(vals), json.dumps(dict(list(vals.items())[:40]))[:1500])
    except Exception as e:
        print("MTNPERR", rid, str(e)[:90])
