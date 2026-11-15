# -*- coding: utf-8 -*-
"""
Kamienie i tekstury gry Diamenciki 3D.

Kazdy kamien to wielościan wypukly (przeciecie polprzestrzeni n.x <= d) ze
szlifem: blat, korona, rondysta i pawilon. Silnik sledzi promienie przez
bryle (numpy, rzut prostokatny) i cieniuje sciany: udawane zalamanie swiatla,
odbicia "lamp studyjnych", odblaski, efekt Fresnela, jasne krawedzie.

Kazdy kamien renderujemy w FRAMES klatkach obrotu do arkusza PNG
w assets/gems (tylko przy pierwszym uruchomieniu). Uruchom ten plik,
aby wygenerowac wszystkie arkusze:

    python3 diamenciki_gems.py

Autor gry: Tomasz Marchewka (c) 2026
"""
import math
import os
import random
import sys

import numpy as np
import pygame

KINDS = 7                   # liczba kolorow kamieni
PRISM = 7                   # rodzaj "pryzmat" (teczowy)
FRAMES = 40                 # klatki obrotu kamienia
SHEET_COLS = 8              # klatki w wierszu arkusza
RES = 240                   # rozdzielczosc jednej klatki (piksele)
SS = 2                      # nadprobkowanie (wygladzanie krawedzi)
EXT = 1.2                   # klatka obejmuje kwadrat [-EXT, EXT]
GEM_VER = 11                # zmiana wymusza ponowne szlifowanie kamieni
HERO_RES = 400              # wielki kamien na stronie tytulowej
HERO_FRAMES = 48
HERE = os.path.dirname(os.path.abspath(__file__))
GEM_DIR = os.path.join(getattr(sys, '_MEIPASS', HERE), "assets", "gems")

# kolory bazowe kamieni (0..1): czerwony, pomaranczowy, zolty, zielony,
# niebieski, fioletowy, bialy, pryzmat
GEM_COLORS = [(1.0, 0.10, 0.14), (1.0, 0.46, 0.05), (1.0, 0.82, 0.08), (0.10, 0.86, 0.30),
              (0.12, 0.45, 1.0), (0.70, 0.18, 1.0), (0.92, 0.96, 1.0), (1.0, 1.0, 1.0)]


# --------------------------------------------------------- bryly kamieni ---
def _plane(n, p):
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    return np.concatenate([n, [n @ np.asarray(p, float)]])


def ring(count, r, z, slope, phase=0.0):
    """Pierscien `count` scian nachylonych o `slope`, przechodzacych przez (r, z)."""
    out = []
    for i in range(count):
        a = phase + 2 * math.pi * i / count
        out.append(_plane((math.cos(a), math.sin(a), slope), (r * math.cos(a), r * math.sin(a), z)))
    return out


def table(z):
    return [_plane((0, 0, 1), (0, 0, z))]


def scaled(planes, sx, sy, sz):
    out = []
    for p in planes:
        n = np.array([p[0] / sx, p[1] / sy, p[2] / sz])
        ln = np.linalg.norm(n)
        out.append(np.concatenate([n / ln, [p[3] / ln]]))
    return out


def moved(planes, tx, ty):
    return [np.concatenate([p[:3], [p[3] + p[0] * tx + p[1] * ty]]) for p in planes]


def gem_shapes():
    """Os z wskazuje do widza (blat kamienia)."""
    P = math.pi
    s = {}
    # czerwony szesciokat
    s[0] = scaled(table(0.50) + ring(6, 1, 0, 0) + ring(6, 1, 0.06, 0.75) + ring(6, 0.92, 0.18, 0.42, P / 6)
                  + ring(6, 1, -0.06, -0.9) + ring(6, 0.95, -0.06, -1.2, P / 6), 0.88, 0.88, 1)
    # pomaranczowy pieciokat
    s[1] = moved(table(0.48) + ring(5, 0.84, 0, 0, -P / 2) + ring(5, 0.98, 0, 0, P / 2)
                 + ring(5, 0.84, 0.05, 0.8, -P / 2) + ring(5, 0.9, 0.14, 0.55, P / 2)
                 + ring(5, 0.84, -0.05, -0.85, -P / 2) + ring(5, 0.9, -0.05, -1.0, P / 2), 0, -0.07)
    # zolty trojkat (trylion)
    s[2] = moved(table(0.44) + ring(3, 0.55, 0, 0, -P / 2) + ring(3, 0.9, 0, 0, P / 2)
                 + ring(3, 0.55, 0.05, 0.75, -P / 2) + ring(3, 0.88, 0.06, 0.8, P / 2)
                 + ring(3, 0.55, -0.05, -0.6, -P / 2) + ring(3, 0.88, -0.05, -0.7, P / 2), 0, -0.175)
    # zielony kwadrat (szlif szmaragdowy)
    s[3] = scaled(table(0.34) + ring(8, 1, 0, 0) + ring(8, 1, 0.04, 1.6) + ring(8, 0.86, 0.2, 0.45)
                  + ring(8, 1, -0.04, -0.75) + ring(8, 0.7, -0.3, -1.6), 0.86, 0.9, 1)
    # niebieski romb
    s[4] = scaled(table(0.46) + ring(4, 0.72, 0, 0, P / 4) + ring(4, 0.98, 0, 0) + ring(4, 0.72, 0.05, 0.9, P / 4)
                  + ring(4, 0.9, 0.1, 0.7) + ring(4, 0.72, -0.05, -0.8, P / 4) + ring(4, 0.9, -0.05, -0.9), 0.8, 1.0, 1)
    # fioletowy odwrocony trojkat
    s[5] = moved(table(0.44) + ring(3, 0.55, 0, 0, P / 2) + ring(3, 0.9, 0, 0, -P / 2)
                 + ring(3, 0.55, 0.05, 0.75, P / 2) + ring(3, 0.88, 0.06, 0.8, -P / 2)
                 + ring(3, 0.55, -0.05, -0.6, P / 2) + ring(3, 0.88, -0.05, -0.7, -P / 2), 0, 0.175)
    # bialy: kropla (owal zakonczony szpicem u gory)
    s[6] = scaled(pear(), 0.8, 0.8, 1)
    # diament specjalny (z 5 kamieni) i bohater menu: teczowy osmiokat z duzymi fasetami
    s[7] = (table(0.46) + ring(8, 1, 0, 0) + ring(8, 1, 0.06, 0.8) + ring(8, 0.86, 0.2, 0.42, P / 8)
            + ring(8, 1, -0.06, -0.95, P / 8) + ring(8, 0.98, -0.06, -1.3))
    return {k: np.array(scaled(v, 1, 1, 0.8), np.float32) for k, v in s.items()}


def brilliant():
    """Szlif brylantowy w proporcjach Tolkowsky'ego (promien rondysty 1): tafla 53%, korona 34,5 st.,
    pawilon 40,75 st.; 8 faset gwiazdowych, 8 latawcowych, 16 gornych i 16 dolnych przyrondystowych,
    8 glownych pawilonu."""
    P = math.pi
    def t(a):
        return 1 / math.tan(a)
    zc = 0.32                                    # wysokosc korony (tafla)
    g = 0.025                                    # polowa grubosci rondysty
    out = table(zc + g)
    out += ring(32, 1.0, 0, 0)                   # rondysta
    out += ring(8, 1.0, g, t(math.radians(34.5)))                       # fasety latawcowe korony
    out += ring(8, 0.53 / math.cos(P / 8), zc + g, t(math.radians(21)), P / 8)   # gwiazdowe przy tafli
    out += ring(16, 1.0, g, t(math.radians(41.5)), P / 16)              # gorne przyrondystowe
    out += ring(8, 1.0, -g, -t(math.radians(40.75)))                    # glowne pawilonu
    out += ring(16, 1.0, -g, -t(math.radians(42.5)), P / 16)            # dolne przyrondystowe
    return out


def _cut(planes, ang, dist):
    """Pionowe sciecie z fazami u gory i u dolu - tworzy szpic kamienia."""
    c, s_ = math.cos(ang), math.sin(ang)
    return planes + [_plane((c, s_, 0), (dist * c, dist * s_, 0)),
                     _plane((c, s_, 0.9), (dist * c, dist * s_, 0.02)),
                     _plane((c, s_, -0.9), (dist * c, dist * s_, -0.02))]


def pear():
    """Szlif gruszkowy (kropla): owal zakonczony szpicem."""
    P = math.pi
    s = scaled(table(0.46) + ring(16, 1, 0, 0) + ring(8, 1, 0.06, 0.85) + ring(8, 0.84, 0.2, 0.45, P / 8)
               + ring(8, 1, -0.06, -0.95, P / 16) + ring(8, 0.96, -0.06, -1.25), 0.8, 1.15, 1)
    for a in (P / 2 - 0.62, P / 2 + 0.62):
        s = _cut(s, a, 1.12 * math.cos(0.62))
    return s


def _upright(planes):
    """Kryształ zbudowany wzdluz osi z stawiamy pionowo (os z -> os y ekranu)."""
    return [np.array([p[0], p[2], p[1], p[3]]) for p in planes]


def boss_shapes():
    """Wielkie krysztaly bossow - kazdy rodzaj kamienia ma inny, naturalny ksztalt krysztalu."""
    P = math.pi
    s = {}
    # rubin: szesciokatny slup zakonczony z obu stron ostrymi piramidami, z fazami
    s[0] = _upright(ring(6, 0.64, 0, 0) + ring(6, 0.64, 0.42, 1.3) + ring(6, 0.64, -0.42, -1.3)
                    + ring(6, 0.7, 0.0, 0.18, P / 6) + ring(6, 0.7, 0.0, -0.18, P / 6))
    # szmaragd: masywna osmiokatna kolumna z plaskimi szczytami i fazowanymi krawedziami
    s[1] = _upright(ring(4, 0.62, 0, 0) + ring(4, 0.68, 0, 0, P / 4) + table(0.9)
                    + [_plane((0, 0, -1), (0, 0, -0.9))] + ring(8, 0.62, 0.72, 1.0, P / 8)
                    + ring(8, 0.62, -0.72, -1.0, P / 8))
    # szafir: smukly szesciokatny krysztal z dlugim grotem u gory i krotkim u dolu
    s[2] = _upright(ring(6, 0.42, 0, 0, P / 6) + ring(6, 0.42, 0.45, 0.62, P / 6)
                    + ring(6, 0.42, -0.62, -1.6, P / 6) + ring(6, 0.45, 0.2, 0.25))
    # ametyst: dwunastoscian rombowy - sciany jak w druzie
    rd = []
    for a, b in ((0, 1), (0, 2), (1, 2)):
        for sa in (-1, 1):
            for sb in (-1, 1):
                n = [0.0, 0.0, 0.0]
                n[a], n[b] = sa, sb
                rd.append(_plane(n, np.array(n) * 0.66 / math.sqrt(2)))
    s[3] = scaled(_upright(rd), 1.0, 1.15, 1.0)
    # topaz: prostokatny slup zakonczony dachem (klin) i piramidka
    s[4] = scaled(_upright(ring(4, 0.6, 0, 0, P / 4) + ring(4, 0.6, 0.55, 1.4, P / 4)
                           + ring(4, 0.6, -0.55, -1.4, P / 4) + ring(4, 0.66, 0.0, 0.0)), 1.12, 1.05, 0.85)
    # bursztyn: zaokraglona, wieloscienna bryla - jak oszlifowany samorodek
    pts = []
    n_ = 34
    for i in range(n_):
        y = 1 - 2 * (i + 0.5) / n_
        r = math.sqrt(1 - y * y)
        a = i * 2.39996
        pts.append(_plane((math.cos(a) * r, y, math.sin(a) * r), (math.cos(a) * r * 0.8, y * 0.8, math.sin(a) * r * 0.8)))
    s[5] = scaled(pts, 1.05, 1.2, 1.0)
    return {k: np.array(scaled(v, 1, 1, 0.8), np.float32) for k, v in s.items()}


