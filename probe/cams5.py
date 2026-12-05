import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)"}
def page(sl):
    try: return urllib.request.urlopen(urllib.request.Request(f"https://opensnow.com/location/{sl}/cams", headers=UA), timeout=20).read().decode("utf-8","replace")
    except Exception as e: return ""
for sl in ["loveland","keystone","breckenridge","vail","beavercreek","crestedbutte","telluride","monarch","purgatory","sunlight","powderhorn","skicooper","echomountain","steamboat","snowmass","wolfcreek","granbyranch"]:
    t = page(sl).replace("\\u002F", "/")
    cams = re.findall(r'(\d+),"([^"]{2,70})","https://webcams\.opensnow\.com/current/\1\.jpg\?\d+"(.{0,700})', t)
    print("==", sl, len(cams))
    for cid, nm, tail in cams:
        pt = re.search(r'\[\d+,\d+\],(-?\d+\.\d+),(-?\d+\.\d+)', tail)
        print(f"   {cid:>6} {nm[:44]:44} {pt.group(1)+','+pt.group(2) if pt else ''}")
    provs = sorted(set(u for u in re.findall(r'"(https?://[^"]+)"', t) if "opensnow" not in u and not u.endswith((".png",".svg",".css",".js",".woff2")) and "google" not in u and "facebook" not in u))
    print("   providers:", provs[:25])
