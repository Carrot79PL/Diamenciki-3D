# -*- coding: utf-8 -*-
"""
Dzwiek gry Diamenciki 3D: muzyka, efekty i lektor.

Muzyka powstaje w kodzie: syntezator (pady, bas, arpeggio, melodia
prowadzaca, perkusja) gra utwory zapisane jako akordy i style, z poglosem,
echem i "pompowaniem" pod stope. Utwory renderuje watek w tle, wiec gra
startuje od razu.

Lektor: zdania nagrane syntezatorem mowy systemu (macOS "say") do
assets/voice/<jezyk>, przy ladowaniu z poglosem - jak w automatach.

Autor gry: Tomasz Marchewka (c) 2026
"""
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import wave

import numpy as np
import pygame

from diamenciki_lang import LANGS, VOICE_TEXTS, VOICE_NAME, VOICE_DEEP

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE_DIR = os.path.join(getattr(sys, '_MEIPASS', HERE), "assets", "voice")

MUSIC_CH = (0, 1)           # dwa kanaly - plynne przenikanie utworow
VOICE_CH = 2

# zdania lektora w kazdym jezyku: grupa -> warianty; losujemy bez powtorzen z rzedu
VOICE_GROUPS = list(VOICE_TEXTS['pl'])
# kolejnosc nagrywania: najpierw zdania potrzebne od razu
VOICE_FIRST = ('title', 'new_game', 'go', 'c2', 'c3')


def voice_lines(lang):
    """klucz -> tekst dla jezyka"""
    return {f"{g}_{i}": t for g, texts in VOICE_TEXTS[lang].items() for i, t in enumerate(texts)}


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# ------------------------------------------------------------ syntezator ---
class Synth:
    def __init__(self, sr):
        self.sr = sr
        self.rng = np.random.default_rng(1)
        self.cache = {}

    def t(self, dur):
        return np.arange(max(1, int(self.sr * dur)), dtype=np.float32) / self.sr

    def noise(self, n):
        return self.rng.uniform(-1, 1, n).astype(np.float32)

    @staticmethod
    def smooth(w, k):
        if k <= 1:
            return w
        return np.convolve(w, np.ones(k, np.float32) / k, mode='same').astype(np.float32)

    def adsr(self, n, a, d, s, r, gate):
        """Obwiednia: atak, opadanie, podtrzymanie, wybrzmienie (gate = czas trzymania klawisza)."""
        t = np.arange(n, dtype=np.float32) / self.sr
        env = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
        rel = np.clip(1 - (t - gate) / max(r, 1e-4), 0, 1)
        return (env * np.where(t > gate, rel, 1)).astype(np.float32)

    def osc(self, f, t, harm=10, cutoff=4000.0, odd=False, phase=0.0):
        """Pasmowo ograniczona pila (lub prostokat), filtrowana przez tlumienie harmonicznych.
        cutoff moze byc tablica (filtr zmienny w czasie)."""
        out = np.zeros_like(t)
        kmax = int(min(harm, (self.sr / 2 - 800) / max(f, 1)))
        for k in range(1, kmax + 1):
            if odd and k % 2 == 0:
                continue
            w = np.exp(-((k * f) / cutoff) ** 2)
            out += np.sin(2 * np.pi * k * f * t + phase * k) * (w / k)
        return out

    # --- instrumenty -------------------------------------------------------
    def pad(self, notes, dur):
        key = ('pad', tuple(notes), dur)
        if key in self.cache:
            return self.cache[key]
        t = self.t(dur + 0.8)
        L = np.zeros_like(t)
        R = np.zeros_like(t)
        env = self.adsr(t.size, 0.35, 1.0, 0.8, 0.8, dur)
        for m in notes:
            f = mtof(m)
            for det, pan in ((-0.006, 0.2), (0.006, 0.8)):
                v = self.osc(f * (1 + det), t, harm=7, cutoff=1600, phase=pan * 3) * env
                L += v * (1 - pan)
                R += v * pan
        res = (L / len(notes), R / len(notes))
        self.cache[key] = res
        return res

    def bass(self, m, dur):
        key = ('bass', m, dur)
        if key in self.cache:
            return self.cache[key]
        f = mtof(m)
        t = self.t(dur + 0.08)
        cut = 250 + 1600 * np.exp(-t * 14)
        v = self.osc(f, t, harm=14, cutoff=cut) * 0.8 + np.sin(2 * np.pi * f * t) * 0.6
        v *= self.adsr(t.size, 0.005, 0.25, 0.7, 0.06, dur)
        self.cache[key] = v
        return v

    def pluck(self, m, dur=0.35):
        key = ('pluck', m, dur)
        if key in self.cache:
            return self.cache[key]
        f = mtof(m)
        t = self.t(dur)
        cut = 900 + 5000 * np.exp(-t * 16)
        v = self.osc(f, t, harm=12, cutoff=cut, odd=True) * np.exp(-t * 7) * np.clip(t / 0.003, 0, 1)
        self.cache[key] = v
        return v

    def lead(self, m, dur):
        f = mtof(m)
        t = self.t(dur + 0.15)
        vib = 1 + 0.005 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.15) / 0.2, 0, 1)
        ph = np.cumsum(2 * np.pi * f * vib / self.sr).astype(np.float32)
        v = np.zeros_like(t)
        for k in range(1, 9):
            v += np.sin(k * ph) * np.exp(-((k * f) / 3800) ** 2) / k
        v += 0.5 * np.sin(ph * 1.003)
        return v * self.adsr(t.size, 0.02, 0.3, 0.75, 0.12, dur)

    def bell(self, f, dur=1.2):
        t = self.t(dur)
        v = (np.sin(2 * np.pi * f * t) * np.exp(-t * 4)
             + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7)
             + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 12)
             + 0.1 * np.sin(2 * np.pi * f * 8.9 * t) * np.exp(-t * 20))
        return v * np.clip(t / 0.002, 0, 1)

    def kick(self):
        t = self.t(0.45)
        f = 45 + 110 * np.exp(-t * 28)
        ph = np.cumsum(2 * np.pi * f / self.sr)
        click = self.smooth(self.noise(t.size), 3) * np.exp(-t * 300) * 0.4
        return (np.tanh(np.sin(ph) * 1.6) * np.exp(-t * 7) + click).astype(np.float32)

    def snare(self):
        t = self.t(0.3)
        nz = self.noise(t.size)
        nz = nz - self.smooth(nz, 6)
        tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
        return (nz * np.exp(-t * 14) * 0.9 + tone * 0.6).astype(np.float32)

    def clap(self):
        t = self.t(0.3)
        nz = self.noise(t.size)
        nz = self.smooth(nz, 2) - self.smooth(nz, 12)
        env = np.zeros_like(t)
        for o in (0, 0.012, 0.024):
            env += np.where(t >= o, np.exp(-(t - o) * 60), 0)
        env += np.exp(-t * 12) * 0.4
        return (nz * env * 1.4).astype(np.float32)

    def hat(self, open_=False):
        t = self.t(0.3 if open_ else 0.06)
        nz = self.noise(t.size)
        nz = nz - self.smooth(nz, 3)
        return (nz * np.exp(-t * (12 if open_ else 70))).astype(np.float32)

    def crash(self):
        t = self.t(2.0)
        nz = self.noise(t.size)
        nz = nz - self.smooth(nz, 4)
        return (nz * np.exp(-t * 2.2) * 0.7).astype(np.float32)

    def reverb(self, L, R, length=1.8, decay=0.55, mix=0.3):
        """Poglos przez splot z zanikajacym szumem (FFT)."""
        n = int(self.sr * length)
        t = np.arange(n, dtype=np.float32) / self.sr
        outs = []
        for ch, seed in ((L, 11), (R, 12)):
            rng = np.random.default_rng(seed)
            ir = rng.uniform(-1, 1, n).astype(np.float32) * np.exp(-t / decay * 3)
            ir = self.smooth(ir, 3)
            ir[:int(self.sr * 0.012)] = 0                 # krotkie opoznienie wstepne
            ir /= np.sqrt(np.sum(ir * ir)) + 1e-9
            size = 1 << int(np.ceil(np.log2(ch.size + n)))
            wet = np.fft.irfft(np.fft.rfft(ch, size) * np.fft.rfft(ir, size), size)[:ch.size]
            outs.append(ch + wet.astype(np.float32) * mix)
        return outs[0], outs[1]


