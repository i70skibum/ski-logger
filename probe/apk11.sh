#!/bin/bash
# Round 11 (Ian asked at 11:22 and again at 11:25, Nov 29: find and record lift waits for all four resorts; retry the app
# route): fetch the SkiLynx-built Copper and Ikon Pass apps and list the hosts and paths they call, to find where their
# lift wait times come from. Static listing only; no app API is called here.
set -u
curl -sL -o apkeep https://github.com/EFForg/apkeep/releases/latest/download/apkeep-x86_64-unknown-linux-gnu && chmod +x apkeep
./apkeep --version 2>&1; ./apkeep --help 2>&1 | sed -n 1,60p
mkdir -p apks probe_out/r11
# Ian accepted APKPure's risks at 11:31 (it's an unofficial mirror): the app files are only read as text here, never run.
echo "-- apkeep's APKPure acknowledgment strings"; strings -n 5 apkeep | grep -iE -B3 -A3 "danger|acknowledg|risk|USAGE-apkpure" | head -40
OPTS=$(strings -n 5 apkeep | grep -oiE "[a-z_]*(acknowledg|danger|risk|understand|accept)[a-z_]*" | sort -u | tr '\n' ' ')
echo "-- candidate option names: $OPTS"
for pkg in "$@"; do
  for args in "-oacknowledge_dangers=true"; do
    ls apks | grep -q "$pkg" && break
    echo ">>> ./apkeep -a $pkg -d apk-pure $args apks/"; ./apkeep -a "$pkg" -d apk-pure "$args" apks/ 2>&1 | tail -3
  done
done
ls -la apks
for f in apks/*; do
  [ -f "$f" ] || continue
  d="x_$(basename "$f")"; mkdir -p "$d"
  unzip -q -o "$f" -d "$d" 2>/dev/null; for a in "$d"/*.apk; do [ -f "$a" ] && unzip -q -o "$a" -d "$d/$(basename "$a").d" 2>/dev/null; done
  s="probe_out/r11/$(basename "$f").txt"
  find "$d" -type f \( -name "*.dex" -o -name "*.bundle" -o -name "*.js" -o -name "*.json" -o -name "*.so" -o -name "*.hbc" -o -name "*.xml" \) -print0 | xargs -0 strings -n 6 2>/dev/null > all.txt
  { echo "== $f"; echo "-- hosts"; grep -oE "https?://[A-Za-z0-9.-]+\.[a-z]{2,}(/[A-Za-z0-9_./{}:%-]*)?" all.txt | sort | uniq -c | sort -rn | grep -viE "google|android|w3\.org|apache|schema|facebook|firebase|crashlytics|apple\.com|mozilla|github|example|gstatic|sentry|xmlsoap|adobe|jetbrains|kotlin|squareup|mapbox\.com/fonts" | head -120
    echo "-- wait/lift/api strings"; grep -iE "wait_?time|waittime|liftwait|lift_wait|/lifts|skilynx|wearlynx|lynx|/api/|resort_?id" all.txt | sort -u | head -200; } > "$s"
  head -60 "$s"
  # Round 11c: every API path, every string naming lift waits, and how requests are built (headers, keys, resort ids).
  grep -oE "/api/[A-Za-z0-9_]+(/[A-Za-z0-9_{}.:-]+)*" all.txt | sort | uniq -c | sort -rn > "probe_out/r11/$(basename "$f").apipaths.txt"
  grep -iE "liftwait|lift_wait|waittime|wait_time|LiftWait|waitData|waitTimes" all.txt | grep -viE "datadog|opentelemetry|WAIT_TIME_MS" | sort -u | cut -c1-400 > "probe_out/r11/$(basename "$f").waits.txt"
  grep -iE "app\.skilynx\.com|x-api|api[_-]?key|apikey|authorization|bearer|resort_?id|resortid|access_?token|client_?secret" all.txt | grep -viE "datadog|opentelemetry|mapbox|google|firebase|onesignal|sanity" | sort -u | cut -c1-300 | head -300 > "probe_out/r11/$(basename "$f").auth.txt"
  # Round 11d: where lift status (and its wait_time) is read from: resort_info files, guids, .json names.
  grep -iE "resort_?info|lift_?status|liftstatus|resort_?guid|resortGuid|\.json|/resorts?/|getstatus|lifts" all.txt | grep -viE "datadog|opentelemetry|mapbox|google|firebase|onesignal|sanity|swmansion|reanimated|babel|react|webpack|rspack|manifest|package\.json|tsconfig|schema\.json" | sort -u | cut -c1-300 | head -500 > "probe_out/r11/$(basename "$f").status.txt"
  grep -oE "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}" all.txt | sort | uniq -c | sort -rn | head -40 > "probe_out/r11/$(basename "$f").guids.txt"
  wc -l probe_out/r11/$(basename "$f").*.txt
done
