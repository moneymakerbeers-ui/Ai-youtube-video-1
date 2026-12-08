#!/usr/bin/env python3
"""The balloon that never pops - 7 s, 1080x1920, 30 fps. Frames are rendered in code from two stills."""
import sys, math, subprocess, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from scipy.interpolate import PchipInterpolator

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, DUR = 1080, 1920, 30, 7.0
NF = int(round(FPS * DUR))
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
    env = smoothstep(5.4, 5.8, t) * (1 - smoothstep(6.5, 6.9, t))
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
    z = Z0 + (ZMAX - Z0) * ease_io((t - T_IMP) / (DUR - T_IMP - 0.25))
    tx, ty = CAM_TX, 0.0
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
def draw_counter(img, t):
    if t < T_HOOK:
        return img
    a = smoothstep(0.4, 0.47, t)
    sc = 1.0 + 0.10 * (1 - a)
    s = counter_text(counter_mm(t))
    # tabular layout so the number does not jitter sideways
    adv = [DIGW if c.isdigit() else FONT.getlength(c) for c in s]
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
    t = (NF - 1) / FPS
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

def render_frame(fi):
    t = fi / FPS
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
                zz, txx, _ = camera(min(max(tt, T_HOOK), DUR))
                return SS * (zz * (x - PIV[0]) + PIV[0] + txx)
            mb = blur_positions(fn, t, SHUTTER)
            draw_arrow(warped, None, SS * (z * (YC_W - PIV[1]) + PIV[1] + ty), AS * SS * z, mb=mb)
        else:
            ax, ay = wob_fwd(XC_C + dc, YC_C, wob)
            draw_arrow(warped, z * ax + M[0, 2], z * ay + M[1, 2], AS * SS * z, vib=arrow_vib(t) * z)
        out = cv2.resize(warped, (W, H), interpolation=cv2.INTER_AREA)
    out = white_lift(out)
    out = out[..., ::-1].copy()          # BGR -> RGB
    out = draw_counter(out, t)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)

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
