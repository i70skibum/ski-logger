import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)", "Accept": "text/html,*/*"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except Exception as e:
        return getattr(e, "code", "ERR"), "", str(e).encode()[:200]
PAT = r'(?:https?:)?//[^"\'\s<>()]+?\.(?:jpg|jpeg|png|m3u8)(?:\?[^"\'\s<>()]*)?|player\.brownrice\.com/(?:embed|snapshot)/[A-Za-z0-9_]+|youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=)[A-Za-z0-9_-]+|ipcamlive\.com/[^"\'\s<>]+|hdrelay\.io/[^"\'\s<>]+|hdontap\.com/[^"\'\s<>]+|roundshot\.com/[^"\'\s<>]+|iframe[^>]{0,40}src="[^"]+"'
for u in ["https://cdn.summitdaily.com/webcams/", "https://www.summitdaily.com/sports/webcams/", "https://www.vaildaily.com/webcams/",
          "https://www.onthesnow.com/colorado/breckenridge/webcams", "https://www.onthesnow.com/colorado/vail/webcams",
          "https://www.onthesnow.com/colorado/telluride/webcams", "https://www.onthesnow.com/colorado/steamboat/webcams",
          "https://www.onthesnow.com/colorado/aspen-snowmass/webcams", "https://www.onthesnow.com/colorado/echo-mountain/webcams",
          "https://www.onthesnow.com/colorado/keystone/webcams", "https://www.onthesnow.com/colorado/beaver-creek/webcams",
          "https://snowstash.com/usa/colorado/breckenridge/snow-cams", "https://snowstash.com/usa/colorado/vail/snow-cams",
          "https://snowstash.com/usa/colorado/telluride/snow-cams", "https://snowstash.com/usa/colorado/steamboat/snow-cams",
          "https://snowstash.com/usa/colorado/aspen-snowmass/snow-cams", "https://snowstash.com/usa/colorado/beaver-creek/snow-cams",
          "https://www.luckymountainhome.com/neighborhoods/breckenridge/webcams/", "https://gobreck.com/experience-breckenridge/web-cams",
          "https://coloradowebcam.net/camera/breckenridge-ski-resort-web-cams", "https://www.villagebreck.com/webcam/",
          "https://www.beaverrun.com/webcam/", "https://www.telluride.com/webcams/", "https://www.tellurideskiresort.com/webcams/",
          "https://www.steamboatpilot.com/webcams/", "https://www.steamboat.com/the-mountain/live-cams",
          "https://echomtn.com/webcams/", "https://www.aspentimes.com/webcams/"]:
    st, ct, b = get(u); t = b.decode("utf-8", "replace")
    found = sorted(set(x for x in re.findall(PAT, t) if not re.search(r"logo|icon|favicon|sprite|banner|header|footer|avatar|/ads?/", x, re.I)))
    print("==", u, st, len(t))
    for x in found[:45]: print("    ", x[:220])
