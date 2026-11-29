#!/bin/bash
# Pull the Copper and Ikon Pass Android apps (APKPure via EFF's apkeep) and list the hosts and API paths they call.
set -u
curl -sL -o apkeep https://github.com/EFForg/apkeep/releases/latest/download/apkeep-x86_64-unknown-linux-gnu && chmod +x apkeep
mkdir -p apks
for pkg in "$@"; do ./apkeep -a "$pkg" -d apk-pure apks/ 2>&1 | tail -2; done
ls -la apks
for f in apks/*; do
  echo "===== $f"
  d="x_$(basename "$f")"; mkdir -p "$d"
  if [[ "$f" == *.xapk ]]; then unzip -q -o "$f" -d "$d"; for a in "$d"/*.apk; do unzip -q -o "$a" -d "$d/$(basename "$a").d" 2>/dev/null; done; else unzip -q -o "$f" -d "$d"; fi
  echo "-- bundles"; find "$d" -name "*.bundle" -o -name "*.js" -o -name "libapp.so" | head -10
  echo "-- hosts"; find "$d" -type f \( -name "*.dex" -o -name "*.bundle" -o -name "*.js" -o -name "*.json" -o -name "*.so" \) -print0 | xargs -0 strings -n 8 2>/dev/null | grep -oE "https?://[A-Za-z0-9.-]+\.[a-z]{2,}(/[A-Za-z0-9_./{}:%-]*)?" | sort | uniq -c | sort -rn | grep -viE "google|android|w3\.org|apache|schema|facebook|firebase|crashlytics|apple\.com|mozilla|github|example|gstatic|branch\.io|sentry|xmlsoap|adobe|amplitude" | head -80
  echo "-- wait"; find "$d" -type f \( -name "*.dex" -o -name "*.bundle" -o -name "*.js" -o -name "*.so" \) -print0 | xargs -0 strings -n 6 2>/dev/null | grep -iE "wait_?time|waittime|liftwait|lift_wait|queue" | sort -u | head -40
done
