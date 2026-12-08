# The balloon that never pops (7 s vertical ad)

Deliverables (1080x1920, 30 fps, H.264 yuv420p BT.709, AAC 48 kHz stereo):
- `deliverable/balloon_never_pops_full_9x16.mp4`: **28.13 s, 844 frames**: the ad, the reveal, the speed-reading sequence and the Emporia end card. Contact sheets: `contact_sheet.png` (0-7 s), `contact_sheet_reveal.png` (7-12.4 s), `contact_sheet_reading.png` (12.8-21.7 s), `contact_sheet_brand.png` (23.9-28.1 s).
- `deliverable/balloon_never_pops_9x16.mp4`: the original 7.0 s loop version (210 frames).

## The reveal (7.0-12.6 s)
- 7.0-7.6 s the camera eases back to a reading framing. The question then appears phrase by phrase, each phrase replacing the last (Poppins Bold 80 px, centred at y=400, 0.10 s ease-in, 0.07 s fade-out, 0.5 s on screen each): 7.40 "Did you know" · 7.90 "you've been watching" · 8.40 "this balloon" · 8.90 "about to pop" · 9.40 "for 7 seconds…" · 9.90 "…while this balloon" · 10.40 "doesn't exist at all?" (red, stays until the zoom). A soft tick marks each phrase.
- At 10.40 s the frozen photoreal frame pixelates (block size 1 -> 48 px, small RGB split, no flashes), 10.70-10.96 s it dissolves into vector shapes that draw on: the dented outline with editing nodes, a blue selection box, flat fills with the water as a straight chord, a line-and-triangle arrow, a faint canvas grid. The counter's glyphs turn into red placeholder blocks.
- 11.70 s the shapes separate into primitives with a slight overshoot: the outline becomes a circle, the arrow head backs off as a triangle, the knot drops away as a triangle.
- Sound: faint creaks and UI ticks under the text, a low swell, a bit-crushed glitch with stutter at the reveal, blips as the shapes resolve and separate, then a quiet hum.

## Speed reading + Emporia (12.6-28.13 s)
All timings live in `timeline.py`, shared by picture and sound.
- 12.60-13.15 s: the camera dives into the red sentence (scale 1 -> 3.6 about its centre, ease-in, 16-sample motion blur; the sentence is re-set in type at each size so it stays sharp) while everything dissolves to white. Two guide lines with red ticks draw out of the fixation point.
- From 13.27 s: one word at a time (RSVP), black Poppins Bold 124 px, each word aligned so its optimal recognition point (red letter: 2nd letter of 2-5-letter words, 3rd of 6-9, 4th of 10-13) sits on the fixed ticks; numbers fully red. Pauses: comma +3 frames, sentence end +6, the number "450" +4. A red readout at the bottom counts the presentation rate up as it changes.
  - "Did you know your brain can also read this fast?" 5 frames/word = 360 wpm
  - "Right now, you're reading 450 words per minute." 4 f = 450 wpm
  - "That's almost twice as fast as normal reading." 4 f = 450 wpm (450 / 238 = 1.9x)
  - "Even if you miss a few words, your brain still gets it." alternating 3/4 f ≈ 514 wpm
  - "And the words keep getting faster and faster and faster." 3 f = 600 wpm
  - 0.4 s breath, readout fades out.
  - "This is Emporia." / "We do the marketing for your company or your product," / "and we cover all of marketing psychology." at 5 f = 360 wpm; "Emporia" in a gold gradient (#F7E08A -> #C9971C -> #8C6510), 136 px, held 12 extra frames.
- 25.43-28.13 s: end card, gold "Emporia" 168 px with a highlight sweep and a thin gold rule; at 26.10 s a red "Follow our page" button (white Poppins Bold 60 px) pops in below it with a small overshoot and a two-note chime.
- Why these speeds: average adult silent reading is about 238 wpm for non-fiction (Brysbaert 2019, a meta-analysis of 190 studies). In RSVP, comprehension matches normal reading up to about 350 wpm and drops beyond (Di Nocera & Ricciardi 2018); sentences shown at 12 words/s (720 wpm) are still recalled well, which is about the perceptual ceiling (Potter). The top speed here is 600 wpm, below that ceiling; the readout shows the per-word presentation rate (pauses at punctuation excluded, as RSVP readers report it).
- Sound: a rising whoosh and a soft thump into the words, a very soft tick per word whose pitch climbs with the speed, a rising filtered pad cut dead at the breath, a warm Dmaj9 chord with shimmer on "Emporia", a second bloom and sparkles on the end card, fading to silence.
- QA (`qa.py`): top rate <= 600 wpm from the schedule, no word ink within 40 px of a side, flash proxy (opposing luminance changes >= 10 % over >= 25 % of the frame, at most 3 per second): 0 found; largest frame-to-frame mean luminance change 2.3 %.

## How it is made
- Two stills from Higgsfield (GPT Image 2.6): `assets/balloon.png` (high quality, 2k, 2 credits) and `assets/arrow.png` (medium, 2k, 1.75 credits). 3.75 credits in total.
- Everything else is code (`render.py`): a backward-mapped cone dent (row-wise inverted horizontal displacement, `(1-x)^1.8` cone profile, smoothstep decay inside the balloon so the far side never moves), stretch shading, highlight lines converging on the tip, a radial water ripple only inside the balloon mask, a damped-spring wobble, multiply-blended arrow with temporal-supersampled motion blur and a damped bending vibration, a speed ramp into slow motion at impact, a 0.28 s shake and a 1.15x eased push-in that pivots on the contact point. Rendered on a 1.5x canvas and area-downsampled.
- Counter: Poppins Bold 118 px, #E10000, centred at y=1640, log-space monotone curve 120 mm -> 0.000262 mm, tabular digit cells, never shows 0.
- Sound (`audio.py`): synthesised in numpy (Karplus-Strong twang, filtered-noise whooshes, pitch-dropping impact, rising drone, accelerating heartbeat, hard cut to near-silence at 5.5 s with latex creaks). Full version: fixed gain (+8.1 dB) + limiter at mux (no dynamic loudnorm, so the quiet passages stay quiet): -14.7 LUFS integrated, true peak -1.6 dBTP.
- Loop (7 s version): the first frame's close-up tip sits on the same screen point as the last frame's tip.

## Rebuild
```
pip install opencv-python-headless scipy pillow numpy
python3 render.py && python3 audio.py && ./mux.sh
python3 qa.py out/balloon_never_pops_full_9x16.mp4
```
`python3 render.py still 2.5 6.9` writes single frames to `out/` for quick looks.

## Rights
Stills generated for this project (Higgsfield jobs e65104dc… and 79de6779…). Poppins is under the SIL Open Font License 1.1 (The Poppins Project Authors). Sound is synthesised here; no third-party audio.
