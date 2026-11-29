#!/bin/bash
# Round 11e: decompile the Copper app (read only) to find how it builds the lift status URL that carries wait times,
# and the resort GUIDs for Copper, Eldora, Winter Park and A-Basin (Ikon Pass app).
set -u
J=1.5.1
curl -sL -o jadx.zip "https://github.com/skylot/jadx/releases/download/v$J/jadx-$J.zip" && unzip -q -o jadx.zip -d jadx && chmod +x jadx/bin/jadx
./apkeep -a com.coppermtn.coppermtnresort -d apk-pure -oacknowledge_dangers=true apks/ 2>&1 | tail -1
./apkeep -a com.alterramtnco.ikonpass -d apk-pure -oacknowledge_dangers=true apks/ 2>&1 | tail -1
mkdir -p probe_out/r11
for pkg in com.coppermtn.coppermtnresort com.alterramtnco.ikonpass; do
  x="xx_$pkg"; mkdir -p "$x"; unzip -q -o "apks/$pkg.xapk" -d "$x" 2>/dev/null
  base=$(ls "$x"/*.apk | grep -v "config\." | head -1); echo "== $pkg base apk: $base"
  ./jadx/bin/jadx -q --no-res -j 4 -d "src_$pkg" "$base" >/dev/null 2>&1
  o="probe_out/r11/jadx_$pkg.txt"; : > "$o"
  # files that build cdn/resort_info URLs, read wait times, or hold resort GUID constants
  grep -rlE "resort_info|cdn\.skilynx|%s%s%s\.json|app\.skilynx\.com|RESORT_GUID|getLiftWaitTimeInSeconds|LiftWaitTime" "src_$pkg/sources/com/wearlynx" 2>/dev/null | head -40 > files.txt
  echo "files:" >> "$o"; cat files.txt >> "$o"
  while read -r fl; do
    echo "################ $fl" >> "$o"
    grep -nE -B6 -A12 "resort_info|cdn\.skilynx|%s%s%s\.json|app\.skilynx\.com|RESORT_GUID|waitTime|wait_time|LiftWaitTime|statusUrl|StatusUrl|getStatus|\.json\"" "$fl" | head -220 >> "$o"
  done < files.txt
  # every GUID constant with its name
  grep -rhoE "[A-Z_]*GUID[A-Z_]* = \"[0-9a-fA-F-]{36}\"" "src_$pkg/sources" 2>/dev/null | sort -u | head -80 > "probe_out/r11/guids_$pkg.txt"
  grep -rhoE "\"[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}\"[^;]{0,80}" "src_$pkg/sources/com/wearlynx" 2>/dev/null | sort -u | head -120 >> "probe_out/r11/guids_$pkg.txt"
  wc -l "$o" "probe_out/r11/guids_$pkg.txt"
done
