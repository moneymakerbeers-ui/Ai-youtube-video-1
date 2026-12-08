#!/usr/bin/env python3
"""The balloon that never pops - 7 s, 1080x1920, 30 fps. Frames are rendered in code from two stills."""
import sys, math, subprocess, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from scipy.interpolate import PchipInterpolator

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
sys.path.insert(0, HERE)
import timeline as TL
MAIN = TL.MAIN                 # the original never-pops ad
DUR = TL.DUR                   # + reveal + speed-reading sequence (from the shared timeline)
NF = int(round(FPS * DUR))
NF_MAIN = int(round(FPS * MAIN))
SS = 1.5                       # supersample factor of the working canvas
CW, CH = int(W * SS), int(H * SS)

# ---------------- assets ----------------
BAL = cv2.imread(f'{HERE}/assets/balloon.png').astype(np.float32)
BAL[1840:, :] = 255.0          # drop the generated floor shadow (a soft one is synthesised instead)
BAL[:100, :] = 255.0
ARR = cv2.imread(f'{HERE}/assets/arrow.png').astype(np.float32)

# balloon source reference
B_XE, B_YC = 331.0, 900.0      # leftmost skin point (contact point) in source px
B_CX = (331 + 1707) / 2.0
BAL_W_SRC = 1377.0
# arrow source reference
A_TIPX, A_Y = 2654.0, 580.5
A_LEN = 2654 - 25

# ---------------- world layout (output px) ----------------
BS = 0.75 * W / BAL_W_SRC                   # balloon scale src->world (75 % width)
BCX_W, BCY_W = 540.0, 880.0                 # world position of source (B_CX, B_YC)
XC_W = BCX_W + (B_XE - B_CX) * BS           # contact x in world
YC_W = BCY_W
AS = 0.36                                   # arrow scale src->world
DMAX = 0.53 * (BAL_W_SRC / 2) * BS          # max dent depth (world px)
TAU = 1.9

def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)

def ease_io(x):
    x = min(max(x, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * x)

# ---------------- timelines ----------------
T_HOOK, T_IMP = 0.4, 1.0

def dent_depth(t):
    if t <= T_IMP:
        return 0.0
    d = DMAX * (1 - math.exp(-(t - T_IMP) / TAU))
    # peak tension shiver (tiny, high frequency)
    env = smoothstep(5.4, 5.8, t) * (1 - smoothstep(6.5, 6.9, t)) + 0.5 * smoothstep(7.6, 8.2, t) * (1 - smoothstep(10.8, 11.2, t))
    d += 0.35 * env * math.sin(2 * math.pi * 21 * t) * math.sin(2 * math.pi * 3.3 * t)
    return d

V_SLOW = DMAX / TAU
def _flight_profile():
    ts = np.linspace(T_HOOK, T_IMP, 4001)
    shape = 1 - smoothstep(0.84, 1.0, ts)   # 1 = full speed, 0 = slow motion
    # solve v0 so that tip reaches XC_W at T_IMP starting at X0
    X0 = -140.0
    dt = ts[1] - ts[0]
    base = np.concatenate([[0], np.cumsum((V_SLOW * (1 - shape[1:])) * dt)])
    unit = np.concatenate([[0], np.cumsum(shape[1:] * dt)])
    v0 = (XC_W - X0 - base[-1]) / unit[-1]
    pos = X0 + base + v0 * unit
    return ts, pos, v0
FL_T, FL_X, V0 = _flight_profile()

def tip_world_x(t):
    if t < T_HOOK:
        return None
    if t <= T_IMP:
        return float(np.interp(t, FL_T, FL_X))
    return None  # after impact: derived from the deformed balloon

def wobble(t):
    """returns (sx, sy) squash about the balloon centre: damped spring"""
    if t <= T_IMP:
        return 1.0, 1.0
    u = t - T_IMP
    a = 0.013 * math.exp(-u / 0.9) * math.sin(2 * math.pi * 2.3 * u)
    return 1.0 - a, 1.0 + 0.8 * a

def arrow_vib(t):
    if t <= T_IMP:
        return 0.0
    u = t - T_IMP
    return 7.0 * math.exp(-u / 0.75) * math.sin(2 * math.pi * 4.2 * u)

def ripple_amp(t):
    if t <= T_IMP:
        return 0.0
    u = t - T_IMP
    return 3.2 * SS * (1 - math.exp(-u / 0.08)) * math.exp(-u / 2.6)

Z0, ZMAX = 0.90, 0.90 * 1.15
PIV = (XC_W, YC_W)          # push-in pivots on the contact point
CAM_TX = 85.0               # contact point sits at screen x = XC_W + CAM_TX
def camera(t):
    """world->output: o = z*(w-P)+P+T"""
    if t < T_HOOK:
        return None
    if t <= T_IMP:
        return Z0, CAM_TX, 0.0          # static during the flight: the arrow does the moving
    z = Z0 + (ZMAX - Z0) * ease_io((t - T_IMP) / (MAIN - T_IMP - 0.25))
    tx, ty = CAM_TX, 0.0
    if t > MAIN:
        # ease back to a reading framing that leaves room for the text at the top
        e = ease_io((t - MAIN - 0.02) / 0.6)
        zr = 0.86
        z = z + (zr - z) * e
        tx = tx + (404.7 * (1 - zr) - tx) * e
        ty = 150.0 * e
    u = t - T_IMP
    if u < 0.28:
        env = smoothstep(0.0, 0.025, u) * (1 - u / 0.28) ** 2
        tx += 6.5 * env * math.sin(2 * math.pi * 29 * u + 0.4)
        ty += 5.0 * env * math.sin(2 * math.pi * 23 * u + 1.9)
    return z, tx, ty

# ---------------- counter ----------------
KEYS = [(0.4, math.log10(120.0)), (1.0, math.log10(31.0)), (1.6, 1.0), (2.6, 0.0), (3.6, -1.0),
        (4.4, -2.0), (5.1, -3.0), (5.5, math.log10(0.00058)), (6.6, math.log10(0.000302)),
        (7.0, math.log10(0.000262))]
_cnt = PchipInterpolator([k[0] for k in KEYS], [k[1] for k in KEYS])
def counter_mm(t):
    return 10 ** float(_cnt(min(max(t, 0.4), 7.0)))

def counter_text(mm):
    if mm >= 10:
        s = f'{mm / 10:.2f} cm'
    elif mm >= 1:
        s = f'{mm:.2f} mm'
    elif mm >= 0.1:
        s = f'{mm:.3f} mm'
    else:
        v = max(round(mm, 4), 0.0001)      # never zero
        s = f'{v:.4f} mm'
    assert any(c in '123456789' for c in s.split()[0]), s
    return s

FONT = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 118)
DIGW = 72.0   # tabular cell for digits (Poppins has no tnum feature)
def counter_layout(t):
    s = counter_text(counter_mm(t))
    adv = [DIGW if c.isdigit() else FONT.getlength(c) for c in s]
    return s, adv

