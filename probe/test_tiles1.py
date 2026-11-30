"""Offline test of probe/tiles1.py on synthetic tiles built from the logged route lines."""
import json, math, os, sys, tempfile
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe"))
import mapbox_vector_tile
import tiles1 as T

routes_now = json.load(open(sys.argv[1]))
R = routes_now["routes"]


def seg(route, d, key):
    return next(s for s in R[route][d]["segs"] if s["key"] == key)


# Roads drawn in the fake tiles: (line in drawing order, properties)
ROADS = [
    # Berthoud: one shared two-way geometry, drawn once per side. Westbound side slow (0.5), eastbound 0.9.
    (seg("berthoud", "W", "empire>winterpark")["line"], {"road_type": "Major road", "traffic_level": 0.5, "traffic_road_coverage": "one_side"}),
    (list(reversed(seg("berthoud", "W", "empire>winterpark")["line"])), {"road_type": "Major road", "traffic_level": 0.9, "traffic_road_coverage": "one_side"}),
    # I-70 Denver to exit 261: separate carriageways (the logged W and E lines), each one way.
    (seg("canyon", "W", "i25i70>x261")["line"], {"road_type": "Motorway", "traffic_level": 1.0, "traffic_road_coverage": "full"}),
    (seg("canyon", "E", "i25i70>x261")["line"], {"road_type": "Motorway", "traffic_level": 0.8, "traffic_road_coverage": "full"}),
    # Loveland Pass up from exit 216: closed, drawn heading up only.
    (seg("pass", "W", "x216>abasin")["line"], {"road_type": "Major road", "traffic_level": 0.0, "traffic_road_coverage": "one_side", "road_closure": True}),
]


def fake_fetch(z, x, y):
    feats = []
    for line, props in ROADS:
        pts = [(round((fx - x) * 4096), round((fy - y) * 4096)) for fx, fy in (T.tile_of(a, o, z) for a, o in line)]
        inb = [-500 <= px <= 4600 and -500 <= py <= 4600 for px, py in pts]
        # keep each in-box point plus its neighbors, so pieces crossing the tile edge survive (as a real tile's margin does)
        keep = [inb[i] or (i > 0 and inb[i - 1]) or (i + 1 < len(pts) and inb[i + 1]) for i in range(len(pts))]
        run = []
        for p, k in zip(pts + [None], keep + [False]):
            if k:
                run.append(p)
            else:
                if len(run) > 1:
                    feats.append({"geometry": "LINESTRING(" + ",".join(f"{a} {b}" for a, b in run) + ")", "properties": props})
                run = []
    b = mapbox_vector_tile.encode([{"name": "Traffic flow", "features": feats}],
                                  default_options={"extents": 4096, "y_coord_down": True})
    return 200, b, {}


# 1. Decoder agrees with the reference library.
z, (x, y) = 12, tuple(int(c) for c in T.tile_of(39.80, -105.77, 12))
b = fake_fetch(z, x, y)[1]
mine = T.decode_tile(b)
ref = mapbox_vector_tile.decode(b, default_options={"y_coord_down": True})
rf = ref["Traffic flow"]["features"]
assert len(mine[0]["features"]) == len(rf), (len(mine[0]["features"]), len(rf))
for a, r in zip(mine[0]["features"], rf):
    assert a["props"] == r["properties"], (a["props"], r["properties"])
    g = r["geometry"]
    lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
    assert [[tuple(p) for p in ln] for ln in lines] == [[tuple(p) for p in ln] for ln in a["lines"]]
print("decoder matches mapbox_vector_tile on", len(rf), "features")

# 2. Whole probe on the fake tiles.
out = tempfile.mkdtemp()
now = datetime.fromisoformat("2026-11-29T20:20:00-07:00")
res = T.run(routes_now, out, fake_fetch, now=now)
for zz, Z in res["zooms"].items():
    rows = {(s["route"], s["dir"], s["stretch"]): s for s in Z["stretches"]}
    bw, be = rows[("berthoud", "W", "empire>winterpark")], rows[("berthoud", "E", "winterpark>empire")]
    iw, ie = rows[("canyon", "W", "i25i70>x261")], rows[("canyon", "E", "x261>i25i70")]
    pw = rows[("pass", "W", "x216>abasin")]
    eb = rows[("eldora_boulder", "E", "nederland>boulder")]
    print(f"z{zz}: tiles {Z['tiles_requested']}",
          f"| Berthoud W cov {bw['covered_pct']}% rel {bw['rel_mean']} delay {bw['tile_delay_min']} (free {bw['free_min']})",
          f"| Berthoud E cov {be['covered_pct']}% rel {be['rel_mean']} delay {be['tile_delay_min']} both {be['both_ways_pct']}% differ {be['ways_differ']}",
          f"| I-70 W rel {iw['rel_mean']} delay {iw['tile_delay_min']}, E rel {ie['rel_mean']} delay {ie['tile_delay_min']} cov {ie['covered_pct']}%",
          f"| pass W closed {pw['closed_samples']}/{pw['samples']}",
          f"| pass E (not drawn that way) cov {rows[('pass', 'E', 'abasin>x216')]['covered_pct']}% opp-only {rows[('pass', 'E', 'abasin>x216')]['opp_only_pct']}%",
          f"| Eldora none {eb['none_pct']}%")
    assert bw["covered_pct"] >= 95 and abs(bw["rel_mean"] - 0.5) < 0.01
    assert abs(bw["tile_delay_min"] - bw["free_min"]) < 0.6
    assert be["covered_pct"] >= 95 and abs(be["rel_mean"] - 0.9) < 0.01 and be["both_ways_pct"] >= 95
    assert abs(be["tile_delay_min"] - be["free_min"] * (1 / 0.9 - 1)) < 0.3
    assert iw["rel_mean"] == 1.0 and abs(ie["rel_mean"] - 0.8) < 0.01 and ie["covered_pct"] >= 95
    assert pw["closed_samples"] >= 0.95 * pw["samples"]
    assert rows[("pass", "E", "abasin>x216")]["opp_only_pct"] >= 90
    assert eb["none_pct"] + eb["no_tile_pct"] == 100
    print("  direction by road type:", Z["direction_by_road_type"])
print(open(os.path.join(out, "summary.md")).read()[:1500])
print("ALL CHECKS PASSED")
