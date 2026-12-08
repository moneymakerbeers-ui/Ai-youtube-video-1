"""Shared timeline for picture (render.py) and sound (audio.py). All times in seconds, 30 fps."""
FPS = 30
MAIN = 7.0                                     # the original never-pops ad

# phrase-by-phrase question (each phrase replaces the previous one)
PHRASE_TIMES = [7.40, 7.90, 8.40, 8.90, 9.40, 9.90]
PHRASE_TEXT = ["Did you know", "you've been watching", "this balloon", "about to pop",
               "for 7 seconds…", "…while this balloon"]
T_REV = 10.40                                  # "doesn't exist at all?" + pixelate -> vectors
T_VEC = T_REV + 0.30
T_PRIM = T_REV + 1.30                          # shapes separate into primitives
T_ZOOM0 = T_PRIM + 0.90                        # zoom into the sentence
T_ZOOM1 = T_ZOOM0 + 0.55
T_RSVP = T_ZOOM1 + 0.10                        # one-word-at-a-time reading starts

# ---- speed-reading sequence -------------------------------------------------------------
# Rates are whole frames per word at 30 fps: 6f=300, 5f=360, 4f=450, 3f=600 wpm.
# Ceiling 600 wpm: below the ~720 wpm (12 words/s) at which Potter found sentence recall still
# excellent, well above the ~238 wpm average silent reading rate (Brysbaert 2019).
# Each sentence: (text, frames per word (int or pattern), wpm shown in the readout, style)
SENTENCES = [
    ("Did you know your brain can also read this fast?", 5, 360, 'fast'),
    ("Right now, you're reading 450 words per minute.", 4, 450, 'fast'),
    ("That's almost twice as fast as normal reading.", 4, 450, 'fast'),
    ("Even if you miss a few words, your brain still gets it.", (3, 4), 514, 'fast'),
    ("And the words keep getting faster and faster and faster.", 3, 600, 'fast'),
    (None, 12, None, 'pause'),                  # 0.4 s breath before the brand
    ("This is Emporia.", 5, 360, 'brand'),
    ("We do the marketing for your company or your product,", 5, 360, 'brand'),
    ("and we cover all of marketing psychology.", 5, 360, 'brand'),
]
COMMA_PAUSE, END_PAUSE, HOLD_NUMBER, HOLD_BRAND = 3, 6, 4, 12
END_CARD = 81                                  # frames of the gold end card (+ 'Follow our page')
T_CTA = 20                                     # end-card frame at which 'Follow our page' pops in

def _orp(word):
    letters = [i for i, c in enumerate(word) if c.isalnum() or c == "'"]
    L = len(letters)
    k = 0 if L <= 1 else 1 if L <= 5 else 2 if L <= 9 else 3 if L <= 13 else 4
    return letters[min(k, L - 1)] if letters else 0

def build_schedule():
    """list of dicts: word, f0 (absolute frame), n, wpm, style, orp, kind"""
    out, f = [], int(round(T_RSVP * FPS))
    for text, fpw, wpm, style in SENTENCES:
        if style == 'pause':
            out.append(dict(word=None, f0=f, n=fpw, wpm=None, style='pause', orp=0, kind='pause')); f += fpw
            continue
        words = text.split()
        for i, w in enumerate(words):
            n = fpw[i % 2] if isinstance(fpw, tuple) else fpw
            kind = 'word'
            core = w.strip('.,?!')
            if core.isdigit():
                n += HOLD_NUMBER; kind = 'number'
            if core.lower() == 'emporia':
                n += HOLD_BRAND; kind = 'brand'
            if w.endswith(','):
                n += COMMA_PAUSE
            if w.endswith(('.', '?', '!')):
                n += END_PAUSE
            out.append(dict(word=w, f0=f, n=n, wpm=wpm, style=style, orp=_orp(w), kind=kind))
            f += n
    out.append(dict(word='Emporia', f0=f, n=END_CARD, wpm=None, style='end', orp=0, kind='end'))
    f += END_CARD
    return out, f

SCHEDULE, _END_FRAME = build_schedule()
DUR = _END_FRAME / FPS
