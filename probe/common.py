import re, json, urllib.request, urllib.error, hashlib, time
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
def get(u, binary=False, headers=None, timeout=30):
    req = urllib.request.Request(u, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
        return r.status, dict(r.headers), (b if binary else b.decode("utf-8", "replace"))
def text(u, **kw):
    try: return get(u, **kw)[2]
    except Exception as e: print("ERR", u, str(e)[:120]); return ""
def unesc(h): return h.replace("\\/", "/").replace("\\u002F", "/").replace("&amp;", "&")
def yt_ids(h):
    h = unesc(h)
    ids = set(re.findall(r"youtube(?:-nocookie)?\.com/(?:embed|live|watch\?v=)/?([A-Za-z0-9_-]{11})", h))
    ids |= set(re.findall(r"youtu\.be/([A-Za-z0-9_-]{11})", h))
    ids |= set(re.findall(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', h))
    ids |= set(re.findall(r"i\.ytimg\.com/vi/([A-Za-z0-9_-]{11})/", h))
    return ids
WP_CS = ["8v334V7UDYwodQScLzh63Y6BaqoAQNmj5qhEjsjF", "FkuQtJjEJaLOpalZiTsiVrZUw5IG3fCjMS3Vcc8h", "c909b9be0f94f0d/S-50783",
         "e6H5OSc0NDBQR7KCR0zZnKCV0qqX1YF1b8egwy8x", "mXhcYGDptt4PPiSEJVwxPNmUZjj1CNAjSkrBdj3s"]
def wp_youtube():
    """Winter Park cam page -> camstreamer embeds -> YouTube video ids, with the camstreamer title for each."""
    out = {}
    page = unesc(text("https://www.winterparkresort.com/the-mountain/mountain-cams"))
    embeds = sorted(set(re.findall(r"camstreamer\.com/embed/([A-Za-z0-9/_-]+)", page))) or WP_CS
    for e in embeds:
        h = unesc(text("https://camstreamer.com/embed/" + e))
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        ids = yt_ids(h)
        # camstreamer may only name a channel: follow it to the live video
        for ch in set(re.findall(r"youtube\.com/(?:channel/([A-Za-z0-9_-]{24})|(@[A-Za-z0-9_.-]+))", h)):
            u = f"https://www.youtube.com/channel/{ch[0]}/live" if ch[0] else f"https://www.youtube.com/{ch[1]}/live"
            ids |= yt_ids(text(u))
        labels = re.findall(r'(?:"name"|"title"|data-title|aria-label)\s*[:=]\s*"([^"]{3,80})"', h)[:4]
        out[e] = {"title": t.group(1).strip() if t else "", "ids": sorted(ids), "labels": labels}
    for m in re.finditer(r"camstreamer\.com/embed/([A-Za-z0-9/_-]+)", page):
        ctx = re.sub(r"<[^>]+>", " ", page[max(0, m.start() - 600):m.start()])
        out.setdefault(m.group(1), {})["near_text"] = re.sub(r"\s+", " ", ctx)[-160:]
    return out