def draw_counter(img, t, alpha=1.0):
    if t < T_HOOK or alpha <= 0:
        return img
    a = smoothstep(0.4, 0.47, t) * alpha
    sc = 1.0 + 0.10 * (1 - smoothstep(0.4, 0.47, t))
    s, adv = counter_layout(t)   # tabular layout so the number does not jitter sideways
    tw = sum(adv)
    pad = 40
    layer = Image.new('L', (int(tw) + 2 * pad, 220), 0)
    d = ImageDraw.Draw(layer)
    x = pad
    for c, w_ in zip(s, adv):
        cw = FONT.getlength(c)
        d.text((x + (w_ - cw) / 2, 110), c, font=FONT, fill=255, anchor='lm')
        x += w_
    if sc != 1.0:
        layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.LANCZOS)
    m = np.asarray(layer, np.float32) / 255.0 * a
    h_, w_ = m.shape
    x0 = int(round(540 - w_ / 2)); y0 = int(round(1640 - h_ / 2))
    reg = img[y0:y0 + h_, x0:x0 + w_]
    red = np.array([0xE1, 0x00, 0x00], np.float32)
    reg[:] = reg * (1 - m[..., None]) + red * m[..., None]
    return img

# ---------------- dent model (canvas units, balloon-local frame == canvas frame pre-wobble) ----------------
XC_C, YC_C = XC_W * SS, YC_W * SS
BCX_C, BCY_C = BCX_W * SS, BCY_W * SS
S_SRC = 1.0 / (BS * SS)            # canvas px -> source px
BOX = (int((XC_W - 40) * SS), int((430 - 40) * SS), int((XC_W + 810 + 40) * SS), int((1410 + 40) * SS))

def dent_params(dc):
    Wc = 0.85 * dc + 14.0 * SS      # half-width of the cone at its base
    L = 1.9 * dc + 40.0 * SS        # depth over which the push decays inside the balloon
    return Wc, L, 4.0 * SS          # r0: rounded apex radius

def f_prof(dy, dc):
    Wc, L, r0 = dent_params(dc)
    h = np.sqrt(np.asarray(dy, np.float64) ** 2 + r0 * r0) - r0
    x = np.clip(h / Wc, 0.0, 1.0)
    return (1.0 - x) ** 1.8          # straight-ish cone near the tip, tangent blend into the skin at the base

def g_prof(s, L):
    x = np.clip(s / L, 0.0, 1.0)
    return 1 - x * x * (3 - 2 * x)   # 1 at the skin, 0 at depth L, zero slope at both ends

def inverse_dent(Xq, Yq, dc):
    """Xq,Yq: canvas coords of the deformed balloon. returns undeformed x (same rows)."""
    if dc <= 0:
        return Xq.copy(), np.zeros_like(Xq)
    Wc, L, r0 = dent_params(dc)
    X0 = Xq.copy()
    stretch = np.zeros_like(Xq)
    rows = Yq[:, 0]
    xs = Xq[0]
    grid = np.linspace(xs[0] - 5, xs[-1] + 5, xs.size * 2)
    for i, y in enumerate(rows):
        a = dc * float(f_prof(y - YC_C, dc))
        if a < 0.02:
            continue
        fwd = grid + a * g_prof(grid - XC_C, L)
        X0[i] = np.interp(xs, fwd, grid)
    # stretch measure: |du/dy| evaluated at the undeformed points
    s = X0 - XC_C
    dy = Yq - YC_C
    eps = 1.0
    du_dy = dc * (f_prof(dy + eps, dc) - f_prof(dy - eps, dc)) / (2 * eps) * g_prof(s, L)
    stretch = np.abs(du_dy) * (s > -2)
    return X0, stretch

YY, XX = np.mgrid[BOX[1]:BOX[3], BOX[0]:BOX[2]].astype(np.float32)

