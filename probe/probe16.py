"""Round 16: save the two public resortinfo.txt files (lift names by obj_guid) to read their format."""
import io, os, zipfile, urllib.request
os.makedirs("probe_out/r16", exist_ok=True)
for nm, app, path in (("copper_app", "7e1dece8-530c-11e7-83b6-0077585292e4", "ecba590a-705d-4832-95e2-b91d1558c04b"),
                      ("ikon_app", "14a04e72-54eb-11e9-835a-9fac828513d2", "16d60453-e5c7-464a-bbab-ef1cbb058829")):
    u = f"https://cdn.skilynx.com/resort_info/{app}/{path}/resortinfo.zip"
    b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read()
    t = zipfile.ZipFile(io.BytesIO(b)).read("./resortinfo.txt").decode("utf-8", "replace")
    open(f"probe_out/r16/{nm}_resortinfo.txt", "w").write(t)
    print(nm, len(t), t[:400].replace("\n", " "))
