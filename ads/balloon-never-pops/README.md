# The balloon that never pops (7 s vertical ad)

Deliverable: `deliverable/balloon_never_pops_9x16.mp4`, 1080x1920, 30 fps, 210 frames, H.264 yuv420p (BT.709), AAC 48 kHz stereo, 7.000 s. QA contact sheet: `deliverable/contact_sheet.png`.

## How it is made
- Two stills from Higgsfield (GPT Image 2.6): `assets/balloon.png` (high quality, 2k, 2 credits) and `assets/arrow.png` (medium, 2k, 1.75 credits). 3.75 credits in total.
- Everything else is code (`render.py`): a backward-mapped cone dent (row-wise inverted horizontal displacement, `(1-x)^1.8` cone profile, smoothstep decay inside the balloon so the far side never moves), stretch shading, highlight lines converging on the tip, a radial water ripple only inside the balloon mask, a damped-spring wobble, multiply-blended arrow with temporal-supersampled motion blur and a damped bending vibration, a speed ramp into slow motion at impact, a 0.28 s shake and a 1.15x eased push-in that pivots on the contact point. Rendered on a 1.5x canvas and area-downsampled.
- Counter: Poppins Bold 118 px, #E10000, centred at y=1640, log-space monotone curve 120 mm -> 0.000262 mm, tabular digit cells, never shows 0.
- Sound (`audio.py`): synthesised in numpy (Karplus-Strong twang, filtered-noise whooshes, pitch-dropping impact, rising drone, accelerating heartbeat, hard cut to near-silence at 5.5 s with latex creaks). Normalised at mux to -14.1 LUFS integrated, true peak -1.1 dBTP.
- Loop: the first frame's close-up tip sits on the same screen point as the last frame's tip.

## Rebuild
```
pip install opencv-python-headless scipy pillow numpy
python3 render.py && python3 audio.py
ffmpeg -i out/video_noaudio.mp4 -i out/audio.wav -map 0:v -map 1:a -c:v copy \
  -af "loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:7,afade=t=out:st=6.985:d=0.015" -c:a aac -b:a 192k -t 7.0 \
  -movflags +faststart out/balloon_never_pops_9x16.mp4
python3 qa.py out/balloon_never_pops_9x16.mp4
```
`python3 render.py still 2.5 6.9` writes single frames to `out/` for quick looks.

## Rights
Stills generated for this project (Higgsfield jobs e65104dc… and 79de6779…). Poppins is under the SIL Open Font License 1.1 (The Poppins Project Authors). Sound is synthesised here; no third-party audio.
