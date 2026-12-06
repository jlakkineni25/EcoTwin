"""Preview of the Kindle image without deploying: python kindle_sample.py  ->  docs/kindle_forecast_sample.png

Uses the live files stored in frontend/public/data/live (an older run), pretends "now" is two hours after their observation hour so the
age check passes, and, when those files predate the observed_24h field, fills a DEMO history (smooth curve with noise ending at the
current value) so the chart can be previewed. Real runs of live_refresh.py write the true last 24 h. Never published anywhere.
"""
import json, os, shutil, tempfile
import numpy as np
import pandas as pd
import kindle_render as k

live = os.path.join(k.REPO, 'frontend', 'public', 'data', 'live')
tmp = tempfile.mkdtemp()
try:
    for f in ('live_meta.json', 'live_frame.json'):
        shutil.copy(os.path.join(live, f), tmp)
    fr = json.load(open(os.path.join(tmp, 'live_frame.json'), encoding='utf-8'))
    rng = np.random.default_rng(0); demo = False
    for s in fr['stations']:
        if 'observed_24h' not in s:
            demo = True
            t = np.arange(-23, 1); base = s['current_pm25'] * (1 + 0.35 * np.sin(t / 5.0)) * np.linspace(1.4, 1.0, 24)
            s['observed_24h'] = [round(float(max(5, v + rng.normal(0, 0.05 * v))), 1) for v in base[:-1]] + [s['current_pm25']]
    json.dump(fr, open(os.path.join(tmp, 'live_frame.json'), 'w'))
    now = pd.Timestamp(fr['timestamp']) + pd.Timedelta(hours=2)
    img, why = k.render(tmp, os.path.join(k.REPO, 'frontend', 'public', 'data', 'stations.json'), now)
    out = os.path.join(k.REPO, 'docs', 'kindle_forecast_sample.png')
    size = k.save(img, out)
    print(f'wrote {out} ({size / 1024:.0f} KB){" | chart history is DEMO data" if demo else ""}{" | unavailable: " + why if why else ""}')
finally:
    shutil.rmtree(tmp, ignore_errors=True)
