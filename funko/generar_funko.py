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
import trimesh
import fast_simplification
import sys, os

VOX = 0.3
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
for s in (-1, 1):
    cx = s * 9.4
    # --- zapatillas: suela + empeine + cordones
    def sole(P, cx=cx):
        qx = np.abs(P[0] - cx) - 7.4 + 6.6; qy = np.abs(P[1] - 0.4) - 14.3 + 6.6
        d2 = L2(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - 6.6
        return extrude(d2, np.abs(P[2] - 1.6) - 1.6, 0.5)

    def upper(P, cx=cx):
        toe = ellipsoid(P, (cx, -6.0, 4.7), (6.5, 7.6, 4.7))
        heel = rbox(P, (cx, 6.3, 5.6), (6.4, 7.7, 4.9), 4.2)
        return smin(toe, heel, 5.0)

    add(sole, (cx - 7.6, -14.2, 0), (cx + 7.6, 15.0, 3.3), SOLE)
    add(upper, (cx - 6.7, -14, 0), (cx + 6.7, 14.5, 11.6), SHOE)
    for yl in (-7.0, -4.7, -2.4, -0.1):
        add(lambda P, cx=cx, yl=yl, upper=upper: np.maximum(
                np.maximum(upper(P) - 0.55, np.abs(P[1] - yl) - 0.5),
                np.maximum(np.abs(P[0] - cx) - 2.8, 5.0 - P[2])),
            (cx - 3.5, yl - 0.8, 5), (cx + 3.5, yl + 0.8, 12.5), LACE, 0.15)
    # --- calcetín
    add(lambda P, s=s: extrude(L2(P[0] - s * 9.2, P[1] - 0.9) - 6.15, np.abs(P[2] - 12.2) - 4.6, 0.7),
        (s * 9.2 - 6.3, -5.5, 7.5), (s * 9.2 + 6.3, 7.3, 17), SOCK)
    # --- pierna
    add(lambda P, s=s: smin(rcone(P, (s * 9.2, 0.9, 13.0), (s * 9.2, 0.9, 50.0), 5.1, 8.0),
                           ellipsoid(P, (s * 9.2, 2.2, 30.0), (6.3, 6.6, 9.0)), 2.0),
        (s * 9.2 - 8.5, -8, 8), (s * 9.2 + 8.5, 10, 58), SKIN)


# --- short (con corte recto en el bajo)
def shorts(P):
    d = rbox(P, (0, 0.9, 53.0), (16.6, 13.3, 6.5), 4.5)
    for s in (-1, 1):
        d = smin(d, rcone(P, (s * 8.9, 0.9, 56.0), (s * 9.0, 0.9, 43.5), 8.9, 9.15), 1.5)
    return np.maximum(d, 45.5 - P[2])


add(shorts, (-19, -13, 45), (19, 15, 60), SHORTS)


# --- camiseta oversize (ligeramente acampanada, bajo recto)
def shirt_body(P):
    t = np.clip((P[2] - 53.5) / 37.0, 0, 1)
    sx = 1.0 + 0.09 * (1 - t)
    return rbox((P[0] / sx, (P[1] - 0.9) / (1.0 + 0.05 * (1 - t)), P[2]), (0, 0, 66.0), (17.4, 13.9, 25.5), 8.0)


SLEEVE = {}
for s in (-1, 1):
    SLEEVE[s] = (np.array([s * 15.8, 0.9, 85.2]), np.array([s * 19.6, 0.9, 72.0]))


def shirt(P):
    d = shirt_body(P)
    for s in (-1, 1):
        a, b = SLEEVE[s]
        sl = np.maximum(rcone(P, a, b + (b - a) * 0.3, 6.7, 6.2), plane(P, b, b - a))
        d = smin(d, sl, 2.5)
    return np.maximum(d, 53.5 - P[2])


add(shirt, (-28, -15, 53), (28, 17, 92.5), SHIRT)

# --- cuello y escote (piel visible en forma de U)
add(lambda P: rcone(P, (0, 0.5, 84), (0, 0.5, 96), 8.3, 8.3), (-9, -8, 80), (9, 9, 98), SKIN)
add(lambda P: ellipsoid(P, (0, -7.2, 90.2), (8.6, 4.8, 5.6)), (-9, -12.5, 84), (9, -1, 96), SKIN)

# --- brazos y manos
ARM_L = ((19.2, 0.9, 78.0), (20.8, -0.3, 53.0))
ARM_R = ((-19.2, 0.9, 78.0), (-22.8, -0.9, 53.0))
add(lambda P: rcone(P, *ARM_L, 4.2, 3.6), (14, -5, 49), (26, 6, 83), SKIN)
add(lambda P: rcone(P, *ARM_R, 4.2, 3.6), (-28, -6, 49), (-14, 6, 83), SKIN)
# mano izquierda (relajada) con pulgar
add(lambda P: smin(ellipsoid(P, (21.2, -0.8, 47.0), (3.9, 5.0, 6.0)),
                   rcone(P, (20.3, -4.3, 50.0), (19.9, -5.8, 46.2), 1.7, 1.4), 1.0),
    (16, -8.5, 40), (26, 5, 54), SKIN, 1.2)
# mano derecha (puño que agarra el mango)
add(lambda P: smin(ellipsoid(P, (-23.4, -1.7, 47.2), (4.0, 4.9, 5.4)),
                   rcone(P, (-21.7, -5.7, 48.8), (-25.1, -6.0, 47.6), 1.7, 1.5), 1.0),
    (-29, -8.5, 41), (-18, 4, 54), SKIN, 1.2)
# pulsera (muñeca izquierda de la figura)
add(lambda P: L2(L2(P[0] - 20.45, P[1] + 0.05) - 4.1, P[2] - 58.7) - 0.62,
    (15, -5.5, 57.5), (26, 5.5, 60), SILVER, 0.15)

# ================================================================== CABEZA
HC = (0.0, -1.5, 116.5); HB = (27.5, 24.0, 24.0); HR = 15.0


def head(P):
    return rbox(P, HC, HB, HR)


add(head, (-28, -26, 92), (28, 23, 141), SKIN, 1.2)
# nariz
add(lambda P: ellipsoid(P, (0, -25.7, 106.3), (1.9, 2.0, 2.7)), (-3, -28.5, 103), (3, -23, 110), SKIN, 0.8)


def relief(P, d2, h):
    """Relieve de altura h que sigue la curvatura de la cara (perfil 2D en XZ)."""
    return np.maximum(np.maximum(head(P) - h, d2), P[1] + 5.0)


EYE_X, EYE_Z, EYE_R = 17.9, 113.3, 5.15
for s in (-1, 1):
    # ojos (discos en relieve)
    add(lambda P, s=s: relief(P, L2(P[0] - s * EYE_X, P[2] - EYE_Z) - EYE_R, 0.6),
        (s * EYE_X - 5.5, -26.5, EYE_Z - 5.5), (s * EYE_X + 5.5, -14, EYE_Z + 5.5), EYE)

    # cejas (arco grueso)
    def brow(P, s=s):
        d = np.minimum(seg2(P[0], P[2], (s * 8.5, 122.0), (s * 15.5, 124.4)),
                       seg2(P[0], P[2], (s * 15.5, 124.4), (s * 22.5, 122.3)))
        return relief(P, d - 1.25, 0.65)

    add(brow, (min(s * 7, s * 24), -27, 120), (max(s * 7, s * 24), -12, 126.5), BROW)
    # pestañas (3 por ojo, en la esquina exterior)
    for ang in (22, 44, 66):
        ca, sa = np.cos(np.radians(ang)), np.sin(np.radians(ang))
        p0 = (s * (EYE_X + 4.6 * ca), EYE_Z + 4.6 * sa); p1 = (s * (EYE_X + 7.7 * ca), EYE_Z + 7.7 * sa)
        add(lambda P, p0=p0, p1=p1: relief(P, seg2(P[0], P[2], p0, p1) - 0.6, 0.55),
            (min(p0[0], p1[0]) - 1, -26.5, EYE_Z), (max(p0[0], p1[0]) + 1, -10, EYE_Z + 9.5), BROW)

# ================================================================== PELO
EC = np.array([-6.0, 6.0, 106.0])


def hair_sdf(P):
    a = ellipsoid(P, (-6.5, 4.5, 114.0), (36.5, 30.0, 35.0))
    b = ellipsoid(P, (-7.0, 7.5, 94.5), (37.0, 27.5, 27.5))
    return smin(a, b, 8.0)


def cut_sdf(P):
    """Zona sin pelo: ventana de la cara (raya al lado) + cuello y hombro izquierdo."""
    w = (L2((P[0] - 2.0) / 25.5, (P[2] - 112.0) / 25.5) - 1) * 25.5
    lower = np.maximum(-(P[0] + 22.0), P[2] - 96.0)
    return np.maximum(np.minimum(w, lower), P[1] + 6.0)


BASE_DEPTH = 1.9
add(lambda P: np.maximum(hair_sdf(P) + BASE_DEPTH, -cut_sdf(P)), (-46, -27, 66), (32, 37, 151), HAIR, 0.8)

# ---- mechones: tubos ondulados que nacen en la raya y caen siguiendo la melena
rng = np.random.default_rng(5)
zp = np.array([0.22, -0.14, 0.96]); zp /= np.linalg.norm(zp)          # raya (polo) ladeada
xp = np.cross([0, 1, 0], zp); xp /= np.linalg.norm(xp)
yp = np.cross(zp, xp)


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


tiers = [(0.10, 7, 0.0), (0.32, 7, 0.5), (0.60, 14, 0.5), (1.05, 9, 0.25)]
strands = []
for th0, n, off in tiers:
    for i in range(n):
        strands.append((th0 + rng.uniform(-0.03, 0.03), 2 * np.pi * (i + off) / n + rng.uniform(-0.04, 0.04)))
starts = np.array([s[0] for s in strands])
c1, c2 = rng.uniform(0, 2 * np.pi, 2)
n_sph = 0
for k_str, (th0, ph) in enumerate(strands):
    th = np.arange(th0, 2.9, 0.013)
    dirs = (np.sin(th)[:, None] * (np.cos(ph) * xp + np.sin(ph) * yp) + np.cos(th)[:, None] * zp)
    pts = surf(dirs)
    nrm = normals(pts)
    z_stop = rng.uniform(70.0, 77.0)
    bad = (nrm[:, 2] < -0.8) | ((pts[:, 2] < z_stop) & (nrm[:, 2] < -0.3)) | (pts[:, 2] < 66.5)
    end = int(np.argmax(bad)) if bad.any() else len(th)
    if end < 8:
        continue
    pts, nrm, th = pts[:end], nrm[:end], th[:end]
    tang = np.gradient(pts, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    lat = np.cross(nrm, tang); lat /= np.linalg.norm(lat, axis=1, keepdims=True)
    s_len = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    r0 = rng.uniform(3.5, 3.9)
    wl = 17.0 * rng.uniform(0.93, 1.07)
    A0 = rng.uniform(3.2, 3.8)
    phase = 2.2 * np.sin(2 * ph + c1) + 1.5 * np.sin(3 * ph + c2) + rng.uniform(-0.9, 0.9)
    lift = 0.9 if (k_str % 2) else -0.6
    for j in range(len(pts)):
        n_act = np.sum(starts <= th[j])
        spacing = 2 * np.pi * 34.0 * abs(np.sin(th[j])) / n_act
        amp = A0 * min(1.0, spacing / 6.5) * min(1.0, s_len[j] / 8.0)
        a = 2 * np.pi * s_len[j] / wl + phase
        r = r0 * min(1.0, 0.55 + s_len[j] / 12.0) * min(1.0, 0.6 + (s_len[-1] - s_len[j]) / 9.0)
        c = pts[j] + nrm[j] * (-0.3 * r0 + lift + 0.5 * np.cos(a)) + lat[j] * amp * np.sin(a)
        q = (np.float32(c[0]), np.float32(c[1]), np.float32(c[2]))
        if float(cut_sdf(q)) < 0.4 * r:
            continue
        add(lambda P, c=c, r=r: L3(P[0] - c[0], P[1] - c[1], P[2] - c[2]) - r, c - r, c + r, HAIR, 0.35)
        n_sph += 1
print("mechones:", len(strands), "esferas:", n_sph)

# ================================================================== RAQUETA
top = np.array([-23.4, -1.7, 51.0])               # extremo del mango (sobre la mano)
tip = np.array([-33.0, -10.2, -0.5])              # punta del aro, apoyada en el suelo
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

TARGET = 1_000_000
if len(mesh.faces) > 1.25 * TARGET:   # solo se simplifica si hace falta
    v2, f2 = fast_simplification.simplify(mesh.vertices.astype(np.float32), mesh.faces.astype(np.int64),
                                          target_reduction=1 - TARGET / len(mesh.faces))
    mesh = trimesh.Trimesh(v2, f2, process=True)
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