def mix(*parts):
    """Suma (sygnal, wzmocnienie) o roznych dlugosciach."""
    n = max(p[0].shape[0] for p in parts)
    out = np.zeros((n,) + parts[0][0].shape[1:], np.float32)
    for sig, g in parts:
        out[:sig.shape[0]] += sig * g
    return out


def place(buf, pos, sig, gain=1.0):
    if pos >= buf.size or pos < 0:
        return
    n = min(sig.size, buf.size - pos)
    buf[pos:pos + n] += sig[:n] * gain


# --------------------------------------------------------------- utwory ---
MAJOR = [0, 2, 4, 5, 7, 9, 11]
MINOR = [0, 2, 3, 5, 7, 8, 10]

# root (MIDI), skala, akordy A i B (stopnie skali), tempo, styl, ziarno melodii
SONGS = {
    'menu': dict(root=57, scale=MINOR, a=[0, 5, 2, 6], b=[3, 0, 6, 4], bpm=100, style='epic', seed=4),
    'game0': dict(root=60, scale=MAJOR, a=[0, 4, 5, 3], b=[5, 3, 0, 4], bpm=118, style='drive', seed=7),
    'game1': dict(root=62, scale=MINOR, a=[0, 5, 6, 4], b=[0, 3, 5, 6], bpm=124, style='drive', seed=11),
    'game2': dict(root=64, scale=MINOR, a=[0, 5, 2, 6], b=[5, 6, 0, 0], bpm=128, style='break', seed=23),
    'meadow': dict(root=65, scale=MAJOR, a=[0, 3, 4, 0], b=[5, 3, 1, 4], bpm=108, style='epic', seed=31),
    'frost': dict(root=62, scale=MINOR, a=[0, 6, 5, 4], b=[3, 4, 0, 0], bpm=116, style='break', seed=41),
}


