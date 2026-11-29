"""Round 18: run main's app_lift_waits() on the runner to confirm the SkiLynx views load and parse for all four."""
import os, sys, json, urllib.request
src = urllib.request.urlopen("https://raw.githubusercontent.com/i70skibum/ski-logger/main/logger.py", timeout=30).read().decode()
os.makedirs("main_copy/data", exist_ok=True)
open("main_copy/logger.py", "w").write(src)
open("main_copy/data/skilynx_lifts.json", "wb").write(urllib.request.urlopen("https://raw.githubusercontent.com/i70skibum/ski-logger/main/data/skilynx_lifts.json", timeout=30).read())
sys.path.insert(0, os.path.abspath("main_copy")); os.chdir("main_copy")
import logger as L
w = L.app_lift_waits()
for k, v in w.items():
    ls = v["lifts"]
    print(k, v["app"], "show", v["show"], "lifts", len(ls), "named", sum(1 for l in ls if not l["name"].startswith("lift ")),
          "status codes", sorted({l["status"] for l in ls}), "texts", sorted({l["text"] for l in ls})[:5])
