#!/bin/bash
# Round 17: lift names for the SkiLynx obj_guids. Find where the Ikon Pass and Copper apps keep them (assets, resources,
# code or a remote file) by searching for known lift obj_guids, and save every guid -> name pair found next to them.
set -u
mkdir -p probe_out/r17
curl -sL -o apkeep https://github.com/EFForg/apkeep/releases/latest/download/apkeep-x86_64-unknown-linux-gnu && chmod +x apkeep && mkdir -p apks
J=1.5.1; curl -sL -o jadx.zip "https://github.com/skylot/jadx/releases/download/v$J/jadx-$J.zip" && unzip -q -o jadx.zip -d jadx && chmod +x jadx/bin/jadx
for pkg in com.alterramtnco.ikonpass com.coppermtn.coppermtnresort; do
  ./apkeep -a "$pkg" -d apk-pure -oacknowledge_dangers=true apks/ 2>&1 | tail -1
  x="xx_$pkg"; mkdir -p "$x"; unzip -q -o "apks/$pkg.xapk" -d "$x" 2>/dev/null
  for a in "$x"/*.apk; do unzip -q -o "$a" -d "$x/$(basename "$a").d" 2>/dev/null; done
  base=$(ls "$x"/*.apk | grep -v "config\." | head -1)
  ./jadx/bin/jadx -q -j 4 -d "src_$pkg" "$base" >/dev/null 2>&1
done
python3 - <<'PY'
import os, re, json, sqlite3, glob
known = ["067b9b94-8d6e-48ae-8cf9-4532a5831945", "158ec8f5-f88d-4dc6-b760-51320c283e1a", "590efe18-710b-42b0-8373-d4fa1a07a77e",
         "1966275d-17d2-41ba-9e34-e31e3f3226ee", "622fd178-2465-4ae1-b454-8a286a00be6a"]
hits = []
for root in glob.glob("xx_*") + glob.glob("src_*"):
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            try:
                b = open(p, "rb").read()
            except Exception:
                continue
            for g in known:
                if g.encode() in b or g.upper().encode() in b:
                    hits.append((p, g, len(b)))
print("FILES WITH KNOWN LIFT GUIDS:")
for h in hits[:40]: print("  ", h)
pairs = {}
for p, g, n in hits:
    b = open(p, "rb").read()
    if p.endswith((".db", ".sqlite", ".sqlite3")) or b[:16] == b"SQLite format 3\x00":
        try:
            con = sqlite3.connect(p); cur = con.cursor()
            for (t,) in cur.execute("select name from sqlite_master where type='table'").fetchall():
                cols = [c[1] for c in cur.execute(f"pragma table_info('{t}')")]
                print("  TABLE", p, t, cols[:15])
        except Exception as e:
            print("  SQLERR", p, e)
        continue
    s = b.decode("utf-8", "replace")
    for m in re.finditer(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", s):
        ctx = s[max(0, m.start() - 300): m.end() + 300]
        nm = re.search(r'"(?:name|title|lift_name|liftName)"\s*:\s*"([^"]{2,60})"', ctx) or re.search(r'\(\s*"' + m.group(0) + r'"\s*,\s*"([^"]{2,60})"', ctx)
        if nm: pairs.setdefault(m.group(0).lower(), nm.group(1))
    print("  CTX", p, s[s.find(g) - 400: s.find(g) + 400].replace("\n", " ")[:800])
json.dump(pairs, open("probe_out/r17/guid_names.json", "w"), indent=0)
print("PAIRS", len(pairs), list(pairs.items())[:10])
PY