def deg(root, scale, d):
    return root + scale[d % 7] + 12 * (d // 7)


def chord(root, scale, d):
    return [deg(root, scale, d + i) for i in (0, 2, 4)]


def render_song(spec, sr):
    sy = Synth(sr)
    rng = np.random.default_rng(spec['seed'])
    beat = 60.0 / spec['bpm']
    bar = beat * 4
    root, scale, style = spec['root'], spec['scale'], spec['style']
    prog = spec['a'] + spec['a'] + spec['b'] + spec['b']       # 16 taktow: A A B B
    total = int(sr * bar * len(prog))
    tail = int(sr * 2.5)
    size = total + tail
    padL, padR = np.zeros(size, np.float32), np.zeros(size, np.float32)
    arpL, arpR = np.zeros(size, np.float32), np.zeros(size, np.float32)
    bass = np.zeros(size, np.float32)
    leadb = np.zeros(size, np.float32)
    drums = np.zeros(size, np.float32)
    hatsL, hatsR = np.zeros(size, np.float32), np.zeros(size, np.float32)
    duck = np.ones(size, np.float32)
    S = lambda sec: int(sec * sr)

    kick, snare, clap = sy.kick(), sy.snare(), sy.clap()
    hat_c, hat_o, crash = sy.hat(), sy.hat(True), sy.crash()
    duck_env = 1 - 0.55 * np.exp(-np.arange(S(0.3), dtype=np.float32) / (sr * 0.09))

    def kick_at(sec, g=1.0):
        p = S(sec)
        place(drums, p, kick, 0.9 * g)
        n = min(duck_env.size, size - p)
        if n > 0:
            duck[p:p + n] = np.minimum(duck[p:p + n], duck_env[:n])

    # melodia: 4 takty wymyslone raz i powtorzone (chwytliwa fraza)
    rhythms = [[2, 1, 1, 2, 2], [3, 1, 2, 2], [1, 1, 1, 1, 2, 2], [2, 2, 1, 1, 2], [4, 2, 2], [2, 1, 1, 4]]
    phrase = []
    cur = 7 + int(rng.integers(0, 3)) * 2
    for i, d in enumerate(spec['b']):
        rh = rhythms[int(rng.integers(len(rhythms)))]
        notes = []
        for j, ln in enumerate(rh):
            if j == 0:
                tones = [d + 7, d + 9, d + 11]
                cur = min(tones, key=lambda x: abs(x - cur))
            else:
                cur += int(rng.choice([-2, -1, -1, 1, 1, 2, 0]))
                cur = max(5, min(14, cur))
            notes.append((cur, ln))
        if i == 3:
            notes[-1] = (d + 7, notes[-1][1])
        phrase.append(notes)

    for b, d in enumerate(prog):
        t0 = b * bar
        ch = chord(root, scale, d)
        section_b = b >= 8
        # pad
        pl, pr = sy.pad([m - 12 for m in ch] + [ch[0]], bar)
        place(padL, S(t0), pl)
        place(padR, S(t0), pr)
        # arpeggio
        arp = [ch[0], ch[1], ch[2], ch[0] + 12, ch[2], ch[1]]
        step = beat / (2 if style == 'epic' else 4)
        nsteps = int(round(bar / step))
        for i in range(nsteps):
            m = arp[i % len(arp)] + (12 if style != 'epic' else 0)
            s = sy.pluck(m)
            pan = 0.25 if i % 2 == 0 else 0.75
            g = 0.9 if i % 4 == 0 else 0.6
            place(arpL, S(t0 + i * step), s, g * (1 - pan))
            place(arpR, S(t0 + i * step), s, g * pan)
        # bas
        r = ch[0] - 24
        if style == 'epic':
            place(bass, S(t0), sy.bass(r, beat * 2.8))
            place(bass, S(t0 + beat * 3), sy.bass(r + 12 if b % 2 else r, beat * 0.9))
        else:
            for i in range(8):
                m = r + (12 if (style == 'drive' and i % 2) else 0)
                if style == 'break' and i in (1, 5):
                    continue
                place(bass, S(t0 + i * beat / 2), sy.bass(m, beat / 2 * 0.85), 0.9 if i % 2 == 0 else 0.7)
        # perkusja
        if b % 8 == 0:
            place(drums, S(t0), crash, 0.5)
        if style == 'epic':
            kick_at(t0)
            kick_at(t0 + beat * 2.5, 0.8)
            place(drums, S(t0 + beat * 2), snare, 0.55)
            for i in range(8):
                hb = hatsL if i % 2 else hatsR
                place(hb, S(t0 + i * beat / 2), hat_c, 0.25 if i % 2 else 0.15)
        else:
            if style == 'drive':
                for i in range(4):
                    kick_at(t0 + i * beat)
            else:
                for off in (0, 1.5, 2.5):
                    kick_at(t0 + off * beat)
            for i in (1, 3):
                place(drums, S(t0 + i * beat), snare, 0.45)
                place(drums, S(t0 + i * beat), clap, 0.35)
            for i in range(16):
                tt = t0 + i * beat / 4
                if i % 4 == 2:
                    place(hatsR, S(tt), hat_o, 0.22)
                elif i % 2 == 1:
                    place(hatsL, S(tt), hat_c, 0.16)
                else:
                    place(hatsR, S(tt), hat_c, 0.09)
        if b % 4 == 3:                                  # przejscie werblem
            for i in range(4):
                place(drums, S(t0 + beat * 3 + i * beat / 4), snare, 0.15 + 0.08 * i)
        # melodia w czesci B
        if section_b:
            tt = t0
            for dd, ln in phrase[b % 4]:
                dur = ln * beat / 2
                place(leadb, S(tt), sy.lead(deg(root, scale, dd), dur * 0.92), 0.8)
                tt += dur

    # echo melodii i arpeggio (pol taktu z kropka, ping-pong)
    dl = S(beat * 0.75)
    leadL, leadR = leadb.copy(), leadb.copy()
    for i, g in enumerate((0.38, 0.2, 0.1)):
        sh = dl * (i + 1)
        tgt = leadR if i % 2 == 0 else leadL
        tgt[sh:] += leadb[:-sh] * g
    for i, g in enumerate((0.3, 0.12)):
        sh = dl * (i + 1)
        arpL[sh:] += arpR[:-sh] * g
        arpR[sh:] += arpL[:-sh] * g

    L = padL * 0.22 * duck + arpL * 0.14 * duck + leadL * 0.2 + hatsL * 0.5
    R = padR * 0.22 * duck + arpR * 0.14 * duck + leadR * 0.2 + hatsR * 0.5
    L, R = sy.reverb(L, R, length=2.2, decay=0.8, mix=0.35)
    dry = bass * 0.32 + drums * 0.55
    L = L + dry
    R = R + dry
    # petla bez szwu: ogon przenosimy na poczatek
    L[:tail] += L[total:total + tail]
    R[:tail] += R[total:total + tail]
    L, R = L[:total], R[:total]
    out = np.tanh(np.stack([L, R], 1) * 1.3)
    out /= np.max(np.abs(out)) + 1e-6
    return (out * 0.85).astype(np.float32)


# ---------------------------------------------------------------- efekty ---
class Sfx:
    def __init__(self):
        self.ok = False
        self.volume = 0.8
        self.s = {}
        try:
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init(44100, -16, 2, 512)
            self.sr, _, self.ch = pygame.mixer.get_init()
            pygame.mixer.set_num_channels(32)
            pygame.mixer.set_reserved(3)
            self.ok = True
        except Exception:
            return
        self.sy = Synth(self.sr)
        self.build()

    def make(self, w, rev=0.0, rlen=1.2):
        w = np.asarray(w, np.float32)
        if w.ndim == 1:
            L, R = w, w.copy()
        else:
            L, R = w[:, 0].copy(), w[:, 1].copy()
        if rev > 0:
            pad = np.zeros(int(self.sr * rlen * 0.8), np.float32)
            L, R = np.concatenate([L, pad]), np.concatenate([R, pad])
            L, R = self.sy.reverb(L, R, length=rlen, decay=rlen * 0.5, mix=rev)
        st = np.stack([L, R], 1)
        st = np.clip(st, -1, 1)
        a = (st * 30000).astype(np.int16)
        if self.ch == 1:
            a = a[:, 0].copy()
        return pygame.sndarray.make_sound(np.ascontiguousarray(a))

    def build(self):
        sy, sr = self.sy, self.sr
        t = sy.t
        scale = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5, 1174.7, 1318.5, 1568.0, 1760.0]
        for i, f in enumerate(scale):
            w = mix((sy.bell(f, 0.9), 0.5), (sy.bell(f * 1.5, 0.9), 0.3), (sy.bell(f * 2, 0.6), 0.15))
            tt = t(0.9)
            nz = sy.noise(tt.size)
            w += (nz - sy.smooth(nz, 2)) * np.exp(-tt * 18) * 0.12          # iskierki
            self.s[f'match{i}'] = self.make(w * 0.5, rev=0.25)
        self.s['select'] = self.make(mix((sy.bell(2093, 0.12), 0.25), (sy.bell(3136, 0.12), 0.1)), rev=0.15, rlen=0.6)
        self.s['click'] = self.make(mix((sy.bell(1318, 0.2), 0.3), (sy.bell(1976, 0.15), 0.2)), rev=0.15, rlen=0.6)
        self.s['hover'] = self.make(sy.bell(2637, 0.05) * 0.06)
        self.s['land'] = self.make(mix((sy.bell(2400, 0.05), 0.04), (sy.kick()[:int(sr * 0.05)], 0.05)))
        self.s['tick'] = self.make(mix((sy.bell(2093, 0.08), 0.2), (sy.hat()[:int(sr * 0.05)], 0.2)))
        self.s['swap'] = self.make(self.whoosh(0.2, 2.0) * 0.35)
        self.s['bad'] = self.make(self.bad() * 0.3, rev=0.15, rlen=0.6)
        self.s['bomb'] = self.make(self.boom(1.4) * 0.8, rev=0.35, rlen=2.0)
        self.s['star'] = self.make(self.laser() * 0.45, rev=0.3, rlen=1.5)
        self.s['prism'] = self.make(self.shimmer() * 0.35, rev=0.4, rlen=2.0)
        self.s['make'] = self.make(self.arp([1047, 1319, 1568, 2093, 2637], 0.04) * 0.3, rev=0.35)
        self.s['level'] = self.make(self.fanfare([(0, [60, 64, 67]), (0.18, [65, 69, 72]), (0.36, [67, 71, 74]),
                                                  (0.6, [72, 76, 79, 84])], 1.8) * 0.5, rev=0.35, rlen=2.0)
        self.s['over'] = self.make(self.fanfare([(0, [67, 71, 74]), (0.35, [65, 68, 72]), (0.7, [63, 67, 70]),
                                                 (1.05, [60, 63, 67, 72])], 2.4) * 0.45, rev=0.4, rlen=2.0)
        self.s['whoosh'] = self.make(self.whoosh(1.0, 0.7) * 0.5, rev=0.3, rlen=1.5)
        self.s['riser'] = self.make(self.riser(1.2) * 0.35, rev=0.3)
        self.s['impact'] = self.make(mix((self.boom(0.7), 0.4), (sy.bell(1047, 0.7), 0.15)), rev=0.3)
        self.s['shatter'] = self.make(self.shatter() * 0.35, rev=0.3)
        self.s['title'] = self.make(mix((self.boom(1.6), 0.6), (self.fanfare([(0.0, [57, 64, 69, 72, 76])], 2.5), 0.4)),
                                    rev=0.45, rlen=2.5)
        self.s['thunder'] = self.make(self.thunder() * 0.8, rev=0.45, rlen=2.5)
        self.s['mega'] = self.make(mix((self.boom(2.4), 1.0), (self.shatter(), 0.5), (self.thunder()[:int(sr * 0.4)], 0.4)),
                                   rev=0.5, rlen=2.8)
        self.s['crack'] = self.make(self.crack() * 0.5, rev=0.25)
        self.s['powerup'] = self.make(mix((self.arp([1319, 1568, 1976, 2637, 3136, 3951], 0.035), 0.35),
                                          (self.shimmer(), 0.2)), rev=0.35)
        self.s['charge'] = self.make(self.charge() * 0.35, rev=0.3)
        self.s['firework'] = self.make(self.firework() * 0.5, rev=0.5, rlen=2.0)
        self.s['firework2'] = self.make(self.firework(seed=3, crackle=1.6) * 0.5, rev=0.5, rlen=2.0)
        self.s['arrive'] = self.make(mix((sy.bell(1568, 0.25), 0.08), (sy.bell(2349, 0.2), 0.05)))
        self.s['coin'] = self.make(mix((sy.bell(2637, 0.22), 0.09), (sy.bell(3951, 0.18), 0.06),
                                       (sy.bell(5274, 0.12), 0.03)), rev=0.15)
        self.s['zap'] = self.make(self.laser()[:int(sr * 0.25)] * 0.3, rev=0.2, rlen=0.8)
        self.s['boss_hit'] = self.make(mix((self.boom(0.5), 0.5), (self.crack(), 0.3)), rev=0.3)
        self.s['roar'] = self.make(self.roar() * 0.7, rev=0.45, rlen=2.2)
        self.s['hyper'] = self.make(mix((self.riser(1.0), 0.4), (self.shimmer(), 0.35)), rev=0.4, rlen=2.0)

    # --- skladniki -----------------------------------------------------------
    def whoosh(self, dur, speed):
        sy = self.sy
        tt = sy.t(dur)
        nz = sy.noise(tt.size)
        band = sy.smooth(nz, 4) - sy.smooth(nz, 30)
        env = np.sin(np.pi * np.clip(tt / dur, 0, 1)) ** 2
        pan = 0.5 + 0.45 * np.sin(np.pi * tt / dur * speed)
        w = band * env * 3
        return np.stack([w * (1 - pan) * 2, w * pan * 2], 1)

    def riser(self, dur):
        sy = self.sy
        tt = sy.t(dur)
        nz = sy.noise(tt.size)
        band = nz - sy.smooth(nz, 8)
        f = 200 * (2 ** (tt / dur * 3))
        tone = np.sin(np.cumsum(2 * np.pi * f / self.sr)) * 0.3
        return (band * 0.6 + tone) * (tt / dur) ** 2

    def boom(self, dur):
        sy = self.sy
        tt = sy.t(dur)
        nz = sy.noise(tt.size)
        low = sy.smooth(nz, 30) * 5
        f = 30 + 70 * np.exp(-tt * 5)
        sub = np.sin(np.cumsum(2 * np.pi * f / self.sr)) * np.exp(-tt * 3)
        crack = np.zeros_like(tt)
        idx = np.random.default_rng(5).integers(0, tt.size, 160)
        crack[idx] = np.random.default_rng(6).uniform(-1, 1, 160)
        crack = sy.smooth(crack, 3) * 6 * np.exp(-tt * 2.5)
        hit = (nz - sy.smooth(nz, 5)) * np.exp(-tt * 25)
        return np.tanh((low * np.exp(-tt * 4) + sub * 1.2 + crack * 0.4 + hit * 0.7) * 1.2)

    def laser(self):
        sy = self.sy
        tt = sy.t(0.7)
        f = 3000 * np.exp(-tt * 7) + 120
        a = np.tanh(3 * np.sin(np.cumsum(2 * np.pi * f / self.sr)))
        b = np.sin(np.cumsum(2 * np.pi * f * 1.5 / self.sr))
        nz = sy.noise(tt.size)
        return (a * 0.5 + b * 0.3) * np.exp(-tt * 4) + (nz - sy.smooth(nz, 6)) * np.exp(-tt * 8) * 0.4

    def shimmer(self):
        sy = self.sy
        out = np.zeros(int(self.sr * 1.6), np.float32)
        notes = [72, 76, 79, 83, 84, 88, 91, 95, 96, 100]
        for i, m in enumerate(notes):
            b = sy.bell(mtof(m), 0.9) * (0.6 + 0.04 * i)
            place(out, int(i * 0.045 * self.sr), b)
        tt = sy.t(1.6)
        out += np.sin(2 * np.pi * 70 * tt) * np.exp(-tt * 3) * 0.5
        return out / 2.5

    def arp(self, freqs, step):
        out = np.zeros(int(self.sr * (step * len(freqs) + 0.6)), np.float32)
        for i, f in enumerate(freqs):
            place(out, int(i * step * self.sr), self.sy.bell(f, 0.6))
        return out

    def fanfare(self, hits, dur):
        """Akordy 'blachy' (pily z filtrem)."""
        sy = self.sy
        out = np.zeros(int(self.sr * dur), np.float32)
        for k, (at, notes) in enumerate(hits):
            last = k == len(hits) - 1
            ln = (dur - at - 0.1) if last else 0.17
            for m in notes:
                f = mtof(m)
                tt = sy.t(ln + 0.3)
                cut = 900 + 2500 * np.clip(tt / 0.05, 0, 1) * np.exp(-tt * 2)
                v = sy.osc(f, tt, harm=10, cutoff=cut) * sy.adsr(tt.size, 0.02, 0.4, 0.7, 0.3, ln)
                place(out, int(at * self.sr), v / len(notes))
        return out

    def bad(self):
        sy = self.sy
        out = []
        for f, d in ((220, 0.08), (165, 0.14)):
            tt = sy.t(d)
            out.append(sy.osc(f, tt, harm=6, cutoff=900, odd=True) * (1 - tt / d))
        return np.concatenate(out)

    def shatter(self):
        sy = self.sy
        out = np.zeros(int(self.sr * 0.8), np.float32)
        rng = np.random.default_rng(9)
        for _ in range(14):
            f = rng.uniform(2500, 6000)
            place(out, int(rng.uniform(0, 0.15) * self.sr), sy.bell(f, 0.3) * rng.uniform(0.1, 0.3))
        tt = sy.t(0.8)
        nz = sy.noise(tt.size)
        return out + (nz - sy.smooth(nz, 3)) * np.exp(-tt * 12) * 0.4

    def thunder(self):
        """Trzask pioruna i dlugi grzmot."""
        sy = self.sy
        tt = sy.t(2.6)
        nz = sy.noise(tt.size)
        crack = (nz - sy.smooth(nz, 3)) * np.exp(-tt * 30) * 1.5
        rumble = sy.smooth(sy.noise(tt.size), 60) * 9
        mod = 0.6 + 0.4 * np.sin(2 * np.pi * 3.1 * tt) * np.sin(2 * np.pi * 0.7 * tt + 1)
        rumble *= np.exp(-tt * 1.2) * mod * np.clip(tt / 0.08, 0, 1)
        sub = np.sin(2 * np.pi * (40 + 30 * np.exp(-tt * 3)) * tt) * np.exp(-tt * 2) * 0.6
        return np.tanh((crack + rumble + sub) * 1.3)

    def firework(self, seed=1, crackle=1.0):
        """Wybuch fajerwerku: gluche bum i trzaskajace iskry."""
        sy = self.sy
        tt = sy.t(1.8)
        nz = sy.noise(tt.size)
        bang = sy.smooth(nz, 12) * 4 * np.exp(-tt * 9) + np.sin(2 * np.pi * (60 + 80 * np.exp(-tt * 20)) * tt) * np.exp(-tt * 7)
        out = np.zeros_like(tt)
        rng = np.random.default_rng(seed)
        for _ in range(int(60 * crackle)):
            p = int(rng.uniform(0.15, 1.5) * self.sr)
            n = int(self.sr * 0.006)
            if p + n < out.size:
                out[p:p + n] += rng.uniform(-1, 1, n) * np.exp(-np.arange(n) / n * 4) * rng.uniform(0.2, 0.7)
        return np.tanh(bang * 0.8 + out * 0.9)

    def crack(self):
        """Pekajace szklo."""
        sy = self.sy
        out = np.zeros(int(self.sr * 0.7), np.float32)
        rng = np.random.default_rng(13)
        for _ in range(22):
            place(out, int(rng.uniform(0, 0.08) * self.sr), sy.bell(rng.uniform(3000, 8000), 0.25) * rng.uniform(0.1, 0.4))
        tt = sy.t(0.7)
        nz = sy.noise(tt.size)
        return out + (nz - sy.smooth(nz, 2)) * np.exp(-tt * 40) * 0.8

    def roar(self):
        """Ryk bossa: niski, chropawy warkot opadajacy w dol."""
        sy = self.sy
        tt = sy.t(1.4)
        f = 95 * np.exp(-tt * 0.6) + 35
        ph = np.cumsum(2 * np.pi * f / self.sr)
        saw = (ph / np.pi % 2) - 1
        nz = sy.noise(tt.size)
        grit = sy.smooth(nz, 3) * (0.6 + 0.4 * np.sin(2 * np.pi * 23 * tt))
        env = np.clip(tt / 0.12, 0, 1) * np.exp(-tt * 1.6)
        return np.tanh((saw * 0.8 + grit * 1.2 + np.sin(ph * 0.5) * 0.6) * 2.0) * env

    def charge(self):
        """Ladowanie mocy przed super kombo."""
        sy = self.sy
        tt = sy.t(0.6)
        f = 180 * (2 ** (tt / 0.6 * 2.5))
        ph = np.cumsum(2 * np.pi * f / self.sr)
        trem = 0.6 + 0.4 * np.sin(2 * np.pi * 18 * tt)
        return np.tanh(np.sin(ph) * 2 + 0.5 * np.sin(ph * 2.01)) * trem * np.clip(tt / 0.5, 0, 1)

    def play(self, name, vol=1.0):
        if self.ok and self.volume > 0 and name in self.s:
            snd = self.s[name]
            snd.set_volume(min(1.0, vol * self.volume))
            snd.play()


