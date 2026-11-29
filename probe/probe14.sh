#!/bin/bash
# Round 14: read-only GETs of the SkiLynx resort view with the apps' own app GUIDs (no keys, tokens or logins),
# plus how the Ikon Pass app picks one resort (SLAndroidAlterra around where it sets the app GUID).
set -u
mkdir -p probe_out/r14
python3 - <<'PY'
import json, re, urllib.request
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if re.search(r"(?i)wait", k): yield path + "." + k, v
            yield from walk(v, path + "." + k)
    elif isinstance(o, list):
        for i, v in enumerate(o[:800]): yield from walk(v, f"{path}[{i}]")
C = [("copper_app_copperhost", "https://copper.app.skilynx.com/api/resorts/view/7e1dece8-530c-11e7-83b6-0077585292e4.json"),
     ("copper_app_apihost", "https://api.app.skilynx.com/api/resorts/view/7e1dece8-530c-11e7-83b6-0077585292e4.json"),
     ("ikon_app", "https://api.app.skilynx.com/api/resorts/view/14a04e72-54eb-11e9-835a-9fac828513d2.json")]
for nm, u in C:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"}), timeout=30)
        body = r.read().decode("utf-8", "replace"); st = r.status
    except Exception as e:
        body, st = getattr(e, "read", lambda: b"")().decode("utf-8", "replace") if hasattr(e, "read") else str(e), getattr(e, "code", "ERR")
    open(f"probe_out/r14/{nm}.json", "w").write(body[:3000000])
    print("GET", st, len(body), nm, u)
    try:
        j = json.loads(body)
    except Exception:
        print("   not json:", body[:200].replace("\n", " ")); continue
    print("   top:", json.dumps(j)[:300])
    hits = list(walk(j)); nz = [(p, v) for p, v in hits if v not in (None, "", 0, "0", "--")]
    print("   wait fields:", len(hits), "non-empty:", len(nz))
    for p, v in (nz or hits)[:20]: print("     ", p, json.dumps(v)[:120])
PY
J=1.5.1
curl -sL -o jadx.zip "https://github.com/skylot/jadx/releases/download/v$J/jadx-$J.zip" && unzip -q -o jadx.zip -d jadx && chmod +x jadx/bin/jadx
curl -sL -o apkeep https://github.com/EFForg/apkeep/releases/latest/download/apkeep-x86_64-unknown-linux-gnu && chmod +x apkeep && mkdir -p apks
pkg=com.alterramtnco.ikonpass
./apkeep -a "$pkg" -d apk-pure -oacknowledge_dangers=true apks/ 2>&1 | tail -1
x="xx_$pkg"; mkdir -p "$x"; unzip -q -o "apks/$pkg.xapk" -d "$x" 2>/dev/null
base=$(ls "$x"/*.apk | grep -v "config\." | head -1)
./jadx/bin/jadx -q --no-res -j 4 -d "src_$pkg" "$base" >/dev/null 2>&1
f=$(grep -rl "class SLAndroidAlterra" "src_$pkg/sources" | head -1)
echo "#### $f"; sed -n 200,320p "$f" | cut -c1-220
echo "#### resorts/view and resort-specific URLs in the Ikon app"
grep -rnE "resorts/view|resortGuid\)|/api/resorts|resort_status|liftstatus|lift_status" "src_$pkg/sources/com/wearlynx" | head -30 | cut -c1-240
