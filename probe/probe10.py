"""Round 10 (Nov 29, lifts running): every place a wait time might be published for the four resorts.
1) Mtn Powder feeds for Winter Park (5) and A-Basin (93): every key on every lift, and every wait-ish value.
2) POWDR drupal lifts for Copper and Eldora while lifts run: any wait/occupancy value.
3) Winter Park's and A-Basin's own lift status pages and their scripts: where a wait time is drawn from."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out/r10", exist_ok=True)
def save(name, body): open("probe_out/r10/" + name, "w").write(body if isinstance(body, str) else json.dumps(body))
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if re.search(r"(?i)wait|line|queue|occup|busy|crowd", k): yield path + "." + k, v
            yield from walk(v, path + "." + k)
    elif isinstance(o, list):
        for i, v in enumerate(o[:500]): yield from walk(v, f"{path}[{i}]")
print("=== 1) MTN POWDER")
for rid, nm in ((5, "winterpark"), (93, "abasin")):
    for u in (f"https://mtnpowder.com/feed?resortId={rid}", f"https://mtnpowder.com/feed/v3.json?bearer_token=&resortId%5B%5D={rid}"):
        try:
            st, hd, body = get(u, timeout=25); save(f"mtnp_{nm}_{len(u)}.json", body)
            j = json.loads(body); keys = set(); vals = {}
            for a in j.get("MountainAreas") or []:
                for l in a.get("Lifts") or []:
                    keys |= set(l)
                    w = {k: l.get(k) for k in l if re.search(r"(?i)wait|line|queue|occup", k)}
                    if (l.get("StatusEnglish") or "").lower().startswith("open"): vals[l.get("Name")] = w
            print("MTNP", nm, st, len(body), "LastUpdate", j.get("LastUpdate"), "\n  LIFT KEYS", sorted(keys), "\n  OPEN LIFTS", json.dumps(vals)[:1500])
            other = [(p, v) for p, v in walk(j) if v not in (None, "", "--", 0, [], {}) and "Lifts" not in p][:20]
            print("  OTHER WAITISH", other)
        except Exception as e:
            print("MTNPERR", nm, u, str(e)[:150])
print("=== 2) POWDR")
for host, nm in (("coppercolorado.com", "copper"), ("eldora.com", "eldora")):
    try:
        st, hd, body = get(f"https://api.{host}/api/v1/dor/drupal/lifts", timeout=25, headers={"Accept": "application/json"}); save(f"powdr_{nm}.json", body)
        j = json.loads(body)
        opn = [x for x in j if str(x.get("status", "")).lower().startswith("open")]
        print("POWDR", nm, st, len(j), "lifts", len(opn), "open; keys", sorted(j[0].keys()) if j else None)
        for x in opn[:12]: print("   ", x.get("name"), {k: x.get(k) for k in x if re.search(r"(?i)wait|occup|capac|line", k)})
    except Exception as e:
        print("POWDRERR", nm, str(e)[:150])
print("=== 3) RESORT SITES")
pages = {"winterpark": ["https://www.winterparkresort.com/the-mountain/mountain-report", "https://www.winterparkresort.com/the-mountain/lift-and-terrain-status"],
         "abasin": ["https://www.arapahoebasin.com/snow-report/", "https://www.arapahoebasin.com/lift-and-trail-status/", "https://www.arapahoebasin.com/the-mountain/lifts-trails/"]}
for nm, urls in pages.items():
    for u in urls:
        h = text(u)
        if not h: continue
        save(f"site_{nm}_{abs(hash(u)) % 10000}.html", h)
        print("PAGE", nm, u, len(h), "wait mentions", len(re.findall(r"(?i)wait", h)))
        for m in list(re.finditer(r"(?i)wait[ _-]?time", h))[:6]:
            print("   CTX", unesc(h[max(0, m.start() - 200):m.start() + 250]).replace("\n", " "))
        for m in sorted(set(re.findall(r"https?://[A-Za-z0-9.-]*(?:mtnpowder|alterra|ikon|skilynx|liftlines|api)[A-Za-z0-9./_?=&%-]*", unesc(h))))[:30]:
            print("   URL", m)
        base = re.match(r"https?://[^/]+", u).group(0)
        for s in re.findall(r'<script[^>]+src="([^"]+)"', h)[:40]:
            su = s if s.startswith("http") else base + s
            if any(k in su for k in ("googletag", "gtm", "facebook", "hotjar", "onetrust", "recaptcha", "doubleclick")): continue
            b = text(su)
            if re.search(r"(?i)waitTime|wait_time|liftWait", b):
                print("   SCRIPT", su, len(b))
                for m in list(re.finditer(r"(?i)waitTime|wait_time|liftWait", b))[:8]:
                    print("      ", unesc(b[max(0, m.start() - 220):m.start() + 220]).replace("\n", " "))
                for m in sorted(set(re.findall(r"https?://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._/{}-]*)?", b)))[:40]:
                    if re.search(r"(?i)api|feed|mtnpowder|lift|dor|report", m): print("       HOST", m)
