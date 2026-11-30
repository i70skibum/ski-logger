# Ski logger

Collects public conditions data for Copper, Winter Park, Arapahoe Basin, and Eldora every
15 minutes, so the ski dashboard has its own history of I-70 traffic, snow, and forecasts.

It runs on GitHub Actions (free for public repos) and saves everything as CSV files in `data/`.

## What gets logged

| Folder | Source | How often | What's in it |
|---|---|---|---|
| `data/snotel/` | USDA SNOTEL stations | hourly readings | Snow depth, snow water equivalent, precip, temperature at Copper Mountain, Grizzly Peak (A-Basin), Berthoud Summit (Winter Park), Lake Eldora |
| `data/forecast/` | National Weather Service | every 3 hours | Per mountain: forecast snow, temp range, max wind and gusts, max precip chance for the next 0-24, 24-48, 48-72 hours |
| `data/afd/` | NWS Boulder office | each new issue | The forecasters' written discussion, as text files |
| `data/events/` | CDOT COtrip | every 15 min, changes only | When closures, traction/chain laws, winter driving alerts, incidents, and road work start and end on I-70 (Vail Pass to C-470), US 40, US 6, and CO 119 |
| `data/speed/` | CDOT COtrip (key) | every 15 min | I-70 speeds (mph) from Copper to C-470: one row per snapshot, one column per road segment. `segments.csv` gives each segment's direction and coordinates. Blank means CDOT's confidence was low |
| `data/road_conditions/` | CDOT COtrip (key) | changes only | Official condition reports (dry, wet, snow packed, icy) for I-70 in the mountains, US 40 including Berthoud Pass, US 6 including Loveland Pass, CO 119 |
| `data/travel/` | CDOT COtrip (key) | when reported | I-70 segment travel times, kept only when CDOT reports a nonzero value |
| `data/routes/` | TomTom | every 15-30 min, 5 AM to 10 PM | Trip times for the passes and alternates (Berthoud, Loveland Pass, Clear Creek Canyon, 6th Ave, Dillon, the three Eldora roads), with live traffic and on an empty road. Until Nov 29, 2026 the side roads stopped at 8 PM |
| `data/routes_derived/` | TomTom + CDOT | every 15 min | I-25 direct (Coors Field to Floyd Hill by I-25 and I-70), built from the I-25 stretch the other routes already time and CDOT's I-70 sensors, so it costs no TomTom requests. Before Nov 29, 2026 it was its own TomTom route in `data/routes/` |
| `data/cdot_coverage.json` | CDOT COtrip (key) | once (Nov 29, 2026) | What CDOT's feeds carry beyond I-70: every speed route, speed segments and message signs near the ski routes, and travel times off I-70. Used to check whether any TomTom request could come from CDOT |
| `data/route_segments/` | TomTom | every 15-30 min | The TomTom route times split at each node on the dashboard's line map (I-25 from Coors Field to 6th Ave, 6th Ave to I-70, and so on): minutes, empty-road minutes and delay per stretch, with jams charged to the stretch they are on |
| `data/tile_segments/` | TomTom flow tiles | every 15 min, around the clock | Every line-map stretch in both directions read off TomTom's Traffic Flow vector tiles (38 tiles a run, from a free allowance of its own): share of the stretch the tiles cover, mean slowdown factor (1 / relative speed), km under 60% of free flow, km flagged closed, and the delay that gives against the stretch's routing empty-road minutes. A test since Nov 29, 2026, logged next to routing; `tiles_now.json` holds the latest run |
| `data/commute/` | TomTom flow tiles, CDOT | every 15 min, around the clock | Ian's work commute, home to work (Boulder) by Park Ave, I-25, US 36, Foothills Pkwy and Valmont, both ways (`to_work`, `to_home`; home leaves Park Ave by a street, a street and a street, since 11:30 AM Nov 30), read off the same tiles as the ski stretches at no extra cost: one row per section (streets, i25, us36, boulder) and a `total` row, with coverage, slowdown, km under 60% of free flow, km closed, empty-road and tile minutes, delay, and on the I-25 section CDOT's own minutes over the km its sensors cover. Since Nov 30, 2026. The fixed route is `commute_route.json` (TomTom's fastest on an empty road, asked once); `commute_now.json` holds the latest run. Kept apart from the ski data: nothing for the ski dashboard reads it |
| `data/commute_dashboard.json` | built from the commute log | every 15 min | What the commute page (/ski-logger/commute/) reads: the latest reading, today's trips slot by slot (the trip if you left then, each section read when you'd reach it) and the hours ahead, the usual day by weekday (typical workdays only), the week ahead with best times to leave, coming holidays and school breaks, recent days, and game effects once measured. Since Nov 30, 2026 |
| `data/commute_days/` | built from the commute log | every 15 min | One file a month for the commute page's History: each day's type, tags and games, and per direction the trip delay, the delay at that moment, and each section's delay, for all 96 quarter hours |
| `data/commute_events.json` | MLB Stats API, NHL web API, ESPN | every 12 hours | Home games near the commute: Rockies (Coors Field), Nuggets and Avalanche (Ball Arena), Broncos (Empower Field), CU Boulder football and men's basketball. Past games stay, to measure each kind's effect |
| `data/errors.csv` | | | Any source that failed on a given run |

Files are split by month (`2026-11.csv`). SNOTEL times are Mountain Standard Time (the
stations don't observe daylight saving); everything else is Denver local time with its offset.

## Setup

1. Create a **public** GitHub repo and add these files, keeping the `.github/workflows/` folder path.
2. In the repo, go to **Actions** and enable workflows if prompted, then open **ski-logger** and
   click **Run workflow** to test it. A `data/` folder should appear within a minute or two.
3. For travel times, request a free key at <https://manage-api.cotrip.org/> and add it under
   **Settings > Secrets and variables > Actions > New repository secret** with the name
   `CDOT_API_KEY`. Until then, the snow, forecast, and road event data still log normally.
