"""Round 8: the two lift endpoints the sites' own code reads besides drupal/lifts: /dor/status (trail report,
waitTime.waitTimeSec per item) and /dor/lift-trail-report. Save them and show every wait field."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out/r8", exist_ok=True)
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if re.search(r"(?i)wait|occup|capac", k): yield path + "." + k, v
            yield from walk(v, path + "." + k)
    elif isinstance(o, list):
        for i, v in enumerate(o[:400]): yield from walk(v, f"{path}[{i}]")
for host in ("coppercolorado.com", "eldora.com"):
    for p in ["/dor/status", "/dor/lift-trail-report?alphabetical=", "/dor/lift-trail-report?alphabetical=true", "/dor/leaderboard"]:
        u = f"https://api.{host}/api/v1" + p
        try:
            st, hd, body = get(u, timeout=25, headers={"Accept": "application/json", "Origin": "https://www." + host, "Referer": "https://www." + host + "/"})
            open("probe_out/r8/" + re.sub(r"[^A-Za-z0-9]+", "_", host + p)[:80] + ".json", "w").write(body)
            j = json.loads(body)
            top = list(j.keys())[:20] if isinstance(j, dict) else f"list[{len(j)}]"
            hits = list(walk(j))
            print("GET", st, len(body), u, "TOP", top, "WAITFIELDS", len(hits))
            for k, v in hits[:25]: print("   ", k, json.dumps(v)[:160])
        except Exception as e:
            print("GETERR", u, str(e)[:120])
