"""Build the light preview page: v3/src -> light/index.html (same placeholders as the 2.0 build)."""
import os
here = os.path.dirname(os.path.abspath(__file__)); src = os.path.join(here, 'src')
rd = lambda f: open(os.path.join(src, f), encoding='utf-8').read()
html = (rd('shell.html').replace('/*MAPDATA*/', 'const MAPDATA = ' + rd('mapdata.json').strip() + ';')
        .replace('/*GEODATA*/', 'const GEO = ' + rd('geo.json').strip() + ';').replace('/*APPJS*/', rd('app.js')))
out = os.path.join(here, '..', 'light', 'index.html')
open(out, 'w', encoding='utf-8').write(html)
print(out, len(html))
