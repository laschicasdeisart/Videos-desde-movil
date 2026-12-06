"""
Figura estilo "vinyl toy" de tenista con melena rizada (v2, proporciones medidas
sobre la imagen de referencia).

Se construye como campo de distancia (SDF) y se convierte en una malla sólida
y cerrada (una sola pieza) lista para imprimir en resina.

Uso:  python3 generar_funko.py salida.stl [--peana]
Unidades: mm. Altura final: 150 mm. Frente de la figura: -Y.
"""
import numpy as np
from skimage import measure
from scipy.interpolate import PchipInterpolator as Pchip
import trimesh
import fast_simplification
import sys, os

VOX = 0.25
BASE = "--peana" in sys.argv
OUT = [a for a in sys.argv[1:] if not a.startswith("--")][0]
Z_FLOOR = -4.0 if BASE else 0.0

xs = np.arange(-52, 41 + VOX, VOX, dtype=np.float32)
ys = np.arange(-34 if BASE else -31, 43 + VOX, VOX, dtype=np.float32)
zs = np.arange(Z_FLOOR - 2, 157 + VOX, VOX, dtype=np.float32)
SHAPE = (len(xs), len(ys), len(zs))
D = np.full(SHAPE, 1e3, np.float32)
LAB = np.zeros(SHAPE, np.uint8)
print("rejilla", SHAPE, np.prod(SHAPE) / 1e6, "M vóxeles")

# etiquetas de color (para la vista previa / guía de pintura)
SKIN, HAIR, SHIRT, SHORTS, SOCK, SHOE, SOLE, EYE, BROW, RK_WHITE, RK_GRIP, RK_ORANGE, RK_STR, SILVER, BASE_L, LACE = range(1, 17)
COLORS = {
    0: (128, 128, 128), SKIN: (222, 170, 120), HAIR: (96, 54, 28), SHIRT: (28, 28, 30), SHORTS: (38, 38, 42),
    SOCK: (245, 245, 245), SHOE: (238, 238, 238), SOLE: (215, 215, 215), EYE: (8, 8, 8), BROW: (70, 40, 22),
    RK_WHITE: (240, 240, 240), RK_GRIP: (25, 25, 25), RK_ORANGE: (235, 90, 30), RK_STR: (200, 200, 200),
    SILVER: (190, 190, 195), BASE_L: (60, 60, 60), LACE: (250, 250, 250),
}


# ------------------------------------------------------------ utilidades SDF
def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def L2(a, b):
    return np.sqrt(a * a + b * b)


def L3(a, b, c):
    return np.sqrt(a * a + b * b + c * c)


def ellipsoid(P, c, r):
    px, py, pz = (P[0] - c[0]) / r[0], (P[1] - c[1]) / r[1], (P[2] - c[2]) / r[2]
    k0 = L3(px, py, pz)
    k1 = L3(px / r[0], py / r[1], pz / r[2])
    return np.where(k1 < 1e-6, -min(r), k0 * (k0 - 1) / np.maximum(k1, 1e-6))


def rbox(P, c, b, r):
    qx = np.abs(P[0] - c[0]) - b[0] + r
    qy = np.abs(P[1] - c[1]) - b[1] + r
    qz = np.abs(P[2] - c[2]) - b[2] + r
    return L3(np.maximum(qx, 0), np.maximum(qy, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(np.maximum(qx, qy), qz), 0) - r


def rcone(P, a, b, ra, rb):
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32)
    ab = b - a
    t = ((P[0] - a[0]) * ab[0] + (P[1] - a[1]) * ab[1] + (P[2] - a[2]) * ab[2]) / float(ab @ ab)
    t = np.clip(t, 0, 1)
    return L3(P[0] - (a[0] + ab[0] * t), P[1] - (a[1] + ab[1] * t), P[2] - (a[2] + ab[2] * t)) - (ra + (rb - ra) * t)


def plane(P, p0, n):
    """Distancia con signo al plano (positivo en el sentido de n)."""
    n = np.asarray(n, np.float32); n = n / np.linalg.norm(n)
    return (P[0] - p0[0]) * n[0] + (P[1] - p0[1]) * n[1] + (P[2] - p0[2]) * n[2]


def extrude(d2, dz, rr):
    """Combina un perfil 2D con un grosor (bordes redondeados rr)."""
    a = d2 + rr; b = dz + rr
    return np.minimum(np.maximum(a, b), 0) + L2(np.maximum(a, 0), np.maximum(b, 0)) - rr


def seg2(px, pz, a, b):
    abx, abz = b[0] - a[0], b[1] - a[1]
    t = np.clip(((px - a[0]) * abx + (pz - a[1]) * abz) / (abx * abx + abz * abz), 0, 1)
    return L2(px - (a[0] + abx * t), pz - (a[1] + abz * t))


