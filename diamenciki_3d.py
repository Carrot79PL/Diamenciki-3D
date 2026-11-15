"""Male modele 3D ikon mocy: proste bryly (prostopadlosciany, walce, kule, stozki, rurki, wytloczone ksztalty),
rasteryzowane w numpy z z-buforem i cieniowaniem Gourauda. Wynik: arkusze klatek kolysania, pieczone raz na dysk."""
import math
import os

import numpy as np
import pygame

import diamenciki_gems as dg

PW_VER = 1
PW_RES = 128
PW_FRAMES = 64
PW_COLS = 8
EXT = 1.12                                        # kadr obejmuje [-EXT, EXT]


# ------------------------------------------------------------------ siatki ---
class Mesh:
    def __init__(self):
        self.v = []                               # trojkaty: (3, 3) wierzcholki
        self.n = []                               # (3, 3) normalne w wierzcholkach
        self.c = []                               # kolor RGB 0..1
        self.s = []                               # polysk (0 - mat, 1 - metal/szklo)

    def tri(self, a, b, c, col, na=None, nb=None, nc=None, shine=0.5):
        a, b, c = (np.asarray(p, float) for p in (a, b, c))
        fn = np.cross(b - a, c - a)
        ln = np.linalg.norm(fn)
        if ln < 1e-12:
            return
        fn /= ln
        self.v.append((a, b, c))
        self.n.append(tuple(fn if q is None else np.asarray(q, float) / np.linalg.norm(q) for q in (na, nb, nc)))
        self.c.append(col)
        self.s.append(shine)

    def add(self, other, M=None, t=(0, 0, 0)):
        M = np.eye(3) if M is None else M
        t = np.asarray(t, float)
        for v, n, c, s in zip(other.v, other.n, other.c, other.s):
            self.v.append(tuple(M @ p + t for p in v))
            self.n.append(tuple(M @ q for q in n))
            self.c.append(c)
            self.s.append(s)
        return self


def rot(ax, a):
    c, s = math.cos(a), math.sin(a)
    if ax == 'x':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if ax == 'y':
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def box(sx, sy, sz, col, shine=0.5, bevel=0.0):
    m = Mesh()
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    P = [(x, y, z) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)]
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for q in quads:
        a, b, c, d = (P[i] for i in q)
        m.tri(a, b, c, col, shine=shine)
        m.tri(a, c, d, col, shine=shine)
    return m


def cylinder(r, h, col, seg=24, cap_col=None, shine=0.5, r2=None):
    """Walec (albo stozek scity, gdy r2) wzdluz osi y, od -h/2 do h/2."""
    m = Mesh()
    r2 = r if r2 is None else r2
    cap_col = cap_col or col
    for i in range(seg):
        a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        p = lambda a, rr, y: (math.cos(a) * rr, y, math.sin(a) * rr)
        slope = (r - r2) / h
        n = lambda a: (math.cos(a), slope, math.sin(a))
        b0, b1, t0, t1 = p(a0, r, -h / 2), p(a1, r, -h / 2), p(a0, r2, h / 2), p(a1, r2, h / 2)
        m.tri(b0, t0, t1, col, n(a0), n(a0), n(a1), shine)
        m.tri(b0, t1, b1, col, n(a0), n(a1), n(a1), shine)
        if r2 > 0:
            m.tri((0, h / 2, 0), t1, t0, cap_col, shine=shine)
        m.tri((0, -h / 2, 0), b0, b1, cap_col, shine=shine)
    return m


def sphere(r, col, seg=28, rings=16, shine=0.6, sy=1.0):
    m = Mesh()
    for j in range(rings):
        b0, b1 = math.pi * j / rings - math.pi / 2, math.pi * (j + 1) / rings - math.pi / 2
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            q = lambda a, b: np.array([math.cos(b) * math.cos(a), math.sin(b), math.cos(b) * math.sin(a)])
            n00, n01, n10, n11 = q(a0, b0), q(a1, b0), q(a0, b1), q(a1, b1)
            s = np.array([r, r * sy, r])
            m.tri(n00 * s, n10 * s, n11 * s, col, n00, n10, n11, shine)
            m.tri(n00 * s, n11 * s, n01 * s, col, n00, n11, n01, shine)
    return m