# interior mask of the balloon in canvas coords (undeformed) for the ripple
_srcmask = (cv2.imread(f'{HERE}/assets/balloon.png').min(2) < 240).astype(np.uint8)
_srcmask[1840:] = 0
_srcmask = cv2.morphologyEx(_srcmask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
_ff = _srcmask.copy(); h0, w0 = _ff.shape
cv2.floodFill(_ff, np.zeros((h0 + 2, w0 + 2), np.uint8), (0, 0), 2)
_srcmask = (_ff != 2).astype(np.float32)
_inner = cv2.erode(_srcmask, np.ones((61, 61), np.uint8))
_inner = cv2.GaussianBlur(_inner, (0, 0), 25)

def to_src(xc, yc):
    return (xc - BCX_C) * S_SRC + B_CX, (yc - BCY_C) * S_SRC + B_YC

def render_balloon(canvas, t):
    dc = dent_depth(t) * SS
    sx, sy = wobble(t)
    # inverse wobble about the balloon centre (canvas)
    cx, cy = BCX_C, BCY_C + 40 * SS
    Xq = (XX - cx) / sx + cx
    Yq = (YY - cy) / sy + cy
    X0, stretch = inverse_dent(Xq, Yq, dc)
    Y0 = Yq
    # water ripple: radial sinusoid from the contact point, interior only
    A = ripple_amp(t)
    if A > 0.01:
        dx = X0 - XC_C; dy = Y0 - YC_C
        r = np.sqrt(dx * dx + dy * dy) + 1e-3
        u = t - T_IMP
        k = 2 * math.pi / (95 * SS)
        front = smoothstep(-60 * SS, 0, 420 * SS * u + 40 * SS - r)  # waves travel outward
        disp = A * np.sin(k * r - 2 * math.pi * 1.6 * u) * np.exp(-r / (330 * SS)) * front
        sxs, sys_ = to_src(X0, Y0)
        inner = cv2.remap(_inner, sxs.astype(np.float32), sys_.astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
        disp *= inner
        X0 = X0 + disp * dx / r
        Y0 = Y0 + disp * dy / r
    sxs, sys_ = to_src(X0, Y0)
    img = cv2.remap(BAL, sxs.astype(np.float32), sys_.astype(np.float32), cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
    if dc > 0:
        msk = cv2.remap(_srcmask, sxs.astype(np.float32), sys_.astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
        st = np.clip(stretch / 1.4, 0, 1)
        st = cv2.GaussianBlur(st, (0, 0), 4 * SS) * msk
        img *= (1 - 0.20 * st)[..., None]
    canvas[BOX[1]:BOX[3], BOX[0]:BOX[2]] = img
    return dc, (sx, sy, cx, cy)

def wob_fwd(x, y, wob):
    sx, sy, cx, cy = wob
    return (x - cx) * sx + cx, (y - cy) * sy + cy

def dent_details(canvas, t, dc, wob):
    """dark latex edge along the dent and stretched specular lines pulled toward the tip"""
    if dc < 1.0:
        return
    Wc, L, r0 = dent_params(dc)
    dys = np.linspace(-1.05 * Wc, 1.05 * Wc, 700)
    fx = f_prof(dys, dc)
    # undeformed skin x for those rows (balloon edge ~ circle near the contact)
    R = BAL_W_SRC / 2 / S_SRC
    skin0 = XC_C + R - np.sqrt(np.maximum(R * R - dys ** 2, 0))
    xs = skin0 + dc * fx * g_prof(skin0 - XC_C, L)
    ys = YC_C + dys
    x0, y0 = BOX[0], BOX[1]
    hh, ww = BOX[3] - BOX[1], BOX[2] - BOX[0]
    sub = canvas[y0:y0 + hh, x0:x0 + ww]
    tension = smoothstep(4.5, 6.2, t)
    def poly(off_x, strength_fn):
        X, Y = wob_fwd(xs + off_x, ys, wob)
        return X - x0, Y - y0, strength_fn
    # dark edge
    dark = np.zeros((hh, ww), np.float32)
    lit = np.zeros((hh, ww), np.float32)
    X, Y = wob_fwd(xs, ys, wob)
    alpha = np.clip(fx * 1.6, 0, 1) * min(dc / (25 * SS), 1)
    pts = np.stack([X - x0, Y - y0], 1)
    for i in range(len(pts) - 1):
        a = float(alpha[i])
        if a < 0.02:
            continue
        p1 = tuple(np.round(pts[i] * 16).astype(int)); p2 = tuple(np.round(pts[i + 1] * 16).astype(int))
        cv2.line(dark, p1, p2, a, thickness=int(2.2 * SS), lineType=cv2.LINE_AA, shift=4)
    dark = cv2.GaussianBlur(dark, (0, 0), 0.9 * SS)
    # highlight lines inside the dent flanks, converging on the tip
    for off, strength in ((7 * SS, 0.55), (16 * SS, 0.35), (27 * SS, 0.18)):
        X, Y = wob_fwd(xs + off, ys, wob)
        pts = np.stack([X - x0, Y - y0], 1)
        al = np.clip(fx, 0, 1) ** 0.8 * strength * min(dc / (40 * SS), 1) * (0.8 + 0.4 * tension)
        al *= smoothstep(1.5 * SS, 10 * SS, np.abs(dys))   # leave the very apex to the arrow tip
        for i in range(len(pts) - 1):
            a = float(al[i])
            if a < 0.02:
                continue
            p1 = tuple(np.round(pts[i] * 16).astype(int)); p2 = tuple(np.round(pts[i + 1] * 16).astype(int))
            cv2.line(lit, p1, p2, a, thickness=max(1, int(1.6 * SS)), lineType=cv2.LINE_AA, shift=4)
    lit = cv2.GaussianBlur(lit, (0, 0), 1.3 * SS)
    # thinning of the latex near the apex (it whitens slightly as it stretches)
    ax, ay = wob_fwd(XC_C + dc, YC_C, wob)
    gy, gx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    glow = np.exp(-(((gx - (ax - x0 + 14 * SS)) / (30 * SS)) ** 2 + ((gy - (ay - y0)) / (22 * SS)) ** 2))
    glow *= 0.25 * min(dc / (60 * SS), 1) * (0.6 + 0.6 * tension)
    sub *= (1 - 0.42 * dark)[..., None]
    lit = np.clip(lit + glow, 0, 1)
    sub[:] = 255 - (255 - sub) * (1 - lit[..., None])

# soft synthetic shadow (multiplicative)
_gy, _gx = np.mgrid[0:CH, 0:CW].astype(np.float32)
SHADOW = 1 - 0.075 * np.exp(-(((_gx - 540 * SS) / (230 * SS)) ** 2 + ((_gy - 1445 * SS) / (20 * SS)) ** 2))
SHADOW = SHADOW.astype(np.float32)
del _gx, _gy

# ---------------- arrow ----------------
def draw_arrow(canvas, tipx, tipy, scale, vib=0.0, mb=None):
    """multiply-blend the arrow with its tip at (tipx,tipy) canvas px. mb: list of tip x for motion blur."""
    positions = mb if mb is not None else [tipx]
    Lc = A_LEN * scale
    half = 110 * scale
    x1 = int(max(0, math.floor(min(positions) - Lc - 4)))
    x2 = int(min(canvas.shape[1], math.ceil(max(positions) + 4)))
    y1 = int(max(0, math.floor(tipy - half - 30)))
    y2 = int(min(canvas.shape[0], math.ceil(tipy + half + 30)))
    if x2 <= x1 or y2 <= y1:
        return
    gy, gx = np.mgrid[y1:y2, x1:x2].astype(np.float32)
    acc = np.zeros((y2 - y1, x2 - x1, 3), np.float32)
    for px in positions:
        s = px - gx                                # distance from tip along shaft (canvas)
        yoff = vib * SS * np.sin(np.clip(s / (500 * SS), 0, 1) * math.pi / 2)
        sx = A_TIPX - s / scale
        sy = A_Y + (gy - tipy - yoff) / scale
        acc += cv2.remap(ARR, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
    acc /= len(positions)
    canvas[y1:y2, x1:x2] *= acc / 255.0

def blur_positions(fn, t, span):
    """sample a position function across the shutter interval"""
    p0, p1 = fn(t - span / 2), fn(t + span / 2)
    n = int(np.clip(abs(p1 - p0) / (1.2 * SS), 1, 72))
    if n == 1:
        return [fn(t)]
    return [fn(t + span * (i / (n - 1) - 0.5)) for i in range(n)]

SHUTTER = 0.8 / FPS

# final tip screen position (for the loop) -> hook framing
def _final_tip_screen():
    t = (NF_MAIN - 1) / FPS
    d = dent_depth(t)
    z, tx, ty = camera(t)
    sx, sy = wobble(t)
    cx, cy = BCX_W, BCY_W + 40
    wx = (XC_W + d - cx) * sx + cx; wy = (YC_W - cy) * sy + cy
    return z * (wx - PIV[0]) + PIV[0] + tx, z * (wy - PIV[1]) + PIV[1] + ty
TIP_END = _final_tip_screen()
HOOK_SCALE = AS * 3.6
T_LAUNCH = 0.085

def hook_tip_x(t):
    u = max(t - T_LAUNCH, 0.0)
    # jerk-limited launch: smooth start then strong acceleration
    return TIP_END[0] + 0.5 * 52000.0 * u * u * smoothstep(0.0, 0.05, u) ** 0.5

def white_lift(o):
    v = o
    s = smoothstep(249.0, 253.5, v)
    return v + (255 - v) * s

def render_main(t):
    """photoreal scene (no overlays), RGB float"""
    if t < T_HOOK:
        # extreme close-up of the tip, release, arrow leaves frame to the right
        canvas = np.full((CH, CW, 3), 255.0, np.float32)
        tremble = 0.25 * math.sin(2 * math.pi * 37 * t) * (1 - smoothstep(0.06, T_LAUNCH, t))
        shake = 0.0
        if t > T_LAUNCH:
            u = t - T_LAUNCH
            shake = 3.0 * math.exp(-u / 0.06) * math.sin(2 * math.pi * 24 * u)
        fn = lambda tt: hook_tip_x(tt) * SS
        mb = blur_positions(fn, t, SHUTTER)
        draw_arrow(canvas, None, (TIP_END[1] + tremble + shake) * SS, HOOK_SCALE * SS, mb=mb)
        out = cv2.resize(canvas, (W, H), interpolation=cv2.INTER_AREA)
    else:
        canvas = SHADOW[..., None] * np.full((CH, CW, 3), 255.0, np.float32)
        canvas = np.ascontiguousarray(canvas)
        dc, wob = render_balloon(canvas, t)
        canvas[BOX[1]:BOX[3], BOX[0]:BOX[2]] *= SHADOW[BOX[1]:BOX[3], BOX[0]:BOX[2], None]
        dent_details(canvas, t, dc, wob)
        z, tx, ty = camera(t)
        M = np.array([[z, 0, SS * ((1 - z) * PIV[0] + tx)], [0, z, SS * ((1 - z) * PIV[1] + ty)]], np.float32)
        warped = cv2.warpAffine(canvas, M, (CW, CH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                borderValue=(255, 255, 255))
        # the arrow is drawn after the camera transform so it is never clipped by the canvas edge
        if t <= T_IMP:
            def fn(tt):
                x = float(np.interp(tt, FL_T, FL_X)) if tt <= T_IMP else XC_W + dent_depth(tt)
                zz, txx, _ = camera(min(max(tt, T_HOOK), MAIN))
                return SS * (zz * (x - PIV[0]) + PIV[0] + txx)
            mb = blur_positions(fn, t, SHUTTER)
            draw_arrow(warped, None, SS * (z * (YC_W - PIV[1]) + PIV[1] + ty), AS * SS * z, mb=mb)
        else:
            ax, ay = wob_fwd(XC_C + dc, YC_C, wob)
            draw_arrow(warped, z * ax + M[0, 2], z * ay + M[1, 2], AS * SS * z, vib=arrow_vib(t) * z)
        out = cv2.resize(warped, (W, H), interpolation=cv2.INTER_AREA)
    out = white_lift(out)
    return out[..., ::-1].copy()          # BGR -> RGB


# =====================================================================================
# CONTINUATION (7.0 s -> 14.5 s): on-screen question, then the scene turns into
# simple computer shapes at the words "doesn't exist at all?"
# =====================================================================================
T_REV, T_VEC, T_PRIM = TL.T_REV, TL.T_VEC, TL.T_PRIM   # reveal, vectors resolve, primitives
T_ZOOM0, T_ZOOM1, T_RSVP = TL.T_ZOOM0, TL.T_ZOOM1, TL.T_RSVP
TXT_FONT = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 60)
TXT_W, TXT_CX, TXT_Y0, TXT_LH = 880, 540, 196, 76
INK = np.array([20, 20, 20], np.float32)
RED = np.array([0xE1, 0x00, 0x00], np.float32)
BLUE = (255, 123, 30)            # BGR for cv2 drawing (#1E7BFF)
P1 = "Did you know you've been watching this balloon about to pop for 7 seconds…"
P2A = "…while this balloon"
P2B = "doesn't exist at all?"

def _wrap(text, font, width):
    words, lines, cur = text.split(), [], ''
    for w_ in words:
        tryl = (cur + ' ' + w_).strip()
        if font.getlength(tryl) <= width or not cur:
            cur = tryl
        else:
            lines.append(cur); cur = w_
    lines.append(cur)
    return lines

_L1 = _wrap(P1, TXT_FONT, TXT_W)
_L2A = _wrap(P2A, TXT_FONT, TXT_W)
_L2B = _wrap(P2B, TXT_FONT, TXT_W)

def _text_block(img, lines, y0, color, alpha, rise):
    if alpha <= 0:
        return
    hh = TXT_LH * len(lines) + 40
    layer = Image.new('L', (W, hh), 0)
    d = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        d.text((TXT_CX, 20 + TXT_LH * i + TXT_LH / 2), ln, font=TXT_FONT, fill=255, anchor='mm')
    m = np.asarray(layer, np.float32) / 255.0 * alpha
    yy = int(round(y0 - 20 + rise))
    reg = img[yy:yy + hh]
    reg[:] = reg * (1 - m[..., None]) + color * m[..., None]

# phrase-by-phrase caption: each phrase replaces the previous one (fast, but readable: >= 0.6 s each)
PHRASES = list(zip(TL.PHRASE_TIMES, TL.PHRASE_TEXT)) + [(T_REV, "doesn't exist at all?")]
PH_FONT = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 80)
PH_LH, PH_CY, PH_W = 98, 400, 940
T_IN, T_OUT = 0.10, 0.07

def _phrase_layer(text):
    lines = _wrap(text, PH_FONT, PH_W)
    hh = PH_LH * len(lines) + 60
    layer = Image.new('L', (W, hh), 0)
    d = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        d.text((W / 2, 30 + PH_LH * i + PH_LH / 2), ln, font=PH_FONT, fill=255, anchor='mm')
    return layer

_PH_CACHE = {}
def draw_texts(img, t):
    for k, (t0, text) in enumerate(PHRASES):
        t1 = PHRASES[k + 1][0] if k + 1 < len(PHRASES) else T_ZOOM0
        if not (t0 <= t < t1):
            continue
        e_in = 1 - (1 - min((t - t0) / T_IN, 1.0)) ** 3            # ease-out
        e_out = smoothstep(t1 - T_OUT, t1, t) if k + 1 < len(PHRASES) else 0.0   # last one: the zoom takes it
        alpha = e_in * (1 - e_out)
        scale = 0.90 + 0.10 * e_in
        rise = 14 * (1 - e_in) - 12 * e_out
        if text not in _PH_CACHE:
            _PH_CACHE[text] = _phrase_layer(text)
        layer = _PH_CACHE[text]
        if scale != 1.0:
            layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
        m = np.asarray(layer, np.float32) / 255.0 * alpha
        hh, ww = m.shape
        x0 = int(round(W / 2 - ww / 2)); y0 = int(round(PH_CY - hh / 2 + rise))
        reg = img[y0:y0 + hh, x0:x0 + ww]
        color = RED if k == len(PHRASES) - 1 else INK
        reg[:] = reg * (1 - m[..., None]) + color * m[..., None]
    return img

# ---------- geometry of the frozen scene at the reveal, in output px ----------
def _cam_affine(t):
    z, tx, ty = camera(t)
    return z, SS * ((1 - z) * PIV[0] + tx), SS * ((1 - z) * PIV[1] + ty)

def _canvas_to_screen(xc, yc, t, wob):
    z, mx, my = _cam_affine(t)
    xw, yw = wob_fwd(xc, yc, wob)
    return (z * xw + mx) / SS, (z * yw + my) / SS

def _src_to_canvas(xs, ys):
    return (xs - B_CX) / S_SRC + BCX_C, (ys - B_YC) / S_SRC + BCY_C

def _resample(pts, n):
    d = np.sqrt(((np.diff(pts, axis=0, append=pts[:1])) ** 2).sum(1))
    cum = np.concatenate([[0], np.cumsum(d)])
    tt = np.linspace(0, cum[-1], n, endpoint=False)
    closed = np.vstack([pts, pts[:1]])
    return np.stack([np.interp(tt, cum, closed[:, 0]), np.interp(tt, cum, closed[:, 1])], 1)

def _build_geometry():
    t = T_REV
    dc = dent_depth(t) * SS
    sx, sy = wobble(t)
    wob = (sx, sy, BCX_C, BCY_C + 40 * SS)
    m8 = (_srcmask > 0.5).astype(np.uint8)
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)[:, 0, :].astype(np.float64)
    c = _resample(c, 1400)
    xc, yc = _src_to_canvas(c[:, 0], c[:, 1])
    Wc, L, r0 = dent_params(dc)
    xc = xc + dc * f_prof(yc - YC_C, dc) * g_prof(xc - XC_C, L)
    X, Y = _canvas_to_screen(xc, yc, t, wob)
    sil = _resample(np.stack([X, Y], 1), 480)
    # circle target: body centre / radius of the undeformed balloon
    cxs, cys = _canvas_to_screen(*_src_to_canvas(B_CX, 892.0), t, wob)
    z = camera(t)[0]
    R = (BAL_W_SRC / 2) * BS * z
    ang = np.arctan2(sil[:, 1] - cys, sil[:, 0] - cxs)
    circ = np.stack([cxs + R * np.cos(ang), cys + R * np.sin(ang)], 1)
    # water line (source y ~ 455)
    _, wy = _canvas_to_screen(*_src_to_canvas(B_CX, 455.0), t, wob)
    # knot (source)
    knot = np.array([_canvas_to_screen(*_src_to_canvas(x_, y_), t, wob) for x_, y_ in
                     ((1012, 1650), (966, 1772), (1058, 1772))])
    # arrow tip on screen
    ax, ay = _canvas_to_screen(XC_C + dc, YC_C, t, wob)
    nodes = cv2.approxPolyDP(sil.astype(np.float32).reshape(-1, 1, 2), 5.0, True)[:, 0, :]
    node_idx = [int(np.argmin(((sil - n) ** 2).sum(1))) for n in nodes]
    return dict(sil=sil, circ=circ, c=(cxs, cys), R=R, wy=wy, knot=knot, tip=(ax, ay), node_idx=node_idx)

_GEO = None
def geo():
    global _GEO
    if _GEO is None:
        _GEO = _build_geometry()
    return _GEO

_BASE = {}
def base_at_reveal():
    if 'img' not in _BASE:
        _BASE['img'] = render_main(T_REV)
    return _BASE['img']

def ease_out_back(x, k=1.4):
    x = min(max(x, 0.0), 1.0)
    return 1 + (k + 1) * (x - 1) ** 3 + k * (x - 1) ** 2

def mosaic(img, b):
    if b <= 1.01:
        return img
    sw, sh = max(1, int(round(W / b))), max(1, int(round(H / b)))
    small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (W, H), interpolation=cv2.INTER_NEAREST)

def shift_x(ch, off):
    o = int(round(off))
    if o == 0:
        return ch
    out = np.full_like(ch, 255.0)
    if o > 0: out[:, o:] = ch[:, :-o]
    else: out[:, :o] = ch[:, -o:]
    return out

V = 2                                            # vector supersampling
def _P(p):                                       # float px -> cv2 shifted int points at V x
    return np.round(np.asarray(p) * V * 16).astype(np.int32)

def _grid_layer(alpha):
    g = np.full((H, W), 1.0, np.float32)
    if alpha > 0:
        g[::54, :] -= 0.045 * alpha; g[:, ::54] -= 0.045 * alpha
    return g

def render_vectors(t):
    G = geo()
    u = t - T_VEC
    draw = min(max(u / 0.38, 0.0), 1.0)                       # stroke draw-on
    m = ease_out_back((t - T_PRIM) / 0.75, 1.2) if t > T_PRIM else 0.0   # morph to primitives
    mm = min(max(m, 0.0), 1.0)
    cv_ = np.full((H * V, W * V, 3), 255, np.uint8)
    # outline: silhouette -> circle
    poly = G['sil'] * (1 - m) + G['circ'] * m
    # fills: body + water (below the water line), drawn with masks at V x
    body = np.zeros((H * V, W * V), np.uint8)
    cv2.fillPoly(body, [_P(poly)], 255, cv2.LINE_AA, shift=4)
    wy = G['wy']
    water = body.copy(); water[:int(wy * V)] = 0
    fill_a = smoothstep(0.15, 0.8, draw)
    for msk, col in ((body, (248, 244, 241)), (water, (246, 233, 219))):
        a = (msk.astype(np.float32) / 255.0 * fill_a)[..., None]
        cv_[:] = (cv_ * (1 - a) + np.array(col, np.float32) * a).astype(np.uint8)
    # outline stroke with draw-on along arc length
    n = len(poly); k = int(n * draw)
    if k > 1:
        pts = _P(np.vstack([poly[:k], poly[:1]]) if k >= n else poly[:k])
        cv2.polylines(cv_, [pts], k >= n, (26, 26, 26), 3 * V, cv2.LINE_AA, shift=4)
    # water line (a straight chord)
    if draw > 0.5:
        inside = np.where(np.abs(poly[:, 1] - wy) < 3.0)[0]
        if len(inside) >= 2:
            xl, xr = poly[inside, 0].min(), poly[inside, 0].max()
            a_w = smoothstep(0.5, 0.9, draw)
            col = tuple(int(255 - (255 - c_) * a_w) for c_ in (200, 150, 90))
            cv2.line(cv_, tuple(_P((xl + 4, wy))), tuple(_P((xr - 4, wy))), col, 3 * V, cv2.LINE_AA, shift=4)
    # knot -> triangle that drops away from the circle
    kn = G['knot']
    cx, cy = G['c']; R = G['R']
    tri_t = np.array([[cx, cy + R + 34], [cx - 30, cy + R + 86], [cx + 30, cy + R + 86]])
    tri = kn * (1 - mm) + tri_t * mm
    if draw > 0.3:
        cv2.polylines(cv_, [_P(tri)], True, (26, 26, 26), 3 * V, cv2.LINE_AA, shift=4)
    # arrow -> line + triangle; on morph the triangle backs off the (now round) balloon
    ax, ay = G['tip']
    apex_x = ax * (1 - mm) + (cx - R - 30) * mm
    head = np.array([[apex_x, ay], [apex_x - 54, ay - 19], [apex_x - 54, ay + 19]])
    gap = 22 * mm
    shaft_end = apex_x - 54 - gap
    shaft_len = int(min(1.0, draw * 1.6) * (shaft_end + 20))
    if shaft_len > 2:
        cv2.line(cv_, tuple(_P((-20, ay))), tuple(_P((-20 + shaft_len, ay))), (26, 26, 26), 5 * V, cv2.LINE_AA, shift=4)
    if draw > 0.2:
        cv2.fillPoly(cv_, [_P(head)], (26, 26, 26), cv2.LINE_AA, shift=4)
    # selection box + editing nodes (vector-editor look)
    node_a = smoothstep(0.75, 1.0, draw)
    if node_a > 0:
        def node(p, size=6):
            x_, y_ = p
            cv2.rectangle(cv_, tuple(_P((x_ - size, y_ - size))), tuple(_P((x_ + size, y_ + size))), (255, 255, 255), -1, cv2.LINE_AA, shift=4)
            cv2.rectangle(cv_, tuple(_P((x_ - size, y_ - size))), tuple(_P((x_ + size, y_ + size))), BLUE, 2 * V, cv2.LINE_AA, shift=4)
        # outline nodes fade into the 4 circle quadrant nodes
        if mm < 0.5:
            for i in G['node_idx']:
                node(poly[i], 5)
        else:
            for a_ in (0, np.pi / 2, np.pi, 1.5 * np.pi):
                node((cx + R * np.cos(a_), cy + R * np.sin(a_)), 6)
        for p in head: node(p, 5)
        for p in tri: node(p, 5)
        x1, y1 = poly[:, 0].min() - 14, poly[:, 1].min() - 14
        x2, y2 = poly[:, 0].max() + 14, poly[:, 1].max() + 14
        cv2.rectangle(cv_, tuple(_P((x1, y1))), tuple(_P((x2, y2))), BLUE, 2 * V, cv2.LINE_AA, shift=4)
        for hx in (x1, (x1 + x2) / 2, x2):
            for hy in (y1, (y1 + y2) / 2, y2):
                if hx == (x1 + x2) / 2 and hy == (y1 + y2) / 2:
                    continue
                node((hx, hy), 7)
    out = cv2.resize(cv_, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)[..., ::-1]   # BGR->RGB
    # faint canvas grid only where the background is white
    g = _grid_layer(smoothstep(T_VEC, T_VEC + 0.5, t))
    white = (out.min(2) > 252)[..., None]
    out = np.where(white, out * g[..., None], out)
    return out

def draw_counter_blocks(img, t, a):
    """the counter's glyphs become red placeholder blocks"""
    if a <= 0:
        return img
    s, adv = counter_layout(t)
    tw = sum(adv); x = 540 - tw / 2
    layer = Image.new('L', (W * 2, 300 * 2), 0); d = ImageDraw.Draw(layer)
    for c, w_ in zip(s, adv):
        if c != ' ':
            bb = FONT.getbbox(c, anchor='lm')
            cw = FONT.getlength(c); gx = x + (w_ - cw) / 2
            x1, x2 = gx + bb[0] + 3, gx + bb[2] - 3
            y1, y2 = (-34 if c != '.' else 20), 40
            if c in 'mc': y1 = -20
            d.rounded_rectangle([x1 * 2, (150 + y1) * 2, x2 * 2, (150 + y2) * 2], radius=12, fill=255)
        x += w_
    layer = layer.resize((W, 300), Image.LANCZOS)
    m = np.asarray(layer, np.float32) / 255.0 * a
    reg = img[1640 - 150:1640 + 150]
    reg[:] = reg * (1 - m[..., None]) + RED * m[..., None]
    return img

# =====================================================================================
# ZOOM into the red sentence, then the speed-reading (RSVP) sequence
# =====================================================================================
ZC = (W / 2, PH_CY)                              # zoom centre = centre of the red sentence
Z_END = 3.6

def zoom_scale(t):
    p = min(max((t - T_ZOOM0) / (T_ZOOM1 - T_ZOOM0), 0.0), 1.0)
    return 1 + (Z_END - 1) * p ** 2.2, p         # ease-in: the camera dives into the words

def _scene_no_text(t):
    img = render_vectors(t)
    return draw_counter_blocks(img, MAIN, 1.0)

def render_zoom(t):
    """whole frame scaled about the sentence (16 sub-frame samples = motion blur); the sentence itself
    is re-set in type at the zoomed size so it stays sharp; everything dissolves to white."""
    base = _scene_no_text(t)
    acc = np.zeros_like(base)
    subs = 16                                    # dense samples: a smooth streak, not ghost copies
    for j in range(subs):
        s_, _ = zoom_scale(t + (j - (subs - 1) / 2) / (subs * FPS))
        M = np.float32([[s_, 0, (1 - s_) * ZC[0]], [0, s_, (1 - s_) * ZC[1]]])
        acc += cv2.warpAffine(base, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                              borderValue=(255, 255, 255))
    img = acc / subs
    s_, p = zoom_scale(t)
    font = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', max(8, int(round(80 * s_))))
    lines = _wrap("doesn't exist at all?", font, PH_W * s_)
    layer = Image.new('L', (W, H), 0); d = ImageDraw.Draw(layer)
    lh = PH_LH * s_
    for i, ln in enumerate(lines):
        d.text((ZC[0], ZC[1] + (i - (len(lines) - 1) / 2) * lh), ln, font=font, fill=255, anchor='mm')
    m = np.asarray(layer, np.float32) / 255.0
    img = img * (1 - m[..., None]) + RED * m[..., None]
    w = smoothstep(0.40, 1.0, p)                 # gradual dissolve to white (no flash)
    return img * (1 - w) + 255.0 * w

# ---------- RSVP ----------
FIX_X, FIX_Y = 450, 905                          # fixation point (the red letter sits here)
GUIDE_DY, GUIDE_X0, GUIDE_X1 = 118, 110, 970
RS_SIZE, BRAND_SIZE, END_SIZE = 124, 136, 168
GOLD = [(0xF7, 0xE0, 0x8A), (0xC9, 0x97, 0x1C), (0x8C, 0x65, 0x10)]
_FONTS = {}
def _font(sz):
    if sz not in _FONTS:
        _FONTS[sz] = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', sz)
    return _FONTS[sz]

def _mask(text, font, x, y):
    layer = Image.new('L', (W, 400), 0)
    ImageDraw.Draw(layer).text((x, 200), text, font=font, fill=255, anchor='ls')
    return np.asarray(layer, np.float32) / 255.0

def _gold_fill(h, y0, y1, shine=None):
    """vertical gold gradient (light top, deep bottom), optional moving highlight band"""
    yy = np.clip((np.arange(h) - y0) / max(y1 - y0, 1), 0, 1)
    g = np.array(GOLD, np.float32)
    col = np.where(yy[:, None] < 0.55, g[0] + (g[1] - g[0]) * (yy[:, None] / 0.55),
                   g[1] + (g[2] - g[1]) * ((yy[:, None] - 0.55) / 0.45))
    col = np.repeat(col[:, None, :], W, 1)
    if shine is not None:
        xx = np.arange(W)[None, :] + 0.45 * np.arange(h)[:, None]
        band = np.exp(-((xx - shine) / 70.0) ** 2)[..., None]
        col = col + (255 - col) * 0.55 * band
    return col

def draw_word(img, word, orp, kind, size, alpha=1.0, centre=False, shine=None):
    font = _font(size)
    total = font.getlength(word)
    if centre:
        x0 = W / 2 - total / 2
    else:
        pre = font.getlength(word[:orp]); cw = font.getlength(word[orp])
        x0 = FIX_X - pre - cw / 2
        if x0 + total > W - 50:                   # never run off the right edge: shrink this word
            return draw_word(img, word, orp, kind, size - 6, alpha, centre, shine)
    ybase = FIX_Y + size * 0.36                  # baseline so the x-height sits on the fixation line
    full = _mask(word, font, x0, 0)
    y0 = int(round(ybase - 200))
    reg = img[y0:y0 + 400]
    a = full[..., None] * alpha
    if kind in ('brand', 'end'):
        bb = font.getbbox(word, anchor='ls')
        col = _gold_fill(400, 200 + bb[1], 200 + bb[3], shine)
        reg[:] = reg * (1 - a) + col * a
        return img
    if kind == 'number' or word.strip('.,?!').isdigit():
        reg[:] = reg * (1 - a) + RED * a
        return img
    reg[:] = reg * (1 - a) + INK * a
    red = np.clip(_mask(word[:orp + 1], font, x0, 0) - _mask(word[:orp], font, x0, 0), 0, 1)[..., None] * alpha
    reg[:] = reg * (1 - red) + RED * red
    return img

def draw_guides(img, prog, ticks=1.0):
    if prog <= 0:
        return img
    layer = Image.new('L', (W * 2, H * 2), 0); d = ImageDraw.Draw(layer)
    half_l, half_r = (FIX_X - GUIDE_X0) * prog, (GUIDE_X1 - FIX_X) * prog
    for yy in (FIX_Y - GUIDE_DY, FIX_Y + GUIDE_DY):
        d.rectangle([2 * (FIX_X - half_l), 2 * yy - 2, 2 * (FIX_X + half_r), 2 * yy + 2], fill=255)
    layer = layer.resize((W, H), Image.LANCZOS)
    m = (np.asarray(layer, np.float32) / 255.0)[..., None]
    img[:] = img * (1 - m) + INK * m
    if ticks > 0:                                 # red ticks point at the fixation letter
        tl = Image.new('L', (W * 2, H * 2), 0); d = ImageDraw.Draw(tl)
        for yy, sgn in ((FIX_Y - GUIDE_DY, 1), (FIX_Y + GUIDE_DY, -1)):
            ya, yb = sorted((2 * yy, 2 * (yy + sgn * 26)))
            d.rectangle([2 * FIX_X - 4, ya, 2 * FIX_X + 4, yb], fill=255)
        tl = tl.resize((W, H), Image.LANCZOS)
        m = (np.asarray(tl, np.float32) / 255.0 * ticks)[..., None]
        img[:] = img * (1 - m) + RED * m
    return img

RO_FONT = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 92)
RO_LAB = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 38)
def draw_readout(img, val, alpha):
    """live reading-speed readout, tabular digits so it does not jitter"""
    if alpha <= 0:
        return img
    s = f'{int(round(val))}'
    dw = 58.0
    tw = dw * len(s)
    layer = Image.new('L', (W, 260), 0); d = ImageDraw.Draw(layer)
    x = W / 2 - tw / 2
    for c in s:
        d.text((x + dw / 2, 90), c, font=RO_FONT, fill=255, anchor='mm'); x += dw
    d.text((W / 2, 178), 'WORDS PER MINUTE', font=RO_LAB, fill=255, anchor='mm')
    m = (np.asarray(layer, np.float32) / 255.0 * alpha)[..., None]
    reg = img[1640 - 110:1640 + 150]
    reg[:] = reg * (1 - m) + RED * m
    return img