# ---------------------------------------------------------------- muzyka ---
class Music:
    ORDER = ('game0', 'meadow', 'frost', 'game1', 'game2')     # w tle, w kolejnosci potrzeb

    def __init__(self, sfx):
        self.sfx = sfx
        self.volume = 0.6
        self.tracks = {}
        self.want = self.cur = None
        self.slot = 0
        self.duck = 1.0
        if sfx.ok:
            self._make('menu')                 # muzyka menu gotowa od razu (ok. 0,3 s)

    def _make(self, name):
        try:
            data = render_song(SONGS[name], self.sfx.sr)
            a = (data * 30000).astype(np.int16)
            if self.sfx.ch == 1:
                a = a[:, 0].copy()
            self.tracks[name] = pygame.sndarray.make_sound(np.ascontiguousarray(a))
        except Exception as e:                 # muzyka nie moze zatrzymac gry
            print("Muzyka:", e)

    def render_rest(self, progress=lambda f: None):
        """Pozostale utwory - przy ekranie ladowania, gdy muzyka menu juz gra."""
        if not self.sfx.ok:
            return
        for i, name in enumerate(self.ORDER):
            progress(i / len(self.ORDER))
            self._make(name)
        progress(1.0)

    def play(self, name):
        self.want = name

    def beat(self):
        """Pozycja w utworze w uderzeniach (do pulsowania grafiki w rytm); None - cisza."""
        if self.cur is None or not getattr(self, 'bpm', 0):
            return None
        return (time.perf_counter() - self.start_t) * self.bpm / 60.0

    def restart(self):
        self.cur = None

    def update(self, dt, voice_busy):
        if not self.sfx.ok:
            return
        target = 0.45 if voice_busy else 1.0
        self.duck += (target - self.duck) * min(1.0, dt * 6)
        vol = self.volume * self.duck
        for i in MUSIC_CH:
            pygame.mixer.Channel(i).set_volume(vol)
        if self.volume <= 0:
            if self.cur is not None:
                for i in MUSIC_CH:
                    pygame.mixer.Channel(i).fadeout(400)
                self.cur = None
            return
        if self.want != self.cur and self.want in self.tracks:
            first = self.cur is None
            old = pygame.mixer.Channel(MUSIC_CH[self.slot])
            old.fadeout(900)
            self.slot = 1 - self.slot
            ch = pygame.mixer.Channel(MUSIC_CH[self.slot])
            ch.play(self.tracks[self.want], loops=-1, fade_ms=150 if first else 900)
            ch.set_volume(vol)
            self.cur = self.want
            self.start_t = time.perf_counter()
            self.bpm = SONGS[self.want]['bpm']