def tube(path, r, col, seg=12, shine=0.5):
    """Rurka wzdluz lamanej (lista punktow 3D)."""
    m = Mesh()
    path = [np.asarray(p, float) for p in path]
    rings = []
    for i, p in enumerate(path):
        d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        d /= np.linalg.norm(d)
        up = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
        u = np.cross(d, up)
        u /= np.linalg.norm(u)
        w = np.cross(d, u)
        rings.append([(p + (math.cos(a) * u + math.sin(a) * w) * r, math.cos(a) * u + math.sin(a) * w)
                      for a in (2 * math.pi * k / seg for k in range(seg))])
    for i in range(len(rings) - 1):
        for k in range(seg):
            (a, na), (b, nb) = rings[i][k], rings[i][(k + 1) % seg]
            (c, nc), (d, nd) = rings[i + 1][(k + 1) % seg], rings[i + 1][k]
            m.tri(a, d, c, col, na, nd, nc, shine)
            m.tri(a, c, b, col, na, nc, nb, shine)
    return m


def _earclip(poly):
    pts = list(range(len(poly)))
    P = [np.asarray(p, float) for p in poly]
    area = sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
    if area < 0:
        pts.reverse()
    out = []

    def inside(p, a, b, c):
        d = lambda p1, p2, p3: (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        d1, d2, d3 = d(p, a, b), d(p, b, c), d(p, c, a)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))
    guard = 0
    while len(pts) > 3 and guard < 1000:
        guard += 1
        for i in range(len(pts)):
            ia, ib, ic = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            a, b, c = P[ia], P[ib], P[ic]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 0:
                continue
            if any(inside(P[j], a, b, c) for j in pts if j not in (ia, ib, ic)):
                continue
            out.append((ia, ib, ic))
            pts.pop(i)
            break
    out.append(tuple(pts))
    return out


def extrude(poly, depth, col, side_col=None, shine=0.5, bevel=0.06):
    """Wytloczony ksztalt 2D (x, y) o grubosci depth, z faza na brzegu przedniej i tylnej sciany."""
    m = Mesh()
    side_col = side_col or tuple(v * 0.75 for v in col)
    P = [np.asarray(p, float) for p in poly]
    area = sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
    if area < 0:
        P = P[::-1]
    n = len(P)
    # wewnetrzny obrys (do fazy): przesuniecie wierzcholkow do srodka wzdluz dwusiecznej
    inner = []
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        e1, e2 = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        n1, n2 = np.array([-e1[1], e1[0]]), np.array([-e2[1], e2[0]])
        bis = n1 + n2
        bis /= max(np.linalg.norm(bis), 1e-9)
        k = bevel / max(0.25, bis @ n1)
        inner.append(b + bis * k)
    hz = depth / 2
    tris = _earclip(inner)
    for a, b, c in tris:
        A, B, C = inner[a], inner[b], inner[c]
        m.tri((*A, hz + bevel * 0.6), (*B, hz + bevel * 0.6), (*C, hz + bevel * 0.6), col, shine=shine)
        m.tri((*A, -hz - bevel * 0.6), (*C, -hz - bevel * 0.6), (*B, -hz - bevel * 0.6), side_col, shine=shine)
    for i in range(n):
        j = (i + 1) % n
        a, b = P[i], P[j]
        ia, ib = inner[i], inner[j]
        m.tri((*a, hz), (*b, hz), (*ib, hz + bevel * 0.6), col, shine=shine)          # faza przednia
        m.tri((*a, hz), (*ib, hz + bevel * 0.6), (*ia, hz + bevel * 0.6), col, shine=shine)
        m.tri((*a, -hz), (*ib, -hz - bevel * 0.6), (*b, -hz), side_col, shine=shine)
        m.tri((*a, -hz), (*ia, -hz - bevel * 0.6), (*ib, -hz - bevel * 0.6), side_col, shine=shine)
        m.tri((*a, -hz), (*b, -hz), (*b, hz), side_col, shine=shine)                   # bok
        m.tri((*a, -hz), (*b, hz), (*a, hz), side_col, shine=shine)
    return m


