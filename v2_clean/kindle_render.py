"""Render the live Delhi PM2.5 forecast as one 1072 x 1448 grayscale PNG for a Kindle Paperwhite 3 (e-ink screensaver).

Reads the live JSON files written by live_refresh.py (live_frame.json, live_meta.json) plus stations.json, and always writes a
valid PNG: a "Forecast unavailable" card replaces the forecast when the data are missing, unreadable or older than --max-age-hours.

    python kindle_render.py --live-dir live_export --out kindle_forecast.png
    python kindle_sample.py                     # docs/kindle_forecast_sample.png from the stored live files (preview, no deploy)

Layout (the Kindle draws its own clock in y 0-170 and battery in y 1380-1448, so both strips stay white).
All times are IST (Asia/Kolkata); the live files already use IST wall-clock hours.
"""
import argparse, json, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

W, H = 1072, 1448
TOP_BLANK, BOTTOM_BLANK_FROM = 170, 1380
MARGIN = 40
PICK = (1, 6, 24)                       # preferred forecast horizons (hours ahead)
MAX_AGE_H = 3.0
THRESH = 0.05                           # arrow threshold vs the current value (5 %)
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

_FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), 'mpl-data', 'fonts', 'ttf')
REG, BOLD = os.path.join(_FONT_DIR, 'DejaVuSans.ttf'), os.path.join(_FONT_DIR, 'DejaVuSans-Bold.ttf')


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else REG, max(28, size))      # nothing below 28 px on e-ink


def width(draw, s, f):
    return draw.textlength(s, font=f)


def naqi(v):
    """Indian NAQI category for PM2.5 (ug/m3, 24 h breakpoints)."""
    return 'Good' if v <= 30 else 'Satisfactory' if v <= 60 else 'Moderate' if v <= 90 else 'Poor' if v <= 120 else 'Very Poor' if v <= 250 else 'Severe'


SHORT = [('Dr. ', ''), (' Shooting Range', ''), ('Jawaharlal Nehru Stadium', 'JLN Stadium'), (' National Stadium', ' Stadium'),
         ('Mathura Road', 'Mathura Rd'), (' Marg', ''), ('-Sector ', ' Sec '), (' Crossing', ' Xing')]


def short_name(name, draw, f, max_px):
    for a, b in SHORT:
        name = name.replace(a, b)
    name = name.strip()
    while width(draw, name, f) > max_px and len(name) > 3:       # last resort: cut and add an ellipsis
        name = name.rstrip('…')[:-1].rstrip() + '…'
    return name


def arrow(now, fc):
    return '↑' if fc > now * (1 + THRESH) else '↓' if fc < now * (1 - THRESH) else '→'


def fmt_hm(ts):
    return ts.strftime('%H:%M')


# ------------------------------------------------------------------------------------------------ data
def load_data(live_dir, stations_file, now_ist, max_age_h):
    """Return (data, last_good_ts, reason). data is None when the forecast cannot be shown."""
    last_good = None
    try:
        meta = json.load(open(os.path.join(live_dir, 'live_meta.json'), encoding='utf-8'))
        frame = json.load(open(os.path.join(live_dir, 'live_frame.json'), encoding='utf-8'))
        names = {s['id']: s['name'] for s in json.load(open(stations_file, encoding='utf-8'))}
        import pandas as pd
        t0 = pd.Timestamp(frame['timestamp'])                         # observation hour, IST wall clock
        last_good = t0
        age = (now_ist - t0) / pd.Timedelta(hours=1)
        if age > max_age_h:
            return None, last_good, f'data are {age:.1f} h old'
        rows = []
        for s in frame['stations']:
            if not s.get('observed_now', True) or not s.get('predicted_24h'):
                continue                                              # only stations that really reported this hour
            rows.append({'id': s['station_id'], 'name': names.get(s['station_id'], f"Station {s['station_id']}"), 'now': float(s['current_pm25']),
                         'pred': [float(x) for x in s['predicted_24h']], 'obs': s.get('observed_24h')})
        if len(rows) < 5:
            return None, last_good, 'too few stations reporting'
        rows.sort(key=lambda r: -r['now'])
        n_pred = min(len(r['pred']) for r in rows)
        hours = []
        for h in PICK:
            hh = min(h, n_pred)                                       # nearest available horizon
            if hh not in hours:
                hours.append(hh)
        return {'t0': t0, 'rows': rows[:5], 'hours': hours, 'age': age}, last_good, ''
    except Exception as e:                                            # missing / broken files: still return an image
        return None, last_good, f'{type(e).__name__}: {e}'


