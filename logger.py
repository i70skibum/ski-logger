#!/usr/bin/env python3
"""
Ski dashboard data logger.

Runs every 15 minutes on GitHub Actions and appends snapshots to CSV files in data/.
Standard library only, so there is nothing to install.

Sources
  - SNOTEL (USDA NRCS): hourly snow depth, snow water equivalent, temperature near each resort
  - National Weather Service: 72-hour forecast summaries per resort, plus the Boulder office
    forecast discussion (the forecasters' written reasoning)
  - CDOT COtrip events (no key): closures, traction/chain laws, winter driving, incidents, road work
  - CDOT COtrip, with a free key in the CDOT_API_KEY secret: I-70 speeds from Copper to C-470
    (wide CSV, one column per segment), official road conditions when they change, and
    segment travel times when CDOT reports them

Each source is independent: if one fails, the others still log, and the failure goes to
data/errors.csv.
"""
import csv
import hashlib
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DENVER = ZoneInfo("America/Denver")
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("SKI_DATA_DIR", os.path.join(ROOT, "data"))
STATE_PATH = os.path.join(DATA, "state.json")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Forecast points sit roughly mid-mountain. SNOTEL stations are the nearest long-record
# sites: Grizzly Peak is the usual proxy for A-Basin, Berthoud Summit for Winter Park.
RESORTS = {
    "copper":     {"name": "Copper Mountain", "lat": 39.4800, "lon": -106.1600, "snotel": "415:CO:SNTL"},
    "abasin":     {"name": "Arapahoe Basin", "lat": 39.6350, "lon": -105.8710, "snotel": "505:CO:SNTL"},
    "winterpark": {"name": "Winter Park",    "lat": 39.8700, "lon": -105.7750, "snotel": "335:CO:SNTL"},
    "eldora":     {"name": "Eldora",         "lat": 39.9370, "lon": -105.5840, "snotel": "564:CO:SNTL"},
    # Overnight trips. Tower is above Steamboat; Chapman Tunnel is the closest station to Aspen.
    "steamboat":  {"name": "Steamboat",      "lat": 40.4570, "lon": -106.7950, "snotel": "825:CO:SNTL"},
    "aspen":      {"name": "Aspen Snowmass", "lat": 39.2000, "lon": -106.9550, "snotel": "1101:CO:SNTL"},
    # Epic Pass resorts
    "breck":       {"name": "Breckenridge",  "lat": 39.4750, "lon": -106.0800, "snotel": "531:CO:SNTL"},   # Hoosier Pass
    "keystone":    {"name": "Keystone",      "lat": 39.5900, "lon": -105.9450, "snotel": "505:CO:SNTL"},   # Grizzly Peak
    "vail":        {"name": "Vail",          "lat": 39.6150, "lon": -106.3700, "snotel": "842:CO:SNTL"},   # Vail Mountain
    "beavercreek": {"name": "Beaver Creek",  "lat": 39.5950, "lon": -106.5200, "snotel": "1041:CO:SNTL"},  # Beaver Ck Village
    "crestedbutte": {"name": "Crested Butte", "lat": 38.8900, "lon": -106.9550, "snotel": "380:CO:SNTL"},  # Butte
    "telluride":   {"name": "Telluride",     "lat": 37.9250, "lon": -107.8300, "snotel": "1344:CO:SNTL"},  # Alta Lakes
    # Independent resorts
    "loveland":    {"name": "Loveland",      "lat": 39.6750, "lon": -105.8950, "snotel": "602:CO:SNTL"},   # Loveland Basin
    "echo":        {"name": "Echo Mountain", "lat": 39.6850, "lon": -105.5200, "snotel": "936:CO:SNTL"},   # Echo Lake
    "cooper":      {"name": "Ski Cooper",    "lat": 39.3600, "lon": -106.3000, "snotel": "485:CO:SNTL"},   # Fremont Pass
    "granby":      {"name": "Granby Ranch",  "lat": 40.0400, "lon": -105.9100, "snotel": "1187:CO:SNTL"},  # High Lonesome
    "monarch":     {"name": "Monarch",       "lat": 38.5100, "lon": -106.3300, "snotel": "701:CO:SNTL"},   # Porphyry Creek
    "sunlight":    {"name": "Sunlight",      "lat": 39.3950, "lon": -107.3450, "snotel": "618:CO:SNTL"},   # McClure Pass
    "powderhorn":  {"name": "Powderhorn",    "lat": 39.0650, "lon": -108.1500, "snotel": "622:CO:SNTL"},   # Mesa Lakes
    "wolfcreek":   {"name": "Wolf Creek",    "lat": 37.4750, "lon": -106.7950, "snotel": "874:CO:SNTL"},   # Wolf Creek Summit
    "purgatory":   {"name": "Purgatory",     "lat": 37.6300, "lon": -107.8200, "snotel": "387:CO:SNTL"},   # Cascade #2
}

# Roads that matter: I-70, Berthoud and Rabbit Ears Passes (US 40), Loveland Pass and Keystone (US 6),
# Boulder Canyon / Nederland (CO 119), CO 9 (Breckenridge and Kremmling), Glenwood to Aspen (CO 82),
# Fremont and Tennessee Passes (CO 91, US 24), Squaw Pass (CO 103), Grand Mesa (CO 65),
# and the southern routes: US 285, US 50 over Monarch Pass, CO 135 to Crested Butte,
# US 160 over Wolf Creek Pass, US 550 to Purgatory, CO 62 and CO 145 to Telluride.
ROUTES = {"I70", "US40", "US6", "CO119", "CO72", "CO93", "CO46", "CO9", "CO82", "CO91", "US24", "CO103", "CO65",
          "US285", "US50", "CO135", "US160", "US550", "CO62", "CO145"}
# Only keep I-70 events in the mountain corridor (Palisade, for Powderhorn, to C-470).
I70_MP_RANGE = (40.0, 276.0)

CARS_BASE = "https://api-511x-co.carsprogram.org/events/map-features"
CARS_CLASSES = ["roadClosures", "chainLaws", "winterDriving", "roadReports", "roadWork"]

NWS_BASE = "https://api.weather.gov"
NWS_OFFICE = "BOU"  # Boulder office: the Front Range and I-70 mountains
FORECAST_EVERY = timedelta(hours=3)