def add(fn, lo, hi, lab, k=0.0):
    """Une fn al modelo dentro de la caja [lo, hi] y etiqueta el color."""
    pad = k + 3 * VOX
    idx = []
    for ax, arr in enumerate((xs, ys, zs)):
        i0 = max(int(np.floor((lo[ax] - pad - arr[0]) / VOX)), 0)
        i1 = min(int(np.ceil((hi[ax] + pad - arr[0]) / VOX)) + 1, len(arr))
        if i0 >= i1:
            return
        idx.append((i0, i1))
    sl = tuple(slice(a, b) for a, b in idx)
    P = (xs[sl[0], None, None], ys[None, sl[1], None], zs[None, None, sl[2]])
    old = D[sl]
    d = np.broadcast_to(fn(P), old.shape).astype(np.float32)
    LAB[sl] = np.where(d < old, lab, LAB[sl])
    D[sl] = smin(old, d, k)


# ================================================================== CUERPO
def smax(a, b, k):
    return -smin(-a, -b, k)


def prof(zz, vals):
    f = Pchip(zz, vals)
    return lambda z: f(np.clip(z, zz[0], zz[-1]))


def seg2r(px, pz, a, b, ra, rb):
    """Segmento 2D con radio variable (para cejas y pestañas afiladas)."""
    abx, abz = b[0] - a[0], b[1] - a[1]
    t = np.clip(((px - a[0]) * abx + (pz - a[1]) * abz) / (abx * abx + abz * abz), 0, 1)
    return L2(px - (a[0] + abx * t), pz - (a[1] + abz * t)) - (ra + (rb - ra) * t)


def engrave(d, band, depth):
    """Graba un surco (band < 0) de profundidad depth sobre la superficie d."""
    return np.maximum(d, -np.maximum(band, -(d + depth)))


# ---------------------------------------------------------------- zapatillas
shoe_h = prof([-16, -14.5, -12, -9, -5.5, -2, 1, 4, 9, 13, 16],
              [3.0, 4.7, 6.4, 7.3, 8.1, 9.7, 11.6, 12.3, 12.5, 12.5, 12.0])


def shoe_parts(s):
    cx = s * 9.5
    lx = s * 9.25                                    # eje de la pierna

    def plan(P):                                     # planta: puntera ancha, talón más estrecho
        return seg2r(P[0], P[1], (cx, -7.3), (cx, 7.6), 7.4, 6.6)

    def sole(P):
        d = extrude(plan(P), np.abs(P[2] - 1.8) - 1.8, 0.5)
        return engrave(d, np.abs(P[2] - 1.35) - 0.28, 0.4)        # línea de la mediasuela

    def upper(P):
        h = shoe_h(P[1]) - 0.05 * (P[0] - cx) ** 2
        return smax(smax(plan(P) + 0.7, P[2] - h, 3.0), 1.0 - P[2], 0.5)

    def upper_detail(P):
        d = upper(P)
        ax = np.abs(P[0] - cx)
        d = engrave(d, np.maximum(np.abs(P[1] - (-10.9 + 0.055 * ax * ax)) - 0.3, P[2] - 9.0), 0.4)   # puntera
        d = engrave(d, np.maximum(np.abs(P[1] - (8.2 + 0.28 * (P[2] - 3.6))) - 0.3, 3.0 - ax), 0.4)   # contrafuerte
        d = engrave(d, np.maximum(np.abs(P[2] - (5.2 + 0.10 * (P[1] + 4))) - 0.28,                    # costura lateral
                                  np.maximum(3.5 - ax, np.abs(P[1] - 1.0) - 7.0)), 0.35)
        return d

    def eyestay(P):                                  # refuerzos a los lados de los cordones
        ax = np.abs(P[0] - cx)
        return np.maximum(np.maximum(upper(P) - 0.45, np.abs(ax - 3.6) - 0.85), np.abs(P[1] + 5.6) - 4.9)

    def collar(P):                                   # acolchado del tobillo
        dxy = (L2((P[0] - lx) / 5.9, (P[1] - 1.3) / 6.5) - 1) * 5.9
        return L2(dxy, P[2] - (11.9 + 0.05 * (P[1] - 1.3))) - 0.95

    def tongue(P):
        return ellipsoid(P, (cx, -4.6, 12.0), (3.5, 1.6, 3.6))

    def tab(P):                                      # tirador del talón
        return ellipsoid(P, (cx, 13.3, 12.2), (1.6, 0.9, 1.5))

    def lace(yl):
        return lambda P: np.maximum(np.maximum(upper(P) - 1.0, np.abs(P[1] - yl) - 0.5), np.abs(P[0] - cx) - 4.3)

    return cx, sole, upper_detail, eyestay, collar, tongue, tab, lace


for s in (-1, 1):
    cx, sole, upper_detail, eyestay, collar, tongue, tab, lace = shoe_parts(s)
    lo, hi = (cx - 8, -16, 0), (cx + 8, 16, 16.5)
    add(sole, lo, (cx + 8, 16, 4), SOLE)
    add(upper_detail, lo, hi, SHOE)
    add(eyestay, (cx - 5, -11, 4), (cx + 5, 0, 13), SHOE, 0.15)
    add(collar, (cx - 8.5, -8, 10), (cx + 8.5, 10.5, 14.5), SHOE, 0.4)
    add(tongue, (cx - 4, -7, 8), (cx + 4, -2.5, 16), SHOE, 0.4)
    add(tab, (cx - 2, 12.5, 10), (cx + 2, 15.5, 15), SHOE, 0.3)
    for yl in (-9.3, -7.5, -5.7, -3.9, -2.1):
        add(lace(yl), (cx - 4.6, yl - 0.8, 5), (cx + 4.6, yl + 0.8, 13.5), LACE, 0.15)
    # nudo de los cordones
    add(lambda P, cx=cx: np.minimum(ellipsoid(P, (cx - 1.5, -1.6, 11.5), (1.7, 0.8, 1.0)),
                                    ellipsoid(P, (cx + 1.5, -1.6, 11.5), (1.7, 0.8, 1.0))),
        (cx - 3.5, -2.8, 10), (cx + 3.5, -0.5, 13), LACE, 0.2)

