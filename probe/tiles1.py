#!/usr/bin/env python3
"""Probe: TomTom Traffic Flow vector tiles over every side-road stretch, at zoom 12 and zoom 13.

Usage: python3 -I probe/tiles1.py ROUTES_NOW_JSON OUT_DIR
Needs TOMTOM_API_KEY. Spends one Traffic Flow tile request per tile (about 121 in all), from the tile
allowance (200K a month). Routing and flow-segment allowances are not touched.

Questions it answers, per zoom:
  1. Which roads the tiles carry (road types and categories), and how much of each stretch they cover.
  2. Whether each direction of a road comes separately, and which way the lines run (checked on the
     divided highways, where the two directions are separate roadways).
  3. What the tile speeds add up to in delay minutes, next to the routing delays logged in the same
     quarter hour (data/routes_now.json from main).

Writes OUT_DIR/summary.json, OUT_DIR/summary.md and the raw tiles in OUT_DIR/raw/.
"""
import json, math, os, struct, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

ZOOMS = (12, 13)
URL = "https://api.tomtom.com/traffic/map/4/tile/flow/relative/{z}/{x}/{y}.pbf"
PARAMS = {"roadTypes": "[0,1,2,3,4,5,6]",
          "tags": "[road_type,traffic_level,traffic_road_coverage,left_hand_traffic,road_closure,road_category,road_subcategory]"}
STEP_M = 100                      # a stretch is sampled every 100 m
MATCH_M = {12: 60, 13: 40}        # a tile road counts when it passes this close to the sample
SLACK_M = {12: 20, 13: 15}        # ...and no farther than this beyond the nearest tile road
ALIGN = 0.7                       # cosine between the road piece and the direction of travel
FRESH_MIN = 25                    # routing readings older than this (vs the probe) aren't compared
CELL = 256                        # grid cell (tile pixels) for the nearest-road lookup


# ---------- Mapbox Vector Tile decoding (protobuf, no dependencies) ----------

def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        if c < 0x80:
            return r, i
        s += 7


def _fields(b):
    i, n = 0, len(b)
    while i < n:
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 1:
            v, i = b[i:i + 8], i + 8
        elif w == 2:
            ln, i = _varint(b, i)
            v, i = b[i:i + ln], i + ln
        elif w == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError(f"wire type {w}")
        yield f, w, v


def _packed(b):
    out, i = [], 0
    while i < len(b):
        v, i = _varint(b, i)
        out.append(v)
    return out


def _zz(n):
    return (n >> 1) ^ -(n & 1)


def _value(b):
    for f, w, v in _fields(b):
        if f == 1:
            return v.decode("utf-8", "replace")
        if f == 2:
            return struct.unpack("<f", v)[0]
        if f == 3:
            return struct.unpack("<d", v)[0]
        if f == 4:
            return v - (1 << 64) if v >= 1 << 63 else v
        if f == 5:
            return v
        if f == 6:
            return _zz(v)
        if f == 7:
            return bool(v)
    return None


def _lines(geom):
    """MVT geometry commands to a list of lines [(x, y), ...] in tile pixels (y down)."""
    lines, cur, x, y, i = [], None, 0, 0, 0
    while i < len(geom):
        cid, cnt = geom[i] & 7, geom[i] >> 3
        i += 1
        if cid in (1, 2):
            for _ in range(cnt):
                x += _zz(geom[i])
                y += _zz(geom[i + 1])
                i += 2
                if cid == 1:
                    cur = [(x, y)]
                    lines.append(cur)
                else:
                    cur.append((x, y))
        elif cid == 7:
            if cur:
                cur.append(cur[0])
        else:
            raise ValueError(f"geometry command {cid}")
    return [ln for ln in lines if len(ln) > 1]


def decode_tile(b):
    layers = []
    for f, _, v in _fields(b):
        if f != 3:
            continue
        name, keys, vals, feats, extent = "", [], [], [], 4096
        for lf, _, lv in _fields(v):
            if lf == 1:
                name = lv.decode("utf-8", "replace")
            elif lf == 2:
                feats.append(lv)
            elif lf == 3:
                keys.append(lv.decode("utf-8", "replace"))
            elif lf == 4:
                vals.append(_value(lv))
            elif lf == 5:
                extent = lv
        out = []
        for fb in feats:
            tags, geom, typ = [], [], 0
            for ff, fw, fv in _fields(fb):
                if ff == 2:
                    tags += _packed(fv) if fw == 2 else [fv]
                elif ff == 3:
                    typ = fv
                elif ff == 4:
                    geom += _packed(fv) if fw == 2 else [fv]
            props = {keys[tags[j]]: vals[tags[j + 1]] for j in range(0, len(tags) - 1, 2)}
            out.append({"type": typ, "props": props, "lines": _lines(geom) if typ == 2 else []})
        layers.append({"name": name, "extent": extent, "features": out})
    return layers


