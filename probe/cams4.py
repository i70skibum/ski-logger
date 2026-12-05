import re, json, urllib.request, html
UA = {"User-Agent": "Mozilla/5.0 (ski-dashboard-logger probe; personal project)"}
def page(sl):
    try: return urllib.request.urlopen(urllib.request.Request(f"https://opensnow.com/location/{sl}/cams", headers=UA), timeout=20).read().decode("utf-8","replace")
    except Exception as e: return ""
def deval(t):
    # SvelteKit devalue: find the data array that holds the cam objects and resolve indices
    for m in re.finditer(r'data:\[(.*?)\],\s*uses', t, re.S): pass
    i = t.find('"image_url":'); 
    if i < 0: return []
    start = t.rfind('data:[', 0, i)
    if start < 0: return []
    # parse the JS array literal: it's JSON-compatible here
    depth, j = 0, start + 5
    for k in range(j, len(t)):
        c = t[k]
        if c == '[': depth += 1
        elif c == ']':
            depth -= 1
            if depth == 0: arr_txt = t[j:k+1]; break
    try: arr = json.loads(arr_txt)
    except Exception as e: print("parse fail", e); return []
    def r(v):
        return arr[v] if isinstance(v, int) and 0 <= v < len(arr) else v
    out = []
    for o in arr:
        if isinstance(o, dict) and "image_url" in o and "provider_name" in o:
            coords = r(r(o.get("coordinates")) or {}) 
            pt = r(coords.get("point")) if isinstance(coords, dict) else None
            out.append({"id": r(o["id"]), "name": r(o["name"]), "img": r(o["image_url"]), "prov": r(o["provider_name"]), "prov_url": r(o["provider_url"]),
                        "pt": [r(x) for x in pt] if isinstance(pt, list) else None, "loc": r(o.get("location_id"))})
    return out
for sl in ["loveland","keystone","breckenridge","vail","beavercreek","crestedbutte","telluride","monarch","purgatory","sunlight","powderhorn","skicooper","echomountain","steamboat","wolfcreekskiarea","granby-ranch","aspen-snowmass","snowmass"]:
    t = page(sl); cams = deval(t)
    print("==", sl, len(t), len(cams))
    for c in cams: print("   ", json.dumps(c)[:330])
