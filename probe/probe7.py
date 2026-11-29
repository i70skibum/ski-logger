"""Round 7: save Copper's and Eldora's site bundles (and the lift-status page HTML) so they can be read offline."""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out/bundles", exist_ok=True)
for site, tag in [("https://www.coppercolorado.com/the-mountain/trail-lift-info/winter-trail-report/", "copper"),
                  ("https://www.eldora.com/the-mountain/conditions-weather/current-conditions-forecast", "eldora")]:
    h = text(site); base = re.match(r"https?://[^/]+", site).group(0)
    open(f"probe_out/bundles/{tag}_page.html", "w").write(h)
    for i, s in enumerate(re.findall(r'<script[^>]+src="([^"]+)"', h)):
        u = s if s.startswith("http") else base + s
        if any(k in u for k in ("googletag", "gtm.js", "facebook", "hotjar", "onetrust", "cookielaw", "recaptcha")): continue
        b = text(u)
        if re.search(r"(?i)wearlynx|skilynx|waitTime", b):
            name = f"probe_out/bundles/{tag}_{i}_" + re.sub(r"[^A-Za-z0-9.]+", "_", u.rsplit("/", 1)[-1])[:60]
            open(name, "w").write(b); print("SAVED", name, len(b), u)
    # Gatsby page-data for the lift page (static query results often carry component config)
    for p in re.findall(r'"(/page-data/[^"]+\.json)"', h) + ["/page-data" + site.replace(base, "").rstrip("/") + "/page-data.json"]:
        b = text(base + p)
        if b: open(f"probe_out/bundles/{tag}_" + re.sub(r"[^A-Za-z0-9]+", "_", p)[-60:] + ".json", "w").write(b); print("PAGEDATA", p, len(b))
