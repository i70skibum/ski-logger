"""Build the light preview page: v3/src -> light/index.html (same placeholders as the 2.0 build)."""
import os
here = os.path.dirname(os.path.abspath(__file__)); src = os.path.join(here, 'src')
rd = lambda f: open(os.path.join(src, f), encoding='utf-8').read()
html = (rd('shell.html').replace('/*MAPDATA*/', 'const MAPDATA = ' + rd('mapdata.json').strip() + ';')
        .replace('/*GEODATA*/', 'const GEO = ' + rd('geo.json').strip() + ';').replace('/*APPJS*/', rd('app.js')))
out = os.path.join(here, '..', 'light', 'index.html')
open(out, 'w', encoding='utf-8').write(html)
print(out, len(html))

# Commute page in the same light system: generated from the live commute/index.html, so it keeps its data and logic.
import re
c = open(os.path.join(here, '..', 'dark', 'commute', 'index.html'), encoding='utf-8').read()
CMAP = {'#9FB2C1': '#4B5966', '#EAF1F6': '@INK@', '#7FD1FF': '#1F5FA8', '#22364A': '#CBD3DB', '#FFC566': '#8F5A00', '#C9D6E0': '#2C3A47',
        '#5BE3A1': '#1E7B45', '#13283A': '#FFFFFF', '#0E1A24': '@BG@', '#FF8A7F': '#B42318', '#2B5573': '#CBD3DB', '#3A5266': '#A3ADB7',
        '#15232F': '#FFFFFF', '#F5B841': '#C97F00', '#2C4459': '#C5CDD5', '#3DD68C': '#2E9D5B', '#E8584A': '#D7372A', '#0B1520': '#F3F5F7',
        '#0B1620': '#F3F5F7', '#1E3446': '#EEF1F4', '#2A2212': '#FFF7E8', '#5A4520': '#F2D9A6', '#5C6F80': '#A3ADB7', '#B5E6FF': '#123F73'}
for a, b in CMAP.items():
    c = re.sub(a, b, c, flags=re.I)
