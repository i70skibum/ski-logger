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
c = open(os.path.join(here, '..', 'commute', 'index.html'), encoding='utf-8').read()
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
os.makedirs(os.path.join(here, '..', 'light', 'commute'), exist_ok=True)
open(os.path.join(here, '..', 'light', 'commute', 'index.html'), 'w', encoding='utf-8').write(c)
print('commute', len(c), sorted(set(re.findall(r'#[0-9A-Fa-f]{6}\b', c)))[:40])