# ---------- tiles and geometry ----------

def tile_of(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y                    # fractional tile coordinates


def m_per_px(lat, z, extent):
    return 40075016.686 * math.cos(math.radians(lat)) / (2 ** z) / extent


def resample(line):
    """Pieces of about STEP_M along a [lat, lon] line: (lat, lon, next lat, next lon, length m) per piece."""
    out = []
    for (a0, o0), (a1, o1) in zip(line, line[1:]):
        kx = 111320 * math.cos(math.radians((a0 + a1) / 2))
        d = math.hypot((o1 - o0) * kx, (a1 - a0) * 110540)
        if d < 0.5:
            continue
        k = max(1, round(d / STEP_M))
        for j in range(k):
            t0, t1 = j / k, (j + 1) / k
            out.append((a0 + (a1 - a0) * t0, o0 + (o1 - o0) * t0, a0 + (a1 - a0) * t1, o0 + (o1 - o0) * t1, d / k))
    return out


class TileIndex:
    """Road pieces of one tile in a coarse grid, for nearest-piece lookups in tile pixels."""

    def __init__(self, layers):
        self.extent, self.grid, self.features = 4096, {}, []
        for L in layers:
            self.extent = L["extent"]
            for ft in L["features"]:
                fi = len(self.features)
                self.features.append(ft["props"])
                for ln in ft["lines"]:
                    for (x0, y0), (x1, y1) in zip(ln, ln[1:]):
                        if x0 == x1 and y0 == y1:
                            continue
                        p = (x0, y0, x1, y1, fi)
                        for cx in range(int(min(x0, x1) // CELL), int(max(x0, x1) // CELL) + 1):
                            for cy in range(int(min(y0, y1) // CELL), int(max(y0, y1) // CELL) + 1):
                                self.grid.setdefault((cx, cy), []).append(p)

    def near(self, px, py, r):
        seen = set()
        for cx in range(int((px - r) // CELL), int((px + r) // CELL) + 1):
            for cy in range(int((py - r) // CELL), int((py + r) // CELL) + 1):
                for p in self.grid.get((cx, cy), ()):
                    if id(p) in seen:
                        continue
                    seen.add(id(p))
                    yield p


def seg_dist(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)


def match_sample(idx, z, tx, ty, s):
    """Nearest tile road running the same way as travel, and the nearest running the other way."""
    lat0, lon0, lat1, lon1, _ = s
    ax, ay = tile_of((lat0 + lat1) / 2, (lon0 + lon1) / 2, z)
    bx0, by0 = tile_of(lat0, lon0, z)
    bx1, by1 = tile_of(lat1, lon1, z)
    E = idx.extent
    px, py = (ax - tx) * E, (ay - ty) * E
    vx, vy = (bx1 - bx0) * E, (by1 - by0) * E
    vn = math.hypot(vx, vy) or 1
    r = MATCH_M[z] / m_per_px((lat0 + lat1) / 2, z, E)
    mpp = m_per_px((lat0 + lat1) / 2, z, E)
    best, d_any = {"same": None, "opp": None}, None
    for x0, y0, x1, y1, fi in idx.near(px, py, r):
        d = seg_dist(px, py, x0, y0, x1, y1)
        if d > r:
            continue
        d_any = d if d_any is None else min(d_any, d)
        ux, uy = x1 - x0, y1 - y0
        cos = (ux * vx + uy * vy) / (math.hypot(ux, uy) * vn)
        k = "same" if cos >= ALIGN else "opp" if cos <= -ALIGN else None
        if k and (best[k] is None or d < best[k][0]):
            best[k] = (d, fi)
    # On switchbacks the next leg of the same road runs the other way a few dozen meters off. When the road
    # itself is right here, a match well beyond it is that other leg, not this one.
    slack = SLACK_M[z] / mpp
    for k, v in best.items():
        if v is not None and v[0] > d_any + slack:
            best[k] = None
    return {k: (None if v is None else {"m": round(v[0] * mpp, 1), "props": idx.features[v[1]]}) for k, v in best.items()}


# ---------- the probe ----------

def fetch_tile(z, x, y, key, raw_brackets=True):
    # TomTom's own example sends the brackets as is; a 400 retries once with them percent-encoded.
    q = urllib.parse.urlencode({"key": key, **PARAMS}, safe="[]," if raw_brackets else "")
    url = URL.format(z=z, x=x, y=y) + "?" + q
    for attempt in (1, 2, 3):
        time.sleep(0.2)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/x-protobuf"}), timeout=30) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode("utf-8", "replace").replace(key, "KEY")
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 * attempt)
                continue
            if e.code == 400 and raw_brackets:
                return fetch_tile(z, x, y, key, raw_brackets=False)
            return e.code, body.encode(), dict(e.headers or {})
        except Exception as e:
            if attempt < 3:
                time.sleep(2 * attempt)
                continue
            return 0, str(e).replace(key, "KEY").encode(), {}


def stretches(routes_now):
    """Every timed stretch (route, direction, stretch) with its line in travel order."""
    out = []
    for rk, R in routes_now["routes"].items():
        for d in ("W", "E"):
            x = R.get(d)
            if not x:
                continue
            for s in x.get("segs") or []:
                if s.get("line") and len(s["line"]) > 1:
                    out.append({"route": rk, "dir": d, "key": s["key"], "from": s["from"], "to": s["to"],
                                "km": s.get("km"), "free_min": s.get("free_min"), "delay_min": s.get("delay_min"),
                                "at": x.get("at"), "line": s["line"]})
    return out


def run(routes_now, out_dir, fetch, now=None):
    now = now or datetime.now(timezone.utc)
    os.makedirs(os.path.join(out_dir, "raw"), exist_ok=True)
    S = stretches(routes_now)
    for s in S:
        s["samples"] = resample(s["line"])
    result = {"probe_at": now.astimezone().isoformat(timespec="seconds"), "routes_now_updated": routes_now.get("updated"),
              "params": PARAMS, "match_m": MATCH_M, "zooms": {}}
    for z in ZOOMS:
        need = sorted({tuple(int(c) for c in tile_of((a0 + a1) / 2, (o0 + o1) / 2, z))
                       for s in S for a0, o0, a1, o1, _ in s["samples"]})
        tiles, idx, levels = {}, {}, {}
        for x, y in need:
            st, body, hdr = fetch(z, x, y)
            info = {"status": st, "bytes": len(body)}
            if st == 200:
                with open(os.path.join(out_dir, "raw", f"z{z}_{x}_{y}.pbf"), "wb") as f:
                    f.write(body)
                try:
                    layers = decode_tile(body)
                    idx[(x, y)] = TileIndex(layers)
                    cnt = {}
                    for L in layers:
                        for ft in L["features"]:
                            p = ft["props"]
                            k = f'{p.get("road_type")} | {p.get("road_category")}/{p.get("road_subcategory", "")} | {p.get("traffic_road_coverage")}'
                            cnt[k] = cnt.get(k, 0) + 1
                            lv = p.get("traffic_level")
                            if isinstance(lv, (int, float)):
                                levels[round(lv, 3)] = levels.get(round(lv, 3), 0) + 1
                    info.update(layers=[L["name"] for L in layers], features=sum(len(L["features"]) for L in layers), kinds=cnt)
                except Exception as e:
                    info["decode_error"] = str(e)
            else:
                info["error"] = body[:300].decode("utf-8", "replace")
            tiles[f"{x},{y}"] = info
        # per stretch
        rows, conv = [], {}
        for s in S:
            n = {"same": 0, "opp_only": 0, "none": 0, "no_tile": 0}
            w_tot = t_rel = 0.0
            types, closed, rels, both, differ = {}, 0, [], 0, 0
            for smp in s["samples"]:
                lat, lon = (smp[0] + smp[2]) / 2, (smp[1] + smp[3]) / 2
                fx, fy = tile_of(lat, lon, z)
                tx, ty = int(fx), int(fy)
                w = smp[4]
                w_tot += w
                if (tx, ty) not in idx:
                    n["no_tile"] += 1
                    t_rel += w
                    continue
                m = match_sample(idx[(tx, ty)], z, tx, ty, smp)
                if m["same"]:
                    n["same"] += 1
                    p = m["same"]["props"]
                    rt = p.get("road_type")
                    types[rt] = types.get(rt, 0) + 1
                    lv = p.get("traffic_level")
                    if p.get("road_closure"):
                        closed += 1
                    rel = lv if isinstance(lv, (int, float)) and lv > 0 else 1.0
                    rels.append(rel)
                    t_rel += w / max(rel, 0.05)
                    c = conv.setdefault(rt, {"same": 0, "opp_only": 0, "full": 0, "one_side": 0})
                    c["same"] += 1
                    if p.get("traffic_road_coverage") in ("full", "one_side"):
                        c[p["traffic_road_coverage"]] += 1
                    if m["opp"]:
                        both += 1
                        ol = m["opp"]["props"].get("traffic_level")
                        if isinstance(ol, (int, float)) and isinstance(lv, (int, float)) and abs(ol - lv) > 0.02:
                            differ += 1
                elif m["opp"]:
                    n["opp_only"] += 1
                    t_rel += w
                    rt = m["opp"]["props"].get("road_type")
                    conv.setdefault(rt, {"same": 0, "opp_only": 0, "full": 0, "one_side": 0})["opp_only"] += 1
                else:
                    n["none"] += 1
                    t_rel += w
            tot = len(s["samples"]) or 1
            fm = s["free_min"] or 0
            t_tile = fm * t_rel / w_tot if w_tot else None
            age = None
            if s["at"]:
                age = round((now - datetime.fromisoformat(s["at"])).total_seconds() / 60)
            rows.append({"route": s["route"], "dir": s["dir"], "stretch": f'{s["from"]}>{s["to"]}', "km": s["km"],
                         "samples": len(s["samples"]), "covered_pct": round(100 * n["same"] / tot),
                         "opp_only_pct": round(100 * n["opp_only"] / tot), "none_pct": round(100 * n["none"] / tot),
                         "no_tile_pct": round(100 * n["no_tile"] / tot), "road_types": types,
                         "both_ways_pct": round(100 * both / tot), "ways_differ": differ, "closed_samples": closed,
                         "rel_min": round(min(rels), 3) if rels else None,
                         "rel_mean": round(sum(rels) / len(rels), 3) if rels else None,
                         "free_min": fm, "tile_delay_min": None if t_tile is None else round(t_tile - fm, 1),
                         "routing_delay_min": s["delay_min"], "routing_age_min": age,
                         "comparable": age is not None and age <= FRESH_MIN})
        result["zooms"][str(z)] = {"tiles_requested": len(need), "tiles_ok": sum(1 for t in tiles.values() if t["status"] == 200),
                                   "bytes": sum(t["bytes"] for t in tiles.values()), "tiles": tiles,
                                   "level_values": {str(k): v for k, v in sorted(levels.items())},
                                   "direction_by_road_type": conv, "stretches": rows}
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(result, f, indent=1)
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write(report(result))
    return result


def report(r):
    out = [f"# Flow tile probe, {r['probe_at']}", f"routes_now.json updated {r['routes_now_updated']}", ""]
    for z, Z in r["zooms"].items():
        out += [f"## Zoom {z}: {Z['tiles_ok']}/{Z['tiles_requested']} tiles, {Z['bytes'] // 1024} KB",
                f"Distinct traffic_level values: {len(Z['level_values'])}", "",
                "Direction check by road type (same = a road running the way we travel; opp only = only the reverse):"]
        for rt, c in sorted(Z["direction_by_road_type"].items(), key=lambda kv: str(kv[0])):
            out.append(f"- {rt}: same {c['same']}, opp only {c['opp_only']}, full {c['full']}, one_side {c['one_side']}")
        out += ["", "| route | dir | stretch | km | covered | opp only | none | both ways | tile delay | routing delay (age) |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for s in Z["stretches"]:
            rd = f"{s['routing_delay_min']} ({s['routing_age_min']} min)" if s["routing_age_min"] is not None else "-"
            out.append(f"| {s['route']} | {s['dir']} | {s['stretch']} | {s['km']} | {s['covered_pct']}% | {s['opp_only_pct']}% | "
                       f"{s['none_pct'] + s['no_tile_pct']}% | {s['both_ways_pct']}% | {s['tile_delay_min']} | {rd} |")
        bad = {k: v for k, v in Z["tiles"].items() if v["status"] != 200}
        if bad:
            out += ["", "Failed tiles:"] + [f"- {k}: {v['status']} {v.get('error', '')[:120]}" for k, v in bad.items()]
        out.append("")
    return "\n".join(out)


def main():
    key = os.environ.get("TOMTOM_API_KEY", "")
    if not key:
        sys.exit("TOMTOM_API_KEY is not set")
    routes_now = json.load(open(sys.argv[1]))
    r = run(routes_now, sys.argv[2], lambda z, x, y: fetch_tile(z, x, y, key))
    print(open(os.path.join(sys.argv[2], "summary.md")).read())
    for z, Z in r["zooms"].items():
        print(f"zoom {z}: {Z['tiles_ok']}/{Z['tiles_requested']} tiles")


if __name__ == "__main__":
    main()
