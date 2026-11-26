# -*- coding: utf-8 -*-
"""Intro studia (film MP4) odtwarzane jako pierwsze po starcie. Dekodowanie PyAV w watku,
dzwiek z pliku WAV przez pygame.mixer jako wzorzec czasu. Zwraca po koncu/pominieciu."""
import os
import sys
import threading
import time
import queue

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
INTRO_DIR = os.path.join(getattr(sys, '_MEIPASS', HERE), "assets", "intro")
VIDEO = os.path.join(INTRO_DIR, "TM_Studio_Intro_1080p_60fps.mp4")
AUDIO = os.path.join(INTRO_DIR, "TM_Studio_Intro_audio.wav")


def _decoder(path, size, q, stop):
    """Watek: dekoduje klatki, skaluje do size i wrzuca (pts, bytes RGB) do kolejki."""
    try:
        import av
        with av.open(path) as c:
            st = c.streams.video[0]
            st.thread_type = "AUTO"
            for fr in c.decode(st):
                if stop.is_set():
                    return
                pts = float(fr.pts * st.time_base) if fr.pts is not None else 0.0
                img = fr.to_ndarray(width=size[0], height=size[1], format="rgb24")
                while not stop.is_set():
                    try:
                        q.put((pts, img), timeout=0.05)
                        break
                    except queue.Full:
                        pass
    except Exception:
        import traceback; traceback.print_exc()
    finally:
        while not stop.is_set():
            try:
                q.put(None, timeout=0.05)
                break
            except queue.Full:
                pass


def play(renderer, window):
    """Odtwarza intro w oknie (renderer pygame._sdl2). True = obejrzane/pominiete, False = brak intra."""
    if not (os.path.isfile(VIDEO)):
        return False
    try:
        import av  # noqa: F401
        from pygame._sdl2.video import Texture
    except Exception:
        import traceback; traceback.print_exc()
        return False
    vp = renderer.get_viewport()
    ow, oh = max(2, vp.width), max(2, vp.height)
    w = min(ow, int(oh * 16 / 9)) & ~1
    h = int(w * 9 / 16) & ~1
    dst = ((ow - w) // 2, (oh - h) // 2, w, h)
    tex = Texture(renderer, (w, h), streaming=True)
    snd = None
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init(44100, -16, 2, 512)
        snd = pygame.mixer.Sound(AUDIO)
    except Exception:
        snd = None
    q, stop = queue.Queue(maxsize=12), threading.Event()
    th = threading.Thread(target=_decoder, args=(VIDEO, (w, h), q, stop), daemon=True)
    th.start()
    surf = pygame.Surface((w, h))
    renderer.draw_color = (0, 0, 0, 255)
    renderer.clear(); renderer.present()
    # czekamy na pierwsza klatke (czern), potem startujemy zegar i dzwiek razem
    first = None
    t_wait = time.perf_counter()
    while first is None and time.perf_counter() - t_wait < 5:
        try:
            first = q.get(timeout=0.02)
        except queue.Empty:
            pygame.event.pump()
    if first is None:
        stop.set()
        return False
    if snd:
        snd.play()
    t0 = time.perf_counter()
    cur, nxt, done, skipped = first, None, False, False
    shown = 0
    while not skipped and not done:
        for e in pygame.event.get():
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                skipped = True
            elif e.type == pygame.QUIT:
                stop.set(); pygame.quit(); sys.exit()
        now = time.perf_counter() - t0
        # bierzemy najnowsza klatke, ktorej czas juz nadszedl (reszte porzucamy)
        while True:
            if nxt is None:
                try:
                    nxt = q.get_nowait()
                except queue.Empty:
                    break
            if nxt is None:
                done = True
                break
            if nxt[0] <= now:
                cur, nxt = nxt, None
                shown = 0
            else:
                break
        if not shown:
            pygame.surfarray.blit_array(surf, cur[1].swapaxes(0, 1))
            tex.update(surf)
            shown = 1
        renderer.clear()
        tex.draw(dstrect=dst)
        renderer.present()          # vsync ogranicza tempo
    stop.set()
    if snd:
        snd.fadeout(60) if skipped else None
    renderer.draw_color = (0, 0, 0, 255)
    renderer.clear(); renderer.present()
    return True