BOSS_RES, BOSS_FRAMES = 400, 40
BOSS_GEM = {0: 0, 3: 1, 4: 2, 5: 3, 2: 4, 1: 5}     # rodzaj kamienia bossa -> ksztalt krysztalu


def load_boss_sheets(progress=lambda f: None):
    """Arkusze obrotu krysztalow bossow (liczone raz, potem z dysku): {rodzaj kamienia: Surface}."""
    shapes, out = None, {}
    items = sorted(BOSS_GEM.items())
    for i, (kind, sh) in enumerate(items):
        path = os.path.join(GEM_DIR, f"boss{kind}_v1_{BOSS_RES}.png")
        if os.path.exists(path):
            try:
                out[kind] = pygame.image.load(path)
                continue
            except Exception:
                pass
        shapes = shapes or boss_shapes()
        rows = BOSS_FRAMES // SHEET_COLS
        sheet = np.zeros((rows * BOSS_RES, SHEET_COLS * BOSS_RES, 4), np.uint8)
        for fr in range(BOSS_FRAMES):
            img = render_gem(shapes[sh], GEM_COLORS[kind], 2 * math.pi * fr / BOSS_FRAMES, res=BOSS_RES)
            r, c = divmod(fr, SHEET_COLS)
            sheet[r * BOSS_RES:(r + 1) * BOSS_RES, c * BOSS_RES:(c + 1) * BOSS_RES] = img
            progress((i + fr / BOSS_FRAMES) / len(items))
        surf = rgba_surface(sheet)
        try:
            os.makedirs(GEM_DIR, exist_ok=True)
            pygame.image.save(surf, path)
        except Exception:
            pass
        out[kind] = surf
    return out


def rot_face(spin, tilt=-0.55):
    """Obrot wokol osi tafli (kamien zawsze zwrocony do widza), potem pochylenie - dla bohatera menu."""
    cz, sz = math.cos(spin), math.sin(spin)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    cx, sx = math.cos(tilt), math.sin(tilt)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    return rx @ rz


def rot_matrix(spin, tilt=-0.3):
    cx, sx = math.cos(tilt), math.sin(tilt)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    cy, sy = math.cos(spin), math.sin(spin)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    return ry @ rx


def _norm(*v):
    a = np.array(v, np.float32)
    return a / np.linalg.norm(a)


L1 = _norm(-0.45, 0.7, 0.55)
L2 = _norm(0.6, 0.25, 0.75)
KDIR = np.array([0.55, 0.75, 0.37], np.float32)
# miekkie "lampy studyjne", ktore odbijaja sie w scianach
LOBES = [_norm(math.cos(a) * 0.8, math.sin(a) * 0.8 + 0.2, 0.6) for a in (0.3, 1.4, 2.5, 3.6, 4.7, 5.6)]