SCHED = TL.SCHEDULE
F_RSVP = int(round(T_RSVP * FPS))
F_END = SCHED[-1]['f0']
F_BRAND = next(e['f0'] for e in SCHED if e['style'] == 'brand')
_TARGET = np.zeros(NF + 1)
for e in SCHED:
    if e['wpm']:
        _TARGET[e['f0']:e['f0'] + e['n']] = e['wpm']
_last = SCHED[0]['wpm']
for i in range(NF + 1):                           # pauses keep the last rate
    if _TARGET[i] == 0: _TARGET[i] = _last
    else: _last = _TARGET[i]
_SHOWN = _TARGET.copy()
for i in range(1, NF + 1):                        # count up toward the new rate over ~8 frames
    _SHOWN[i] = _SHOWN[i - 1] + (_TARGET[i] - _SHOWN[i - 1]) * 0.28 if i > F_RSVP else _TARGET[i]

def entry_at(fi):
    for e in SCHED:
        if e['f0'] <= fi < e['f0'] + e['n']:
            return e
    return SCHED[-1]

CTA_FONT = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', 60)
CTA_TEXT, CTA_Y = 'Follow our page', FIX_Y + 290
def draw_cta(img, k):
    """red pill button with white text, pops in with a small overshoot"""
    if k < 0:
        return img
    a = ease_io(k / 6.0)
    sc = 0.6 + 0.4 * ease_out_back(k / 9.0, 1.6)
    tw = CTA_FONT.getlength(CTA_TEXT)
    pw, ph = (tw + 110) * sc, 112 * sc
    S = 2
    pill = Image.new('L', (W * S, 300 * S), 0); dp = ImageDraw.Draw(pill)
    dp.rounded_rectangle([S * (W / 2 - pw / 2), S * (150 - ph / 2), S * (W / 2 + pw / 2), S * (150 + ph / 2)],
                         radius=S * ph / 2, fill=255)
    pill = pill.resize((W, 300), Image.LANCZOS)
    f = ImageFont.truetype(f'{HERE}/font/Poppins-Bold.ttf', max(8, int(round(60 * sc))))
    txt = Image.new('L', (W, 300), 0)
    ImageDraw.Draw(txt).text((W / 2, 150 + 3 * sc), CTA_TEXT, font=f, fill=255, anchor='mm')
    mp = (np.asarray(pill, np.float32) / 255.0 * a)[..., None]
    mt = (np.asarray(txt, np.float32) / 255.0 * a)[..., None]
    reg = img[CTA_Y - 150:CTA_Y + 150]
    reg[:] = reg * (1 - mp) + RED * mp
    reg[:] = reg * (1 - mt) + 255.0 * mt
    return img

