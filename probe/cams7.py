import sys, os; sys.path.insert(0, os.getcwd())
import io, time, urllib.request
from PIL import Image
from crowd_count import count_people
BR = "https://player.brownrice.com/snapshot/"
CAMS = {"keystone": [("river_run", BR + "keystoneriverrun"), ("lakeside", BR + "keystonelakeside"), ("dercum", BR + "keystonedercum")],
        "beavercreek": [("village", BR + "bcvillage"), ("spruce_saddle", BR + "bcspruce")],
        "crestedbutte": [("base", BR + "Crestedbuttebase"), ("paradise", BR + "Crestedbuttewarm"), ("umbrella_bar", BR + "Crestedbuttebar")],
        "breck": [("peak9", BR + "breckenridge9"), ("peak7", BR + "breckenridge7"), ("peak9b", BR + "breckenridge10")],
        "vail": [("eagles_nest", BR + "vaileaglesnest")],
        "loveland": [("basin_deck", "https://cams.skiloveland.com/lsacams/basindeck/basindeck.jpg"), ("valley_deck", "https://cams.skiloveland.com/lsacams/valleydeck/valleydeck.jpg"),
                     ("chets", "https://cams.skiloveland.com/lsacams/chetstop/chetstop.jpg"), ("lift9", "https://cams.skiloveland.com/lsacams/lift9/lift9.jpg")],
        "purgatory": [("plaza", BR + "purgatoryplaza"), ("paradise", BR + "purgatoryparadise")],
        "monarch": [("garfield", BR + "skimonarchgarfield"), ("sundeck", BR + "skimonarchsundeck")],
        "telluride": [("village", "https://tellurideskiresort.com/wp-content/uploads/tweb/00/netcam.jpg")],
        "echo": [("yt", "https://i.ytimg.com/vi/gFSvN0XiQlM/maxresdefault_live.jpg")]}
tot = time.time()
for rk, cams in CAMS.items():
    for k, u in cams:
        t = time.time()
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "ski-logger (github.com/i70skibum/ski-logger)"}), timeout=20).read()
            im = Image.open(io.BytesIO(b)).convert("RGB"); t1 = time.time(); n = len(count_people(im, "models/yolov8n.onnx"))
            print(f"{rk:12} {k:14} {im.size[0]}x{im.size[1]} people={n:3} fetch={t1-t:.1f}s count={time.time()-t1:.1f}s")
        except Exception as e:
            print(f"{rk:12} {k:14} FAIL {str(e)[:120]}")
print(f"total {time.time()-tot:.1f}s")