# ---------------------------------------------------------------- calcetines
for s in (-1, 1):
    add(lambda P, s=s: extrude(L2(P[0] - s * 9.25, P[1] - 0.9) - 5.7, np.abs(P[2] - 11.0) - 3.2, 0.4),
        (s * 9.25 - 6, -5, 7.5), (s * 9.25 + 6, 7, 14.5), SOCK)
    add(lambda P, s=s: extrude(L2(P[0] - s * 9.25, P[1] - 0.9) - 6.0, np.abs(P[2] - 15.1) - 1.6, 0.6),
        (s * 9.25 - 6.3, -5.3, 13.3), (s * 9.25 + 6.3, 7.1, 17), SOCK)

# ---------------------------------------------------------------- piernas (tobillo, gemelo, rodilla, muslo)
LZ = [10, 16, 22, 29, 35, 39, 43, 50, 57]
leg_rx = prof(LZ, [5.0, 4.9, 5.6, 6.6, 6.0, 6.2, 6.6, 7.4, 7.8])
leg_ry = prof(LZ, [5.2, 5.1, 5.9, 7.0, 6.4, 6.6, 7.1, 7.9, 8.2])
leg_ox = prof(LZ, [0.0, 0.0, 0.3, 0.8, 0.3, 0.1, 0.1, 0.0, 0.0])
leg_cy = prof(LZ, [0.9, 0.9, 1.5, 2.4, 1.2, 0.3, 0.6, 0.9, 0.9])


def leg(P, s):
    z = P[2]; rx = leg_rx(z); ry = leg_ry(z)
    d = (L2((P[0] - s * (9.2 + leg_ox(z))) / rx, (P[1] - leg_cy(z)) / ry) - 1) * np.minimum(rx, ry)
    d = smin(d, ellipsoid(P, (s * 9.2, -5.4, 39.6), (3.3, 1.8, 3.7)), 2.2)      # rótula
    return np.maximum(d, np.maximum(10.0 - z, z - 57.0))


for s in (-1, 1):
    add(lambda P, s=s: leg(P, s), (s * 9.2 - 9, -8.5, 10), (s * 9.2 + 9, 11, 57), SKIN)

# ---------------------------------------------------------------- short (perneras acampanadas, abertura lateral)
sh_r = prof([44, 46, 50, 54, 58], [9.5, 9.35, 9.0, 8.8, 8.7])


def shorts(P):
    z = P[2]
    d = ellipsoid(P, (0, 0.9, 54.0), (16.8, 12.6, 7.0))
    for s in (-1, 1):
        ax = P[0] - s * 9.0; ay = P[1] - 0.9
        th = np.arctan2(ay, s * ax)                                  # 0 = hacia fuera
        r = sh_r(z) + 0.4 * np.cos(5 * th + 1.0) * np.clip((53 - z) / 7, 0, 1)
        rad = L2(ax, ay)
        zh = 45.4 + 2.8 * np.exp(-(th / 0.5) ** 2) + 0.35 * np.cos(4 * th + 0.5)
        tube = np.maximum(np.maximum(rad - r, zh - z), z - 58.0)
        tube = np.maximum(tube, -np.maximum(rad - (r - 1.1), z - (zh + 1.7)))   # boca hueca de la pernera
        d = smin(d, tube, 1.0)
    return d


add(shorts, (-20, -13.5, 44), (20, 15.5, 60.5), SHORTS)

# ---------------------------------------------------------------- camiseta oversize con pliegues
SZ = [50, 58, 66, 74, 80, 86, 93]
sh_w = prof(SZ, [18.7, 18.2, 17.6, 17.3, 17.2, 16.8, 15.5])
sh_f = prof(SZ, [14.6, 14.2, 13.6, 13.9, 13.6, 12.6, 10.5])
sh_b = prof(SZ, [14.4, 14.0, 13.3, 13.2, 13.4, 12.8, 10.5])
NECK_C = (0.0, -0.6); NECK_R = (9.3, 8.3)


def neck_ring(P):
    dxy = (L2((P[0] - NECK_C[0]) / NECK_R[0], (P[1] - NECK_C[1]) / NECK_R[1]) - 1) * NECK_R[1]
    zpl = 90.4 + 0.22 * (P[1] - NECK_C[1])
    return dxy, zpl