# ---------------------------------------------------------------- lektor ---
def _say_available():
    return sys.platform == 'darwin' and shutil.which('say') is not None


def _voice_path(lang, key):
    return os.path.join(VOICE_DIR, lang, f"{key}.wav")


def voice_order(lang):
    lines = voice_lines(lang)
    first = [k for k in lines if k.rsplit('_', 1)[0] in VOICE_FIRST]
    return first + [k for k in lines if k not in first]


def generate_voice(lang, force=False, on_line=None):
    """Nagrywa brakujace zdania lektora w jezyku (macOS); on_line(klucz) po kazdym gotowym."""
    if not _say_available():
        return
    lines = voice_lines(lang)
    os.makedirs(os.path.join(VOICE_DIR, lang), exist_ok=True)
    clean_voice(lang)
    for key in voice_order(lang):
        path = _voice_path(lang, key)
        if os.path.exists(path) and not force:
            if on_line:
                on_line(key)
            continue
        _say_line(lang, key, lines[key], path)
        if on_line and os.path.exists(path):
            on_line(key)


def _say_line(lang, key, text, path):
    try:
        subprocess.run(['say', '-v', VOICE_NAME[lang], '-o', path, '--data-format=LEI16@22050', text],
                       check=True, capture_output=True, timeout=20)
    except Exception:
        try:
            subprocess.run(['say', '-o', path, '--data-format=LEI16@22050', text],
                           check=True, capture_output=True, timeout=20)
        except Exception:
            pass