def star_poly(n, r1, r2, phase=math.pi / 2):
    return [(math.cos(phase + math.pi * i / n) * (r1 if i % 2 == 0 else r2),
             math.sin(phase + math.pi * i / n) * (r1 if i % 2 == 0 else r2)) for i in range(2 * n)]


# ------------------------------------------------------------------ modele ---
def model(kind):
    m = Mesh()
    if kind == 'hammer':
        h = Mesh()
        h.add(cylinder(0.075, 1.5, (0.62, 0.38, 0.18), shine=0.25), t=(0, -0.2, 0))
        h.add(cylinder(0.09, 0.28, (0.25, 0.18, 0.14), shine=0.3), t=(0, -0.82, 0))         # uchwyt
        h.add(box(0.82, 0.32, 0.32, (0.72, 0.74, 0.80), shine=0.95), t=(0, 0.58, 0))         # obuch
        h.add(box(0.2, 0.36, 0.36, (0.55, 0.57, 0.63), shine=0.95), t=(0.42, 0.58, 0))
        m.add(h, rot('z', -0.6), (0.05, 0.0, 0))
    elif kind == 'shuffle':
        for k, (a0, col) in enumerate(((0.35, (0.25, 0.85, 1.0)), (math.pi + 0.35, (1.0, 0.35, 0.65)))):
            pts = [(math.cos(a0 + t) * 0.62, math.sin(a0 + t) * 0.62, 0) for t in np.linspace(0, 2.2, 18)]
            m.add(tube(pts, 0.11, col, shine=0.7))
            end, prev = np.array(pts[-1]), np.array(pts[-2])
            d = (end - prev) / np.linalg.norm(end - prev)
            cone = cylinder(0.23, 0.36, col, r2=0.0, shine=0.7)
            ax = np.cross([0, 1, 0], d)
            ang = math.acos(np.clip(d[1], -1, 1))
            if np.linalg.norm(ax) > 1e-6:
                ax /= np.linalg.norm(ax)
                K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
                R = np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K
            else:
                R = np.eye(3)
            m.add(cone, R, end + d * 0.14)
    elif kind == 'plus':
        a, b = 0.24, 0.78
        cross = [(-a, b), (a, b), (a, a), (b, a), (b, -a), (a, -a), (a, -b), (-a, -b), (-a, -a), (-b, -a), (-b, a), (-a, a)]
        m.add(extrude(cross, 0.32, (0.2, 0.85, 0.35), (0.1, 0.55, 0.22), shine=0.7, bevel=0.08))
    elif kind == 'wand':
        w = Mesh()
        w.add(cylinder(0.06, 1.25, (0.16, 0.12, 0.22), shine=0.8), t=(0, -0.3, 0))
        w.add(cylinder(0.065, 0.2, (0.95, 0.95, 1.0), shine=0.8), t=(0, 0.22, 0))
        w.add(cylinder(0.065, 0.16, (0.95, 0.95, 1.0), shine=0.8), t=(0, -0.86, 0))
        m.add(w, rot('z', 0.55), (0.1, -0.1, 0))
        m.add(extrude(star_poly(5, 0.42, 0.18), 0.18, (1.0, 0.82, 0.25), (0.85, 0.55, 0.1), shine=0.9, bevel=0.05),
              t=(-0.35, 0.48, 0.05))
    elif kind == 'bomb':
        m.add(sphere(0.6, (0.16, 0.17, 0.26), shine=0.9), t=(0, -0.15, 0))
        m.add(cylinder(0.2, 0.18, (0.55, 0.56, 0.62), shine=0.9), rot('z', -0.5), (0.27, 0.36, 0))
        fuse = [(0.33 + 0.25 * t, 0.46 + 0.35 * math.sin(t * 2.2), 0.05 * t) for t in np.linspace(0, 1, 10)]
        m.add(tube(fuse, 0.045, (0.7, 0.55, 0.35), seg=8, shine=0.2))
        m.add(sphere(0.09, (1.0, 0.85, 0.3), seg=12, rings=8, shine=0.2), t=fuse[-1])
    elif kind == 'lightning':
        bolt = [(0.15, 0.95), (-0.45, -0.05), (-0.05, -0.05), (-0.25, -0.95), (0.5, 0.15), (0.08, 0.15), (0.35, 0.95)]
        m.add(extrude(bolt, 0.26, (1.0, 0.85, 0.15), (0.9, 0.55, 0.05), shine=0.8, bevel=0.06))
    elif kind == 'color':
        cols = [(1, 0.2, 0.25), (1, 0.55, 0.1), (1, 0.9, 0.15), (0.2, 0.85, 0.35), (0.2, 0.5, 1), (0.7, 0.3, 1)]
        seg = 6
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            pts = [(0, 0)] + [(math.cos(a) * 0.82, math.sin(a) * 0.82) for a in np.linspace(a0, a1, 6)]
            m.add(extrude(pts, 0.22, cols[i], tuple(v * 0.7 for v in cols[i]), shine=0.7, bevel=0.03))
        m.add(cylinder(0.24, 0.34, (0.97, 0.97, 1.0), shine=0.9), rot('x', math.pi / 2))
    elif kind == 'x2':
        m.add(cylinder(0.78, 0.18, (1.0, 0.78, 0.25), shine=0.95, cap_col=(1.0, 0.84, 0.35)), rot('x', math.pi / 2))
        m.add(cylinder(0.62, 0.22, (0.95, 0.7, 0.2), shine=0.95), rot('x', math.pi / 2))
    elif kind == 'storm':
        c = (0.85, 0.88, 0.97)
        for x, y, r in ((-0.38, 0.2, 0.36), (0.05, 0.38, 0.45), (0.45, 0.18, 0.34), (0.0, 0.1, 0.4)):
            m.add(sphere(r, c, shine=0.3, seg=20, rings=12), t=(x, y, 0))
        bolt = [(0.05, -0.05), (-0.22, -0.5), (-0.02, -0.5), (-0.14, -0.95), (0.25, -0.38), (0.05, -0.38), (0.2, -0.05)]
        m.add(extrude(bolt, 0.14, (1.0, 0.85, 0.15), (0.9, 0.55, 0.05), shine=0.8, bevel=0.03), t=(0, 0, 0.1))
    return m