def sleeve(P, s):
    a = np.array([s * 15.5, 0.9, 85.6]); b = np.array([s * 20.3, 0.9, 71.3])
    n = b - a; Ls = np.linalg.norm(n); n = n / Ls
    e2 = np.cross(n, [0, 1, 0])
    rx, ry, rz = P[0] - a[0], P[1] - a[1], P[2] - a[2]
    t = rx * n[0] + ry * n[1] + rz * n[2]
    q1 = ry; q2 = rx * e2[0] + rz * e2[2]
    rad = L2(q1 / 1.07, q2)
    th = np.arctan2(q1, q2)
    u = t / Ls
    wave = np.cos(4 * th + 1.2)
    R = 6.9 - 0.4 * u + 0.9 * np.clip(u - 0.7, 0, 0.4) + 0.28 * wave * np.clip((u - 0.3) / 0.7, 0, 1)
    t_end = Ls + 0.35 * wave
    d = np.maximum(np.maximum(rad - R, t - t_end), -t - 6.0)
    return np.maximum(d, -np.maximum(rad - (R - 1.1), (t_end - 1.9) - t))        # boca hueca de la manga


def shirt(P):
    x, y, z = P; yy = y - 0.9
    w = sh_w(z); dy = np.where(yy < 0, sh_f(z), sh_b(z))
    th = np.arctan2(yy, x)
    a1 = np.clip((74 - z) / 20, 0, 1) ** 1.3
    fold = a1 * (0.85 * np.cos(7 * th + 0.6) + 0.4 * np.cos(12 * th + 2.1)) \
        + 0.3 * np.exp(-((z - 68) / 7) ** 2) * np.sin(0.5 * z + 2 * th + 0.8 * np.sin(3 * th))
    p = 2.6
    col = ((np.abs(x / w) ** p + np.abs(yy / dy) ** p) ** (1 / p) - 1) * np.minimum(w, dy) - fold
    cap = z - (91.4 - 0.016 * x * x - 0.01 * yy * yy + 0.22 * yy)
    d = smax(col, cap, 5.0)
    d = np.maximum(d, (53.3 + 0.7 * np.cos(7 * th + 0.6)) - z)                  # bajo ondulado
    for s in (-1, 1):
        d = smin(d, sleeve(P, s), 2.2)
    dxy, zpl = neck_ring(P)
    d = np.maximum(d, -np.maximum(dxy + 0.3, (zpl - 1.2) - z))                   # agujero del cuello
    return np.minimum(d, L2(dxy, z - zpl) - 1.15)                                # ribete del cuello


add(shirt, (-29, -15.5, 52), (29, 17, 94), SHIRT)

# --- cuello y escote
add(lambda P: rcone(P, (0, 0.3, 84), (0, 0.3, 96), 7.6, 7.6), (-8, -8, 80), (8, 8.5, 98), SKIN)


def neck_skin(P):
    dxy, zpl = neck_ring(P)
    return np.maximum(np.maximum(dxy + 0.2, P[2] - (zpl - 0.4)), (zpl - 3.5) - P[2])


add(neck_skin, (-10, -9.5, 84), (10, 8.5, 93), SKIN)


# ---------------------------------------------------------------- brazos (hombro, codo, antebrazo, muñeca)
def arm(P, p0, p1, p2):
    p0, p1, p2 = (np.asarray(v, float) for v in (p0, p1, p2))
    d = smin(rcone(P, p0, p1, 4.5, 3.85), rcone(P, p1, p2, 3.9, 3.0), 1.5)
    d = smin(d, ellipsoid(P, p1 + (p2 - p1) * 0.3, (4.05, 4.2, 5.2)), 1.5)        # músculo del antebrazo
    return smin(d, L3(P[0] - p1[0], P[1] - p1[1] - 1.3, P[2] - p1[2]) - 3.1, 1.5)  # codo


ARM_L = ((19.4, 1.2, 79.0), (20.6, 2.2, 65.5), (21.2, -0.4, 53.2))
ARM_R = ((-19.4, 1.2, 79.0), (-21.6, 2.4, 65.5), (-23.2, -0.9, 53.2))
add(lambda P: arm(P, *ARM_L), (14, -5.5, 50), (26.5, 8, 84), SKIN)
add(lambda P: arm(P, *ARM_R), (-28.5, -6, 50), (-14, 8, 84), SKIN)


# ---------------------------------------------------------------- mano izquierda (relajada, con dedos)
def hand_left(P):
    d = ellipsoid(P, (21.5, -0.5, 48.8), (2.7, 4.4, 4.8))                       # palma
    fingers = [(-3.3, 5.4, 1.35), (-1.1, 6.1, 1.42), (1.1, 5.6, 1.35), (3.1, 4.5, 1.15)]
    for fy, ln, fr in fingers:
        k1 = (21.9, fy, 46.6); k2 = (21.6, fy * 1.02, 46.6 - ln * 0.5); k3 = (20.5, fy * 1.02, 46.6 - ln)
        f = smin(rcone(P, k1, k2, fr, fr * 0.97), rcone(P, k2, k3, fr * 0.97, fr * 0.85), 0.3)
        d = smin(d, f, 0.45)
    thumb = smin(rcone(P, (20.7, -3.4, 50.6), (20.2, -5.7, 47.6), 1.75, 1.5),
                 rcone(P, (20.2, -5.7, 47.6), (19.9, -6.0, 45.0), 1.5, 1.25), 0.3)
    return smin(d, thumb, 0.7)


