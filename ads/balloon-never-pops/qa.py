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
if int(v['nb_read_frames']) != 210: fails.append('frame count')
if a['codec_name'] != 'aac': fails.append('audio codec')

# decode every frame
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', mp4, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, 1920, 1080, 3)
print('decoded frames', fr.shape[0])
worst_corner = 255; edge_issues = []
for i, f in enumerate(fr):
    t = i / 30
    corners = np.concatenate([f[:40, :40].reshape(-1, 3), f[:40, -40:].reshape(-1, 3), f[-40:, :40].reshape(-1, 3), f[-40:, -40:].reshape(-1, 3)])
    worst_corner = min(worst_corner, int(corners.min()))
    # balloon never cropped: top, bottom and right frame edges must be white; left edge only the arrow shaft may touch
    rmask = np.ones(1920, bool)
    if t < 0.4: rmask[800:960] = False          # hook: the arrow itself exits on the right; nothing else may
    right = f[rmask, -3:].min(); top = f[:3].min(); bottom = f[-3:].min()
    left = f[:, :3].min(axis=(1, 2)); left_dark_rows = np.where(left < 245)[0]
    bad_left = left_dark_rows[(left_dark_rows < 800) | (left_dark_rows > 960)] if t >= 0.4 else np.array([])
    if right < 245 or top < 245 or bottom < 245 or len(bad_left):
        edge_issues.append((i, int(right), int(top), int(bottom), len(bad_left)))
print('min value in the four corner patches over all frames:', worst_corner, '(255 = pure white)')
if worst_corner < 254: fails.append('background not white')
print('frames touching an edge:', edge_issues[:10], 'count', len(edge_issues))
if edge_issues: fails.append('edge contact (possible crop)')

texts = [r.counter_text(r.counter_mm(i / 30)) for i in range(int(0.4 * 30), 210)]
print('counter first/last:', texts[0], '->', texts[-1], '| distinct values', len(set(texts)))
zero = [s for s in texts if not any(c in '123456789' for c in s.split()[0])]
if zero: fails.append('counter shows zero')
mono = all(r.counter_mm((i + 1) / 30) < r.counter_mm(i / 30) for i in range(12, 209))
print('counter strictly decreasing:', mono)

# contact sheet from the delivered file
ts = [0.3, 1.0, 2.5, 4.0, 5.8, 6.9]
font = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 34)
tw, th = 360, 640
sheet = Image.new('RGB', (3 * tw + 40, 2 * (th + 50) + 20), (60, 60, 60))
d = ImageDraw.Draw(sheet)
for k, t in enumerate(ts):
    i = min(int(round(t * 30)), 209)
    im = Image.fromarray(fr[i]).resize((tw, th), Image.LANCZOS)
    x = 10 + (k % 3) * (tw + 10); y = 10 + (k // 3) * (th + 50)
    sheet.paste(im, (x, y + 44)); d.text((x, y + 2), f't = {t:.1f} s (frame {i})', font=font, fill=(255, 255, 255))
sheet.save(f'{HERE}/out/contact_sheet.png')
print('RESULT', 'FAILED: ' + ', '.join(fails) if fails else 'PASSED (mechanical checks)')
