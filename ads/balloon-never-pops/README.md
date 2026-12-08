# The balloon that never pops (7 s vertical ad)

Deliverables (1080x1920, 30 fps, H.264 yuv420p BT.709, AAC 48 kHz stereo):
- `deliverable/balloon_never_pops_reveal_9x16.mp4`: **14.5 s, 435 frames**, the ad plus the reveal continuation. Contact sheets: `contact_sheet.png` (0-7 s) and `contact_sheet_reveal.png` (7-14.5 s).
- `deliverable/balloon_never_pops_9x16.mp4`: the original 7.0 s loop version (210 frames).

## The reveal (7.0-14.5 s)
- 7.0-7.6 s the camera eases back to a reading framing. The question then appears phrase by phrase, each phrase replacing the last (Poppins Bold 80 px, centred at y=400, 0.10 s ease-in, 0.07 s fade-out, 0.6-0.7 s on screen each): 7.40 "Did you know" · 8.05 "you've been watching" · 8.70 "this balloon" · 9.30 "about to pop" · 9.90 "for 7 seconds…" · 10.55 "…while this balloon" · 11.25 "doesn't exist at all?" (red, stays to the end). A soft tick marks each phrase.
- At 11.25 s the frozen photoreal frame pixelates (block size 1 -> 48 px, small RGB split, no flashes), 11.55-11.81 s it dissolves into vector shapes that draw on: the dented outline with editing nodes, a blue selection box, flat fills with the water as a straight chord, a line-and-triangle arrow, a faint canvas grid. The counter's glyphs turn into red placeholder blocks.
- 12.55 s the shapes separate into primitives with a slight overshoot: the outline becomes a circle, the arrow head backs off as a triangle, the knot drops away as a triangle.
- Sound: faint creaks and UI ticks under the text, a low swell, a bit-crushed glitch with stutter at the reveal, blips as the shapes resolve and separate, then a quiet hum.

## How it is made
- Two stills from Higgsfield (GPT Image 2.6): `assets/balloon.png` (high quality, 2k, 2 credits) and `assets/arrow.png` (medium, 2k, 1.75 credits). 3.75 credits in total.
- Everything else is code (`render.py`): a backward-mapped cone dent (row-wise inverted horizontal displacement, `(1-x)^1.8` cone profile, smoothstep decay inside the balloon so the far side never moves), stretch shading, highlight lines converging on the tip, a radial water ripple only inside the balloon mask, a damped-spring wobble, multiply-blended arrow with temporal-supersampled motion blur and a damped bending vibration, a speed ramp into slow motion at impact, a 0.28 s shake and a 1.15x eased push-in that pivots on the contact point. Rendered on a 1.5x canvas and area-downsampled.
- Counter: Poppins Bold 118 px, #E10000, centred at y=1640, log-space monotone curve 120 mm -> 0.000262 mm, tabular digit cells, never shows 0.
- Sound (`audio.py`): synthesised in numpy (Karplus-Strong twang, filtered-noise whooshes, pitch-dropping impact, rising drone, accelerating heartbeat, hard cut to near-silence at 5.5 s with latex creaks). 14.5 s version: fixed gain + limiter at mux (no dynamic loudnorm, so the quiet passages stay quiet): -14.0 LUFS integrated, true peak -1.6 dBTP.
- Loop (7 s version): the first frame's close-up tip sits on the same screen point as the last frame's tip.

## Rebuild
```
pip install opencv-python-headless scipy pillow numpy
python3 render.py && python3 audio.py
ffmpeg -i out/video_noaudio.mp4 -i out/audio.wav -map 0:v -map 1:a -c:v copy \
  -af "volume=5.6dB,alimiter=limit=0.70:attack=1:release=80:level=disabled,atrim=0:14.5,afade=t=out:st=14.48:d=0.02" \
  -c:a aac -b:a 192k -ar 48000 -t 14.5 -movflags +faststart out/balloon_never_pops_reveal_9x16.mp4
python3 qa.py out/balloon_never_pops_reveal_9x16.mp4
```
`python3 render.py still 2.5 6.9` writes single frames to `out/` for quick looks.

## Rights
Stills generated for this project (Higgsfield jobs e65104dc… and 79de6779…). Poppins is under the SIL Open Font License 1.1 (The Poppins Project Authors). Sound is synthesised here; no third-party audio.