USER_AGENT = os.environ.get(
    "NWS_USER_AGENT", "ski-dashboard-logger (personal project; github actions)"
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW_UTC = datetime.now(timezone.utc).replace(microsecond=0)
NOW = NOW_UTC.astimezone(DENVER)
NOW_ISO = NOW.isoformat()
MONTH = NOW.strftime("%Y-%m")


def fetch(url, headers=None, timeout=25, retries=2):
    """GET a URL. Retries only what can clear on its own (HTTP 429 and 5xx, timeouts, dropped
    connections), waiting a little longer each time. Other 4xx answers fail at once."""
    hdrs = {"User-Agent": USER_AGENT}
    hdrs.update(headers or {})
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            last = e
            if not (e.code == 429 or e.code >= 500):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        if attempt < retries:
            time.sleep((2, 5, 10)[min(attempt, 2)])
    raise RuntimeError(f"fetch failed: {redact(url)}: {last}")


def fetch_json(url, headers=None, retries=2):
    return json.loads(fetch(url, headers, retries=retries))


def redact(url):
    return re.sub(r"(apiKey=)[^&]+", r"\1***", url)


def append_rows(subdir, header, rows):
    if not rows:
        return
    path = os.path.join(DATA, subdir, f"{MONTH}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(header)
        w.writerows(rows)


def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    os.makedirs(DATA, exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=1, sort_keys=True)


STATE_REF = {}  # set by main(), so repeated errors can be throttled across runs
ERROR_REPEAT_MINUTES = 60


def short_err(err):
    """Drop the long URL from a fetch error: 'host: HTTP Error 502: Bad Gateway'."""
    s = str(err)
    m = re.match(r"fetch failed: https?://([^/\s?]+)\S*: (.*)", s, re.S)
    return f"{m.group(1)}: {m.group(2)}" if m else s


def error_class(source, msg):
    m = re.search(r"HTTP Error \d+|timed out|refused|reset|unreachable|resolution", msg)
    return f"{source.split(':')[0]}|{m.group(0) if m else re.sub(r'[0-9]+', 'N', msg)[:40]}"


def log_error(source, err):
    """Append one error row, short. The same kind of error from the same source group is written
    at most once an hour, with a count of the repeats it skipped, so an outage at a provider
    cannot fill the file."""
    msg = short_err(err)[:400]
    print(f"[{source}] ERROR {msg}", file=sys.stderr)
    seen = STATE_REF.setdefault("err_seen", {})
    key = error_class(source, msg)
    prev = seen.get(key)
    if prev:
        age = NOW_UTC - datetime.fromisoformat(prev["t"])
        if age < timedelta(minutes=ERROR_REPEAT_MINUTES):
            prev["n"] = prev.get("n", 0) + 1
            return
    if prev and prev.get("n"):
        msg += f" (+{prev['n']} more of this kind since the last row)"
    seen[key] = {"t": NOW_UTC.isoformat(), "n": 0}
    for k in [k for k, v in seen.items() if NOW_UTC - datetime.fromisoformat(v["t"]) > timedelta(days=2)]:
        del seen[k]
    append_rows("errors", ["time", "source", "error"], [[NOW_ISO, source, msg]])


def norm_route(route):
    r = re.sub(r"[^A-Z0-9]", "", str(route or "").upper())
    return re.sub(r"^SH", "CO", r)


def epoch_to_local(v):
    """CARS times are epoch milliseconds; return Denver-local ISO or ''."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    if v > 1e11:
        v /= 1000.0
    return datetime.fromtimestamp(v, timezone.utc).astimezone(DENVER).isoformat()


def parse_iso_duration(s):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", s)
    if not m:
        raise ValueError(f"bad duration {s}")
    d, h, mi = (int(x) if x else 0 for x in m.groups())
    return timedelta(days=d, hours=h, minutes=mi)


def parse_valid_time(vt):
    start, dur = vt.split("/")
    s = datetime.fromisoformat(start)
    return s, s + parse_iso_duration(dur)


def r1(x):
    return "" if x is None else round(x, 1)


# ---------------------------------------------------------------------------
# SNOTEL
# ---------------------------------------------------------------------------

SNOTEL_URL = (
    "https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/"
    "hourly/{triplet}%7Cid=%22%22%7Cname/-12,0/"
    "WTEQ::value,SNWD::value,PREC::value,TOBS::value"
)


def parse_snotel_csv(text):
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    rows = list(csv.reader(lines))
    out = []
    for row in rows[1:]:  # first row is the header
        if len(row) < 5 or not re.match(r"\d{4}-\d{2}-\d{2}", row[0]):
            continue
        out.append([c.strip() for c in row[:5]])
    return out


def log_snotel(state):
    last = state.setdefault("snotel_last", {})
    rows, cache, failed, skipped, err = [], {}, [], [], None
    consecutive = 0
    for key, r in RESORTS.items():
        st = r["snotel"]
        if st not in cache:  # two resorts can share a station: fetch it once
            if consecutive >= 3:  # the service is down: stop hammering it this run
                skipped.append(key)
                continue
            try:
                cache[st] = parse_snotel_csv(fetch(SNOTEL_URL.format(triplet=st)))
                consecutive = 0
            except Exception as e:
                cache[st] = None
                consecutive += 1
                err = err or e
        data = cache[st]
        if data is None:
            failed.append(key)
            continue
        for obs_time, swe, depth, prec, temp in data:
            if obs_time > last.get(key, ""):
                rows.append([key, st, obs_time, swe, depth, prec, temp])
                last[key] = obs_time
    if failed or skipped:
        log_error("snotel", f"{len(failed)} stations failed, {len(skipped)} not tried "
                            f"({', '.join(failed + skipped)}): {short_err(err)}")
    append_rows(
        "snotel",
        ["resort", "station", "obs_time_mst", "swe_in", "depth_in", "precip_accum_in", "temp_f"],
        rows,
    )
    return len(rows)


# ---------------------------------------------------------------------------
# NWS forecast summaries
# ---------------------------------------------------------------------------

NWS_HEADERS = {"Accept": "application/geo+json"}
WINDOWS = [(0, 24), (24, 48), (48, 72)]


def to_unit(value, uom):
    if value is None:
        return None
    if uom.endswith("degC"):
        return value * 9 / 5 + 32
    if uom.endswith("mm"):
        return value / 25.4
    if uom.endswith("km_h-1"):
        return value * 0.621371
    return value


def summarize_grid(props, now_utc):
    """Return one dict per 24h window: snow total, temp min/max, wind/gust max, PoP max."""
    out = []
    for h0, h1 in WINDOWS:
        w0, w1 = now_utc + timedelta(hours=h0), now_utc + timedelta(hours=h1)
        res = {"window": f"{h0}-{h1}h", "start": w0.astimezone(DENVER).isoformat()}

        def overlaps(element):
            el = props.get(element) or {}
            uom = el.get("uom", "")
            for v in el.get("values", []):
                s, e = parse_valid_time(v["validTime"])
                ov = (min(e, w1) - max(s, w0)).total_seconds()
                if ov > 0 and v.get("value") is not None:
                    yield to_unit(v["value"], uom), ov / (e - s).total_seconds()

        snow = float(sum(val * frac for val, frac in overlaps("snowfallAmount")))
        temps = [v for v, _ in overlaps("temperature")]
        gusts = [v for v, _ in overlaps("windGust")]
        winds = [v for v, _ in overlaps("windSpeed")]
        pops = [v for v, _ in overlaps("probabilityOfPrecipitation")]
        res.update(
            snow_in=round(snow, 1),
            temp_min_f=r1(min(temps)) if temps else "",
            temp_max_f=r1(max(temps)) if temps else "",
            wind_max_mph=r1(max(winds)) if winds else "",
            gust_max_mph=r1(max(gusts)) if gusts else "",
            pop_max=r1(max(pops)) if pops else "",
        )
        out.append(res)
    return out


def nws_daily(props, days=7):
    """Snow total and max gust per local calendar day, for the 7-day outlook. Empty days are left out."""
    out = {}
    today = NOW.date()
    for i in range(days):
        d = today + timedelta(days=i)
        w0 = datetime(d.year, d.month, d.day, tzinfo=DENVER).astimezone(timezone.utc)
        w1 = w0 + timedelta(days=1)
        snow, gusts, seen = 0.0, [], False
        for element in ("snowfallAmount", "windGust"):
            el = props.get(element) or {}
            for v in el.get("values", []):
                st, en = parse_valid_time(v["validTime"])
                ov = (min(en, w1) - max(st, w0)).total_seconds()
                if ov <= 0 or v.get("value") is None:
                    continue
                val = to_unit(v["value"], el.get("uom", ""))
                if element == "snowfallAmount":
                    snow += val * ov / (en - st).total_seconds()
                    seen = True
                else:
                    gusts.append(val)
        if seen:
            out[d.isoformat()] = {"snow": round(snow, 1), "gust": r1(max(gusts)) if gusts else None}
    return out


def log_forecast(state):
    last = state.get("forecast_last")
    if last and NOW_UTC - datetime.fromisoformat(last) < FORECAST_EVERY:
        return 0
    points = state.setdefault("nws_points", {})
    rows = []
    for key, r in RESORTS.items():
        try:
            if key not in points:
                p = fetch_json(f"{NWS_BASE}/points/{r['lat']},{r['lon']}", NWS_HEADERS)
                points[key] = p["properties"]["forecastGridData"]
            props = fetch_json(points[key], NWS_HEADERS)["properties"]
            state.setdefault("nws_daily", {})[key] = nws_daily(props)
            for w in summarize_grid(props, NOW_UTC):
                rows.append([
                    NOW_ISO, key, props.get("updateTime", ""), w["window"], w["start"],
                    w["snow_in"], w["temp_min_f"], w["temp_max_f"],
                    w["wind_max_mph"], w["gust_max_mph"], w["pop_max"],
                ])
        except Exception as e:
            points.pop(key, None)  # re-resolve the grid next time
            log_error(f"forecast:{key}", e)
    append_rows(
        "forecast",
        ["snapshot_time", "resort", "nws_updated", "window", "window_start", "snow_in",
         "temp_min_f", "temp_max_f", "wind_max_mph", "gust_max_mph", "pop_max_pct"],
        rows,
    )
    if rows:
        state["forecast_last"] = NOW_UTC.isoformat()
    return len(rows)


def log_afd(state):
    """Save each new Area Forecast Discussion from the Boulder NWS office as a text file."""
    listing = fetch_json(f"{NWS_BASE}/products/types/AFD/locations/{NWS_OFFICE}", NWS_HEADERS)
    graph = listing.get("@graph", [])
    if not graph:
        return 0
    newest = graph[0]
    if newest["id"] == state.get("afd_last"):
        return 0
    prod = fetch_json(f"{NWS_BASE}/products/{newest['id']}", NWS_HEADERS)
    issued = datetime.fromisoformat(prod["issuanceTime"]).astimezone(DENVER)
    path = os.path.join(DATA, "afd", issued.strftime("%Y-%m"),
                        f"{NWS_OFFICE}_{issued.strftime('%Y%m%dT%H%M')}.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(prod.get("productText", ""))
    state["afd_last"] = newest["id"]
    return 1


# ---------------------------------------------------------------------------
# CDOT events (no key): logged as start/end changes, not every snapshot
# ---------------------------------------------------------------------------

def closure_detail(p, rep, desc):
    """Why COtrip says a road is closed ("due to road construction") and when the current or next closure
    window ends. The cause only appears as text. Either is left out when the feed doesn't say."""
    out = {}
    for text in (p.get("tooltip"), desc.get("tooltip"), desc.get("criticalDisruptionHeader"), desc.get("tellMeText")):
        m = re.search(r"\bdue to ([^.<;]+)", str(text or ""), re.I)
        if m:
            out["why"] = m.group(1).strip()[:80]
            break
    ends = [(o.get("endTime") or {}).get("time") for o in rep.get("scheduleOccurrences") or []]
    ends = [t for t in ends if isinstance(t, (int, float)) and t / 1000 > datetime.now(timezone.utc).timestamp()]
    end = min(ends) if ends else (rep.get("endTime") or {}).get("time")
    if end:
        out["until"] = epoch_to_local(end)
    return out


def parse_cars_feature(feat, classification):
    p = feat.get("properties") or {}
    rep = p.get("eventReport") or {}
    loc = rep.get("location") or {}
    desc = rep.get("eventDescription") or {}
    mp1 = (loc.get("primaryPoint") or {}).get("linearReference")
    mp2 = (loc.get("secondaryPoint") or {}).get("linearReference")
    begin = (rep.get("beginTime") or p.get("startTime") or {}).get("time")
    pp = loc.get("primaryPoint") or {}
    geom = feat.get("geometry") or {}
    # Where it is, for the dashboard map (not in the CSV): the primary point, and for closures the closed stretch.
    where = {"lat": round(pp["lat"], 5) if isinstance(pp.get("lat"), (int, float)) else None,
             "lon": round(pp["lon"], 5) if isinstance(pp.get("lon"), (int, float)) else None}
    if classification == "roadClosures" and geom.get("type") == "LineString" and len(geom.get("coordinates") or []) > 1:
        c = geom["coordinates"]
        where["line"] = [[round(y, 5), round(x, 5)] for x, y in c[::max(1, -(-len(c) // 40))]] + [[round(c[-1][1], 5), round(c[-1][0], 5)]]
    if classification == "roadClosures" or "road closed" in str(p.get("title") or "").lower():
        where.update(closure_detail(p, rep, desc))
    return dict(where, **{
        "id": str(p.get("id") or rep.get("id") or ""),
        "class": classification,
        "type": p.get("eventType", ""),
        "route": p.get("route") or loc.get("routeDesignator") or "",
        "direction": loc.get("linkDirection", ""),
        "pos_bearing": loc.get("routePositiveBearing", ""),
        "mp_start": mp1 if mp1 is not None else "",
        "mp_end": mp2 if mp2 is not None else "",
        "title": (p.get("title") or desc.get("descriptionHeader") or "")[:200],
        "began": epoch_to_local(begin),
    })


def relevant_event(ev):
    route = norm_route(ev["route"])
    if route not in ROUTES:
        return False
    if route == "I70":
        mps = [m for m in (ev["mp_start"], ev["mp_end"]) if isinstance(m, (int, float))]
        if mps and not any(I70_MP_RANGE[0] <= m <= I70_MP_RANGE[1] for m in mps):
            return False
    return True


EVENT_FIELDS = ["class", "type", "route", "direction", "pos_bearing", "mp_start", "mp_end",
                "title", "began"]


def log_events(state):
    active = state.setdefault("events", {})
    fetched_classes, current = set(), {}
    for cls in CARS_CLASSES:
        try:
            data = fetch_json(f"{CARS_BASE}?eventClassifications={cls}",
                              {"Accept": "application/json", "content-language": "en"})
        except Exception as e:
            log_error(f"events:{cls}", e)
            continue
        fetched_classes.add(cls)
        for feat in data.get("features", []):
            ev = parse_cars_feature(feat, cls)
            if ev["id"] and relevant_event(ev):
                current[f"{cls}:{ev['id']}"] = ev
    rows = []
    for k, ev in current.items():
        if k not in active:
            rows.append([NOW_ISO, "start", ev["id"]] + [ev[f] for f in EVENT_FIELDS])
            active[k] = ev
        else:
            for f in ("lat", "lon", "line", "why", "until"):     # these can be refined while an event runs
                if ev.get(f) is not None:
                    active[k][f] = ev[f]
    for k in list(active):
        ev = active[k]
        if ev["class"] in fetched_classes and k not in current:
            rows.append([NOW_ISO, "end", ev["id"]] + [ev[f] for f in EVENT_FIELDS])
            del active[k]
    append_rows("events", ["observed_at", "change", "id"] + EVENT_FIELDS, rows)
    return len(rows)


# ---------------------------------------------------------------------------
# CDOT keyed feeds (free key in the CDOT_API_KEY secret)
# ---------------------------------------------------------------------------

CDOT_API = "https://data.cotrip.org/api/v1/{ep}?apiKey={key}&limit=10000"
# I-70 speed segments are numbered sequentially, so pick the mountain corridor by location:
# from Glenwood Springs (west) to C-470 (east).
SPEED_BOX = {"lon": (-107.36, -104.98), "lat": (39.45, 39.85)}   # east edge: I-25 downtown, so I-70 runs from Coors Field
MIN_CONFIDENCE = 50  # CDOT confidence score; below this the speed is left blank


CDOT_RAW = {}   # endpoint -> what this run fetched, so the coverage check reuses it


def cdot_get(ep, key):
    resp = fetch_json(CDOT_API.format(ep=ep, key=key), {"Accept": "application/json"})
    feats = resp.get("features", []) if isinstance(resp, dict) else resp
    CDOT_RAW[ep] = feats
    return feats


def in_box(lon, lat):
    return (SPEED_BOX["lon"][0] <= lon <= SPEED_BOX["lon"][1]
            and SPEED_BOX["lat"][0] <= lat <= SPEED_BOX["lat"][1])


def append_wide(subdir, fixed_cols, values_by_col):
    """Append one row to a wide CSV whose columns are fixed when the month's file is created."""
    path = os.path.join(DATA, subdir, f"{MONTH}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, newline="") as f:
            rows = list(csv.reader(f))
        header = rows[0]
        added = sorted(k for k in values_by_col if k not in header)
        if added:  # new columns mid-month: rewrite the file with them, older rows left blank
            header = header + added
            with open(path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(header)
                w.writerows(r + [""] * (len(header) - len(r)) for r in rows[1:])
    else:
        header = list(fixed_cols) + sorted(k for k in values_by_col if k not in fixed_cols)
        with open(path, "w", newline="") as f:
            csv.writer(f).writerow(header)
    with open(path, "a", newline="") as f:
        csv.writer(f).writerow([values_by_col.get(c, "") for c in header])


# Speeds beyond I-70: US 6 over Loveland Pass and through Clear Creek Canyon (Golden to exit 244),
# and US 40 from Empire over Berthoud Pass to Winter Park and Granby.
US6_ROUTE = re.compile(r"US0*6(?!\d)")
US6_WEST_LON = -106.08
US40_ROUTE = re.compile(r"US0*40(?!\d)")
US40_BOX = (-105.95, -105.60, 39.74, 40.10)   # lon min, lon max, lat min, lat max


def log_speeds(state, key):
    segs, values, feed_ts, geo = [], {}, [], {}
    for f in cdot_get("speed", key):
        p = f.get("properties") or f
        route = str(p.get("route_name", ""))
        coords = (f.get("geometry") or {}).get("coordinates") or []
        while coords and isinstance(coords[0], list) and coords[0] and isinstance(coords[0][0], list):
            coords = [pt for line in coords for pt in line]  # flatten MultiLineString
        us6, us40 = US6_ROUTE.match(route), US40_ROUTE.match(route)
        if not (route.startswith("I70") or us6 or us40) or not coords:
            continue
        (lon0, lat0), (lon1, lat1) = coords[0][:2], coords[-1][:2]
        if us40:
            if not all(US40_BOX[0] <= x <= US40_BOX[1] and US40_BOX[2] <= y <= US40_BOX[3] for x, y in ((lon0, lat0), (lon1, lat1))):
                continue  # US 40 only from I-70 at Empire over Berthoud Pass to Granby
        elif not (in_box(lon0, lat0) or in_box(lon1, lat1)):
            continue
        if us6 and min(lon0, lon1) < US6_WEST_LON:
            continue  # US 6 only from Silverthorne east: Keystone, Loveland Pass, Clear Creek Canyon
        sid = p.get("segment_id")
        geo[sid] = [[round(y, 5), round(x, 5)] for x, y in (c[:2] for c in coords[::max(1, -(-len(coords) // 60))])]
        if geo[sid][-1] != [round(lat1, 5), round(lon1, 5)]:
            geo[sid].append([round(lat1, 5), round(lon1, 5)])
        segs.append([sid, route, round(lon0, 4), round(lat0, 4), round(lon1, 4), round(lat1, 4)])
        conf, speed = p.get("confidence_level") or 0, p.get("speed")
        values[sid] = round(speed) if speed is not None and conf >= MIN_CONFIDENCE else ""
        if p.get("timestamp"):
            feed_ts.append(p["timestamp"])
    if not values:
        raise RuntimeError("no mountain speed segments found")
    meta = os.path.join(DATA, "speed", "segments.csv")
    os.makedirs(os.path.dirname(meta), exist_ok=True)
    if not os.path.exists(meta) or state.get("speed_segments") != sorted(values):
        with open(meta, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["segment_id", "route", "start_lon", "start_lat", "end_lon", "end_lat"])
            w.writerows(sorted(segs))
        state["speed_segments"] = sorted(values)
    # The road shape of each segment, for the dashboard map (the CSV keeps only the ends).
    geo_path = os.path.join(DATA, "speed", "segments_geo.json")
    if not os.path.exists(geo_path) or state.get("speed_geo") != sorted(values):
        with open(geo_path, "w") as fh:
            json.dump(geo, fh, separators=(",", ":"))
        state["speed_geo"] = sorted(values)
    values["snapshot_time"] = NOW_ISO
    values["feed_time"] = epoch_to_local(max(feed_ts)) if feed_ts else ""
    append_wide("speed", ["snapshot_time", "feed_time"], values)
    return len(segs)


def corridor_markers_ok(route, mps):
    if norm_route(route).startswith("I70"):
        return any(I70_MP_RANGE[0] <= m <= I70_MP_RANGE[1] for m in mps if isinstance(m, (int, float)))
    return True


def log_travel_times(state, key):
    """CDOT travel times. Currently reports 0 most of the time, so only nonzero values are kept."""
    rows = []
    for f in cdot_get("destinations", key):
        p = f.get("properties") or f
        parts = p.get("segmentParts") or [{}]
        route = parts[0].get("route", "")
        mps = [parts[0].get("startMarker"), parts[-1].get("endMarker")]
        if not norm_route(route).startswith("I70") or not corridor_markers_ok(route, mps):
            continue
        if p.get("travelTime"):
            rows.append([NOW_ISO, p.get("id", ""), p.get("name", ""), route, mps[0], mps[1],
                         p["travelTime"], p.get("lastUpdated", "")])
    append_rows("travel", ["snapshot_time", "id", "name", "route", "start_mp", "end_mp",
                           "travel_time", "cdot_updated"], rows)
    return len(rows)


def log_road_conditions(state, key):
    """Official road condition reports, logged when a segment's condition changes."""
    last = state.setdefault("road_conditions", {})
    rows = []
    for f in cdot_get("roadConditions", key):
        p = f.get("properties") or f
        route = p.get("routeName", "")
        if norm_route(route) not in ROUTES:
            continue
        mps = [p.get("primaryMP"), p.get("secondaryMP")]
        if not corridor_markers_ok(route, mps):
            continue
        conds = sorted(c.get("conditionDescription", "") for c in p.get("currentConditions") or []
                       if c.get("sourceType") != "NDFD")
        cond = "; ".join(conds) or "none reported"
        sid = str(p.get("id"))
        if last.get(sid) != cond:
            rows.append([NOW_ISO, sid, route, p.get("nameId", ""), r1(mps[0]), r1(mps[1]), cond,
                         p.get("name", "")])
            last[sid] = cond
    append_rows("road_conditions", ["observed_at", "segment_id", "route", "area", "start_mp",
                                    "end_mp", "condition", "description"], rows)
    return len(rows)


def log_cdot(state):
    key = os.environ.get("CDOT_API_KEY", "").strip()
    if not key:
        return "skipped (no CDOT_API_KEY yet)"
    results = {}
    for name, fn in [("speed", log_speeds), ("travel", log_travel_times),
                     ("road_conditions", log_road_conditions), ("coverage", log_cdot_coverage)]:
        try:
            results[name] = fn(state, key)
        except Exception as e:
            log_error(f"cdot:{name}", e)
    return results


# What CDOT's keyed feeds carry beyond I-70 (added Nov 29, 2026). The logger saves only I-70 travel times and I-70,
# US 6 and US 40 speeds, so anything else CDOT sends (6th Ave, I-25, US 36, CO 58, CO 93, CO 119) was never seen.
# This writes data/cdot_coverage.json once (again only if COVERAGE_V goes up, so the file doesn't churn the repo):
# every speed route statewide with a count and box, each speed segment near the ski routes that isn't I-70, every
# travel time that isn't on I-70, and the message signs near the ski routes. It answers whether any TomTom request
# could come from CDOT instead. It reuses the feeds this run fetched, plus one request to the signs feed.
COVERAGE_V = 1
COVERAGE_BOX = {"lon": (-106.2, -104.8), "lat": (39.45, 40.15)}   # Copper to Boulder and downtown Denver


def _flat_coords(f):
    c = (f.get("geometry") or {}).get("coordinates") or []
    if c and isinstance(c[0], (int, float)):
        return [c[:2]]
    while c and isinstance(c[0], list) and c[0] and isinstance(c[0][0], list):
        c = [pt for line in c for pt in line]
    return [pt[:2] for pt in c if isinstance(pt, list) and len(pt) >= 2]


def _in_cov(lon, lat):
    return COVERAGE_BOX["lon"][0] <= lon <= COVERAGE_BOX["lon"][1] and COVERAGE_BOX["lat"][0] <= lat <= COVERAGE_BOX["lat"][1]


def log_cdot_coverage(state, key):
    if state.get("cdot_coverage_v") == COVERAGE_V:
        return "done"
    out = {"checked": NOW_ISO, "version": COVERAGE_V, "box": COVERAGE_BOX,
           "why": "Which roads CDOT's free feeds cover beyond I-70, to see whether any TomTom request could come from CDOT"}
    sp = CDOT_RAW.get("speed")
    if sp is None:
        sp = cdot_get("speed", key)
    routes, near = {}, []
    for f in sp:
        p = f.get("properties") or f
        route, pts = str(p.get("route_name", "")), _flat_coords(f)
        r = routes.setdefault(route, {"segments": 0, "with_speed": 0, "near_ski_routes": 0, "box": None})
        r["segments"] += 1
        r["with_speed"] += int(p.get("speed") is not None and (p.get("confidence_level") or 0) >= MIN_CONFIDENCE)
        if pts:
            xs, ys = [x for x, _ in pts], [y for _, y in pts]
            b = r["box"] or [180, 90, -180, -90]
            r["box"] = [round(min(b[0], min(xs)), 3), round(min(b[1], min(ys)), 3), round(max(b[2], max(xs)), 3), round(max(b[3], max(ys)), 3)]
        if pts and (_in_cov(*pts[0]) or _in_cov(*pts[-1])):
            r["near_ski_routes"] += 1
            if not norm_route(route).startswith("I70"):
                near.append({"id": p.get("segment_id"), "route": route, "name": p.get("name") or p.get("segment_name"),
                             "start": [round(pts[0][1], 4), round(pts[0][0], 4)], "end": [round(pts[-1][1], 4), round(pts[-1][0], 4)],
                             "mph": p.get("speed"), "confidence": p.get("confidence_level"), "at": p.get("timestamp")})
    out["speed"] = {"total": len(sp), "fields": sorted((sp[0].get("properties") or sp[0]).keys()) if sp else [],
                    "routes": dict(sorted(routes.items())), "near_ski_routes_off_i70": near[:500]}
    tt = CDOT_RAW.get("destinations")
    if tt is None:
        tt = cdot_get("destinations", key)
    dest = []
    for f in tt:
        p = f.get("properties") or f
        parts = p.get("segmentParts") or [{}]
        rts = sorted({str(x.get("route", "")) for x in parts if x.get("route")})
        if rts and all(norm_route(x).startswith("I70") for x in rts):
            continue
        dest.append({"id": p.get("id"), "name": p.get("name"), "routes": rts, "start_mp": parts[0].get("startMarker"),
                     "end_mp": parts[-1].get("endMarker"), "travel_time": p.get("travelTime"), "updated": p.get("lastUpdated")})
    out["travel_times"] = {"total": len(tt), "fields": sorted((tt[0].get("properties") or tt[0]).keys()) if tt else [],
                           "off_i70": dest[:800]}
    try:
        sg = cdot_get("signs", key)
        keep = []
        for f in sg:
            pts = _flat_coords(f)
            if pts and _in_cov(*pts[0]):
                p = f.get("properties") or f
                keep.append({k: (v if not isinstance(v, str) else v[:240]) for k, v in p.items() if not isinstance(v, (dict, list))} |
                            {"_messages": json.dumps({k: v for k, v in p.items() if isinstance(v, (dict, list))})[:600]})
        out["signs"] = {"total": len(sg), "fields": sorted((sg[0].get("properties") or sg[0]).keys()) if sg else [], "near_ski_routes": keep[:250]}
    except Exception as e:
        out["signs"] = {"error": redact(str(e))[:300]}
    with open(os.path.join(DATA, "cdot_coverage.json"), "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    state["cdot_coverage_v"] = COVERAGE_V
    return {"speed_routes": len(routes), "speed_off_i70_nearby": len(near), "travel_times_off_i70": len(dest),
            "signs_nearby": len((out.get("signs") or {}).get("near_ski_routes") or [])}


# ---------------------------------------------------------------------------
# Resort status (lifts, trails, opening day), read by the Cloudflare Worker
# ---------------------------------------------------------------------------

MONTH_DAY = re.compile(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}\b", re.I)


def log_resort_status(state):
    """The Worker reads each resort's conditions page twice a day and passes the result here."""
    raw = os.environ.get("RESORT_STATUS", "").strip()
    if not raw:
        return "no update this run"
    new = json.loads(raw)
    path = os.path.join(DATA, "resort_status.json")
    try:
        with open(path) as f:
            cur = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cur = {}
    res = cur.setdefault("resorts", {})
    rows = []
    for key, v in new.items():
        if key not in RESORTS or not isinstance(v, dict) or not v.get("lifts"):
            continue  # resort page could not be read: keep what we had
        r = res.setdefault(key, {})
        r["open"], r["lifts"], r["trails"] = bool(v.get("open")), str(v["lifts"]), str(v.get("trails", ""))
        if r["open"]:
            r.pop("note", None)
        elif MONTH_DAY.search(str(v.get("note", ""))):  # keep only notes that carry a date
            r["note"] = str(v["note"])[:120]
        elif not MONTH_DAY.search(r.get("note", "")):
            r.pop("note", None)
        rows.append([NOW_ISO, key, r["open"], r["lifts"], r["trails"], r.get("note", "")])
    if rows:
        cur["checked"] = NOW.strftime("%b %d, %I:%M %p").replace(" 0", " ")
        cur["auto"] = True
        with open(path, "w") as f:
            json.dump(cur, f, indent=2)
            f.write("\n")
    append_rows("resort_status", ["checked_at", "resort", "open", "lifts", "trails", "note"], rows)
    return len(rows)



# ---------------------------------------------------------------------------
# 7-day outlook: NWS plus several global models through Open-Meteo (free, no key).
# Model agreement is what tells the dashboard how far to trust a day.

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
OUTLOOK_MODELS = {"gfs_seamless": "American", "ecmwf_ifs025": "European",
                  "gem_seamless": "Canadian", "icon_seamless": "German"}


def log_outlook(state):
    last = state.get("outlook_last")
    if last and NOW_UTC - datetime.fromisoformat(last) < FORECAST_EVERY:
        return 0
    keys = list(RESORTS)
    q = {
        "latitude": ",".join(str(RESORTS[k]["lat"]) for k in keys),
        "longitude": ",".join(str(RESORTS[k]["lon"]) for k in keys),
        "daily": "snowfall_sum,wind_gusts_10m_max,temperature_2m_max,temperature_2m_min",
        "models": ",".join(OUTLOOK_MODELS),
        "timezone": "America/Denver", "forecast_days": 7,
        "precipitation_unit": "inch", "wind_speed_unit": "mph", "temperature_unit": "fahrenheit",
    }
    url = OPEN_METEO + "?" + "&".join(f"{k}={v}" for k, v in q.items())
    data = fetch_json(url)
    if isinstance(data, dict):
        data = [data]
    if len(data) != len(keys):
        raise ValueError(f"Open-Meteo returned {len(data)} locations for {len(keys)} resorts")
    nws = state.get("nws_daily", {})
    resorts, rows = {}, []
    days = []
    for key, loc in zip(keys, data):
        daily, units = loc.get("daily", {}), loc.get("daily_units", {})
        days = daily.get("time", [])
        out = []
        for i, d in enumerate(days):
            models = {}
            for m in OUTLOOK_MODELS:
                v = (daily.get(f"snowfall_sum_{m}") or [None] * len(days))[i]
                if v is None:
                    continue
                if units.get(f"snowfall_sum_{m}", "") == "cm":
                    v = v / 2.54
                models[m] = round(v, 1)
            n = nws.get(key, {}).get(d)
            if n:
                models["nws"] = n["snow"]
            vals = sorted(models.values())
            gusts = [x for x in ((daily.get(f"wind_gusts_10m_max_{m}") or [None] * len(days))[i] for m in OUTLOOK_MODELS) if x is not None]
            if n and n.get("gust") is not None:
                gusts.append(n["gust"])
            tmax = [x for x in ((daily.get(f"temperature_2m_max_{m}") or [None] * len(days))[i] for m in OUTLOOK_MODELS) if x is not None]
            tmin = [x for x in ((daily.get(f"temperature_2m_min_{m}") or [None] * len(days))[i] for m in OUTLOOK_MODELS) if x is not None]
            mid = vals[len(vals) // 2] if len(vals) % 2 else (sum(vals[len(vals) // 2 - 1:len(vals) // 2 + 1]) / 2 if vals else None)
            out.append({
                "date": d, "snow": None if mid is None else round(mid, 1),
                "lo": vals[0] if vals else None, "hi": vals[-1] if vals else None, "n": len(vals),
                "models": models,
                "gust": round(sorted(gusts)[len(gusts) // 2]) if gusts else None,
                "tmax": round(sorted(tmax)[len(tmax) // 2]) if tmax else None,
                "tmin": round(sorted(tmin)[len(tmin) // 2]) if tmin else None,
            })
            for m, v in models.items():
                rows.append([NOW_ISO, key, d, m, v])
        resorts[key] = out
    with open(os.path.join(DATA, "outlook.json"), "w") as f:
        json.dump({"updated": NOW_ISO, "days": days, "sources": {**OUTLOOK_MODELS, "nws": "National Weather Service"},
                   "resorts": resorts}, f, indent=1)
        f.write("\n")
    append_rows("outlook", ["snapshot_time", "resort", "date", "source", "snow_in"], rows)
    state["outlook_last"] = NOW_UTC.isoformat()
    return len(rows)


# ---------------------------------------------------------------------------
# Passes and alternates: CDOT's speed feed has nothing off I-70 here (the logger accepts its US 6 and US 40
# segments and has never found one), so these come from TomTom (free key in the TOMTOM_API_KEY secret), two
# ways, each on its own free allowance of 20,000 requests a month:
#   Routing: times each road end to end, in each direction, with live traffic and with none.
#     The difference is the delay. This is what the maps, the model and the scores use.
#   Flow: the speed at points along the roads, which flags closures (TomTom's roadClosure).
# Each has a monthly cap below 20,000, and runs closer than 12 minutes apart are skipped.
# Request counts per day are worked out above TOMTOM_HOURS.

TOMTOM_ROUTE = "https://api.tomtom.com/routing/1/calculateRoute/{}/json"
# The junctions drawn as nodes on the dashboard's line map. Every TomTom route is split at the nodes it
# passes, so each stretch between two nodes gets its own time and delay (Nov 25: the 6th Ave route was one
# reading from Coors Field, so a jam on I-25 painted 6th Ave too). Coordinates sit on the roads, checked
# against TomTom's own route lines. A route's first and last nodes are always its two ends.
NODES = {
    "coors": (39.7562, -104.9942), "i25": (39.7258, -105.0150), "i25i70": (39.7800, -104.9810),
    "x261": (39.7800, -105.1400), "us6": (39.7252, -105.1980), "golden": (39.7555, -105.2211),
    "floyd": (39.7425, -105.4313), "empire": (39.7611, -105.6831), "winterpark": (39.8863, -105.7618),
    "x216": (39.6801, -105.8946), "abasin": (39.6420, -105.8710), "keystone": (39.6046, -105.9440),
    "silverthorne": (39.6284, -106.0653), "boulder": (40.0150, -105.2705), "coal": (39.8660, -105.2330),
    "blackhawk": (39.7969, -105.4939), "nederland": (39.9614, -105.5108), "eldora": (39.9375, -105.5830),
}
NODE_SNAP_M = 1200   # a middle node counts as passed when the route comes this close to it
# Each route's nodes in the ski direction (heading up). Heading home uses the same list reversed.
ROUTE_NODES = {
    "sixth": ["coors", "i25", "us6", "golden"],
    "canyon": ["coors", "i25i70", "x261", "golden", "floyd"],
    "pass": ["x216", "abasin", "keystone"],
    "berthoud": ["empire", "winterpark"],
    "dillon": ["silverthorne", "keystone"],
    "eldora_boulder": ["coors", "i25i70", "boulder", "nederland", "eldora"],
    "eldora_coal": ["coors", "i25i70", "x261", "golden", "coal", "nederland", "eldora"],
    "eldora_119": ["coors", "i25i70", "x261", "golden", "blackhawk", "nederland", "eldora"],
    "i25direct": ["coors", "i25i70", "x261", "us6", "floyd"],
}
TOMTOM_FLOW = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/12/json"
TOMTOM_CAPS = {"routing": 19000, "flow": 19000, "tiles": 150000}   # tiles: of 200,000 free (see log_tiles)
ROUTE_POINTS = {
    # Routing goes start, via, end (heading up; reversed for heading home). The via point keeps
    # it on the road: without it the router would take I-70 through the tunnel instead of
    # Loveland Pass. Flow points are spread along the road. All coordinates are vertices of
    # TomTom's own geometry for these roads (from the calibration output), so they sit on the road.
    # From Coors Field to Golden by whatever TomTom finds fastest (I-70 and US 6, usually), then the canyon.
    # Before Nov 21 it started at Golden (min_km drops those rows).
    "canyon":   {"name": "Clear Creek Canyon (Coors Field to Golden by US 6, then the canyon to I-70 exit 244)", "max_km": 60, "min_km": 35, "every": 30,
                 "route": [(39.7562, -104.9942), (39.75454, -105.23687), (39.74168, -105.33004), (39.74238, -105.43138)],
                 # Heading home, the Golden waypoint snaps to the westbound side and TomTom loops back up the canyon to turn around.
                 "route_e": [(39.74238, -105.43138), (39.74168, -105.33004), (39.7562, -104.9942)],
                 "points": [(39.74204, -105.26940), (39.74168, -105.33004), (39.72766, -105.42222)]},
    "pass":     {"name": "Loveland Pass (US 6, I-70 exit 216 to Keystone)", "max_km": 27, "every": 30,
                 "route": [(39.6800, -105.8950), (39.6636, -105.8794), (39.6050, -105.9440)],
                 "points": [(39.67160, -105.87765), (39.64683, -105.87023), (39.62030, -105.92400)]},
    "berthoud": {"name": "Berthoud Pass (US 40, Empire to Winter Park)", "max_km": 45,
                 "route": [(39.76107, -105.68312), (39.79586, -105.78069), (39.88623, -105.76259)],
                 "points": [(39.76389, -105.74095), (39.78414, -105.78464), (39.82553, -105.76544), (39.88738, -105.76063)]},
    # Routing only (no flow points): the map draws it from the route shape. Heading up is from I-70 toward Keystone.
    # Heading up starts on US 6 at the exit 205 ramp (a point on I-70 itself sends the router east to
    # Loveland to turn around); heading home ends at the eastbound on-ramp, which routes cleanly.
    # Every 30 minutes since Nov 21, to make room in the TomTom allowance for 6th Ave below. The ski direction
    # only since Nov 22.
    "dillon":   {"name": "US 6 through Dillon (I-70 exit 205 at Silverthorne to Keystone)", "max_km": 18, "every": 30, "ski_direction_only": True,
                 "route": [(39.62844, -106.05265), (39.63236, -106.04066), (39.6050, -105.9440)],
                 "route_e": [(39.6050, -105.9440), (39.63236, -106.04066), (39.6297, -106.0640)],
                 "points": []},
    # 6th Ave (US 6) from Coors Field past I-70 to the mouth of Clear Creek Canyon in Golden, in both directions
    # all day (since Nov 22; before that, the ski direction only). Over max_km means TomTom left 6th Ave or looped,
    # so those rows are dropped.
    "sixth":    {"name": "6th Ave (US 6) from Coors Field to Golden", "max_km": 32, "min_km": 18,
                 # Westbound ends just short of Golden: with the Golden waypoint the router looped (34.9 km against
                 # 29.6 eastbound) and every westbound row was dropped as a detour until Nov 22.
                 "route": [(39.7562, -104.9942), (39.7254, -105.1500), (39.7430, -105.2400)],
                 "route_e": [(39.74245, -105.25436), (39.7254, -105.0800), (39.7562, -104.9942)],
                 "points": []},
    # Eldora, timed door to door from Coors Field. To stay inside the free allowance these run only in the
    # ski direction (heading up before noon, home after) and two of them every 30 minutes.
    "eldora_boulder": {"name": "Coors Field to Eldora by Boulder Canyon (US 36, CO 119)", "max_km": 100,
                       "every": 15, "ski_direction_only": True,
                       "route": [(39.7562, -104.9942), (40.0006, -105.3990), (39.96189, -105.51019), (39.9375, -105.5830)],
                       "points": []},
    # Coal Creek the way Ian drives it: I-70 west, US 6 to Golden, CO 93 north, then up CO 72.
    "eldora_coal":    {"name": "Coors Field to Eldora by Coal Creek Canyon (I-70, US 6, CO 93, CO 72)", "max_km": 100,
                       "every": 30, "ski_direction_only": True,
                       "route": [(39.7562, -104.9942), (39.8130, -105.2268), (39.8984, -105.3505), (39.96189, -105.51019), (39.9375, -105.5830)],
                       "points": []},
    "eldora_119":     {"name": "Coors Field to Eldora by CO 119 through Black Hawk", "max_km": 110,
                       "every": 30, "ski_direction_only": True,
                       "route": [(39.7562, -104.9942), (39.7958, -105.4929), (39.96189, -105.51019), (39.9375, -105.5830)],
                       "points": []},
    # I-25 and I-70 straight out to Floyd Hill (exit 244), skipping 6th Ave and the canyon. Timed by TomTom in the
    # ski direction from Nov 22 to Nov 29, 2026 (60 requests a day; every one of its 223 eastbound readings was a
    # detour, the router looping it out to 71 km). Since Nov 29 it costs no requests: derive_i25direct() builds
    # it both ways from the I-25 stretch the canyon and Eldora routes already time and CDOT's I-70 sensors, into
    # data/routes_derived/. The waypoints stay for the TomTom rows already logged.
    "i25direct": {"name": "I-25 and I-70 direct (Coors Field to I-70 exit 244)", "max_km": 60, "min_km": 40,
                  "every": 15, "derived": True,
                  "route": [(39.7562, -104.9942), (39.7835, -105.0662), (39.7794, -105.1392), (39.74238, -105.43138)],
                  "points": []},
}
# Flow only, no routing: the roads Ian drives to get to the mountains from the north and west of town.
# Points are vertices of TomTom's own geometry (checked Nov 22: all within 5 m of the road, FRC0 or FRC2).
FLOW_ONLY = {
    "corridor": {"name": "Front Range approaches (I-25 north, US 36 to Boulder, CO 58 Golden freeway)",
                 "points": [(39.8038, -104.9834), (39.8277, -104.9912),                      # I-25 north of downtown
                            (39.854, -105.0513), (39.9469, -105.1486), (39.9801, -105.2206),  # US 36 to Boulder
                            (39.7733, -105.1729)]},                                          # CO 58 Golden freeway
}
# Route times run 5 AM to 10 PM (to 8 PM before Nov 29, 2026; Ian asked for the side roads to keep updating in the
# evening, and Sunday traffic home runs past 8). Requests an hour: Berthoud 8 and 6th Ave 8 (both ways, every 15
# minutes), Clear Creek Canyon 4 and Loveland Pass 4 (both ways, every 30), Dillon 2 (ski direction, every 30),
# Eldora 8 (ski direction: Boulder Canyon every 15, Coal Creek and CO 119 every 30) = 34. 17 hours = 578 a day,
# about 17,900 in a 31-day month. I-25 direct was 4 more an hour; it is now built from CDOT (derive_i25direct).
# Flow stays 5 AM to 8 PM: 16 points every 30 minutes, 480 a day, about 14,900 a month, plus the crowd points
# below on the same allowance (about 2,900). After 8 PM closures come from COtrip and from routing (no route).
FLOW_GAP_MIN = 25
TOMTOM_HOURS = {"routing": (5, 22), "flow": (5, 20), "tiles": (0, 24)}


def route_jobs():
    """(route, direction, points) to time this run, honoring each route's cadence and direction."""
    jobs, slot = [], NOW.minute // 15
    for rk, R in ROUTE_POINTS.items():
        if not R.get("route") or R.get("derived"):
            continue
        if R.get("every") == 30 and slot % 2:
            continue
        for d, pts in (("W", R["route"]), ("E", R.get("route_e") or list(reversed(R["route"])))):
            if R.get("ski_direction_only") and d != ("W" if NOW.hour < 12 else "E"):
                continue
            jobs.append((rk, d, pts))
    return jobs


def tomtom_get(url, key, where):
    """One TomTom request, paced under its per-second limit. Retries a 429 or 5xx up to twice, with a
    pause. A routing 400 means TomTom found no way along the road, which is how it reports a closure."""
    for attempt in (1, 2, 3):
        time.sleep(0.35)
        try:
            return fetch_json(url, retries=0)
        except Exception as e:
            text = str(e)
            if attempt < 3 and re.search(r"HTTP Error (429|5\d\d)", text):
                time.sleep(2 * attempt)
                continue
            if "calculateRoute" in url and "HTTP Error 400" in text:
                return {"no_route": True}
            log_error(where, text.replace(key, "KEY"))
            return None


def line_dist_m(lat, lon, pts):
    """Distance in meters from a point to a polyline of TomTom coordinates."""
    import math
    kx, ky = 111320 * math.cos(math.radians(lat)), 110540
    best = None
    xy = [((p["longitude"] - lon) * kx, (p["latitude"] - lat) * ky) for p in pts]
    for (x0, y0), (x1, y1) in zip(xy, xy[1:] or xy):
        dx, dy = x1 - x0, y1 - y0
        t = 0 if dx == dy == 0 else max(0, min(1, -(x0 * dx + y0 * dy) / (dx * dx + dy * dy)))
        d = math.hypot(x0 + t * dx, y0 + t * dy)
        best = d if best is None else min(best, d)
    return None if best is None else round(best)


def tomtom_budget(state, kind, need, gap_min=12):
    """True if this run may spend `need` requests of `kind`; counts them per calendar month."""
    h0, h1 = TOMTOM_HOURS[kind]
    if not h0 <= NOW.hour < h1:
        return False
    last = state.get(f"tomtom_{kind}_last")
    if last and NOW_UTC - datetime.fromisoformat(last) < timedelta(minutes=gap_min):
        return False
    use = state.setdefault("tomtom_use", {}).setdefault(kind, {})
    month = NOW.strftime("%Y-%m")
    for m in [m for m in use if m < month]:
        del use[m]
    if use.get(month, 0) + need > TOMTOM_CAPS[kind]:
        return False
    use[month] = use.get(month, 0) + need
    state[f"tomtom_{kind}_last"] = NOW_UTC.isoformat()
    return True


def split_route(rk, d, route, geo):
    """Cut one TomTom route at the line-map nodes it passes. Returns one dict per stretch, in driving order:
    the two node ids, its key in ski-direction order ("coors>i25"), length, minutes with traffic, minutes on an
    empty road, delay, and its line. Minutes with traffic come from TomTom's turn-by-turn times (time from the
    start at each turn). The empty-road total is shared out along the route by the speed limits TomTom sends,
    so a 35 mph city street gets more of it than the freeway. Delay is the difference. TomTom's named jams on
    the stretch are kept too (jam_min); they miss slowness spread along a road, so they aren't the delay
    (Nov 25: 6th Ave ran 4 minutes slow with no jam listed)."""
    import math
    names = ROUTE_NODES.get(rk)
    if not names or len(geo) < 2:
        return []
    if d == "E":
        names = list(reversed(names))
    pts = [(p["latitude"], p["longitude"]) for p in geo]
    cum = [0.0]
    for (a, b), (c, e) in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot((c - a) * 110540, (e - b) * 111320 * math.cos(math.radians(a))))
    summ = route["summary"]
    scale = (summ.get("lengthInMeters") or cum[-1]) / (cum[-1] or 1)
    # Where each middle node falls on the line, kept only when it is in driving order.
    cuts, last = [(names[0], 0)], 0
    for n in names[1:-1]:
        lat, lon = NODES[n]
        kx = 111320 * math.cos(math.radians(lat))
        i, dist = min(((i, math.hypot((p[0] - lat) * 110540, (p[1] - lon) * kx)) for i, p in enumerate(pts)), key=lambda x: x[1])
        if dist <= NODE_SNAP_M and i > last:
            cuts.append((n, i))
            last = i
    cuts.append((names[-1], len(pts) - 1))
    # Live time at any point index, from the turn-by-turn instructions (time from the start at each turn).
    marks = sorted({(ins["pointIndex"], ins["travelTimeInSeconds"]) for ins in (route.get("guidance") or {}).get("instructions", [])
                    if isinstance(ins.get("pointIndex"), int) and isinstance(ins.get("travelTimeInSeconds"), (int, float))
                    and 0 <= ins["pointIndex"] < len(pts)})
    live_total, none_total = summ.get("travelTimeInSeconds"), summ.get("noTrafficTravelTimeInSeconds")
    if marks and live_total:
        marks = [(0, 0)] + [m for m in marks if m[0] > 0] + [(len(pts) - 1, live_total)]

    def live_at(i):
        for (i0, t0), (i1, t1) in zip(marks, marks[1:]):
            if i0 <= i <= i1:
                return t0 if cum[i1] == cum[i0] else t0 + (t1 - t0) * (cum[i] - cum[i0]) / (cum[i1] - cum[i0])
        return live_total
    secs = route.get("sections", [])
    jams = [x for x in secs if x.get("sectionType") == "TRAFFIC" and x.get("delayInSeconds")]
    # Empty-road weight of each piece of line: its length over its speed limit (60 km/h where none is given).
    limit = [None] * len(pts)
    for x in secs:
        if x.get("sectionType") == "SPEED_LIMIT" and x.get("maxSpeedLimitInKmh"):
            for i in range(max(0, x.get("startPointIndex", 0)), min(len(pts) - 1, x.get("endPointIndex", 0))):
                limit[i] = x["maxSpeedLimitInKmh"]
    wcum = [0.0]
    for i in range(len(pts) - 1):
        wcum.append(wcum[-1] + (cum[i + 1] - cum[i]) / (limit[i] or 60))
    out = []
    for (a, i0), (b, i1) in zip(cuts, cuts[1:]):
        if i1 <= i0:
            continue
        jam = 0.0
        for x in jams:
            s0, s1 = x.get("startPointIndex", 0), x.get("endPointIndex", 0)
            span = cum[min(s1, len(cum) - 1)] - cum[min(s0, len(cum) - 1)]
            lo, hi = max(s0, i0), min(s1, i1)
            if hi > lo and span > 0:
                jam += x["delayInSeconds"] * (cum[hi] - cum[lo]) / span
            elif s0 == s1 and i0 <= s0 < i1:
                jam += x["delayInSeconds"]
        free = (none_total or 0) * (wcum[i1] - wcum[i0]) / (wcum[-1] or 1)
        if len(marks) > 2:
            live = live_at(i1) - live_at(i0)
        else:
            live = free + jam
        key = f"{a}>{b}" if d == "W" else f"{b}>{a}"
        out.append({"from": a, "to": b, "key": key, "km": round((cum[i1] - cum[i0]) * scale / 1000, 1),
                    "minutes": round(live / 60, 1), "free_min": round(free / 60, 1),
                    "delay_min": round(max(0.0, live - free) / 60, 1), "jam_min": round(jam / 60, 1),
                    "line": simplify_line(pts[i0:i1 + 1], 120)})
    # The speed limits overstate an empty road on curvy roads (no one does the limit down Loveland Pass), so
    # the stretches never add up to more delay than TomTom gives the whole route: where the delay is still
    # comes from the stretches, how much from the route.
    total = max(0.0, (live_total or 0) - (none_total or 0)) / 60
    raw = sum(g["delay_min"] for g in out)
    if raw > total:
        for g in out:
            g["delay_min"] = round(g["delay_min"] * total / raw, 1) if raw else 0.0
            g["free_min"] = round(max(g["minutes"] - g["delay_min"], 0.1), 1)
    return out


def simplify_line(pts, max_pts=380):
    """Douglas-Peucker: keep the vertices where the road bends, drop the ones on straight stretches. Starts at
    10 m and loosens until the line fits in max_pts. (Every-nth thinning cut corners: Boulder Canyon showed as
    long straight chords.) Returns [[lat, lon], ...] rounded to 5 places."""
    import math
    if len(pts) <= 2:
        return [[round(a, 5), round(b, 5)] for a, b in pts]
    lat0 = pts[0][0]
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110540
    xy = [(p[1] * kx, p[0] * ky) for p in pts]

    def dp(tol):
        keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
        while stack:
            i, j = stack.pop()
            (x0, y0), (x1, y1) = xy[i], xy[j]
            dx, dy = x1 - x0, y1 - y0
            den = math.hypot(dx, dy)
            best, at = -1.0, None
            for k in range(i + 1, j):
                x, y = xy[k]
                d = math.hypot(x - x0, y - y0) if den == 0 else abs(dy * (x - x0) - dx * (y - y0)) / den
                if d > best:
                    best, at = d, k
            if at is not None and best > tol:
                keep.add(at)
                stack += [(i, at), (at, j)]
        return sorted(keep)
    tol, keep = 10.0, None
    while True:
        keep = dp(tol)
        if len(keep) <= max_pts or tol > 400:
            break
        tol *= 1.5
    return [[round(pts[k][0], 5), round(pts[k][1], 5)] for k in keep]


# I-25 direct without a TomTom request of its own (Nov 29, 2026). Its four stretches, heading up:
#   coors>i25i70  I-25, Coors Field to I-70: the same stretch the canyon and Eldora routes time (their readings matched
#                 I-25 direct's within 0.3 minutes in every run they shared, Nov 25 to 28)
#   i25i70>x261   I-70, I-25 to the Golden freeway: the canyon, Coal Creek and CO 119 routes time it too; CDOT's
#                 i25_golden band only when none ran in the last 35 minutes (CDOT's westbound sensors start at Federal)
#   x261>us6      I-70, Golden freeway to US 6: CDOT's golden_us6 band
#   us6>floyd     I-70, US 6 to Floyd Hill: CDOT's us6_floyd band
# On CDOT stretches the empty road is the normal time (85th-percentile speed), the same as on the line map.
# Each run's result goes to data/routes_derived/ (with its sources), never into the TomTom files.
DERIVED_FRESH_MIN = 35
I25DIRECT_PARTS = [("coors>i25i70", ("eldora_boulder", "canyon", "eldora_coal", "eldora_119"), None),
                   ("i25i70>x261", ("canyon", "eldora_coal", "eldora_119"), "i25_golden"),
                   ("x261>us6", (), "golden_us6"),
                   ("us6>floyd", (), "us6_floyd")]


def derive_i25direct(now):
    out = now["routes"].setdefault("i25direct", {"name": ROUTE_POINTS["i25direct"]["name"]})
    try:
        st = i70_stretches()
    except Exception as e:
        log_error("routes:i25direct:cdot", e)
        st = {}
    cdot_ok = bool(st.get("at")) and NOW - datetime.fromisoformat(st["at"]) <= timedelta(minutes=20)
    rows, did = [], {}
    for d in "WE":
        segs, srcs = [], []
        for key, from_routes, band in I25DIRECT_PARTS:
            best = None
            for rk in from_routes:
                v = (now["routes"].get(rk) or {}).get(d) or {}
                if not v.get("at") or v.get("detour"):
                    continue
                at = datetime.fromisoformat(v["at"])
                g = next((x for x in v.get("segs") or [] if x.get("key") == key), None)
                if g and NOW - at <= timedelta(minutes=DERIVED_FRESH_MIN) and (best is None or at > best[2]):
                    best = (g, rk, at)
            if best:
                g = best[0]
                segs.append({k: g.get(k) for k in ("from", "to", "key", "km", "minutes", "free_min", "delay_min")})
                srcs.append(f"tomtom:{best[1]}")
                continue
            b = (st.get(band) or {}).get(d) if band and cdot_ok else None
            if b and b.get("norm_min"):
                a, z = key.split(">")
                segs.append({"from": a if d == "W" else z, "to": z if d == "W" else a, "key": key,
                             "minutes": round(b["norm_min"] + (b["delay_min"] or 0), 1), "free_min": b["norm_min"],
                             "delay_min": b["delay_min"] or 0})
                srcs.append(f"cdot:{band}")
                continue
            segs = None
            break
        if not segs:
            continue   # a stretch had no fresh reading: the last result stays, with its time
        if d == "E":
            segs.reverse()   # driving order heading home
        m, fr = round(sum(g["minutes"] for g in segs), 1), round(sum(g["free_min"] for g in segs), 1)
        dl = round(sum(max(0, g["delay_min"] or 0) for g in segs), 1)
        src = " + ".join(dict.fromkeys(srcs))
        out[d] = {"minutes": m, "free_min": fr, "delay_min": dl, "detour": False, "at": NOW_ISO, "derived": src, "segs": segs}
        rows.append([NOW_ISO, "i25direct", d, m, fr, dl, src])
        did[d] = dl
    append_rows("routes_derived", ["snapshot_time", "route", "dir", "minutes", "free_min", "delay_min", "sources"], rows)
    return did


def log_routes(state):
    key = os.environ.get("TOMTOM_API_KEY", "").strip()
    if not key:
        return "no TomTom key yet"
    path = os.path.join(DATA, "routes_now.json")
    try:
        with open(path) as f:
            now = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        now = {"routes": {}}
    did = []
    state.pop("route_shortest_m", None)
    calib = now.setdefault("calibration", {})

    jobs = route_jobs()
    if jobs and tomtom_budget(state, "routing", len(jobs)):
        rows, seg_rows = [], []
        for rk, R in ROUTE_POINTS.items():
            out = now["routes"].setdefault(rk, {"name": R["name"]})
            for d, pts in [(jd, jp) for jk, jd, jp in jobs if jk == rk]:
                locs = ":".join(f"{lat},{lon}" for lat, lon in pts)
                j = tomtom_get(TOMTOM_ROUTE.format(locs) + f"?key={key}&traffic=true&computeTravelTimeFor=all"
                               "&routeType=fastest&travelMode=car&sectionType=traffic&sectionType=speedLimit&instructionsType=coded",
                               key, f"routes:{rk}:{d}")
                if j and j.get("no_route"):
                    rows.append([NOW_ISO, rk, d, "", "", "", "", "", True])
                    out[d] = {"delay_min": None, "minutes": None, "free_min": None, "detour": True, "no_route": True, "at": NOW_ISO}
                    continue
                if not j or not j.get("routes"):
                    out[d] = None
                    continue
                r = j["routes"][0]["summary"]
                geo = [p for leg in j["routes"][0].get("legs", []) for p in leg.get("points", [])]
                calib[f"{rk}-{d}"] = {"km": round((r.get("lengthInMeters") or 0) / 1000, 1),
                                      "path": [[round(p["latitude"], 5), round(p["longitude"], 5)] for p in geo[::max(1, len(geo) // 12)]]}
                length, live, none = r.get("lengthInMeters"), r.get("travelTimeInSeconds"), r.get("noTrafficTravelTimeInSeconds")
                # Longer than the road itself means the router went another way: closed, blocked or a bad waypoint.
                detour = bool(length and length > R["max_km"] * 1000)
                rows.append([NOW_ISO, rk, d, length, live, none, r.get("historicTrafficTravelTimeInSeconds"),
                             r.get("trafficDelayInSeconds"), detour])
                out[d] = {"delay_min": None if detour or not (live and none) else round(max(0, live - none) / 60, 1),
                          "minutes": round(live / 60, 1) if live else None, "free_min": round(none / 60, 1) if none else None,
                          "detour": detour, "at": NOW_ISO}
                if not detour and geo:
                    # The whole road, end to end, for the dashboard map (thinned to about 150 points).
                    out[d]["line"] = simplify_line([(p["latitude"], p["longitude"]) for p in geo])
                    # Each stretch between line-map nodes, on its own.
                    try:
                        segs = split_route(rk, d, j["routes"][0], geo)
                    except Exception as e:
                        log_error(f"routes:{rk}:{d}:split", e)
                        segs = []
                    if segs:
                        out[d]["segs"] = segs
                        seg_rows += [[NOW_ISO, rk, d, g["key"], g["from"], g["to"], g["km"], g["minutes"], g["free_min"], g["delay_min"], g["jam_min"]] for g in segs]
                    else:
                        out[d].pop("segs", None)
        append_rows("routes", ["snapshot_time", "route", "dir", "length_m", "travel_s", "no_traffic_s",
                               "historic_s", "delay_s", "detour"], rows)
        # One row per stretch between line-map nodes (since Nov 25), so each road has its own history.
        append_rows("route_segments", ["snapshot_time", "route", "dir", "segment", "from", "to", "km",
                                       "minutes", "free_min", "delay_min", "jam_min"], seg_rows)
        did.append("routing")
        try:
            derive_i25direct(now)
        except Exception as e:
            log_error("routes:i25direct", e)

    flow_sets = {**ROUTE_POINTS, **FLOW_ONLY}
    if tomtom_budget(state, "flow", sum(len(R["points"]) for R in flow_sets.values()), FLOW_GAP_MIN):
        rows = []
        for rk, R in flow_sets.items():
            out = now["routes"].setdefault(rk, {"name": R["name"]})
            closed, slow = False, []
            for i, (lat, lon) in enumerate(R["points"]):
                j = tomtom_get(f"{TOMTOM_FLOW}?point={lat},{lon}&unit=MPH&key={key}", key, f"routes:{rk}:point{i}")
                if not j or "flowSegmentData" not in j:
                    continue
                d = j["flowSegmentData"]
                pts = (d.get("coordinates") or {}).get("coordinate") or []
                snap_m = line_dist_m(lat, lon, pts)
                calib[f"{rk}-p{i}"] = {"snap_m": snap_m, "frc": d.get("frc"),
                                       "segment": [[round(p["latitude"], 5), round(p["longitude"], 5)] for p in pts[::max(1, len(pts) // 6)]]}
                rows.append([NOW_ISO, rk, i, d.get("frc"), d.get("currentSpeed"), d.get("freeFlowSpeed"),
                             d.get("currentTravelTime"), d.get("freeFlowTravelTime"), d.get("confidence"),
                             bool(d.get("roadClosure")), snap_m])
                if snap_m is not None and snap_m > 400:
                    continue   # landed on some other road
                closed = closed or bool(d.get("roadClosure"))
                if d.get("currentSpeed") and d.get("freeFlowSpeed"):
                    # The road stretch this reading covers, thinned to 80 points, for the dashboard map.
                    line = [[round(p["latitude"], 5), round(p["longitude"], 5)] for p in pts[::max(1, -(-len(pts) // 80))]]
                    if pts and line[-1] != [round(pts[-1]["latitude"], 5), round(pts[-1]["longitude"], 5)]:
                        line.append([round(pts[-1]["latitude"], 5), round(pts[-1]["longitude"], 5)])
                    slow.append({"point": i, "mph": d["currentSpeed"], "normal_mph": d["freeFlowSpeed"],
                                 "closed": bool(d.get("roadClosure")), "line": line})
            out["closed"] = closed
            out["points"] = slow
            out["points_at"] = NOW_ISO
        append_rows("route_points", ["snapshot_time", "route", "point", "frc", "current_mph", "freeflow_mph",
                                     "current_tt_s", "freeflow_tt_s", "confidence", "closed", "snap_m"], rows)
        did.append("flow")

    if not did:
        return "not due"
    now["updated"] = NOW_ISO
    now["tomtom_use"] = {k: v.get(NOW.strftime("%Y-%m"), 0) for k, v in state.get("tomtom_use", {}).items()}
    now["tomtom_caps"] = TOMTOM_CAPS
    with open(path, "w") as f:
        json.dump(now, f, indent=1)
        f.write("\n")
    return {rk: {d: (v.get(d) or {}).get("delay_min") for d in "WE"} for rk, v in now["routes"].items()}


# ---------------------------------------------------------------------------
# TomTom flow tiles (side-by-side test from Nov 29, 2026): every timed stretch, both directions, around the clock.
# Routing can't do that inside its free 20,000 calls a month (all eight routes both ways every 15 minutes would
# be about 47,600), but Traffic Flow vector tiles have their own free 200,000 a month. A tile holds every road
# in its square with a speed for each direction (relative to TomTom's free flow) and a closure flag. The probe
# (branch probe-tiles, Nov 29) found zoom 12 covers every side road but 6th Ave's last stretch into Golden,
# which takes three zoom 13 tiles, and the upper Eldora road, which TomTom has no flow for at any zoom.
# 38 tiles every 15 minutes is about 113,000 a month. Logged next to routing (data/tile_segments) until the two
# are shown to agree in real traffic; nothing on the page reads them yet.
TOMTOM_TILE = "https://api.tomtom.com/traffic/map/4/tile/flow/relative/{z}/{x}/{y}.pbf"
TILE_PARAMS = "roadTypes=[0,1,2,3,4,5,6]&tags=[road_type,traffic_level,traffic_road_coverage,road_closure]"
TILES = {12: [(841, 1556), (842, 1556), (843, 1555), (843, 1556), (844, 1552), (844, 1553), (844, 1554), (845, 1554),
              (846, 1551), (847, 1551), (847, 1552), (847, 1553), (848, 1550), (848, 1551), (848, 1552), (848, 1553),
              (848, 1554), (849, 1550), (849, 1551), (849, 1552), (849, 1554), (850, 1550), (850, 1551), (850, 1552),
              (850, 1553), (850, 1554), (851, 1551), (851, 1553), (851, 1554), (852, 1551), (852, 1552), (852, 1553),
              (852, 1554), (853, 1553), (853, 1554)],
         13: [(1701, 3108), (1701, 3109), (1702, 3109)]}   # 6th Ave, Indiana St to Golden
TILE_STEP_M = 100                   # each stretch is read every 100 m along the route's own line
TILE_MATCH_M = {12: 60, 13: 40}     # a tile road counts within this distance of the point...
TILE_SLACK_M = {12: 20, 13: 15}     # ...and no farther than this beyond the nearest tile road (switchbacks)
TILE_SLOW = 0.6                     # under 60% of free flow counts toward slow_km


def _pb_varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        if c < 0x80:
            return r, i
        s += 7


def _pb_fields(b):
    i, n = 0, len(b)
    while i < n:
        k, i = _pb_varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _pb_varint(b, i)
        elif w == 1:
            v, i = b[i:i + 8], i + 8
        elif w == 2:
            ln, i = _pb_varint(b, i)
            v, i = b[i:i + ln], i + ln
        elif w == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError(f"protobuf wire type {w}")
        yield f, w, v


def _pb_packed(b):
    out, i = [], 0
    while i < len(b):
        v, i = _pb_varint(b, i)
        out.append(v)
    return out


def _zz(n):
    return (n >> 1) ^ -(n & 1)


def _mvt_value(b):
    import struct
    for f, _, v in _pb_fields(b):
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


def _mvt_lines(geom):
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
            raise ValueError(f"MVT geometry command {cid}")
    return [ln for ln in lines if len(ln) > 1]


def mvt_decode(b):
    """A Mapbox Vector Tile (protobuf) to [(extent, [(properties, lines in tile pixels)])], one per layer."""
    layers = []
    for f, _, v in _pb_fields(b):
        if f != 3:
            continue
        keys, vals, feats, extent = [], [], [], 4096
        for lf, _, lv in _pb_fields(v):
            if lf == 2:
                feats.append(lv)
            elif lf == 3:
                keys.append(lv.decode("utf-8", "replace"))
            elif lf == 4:
                vals.append(_mvt_value(lv))
            elif lf == 5:
                extent = lv
        out = []
        for fb in feats:
            tags, geom, typ = [], [], 0
            for ff, fw, fv in _pb_fields(fb):
                if ff == 2:
                    tags += _pb_packed(fv) if fw == 2 else [fv]
                elif ff == 3:
                    typ = fv
                elif ff == 4:
                    geom += _pb_packed(fv) if fw == 2 else [fv]
            if typ == 2:
                out.append(({keys[tags[j]]: vals[tags[j + 1]] for j in range(0, len(tags) - 1, 2)}, _mvt_lines(geom)))
        layers.append((extent, out))
    return layers


def tile_xy(lat, lon, z):
    """Fractional slippy-map tile coordinates."""
    import math
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


class FlowTile:
    """One decoded flow tile: road pieces in a coarse grid, for nearest-road lookups in tile pixels."""
    CELL = 256

    def __init__(self, z, x, y, body):
        self.z, self.x, self.y, self.extent, self.props, self.grid = z, x, y, 4096, [], {}
        for extent, feats in mvt_decode(body):
            self.extent = extent
            for props, lines in feats:
                fi = len(self.props)
                self.props.append(props)
                for ln in lines:
                    for (x0, y0), (x1, y1) in zip(ln, ln[1:]):
                        if (x0, y0) == (x1, y1):
                            continue
                        p = (x0, y0, x1, y1, fi)
                        for cx in range(int(min(x0, x1) // self.CELL), int(max(x0, x1) // self.CELL) + 1):
                            for cy in range(int(min(y0, y1) // self.CELL), int(max(y0, y1) // self.CELL) + 1):
                                self.grid.setdefault((cx, cy), []).append(p)

    def match(self, lat0, lon0, lat1, lon1):
        """Properties of the tile road under the piece (lat0, lon0) -> (lat1, lon1) that runs the same way, or None."""
        import math
        z, E = self.z, self.extent
        ax, ay = tile_xy((lat0 + lat1) / 2, (lon0 + lon1) / 2, z)
        bx0, by0 = tile_xy(lat0, lon0, z)
        bx1, by1 = tile_xy(lat1, lon1, z)
        px, py = (ax - self.x) * E, (ay - self.y) * E
        vx, vy = (bx1 - bx0) * E, (by1 - by0) * E
        vn = math.hypot(vx, vy) or 1
        mpp = 40075016.686 * math.cos(math.radians((lat0 + lat1) / 2)) / 2 ** z / E
        r = TILE_MATCH_M[z] / mpp
        best, d_any, seen = None, None, set()
        for cx in range(int((px - r) // self.CELL), int((px + r) // self.CELL) + 1):
            for cy in range(int((py - r) // self.CELL), int((py + r) // self.CELL) + 1):
                for p in self.grid.get((cx, cy), ()):
                    if id(p) in seen:
                        continue
                    seen.add(id(p))
                    x0, y0, x1, y1, fi = p
                    dx, dy = x1 - x0, y1 - y0
                    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
                    d = math.hypot(px - x0 - t * dx, py - y0 - t * dy)
                    if d > r:
                        continue
                    d_any = d if d_any is None else min(d_any, d)
                    if (dx * vx + dy * vy) / (math.hypot(dx, dy) * vn) >= 0.7 and (best is None or d < best[0]):
                        best = (d, fi)
        if best is None or best[0] > d_any + TILE_SLACK_M[z] / mpp:
            return None
        return self.props[best[1]]


def _tile_pieces(line):
    """A [lat, lon] line cut into pieces of about TILE_STEP_M: (lat0, lon0, lat1, lon1, meters)."""
    import math
    out = []
    for (a0, o0), (a1, o1) in zip(line, line[1:]):
        d = math.hypot((o1 - o0) * 111320 * math.cos(math.radians((a0 + a1) / 2)), (a1 - a0) * 110540)
        if d < 0.5:
            continue
        k = max(1, round(d / TILE_STEP_M))
        out += [(a0 + (a1 - a0) * j / k, o0 + (o1 - o0) * j / k, a0 + (a1 - a0) * (j + 1) / k, o0 + (o1 - o0) * (j + 1) / k, d / k)
                for j in range(k)]
    return out


def tile_stretches(routes_now):
    """Each line-map stretch once per direction, with the line and empty-road minutes of the first route that times it."""
    out = {}
    for rk in ROUTE_POINTS:
        for d in ("W", "E"):
            v = ((routes_now.get("routes") or {}).get(rk) or {}).get(d) or {}
            for s in v.get("segs") or []:
                if isinstance(s, dict) and s.get("line") and len(s["line"]) > 1 and (s["key"], d) not in out:
                    out[(s["key"], d)] = {"route": rk, "from": s.get("from"), "to": s.get("to"), "km": s.get("km"),
                                          "free_min": s.get("free_min"), "line": s["line"]}
    return out


def score_stretch(st, tiles):
    """Read one stretch off the tiles. factor = mean of 1/relative speed over the part the tiles cover, by length."""
    w_all = w_cov = inv = slow = shut = 0.0
    for p in _tile_pieces(st["line"]):
        w_all += p[4]
        props = None
        for z in sorted(TILES):
            fx, fy = tile_xy((p[0] + p[2]) / 2, (p[1] + p[3]) / 2, z)
            t = tiles.get((z, int(fx), int(fy)))
            props = t.match(*p[:4]) if t else None
            if props:
                break
        if not props:
            continue
        lv = props.get("traffic_level")
        rel = lv if isinstance(lv, (int, float)) and lv > 0 else 1.0
        w_cov += p[4]
        inv += p[4] / max(rel, 0.05)
        if rel < TILE_SLOW:
            slow += p[4]
        if props.get("road_closure"):
            shut += p[4]
    if not w_all:
        return None
    cov = w_cov / w_all
    factor = inv / w_cov if w_cov else None
    fm = st.get("free_min")
    tile_min = None if factor is None or not fm else fm * ((1 - cov) + cov * factor)
    return {"covered": round(cov, 3), "factor": None if factor is None else round(factor, 4), "slow_km": round(slow / 1000, 2),
            "closed_km": round(shut / 1000, 2), "tile_min": None if tile_min is None else round(tile_min, 2),
            "delay_min": None if tile_min is None else round(tile_min - fm, 2)}


def log_tiles(state):
    key = os.environ.get("TOMTOM_API_KEY", "").strip()
    if not key:
        return "no TomTom key yet"
    want = [(z, x, y) for z, xs in TILES.items() for x, y in xs]
    if not tomtom_budget(state, "tiles", len(want), gap_min=8):     # 8, not 12: a run that starts late mustn't make the next one skip
        return "not due"
    tiles, failed = {}, []
    for z, x, y in want:
        body = None
        for attempt in (1, 2, 3):
            time.sleep(0.2)
            try:
                req = urllib.request.Request(TOMTOM_TILE.format(z=z, x=x, y=y) + f"?key={key}&{TILE_PARAMS}",
                                             headers={"User-Agent": USER_AGENT, "Accept": "application/x-protobuf"})
                with urllib.request.urlopen(req, timeout=25) as r:
                    body = r.read()
                break
            except Exception as e:
                err = str(e).replace(key, "KEY")
                if attempt < 3 and re.search(r"HTTP Error (429|5\d\d)|timed out|reset", err):
                    time.sleep(2 * attempt)
                    continue
                failed.append(f"{z}/{x}/{y} {err[:80]}")
                break
        if body is not None:
            try:
                tiles[(z, x, y)] = FlowTile(z, x, y, body)
            except Exception as e:
                failed.append(f"{z}/{x}/{y} decode {str(e)[:80]}")
    if failed:
        log_error("tiles", f"{len(failed)} of {len(want)} tiles failed, e.g. {failed[0]}")
    if not tiles:
        return f"all {len(want)} tiles failed"
    routes_now = _read_json("routes_now.json", {}) or {}
    rows, now = [], {"at": NOW_ISO, "tiles": f"{len(tiles)}/{len(want)}", "stretches": {}}
    for (sk, d), st in tile_stretches(routes_now).items():
        r = score_stretch(st, tiles)
        if not r:
            continue
        rows.append([NOW_ISO, sk, d, st["from"], st["to"], st["route"], st["km"], r["covered"], r["factor"], r["slow_km"],
                     r["closed_km"], st["free_min"], r["tile_min"], r["delay_min"]])
        now["stretches"][f"{sk}|{d}"] = {k: r[k] for k in ("covered", "delay_min", "slow_km", "closed_km")}
    append_rows("tile_segments", ["snapshot_time", "segment", "dir", "from", "to", "line_from_route", "km", "covered",
                                  "factor", "slow_km", "closed_km", "free_min", "tile_min", "delay_min"], rows)
    with open(os.path.join(DATA, "tiles_now.json"), "w") as f:
        json.dump(now, f, indent=1)
        f.write("\n")
    cov = sum(r[7] * (r[6] or 0) for r in rows) / (sum(r[6] or 0 for r in rows) or 1)
    msg = f"{len(tiles)}/{len(want)} tiles, {len(rows)} stretches, {cov:.0%} of their length covered"
    # Ian's work commute, read off the same tiles after the ski stretches are saved (see log_commute).
    try:
        msg += f"; commute {log_commute(state, tiles, key)}"
    except Exception as e:
        log_error("commute", f"{e} | {traceback.format_exc(limit=2)}")
    return msg


# ---------------------------------------------------------------------------
# Ian's work commute (Nov 30, 2026): his door in Denver to his office in Boulder, by I-25, US 36 and Foothills
# Parkway, both ways, around the clock. It is kept apart from the ski data on purpose: its own route, its own files
# (data/commute/YYYY-MM.csv, data/commute_now.json), and nothing in the ski stretches, nodes, model or dashboard.json
# reads it or changes for it. It is read off the flow tiles log_tiles has already downloaded, so it costs no TomTom
# requests per run.
# Privacy (Dec 1, 2026): this repo is public, so the two addresses, the door-to-door line, the waypoints and the
# turn list live only in data/commute_private.enc, encrypted (AES-256, openssl) with the COMMUTE_KEY Actions secret.
# The public data/commute_route.json has "Home" and "Work" for names and each line clipped COMMUTE_CLIP_M short of
# either door; it is what the commute page draws. The logger scores the full line from the private file.
# If the private route is missing or COMMUTE_V goes up, the route is asked for again (2 routing requests);
# a route longer than COMMUTE_MAX_KM went somewhere else and is not saved.
COMMUTE_V = 2
COMMUTE_MAX_KM = 47
COMMUTE_CLIP_M = 1200
COMMUTE_PRIVATE = "commute_private.enc"
COMMUTE = {
    "home": {"name": "Home"},
    "work": {"name": "Work"},
    "dirs": {
        "to_work": {"from": "home", "to": "work",
                    # Where each section starts, in driving order: the ramp onto I-25, exit 217A onto US 36, the
                    # Foothills Parkway exit.
                    "sections": [("streets", "Denver streets to I-25", None),
                                 ("i25", "I-25 to US 36", (39.76683, -104.99484)),
                                 ("us36", "US 36, I-25 to Foothills", (39.82143, -104.98252)),
                                 ("boulder", "Boulder streets", (39.98317, -105.22715))]},
        "to_home": {"from": "work", "to": "home",
                    "sections": [("boulder", "Boulder streets", None),
                                 ("us36", "US 36, Foothills to I-25", (39.98888, -105.23177)),
                                 ("i25", "I-25, US 36 to downtown", (39.82748, -104.98693)),
                                 ("streets", "Denver streets home", (39.77584, -104.98962))]},
    },
}


def _commute_crypt(data, decrypt):
    """openssl AES-256-CBC with PBKDF2, keyed by the COMMUTE_KEY secret. Bytes in, bytes out; None without a key."""
    import subprocess
    if not os.environ.get("COMMUTE_KEY"):
        return None
    args = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A", "-pass", "env:COMMUTE_KEY"]
    r = subprocess.run(args + (["-d"] if decrypt else ["-salt"]), input=data, capture_output=True, timeout=30)
    if r.returncode:
        raise RuntimeError(f"openssl {'decrypt' if decrypt else 'encrypt'} failed: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout


def commute_private():
    """The private commute data: {"home": [lat, lon], "work": [lat, lon], "via": {dir: [[lat, lon], ...]},
    "route": the full door-to-door route or None}. None when there is no key or no file."""
    path = os.path.join(DATA, COMMUTE_PRIVATE)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        raw = _commute_crypt(f.read().strip(), True)
    return json.loads(raw) if raw is not None else None


def commute_save_private(priv):
    out = _commute_crypt(json.dumps(priv, separators=(",", ":")).encode(), False)
    with open(os.path.join(DATA, COMMUTE_PRIVATE), "wb") as f:
        f.write(out + b"\n")


def commute_public(route, priv):
    """What may be published of a full route: no addresses, no turns, every line clipped COMMUTE_CLIP_M short of
    both doors (a section left with fewer than 2 points gets an empty line)."""
    import math
    ends = [tuple(priv["home"]), tuple(priv["work"])]
    def far(p):
        return all(math.hypot((p[0] - a) * 110540, (p[1] - b) * 111320 * math.cos(math.radians(a))) > COMMUTE_CLIP_M
                   for a, b in ends)
    dirs = {}
    for dk, R in route["dirs"].items():
        secs = []
        for s in R["sections"]:
            line = [p for p in s["line"] if far(p)]
            secs.append({"key": s["key"], "name": s["name"], "km": s["km"], "free_min": s["free_min"],
                         "line": line if len(line) >= 2 else []})
        dirs[dk] = {"km": R["km"], "free_min": R["free_min"], "sections": secs}
    return {"v": route["v"], "made": route["made"], "home": COMMUTE["home"]["name"], "work": COMMUTE["work"]["name"],
            "source": "TomTom routing, fastest on an empty road. Lines stop about 1 km short of each end on purpose.",
            "dirs": dirs}


COMMUTE_CDOT = {"to_work": "I25N", "to_home": "I25S"}   # CDOT's I-25 sensors, read next to the tiles on the I-25 section
COMMUTE_CDOT_M = 150                                    # a CDOT segment counts when both its ends are this close to it


def _pts_dist_m(lat, lon, line):
    """Meters from a point to a [[lat, lon], ...] line."""
    import math
    kx, ky = 111320 * math.cos(math.radians(lat)), 110540
    xy = [((p[1] - lon) * kx, (p[0] - lat) * ky) for p in line]
    best = None
    for (x0, y0), (x1, y1) in zip(xy, xy[1:] or xy):
        dx, dy = x1 - x0, y1 - y0
        t = 0 if dx == dy == 0 else max(0, min(1, -(x0 * dx + y0 * dy) / (dx * dx + dy * dy)))
        d = math.hypot(x0 + t * dx, y0 + t * dy)
        best = d if best is None else min(best, d)
    return best


def commute_build(dk, route):
    """One direction of the commute from a TomTom route: the whole line and its sections, each with its length, its
    line and its empty-road minutes. The empty-road total is shared out by the speed limits TomTom sends, as in
    split_route, so a city street gets more of it per mile than the freeway."""
    import math
    C = COMMUTE["dirs"][dk]
    geo = [p for leg in route.get("legs", []) for p in leg.get("points", [])]
    pts = [(p["latitude"], p["longitude"]) for p in geo]
    if len(pts) < 2:
        raise ValueError(f"{dk}: no route line")
    cum = [0.0]
    for (a, b), (c, e) in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot((c - a) * 110540, (e - b) * 111320 * math.cos(math.radians(a))))
    summ = route["summary"]
    scale = (summ.get("lengthInMeters") or cum[-1]) / (cum[-1] or 1)
    cuts, last = [0], 0
    for key, name, at in C["sections"][1:]:
        kx = 111320 * math.cos(math.radians(at[0]))
        i, dist = min(((i, math.hypot((p[0] - at[0]) * 110540, (p[1] - at[1]) * kx)) for i, p in enumerate(pts) if i > last),
                      key=lambda x: x[1])
        if dist > 400:
            raise ValueError(f"{dk}: the route misses the start of {key} by {dist:.0f} m")
        cuts.append(i)
        last = i
    cuts.append(len(pts) - 1)
    limit = [None] * len(pts)
    for x in route.get("sections", []):
        if x.get("sectionType") == "SPEED_LIMIT" and x.get("maxSpeedLimitInKmh"):
            for i in range(max(0, x.get("startPointIndex", 0)), min(len(pts) - 1, x.get("endPointIndex", 0))):
                limit[i] = x["maxSpeedLimitInKmh"]
    wcum = [0.0]
    for i in range(len(pts) - 1):
        wcum.append(wcum[-1] + (cum[i + 1] - cum[i]) / (limit[i] or 60))
    none = summ.get("noTrafficTravelTimeInSeconds") or summ.get("travelTimeInSeconds") or 0
    secs = []
    for (key, name, _), i0, i1 in zip(C["sections"], cuts, cuts[1:]):
        secs.append({"key": key, "name": name, "km": round((cum[i1] - cum[i0]) * scale / 1000, 2),
                     "free_min": round(none * (wcum[i1] - wcum[i0]) / (wcum[-1] or 1) / 60, 2),
                     "line": simplify_line(pts[i0:i1 + 1], 400)})
    roads = [{"km": round((ins.get("routeOffsetInMeters") or 0) / 1000, 1), "do": ins.get("message")}
             for ins in (route.get("guidance") or {}).get("instructions", []) if ins.get("message")]
    return {"km": round((summ.get("lengthInMeters") or 0) / 1000, 2), "free_min": round(none / 60, 2),
            "sections": secs, "turns": roads}


def commute_route(state, key):
    """The commute's fixed route, both ways, door to door, from the private file; asked of TomTom only when it is
    missing or COMMUTE_V went up (2 routing requests, counted against the routing allowance). Each rebuild also
    rewrites the clipped public data/commute_route.json."""
    priv = commute_private()
    if priv is None:
        raise RuntimeError("no private commute data: the COMMUTE_KEY secret or data/commute_private.enc is missing")
    cur = priv.get("route")
    if cur and cur.get("v") == COMMUTE_V:
        return cur
    if not tomtom_budget(state, "routing", 2, gap_min=0):
        return cur
    out = {"v": COMMUTE_V, "made": NOW_ISO, "home": COMMUTE["home"]["name"], "work": COMMUTE["work"]["name"],
           "source": "TomTom routing, fastest on an empty road; home with waypoints", "dirs": {}}
    for dk, C in COMMUTE["dirs"].items():
        stops = [priv[C["from"]], *priv.get("via", {}).get(dk, []), priv[C["to"]]]
        locs = ":".join(f"{lat},{lon}" for lat, lon in stops)
        j = tomtom_get(TOMTOM_ROUTE.format(locs) + f"?key={key}&traffic=false&computeTravelTimeFor=all&routeType=fastest"
                       "&travelMode=car&sectionType=speedLimit&instructionsType=text&language=en-US", key, f"commute:route:{dk}")
        if not j or not j.get("routes"):
            return cur
        km = (j["routes"][0].get("summary") or {}).get("lengthInMeters", 0) / 1000
        if km > COMMUTE_MAX_KM:
            log_error(f"commute:route:{dk}", f"TomTom's route is {km:.1f} km, over {COMMUTE_MAX_KM}: a waypoint sent it another way")
            return cur
        out["dirs"][dk] = commute_build(dk, j["routes"][0])
    priv["route"] = out
    commute_save_private(priv)
    with open(os.path.join(DATA, "commute_route.json"), "w") as f:
        json.dump(commute_public(out, priv), f, indent=1)
        f.write("\n")
    return out


def _cdot_commute(dk, line):
    """CDOT's own I-25 reading over the commute's I-25 section: (km matched, minutes at CDOT's speeds), minutes None
    when a matched segment has no trusted speed. Uses the speed feed log_cdot already fetched this run."""
    import math
    km = mins = 0.0
    ok = True
    for f in CDOT_RAW.get("speed") or []:
        p = f.get("properties") or f
        if str(p.get("route_name", "")) != COMMUTE_CDOT[dk]:
            continue
        coords = (f.get("geometry") or {}).get("coordinates") or []
        while coords and isinstance(coords[0], list) and coords[0] and isinstance(coords[0][0], list):
            coords = [pt for ln in coords for pt in ln]
        if len(coords) < 2:
            continue
        (lon0, lat0), (lon1, lat1) = coords[0][:2], coords[-1][:2]
        if (_pts_dist_m(lat0, lon0, line) or 1e9) > COMMUTE_CDOT_M or (_pts_dist_m(lat1, lon1, line) or 1e9) > COMMUTE_CDOT_M:
            continue
        seg = sum(math.hypot((b[0] - a[0]) * 111320 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 110540)
                  for a, b in zip(coords, coords[1:])) / 1000
        km += seg
        speed, conf = p.get("speed"), p.get("confidence_level") or 0
        if speed and conf >= MIN_CONFIDENCE:
            mins += seg / (speed * 1.609344) * 60
        else:
            ok = False
    return (round(km, 2) if km else None), (round(mins, 2) if km and ok else None)


def log_commute(state, tiles, key):
    """Each direction of the commute read off this run's tiles, by section and in total, into data/commute/ and
    data/commute_now.json. Same math as the ski stretches (score_stretch): the part the tiles don't cover counts
    at empty-road time."""
    route = commute_route(state, key)
    if not route or not route.get("dirs"):
        return "no route yet"
    rows, now = [], {"at": NOW_ISO, "home": route.get("home"), "work": route.get("work"), "route_made": route.get("made"),
                     "dirs": {}}
    for dk, R in route["dirs"].items():
        tot = {"km": 0.0, "cov_km": 0.0, "slow_km": 0.0, "closed_km": 0.0, "free_min": 0.0, "minutes": 0.0}
        secs, complete = [], True
        for s in R["sections"]:
            r = score_stretch({"line": s["line"], "free_min": s["free_min"]}, tiles)
            if not r or r["tile_min"] is None:
                # Nothing on the tiles for this section (or a tile failed): count it at empty road and say so.
                r = {"covered": 0.0, "factor": None, "slow_km": 0.0, "closed_km": 0.0, "tile_min": s["free_min"], "delay_min": 0.0}
                complete = False
            cdot_km = cdot_min = None
            if s["key"] == "i25":
                try:
                    cdot_km, cdot_min = _cdot_commute(dk, s["line"])
                except Exception as e:
                    log_error("commute:cdot", e)
            rows.append([NOW_ISO, dk, s["key"], s["km"], r["covered"], r["factor"], r["slow_km"], r["closed_km"],
                         s["free_min"], r["tile_min"], r["delay_min"], cdot_km, cdot_min])
            secs.append({"key": s["key"], "name": s["name"], "km": s["km"], "free_min": s["free_min"],
                         "minutes": r["tile_min"], "delay_min": r["delay_min"], "covered": r["covered"],
                         "slow_km": r["slow_km"], "closed_km": r["closed_km"], "cdot_km": cdot_km, "cdot_min": cdot_min})
            tot["km"] += s["km"]
            tot["cov_km"] += s["km"] * r["covered"]
            tot["slow_km"] += r["slow_km"]
            tot["closed_km"] += r["closed_km"]
            tot["free_min"] += s["free_min"]
            tot["minutes"] += r["tile_min"]
        cov = tot["cov_km"] / (tot["km"] or 1)
        rows.append([NOW_ISO, dk, "total", round(tot["km"], 2), round(cov, 3), "", round(tot["slow_km"], 2),
                     round(tot["closed_km"], 2), round(tot["free_min"], 2), round(tot["minutes"], 2),
                     round(tot["minutes"] - tot["free_min"], 2), "", ""])
        now["dirs"][dk] = {"minutes": round(tot["minutes"], 1), "free_min": round(tot["free_min"], 1),
                           "delay_min": round(tot["minutes"] - tot["free_min"], 1), "covered": round(cov, 3),
                           "slow_km": round(tot["slow_km"], 2), "closed_km": round(tot["closed_km"], 2),
                           "complete": complete, "sections": secs}
    append_rows("commute", ["snapshot_time", "dir", "section", "km", "covered", "factor", "slow_km", "closed_km",
                            "free_min", "tile_min", "delay_min", "cdot_km", "cdot_min"], rows)
    with open(os.path.join(DATA, "commute_now.json"), "w") as f:
        json.dump(now, f, indent=1)
        f.write("\n")
    return ", ".join(f"{dk} {v['minutes']} min (+{v['delay_min']})" for dk, v in now["dirs"].items())


# ---------------------------------------------------------------------------
# Floyd Hill detour (Dec 3, 2026, Ian): while COtrip has I-70 closed for roadwork at Floyd Hill, ask TomTom for the
# live way around it, from a point on I-70 before the closure to one after it. The extra is that drive against the
# mainline between the same two points at DETOUR_MPH (an estimate: the mainline can't be driven while it's closed).
# A route that still runs along the closed line, or runs far off the mainline's length, is not used. One request per
# closed direction per run, from its own monthly cap (routing's 19,000 plus this stays under TomTom's 20,000).
TOMTOM_HOURS["detour"] = (0, 24)
TOMTOM_CAPS["detour"] = 800
DETOUR_MPH = 65
DETOUR_MP = (243.5, 247.5)
# Ends and the mainline between them (lat, lon), from CDOT's I-70 segment ends.
DETOUR_LINES = {
    "E": [(39.7447, -105.4570), (39.7435, -105.4434), (39.7456, -105.4390), (39.7430, -105.4332), (39.7380, -105.4314),
          (39.7298, -105.4256), (39.7230, -105.4155), (39.7190, -105.4017), (39.7156, -105.3882), (39.7041, -105.3426),
          (39.7051, -105.3251)],
    "W": [(39.7064, -105.3236), (39.7030, -105.3385), (39.7158, -105.3883), (39.7171, -105.3984), (39.7219, -105.4118),
          (39.7298, -105.4256), (39.7380, -105.4314), (39.7456, -105.4390), (39.7444, -105.4422), (39.7468, -105.4629),
          (39.7409, -105.4970)],
}


# Requests to try, in order, until one gives a usable way around: (name, start, end, heading). Dec 4, 2 AM: TomTom
# treats the eastbound exit 244 ramp as closed along with I-70 (end to end it finds no route, or loops 48 km north
# by Black Hawk), so "us40" times the signed detour from a point on the road beside I-70 just past the ramp, taken
# from that loop. The stretch to reach it is estimated: I-70 at DETOUR_MPH, then the ramp at DETOUR_RAMP_MPH.
DETOUR_RAMP_MPH = 30
# Dec 4, 2:15 AM: starting at the top with a heading, TomTom first ran 3 km east up a dead end and back, so the
# start sits further down the same route. DETOUR_RAMP is the way from exit 244 to it, along that route.
DETOUR_US40 = (39.73491, -105.42806)
DETOUR_RAMP = [(39.74198, -105.43183), (39.73998, -105.43014), DETOUR_US40]


def detour_tries(d):
    line = DETOUR_LINES[d]
    ends = ("ends", line[0], line[-1], None)
    return [("us40", DETOUR_US40, line[-1], 150), ("us40 any heading", DETOUR_US40, line[-1], None), ends] if d == "E" else [ends]


def detour_get(url, key):
    """One routing request that keeps TomTom's reason when it refuses. Returns (json or None, reason or None)."""
    import urllib.request, urllib.error
    time.sleep(0.35)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return None, f"HTTP {e.code}: {body[:300]}".replace(key, "KEY")
    except Exception as e:
        return None, str(e)[:300].replace(key, "KEY")


def detour_closures(events, d):
    """Roadwork closures of I-70 in one direction that sit inside the Floyd Hill window and have begun."""
    want = "eastbound" if d == "E" else "westbound"
    work = {(e.get("mp_start"), e.get("began")) for e in events if e.get("class") == "roadWork"}
    out = []
    for e in events:
        if e.get("class") != "roadClosures" or norm_route(e.get("route", "")) != "I70":
            continue
        t = str(e.get("title", "")).lower()
        a, b = e.get("mp_start"), e.get("mp_end")
        if not isinstance(a, (int, float)):
            continue
        b = b if isinstance(b, (int, float)) else a
        if (want not in t and "both directions" not in t) or min(a, b) < DETOUR_MP[0] or max(a, b) > DETOUR_MP[1]:
            continue
        if e.get("began") and datetime.fromisoformat(e["began"]) > NOW:
            continue
        planned = re.search(r"construction|road ?work|bridge|maintenance", str(e.get("why", "")), re.I) or \
            (not e.get("why") and (a, e.get("began")) in {(m, t0) for m, t0 in work})
        if planned:
            out.append(e)
    return out


def log_detour(state):
    key = os.environ.get("TOMTOM_API_KEY", "").strip()
    events = list((state.get("events") or {}).values())
    need = [d for d in ("E", "W") if detour_closures(events, d)]
    path = os.path.join(DATA, "detour_now.json")
    if not need:
        state.pop("detour", None)
        return "no Floyd Hill roadwork closure"
    if not key:
        return "no TomTom key yet"
    if not tomtom_budget(state, "detour", len(need), gap_min=8):
        return "not due"
    out = state.setdefault("detour", {})
    msgs, rejected = [], {}
    for d in need:
        line = DETOUR_LINES[d]
        main_km = sum(_km(p, q) for p, q in zip(line, line[1:]))
        tries = detour_tries(d)
        good = out.get(d, {}).get("via")
        tries.sort(key=lambda t: t[0] != good)     # whichever worked last run goes first
        found = None
        for n, (name, a, b, heading) in enumerate(tries):
            if n and not tomtom_budget(state, "detour", 1, gap_min=0):
                break
            url = (TOMTOM_ROUTE.format(f"{a[0]},{a[1]}:{b[0]},{b[1]}")
                   + f"?key={key}&traffic=true&computeTravelTimeFor=all&routeType=fastest&travelMode=car"
                   + (f"&vehicleHeading={heading}" if heading is not None else ""))
            j, why = detour_get(url, key)
            if not j or not j.get("routes"):
                msgs.append(f"{d} {name}: {why or 'no routes in the answer'}")
                continue
            r = j["routes"][0]
            s = r.get("summary") or {}
            pts = [p for leg in r.get("legs") or [] for p in leg.get("points") or []]
            km = s.get("lengthInMeters", 0) / 1000
            lead_km, lead_min = 0, 0
            if name.startswith("us40"):
                way = [line[1]] + DETOUR_RAMP
                i70, ramp = _km(line[0], line[1]), sum(_km(p, q) for p, q in zip(way, way[1:]))
                lead_km = i70 + ramp
                lead_min = (i70 / DETOUR_MPH + ramp / DETOUR_RAMP_MPH) / 1.609344 * 60
            km += lead_km
            mids = line[3:8]
            off = sorted(line_dist_m(m[0], m[1], pts) for m in mids)[len(mids) // 2] if pts else None
            shape = [[round(p["latitude"], 5), round(p["longitude"], 5)] for p in pts[::max(1, len(pts) // 60)]]
            if off is None or off < 40 or km > main_km + 5:
                msgs.append(f"{d} {name}: not a usable detour ({km:.1f} km against {main_km:.1f} on I-70, {off} m from the closed road)")
                rejected[f"{d} {name}"] = shape
                continue
            minutes = s.get("travelTimeInSeconds", 0) / 60 + lead_min
            main_min = main_km / (DETOUR_MPH * 1.609344) * 60
            found = {"at": NOW_ISO, "minutes": round(minutes, 1), "main_min": round(main_min, 1),
                     "extra_min": round(max(0, minutes - main_min), 1), "km": round(km, 1), "main_km": round(main_km, 1),
                     "off_m": off, "via": name, "line": shape}
            msgs.append(f"{d} {name}: {minutes:.1f} min, +{found['extra_min']}")
            break
        if found:
            out[d] = found
        else:
            out.pop(d, None)
    # "check" is for reading why a run gave no detour; the page gets only the usable ones (state["detour"]).
    with open(path, "w") as f:
        # "check" is for reading why a run gave no detour; the page gets only the usable ones (state["detour"]).
        json.dump(dict(out, check={"at": NOW_ISO, "result": msgs, "rejected": rejected}), f, indent=1)
        f.write("\n")
    return ", ".join(msgs)


def _km(p, q):
    import math
    return math.hypot((q[0] - p[0]) * 110.54, (q[1] - p[1]) * 111.32 * math.cos(math.radians(p[0])))


# ---------------------------------------------------------------------------
# Traffic model: the typical I-70 delay, C-470 to Copper, by weekday and half hour, in each
# direction. Built from the logged speeds with the same math as the dashboard. It also tracks
# how much data it has (weekends logged per window), which kinds of weekends it has seen,
# and how far off its predictions were. Predictions are saved on Friday and graded on Monday.

CORRIDOR_WEST_LON, CORRIDOR_EAST_LON = -106.145, -104.99   # Copper to I-25 downtown (C-470 before Nov 21)
# Day types. Only "typical" days build the normal profile. Holidays, school-break weeks and
# disrupted days (a closure or a flagged storm during ski hours) are kept and labeled, and
# each type gets its own measure of how far it runs above typical once there is data.
# Holidays that move each year are worked out by rule; data/calendar.json holds pass
# blackouts, school breaks and hand-flagged days, and is updated each season.


def nth_weekday(y, m, wd, n):
    """The nth weekday (Mon=0) of a month; n=-1 for the last."""
    from datetime import date
    if n > 0:
        d = date(y, m, 1)
        return d + timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def easter(y):
    from datetime import date
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return date(y, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def holiday_periods(y):
    """Holiday periods for the ski season starting in the fall of year y: (first day, last day, name)."""
    from datetime import date
    tg = nth_weekday(y, 11, 3, 4)
    xmas0 = date(y, 12, 21) - timedelta(days=(date(y, 12, 21).weekday() - 5) % 7)    # Saturday on or before Dec 21
    xmas1 = date(y + 1, 1, 1) + timedelta(days=(6 - date(y + 1, 1, 1).weekday()) % 7)  # Sunday on or after Jan 1
    mlk, pres, eas, mem = nth_weekday(y + 1, 1, 0, 3), nth_weekday(y + 1, 2, 0, 3), easter(y + 1), nth_weekday(y + 1, 5, 0, -1)
    return [(tg - timedelta(days=5), tg - timedelta(days=4), "Weekend before Thanksgiving"),
            (tg - timedelta(days=1), tg + timedelta(days=3), "Thanksgiving"),
            (xmas0, xmas1, "Christmas and New Year"),
            (mlk - timedelta(days=2), mlk, "MLK weekend"), (pres - timedelta(days=2), pres, "Presidents Day weekend"),
            (eas - timedelta(days=2), eas, "Easter weekend"), (mem - timedelta(days=2), mem, "Memorial Day weekend")]


def holiday_of(d):
    for a, b, name in holiday_periods(d.year if d.month >= 7 else d.year - 1):
        if a <= d <= b:
            return name
    return None


_CAL = None


def calendar():
    global _CAL
    if _CAL is None:
        try:
            with open(os.path.join(DATA, "calendar.json")) as f:
                _CAL = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            _CAL = {}
    return _CAL


def in_ranges(iso, ranges, weekends=False):
    """Is the date in any [first, last] range? With weekends, a range also covers the weekend right next to it:
    the one before when it starts on a Monday, the one after when it ends on a Friday. (Until Nov 29, 2026 it added
    two days on each side whatever the weekday, so Jeffco's break ending Tuesday Jan 5 also swallowed Jan 6 and 7.)"""
    for a, b in ranges:
        if weekends:
            a0, b0 = datetime.fromisoformat(a), datetime.fromisoformat(b)
            a = (a0 - timedelta(days=2 if a0.weekday() == 0 else 0)).date().isoformat()
            b = (b0 + timedelta(days=2 if b0.weekday() == 4 else 0)).date().isoformat()
        if a <= iso <= b:
            return True
    return False


# A full closure in the ski direction counts as a disruption: heading up (westbound) 5 to 11 AM,
# or heading home (eastbound) noon to 7 PM. Roads: I-70 from Silverthorne to C-470, US 6 in the canyon.
# Weekday-morning eastbound work closures at Floyd Hill don't count: that's the commute direction.
DISRUPT_ROADS = (("I-70", 205, 262), ("US 6", 257, 272))
DISRUPT_MIN = 45     # minutes of closure inside the window


def disruptions():
    """Dates with a long full closure during ski hours, from the logged CDOT events: date -> description."""
    import glob
    spans = {}
    for path in sorted(glob.glob(os.path.join(DATA, "events", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("class") != "roadClosures" or r.get("type") != "critical":
                    continue
                try:
                    mp = float(r["mp_start"])
                except (TypeError, ValueError):
                    continue
                if not any(r["route"] == rd and lo <= mp <= hi for rd, lo, hi in DISRUPT_ROADS):
                    continue
                s = spans.setdefault(r["id"], {"route": r["route"], "title": r["title"], "start": None, "end": None})
                t = datetime.fromisoformat(r["observed_at"])
                if r["change"] == "start":
                    began = datetime.fromisoformat(r["began"]) if r.get("began") else t
                    s["start"] = max(began, t - timedelta(minutes=20))   # not before it was first seen, give or take a run
                elif r["change"] == "end":
                    s["end"] = t
    out = {}
    for s in spans.values():
        if not s["start"]:
            continue
        a, b = s["start"].astimezone(DENVER), (s["end"] or NOW).astimezone(DENVER)
        title = s["title"].lower()
        hours = [h for word, h in (("westbound", (5, 11)), ("eastbound", (12, 19))) if word in title or "both" in title]
        day = a.date()
        while day <= b.date():
            for h0, h1 in hours:
                lo = datetime(day.year, day.month, day.day, h0, tzinfo=DENVER)
                hi = datetime(day.year, day.month, day.day, h1, tzinfo=DENVER)
                if (min(b, hi) - max(a, lo)).total_seconds() / 60 >= DISRUPT_MIN:
                    out.setdefault(day.isoformat(), set()).add(s["title"].split(":")[0])
            day += timedelta(days=1)
    return {k: "Closed in the ski direction: " + ", ".join(sorted(v)) for k, v in out.items()}


def day_info(d, dis):
    """Type and labels for one date. Types: disrupted, holiday, break or typical."""
    iso, cal = d.isoformat(), calendar()
    tags = []
    hol = holiday_of(d)
    if hol:
        tags.append(hol)
    for b in cal.get("pass_blackouts", []):
        if in_ranges(iso, b["dates"]):
            tags.append(f"{b['pass']} blackout")
    areas = {}
    for s in cal.get("school_breaks", []):
        if in_ranges(iso, s["dates"], weekends=True):
            areas.setdefault(s["area"], []).append(s["who"])
    if areas:
        tags.append("School break: " + "; ".join(f"{a} ({', '.join(w)})" for a, w in areas.items()))
    note = (cal.get("flags") or {}).get(iso) or dis.get(iso)
    kind = "disrupted" if note else "holiday" if hol else "break" if areas else "typical"
    out = {"type": kind, "tags": tags}
    if note:
        out["note"] = note
        out["base"] = "holiday" if hol else "break" if areas else "typical"   # what the day is under the disruption
    return out
# The windows that matter for ski days: (weekday 0=Mon, start hour, end hour, direction).
KEY_WINDOWS = {"fri_pm_W": (4, 14, 20, "W"), "sat_am_W": (5, 5, 10, "W"), "sun_am_W": (6, 5, 10, "W"),
               "sat_pm_E": (5, 13, 19, "E"), "sun_pm_E": (6, 13, 19, "E")}
WINDOW_TARGET = 6      # weekends per window for "Solid"
# The well-known I-70 pattern, minutes of delay by hour, blended with logged days (see typical_at). Timing follows
# GoI70's typical winter pattern (Nov 28, 2026): Friday up moderate 2 to 7 PM; Friday home slowing 2 to 4 PM (day-trippers);
# Saturday up highest 8 to 10 AM, normal soon after noon; Saturday home worst 2 to 5 PM; Sunday up possible 7 to 10:30 AM;
# Sunday home builds from 11:30 AM, peaks 3 to 6 PM, drops off soon after 8 PM.
GENERIC = {"W": {4: {14: 5, 15: 10, 16: 15, 17: 15, 18: 10, 19: 5},
                 5: {5: 2, 6: 6, 7: 14, 8: 20, 9: 20, 10: 12, 11: 5, 12: 2},
                 6: {6: 3, 7: 9, 8: 12, 9: 12, 10: 6, 11: 2}},
           "E": {4: {13: 2, 14: 5, 15: 6, 16: 4, 17: 2},
                 5: {12: 3, 13: 8, 14: 15, 15: 20, 16: 20, 17: 15, 18: 8, 19: 3, 20: 1},
                 6: {11: 2, 12: 6, 13: 15, 14: 28, 15: 38, 16: 40, 17: 38, 18: 28, 19: 14, 20: 5, 21: 1}}}
# Logged days are blended with GENERIC, which counts as this many days, so a slot with one quiet evening can't stand in
# for "a typical Saturday" (the page uses the same rule).
PRIOR_DAYS = 2


def typical_at(slots, gen, dow, h, d):
    """Typical delay for a weekday, hour and direction: logged slots blended with the generic pattern when there is one.
    Returns (minutes, source) with source "profile", "blend" or "estimate"."""
    got = [slots[k] for k in (f"{dow}-{h:02d}00-{d}", f"{dow}-{h:02d}30-{d}") if k in slots]
    g_day = (gen.get(d) or {}).get(str(dow)) or (gen.get(d) or {}).get(dow)
    g = None if g_day is None else g_day.get(str(h), g_day.get(h, 0))
    if not got:
        return (g or 0), "estimate"
    m = sum(x["median"] for x in got) / len(got)
    n = sum(x.get("n", 1) for x in got) / len(got)
    if g is None:
        return m, "profile"
    return (n * m + PRIOR_DAYS * g) / (n + PRIOR_DAYS), "blend"


def pattern_dow(model, day, d):
    """The weekday whose pattern a day follows. GoI70: when a holiday falls on a Monday, Monday afternoon eastbound runs
    like a typical Sunday, with more volume (the holiday boost adds that). That is the Monday a holiday period ends on."""
    iso = day.isoformat()
    if d == "E" and day.weekday() == 0 and any(h[1] == iso for h in model.get("holidays") or []):
        return 6
    return day.weekday()


def base_type(info):
    """A disrupted day that is also a holiday or school break keeps that type for scaling."""
    if info.get("type") != "disrupted":
        return info.get("type", "typical")
    if info.get("base"):
        return info["base"]
    tags = info.get("tags") or []
    if any(not (t.endswith("blackout") or t.startswith("School break")) for t in tags):
        return "holiday"
    return "break" if any(t.startswith("School break") for t in tags) else "typical"
POWDER_STATIONS = ("copper", "abasin", "winterpark", "loveland", "keystone", "vail")


def miles(lon0, lat0, lon1, lat1):
    import math
    r = math.pi / 180
    a = math.sin((lat1 - lat0) * r / 2) ** 2 + math.cos(lat0 * r) * math.cos(lat1 * r) * math.sin((lon1 - lon0) * r / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(a)) * 1.12


# I-70 legs (Nov 29, Ian: Winter Park and A-Basin get their own drive, not Copper's). Each CDOT speed segment goes to a leg
# by its midpoint: downtown to Empire (US 40 junction, exit 232), Empire to exit 216 (Loveland Pass), exit 216 through the
# tunnel to Silverthorne (exit 205), Silverthorne to Copper. Copper drives all four, A-Basin the first two (or three
# through the tunnel), Winter Park only the first.
# "east" is I-70 from I-25 to US 6 (exit 260), which none of the mountains' ways drive since Dec 5 (Ian's way out of town is
# I-25 to 6th Ave to I-70 at exit 260; see HEAD_SIDE). It stays in corridor_delays, the whole-corridor I-70 profile.
US6_I70_LON, EMPIRE_LON, X216_LON, SILVERTHORNE_LON = -105.19, -105.6831, -105.8946, -106.0704
LEGS = ("east", "metro", "empire_216", "tunnel", "summit")
LEG_FREE = {}       # direction -> leg -> empty-road minutes (filled by corridor_legs)
SIDE_FREE = {}      # (route, stretch, direction) -> median empty-road minutes (filled by side_readings)


def _leg(mid):
    return "east" if mid > US6_I70_LON else "metro" if mid > EMPIRE_LON else "empire_216" if mid > X216_LON else "tunnel" if mid > SILVERTHORNE_LON else "summit"


def corridor_legs():
    """Yield (local time, {"W": {leg: delay minutes} or None, "E": ...}) for every logged speed snapshot."""
    import glob
    segs = []
    with open(os.path.join(DATA, "speed", "segments.csv")) as f:
        for r in csv.DictReader(f):
            lon0, lon1 = float(r["start_lon"]), float(r["end_lon"])
            mid = (lon0 + lon1) / 2
            if r["route"].startswith("I70") and CORRIDOR_WEST_LON <= mid <= CORRIDOR_EAST_LON:
                segs.append((r["segment_id"], "W" if r["route"].endswith("W") else "E",
                             miles(lon0, float(r["start_lat"]), lon1, float(r["end_lat"])), _leg(mid)))
    rows = []
    for path in sorted(glob.glob(os.path.join(DATA, "speed", "20*.csv"))):
        with open(path) as f:
            rows.extend(csv.DictReader(f))
    refs = {}
    for sid, _, _, _ in segs:
        v = sorted(float(r[sid]) for r in rows if r.get(sid))
        ref = v[int(len(v) * 0.85)] if len(v) >= 48 else 58
        refs[sid] = max(45, min(65, ref))
    lf = {d: dict.fromkeys(LEGS, 0.0) for d in "WE"}
    for sid, sd, ln, lg in segs:
        lf[sd][lg] += ln / refs[sid] * 60
    LEG_FREE.clear()
    LEG_FREE.update(lf)
    for r in rows:
        out = {}
        for d in "WE":
            legs, n = dict.fromkeys(LEGS, 0.0), 0
            for sid, sd, ln, lg in segs:
                if sd != d or not r.get(sid):
                    continue
                n += 1
                legs[lg] += max(0, ln / max(float(r[sid]), 3) - ln / refs[sid]) * 60
            out[d] = legs if n else None
        yield datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER), out


def corridor_delays():
    """Yield (local time, westbound delay, eastbound delay) for every logged speed snapshot: I-70 Copper to downtown."""
    for t, out in corridor_legs():
        yield t, *(None if out[d] is None else sum(out[d].values()) for d in "WE")


# Each mountain's way from Coors Field: the I-70 legs it drives, its side road (TomTom route and stretch), and the
# stretches COtrip can close on it (road, milepost from, milepost to). US 6 mileposts from CDOT's own road-condition
# segments: Silverthorne 208.7, A-Basin 219.9, the I-70 junction at exit 216 229.9 (CDOT's usual pass closure is listed
# "MP 220 to 228.7"). A-Basin goes over Loveland Pass, or through the tunnel and Keystone while the pass is closed.
# side: (route, stretch, flip) where flip reads the stretch in the other direction (the pass route runs I-70 to Keystone,
# so going up to A-Basin from Keystone is its eastbound reading). The Keystone way also carries its extra empty-road time
# over the pass way (the tunnel leg plus Dillon plus Keystone to A-Basin, less exit 216 to A-Basin, about 25 minutes), so
# its delay is against A-Basin's usual drive.
# Every way starts the way Ian drives out of town (Nov 2026; wired in Dec 5): I-25 from Coors Field south to 6th Ave, 6th Ave
# (US 6) west to I-70 at exit 260, timed by TomTom's 6th Ave route. US 6 mileposts there from CDOT's road-condition segments
# (Golden 271.5 to I-25 284.5; the I-70 junction is about 275).
HEAD_SIDE = [("sixth", "coors>i25", False), ("sixth", "i25>us6", False)]
HEAD_ROADS = [("US 6", 275, 285)]
MT_WAYS = {
    "copper": {"legs": LEGS[1:], "side": HEAD_SIDE, "roads": [("I-70", 195, 260)] + HEAD_ROADS},
    "winterpark": {"legs": ("metro",), "side": HEAD_SIDE + [("berthoud", "empire>winterpark", False)], "roads": [("I-70", 232, 260), ("US 40", 231, 262)] + HEAD_ROADS},
    "abasin": {"legs": ("metro", "empire_216"), "side": HEAD_SIDE + [("pass", "x216>abasin", False)], "roads": [("I-70", 216, 260), ("US 6", 220, 230)] + HEAD_ROADS},
    "abasin_tunnel": {"legs": ("metro", "empire_216", "tunnel"), "side": HEAD_SIDE + [("dillon", "silverthorne>keystone", False), ("pass", "abasin>keystone", True)],
                      "roads": [("I-70", 205, 260), ("US 6", 208.7, 219.9)] + HEAD_ROADS},
}
KEYSTONE_EXTRA_GUESS = 25.0


def keystone_extra(d):
    """Extra empty-road minutes for A-Basin through the tunnel and Keystone instead of over the pass, one direction."""
    o = "E" if d == "W" else "W"
    parts = [LEG_FREE.get(d, {}).get("tunnel"), SIDE_FREE.get(("dillon", "silverthorne>keystone", d)),
             SIDE_FREE.get(("pass", "abasin>keystone", o)), SIDE_FREE.get(("pass", "x216>abasin", d))]
    if any(x is None for x in parts):
        return KEYSTONE_EXTRA_GUESS
    return max(0.0, parts[0] + parts[1] + parts[2] - parts[3])
MT_KEYS = ("copper", "winterpark", "abasin")
SIDE_MATCH_MIN = 20     # a side-road reading counts for an I-70 snapshot within this many minutes


def side_readings():
    """(route, stretch, direction) -> sorted [(time, delay minutes)] from TomTom: the stretch's own reading where it is
    logged (Nov 25 on), else the whole route's delay times the stretch's share of the route's empty-road time. Detours
    and long-way readings are left out, as in route_delays."""
    import glob
    from collections import defaultdict
    whole = defaultdict(list)
    for t, rk, d, v in route_delays():
        whole[(rk, d)].append((t, v))
    seg = defaultdict(list)
    free = defaultdict(lambda: defaultdict(float))       # (route, dir, time) -> stretch -> free minutes
    bad = set()
    for path in sorted(glob.glob(os.path.join(DATA, "routes", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("detour") == "True":
                    bad.add((r["snapshot_time"], r["route"], r["dir"]))
    for path in sorted(glob.glob(os.path.join(DATA, "route_segments", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if (r["snapshot_time"], r["route"], r["dir"]) in bad or r.get("delay_min") in (None, "") or not r.get("free_min"):
                    continue
                t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                seg[(r["route"], r["segment"], r["dir"])].append((t, max(0.0, float(r["delay_min"]))))
                free[(r["route"], r["dir"], r["snapshot_time"])][r["segment"]] += float(r["free_min"])
    share = defaultdict(list)
    for (rk, d, _), parts in free.items():
        tot = sum(parts.values())
        for sk, v in parts.items():
            if tot:
                share[(rk, sk)].append(v / tot)
    fr = defaultdict(list)
    for (rk, d, _), parts in free.items():
        for sk, v in parts.items():
            fr[(rk, sk, d)].append(v)
    for key, v in fr.items():
        v.sort()
        SIDE_FREE[key] = v[len(v) // 2]
    out = {}
    wanted = {(rk, sk) for w in MT_WAYS.values() for rk, sk, _ in w["side"]}
    for rk, sk in wanted:
        sh = sorted(share.get((rk, sk)) or [1.0])
        f = sh[len(sh) // 2]
        for d in "WE":
            own = sorted(seg.get((rk, sk, d), []))
            first = own[0][0] if own else None
            older = [(t, v * f) for t, v in whole.get((rk, d), []) if first is None or t < first - timedelta(minutes=SIDE_MATCH_MIN)]
            out[(rk, sk, d)] = sorted(older + own)
    return out


def _nearest(series, t, within=SIDE_MATCH_MIN):
    import bisect
    if not series:
        return None
    i = bisect.bisect_left(series, (t,))
    best = None
    for j in (i - 1, i):
        if 0 <= j < len(series):
            dt = abs((series[j][0] - t).total_seconds()) / 60
            if dt <= within and (best is None or dt < best[0]):
                best = (dt, series[j][1])
    return None if best is None else best[1]


def closure_spans(roads=("I-70", "US 6", "US 40")):
    """Full closures (COtrip critical road closures) on I-70, US 6 and US 40 (or the roads asked for): [(road, mp lo, mp hi, dirs, start, end)].
    dirs is a set of "W" and "E" (westbound is the way up on all three). An open-ended closure runs to now."""
    import glob
    spans = {}
    for path in sorted(glob.glob(os.path.join(DATA, "events", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("class") != "roadClosures" or r.get("type") != "critical" or r.get("route") not in roads:
                    continue
                if re.search(r"seasonal|ramp", r.get("title", ""), re.I):
                    continue
                try:
                    a = float(r["mp_start"])
                except (TypeError, ValueError):
                    continue
                try:
                    b = float(r["mp_end"])
                except (TypeError, ValueError):
                    b = a
                title = r.get("title", "").lower()
                dirs = ({"W", "E"} if "both" in title or r.get("direction") in ("BOTH_DIRECTIONS", "NOT_DIRECTIONAL")
                        else {"W"} if "westbound" in title or r.get("direction") == "NEGATIVE_DIRECTION" else {"E"})
                s = spans.setdefault(r["id"], {"road": r["route"], "lo": min(a, b), "hi": max(a, b), "dirs": dirs, "start": None, "end": None})
                t = datetime.fromisoformat(r["observed_at"])
                if r["change"] == "start":
                    began = datetime.fromisoformat(r["began"]) if r.get("began") else t
                    s["start"] = max(began, t - timedelta(minutes=20))
                elif r["change"] == "end":
                    s["end"] = t
    return [(s["road"], s["lo"], s["hi"], s["dirs"], s["start"].astimezone(DENVER), (s["end"] or NOW).astimezone(DENVER))
            for s in spans.values() if s["start"]]


def _blocking(spans, way, d, t):
    """The COtrip closures blocking a way at a time (empty when it's open)."""
    return [sp for sp in spans for rd, w0, w1 in MT_WAYS[way]["roads"]
            if sp[0] == rd and d in sp[3] and sp[4] <= t < sp[5] and max(sp[1], w0) <= min(sp[2], w1)]


# TomTom flow points on the side roads, with the road and its approximate milepost (US 6: A-Basin 219.9, I-70 junction
# 229.9; US 40: Winter Park about 232, Berthoud summit about 243, Empire about 260). A COtrip closure is checked against
# them (Nov 29, Ian): live TomTom readings (confidence over 0.6, no closure flag) inside a closed stretch mean traffic was
# seen moving through it. I-70 closures have no TomTom points and are not cross-checked.
FLOW_MP = {("pass", 0): ("US 6", 226), ("pass", 1): ("US 6", 221), ("pass", 2): ("US 6", 215),
           ("berthoud", 0): ("US 40", 256), ("berthoud", 1): ("US 40", 251), ("berthoud", 2): ("US 40", 240), ("berthoud", 3): ("US 40", 232)}
FLOW_MP_SLACK = 1.5


def flow_readings():
    """Sorted [(time, [(road, milepost, live)])] from the logged TomTom flow points in FLOW_MP."""
    import glob
    snaps = {}
    for path in sorted(glob.glob(os.path.join(DATA, "route_points", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                try:
                    key, conf = (r["route"], int(r["point"])), float(r["confidence"])
                except (KeyError, TypeError, ValueError):
                    continue
                if key not in FLOW_MP:
                    continue
                t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                snaps.setdefault(t, []).append((*FLOW_MP[key], conf > LIVE_CONFIDENCE and r.get("closed") != "True"))
    return sorted(snaps.items())


def _seen_through(flow, span, t):
    """Did TomTom see live traffic inside a closed stretch at about this time (within 20 minutes)?"""
    import bisect
    road, lo, hi = span[0], span[1], span[2]
    if road == "I-70" or not flow:
        return False
    i = bisect.bisect_left(flow, (t,))
    near = [flow[j] for j in (i - 1, i) if 0 <= j < len(flow) and abs((flow[j][0] - t).total_seconds()) <= SIDE_MATCH_MIN * 60]
    if not near:
        return False
    pts = min(near, key=lambda x: abs((x[0] - t).total_seconds()))[1]
    return any(rd == road and lo - FLOW_MP_SLACK <= mp <= hi + FLOW_MP_SLACK and live for rd, mp, live in pts)


def mountain_delays():
    """Yield (local time, mountain, direction, delay minutes, closed, seen) for every logged I-70 snapshot: the I-70 legs
    the mountain's way drives plus its side road (no side reading within 20 minutes counts as an empty road; TomTom times
    the side roads 5 AM to 10 PM). closed: COtrip had that way closed (for A-Basin, both the pass and the tunnel way).
    seen: closed, but TomTom saw live traffic moving through every closure on a way (that way's time is used)."""
    side, spans, flow = side_readings(), closure_spans(), flow_readings()

    def one(way, legs, d, t):
        W = MT_WAYS[way]
        v = sum(legs[x] for x in W["legs"])
        for rk, sk, flip in W["side"]:
            v += _nearest(side.get((rk, sk, ("E" if d == "W" else "W") if flip else d)), t) or 0.0
        if way == "abasin_tunnel":
            v += keystone_extra(d)
        block = _blocking(spans, way, d, t)
        return v, bool(block), bool(block) and all(_seen_through(flow, sp, t) for sp in block)
    for t, out in corridor_legs():
        for d in "WE":
            legs = out[d]
            if legs is None:
                continue
            for k in MT_KEYS:
                v, shut, seen = one(k, legs, d, t)
                if k == "abasin" and shut:
                    v2, shut2, seen2 = one("abasin_tunnel", legs, d, t)
                    if not shut2:
                        v, shut, seen = v2, False, False     # through the tunnel and Keystone
                    elif seen2 and not seen:     # both shut: only a way seen moving replaces the pass way's own time (Dec 4)
                        v, seen = v2, seen2
                yield t, k, d, v, shut, seen


# ---- The way around a closed road (Dec 4, 2026, Ian) ------------------------------------------------------------------
# While COtrip has a mountain's way shut, what the drive was by roads already timed, the same swaps the page offers: Clear
# Creek Canyon (or 6th Ave and the canyon) for I-70 east of Floyd Hill, Loveland Pass and Keystone for Copper when the
# tunnel stretch is shut, Coal Creek Canyon or Black Hawk for Eldora. Built only from logged readings (no new requests).
# It sits beside the logged drive ("a"); it never replaces it and the traffic model still leaves closed readings out.
WAY_PREFIX = (("Clear Creek Canyon", (("canyon", "coors>i25i70"), ("canyon", "i25i70>x261"), ("canyon", "x261>golden"), ("canyon", "golden>floyd"))),
              ("6th Ave and Clear Creek Canyon", (("sixth", "coors>i25"), ("sixth", "i25>us6"), ("sixth", "us6>golden"), ("canyon", "golden>floyd"))))
# 6th Ave shut (Dec 5): I-25 to I-70 and I-70 to exit 260 instead (the last piece is CDOT's golden_us6 band).
WAY_I25 = (("I-25 and I-70", (("canyon", "coors>i25i70"), ("canyon", "i25i70>x261"))),)
WAY_TUNNEL = (("Loveland Pass and Keystone", (("pass", "x216>abasin"), ("pass", "abasin>keystone"), ("dillon", "silverthorne>keystone", True))),)
PREFIX_BANDS = ("us6_floyd",)     # with the 6th Ave stretches (HEAD_SIDE) in front of it
WAY_LEG_ROADS = {("canyon", "i25i70>x261"): ("I-70", 265.5, 274), ("canyon", "golden>floyd"): ("US 6", 257.1, 271.5),
                 ("sixth", "i25>us6"): ("US 6", 275, 285), ("sixth", "us6>golden"): ("US 6", 271.5, 275),
                 ("pass", "x216>abasin"): ("US 6", 221, 229.9), ("pass", "abasin>keystone"): ("US 6", 216, 221),
                 ("dillon", "silverthorne>keystone"): ("US 6", 208.7, 216)}
ELDORA_AROUND = (("eldora_coal", "Coal Creek Canyon"), ("eldora_119", "Black Hawk (CO 119)"))


def _active(spans, road, lo, hi, d, t):
    return any(sp[0] == road and d in sp[3] and sp[4] <= t < sp[5] and max(sp[1], lo) <= min(sp[2], hi) for sp in spans)


def _stretch_readings():
    """(route, stretch, direction) -> sorted [(time, (delay, empty-road minutes))], detour readings left out."""
    import glob
    from collections import defaultdict
    bad = set()
    for path in sorted(glob.glob(os.path.join(DATA, "routes", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("detour") == "True":
                    bad.add((r["snapshot_time"], r["route"], r["dir"]))
    out = defaultdict(list)
    for path in sorted(glob.glob(os.path.join(DATA, "route_segments", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if (r["snapshot_time"], r["route"], r["dir"]) in bad or r.get("delay_min") in (None, "") or not r.get("free_min"):
                    continue
                t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                out[(r["route"], r["segment"], r["dir"])].append((t, (max(0.0, float(r["delay_min"])), float(r["free_min"]))))
    for v in out.values():
        v.sort()
    return out


def _band_readings(times):
    """{time: {direction: {band: (delay, normal minutes)}}} for the I-70 speed snapshots asked for."""
    import glob
    with open(os.path.join(DATA, "speed", "segments.csv")) as f:
        segs = []
        for r in csv.DictReader(f):
            if r["route"].startswith("I70"):
                lon0, lon1 = float(r["start_lon"]), float(r["end_lon"])
                segs.append((r["segment_id"], "W" if r["route"].endswith("W") else "E", (lon0 + lon1) / 2,
                             miles(lon0, float(r["start_lat"]), lon1, float(r["end_lat"]))))
    rows = []
    for path in sorted(glob.glob(os.path.join(DATA, "speed", "20*.csv"))):
        with open(path) as f:
            rows.extend(csv.DictReader(f))
    ref = {}
    for sid, _, _, _ in segs:
        v = sorted(float(r[sid]) for r in rows if r.get(sid))
        ref[sid] = max(45, min(65, v[int(len(v) * 0.85)] if len(v) >= 48 else 58))
    out = {}
    for r in rows:
        t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
        if t not in times:
            continue
        out[t] = {d: {} for d in "WE"}
        for key, w, e, _, _ in I70_BANDS:
            for d in "WE":
                got = [(sid, ln) for sid, sd, mid, ln in segs if sd == d and w <= mid <= e and r.get(sid)]
                if got:
                    out[t][d][key] = (sum(max(0, ln / max(float(r[sid]), 3) - ln / ref[sid]) * 60 for sid, ln in got),
                                      sum(ln / ref[sid] * 60 for sid, ln in got))
    return out


def _swap(ways, readings, spans, d, t):
    """The quickest open way among these at a time: (empty-road minutes, delay, name), or None."""
    best = None
    for name, legs in ways:
        free = delay = 0.0
        for leg in legs:
            rk, sk = leg[0], leg[1]
            ld = ("E" if d == "W" else "W") if len(leg) > 2 else d
            road = WAY_LEG_ROADS.get((rk, sk))
            x = _nearest(readings.get((rk, sk, ld)), t)
            if x is None or (road and _active(spans, *road, ld, t)):
                break
            delay += x[0]
            free += x[1]
        else:
            if best is None or free + delay < best[0] + best[1]:
                best = (free, delay, name)
    return best


def way_arounds(shut):
    """{(time, mountain, direction): (drive over the usual empty road by the way around, its name)} for the closed
    readings in shut, a list of (time, mountain, direction)."""
    if not shut:
        return {}
    spans, readings, side = closure_spans(), _stretch_readings(), side_readings()
    bands = _band_readings({t for t, _, _ in shut})
    legs_at = {t: out for t, out in corridor_legs() if t in bands}
    head_free = {}
    for d in "WE":
        parts = []
        for rk, sk, _ in HEAD_SIDE:
            v = sorted(x[1][1] for x in readings.get((rk, sk, d), []))
            parts.append(v[len(v) // 2] if v else None)
        head_free[d] = None if None in parts else sum(parts)

    def head_delay(d, t):
        return sum(_nearest(side.get((rk, sk, d)), t) or 0.0 for rk, sk, _ in HEAD_SIDE)

    def prefix(sp):
        return sp[0] == "I-70" and sp[1] > 244.5 and sp[2] < 276

    def sixth(sp):
        return any(sp[0] == rd and max(sp[1], lo) <= min(sp[2], hi) for rd, lo, hi in HEAD_ROADS)

    def tunnel(sp):
        return sp[0] == "I-70" and sp[1] > 205.2 and sp[2] < 215.9

    def usual(way, d, t):
        W, legs = MT_WAYS[way], legs_at[t][d]
        v = sum(legs[x] for x in W["legs"])
        for rk, sk, flip in W["side"]:
            v += _nearest(side.get((rk, sk, ("E" if d == "W" else "W") if flip else d)), t) or 0.0
        return v + (keystone_extra(d) if way == "abasin_tunnel" else 0.0)
    out = {}
    for t, k, d in shut:
        if t not in legs_at or not legs_at[t].get(d) or head_free[d] is None:
            continue
        b = bands[t][d]
        for way in (("abasin", "abasin_tunnel") if k == "abasin" else (k,)):
            block = _blocking(spans, way, d, t)
            east = [sp for sp in block if prefix(sp)]
            six = [sp for sp in block if sixth(sp) and sp not in east]
            tun = [sp for sp in block if k == "copper" and tunnel(sp)]
            if not (east or six or tun) or len(east) + len(six) + len(tun) < len(block):
                continue     # nothing here we have a way around, or something else shuts it too
            v, names, hd = usual(way, d, t), [], head_delay(d, t)
            # (closures, ways, I-70 bands replaced, bands added, also replaces 6th Ave). The canyon ways already leave 6th
            # Ave out, so with both shut only they apply.
            for on, ways, replaced, plus, head in ((east, WAY_PREFIX, PREFIX_BANDS, (), True),
                                                   ([] if east else six, WAY_I25, (), ("golden_us6",), True),
                                                   (tun, WAY_TUNNEL, ("x216_silverthorne",), (), False)):
                if not on:
                    continue
                s = _swap(ways, readings, spans, d, t)
                if s is None or any(x not in b for x in replaced + plus):
                    break
                v += (s[0] + sum(b[x][1] for x in plus) - (head_free[d] if head else 0.0) - sum(b[x][1] for x in replaced)
                      + s[1] + sum(b[x][0] for x in plus) - (hd if head else 0.0) - sum(b[x][0] for x in replaced))
                names.append(s[2])
            else:
                if way == "abasin_tunnel":
                    names.append("the tunnel and Keystone")
                out[(t, k, d)] = (v, ", then ".join(names))
                break
    return out


def eldora_closed():
    """Yield (local time, direction, Boulder Canyon delay, (way-around drive over Boulder Canyon's empty road, name) or
    None) for each logged Eldora reading while COtrip had CO 119 in Boulder Canyon (MP 25 to 42) shut."""
    import glob
    from collections import defaultdict
    spans = closure_spans(("CO 119", "US 6"))
    if not any(sp[0] == "CO 119" and max(sp[1], 25) <= min(sp[2], 42) for sp in spans):
        return
    got = defaultdict(list)
    for path in sorted(glob.glob(os.path.join(DATA, "routes", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if (r.get("route") or "").startswith("eldora") and r.get("detour") != "True" and r.get("travel_s") and r.get("no_traffic_s"):
                    t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                    free = float(r["no_traffic_s"]) / 60
                    got[(r["route"], r["dir"])].append((t, (max(0.0, float(r["travel_s"]) / 60 - free), free)))
    for v in got.values():
        v.sort()
    for (rk, d), series in list(got.items()):
        if rk != "eldora_boulder":
            continue
        for t, (delay, free) in series:
            if not _active(spans, "CO 119", 25, 42, d, t):
                continue
            best = None
            for alt, name in ELDORA_AROUND:
                x = _nearest(got.get((alt, d)), t)
                if x is None or (alt == "eldora_119" and _active(spans, "US 6", 257.1, 271.5, d, t)):
                    continue
                v = x[1] - free + x[0]
                if best is None or v < best[0]:
                    best = (v, name)
            yield t, d, delay, best


def snow_weekends():
    """Saturdays whose weekend had 4 inches or more of new snow at an I-70 station (Friday noon to Sunday noon)."""
    import glob
    depth = {}
    for path in glob.glob(os.path.join(DATA, "snotel", "20*.csv")):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r["resort"] in POWDER_STATIONS and r["depth_in"]:
                    t = datetime.strptime(r["obs_time_mst"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone(timedelta(hours=-7)))
                    depth.setdefault(r["resort"], []).append((t, float(r["depth_in"])))
    out = set()
    for pts in depth.values():
        pts.sort()
        for t, _ in pts:
            if t.weekday() != 4 or t.hour != 12:
                continue
            start = [dp for tt, dp in pts if tt == t][0]
            peak = max((dp for tt, dp in pts if t <= tt <= t + timedelta(hours=48)), default=start)
            if peak - start >= 4:
                out.add((t + timedelta(days=1)).date().isoformat())
    return out


def window_mean(slots, dow, h0, h1, d):
    """Average delay by hour for a weekday window, from the profile's half-hour slots."""
    out = {}
    for h in range(h0, h1):
        v = [slots.get(f"{dow}-{h:02d}{m}-{d}", {}).get("median") for m in ("00", "30")]
        v = [x for x in v if x is not None]
        if v:
            out[h] = round(sum(v) / len(v), 1)
    return out


# Route windows for the passes and alternates: (weekday, start hour, end hour, direction).
ROUTE_WINDOWS = {"sat_am": (5, 5, 10, "W"), "sun_am": (6, 5, 10, "W"), "sat_pm": (5, 13, 19, "E"), "sun_pm": (6, 13, 19, "E")}
# Rough guesses, minutes of delay by hour, used until a window has real data.
GENERIC_ROUTES = {"canyon": {5: {7: 2, 8: 3, 9: 2}, 6: {13: 3, 14: 6, 15: 8, 16: 8, 17: 5}},
                  "pass": {5: {8: 2, 9: 3, 10: 2}, 6: {13: 2, 14: 3, 15: 3}},
                  "berthoud": {5: {7: 3, 8: 5, 9: 5, 10: 3}, 6: {13: 4, 14: 6, 15: 7, 16: 6, 17: 3}},
                  "dillon": {5: {8: 2, 9: 3, 10: 2}, 6: {14: 2, 15: 3, 16: 3}},
                  "sixth": {5: {7: 2, 8: 3, 9: 2}, 6: {14: 2, 15: 4, 16: 4, 17: 2}},
                  "eldora_boulder": {5: {7: 3, 8: 5, 9: 5, 10: 3}, 6: {14: 4, 15: 7, 16: 7, 17: 4}},
                  "eldora_coal": {5: {7: 2, 8: 3, 9: 3, 10: 2}, 6: {14: 2, 15: 4, 16: 4, 17: 2}},
                  "eldora_119": {5: {7: 2, 8: 3, 9: 3, 10: 2}, 6: {14: 3, 15: 4, 16: 4, 17: 3}}}


def route_delays():
    """Yield (local time, route key, direction, delay minutes) from the logged TomTom routing times."""
    import glob
    for path in sorted(glob.glob(os.path.join(DATA, "routes", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("route") not in ROUTE_POINTS or r.get("detour") == "True" or not r.get("travel_s") or not r.get("no_traffic_s"):
                    continue
                if (not r.get("length_m") or float(r["length_m"]) > ROUTE_POINTS[r["route"]]["max_km"] * 1000
                        or float(r["length_m"]) < ROUTE_POINTS[r["route"]].get("min_km", 0) * 1000):
                    continue   # went the long way: a detour or a bad waypoint
                yield (datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER), r["route"], r["dir"],
                       max(0.0, float(r["travel_s"]) - float(r["no_traffic_s"])) / 60)
    # Routes built from other readings instead of their own TomTom request (I-25 direct since Nov 29, 2026).
    for path in sorted(glob.glob(os.path.join(DATA, "routes_derived", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("route") in ROUTE_POINTS and r.get("delay_min") not in (None, ""):
                    yield (datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER), r["route"], r["dir"], float(r["delay_min"]))


def route_model(today, typical, info=None, powder=()):
    """Profiles, coverage and actuals for the passes and alternates, same rules as I-70.
    "days" (Nov 29, 2026) feeds the Data tab's coverage grid with the same rules as its I-70 column: per weekday, typical
    days with the morning-up window (5 to 10 AM) covered; per special type, days of that type with the morning-up or
    afternoon-home window covered; powder, the powder weekends (Saturdays) with either day covered."""
    from collections import defaultdict
    per_slot = defaultdict(lambda: defaultdict(list))
    snaps = defaultdict(int)
    actual = defaultdict(lambda: defaultdict(list))
    for t, rk, d, v in route_delays():
        day = t.date()
        snaps[(rk, d, day, t.hour)] += 1
        actual[(rk, d, day.isoformat())][t.hour].append(v)
        if typical(day):
            per_slot[f"{rk}-{d}-{t.weekday()}-{t.hour:02d}{'00' if t.minute < 30 else '30'}"][day].append(v)
    slots = {}
    for k, by_day in per_slot.items():
        means = sorted(sum(v) / len(v) for v in by_day.values())
        slots[k] = {"median": round(means[len(means) // 2], 1), "n": len(means)}
    out = {}
    for rk, R in ROUTE_POINTS.items():
        days = sorted({x for (r, _, x, h) in snaps if r == rk})
        cov = {}
        for w, (dow, h0, h1, dr) in ROUTE_WINDOWS.items():
            got = [d.isoformat() for d in days if d.weekday() == dow and typical(d)
                   and sum(1 for h in range(h0, h1) if snaps.get((rk, dr, d, h), 0) >= (2 if ROUTE_POINTS[rk].get("every") == 30 else 3)) >= 0.8 * (h1 - h0)]
            cov[w] = {"n": len(got), "last": got[-1] if got else None}
        need = 2 if R.get("every") == 30 else 3

        def win_ok(d, h0, h1, dr):
            return sum(1 for h in range(h0, h1) if snaps.get((rk, dr, d, h), 0) >= need) >= 0.8 * (h1 - h0)

        def day_ok(d):
            return win_ok(d, 5, 10, "W") or win_ok(d, 13, 19, "E")
        dow_n = [sum(1 for d in days if d.weekday() == dow and typical(d) and win_ok(d, 5, 10, "W")) for dow in range(7)]
        special = {t: sum(1 for d in days if info and info(d)["type"] == t and day_ok(d)) for t in ("holiday", "break", "disrupted")}
        dset = set(days)
        special["powder"] = sum(1 for s in powder for x in [datetime.fromisoformat(s).date()]
                                if any(y in dset and day_ok(y) for y in (x, x + timedelta(days=1))))
        out[rk] = {"name": R["name"], "first_day": days[0].isoformat() if days else None,
                   "coverage": cov, "days": {"dow": dow_n, "special": special}, "generic": GENERIC_ROUTES.get(rk, {})}
    return out, slots, actual


def route_window(slots, rk, dow, h0, h1, d):
    out = {}
    for h in range(h0, h1):
        v = [slots.get(f"{rk}-{d}-{dow}-{h:02d}{m}", {}).get("median") for m in ("00", "30")]
        v = [x for x in v if x is not None]
        if v:
            out[h] = round(sum(v) / len(v), 1)
    return out


MODEL_V = 5   # 5: ways start on 6th Ave, and Copper gets its own profile (Dec 5, 2026); 4: 4: coverage grid counts for side roads on every weekday and for crowds (Nov 29, 2026); 2: per-mountain profiles for Winter Park and A-Basin (Nov 29, 2026); 3: Keystone way with its extra distance


def mountain_model(typical):
    """Each mountain's own typical drive (Winter Park, A-Basin), built the way the I-70 profile is: half-hour slots over
    typical days (closed readings left out), blended with a generic pattern. The generic pattern is the I-70 one scaled to
    the share of I-70 delay that sits on the legs the mountain drives (pooled over every logged reading with 3 or more
    minutes of I-70 delay), plus the side road's rough guess (GENERIC_ROUTES: morning hours going up, afternoon home).
    Copper too since Dec 5 (its way starts on 6th Ave, not the I-70 profile's I-25 end). The generic side-road guess sums
    every side route on the way (6th Ave plus the mountain's own). Returns (slots by mountain, generic by mountain, shares)."""
    from collections import defaultdict
    per_slot = defaultdict(lambda: defaultdict(list))
    tot, part = defaultdict(float), defaultdict(float)
    fallback = {"copper": 7 / 9, "winterpark": 3 / 9, "abasin": 5 / 9}
    for t, out in corridor_legs():
        for d in "WE":
            legs = out[d]
            if legs is None:
                continue
            c = sum(legs.values())
            if c >= 3:
                tot[d] += c
                for k in fallback:
                    part[(k, d)] += sum(legs[x] for x in MT_WAYS[k]["legs"])
    shares = {k: {d: round(part[(k, d)] / tot[d], 3) if tot[d] >= 300 else round(fallback[k], 3) for d in "WE"} for k in fallback}
    for t, k, d, v, shut, _ in mountain_delays():
        if shut or not typical(t.date()):
            continue
        per_slot[(k, f"{t.weekday()}-{t.hour:02d}{'00' if t.minute < 30 else '30'}-{d}")][t.date()].append(v)
    slots = {k: {} for k in fallback}
    for (k, key), by_day in per_slot.items():
        means = sorted(sum(v) / len(v) for v in by_day.values())
        slots[k][key] = {"median": round(means[len(means) // 2], 1), "n": len(means)}
    gen = {}
    for k in fallback:
        side = {}
        for rk in dict.fromkeys(x[0] for x in MT_WAYS[k]["side"]):
            for dow, hs in GENERIC_ROUTES.get(rk, {}).items():
                for h, v in hs.items():
                    side.setdefault(dow, {})[h] = side.get(dow, {}).get(h, 0) + v
        g = {"W": {}, "E": {}}
        for d in "WE":
            for dow in set(GENERIC[d]) | set(side):
                hs = {}
                for h, v in GENERIC[d].get(dow, {}).items():
                    hs[h] = v * shares[k][d]
                for h, v in side.get(dow, {}).items():
                    if (d == "W") == (h < 12):
                        hs[h] = hs.get(h, 0) + v
                if hs:
                    g[d][dow] = {h: round(v, 1) for h, v in sorted(hs.items())}
        gen[k] = g
    return slots, gen, shares


# Crowd coverage for the Data tab's grid (Nov 29, 2026): a day counts for a mountain when the crowd log's combined
# level was written through the lift day, at least 2 readings in 80% of the hours 8 AM to 4 PM (it is written every
# 15 minutes, 7 AM to 4:30 PM). Weekdays count typical days only, like the traffic columns.
CROWD_COVER_HOURS = (8, 16)


def crowd_coverage(typical, info, powder=()):
    import glob
    from collections import defaultdict
    per = defaultdict(lambda: defaultdict(int))          # (resort, date) -> hour -> combined rows
    for path in sorted(glob.glob(os.path.join(DATA, "crowd", "20*.csv"))):
        with open(path) as f:
            for r in csv.DictReader(f):
                if r.get("source") != "combined":
                    continue
                t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                per[(r["resort"], t.date())][t.hour] += 1
    h0, h1 = CROWD_COVER_HOURS
    got = defaultdict(list)
    for (rk, d), hrs in per.items():
        if sum(1 for h in range(h0, h1) if hrs.get(h, 0) >= 2) >= 0.8 * (h1 - h0):
            got[rk].append(d)
    out = {}
    for rk in sorted({k[0] for k in per}):
        days = sorted(got[rk])
        dset = set(days)
        out[rk] = {"first_day": min(d for (r, d) in per if r == rk).isoformat(), "last": days[-1].isoformat() if days else None,
                   "dow": [sum(1 for d in days if d.weekday() == dow and typical(d)) for dow in range(7)],
                   "special": dict({t: sum(1 for d in days if info(d)["type"] == t) for t in ("holiday", "break", "disrupted")},
                                   powder=sum(1 for s in powder for x in [datetime.fromisoformat(s).date()]
                                              if x in dset or x + timedelta(days=1) in dset))}
    return out


def log_traffic_model(state):
    last = state.get("traffic_model_last")
    if last and NOW_UTC - datetime.fromisoformat(last) < FORECAST_EVERY and state.get("traffic_model_v") == MODEL_V:
        return 0
    from collections import defaultdict
    dis, infos = disruptions(), {}

    def info(day):
        if day not in infos:
            infos[day] = day_info(day, dis)
        return infos[day]

    def typical(day):
        return info(day)["type"] == "typical"
    per_slot = defaultdict(lambda: defaultdict(list))     # slot -> date -> delays
    snaps = defaultdict(int)                               # (date, hour, dir) -> snapshots
    actual = defaultdict(lambda: defaultdict(list))         # date -> (dir, hour) -> delays
    for t, w, e in corridor_delays():
        day = t.date()
        for d, v in (("W", w), ("E", e)):
            if v is None:
                continue
            snaps[(day, t.hour, d)] += 1
            actual[day.isoformat()][(d, t.hour)].append(v)
            if not typical(day):
                continue
            per_slot[f"{t.weekday()}-{t.hour:02d}{'00' if t.minute < 30 else '30'}-{d}"][day].append(v)
    slots = {}
    for k, by_day in per_slot.items():
        means = sorted(sum(v) / len(v) for v in by_day.values())
        slots[k] = {"median": round(means[len(means) // 2], 1), "n": len(means),
                    "p75": round(means[min(len(means) - 1, int(len(means) * 0.75))], 1)}

    # Coverage: a window counts for a date when at least 80% of its hours have 3 or more snapshots.
    def covered(day, h0, h1, d):
        full = sum(1 for h in range(h0, h1) if snaps.get((day, h, d), 0) >= 3)
        return full >= 0.8 * (h1 - h0)
    dates = sorted({k[0] for k in snaps})
    coverage = {}
    for dow in range(7):
        for name, (h0, h1, d) in (("amW", (5, 10, "W")), ("pmE", (13, 19, "E")), ("pmW", (14, 20, "W"))):
            got = [x.isoformat() for x in dates if x.weekday() == dow and typical(x) and covered(x, h0, h1, d)]
            coverage[f"{dow}-{name}"] = {"n": len(got), "dates": got[-8:]}
    # Day by day (all seven days, not just weekends): what each logged day contributed.
    daily = []
    for x in dates:
        daily.append({"d": x.isoformat(), "snaps": sum(v for k, v in snaps.items() if k[0] == x),
                      "win": [int(covered(x, h0, h1, d)) for h0, h1, d in ((5, 10, "W"), (14, 20, "W"), (13, 19, "E"))],
                      "typical": bool(typical(x))})
    key_cov = {}
    for k, (dow, h0, h1, d) in KEY_WINDOWS.items():
        got = [x.isoformat() for x in dates if x.weekday() == dow and typical(x) and covered(x, h0, h1, d)]
        key_cov[k] = {"n": len(got), "target": WINDOW_TARGET, "last": got[-1] if got else None}

    # Conditions seen: each weekend with at least one key window logged, sorted into dry, powder,
    # holiday, school break or disrupted (either day).
    powder = snow_weekends()
    seen = {"dry": [], "powder": [], "holiday": [], "break": [], "disrupted": []}
    for x in dates:
        if x.weekday() != 5:
            continue
        sun = x + timedelta(days=1)
        if not (covered(x, 5, 10, "W") or covered(x, 13, 19, "E") or covered(sun, 13, 19, "E")):
            continue
        types = {info(x)["type"], info(sun)["type"]}
        kind = next((k for k in ("disrupted", "holiday", "break") if k in types), None) or ("powder" if x.isoformat() in powder else "dry")
        seen[kind].append(x.isoformat())

    # Save a prediction for the coming weekend on Friday, the profile's best guess for each key window.
    path = os.path.join(DATA, "traffic_predictions.json")
    try:
        with open(path) as f:
            preds = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        preds = {}
    today = NOW.date()
    rinfo, rslots, ractual = route_model(today, typical, info, seen["powder"])
    if today.weekday() == 4:
        sat = (today + timedelta(days=1)).isoformat()
        if sat not in preds:
            win = {}
            for k, (dow, h0, h1, d) in KEY_WINDOWS.items():
                prof = window_mean(slots, dow, h0, h1, d) if key_cov[k]["n"] else {}
                win[k] = {"source": "profile" if prof else "estimate",
                          "by_hour": {str(h): round(typical_at(slots, GENERIC, dow, h, d)[0], 1) for h in range(h0, h1)}}
            for rk in ROUTE_POINTS:
                for w, (dow, h0, h1, dr) in ROUTE_WINDOWS.items():
                    prof = route_window(rslots, rk, dow, h0, h1, dr) if rinfo[rk]["coverage"][w]["n"] else {}
                    gen = GENERIC_ROUTES.get(rk, {}).get(dow, {})
                    win[f"{rk}:{w}"] = {"source": "profile" if prof else "estimate",
                                        "by_hour": {str(h): prof.get(h, gen.get(h, 0)) for h in range(h0, h1)}}
            preds[sat] = {"made": NOW_ISO, "holiday": holiday_of(today + timedelta(days=1)),
                          "day": {k: info(today + timedelta(days=k)) for k in (0, 1, 2)}, "windows": win}
    # Grade any weekend that has finished: compare with what the speeds showed, hour by hour.
    for sat, pr in preds.items():
        if "graded" in pr:
            continue
        sat_d = datetime.fromisoformat(sat).date()
        if today <= sat_d + timedelta(days=1):
            continue
        errs = {}
        for k, (dow, h0, h1, d) in KEY_WINDOWS.items():
            day = (sat_d + timedelta(days=dow - 5)).isoformat()
            diffs = []
            for h in range(h0, h1):
                vals = actual.get(day, {}).get((d, h), [])
                if len(vals) >= 3:
                    diffs.append(abs(sum(vals) / len(vals) - pr["windows"][k]["by_hour"][str(h)]))
            if len(diffs) >= 0.8 * (h1 - h0):
                errs[k] = round(sum(diffs) / len(diffs), 1)
        for k, wpred in pr["windows"].items():
            if ":" not in k:
                continue
            rk, w = k.split(":")
            dow, h0, h1, dr = ROUTE_WINDOWS[w]
            day = (sat_d + timedelta(days=dow - 5)).isoformat()
            diffs = [abs(sum(v) / len(v) - wpred["by_hour"][str(h)]) for h in range(h0, h1)
                     for v in [ractual.get((rk, dr, day), {}).get(h, [])] if len(v) >= 3]
            if len(diffs) >= 0.8 * (h1 - h0):
                errs[k] = round(sum(diffs) / len(diffs), 1)
        pr["graded"] = NOW_ISO
        pr["error_min"] = errs
        pr["day_types"] = sorted({info(sat_d + timedelta(days=k))["type"] for k in (-1, 0, 1)})
        i70 = [v for k, v in errs.items() if ":" not in k]
        pr["mean_error_min"] = round(sum(i70) / len(i70), 1) if i70 else None
    with open(path, "w") as f:
        json.dump(preds, f, indent=1)
        f.write("\n")

    # How far each kind of day ran above typical: actual window delay against the typical profile,
    # as a multiplier (with 2 minutes added to both so near-empty roads don't blow it up).
    ratios = defaultdict(list)
    for x in dates:
        kind = info(x)["type"]
        if kind == "typical":
            continue
        for k, (dow, h0, h1, d) in KEY_WINDOWS.items():
            if x.weekday() != dow or not covered(x, h0, h1, d):
                continue
            prof = window_mean(slots, dow, h0, h1, d)
            act = [sum(v) / len(v) for h in range(h0, h1) for v in [actual.get(x.isoformat(), {}).get((d, h), [])] if v]
            if len(prof) >= 0.8 * (h1 - h0) and act:
                ratios[kind].append((sum(act) / len(act) + 2) / (sum(prof.values()) / len(prof) + 2))
    day_types = {}
    for kind in ("holiday", "break", "disrupted"):
        xs = sorted(ratios[kind])
        day_types[kind] = {"days": [x.isoformat() for x in dates if info(x)["type"] == kind],
                           "lift": round(xs[len(xs) // 2], 2) if len(xs) >= 2 else None, "windows": len(xs)}
    # Labels for every logged day and the next two weeks, for the dashboard.
    span = [dates[0] + timedelta(days=i) for i in range((today - dates[0]).days + 15)] if dates else []
    days = {x.isoformat(): info(x) for x in span if info(x)["type"] != "typical" or info(x)["tags"]}
    season = today.year if today.month >= 7 else today.year - 1
    hols = [[a.isoformat(), b.isoformat(), n] for a, b, n in holiday_periods(season) + holiday_periods(season + 1)]

    graded = [{"weekend": k, "mean_error_min": v.get("mean_error_min"), "error_min": v.get("error_min"),
               "day_types": v.get("day_types"), "source": sorted({w["source"] for w in v["windows"].values()})}
              for k, v in sorted(preds.items()) if "graded" in v]
    model = {"updated": NOW_ISO, "first_day": dates[0].isoformat() if dates else None, "days_logged": len(dates), "daily": daily,
             "slots": slots, "coverage": coverage, "key_windows": key_cov, "target": WINDOW_TARGET,
             "conditions_seen": seen, "holidays": hols, "days": days, "day_types": day_types,
             "pass_blackouts": calendar().get("pass_blackouts", []), "generic": GENERIC, "graded": graded,
             "routes": rinfo, "route_slots": rslots, "route_windows": ROUTE_WINDOWS}
    model["mt_slots"], model["mt_generic"], model["mt_share"] = mountain_model(typical)
    model["crowd_coverage"] = crowd_coverage(typical, info, seen["powder"])
    with open(os.path.join(DATA, "traffic_model.json"), "w") as f:
        json.dump(model, f, separators=(",", ":"))
    state["traffic_model_last"] = NOW_UTC.isoformat()
    state["traffic_model_v"] = MODEL_V
    return f"{len(dates)} days, {len(slots)} slots"

# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# COtrip plows (trial since Nov 22) and cameras (keyless feed, refreshed daily)
# ---------------------------------------------------------------------------

PLOW_BOX = {"lat": (39.4, 40.1), "lon": (-106.5, -105.0)}     # the ski corridor: Berthoud, Loveland, I-70, Boulder side
CAM_BOX = {"lat": (39.3, 40.15), "lon": (-106.6, -104.85)}
CAMERAS_URL = "https://api-511x-co.carsprogram.org/cameras/map-features"
CAMERAS_EVERY = timedelta(hours=20)


def log_plows(state):
    """One row a run: how many CDOT plows are out, statewide and in the ski corridor. A trial: it stays only
    if the counts turn out to help the model (check after a few storms)."""
    key = os.environ.get("CDOT_API_KEY", "").strip()
    if not key:
        return "no CDOT key"
    try:
        feats = cdot_get("snowPlows", key)
    except Exception as e:
        log_error("plows", str(e).replace(key, "KEY"))
        return "failed"
    now_s = NOW_UTC.timestamp()
    tot = mov = box = box_mov = 0
    for f in feats:
        a = f.get("avl_location") or {}
        pos = a.get("position") or {}
        lat, lon = pos.get("latitude"), pos.get("longitude")
        ts = (a.get("source") or {}).get("collection_timestamp")
        if lat is None or lon is None or not ts or now_s - float(ts) > 1800:
            continue    # no position, or a stale one
        moving = (pos.get("speed") or 0) > 1
        tot += 1
        mov += moving
        if PLOW_BOX["lat"][0] <= lat <= PLOW_BOX["lat"][1] and PLOW_BOX["lon"][0] <= lon <= PLOW_BOX["lon"][1]:
            box += 1
            box_mov += moving
    append_rows("plows", ["snapshot_time", "statewide", "statewide_moving", "corridor", "corridor_moving"],
                [[NOW_ISO, tot, mov, box, box_mov]])
    return f"{tot} plows fresh, {box} in the corridor"


# Road cameras shown for each mountain: picked by road and milepost (not straight-line distance, which put a Winter Park
# camera across the Divide under Eldora), checked every run. A view counts as down when COtrip serves its "temporarily
# unavailable" placeholder or the picture is more than CAM_STALE old (working cameras refresh every few minutes; the
# Mary Jane Rd camera's placeholder dated from Nov 18 when this was added, Nov 28).
CAM_PICKS = {"copper": [("CO 91", 22.2), ("I-70", 195.25), ("I-70", 195.85)],
             "abasin": [("US 6", 226.25), ("I-70", 215.6), ("I-70", 215.9)],
             "winterpark": [("US 40", 234.6), ("US 40", 248.85), ("US 40", 224.15)],
             "eldora": []}    # COtrip has no camera on Boulder Canyon, Coal Creek or CO 119 near Nederland
CAM_PLACEHOLDERS = {"ae66c5341fc59c3d37017b9af2029b9a1f5dbab6"}    # "This camera view is temporarily unavailable", 19,251 bytes
CAM_STALE = timedelta(hours=3)


def _cam_mp(name):
    m = re.search(r"MP (\d+(?:\.\d+)?)", name or "")
    return float(m.group(1)) if m else None


def log_camera_health(state):
    """data/camera_health.json and dashboard.json "cam_picks": each mountain's chosen road cameras, every view checked."""
    import hashlib
    from email.utils import parsedate_to_datetime
    cams = (_read_json("cameras.json", {}) or {}).get("cameras") or []
    seen, out, down = {}, {}, 0
    for k, picks in CAM_PICKS.items():
        out[k] = []
        for route, mp in picks:
            cand = [c for c in cams if c.get("route") == route and _cam_mp(c.get("name")) is not None and abs(_cam_mp(c["name"]) - mp) <= 0.3]
            if not cand:
                continue
            cam = min(cand, key=lambda c: abs(_cam_mp(c["name"]) - mp))
            views = []
            for vname, url in cam.get("views") or []:
                if url not in seen:
                    ok, age, why = True, None, ""
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                        with urllib.request.urlopen(req, timeout=15) as r:
                            body, lm = r.read(), r.headers.get("Last-Modified")
                        if hashlib.sha1(body).hexdigest() in CAM_PLACEHOLDERS:
                            ok, why = False, "COtrip says the view is temporarily unavailable"
                        if lm:
                            age = round((NOW_UTC - parsedate_to_datetime(lm)).total_seconds() / 60)
                            if ok and age > CAM_STALE.total_seconds() / 60:
                                ok, why = False, f"picture is {age // 60} hours old"
                    except Exception as e:
                        ok, why = False, short_err(e)
                    seen[url] = {"ok": ok, "age_min": age, "why": why}
                views.append({"name": vname, "url": url, **seen[url]})
            down += sum(1 for v in views if not v["ok"])
            out[k].append({"id": cam.get("id"), "name": cam.get("name"), "views": views})
    with open(os.path.join(DATA, "camera_health.json"), "w") as f:
        json.dump({"updated": NOW_ISO, "picks": out}, f, separators=(",", ":"))
    return f"{len(seen)} views checked, {down} down"


def log_cameras(state):
    """data/cameras.json: the COtrip still cameras in the ski corridor, with their image links, for the dashboard."""
    last = state.get("cameras_last")
    if last and state.get("cameras_v") == 2 and NOW_UTC - datetime.fromisoformat(last) < CAMERAS_EVERY:
        return "not due"
    data = fetch_json(CAMERAS_URL, {"Accept": "application/json"})
    cams = []
    for f in data.get("features", []):
        p = f.get("properties") or {}
        lon, lat = (f.get("geometry") or {}).get("coordinates", [None, None])[:2]
        if lat is None or not p.get("public", True):
            continue
        if not (CAM_BOX["lat"][0] <= lat <= CAM_BOX["lat"][1] and CAM_BOX["lon"][0] <= lon <= CAM_BOX["lon"][1]):
            continue
        if not re.match(r"(I-|C-?470|US[ -]|CO[ -])", str(p.get("route") or "")):
            continue    # city streets and county roads
        views = []
        for v in p.get("views") or []:
            # Still cameras carry the picture itself; CDOT's video cameras carry a still preview of the stream.
            img = v.get("url") if v.get("type") == "STILL_IMAGE" else v.get("videoPreviewUrl")
            if img and not v.get("broken"):
                views.append([v.get("name", ""), img])
        if views:
            cams.append({"id": p.get("id"), "name": p.get("name"), "route": p.get("route"),
                         "lat": round(lat, 5), "lon": round(lon, 5), "views": views})
    cams.sort(key=lambda c: (c["route"] or "", c["id"] or 0))
    with open(os.path.join(DATA, "cameras.json"), "w") as f:
        json.dump({"updated": NOW_ISO, "source": "CDOT COtrip (cotrip.org)", "cameras": cams}, f, separators=(",", ":"))
    state["cameras_last"] = NOW_UTC.isoformat()
    state["cameras_v"] = 2
    return f"{len(cams)} cameras"


HISTORY_V = 7   # 7: every mountain's way starts I-25, 6th Ave, I-70 at exit 260 (Dec 5, 2026); 6: the way around a closed road ("a", "av"), and A-Basin's time when both its ways are shut; 5: the Keystone way counts its extra distance; 2: per-mountain drives ("mts") and closures (Nov 29, 2026); 3: A-Basin's US 6 mileposts from CDOT segments;
                # 4: "s", closures TomTom saw traffic moving through


def log_recent(state):
    """What the roads actually did, hour by hour, for the dashboard's logged bars. Same delay math as the traffic
    model: I-70 from Copper to downtown, and each TomTom route. recent.json holds yesterday and today (Denver time);
    history/YYYY-MM.json holds every logged day of a month, for the date picker. Only this month and last month are
    rewritten each run, plus any month that has no file yet (every month when HISTORY_V changes).
    "mts" (Nov 29): each mountain's own drive by hour (see mountain_delays), with "c" the share of readings COtrip had
    that way closed and "s" the share closed that TomTom saw traffic moving through."""
    from collections import defaultdict
    i70 = defaultdict(lambda: defaultdict(list))      # day -> (dir, hour) -> delays
    rts = defaultdict(lambda: defaultdict(list))      # day -> (route, dir, hour) -> delays
    mts = defaultdict(lambda: defaultdict(list))      # day -> (mountain, dir, hour) -> (delay, closed, seen)
    rows = list(mountain_delays())
    try:
        around = way_arounds([(t, k, d) for t, k, d, _, shut, _ in rows if shut])
    except Exception as e:     # the way around is extra: history must still be written without it
        log_error("recent:way_around", e)
        around = {}
    for t, k, d, v, shut, seen in rows:
        mts[t.date().isoformat()][(k, d, t.hour)].append((v, shut, seen, around.get((t, k, d))))
    try:
        for t, d, v, a in eldora_closed():
            mts[t.date().isoformat()][("eldora", d, t.hour)].append((v, True, False, a))
    except Exception as e:
        log_error("recent:eldora_closed", e)
    for t, w, e in corridor_delays():
        day = t.date().isoformat()
        for d, v in (("W", w), ("E", e)):
            if v is not None:
                i70[day][(d, t.hour)].append(v)
    for t, rk, d, v in route_delays():
        rts[t.date().isoformat()][(rk, d, t.hour)].append(v)
    cell = lambda v: {"mean": round(sum(v) / len(v), 1), "max": round(max(v), 1), "n": len(v)}

    def one(day):
        x = {"i70": {"W": {}, "E": {}}, "routes": {}, "mts": {}}
        for (d, h), v in i70[day].items():
            x["i70"][d][str(h)] = cell(v)
        for (rk, d, h), v in rts[day].items():
            x["routes"].setdefault(rk, {"W": {}, "E": {}})[d][str(h)] = cell(v)
        for (k, d, h), v in mts[day].items():
            c = cell([x[0] for x in v])
            shut = sum(1 for x in v if x[1]) / len(v)
            seen = sum(1 for x in v if x[2]) / len(v)
            way = [x[3] for x in v if x[3]]
            if way:     # the drive by the way around while it was shut, and the way most of those readings used
                c["a"] = round(sum(a for a, _ in way) / len(way), 1)
                names = [n for _, n in way]
                c["av"] = max(set(names), key=names.count)
            if shut:
                c["c"] = round(shut, 2)
            if seen:
                c["s"] = round(seen, 2)   # closed per COtrip, but TomTom saw traffic moving through
            x["mts"].setdefault(k, {"W": {}, "E": {}})[d][str(h)] = c
        return x
    recent = [(NOW - timedelta(days=i)).date().isoformat() for i in (1, 0)]
    with open(os.path.join(DATA, "recent.json"), "w") as f:
        json.dump({"updated": NOW_ISO, "days": {d: one(d) for d in recent}}, f, separators=(",", ":"))
    hdir = os.path.join(DATA, "history")
    os.makedirs(hdir, exist_ok=True)
    all_days = sorted(set(i70) | set(rts))
    months = sorted({d[:7] for d in all_days})
    fresh = {d[:7] for d in recent} | {(NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")}
    rewrite_all = state.get("history_v") != HISTORY_V
    wrote = 0
    for m in months:
        path = os.path.join(hdir, f"{m}.json")
        if rewrite_all or m in fresh or not os.path.exists(path):
            with open(path, "w") as f:
                json.dump({"updated": NOW_ISO, "days": {d: one(d) for d in all_days if d.startswith(m)}}, f, separators=(",", ":"))
            wrote += 1
    with open(os.path.join(hdir, "index.json"), "w") as f:
        json.dump({"updated": NOW_ISO, "first_day": all_days[0] if all_days else None, "months": months}, f)
    state["history_v"] = HISTORY_V
    return f"{len(all_days)} days, {wrote} month files"


# ---------------------------------------------------------------------------
# Daily forecasts and grades (2.0): a forecast for every day, not just weekend windows
# ---------------------------------------------------------------------------
# Each evening the logger saves tomorrow's expected I-70 delay to Copper, hour by hour, for the drive up
# (5 to 11 AM, westbound) and the drive home (11 AM to 7 PM, eastbound). A day that has passed is graded against
# what the speeds showed: mean absolute error over every hour with 3 or more snapshots, plus the two peaks.
DAILY_UP, DAILY_HOME = (5, 11, "W"), (11, 19, "E")


DAILY_V = 4   # 2: thin slots blended with the generic pattern; holiday scaling kept on disrupted holidays (Nov 28, 2026)
               # 3: generic timing from GoI70's typical winter pattern; holiday Mondays run home like a Sunday
               # 4: "mts", Winter Park's and A-Basin's own drive by hour, graded against their own logged drive (Nov 29)


def daily_forecast(model, day):
    """Expected I-70 delay (minutes) by hour for one day, from the typical profile for its weekday blended with the
    generic pattern, scaled for holidays and breaks by how far those days have run above typical."""
    slots, gen = model.get("slots", {}), model.get("generic", {})
    dow = day.weekday()
    info = model.get("days", {}).get(day.isoformat()) or {}
    kind, base = info.get("type", "typical"), base_type(info)
    lift = ((model.get("day_types", {}).get(base) or {}).get("lift") or (1.4 if base in ("holiday", "break") else 1.0)) if base != "typical" else 1.0
    out, src = {}, set()
    for h0, h1, d in (DAILY_UP, DAILY_HOME):
        out[d] = {}
        for h in range(h0, h1):
            v, s = typical_at(slots, gen, pattern_dow(model, day, d), h, d)
            src.add(s)
            out[d][str(h)] = round(v * lift, 1)
    return {"v": DAILY_V, "type": kind, "base": base, "lift": lift,
            "source": "profile" if src == {"profile"} else "estimate" if src == {"estimate"} else "mixed", "by_hour": out,
            "mts": mountain_forecast(model, day, lift)}


def mountain_forecast(model, day, lift):
    """Winter Park's and A-Basin's expected drive by hour for one day (same windows and scaling as the I-70 forecast)."""
    out = {}
    for k, slots in (model.get("mt_slots") or {}).items():
        gen = (model.get("mt_generic") or {}).get(k) or {}
        out[k] = {d: {str(h): round(typical_at(slots, gen, pattern_dow(model, day, d), h, d)[0] * lift, 1) for h in range(h0, h1)}
                  for h0, h1, d in (DAILY_UP, DAILY_HOME)}
    return out


def _grade(by_hour, act):
    """Mean absolute error over the window's hours with 3 or more readings (80% of them needed), plus both peaks."""
    res = {}
    for h0, h1, d in (DAILY_UP, DAILY_HOME):
        a = act.get(d, {})
        pairs = [(by_hour[d][str(h)], a[str(h)]["mean"]) for h in range(h0, h1) if str(h) in a and a[str(h)].get("n", 0) >= 3]
        if len(pairs) >= 0.8 * (h1 - h0):
            p_pk = max(range(h0, h1), key=lambda h: by_hour[d][str(h)])
            a_pk = max((h for h in range(h0, h1) if str(h) in a), key=lambda h: a[str(h)]["mean"])
            res[d] = {"error_min": round(sum(abs(x - y) for x, y in pairs) / len(pairs), 1),
                      "pred_peak": [p_pk, by_hour[d][str(p_pk)]], "logged_peak": [a_pk, round(a[str(a_pk)]["mean"], 1)]}
    return res


def log_daily_predictions(state):
    path = os.path.join(DATA, "daily_predictions.json")
    try:
        with open(path) as f:
            preds = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        preds = {}
    try:
        with open(os.path.join(DATA, "traffic_model.json")) as f:
            model = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return "no traffic model yet"
    today, made = NOW.date(), 0
    # Tomorrow's forecast after 6 PM; today's too if somehow missing (marked late, still graded).
    want = [(today + timedelta(days=1), False)] if NOW.hour >= 18 else []
    want.append((today, NOW.hour >= 5))
    for day, late in want:
        k = day.isoformat()
        # A day still ahead is remade when the forecast rules change; today's stays as made, so it's graded fairly.
        if k not in preds or (day > today and preds[k].get("v") != DAILY_V and "graded" not in preds[k]):
            preds[k] = {"made": NOW_ISO, "late": late, **daily_forecast(model, day)}
            made += 1
        elif "mts" not in preds[k] and "graded" not in preds[k] and model.get("mt_slots"):
            # Made before per-mountain forecasts existed (Nov 29): add them, marked as made now. The I-70 part stays as made.
            preds[k]["mts"] = mountain_forecast(model, day, preds[k].get("lift") or 1.0)
            preds[k]["mts_made"] = NOW_ISO
            made += 1
    # Grade every past day that has logged hours.
    hist = {}
    for m in sorted({k[:7] for k in preds}):
        try:
            with open(os.path.join(DATA, "history", f"{m}.json")) as f:
                hist.update(json.load(f).get("days", {}))
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    graded = 0
    for k, pr in preds.items():
        if "graded" in pr or k >= today.isoformat() or k not in hist:
            continue
        res = _grade(pr["by_hour"], hist[k].get("i70", {}))
        pr["graded"], pr["result"] = NOW_ISO, res
        if pr.get("mts"):
            pr["mts_result"] = {mk: _grade(bh, ((hist[k].get("mts") or {}).get(mk) or {})) for mk, bh in pr["mts"].items()}
        errs = [v["error_min"] for v in res.values()]
        pr["mean_error_min"] = round(sum(errs) / len(errs), 1) if errs else None
        graded += 1
    # Keep a season: drop anything older than 400 days.
    cut = (today - timedelta(days=400)).isoformat()
    preds = {k: v for k, v in sorted(preds.items()) if k >= cut}
    with open(path, "w") as f:
        json.dump(preds, f, separators=(",", ":"))
    return f"{made} made, {graded} graded"


# ---------------------------------------------------------------------------
# GoI70 travel forecast (I-70 Coalition; CDOT traffic history, weather and advisories)
# ---------------------------------------------------------------------------
# The weekend forecast is posted on Thursdays: a line per day and direction ("Sunday EB - Traffic will begin to build at
# 1:00 pm and largely subside by 6:00 pm"), holiday notes and a weather update. The page also carries standing advice
# (Monday holidays run like a Sunday eastbound) and, in some seasons, a typical winter pattern by day. Each issue is kept,
# older issues are backfilled from the Wayback Machine, and every past day it covered is graded against the logged speeds.
GOI70_URL = "https://goi70.com/travel/"
GOI70_EVERY = timedelta(hours=3)
GOI70_CDX = ("https://web.archive.org/cdx/search/cdx?url=goi70.com/travel/&output=json&collapse=digest"
             "&filter=statuscode:200&fl=timestamp")
GOI70_PARSER = 3   # bump to re-parse every kept issue from its saved text
GOI70_BACKFILL_PER_RUN, GOI70_BACKFILL_SECONDS = 4, 45     # every run until the archive is read (about 150 pages)
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTH_NAMES = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_DIR = r"(WB|EB|West\s*bound|East\s*bound)"
_TIME = re.compile(r"\b(noon)\b|\b(\d{1,2}):(\d{2})(?:\s*([ap])\.?\s?m\b\.?)?|\b(\d{1,2})\s*([ap])\.?\s?m\b\.?", re.I)


def html_text(page):
    """Visible text of an HTML page, one block per line."""
    import html as htmllib
    page = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav|iframe)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|ul|ol|table|figure)>", "\n", page)
    text = htmllib.unescape(re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ").replace("​", "")
    lines = (re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def goi70_times(text, d):
    """Clock times in a forecast line as decimal hours, in order. A time without a.m./p.m. takes the next one's
    ("2:00-7:00 p.m."), else the direction's usual half of the day."""
    toks = []
    for m in _TIME.finditer(text):
        if m.group(1):
            toks.append([12.0, "p"])
        elif m.group(2):
            toks.append([int(m.group(2)) + int(m.group(3)) / 60, (m.group(4) or "").lower() or None])
        else:
            toks.append([float(m.group(5)), m.group(6).lower()])
    for i, t in enumerate(toks):
        if t[1] is None:
            nxt = next((x[1] for x in toks[i + 1:] if x[1]), None)
            t[1] = nxt or ("p" if d == "E" and 1 <= t[0] < 10 else "a" if t[0] >= 5 else "p")
    out = []
    for h, ap in toks:
        if h > 12.99:
            continue
        hh = h % 12 + (12 if ap == "p" else 0)
        if ap == "p" and h >= 12:
            hh = h
        out.append(round(hh, 2))
    return out


def goi70_line(text, d):
    """One day-and-direction line: times, a window, a delay range and whether it says no delays."""
    times = goi70_times(text, d)
    none = bool(re.search(r"\bno (?:significant |major )?(?:delays|traffic|congestion)\b|\bminimal (?:delays|traffic)\b", text, re.I))
    delay = None
    m = (re.search(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s*min", text, re.I) or re.search(r"(?:up to|about|around)\s+(\d+)\s*min", text, re.I)
         or re.search(r"(\d+)\s*min", text, re.I))
    if m:
        delay = [int(m.group(1)), int(m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1))]
    elif re.search(r"up to (?:one|an|1) hour", text, re.I):
        delay = [30, 60]
    pk = re.search(r"(?:highest|peak|worst|heaviest)\b.*", text, re.I | re.S)
    pt = goi70_times(pk.group(0), d)[:2] if pk else []
    return {"text": text.strip()[:400], "none": none and not times, "times": times,
            "window": [min(times), max(times)] if len(times) >= 2 and max(times) > min(times) else None,
            "peak": [pt[0], pt[-1]] if len(pt) >= 2 and pt[-1] > pt[0] else None, "delay": delay}


def _range_dates(title, issued):
    """Dates covered by a forecast title like "Weekend Travel Forecast: November 26th-29th"."""
    from datetime import date
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|–|to|through)\s*(?:([A-Za-z]{3,9})\.?\s+)?(\d{1,2})", title)
    if not m or m.group(1)[:3].lower() not in MONTH_NAMES:
        return None, None
    m0 = MONTH_NAMES[m.group(1)[:3].lower()]
    m1 = MONTH_NAMES.get((m.group(3) or m.group(1))[:3].lower(), m0)
    best = None
    for y in (issued.year - 1, issued.year, issued.year + 1):
        try:
            a = date(y, m0, int(m.group(2)))
            b = date(y + (1 if m1 < m0 else 0), m1, int(m.group(4)))
        except ValueError:
            continue
        gap = abs((a - issued).days)
        if b >= a and (best is None or gap < best[0]):
            best = (gap, a, b)
    return (best[1], best[2]) if best and best[0] <= 45 else (None, None)


def parse_goi70(text, issued):
    """The forecast, standing notes and typical pattern from the page text. issued: the date the version was current."""
    lines = text.split("\n")
    out = {"title": None, "start": None, "end": None, "summary": [], "update": None, "days": {}, "unplaced": [],
           "typical": {}, "notes": []}
    ti = next((i for i, ln in enumerate(lines) if re.search(r"Forecast\s*:", ln) and re.search(r"\d", ln)), None)
    stop = re.compile(r"^(TIPS FOR|TYPICAL WINTER|IMPORTANT INFO|TRAVEL FORECAST & TIPS)", re.I)
    day_re = re.compile(rf"^(.{{0,40}}?)\b{_DIR}(?:\s*(?:&|and|/)\s*{_DIR})?\s*[–—:-]\s*(.+)$", re.I)
    if ti is not None:
        out["title"] = lines[ti][:160]
        a, b = _range_dates(lines[ti], issued)
        out["start"], out["end"] = (a.isoformat() if a else None), (b.isoformat() if b else None)
        section, upd = [], None
        for ln in lines[ti + 1:]:
            if stop.search(ln):
                break
            section.append(ln)
        out["raw"] = "\n".join(section)[:4000]
        seen_day = False
        for i, ln in enumerate(section):
            if re.match(r"^Update\b", ln, re.I):
                rest = [x for x in section[i + 1:i + 4] if not re.match(r"^(Read this post|Powered by)", x, re.I)]
                out["update"] = " ".join(rest)[:600] or None
                break
            m = day_re.match(ln)
            if m and re.search(r"(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|Christmas|New Year|Thanksgiving|MLK|Presidents|Memorial", m.group(1), re.I):
                seen_day = True
                dirs = ["W" if x.upper().startswith("W") else "E" for x in (m.group(2), m.group(3)) if x]
                when = m.group(1)
                iso = None
                wd = next((n for n in DAY_NAMES if re.search(n[:3], when, re.I)), None)
                dm = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})", when)
                if dm and dm.group(1)[:3].lower() in MONTH_NAMES and a:
                    from datetime import date
                    for y in (a.year, a.year + 1):
                        try:
                            c = date(y, MONTH_NAMES[dm.group(1)[:3].lower()], int(dm.group(2)))
                        except ValueError:
                            continue
                        if a <= c <= (b or c):
                            iso = c.isoformat()
                elif wd and a and b:
                    c = a      # a holiday Monday can sit just past the title's range ("January 16th-18th", then Monday)
                    while c <= b + timedelta(days=3) and iso is None:
                        if c.weekday() == DAY_NAMES.index(wd):
                            iso = c.isoformat()
                        c += timedelta(days=1)
                for d in dirs:
                    rec = goi70_line(m.group(4), d)
                    rec["label"] = f"{when.strip()} {('WB' if d == 'W' else 'EB')}".strip()
                    if iso:
                        out["days"].setdefault(iso, {})[d] = rec
                    else:
                        out["unplaced"].append(rec)
            elif not seen_day and not re.match(r"^(Powered by|To avoid the peak|\*)", ln, re.I) and len(ln) > 30:
                out["summary"].append(ln[:500])
    # Typical winter pattern ("Saturday Westbound - ...") and standing notes (Monday holidays, metering).
    in_typ = False
    for ln in lines:
        if re.match(r"^TYPICAL WINTER", ln, re.I):
            in_typ = True
            continue
        if in_typ and re.match(r"^[A-Z][A-Z &]{6,}$", ln):
            in_typ = False
        m = re.match(rf"^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\s+{_DIR}\s*[–—:-]\s*(.+)$", ln, re.I)
        if in_typ and m:
            dow = next(i for i, n in enumerate(DAY_NAMES) if n.lower().startswith(m.group(1).lower()))
            d = "W" if m.group(2).upper().startswith("W") else "E"
            out["typical"].setdefault(str(dow), {})[d] = goi70_line(m.group(3), d)
        if re.match(r"^(Holiday Weekends|Metering)\s*[–—:-]", ln) and ln[:500] not in out["notes"]:
            out["notes"].append(ln[:500])
    return out


def _goi70_store(store, parsed, source, issued_iso):
    """File one parsed version: forecasts by first day (the latest issue of a weekend wins), typical and notes by recency."""
    if parsed.get("start"):
        cur = store["forecasts"].get(parsed["start"])
        if not cur or cur.get("issued", "") <= issued_iso:
            store["forecasts"][parsed["start"]] = {k: parsed.get(k) for k in ("title", "start", "end", "summary", "update", "days", "unplaced", "raw")}
            store["forecasts"][parsed["start"]].update({"issued": issued_iso, "source": source})
    if parsed.get("typical") and store.get("typical_as_of", "") <= issued_iso:
        store["typical"], store["typical_as_of"] = parsed["typical"], issued_iso
    if parsed.get("notes") and store.get("notes_as_of", "") <= issued_iso:
        store["notes"], store["notes_as_of"] = parsed["notes"], issued_iso


def _goi70_grade(store):
    """Each past day GoI70 covered against the logged I-70 delay (the dashboard's Coors-to-Copper corridor minutes;
    GoI70's own minutes are against a normal day, so the numbers differ in scale). Quiet = logged peak under 15 min."""
    hist, graded = {}, store.setdefault("graded", {})
    today = NOW.date().isoformat()
    for f in store["forecasts"].values():
        for iso, dd in (f.get("days") or {}).items():
            if iso >= today or iso in graded:
                continue
            m = iso[:7]
            if m not in hist:
                try:
                    with open(os.path.join(DATA, "history", f"{m}.json")) as fh:
                        hist[m] = json.load(fh).get("days", {})
                except (FileNotFoundError, json.JSONDecodeError):
                    hist[m] = {}
            day = hist[m].get(iso)
            if not day:
                continue
            res = {}
            for d, rec in dd.items():
                act = (day.get("i70") or {}).get(d) or {}
                h0, h1 = (5, 13) if d == "W" else (11, 21)
                hrs = [(h, act[str(h)]["mean"]) for h in range(h0, h1) if str(h) in act and act[str(h)].get("n", 0) >= 3]
                if len(hrs) < 0.8 * (h1 - h0):
                    continue
                pk = max(hrs, key=lambda x: x[1])
                busy = [h for h, v in hrs if v >= max(15, 0.6 * pk[1])]
                w = rec.get("window")
                if rec.get("none"):
                    hit = pk[1] < 15
                elif w:
                    hit = pk[1] >= 15 and w[0] - 1 <= pk[0] <= w[1]
                else:
                    hit = None
                res[d] = {"said": rec.get("text"), "none": rec.get("none"), "window": w, "logged_peak": [pk[0], round(pk[1], 1)],
                          "busy": [busy[0], busy[-1] + 1] if busy else None, "hit": hit}
            if res:
                graded[iso] = res


def goi70_dashboard():
    """What the page needs: the forecast lines for the coming days, last year's lines for coming holiday days that have
    no forecast yet, the typical pattern, standing notes and recent grades."""
    from datetime import date
    g = _read_json("goi70.json", None)
    if not g:
        return None
    today = NOW.date()
    span = [(today + timedelta(days=i)).isoformat() for i in range(-1, 11)]
    days, issue = {}, None
    for f in sorted((g.get("forecasts") or {}).values(), key=lambda f: f.get("issued", "")):
        for iso, dd in (f.get("days") or {}).items():
            if iso in span:
                days[iso] = {d: {k: r.get(k) for k in ("text", "none", "window", "peak", "delay", "label")} for d, r in dd.items()}
                days[iso]["issued"] = f.get("issued")
        if f.get("start") and f.get("end") and f["start"] <= span[-1] and f["end"] >= span[0]:
            issue = f
    by_hol = {}
    for f in (g.get("forecasts") or {}).values():
        for iso, dd in (f.get("days") or {}).items():
            dt = date.fromisoformat(iso)
            if dt < today - timedelta(days=200):
                n = holiday_of(dt)
                if n:
                    by_hol.setdefault((n, dt.weekday()), []).append((iso, dd))
    past = {}
    for iso in span[1:]:
        dt = date.fromisoformat(iso)
        n = holiday_of(dt)
        if not n or iso in days:
            continue
        got = sorted(by_hol.get((n, dt.weekday()), []))
        if got:
            piso, dd = got[-1]
            past[iso] = {"date": piso, "holiday": n, **{d: {k: r.get(k) for k in ("text", "none", "window", "peak", "delay")} for d, r in dd.items()}}
    graded = dict(sorted((g.get("graded") or {}).items())[-30:])
    return {"url": GOI70_URL, "checked": (g.get("live") or {}).get("checked"), "issued": (issue or {}).get("issued"),
            "title": (issue or {}).get("title"), "summary": (issue or {}).get("summary") or [], "update": (issue or {}).get("update"),
            "days": days, "past": past, "typical": g.get("typical") or {}, "notes": g.get("notes") or [],
            "graded": graded, "backfill": g.get("backfill")}


def log_goi70(state):
    """The live page every 3 hours; the Wayback backfill a few pages every run until it's done."""
    last = state.get("goi70_last")
    live_due = not last or NOW_UTC - datetime.fromisoformat(last) >= GOI70_EVERY
    bf = state.setdefault("goi70_backfill", {})
    if not live_due and bf.get("listed") and not bf.get("todo") and (_read_json("goi70.json", {}) or {}).get("parser") == GOI70_PARSER:
        return 0
    path = os.path.join(DATA, "goi70.json")
    store = _read_json("goi70.json", None) or {"forecasts": {}, "typical": {}, "notes": []}
    if store.get("parser") != GOI70_PARSER:
        for f in store["forecasts"].values():
            if f.get("raw") and f.get("title"):
                p = parse_goi70(f["title"] + "\n" + f["raw"], datetime.fromisoformat(f["issued"]).date())
                f.update({k: p.get(k) for k in ("days", "unplaced", "summary", "update")})
        store["parser"], store["graded"] = GOI70_PARSER, {}
    parsed = {}
    if live_due:
        page = fetch(GOI70_URL)
        mod = re.search(r'article:modified_time"\s+content="([^"]+)"', page)
        issued = datetime.fromisoformat(mod.group(1)).astimezone(DENVER) if mod else NOW
        parsed = parse_goi70(html_text(page), issued.date())
        _goi70_store(store, parsed, "goi70.com", issued.isoformat())
        store["live"] = {"checked": NOW_ISO, "modified": issued.isoformat(), "title": parsed.get("title"),
                         "days": sorted(parsed.get("days", {})), "unplaced": len(parsed.get("unplaced", []))}
        state["goi70_last"] = NOW_UTC.isoformat()
    # Backfill from the Wayback Machine, newest first, a few snapshots a run.
    msg = ""
    if not bf.get("listed"):
        try:
            rows = json.loads(fetch(GOI70_CDX, retries=1, timeout=40))
            bf["todo"] = sorted((r[0] for r in rows[1:]), reverse=True)
            bf["listed"], bf["done"], bf["failed"] = NOW_ISO, 0, []
        except Exception as e:      # try again next time
            msg = f", wayback list failed: {short_err(e)}"
    t0 = time.time()
    n = 0
    while bf.get("todo") and n < GOI70_BACKFILL_PER_RUN and time.time() - t0 < GOI70_BACKFILL_SECONDS:
        ts = bf["todo"].pop(0)
        n += 1
        try:
            old = fetch(f"https://web.archive.org/web/{ts}id_/https://goi70.com/travel/", retries=0, timeout=30)
            om = re.search(r'article:modified_time"\s+content="([^"]+)"', old)
            when = (datetime.fromisoformat(om.group(1)) if om else
                    datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)).astimezone(DENVER)
            _goi70_store(store, parse_goi70(html_text(old), when.date()), f"wayback {ts}", when.isoformat())
            bf["done"] = bf.get("done", 0) + 1
        except Exception as e:
            bf.setdefault("failed", []).append(ts)
            msg = f", wayback {ts} failed: {short_err(e)}"
        time.sleep(1)
    store["backfill"] = {"done": bf.get("done", 0), "left": len(bf.get("todo") or []), "failed": len(bf.get("failed") or [])}
    _goi70_grade(store)
    store["updated"] = NOW_ISO
    with open(path, "w") as f:
        json.dump(store, f, indent=1, sort_keys=True)
        f.write("\n")
    return f"{'live checked, ' + str(len(parsed.get('days', {}))) + ' days in the issue, ' if live_due else ''}{len(store['forecasts'])} issues kept, backfill {n} this run{msg}"


# ---------------------------------------------------------------------------
# Crowd log (2.0)
# ---------------------------------------------------------------------------
# One row per mountain per source per run, plus a combined level 1 to 4. Live now: TomTom flow on the last
# stretch of road into each base area (trial: points are best guesses, the returned road is logged so they
# can be checked). Planned, not yet fetched: people counted in base-area webcams, lift waits from the Copper
# and Winter Park apps, parking lot status and reservations. Those show as "not yet" on the Data tab.
CROWD_POINTS = {
    "copper": {"name": "CO 91 into Copper", "point": (39.4990, -106.1445)},
    "winterpark": {"name": "US 40 at Winter Park base", "point": (39.8880, -105.7620)},
    "abasin": {"name": "US 6 at A-Basin", "point": (39.6425, -105.8717)},
    "eldora": {"name": "Eldora Ski Road", "point": (39.9506, -105.5390), "zoom": 14},   # 39.944,-105.552 returned HTTP 400
}
# Base-area webcams with a plain image URL (no signed stream). People are counted with YOLOv8n (crowd_count.py).
# Copper's cams are hdrelay streams; the public poster endpoint returns the current frame as a JPEG.
HDRELAY_POSTER = "https://watch.hdrelay.io/api/public/poster/"
CROWD_CAMS = {
    "abasin": [("base", "Mountain Goat Plaza and Black Mountain Express",
                "https://dirigo-resorts-f4e2bde5azc2cne6.z02.azurefd.net/arapahoe/images/medium/webcams/abasincam1001m.jpg")],
    "copper": [("center_village", "Center Village plaza", HDRELAY_POSTER + "cam_copper_mountain___center_village_1791904709663"),
               ("super_bee", "Super Bee lift, Center Village", HDRELAY_POSTER + "cam_copper_mountain___super_bee_1791911334637"),
               ("excelerator", "Excelerator lift", HDRELAY_POSTER + "cam_copper_mountain___excelerator_1791911614707"),
               ("union", "Union Creek base", HDRELAY_POSTER + "cam_copper_mountain___union_1790871057199")],
}
# Winter Park's base cams are YouTube streams and Eldora's are not plain images, so neither has a camera count yet.
# Parking: A-Basin's parking page renders its lot status (Empty to All Lots Full) into the page.
PARKING_PAGES = {"abasin": "https://www.arapahoebasin.com/parking/"}
PARKING_LEVELS = {"empty": 1, "mostly-open": 2, "filling-up": 3, "filling": 3, "mostly-full": 3, "full": 4, "all-lots-full": 4}
CROWD_CAM_HOURS = (7, 17)   # lifts open about 8:30 to 4; count from 7 to see the line form
CROWD_SOURCES = [
    {"key": "last_mile", "name": "Traffic on the last mile into each base area (TomTom flow), weather-corrected", "status": "trial",
     "note": "Weight 1. Slowdown the pass shows in the other direction is taken off as weather; only live TomTom data counts"},
    {"key": "cameras", "name": "People counted in base-area webcams, against each mountain's own normal", "status": "trial",
     "note": "Weight 3, the lead signal. Counted in small tiles since Nov 28; provisional fixed scale until 3 days of counts"},
    {"key": "lifts", "name": "Lifts open, and each lift's state (open, on hold, closed) with holds and wind messages", "status": "trial",
     "note": "Raises the level when under 40% of lifts are open and other signals show people. Each lift's state comes from the resort feed and the app every 15 minutes; a change is logged as it happens (Nov 30)"},
    {"key": "waits", "name": "Lift wait times from the resort feeds and the Copper and Ikon Pass apps", "status": "trial",
     "note": "Weight 3. The resorts' public feeds carry no waits, so the crowd-sourced waits come from the SkiLynx-built Copper app (Copper) and Ikon Pass app (Winter Park, A-Basin, Eldora), 7 AM to 5 PM. Ian approved Nov 28 and asked for all four Nov 29"},
    {"key": "parking", "name": "Parking lot status and reservations left", "status": "trial",
     "note": "Weight 2. A-Basin lot status from its parking page; Copper, Winter Park and Eldora publish no lot status or reservations"},
]
LIVE_CONFIDENCE = 0.6
TOMTOM_HOURS["crowd"] = (6, 18)
TOMTOM_CAPS["crowd"] = 3000      # 4 points every 30 minutes, 6 AM to 6 PM: about 2,900 in a 31-day month


def crowd_level(ratio):
    """Slowdown on the last mile (travel time over free flow) as a 1 to 4 level."""
    if ratio is None:
        return None
    return 1 if ratio < 1.1 else 2 if ratio < 1.3 else 3 if ratio < 1.6 else 4


def log_crowd(state):
    key = os.environ.get("TOMTOM_API_KEY")
    if not key:
        return "no TomTom key"
    if not tomtom_budget(state, "crowd", len(CROWD_POINTS), gap_min=25):
        return "skipped (hours, cadence or budget)"
    rows = []
    for rk, P in CROWD_POINTS.items():
        lat, lon = P["point"]
        url = TOMTOM_FLOW.replace("/absolute/12/", f"/absolute/{P.get('zoom', 12)}/")
        j = tomtom_get(f"{url}?point={lat},{lon}&unit=mph&key={key}", key, f"crowd:{rk}")
        if not j or "flowSegmentData" not in j:
            continue
        d = j["flowSegmentData"]
        cur, free = d.get("currentTravelTime"), d.get("freeFlowTravelTime")
        ratio = round(cur / free, 2) if cur and free else None
        # Log the point on the matched road nearest the query, and how far it is, so a wrong road shows up.
        pts = d.get("coordinates", {}).get("coordinate") or []
        near = min(pts, key=lambda c: (c["latitude"] - lat) ** 2 + ((c["longitude"] - lon) * 0.77) ** 2) if pts else {}
        dist_m = round(((near.get("latitude", lat) - lat) ** 2 + ((near.get("longitude", lon) - lon) * 0.77) ** 2) ** 0.5 * 111000) if pts else ""
        detail = f"{d.get('frc', '')} nearest {near.get('latitude', '')},{near.get('longitude', '')} ({dist_m} m) speed {d.get('currentSpeed', '')}/{d.get('freeFlowSpeed', '')}"
        # TomTom: confidence above 0.6 means live probe data; below that the speed is a historical profile, so it
        # says nothing about today's crowd (Nov 28: A-Basin and Eldora read exactly free flow all morning).
        cf = d.get("confidence")
        detail += f" conf {cf}" if cf is not None else ""
        live = cf is None or cf > LIVE_CONFIDENCE
        if d.get("roadClosure"):
            detail += " closed"
        rows.append([NOW_ISO, rk, "last_mile", ratio, "ratio", crowd_level(ratio) if live else "", detail])
    append_rows("crowd", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], rows)
    return f"{len(rows)} rows"


# YouTube live cams (Nov 28, Ian approved): Winter Park's cams are YouTube streams embedded through camstreamer.
# YouTube's live thumbnail (maxresdefault_live.jpg, 1280x720) refreshes
# every 5 minutes (measured Nov 28, probe round 4), plenty for 15-minute runs. Video ids are looked up twice a day,
# since a restarted stream gets a new id; the snow stake cam is skipped.
YT_CAM_SOURCES = {
    "winterpark": {"camstreamer": ["8v334V7UDYwodQScLzh63Y6BaqoAQNmj5qhEjsjF", "FkuQtJjEJaLOpalZiTsiVrZUw5IG3fCjMS3Vcc8h",
                                   "c909b9be0f94f0d/S-50783", "e6H5OSc0NDBQR7KCR0zZnKCV0qqX1YF1b8egwy8x",
                                   "mXhcYGDptt4PPiSEJVwxPNmUZjj1CNAjSkrBdj3s"]},
}
# Eldora: its YouTube channel has no live streams (probe round 5), so no Eldora camera yet.
# Not crowd views (11 AM frames, Nov 29): the snow stake, the summit panorama and a snowmaking slope never show
# skiers. Kept: vyWAzJAWv4w (a run, counts skiers; a snow gun can read as one) and jGS0j-viJmM (run under the gondola).
# None of Winter Park's cams shows the base area or a lift line.
YT_SKIP = {"yj-5Q1vBMaA", "HfX4H3MSwXs", "Dt_WhmxV0yE"}
YT_REFRESH = timedelta(hours=12)


def _yt_ids_from(html):
    html = html.replace("\\/", "/")
    ids = re.findall(r"youtube(?:-nocookie)?\.com/(?:embed|live)/([A-Za-z0-9_-]{11})", html)
    ids += re.findall(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', html)
    out = []
    for i in ids:
        if i not in out and i not in YT_SKIP:
            out.append(i)
    return out


def youtube_cams(state):
    """{resort: [(key, name, url)]} for the YouTube cams, from ids cached in state and refreshed twice a day."""
    cache = state.setdefault("yt_cams", {})
    out = {}
    for rk, src in YT_CAM_SOURCES.items():
        c = cache.get(rk) or {}
        if not c.get("ids") or NOW_UTC - datetime.fromisoformat(c.get("at", "2000-01-01T00:00:00+00:00")) > YT_REFRESH:
            ids = []
            try:
                for e in src.get("camstreamer", []):
                    ids += [i for i in _yt_ids_from(fetch(f"https://camstreamer.com/embed/{e}", {"User-Agent": "Mozilla/5.0"}))[:1] if i not in ids]
                if src.get("channel"):
                    ids += [i for i in _yt_ids_from(fetch(f"https://www.youtube.com/channel/{src['channel']}/streams",
                                                          {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"}))[:8] if i not in ids]
            except Exception as ex:
                log_error(f"crowd_cam:{rk}:youtube_ids", str(ex)[:300])
            if ids:
                c = cache[rk] = {"ids": ids, "at": NOW_UTC.isoformat()}
        out[rk] = [(f"yt_{i}", f"YouTube live cam {i}", f"https://i.ytimg.com/vi/{i}/maxresdefault_live.jpg")
                   for i in c.get("ids") or [] if i not in YT_SKIP]
    return out


def log_crowd_cams(state):
    """Count people in each base-area webcam frame. Once a day (the 11 o'clock run) keep a small frame with the
    boxes drawn, so the counts can be checked by eye."""
    if not (CROWD_CAM_HOURS[0] <= NOW.hour < CROWD_CAM_HOURS[1]):
        return "outside camera hours"
    try:
        from PIL import Image, ImageDraw
        from crowd_count import count_people
    except ImportError as e:
        return f"counter not installed ({e.name})"
    import io
    import urllib.request
    model = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "yolov8n.onnx")
    rows = []
    all_cams = {rk: list(v) for rk, v in CROWD_CAMS.items()}
    for rk, v in youtube_cams(state).items():
        all_cams.setdefault(rk, []).extend(v)
    for rk, cams in all_cams.items():
        for key, name, url in cams:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "ski-logger (github.com/i70skibum/ski-logger)"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    img = Image.open(io.BytesIO(r.read())).convert("RGB")
                boxes = count_people(img, model)
            except Exception as e:
                log_error(f"crowd_cam:{rk}:{key}", str(e)[:300])
                continue
            rows.append([NOW_ISO, rk, f"camera:{key}", len(boxes), "people", "", f"{CAM_COUNTER} {img.size[0]}x{img.size[1]} {name}"])
            if NOW.hour == 11 and NOW.minute < 15:
                os.makedirs(os.path.join(DATA, "crowd", "frames"), exist_ok=True)
                d = ImageDraw.Draw(img)
                for b in boxes:
                    d.rectangle(b[:4], outline=(127, 209, 255), width=2)
                img.thumbnail((960, 960))
                img.save(os.path.join(DATA, "crowd", "frames", f"{rk}-{key}-{NOW.date().isoformat()}.jpg"), quality=70)
    append_rows("crowd", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], rows)
    return f"{len(rows)} frames counted"


def log_crowd_parking(state):
    """Lot status from resort parking pages, every 30 minutes from 6 AM to 6 PM."""
    if not (6 <= NOW.hour < 18):
        return "outside parking hours"
    last = state.get("parking_last")
    if last and (NOW - datetime.fromisoformat(last)).total_seconds() < 25 * 60:
        return "skipped (cadence)"
    import urllib.request
    rows = []
    for rk, url in PARKING_PAGES.items():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ski-logger (github.com/i70skibum/ski-logger)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                html = r.read().decode("utf-8", "replace")
            m = re.search(r'class=["\']boxes-container\s+([A-Za-z-]+)', html)
            if not m:
                log_error(f"parking:{rk}", "status element not found")
                continue
            word = m.group(1)
            rows.append([NOW_ISO, rk, "parking", word, "status", PARKING_LEVELS.get(word.lower(), ""), url])
        except Exception as e:
            log_error(f"parking:{rk}", str(e)[:300])
    state["parking_last"] = NOW_ISO
    append_rows("crowd", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], rows)
    return f"{len(rows)} lots"


# ---------------------------------------------------------------------------
# Lift waits and live lift status (Nov 28, Ian: use the app lift waits)
# ---------------------------------------------------------------------------
# Copper and Eldora (POWDR) publish every lift with status, wait_time, occupancy and capacity; Winter Park's
# Mtn Powder feed (the one Alterra's sites and the Ikon Pass app read) has WaitTime per lift and a soldOut flag.
# Found by probe round 4 on Nov 28 after the lifts closed, so the wait fields were empty; this logs whatever
# they carry from the next ski day on. Each run also gives a live open-lift count (the Worker's is twice a day).
LIFT_FEEDS = {
    "copper": ("powdr", "https://api.coppercolorado.com/api/v1/dor/drupal/lifts"),
    "eldora": ("powdr", "https://api.eldora.com/api/v1/dor/drupal/lifts"),
    "winterpark": ("mtnpowder", "https://mtnpowder.com/feed?resortId=5"),
    "abasin": ("mtnpowder", "https://mtnpowder.com/feed?resortId=93"),      # found by probe round 5
}
LIFT_WAIT_HOURS = (7, 17)
WAIT_LEVELS = (3, 7, 12)        # mean minutes across open lifts for Busy, Packed, Slammed

# App lift waits (Nov 29, Ian asked to find and record lift waits for all four). The resorts' public feeds carry no waits
# (checked with lifts running Nov 29). The waits live in the SkiLynx-built apps, which read crowd-sourced waits from
# SkiLynx's resort view (probe rounds 11 to 17): the Copper app's own view, and the Ikon Pass app's view, which lists
# every Ikon resort. Plain GETs, no keys or logins. Per lift: "wait_time" is the wait in seconds (Nov 30: every "0-2 min
# wait" read 10 to 118, every "2-5 min wait" 122 to 178) and "wait_time_string" the bucket the app shows ("..." or "Wait
# time not available" when there's none). Lift names come from the Ikon Pass app's bundled maps (data/skilynx_lifts.json).
# Copper uses the Copper app, the others the Ikon Pass app (it lists waits for A-Basin and Eldora too, though its own
# screens hide them).
SKILYNX_VIEWS = {
    "copper_app": "https://copper.app.skilynx.com/api/resorts/view/7e1dece8-530c-11e7-83b6-0077585292e4.json",
    "ikon": "https://ikonpass.app.skilynx.com/api/resorts/view/14a04e72-54eb-11e9-835a-9fac828513d2.json",
}
SKILYNX_RESORTS = {   # mountain -> (view, resort GUID in that view)
    "copper": ("copper_app", "fb7d25dc-ba6f-11e5-a3bd-8cd177ddee12"),
    "winterpark": ("ikon", "56f576a8-b308-45b9-9692-06a8fdc5e732"),
    "abasin": ("ikon", "56f6df89-c688-44d9-a43d-064dfdc5e732"),
    "eldora": ("ikon", "5cfb25f4-0c08-4571-9007-06b4fdc5e732"),
}
SKILYNX_APP = {"copper_app": "Copper app", "ikon": "Ikon Pass app"}
def _app_wait_minutes(text, secs=None):
    """A lift's wait in minutes: the exact seconds when the app shows a wait, else the shown text ('5-10 min' -> 7.5,
    '20+ min' -> 20, '< 2 min' -> 1, 'No wait' -> 0). '...' or 'Wait time not available' -> None."""
    t = str(text or "").strip().lower()
    if not t or t.startswith("...") or "not available" in t or t in ("--", "n/a", "closed"):
        return None
    try:
        if secs is not None and float(secs) > 0:
            return float(secs) / 60
    except (TypeError, ValueError):
        pass
    if "no wait" in t:
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)", t)
    if m:
        return (float(m.group(1)) + float(m.group(2))) / 2
    m = re.search(r"<\s*(\d+(?:\.\d+)?)", t)
    if m:
        return float(m.group(1)) / 2
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?::(\d{2}))?", t)
    if m:
        return float(m.group(1)) + (int(m.group(2)) / 60 if m.group(2) else 0)
    return None


def app_lift_waits():
    """{mountain: {"app", "lifts": [{"name", "status", "code", "text", "min"}], "show"}} from the SkiLynx views."""
    names = {}
    try:
        with open(os.path.join(DATA, "skilynx_lifts.json")) as f:
            nm = json.load(f)
        names = {**nm.get("copper_app", {}), **{g: n for v in nm.get("ikon", {}).values() for g, n in v.items()}}
    except (OSError, ValueError):
        pass
    views, out = {}, {}
    for key, url in SKILYNX_VIEWS.items():
        try:
            views[key] = (fetch_json(url, {"Accept": "application/json"}) or {}).get("info") or {}
            FEED_CACHE[url] = views[key]
        except Exception as e:
            log_error(f"app_waits:{key}", str(e)[:300])
    for rk, (key, guid) in SKILYNX_RESORTS.items():
        info = views.get(key)
        if not info:
            continue
        show = next((s.get("show_liftwaittime") for s in info.get("statuses") or [] if s.get("resort_guid") == guid), None)
        lifts = []
        for l in info.get("lift_info") or []:
            if l.get("resort_guid") != guid:
                continue
            secs = l.get("wait_time")
            lifts.append({"name": names.get(l.get("obj_guid")) or f"lift {str(l.get('obj_guid'))[:8]}", "status": l.get("status"),
                          "secs": secs, "text": str(l.get("wait_time_string") or "").strip(),
                          "min": _app_wait_minutes(l.get("wait_time_string"), secs),
                          "msg": str(l.get("message") or "").strip(), "sched": str(l.get("scheduled") or "").strip()})
        out[rk] = {"app": SKILYNX_APP[key], "lifts": lifts, "show": show}
    return out


def _wait_minutes(v):
    """'5', '5 min', '5:00', '<5', '10+' -> minutes; '', '--', None -> None."""
    s = str(v if v is not None else "").strip().lower()
    m = re.match(r"^[<>~]?\s*(\d+(?:\.\d+)?)(?::(\d{2}))?", s)
    if not m:
        return None
    return float(m.group(1)) + (int(m.group(2)) / 60 if m.group(2) else 0)


def _powdr_wait(x):
    """POWDR lift row -> wait in minutes. The feed's wait_time string is empty so far; POWDR's own site code (probe
    round 6, Nov 29) reads a waitTime object from the same feed, {waitTimeSecs|waitTimeSec} or {waitTimeMinutes}."""
    w = x.get("waitTime")
    if isinstance(w, dict):
        for k, div in (("waitTimeSecs", 60), ("waitTimeSec", 60), ("waitTimeMinutes", 1)):
            v = _wait_minutes(w.get(k))
            if v is not None:
                return v / div
    return _wait_minutes(x.get("wait_time"))


# Each lift's state (Nov 30, Ian: track lifts as they come online and go offline, and wind holds). The app's "status"
# codes, read off the Ikon Pass app's view next to the messages it shows (Nov 29): 1 open, 4 open (with "Open to
# Mid-Station Only"), 3 on hold (with "Delayed" and a restart time), 2 scheduled (the app's own label for the code after
# hold), 0 and 5 closed (5 is every lift at a resort after its lifts stop). "Windy Conditions" comes as a message on
# lifts that keep running. The resort's own feed decides open or closed when it lists the lift; the app adds holds,
# waits and messages. A row goes to the crowd log ("lift:<name>") only when a lift's state changes, plus every lift
# at the first run of the day, so the log holds each lift's day without a row per lift per run.
APP_OPEN, APP_HOLD, APP_SCHED = {1, 4}, {3}, {2}


def _lift_key(name):
    n = str(name or "").lower().replace("mtn", "mountain").replace("hi-", "high ")
    n = re.sub(r"\b(lift|express|the|chair|chairlift)\b", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def _match_lift(app_name, feed_keys):
    """The resort-feed lift an app lift is: same name once lift/express/the are dropped, else one name starting or
    ending with the other (the app's "Slingshot" and "Glide" are the feed's "Slingshot/Glide")."""
    k = _lift_key(app_name)
    if not k:
        return None
    if k in feed_keys:
        return k
    if len(k) >= 4:
        hits = [f for f in feed_keys if len(f) >= 4 and (f.startswith(k) or f.endswith(k) or k.startswith(f))]
        if len(hits) == 1:
            return hits[0]
    return None


def lift_states(feed, app):
    """Merge the resort feed's lifts ([{"name", "status"}]) with the app's ([{"name", "status", "min", "text", "msg",
    "sched"}]) into one list: {"name", "state" (open|hold|scheduled|closed), "wind", "msg", "wait", "text", "app",
    "feed", "app_names"}. Lifts only the app lists are kept when it shows them open or held."""
    out, keyed = [], {}
    for l in feed or []:
        k = _lift_key(l["name"])
        if k in keyed:
            continue
        keyed[k] = {"name": l["name"].strip(), "feed": l["status"], "app": None, "msg": "", "sched": "", "wait": None, "text": "", "app_names": []}
        out.append(keyed[k])
    for a in app or []:
        k = _match_lift(a["name"], keyed)
        x = keyed.get(k) if k else None
        if x is None:
            if a.get("status") not in APP_OPEN | APP_HOLD:
                continue
            x = keyed[_lift_key(a["name"]) or a["name"]] = {"name": a["name"], "feed": None, "app": None, "msg": "", "sched": "", "wait": None, "text": "", "app_names": []}
            out.append(x)
        x["app_names"].append(a["name"])
        if x["app"] is None or a.get("status") in APP_HOLD or (a.get("status") in APP_OPEN and x["app"] not in APP_HOLD):
            x["app"] = a.get("status")
        if a.get("msg"):
            x["msg"] = a["msg"]
        if a.get("sched"):
            x["sched"] = a["sched"]
        if a.get("min") is not None and (x["wait"] is None or a["min"] > x["wait"]):
            x["wait"], x["text"] = a["min"], a.get("text", "")
    for x in out:
        f, c, msg = str(x["feed"] or "").lower(), x["app"], x["msg"].lower()
        held = c in APP_HOLD or re.search(r"hold|delay", f) or re.search(r"hold|delay", msg)
        if held:
            st = "hold"
        elif f:
            st = "open" if f.startswith("open") and "school" not in f else "scheduled" if "sched" in f or c in APP_SCHED else "closed"
        else:
            st = "open" if c in APP_OPEN else "scheduled" if c in APP_SCHED else "closed"
        x["state"] = st
        x["wind"] = bool(re.search(r"wind", f + " " + msg))
        if st != "open":
            x["wait"], x["text"] = None, ""
    return out


FEED_CACHE = {}    # url -> parsed response this run, so later steps can reuse a download instead of repeating it


def log_lift_waits(state):
    if not (LIFT_WAIT_HOURS[0] <= NOW.hour < LIFT_WAIT_HOURS[1]):
        return "outside lift hours"
    rows, done, feeds = [], [], {}
    for rk, (kind, url) in LIFT_FEEDS.items():
        try:
            data = fetch_json(url, {"Accept": "application/json"})
            FEED_CACHE[url] = data
        except Exception as e:
            log_error(f"lift_waits:{rk}", str(e)[:300])
            continue
        lifts, extra = [], ""
        if kind == "powdr":
            for x in data if isinstance(data, list) else []:
                lifts.append({"name": x.get("name", ""), "status": str(x.get("status", "")).lower(), "wait": _powdr_wait(x),
                              "occ": x.get("occupancy"), "cap": x.get("capacity")})
        else:
            for a in data.get("MountainAreas") or []:
                for l in a.get("Lifts") or []:
                    if re.search(r"carpet|sled", str(l.get("LiftType", "")) + " " + str(l.get("Name", "")), re.I):
                        continue    # magic carpets and the Cirque sled are not in the resort's lift count
                    lifts.append({"name": l.get("Name", ""), "status": str(l.get("StatusEnglish", "")).lower(),
                                  "wait": l.get("WaitTime"), "wait_status": l.get("WaitTimeStatus")})
            sold = str((data.get("LayoutOptions") or {}).get("soldOut", "")).lower()
            extra = f"; tickets sold out {sold}" if sold in ("true", "false") else ""
            # Parking: the feed lists each lot (Winter Park's app advertises live lot status). Log anything beyond the
            # static name and position, and any lot alerts, so live lot data is captured if the feed carries it.
            lots = [{k: v for k, v in (lot or {}).items() if k not in ("Lat", "Lng", "SanityID")} for lot in data.get("ParkingLots") or []]
            live_lots = [l for l in lots if set(l) - {"Name", "NumberOfSpots"} or (l.get("NumberOfSpots") or 0) > 0]
            alerts = data.get("ParkingLotAlerts") or []
            if (live_lots or alerts) and NOW.minute < 15:
                rows.append([NOW_ISO, rk, "parking_feed", len(live_lots), "lots", "",
                             json.dumps({"lots": live_lots, "alerts": alerts}, separators=(",", ":"))[:1500]])
        feeds[rk] = lifts
        public = [l for l in lifts if l["status"].startswith("open") and "school" not in l["status"]]
        waits = [(l["name"], _wait_minutes(l["wait"])) for l in public]
        waits = [(n, m) for n, m in waits if m is not None]
        for n, m in waits:
            rows.append([NOW_ISO, rk, f"lift_wait:{n}", round(m, 1), "min", "", ""])
        for l in public:
            if str(l.get("occ") or "").strip() not in ("", "--"):
                rows.append([NOW_ISO, rk, f"lift_occupancy:{l['name']}", l["occ"], "raw", "", f"capacity {l.get('cap')}"])
            if str(l.get("wait_status") or "").strip() not in ("", "--"):
                rows.append([NOW_ISO, rk, f"lift_wait_status:{l['name']}", l["wait_status"], "raw", "", ""])
        rows.append([NOW_ISO, rk, "lifts_live", len(public), "open", "",
                     f"{len(public)} of {len(lifts)} open; {len(waits)} with a wait{extra}"])
        if waits:
            avg = sum(m for _, m in waits) / len(waits)
            top = max(waits, key=lambda w: w[1])
            b, p, s = WAIT_LEVELS
            rows.append([NOW_ISO, rk, "lift_waits", round(avg, 1), "min avg", 1 if avg < b else 2 if avg < p else 3 if avg < s else 4,
                         f"longest {top[1]:g} min at {top[0]}; {len(waits)} lifts"])
        done.append(f"{rk} {len(public)}/{len(lifts)} open, {len(waits)} waits")
    # The apps' crowd-sourced waits: every lift with a wait shown ("app_wait:<lift>", minutes from the exact seconds,
    # the shown bucket and the seconds in the detail), a per-mountain "app_feed" row so a quiet feed still shows it was read, and
    # "app_waits" (mean minutes, level) which the crowd level uses when the resort feed has no waits.
    apps = app_lift_waits()
    # Each lift's state now (for the Crowds tab) and a log row when it changes.
    today = NOW.date().isoformat()
    prev_all = state.setdefault("lift_state", {})
    lifts_now = state.setdefault("lifts_now", {})
    for rk in SKILYNX_RESORTS:
        if rk not in feeds and rk not in apps:
            continue
        merged = lift_states(feeds.get(rk), (apps.get(rk) or {}).get("lifts"))
        prev = prev_all.get(rk) or {}
        first = prev.get("_day") != today
        cur = {"_day": today}
        for x in merged:
            sig = x["state"] + ("+wind" if x["wind"] else "")
            cur[x["name"]] = sig
            if first or prev.get(x["name"]) != sig:
                rows.append([NOW_ISO, rk, f"lift:{x['name']}", x["state"], "state", "",
                             f"feed {x['feed'] or '-'}; app {'-' if x['app'] is None else x['app']}"
                             f"{'; ' + x['msg'] if x['msg'] else ''}{'; restart ' + x['sched'] if x['sched'] else ''}"])
        prev_all[rk] = cur
        lifts_now[rk] = {"at": NOW_ISO, "app": (apps.get(rk) or {}).get("app"), "feed": rk in feeds,
                         "lifts": [{k: x[k] for k in ("name", "state", "wind", "msg", "sched", "wait", "text", "app_names")} for x in merged]}
    for rk, a in apps.items():
        shown = {}
        for l in a["lifts"]:
            if l["min"] is None:
                continue
            prev = shown.get(l["name"])          # lifts drawn in two pieces share a name; keep the longer wait
            if prev is None or (l["min"] or 0) > (prev["min"] or 0):
                shown[l["name"]] = l
        for n, l in sorted(shown.items()):
            rows.append([NOW_ISO, rk, f"app_wait:{n}", "" if l["min"] is None else round(l["min"], 1), "min", "",
                         f"{l['text'] or '(no text)'}; {l['secs']} s; {a['app']}"])
        mins = [(n, l["min"]) for n, l in shown.items() if l["min"] is not None]
        rows.append([NOW_ISO, rk, "app_feed", len(shown), "lifts with a wait", "",
                     f"{len(a['lifts'])} lifts listed, {len(shown)} with a wait, {len(mins)} in minutes; {a['app']}"
                     f"{'' if a['show'] in (None, 1) else '; the app hides this mountain' + chr(39) + 's waits'}"])
        if mins:
            avg = sum(m for _, m in mins) / len(mins)
            top = max(mins, key=lambda w: w[1])
            b, p, s_ = WAIT_LEVELS
            rows.append([NOW_ISO, rk, "app_waits", round(avg, 1), "min avg", 1 if avg < b else 2 if avg < p else 3 if avg < s_ else 4,
                         f"longest {top[1]:.1f} min at {top[0]}; {len(mins)} lifts; {a['app']}"])
        done.append(f"{rk} app: {len(shown)} waits")
    append_rows("crowd", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], rows)
    return "; ".join(done)


# ---------------------------------------------------------------------------
# Crowd now (Nov 28): one level per mountain from every crowd signal
# ---------------------------------------------------------------------------
# Ian, Nov 28: last-mile traffic is a poor crowd measure on its own. Berthoud and Loveland get slow in snow
# whatever the resorts are doing, and three of the four last-mile points sit on through highways. So:
#   cameras lead (weight 3), scored against the mountain's own history once there are 3 days of counts;
#   parking counts next (weight 2, A-Basin only);
#   the last mile counts least (weight 1) and only after the weather is taken off: skier traffic runs one way
#     (up before noon, home after), so the slowdown the approach road shows in the OTHER direction is the
#     weather's share, and is subtracted;
#   few lifts open raises the level a little when the other signals show people.
CROWD_WEIGHTS = {"waits": 3, "cameras": 3, "parking": 2, "road": 1}   # waits listed first: they lead when both are in
CAM_NORMAL_DAYS, CAM_MIN_DAYS, CAM_MIN_READINGS = 28, 3, 60
CAM_LIFT_HOURS = (8.5, 16.0)               # the camera normal only uses counts while the lifts run
CAM_PROVISIONAL = (8, 20, 40)              # people per camera (mean of the two busiest) for Busy, Packed, Slammed
CAM_COUNTER = "tiles2"                     # same as crowd_count.COUNTER; kept here so this step runs without onnxruntime
APPROACH = {
    "winterpark": {"name": "Berthoud Pass", "route": "berthoud", "segments": ["empire>winterpark"]},
    "abasin": {"name": "Loveland Pass", "route": "pass", "segments": ["x216>abasin", "abasin>keystone"]},
    "copper": {"name": "I-70 Frisco to Copper", "speed": {"up": ["I70W045", "I70W046"], "down": ["I70E045", "I70E046"]}},
    # Eldora: the Eldora Ski Road dead-ends at the resort, so everything on it is skier traffic; no reference.
}


def _age_min(iso):
    try:
        return (NOW - datetime.fromisoformat(iso)).total_seconds() / 60
    except (TypeError, ValueError):
        return 1e9


def approach_slowdown(rk):
    """Slowdown on the road next to a mountain in each direction, as a share over an empty road:
    {"name", "up", "down", "at"}, or None when there is no fresh reading."""
    A = APPROACH.get(rk)
    if not A:
        return None
    months = [(NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"), NOW.strftime("%Y-%m")]
    out = {"name": A["name"]}
    if "route" in A:
        rows = [r for r in _read_csv_tail(f"route_segments/{months[1]}.csv", 8000)
                if r["route"] == A["route"] and r["segment"] in A["segments"]]
        for d, key in (("W", "up"), ("E", "down")):
            mine = [r for r in rows if r["dir"] == d and r["minutes"] and r["free_min"]]
            if not mine or _age_min(mine[-1]["snapshot_time"]) > 45:
                return None
            last = mine[-1]["snapshot_time"]
            mins = sum(float(r["minutes"]) for r in mine if r["snapshot_time"] == last)
            free = sum(float(r["free_min"]) for r in mine if r["snapshot_time"] == last)
            out[key], out["at"] = (max(0.0, mins / free - 1) if free else 0.0), last
        return out
    # CDOT speeds: an empty road is the 90th percentile of each segment's logged speeds over the last two months.
    segs = A["speed"]["up"] + A["speed"]["down"]
    rows = []
    for mo in months:
        rows += _read_csv_tail(f"speed/{mo}.csv", 3000)
    if not rows or _age_min(rows[-1]["snapshot_time"]) > 45:
        return None
    free = {}
    for s in segs:
        v = sorted(float(r[s]) for r in rows if r.get(s))
        if len(v) >= 20:
            free[s] = v[int(0.9 * (len(v) - 1))]
    cur = rows[-1]
    for key in ("up", "down"):
        ratios = [free[s] / float(cur[s]) for s in A["speed"][key] if s in free and cur.get(s) and float(cur[s]) > 0]
        if not ratios:
            return None
        out[key] = max(0.0, sum(ratios) / len(ratios) - 1)
    out["at"] = cur["snapshot_time"]
    return out


def _cam_runs(rows, rk):
    """Camera totals per run for one mountain, current counter only: [(time, total, cams, busiest_two_mean)]."""
    runs = {}
    for r in rows:
        if r["resort"] == rk and r["source"].startswith("camera:") and (r.get("detail") or "").startswith(CAM_COUNTER + " "):
            runs.setdefault(r["snapshot_time"], []).append(int(float(r["value"] or 0)))
    out = []
    for t, v in sorted(runs.items()):
        top = sorted(v, reverse=True)[:2]
        out.append((t, sum(v), len(v), sum(top) / len(top)))
    return out


def log_crowd_now(state):
    """One crowd level per mountain from cameras, parking, the weather-corrected last mile and lifts open.
    Writes a "combined" row to the crowd log and state["crowd_now"] for the dashboard."""
    # Only while the lifts can draw a crowd (7 AM to 4:30 PM; lifts run about 8:30 to 4). Later, traffic on the last
    # mile is people driving home, which read Winter Park as "Packed" at 5:46 PM on Nov 28. The page matches this window.
    if not (7 <= NOW.hour + NOW.minute / 60 < 16.5):
        return "outside crowd hours"
    months = [(NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"), NOW.strftime("%Y-%m")]
    rows = []
    for mo in months:
        rows += _read_csv_tail(f"crowd/{mo}.csv", 40000)
    status = (_read_json("resort_status.json", {}) or {}).get("resorts", {})
    skier_dir, other_dir = ("up", "down") if NOW.hour < 12 else ("down", "up")
    now_all, out_rows = {}, []
    for rk in ("copper", "winterpark", "abasin", "eldora"):
        sig = {}
        # Cameras
        runs = _cam_runs(rows, rk)
        if runs and _age_min(runs[-1][0]) <= 30:
            # The middle of the last three counts (45 min), so one frame lost to a snow squall or a camera that
            # swung away does not move the level (Nov 28: A-Basin read 46 at 12:45, then 2 at 1:00 in heavy snow).
            recent = [x for x in runs[-3:] if _age_min(x[0]) <= 45]
            mid = lambda v: sorted(v)[len(v) // 2]
            t, ncam = runs[-1][0], runs[-1][2]
            total, top2 = mid([x[1] for x in recent]), mid([x[3] for x in recent])
            cut = (NOW - timedelta(days=CAM_NORMAL_DAYS)).isoformat()
            hist = []
            for tt, tot, _, _ in runs[:-1]:
                lt = datetime.fromisoformat(tt)
                if tt >= cut and CAM_LIFT_HOURS[0] <= lt.hour + lt.minute / 60 < CAM_LIFT_HOURS[1]:
                    hist.append((lt.date(), tot))
            days = len({d for d, _ in hist})
            cam = {"n": total, "latest": runs[-1][1], "counts": len(recent), "cams": ncam, "at": t, "days": days}
            if days >= CAM_MIN_DAYS and len(hist) >= CAM_MIN_READINGS:
                vals = sorted(v for _, v in hist)
                pct = sum(1 for v in vals if v < total) / len(vals)
                cam.update(mode="normal", normal=vals[len(vals) // 2], pct=round(pct, 2),
                           level=1 if pct < 0.5 else 2 if pct < 0.75 else 3 if pct < 0.9 else 4)
            else:
                b, p, s = CAM_PROVISIONAL
                cam.update(mode="provisional", per_cam=round(top2, 1),
                           level=1 if top2 < b else 2 if top2 < p else 3 if top2 < s else 4)
            sig["cameras"] = cam
        # Parking (A-Basin's lot status)
        pk = [r for r in rows if r["resort"] == rk and r["source"] == "parking"]
        if pk and _age_min(pk[-1]["snapshot_time"]) <= 60 and pk[-1]["level"]:
            sig["parking"] = {"word": pk[-1]["value"], "level": int(pk[-1]["level"]), "at": pk[-1]["snapshot_time"]}
        # Last mile, live data only, with the weather's share taken off
        lm = [r for r in rows if r["resort"] == rk and r["source"] == "last_mile"]
        if lm and _age_min(lm[-1]["snapshot_time"]) <= 45 and lm[-1]["value"]:
            r = lm[-1]
            ratio = float(r["value"])
            m = re.search(r"conf ([\d.]+)", r.get("detail") or "")
            live = (float(m.group(1)) > LIVE_CONFIDENCE) if m else bool(r["level"])
            ap = approach_slowdown(rk)
            weather = ap[other_dir] if ap else 0.0
            corrected = max(0.0, (ratio - 1) - weather)
            road = {"ratio": ratio, "live": live, "corrected": round(1 + corrected, 2), "at": r["snapshot_time"],
                    "weather": bool(ap and min(ap["up"], ap["down"]) >= 0.10 and min(ap["up"], ap["down"]) >= 0.5 * max(ap["up"], ap["down"]))}
            if ap:
                road["ref"] = {"name": ap["name"], "up": round(ap["up"], 2), "down": round(ap["down"], 2)}
            if live:
                road["level"] = crowd_level(1 + corrected)
            sig["road"] = road
        # Lift waits (Copper, Eldora, Winter Park feeds)
        lw = [r for r in rows if r["resort"] == rk and r["source"] == "lift_waits"]
        if not (lw and _age_min(lw[-1]["snapshot_time"]) <= 30):     # the resort feed has none: the apps' waits
            lw = [r for r in rows if r["resort"] == rk and r["source"] == "app_waits"]
        if lw and _age_min(lw[-1]["snapshot_time"]) <= 30 and lw[-1]["level"]:
            sig["waits"] = {"avg": float(lw[-1]["value"]), "level": int(lw[-1]["level"]), "detail": lw[-1]["detail"], "at": lw[-1]["snapshot_time"]}
        # Lifts open: the live count from the lift feeds when fresh, else the Worker's twice-daily report
        live = [r for r in rows if r["resort"] == rk and r["source"] == "lifts_live"]
        mm = re.match(r"\s*(\d+)\s+of\s+(\d+)", live[-1]["detail"]) if live and _age_min(live[-1]["snapshot_time"]) <= 30 else None
        if not mm:
            st = status.get(rk) or {}
            mm = re.match(r"\s*(\d+)\s+of\s+(\d+)", str(st.get("lifts", "")))
        lifts = {"open": int(mm.group(1)), "total": int(mm.group(2))} if mm and int(mm.group(2)) else None
        # Combine
        parts = [(CROWD_WEIGHTS[k], sig[k]["level"]) for k in CROWD_WEIGHTS if k in sig and sig[k].get("level")]
        level, why = None, []
        if parts:
            raw = sum(w * l for w, l in parts) / sum(w for w, _ in parts)
            if lifts and raw >= 1.5:
                share = lifts["open"] / lifts["total"]
                bump = 0.5 if share < 0.25 else 0.25 if share < 0.4 else 0
                if bump:
                    raw += bump
                    why.append(f"{lifts['open']} of {lifts['total']} lifts")
            level = max(1, min(4, int(raw + 0.5)))
            lead = max((k for k in CROWD_WEIGHTS if k in sig and sig[k].get("level")), key=lambda k: CROWD_WEIGHTS[k])
            why.insert(0, {"waits": "lift waits", "cameras": "cameras", "parking": "parking", "road": "road"}[lead])
        if sig.get("road", {}).get("weather"):
            why.append(f"{sig['road']['ref']['name']} slow both ways (weather)")
        now_all[rk] = {"level": level, "at": NOW_ISO, "signals": sig, "lifts": lifts, "why": why}
        out_rows.append([NOW_ISO, rk, "combined", level if level else "", "level", level if level else "", "; ".join(why)])
    append_rows("crowd", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], out_rows)
    state["crowd_now"] = now_all
    return ", ".join(f"{k} {v['level']}" for k, v in now_all.items())


# ---------------------------------------------------------------------------
# dashboard.json (2.0): everything the page shows, in one small file
# ---------------------------------------------------------------------------
def _read_json(rel, default=None):
    try:
        with open(os.path.join(DATA, rel)) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _read_csv_tail(rel, n=4000):
    import csv
    try:
        with open(os.path.join(DATA, rel), newline="") as f:
            rows = list(csv.DictReader(f))
        return rows[-n:]
    except FileNotFoundError:
        return []


I70_BANDS = [("i25_golden", -105.14, -104.98, 266, 276), ("golden_us6", -105.19, -105.14, 260, 266), ("us6_floyd", -105.43, -105.19, 244, 260),
             ("floyd_idaho", -105.51, -105.43, 240, 244), ("idaho_empire", -105.66, -105.51, 232, 240), ("empire_georgetown", -105.71, -105.66, 228, 232),
             ("georgetown_216", -105.88, -105.71, 216, 228), ("x216_silverthorne", -106.07, -105.88, 205, 216), ("silverthorne_copper", -106.16, -106.07, 195, 205)]


def i70_stretches():
    """Latest delay on each I-70 stretch, each way: extra minutes over its normal speed, and that as a share
    of the stretch's normal time. Normal is the 85th-percentile speed this month (same as the corridor math)."""
    segs = []
    with open(os.path.join(DATA, "speed", "segments.csv")) as f:
        for r in csv.DictReader(f):
            if not r["route"].startswith("I70"):
                continue
            lon0, lon1 = float(r["start_lon"]), float(r["end_lon"])
            segs.append((r["segment_id"], "W" if r["route"].endswith("W") else "E", (lon0 + lon1) / 2,
                         miles(lon0, float(r["start_lat"]), lon1, float(r["end_lat"]))))
    rows = _read_csv_tail(f"speed/{NOW.strftime('%Y-%m')}.csv", 3000)
    if not rows:
        return {}
    last, out = rows[-1], {"at": rows[-1].get("snapshot_time")}
    for key, w, e, mp0, mp1 in I70_BANDS:
        out[key] = {"mp": [mp0, mp1]}
        for d in "WE":
            tot = norm = 0.0
            n = 0
            for sid, sd, mid, ln in segs:
                if sd != d or not (w <= mid <= e) or not last.get(sid):
                    continue
                v = sorted(float(r[sid]) for r in rows if r.get(sid))
                ref = max(45, min(65, v[int(len(v) * 0.85)] if len(v) >= 48 else 58))
                n += 1
                tot += max(0, ln / max(float(last[sid]), 3) - ln / ref) * 60
                norm += ln / ref * 60
            out[key][d] = {"delay_min": round(tot, 1), "norm_min": round(norm, 1), "pct": round(tot / norm, 3) if norm else None} if n else None
    return out


def build_dashboard(state):
    month = NOW.strftime("%Y-%m")
    rn = _read_json("routes_now.json", {}) or {}
    roads = {}
    for rk, r in (rn.get("routes") or {}).items():
        # TomTom's closure flag comes from the flow points, which stop at 8 PM: it only counts while it's fresh.
        pa = r.get("points_at")
        fresh = bool(pa) and NOW - datetime.fromisoformat(pa) <= timedelta(minutes=45)
        x = {"name": r.get("name"), "closed": bool(r.get("closed")) and fresh, "points_at": pa}
        for d in ("W", "E"):
            v = r.get(d)
            if v:
                x[d] = {k: v.get(k) for k in ("minutes", "free_min", "delay_min", "detour", "at", "derived") if k in v or k != "derived"}
                x[d]["segs"] = [{k: sg.get(k) for k in ("key", "name", "minutes", "free_min", "delay_min") if k in sg} for sg in (v.get("segs") or []) if isinstance(sg, dict)]
        roads[rk] = x
    # I-70: latest corridor delay each way (Copper to downtown), same math as the model.
    i70 = {}
    for t, w, e in corridor_delays():
        if t.date() == NOW.date():
            i70 = {"at": t.isoformat(), "W": None if w is None else round(w, 1), "E": None if e is None else round(e, 1)}
    # Each mountain's own drive at the latest reading, same math as its history (I-70 legs plus side road), and whether
    # COtrip has its way closed.
    mts_now, last_t = {}, None
    for t, k, d, v, shut, seen in mountain_delays():
        if t.date() != NOW.date():
            continue
        if t != last_t:
            mts_now, last_t = {"at": t.isoformat()}, t
        mts_now.setdefault(k, {})[d] = round(v, 1)
        if shut:
            mts_now[k]["c" + d] = True
        if seen:
            mts_now[k]["s" + d] = True
    # Snow: latest SNOTEL depth and the change over 24 hours; forecast: the newest 0-24 h NWS window.
    snow = {}
    for r in _read_csv_tail(f"snotel/{month}.csv", 6000):
        k = r["resort"]
        try:
            dep = float(r["depth_in"]) if r["depth_in"] else None
        except ValueError:
            dep = None
        s = snow.setdefault(k, {"series": []})
        s["series"].append((r["obs_time_mst"], dep, r.get("temp_f")))
    for k, s in snow.items():
        ser = [x for x in s.pop("series") if x[1] is not None]
        if ser:
            last = ser[-1]
            day_ago = [x for x in ser if x[0] <= (datetime.fromisoformat(last[0]) - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")]
            s.update({"obs": last[0], "depth_in": last[1], "temp_f": last[2],
                      "new24_in": max(0, last[1] - day_ago[-1][1]) if day_ago else None})
    fc = {}
    for r in _read_csv_tail(f"forecast/{month}.csv", 3000):
        if r.get("window") == "0-24h":
            fc[r["resort"]] = {k: r.get(k) for k in ("snapshot_time", "snow_in", "temp_min_f", "temp_max_f", "gust_max_mph")}
    # Crowd: the latest reading per mountain and source.
    crowd = {}
    for r in _read_csv_tail(f"crowd/{month}.csv", 2000):
        crowd.setdefault(r["resort"], {})[r["source"]] = {k: r.get(k) for k in ("snapshot_time", "value", "unit", "level", "detail")}
    # Model: the parts the page needs, plus one confidence number.
    m = _read_json("traffic_model.json", {}) or {}
    cov = m.get("coverage") or {}
    conf = round(sum(min(1, (c.get("n") or 0) / 6) for c in cov.values()) / len(cov), 3) if cov else 0
    model = {k: m.get(k) for k in ("updated", "first_day", "days_logged", "daily", "coverage", "key_windows", "conditions_seen",
                                   "holidays", "days", "day_types", "pass_blackouts", "graded", "slots", "generic",
                                   "mt_slots", "mt_generic", "mt_share", "crowd_coverage")}
    model["confidence"] = conf
    model["routes"] = {rk: {"first_day": r.get("first_day"), "coverage": r.get("coverage"), "days": r.get("days"), "generic": r.get("generic")} for rk, r in (m.get("routes") or {}).items()}
    daily = _read_json("daily_predictions.json", {}) or {}
    # Sources: when each last ran, and errors in the last 48 hours.
    cut = (NOW - timedelta(hours=48)).isoformat()
    errs = {}
    for r in _read_csv_tail(f"errors/{month}.csv", 3000):
        if r.get("time", "") >= cut:
            src = (r.get("source") or "").split(":")[0]
            errs[src] = errs.get(src, 0) + 1
    sources = {"last_run": NOW_ISO, "forecast": state.get("forecast_last"), "outlook": state.get("outlook_last"),
               "tomtom_flow": state.get("tomtom_flow_last"), "tomtom_routing": state.get("tomtom_routing_last"),
               "cameras": state.get("cameras_last"), "traffic_model": state.get("traffic_model_last"),
               "snotel": max((state.get("snotel_last") or {}).values(), default=None), "crowd": state.get("tomtom_crowd_last"),
               "tomtom_use": state.get("tomtom_use"), "tomtom_caps": TOMTOM_CAPS, "tomtom_hours": TOMTOM_HOURS, "errors_48h": errs, "crowd_sources": CROWD_SOURCES}
    # Files: this month's size for each logged folder, plus the top-level JSON.
    files = []
    for name in sorted(os.listdir(DATA)):
        p = os.path.join(DATA, name)
        if os.path.isdir(p):
            cur = [f for f in os.listdir(p) if f.startswith(month) and os.path.isfile(os.path.join(p, f))]
            if cur:
                files.append({"path": f"{name}/{cur[0]}", "bytes": os.path.getsize(os.path.join(p, cur[0]))})
        elif name.endswith(".json") and name != "dashboard.json":
            files.append({"path": name, "bytes": os.path.getsize(p)})
    events = [e for e in (state.get("events") or {}).values()
              if e.get("class") in ("roadClosures", "chainLaws") or re.search(r"road closed", e.get("title", ""), re.I)]
    events = [{k: e.get(k) for k in ("class", "route", "title", "began", "mp_start", "mp_end", "lat", "lon", "type", "why", "until")} for e in events]
    # Road conditions: the latest CDOT report for each segment (the log only records changes, so read back two months).
    conds = {}
    prev_month = (NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    for mo in (prev_month, month):
        for r in _read_csv_tail(f"road_conditions/{mo}.csv", 4000):
            conds[r["segment_id"]] = {"route": r["route"], "area": r["area"], "mp_start": r["start_mp"], "mp_end": r["end_mp"],
                                      "condition": r["condition"], "at": r["observed_at"]}
    try:
        stretches = i70_stretches()
    except Exception as e:
        log_error("dashboard:i70_stretches", str(e))
        stretches = {}
    # Latest flow-tile reading per stretch (Dec 11, Ian approved the Dec 7 recommendation): the page uses it where TomTom
    # routing has no reading in 45 min (overnight, and the off-direction of the ski-direction routes), drawn as an estimate,
    # and shows its closure flags beside COtrip's. Routing stays the drive times while it runs.
    tn = _read_json("tiles_now.json", {}) or {}
    tiles_now = {"at": tn.get("at"), "stretches": {k: {"delay_min": v.get("delay_min"), "covered": v.get("covered"), "closed_km": v.get("closed_km")}
                                                   for k, v in (tn.get("stretches") or {}).items()}}
    dash = {"updated": NOW_ISO, "today": NOW.date().isoformat(), "roads": roads, "tiles_now": tiles_now, "i70": i70, "mts_now": mts_now, "i70_stretches": stretches,
            "status": _read_json("resort_status.json", {}), "snow": snow, "forecast24": fc, "outlook": _read_json("outlook.json", {}),
            "recent": _read_json("recent.json", {}), "crowd": crowd, "crowd_now": state.get("crowd_now") or {}, "model": model, "daily_predictions": daily,
            "weekend_predictions": _read_json("traffic_predictions.json", {}), "goi70": goi70_dashboard(), "cam_picks": (_read_json("camera_health.json", {}) or {}).get("picks"), "events": events, "detour": state.get("detour") or {}, "conditions": list(conds.values()), "sources": sources, "files": files}
    with open(os.path.join(DATA, "dashboard.json"), "w") as f:
        json.dump(dash, f, separators=(",", ":"))
    return f"{os.path.getsize(os.path.join(DATA, 'dashboard.json')) // 1024} KB"


# ---------------------------------------------------------------------------
# Commute page data (Nov 30, 2026): what /ski-logger/commute/ reads. Built from the commute log alone
# (data/commute/), the school breaks in data/calendar.json, holidays worked out by rule, and home games from free
# schedule feeds. Nothing for the ski side reads any of it, and it reads nothing the ski side writes but the calendar.
#
# Trip times are the trip if you left at that moment: each section is read at the time you would reach it (its
# reading nearest that time, within a slot), so leaving at 7:45 counts US 36 as it was at about 7:55. A usual day is
# the median of typical workdays (Monday to Friday, not a holiday or school break), by weekday once there is one,
# else all weekdays pooled; smoothed over neighboring slots. No hand-set offsets: minutes are TomTom's (the speed
# limits with no stops) plus the measured delay.
COMMUTE_SLOT_MIN = 15
COMMUTE_WINDOWS = {"to_work": (20, 41), "to_home": (56, 79)}     # slots: 5:00 to 10:15 AM, 2:00 to 7:45 PM
COMMUTE_KEY_WINDOWS = {"to_work": (24, 40), "to_home": (60, 76)}  # 6 to 10 AM, 3 to 7 PM: a day counts when 80% is logged
COMMUTE_LATEST = {"to_home": 68}   # Dec 11 (Ian): he leaves work by 5:00 PM, so never advise heading home after it
COMMUTE_RUSH_MIN = 2.0          # a peak under 2 minutes of delay is no rush
COMMUTE_RUSH_SHARE = 0.5        # the rush is the stretch around the peak at half its delay or more
COMMUTE_NOWCAST_HOURS = 2.0     # today's gap from usual fades by exp(-hours ahead / 2), as on the ski side
COMMUTE_CONF_TARGET = 6         # typical days per weekday for full confidence, as on the ski side
COMMUTE_EVENTS_EVERY = timedelta(hours=12)
COMMUTE_EVENT_MIN_DAYS = 3      # an event kind's effect is shown once this many logged workdays had one
COMMUTE_GRADE_KEEP = 60         # graded days kept in data/commute_predictions.json (Dec 1, Ian: a model-accuracy gauge)
COMMUTE_GRADE_AVG = 10          # the headline average is over this many graded days
COMMUTE_SCHOOLS = ("Denver Public Schools", "Jeffco", "CU Boulder and Boulder Valley")   # breaks that count: along the route


def commute_holidays(y):
    """Workday holidays by rule for year y: {date: name}. Major ones only; Columbus Day, Veterans Day and Juneteenth
    are tagged but left typical, since most offices stay open."""
    from datetime import date

    def observed(d):
        return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d
    tg = nth_weekday(y, 11, 3, 4)
    major = {observed(date(y, 1, 1)): "New Year's Day", nth_weekday(y, 1, 0, 3): "MLK Day",
             nth_weekday(y, 2, 0, 3): "Presidents Day", nth_weekday(y, 5, 0, -1): "Memorial Day",
             observed(date(y, 7, 4)): "Independence Day", nth_weekday(y, 9, 0, 1): "Labor Day",
             tg: "Thanksgiving", tg + timedelta(days=1): "Day after Thanksgiving",
             date(y, 12, 24): "Christmas Eve", observed(date(y, 12, 25)): "Christmas", date(y, 12, 31): "New Year's Eve"}
    minor = {nth_weekday(y, 10, 0, 2): "Columbus / Indigenous Peoples' Day", observed(date(y, 11, 11)): "Veterans Day",
             observed(date(y, 6, 19)): "Juneteenth"}
    return major, minor


def commute_day(d, events_by_day):
    """Day type for the commute: weekend, holiday, break or typical, with its tags and events."""
    iso = d.isoformat()
    major, minor = commute_holidays(d.year)
    tags = []
    kind = "weekend" if d.weekday() >= 5 else "typical"
    if d in major:
        tags.append(major[d])
        kind = "holiday" if kind != "weekend" else kind
    if d in minor:
        tags.append(minor[d])
    who = [s["who"] for s in calendar().get("school_breaks", []) if s.get("who") in COMMUTE_SCHOOLS and in_ranges(iso, s["dates"])]
    if who:
        tags.append("School break: " + ", ".join(who))
        if kind == "typical":
            kind = "break"
    note = (calendar().get("commute_flags") or {}).get(iso)
    if note:
        tags.append(note)
        if kind == "typical":
            kind = "disrupted"
    return {"type": kind, "tags": tags, "events": events_by_day.get(iso, [])}


# Home games near the route, from free feeds with no key (probe-commute events1, Nov 30): the Rockies (MLB Stats API;
# Coors Field is on the route), the Avalanche (NHL web
# API) and Nuggets (ESPN) at Ball Arena, the Broncos at Empower Field (ESPN), CU Boulder football at Folsom Field
# and men's basketball at the CU Events Center (ESPN). The NBA's own schedule file answers 403 to the runner.
COMMUTE_ESPN = [("nuggets", "Nuggets", "basketball/nba/teams/den", "DEN", "Ball Arena"),
                ("broncos", "Broncos", "football/nfl/teams/den", "DEN", "Empower Field"),
                ("cu_football", "CU football", "football/college-football/teams/38", "COLO", "Folsom Field"),
                ("cu_mbb", "CU basketball", "basketball/mens-college-basketball/teams/38", "COLO", "CU Events Center")]
COMMUTE_EVENT_PLACE = {"rockies": "Coors Field", "avalanche": "Ball Arena", "nuggets": "Ball Arena",
                       "broncos": "Empower Field", "cu_football": "Folsom Field", "cu_mbb": "CU Events Center"}


def _ev(kind, team, start_utc, time_ok, opp, venue):
    t = datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(DENVER)
    return {"kind": kind, "team": team, "vs": opp, "venue": venue, "date": t.date().isoformat(),
            "start": t.isoformat() if time_ok else None}


def log_commute_events(state):
    """Home games for the commute forecast, refreshed every 12 hours into data/commute_events.json. Past games stay
    (they are how each kind's effect gets measured); a feed that fails keeps what it had."""
    last = state.get("commute_events_last")
    if last and NOW_UTC - datetime.fromisoformat(last) < COMMUTE_EVENTS_EVERY:
        return "not due"
    path = os.path.join(DATA, "commute_events.json")
    cur = _read_json("commute_events.json", {}) or {}
    by_kind = {}
    for e in cur.get("events", []):
        by_kind.setdefault(e["kind"], {})[(e["date"], e.get("vs"))] = e
    ok, failed = [], []
    hdr = {"Accept": "application/json"}
    y0, y1 = NOW.date().isoformat(), (NOW + timedelta(days=200)).date().isoformat()
    try:
        j = fetch_json(f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&teamId=115&startDate={y0}&endDate={y1}", hdr)
        for dd in j.get("dates", []):
            for g in dd.get("games", []):
                if (g.get("venue") or {}).get("id") != 19 or (g.get("gameType") not in ("R", "F", "D", "L", "W")):
                    continue   # Coors Field, regular season and playoffs
                tbd = (g.get("status") or {}).get("startTimeTBD")
                e = _ev("rockies", "Rockies", g["gameDate"], not tbd, g["teams"]["away"]["team"].get("name"), "Coors Field")
                by_kind.setdefault("rockies", {})[(e["date"], e["vs"])] = e
        ok.append("rockies")
    except Exception as e:
        failed.append(f"rockies: {short_err(e)}")
    try:
        y = NOW.year if NOW.month >= 7 else NOW.year - 1
        j = fetch_json(f"https://api-web.nhle.com/v1/club-schedule-season/COL/{y}{y + 1}", hdr)
        for g in j.get("games", []):
            if (g.get("homeTeam") or {}).get("abbrev") != "COL" or g.get("gameType") not in (2, 3):
                continue
            opp = ((g.get("awayTeam") or {}).get("placeName") or {}).get("default") or (g.get("awayTeam") or {}).get("abbrev")
            e = _ev("avalanche", "Avalanche", g["startTimeUTC"], g.get("gameScheduleState") == "OK", opp, "Ball Arena")
            by_kind.setdefault("avalanche", {})[(e["date"], e["vs"])] = e
        ok.append("avalanche")
    except Exception as e:
        failed.append(f"avalanche: {short_err(e)}")
    for kind, team, path_part, abbr, venue in COMMUTE_ESPN:
        try:
            j = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/{path_part}/schedule", hdr)
            for ev in j.get("events", []):
                c = (ev.get("competitions") or [{}])[0]
                home = [x for x in c.get("competitors", []) if x.get("homeAway") == "home"]
                away = [x for x in c.get("competitors", []) if x.get("homeAway") == "away"]
                if c.get("neutralSite") or not home or (home[0].get("team") or {}).get("abbreviation") != abbr:
                    continue
                e = _ev(kind, team, ev["date"], bool(ev.get("timeValid", c.get("timeValid"))),
                        (away[0].get("team") or {}).get("shortDisplayName") if away else None, venue)
                by_kind.setdefault(kind, {})[(e["date"], e["vs"])] = e
            ok.append(kind)
        except Exception as e:
            failed.append(f"{kind}: {short_err(e)}")
    if failed:
        log_error("commute:events", "; ".join(failed)[:380])
    keep_from = (NOW - timedelta(days=400)).date().isoformat()
    events = sorted((e for k in by_kind.values() for e in k.values() if e["date"] >= keep_from),
                    key=lambda e: (e["date"], e.get("start") or "", e["kind"]))
    out = {"updated": NOW_ISO, "feeds_ok": ok, "feeds_failed": [f.split(":")[0] for f in failed], "events": events}
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    state["commute_events_last"] = NOW_ISO
    return f"{len(events)} games from {len(ok)} feeds" + (f", {len(failed)} failed" if failed else "")


def _commute_rows():
    """The commute log of this month and last, as {(dir, slot datetime): {"t": time, "s": {section: delay},
    "free": {section: free}, "cov": covered}}, one reading per 15-minute slot (the latest)."""
    from datetime import date
    months = {NOW.strftime("%Y-%m"), (NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")}
    runs = {}
    for m in sorted(months):
        path = os.path.join(DATA, "commute", f"{m}.csv")
        if not os.path.exists(path):
            continue
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r["section"] == "total":
                    continue
                try:
                    t = datetime.fromisoformat(r["snapshot_time"]).astimezone(DENVER)
                    dl, fr = float(r["delay_min"]), float(r["free_min"])
                except (TypeError, ValueError):
                    continue
                q = int((t.hour * 60 + t.minute + COMMUTE_SLOT_MIN / 2) // COMMUTE_SLOT_MIN)
                slot = datetime(t.year, t.month, t.day, tzinfo=DENVER) + timedelta(minutes=q * COMMUTE_SLOT_MIN)
                k = (r["dir"], slot)
                cur = runs.get(k)
                if cur is None or t > cur["t"]:
                    cur = runs[k] = {"t": t, "s": {}, "free": {}, "cdot": None}
                elif t < cur["t"]:
                    continue
                cur["s"][r["section"]] = dl
                cur["free"][r["section"]] = fr
                if r["section"] == "i25" and r.get("cdot_min"):
                    try:
                        cur["cdot"] = [float(r["cdot_km"]), float(r["cdot_min"])]
                    except ValueError:
                        pass
    return runs


def _commute_trip(runs, dk, order, slot, latest):
    """Delay of the trip leaving at this slot, each section read when you'd reach it; None with no reading then."""
    r0 = runs.get((dk, slot))
    if not r0 or any(k not in r0["s"] for k in order):
        return None
    step = timedelta(minutes=COMMUTE_SLOT_MIN)
    at, total = 0.0, 0.0
    for k in order:
        reach = slot + timedelta(minutes=at)
        q = slot + step * round((reach - slot).total_seconds() / 60 / COMMUTE_SLOT_MIN)
        r = runs.get((dk, q))
        if (r is None or k not in r["s"]) and latest is not None and q > latest:
            r = runs.get((dk, latest))            # not logged yet: the latest reading stands in
        if r is None or k not in r["s"]:
            r = r0
        d = r["s"][k]
        total += d
        at += r0["free"].get(k, 0) + d
    return round(total, 2)


def _smooth(arr):
    out = []
    for i, v in enumerate(arr):
        if v is None:
            out.append(None)
            continue
        w = [(v, 2)] + [(arr[j], 1) for j in (i - 1, i + 1) if 0 <= j < len(arr) and arr[j] is not None]
        out.append(round(sum(a * b for a, b in w) / sum(b for _, b in w), 2))
    return out


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def commute_plan(series, dk):
    """Best time to leave from a day's delays (96 slots). To work: the latest slot before the rush (Ian's rule: beat
    the rush, never leave after it). Home: the first slot after it, or the last before it, never later than
    COMMUTE_LATEST (5:00 PM). Worst: the peak."""
    a, b = COMMUTE_WINDOWS[dk]
    pts = [(i, series[i]) for i in range(a, b) if i < len(series) and series[i] is not None]
    if not pts:
        return None
    pk, pv = max(pts, key=lambda x: x[1])
    out = {"worst": [pk, round(pv, 1)], "rush": None, "before": None, "after": None}
    if pv < COMMUTE_RUSH_MIN:
        return out
    thr = max(COMMUTE_RUSH_MIN, COMMUTE_RUSH_SHARE * pv)
    s0 = s1 = pk
    while s0 - 1 >= a and series[s0 - 1] is not None and series[s0 - 1] >= thr:
        s0 -= 1
    while s1 + 1 < b and series[s1 + 1] is not None and series[s1 + 1] >= thr:
        s1 += 1
    out["rush"] = [s0, s1]
    if s0 - 1 >= a:
        out["before"] = [s0 - 1, round(series[s0 - 1], 1) if series[s0 - 1] is not None else None]
    if s1 + 1 < b:
        out["after"] = [s1 + 1, round(series[s1 + 1], 1) if series[s1 + 1] is not None else None]
    cap = COMMUTE_LATEST.get(dk)
    if cap is not None:
        # Nothing after the latest time he'd leave: a quiet spell after it is dropped and "before the rush" is held
        # to it. Unless the quiet spell after the rush still comes by then, "least" is the time to go: the latest
        # slot up to the cap within a minute of the lowest delay there (latest, as on the ski side: no sooner than
        # it pays to). When the rush only starts after the cap, that is simply the cap.
        if out["after"] and out["after"][0] > cap:
            out["after"] = None
        if out["before"] and out["before"][0] > cap:
            out["before"] = [cap, round(series[cap], 1) if series[cap] is not None else None]
        if not out["after"]:
            opts = [(i, series[i]) for i in range(a, min(cap, b - 1) + 1) if series[i] is not None]
            if opts:
                lo = min(v for _, v in opts)
                i, v = max((x for x in opts if x[1] <= lo + 1.0), key=lambda x: x[0])
                out["least"] = [i, round(v, 1)]
    return out


def commute_grade(pred, trip, dk):
    """One saved forecast against the logged day: how far off the worst moment was (minutes of delay and minutes of
    clock), whether the logged worst fell inside the forecast rush (or both said no rush), and the average gap per
    slot over the window. None until the day is 80% logged in its key window."""
    a, b = COMMUTE_KEY_WINDOWS[dk]
    if sum(1 for i in range(a, b) if trip[i] is not None) < 0.8 * (b - a):
        return None
    act = commute_plan(trip, dk)
    pp = pred["plan"]
    if not act or not pp:
        return None
    w0, w1 = COMMUTE_WINDOWS[dk]
    gaps = [abs(pred["series"][i - w0] - trip[i]) for i in range(w0, w1)
            if i - w0 < len(pred["series"]) and pred["series"][i - w0] is not None and trip[i] is not None]
    if pp["rush"] is None:
        hit = act["rush"] is None
    else:
        hit = pp["rush"][0] - 1 <= act["worst"][0] <= pp["rush"][1] + 1     # within 15 minutes of the forecast rush
    return {"pred_worst": pp["worst"], "pred_rush": pp["rush"], "worst": act["worst"], "rush": act["rush"],
            "worst_off_min": round(abs(pp["worst"][1] - act["worst"][1]), 1),
            "time_off_min": abs(pp["worst"][0] - act["worst"][0]) * COMMUTE_SLOT_MIN,
            "mean_off_min": round(sum(gaps) / len(gaps), 1) if gaps else None, "hit": hit}


def commute_predictions(today, nslot_now, usual_plan_for, per_day):
    """Saved forecasts (data/commute_predictions.json): each workday's usual-day forecast, saved once on the last
    run before that direction's window opens (5 AM to work, 2 PM home), so it is never graded against a plan made
    after the fact. Earlier days are graded once logged. Returns the page's accuracy block."""
    P = _read_json("commute_predictions.json", None) or {"v": 1, "days": {}}
    key = today.isoformat()
    for dk, (w0, w1) in COMMUTE_WINDOWS.items():
        have = P["days"].get(key, {}).get(dk)
        if have or nslot_now is None or nslot_now >= w0 or today.weekday() >= 5:
            continue
        prof, basis = usual_plan_for(dk, today.weekday())
        if not prof:
            continue
        P["days"].setdefault(key, {})[dk] = {"made": NOW_ISO, "basis": basis, "plan": commute_plan(prof, dk),
                                             "series": [None if v is None else round(v, 2) for v in prof[w0:w1]]}
    for d, dd in P["days"].items():
        o = per_day.get(datetime.fromisoformat(d).date())
        for dk, pr in dd.items():
            if pr.get("grade") or not o or dk not in o["dirs"]:
                continue
            if d == key and (nslot_now is None or nslot_now < COMMUTE_KEY_WINDOWS[dk][1]):
                continue                              # today's window isn't over yet
            g = commute_grade(pr, o["dirs"][dk]["trip"], dk)
            if g:
                pr["grade"] = g
    P["days"] = dict(sorted(P["days"].items())[-COMMUTE_GRADE_KEEP:])
    with open(os.path.join(DATA, "commute_predictions.json"), "w") as f:
        json.dump(P, f, separators=(",", ":"))
    out = {}
    for dk in COMMUTE_WINDOWS:
        g = [(d, x[dk]["grade"]) for d, x in sorted(P["days"].items(), reverse=True) if dk in x and x[dk].get("grade")]
        last = g[:COMMUTE_GRADE_AVG]
        means = [x["mean_off_min"] for _, x in last if x["mean_off_min"] is not None]
        out[dk] = {"graded": len(g), "avg_of": len(last),
                   "mean_off_min": round(sum(means) / len(means), 1) if means else None,
                   "hits": sum(1 for _, x in last if x["hit"]),
                   "days": [{"date": d, **x} for d, x in g[:COMMUTE_GRADE_AVG]],
                   "pending": sorted(d for d, x in P["days"].items() if dk in x and not x[dk].get("grade"))[-3:]}
    return {"by_dir": out, "avg_over": COMMUTE_GRADE_AVG,
            "first_saved": min(P["days"]) if P["days"] else None}


def build_commute_page(state):
    """data/commute_dashboard.json (the page) and data/commute_days/YYYY-MM.json (History, one file a month)."""
    import math
    from datetime import date
    route = _read_json("commute_route.json", None)
    now = _read_json("commute_now.json", None)
    if not route or not now:
        return "no commute data yet"
    events = (_read_json("commute_events.json", {}) or {}).get("events", [])
    ev_day = {}
    for e in events:
        ev_day.setdefault(e["date"], []).append(e)
    runs = _commute_rows()
    order = {dk: [s["key"] for s in D["sections"]] for dk, D in route["dirs"].items()}
    latest = {dk: max((s for (d, s) in runs if d == dk), default=None) for dk in order}
    today = NOW.date()
    step = timedelta(minutes=COMMUTE_SLOT_MIN)
    days = {}
    for (dk, slot) in runs:
        days.setdefault(slot.date(), set()).add(dk)
    per_day = {}
    for d in sorted(days):
        base = datetime(d.year, d.month, d.day, tzinfo=DENVER)
        info = commute_day(d, ev_day)
        out = {"type": info["type"], "tags": info["tags"], "events": info["events"], "dirs": {}}
        for dk in order:
            trip, snap = [None] * 96, [None] * 96
            sec = {k: [None] * 96 for k in order[dk]}
            for i in range(96):
                slot = base + step * i
                r = runs.get((dk, slot))
                if not r:
                    continue
                snap[i] = round(sum(r["s"].values()), 2)
                for k in order[dk]:
                    if k in r["s"]:
                        sec[k][i] = r["s"][k]
                trip[i] = _commute_trip(runs, dk, order[dk], slot, latest[dk])
            a, b = COMMUTE_KEY_WINDOWS[dk]
            out["dirs"][dk] = {"trip": trip, "snap": snap, "sec": sec,
                               "covered": round(sum(1 for i in range(a, b) if trip[i] is not None) / (b - a), 2)}
        per_day[d] = out
    # Usual days: typical workdays before today, by weekday and pooled.
    usual = {}
    counts = {}
    for dk in order:
        by = {w: [] for w in range(5)}
        for d, o in per_day.items():
            if d >= today or o["type"] != "typical" or d.weekday() >= 5:
                continue
            by[d.weekday()].append(o["dirs"][dk])
        a, b = COMMUTE_KEY_WINDOWS[dk]
        counts[dk] = {str(w): sum(1 for x in by[w] if x["covered"] >= 0.8) for w in range(5)}
        prof = {}
        for w in range(5):
            if by[w]:
                prof[str(w)] = _smooth([_median([x["trip"][i] for x in by[w] if x["trip"][i] is not None]) if any(x["trip"][i] is not None for x in by[w]) else None for i in range(96)])
        pooled = [x for w in range(5) for x in by[w]]
        prof["all"] = _smooth([_median([x["trip"][i] for x in pooled if x["trip"][i] is not None]) if any(x["trip"][i] is not None for x in pooled) else None for i in range(96)]) if pooled else None
        usual[dk] = prof

    def profile(dk, w):
        # Dec 6: a weekday counts only once its planner window is mostly logged (Monday Nov 30 started at 10:45 AM,
        # so its morning was empty and Monday had no forecast to work); until then the pooled weekday stands in.
        p, (a, b) = usual[dk], COMMUTE_WINDOWS[dk]
        pw = p.get(str(w))
        if pw and sum(1 for i in range(a, b) if pw[i] is not None) >= 0.8 * (b - a):
            return pw, f"usual {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'][w]}"
        return (p.get("all"), "usual weekday") if p.get("all") else (None, None)
    # Today: logged trips, then the hours ahead from the usual day plus today's gap, fading.
    tinfo = per_day.get(today) or {"type": commute_day(today, ev_day)["type"], "tags": commute_day(today, ev_day)["tags"],
                                   "events": ev_day.get(today.isoformat(), []), "dirs": {}}
    tout = {"date": today.isoformat(), "type": tinfo["type"], "tags": tinfo["tags"], "events": tinfo["events"], "dirs": {}}
    for dk in order:
        dd = tinfo["dirs"].get(dk) or {"trip": [None] * 96, "snap": [None] * 96, "sec": {k: [None] * 96 for k in order[dk]}}
        prof, basis = profile(dk, today.weekday()) if today.weekday() < 5 else (None, None)
        nslot = None
        if latest[dk] is not None and latest[dk].date() == today:
            nslot = int((latest[dk] - datetime(today.year, today.month, today.day, tzinfo=DENVER)).total_seconds() // 60 // COMMUTE_SLOT_MIN)
        ahead = [None] * 96
        if prof and nslot is not None and dd["trip"][nslot] is not None and prof[nslot] is not None:
            gap = dd["trip"][nslot] - prof[nslot]
            for i in range(nslot + 1, 96):
                if prof[i] is not None:
                    ahead[i] = round(max(0.0, prof[i] + gap * math.exp(-((i - nslot) * COMMUTE_SLOT_MIN / 60) / COMMUTE_NOWCAST_HOURS)), 2)
        combined = [dd["trip"][i] if (nslot is not None and i <= nslot) else ahead[i] for i in range(96)]
        tout["dirs"][dk] = {"trip": dd["trip"], "snap": dd["snap"], "sec": dd["sec"], "ahead": ahead, "now_slot": nslot,
                            "basis": basis, "usual": prof, "plan": commute_plan(combined, dk),
                            "usual_plan": commute_plan(prof, dk) if prof else None}
    # Saved forecasts, graded once their day is logged (the accuracy gauge).
    nslot_now = int((NOW - datetime(today.year, today.month, today.day, tzinfo=DENVER)).total_seconds() // 60 // COMMUTE_SLOT_MIN)
    try:
        accuracy = commute_predictions(today, nslot_now, profile, per_day)
    except Exception as e:
        log_error("commute:grade", str(e))
        accuracy = None
    # Week ahead: the next five workdays.
    week, d = [], today
    while len(week) < 5:
        d += timedelta(days=1)
        if d.weekday() >= 5:
            continue
        info = commute_day(d, ev_day)
        w = {"date": d.isoformat(), "type": info["type"], "tags": info["tags"], "events": info["events"], "dirs": {}}
        for dk in order:
            prof, basis = profile(dk, d.weekday())
            w["dirs"][dk] = {"basis": basis, "days": counts[dk][str(d.weekday())] if basis and "weekday" not in basis else
                             sum(counts[dk].values()) if basis else 0,
                             "plan": commute_plan(prof, dk) if prof else None}
        week.append(w)
    # Coming up: holidays, school breaks and the next Rockies home opener, about four months out.
    coming, horizon = [], today + timedelta(days=125)
    for y in (today.year, today.year + 1):
        major, _ = commute_holidays(y)
        for hd, name in major.items():
            if today < hd <= horizon and hd.weekday() < 5:
                coming.append({"from": hd.isoformat(), "to": hd.isoformat(), "what": name, "kind": "holiday"})
    for s in calendar().get("school_breaks", []):
        if s.get("who") not in COMMUTE_SCHOOLS:
            continue
        for a, b in s["dates"]:
            if b >= today.isoformat() and a <= horizon.isoformat():
                coming.append({"from": a, "to": b, "what": f"{s['who']} break", "kind": "break"})
    rk = [e for e in events if e["kind"] == "rockies" and e["date"] > today.isoformat()]
    if rk and not any(e["kind"] == "rockies" and today.isoformat() >= e["date"] >= (today - timedelta(days=120)).isoformat() for e in events):
        coming.append({"from": rk[0]["date"], "to": rk[0]["date"], "what": f"Rockies home opener vs. {rk[0]['vs']}", "kind": "event"})
    coming.sort(key=lambda c: (c["from"], c["kind"]))
    # Event effects, once measured: the drive home in the two hours before the start, against the usual day.
    effects = {}
    for kind in COMMUTE_EVENT_PLACE:
        diffs = []
        for e in events:
            ed = date.fromisoformat(e["date"])
            o = per_day.get(ed)
            if e["kind"] != kind or not e.get("start") or not o or ed >= today or ed.weekday() >= 5 or o["type"] != "typical":
                continue
            st = datetime.fromisoformat(e["start"])
            s1 = (st.hour * 60 + st.minute) // COMMUTE_SLOT_MIN
            prof, _ = profile("to_home", ed.weekday())
            vals = [o["dirs"]["to_home"]["trip"][i] - prof[i] for i in range(max(0, s1 - 8), s1 + 1)
                    if prof and o["dirs"]["to_home"]["trip"][i] is not None and prof[i] is not None]
            if vals:
                diffs.append(max(vals))
        effects[kind] = {"days": len(diffs), "extra_min": round(_median(diffs), 1) if len(diffs) >= COMMUTE_EVENT_MIN_DAYS else None}
    # Per-day files for History.
    os.makedirs(os.path.join(DATA, "commute_days"), exist_ok=True)
    for m in sorted({d.strftime("%Y-%m") for d in per_day}):
        blob = {d.isoformat(): o for d, o in per_day.items() if d.strftime("%Y-%m") == m}
        with open(os.path.join(DATA, "commute_days", f"{m}.json"), "w") as f:
            json.dump({"v": 1, "days": blob}, f, separators=(",", ":"))   # no timestamp: a finished month never changes
    summary = []
    for d in sorted(per_day, reverse=True)[:45]:
        o = per_day[d]
        summary.append({"date": d.isoformat(), "type": o["type"], "tags": o["tags"],
                        "events": [{"team": e["team"], "start": e.get("start")} for e in o["events"]],
                        "dirs": {dk: {"plan": commute_plan(o["dirs"][dk]["trip"], dk), "covered": o["dirs"][dk]["covered"]} for dk in order}})
    dash = {"v": 1, "updated": NOW_ISO,
            "now": now,
            "route": {"home": route.get("home"), "work": route.get("work"),
                      "dirs": {dk: {"km": D["km"], "free_min": D["free_min"],
                                    "sections": [{k: s[k] for k in ("key", "name", "km", "free_min", "line")} for s in D["sections"]]}
                               for dk, D in route["dirs"].items()}},
            "today": tout, "week": week, "coming": coming, "days": summary,
            "usual": usual, "confidence": {"counts": counts, "target": COMMUTE_CONF_TARGET}, "accuracy": accuracy,
            "events": {"effects": effects, "min_days": COMMUTE_EVENT_MIN_DAYS,
                       "feeds": {k: (_read_json("commute_events.json", {}) or {}).get(k) for k in ("updated", "feeds_ok", "feeds_failed")},
                       "upcoming": [e for e in events if today.isoformat() <= e["date"] <= (today + timedelta(days=14)).isoformat()]},
            "logging_since": min(per_day).isoformat() if per_day else None,
            "files": ["commute/", "commute_now.json", "commute_route.json", "commute_days/", "commute_events.json", "commute_predictions.json", "commute_dashboard.json"]}
    with open(os.path.join(DATA, "commute_dashboard.json"), "w") as f:
        json.dump(dash, f, separators=(",", ":"))
    t = tout["dirs"]
    return ", ".join(f"{dk} now {t[dk]['trip'][t[dk]['now_slot']] if t[dk]['now_slot'] is not None else None} ({t[dk]['basis'] or 'no usual yet'})" for dk in order) + \
        f"; {len(per_day)} days, {sum(len(v) for v in ev_day.values())} games"


# ---------------------------------------------------------------------------
# crowds.json (Nov 30, Ian approved the Crowds tab): everything the Crowds tab shows, rebuilt every run
# ---------------------------------------------------------------------------
CROWD_PAGE_DAYS = 8          # days of hourly crowd for "today vs yesterday" and the pattern grid
CROWD_USUAL_MIN = 2          # same weekdays logged before "usual Monday" shows
CROWD_PAGE_HOURS = range(7, 17)
CAM_LABELS = {"yt_vyWAzJAWv4w": "Ski run cam (YouTube)", "yt_jGS0j-viJmM": "Run under the Gondola (YouTube)"}


def build_crowds_page(state):
    """data/crowds.json: per mountain the crowd call and its signals, every lift's state and waits today, holds,
    each camera's counts today with its latest boxed frame, the crowd by hour for the last 8 days, the usual by
    weekday once there are 2 of that weekday, and lifts open by day this season."""
    import statistics
    today = NOW.date()
    months = sorted({(NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"), NOW.strftime("%Y-%m")})
    rows = []
    for mo in months:
        rows += _read_csv_tail(f"crowd/{mo}.csv", 400000)
    if not rows:
        return "no crowd data yet"
    first_day = (today - timedelta(days=CROWD_PAGE_DAYS - 1)).isoformat()
    usual_from = (today - timedelta(days=56)).isoformat()
    tstr, hm = (lambda r: r["snapshot_time"]), (lambda r: r["snapshot_time"][11:16])
    lifts_now = state.get("lifts_now") or {}
    crowd_now = state.get("crowd_now") or {}
    frames_dir = os.path.join(DATA, "crowd", "frames")
    frames = sorted(os.listdir(frames_dir)) if os.path.isdir(frames_dir) else []
    # Lifts open by day: the Worker's twice-daily report, topped up by the live count.
    season = {}
    for mo in months:
        for r in _read_csv_tail(f"resort_status/{mo}.csv", 20000):
            m = re.match(r"\s*(\d+)\s+of\s+(\d+)", r.get("lifts") or "")
            if m:
                d, o, t = r["checked_at"][:10], int(m.group(1)), int(m.group(2))
                cur = season.setdefault(r["resort"], {}).get(d)
                if not cur or o > cur[0]:
                    season[r["resort"]][d] = [o, t]
    out = {"updated": NOW_ISO, "day": today.isoformat(), "weights": CROWD_WEIGHTS, "wait_levels": WAIT_LEVELS,
           "cam_provisional": CAM_PROVISIONAL, "sources": CROWD_SOURCES, "mountains": {}}
    for rk in ("copper", "winterpark", "abasin", "eldora"):
        mine = [r for r in rows if r["resort"] == rk]
        # Hourly: camera total (mean of the hour's runs), busiest combined level, mean lift wait.
        hourly = {}
        def slot(r):
            d, h = r["snapshot_time"][:10], int(r["snapshot_time"][11:13])
            return hourly.setdefault(d, {}).setdefault(h, {"cams": [], "level": [], "wait": []}) if h in CROWD_PAGE_HOURS else None
        for t, tot, _, _ in _cam_runs(mine, rk):
            s = slot({"snapshot_time": t})
            if s is not None:
                s["cams"].append(tot)
        waits_src = {}
        for r in mine:
            src = r["source"]
            if src == "combined" and r["level"]:
                s = slot(r)
                if s is not None:
                    s["level"].append(int(r["level"]))
            elif src in ("lift_waits", "app_waits") and r["value"]:
                waits_src.setdefault(r["snapshot_time"], {})[src] = float(r["value"])
        for t, v in waits_src.items():
            s = slot({"snapshot_time": t})
            if s is not None:
                s["wait"].append(v.get("lift_waits", v.get("app_waits")))
        def squash(h):
            return {"cams": round(sum(h["cams"]) / len(h["cams"])) if h["cams"] else None, "level": max(h["level"]) if h["level"] else None,
                    "wait": round(sum(h["wait"]) / len(h["wait"]), 1) if h["wait"] else None}
        days = {d: {str(h): squash(v) for h, v in sorted(hs.items())} for d, hs in sorted(hourly.items()) if d >= first_day}
        usual = {}
        for d, hs in hourly.items():
            if usual_from <= d < today.isoformat():
                dw = datetime.fromisoformat(d).weekday()
                for h, v in hs.items():
                    q = squash(v)
                    u = usual.setdefault(str(dw), {}).setdefault(str(h), {"cams": [], "level": [], "days": set()})
                    if q["cams"] is not None:
                        u["cams"].append(q["cams"])
                    if q["level"] is not None:
                        u["level"].append(q["level"])
                    u["days"].add(d)
        usual = {dw: {h: {"cams": round(statistics.median(u["cams"])) if u["cams"] else None,
                          "level": round(statistics.median(u["level"])) if u["level"] else None, "n": len(u["days"])}
                      for h, u in hs.items() if len(u["days"]) >= CROWD_USUAL_MIN}
                 for dw, hs in usual.items()}
        usual = {dw: hs for dw, hs in usual.items() if hs}
        # Cameras: today's counts, the latest boxed frame and what was counted in it.
        tod = today.isoformat()
        cams = {}
        for r in mine:
            if not r["source"].startswith("camera:") or not (r.get("detail") or "").startswith(CAM_COUNTER + " "):
                continue
            key, d = r["source"][7:], r["snapshot_time"][:10]
            c = cams.setdefault(key, {"key": key, "name": CAM_LABELS.get(key) or (r["detail"].split(" ", 2) + [""])[2] or key,
                                      "today": [], "recent_max": 0, "frame_counts": {}})
            n = int(float(r["value"] or 0))
            c["last"] = max(c.get("last", ""), d)
            if d == tod:
                c["today"].append([hm(r), n])
            elif d >= (today - timedelta(days=3)).isoformat():
                c["recent_max"] = max(c["recent_max"], n)
            if r["snapshot_time"][11:13] == "11" and int(r["snapshot_time"][14:16]) < 15:
                c["frame_counts"][d] = n
        cam_list = []
        for key, c in cams.items():
            if (key.startswith("yt_") and key[3:] in YT_SKIP) or c["last"] < (today - timedelta(days=2)).isoformat():
                continue      # cams dropped from the count, or not read for days
            fr = [f for f in frames if f.startswith(f"{rk}-{key}-") and f.endswith(".jpg")]
            fdate = fr[-1][len(f"{rk}-{key}-"):-4] if fr else None
            vals = [n for _, n in c["today"]]
            mins = lambda t: int(t[:2]) * 60 + int(t[3:5])
            latest = c["today"][-1] if c["today"] and NOW.hour * 60 + NOW.minute - mins(c["today"][-1][0]) <= 45 else None
            peak = max(c["today"], key=lambda x: x[1]) if c["today"] else None
            cam_list.append({"key": key, "name": c["name"], "now": latest[1] if latest else None, "at": latest[0] if latest else None,
                             "today": c["today"], "peak": peak, "frame": f"crowd/frames/{fr[-1]}" if fr else None, "frame_day": fdate,
                             "frame_count": c["frame_counts"].get(fdate) if fdate else None,
                             "empty": len(vals) >= 12 and max(vals) <= 1 and c["recent_max"] <= 2})
        cam_list.sort(key=lambda c: (c["empty"], -(c["peak"][1] if c["peak"] else 0)))
        # Lifts: state now, waits today, and the day's changes (holds and openings).
        LN = lifts_now.get(rk) or {}
        name_of = {a: x["name"] for x in LN.get("lifts") or [] for a in x.get("app_names") or []}
        waits_today, changes = {}, {}
        for r in mine:
            if r["snapshot_time"][:10] != tod:
                continue
            if r["source"].startswith(("app_wait:", "lift_wait:")) and r["value"]:
                n = name_of.get(r["source"].split(":", 1)[1], r["source"].split(":", 1)[1])
                ser = waits_today.setdefault(n, {})
                ser[hm(r)] = max(ser.get(hm(r), 0), float(r["value"]))
            elif r["source"].startswith("lift:"):
                changes.setdefault(r["source"][5:], []).append([hm(r), r["value"], r["detail"]])
        lifts = []
        for x in LN.get("lifts") or []:
            ch = changes.get(x["name"], [])
            holds, opened, start = [], None, None
            for i, (t, st, det) in enumerate(ch):
                if st == "hold" and start is None:
                    start = [t, "wind" if "wind" in det.lower() else "other"]
                elif st != "hold" and start is not None:
                    holds.append([start[0], t, start[1]])
                    start = None
                if st == "open" and i > 0 and ch[i - 1][1] != "open":
                    opened = t
            if start is not None:
                holds.append([start[0], None, start[1] if not x.get("wind") else "wind"])
            ser = sorted(waits_today.get(x["name"], {}).items())
            pk = max(ser, key=lambda s: s[1]) if ser else None
            lifts.append({"name": x["name"], "state": x["state"], "wind": x.get("wind"), "msg": x.get("msg") or "", "sched": x.get("sched") or "",
                          "wait": None if x.get("wait") is None else round(x["wait"], 1), "text": x.get("text") or "",
                          "waits": [[t, round(v, 1)] for t, v in ser], "peak": [round(pk[1], 1), pk[0]] if pk else None,
                          "holds": holds, "opened": opened})
        rank = {"hold": 0, "open": 1, "scheduled": 2, "closed": 3}
        lifts.sort(key=lambda l: (rank.get(l["state"], 4), -(l["wait"] if l["wait"] is not None else -1), l["name"]))
        se = season.get(rk) or {}
        cn = crowd_now.get(rk) or {}
        if cn.get("lifts"):
            o, t = cn["lifts"]["open"], cn["lifts"]["total"]
            if tod not in se:          # the lift report's count when it has today (same source as the other days)
                se[tod] = [o, t]
        out["mountains"][rk] = {"now": cn, "lifts": lifts, "lifts_at": LN.get("at"), "app": LN.get("app"), "cams": cam_list,
                                "days": days, "usual": usual, "season": sorted([d, *v] for d, v in se.items() if d >= f"{today.year if today.month >= 9 else today.year - 1}-10-01")}
    with open(os.path.join(DATA, "crowds.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return ", ".join(f"{k} {len(v['lifts'])} lifts {len(v['cams'])} cams {len(v['days'])} days" for k, v in out["mountains"].items())



# ---------------------------------------------------------------------------
# Other mountains (Dec 4, Ian): collect what free sources carry for the resorts the page doesn't show yet, so they
# have history when they're added. No TomTom, no CDOT requests beyond what already runs; one new request per run at
# most (Steamboat's Mtn Powder feed) plus two NWS listings an hour. Runs last, and each part fails on its own.
#   - Ikon Pass app (SkiLynx) view, already downloaded for the lift waits: lift status and waits for Steamboat and the
#     four Aspen Snowmass mountains, and every Colorado parking lot it lists. Names from data/skilynx_lifts.json
#     ("ikon_other", from each resort's map bundle on cdn.skilynx.com, probe-resorts round 3).
#   - Mtn Powder feed: Steamboat's lifts and waits; its resort snow report (and Winter Park's and A-Basin's, from the
#     feeds the lift-wait step already read), one row each time a report is updated.
#   - NWS forecast discussions from Grand Junction (Steamboat, Aspen, Crested Butte, Telluride, Sunlight,
#     Powderhorn) and Pueblo (Monarch, Wolf Creek, Cooper), saved like Boulder's.
#   - CDOT travel times off the I-70 corridor (CO 9, US 40, CO 82 and the other access roads), from the response
#     the CDOT step already fetched.
# Not reachable free: Vail Resorts pages (Breckenridge, Keystone, Vail, Beaver Creek, Crested Butte) answer the
# runner with a bot check or 403, and Liftie refuses it. Their lift counts still come twice a day where the Worker
# reads them (data/resort_status).
# ---------------------------------------------------------------------------
OTHER_IKON = {    # resort key, area name, SkiLynx resort GUID in the Ikon Pass app view
    "steamboat": [("Steamboat", "90152d1e-b978-11e5-a3bd-8cd177ddee12")],
    "aspen": [("Aspen Mountain", "0e5ed02c-6ba4-11e9-bf6f-bee43c80cd85"), ("Snowmass", "17bbd138-6ba4-11e9-bf6f-bee43c80cd85"),
              ("Aspen Highlands", "2134f9ec-6ba4-11e9-bf6f-bee43c80cd85"), ("Buttermilk", "2dbc2b04-6ba4-11e9-bf6f-bee43c80cd85")],
}
OTHER_MTNPOWDER = {"steamboat": "https://mtnpowder.com/feed?resortId=6"}
SNOW_REPORT_FEEDS = {"steamboat": "https://mtnpowder.com/feed?resortId=6", "winterpark": "https://mtnpowder.com/feed?resortId=5",
                     "abasin": "https://mtnpowder.com/feed?resortId=93"}
OTHER_AFD_OFFICES = ("GJT", "PUB")
CO_BOX = {"lat": (36.9, 41.1), "lon": (-109.1, -102.0)}


def log_other_resorts(state):
    t0, done = time.time(), []
    in_hours = LIFT_WAIT_HOURS[0] <= NOW.hour < LIFT_WAIT_HOURS[1]
    # Ikon Pass app view: reuse this run's download; no request of its own.
    try:
        info = FEED_CACHE.get(SKILYNX_VIEWS["ikon"])
        if info and in_hours:
            try:
                with open(os.path.join(DATA, "skilynx_lifts.json")) as f:
                    nm = json.load(f).get("ikon_other", {})
            except (OSError, ValueError):
                nm = {}
            names = {g: n for v in nm.values() for g, n in v.items()}
            stat = {x.get("resort_guid"): x for x in info.get("statuses") or []}
            rows, srows = [], []
            for rk, areas in OTHER_IKON.items():
                for area, guid in areas:
                    st = stat.get(guid) or {}
                    srows.append([NOW_ISO, rk, area, st.get("open_lifts"), st.get("total_lifts"), st.get("scheduled_lifts"),
                                  st.get("open_trails"), st.get("total_trails"), st.get("is_open"), st.get("show_liftwaittime")])
                    for l in info.get("lift_info") or []:
                        if l.get("resort_guid") != guid:
                            continue
                        secs = l.get("wait_time")
                        rows.append([NOW_ISO, rk, area, "ikon_app", names.get(l.get("obj_guid"), ""), l.get("obj_guid"), l.get("status"),
                                     secs, str(l.get("wait_time_string") or "").strip(),
                                     _app_wait_minutes(l.get("wait_time_string"), secs), str(l.get("message") or "").strip()[:120]])
            append_rows("other_lifts", ["snapshot_time", "resort", "area", "source", "lift", "lift_id", "status", "wait_secs",
                                        "wait_text", "wait_min", "message"], rows)
            append_rows("other_resort_status", ["snapshot_time", "resort", "area", "open_lifts", "total_lifts",
                                                 "scheduled_lifts", "open_trails", "total_trails", "is_open", "shows_waits"], srows)
            prow = []
            for lot in info.get("parking_lots") or []:
                la, lo = lot.get("gps_latitude"), lot.get("gps_longitude")
                if la is None or lo is None or not (CO_BOX["lat"][0] <= la <= CO_BOX["lat"][1] and CO_BOX["lon"][0] <= lo <= CO_BOX["lon"][1]):
                    continue
                prow.append([NOW_ISO, lot.get("guid"), str(lot.get("title") or "").strip(), la, lo, lot.get("is_closed"),
                             lot.get("no_capacity"), lot.get("occupied_percentage"), str(lot.get("message") or "").strip()[:120]])
            append_rows("parking_lots", ["snapshot_time", "lot_id", "lot", "lat", "lon", "closed", "no_capacity",
                                         "occupied_pct", "message"], prow)
            done.append(f"ikon {len(rows)} lifts, {len(prow)} lots")
    except Exception as e:
        log_error("other_resorts:ikon", f"{e} | {traceback.format_exc(limit=2)}")
    # Mtn Powder: Steamboat's lifts every run in lift hours; any feed's snow report hourly otherwise.
    try:
        last = state.setdefault("other_resorts", {})
        rows = []
        for rk, url in SNOW_REPORT_FEEDS.items():
            if time.time() - t0 > 40:
                break
            data = FEED_CACHE.get(url)
            due = in_hours or not last.get(f"feed_{rk}") or NOW_UTC - datetime.fromisoformat(last[f"feed_{rk}"]) >= timedelta(hours=1)
            if data is None and rk in OTHER_MTNPOWDER and due:
                data = fetch_json(url, {"Accept": "application/json"}, retries=1)
                last[f"feed_{rk}"] = NOW_UTC.isoformat()
            if not isinstance(data, dict):
                continue
            if rk in OTHER_MTNPOWDER and in_hours:
                for a in data.get("MountainAreas") or []:
                    for l in a.get("Lifts") or []:
                        rows.append([NOW_ISO, rk, a.get("Name", ""), "mtnpowder", l.get("Name", ""), l.get("Id"),
                                     l.get("StatusEnglish") or l.get("Status"), "", str(l.get("WaitTimeString") or "").strip(),
                                     l.get("WaitTime"), str(l.get("WaitTimeStatus") or "")[:40]])
            sr = data.get("SnowReport") or {}
            if sr.get("LastUpdate") and sr.get("LastUpdate") != last.get(f"snow_{rk}"):
                def area(k):
                    v = sr.get(k) or {}
                    return json.dumps({x: v.get(x) for x in v if re.search(r"In$|Inches|Base|24|48|72|Overnight|Temp", x)}, separators=(",", ":"))[:400]
                append_rows("resort_snow_reports", ["report_time", "resort", "base_conditions", "base_range_in", "storm_total_in",
                                                    "season_total_in", "open_lifts", "total_lifts", "open_trails", "total_trails",
                                                    "open_acres", "total_acres", "groomed_trails", "base_area", "mid_area",
                                                    "summit_area", "logged_at"],
                            [[sr.get("LastUpdate"), rk, sr.get("BaseConditions"), sr.get("SnowBaseRangeIn"), sr.get("StormTotalIn"),
                              sr.get("SeasonTotalIn"), sr.get("TotalOpenLifts"), sr.get("TotalLifts"), sr.get("TotalOpenTrails"),
                              sr.get("TotalTrails"), sr.get("OpenTerrainAcres"), sr.get("TotalTerrainAcres"), sr.get("GroomedTrails"),
                              area("BaseArea"), area("MidMountainArea"), area("SummitArea"), NOW_ISO]])
                last[f"snow_{rk}"] = sr.get("LastUpdate")
                path = os.path.join(DATA, "resort_snow_reports", "text", f"{rk}_{NOW.strftime('%Y%m%dT%H%M')}.html")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(str(sr.get("Report") or ""))
        append_rows("other_lifts", ["snapshot_time", "resort", "area", "source", "lift", "lift_id", "status", "wait_secs",
                                    "wait_text", "wait_min", "message"], rows)
        done.append(f"mtnpowder {len(rows)} lifts")
    except Exception as e:
        log_error("other_resorts:mtnpowder", f"{e} | {traceback.format_exc(limit=2)}")
    # NWS forecast discussions for the western and southern mountains, checked once an hour.
    try:
        last = state.setdefault("other_resorts", {})
        if not last.get("afd_checked") or NOW_UTC - datetime.fromisoformat(last["afd_checked"]) >= timedelta(hours=1):
            n = 0
            for off in OTHER_AFD_OFFICES:
                if time.time() - t0 > 45:
                    break
                graph = fetch_json(f"{NWS_BASE}/products/types/AFD/locations/{off}", NWS_HEADERS, retries=1).get("@graph", [])
                if not graph or graph[0]["id"] == last.get(f"afd_{off}"):
                    continue
                prod = fetch_json(f"{NWS_BASE}/products/{graph[0]['id']}", NWS_HEADERS, retries=1)
                issued = datetime.fromisoformat(prod["issuanceTime"]).astimezone(DENVER)
                path = os.path.join(DATA, "afd", issued.strftime("%Y-%m"), f"{off}_{issued.strftime('%Y%m%dT%H%M')}.txt")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(prod.get("productText", ""))
                last[f"afd_{off}"] = graph[0]["id"]
                n += 1
            last["afd_checked"] = NOW_UTC.isoformat()
            done.append(f"afd {n}")
    except Exception as e:
        log_error("other_resorts:afd", str(e)[:300])
    # CDOT travel times off the I-70 corridor, from the response the CDOT step already has.
    try:
        rows = []
        for f in CDOT_RAW.get("destinations") or []:
            p = f.get("properties") or f
            parts = p.get("segmentParts") or [{}]
            route = parts[0].get("route", "")
            mps = [parts[0].get("startMarker"), parts[-1].get("endMarker")]
            if not p.get("travelTime") or norm_route(route) not in ROUTES:
                continue
            if norm_route(route).startswith("I70") and corridor_markers_ok(route, mps):
                continue    # already in data/travel
            rows.append([NOW_ISO, p.get("id", ""), p.get("name", ""), route, mps[0], mps[1], p["travelTime"], p.get("lastUpdated", "")])
        append_rows("travel_other", ["snapshot_time", "id", "name", "route", "start_mp", "end_mp", "travel_time", "cdot_updated"], rows)
        done.append(f"travel {len(rows)}")
    except Exception as e:
        log_error("other_resorts:travel", str(e)[:300])
    return ", ".join(done) or "nothing due"


# ---------------------------------------------------------------------------
# Crowd cameras at the other mountains (Dec 5, Ian: crowd estimates for the Epic and independent resorts). People
# counted the same way as the main four (YOLOv8n, crowd_count.py), into data/crowd_other so nothing on the page or
# in the main crowd model changes. Plain stills only: Brownrice snapshots (Vail Resorts, Purgatory, Monarch),
# Loveland's own camera server, Telluride's village cam and Echo's YouTube stream. Each run counts the cams that
# have waited longest until 70 seconds are used, so the run stays short; 4K frames take about 13 s each.
# Not found as plain stills: Steamboat and Aspen Snowmass (scripted players), Wolf Creek, Cooper, Powderhorn,
# Granby Ranch, Sunlight (mountain views only). Epic lift waits: the My Epic app's are not on any public page.
# ---------------------------------------------------------------------------
BROWNRICE_SNAP = "https://player.brownrice.com/snapshot/"
OTHER_CROWD_CAMS = {    # Dec 5 by eye: kept the cams whose 11 AM frames show people being counted (see the comment below for drops)
    "keystone": [("river_run", "River Run base", BROWNRICE_SNAP + "keystoneriverrun"), ("dercum", "Dercum Mountain", BROWNRICE_SNAP + "keystonedercum")],
    "beavercreek": [("village", "Beaver Creek Village", BROWNRICE_SNAP + "bcvillage"), ("spruce_saddle", "Spruce Saddle", BROWNRICE_SNAP + "bcspruce"),
                    ("finish_area", "Base area by the race finish", "ots:beaver-creek:25575")],
    "crestedbutte": [("base", "Base area, above the Butte 66 deck", BROWNRICE_SNAP + "Crestedbuttebase"),
                     ("paradise", "Paradise Warming House, bottom of Paradise Express", BROWNRICE_SNAP + "Crestedbuttewarm")],
    "loveland": [("basin_deck", "Loveland Basin base deck", "https://cams.skiloveland.com/lsacams/basindeck/basindeck.jpg"),
                 ("valley_deck", "Loveland Valley base deck", "https://cams.skiloveland.com/lsacams/valleydeck/valleydeck.jpg"),
                 ("chets", "Top of Chet's Dream", "https://cams.skiloveland.com/lsacams/chetstop/chetstop.jpg")],
    "purgatory": [("plaza", "Purgatory Village Plaza", BROWNRICE_SNAP + "purgatoryplaza"), ("paradise", "Paradise", BROWNRICE_SNAP + "purgatoryparadise")],
    "monarch": [("garfield", "Garfield", BROWNRICE_SNAP + "skimonarchgarfield"), ("sundeck", "Sundeck", BROWNRICE_SNAP + "skimonarchsundeck")],
    # Added Dec 6 after a second sweep (OnTheSnow's cam pages, Steamboat's YouTube streams, Telluride's ipcamlive cams)
    "breckenridge": [("peak8_base", "Peak 8 base area", "ots:breckenridge:739")],
    "steamboat": [("gondola_square", "Gondola Square", "https://i.ytimg.com/vi/2UJDLWcSADk/maxresdefault_live.jpg"),
                  ("base", "Base area, Christie Peak Express", "https://i.ytimg.com/vi/nfTQNv3jdSQ/maxresdefault_live.jpg")],
    "telluride": [("plaza", "Plaza cam", "https://g1.ipcamlive.com/player/snapshot.php?alias=plazacam")],
}
OTHER_CAM_UPSCALE = {"breckenridge:peak8_base": 2}   # 480x270 source: people are too small for the counter at 1x
OTS_CAM_MAX_AGE = timedelta(minutes=90)
# Dropped Dec 5 after the first day's frames: Breckenridge Peaks 7, 8, 9 and Vail Eagle's Nest (scenic views, no one
# in frame), Keystone Lakeside (village lake), Crested Butte Umbrella Bar and Loveland Lift 9 (no one all morning),
# Telluride village cam (netcam.jpg is a stale night frame) and Echo's YouTube stream (shows only the Echo logo).
OTHER_YT_PAGES = {}   # e.g. {"echo": "https://echomtn.com/mountain-conditions"}: a page that embeds a live stream's YouTube id
OTHER_CAM_BUDGET_S = 70


def log_other_crowd_cams(state):
    if not (CROWD_CAM_HOURS[0] <= NOW.hour < CROWD_CAM_HOURS[1]):
        return "outside camera hours"
    try:
        from PIL import Image, ImageDraw
        from crowd_count import count_people
    except ImportError as e:
        return f"counter not installed ({e.name})"
    import io
    t0 = time.time()
    st = state.setdefault("other_cams", {})
    cams = [(rk, k, n, u) for rk, v in OTHER_CROWD_CAMS.items() for k, n, u in v]
    yt = st.setdefault("yt", {})
    for rk, page in OTHER_YT_PAGES.items():
        c = yt.get(rk) or {}
        if not c.get("id") or NOW_UTC - datetime.fromisoformat(c.get("at", "2000-01-01T00:00:00+00:00")) > YT_REFRESH:
            try:
                ids = _yt_ids_from(fetch(page, {"User-Agent": "Mozilla/5.0"}, retries=1))
                if ids:
                    c = yt[rk] = {"id": ids[0], "at": NOW_UTC.isoformat()}
            except Exception as ex:
                log_error(f"other_cam:{rk}:youtube_id", str(ex)[:200])
        if c.get("id"):
            cams.append((rk, "youtube", "YouTube live cam", f"https://i.ytimg.com/vi/{c['id']}/maxresdefault_live.jpg"))
    last = st.setdefault("last", {})
    seen = st.setdefault("hash", {})
    cams.sort(key=lambda c: last.get(f"{c[0]}:{c[1]}", ""))      # longest wait first
    ots_pages = {}

    def resolve(url):
        if not url.startswith("ots:"):
            return url
        _, slug, cid = url.split(":")
        if slug not in ots_pages:
            ots_pages[slug] = fetch(f"https://www.onthesnow.com/colorado/{slug}/webcams", {"User-Agent": "Mozilla/5.0"}, retries=1)
        hits = re.findall(rf"ots-webcams\.s3\.amazonaws\.com/(\d+)/{cid}/(\d{{4}}-\d\d-\d\d_\d{{4}})/xl\.jpg", ots_pages[slug])
        if not hits:
            raise ValueError("cam not on the OnTheSnow page")
        rid, ts = max(hits, key=lambda h: h[1])
        if NOW_UTC - datetime.strptime(ts, "%Y-%m-%d_%H%M").replace(tzinfo=timezone.utc) > OTS_CAM_MAX_AGE:
            raise ValueError(f"stale OnTheSnow frame {ts}")
        return f"https://ots-webcams.s3.amazonaws.com/{rid}/{cid}/{ts}/xl.jpg"
    model = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "yolov8n.onnx")
    rows, done = [], 0
    for rk, key, name, url in cams:
        if time.time() - t0 > OTHER_CAM_BUDGET_S:
            break
        try:
            req = urllib.request.Request(resolve(url), headers={"User-Agent": "ski-logger (github.com/i70skibum/ski-logger)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
            h = hashlib.md5(raw).hexdigest()
            if seen.get(f"{rk}:{key}") == h:          # same picture as last time: the cam is frozen, don't count it again
                last[f"{rk}:{key}"] = NOW_UTC.isoformat()
                continue
            seen[f"{rk}:{key}"] = h
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            up = OTHER_CAM_UPSCALE.get(f"{rk}:{key}")
            if up:
                img = img.resize((img.width * up, img.height * up), Image.LANCZOS)
            boxes = count_people(img, model)
        except Exception as e:
            log_error(f"other_cam:{rk}:{key}", str(e)[:200])
            last[f"{rk}:{key}"] = NOW_UTC.isoformat()
            continue
        last[f"{rk}:{key}"] = NOW_UTC.isoformat()
        done += 1
        rows.append([NOW_ISO, rk, f"camera:{key}", len(boxes), "people", "", f"{CAM_COUNTER} {img.size[0]}x{img.size[1]} {name}"])
        if NOW.hour == 11 and not os.path.exists(os.path.join(DATA, "crowd_other", "frames", f"{rk}-{key}-{NOW.date().isoformat()}.jpg")):
            os.makedirs(os.path.join(DATA, "crowd_other", "frames"), exist_ok=True)
            d = ImageDraw.Draw(img)
            for b in boxes:
                d.rectangle(b[:4], outline=(127, 209, 255), width=3)
            img.thumbnail((960, 960))
            img.save(os.path.join(DATA, "crowd_other", "frames", f"{rk}-{key}-{NOW.date().isoformat()}.jpg"), quality=70)
    append_rows("crowd_other", ["snapshot_time", "resort", "source", "value", "unit", "level", "detail"], rows)
    return f"{done} of {len(cams)} cams counted in {time.time() - t0:.0f}s"


def main():
    state = load_state()
    STATE_REF.clear()
    STATE_REF.update(state)
    state = STATE_REF
    jobs = [("snotel", log_snotel), ("forecast", log_forecast), ("afd", log_afd),
            ("events", log_events), ("cdot", log_cdot), ("resort_status", log_resort_status),
            ("routes", log_routes), ("tiles", log_tiles), ("detour", log_detour), ("plows", log_plows), ("cameras", log_cameras), ("camera_health", log_camera_health), ("outlook", log_outlook), ("traffic_model", log_traffic_model), ("recent", log_recent),
            ("crowd", log_crowd), ("crowd_cams", log_crowd_cams), ("crowd_parking", log_crowd_parking), ("lift_waits", log_lift_waits), ("crowd_now", log_crowd_now), ("daily_predictions", log_daily_predictions), ("goi70", log_goi70), ("dashboard", build_dashboard), ("crowds_page", build_crowds_page),
            ("commute_events", log_commute_events), ("commute_page", build_commute_page), ("other_resorts", log_other_resorts),
            ("other_crowd_cams", log_other_crowd_cams)]
    for name, fn in jobs:
        try:
            print(f"{name}: {fn(state)}")
        except Exception as e:
            log_error(name, f"{e} | {traceback.format_exc(limit=2)}")
    state["last_run"] = NOW_ISO
    save_state(state)


if __name__ == "__main__":
    main()
