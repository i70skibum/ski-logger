"""Round 4 (Nov 28 PM): lift wait sources, Mtn Powder, Eldora cams, Winter Park YouTube ids."""
import os, re, json, sys, subprocess, zipfile, glob
sys.path.insert(0, os.path.dirname(__file__))
from common import *
os.makedirs("probe_out", exist_ok=True)
def show(label, s, n=1500): print(f"--- {label}\n{s[:n]}\n")
def endpoints_in(h, host_re):
    return sorted(set(re.findall(r"https?://(?:%s)[^\"'\s<>`)]*" % host_re, unesc(h))))
def bundles(page_url):
    h = text(page_url)
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', h)
    base = re.match(r"https?://[^/]+", page_url).group(0)
    js = []
    for s in srcs:
        u = s if s.startswith("http") else base + (s if s.startswith("/") else "/" + s)
        if any(k in u for k in ("googletag", "gtm.js", "facebook", "hotjar", "onetrust", "cookielaw", "recaptcha")): continue
        js.append((u, text(u)))
    return h, js
print("=" * 30, "POWDR (Copper, Eldora)")
for host, pages in [("api.coppercolorado.com", ["https://www.coppercolorado.com/the-mountain/conditions-weather/lift-trail-status",
                                                "https://www.coppercolorado.com/the-mountain/conditions-weather/snow-report"]),
                    ("api.eldora.com", ["https://www.eldora.com/the-mountain/conditions-weather/lift-trail-status",
                                        "https://www.eldora.com/the-mountain/conditions-weather/current-conditions-forecast"])]:
    found = set()
    for p in pages:
        h, js = bundles(p)
        print("PAGE", p, len(h), "bundles", len(js))
        for u, b in [(p, h)] + js:
            for e in endpoints_in(b, re.escape(host)): found.add(e)
            for e in re.findall(r"[\"'`](/api/v\d/[A-Za-z0-9_/\-{}.$]+)", b): found.add("https://" + host + e)
            for m in re.finditer(r"(?i)wait[_ ]?time", b):
                print("WAITCTX", u[-60:], unesc(b[max(0, m.start() - 160):m.end() + 160]).replace("\n", " ")[:330]); break
    print("ENDPOINTS", host, sorted(found)[:60])
    guesses = ["/api/v1/dor/agent-friendly", "/api/v1/dor/agent-friendly/lifts", "/api/v1/dor/agent-friendly/lift-status",
               "/api/v1/dor/agent-friendly/lifts-trails", "/api/v1/dor/drupal/lifts", "/api/v1/dor/lifts", "/api/v1/lifts",
               "/api/v1/dor/conditions", "/api/v1/dor/drupal/lift-wait-times", "/api/v1/dor/wait-times", "/api/v1/wait-times"]
    for g in sorted(set(guesses) | {e.split(host, 1)[1] for e in found if "{" not in e and "$" not in e}):
        u = "https://" + host + g
        try:
            st, hd, b = get(u, timeout=20)
            print("GET", st, hd.get("Content-Type", "")[:30], len(b), u)
            if "wait" in b.lower(): show("HASWAIT " + u, b, 2500)
            elif len(b) < 4000 or "lift" in u: show(u, b, 700)
            open("probe_out/" + re.sub(r"[^A-Za-z0-9]+", "_", u)[-90:] + ".txt", "w").write(b[:200000])
        except Exception as e:
            print("GETERR", u, str(e)[:80])
print("=" * 30, "MTN POWDER (Winter Park, A-Basin)")
for p in ["https://www.winterparkresort.com/the-mountain/mountain-report", "https://www.winterparkresort.com/",
          "https://www.arapahoebasin.com/snow-report/", "https://www.arapahoebasin.com/lift-trail-status/"]:
    h, js = bundles(p)
    print("PAGE", p, len(h), "bundles", len(js))
    for u, b in [(p, h)] + js:
        for e in endpoints_in(b, r"[a-z0-9.]*mtnpowder\.com|[a-z0-9.-]*alterra[a-z0-9.-]*\.(?:com|co|net)/[^\"']*(?:feed|api)"):
            print("MTNP", u[-50:], e[:200])
        for m in re.finditer(r"(?i)resortId\W{1,4}(\d+)", unesc(b)):
            print("RESORTID", u[-50:], m.group(1)); break
        for m in re.finditer(r"(?i)wait[_ ]?time|parkinglot|parking_lot|lotcapacity", b):
            print("CTX", u[-50:], unesc(b[max(0, m.start() - 160):m.end() + 160]).replace("\n", " ")[:330]); break
for rid in sorted(set(sys.argv[1:]) | {"5", "60", "61", "62", "63", "64", "65", "66", "67", "68", "69", "70"}):
    u = f"https://mtnpowder.com/feed?resortId={rid}"
    try:
        st, hd, b = get(u, timeout=20)
        name = re.search(r'"Name"\s*:\s*"([^"]+)"', b)
        print("FEED", rid, st, len(b), name.group(1) if name else "", "WAIT" if re.search(r"(?i)wait", b) else "", "PARK" if re.search(r"(?i)parking", b) else "")
        if name and re.search(r"(?i)winter park|arapahoe", name.group(1)):
            open(f"probe_out/mtnpowder_{rid}.json", "w").write(b)
            for m in list(re.finditer(r"(?i)\"[a-z]*wait[a-z]*\"\s*:\s*[^,}]+", b))[:12]: print("  WAITFIELD", m.group(0)[:120])
            for m in list(re.finditer(r"(?i)\"[a-z]*(?:parking|capacity|lot)[a-z]*\"\s*:\s*[^,}]{0,80}", b))[:12]: print("  PARKFIELD", m.group(0)[:140])
    except Exception as e:
        print("FEEDERR", rid, str(e)[:80])
print("=" * 30, "ELDORA CAMS")
for p in ["https://www.eldora.com/the-mountain/conditions-weather/webcams", "https://www.eldora.com/the-mountain/current-conditions/webcams/"]:
    h = unesc(text(p)); print("PAGE", p, len(h))
    for pat in [r'<iframe[^>]+src="([^"]+)"', r'<video[^>]*src="([^"]+)"', r'<source[^>]+src="([^"]+)"', r'data-src="([^"]+)"',
                r'https?://[^"\'\s<>]*(?:m3u8|mjpg|mjpeg|snapshot|ipcamlive|brownrice|roundshot|panomax|earthcam|wowza|streamlock|hdrelay|vimeo|youtube|camstreamer|webcam)[^"\'\s<>]*']:
        for m in sorted(set(re.findall(pat, h, re.I)))[:20]: print("ELD", pat[:18], m[:200])
    for f in sorted(set(re.findall(r'<iframe[^>]+src="([^"]+)"', h)))[:6]:
        fh = unesc(text(f if f.startswith("http") else "https:" + f))
        for m in sorted(set(re.findall(r'https?://[^"\'\s<>]*(?:\.jpe?g|m3u8|snapshot|poster|thumb|preview)[^"\'\s<>]*', fh, re.I)))[:10]: print("  IFRAME", f[:60], m[:200])
print("=" * 30, "WINTER PARK YOUTUBE")
print(json.dumps(wp_youtube(), indent=1)[:3000])
print("=" * 30, "PLAY STORE PACKAGES")
for q in ["Copper Mountain Resort", "Eldora Mountain", "Ikon Pass"]:
    h = text("https://play.google.com/store/search?q=" + q.replace(" ", "+") + "&c=apps")
    print("PLAY", q, sorted(set(re.findall(r"details\?id=([A-Za-z0-9_.]+)", h)))[:8])