def render_rsvp(fi):
    t = fi / FPS
    img = np.full((H, W, 3), 255.0, np.float32)
    # guides draw in out of the fixation point during the end of the zoom, retract at the end card
    g_in = ease_io((t - (T_ZOOM1 - 0.12)) / 0.30)
    g_out = ease_io((fi - F_END) / 5.0) if fi >= F_END else 0.0
    img = draw_guides(img, g_in * (1 - g_out), ticks=g_in * (1 - g_out))
    if fi < F_RSVP:
        return img
    e = entry_at(fi)
    if e['kind'] == 'end':
        k = fi - F_END
        a = ease_io((k - 3) / 9.0)               # after the guides have mostly retracted
        sc_ = int(round(END_SIZE * (0.92 + 0.08 * a)))
        shine = -300 + (k - 10) * 55 if k >= 10 else None
        img = draw_word(img, 'Emporia', 0, 'end', sc_, a, centre=True, shine=shine)
        # thin gold rule under the name
        rl = 150 * ease_io((k - 9) / 12.0)
        if rl > 1:
            y = int(FIX_Y + 138)
            img[y:y + 4, int(W / 2 - rl):int(W / 2 + rl)] = np.array(GOLD[1], np.float32)
        img = draw_cta(img, k - TL.T_CTA)
    elif e['word']:
        size = BRAND_SIZE if e['kind'] == 'brand' else RS_SIZE
        img = draw_word(img, e['word'], e['orp'], e['kind'], size)
    # readout: visible during the fast part, fades through the pause before the brand
    ra = ease_io((fi - F_RSVP) / 6.0) * (1 - ease_io((fi - (F_BRAND - 12)) / 10.0))
    img = draw_readout(img, _SHOWN[min(fi, NF)], ra)
    return img