c = re.sub(r'(color:\s*\$\{[^}]*?)"@BG@"', r'\1"#FFFFFF"', c)
c = c.replace('color:@BG@', 'color:#FFFFFF').replace('color: @BG@', 'color: #FFFFFF')
c = c.replace('--bg:@BG@', '--bg:#F3F5F7').replace('@BG@', '#F3F5F7').replace('@INK@', '#0E1A24')
c = c.replace('family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700', 'family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600')
c = c.replace('"Space Grotesk", Inter, sans-serif', '"IBM Plex Sans", sans-serif').replace('"Space Grotesk"', '"IBM Plex Sans"')
c = re.sub(r'\bInter\b', '"IBM Plex Sans"', c).replace('font: 14px/1.45 "IBM Plex Sans"', 'font: 15px/1.5 "IBM Plex Sans"')
c = c.replace('"IBM Plex Sans", system-ui', '"IBM Plex Sans", system-ui').replace("font-weight:700", "font-weight:600").replace(' · ', ', ')
c = c.replace('content="#F3F5F7">', 'content="#F3F5F7">', 1).replace('black-translucent', 'default').replace('class="darktiles"', '').replace('className: "darktiles", ', '')
extra = '''
.kick { font-size: 13px; font-weight: 500; letter-spacing: 0; text-transform: none; color: var(--ink2); }
.card { border-radius: 12px; } .chip { border-radius: 4px; }
.apps a { font: 600 19px "IBM Plex Sans", sans-serif; letter-spacing: 0; color: #7A8794; text-transform: none; } .apps a + a { border-left: 0; } .apps a[aria-current="page"] { color: var(--ink); }
.seg, .pills { border-radius: 8px; } .seg button, .pill { border-radius: 6px; }
.darktiles { filter: none !important; } .leaflet-container { background: #F3F5F7; }
th { letter-spacing: 0 !important; text-transform: none !important; }
:focus-visible { outline: 2px solid #2F80D1; outline-offset: 2px; }
'''
c = c.replace('</style>', extra + '</style>', 1)
c = re.sub(r'>SKI DAY<', '>Ski Day<', c).replace('>COMMUTE<', '>Commute<')
# The same Ski Day icon and a branded tab title (Dec 4, Ian).
import urllib.parse
_icon = 'data:image/svg+xml,' + urllib.parse.quote(open(os.path.join(here, 'src', 'icon.svg'), encoding='utf-8').read().strip())
c = c.replace('<link rel="icon" href="data:,">', f'<link rel="icon" type="image/svg+xml" href="{_icon}">\n<link rel="apple-touch-icon" href="/ski-logger/apple-touch-icon.png">', 1)
c = c.replace('<title>Commute</title>', '<title>Commute | Ski Day</title>', 1)
assert 'image/svg+xml' in c and 'Commute | Ski Day' in c
# "How the forecast did" (approved Dec 1): reads the accuracy block the logger adds to commute_dashboard.json.
ACC = r"""
function accCard(desk) {
  const A = D.accuracy; if (!A) return "";
  const NM = { to_work: "To work, 5 to 10 AM", to_home: "Home, 2 to 8 PM" };
  const anyG = DIRS.some(dk => (A.by_dir[dk] || {}).graded);
  const col = dk => { const x = A.by_dir[dk] || { graded: 0, days: [], pending: [] };
    if (!x.graded) return `<div style="display:flex;flex-direction:column;gap:8px;min-width:0"><div style="font-size:14px;color:var(--ink2)">${NM[dk]}</div><div style="font-size:20px;font-weight:600">No graded days yet</div><div class="small muted">${x.pending.length ? `Saved for ${x.pending.map(d => dayName(d)).join(", ")}; graded once the drive is logged.` : "The next workday's forecast is saved before its rush, then graded once the drive is logged."}</div></div>`;
    const ds = x.days.slice().reverse(), last = x.days[0];
    const dots = ds.map(d => `<div style="display:flex;flex-direction:column;align-items:center;gap:4px;min-width:0" title="${esc(dayName(d.date))}: said worst +${d.pred_worst[1]} min at ${slotLabel(d.pred_worst[0])}, logged +${d.worst[1]} min at ${slotLabel(d.worst[0])}"><span style="display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;font-size:12px;font-weight:600;color:#fff;background:${d.hit ? "#2E9D5B" : "#C97F00"}">${d.hit ? "✓" : "✗"}</span><span style="font-size:11px;color:var(--ink2);white-space:nowrap">${desk ? dayName(d.date).replace(/^(\w+), \w+ (\d+)$/, "$1 $2") : +d.date.slice(8)}</span></div>`).join("");
    return `<div style="display:flex;flex-direction:column;gap:12px;min-width:0"><div style="font-size:14px;color:var(--ink2)">${NM[dk]}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px"><div><div style="font-size:30px;font-weight:600;line-height:1.1">${x.mean_off_min != null ? x.mean_off_min.toFixed(1) + " min" : "n/a"}</div><div class="small muted">off on average, hour by hour</div></div>
      <div><div style="font-size:30px;font-weight:600;line-height:1.1">${x.hits} of ${x.avg_of}</div><div class="small muted">rushes caught</div></div></div>
      <div style="display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:4px">${dots}</div>
      <p style="margin:0;font-size:13px">${esc(dayName(last.date))}: said worst +${last.pred_worst[1]} min at ${slotLabel(last.pred_worst[0])}, logged +${last.worst[1]} min at ${slotLabel(last.worst[0])}. ${last.hit ? "Rush caught." : "Missed."}</p></div>`; };
  const sep = desk ? "padding-left:28px;border-left:1px solid var(--line)" : "padding-top:16px;border-top:1px solid var(--line)";
  const n = Math.max(...DIRS.map(dk => (A.by_dir[dk] || {}).avg_of || 0));
  const sub = anyG ? `Last ${n} graded workday${n === 1 ? "" : "s"}. Each forecast is saved before its rush starts, then checked against the logged drive.` : "Each forecast is saved before its rush starts, then checked against the logged drive. Grading started Dec 2.";
  const body = `<div style="display:grid;grid-template-columns:${desk ? "minmax(0,1fr) minmax(0,1fr)" : "minmax(0,1fr)"};gap:${desk ? 28 : 18}px">${col("to_work")}<div style="${sep};min-width:0">${col("to_home")}</div></div>
    <p class="small muted" style="margin:0">Caught means the logged worst moment fell inside the forecast rush, give or take 15 minutes, or both said no rush. Off is the average gap between forecast and logged minutes, every 15 minutes across the window. How many days back each hour is in the usual-week cards.</p>`;
  return card("acc", "How the forecast did", sub, body);
}
"""
c = c.replace('function mapCard() {', ACC + 'function mapCard() {', 1)
c = c.replace('plannerCard(dk) + weekCard(false) + mapCard()', 'plannerCard(dk) + weekCard(false) + accCard(false) + mapCard()', 1)
c = c.replace('${weekCard(true)}<div class="grid3">', '${weekCard(true)}${accCard(true)}<div class="grid3">', 1)
assert c.count('accCard(') == 3, c.count('accCard(')
os.makedirs(os.path.join(here, '..', 'light', 'commute'), exist_ok=True)
open(os.path.join(here, '..', 'light', 'commute', 'index.html'), 'w', encoding='utf-8').write(c)
print('commute', len(c), sorted(set(re.findall(r'#[0-9A-Fa-f]{6}\b', c)))[:40])