def render_gem(pl, color, spin, prism=False, res=RES, ss=SS, fire=False, rot=None, brill=False):
    """Sledzenie promieni przez wielościan; zwraca RGBA uint8 (res, res, 4). fire - teczowe rozblyski
    (dyspersja) jak w prawdziwym brylancie; rot - wlasna macierz obrotu."""
    n = res * ss
    lin = ((np.arange(n, dtype=np.float32) + 0.5) / n * 2 - 1) * EXT
    X, Y = np.meshgrid(lin, -lin)
    x, y = X.ravel(), Y.ravel()
    npix = x.size
    R = rot if rot is not None else rot_matrix(spin)
    nv = (pl[:, :3] @ R.T).astype(np.float32)
    d = pl[:, 3]
    nz = nv[:, 2]
    ent = np.where(nz > 1e-5)[0]
    ext = np.where(nz < -1e-5)[0]
    par = np.where(np.abs(nz) <= 1e-5)[0]
    z0 = 3.0

    def tvals(idx):
        no = np.outer(x, nv[idx, 0]) + np.outer(y, nv[idx, 1]) + z0 * nz[idx]
        return (no - d[idx]) / nz[idx]

    te = tvals(ent)
    k = te.argmax(1)
    tnear = te[np.arange(npix), k]
    hit = tnear < tvals(ext).min(1)
    if par.size:
        hit &= np.all(np.outer(x, nv[par, 0]) + np.outer(y, nv[par, 1]) <= d[par], axis=1)
    fid = ent[k]
    nrm = nv[fid]

    rnd = ((np.sin(np.arange(len(pl)) * 12.9898 + 1.7) * 43758.5453) % 1.0).astype(np.float32)
    f = rnd[fid]
    nzv = np.clip(nrm[:, 2], 0, 1)
    kd = nrm @ KDIR
    if prism:
        base = 0.55 + 0.45 * np.cos(2 * math.pi * (f + kd * 0.6)[:, None] + np.array([0, 2.094, 4.189]))
    else:
        base = np.broadcast_to(np.array(color, np.float32), (npix, 3))
    # udawane zalamanie: blask zmienia sie z kierunkiem sciany i z polozeniem na niej
    s = 0.5 + 0.5 * np.sin(kd * 6.0 + f * 6.283 + (x * 1.7 - y * 1.3) * 2.2)
    r2 = (x * x + y * y) / (EXT * EXT)
    inner = base * (0.22 + 1.25 * s * s * (0.4 + 0.6 * f))[:, None]
    inner += base * (0.55 * np.clip(1 - r2 * 1.6, 0, 1) * (0.4 + 0.6 * nzv))[:, None]
    refl = 2 * nzv[:, None] * nrm - np.array([0, 0, 1], np.float32)
    sky = 0.15 + 0.85 * np.clip(refl[:, 1] * 0.5 + 0.5, 0, 1) ** 2
    spec = np.clip(refl @ L1, 0, 1) ** 60 * 3.2 + np.clip(refl @ L2, 0, 1) ** 16 * 0.5
    for lobe in LOBES:
        spec += np.clip(refl @ lobe, 0, 1) ** 36 * 0.9
    fr = 0.05 + 0.95 * (1 - nzv) ** 4
    col = (inner * (1 - 0.5 * fr)[:, None] + (fr * sky)[:, None] * (0.55 * base + 0.45)
           + spec[:, None] * (0.75 + 0.25 * base))
    if brill:                                    # brylant: kalejdoskop odbic pawilonu widziany przez korone
        hp = np.stack([x, y, z0 - tnear], 1) @ R          # punkt trafienia w ukladzie kamienia
        ang = np.arctan2(hp[:, 1], hp[:, 0]) / (2 * math.pi) * 16 + 0.5
        sec = np.floor(ang).astype(np.int32)
        tri = np.abs(ang - np.floor(ang) - 0.5) * 2
        rad = np.hypot(hp[:, 0], hp[:, 1])
        par = (sec % 2).astype(np.float32)
        v = 0.5 + 0.5 * np.cos(rad * 9.0 + par * math.pi + tri * 2.4 + f * 3.0)
        v = np.clip(v * 1.4 - 0.2, 0, 1) ** 1.6
        k_ = 0.12 + 1.35 * v
        col = col * (0.35 + 0.65 * k_)[:, None] + (v ** 4 * 0.6)[:, None]
    if fire:                                     # dyspersja: kazda faseta rozszczepia swiatlo na inny kolor
        hue = 2 * math.pi * (f * 2.7 + kd * 0.9 + (x - y) * 0.35)[:, None] + np.array([0, 2.094, 4.189])
        rb = 0.5 + 0.5 * np.cos(hue)
        amt = (np.clip(s, 0, 1) ** 3 * (0.35 + 0.65 * f) * 0.75 + np.clip(spec, 0, 1.2) * 0.35)
        col = col * (1 - 0.35 * np.clip(amt, 0, 1))[:, None] + rb * amt[:, None]

    # jasne krawedzie miedzy scianami
    fg, hg = fid.reshape(n, n), hit.reshape(n, n)
    edge = np.zeros((n, n), bool)
    edge[:, :-1] |= fg[:, :-1] != fg[:, 1:]
    edge[:-1, :] |= fg[:-1, :] != fg[1:, :]
    edge &= hg
    col = col.reshape(n, n, 3)
    col[edge] += 0.22 * (0.5 + 0.5 * base.reshape(n, n, 3)[edge])
    col = (1 - np.exp(-1.8 * col)) ** 0.85

    # szklo: wnetrze polprzezroczyste (widac przez nie plansze), krawedzie, odblaski i fazy kryja mocniej
    hit_op = np.clip(0.66 + 0.5 * fr + 0.5 * np.clip(spec, 0, 1.5) + 0.15 * s * s * f, 0, 1).reshape(n, n)
    hit_op[edge] = 1.0
    if prism:
        hit_op = np.clip(hit_op + 0.2, 0, 1)
    else:                                            # barwione szklo: przeswitujace wnetrze w pelnym kolorze kamienia
        bc = np.array(color, np.float32)
        lum = col.max(2, keepdims=True)
        sat = np.clip(bc / max(bc.max(), 1e-3) * lum ** 0.8 * 1.15, 0, 1)
        k = (0.4 + 0.5 * np.clip(1 - hit_op, 0, 1))[..., None] * np.where(edge, 0.3, 1.0)[..., None]
        col = col * (1 - k) + sat * k
    a = hg.astype(np.float32) * hit_op
    pre = (col * a[..., None]).reshape(res, ss, res, ss, 3).mean((1, 3))
    alpha = a.reshape(res, ss, res, ss).mean((1, 3))
    rgb = pre / np.maximum(alpha, 1e-6)[..., None]
    out = np.zeros((res, res, 4), np.uint8)
    out[..., :3] = np.clip(rgb * 255, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    return out


def rgba_surface(a):
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    return pygame.image.frombuffer(a.tobytes(), (w, h), 'RGBA').copy()


def _sheet_jobs():
    """(nazwa pliku, rodzaj, rozdzielczosc, klatki) dla wszystkich arkuszy."""
    jobs = [(f"gem{k}_v{GEM_VER}_{RES}.png", k, RES, FRAMES) for k in range(KINDS + 1)]
    jobs.append((f"hero_v{GEM_VER}_{HERO_RES}.png", PRISM, HERO_RES, HERO_FRAMES))
    return jobs


def load_gem_sheets(progress=lambda f: None):
    """Arkusze klatek obrotu: {rodzaj: Surface} oraz arkusz wielkiego kamienia tytulowego."""
    shapes = gem_shapes()
    out, todo = {}, []
    names = {job[0] for job in _sheet_jobs()}
    if os.path.isdir(GEM_DIR):                       # arkusze z dawnych wersji
        for f in os.listdir(GEM_DIR):
            if f.endswith('.png') and f.startswith(('gem', 'hero')) and f not in names:
                try:
                    os.remove(os.path.join(GEM_DIR, f))
                except OSError:
                    pass
    for name, k, res, frames in _sheet_jobs():
        path = os.path.join(GEM_DIR, name)
        if os.path.exists(path):
            try:
                out[name] = pygame.image.load(path)
                continue
            except Exception:
                pass
        todo.append((name, k, res, frames, path))
    # koszt klatki rosnie z kwadratem rozdzielczosci
    total = sum(fr * (res / RES) ** 2 for _, _, res, fr, _ in todo) or 1
    done = 0.0
    for name, k, res, frames, path in todo:
        rows = frames // SHEET_COLS
        sheet = np.zeros((rows * res, SHEET_COLS * res, 4), np.uint8)
        for fr in range(frames):
            if name.startswith('hero'):              # bohater menu: teczowy osmiokat krecacy sie wokol osi tafli
                img = render_gem(shapes[k], GEM_COLORS[k], 0, prism=True, res=res,
                                 rot=rot_face(2 * math.pi / 8 * fr / frames, tilt=-0.45))
            else:
                img = render_gem(shapes[k], GEM_COLORS[k], 2 * math.pi * fr / frames, prism=(k == PRISM), res=res)
            r, c = divmod(fr, SHEET_COLS)
            sheet[r * res:(r + 1) * res, c * res:(c + 1) * res] = img
            done += (res / RES) ** 2
            progress(done / total)
        surf = rgba_surface(sheet)
        try:
            os.makedirs(GEM_DIR, exist_ok=True)
            pygame.image.save(surf, path)
        except Exception:
            pass
        out[name] = surf
    gems = {k: out[f"gem{k}_v{GEM_VER}_{RES}.png"] for k in range(KINDS + 1)}
    return gems, out[f"hero_v{GEM_VER}_{HERO_RES}.png"]


# -------------------------------------------------------------- tekstury ---
def _grid(size):
    v = (np.arange(size, dtype=np.float32) + 0.5) / size * 2 - 1
    return np.meshgrid(v, v)


def _white(a):
    a = np.clip(a, 0, 1)
    w = np.full_like(a, 255)
    return rgba_surface(np.dstack([w, w, w, a * 255]).astype(np.uint8))


def art_glow(size=128):
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    return _white(np.exp(-r * r * 4.5) * np.clip(1 - r, 0, 1))


def art_spark(size=128):
    x, y = _grid(size)
    ax, ay = np.abs(x), np.abs(y)
    a = np.maximum(np.exp(-ax * 16) * np.exp(-y * y * 2.5), np.exp(-ay * 16) * np.exp(-x * x * 2.5))
    return _white(a + np.exp(-(x * x + y * y) * 30))


def art_star(size=128):
    """Gwiazdka o 8 ramionach - blysk na kamieniu."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y) + 1e-6
    th = np.arctan2(y, x)
    arms = np.abs(np.cos(th * 2)) ** 40 + 0.4 * np.abs(np.cos(th * 2 + math.pi / 4)) ** 60
    return _white(arms * np.exp(-r * 3.5) + np.exp(-r * r * 40))


def art_ring(size=192):
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    return _white(np.exp(-((r - 0.82) / 0.09) ** 2))


def art_shadow(size=96):
    x, y = _grid(size)
    a = 0.75 * np.exp(-(x * x + y * y) * 3.2)
    z = np.zeros_like(a)
    return rgba_surface(np.dstack([z, z, z, a * 255]).astype(np.uint8))


def art_smoke(size=128, seed=3):
    """Klab dymu: miekka plama z szumem."""
    x, y = _grid(size)
    rng = np.random.default_rng(seed)
    n = np.zeros_like(x)
    for f in (2, 4, 8):
        g = rng.random((f + 1, f + 1)).astype(np.float32)
        idx = ((x + 1) / 2 * f), ((y + 1) / 2 * f)
        i0, j0 = np.clip(idx[0].astype(int), 0, f - 1), np.clip(idx[1].astype(int), 0, f - 1)
        fx, fy = idx[0] - i0, idx[1] - j0
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        v = (g[j0, i0] * (1 - fx) * (1 - fy) + g[j0, i0 + 1] * fx * (1 - fy)
             + g[j0 + 1, i0] * (1 - fx) * fy + g[j0 + 1, i0 + 1] * fx * fy)
        n += v / f
    a = np.exp(-(x * x + y * y) * 3.0) * np.clip(n * 1.1, 0, 1)
    return _white(a)


def fbm(size, seed, octaves=(2, 4, 8, 16)):
    """Szum wartosci w kilku skalach (0..1)."""
    x, y = _grid(size)
    rng = np.random.default_rng(seed)
    n = np.zeros_like(x)
    total = 0.0
    for f in octaves:
        g = rng.random((f + 1, f + 1)).astype(np.float32)
        fx, fy = (x + 1) / 2 * f, (y + 1) / 2 * f
        i0, j0 = np.clip(fx.astype(int), 0, f - 1), np.clip(fy.astype(int), 0, f - 1)
        tx, ty = fx - i0, fy - j0
        tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
        v = (g[j0, i0] * (1 - tx) * (1 - ty) + g[j0, i0 + 1] * tx * (1 - ty)
             + g[j0 + 1, i0] * (1 - tx) * ty + g[j0 + 1, i0 + 1] * tx * ty)
        n += v / f
        total += 1.0 / f
    return n / total


def _tile2(a):
    """Kafel powtarzalny 2 x 2 - do przewijania tekstury oknem UV."""
    return np.concatenate([np.concatenate([a, a], 1)] * 2, 0)


def art_plasma(size=256):
    """Plazma pod plansza: splatane, swiecace zyly (powtarzalna - przewijana w grze)."""
    v = np.arange(size, dtype=np.float32) / size * 2 * np.pi
    X, Y = np.meshgrid(v, v)
    f = (np.sin(2 * X + 1.5 * np.sin(3 * Y)) + np.sin(2 * Y + 2.0 * np.sin(X))
         + np.sin(X + Y + 1.2 * np.sin(3 * X - Y)) + 0.6 * np.sin(4 * X - 3 * Y + np.sin(2 * Y)))
    veins = np.exp(-np.abs(np.sin(f * 1.6)) * 7)
    glow = (f - f.min()) / (np.ptp(f) + 1e-6)
    a = np.clip(veins * 0.95 + glow ** 2 * 0.35, 0, 1)
    return _white(_tile2(a))


def art_galaxy(size=512, seed=3):
    """Galaktyka spiralna: dwa ramiona z pylem, jasne jadro i iskry gwiazd."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y) + 1e-4
    th = np.arctan2(y, x)
    arms = (0.5 + 0.5 * np.cos(2 * th - 6.0 * np.log(r + 0.08))) ** 3
    dust = fbm(size, seed, octaves=(4, 8, 16, 32))
    a = arms * np.exp(-r * 2.0) * (0.4 + 0.9 * dust) * 2.3 + np.exp(-r * r * 60) * 1.3 + np.exp(-r * 5) * 0.25
    rng = np.random.default_rng(seed)
    stars = (rng.random((size, size)) > 0.9985) * np.exp(-r * 1.5)
    a = np.clip(a * np.clip(1.3 - r, 0, 1) + stars, 0, 1)
    return _white(a)


def art_disk(size=512, seed=9):
    """Dysk akrecyjny czarnej dziury: pierscien z wirujacymi smugami."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)
    streak = 0.55 + 0.45 * np.sin(th * 9 + r * 40 + np.sin(th * 3) * 2) * np.sin(th * 4 - r * 25)
    ring = np.clip((r - 0.32) / 0.06, 0, 1) * np.clip((1.0 - r) / 0.5, 0, 1) ** 1.5
    hot = np.exp(-((r - 0.36) / 0.05) ** 2) * 0.8
    return _white(np.clip(ring * streak + hot, 0, 1))


def art_sun(size=256):
    """Slonce synthwave: zolto-rozowy gradient z poziomymi przerwami w dolnej polowie."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    k = (y + 1) / 2
    col = np.dstack([np.full_like(k, 255), 230 - 170 * k, 90 + 120 * k])
    disc = np.clip((0.96 - r) * 40, 0, 1)
    stripes = np.where(y > 0.05, (np.sin((y - 0.05) * (14 + 30 * (y - 0.05)) * np.pi) > -0.2 + 0.9 * (y - 0.05)), 1.0)
    a = disc * stripes + np.exp(-np.clip(r - 0.9, 0, 1) * 14) * 0.25 * (1 - disc)
    return rgba_surface(np.dstack([col, np.clip(a, 0, 1)[..., None] * 255])[..., :4].astype(np.uint8))


def art_city(w=1024, h=256, seed=12):
    """Panorama neonowego miasta: ciemne wiezowce z kolorowymi oknami i antenami."""
    rng = random.Random(seed)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    neon = [(255, 60, 200), (60, 220, 255), (255, 200, 60), (160, 90, 255)]
    for layer, (dark, hmin, hmax) in enumerate((((40, 18, 70), 0.35, 0.7), ((14, 6, 30), 0.25, 0.95))):
        x = -rng.randint(0, 30)
        while x < w:
            bw = rng.randint(24, 70)
            bh = int(h * rng.uniform(hmin, hmax))
            pygame.draw.rect(surf, dark + (255,), (x, h - bh, bw, bh))
            if layer == 1:
                col = rng.choice(neon)
                for wy in range(h - bh + 8, h - 6, 9):
                    for wx in range(x + 5, x + bw - 6, 8):
                        if rng.random() < 0.35:
                            surf.fill(col + (rng.randint(120, 255),), (wx, wy, 4, 5))
                if rng.random() < 0.3:
                    pygame.draw.line(surf, dark + (255,), (x + bw // 2, h - bh), (x + bw // 2, h - bh - 22), 3)
                    pygame.draw.circle(surf, (255, 60, 60, 255), (x + bw // 2, h - bh - 23), 3)
                pygame.draw.line(surf, col + (200,), (x, h - bh), (x + bw - 1, h - bh), 2)
            x += bw + rng.randint(0, 8)
    return surf


def art_eye(size=128):
    """Bialko oka z ciemna obwodka (oczy kamieni i bossa)."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pygame.draw.circle(surf, (20, 10, 30, 255), (c, c), c - 1)
    pygame.draw.circle(surf, (255, 255, 255, 255), (c, c), c - max(2, size // 12))
    pygame.draw.circle(surf, (215, 220, 240, 255), (c, c + size // 10), c - size // 5, 0)
    pygame.draw.circle(surf, (255, 255, 255, 255), (c, c - size // 16), c - size // 4)
    return surf


def art_pupil(size=64):
    """Zrenica z blyskiem."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pygame.draw.circle(surf, (15, 5, 25, 255), (c, c), c - 1)
    pygame.draw.circle(surf, (255, 255, 255, 255), (int(c * 0.65), int(c * 0.65)), max(2, size // 7))
    return surf


def art_chain(size=128):
    """Lancuchy na kamieniu: dwa skrzyzowane ciagi stalowych ogniw."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    n = 7
    for d in (1, -1):
        for i in range(n):
            t = (i + 0.5) / n
            cx, cy = size * t, size * (t if d > 0 else 1 - t)
            w, h = size * 0.24, size * 0.14
            link = pygame.Surface((int(w) + 4, int(h) + 4), pygame.SRCALPHA)
            pygame.draw.ellipse(link, (40, 44, 55, 255), (0, 0, int(w) + 4, int(h) + 4), max(4, size // 14))
            pygame.draw.ellipse(link, (200, 210, 225, 255), (1, 1, int(w) + 2, int(h) + 2), max(3, size // 20))
            pygame.draw.arc(link, (255, 255, 255, 255), (2, 2, int(w), int(h)), 0.4, 2.2, 2)
            ang = 45 * d + (90 if i % 2 else 0)
            rl = pygame.transform.rotate(link, ang)
            surf.blit(rl, (cx - rl.get_width() / 2, cy - rl.get_height() / 2))
    return surf


def art_link(w=128, h=80):
    """Ogniwo lancucha: owalna rurka z metalicznym cieniowaniem (biale - kolor nadaje modulacja)."""
    xs = (np.arange(w) + 0.5 - w / 2)[:, None]
    ys = (np.arange(h) + 0.5 - h / 2)[None, :]
    A, B = w * 0.34, h * 0.26
    r = np.sqrt((xs / A) ** 2 + (ys / B) ** 2)
    T = 0.52                                            # grubosc rurki (w jednostkach promienia)
    d = (r - 1) / T
    inside = np.clip(1 - np.abs(d), 0, 1)
    nz = np.sqrt(np.clip(1 - d * d, 0, 1))
    gx, gy = xs / A ** 2, ys / B ** 2
    gl = np.sqrt(gx * gx + gy * gy) + 1e-6
    nx, ny = d * gx / gl, d * gy / gl
    L = np.array([-0.45, -0.65, 0.62])
    L = L / np.linalg.norm(L)
    dif = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    spec = np.clip(nz * 0.9 + 0.1 - np.hypot(nx + 0.35, ny + 0.5) * 0.9, 0, 1) ** 6
    v = np.clip(0.4 + 0.8 * dif + 0.9 * spec, 0, 1.4)
    rgb = np.clip(np.stack([v, v, v * 1.04], axis=-1) * 205 + spec[..., None] * 60, 0, 255).astype(np.uint8)
    a = (np.clip(inside * 4, 0, 1) * 255).astype(np.uint8)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.surfarray.pixels3d(surf)[:] = rgb
    pygame.surfarray.pixels_alpha(surf)[:] = a
    return surf


def art_padlock(size=128):
    """Klodka: kablak i korpus z dziurka od klucza (biala - kolor nadaje modulacja)."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    s = size / 128
    W = lambda v: max(1, int(v * s))
    pygame.draw.circle(surf, (70, 70, 80), (W(64), W(52)), W(30), W(12))
    pygame.draw.circle(surf, (225, 225, 230), (W(64), W(52)), W(28), W(8))
    pygame.draw.arc(surf, (255, 255, 255), (W(38), W(26), W(52), W(52)), 1.9, 2.9, W(3))
    surf.fill((0, 0, 0, 0), (0, W(56), size, size))
    pygame.draw.rect(surf, (225, 225, 230), (W(34), W(48), W(12), W(14)))
    pygame.draw.rect(surf, (225, 225, 230), (W(82), W(48), W(12), W(14)))
    pygame.draw.rect(surf, (60, 60, 70), (W(22), W(56), W(84), W(64)), border_radius=W(14))
    for i in range(W(58)):                               # korpus: pionowy gradient metalu
        k = i / max(1, W(58))
        v = int(255 - 120 * abs(k - 0.25) ** 0.8)
        pygame.draw.line(surf, (v, v, v), (W(26), W(59) + i), (W(101), W(59) + i))
    pygame.draw.rect(surf, (60, 60, 70), (W(22), W(56), W(84), W(64)), W(4), border_radius=W(14))
    pygame.draw.circle(surf, (40, 30, 30), (W(64), W(80)), W(8))
    pygame.draw.polygon(surf, (40, 30, 30), [(W(59), W(82)), (W(69), W(82)), (W(66), W(102)), (W(62), W(102))])
    pygame.draw.line(surf, (255, 255, 255), (W(32), W(64)), (W(32), W(108)), W(3))
    return surf


def _rot_ellipse(surf, color, center, size, ang, width=0):
    e = pygame.Surface((int(size[0]) + 4, int(size[1]) + 4), pygame.SRCALPHA)
    pygame.draw.ellipse(e, color, (2, 2, int(size[0]), int(size[1])), width)
    e = pygame.transform.rotate(e, ang)
    surf.blit(e, (center[0] - e.get_width() / 2, center[1] - e.get_height() / 2))


def art_wing(w=192, h=256):
    """Prawe skrzydlo motyla (zawias przy lewej krawedzi): biala blona z gradientem, ciemne zylki
    i obwodka z bialymi kropkami - kolor nadaje modulacja, ciemne elementy zostaja ciemne."""
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    up = ((w * 0.46, h * 0.33), (w * 0.96, h * 0.6), -22)
    lo = ((w * 0.34, h * 0.68), (w * 0.68, h * 0.46), 24)
    root = [(0, h * 0.36), (w * 0.3, h * 0.12), (w * 0.4, h * 0.5), (w * 0.28, h * 0.88), (0, h * 0.62)]
    for (c, sz, ang) in (up, lo):                       # ciemna obwodka
        _rot_ellipse(s, (35, 25, 40, 255), c, sz, ang)
    pygame.draw.polygon(s, (35, 25, 40, 255), root)
    for (c, sz, ang) in (up, lo):                       # blona (skrzydla gorne i dolne zrosniete przy zawiasie)
        _rot_ellipse(s, (255, 255, 255, 255), c, (sz[0] * 0.93, sz[1] * 0.9), ang)
    pygame.draw.polygon(s, (255, 255, 255, 255), [(2, h * 0.4), (w * 0.3, h * 0.16), (w * 0.36, h * 0.5),
                                                  (w * 0.26, h * 0.84), (2, h * 0.58)])
    arr = pygame.surfarray.pixels3d(s)                  # gradient: ciemniej przy zawiasie, jasniej na koncu
    xs = np.linspace(0, 1, w)[:, None]
    ys = np.linspace(0, 1, h)[None, :]
    k = np.clip(0.55 + 0.5 * xs - 0.15 * np.abs(ys - 0.5), 0.45, 1.0)
    bright = arr.astype(np.float32).mean(axis=2) > 200
    for i in range(3):
        ch = arr[:, :, i].astype(np.float32)
        arr[:, :, i] = np.where(bright, ch * k, ch).astype(np.uint8)
    del arr
    hx, hy = 0, h * 0.5                                 # zylki z zawiasu
    for ang, ln in ((-62, 0.62), (-40, 0.85), (-20, 0.95), (0, 0.9), (22, 0.72), (45, 0.62), (68, 0.5)):
        a = math.radians(ang)
        ex, ey = hx + math.cos(a) * w * ln, hy + math.sin(a) * h * 0.5 * ln * 1.25
        pygame.draw.line(s, (40, 30, 45, 255), (hx, hy), (ex, ey), max(2, w // 70))
        mx, my = (hx + ex) / 2, (hy + ey) / 2
        pygame.draw.line(s, (40, 30, 45, 200), (mx, my), (mx + math.cos(a + 0.5) * w * 0.15,
                                                         my + math.sin(a + 0.5) * w * 0.15), max(1, w // 110))
    for i in range(9):                                  # biale kropki na obwodce
        a = math.radians(-70 + i * 14)
        px = w * 0.5 + math.cos(a) * w * 0.44
        py = h * 0.3 + math.sin(a) * h * 0.26
        pygame.draw.circle(s, (255, 255, 255, 255), (int(px), int(py)), max(2, w // 45))
    alpha = pygame.surfarray.pixels_alpha(s)            # przy samym zawiasie skrzydlo sie zweza
    alpha[: max(1, w // 40), :] = 0
    del alpha
    return s


def art_wing_spots(w=192, h=256):
    """Oczka na skrzydle (dodawane swiatlem w drugim kolorze)."""
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for (cx, cy, r) in ((0.62, 0.26, 0.13), (0.42, 0.74, 0.1)):
        for k in range(10, 0, -1):
            a = int(255 * (1 - k / 10) ** 1.5)
            pygame.draw.circle(s, (255, 255, 255, a), (int(w * cx), int(h * cy)), int(w * r * k / 10))
    return s


def art_bfly_body(w=48, h=192):
    """Tulow motyla z czulkami."""
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    m = w // 2
    for i in range(7):                                  # segmenty odwloka
        y = int(h * (0.32 + i * 0.085))
        r = max(2, int(w * (0.22 - i * 0.018)))
        pygame.draw.circle(s, (45, 30, 50, 255), (m, y), r)
        pygame.draw.circle(s, (110, 90, 120, 255), (m - r // 3, y - r // 3), max(1, r // 3))
    pygame.draw.circle(s, (40, 28, 45, 255), (m, int(h * 0.24)), int(w * 0.26))      # tulow
    pygame.draw.circle(s, (40, 28, 45, 255), (m, int(h * 0.14)), int(w * 0.18))      # glowa
    for sx in (-1, 1):
        pygame.draw.line(s, (40, 28, 45, 255), (m, int(h * 0.12)), (m + sx * w * 0.42, 2), 2)
        pygame.draw.circle(s, (40, 28, 45, 255), (int(m + sx * w * 0.42), 4), 3)
    return s


def art_cracks(size=256, variants=4, seed=11):
    """Pekniecia w lodzie: rozgalezione biale linie (kilka wariantow obok siebie)."""
    rng = random.Random(seed)
    sheet = pygame.Surface((size * variants, size), pygame.SRCALPHA)
    for v in range(variants):
        ox = v * size

        def crack(x, y, ang, ln, wd, depth):
            pts = [(x, y)]
            for _ in range(int(ln / 8)):
                ang += rng.uniform(-0.45, 0.45)
                x += math.cos(ang) * 8
                y += math.sin(ang) * 8
                pts.append((x, y))
                if depth < 3 and rng.random() < 0.12:
                    crack(x, y, ang + rng.choice((-1, 1)) * rng.uniform(0.6, 1.2), ln * 0.45, max(1, wd - 1), depth + 1)
            pts = [(min(size - 1, max(0, px)) + ox, min(size - 1, max(0, py))) for px, py in pts]
            if len(pts) > 1:
                pygame.draw.lines(sheet, (255, 255, 255, 120), False, pts, wd + 2)
                pygame.draw.lines(sheet, (255, 255, 255, 255), False, pts, wd)

        cx, cy = rng.uniform(0.3, 0.7) * size, rng.uniform(0.3, 0.7) * size
        for i in range(rng.randint(4, 6)):
            crack(cx, cy, i * 2 * math.pi / 5 + rng.uniform(-0.3, 0.3), rng.uniform(0.45, 0.8) * size, 3, 0)
    return sheet


def art_mountains(w=1024, h=320, seed=5, snow=True):
    """Pasmo gor z osniezonymi szczytami (biale - kolor nadaje modulacja)."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(0, 1, w)
    ridge = np.zeros(w)
    for k, amp in ((1.5, 0.3), (3.5, 0.18), (7, 0.08), (15, 0.025)):
        ph = rng.uniform(0, 6.28)
        ridge += amp * (1 - np.abs(np.sin(xs * math.pi * k + ph))) ** 1.5
    ridge = 0.12 + 0.7 * (ridge - ridge.min()) / (ridge.max() - ridge.min() + 1e-6)
    top = (1 - ridge) * h                                # wysokosc grzbietu (piksele od gory)
    yy = np.arange(h)[None, :]
    inside = yy >= top[:, None]
    depth = np.clip((yy - top[:, None]) / (h * 0.5), 0, 1)
    v = 0.55 + 0.35 * (1 - depth)
    if snow:                                             # snieg na szczytach (z nierowna linia)
        line = top[:, None] + h * (0.08 + 0.05 * np.sin(np.arange(w)[:, None] * 0.09))
        cap = (yy < line) & (ridge[:, None] > 0.45)
        v = np.where(cap, 1.0, v)
    shade = 0.88 + 0.14 * np.tanh(np.gradient(top) * 0.15)[:, None]   # stoki: jasniejsza i ciemniejsza strona
    v = np.clip(v * shade, 0, 1)
    rgb = (np.stack([v, v, v], axis=-1) * 255).astype(np.uint8)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.surfarray.pixels3d(s)[:] = rgb
    pygame.surfarray.pixels_alpha(s)[:] = (inside * 255).astype(np.uint8)
    return s


def art_frost(size=512, seed=8):
    """Szron na brzegach ekranu: krystaliczny wzor gestniejacy ku krawedziom (srodek przezroczysty)."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(-1, 1, size)[:, None]
    ys = np.linspace(-1, 1, size)[None, :]
    edge = np.maximum(np.abs(xs), np.abs(ys))
    n = np.zeros((size, size))
    for k in (4, 9, 19, 41, 83):
        a, b = rng.uniform(0, 6.28, 2)
        n += np.abs(np.sin(xs * k * 3.1 + a) * np.cos(ys * k * 2.7 + b) + np.sin((xs + ys) * k * 1.9 + a * b)) / k ** 0.6
    n = (n - n.min()) / (n.max() - n.min())
    alpha = np.clip((edge - 0.62) / 0.38, 0, 1) ** 1.4 * (0.45 + 0.75 * n)
    alpha = np.clip(alpha, 0, 1)
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    v = (215 + 40 * n).clip(0, 255)
    pygame.surfarray.pixels3d(s)[:] = np.stack([v * 0.9, v * 0.97, v], axis=-1).astype(np.uint8)
    pygame.surfarray.pixels_alpha(s)[:] = (alpha * 255).astype(np.uint8)
    return s


def art_snowflake(size=128):
    """Platek sniegu: szesc ramion z odgalezieniami."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    m = size / 2
    for i in range(6):
        a = i * math.pi / 3
        ex, ey = m + math.cos(a) * m * 0.92, m + math.sin(a) * m * 0.92
        pygame.draw.line(s, (255, 255, 255, 255), (m, m), (ex, ey), max(2, size // 32))
        for f in (0.4, 0.65):
            bx, by = m + math.cos(a) * m * 0.92 * f, m + math.sin(a) * m * 0.92 * f
            for d in (-1, 1):
                aa = a + d * 0.75
                pygame.draw.line(s, (255, 255, 255, 255), (bx, by),
                                 (bx + math.cos(aa) * m * 0.28 * (1.2 - f), by + math.sin(aa) * m * 0.28 * (1.2 - f)),
                                 max(1, size // 48))
    pygame.draw.circle(s, (255, 255, 255, 255), (int(m), int(m)), max(2, size // 20))
    return s


def art_symbol(k, size=96):
    """Symbol koloru kamienia (tryb dla daltonistow): kolo, trojkat, kwadrat, romb, gwiazda, krzyz, serce."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    m, r = size / 2, size * 0.42
    W = (255, 255, 255, 255)
    k %= 7
    if k == 0:
        pygame.draw.circle(s, W, (int(m), int(m)), int(r))
    elif k == 1:
        pygame.draw.polygon(s, W, [(m, m - r), (m + r * 0.95, m + r * 0.75), (m - r * 0.95, m + r * 0.75)])
    elif k == 2:
        pygame.draw.rect(s, W, (int(m - r * 0.8), int(m - r * 0.8), int(r * 1.6), int(r * 1.6)))
    elif k == 3:
        pygame.draw.polygon(s, W, [(m, m - r), (m + r * 0.8, m), (m, m + r), (m - r * 0.8, m)])
    elif k == 4:
        pts = []
        for i in range(10):
            rr = r if i % 2 == 0 else r * 0.45
            a_ = -math.pi / 2 + i * math.pi / 5
            pts.append((m + math.cos(a_) * rr, m + math.sin(a_) * rr))
        pygame.draw.polygon(s, W, pts)
    elif k == 5:
        t_ = r * 0.36
        pygame.draw.rect(s, W, (int(m - t_), int(m - r), int(t_ * 2), int(r * 2)))
        pygame.draw.rect(s, W, (int(m - r), int(m - t_), int(r * 2), int(t_ * 2)))
    else:
        pygame.draw.circle(s, W, (int(m - r * 0.45), int(m - r * 0.25)), int(r * 0.52))
        pygame.draw.circle(s, W, (int(m + r * 0.45), int(m - r * 0.25)), int(r * 0.52))
        pygame.draw.polygon(s, W, [(m - r * 0.95, m - r * 0.05), (m + r * 0.95, m - r * 0.05), (m, m + r)])
    return s


def art_rock(size=128, variants=4, seed=3):
    """Faktura skaly (kilka wariantow obok siebie): ziarnisty kamien z jasniejszymi i ciemniejszymi plamami."""
    rng = np.random.default_rng(seed)
    W = size * variants
    xs = np.linspace(0, variants * 4, W)[:, None]
    ys = np.linspace(0, 4, size)[None, :]
    n = np.zeros((W, size))
    for k, amp in ((1, 1.0), (2.3, 0.5), (5.1, 0.25), (11.7, 0.12)):
        a, b, c = rng.uniform(0, 6.28, 3)
        n += amp * (np.sin(xs * k * 1.7 + a + np.sin(ys * k * 1.3 + b)) * np.cos(ys * k * 1.9 + c + np.cos(xs * k)))
    n = (n - n.min()) / (n.max() - n.min())
    grain = rng.random((W, size)) * 0.18
    v = np.clip(0.55 + 0.45 * n + grain - 0.09, 0, 1)
    edge = np.minimum(np.minimum(np.mod(np.arange(W), size)[:, None], size - 1 - np.mod(np.arange(W), size)[:, None]),
                      np.minimum(np.arange(size)[None, :], size - 1 - np.arange(size)[None, :]))
    v = v * np.clip(0.6 + edge / (size * 0.12), 0, 1)            # ciemniejsze krawedzie bloku
    s = pygame.Surface((W, size), pygame.SRCALPHA)
    pygame.surfarray.pixels3d(s)[:] = (np.stack([v, v, v], axis=-1) * 255).astype(np.uint8)
    pygame.surfarray.pixels_alpha(s)[:] = 255
    return s


def art_find(kind, size=128):
    """Znaleziska z kopalni: wegiel, srebro, samorodek zlota, skamielina, geoda, moneta, korona, serce ziemi."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    m = size / 2
    S = lambda v: int(v * size / 128)
    rnd = random.Random(hash(kind) % 1000)

    def nugget(base, hi, dark, n=11, r=40):
        pts = []
        for i in range(n):
            a = i * 2 * math.pi / n
            rr = S(r) * rnd.uniform(0.75, 1.1)
            pts.append((m + math.cos(a) * rr, m + math.sin(a) * rr * 0.85))
        pygame.draw.polygon(s, dark, pts)
        pygame.draw.polygon(s, base, [(m + (x - m) * 0.86, m + (y - m) * 0.86 - S(3)) for x, y in pts])
        pygame.draw.ellipse(s, hi, (m - S(22), m - S(24), S(22), S(14)))
        for _ in range(4):
            x, y = m + rnd.uniform(-25, 25) * size / 128, m + rnd.uniform(-20, 22) * size / 128
            pygame.draw.circle(s, dark, (int(x), int(y)), S(3))
    if kind == 'coal':
        nugget((45, 45, 52), (120, 120, 135), (15, 15, 20))
    elif kind == 'silver':
        nugget((200, 205, 220), (255, 255, 255), (110, 115, 130))
    elif kind == 'gold':
        nugget((250, 195, 50), (255, 245, 170), (160, 100, 20))
    elif kind == 'fossil':                               # amonit: spirala
        pygame.draw.circle(s, (150, 120, 85), (int(m), int(m)), S(46))
        pygame.draw.circle(s, (225, 195, 145), (int(m), int(m)), S(42))
        prev = None
        for i in range(160):
            a = i * 0.11
            r_ = S(40) * (1 - i / 175)
            pt = (m + math.cos(a) * r_, m + math.sin(a) * r_)
            if prev:
                pygame.draw.line(s, (120, 90, 60), prev, pt, max(2, S(4)))
            prev = pt
        for i in range(0, 150, 9):
            a = i * 0.11
            r_ = S(40) * (1 - i / 175)
            pygame.draw.line(s, (150, 120, 85), (m + math.cos(a) * r_, m + math.sin(a) * r_),
                             (m + math.cos(a) * r_ * 0.72, m + math.sin(a) * r_ * 0.72), max(1, S(2)))
    elif kind == 'geode':                                # skorupa i fioletowe krysztaly w srodku
        pygame.draw.circle(s, (110, 85, 70), (int(m), int(m)), S(48))
        pygame.draw.circle(s, (70, 30, 110), (int(m), int(m)), S(36))
        for i in range(14):
            a = i * 2 * math.pi / 14
            tip = (m + math.cos(a) * S(8), m + math.sin(a) * S(8))
            b1 = (m + math.cos(a - 0.22) * S(36), m + math.sin(a - 0.22) * S(36))
            b2 = (m + math.cos(a + 0.22) * S(36), m + math.sin(a + 0.22) * S(36))
            pygame.draw.polygon(s, (190, 120, 255) if i % 2 else (150, 80, 230), [tip, b1, b2])
        pygame.draw.circle(s, (240, 220, 255), (int(m - S(10)), int(m - S(12))), S(5))
    elif kind == 'coin':
        pygame.draw.circle(s, (170, 110, 20), (int(m), int(m)), S(46))
        pygame.draw.circle(s, (255, 190, 60), (int(m), int(m)), S(42))
        pygame.draw.circle(s, (200, 140, 30), (int(m), int(m)), S(34), max(2, S(4)))
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = S(22) if i % 2 == 0 else S(9)
            pts.append((m + math.cos(a) * rr, m + math.sin(a) * rr))
        pygame.draw.polygon(s, (200, 140, 30), pts)
        pygame.draw.arc(s, (255, 245, 190), (int(m - S(40)), int(m - S(40)), S(80), S(80)), 1.9, 3.0, max(2, S(4)))
    elif kind == 'crown':
        base = [(m - S(46), m + S(30)), (m + S(46), m + S(30)), (m + S(46), m - S(16)), (m + S(24), m + S(4)),
                (m, m - S(36)), (m - S(24), m + S(4)), (m - S(46), m - S(16))]
        pygame.draw.polygon(s, (170, 110, 20), base)
        pygame.draw.polygon(s, (255, 205, 60), [(x, y - S(3)) for x, y in base])
        pygame.draw.rect(s, (200, 140, 30), (int(m - S(46)), int(m + S(18)), S(92), S(12)))
        for dx, col in ((-28, (230, 40, 70)), (0, (60, 140, 255)), (28, (60, 220, 120))):
            pygame.draw.circle(s, col, (int(m + S(dx)), int(m + S(24))), S(6))
        for x, y in base[2::2]:
            pygame.draw.circle(s, (255, 255, 230), (int(x), int(y - S(3))), S(5))
    else:                                                # serce ziemi: fasetowany czerwony krysztal
        pts = [(m, m + S(46)), (m - S(46), m - S(4)), (m - S(36), m - S(32)), (m - S(14), m - S(38)), (m, m - S(22)),
               (m + S(14), m - S(38)), (m + S(36), m - S(32)), (m + S(46), m - S(4))]
        pygame.draw.polygon(s, (120, 10, 40), pts)
        pygame.draw.polygon(s, (230, 50, 90), [(m + (x - m) * 0.88, m + (y - m) * 0.88) for x, y in pts])
        for a_, b_ in ((pts[1], (m, m)), (pts[3], (m, m)), (pts[5], (m, m)), (pts[7], (m, m)), (pts[0], (m, m))):
            pygame.draw.line(s, (255, 140, 170), a_, b_, max(1, S(2)))
        pygame.draw.circle(s, (255, 230, 240), (int(m - S(18)), int(m - S(22))), S(6))
    return s


def _fbm(rng, size, octaves=((3, 1.0), (7, 0.5), (15, 0.25), (31, 0.12)), tile=True):
    """Kafelkowy szum (suma sinusow w roznych skalach) 0..1."""
    xs = np.linspace(0, 2 * math.pi, size, endpoint=False)[:, None]
    ys = np.linspace(0, 2 * math.pi, size, endpoint=False)[None, :]
    n = np.zeros((size, size))
    for f, amp in octaves:
        for _ in range(2):
            a, b = rng.integers(1, f + 1, 2)
            p1, p2 = rng.uniform(0, 6.28, 2)
            n += amp * np.sin(xs * a + ys * b + p1 + np.sin(xs * b - ys * a + p2))
    return (n - n.min()) / (n.max() - n.min() + 1e-9)


def _voronoi(rng, size, n):
    """Kafelkowe komorki: odleglosc do krawedzi komorki (0 na pekniecu)."""
    pts = rng.uniform(0, size, (n, 2))
    pts = np.concatenate([pts + [dx * size, dy * size] for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
    xs, ys = np.meshgrid(np.arange(size), np.arange(size), indexing='ij')
    d = np.sqrt((xs[..., None] - pts[:, 0]) ** 2 + (ys[..., None] - pts[:, 1]) ** 2)
    d.sort(axis=-1)
    return d[..., 1] - d[..., 0]


def art_stratum(kind, size=192, seed=1):
    """Faktury warstw kopalni (kafelkowe, 2x2 pola na teksture): piasek, ziemia, glina, skala, granit,
    bazalt, skala magmowa i dno."""
    rng = np.random.default_rng(seed + hash(kind) % 997)
    n = _fbm(rng, size)
    fine = rng.random((size, size))
    xs = np.arange(size)[:, None] * np.ones((1, size))
    ys = np.ones((size, 1)) * np.arange(size)[None, :]
    lerp = lambda a, b, t: np.asarray(a)[None, None, :] * (1 - t[..., None]) + np.asarray(b)[None, None, :] * t[..., None]
    if kind == 'sand':                                   # drobne ziarno, zmarszczki wiatru, polysk
        rip = 0.5 + 0.5 * np.sin(ys * 2 * math.pi / size * 6 + n * 6)
        t = np.clip(0.35 + 0.35 * n + 0.18 * rip + 0.25 * (fine - 0.5), 0, 1)
        img = lerp((176, 140, 80), (240, 214, 150), t)
        img[fine > 0.995] = (255, 250, 230)
    elif kind == 'soil':                                 # ciemna ziemia z kamykami i korzeniami
        t = np.clip(0.3 + 0.5 * n + 0.3 * (fine - 0.5), 0, 1)
        img = lerp((52, 32, 18), (118, 80, 48), t)
        for _ in range(26):
            cx, cy, r = rng.uniform(0, size, 2).tolist() + [rng.uniform(3, 9)]
            dd = np.hypot(((xs - cx + size / 2) % size) - size / 2, ((ys - cy + size / 2) % size) - size / 2)
            m = dd < r
            shade = np.clip(1.15 - dd / r * 0.5 - ((xs - cx) + (ys - cy)) / (r * 4), 0.4, 1.3)
            pc = np.asarray(rng.choice([(140, 125, 110), (110, 95, 85), (160, 140, 115)]))
            img[m] = (pc[None, :] * shade[m][:, None])
        for _ in range(5):                               # korzenie
            x, y, a = rng.uniform(0, size), rng.uniform(0, size), rng.uniform(0, 6.28)
            for _ in range(60):
                a += rng.uniform(-0.3, 0.3)
                x, y = (x + math.cos(a) * 1.5) % size, (y + math.sin(a) * 1.5) % size
                img[int(x), int(y)] = (38, 24, 14)
                img[int(x + 1) % size, int(y)] = (70, 48, 30)
    elif kind == 'clay':                                 # gladka, warstwowa glina
        bands = 0.5 + 0.5 * np.sin(ys * 2 * math.pi / size * 9 + n * 4)
        t = np.clip(0.25 + 0.4 * bands + 0.3 * n + 0.08 * (fine - 0.5), 0, 1)
        img = lerp((140, 62, 36), (205, 120, 78), t)
        img[fine > 0.997] = (235, 220, 200)
    elif kind == 'stone':                                # szary kamien z siatka pekniec
        v = _voronoi(rng, size, 14)
        t = np.clip(0.35 + 0.45 * n + 0.15 * (fine - 0.5), 0, 1)
        img = lerp((92, 92, 96), (176, 174, 168), t)
        edge = np.clip(v / 3.0, 0, 1)
        img = img * (0.45 + 0.55 * edge[..., None])
        img += (np.clip(1 - np.abs(v - 4) / 2, 0, 1) * 25)[..., None]    # jasny brzeg pekniecia
    elif kind == 'granite':                              # rozowo-szare krysztaly z czarnymi i bialymi ziarnami
        t = np.clip(0.4 + 0.4 * n + 0.2 * (fine - 0.5), 0, 1)
        img = lerp((150, 118, 116), (214, 182, 176), t)
        blob = sum(np.roll(np.roll(fine, dx, 0), dy, 1) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) / 9
        blob2 = sum(np.roll(np.roll(rng.random((size, size)), dx, 0), dy, 1) for dx in (-2, -1, 0, 1, 2)
                    for dy in (-1, 0, 1)) / 15
        img[blob > 0.66] = (48, 44, 50)
        img[blob2 > 0.64] = (238, 230, 228)
        img[(blob < 0.36) & (blob2 < 0.42)] = (170, 110, 105)
        img[fine > 0.994] = (255, 255, 255)
    elif kind == 'basalt':                               # ciemne szesciokatne slupy (komorki siatki heksagonalnej)
        hx = size / 5
        pts = []
        for i in range(-1, 7):
            for j in range(-1, 8):
                pts.append(((i + 0.5 * (j % 2)) * hx, j * hx * math.sqrt(3) / 2))
        pts = np.asarray(pts)
        xs_, ys_ = np.meshgrid(np.arange(size), np.arange(size), indexing='ij')
        d = np.sqrt((xs_[..., None] - pts[:, 0]) ** 2 + (ys_[..., None] - pts[:, 1]) ** 2)
        d.sort(axis=-1)
        v = d[..., 1] - d[..., 0]
        t = np.clip(0.35 + 0.4 * n + 0.15 * (fine - 0.5), 0, 1)
        img = lerp((40, 44, 56), (96, 102, 122), t)
        top = np.clip(1 - d[..., 0] / (hx * 0.6), 0, 1)       # wypukle czolo slupa
        img = img * (0.75 + 0.35 * top[..., None]) * (0.35 + 0.65 * np.clip(v / 4, 0, 1))[..., None]
    else:                                                # magma i dno: czarna skala z zarzacymi sie zylami
        v = _voronoi(rng, size, 11 if kind == 'magma' else 7)
        t = np.clip(0.3 + 0.4 * n + 0.15 * (fine - 0.5), 0, 1)
        img = lerp((20, 14, 16), (62, 48, 52), t) if kind == 'magma' else lerp((70, 45, 120), (150, 115, 210), t)
        glow = np.clip(1 - v / (4.0 if kind == 'magma' else 3.0), 0, 1) ** 1.5
        hot = np.asarray((255, 120, 30)) if kind == 'magma' else np.asarray((255, 200, 90))
        img = img * (1 - glow[..., None]) + hot[None, None, :] * glow[..., None]
    img = np.clip(img, 0, 255).astype(np.uint8)
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.surfarray.pixels3d(s)[:] = img
    pygame.surfarray.pixels_alpha(s)[:] = 255
    return s


def art_trophy(size=128, gold=True, plat=False):
    """Puchar osiagniecia (zloty, platynowy albo ciemny - jeszcze nie zdobyty)."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    s = size / 128
    base, hi, dark = ((255, 200, 60), (255, 245, 180), (170, 110, 20)) if gold else ((70, 70, 95), (110, 110, 140),
                                                                                   (40, 40, 60))
    if plat:
        base, hi, dark = (205, 220, 240), (255, 255, 255), (110, 125, 155)
    P = lambda pts: [(x * s, y * s) for x, y in pts]
    pygame.draw.polygon(surf, dark, P([(30, 20), (98, 20), (90, 62), (64, 78), (38, 62)]))
    pygame.draw.polygon(surf, base, P([(34, 22), (94, 22), (87, 60), (64, 74), (41, 60)]))
    pygame.draw.polygon(surf, hi, P([(40, 24), (52, 24), (50, 58), (44, 56)]))
    for sx in (1, -1):
        cx = 64 + sx * 38
        pygame.draw.arc(surf, base, (int((cx - 16) * s), int(26 * s), int(32 * s), int(30 * s)),
                        -1.6 if sx > 0 else 1.5, 1.6 if sx > 0 else 4.7, max(2, int(6 * s)))
    pygame.draw.rect(surf, dark, (int(58 * s), int(74 * s), int(12 * s), int(22 * s)))
    pygame.draw.rect(surf, base, (int(60 * s), int(74 * s), int(8 * s), int(22 * s)))
    pygame.draw.rect(surf, dark, (int(38 * s), int(94 * s), int(52 * s), int(16 * s)), border_radius=int(4 * s))
    pygame.draw.rect(surf, base, (int(40 * s), int(95 * s), int(48 * s), int(12 * s)), border_radius=int(4 * s))
    if gold:
        pygame.draw.circle(surf, (255, 255, 255), (int(64 * s), int(42 * s)), int(7 * s))
    return surf


def art_coin_face(size=128):
    """Awers zlotej monety: wypukly rant, zlobiony brzeg i wybity diament (wysokosc -> cieniowanie)."""
    n = size
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float64)
    x, y = (xs - n / 2 + 0.5) / (n / 2), (ys - n / 2 + 0.5) / (n / 2)
    r = np.sqrt(x * x + y * y)
    h = 0.25 * (1 - r * r)                                   # lekko wypukla tarcza
    rim = np.clip(1 - np.abs(r - 0.86) / 0.07, 0, 1)
    h += 0.55 * rim ** 0.7                                   # podniesiony rant
    ang = np.arctan2(y, x)
    h += 0.05 * (np.sin(ang * 60) > 0) * (r > 0.93)          # zlobienia na samym brzegu
    d = np.abs(x) / 0.42 + np.abs(y + 0.05) / 0.55           # diament: szlif w ksztalcie rombu
    gem = d < 1
    top = (y + 0.05) < -0.18
    facet = np.where(top, 0.75 - 0.25 * np.abs(x) / 0.42, 0.85 - 0.6 * d)
    h += np.where(gem, 0.25 + 0.35 * np.clip(facet, 0, 1), 0)
    h += np.where(np.abs(d - 1) < 0.06, 0.08, 0)             # obwodka diamentu
    gy, gx = np.gradient(h)
    nx, ny, nz = -gx * n * 0.9, -gy * n * 0.9, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    L = np.array([-0.5, -0.6, 0.62]); L /= np.linalg.norm(L)
    dif = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    Hh = np.array([-0.25, -0.3, 1.0]); Hh /= np.linalg.norm(Hh)
    spec = np.clip(nx * Hh[0] + ny * Hh[1] + nz * Hh[2], 0, 1) ** 40
    shade = 0.35 + 0.8 * dif
    base = np.array([255, 196, 60], dtype=np.float64)
    img = base[None, None, :] * shade[..., None]
    img = img * (1 - 0.18 * (1 - r)[..., None] * 0) + 255 * spec[..., None] * 0.9
    img[..., 2] *= np.where(gem, 1.15, 1.0)
    img = np.clip(img, 0, 255)
    a = np.clip((1 - r) * n * 0.5, 0, 1) * 255
    s = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.surfarray.pixels3d(s)[:] = img.transpose(1, 0, 2).astype(np.uint8)
    pygame.surfarray.pixels_alpha(s)[:] = a.T.astype(np.uint8)
    return s


def art_coin_sheet(size=96, frames=32):
    """Obracajaca sie moneta 3D: klatki w jednym rzedzie (grubosc, zlobiony rant, odblask)."""
    face = art_coin_face(size * 2)
    sheet = pygame.Surface((size * frames, size), pygame.SRCALPHA)
    T = size * 0.13                                          # grubosc monety
    for f in range(frames):
        a = f / frames * 2 * math.pi
        c, sn = math.cos(a), math.sin(a)
        w = max(2.0, size * 0.9 * abs(c))
        fr = pygame.Surface((size, size), pygame.SRCALPHA)
        cx = size / 2
        off = sn * T
        steps = max(1, int(abs(off)) + 1)
        for i in range(steps + 1):                           # rant: stos elips przesunietych w bok
            k = i / steps
            x0 = cx - off / 2 + off * k
            ridge = 0.78 + 0.22 * ((i // 2) % 2)
            g_ = 0.55 + 0.35 * k
            col = (int(205 * ridge * g_), int(140 * ridge * g_), int(30 * ridge * g_), 255)
            pygame.draw.ellipse(fr, col, (x0 - w / 2, size * 0.05, w, size * 0.9))
        fx = cx + off / 2                                    # awers (albo rewers) na wierzchu
        img = pygame.transform.smoothscale(face, (int(w), int(size * 0.9)))
        lit = 0.75 + 0.25 * abs(c)
        if lit < 1:
            img.fill((int(255 * lit), int(255 * lit), int(255 * lit), 255), special_flags=pygame.BLEND_RGBA_MULT)
        sweep = (math.sin(a * 2 - 0.6) + 1) / 2              # przesuwajacy sie blask
        if sweep > 0.75:
            glo = pygame.Surface(img.get_size(), pygame.SRCALPHA)
            v = int(55 * (sweep - 0.75) / 0.25)
            glo.fill((v, v, v, 0))
            img.blit(glo, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        fr.blit(img, (int(fx - w / 2), int(size * 0.05)))
        sheet.blit(fr, (f * size, 0))
    return sheet


def art_power(kind, size=128):
    """Ikony mocy: mlotek, tasowanie, dodatek, teczowa rozdzka."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    s = size / 128
    W = lambda v: max(1, int(v * s))
    if kind == 'hammer':
        handle = pygame.Surface((W(16), W(80)), pygame.SRCALPHA)
        handle.fill((150, 95, 45))
        pygame.draw.rect(handle, (205, 145, 80), (0, 0, W(6), W(80)))
        head = pygame.Surface((W(64), W(32)), pygame.SRCALPHA)
        pygame.draw.rect(head, (90, 95, 110), (0, 0, W(64), W(32)), border_radius=W(6))
        pygame.draw.rect(head, (200, 210, 225), (W(3), W(3), W(58), W(10)), border_radius=W(4))
        grp = pygame.Surface((size, size), pygame.SRCALPHA)
        grp.blit(handle, (W(56), W(36)))
        grp.blit(head, (W(32), W(12)))
        rot = pygame.transform.rotozoom(grp, -35, 0.85)
        surf.blit(rot, ((size - rot.get_width()) / 2, (size - rot.get_height()) / 2))
    elif kind == 'shuffle':
        for a0, col in ((0.3, (90, 200, 255)), (3.45, (255, 120, 200))):
            r = pygame.Rect(W(22), W(22), W(84), W(84))
            pygame.draw.arc(surf, col, r, a0, a0 + 2.4, W(12))
            ang = a0 + 2.4
            tx, ty = 64 * s + math.cos(ang) * 42 * s, 64 * s - math.sin(ang) * 42 * s
            dx, dy = -math.sin(ang), -math.cos(ang)
            pygame.draw.polygon(surf, col, [(tx + dx * 16 * s, ty + dy * 16 * s),
                                            (tx - dy * 14 * s, ty + dx * 14 * s), (tx + dy * 14 * s, ty - dx * 14 * s)])
    elif kind == 'bomb':
        pygame.draw.circle(surf, (30, 30, 45), (W(60), W(72)), W(40))
        pygame.draw.circle(surf, (90, 95, 120), (W(48), W(58)), W(12))
        pygame.draw.rect(surf, (120, 120, 140), (W(70), W(24), W(18), W(16)), border_radius=W(3))
        pygame.draw.lines(surf, (200, 160, 100), False, [(W(80), W(24)), (W(90), W(12)), (W(102), W(14))], W(4))
        for i in range(8):
            a = i * math.pi / 4
            pygame.draw.line(surf, (255, 220, 90), (W(106), W(12)),
                             (W(106) + math.cos(a) * W(14), W(12) + math.sin(a) * W(14)), W(3))
        pygame.draw.circle(surf, (255, 255, 220), (W(106), W(12)), W(5))
    elif kind == 'lightning':
        pts = [(64, 6), (30, 70), (58, 70), (44, 122), (98, 50), (68, 50), (86, 6)]
        pygame.draw.polygon(surf, (255, 220, 60), [(W(x), W(y)) for x, y in pts])
        pygame.draw.polygon(surf, (255, 255, 230), [(W(x), W(y)) for x, y in pts], W(4))
    elif kind == 'color':
        for i in range(7):
            a0 = i * 2 * math.pi / 7
            col = [(255, 70, 80), (255, 150, 50), (255, 225, 60), (70, 240, 120), (80, 160, 255), (200, 100, 255),
                   (230, 240, 255)][i]
            pts = [(W(64), W(64))] + [(W(64) + math.cos(a0 + j * 0.15) * W(52), W(64) + math.sin(a0 + j * 0.15) * W(52))
                                      for j in range(7)]
            pygame.draw.polygon(surf, col, pts)
        pygame.draw.circle(surf, (40, 30, 60), (W(64), W(64)), W(20))
        pygame.draw.circle(surf, (255, 255, 255), (W(64), W(64)), W(52), W(4))
    elif kind == 'x2':
        pygame.draw.circle(surf, (200, 140, 30), (W(64), W(64)), W(54))
        pygame.draw.circle(surf, (255, 210, 70), (W(64), W(64)), W(48))
        pygame.draw.circle(surf, (255, 240, 160), (W(64), W(64)), W(48), W(4))
        f = pygame.font.Font(None, W(64))
        t = f.render("x2", True, (110, 60, 0))
        surf.blit(t, (W(64) - t.get_width() / 2, W(66) - t.get_height() / 2))
    elif kind == 'storm':
        for cx, cy, r in ((44, 50, 26), (72, 40, 30), (94, 56, 22), (64, 62, 26)):
            pygame.draw.circle(surf, (150, 160, 200), (W(cx), W(cy)), W(r))
        for cx, cy, r in ((44, 46, 20), (72, 36, 24), (94, 52, 16)):
            pygame.draw.circle(surf, (205, 215, 245), (W(cx), W(cy)), W(r))
        pts = [(62, 70), (44, 104), (60, 104), (50, 126), (82, 92), (66, 92), (78, 70)]
        pygame.draw.polygon(surf, (255, 220, 60), [(W(x), W(y)) for x, y in pts])
    elif kind == 'plus':
        pygame.draw.circle(surf, (60, 200, 110), (W(64), W(64)), W(50))
        pygame.draw.circle(surf, (140, 255, 170), (W(64), W(64)), W(50), W(5))
        pygame.draw.rect(surf, (255, 255, 255), (W(56), W(32), W(16), W(64)), border_radius=W(5))
        pygame.draw.rect(surf, (255, 255, 255), (W(32), W(56), W(64), W(16)), border_radius=W(5))
    else:
        pygame.draw.line(surf, (120, 80, 200), (W(26), W(104)), (W(84), W(46)), W(12))
        pygame.draw.line(surf, (220, 200, 255), (W(28), W(100)), (W(82), W(46)), W(4))
        cx, cy = 88 * s, 40 * s
        pts = []
        for i in range(10):
            r = (30 if i % 2 == 0 else 12) * s
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        pygame.draw.polygon(surf, (255, 230, 90), pts)
        pygame.draw.polygon(surf, (255, 255, 220), pts, W(3))
    return surf


def art_caustic(size=128):
    """Kaustyki: siatka jasnych, falujacych linii swiatla przechodzacego przez szlif kamienia."""
    x, y = _grid(size)
    v = np.abs(np.sin(x * 7 + np.sin(y * 5) * 1.5) * np.sin(y * 6 + np.sin(x * 4) * 1.5))
    lines = np.exp(-v * 9)
    fall = np.clip(1 - np.sqrt(x * x + y * y), 0, 1) ** 1.5
    return _white(np.clip(lines * fall * 1.2 + fall * 0.15, 0, 1))


ICE_VARIANTS = 4


def art_ice(size=256, variants=ICE_VARIANTS, seed=40):
    """Kafle lodu (kilka wariantow obok siebie): mleczny szron, pekniecia, pecherzyki,
    jasne fazowane krawedzie i ukosny polysk - jak bryla lodu ogladana z gory."""
    sheet = pygame.Surface((size * variants, size), pygame.SRCALPHA)
    x, y = _grid(size)
    for v in range(variants):
        rng = random.Random(seed + v)
        cloud = fbm(size, seed + v * 7)
        fine = fbm(size, seed + 50 + v, octaves=(8, 16, 32))
        d = 1 - np.maximum(np.abs(x), np.abs(y))                    # odleglosc od krawedzi kafla
        bevel = np.exp(-d * 16)
        inner = np.exp(-((d - 0.1) / 0.05) ** 2) * 0.25             # cien tuz za faza
        k = np.clip(cloud * 1.4 - 0.2, 0, 1)
        deep, light = np.array([70, 140, 225], np.float32), np.array([215, 242, 255], np.float32)
        col = deep[None, None] * (1 - k[..., None]) + light[None, None] * k[..., None]
        gloss = np.exp(-(((x + y) * 0.7 - 0.35 + (cloud - 0.5) * 0.3) / 0.13) ** 2) * 0.45
        frost = np.clip((fine - 0.66) * 6, 0, 1)
        lift = np.clip(bevel * 0.9 + gloss + frost * 0.8 - inner, -0.3, 1)
        col = col + (255 - col) * np.clip(lift, 0, 1)[..., None] - col * np.clip(-lift, 0, 1)[..., None]
        a = np.clip(0.5 + 0.28 * cloud + bevel * 0.45 + frost * 0.3 + gloss * 0.4, 0, 1)
        tile = rgba_surface(np.dstack([np.clip(col, 0, 255), a * 255]).astype(np.uint8))
        # pekniecia: rozgalezione linie (szeroka mgielka + ostra rysa)
        cracks = pygame.Surface((size, size), pygame.SRCALPHA)

        def crack(px, py, ang, length, width, depth):
            pts = [(px, py)]
            for _ in range(int(length / 10)):
                ang += rng.uniform(-0.5, 0.5)
                px, py = px + math.cos(ang) * 10, py + math.sin(ang) * 10
                pts.append((px, py))
                if depth < 2 and rng.random() < 0.12:
                    crack(px, py, ang + rng.choice((-1, 1)) * rng.uniform(0.6, 1.2), length * 0.4, max(1, width - 1),
                          depth + 1)
            if len(pts) > 1:
                pygame.draw.lines(cracks, (200, 235, 255, 50), False, pts, width + 4)
                pygame.draw.lines(cracks, (255, 255, 255, 210), False, pts, width)

        for _ in range(rng.randint(1, 3)):
            crack(rng.uniform(0, size), rng.uniform(0, size), rng.uniform(0, 6.28), rng.uniform(80, 200), 2, 0)
        for _ in range(rng.randint(5, 11)):                           # pecherzyki powietrza
            bx, by, br = rng.uniform(20, size - 20), rng.uniform(20, size - 20), rng.uniform(2, 7)
            pygame.draw.circle(cracks, (255, 255, 255, 60), (bx, by), br)
            pygame.draw.circle(cracks, (255, 255, 255, 200), (bx, by), br, 1)
            pygame.draw.circle(cracks, (255, 255, 255, 240), (bx - br * 0.35, by - br * 0.35), max(1, br * 0.3))
        tile.blit(cracks, (0, 0))
        sheet.blit(tile, (v * size, 0))
    return sheet


EXPL_FRAMES = 16


def art_explosion(size=128, frames=EXPL_FRAMES, seed=5):
    """Arkusz animacji kuli ognia (4x4 klatki): gorace jadro, rozszerzanie, dogasanie w dym."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    n1 = fbm(size, seed)
    n2 = fbm(size, seed + 1, (4, 8, 16, 32))
    cols = 4
    sheet = np.zeros((size * (frames // cols), size * cols, 4), np.uint8)
    for f in range(frames):
        t = f / (frames - 1)
        R = 0.35 + 0.55 * (1 - (1 - t) ** 2.2)
        edge = R + (n1 - 0.5) * 0.4 * (0.4 + t)
        dens = np.clip((edge - r) / 0.18, 0, 1)
        if t > 0.5:                                    # dogasanie: srodek sie wypala
            hole = np.clip((r - (t - 0.5) * 1.6 * R) / 0.25 + (n2 - 0.5) * 0.8, 0, 1)
            dens *= hole
        heat = np.clip((1 - r / np.maximum(edge, 1e-3)) * 1.6 + (n2 - 0.5) * 0.5, 0, 1) * (1 - t) ** 1.1
        rgb = np.stack([np.clip(0.35 + heat * 2.2, 0, 1),
                        np.clip(heat * 1.9 - 0.15, 0, 1),
                        np.clip(heat * 2.4 - 1.3, 0, 1)], -1)
        smoke = np.clip(t * 1.6 - 0.6, 0, 1)
        rgb = rgb * (1 - smoke * 0.85)[..., None] + smoke * 0.12
        a = dens * (1 - t ** 2.5) * (0.7 + 0.3 * n2)
        rr, cc = divmod(f, cols)
        sheet[rr * size:(rr + 1) * size, cc * size:(cc + 1) * size, :3] = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
        sheet[rr * size:(rr + 1) * size, cc * size:(cc + 1) * size, 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    return rgba_surface(sheet)


def art_beam(w=256, h=64):
    u = (np.arange(w, dtype=np.float32) + 0.5) / w * 2 - 1
    v = (np.arange(h, dtype=np.float32) + 0.5) / h * 2 - 1
    U, V = np.meshgrid(u, v)
    end = np.clip((1 - np.abs(U)) * 5, 0, 1)
    a = np.exp(-(V * 2.4) ** 2) * end + 0.6 * np.exp(-(V * 9) ** 2) * end
    return _white(a)


def art_select(size=192):
    x, y = _grid(size)
    qx, qy = np.abs(x) - 0.62, np.abs(y) - 0.62
    d = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2) + np.minimum(np.maximum(qx, qy), 0) - 0.22
    a = np.exp(-(d / 0.05) ** 2) + 0.35 * np.exp(-(np.maximum(d, 0) / 0.1) ** 2) * (d > 0)
    return _white(a)


def art_rays(size=512, count=14):
    """Snopy swiatla rozchodzace sie od srodka."""
    x, y = _grid(size)
    r = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)
    a = (0.5 + 0.5 * np.cos(th * count)) ** 6 * np.clip(1 - r, 0, 1) ** 1.5
    a += 0.5 * (0.5 + 0.5 * np.cos(th * count * 0.5 + 1)) ** 10 * np.clip(1 - r, 0, 1) ** 2
    return _white(a * np.clip(r * 6, 0, 1))


BG_DIR = os.path.join(getattr(sys, '_MEIPASS', HERE), "assets", "bg")
NEBULA_SIZE = (1600, 1000)
NEBULA_SECOND = [(255, 90, 180), (255, 140, 60), (140, 80, 255), (255, 60, 200), (255, 90, 60), (120, 140, 255)]


def _vnoise(gw, gh, W, H, rng):
    """Gladki szum wartosci: losowa siatka gw x gh powiekszona dwuliniowo do W x H (0..1)."""
    a = (rng.random((gw, gh)) * 255).astype(np.uint8)
    s = pygame.surfarray.make_surface(np.stack([a, a, a], axis=-1))
    s = pygame.transform.smoothscale(s, (W, H))
    return pygame.surfarray.array3d(s)[..., 0].astype(np.float32) / 255


def _fbm2(W, H, rng, base=3, octaves=7, gain=0.55):
    tot, amp, out = 0.0, 1.0, np.zeros((W, H), np.float32)
    for o in range(octaves):
        gw = base * 2 ** o + 1
        out += amp * _vnoise(gw, max(2, int(gw * H / W) + 1), W, H, rng)
        tot += amp
        amp *= gain
    return out / tot


def art_nebula(idx, theme):
    """Szczegolowa mglawica tla motywu: chmury w dwoch kolorach, ciemne pasma pylu, poswiata,
    tysiace gwiazd z blaskiem; uklad (x, y) jak w surfarray."""
    W, H = NEBULA_SIZE
    rng = np.random.default_rng(100 + idx)
    top, bot, acc = (np.array(c, np.float32) / 255 for c in theme)
    sec = np.array(NEBULA_SECOND[idx % len(NEBULA_SECOND)], np.float32) / 255
    yy = np.linspace(0, 1, H, dtype=np.float32)[None, :, None]
    xx = np.linspace(-1, 1, W, dtype=np.float32)[:, None, None]
    img = top * (1 - yy) + bot * yy
    dens = _fbm2(W, H, rng)
    warp = _fbm2(W, H, rng, base=2, octaves=5)
    dens = np.clip((dens * 0.65 + warp * 0.55 - 0.5) * 3.2, 0, 1) ** 1.35       # wiecej pustej, czarnej przestrzeni
    m = _fbm2(W, H, rng, base=2, octaves=4)
    mixf = np.clip((m - 0.38) / 0.24, 0, 1)
    mixf = (mixf * mixf * (3 - 2 * mixf))[..., None]
    col = acc * (1 - mixf) + sec * mixf
    ridge = 1 - np.abs(_fbm2(W, H, rng, base=3, octaves=6) * 2 - 1)
    dust = np.clip((ridge - 0.8) * 5, 0, 1)
    ds = pygame.surfarray.make_surface(np.stack([(dust * 255).astype(np.uint8)] * 3, axis=-1))
    ds = pygame.transform.smoothscale(pygame.transform.smoothscale(ds, (W // 6, H // 6)), (W, H))   # miekkie pasma
    dust = pygame.surfarray.array3d(ds)[..., 0].astype(np.float32) / 255
    fine = _fbm2(W, H, rng, base=20, octaves=3)
    cloud = dens * (0.6 + 0.8 * fine) * (1 - 0.85 * dust)
    img = img * (1 - 0.35 * dust[..., None])
    img = img + col * cloud[..., None] * 1.05
    hot = np.clip(cloud - 0.5, 0, 1) ** 1.5
    img = img + (col * 0.45 + 0.55) * hot[..., None] * 1.5                          # jasne, prawie biale rdzenie
    core = np.exp(-((xx * 1.5) ** 2 + ((yy - 0.42) * 2.2) ** 2) * 2.0)               # poswiata centrum
    img = img + acc * core * 0.3
    stars = np.zeros((W, H), np.float32)                                                   # gwiazdy
    n = 7000
    sx, sy = rng.integers(0, W, n), rng.integers(0, H, n)
    stars[sx, sy] = rng.random(n) ** 4 * 2.2 + 0.12
    big = rng.integers(0, n, 140)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):                                       # wieksze gwiazdy: krzyzyk
        stars[np.clip(sx[big] + dx, 0, W - 1), np.clip(sy[big] + dy, 0, H - 1)] += 0.7
    glow = pygame.surfarray.make_surface(np.stack([np.clip(stars * 255, 0, 255).astype(np.uint8)] * 3, axis=-1))
    for f, k in ((3, 2.5), (10, 5.0)):                                                      # blask najjasniejszych
        sm = pygame.transform.smoothscale(pygame.transform.smoothscale(glow, (W // f, H // f)), (W, H))
        stars += pygame.surfarray.array3d(sm)[..., 0].astype(np.float32) / 255 * k
    tint = 0.7 + 0.3 * np.stack([_vnoise(9, 6, W, H, rng), np.full((W, H), 0.85, np.float32),
                                 _vnoise(9, 6, W, H, rng)], axis=-1)
    img = img + stars[..., None] * tint
    vig = 1 - 0.5 * np.clip(xx ** 2 * 0.55 + (yy - 0.45) ** 2 * 1.3, 0, 1)
    img = np.clip(img * vig, 0, 1)
    return pygame.surfarray.make_surface((img * 255).astype(np.uint8))


def load_nebula(idx, theme):
    """Mglawica z dysku (generowana raz i zapisywana obok innych grafik)."""
    path = os.path.join(BG_DIR, f"nebula{idx}_v1.jpg")
    if os.path.exists(path):
        try:
            return pygame.image.load(path)
        except Exception:
            pass
    surf = art_nebula(idx, theme)
    try:
        os.makedirs(BG_DIR, exist_ok=True)
        pygame.image.save(surf, path)
    except Exception:
        pass
    return surf


def art_background(theme, w, h):
    top, bot, acc = (np.array(c, np.float32) / 255 for c in theme)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    xx = np.linspace(-1, 1, w, dtype=np.float32)[None, :, None]
    img = top * (1 - yy) + bot * yy
    asp = w / h
    rng = random.Random(7)
    blobs = [(0.0, 0.15, 0.55, 0.55)] + [(rng.uniform(-1, 1), rng.uniform(0.1, 1), rng.uniform(0.1, 0.3), 0.18)
                                         for _ in range(9)]
    for bx, by, br, bi in blobs:
        d2 = ((xx - bx) * asp) ** 2 + ((yy - by) * 2) ** 2
        img = img + acc * bi * np.exp(-d2 / (br * br * 4))
    vig = 1 - 0.55 * np.clip(xx ** 2 * 0.6 + (yy - 0.45) ** 2 * 1.4, 0, 1)
    img = np.clip(img * vig, 0, 1)
    a = np.ones((h, w, 1), np.float32)
    return rgba_surface((np.concatenate([img, a], axis=2) * 255).astype(np.uint8))


if __name__ == "__main__":
    pygame.init()

    def show(f):
        print(f"\rSzlifowanie kamieni: {f * 100:5.1f}%", end="", flush=True)

    load_gem_sheets(show)
    print("\nGotowe:", GEM_DIR)
