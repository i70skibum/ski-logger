#!/bin/bash
# Round 13 (Ian asked to retry the app route, Nov 29 4:39 PM): the SkiLynx resort view answers "Invalid App Guid" to resort
# GUIDs, so find the apps' own skilynxAppGuid (resources or where SLAppInfo is set up), then one read-only GET with it.
set -u
J=1.5.1
curl -sL -o jadx.zip "https://github.com/skylot/jadx/releases/download/v$J/jadx-$J.zip" && unzip -q -o jadx.zip -d jadx && chmod +x jadx/bin/jadx
curl -sL -o apkeep https://github.com/EFForg/apkeep/releases/latest/download/apkeep-x86_64-unknown-linux-gnu && chmod +x apkeep && mkdir -p apks
mkdir -p probe_out/r13
for pkg in com.coppermtn.coppermtnresort com.alterramtnco.ikonpass; do
  ./apkeep -a "$pkg" -d apk-pure -oacknowledge_dangers=true apks/ 2>&1 | tail -1
  x="xx_$pkg"; mkdir -p "$x"; unzip -q -o "apks/$pkg.xapk" -d "$x" 2>/dev/null
  base=$(ls "$x"/*.apk | grep -v "config\." | head -1); echo "== $pkg base apk: $base"
  ./jadx/bin/jadx -q -j 4 -d "src_$pkg" "$base" >/dev/null 2>&1
  o="probe_out/r13/appguid_$pkg.txt"; : > "$o"
  echo "-- resources mentioning guid" >> "$o"
  grep -rhiE "name=\"[^\"]*(app_?guid|skilynx|resort_?guid)[^\"]*\"[^<]*<?[^<]{0,80}" "src_$pkg/resources/res/values" 2>/dev/null | head -40 >> "$o"
  echo "-- where skilynxAppGuid is set" >> "$o"
  grep -rnE "skilynxAppGuid\s*=|setSkilynxAppGuid|skilynxAppGuid\(" "src_$pkg/sources" 2>/dev/null | head -20 >> "$o"
  grep -rlE "skilynxAppGuid\s*=|setSkilynxAppGuid" "src_$pkg/sources" 2>/dev/null | head -5 | while read -r f; do echo "#### $f" >> "$o"; grep -nE -B4 -A4 "skilynxAppGuid|AppGuid|[0-9a-f]{8}-[0-9a-f]{4}-" "$f" | head -60 >> "$o"; done
  echo "-- Application / SLAppInfo init lines with GUIDs" >> "$o"
  grep -rnE "(SLAppInfo|AppInfo|Application)[^\n]{0,200}\"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}\"" "src_$pkg/sources" 2>/dev/null | head -20 >> "$o"
  cat "$o" | cut -c1-260 | head -80
done