# --------------------------------------------------------------- renderer ---
L1 = np.array([-0.5, 0.7, 0.6]); L1 /= np.linalg.norm(L1)
L2 = np.array([0.7, -0.1, 0.5]); L2 /= np.linalg.norm(L2)


def render(mesh, R, res=PW_RES, ss=2):
    n = res * ss
    V = np.array(mesh.v) @ R.T                    # (T, 3, 3)
    N = np.array(mesh.n) @ R.T
    C = np.array(mesh.c, float)
    S = np.array(mesh.s, float)
    sc = n / (2 * EXT)
    X = n / 2 + V[..., 0] * sc
    Y = n / 2 - V[..., 1] * sc
    Z = V[..., 2]
    # cieniowanie w wierzcholkach
    Nn = N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9)
    diff = np.clip(Nn @ L1, 0, 1) * 0.85 + np.clip(Nn @ L2, 0, 1) * 0.3
    H = L1 + np.array([0, 0, 1.0]); H /= np.linalg.norm(H)
    spec = np.clip(Nn @ H, 0, 1) ** 40 * 1.3
    rim = (1 - np.clip(Nn[..., 2], 0, 1)) ** 3 * 0.35
    shade = C[:, None, :] * (0.45 + 1.15 * diff[..., None]) + (spec * S[:, None])[..., None] + rim[..., None] * 0.6
    zb = np.full((n, n), -1e9)
    img = np.zeros((n, n, 3))
    for t in range(len(V)):
        x0, x1 = int(max(0, np.floor(X[t].min()))), int(min(n - 1, np.ceil(X[t].max())))
        y0, y1 = int(max(0, np.floor(Y[t].min()))), int(min(n - 1, np.ceil(Y[t].max())))
        if x1 < x0 or y1 < y0:
            continue
        (ax, bx, cx), (ay, by, cy) = X[t], Y[t]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
        w1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
        w2 = 1 - w0 - w1
        ins = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not ins.any():
            continue
        z = w0 * Z[t, 0] + w1 * Z[t, 1] + w2 * Z[t, 2]
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        upd = ins & (z > sub)
        if not upd.any():
            continue
        sub[upd] = z[upd]
        col = (w0[..., None] * shade[t, 0] + w1[..., None] * shade[t, 1] + w2[..., None] * shade[t, 2])
        img[y0:y1 + 1, x0:x1 + 1][upd] = col[upd]
    hit = zb > -1e8
    img = 1 - np.exp(-2.1 * img)                  # miekkie przyciecie jasnych odblaskow
    # ciemny obrys - ikona czytelna na kazdym tle
    out = np.zeros((n, n, 4))
    pad = max(1, ss * 2)
    dil = hit.copy()
    for dy in range(-pad, pad + 1):
        for dx in range(-pad, pad + 1):
            if dx * dx + dy * dy <= pad * pad:
                dil |= np.roll(np.roll(hit, dy, 0), dx, 1)
    out[dil, :3] = (0.06, 0.04, 0.1)
    out[dil, 3] = 0.85
    out[hit, :3] = img[hit]
    out[hit, 3] = 1.0
    pre = (out[..., :3] * out[..., 3:]).reshape(res, ss, res, ss, 3).mean((1, 3))
    al = out[..., 3].reshape(res, ss, res, ss).mean((1, 3))
    rgb = pre / np.maximum(al, 1e-6)[..., None]
    res_ = np.zeros((res, res, 4), np.uint8)
    res_[..., :3] = np.clip(rgb * 255, 0, 255)
    res_[..., 3] = np.clip(al * 255, 0, 255)
    return res_


