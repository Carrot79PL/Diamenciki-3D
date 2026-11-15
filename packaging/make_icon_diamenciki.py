"""Ikona aplikacji: zaokraglony kwadrat (styl macOS), zlota fazowana rama jak przy planszy,
ciemne wnetrze z poswiata i brylant z ekranu tytulowego."""
import sys
import math
import numpy as np
import pygame

root, out = sys.argv[1], sys.argv[2]
pygame.init()
S = 1024
M = 100                                          # margines siatki ikon macOS (824 px tresci)
W = S - 2 * M
R = int(W * 0.225)                               # promien naroznikow


def rrect_mask(w, h, r):
    m = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, w, h), border_radius=r)
    return m


icon = pygame.Surface((S, S), pygame.SRCALPHA)
# cien pod ikona
sh = pygame.Surface((S, S), pygame.SRCALPHA)
pygame.draw.rect(sh, (0, 0, 0, 110), (M, M + 18, W, W), border_radius=R)
sh = pygame.transform.gaussian_blur(sh, 18)
icon.blit(sh, (0, 0))
# zlota rama: gradient z gory na dol
body = pygame.Surface((W, W), pygame.SRCALPHA)
g = np.linspace(0, 1, W)[:, None, None]
top, mid, bot = np.array([255, 236, 170]), np.array([232, 186, 100]), np.array([128, 82, 34])
col = np.where(g < 0.5, top + (mid - top) * (g * 2), mid + (bot - mid) * ((g - 0.5) * 2))
arr = np.repeat(col, W, axis=1).astype(np.uint8)
pygame.surfarray.blit_array(body, arr.transpose(1, 0, 2))
body.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MAX)
fw = int(W * 0.06)
iw = W - 2 * fw
ir = R - fw
# wnetrze: granat z poswiata od srodka
yy, xx = np.mgrid[0:iw, 0:iw].astype(np.float32)
d = np.hypot(xx - iw / 2, yy - iw * 0.47) / (iw * 0.62)
glow = np.clip(1 - d, 0, 1) ** 1.6
c0 = np.array([14, 10, 34], np.float32)
c1 = np.array([92, 58, 170], np.float32)
inner_rgb = (c0 + (c1 - c0) * glow[..., None]).astype(np.uint8)
inner = pygame.Surface((iw, iw), pygame.SRCALPHA)
pygame.surfarray.blit_array(inner, inner_rgb.transpose(1, 0, 2))
inner.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MAX)
inner.blit(rrect_mask(iw, iw, ir), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
body.blit(inner, (fw, fw))
pygame.draw.rect(body, (255, 250, 225, 255), (0, 0, W, W), width=5, border_radius=R)
body.blit(rrect_mask(W, W, R), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
icon.blit(body, (M, M))
# brylant z klatki bohatera menu
import glob
hero = pygame.image.load(sorted(glob.glob(root + "/assets/gems/hero_v*_400.png"))[-1])
frame = hero.subsurface((0, 0, 400, 400)).copy()
gs = int(iw * 1.08)
gem = pygame.transform.smoothscale(frame, (gs, gs))
icon.blit(gem, ((S - gs) // 2, M + fw + (iw - gs) // 2 + int(iw * 0.02)))
# iskry
def star(surf, x, y, r):
    st = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for a in range(0, 180, 90):
        for t in range(r):
            al = int(255 * (1 - t / r) ** 2)
            for sgn in (-1, 1):
                px = r + int(math.cos(math.radians(a)) * t * sgn)
                py = r + int(math.sin(math.radians(a)) * t * sgn)
                pygame.draw.circle(st, (255, 255, 255, al), (px, py), max(1, int(3 * (1 - t / r)) + 1))
    surf.blit(st, (x - r, y - r))
star(icon, M + fw + int(iw * 0.74), M + fw + int(iw * 0.27), 70)
star(icon, M + fw + int(iw * 0.3), M + fw + int(iw * 0.68), 40)
pygame.image.save(icon, out)
