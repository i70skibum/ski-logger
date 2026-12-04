import sys, os, time, json, glob
sys.path.insert(0, os.getcwd()); import logger as L
st = {}
for name, fn in [("cdot", L.log_cdot), ("lift_waits", L.log_lift_waits), ("other_resorts", L.log_other_resorts)]:
    t = time.time()
    try: print(name, "->", fn(st), f"({time.time()-t:.1f}s)")
    except Exception as e: print(name, "FAILED", e)
t = time.time(); print("other_resorts again ->", L.log_other_resorts(st), f"({time.time()-t:.1f}s)")
for d in ("other_lifts", "other_resort_status", "parking_lots", "resort_snow_reports", "travel_other"):
    for f in glob.glob(f"data/{d}/*.csv"):
        rows = open(f).read().splitlines(); print("==", f, len(rows)); print("\n".join(rows[:4])); print("...", rows[-1][:300] if len(rows)>4 else "")
print("afd:", sorted(os.path.basename(x) for x in glob.glob("data/afd/*/*") if not os.path.basename(x).startswith("BOU")))
print("snow texts:", glob.glob("data/resort_snow_reports/text/*"))
print("errors:", open(glob.glob("data/errors/*.csv")[0]).read()[-1500:] if glob.glob("data/errors/*.csv") else "none")
print("state:", json.dumps(st.get("other_resorts")))
