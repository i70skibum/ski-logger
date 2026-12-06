import sys, os, glob; sys.path.insert(0, os.getcwd()); import logger as L
L.CROWD_CAM_HOURS = (0, 24); st = {}
print("run1:", L.log_other_crowd_cams(st)); print("run2:", L.log_other_crowd_cams(st))
f = glob.glob("data/crowd_other/*.csv")[0]; rows = open(f).read().splitlines(); print(len(rows)); print("\n".join(rows[:3]))
print("yt:", st["other_cams"].get("yt")); print("errors:", [l for l in open(glob.glob("data/errors/*.csv")[-1]).read().splitlines() if "other_cam" in l][:5])

import csv
for r in csv.reader(open(f)):
    if any(k in r[1] for k in ("breck", "steamboat", "telluride")) or "finish" in r[2]: print("NEW", r)
