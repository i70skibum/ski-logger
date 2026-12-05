import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)"}
t = urllib.request.urlopen(urllib.request.Request("https://opensnow.com/location/loveland/cams", headers=UA), timeout=20).read().decode("utf-8","replace")
for kw in ["Chet", "Basin Base", "Valley Base"]:
    for m in list(re.finditer(kw, t))[:3]:
        print("==", kw, m.start(), t[max(0,m.start()-700):m.start()+900].replace("\n"," "))