add(hand_left, (16.5, -8, 39.5), (25.5, 5.5, 54.5), SKIN, 1.0)

# ---------------------------------------------------------------- mano derecha (puño que agarra el mango)
RK_TOP = np.array([-23.4, -1.7, 51.0])
RK_TIP = np.array([-33.0, -10.2, -0.5])
RK_DIR = (RK_TIP - RK_TOP) / np.linalg.norm(RK_TIP - RK_TOP)


def hand_right(P):
    hp = lambda sv: RK_TOP + RK_DIR * sv
    c = hp(4.2) + np.array([1.7, 0.7, 0.0])
    d = ellipsoid(P, c, (3.0, 4.4, 4.9))                                        # palma
    for sv, fr in ((1.4, 1.3), (3.6, 1.38), (5.8, 1.32), (7.8, 1.15)):          # 4 dedos enrollados
        fc = hp(sv) + np.array([-2.5, 0.2, 0.0])
        d = smin(d, ellipsoid(P, fc, (2.2, 4.0, fr)), 0.4)
    thumb = rcone(P, hp(2.2) + np.array([1.9, -3.3, 0.6]), hp(4.6) + np.array([-2.0, -3.7, 0.0]), 1.6, 1.35)
    return smin(d, thumb, 0.6)


add(hand_right, (-29.5, -8.5, 40), (-17.5, 4.5, 54.5), SKIN, 1.0)

# ---------------------------------------------------------------- pulsera de bolitas (muñeca izquierda)
_p1, _p2 = np.array(ARM_L[1]), np.array(ARM_L[2])
_bc = _p1 + (_p2 - _p1) * 0.56
for i in range(22):
    ang = 2 * np.pi * i / 22
    c = _bc + np.array([4.05 * np.cos(ang), 4.05 * np.sin(ang), 0.25 * np.sin(ang)])
    add(lambda P, c=c: L3(P[0] - c[0], P[1] - c[1], P[2] - c[2]) - 0.72, c - 0.8, c + 0.8, SILVER, 0.1)

# ================================================================== CABEZA
HC = (0.0, -1.5, 116.5); HB = (27.5, 24.0, 24.0); HR = 17.0


def head(P):
    return rbox(P, HC, HB, HR)


add(head, (-28, -26, 92), (28, 23, 141), SKIN, 1.2)


# nariz: pequeña cuña con la base marcada
def nose(P):
    d = rcone(P, (0, -25.1, 109.6), (0, -26.3, 105.7), 0.9, 1.95)
    return smax(d, 104.5 - P[2] + 0.25 * (P[1] + 26.5), 0.5)


add(nose, (-3, -29, 103.5), (3, -23, 111), SKIN, 0.9)


def relief(P, d2, h):
    """Relieve de altura h que sigue la curvatura de la cara (perfil 2D en XZ)."""
    return np.maximum(np.maximum(head(P) - h, d2), P[1] + 5.0)


EYE_X, EYE_Z, EYE_R = 17.9, 113.3, 5.15
for s in (-1, 1):
    # ojos: cúpulas abombadas
    def eye(P, s=s):
        rho = L2(P[0] - s * EYE_X, P[2] - EYE_Z)
        h = 0.45 + 1.05 * np.sqrt(np.clip(1 - (rho / EYE_R) ** 2, 0, 1))
        return relief(P, rho - EYE_R, h)

    add(eye, (s * EYE_X - 5.5, -28, EYE_Z - 5.5), (s * EYE_X + 5.5, -13, EYE_Z + 5.5), EYE)

    # línea de pestañas (delineado) en el borde superior-exterior
    def liner(P, s=s):
        ux = s * (P[0] - s * EYE_X); uz = P[2] - EYE_Z
        rho = L2(ux, uz)
        band = np.maximum(np.abs(rho - (EYE_R + 0.25)) - 0.6, (0.15 * EYE_R - 0.3 * ux) - uz)
        return relief(P, band, 0.8)

    add(liner, (s * EYE_X - 6.5, -28, EYE_Z - 2), (s * EYE_X + 6.5, -11, EYE_Z + 6.5), BROW)
    # pestañas: 3, curvadas y afiladas
    for ang in (10, 36, 62):
        a0, a1 = np.radians(ang), np.radians(ang + 14)
        p0 = (s * (EYE_X + (EYE_R + 0.3) * np.cos(a0)), EYE_Z + (EYE_R + 0.3) * np.sin(a0))
        p1 = (s * (EYE_X + (EYE_R + 2.1) * np.cos(a0)), EYE_Z + (EYE_R + 2.1) * np.sin(a0))
        p2 = (p1[0] + s * 1.9 * np.cos(a1), p1[1] + 1.9 * np.sin(a1))
        add(lambda P, p0=p0, p1=p1, p2=p2: relief(
                P, np.minimum(seg2r(P[0], P[2], p0, p1, 0.8, 0.65), seg2r(P[0], P[2], p1, p2, 0.65, 0.42)), 0.7),
            (min(p0[0], p2[0]) - 1, -28, EYE_Z - 1), (max(p0[0], p2[0]) + 1, -8, EYE_Z + 10.5), BROW)

    # cejas: arco grueso que se afila hacia fuera
    def brow(P, s=s):
        pts = [((s * 8.0, 121.5), 1.4), ((s * 12.5, 123.9), 1.55), ((s * 17.5, 124.7), 1.3), ((s * 23.0, 122.7), 0.6)]
        d = 1e3
        for (pa, ra), (pb, rb) in zip(pts[:-1], pts[1:]):
            d = np.minimum(d, seg2r(P[0], P[2], pa, pb, ra, rb))
        return relief(P, d, 0.85)

    add(brow, (min(s * 6, s * 24.5), -28, 119.5), (max(s * 6, s * 24.5), -11, 127), BROW)