def frame_rot(fr):
    """Klatka kolysania: obrot w lewo i w prawo (petla bez szwu) z lekkim pochyleniem."""
    k = 2 * math.pi * fr / PW_FRAMES
    return rot('x', 0.28 + 0.06 * math.sin(2 * k)) @ rot('y', 0.6 * math.sin(k))


def load_power_sheets(kinds, progress=lambda f: None):
    out = {}
    for i, kind in enumerate(kinds):
        path = os.path.join(dg.GEM_DIR, f"pw3d_{kind}_v{PW_VER}_{PW_RES}.png")
        if os.path.exists(path):
            try:
                out[kind] = pygame.image.load(path)
                continue
            except Exception:
                pass
        mesh = model(kind)
        rows = PW_FRAMES // PW_COLS
        sheet = np.zeros((rows * PW_RES, PW_COLS * PW_RES, 4), np.uint8)
        for fr in range(PW_FRAMES):
            r, c = divmod(fr, PW_COLS)
            sheet[r * PW_RES:(r + 1) * PW_RES, c * PW_RES:(c + 1) * PW_RES] = render(mesh, frame_rot(fr))
        surf = dg.rgba_surface(sheet)
        try:
            pygame.image.save(surf, path)
        except Exception:
            pass
        out[kind] = surf
        progress((i + 1) / len(kinds))
    return out