_worker_synth = None


def process_line(lang, key, out_sr, out_ch):
    """Glos lektora gotowy do odtworzenia (int16): w razie potrzeby nagrywa zdanie, potem
    (meski - obniza), pogrubia i dodaje poglos sali. Dziala w osobnym procesie."""
    global _worker_synth
    path = _voice_path(lang, key)
    if not os.path.exists(path) and _say_available():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _say_line(lang, key, voice_lines(lang)[key], path)
    if not os.path.exists(path):
        return None
    if _worker_synth is None or _worker_synth.sr != out_sr:
        _worker_synth = Synth(out_sr)
    with wave.open(path) as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        raw = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    if ch > 1:
        raw = raw.reshape(-1, ch).mean(1)
    pitch = 0.84 if VOICE_DEEP[lang] else 1.0
    step = sr / out_sr * pitch
    idx = np.arange(0, raw.size - 1, step)
    v = np.interp(idx, np.arange(raw.size), raw).astype(np.float32)
    d = int(out_sr * 0.011)
    thick = v.copy()
    thick[d:] += v[:-d] * 0.35
    thick = np.tanh(thick * 2.2) * 0.8
    tail = np.concatenate([thick, np.zeros(int(out_sr * 0.9), np.float32)])
    L, R = _worker_synth.reverb(tail, tail.copy(), length=1.2, decay=0.6, mix=0.3)
    st = np.stack([L, R], 1)
    st /= np.max(np.abs(st)) + 1e-6
    a = (st * 0.95 * 30000).astype(np.int16)
    if out_ch == 1:
        a = a[:, 0].copy()
    return np.ascontiguousarray(a)