# ------------------------------------------------------------------------------------------------ drawing
def chart_image(row, t0, hours_ahead, size):
    """Observed last 24 h (solid) + forecast (dashed) for one station, as a grayscale PIL image of the given pixel size."""
    import pandas as pd
    w, h = size; dpi = 100
    lw = 4 * 72 / dpi                                                  # 4 px line width
    fig = plt.figure(figsize=(w / dpi, h / dpi), dpi=dpi)
    ax = fig.add_axes([0.135, 0.205, 0.845, 0.775])
    plt.rcParams['font.family'] = font_manager.FontProperties(fname=REG).get_name()
    fs = 28 * 72 / dpi                                                 # 28 px labels
    obs = row.get('obs')
    t_obs = [(-23 + i) for i in range(24)]
    if obs and len(obs) == 24:
        xo = [x for x, v in zip(t_obs, obs) if v is not None]
        yo = [v for v in obs if v is not None]
        if len(yo) >= 2:
            ax.plot(t_obs, [np.nan if v is None else v for v in obs], color='black', lw=lw, solid_capstyle='butt', zorder=3)
    xf = [0] + list(range(1, len(row['pred']) + 1))
    yf = [row['now']] + row['pred']
    ax.plot(xf, yf, color='black', lw=lw, linestyle=(0, (4, 2.2)), zorder=3)
    ax.axvline(0, color='black', lw=3 * 72 / dpi, zorder=2)
    top = max(max(yf), max([v for v in (obs or []) if v is not None] or [0])) * 1.12
    ax.set_ylim(0, max(top, 60)); ax.set_xlim(-24, len(row['pred']) + 0.5)
    ax.text(0.6, 0.97, 'now', transform=ax.get_xaxis_transform(), fontsize=fs, fontweight='bold', va='top')
    # x ticks every 6 clock hours, labelled in IST
    ticks, labels = [], []
    for x in range(-24, len(row['pred']) + 1):
        t = t0 + pd.Timedelta(hours=x)
        if t.hour % 6 == 0:
            ticks.append(x); labels.append(f'{t.hour:02d}:00')
    ax.set_xticks(ticks); ax.set_xticklabels(labels, fontsize=fs)
    ax.tick_params(axis='y', labelsize=fs, length=0); ax.tick_params(axis='x', length=8, width=3, labelsize=fs)
    ax.grid(axis='y', color='#B8B8B8', lw=2 * 72 / dpi, zorder=0); ax.set_axisbelow(True)
    for s in ('top', 'right', 'left'):
        ax.spines[s].set_visible(False)
    ax.spines['bottom'].set_linewidth(3 * 72 / dpi)
    ax.set_ylabel('PM2.5 (µg/m³)', fontsize=fs, labelpad=6)
    fig.canvas.draw()
    img = Image.frombuffer('RGBA', fig.canvas.get_width_height(), bytes(fig.canvas.buffer_rgba()), 'raw', 'RGBA', 0, 1).convert('L')
    plt.close(fig)
    return img