def render_frame_full(t):
    if t >= T_ZOOM1 - 0.12 and int(round(t * FPS)) >= int(round((T_ZOOM1) * FPS)):
        return np.clip(render_rsvp(int(round(t * FPS))) + 0.5, 0, 255).astype(np.uint8)
    if t >= T_ZOOM0:
        img = render_zoom(t)
        g_in = ease_io((t - (T_ZOOM1 - 0.12)) / 0.30)
        if g_in > 0:
            img = draw_guides(img, g_in, g_in)
        return np.clip(img + 0.5, 0, 255).astype(np.uint8)
    if t < T_REV:
        img = render_main(t)
        img = draw_counter(img, t)
    else:
        u = t - T_REV
        base = base_at_reveal()
        if u < 0.30:
            e = (u / 0.30) ** 2
            b = 1 + 47 * e
            img = mosaic(base, b)
            off = 7 * math.sin(math.pi * u / 0.30)
            img = np.stack([shift_x(img[..., 0], off), img[..., 1], shift_x(img[..., 2], -off)], 2)
        elif u < 0.56:
            a = ease_io((u - 0.30) / 0.26)
            img = mosaic(base, 48) * (1 - a) + render_vectors(t) * a
        else:
            img = render_vectors(t)
        ca = ease_io((u - 0.04) / 0.30)
        img = draw_counter(img, min(t, MAIN), 1 - ca)
        img = draw_counter_blocks(img, min(t, MAIN), ca)
    img = draw_texts(img, t)
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)

def render_frame(fi):
    return render_frame_full(fi / FPS)

if __name__ == '__main__':
    cv2.setNumThreads(1)
    if len(sys.argv) > 1 and sys.argv[1] == 'still':
        for ts in sys.argv[2:]:
            fi = int(round(float(ts) * FPS)); fi = min(fi, NF - 1)
            Image.fromarray(render_frame(fi)).save(f'{HERE}/out/still_{float(ts):.2f}.png')
        sys.exit(0)
    from multiprocessing import Pool
    os.makedirs(f'{HERE}/out', exist_ok=True)
    video = f'{HERE}/out/video_noaudio.mp4'
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
                           '-c:v', 'libx264', '-preset', 'slow', '-crf', '15', '-tune', 'film',
                           '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                           '-color_range', 'tv', video], stdin=subprocess.PIPE)
    with Pool(4) as p:
        for i, fr in enumerate(p.imap(render_frame, range(NF), chunksize=2)):
            ff.stdin.write(fr.tobytes())
            if i % 30 == 0:
                print('frame', i, flush=True)
    ff.stdin.close()
    sys.exit(ff.wait())