# ================================================================== PELO
EC = np.array([-6.0, 6.0, 106.0])


def hair_sdf(P):
    a = rbox(P, (-5.2, 3.0, 113.5), (34.5, 28.5, 34.0), 25.0)
    b = ellipsoid(P, (-7.0, 7.0, 100.0), (35.5, 26.0, 24.0))
    return smin(a, b, 8.0)


def cut_sdf(P):
    """Zona sin pelo: ventana de la cara (raya al lado) + cuello y hombro izquierdo."""
    w = (L2((P[0] - 2.0) / 25.5, (P[2] - 112.0) / 25.5) - 1) * 25.5
    lower = np.maximum(-(P[0] + 22.0), P[2] - 96.0)
    return np.minimum(np.maximum(w, P[1] + 6.0), np.maximum(lower, P[1] - 1.0))


BASE_DEPTH = 2.4
add(lambda P: np.maximum(smax(hair_sdf(P) + BASE_DEPTH, 84.0 - P[2], 3.0), -cut_sdf(P)),
    (-46, -27, 66), (32, 37, 151), HAIR, 0.8)

# ---- rizos en dos capas: una capa inferior densa que rellena y, encima,
# ---- tirabuzones gruesos que nacen en la raya, se cruzan y cuelgan a distintas alturas
rng = np.random.default_rng(11)
zp = np.array([0.22, -0.14, 0.96]); zp /= np.linalg.norm(zp)          # raya (polo) ladeada
xp = np.cross([0, 1, 0], zp); xp /= np.linalg.norm(xp)
yp = np.cross(zp, xp)
STEP = 0.55                                                            # mm entre esferas de un mechón


def surf(dirs):
    lo = np.full(len(dirs), 6.0); hi = np.full(len(dirs), 80.0)
    for _ in range(28):
        mid = (lo + hi) / 2
        p = EC + dirs * mid[:, None]
        v = hair_sdf((p[:, 0], p[:, 1], p[:, 2]))
        hi = np.where(v > 0, mid, hi); lo = np.where(v > 0, lo, mid)
    return EC + dirs * ((lo + hi) / 2)[:, None]


def normals(p, e=0.05):
    g = np.stack([hair_sdf((p[:, 0] + e, p[:, 1], p[:, 2])) - hair_sdf((p[:, 0] - e, p[:, 1], p[:, 2])),
                  hair_sdf((p[:, 0], p[:, 1] + e, p[:, 2])) - hair_sdf((p[:, 0], p[:, 1] - e, p[:, 2])),
                  hair_sdf((p[:, 0], p[:, 1], p[:, 2] + e)) - hair_sdf((p[:, 0], p[:, 1], p[:, 2] - e))], 1)
    return g / np.linalg.norm(g, axis=1, keepdims=True)


