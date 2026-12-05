import re, json, urllib.request, struct
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)", "Accept": "text/html,application/json,*/*"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except Exception as e:
        return getattr(e, "code", "ERR"), "", str(e).encode()[:200]
def jpg_size(b):
    i = 2
    while i < len(b) - 9:
        if b[i] != 0xFF: i += 1; continue
        m = b[i + 1]
        if m in (0xC0, 0xC1, 0xC2): h, w = struct.unpack(">HH", b[i + 5:i + 9]); return f"{w}x{h}"
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return "?"
slugs = ["loveland", "keystone", "breckenridge", "vail", "beavercreek", "crestedbutte", "telluride", "monarch", "wolfcreek",
         "purgatory", "sunlight", "powderhorn", "skicooper", "echomountain", "granbyranch", "steamboat", "aspensnowmass"]
for sl in slugs:
    st, ct, b = get(f"https://opensnow.com/location/{sl}/cams"); t = b.decode("utf-8", "replace")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
    print("==", sl, st, len(t), "next" if m else "")
    src = m.group(1) if m else t
    found = []
    for mm in re.finditer(r'"(?:title|name)"\s*:\s*"([^"]{2,60})"[^{}]{0,600}?"(?:image|image_url|imageUrl|still|url|src)"\s*:\s*"(https?:[^"]+)"', src):
        found.append((mm.group(1), mm.group(2).replace("\\u002F", "/")))
    if not found:
        found = [("", u) for u in sorted(set(re.findall(r'https?:\\?/\\?/[^"\']+?\.(?:jpg|jpeg)', src)))]
    for nm, u in found[:14]:
        u = u.replace("\\/", "/")
        st2, ct2, b2 = get(u)
        print(f"   {nm[:40]:40} {st2} {jpg_size(b2) if st2 == 200 else ''} {u[:150]}")
print("== brownrice sizes")
for cam in ["breckenridge7", "breckenridge9", "breckenridge10", "vailch11", "vaileaglesnest", "vailch2", "vailch21"]:
    st, ct, b = get(f"https://player.brownrice.com/snapshot/{cam}"); print(" ", cam, st, jpg_size(b) if st == 200 else "", len(b))
