"""Round 5 (Nov 28 evening): where Copper/Eldora's site gets waitTime.waitTimeSec; A-Basin's Mtn Powder id; Eldora YouTube cams."""
import os, re, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
for site in ["https://www.coppercolorado.com/the-mountain/trail-lift-info/winter-trail-report/", "https://www.eldora.com/the-mountain/conditions-weather/current-conditions-forecast"]:
    h = text(site)
    base = re.match(r"https?://[^/]+", site).group(0)
    for s in re.findall(r'<script[^>]+src="([^"]+)"', h):
        u = s if s.startswith("http") else base + s
        b = text(u)
        if "waitTimeSec" not in b: continue
        print("=== BUNDLE", u, len(b))
        for m in list(re.finditer(r"waitTimeSec", b))[:6]:
            print("CTX", unesc(b[max(0, m.start() - 700):m.end() + 300]).replace("\n", " "))
        print("URLS", sorted(set(re.findall(r"https?://[A-Za-z0-9.-]+(?:/[A-Za-z0-9_./${}-]*)?", unesc(b))))[:80])
        print("APIPATHS", sorted(set(re.findall(r"[\"'`](/(?:api|v\d|graphql)[A-Za-z0-9_/${}.-]*)", b)))[:80])
        for m in list(re.finditer(r"(?i)graphql|query\s*\{|lifts?Wait|waitTimes", b))[:8]:
            print("GQL", unesc(b[max(0, m.start() - 200):m.end() + 300]).replace("\n", " "))
print("=== MTN POWDER IDS")
for rid in list(range(1, 60)) + list(range(71, 130)):
    try:
        st, hd, b = get(f"https://mtnpowder.com/feed?resortId={rid}", timeout=15)
        n = re.search(r'"Name"\s*:\s*"([^"]+)"', b)
        if n: print("FEED", rid, len(b), n.group(1), "WAIT" if '"WaitTime"' in b else "", "PARK" if "ParkingLots" in b else "")
    except Exception as e:
        pass
print("=== ELDORA YOUTUBE")
for u in ["https://www.youtube.com/channel/UCu1LWP1jWfNFZDcaDWpZ56Q/streams", "https://www.youtube.com/channel/UCu1LWP1jWfNFZDcaDWpZ56Q/live"]:
    h = text(u); ids = []
    for m in re.finditer(r'"videoId":"([A-Za-z0-9_-]{11})"', h):
        if m.group(1) not in ids: ids.append(m.group(1))
    titles = re.findall(r'"title":\{"runs":\[\{"text":"([^"]{3,90})"', h)[:12]
    print(u, "ids", ids[:12], "titles", titles)