def render_forecast(data):
    img = Image.new('L', (W, H), 255); d = ImageDraw.Draw(img)
    t0, rows, hours = data['t0'], data['rows'], data['hours']
    d.text((MARGIN, 190), 'Delhi air quality forecast', font=font(48, True), fill=0)
    d.text((MARGIN, 252), 'EcoTwin · WA-TGCN · PM2.5 (µg/m³)', font=font(30), fill=0)
    l1 = f"Observed at {fmt_hm(t0)} IST" + (f" · {data['age']:.0f} h old" if data.get('age', 0) > MAX_AGE_H else '')   # warn when older than 3 h
    f30 = font(30)
    l2 = 'Predicted for ' + ', '.join(fmt_hm(t0 + __import__('pandas').Timedelta(hours=h)) for h in hours) + ' (' + ', '.join(f'+{h}h' for h in hours) + ')'
    d.text((MARGIN, 300), l1 + ' · ' + l2 if width(d, l1 + ' · ' + l2, f30) <= W - 2 * MARGIN else l1, font=f30, fill=0)
    y_after_time = 340
    if width(d, l1 + ' · ' + l2, f30) > W - 2 * MARGIN:                # explicit second line when one line is too wide
        d.text((MARGIN, 340), l2, font=f30, fill=0); y_after_time = 380

    # table
    x_cols = [MARGIN, 340, 560, 710, 860]                              # station | now | h1 | h2 | h3 (left edges)
    right = W - MARGIN
    y = y_after_time + 24
    head_h, row_h = 62, 84
    fh = font(30, True)
    d.text((x_cols[0], y + 14), 'Station', font=fh, fill=0)
    d.text((x_cols[1], y + 14), 'Now', font=fh, fill=0)
    for k, h in enumerate(hours):
        d.text((x_cols[2 + k], y + 14), f'+{h}h', font=fh, fill=0)
    d.rectangle([MARGIN, y + head_h - 3, right, y + head_h - 1], fill=0)   # the one 3 px line, under the header
    y += head_h + 6
    fn, fv, fc_ = font(32), font(34, True), font(28)
    for r in rows:
        d.text((x_cols[0], y + 22), short_name(r['name'], d, fn, x_cols[1] - x_cols[0] - 16), font=fn, fill=0)
        d.text((x_cols[1], y + 2), f"{r['now']:.0f}", font=fv, fill=0)
        d.text((x_cols[1], y + 42), naqi(r['now']), font=fc_, fill=0)
        for k, hh in enumerate(hours):
            v = r['pred'][hh - 1]
            d.text((x_cols[2 + k], y + 22), f'{arrow(r["now"], v)} {v:.0f}', font=fv, fill=0)
        y += row_h
    # chart for the worst station
    y += 18
    top = r0 = rows[0]
    title = f"{short_name(top['name'], d, font(30, True), W - 2 * MARGIN)} — last 24 h and forecast"
    d.text((MARGIN, y), title, font=font(30, True), fill=0)
    y += 44
    ch = BOTTOM_BLANK_FROM - 8 - y
    img.paste(chart_image(top, t0, hours, (W - 2 * MARGIN, ch)), (MARGIN, y))
    return img


def render_unavailable(last_good):
    img = Image.new('L', (W, H), 255); d = ImageDraw.Draw(img)
    f1, f2 = font(56, True), font(32)
    s = 'Forecast unavailable'
    d.text(((W - width(d, s, f1)) / 2, 560), s, font=f1, fill=0)
    msg = f"Last good data: {last_good.strftime('%H:%M, %d %b')} IST" if last_good is not None else 'No recent data received'
    d.text(((W - width(d, msg, f2)) / 2, 660), msg, font=f2, fill=0)
    return img


def render(live_dir, stations_file, now_ist=None, max_age_h=MAX_AGE_H, verbose=True):
    import pandas as pd
    now_ist = now_ist or pd.Timestamp.now(tz='Asia/Kolkata').tz_localize(None)
    data, last_good, reason = load_data(live_dir, stations_file, now_ist, max_age_h)
    if data is not None:
        try:
            return render_forecast(data), ''
        except Exception as e:
            reason = f'render error: {type(e).__name__}: {e}'
    if verbose:
        print('forecast unavailable:', reason, file=sys.stderr)
    return render_unavailable(last_good), reason


def save(img, out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.convert('L').save(out, 'PNG', optimize=True)
    return os.path.getsize(out)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Render the Kindle e-ink forecast image')
    ap.add_argument('--live-dir', default=os.path.join(REPO, 'frontend', 'public', 'data', 'live'))
    ap.add_argument('--stations', default=os.path.join(REPO, 'frontend', 'public', 'data', 'stations.json'))
    ap.add_argument('--out', default='kindle_forecast.png')
    ap.add_argument('--max-age-hours', type=float, default=MAX_AGE_H)
    ap.add_argument('--now', default=None, help='override "now" (IST, e.g. "2026-11-15 17:00") for previews')
    a = ap.parse_args()
    import pandas as pd
    img, why = render(a.live_dir, a.stations, pd.Timestamp(a.now) if a.now else None, a.max_age_hours)
    size = save(img, a.out)
    print(f'wrote {a.out}: {img.size[0]}x{img.size[1]} mode {img.mode}, {size / 1024:.0f} KB' + (f' (unavailable card: {why})' if why else ''))