def voice_worker(conn):
    """Proces obrobki lektora: dostaje (jezyk, klucz, sr, kanaly), odsyla (jezyk, klucz, probki)."""
    while True:
        try:
            job = conn.recv()
        except (EOFError, OSError):
            return
        if job is None:
            return
        lang, key, sr, ch = job
        try:
            a = process_line(lang, key, sr, ch)
        except Exception as e:
            print("Lektor:", lang, key, e)
            a = None
        try:
            conn.send((lang, key, a))
        except (EOFError, OSError):
            return


def clean_voice(lang):
    """Usuwa nagrania z dawnych wersji (bez podzialu na jezyki i nieuzywane zdania)."""
    lines = voice_lines(lang)
    folder = os.path.join(VOICE_DIR, lang)
    for d, keep in ((VOICE_DIR, ()), (folder, lines)):
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if name.endswith('.wav') and name[:-4] not in keep:
                try:
                    os.remove(os.path.join(d, name))
                except OSError:
                    pass


class Voice:
    """Lektor. Nagrania obrabia osobny proces (rownolegle z gra, bez zacinania animacji);
    zadania wysyla i gotowe dzwieki odbiera update() - bez watkow, ktore przy pracujacej grze
    dostawalyby za malo czasu. Gdy procesu nie da sie uruchomic - watek."""

    def __init__(self, sfx, lang='pl'):
        self.sfx = sfx
        self.on = True
        self.volume = 1.0
        self.banks = {}                            # jezyk -> {klucz: dzwiek}
        self.jobs = []                             # (jezyk, klucz) czekajace na obrobke
        self.in_flight = 0
        self.queue = []
        self.last = {}
        self.lang = None
        self.conn = self.proc = None
        if sfx.ok:
            try:
                import multiprocessing as mp
                ctx = mp.get_context('spawn')
                self.conn, child = ctx.Pipe()
                self.proc = ctx.Process(target=voice_worker, args=(child,), daemon=True)
                self.proc.start()
            except Exception as e:
                print("Lektor: bez osobnego procesu -", e)
                self.conn = self.proc = None
        self.set_lang(lang)

    def set_lang(self, lang):
        """Zmiana jezyka lektora; nagrania laduja sie w tle (przy pierwszym razie - nagrywaja)."""
        if lang == self.lang:
            return
        self.lang = lang
        self.queue = []
        self.last = {}
        if lang in self.banks or not self.sfx.ok:
            self.banks.setdefault(lang, {})
            return
        self.banks[lang] = {}
        try:
            clean_voice(lang)
        except Exception:
            pass
        keys = voice_order(lang)
        if self.conn is not None:
            self.jobs += [(lang, k) for k in keys]
            self.collect()
            return
        threading.Thread(target=self._load, args=(lang, keys), daemon=True).start()

    @property
    def s(self):
        return self.banks.get(self.lang, {})

    def ready(self):
        return len(self.s) >= len(voice_lines(self.lang))

    def _load(self, lang, keys):
        bank = self.banks[lang]
        for key in keys:
            try:
                a = process_line(lang, key, self.sfx.sr, self.sfx.ch)
                if a is not None:
                    bank[key] = pygame.sndarray.make_sound(a)
            except Exception as e:
                print("Lektor:", lang, key, e)
            time.sleep(0.002)                     # oddajemy czas grze

    def collect(self):
        """Odbiera gotowe nagrania i wysyla kolejne zadania (najpierw biezacy jezyk)."""
        if self.conn is None:
            return
        try:
            t0 = time.perf_counter()
            while self.in_flight and self.conn.poll() and time.perf_counter() - t0 < 0.004:
                lang, key, a = self.conn.recv()
                self.in_flight -= 1
                if a is not None:
                    self.banks[lang][key] = pygame.sndarray.make_sound(a)
            while self.jobs and self.in_flight < 4:
                cur = [j for j in self.jobs if j[0] == self.lang]
                job = (cur or self.jobs)[0]
                self.jobs.remove(job)
                self.conn.send(job + (self.sfx.sr, self.sfx.ch))
                self.in_flight += 1
        except (EOFError, OSError) as e:                  # proces padl - reszta w watku
            print("Lektor:", e)
            self.conn = None
            left = [k for lg, k in self.jobs if lg == self.lang]
            self.jobs = []
            threading.Thread(target=self._load, args=(self.lang, left), daemon=True).start()

    def pick(self, group):
        """Losuje wariant zdania z grupy (bez powtorzenia poprzedniego); zwraca (klucz, tekst)."""
        texts = VOICE_TEXTS[self.lang][group]
        keys = [f"{group}_{i}" for i in range(len(texts))]
        bank = self.s
        ready = [k for k in keys if k in bank] or keys
        last = self.last.get(group)
        if len(ready) > 1 and last in ready:
            ready.remove(last)
        key = random.choice(ready)
        self.last[group] = key
        return key, texts[int(key.rsplit('_', 1)[1])]

    def say(self, group, delay=0.0, important=True):
        """Mowi losowy wariant z grupy. Mniej wazne zdania nie przerywaja lektora."""
        if not self.on or not self.sfx.ok:
            return
        key = self.pick(group)[0]
        if delay > 0 or key not in self.s:
            self.queue.append([delay, key, important, 3.0])
        else:
            self.play(key, important)

    def play(self, key, important=True):
        if not self.on or not self.sfx.ok:
            return
        snd = self.s.get(key)
        if snd is None:
            return
        ch = pygame.mixer.Channel(VOICE_CH)
        if not important and ch.get_busy():
            return
        snd.set_volume(self.volume)
        ch.play(snd)

    def clear(self):
        self.queue = []

    def busy(self):
        return self.sfx.ok and pygame.mixer.Channel(VOICE_CH).get_busy()

    def update(self, dt):
        self.collect()
        for q in self.queue:
            q[0] -= dt
        bank = self.s
        # zdanie, ktorego nagranie jeszcze sie laduje, czeka (najdluzej kilka sekund)
        ready = [q for q in self.queue if q[0] <= 0 and (q[1] in bank or q[0] < -q[3])]
        self.queue = [q for q in self.queue if q not in ready]
        for _, key, important, _w in ready:
            self.play(key, important)


if __name__ == "__main__":
    for lg in LANGS:
        generate_voice(lg, force='--force' in sys.argv)
    print("Lektor gotowy:", VOICE_DIR)
