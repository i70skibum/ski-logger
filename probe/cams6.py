import re, urllib.request, struct
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)", "Accept": "*/*"}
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
print("== brownrice")
for cam in ["keystoneriverrun", "keystonelakeside", "keystonedercum", "bcvillage", "bcspruce", "bcahoutsidebar", "bcredbuffalo", "Crestedbuttebase", "Crestedbuttewarm", "Crestedbuttebar", "breckenridge7", "breckenridge9", "breckenridge10", "vaileaglesnest"]:
    st, ct, b = get(f"https://player.brownrice.com/snapshot/{cam}"); print(f"  {cam:20} {st} {ct} {jpg_size(b) if st == 200 and b[:2] == b'\xff\xd8' else ''} {len(b)}")
PAT = r'(?:https?:)?//[^"\'\s<>()]+?\.(?:jpg|jpeg|png|m3u8)(?:\?[^"\'\s<>()]*)?|player\.brownrice\.com/embed/[A-Za-z0-9_]+|youtube(?:-nocookie)?\.com/embed/[A-Za-z0-9_-]+|ipcamlive\.com/[^"\'\s<>]+|hdrelay\.io/[^"\'\s<>]+|hdontap\.com/[^"\'\s<>]+|cams\.skiloveland\.com/[^"\'\s<>]+'
for u in ["https://cams.skiloveland.com/lsacams/W.html", "https://skiloveland.com/webcams/", "https://www.steamboat.com/the-mountain/live-cams",
          "https://tellurideskiresort.com/webcams-stills/", "https://www.purgatory.ski/mountain/weather-conditions-webcams/webcams/",
          "https://skimonarch.com/conditions/cams/", "https://echomtn.com/mountain-conditions", "https://www.aspensnowmass.com/four-mountains/snowmass/mountain-cams",
          "https://www.aspensnowmass.com/four-mountains/aspen-mountain/mountain-cams", "https://www.skicooper.com/weather-webcams/",
          "https://sunlightmtn.com/mountain-information/live-cam", "https://www.powderhorn.com/webcams/", "https://wolfcreekski.com/webcams/", "https://granbyranch.com/winter/webcams/"]:
    st, ct, b = get(u); t = b.decode("utf-8", "replace")
    found = sorted(set(x for x in re.findall(PAT, t) if not re.search(r"logo|icon|favicon|sprite|banner|header|footer", x, re.I)))
    print("==", u, st, len(t))
    for x in found[:30]: print("    ", x[:200])
