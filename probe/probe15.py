"""Round 15: the Ikon Pass app's resort view (ikonpass.app.skilynx.com, its own app GUID) for Winter Park, A-Basin and
Eldora (and Copper), and the apps' public resortinfo.zip on cdn.skilynx.com to name lifts by obj_guid. Read only, no auth."""
import io, json, os, re, sys, zipfile, urllib.request
os.makedirs("probe_out/r15", exist_ok=True)
def fetch(u, binary=False):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "*/*", "User-Agent": "Mozilla/5.0"}), timeout=40)
        b = r.read(); return r.status, (b if binary else b.decode("utf-8", "replace"))
    except Exception as e:
        return getattr(e, "code", "ERR"), (b"" if binary else str(e))
R = {"copper": "3d7f3bd2-81a0-11e9-a90b-2157539c138b", "winterpark": "56f576a8-b308-45b9-9692-06a8fdc5e732",
     "abasin": "56f6df89-c688-44d9-a43d-064dfdc5e732", "eldora": "5cfb25f4-0c08-4571-9007-06b4fdc5e732"}
IKON = "14a04e72-54eb-11e9-835a-9fac828513d2"
for u in (f"https://ikonpass.app.skilynx.com/api/resorts/view/{IKON}.json",):
    st, body = fetch(u); open("probe_out/r15/ikon_view.json", "w").write(body[:4000000])
    print("GET", st, len(body), u)
    try:
        j = json.loads(body); info = j.get("info") or j
        print("   keys:", list(info.keys())[:30] if isinstance(info, dict) else type(info))
        li = info.get("lift_info") or [] if isinstance(info, dict) else []
        by = {}
        for l in li: by.setdefault(l.get("resort_guid"), []).append(l)
        print("   lift_info:", len(li), "resorts:", len(by))
        for k, g in R.items():
            ls = by.get(g, [])
            print(f"   {k}: {len(ls)} lifts; open {sum(1 for l in ls if l.get('status') == 1)}; waits", sorted({(l.get('wait_time'), l.get('wait_time_string')) for l in ls})[:8])
        sts = [s for s in info.get("statuses") or [] if s.get("resort_guid") in R.values()]
        for s in sts: print("   status:", s.get("resort_guid"), s.get("info"), "open", s.get("open_lifts"), "/", s.get("total_lifts"), "show_wait", s.get("show_liftwaittime"))
    except Exception as e:
        print("   ERR", str(e)[:200], body[:200])
# lift names: resortinfo.zip (prod paths from the apps)
for nm, app, path in (("copper_app", "7e1dece8-530c-11e7-83b6-0077585292e4", "ecba590a-705d-4832-95e2-b91d1558c04b"),
                      ("ikon_app", IKON, "16d60453-e5c7-464a-bbab-ef1cbb058829")):
    u = f"https://cdn.skilynx.com/resort_info/{app}/{path}/resortinfo.zip"
    st, b = fetch(u, binary=True)
    print("ZIP", st, len(b), u)
    if not b: continue
    try:
        z = zipfile.ZipFile(io.BytesIO(b)); names = z.namelist()
        print("   files:", len(names), names[:25])
        for n in names:
            if re.search(r"(?i)lift", n) and n.endswith((".json", ".txt", ".csv", ".xml")):
                d = z.read(n).decode("utf-8", "replace"); open(f"probe_out/r15/{nm}_{os.path.basename(n)}", "w").write(d[:3000000])
                print("   ", n, len(d), d[:300].replace("\n", " "))
    except Exception as e:
        print("   ZIPERR", str(e)[:200])
