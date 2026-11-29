"""Round 12 (Ian asked to retry the app route, Nov 29 4:39 PM): the SkiLynx apps (Copper, Ikon Pass) read lift status,
with wait_time / wait_time_string per lift, from https://api.app.skilynx.com/api/resorts/view/{guid}.json (round 11e).
One plain GET per resort, no keys, tokens or logins. If it wants auth, stop there."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out/r12", exist_ok=True)
CANDS = {"copper_app": "fb7d25dc-ba6f-11e5-a3bd-8cd177ddee12", "copper_ikon": "3d7f3bd2-81a0-11e9-a90b-2157539c138b",
         "winterpark_ikon": "56f576a8-b308-45b9-9692-06a8fdc5e732", "abasin_ikon": "56f6df89-c688-44d9-a43d-064dfdc5e732",
         "eldora_ikon": "5cfb25f4-0c08-4571-9007-06b4fdc5e732"}
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if re.search(r"(?i)wait", k): yield path + "." + k, v
            yield from walk(v, path + "." + k)
    elif isinstance(o, list):
        for i, v in enumerate(o[:600]): yield from walk(v, f"{path}[{i}]")
for nm, g in CANDS.items():
    u = f"https://api.app.skilynx.com/api/resorts/view/{g}.json"
    try:
        st, hd, body = get(u, timeout=25, headers={"Accept": "application/json"})
        open(f"probe_out/r12/{nm}.json", "w").write(body[:2000000])
        print("GET", st, len(body), nm, u)
        try:
            j = json.loads(body)
        except Exception:
            print("   not json:", body[:200].replace("\n", " ")); continue
        print("   top keys:", list(j.keys())[:25] if isinstance(j, dict) else type(j).__name__)
        hits = list(walk(j))
        print("   wait fields:", len(hits))
        nz = [(p, v) for p, v in hits if v not in (None, "", 0, "0", "--")]
        for p, v in (nz or hits)[:14]: print("     ", p, json.dumps(v)[:120])
        # lift names next to their waits, if lifts are listed
        for p, v in walk(j):
            pass
    except Exception as e:
        print("ERR", nm, str(e)[:160])