def make_lock(th0, ph, r0, wl0, A0, lift, n_amp, z_tip, n_active, k_blend):
    """Un mechón: sigue la melena desde th0, ondula en hélice y termina colgando."""
    th = np.arange(th0, 2.9, 0.016)
    dirs = (np.sin(th)[:, None] * (np.cos(ph) * xp + np.sin(ph) * yp) + np.cos(th)[:, None] * zp)
    pts = surf(dirs)
    nrm = normals(pts)
    z_free = rng.uniform(75.0, 83.0)
    bad = (nrm[:, 2] < -0.15) | ((pts[:, 2] < z_free) & (nrm[:, 2] < 0.05)) | (pts[:, 2] < 72)
    end = int(np.argmax(bad)) if bad.any() else len(th)
    if end < 10:
        return 0
    pts, nrm, th = pts[:end], nrm[:end], th[:end]
    tang = np.gradient(pts, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    lat = np.cross(nrm, tang); lat /= np.linalg.norm(lat, axis=1, keepdims=True)
    spacing = 2 * np.pi * 34.0 * np.abs(np.sin(th)) / np.array([n_active(t) for t in th])
    # tramo final colgante: cae en vertical y se recoge un poco hacia dentro
    n_free = int(max(0.0, pts[-1][2] - z_tip) / STEP)
    if n_free > 0:
        n_h = nrm[-1].copy(); n_h[2] = 0; n_h /= np.linalg.norm(n_h)
        p = pts[-1].copy(); extra = []
        for i in range(n_free):
            q = (i + 1) / n_free
            d = tang[-1] * (1 - q) + np.array([0, 0, -1.0]) * q - n_h * 0.3 * q
            p = p + d / np.linalg.norm(d) * STEP
            extra.append(p.copy())
        pts = np.vstack([pts, extra])
        nrm = np.vstack([nrm, np.tile(n_h, (n_free, 1))])
        lat = np.vstack([lat, np.tile(lat[-1], (n_free, 1))])
        spacing = np.concatenate([spacing, np.full(n_free, spacing[-1])])
    s_len = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    L = s_len[-1]
    a = rng.uniform(0, 2 * np.pi)
    count = 0
    for j in range(len(pts)):
        u = s_len[j] / L
        if j:
            a += 2 * np.pi * (s_len[j] - s_len[j - 1]) / (wl0 * (1 - 0.38 * u))   # rizo más cerrado hacia la punta
        ramp = min(1.0, s_len[j] / 9.0)
        amp = min(A0 * (0.55 + 0.45 * u), 0.5 * spacing[j] + 1.2) * ramp
        tipq = max(0.0, (s_len[j] - (L - 7.0)) / 7.0)
        r = r0 * min(1.0, 0.5 + s_len[j] / 10.0) * (1 - 0.2 * tipq)
        off_n = -1.5 + (lift + 1.5) * ramp + n_amp * np.cos(a) * ramp + 1.3 * tipq ** 2
        c = pts[j] + lat[j] * amp * np.sin(a) + nrm[j] * off_n
        q = (np.float32(c[0]), np.float32(c[1]), np.float32(c[2]))
        if float(cut_sdf(q)) < 0.4 * r:
            continue
        add(lambda P, c=c, r=r: L3(P[0] - c[0], P[1] - c[1], P[2] - c[2]) - r, c - r, c + r, HAIR, k_blend)
        count += 1
    LOCK_LOG.append((round(th0, 2), len(pts), count))
    return count


LOCK_LOG = []
n_sph = 0
# capa inferior: densa, rizo pequeño
tiers = [(0.12, 8, 0.0), (0.30, 8, 0.5), (0.55, 16, 0.5), (0.95, 16, 0.25)]
under = [(th0 + rng.uniform(-0.03, 0.03), 2 * np.pi * (i + off) / n + rng.uniform(-0.05, 0.05))
         for th0, n, off in tiers for i in range(n)]
u_starts = np.array([s[0] for s in under])
for th0, ph in under:
    n_sph += make_lock(th0, ph, rng.uniform(2.6, 2.9), rng.uniform(11, 14), 2.0, -1.6, 0.4,
                       rng.uniform(75.0, 82.0), lambda t: max(1, np.sum(u_starts <= t)), 0.35)
# capa superior: tirabuzones gruesos y sueltos
upper_locks = [(0.15 + rng.uniform(-0.04, 0.04), 2 * np.pi * (i + 0.3) / 8 + rng.uniform(-0.12, 0.12)) for i in range(8)]
upper_locks += [(rng.uniform(0.45, 1.25), 2 * np.pi * (i + 0.7) / 15 + rng.uniform(-0.12, 0.12)) for i in range(15)]
o_starts = np.array([s[0] for s in upper_locks])
for th0, ph in upper_locks:
    n_sph += make_lock(th0, ph, rng.uniform(3.3, 4.1), rng.uniform(15, 21), rng.uniform(3.0, 4.2),
                       rng.uniform(1.2, 2.2), 1.2, rng.uniform(70.0, 79.0),
                       lambda t: max(1, np.sum(o_starts <= t)), 0.3)
print("mechones:", len(under) + len(upper_locks), "esferas:", n_sph)
if os.environ.get("LOCKS"): print(LOCK_LOG)

# ================================================================== RAQUETA
top = RK_TOP + RK_DIR * 1.6                       # extremo del mango (oculto dentro del puño)
tip = RK_TIP                                      # punta del aro, apoyada en el suelo
a_dir = tip - top; L_tot = np.linalg.norm(a_dir); a_dir /= L_tot
A_ax, B_ax = 13.2, 9.5
head_c = tip - a_dir * A_ax
u = np.array([-0.656, 0.755, 0.0]); u -= (u @ a_dir) * a_dir; u /= np.linalg.norm(u)
w_dir = np.cross(a_dir, u)
L_h = L_tot - 2 * A_ax                            # distancia mango -> inicio del aro


def rk_local(P):
    rx, ry, rz = P[0] - head_c[0], P[1] - head_c[1], P[2] - head_c[2]
    return (rx * a_dir[0] + ry * a_dir[1] + rz * a_dir[2], rx * u[0] + ry * u[1] + rz * u[2],
            rx * w_dir[0] + ry * w_dir[1] + rz * w_dir[2])


def rk_frame(P):
    s, t, w = rk_local(P)
    e = (L2(s / A_ax, t / B_ax) - 1) * min(A_ax, B_ax)
    return extrude(np.abs(e + 1.25) - 1.25, np.abs(w) - 1.45, 0.5)


def rk_strings(P):
    s, t, w = rk_local(P)
    e = (L2(s / A_ax, t / B_ax) - 1) * min(A_ax, B_ax)
    plate = np.maximum(e + 1.5, np.abs(w) - 0.45)
    sp = 2.3
    ls = np.abs(s - sp * np.round(s / sp)); lt = np.abs(t - sp * np.round(t / sp))
    ridges = np.maximum(np.maximum(e + 1.5, np.minimum(ls, lt) - 0.32), np.abs(w) - 0.8)
    return np.minimum(plate, ridges)


def rk_throat(P):
    p_a = top + a_dir * (L_h - 9.5)
    d = 1e3
    for side in (-1, 1):
        d = np.minimum(d, rcone(P, p_a, head_c - a_dir * (A_ax - 2.0) + u * side * 5.8, 1.35, 1.25))
    return np.minimum(d, rcone(P, top + a_dir * (L_h - 13.0), p_a, 1.7, 1.5))


def rk_grip(P):
    return np.minimum(rcone(P, top, top + a_dir * (L_h - 12.5), 2.15, 1.95),
                      rcone(P, top - a_dir * 0.3, top + a_dir * 0.9, 2.6, 2.6))


rk_lo = np.minimum(top, tip) - 12; rk_hi = np.maximum(top, tip) + 12
add(rk_strings, rk_lo, rk_hi, RK_STR)
add(rk_frame, rk_lo, rk_hi, RK_WHITE)
add(rk_throat, rk_lo, rk_hi, RK_ORANGE, 0.2)
add(rk_grip, rk_lo, rk_hi, RK_GRIP)

# ================================================================== SUELO / PEANA
if BASE:
    add(lambda P: extrude((L2((P[0] + 5) / 37.0, (P[1] + 4) / 25.0) - 1) * 25.0, np.abs(P[2] + 2.0) - 2.0, 0.8),
        (-43, -30, -4), (33, 22, 0), BASE_L)
D = np.maximum(D, Z_FLOOR - zs[None, None, :])    # corte plano de apoyo

# ================================================================== MALLA
print("marching cubes...")
# nivel ligeramente distinto de 0 para evitar triángulos degenerados en planos alineados con la rejilla
verts, faces, _, _ = measure.marching_cubes(D, level=0.0137, spacing=(VOX, VOX, VOX))
origin = np.array([xs[0], ys[0], zs[0]], np.float32)
verts += origin
mesh = trimesh.Trimesh(verts, faces, process=True)
comps = sorted(mesh.split(only_watertight=False), key=lambda m: len(m.faces), reverse=True)
print("bruto:", len(mesh.faces), "triángulos; componentes:", [len(c.faces) for c in comps[:5]])
mesh = comps[0]
trimesh.smoothing.filter_taubin(mesh, lamb=0.5, nu=-0.53, iterations=4)

TARGET = 1_200_000
if len(mesh.faces) > 1.25 * TARGET:   # solo se simplifica si hace falta
    v2, f2 = fast_simplification.simplify(mesh.vertices.astype(np.float32), mesh.faces.astype(np.int64),
                                          target_reduction=1 - TARGET / len(mesh.faces))
    dec = trimesh.Trimesh(v2, f2, process=True)
    if dec.is_watertight:
        mesh = dec
    else:
        print("simplificación descartada (no estanca); se conserva la malla completa")
if not mesh.is_watertight:
    if os.environ.get('DEBUG_RAW'): mesh.export(os.environ['DEBUG_RAW'])
    import pymeshfix
    mf = pymeshfix.MeshFix(mesh.vertices, mesh.faces)
    mf.repair()
    mesh = trimesh.Trimesh(mf.points, mf.faces, process=True)
    print("reparada con pymeshfix")
trimesh.repair.fix_normals(mesh)

# colores por vértice (se muestrea la etiqueta un poco hacia dentro de la superficie)
pin = mesh.vertices - mesh.vertex_normals * 0.2
ijk = np.clip(np.round((pin - origin) / VOX).astype(int), 0, np.array(SHAPE) - 1)
labs = LAB[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
lut = np.zeros((32, 4), np.uint8); lut[:, 3] = 255
for kk, col in COLORS.items():
    lut[kk, :3] = col
vcol = lut[labs]

# apoyar en z=0 y escalar a 150 mm exactos de alto
mesh.apply_translation([0, 0, -mesh.bounds[0][2]])
sc = 150.0 / mesh.extents[2]
mesh.apply_scale(sc)
print("escala final %.4f" % sc)
print("triángulos:", len(mesh.faces), "| estanca:", mesh.is_watertight, "| volumen válido:", mesh.is_volume)
print("dimensiones (mm):", np.round(mesh.extents, 1), "| volumen macizo: %.0f cm3" % (mesh.volume / 1000))
com = mesh.center_mass
foot = mesh.vertices[mesh.vertices[:, 2] < 0.15]
print("centro de masas (x,y): %.1f, %.1f | apoyo x: %.1f..%.1f  y: %.1f..%.1f" % (
    com[0], com[1], foot[:, 0].min(), foot[:, 0].max(), foot[:, 1].min(), foot[:, 1].max()))
mesh.export(OUT)
print("guardado", OUT, "%.1f MB" % (os.path.getsize(OUT) / 1e6))
colored = trimesh.Trimesh(mesh.vertices, mesh.faces, vertex_colors=vcol, process=False)
colored.export(os.path.splitext(OUT)[0] + "_color.ply")
