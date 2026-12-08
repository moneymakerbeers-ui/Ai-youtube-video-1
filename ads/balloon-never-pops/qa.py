#!/usr/bin/env python3
import sys, json, subprocess, numpy as np, os
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as r

mp4 = sys.argv[1]
pr = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-count_frames', '-of', 'json', mp4],
                               capture_output=True, text=True, check=True).stdout)
v = [s for s in pr['streams'] if s['codec_type'] == 'video'][0]
a = [s for s in pr['streams'] if s['codec_type'] == 'audio'][0]
print('video', v['codec_name'], v['width'], v['height'], v['pix_fmt'], v['r_frame_rate'], 'frames', v['nb_read_frames'],
      'dur', v.get('duration'), 'colour', v.get('color_space'), v.get('color_transfer'), v.get('color_primaries'))
print('audio', a['codec_name'], a['sample_rate'], a['channels'], 'dur', a.get('duration'))
print('container duration', pr['format']['duration'])
fails = []
if (v['codec_name'], v['width'], v['height'], v['pix_fmt'], v['r_frame_rate']) != ('h264', 1080, 1920, 'yuv420p', '30/1'):
    fails.append('video format')
if int(v['nb_read_frames']) != r.NF: fails.append('frame count')
if a['codec_name'] != 'aac': fails.append('audio codec')

# decode every frame
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', mp4, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, 1920, 1080, 3)
print('decoded frames', fr.shape[0])
worst_corner = 255; edge_issues = []
for i, f in enumerate(fr):
    t = i / 30
    corners = np.concatenate([f[:40, :40].reshape(-1, 3), f[:40, -40:].reshape(-1, 3), f[-40:, :40].reshape(-1, 3), f[-40:, -40:].reshape(-1, 3)])
    if r.T_ZOOM0 <= t < r.T_ZOOM1:               # the zoom deliberately scales the scene past the frame edges
        continue
    grid = t >= r.T_VEC                          # reveal part: a faint canvas grid (values >= 232) is intended
    if not grid:
        worst_corner = min(worst_corner, int(corners.min()))
    th_ = 225 if grid else 245
    # balloon never cropped: top, bottom and right frame edges must be white; left edge only the arrow shaft may touch
    rmask = np.ones(1920, bool)
    if t < 0.4: rmask[800:960] = False          # hook: the arrow itself exits on the right; nothing else may
    right = f[rmask, -3:].min(); top = f[:3].min(); bottom = f[-3:].min()
    left = f[:, :3].min(axis=(1, 2)); left_dark_rows = np.where(left < th_)[0]
    bad_left = left_dark_rows[(left_dark_rows < 800) | (left_dark_rows > 1100)] if t >= 0.4 else np.array([])   # arrow shaft rows
    if right < th_ or top < th_ or bottom < th_ or len(bad_left):
        edge_issues.append((i, int(right), int(top), int(bottom), len(bad_left)))
print('min value in the four corner patches (frames before the vector reveal):', worst_corner, '(255 = pure white)')
if worst_corner < 254: fails.append('background not white')
print('frames touching an edge:', edge_issues[:10], 'count', len(edge_issues))
if edge_issues: fails.append('edge contact (possible crop)')

texts = [r.counter_text(r.counter_mm(i / 30)) for i in range(int(0.4 * 30), r.NF_MAIN)]
print('counter first/last:', texts[0], '->', texts[-1], '| distinct values', len(set(texts)))
zero = [s for s in texts if not any(c in '123456789' for c in s.split()[0])]
if zero: fails.append('counter shows zero')
mono = all(r.counter_mm((i + 1) / 30) < r.counter_mm(i / 30) for i in range(12, 209))
print('counter strictly decreasing:', mono)

# ---- speed-reading part ----
import timeline as TL
min_f = min(e['n'] for e in TL.SCHEDULE if e['kind'] in ('word', 'number', 'brand'))
max_wpm = 60 * 30 / min_f
print(f'shortest word display: {min_f} frames -> top presentation rate {max_wpm:.0f} wpm (ceiling 600)')
if max_wpm > 600: fails.append('reading speed above 600 wpm')
f_rsvp = int(round(r.T_RSVP * 30))
out_of_frame = []
for i in range(f_rsvp, fr.shape[0]):
    band = fr[i, 700:1110].min(2)                # rows of the word
    cols = np.where((band < 200).any(0))[0]
    if len(cols) and (cols.min() < 40 or cols.max() > 1040):
        out_of_frame.append((i, int(cols.min()), int(cols.max())))
print('RSVP frames with ink within 40 px of a side:', out_of_frame[:5], 'count', len(out_of_frame))
if out_of_frame: fails.append('word too close to the frame edge')
# flash safety (WCAG 2.3.1-style proxy): a "flash" = a pair of opposing changes of relative luminance
# >= 10 % of max over >= 25 % of the frame; at most 3 per second.
sub = fr[:, ::8, ::8].astype(np.float32) / 255.0          # 1/64 of the pixels: enough for area fractions
lum = 0.2126 * sub[..., 0] + 0.7152 * sub[..., 1] + 0.0722 * sub[..., 2]
d = np.diff(lum, axis=0)
big_up = ((d > 0.10).mean((1, 2)) >= 0.25); big_dn = ((d < -0.10).mean((1, 2)) >= 0.25)
ev = np.where(big_up | big_dn)[0]
worst = 0
for i in range(len(d)):
    w_ = big_up[i:i + 30].sum() + big_dn[i:i + 30].sum()
    worst = max(worst, int(w_) // 2)
print(f'large-area luminance transitions: {len(ev)} at frames {ev[:10].tolist()}; worst flashes in any 1 s: {worst}')
print(f'largest frame-to-frame mean luminance change: {np.abs(d.mean((1, 2))).max() * 100:.2f} % (frame {int(np.abs(d.mean((1, 2))).argmax())})')
if worst > 3: fails.append('flash rate')

# contact sheets from the delivered file
font = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 34)
def sheet(ts, name):
    tw, th = 360, 640
    sh = Image.new('RGB', (3 * tw + 40, 2 * (th + 50) + 20), (60, 60, 60))
    d = ImageDraw.Draw(sh)
    for k, t in enumerate(ts):
        i = min(int(round(t * 30)), fr.shape[0] - 1)
        im = Image.fromarray(fr[i]).resize((tw, th), Image.LANCZOS)
        x = 10 + (k % 3) * (tw + 10); y = 10 + (k // 3) * (th + 50)
        sh.paste(im, (x, y + 44)); d.text((x, y + 2), f't = {t:.1f} s (frame {i})', font=font, fill=(255, 255, 255))
    sh.save(f'{HERE}/out/{name}')
sheet([0.3, 1.0, 2.5, 4.0, 5.8, 6.9], 'contact_sheet.png')
if fr.shape[0] > r.NF_MAIN:
    sheet([7.5, 8.5, 9.5, 10.5, 11.0, 12.4], 'contact_sheet_reveal.png')
    sheet([12.85, 13.5, 15.85, 18.5, 20.35, 21.7], 'contact_sheet_reading.png')
    sheet([23.85, 25.2, 25.6, 26.2, 26.3, r.DUR - 0.05], 'contact_sheet_brand.png')
print('RESULT', 'FAILED: ' + ', '.join(fails) if fails else 'PASSED (mechanical checks)')
