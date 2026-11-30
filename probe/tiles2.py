#!/usr/bin/env python3
"""Probe round 2: the last stretch to Eldora (Nederland to the ski area) was missing from the zoom 12 and 13
tiles requested with road types 0 to 6. Ask again for that stretch only, with every road type (0 to 8), at
zoom 13 and 14. About 10 tile requests.

Usage: python3 -I probe/tiles2.py ROUTES_NOW_JSON OUT_DIR
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles1 as T

T.ZOOMS = (13, 14)
T.MATCH_M[14], T.SLACK_M[14] = 30, 12
T.PARAMS = dict(T.PARAMS, roadTypes="[0,1,2,3,4,5,6,7,8]")
KEEP = {"nederland>eldora"}

key = os.environ.get("TOMTOM_API_KEY", "")
if not key:
    sys.exit("TOMTOM_API_KEY is not set")
rn = json.load(open(sys.argv[1]))
for R in rn["routes"].values():
    for d in ("W", "E"):
        if R.get(d):
            R[d]["segs"] = [s for s in R[d].get("segs") or [] if s.get("key") in KEEP]
T.run(rn, sys.argv[2], lambda z, x, y: T.fetch_tile(z, x, y, key))
print(open(os.path.join(sys.argv[2], "summary.md")).read())
