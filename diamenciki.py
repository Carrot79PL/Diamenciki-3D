#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DIAMENCIKI 3D - gra logiczna "trzy w rzedzie" w pelnym 3D
(pygame-ce, rysowanie na GPU, pelny ekran w natywnej rozdzielczosci, takze 4K).

Zamieniaj sasiednie kamienie, aby ulozyc 3 lub wiecej takich samych w linii.
Kazdy etap ma cel punktowy - po jego osiagnieciu przechodzisz dalej.
  4 w linii       -> kamien-bomba (wybuch 3x3)
  ksztalt L / T   -> kamien-gwiazda (wybuch na krzyz: caly wiersz i kolumna)
  5 w linii       -> pryzmat (zamien z dowolnym kamieniem - znikaja wszystkie
                     kamienie w tym kolorze)
  duze L / T (6+) -> kamien burzy (pioruny z nieba w losowe kamienie);
                     dostajesz go tez w nagrode za kaskade x4
  zamiana dwoch specjalnych kamieni -> super kombo (megawybuch, potrojny
                     krzyz, zamiana koloru w bomby/gwiazdy, czyszczenie planszy)
  kamienie z bonusem: x2 (podwojne punkty 15 s), +5 s (gra na czas), +250

Tryby: Klasyczny (koniec, gdy brak ruchow), Na czas,
  Motyle - motyle na kamieniach po kazdym ruchu przesuwaja sie rzad w gore;
           uwolnij je zbijajac ich kamienie, zanim uciekna gora (3 zycia),
  Lodowa kraina - lod rosnie od dolu kolumn i zamraza kamienie (nie da sie
           ich ruszyc); zbijanie w kolumnie topi lod; pelna kolumna = koniec.
Opcje: poziom trudnosci, glosnosc muzyki i efektow, lektor, pelny ekran,
ilosc efektow, wstrzasy, ruch kamery, sila przechylu planszy za myszka.

Cala scena jest trojwymiarowa: kamera z perspektywa, plansza-plyta
z oswietleniem od wybuchow, kamienie spadajace z nieba, odlamki i dym
w przestrzeni, panele interfejsu jako obracajace sie karty 3D,
napisy z przestrzennych liter, przeloty kamery miedzy etapami.

Sterowanie:
  Mysz            klik + klik sasiada albo przeciagniecie kamienia
  H               podpowiedz
  Esc / P         pauza (w menu: wstecz / wyjscie)
  M               muzyka wl./wyl.
  F / F11         pelny ekran / okno

Autor gry: Tomasz Marchewka (c) 2026

Wymaga: pygame-ce i numpy  (pip install pygame-ce numpy)
"""
import datetime
import json
import math
import time
import os
import random
import sys

# Tekstury HD skalujemy z wygladzaniem (ustawiane przy tworzeniu tekstur).
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")

try:
    import numpy as np
    import pygame
    from pygame._sdl2.video import Window, Renderer, Texture
    import diamenciki_gems as dg
    import diamenciki_3d as d3
    from diamenciki_audio import Sfx, Music, Voice
    import diamenciki_lang as lg
    from diamenciki_lang import tr, LANGS
except ImportError:
    print("Ta gra wymaga bibliotek pygame-ce i numpy:  pip install pygame-ce numpy")
    sys.exit(1)

# ---------------------------------------------------------------- stale ----
AUTHOR = "Tomasz Marchewka"
STUDIO = "Orange Carrot Studio"
VERSION = "1.3"
VERSION_DATE = (2026, 11, 23)
N = 8                       # plansza N x N (mutacja: 10 x 10)
HN, HC = N / 2, N / 2 - 0.5  # pol planszy i srodek pierwszego pola od srodka planszy
KINDS, PRISM = dg.KINDS, dg.PRISM
FRAMES, RES, SHEET_COLS = dg.FRAMES, dg.RES, dg.SHEET_COLS
GEM_SIZE = 1.12             # rozmiar klatki kamienia w jednostkach swiata (pole = 1)
GEM_Z = 0.5                 # wysokosc srodka kamienia nad plansza
TMAX = 60.0                 # tryb na czas: pelny pasek (sekundy) na pierwszym etapie
TIME_LEVEL = 0.95           # kazdy kolejny etap: o 5% mniej czasu
TIME_MIN = 15.0             # ponizej tylu sekund etap juz nie skraca
CAM_PITCH, CAM_DIST = 0.0, 15.0     # poza spoczynkowa: plansza plasko, prosto do gracza
RIM, SLAB = 0.32, 0.55      # szerokosc ramki i grubosc plyty planszy
BOARD_R = 0.5               # promien zaokraglenia naroznikow planszy
TOP = 8                     # tablica rekordow: najlepsza osemka (osobno dla trybu i trudnosci)
LIVES = 3
MODES = ['classic', 'timed', 'butterfly', 'ice']
MODE_NAMES = {'puzzle': "ZAGADKI", 'tower': "WIEŻA", 'mine': "KOPALNIA", 'blitz': "BLITZ 60",
              'nomiss': "BEZ POMYŁKI", 'mutate': "MUTACJA", 'weekly': "WYZWANIE TYGODNIA", 'classic': "GRA KLASYCZNA", 'timed': "GRA NA CZAS", 'butterfly': "MOTYLE", 'ice': "LODOWA KRAINA",
              'adventure': "PRZYGODA", 'daily': "WYZWANIE DNIA", 'versus': "POJEDYNEK Z KOMPUTEREM"}
MOVE_MODES = ('classic', 'adventure', 'daily', 'versus', 'puzzle', 'mine', 'mutate')     # tryby z limitem ruchow
NEW_MODES = ['tower', 'mine', 'blitz', 'nomiss']                 # nowe tryby z tablicami rekordow
EXTRA_MODES = ['mutate']                                         # trzecia strona tablic rekordow
SCORE_MODES = MODES + NEW_MODES + EXTRA_MODES
REC_PAGES = [MODES, NEW_MODES, EXTRA_MODES]
MUT_MOVES = 40              # mutacja: ruchy na cala gre
MUT_EVERY = 4               # co ile ruchow plansza zmienia ksztalt
MUT_ANIM = 0.7              # s plynnej zmiany ksztaltu
TIME_MODES = ('timed', 'blitz')                                  # tryby z czasem
NO_REFILL = ('puzzle', 'tower')                                  # zbite kamienie nie sa uzupelniane
BLITZ_TIME = 60.0
TOWER_ROWS_PER_LEVEL = 10
# kopalnia: skala na dole planszy (1 ziemia, 2 kamien, 3 granit, 4 dno - obsydian z zarzacymi sie zylami);
# po przebiciu sie przez gorne warstwy plansza przesuwa sie w gore, a od dolu dochodzi glebsza skala
# warstwy od powierzchni w glab: (id, nazwa, uderzen do rozbicia, kolor okruchow, od glebokosci w rzedach)
STRATA = [('sand', "Piasek", 1, (225, 195, 130), 0), ('soil', "Ziemia", 1, (110, 72, 42), 5),
          ('clay', "Glina", 2, (190, 100, 64), 11), ('stone', "Skała", 2, (150, 148, 145), 17),
          ('granite', "Granit", 3, (200, 165, 160), 24), ('basalt', "Bazalt", 3, (80, 86, 104), 32),
          ('magma', "Skała magmowa", 4, (255, 120, 40), 41)]
BEDROCK = len(STRATA) + 1                        # dno poziomu (osobny materiał)
ROCK_COLS = {i + 1: st[3] for i, st in enumerate(STRATA)}
ROCK_COLS[BEDROCK] = (150, 110, 255)
MINE_ROWS_M = 5            # metrow na rzad
MINE_START_MOVES = 40
# znaleziska: (id, nazwa, punkty, od ilu rzedow glebokosci, waga losowania)
FINDS = [('coal', "Węgiel", 100, 0, 10), ('silver', "Srebro", 250, 4, 8), ('gold', "Samorodek złota", 500, 8, 6),
         ('fossil', "Skamielina", 800, 12, 5), ('geode', "Geoda", 1200, 18, 4), ('coin', "Starożytna moneta", 1800, 24, 3),
         ('crown', "Korona króla", 3000, 34, 2), ('heart', "Serce ziemi", 5000, 46, 1)]
FIND_COL = {'coal': (90, 90, 100), 'silver': (220, 225, 240), 'gold': (255, 205, 60), 'fossil': (230, 200, 150),
            'geode': (190, 110, 255), 'coin': (255, 180, 70), 'crown': (255, 220, 90), 'heart': (255, 80, 110)}
# zagadki: (liczba ruchow, plansza) - ulozone generatorem od konca i sprawdzone solverem:
# kazda da sie wyczyscic dokladnie w podanej liczbie ruchow i nie da sie szybciej
PUZZLES = [
    (1, ['........', '........', '........', '........', '........', '........', '...211..', '...122..']),
    (1, ['........', '........', '........', '........', '........', '........', '...122..', '...211..']),
    (2, ['........', '........', '........', '........', '........', '.122....', '.212....', '.221....']),
    (2, ['........', '........', '........', '........', '........', '..10....', '.002....', '.1212...']),
    (2, ['........', '........', '........', '........', '........', '..12....', '..012...', '.0201...']),
    (3, ['........', '........', '..00....', '..11....', '.121....', '.012....', '.2112...', '.1221...']),
    (3, ['........', '........', '........', '..10....', '..01....', '.010....', '.0031...', '.1313...']),
    (3, ['........', '........', '........', '....3...', '....0...', '...03...', '...0133.', '...1331.']),
    (4, ['........', '........', '........', '..30....', '.1020...', '.3300...', '.2233...', '.3110...']),
    (4, ['........', '........', '....2...', '....3...', '....032.', '....220.', '..11202.', '..22123.']),
    (5, ['........', '........', '........', '........', '....20..', '.02.020.', '2022123.', '2201331.']),
    (5, ['......2.', '......2.', '......0.', '....332.', '....043.', '....112.', '....221.', '.334304.']),
]
GEM_NAMES = ["rubinów", "bursztynów", "topazów", "szmaragdów", "szafirów", "ametystów", "diamentów"]
LEVEL_MODES = ('classic', 'timed', 'butterfly', 'ice')       # tryby z kolejnymi etapami (i bossami)
DAILY_MOVES, DAILY_GOAL = 30, 5000
WEEKLY_MOVES, WEEKLY_GOAL = 45, 9000           # wyzwanie tygodnia: ta sama plansza przez caly tydzien
DEAL_OFF = 0.4                                  # sklep: rabat oferty dnia
HISTORY = 30                                    # ile ostatnich wynikow pamietamy na tryb (wykres)
TUT_TEXT = {'classic': ("Gra klasyczna", "Zamień dwa sąsiednie kamienie, by ułożyć 3 w linii. Zdobądź cel etapu, "
                                         "zanim skończą się ruchy."),
            'timed': ("Gra na czas", "Zamień dwa sąsiednie kamienie, by ułożyć 3 w linii. Każde zbicie dodaje "
                                     "trochę czasu - nie zwalniaj!"),
            'butterfly': ("Motyle", "Motyl co ruch przesuwa się w górę. Zbij jego kamień, zanim doleci do "
                                    "górnej krawędzi."),
            'ice': ("Lodowa kraina", "Lód rośnie od dołu. Zbijaj kamienie w kolumnie, aby go stopić."),
            'adventure': ("Przygoda", "Wykonaj zadania etapu, zanim skończą się ruchy. Im mniej ruchów zużyjesz, "
                                      "tym więcej gwiazdek."),
            'daily': ("Wyzwanie", "Ta sama plansza dla wszystkich. Masz ograniczoną liczbę ruchów - zdobądź jak "
                                  "najwięcej punktów."),
            'puzzle': ("Zagadki", "Wyczyść całą planszę w podanej liczbie ruchów. Nowe kamienie nie spadają - "
                                  "pomyśl, zanim ruszysz! R - zacznij od nowa."),
            'tower': ("Wieża", "Co kilka sekund z góry spada nowy rząd kamieni, a zbite nie wracają. "
                               "Nie pozwól, by któraś kolumna sięgnęła szczytu!"),
            'mine': ("Kopalnia", "Na dole leży skała. Zbijaj kamienie obok bloków, by je kruszyć - twardsze trzeba uderzyć "
                                 "kilka razy. Kop coraz głębiej, przebij dno poziomu i zbieraj znaleziska ukryte w skale."),
            'blitz': ("Blitz 60", "60 sekund i deszcz kamieni specjalnych. Zbijaj szybko jedno po drugim - tempo "
                                  "mnoży punkty aż do x5!"),
            'mutate': ("Mutacja", "Co 4 ruchy plansza zmienia kształt: wyrastają nowe pola, pojawiają się wcięcia "
                                  "i dziury. Pola, które zaraz znikną, migają na czerwono, a nowe - na zielono."),
            'nomiss': ("Bez pomyłki", "Bez limitu ruchów, ale każda zamiana, która nic nie zbija, zabiera życie. "
                                      "12 trafnych ruchów z rzędu oddaje życie."),
            'versus': ("Pojedynek", "Ty i komputer wykonujecie ruchy na zmianę. Kaskada x3 zabiera rywalowi ruch. "
                                    "Wygrywa ten, kto zdobędzie więcej punktów.")}
SPECIAL_TIPS = {'bomb': "Ułóż 4 w kształt L lub T. Zbita bomba wysadza kamienie dookoła.",
                'star': "Ułóż 4 w linii. Zbita gwiazda czyści cały wiersz i kolumnę.",
                'prism': "Ułóż 5 w linii. Zamień diament z kamieniem - piorun zniszczy cały ten kolor.",
                'storm': "Kaskada x4 daje kamień burzy. Zbity razi piorunami losowe kamienie."}
VS_MOVES = 15
POWERS = ['hammer', 'shuffle', 'plus', 'wand', 'bomb', 'lightning', 'color', 'x2', 'storm']
TARGET_POWERS = ('hammer', 'wand', 'bomb', 'lightning', 'color')     # moce wymagajace wskazania kamienia
POWER_KEYS = dict(zip(POWERS, "qwertasdg"))     # domyslne klawisze mocy (zmiana w opcjach)
BAR_H = 118                 # wysokosc paska mocy pod plansza (w jednostkach u)
PW_COOLDOWN = {'shuffle': 6, 'hammer': 8, 'plus': 15, 'bomb': 18, 'x2': 22, 'lightning': 25, 'wand': 30,
               'color': 38, 'storm': 50}    # s odnowienia mocy: slabsze szybko, silniejsze proporcjonalnie dluzej
PRICE_STEP = 0.5            # kazde kolejne uzycie tej samej mocy w grze: cena +50% ceny bazowej
KEYS_RESERVED = (pygame.K_ESCAPE, pygame.K_f, pygame.K_F11, pygame.K_m, pygame.K_p, pygame.K_h, pygame.K_RETURN,
                 pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_BACKSPACE, pygame.K_TAB)
COIN_SPECIAL = {'bomb': 4, 'star': 6, 'storm': 8, 'prism': 10}    # monety za wybuch kamienia specjalnego
COIN_GEMS = 3               # 1 moneta za kazde tyle zbitych kamieni
COIN_MULT = 2.0             # mnoznik wszystkich monet z planszy (x1,5 wiecej w trybie hiper)
COIN_SCORE = 2500           # koniec gry: 1 moneta premii za kazde tyle punktow
COIN_FRAMES = 32
LOADING_MSGS = ["Szlifowanie diamentów…", "Polerowanie rubinów…", "Liczenie karatów…", "Budzenie motyli…",
                "Rozmrażanie lodowej krainy…", "Ostrzenie młotka…", "Ładowanie błyskawic…", "Wybijanie złotych monet…",
                "Przekopywanie się przez granit…", "Usypianie bossa…", "Układanie kamieni po trzy w rzędzie…",
                "Strojenie kryształowych dzwonków…", "Nawlekanie łańcuchów…", "Liczenie kaskad na zapas…",
                "Odkurzanie pucharów…", "Negocjacje z Kryształowym Tytanem…"]
POWER_PRICE = {'hammer': 25, 'shuffle': 20, 'plus': 40, 'wand': 60, 'bomb': 45, 'lightning': 55, 'color': 75,
               'x2': 50, 'storm': 90}
OLD_POWER_PRICE = {'hammer': 15, 'shuffle': 10, 'plus': 20, 'wand': 30, 'bomb': 20, 'lightning': 25, 'color': 35,
                   'x2': 25, 'storm': 40}       # przeliczenie dawnego zapasu mocy na monety
POWER_NAMES = {'hammer': "Młotek", 'shuffle': "Tasowanie", 'plus': "Dodatek", 'wand': "Tęczowa różdżka",
               'bomb': "Bomba", 'lightning': "Piorun", 'color': "Pożeracz koloru", 'x2': "Podwójne punkty",
               'storm': "Burza"}
POWER_INFO = {'hammer': "Rozbija wybrany kamień (bez zużycia ruchu)",
              'shuffle': "Tasuje całą planszę",
              'plus': "+5 ruchów, +10 s, topi lód albo daje życie",
              'wand': "Zamienia wybrany kamień w pryzmat",
              'bomb': "Zamienia wybrany kamień w bombę",
              'lightning': "Rozbija cały wiersz i kolumnę",
              'color': "Zbija wszystkie kamienie wybranego koloru",
              'x2': "Punkty x2 przez 20 sekund",
              'storm': "10 piorunów uderza w losowe kamienie"}
SPECIAL_NAMES = {'bomb': "BOMBA!", 'star': "GWIAZDA!", 'prism': "DIAMENT!", 'storm': "KAMIEŃ BURZY!"}
SPECIAL_COLS = {'bomb': (255, 140, 50), 'star': (255, 220, 90), 'prism': (200, 130, 255), 'storm': (130, 190, 255)}
CASCADE_COLS = [(130, 200, 255), (180, 150, 255), (255, 140, 220), (255, 180, 80)]
BANNER_DUR = {1: 1.0, 2: 1.4, 3: 1.9}
POWER_COL = {'hammer': (255, 200, 90), 'wand': (220, 140, 255), 'bomb': (255, 120, 60), 'lightning': (140, 200, 255),
             'color': (255, 255, 255)}
# osiagniecia: id -> (nazwa, opis)
ACHIEVEMENTS = [
    ('first_game', "Pierwsze kroki", "Rozegraj pierwszą grę"),
    ('cascade5', "Lawina", "Kaskada x5"),
    ('cascade8', "Reakcja łańcuchowa", "Kaskada x8"),
    ('prism', "Tęcza w dłoni", "Stwórz pryzmat"),
    ('mega', "Super kombo", "Zamień dwa specjalne kamienie"),
    ('hyper5', "Hiperaktywny", "Wejdź w tryb HIPER 5 razy"),
    ('boss1', "Pogromca", "Pokonaj bossa"),
    ('boss3', "Łowca tytanów", "Pokonaj 3 bossów w jednej grze"),
    ('score10k', "Dziesiątka", "10 000 punktów w jednej grze"),
    ('score50k', "Fortuna", "50 000 punktów w jednej grze"),
    ('gems1000', "Szlifierz", "Zbij łącznie 1000 kamieni"),
    ('level10', "Wytrwały", "Dojdź do etapu 10"),
    ('adv10', "Podróżnik", "Ukończ 10 etapów przygody"),
    ('stars60', "Gwiezdny pył", "Zdobądź 60 gwiazdek w przygodzie"),
    ('daily', "Codzienny rytuał", "Zagraj wyzwanie dnia"),
    ('versus', "Pojedynek", "Zagraj pojedynek z komputerem"),
    ('butterflies', "Przyjaciel motyli", "Uwolnij łącznie 20 motyli"),
    ('shop', "Zakupoholik", "Kup moc na planszy"),
    ('mult5', "Mnożnik x5", "Zdobądź mnożnik x5"),
    ('mult10', "Dziesięciokrotność", "Zdobądź mnożnik x10"),
    ('chain12', "Burza z piorunami", "Trafienie 12 kamieni jednym łańcuchem diamentu"),
    ('storm', "Władca burzy", "Zdobądź kamień burzy"),
    ('boss5', "Postrach bossów", "Pokonaj łącznie 5 bossów"),
    ('score100k', "Skarbiec", "100 000 punktów w jednej grze"),
    ('gems10000', "Mistrz szlifu", "Zbij łącznie 10 000 kamieni"),
    ('level20', "Niezniszczalny", "Dojdź do etapu 20"),
    ('adv30', "Koniec podróży", "Ukończ wszystkie 30 etapów przygody"),
    ('stars90', "Gwiazdozbiór", "Zdobądź wszystkie 90 gwiazdek w przygodzie"),
    ('powers25', "Czarodziej", "Użyj mocy 25 razy"),
    ('crystals500', "Skarbnik", "Zgromadź 500 monet"),
    # ukryte - nazwa i opis widoczne dopiero po zdobyciu
    ('h_last', "W ostatniej chwili", "Ukończ etap ostatnim ruchem lub w ostatniej sekundzie"),
    ('h_finale', "Ostatnie tchnienie", "Wygraj dzięki ostatnim wybuchom"),
    ('h_idle', "Kontemplacja", "Nie ruszaj się przez minutę w trakcie gry"),
    ('h_night', "Nocny marek", "Zagraj między północą a czwartą rano"),
    ('h_armageddon', "Armagedon", "Zamień ze sobą dwa diamenty"),
    ('h_flawless', "Bez draśnięcia", "Pokonaj bossa, zanim zdąży zaatakować"),
    ('platinum', "Platyna", "Zdobądź wszystkie pozostałe trofea"),
]
HIDDEN_ACH = {a for a, _, _ in ACHIEVEMENTS if a.startswith('h_')}
ACH_PAGE = 18                     # gablota: trofea na strone (3 x 6), platyna ma wlasna strone
# mnoznik: zbity kamien z mnoznikiem podnosi go na stale (do konca gry); kolejny pojawia sie po chwili
MULT_TROPHY = 10                  # mnoznik bez limitu; x10 daje trofeum, kazde kolejne x10 - wielki blysk
MULT_MODES = ('timed', 'adventure', 'blitz')    # tryby, w ktorych pojawia sie mnoznik
MULT_LIFE = 10.0                  # tyle sekund kamien z mnoznikiem czeka na zbicie, potem znika
MULT_FIRST = 8.0                  # pierwszy mnoznik po tylu sekundach gry
MULT_DELAY = lambda m: 6.0 + 1.5 * m      # przerwa przed kolejnym (rosnie z mnoznikiem)
# przygoda: ruchy, kolory, cele, przeszkody (lancuchy, podwojne lancuchy, bomby z licznikiem, trucizna)
_A = lambda moves, kinds, goal, chains=0, chains2=0, bombs=0, timer=15, poison=0: dict(
    moves=moves, kinds=kinds, goal=goal, chains=chains, chains2=chains2, bombs=bombs, timer=timer, poison=poison)
ADVENTURE = [
    _A(20, 6, {'score': 1000}),
    _A(20, 6, {'collect': {0: 15}}),
    _A(22, 6, {'collect': {2: 14, 4: 14}}),
    _A(20, 6, {'chains': True}, chains=6),
    _A(22, 7, {'score': 2500}),
    _A(24, 6, {'chains': True, 'score': 1500}, chains=8, chains2=2),
    _A(22, 6, {'bombs': True}, bombs=2, timer=14),
    _A(24, 7, {'collect': {1: 20, 3: 20}}),
    _A(25, 6, {'poison': True}, poison=4),
    _A(26, 7, {'chains': True, 'collect': {5: 18}}, chains=8),
    _A(24, 7, {'score': 4000}),
    _A(26, 6, {'bombs': True, 'collect': {0: 20}}, bombs=3, timer=13),
    _A(28, 7, {'poison': True}, poison=6),
    _A(26, 7, {'chains': True}, chains=6, chains2=6),
    _A(25, 7, {'collect': {2: 25, 6: 25}}),
    _A(28, 7, {'poison': True, 'chains': True}, chains=6, poison=4),
    _A(26, 7, {'bombs': True, 'score': 4000}, bombs=4, timer=12),
    _A(28, 7, {'collect': {0: 20, 1: 20, 2: 20}}),
    _A(30, 7, {'chains': True, 'poison': True}, chains=6, chains2=4, poison=5),
    _A(26, 7, {'score': 7000}),
    _A(28, 7, {'bombs': True, 'chains': True}, chains=8, bombs=3, timer=12),
    _A(30, 7, {'poison': True, 'collect': {4: 30}}, poison=7),
    _A(28, 7, {'chains': True}, chains=4, chains2=12),
    _A(30, 7, {'collect': {3: 30, 5: 30}, 'score': 6000}),
    _A(30, 7, {'bombs': True, 'poison': True}, bombs=4, timer=11, poison=6),
    _A(30, 7, {'chains': True, 'bombs': True, 'collect': {6: 25}}, chains=6, chains2=4, bombs=3, timer=12),
    _A(32, 7, {'poison': True, 'chains': True}, chains=4, chains2=8, poison=8),
    _A(30, 7, {'score': 10000, 'bombs': True}, bombs=5, timer=11),
    _A(32, 7, {'collect': {0: 25, 2: 25, 4: 25}, 'chains': True}, chains=10, chains2=4),
    _A(34, 7, {'chains': True, 'bombs': True, 'poison': True, 'score': 8000},
       chains=6, chains2=6, bombs=4, timer=12, poison=6),
]
MODE_MUSIC = {'butterfly': 'meadow', 'ice': 'frost'}
MODE_VOICE = {'butterfly': 'butterflies', 'ice': 'ice_mode'}
MODE_SUB = {'butterfly': "Uwolnij motyle, zanim uciekną!", 'ice': "Nie daj się zamrozić!",
            'blitz': "60 sekund i mnóstwo mocy!", 'nomiss': "Każdy chybiony ruch to utrata życia",
            'tower': "Nie pozwól, by kamienie sięgnęły szczytu", 'mutate': "Plansza co chwilę zmienia kształt!", 'mine': "Przekop się przez ziemię i znajdź skarby"}
OVER_TITLES = {"time": "KONIEC CZASU!", "outmoves": "KONIEC RUCHÓW!", "bomb": "BOMBA WYBUCHŁA!", "moves": "BRAK RUCHÓW!", "escaped": "MOTYLE UCIEKŁY!",
               "frozen": "ZAMARZNIĘTE!", "puzzle_win": "ZAGADKA ROZWIĄZANA!", "stuck": "BRAK RUCHÓW!",
               "overflow": "WIEŻA RUNĘŁA!", "nolives": "KONIEC ŻYĆ!"}
ICE_COL = (170, 220, 255)

HERE = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, 'frozen', False):                # gotowa aplikacja: dane gracza w katalogu uzytkownika
    if sys.platform == 'darwin':
        DATA_DIR = os.path.expanduser("~/Library/Application Support/Diamenciki 3D")
    else:
        DATA_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser("~")), "Diamenciki 3D")
    os.makedirs(DATA_DIR, exist_ok=True)
else:
    DATA_DIR = HERE
SCORE_FILE = os.path.join(DATA_DIR, "diamenciki_rekordy.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "diamenciki_ustawienia.json")
PROGRESS_FILE = os.path.join(DATA_DIR, "diamenciki_postep.json")

FONT_FILES = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)

GEM_UI = [(255, 70, 80), (255, 150, 50), (255, 225, 60), (70, 240, 120),
          (80, 160, 255), (200, 100, 255), (230, 240, 255), (255, 255, 255)]
GOLD = (255, 215, 120)

# tla kolejnych etapow: gora, dol, akcent
THEMES = [((26, 12, 58), (6, 3, 22), (130, 70, 255)),
          ((6, 26, 58), (2, 6, 20), (40, 150, 255)),
          ((50, 8, 36), (12, 2, 12), (255, 70, 140)),
          ((4, 40, 38), (1, 10, 14), (40, 230, 180)),
          ((52, 30, 6), (14, 6, 2), (255, 170, 40)),
          ((16, 16, 24), (2, 2, 6), (200, 210, 255))]

DIFFS = {
    'easy': dict(name="Łatwy", kinds=6, moves=32, goal=0.75, drain=0.75, hint=5.0, end_on_stuck=False, mult=1.0,
                 info="6 kolorów, niższe cele, wolniejszy czas, szybkie podpowiedzi"),
    'normal': dict(name="Normalny", kinds=7, moves=28, goal=1.0, drain=1.0, hint=10.0, end_on_stuck=True, mult=1.0,
                   info="7 kolorów, brak ruchów kończy grę klasyczną"),
    'hard': dict(name="Trudny", kinds=7, moves=22, goal=1.35, drain=1.35, hint=None, end_on_stuck=True, mult=1.5,
                 info="wyższe cele, szybszy czas, bez podpowiedzi, punkty x1,5"),
}
DIFF_ORDER = ['easy', 'normal', 'hard']

# lektor: priorytety okrzykow w jednym zbiciu (mowimy tylko najwazniejszy)
SHOUT_PRIO = {'c2': 1, 'boom': 2, 'bomb_made': 2, 'zap': 3, 'star_made': 3, 'rainbow': 4, 'prism_made': 4,
              'massive': 5, 'c3': 6, 'c4': 7, 'c5': 8, 'c6': 9, 'c7': 10,
              'storm_made': 4, 'thunder': 5, 'mult_up': 6, 'bonus_time': 6, 'bonus_moves': 6, 'bonus_x2': 6, 'bonus_gold': 6,
              'mega': 11, 'combo_special': 12, 'board_wipe': 13}
BONUS_TEXT = {'x2': "x2", 'time': "+5s", 'gold': "+250", 'moves': "+3"}
SHOUT_PRIO_EXTRA = None
BOSS_HP = 0.8                # energia bossa wzgledem celu zwyklego etapu
BOSS_EVERY = 5              # co ile etapow walka z bossem
# bossowie: kazdy to wielki kamien innego rodzaju - odporny na swoj kolor, slaby na inny, z wlasnym atakiem
BOSSES = [
    {'kind': 0, 'name': "RUBINOWY TYRAN", 'weak': 4, 'skill': 'burn', 'tint': (255, 70, 70)},
    {'kind': 3, 'name': "SZMARAGDOWA HYDRA", 'weak': 0, 'skill': 'poison', 'tint': (70, 255, 120)},
    {'kind': 4, 'name': "SZAFIROWY LEWIATAN", 'weak': 2, 'skill': 'chain', 'tint': (80, 150, 255)},
    {'kind': 5, 'name': "AMETYSTOWY CZARNOKSIĘŻNIK", 'weak': 3, 'skill': 'curse', 'tint': (200, 90, 255)},
    {'kind': 2, 'name': "TOPAZOWY BEHEMOT", 'weak': 4, 'skill': 'drain', 'tint': (255, 220, 60)},
    {'kind': 1, 'name': "BURSZTYNOWY KOLOS", 'weak': 3, 'skill': 'heal', 'tint': (255, 150, 40)},
    {'kind': 6, 'name': "DIAMENTOWY CESARZ", 'weak': None, 'skill': 'all', 'tint': (235, 240, 255)},
]
BOSS_SKILL_DESC = {'burn': "Podpala kamienie. Zbij je, zanim się wypalą - inaczej tracisz ruch lub czas, "
                           "boss się leczy, a ogień przeskakuje dalej.",
                   'poison': "Zatruwa pola. Trucizna rozlewa się co turę, dopóki nie zbijesz kamienia na zatrutym polu.",
                   'chain': "Skuwa kamienie łańcuchami - trzeba je zbić, żeby się uwolniły.",
                   'curse': "Rzuca klątwę, która miesza kolory kamieni na planszy.",
                   'drain': "Wysysa podwójnie: zabiera dodatkowy ruch albo kolejne sekundy.",
                   'heal': "Regeneruje się - po ataku odzyskuje 8% życia.",
                   'all': "Ostatni boss - używa na zmianę ataków wszystkich pozostałych."}
LEARN_SP = {'bomb': "Ułóż 4 kamienie w kształt L albo T - powstanie bomba. Gdy ją zbijesz, wysadza kamienie dookoła.",
            'star': "Ułóż 4 kamienie w linii - powstanie gwiazda. Zbita czyści cały swój wiersz i kolumnę.",
            'storm': "Kaskada x4 daje kamień burzy. Gdy go zbijesz, razi piorunami losowe kamienie na planszy.",
            'prism': "Ułóż 5 w linii - powstanie diament. Zamień go z dowolnym kamieniem, a piorun zniszczy "
                     "wszystkie kamienie tego koloru."}
LEARN_PAGES = [('sp', 'bomb'), ('sp', 'star'), ('sp', 'storm'), ('sp', 'prism')] + [('boss', i) for i in range(7)]
BOSS_SKILL_TXT = {'burn': "PODPALENIE!", 'poison': "TRUCIZNA!", 'chain': "ŁAŃCUCHY!", 'curse': "KLĄTWA!",
                  'drain': "WYSYSANIE!", 'heal': "REGENERACJA!"}
HYPER_TIME = 10.0           # tryb hiper: czas trwania (s)
HYPER_MAX = 20.0            # hiper mozna podtrzymywac szybkimi kombo do tylu sekund
PACE_MOVES = 4              # hiper: tyle udanych ruchow gracza...
PACE_WINDOW = 5.0           # ...w ciagu tylu sekund wlacza tryb hiper
PACE_KEEP = 1.5             # w hiperze ruch szybszy niz tyle sekund od poprzedniego go przedluza
FIRE_MOVES = 4              # rubinowy boss: po tylu ruchach niezgaszony ogien wypala kamien
ICE_WIDE_UNTIL = 3          # lodowa kraina: do tego etapu bryly lodu maja 2 kolumny szerokosci
RUIN_CRACK = 0.55          # koniec gry: tyle trwa pekanie planszy, zanim zaczna odpadac kawalki
RUIN_TIME = 2.9            # po tylu sekundach pokazuje sie ekran konca gry
# sposoby rozpadu planszy: roztrzaskanie od uderzenia, wir czarnej dziury, wybuch od spodu,
# kruszenie od dolu (jak piasek) i zamarzniecie z pekaniem lodu
RUIN_STYLES = ['shatter', 'vortex', 'blast', 'crumble', 'freeze']
RUIN_CRACK_COL = {'shatter': (255, 150, 70), 'vortex': (190, 110, 255), 'blast': (255, 235, 190),
                  'crumble': (150, 120, 90), 'freeze': (150, 225, 255)}
LIVE = ('input', 'clear', 'fall')    # fazy, w ktorych gracz moze przesuwac kamienie (szybka gra w trakcie kaskady)
# przejscia miedzy etapami: kazde inaczej wyrzuca kamienie, obraca kamere, odwraca pola i sprowadza nowe kamienie
TRANS_STYLES = ['spin', 'vortex', 'explode', 'rain', 'warp', 'shatter']
TRANS_CAM = {'spin': (math.pi, 1.25, 62.0), 'vortex': (2 * math.pi, 0.7, 34.0), 'explode': (0.0, 0.85, 30.0),
             'rain': (0.0, 1.35, 24.0), 'warp': (0.0, 0.25, 140.0), 'shatter': (-math.pi, 1.0, 40.0)}
TRANS_IN_YAW = {'spin': 2 * math.pi, 'vortex': 4 * math.pi, 'explode': 0.0, 'rain': 0.0, 'warp': 0.0,
                'shatter': -2 * math.pi}
TRANS_FLIP = {'spin': 'center', 'vortex': 'spiral', 'explode': 'center', 'rain': 'rows', 'warp': 'random',
              'shatter': 'diag'}
MOVE_BONUS = 60             # gra klasyczna: punkty za kazdy niewykorzystany ruch po ukonczeniu etapu
STORM_COL = (130, 190, 255)

DEFAULTS = {'difficulty': 'normal', 'music': 6, 'sfx': 8, 'voice': True, 'fullscreen': True,
            'effects': 'max', 'shake': True, 'camera': True, 'tilt': 5, 'name': "Gracz", 'lang': 'pl',
            'voice_lang': 'pl', 'colorblind': False, 'flash': True, 'keys': {}, 'players': [], 'removed': []}
EFFECTS = ['low', 'full', 'max']
EFFECT_NAMES = {'low': "Oszczędne", 'full': "Pełne", 'max': "Ekstremalne"}
EXPL_FRAMES = dg.EXPL_FRAMES


# ------------------------------------------------------- pliki ustawien ---
def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def load_settings():
    s = dict(DEFAULTS)
    d = load_json(SETTINGS_FILE, {})
    if isinstance(d, dict):
        for k, v in d.items():
            if k in s and type(v) is type(s[k]):
                s[k] = v
    if s['difficulty'] not in DIFFS:
        s['difficulty'] = 'normal'
    if s['effects'] not in EFFECTS:
        s['effects'] = 'max'
    if s['lang'] not in LANGS:
        s['lang'] = 'pl'
    if s['voice_lang'] not in LANGS or not (isinstance(d, dict) and 'voice_lang' in d):
        s['voice_lang'] = s['lang']                  # starsze ustawienia: lektor w jezyku napisow
    return s


def load_scores():
    """Rekordy: tryb -> trudnosc -> lista najlepszych (malejaco).
    Starszy zapis (jedna lista na tryb) rozdzielamy wedlug trudnosci z wpisow."""
    d = load_json(SCORE_FILE, {})
    out = {}
    for m in SCORE_MODES:
        src = d.get(m, []) if isinstance(d, dict) else []
        if isinstance(src, dict):
            entries = [e for lst in src.values() if isinstance(lst, list) for e in lst]
        else:
            entries = src if isinstance(src, list) else []
        tables = {k: [] for k in DIFF_ORDER}
        for e in entries:
            if isinstance(e, int):                          # najstarszy format: same liczby
                e = {'name': "—", 'score': e, 'level': 1, 'diff': 'normal', 'date': ""}
            if isinstance(e, dict) and isinstance(e.get('score'), int):
                tables[e.get('diff') if e.get('diff') in tables else 'normal'].append(e)
        for lst in tables.values():
            lst.sort(key=lambda e: -e['score'])
            del lst[TOP:]
        out[m] = tables
    daily = d.get('daily') if isinstance(d, dict) else None              # wyzwanie dnia: data -> lista
    out['daily'] = {k: v[:TOP] for k, v in daily.items() if isinstance(v, list)} if isinstance(daily, dict) else {}
    return out


def load_progress():
    """Postep gracza: krysztaly, moce, gwiazdki przygody, statystyki, osiagniecia."""
    d = load_json(PROGRESS_FILE, {})
    d = d if isinstance(d, dict) else {}
    pw = d.get('powers') if isinstance(d.get('powers'), dict) else {}
    wallets = d.get('wallets') if isinstance(d.get('wallets'), dict) else {}
    crystals = int(d.get('crystals', 100))
    if not d.get('coins_v'):                     # dawne moce w zapasie zamieniaja sie na monety wg ceny
        crystals += sum(max(0, int(pw.get(k, 1 if 'powers' not in d else 0))) * OLD_POWER_PRICE[k] for k in POWERS)
        for w in wallets.values():
            if isinstance(w, dict):
                wp = w.get('powers') if isinstance(w.get('powers'), dict) else {}
                w['crystals'] = int(w.get('crystals', 0)) + sum(max(0, int(wp.get(k, 0))) * OLD_POWER_PRICE[k]
                                                                 for k in POWERS)
                w['powers'] = {}
        pw = {}
    return {'crystals': crystals, 'coins_v': 1,
            'powers': {k: 0 for k in POWERS},
            'adv': {str(k): int(v) for k, v in (d.get('adv') or {}).items()},
            'stats': dict(d.get('stats') or {}),
            'ach': list(d.get('ach') or []),
            'history': d.get('history') if isinstance(d.get('history'), dict) else {},
            'wallets': wallets}


def today():
    return datetime.date.today().isoformat()


# ------------------------------------------------------------- matematyka ---
def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_io(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def rot3(x, y, z, yaw, pitch):
    """Obrot wokol osi pionowej (yaw), potem poziomej (pitch)."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
    return x, y, z


def homography(p):
    """Macierz odwzorowania kwadratu jednostkowego na czworokat p (Heckbert)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
    dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    den = dx1 * dy2 - dx2 * dy1
    if abs(den) < 1e-9:
        return None
    g = (dx3 * dy2 - dx2 * dy3) / den
    h = (dx1 * dy3 - dx3 * dy1) / den
    return np.array([[x1 - x0 + g * x1, x3 - x0 + h * x3, x0],
                     [y1 - y0 + g * y1, y3 - y0 + h * y3, y0],
                     [g, h, 1.0]])


def rainbow_col(h, lo=160, amp=95):
    return tuple(int(lo + amp * math.cos(2 * math.pi * (h + o))) for o in (0, 0.333, 0.667))


class Cam:
    """Kamera swiata planszy: obrot (yaw), pochylenie (pitch), przechyl na boki (tilt),
    odleglosc, perspektywa."""

    def __init__(self):
        self.yaw, self.pitch, self.dist = 0.0, CAM_PITCH, CAM_DIST
        self.tilt = 0.0
        self.tx = self.ty = self.tz = 0.0
        self.F, self.cx, self.cy = 100.0, 0.0, 0.0
        self.update()

    def update(self):
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        ct, st = math.cos(self.tilt), math.sin(self.tilt)
        # R = Rx(pitch) * Ry(tilt) * Rz(yaw)
        a0 = (ct * cy, -ct * sy, st)
        a1 = (sy, cy, 0.0)
        a2 = (-st * cy, st * sy, ct)
        self.m = (a0[0], a0[1], a0[2],
                  cp * a1[0] - sp * a2[0], cp * a1[1] - sp * a2[1], cp * a1[2] - sp * a2[2],
                  sp * a1[0] + cp * a2[0], sp * a1[1] + cp * a2[1], sp * a1[2] + cp * a2[2])

    def project(self, x, y, z):
        r00, r01, r02, r10, r11, r12, r20, r21, r22 = self.m
        dx, dy, dz = x - self.tx, y - self.ty, z - self.tz
        X = r00 * dx + r01 * dy + r02 * dz
        Y = r10 * dx + r11 * dy + r12 * dz
        Z = r20 * dx + r21 * dy + r22 * dz
        depth = self.dist - Z
        if depth < 0.3:
            return None
        k = self.F / depth
        return self.cx + X * k, self.cy + Y * k, k, depth

    def eye(self):
        r = self.m
        return (r[6] * self.dist + self.tx, r[7] * self.dist + self.ty, r[8] * self.dist + self.tz)

    def unproject(self, sx, sy):
        """Punkt ekranu -> punkt na plaszczyznie planszy (z = 0)."""
        r00, r01, r02, r10, r11, r12, r20, r21, r22 = self.m
        dx, dy = (sx - self.cx) / self.F, (sy - self.cy) / self.F
        den = r02 * dx + r12 * dy - r22
        if abs(den) < 1e-9:
            return None
        t = -(r22 * self.dist + self.tz) / den
        if t <= 0:
            return None
        X, Y, Z = t * dx, t * dy, self.dist - t
        return r00 * X + r10 * Y + r20 * Z + self.tx, r01 * X + r11 * Y + r21 * Z + self.ty


# ----------------------------------------------------------- obiekty gry ---
class Gem:
    __slots__ = ('kind', 'special', 'x', 'y', 'vy', 'z', 'vz', 'rot', 'spin', 'flash', 'lift', 'squash', 'bonus',
                 'fly', 'lock', 'timer', 'fire')

    def __init__(self, kind, special=None, r=0, c=0):
        self.kind, self.special = kind, special
        self.x, self.y, self.vy = float(c), float(r), 0.0
        self.z, self.vz = 0.0, 0.0           # wysokosc nad plansza (spadanie z nieba)
        self.rot = 0.0                        # obrot w obrotach (1.0 = pelny)
        self.spin = 0.0
        self.flash = 0.0
        self.lift = 0.0                       # uniesienie (zaznaczenie, kursor)
        self.squash = 0.0
        self.bonus = None                     # 'x2', 'time', 'gold'
        self.fly = False                      # tryb Motyle: kamien niesie motyla (rodzaj kamienia startowego + 1)
        self.lock = 0                         # lancuchy: 0 - wolny, 1-2 - ile razy trzeba go zbic
        self.timer = 0                        # bomba z licznikiem: ruchy do wybuchu (0 - brak, -1 - wybucha)
        self.fire = 0                         # podpalony przez rubinowego bossa: ruchy do wypalenia (0 - brak)


class Particle:
    __slots__ = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'life', 'max', 'size', 'color', 'mode', 'tex',
                 'grav', 'drag', 'bounce', 'kind', 'rot', 'vr', 'ang', 'va', 'wait', 'swirl')

    def __init__(self, x, y, z, vx, vy, vz, life, size, color, mode='spark', tex=None,
                 grav=0.0, drag=0.0, bounce=False, kind=0):
        self.x, self.y, self.z, self.vx, self.vy, self.vz = x, y, z, vx, vy, vz
        self.life = self.max = life
        self.size, self.color, self.mode, self.tex = size, color, mode, tex
        self.grav, self.drag, self.bounce, self.kind = grav, drag, bounce, kind
        self.rot, self.vr = random.random(), random.uniform(-2.5, 2.5)
        self.ang, self.va = random.uniform(0, 360), random.uniform(-220, 220)
        self.wait = 0.0
        self.swirl = 0.0                      # wir: predkosc katowa wokol srodka planszy


class SPart:
    """Czastka ekranowa (fajerwerki): pozycja w pikselach ekranu."""
    __slots__ = ('x', 'y', 'vx', 'vy', 'life', 'max', 'size', 'col', 'mode', 'front', 'grav', 'drag', 'ty',
                 'split', 'ph')

    def __init__(self, x, y, vx, vy, life, size, col, mode='spark', front=False, grav=0.0, drag=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max = life
        self.size, self.col, self.mode, self.front = size, col, mode, front
        self.grav, self.drag = grav, drag
        self.ty, self.split, self.ph = 0.0, False, random.uniform(0, 6.28)


class Panel:
    """Karta interfejsu 3D: tresc rysowana do tekstury, pokazywana w perspektywie."""

    def __init__(self, game, w, h):
        self.g = game
        self.w, self.h = max(8, int(w)), max(8, int(h))
        self.tex = Texture(game.r, (self.w, self.h), target=True)
        self.tex.blend_mode = pygame.BLENDMODE_BLEND
        self.buttons = []
        self.hinv = None
        self.mouse = None
        self.x = self.y = self.z = 0.0
        self.yaw = self.pitch = 0.0
        self.scale, self.alpha = 1.0, 255

    def begin(self):
        g = self.g
        self.mouse = self.pick(*g.mouse)
        g.r.target = self.tex
        g.r.draw_color = (0, 0, 0, 0)
        g.r.clear()
        self.buttons = []
        self.has_bg = False                              # karta z tlem - dostaje miekki cien
        g.cur = self

    def end(self):
        g = self.g
        g.r.target = None
        if g.view_rect:                                  # menu w pionowym oknie: wraca wyśrodkowany widok
            g.r.set_viewport(g.view_rect)
        g.cur = None

    def corner(self, u, v):
        lx, ly = (u - 0.5) * self.w * self.scale, (v - 0.5) * self.h * self.scale
        x, y, z = rot3(lx, ly, 0.0, self.yaw, self.pitch)
        return x + self.x, y + self.y, z + self.z

    def show(self, n=6):
        g = self.g
        self.hinv = None
        if self.alpha <= 0:
            return
        self.tex.color, self.tex.alpha = (255, 255, 255), int(min(255, self.alpha))
        self.oy = g.view_rect[1] if g.view_rect else 0
        if getattr(self, 'has_bg', False):               # delikatny cien pod karta (przesuniety w dol)
            mx, my = 26 * g.u / (self.w * self.scale), 26 * g.u / (self.h * self.scale)
            ox, oy = 7 * g.u / (self.w * self.scale), 14 * g.u / (self.h * self.scale)

            def sh_corner(a, b):
                x, y, z = self.corner(-mx + a * (1 + 2 * mx) + ox, -my + b * (1 + 2 * my) + oy)
                return x, y, z + 4
            g.plane(g.t_pshadow, sh_corner, g.uproj, 2, (255, 255, 255, int(150 * min(255, self.alpha) / 255)))
        g.plane(self.tex, self.corner, g.uproj, n, (255, 255, 255, 255))
        pts = [g.uproj(*self.corner(u, v)) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        if None not in pts:
            H = homography([p[:2] for p in pts])
            if H is not None:
                try:
                    self.hinv = np.linalg.inv(H)
                except np.linalg.LinAlgError:
                    pass
        g.shown.append(self)

    def pick(self, mx, my):
        if self.hinv is None:
            return None
        my -= getattr(self, 'oy', 0)
        u, v, w = self.hinv @ np.array([mx, my, 1.0])
        if abs(w) < 1e-9:
            return None
        u, v = u / w, v / w
        if 0 <= u <= 1 and 0 <= v <= 1:
            return u * self.w, v * self.h
        return None


# ------------------------------------------------------------------- gra ---
class Game:
    def __init__(self):
        pygame.init()
        self.settings = load_settings()
        dw, dh = 1440, 900
        try:
            dw, dh = pygame.display.get_desktop_sizes()[0]
        except Exception:
            pass
        self.win = Window("Diamenciki 3D", (int(dw * 0.8), int(dh * 0.8)), allow_high_dpi=True, resizable=True)
        self.r = Renderer(self.win, vsync=True)
        self.r.draw_color = (0, 0, 0, 255)
        self.r.clear(); self.r.present()                 # okno od razu czarne
        if self.settings['fullscreen']:
            self.win.set_fullscreen(desktop=True)       # natywna rozdzielczosc monitora
        # Intro studia (film) idzie PIERWSZE - przed ladowaniem czegokolwiek z gry
        self.old_intro = bool(os.environ.get('DIAMENCIKI_OLDINTRO') or os.environ.get('DIAMENCIKI_INTRO_SHOTS'))
        if not self.old_intro and not os.environ.get('DIAMENCIKI_NOINTRO'):
            try:
                import diamenciki_intro
                diamenciki_intro.play(self.r, self.win)
            except SystemExit:
                raise
            except Exception:
                import traceback; traceback.print_exc()
        lg.set_lang(self.settings['lang'])
        self.sfx = Sfx()
        self.music = Music(self.sfx)
        self.voice = Voice(self.sfx, self.settings['voice_lang'])
        self.apply_audio()
        self.fonts, self.tcache, self.rcache, self.bg_cache = {}, {}, {}, {}
        self.panels = {}
        self.view_rect = None
        self.ow = self.oh = 0
        self.t = 0.0
        self.mouse = (-1, -1)
        self.cur, self.shown, self.hover_id, self.hover_now = None, [], None, None
        self.cam = Cam()
        self.update_size()
        self.fx_textures()
        gems, hero = dg.load_gem_sheets(self.draw_loading)
        for i in range(len(THEMES)):                     # mglawice tel (tylko za pierwszym razem - potem z dysku)
            self.draw_loading(i / len(THEMES))
            self.background(i)
        self.music.render_rest(lambda f: self.draw_loading(f))
        self.gem_tex = {k: Texture.from_surface(self.r, s) for k, s in gems.items()}
        self.hero_tex = Texture.from_surface(self.r, hero)
        self.boss_tex(0)                                 # krysztaly bossow - wczytane od razu, bez przycinki w grze
        if self.old_intro:
            self.blueroot_intro()
        self.clock = pygame.time.Clock()
        self.scores = load_scores()
        self.progress = load_progress()
        self.highlight = None
        self.rng = random.Random()
        self.adv_idx = 0
        self.map_scroll = None
        self.target_power = None
        self.toasts = []
        self.theme = self.prev_theme = self.fade_target = 0
        self.theme_fade = 1.0
        self.flip_t, self.flip_from, self.flip_to = 99.0, 0, 0
        self.stars = [self.new_star(True) for _ in range(260)]
        self.warp = self.warp_goal = 0.0
        self.particles, self.flats, self.bolts, self.popups, self.lights, self.banners = [], [], [], [], [], []
        self.flash, self.flash_col = 0.0, (255, 255, 255)
        self.shake = 0.0
        self.reset_screen_fx()
        self.sparts, self.fw_timer, self.fw_snd_t, self.energy = [], 0.5, 0.0, 0.0
        self.beat, self.pulse = 0.0, 0.0                 # takt muzyki i puls stopy (0..1)
        self.zap_ep = {}
        self.qswaps, self.quick_cells = [], set()
        self.chain = None                                # lancuch piorunow diamentu (faza 'chain')
        self.carry, self.finale = [], False              # moce przenoszone na nowa plansze / ostatnie wybuchy
        self.mult, self.mult_gem, self.mult_life, self.mult_wait = 1, None, 0.0, MULT_FIRST
        self.gstats = {'gems': 0, 'casc': 0, 'specials': 0, 'powers': 0, 'time': 0.0, 'mult': 1}
        self.tut, self.tips = None, []
        self.bz_combo, self.bz_timer = 1, 0.0            # blitz: tempo
        self.streak, self.nm_cracks = 0, []              # bez pomylki: seria i pekniecia planszy
        self.ruin = None                                 # rozpad planszy na koniec gry
        self.settled, self.queued = False, None
        self.score_prev = self.score_pop = self.gain = 0
        self.gain_t = 9.0
        self.moves_prev, self.moves_anim, self.moves_delta = None, 0.0, 0
        self.tick_anim, self.tick_prev = 0.0, -1
        self.streams, self.hud_score_pos = [], None
        self.pw_prev, self.pw_pop = {}, {}
        self.pw_cd, self.binding, self.pw_used = {}, None, {}
        self.coin_fly, self.coin_frac, self.coins_game, self.coin_pop = [], 0.0, 0, 0.0
        self.coin_pos, self.tile_pos, self.coin_shown = None, {}, None
        self.hud_oy = 180
        self.view_rect = None
        self.new_name, self.after_pick, self.player_ok = None, None, False
        self.shard_budget = 450
        self.ripples, self.trails = [], {}
        self.hyper = self.hyper_k = 0.0
        self.boss, self.boss_k, self.fit_k = None, 0.0, 0.0
        self.boss_fx, self.boss_txt = [], []
        self.weather, self.weather_t = [], 0.0
        self.shatter_req, self.shards_scr, self.shatter_tex, self.shatter_t, self.shatter_cd = None, [], None, 0.0, 0.0
        self.grid = None
        self.paused = False
        self.pause_at = self.over_at = 0.0
        self.mode = 'classic'
        self.phase = 'idle'
        self.back_to = 'title'
        self.demo_on = self.in_demo = False             # gra demo w tle menu (komputer gra sam, bez dzwieku)
        self.demo_tex, self.demo_ai = None, None
        for obj, name in ((self.sfx, 'play'), (self.voice, 'say')):
            fn = getattr(obj, name)
            setattr(obj, name, lambda *a, _fn=fn, **k: None if self.in_demo else _fn(*a, **k))
        self.cam_goal = [0.0, CAM_PITCH, CAM_DIST]
        self.cam_dist = CAM_DIST
        self.title_said = False
        self.go('title')
        try:
            self.win.focus()
        except Exception:
            pass

    # --- ustawienia ------------------------------------------------------
    @property
    def diff(self):
        return DIFFS[self.settings['difficulty']]

    @property
    def fxm(self):
        return {'low': 0.4, 'full': 1.0, 'max': 1.5}[self.settings['effects']]

    def apply_audio(self):
        s = self.settings
        self.music.volume = s['music'] / 10 * 0.8
        self.sfx.volume = s['sfx'] / 10
        self.voice.on = s['voice']

    def save_settings(self):
        save_json(SETTINGS_FILE, self.settings)

    # --- okno i uklad --------------------------------------------------------
    def update_size(self):
        self.r.target = None
        self.r.set_viewport(None)
        vp = self.r.get_viewport()
        if (vp.width, vp.height) == (self.ow, self.oh):
            return
        self.ow, self.oh = max(1, vp.width), max(1, vp.height)
        self.portrait = self.oh > self.ow * 1.1          # okno pionowe: panel wyniku poziomo nad plansza
        self.u = min(self.oh / 1000, self.ow / 1040)
        self.narrow = self.ow / self.u < 1150             # menu: siatki w dwoch kolumnach zamiast trzech-czterech
        self.cy0 = max(0.0, (self.oh - 1000 * self.u) / 2)  # pion: przesuniecie, aby ekrany z jednym panelem byly posrodku
        self.uF = self.oh * 1.6                          # perspektywa interfejsu
        self.rcache.clear()
        self.tcache.clear()
        self.bg_cache.clear()
        self.panels.clear()
        self.layout_region()

    def layout_region(self):
        u = self.u
        learn = getattr(self, 'screen', None) == 'learn'
        if getattr(self, 'demo_on', False) and learn:    # samouczek: plansza obok karty z opisem
            m = 0.04 * min(self.ow, self.oh)
            self.region = (m, self.oh * 0.47, self.ow - m, self.oh - m) if self.portrait else \
                (m, m, self.ow * 0.52, self.oh - m)
        elif getattr(self, 'demo_on', False):            # demo w tle menu: plansza na srodku ekranu
            m = 0.06 * min(self.ow, self.oh)
            self.region = (m, m, self.ow - m, self.oh - m)
        elif self.portrait:                              # pion: szeroki, niski panel u gory
            self.hud_w, self.hud_h = 1000 * u, 400 * u
            self.hud_s = min(1.0, (self.ow - 24 * u) / self.hud_w)
            self.hud_x = self.ow / 2
            top = 12 * u + self.hud_h * self.hud_s
            self.region = (15 * u, top + 10 * u, self.ow - 15 * u, self.oh - BAR_H * u)
        else:                                            # poziom: lewy panel od gory do dolu ekranu
            self.hud_w, self.hud_h = 500 * u, (self.oh - 24 * u) / 0.64
            self.hud_s = 0.64
            self.hud_x = self.hud_w * self.hud_s / 2 + 22 * u
            self.region = (self.hud_x + self.hud_w * self.hud_s / 2 + 18 * u, 0, self.ow - 30 * u,
                           self.oh - BAR_H * u)
        self.fit_camera()

    def fit_camera(self):
        """Dobiera ogniskowa tak, aby plansza w pozie gry wypelnila swoj obszar."""
        c = self.cam
        keep = (c.yaw, c.pitch, c.dist, c.tilt)
        c.yaw, c.pitch, c.dist, c.tilt = 0.0, CAM_PITCH, CAM_DIST, 0.0
        c.tx = c.ty = c.tz = 0.0
        c.F, c.cx, c.cy = 1.0, 0.0, 0.0
        c.update()
        e = HN + RIM
        bx0, bx1, by0, by1 = self.__dict__.get('fit_box') or (-e, e, -e, e)    # mutacja: obrys aktualnego ksztaltu
        pts = []
        for tilt, pitch in ((0.0, CAM_PITCH), (0.26, CAM_PITCH), (-0.26, CAM_PITCH),
                            (0.0, CAM_PITCH + 0.17), (0.0, CAM_PITCH - 0.17)):
            c.tilt, c.pitch = tilt, pitch
            c.update()
            pts += [c.project(x, y, z) for x in (bx0, bx1) for y in (by0, by1) for z in (-SLAB, 0.0, 1.2)]
        c.tilt, c.pitch = 0.0, CAM_PITCH
        c.update()
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, x1 = self.region[0], self.region[2]
        top = self.region[1] + self.boss_band()          # walka z bossem: plansza ustepuje miejsca u gory
        bot = self.region[3]
        aw, ah = (x1 - x0) * 0.98, (bot - top) * 0.97
        F = min(aw / (max(xs) - min(xs)), ah / (max(ys) - min(ys)))
        c.F = F
        c.cx = (x0 + x1) / 2 - (max(xs) + min(xs)) / 2 * F
        c.cy = top + (bot - top) / 2 - (max(ys) + min(ys)) / 2 * F
        c.update()
        b = c.project(0.0, 0.0, 0.0)                     # srodek planszy na ekranie
        hw = abs(c.project(HN, 0.0, 0.0)[0] - b[0])
        hh = abs(c.project(0.0, HN, 0.0)[1] - b[1])
        self.board_c = (b[0], b[1], hw, hh)
        c.yaw, c.pitch, c.dist, c.tilt = keep
        c.update()

    def fit_goal(self):
        """Obrys planszy w trybie mutacji (pola, takze te w trakcie zmiany, plus rama) albo None."""
        if self.screen != 'game' or self.mode != 'mutate' or not self.__dict__.get('holes'):
            return None
        cells = set(self.board_cells())
        ma = self.__dict__.get('mut_anim')
        if ma:
            cells |= ma['gone']
        if not cells:
            return None
        rs, cs = [r for r, c in cells], [c for r, c in cells]
        m = RIM + 0.15
        return (min(cs) - HN - m, max(cs) + 1 - HN + m, min(rs) - HN - m, max(rs) + 1 - HN + m)

    def boss_band(self):
        if getattr(self, 'screen', None) == 'learn':
            return 0.0
        return getattr(self, 'boss_k', 0.0) * (0.15 if self.portrait else 0.2) * self.oh

    def toggle_fullscreen(self):
        self.settings['fullscreen'] = not self.settings['fullscreen']
        if self.settings['fullscreen']:
            self.win.set_fullscreen(desktop=True)
        else:
            self.win.set_windowed()
        self.save_settings()

    def to_phys(self, pos):
        ws = self.win.size
        return pos[0] * self.ow / max(1, ws[0]), pos[1] * self.oh / max(1, ws[1])

    def panel(self, name, w, h):
        p = self.panels.get(name)
        if p is None or (p.w, p.h) != (max(8, int(w)), max(8, int(h))):
            p = self.panels[name] = Panel(self, w, h)
        return p

    # --- tekstury ---------------------------------------------------------
    def fx_textures(self):
        mk = lambda s: Texture.from_surface(self.r, s)
        self.t_glow, self.t_spark, self.t_ring = mk(dg.art_glow()), mk(dg.art_spark()), mk(dg.art_ring())
        self.t_beam, self.t_select, self.t_rays = mk(dg.art_beam()), mk(dg.art_select()), mk(dg.art_rays())
        self.t_star = mk(dg.art_star())
        self.t_fire = mk(dg.art_smoke(seed=8))
        self.t_expl = mk(dg.art_explosion())
        self.t_expl.blend_mode = pygame.BLENDMODE_ADD
        for t in (self.t_glow, self.t_spark, self.t_ring, self.t_beam, self.t_select, self.t_rays,
                  self.t_star, self.t_fire):
            t.blend_mode = pygame.BLENDMODE_ADD
        self.t_bfly = mk(self.art_butterfly())
        self.t_bfly.blend_mode = pygame.BLENDMODE_BLEND
        self.t_plasma, self.t_galaxy, self.t_disk = mk(dg.art_plasma()), mk(dg.art_galaxy()), mk(dg.art_disk())
        self.t_sun, self.t_city = mk(dg.art_sun()), mk(dg.art_city())
        self.t_eye, self.t_pupil = mk(dg.art_eye()), mk(dg.art_pupil())
        for t in (self.t_plasma, self.t_galaxy, self.t_disk):
            t.blend_mode = pygame.BLENDMODE_ADD
        for t in (self.t_sun, self.t_city, self.t_eye, self.t_pupil):
            t.blend_mode = pygame.BLENDMODE_BLEND
        rng = random.Random(77)                          # krysztaly jaskini: (krawedz, pozycja, dlugosc, szerokosc, odcien)
        self.crystals = [(rng.choice('tblr'), rng.random(), rng.uniform(0.12, 0.42), rng.uniform(0.03, 0.08),
                          rng.random()) for _ in range(34)]
        self.t_chain, self.t_trophy, self.t_trophy_off = mk(dg.art_chain()), mk(dg.art_trophy()), \
            mk(dg.art_trophy(gold=False))
        self.t_trophy_plat = mk(dg.art_trophy(512, plat=True))
        self.t_link, self.t_padlock = mk(dg.art_link()), mk(dg.art_padlock())
        self.t_sym = [mk(dg.art_symbol(k)) for k in range(KINDS)]
        self.t_rock = mk(dg.art_rock())
        self.t_strata = {i + 1: mk(dg.art_stratum(st[0])) for i, st in enumerate(STRATA)}
        self.t_strata[BEDROCK] = mk(dg.art_stratum('bedrock'))
        self.t_bed_glow = mk(dg.art_stratum('bedrock'))
        self.t_bed_glow.blend_mode = pygame.BLENDMODE_ADD
        self.t_lava = mk(dg.art_stratum('magma', seed=5))
        self.t_lava.blend_mode = pygame.BLENDMODE_ADD
        self.t_crack_dark = mk(dg.art_cracks(seed=23))
        self.t_crack_dark.blend_mode = pygame.BLENDMODE_BLEND
        self.t_find = {f[0]: mk(dg.art_find(f[0])) for f in FINDS}
        self.t_wing, self.t_wspots, self.t_bbody = mk(dg.art_wing()), mk(dg.art_wing_spots()), mk(dg.art_bfly_body())
        self.t_wspots.blend_mode = pygame.BLENDMODE_ADD
        self.t_crack = mk(dg.art_cracks())
        self.t_crack.blend_mode = pygame.BLENDMODE_ADD
        self.t_mount, self.t_mount2 = mk(dg.art_mountains(seed=5)), mk(dg.art_mountains(seed=17, snow=True))
        self.t_frost, self.t_flake = mk(dg.art_frost()), mk(dg.art_snowflake())
        self.t_flake.blend_mode = pygame.BLENDMODE_ADD
        self.t_trophy_big = mk(dg.art_trophy(512, gold=False))
        self.t_power = {k: mk(dg.art_power(k)) for k in POWERS}
        self.t_power3d = {}                              # ikony mocy jako kolyszace sie modele 3D
        for k, srf in d3.load_power_sheets(POWERS).items():
            tx_ = Texture.from_surface(self.r, srf)
            tx_.blend_mode = pygame.BLENDMODE_BLEND
            self.t_power3d[k] = tx_
        self.t_coin = mk(dg.art_coin_sheet(96, COIN_FRAMES))
        for t in [self.t_chain, self.t_trophy, self.t_trophy_off, self.t_trophy_plat, self.t_trophy_big,
                  self.t_link, self.t_padlock, self.t_wing, self.t_wspots, self.t_bbody, self.t_crack, self.t_mount,
                  self.t_mount2, self.t_frost, self.t_flake] + \
                list(self.t_power.values()):
            t.blend_mode = pygame.BLENDMODE_BLEND
        self.t_caustic = mk(dg.art_caustic())
        self.t_caustic.blend_mode = pygame.BLENDMODE_ADD
        self.t_ice = mk(dg.art_ice())
        self.t_ice.blend_mode = pygame.BLENDMODE_BLEND
        self.t_shadow = mk(dg.art_shadow())
        self.t_smoke = mk(dg.art_smoke())
        white = pygame.Surface((8, 8), pygame.SRCALPHA)
        white.fill((255, 255, 255, 255))
        self.t_white = mk(white)
        sh = pygame.Surface((128, 128), pygame.SRCALPHA)  # miekki cien: rozmyty zaokraglony prostokat
        pygame.draw.rect(sh, (0, 0, 0, 200), (23, 23, 82, 82), border_radius=16)
        sh = pygame.transform.gaussian_blur(sh, 9)
        self.t_pshadow = mk(sh)
        self.t_pshadow.blend_mode = pygame.BLENDMODE_BLEND
        self.t_add = mk(white)
        self.t_add.blend_mode = pygame.BLENDMODE_ADD
        v = (np.arange(64, dtype=np.float32) + 0.5) / 64 * 2 - 1        # przekroj pioruna: miekki brzeg, jasny srodek
        prof = np.clip(np.exp(-(v * 2.3) ** 2) * 0.75 + np.exp(-(v * 7) ** 2) * 0.6, 0, 1)
        arr = np.zeros((64, 4, 4), np.uint8)
        arr[..., :3] = 255
        arr[..., 3] = (prof[:, None] * 255).astype(np.uint8)
        self.t_bolt = mk(dg.rgba_surface(arr))
        self.t_bolt.blend_mode = pygame.BLENDMODE_ADD
        tile = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.rect(tile, (255, 255, 255, 255), (0, 0, 64, 64), border_radius=10)
        pygame.draw.rect(tile, (180, 180, 180, 255), (3, 3, 58, 58), width=2, border_radius=9)
        self.t_tile = mk(tile)
        for t in (self.t_shadow, self.t_smoke, self.t_white, self.t_tile):
            t.blend_mode = pygame.BLENDMODE_BLEND

    def background(self, theme):
        tex = self.bg_cache.get(theme)
        if tex is None:
            surf = dg.load_nebula(theme, THEMES[theme])     # szczegolowa mglawica (z dysku albo generowana raz)
            tex = self.bg_cache[theme] = Texture.from_surface(self.r, surf)
        return tex

    # --- tekst ---------------------------------------------------------------
    def font(self, px):
        px = max(8, int(px))
        f = self.fonts.get(px)
        if f is None:
            for path in FONT_FILES:
                if os.path.exists(path):
                    f = pygame.font.Font(path, px)
                    break
            else:
                f = pygame.font.Font(None, int(px * 1.3))
            self.fonts[px] = f
        return f

    @staticmethod
    def qpx(px):
        """Rozmiar czcionki zaokraglony do stopni co 6% (reszte robi skalowanie tekstury)."""
        px = max(8.0, float(px))
        return max(8, int(round(1.06 ** round(math.log(px) / math.log(1.06)))))

    def text_tex(self, s, px):
        """Biala tekstura napisu (kolor nadajemy modulacja)."""
        key = (s, max(8, int(px)))
        tex = self.tcache.get(key)
        if tex is None:
            if len(self.tcache) > 3000:                  # usuwamy najstarsza polowe
                for k in list(self.tcache)[:1500]:
                    del self.tcache[k]
            tex = self.tcache[key] = Texture.from_surface(self.r, self.font(px).render(s, True, (255, 255, 255)))
        return tex

    def text(self, s, x, y, px, color=(255, 255, 255), anchor='center', alpha=255, scale=1.0, shadow=True, depth=0,
             maxw=None):
        if not s:
            return 0
        q = self.qpx(px)                                 # rozmiar z puli - bez renderowania co klatke
        tex = self.text_tex(s, q)
        scale *= px / q
        if maxw and tex.width * scale > maxw:            # dluzsze tlumaczenia - zmniejszamy napis
            k = maxw / (tex.width * scale)
            scale *= k
            px *= k
        w, h = tex.width * scale, tex.height * scale
        if anchor == 'center':
            x -= w / 2
        elif anchor == 'right':
            x -= w
        y -= h / 2
        if shadow:
            o = max(2, px * 0.06)
            tex.color, tex.alpha = (0, 0, 0), int(alpha * 0.55)
            tex.draw(dstrect=(int(x + o), int(y + o), int(w), int(h)))
        for i in range(depth, 0, -1):                    # plaska wytloczka
            k = 0.3 + 0.25 * (1 - i / depth)
            tex.color = tuple(int(c * k) for c in color)
            tex.alpha = int(alpha)
            tex.draw(dstrect=(int(x + i * px * 0.012), int(y + i * px * 0.018), int(w), int(h)))
        tex.color, tex.alpha = color, int(alpha)
        tex.draw(dstrect=(int(x), int(y), int(w), int(h)))
        return w

    def wavy(self, s, x, y, px, color, anchor='left', amp=None, depth=0):
        """Napis z liter kolysanych fala (etykiety panelu gry)."""
        q = self.qpx(px)
        f = self.font(q)
        widths = [f.size(ch)[0] * px / q for ch in s]
        tw = sum(widths)
        x0 = x - tw / 2 if anchor == 'center' else x - tw if anchor == 'right' else x
        amp = px * 0.12 if amp is None else amp
        for i, ch in enumerate(s):
            if ch != ' ':
                dy = math.sin(self.t * 3 + i * 0.7 + x * 0.01) * amp
                self.text(ch, x0 + widths[i] / 2, y + dy, px, color, depth=depth)
            x0 += widths[i]
        return tw

    def rainbow(self, s, cx, y, px, wave=0.0, depth=5, alpha=255):
        widths = [self.font(px).size(ch)[0] for ch in s]
        x = cx - sum(widths) / 2
        for i, ch in enumerate(s):
            dy = math.sin(self.t * 2.5 + i * 0.55) * wave
            if ch != ' ':
                self.text(ch, x + widths[i] / 2, y + dy, px, GEM_UI[i % KINDS], depth=depth, alpha=alpha)
            x += widths[i]

    def text3d(self, s, cx, cy, z, px, colors, yaw=0.0, pitch=0.0, alpha=255, depth=12,
               letter_yaw=None, letter_off=None, maxw=None):
        """Napis z przestrzennych liter (wytloczenie w glab) w perspektywie interfejsu."""
        if alpha <= 0:
            return
        widths = [self.font(px).size(ch)[0] for ch in s]
        if maxw and sum(widths) > maxw:                  # dluzsze tlumaczenia - mniejsze litery
            px = self.qpx(px * maxw / sum(widths) * 0.97)
            widths = [self.font(px).size(ch)[0] for ch in s]
        x = -sum(widths) / 2
        step = px * 0.022
        for i, ch in enumerate(s):
            w = widths[i]
            lx = x + w / 2
            x += w
            if ch == ' ':
                continue
            tex = self.text_tex(ch, px)
            tw, th = tex.width, tex.height
            ly = letter_yaw(i) if letter_yaw else 0.0
            ox, oy, oz = letter_off(i) if letter_off else (0.0, 0.0, 0.0)
            col = colors[i % len(colors)]

            def corner(u, v, d):
                a, b, c = rot3((u - 0.5) * tw, (v - 0.5) * th, d, ly, 0.0)
                a, b, c = rot3(a + lx + ox, b + oy, c + oz, yaw, pitch)
                return self.uproj(a + cx, b + cy, c + z)

            layers = list(range(depth, 0, -1))
            order = layers + [0] if math.cos(ly + yaw) > 0 else [0] + layers[::-1]
            for j in order:
                q = [corner(u, v, j * step) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
                if None in q:
                    break
                if j == 0:
                    c = col
                else:
                    k = 0.22 + 0.33 * (1 - j / depth)
                    c = (int(col[0] * k), int(col[1] * k), int(col[2] * k))
                tex.color, tex.alpha = c, max(0, min(255, int(alpha)))
                tex.draw_quad(q[0][:2], q[1][:2], q[2][:2], q[3][:2])

    # --- rysowanie bazowe -------------------------------------------------
    def uproj(self, x, y, z):
        """Perspektywa interfejsu: z > 0 w glab ekranu (piksele)."""
        d = self.uF + z
        if d < 20:
            return None
        k = self.uF / d
        return self.ow / 2 + (x - self.ow / 2) * k, self.oh / 2 + (y - self.oh / 2) * k, k

    def plane(self, tex, corner, proj, n, mod):
        """Prostokat w 3D podzielony na n x n kawalkow (poprawna perspektywa tekstury)."""
        pts = []
        for j in range(n + 1):
            row = []
            for i in range(n + 1):
                p = proj(*corner(i / n, j / n))
                if p is None:
                    return
                row.append(p[:2])
            pts.append(row)
        for j in range(n):
            v0, v1 = j / n, (j + 1) / n
            for i in range(n):
                u0, u1 = i / n, (i + 1) / n
                tex.draw_quad(pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i],
                              (u0, v0), (u1, v0), (u1, v1), (u0, v1), mod, mod, mod, mod)

    def add(self, tex, cx, cy, size, color, alpha, angle=0.0):
        s = int(size)
        if s < 1 or alpha <= 0:
            return
        tex.color = color
        tex.alpha = min(255, int(alpha))
        tex.draw(dstrect=(int(cx - s / 2), int(cy - s / 2), s, s), angle=angle)

    def bill(self, tex, x, y, z, size, color, alpha, angle=0.0):
        """Obrazek zwrocony do kamery w punkcie swiata."""
        p = self.cam.project(x, y, z)
        if p:
            self.add(tex, p[0], p[1], size * p[2], color, alpha, angle)

    def flat(self, tex, x, y, z, size, color, alpha, ang=0.0):
        """Obrazek lezacy na plaszczyznie planszy."""
        if alpha <= 0:
            return
        h = size / 2
        ca, sa = math.cos(ang) * h, math.sin(ang) * h
        pts = []
        for cx, cy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = self.cam.project(x + cx * ca - cy * sa, y + cx * sa + cy * ca, z)
            if p is None:
                return
            pts.append(p[:2])
        tex.color, tex.alpha = color, min(255, int(alpha))
        tex.draw_quad(pts[0], pts[1], pts[2], pts[3])

    def quad3(self, tex, pts3, mods, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        q = [self.cam.project(*p) for p in pts3]
        if None in q:
            return
        tex.color, tex.alpha = (255, 255, 255), 255
        tex.draw_quad(q[0][:2], q[1][:2], q[2][:2], q[3][:2], uv[0], uv[1], uv[2], uv[3],
                      mods[0], mods[1], mods[2], mods[3])

    def rounded(self, w, h, fill, border=None, radius=None):
        w, h = max(2, int(w)), max(2, int(h))
        key = (w, h, fill, border, radius)
        tex = self.rcache.get(key)
        if tex is None:
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            rad = int(radius if radius is not None else min(w, h) * 0.25)
            pygame.draw.rect(surf, fill, (0, 0, w, h), border_radius=rad)
            if border:
                pygame.draw.rect(surf, border, (0, 0, w, h), width=max(2, int(self.u * 3)), border_radius=rad)
            tex = self.rcache[key] = Texture.from_surface(self.r, surf)
        return tex

    def card(self, w, h):
        """Tlo karty interfejsu w stylu planszy: zlota, fazowana rama 3D, ciemne wnetrze z plynaca plazma."""
        u = self.u
        glass = bool(self.__dict__.get('demo_on')) and self.screen not in ('game', 'learn')
        key = ('card2', int(w), int(h), glass)
        tex = self.rcache.get(key)
        rad = int(46 * u)
        fw = max(6, int(15 * u))                         # szerokosc zlotej ramy
        if tex is None:
            W, H = int(w), int(h)
            surf = pygame.Surface((W, H), pygame.SRCALPHA)
            gold = [(255, 236, 170), (238, 196, 112), (176, 122, 58), (120, 78, 32)]

            def lerp(c1, c2, k):
                return tuple(int(a_ + (b_ - a_) * k) for a_, b_ in zip(c1, c2))
            for i in range(H):                           # rama: zloto jasne u gory, ciemne na dole
                k = i / max(1, H - 1)
                c = lerp(gold[0], gold[1], k * 2) if k < 0.5 else lerp(gold[1], gold[2], (k - 0.5) * 2)
                pygame.draw.line(surf, c + (255,), (0, i), (W, i))
            pygame.draw.rect(surf, (255, 250, 220, 255), (0, 0, W, H), width=max(1, int(2.5 * u)), border_radius=rad)
            # faza: wewnetrzna krawedz ramy ciemniejsza (rama opada do wnetrza)
            pygame.draw.rect(surf, gold[3] + (255,), (fw - max(2, int(4 * u)), fw - max(2, int(4 * u)),
                             W - 2 * fw + 2 * max(2, int(4 * u)), H - 2 * fw + 2 * max(2, int(4 * u))),
                             border_radius=max(1, rad - fw + 4))
            inner = pygame.Surface((W - 2 * fw, H - 2 * fw), pygame.SRCALPHA)
            iw, ih = inner.get_size()
            al = (115, 145) if glass else (250, 252)
            for i in range(ih):                          # wnetrze: ciemne jak podklad planszy
                k = i / max(1, ih - 1)
                inner.fill((int(20 - 12 * k), int(14 - 8 * k), int(44 - 24 * k), int(al[0] + (al[1] - al[0]) * k)),
                           (0, i, iw, 1))
            m = pygame.Surface((iw, ih), pygame.SRCALPHA)
            pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, iw, ih), border_radius=max(1, rad - fw))
            inner.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            hole = pygame.Surface((iw, ih), pygame.SRCALPHA)
            pygame.draw.rect(hole, (0, 0, 0, 255), (0, 0, iw, ih), border_radius=max(1, rad - fw))
            surf.blit(hole, (fw, fw), special_flags=pygame.BLEND_RGBA_SUB)   # wyciecie na wnetrze
            surf.blit(inner, (fw, fw))
            # wewnetrzny cien pod rama
            pygame.draw.rect(surf, (0, 0, 0, 120), (fw, fw, iw, ih), width=max(2, int(6 * u)),
                             border_radius=max(1, rad - fw))
            pygame.draw.rect(surf, (255, 220, 150, 60), (fw + int(8 * u), fw + int(8 * u), iw - int(16 * u),
                             ih - int(16 * u)), width=1, border_radius=max(1, rad - fw - int(8 * u)))
            mask = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, W, H), border_radius=rad)
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            tex = self.rcache[key] = Texture.from_surface(self.r, surf)
        tex.draw(dstrect=(0, 0, int(w), int(h)))
        # plynaca plazma we wnetrzu (jak pod kamieniami na planszy)
        ins = fw + rad * 0.35
        pl = self.t_plasma
        acc = THEMES[self.theme][2]
        for j, (sx_, sy_, win, col, amp) in enumerate(((0.017, 0.029, 0.45, acc, 0.55),
                                                       (-0.023, 0.013, 0.32, (255, 220, 160), 0.22))):
            ox, oy = (self.t * sx_) % (1 - win), (self.t * sy_) % (1 - win)
            pl.color = tuple(int(c * amp * (0.8 + 0.3 * self.pulse)) for c in col)
            pl.alpha = 255
            pw, ph_ = pl.width, pl.height
            pl.draw(srcrect=(ox * pw, oy * ph_, win * pw, win * ph_ * h / max(1, w)),
                    dstrect=(int(ins), int(ins), int(w - 2 * ins), int(h - 2 * ins)))
        if self.cur:
            self.cur.has_bg = True
        self.card_fx(w, h)

    def stag(self, i, delay=0.35, step=0.07, dur=0.45):
        """Postep wejscia i-tego elementu tablicy (elementy wjezdzaja po kolei)."""
        return ease((self.screen_t - delay - i * step) / dur)

    def row_fx(self, x, y, w, h, i, medal=None):
        """Tlo wiersza tablicy: przebiegajacy polysk, a dla podium zlota/srebrna/brazowa poswiata."""
        u, t = self.u, self.t
        if medal is not None:
            col = ((255, 200, 70), (210, 220, 245), (230, 140, 70))[medal]
            pz = 0.5 + 0.5 * math.sin(t * 2.5 + i)
            self.rounded(w, h, col + (int(30 + 35 * pz),), col + (int(90 + 80 * pz),), radius=h * 0.4).draw(
                dstrect=(int(x), int(y), int(w), int(h)))
        k = ((t * 0.22 + i * 0.13) % 1.0) * 2.2
        if k < 1:
            sx = x + k * w
            self.seg(self.t_beam, sx - h * 0.35, y + h * 0.95, sx + h * 0.35, y + h * 0.05, h * 0.5, (255, 255, 255),
                     45 * math.sin(math.pi * k))

    def card_fx(self, w, h):
        """Zywa karta: dryfujace plamy mglawicy, dwa swiatla biegnace po ramce i polysk przecinajacy szklo."""
        u, t = self.u, self.t
        ph = (w * 0.0137 + h * 0.0071) % 1.0
        for i in range(2):                               # mglawica wewnatrz
            a = t * (0.13 + 0.05 * i) + ph * 6 + i * 2.5
            self.add(self.t_glow, w * (0.5 + 0.32 * math.sin(a)), h * (0.5 + 0.32 * math.cos(a * 1.3)),
                     min(w, h) * 0.9, THEMES[self.theme][2], 26 + 10 * self.pulse)
        per = 2 * (w + h)
        for k in range(2):                               # swiatla na ramce
            d = ((t * 0.09 + ph + k * 0.5) % 1.0) * per
            if d < w:
                x, y = d, 0
            elif d < w + h:
                x, y = w, d - w
            elif d < 2 * w + h:
                x, y = w - (d - w - h), h
            else:
                x, y = 0, h - (d - 2 * w - h)
            self.add(self.t_glow, x, y, 90 * u, (255, 220, 140), 200)
            self.add(self.t_star, x, y, 60 * u, (255, 255, 255), 230, t * 120)
        if self.screen != 'game':                         # tablice menu: unoszace sie swietliki
            for i in range(14):
                hs = (i * 0.618 + ph) % 1.0
                k = (t * (0.05 + 0.04 * hs) + hs * 3.7) % 1.0
                x = w * (0.06 + 0.88 * ((hs * 7.3) % 1.0)) + math.sin(t * 1.3 + i) * 12 * u
                y = h * (1.0 - k)
                a = math.sin(math.pi * k)
                col = GEM_UI[i % KINDS]
                self.add(self.t_glow, x, y, 34 * u * (0.6 + 0.4 * a), col, 170 * a)
                if i % 3 == 0:
                    self.add(self.t_star, x, y, 30 * u * a, (255, 255, 255), 200 * a, t * 90 + i * 40)
        k = ((t + ph * 7) % 6.0) / 1.4                   # polysk co kilka sekund
        if k < 1:
            x = -0.3 * w + k * 1.6 * w
            self.seg(self.t_beam, x - h * 0.25, h + 10, x + h * 0.25, -10, 110 * u, (255, 255, 255),
                     55 * math.sin(math.pi * k))

    def soft_shadow(self, x, y, w, h, alpha=120):
        """Miekki cien pod prostokatem (przesuniety lekko w dol i w prawo)."""
        u = self.u
        dw, dh = w / 0.64, h / 0.64                       # wnetrze tekstury cienia zajmuje 64%
        ts = self.t_pshadow
        ts.color, ts.alpha = (255, 255, 255), int(alpha)
        ts.draw(dstrect=(int(x - 0.18 * dw + 4 * u), int(y - 0.18 * dh + 7 * u), int(dw), int(dh)))

    def facet(self, w, h, col, rad, hover=False, rim=(196, 160, 102)):
        """Oszlifowany kamien: jasna faza u gory, ciemna u dolu, boczne fasety, lsniacy blat i zloty rant."""
        W, H = max(4, int(w)), max(4, int(h))
        key = ('facet2', W, H, col, int(rad), hover, rim)
        tex = self.rcache.get(key)
        if tex is None:
            if hover:
                col = tuple(min(255, int(v * 1.25 + 25)) for v in col)

            def mix(c, k, to=(255, 255, 255)):
                return tuple(int(a_ + (b_ - a_) * k) for a_, b_ in zip(c, to))
            dark = mix(col, 0.55, (0, 0, 0))
            surf = pygame.Surface((W, H), pygame.SRCALPHA)
            b = max(3, int(min(W, H) * 0.16))
            pygame.draw.polygon(surf, mix(col, 0.5), [(0, 0), (W, 0), (W - b, b), (b, b)])
            pygame.draw.polygon(surf, dark, [(0, H), (W, H), (W - b, H - b), (b, H - b)])
            pygame.draw.polygon(surf, mix(col, 0.22), [(0, 0), (b, b), (b, H - b), (0, H)])
            pygame.draw.polygon(surf, mix(col, 0.35, (0, 0, 0)), [(W, 0), (W - b, b), (W - b, H - b), (W, H)])
            for i in range(b, H - b):                    # blat: lekki gradient
                k = (i - b) / max(1, H - 2 * b)
                surf.fill(mix(mix(col, 0.18), k * 0.4, (0, 0, 0)) + (255,), (b, i, W - 2 * b, 1))
            sh = pygame.Surface((W, H), pygame.SRCALPHA)  # skosny odblask na blacie
            pygame.draw.polygon(sh, (255, 255, 255, 46), [(b, b), (b + (W - 2 * b) * 0.45, b),
                                                          (b + (W - 2 * b) * 0.25, H - b), (b, H - b)])
            surf.blit(sh, (0, 0))
            ln = mix(col, 0.7) + (150,)
            for p0, p1 in (((0, 0), (b, b)), ((W, 0), (W - b, b)), ((0, H), (b, H - b)), ((W, H), (W - b, H - b))):
                pygame.draw.line(surf, ln, p0, p1, 1)
            pygame.draw.rect(surf, mix(col, 0.6) + (170,), (b, b, W - 2 * b, H - 2 * b), width=1)
            mask = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, W, H), border_radius=int(rad))
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            rw = max(1, int(min(W, H) * 0.018))          # cienki, przygaszony rant
            pygame.draw.rect(surf, (rim if not hover else (255, 232, 170)) + (200 if not hover else 255,), (0, 0, W, H),
                             width=rw, border_radius=int(rad))
            pygame.draw.rect(surf, (90, 60, 25, 200), (rw, rw, W - 2 * rw, H - 2 * rw), width=1,
                             border_radius=max(1, int(rad) - rw))
            tex = self.rcache[key] = Texture.from_surface(self.r, surf)
        tex.color, tex.alpha = (255, 255, 255), 255
        return tex

    def button(self, label, x, y, w, h, action, px=None, primary=False, bid=None):
        p = self.cur
        m = p.mouse if p else None
        hover = m is not None and x <= m[0] < x + w and y <= m[1] < y + h
        self.soft_shadow(x, y, w, h, 110)
        if hover:
            self.hover_now = bid or (id(p), label)
        base = (196, 140, 52) if primary else (30, 26, 66)       # glowny: zloto jak rama, zwykly: ciemny granat
        self.facet(w, h, base, h * 0.3, hover).draw(dstrect=(int(x), int(y), int(w), int(h)))
        ph = ((x * 0.013 + y * 0.029) % 1.0)
        k = ((self.t * 0.33 + ph) % 1.0) * 3.0           # swietlna smuga przebiega po przycisku
        if k < 1 and w > h:
            sx = x + h * 0.3 + k * (w - h * 0.6)
            self.seg(self.t_beam, sx - h * 0.18, y + h * 0.88, sx + h * 0.18, y + h * 0.12, h * 0.28,
                     (255, 255, 255), 70 * math.sin(math.pi * k))
        if primary:                                      # oddychajaca poswiata glownych przyciskow
            br = 0.5 + 0.5 * math.sin(self.t * 2.2 + ph * 6)
            self.add(self.t_glow, x + w / 2, y + h / 2, w * 0.9, (255, 200, 110), 25 + 30 * br)
        if hover:
            for i in range(2):
                a = self.t * 3 + i * math.pi
                self.add(self.t_star, x + w / 2 + math.cos(a) * w * 0.46, y + h / 2 + math.sin(a) * h * 0.42,
                         h * 0.5, (255, 240, 180), 230, self.t * 200)
        self.text(label, x + w / 2, y + h / 2, px or h * 0.42, maxw=w - h * 0.5)
        if p:
            p.buttons.append(((x, y, w, h), action))

    def hot(self, x, y, w, h, action, bid):
        """Klikalny obszar w biezacym panelu (bez rysowania przycisku)."""
        p = self.cur
        m = p.mouse if p else None
        if m is not None and x <= m[0] < x + w and y <= m[1] < y + h:
            self.hover_now = bid
        if p:
            p.buttons.append(((x, y, w, h), action))
        return m is not None and x <= m[0] < x + w and y <= m[1] < y + h

    def bar(self, x, y, w, h, frac, color, ghost=None):
        self.rounded(w, h, (8, 6, 22, 240), (226, 182, 104, 255), radius=h / 2).draw(        # zlota oprawa
            dstrect=(int(x), int(y), int(w), int(h)))
        self.rounded(w - 4, h * 0.45, (0, 0, 0, 90), radius=h * 0.22).draw(                 # cien w korycie
            dstrect=(int(x + 2), int(y + 2), int(w - 4), int(h * 0.45)))
        frac = max(0.0, min(1.0, frac))
        ins = h * 0.18
        ih = h - 2 * ins
        if ghost is not None and ghost > frac:           # jasny cien ubytku (np. zycie bossa)
            gw = max(ih, (w - 2 * ins) * min(1.0, ghost))
            self.rounded(gw, ih, (255, 255, 255, 200), radius=ih / 2).draw(
                dstrect=(int(x + ins), int(y + ins), int(gw), int(ih)))
        if frac > 0:
            fw = max(ih, (w - 2 * ins) * frac)
            self.rounded(fw, ih, color + (255,), radius=ih / 2).draw(
                dstrect=(int(x + ins), int(y + ins), int(fw), int(ih)))
            self.rounded(fw, ih * 0.4, (255, 255, 255, 70), radius=ih * 0.2).draw(
                dstrect=(int(x + ins), int(y + ins), int(fw), int(ih * 0.4)))
            sx = x + ins + (self.t * 0.5 % 1.0) * fw
            self.add(self.t_glow, sx, y + h / 2, h * 1.6, (255, 255, 255), 90)
            step = ih * 1.6                              # pasy przesuwajace sie w wypelnieniu
            off = (self.t * ih * 2.2) % step
            xx = x + ins + off - step
            while xx < x + ins + fw - ih * 0.6:
                if xx > x + ins:
                    self.seg(self.t_beam, xx, y + ins + ih * 0.95, xx + ih * 0.5, y + ins + ih * 0.05, ih * 0.32,
                             (255, 255, 255), 38)
                xx += step
            tx = x + ins + fw - ih * 0.4                 # iskra na czubku
            tw = 0.6 + 0.4 * math.sin(self.t * 7 + x)
            self.add(self.t_glow, tx, y + h / 2, h * 2.2 * tw, color, 200)
            self.add(self.t_star, tx, y + h / 2, h * 1.7 * tw, (255, 255, 255), 240, self.t * 150)

    def draw_loading(self, frac, label=None):
        pygame.event.pump()
        self.music.play('menu')                          # muzyka gra juz podczas ladowania
        self.music.update(0.02, False)
        self.update_size()
        r = self.r
        r.draw_color = (14, 10, 26, 255)
        r.clear()
        u = self.u
        if self.__dict__.get('logo_t0') is not None:    # czolowka - dopiero po wczytaniu, wiec bez przycinek
            lt = time.time() - self.logo_t0
            self.draw_studio_logo(lt * 0.6, self.__dict__.get('logo_fade', 1.0))
        else:                                            # wczytywanie: tylko cienki pasek i komunikat
            if not hasattr(self, 'load_seed'):          # zabawne komunikaty zmieniaja sie co chwile (od losowego)
                self.load_seed = random.randrange(len(LOADING_MSGS))
            msg = LOADING_MSGS[(int(time.time() / 1.8) + self.load_seed) % len(LOADING_MSGS)]
            self.text(tr(msg), self.ow / 2, self.oh * 0.5 - 28 * u, 24 * u, (150, 140, 175))
            bw = 360 * u
            self.bar((self.ow - bw) / 2, self.oh * 0.5, bw, 10 * u, frac, (255, 140, 50))
        r.present()

    def studio_logo_tex(self):
        """Czesci znaku studia (trzy pasy, liscie) i napis z plikow SVG - w rozmiarze okna, wiec zawsze ostre."""
        mh = int(self.oh * 0.36)
        tex = self.__dict__.get('logo_tex')
        if tex is not None and (not tex or abs(tex['h'] - mh) < 4):
            return tex
        try:
            d = os.path.join(os.path.dirname(dg.GEM_DIR), "logo")
            mw = int(mh * 160 / 310)
            tex = {'h': mh, 'w': mw}
            for n in ('b0', 'b1', 'b2', 'lv'):
                tex[n] = Texture.from_surface(self.r, pygame.image.load_sized_svg(os.path.join(d, f'mark_{n}.svg'),
                                                                                 (mw, mh)))
            ww = int(min(self.ow * 0.5, self.oh * 0.95))
            tex['word'] = Texture.from_surface(self.r, pygame.image.load_sized_svg(os.path.join(d, 'wordmark.svg'),
                                                                                  (ww, int(ww * 0.15))))
            for k_, t_ in tex.items():
                if k_ not in ('h', 'w'):
                    t_.blend_mode = pygame.BLENDMODE_BLEND
        except Exception:
            tex = False
        self.logo_tex = tex
        return tex

    def draw_mark(self, tx, cx, cy, sc, lt, alpha):
        """Znak studia; lt - czas animacji wejscia (pasy wsuwaja sie od dolu, liscie wyrastaja)."""
        mw, mh = tx['w'] * sc, tx['h'] * sc
        x0, y0 = cx - mw / 2, cy - mh / 2
        for i, n in enumerate(('b0', 'b1', 'b2')):
            k = ease(min(1.0, max(0.0, (lt - 0.15 - i * 0.18) / 0.55)))
            t_ = tx[n]
            t_.alpha = int(alpha * k)
            t_.draw(dstrect=(int(x0), int(y0 + (1 - k) * mh * 0.12), int(mw), int(mh)))
        k = min(1.0, max(0.0, (lt - 0.85) / 0.45))
        if k > 0:                                        # liscie: rosna od podstawy (z lekkim odbiciem)
            g = 1 - (1 - k) ** 3 + 0.08 * math.sin(k * math.pi)
            base = y0 + mh * (90 / 310)                  # gorna krawedz marchewki w ukladzie SVG
            lv = tx['lv']
            lv.alpha = int(alpha * min(1.0, k * 2))
            lv.draw(srcrect=(0, 0, lv.width, int(lv.height * 90 / 310)),
                    dstrect=(int(x0), int(base - mh * (90 / 310) * g), int(mw), int(mh * (90 / 310) * g)))

    def draw_studio_logo(self, lt, fade):
        """Czolowka studia: pasy znaku wsuwaja sie kolejno, wyrastaja liscie, napis rozsuwa sie i przechodzi blysk."""
        tx = self.studio_logo_tex()
        if not tx:
            return
        u = self.u
        cx, cy = self.ow / 2, self.oh * 0.36
        glow = getattr(self, 't_glow', None)
        if glow is not None:                             # cieple swiatlo za znakiem
            self.add(glow, cx, cy, tx['h'] * 1.6, (255, 110, 30), 60 * ease(min(1.0, lt / 1.2)) * fade)
        self.draw_mark(tx, cx, cy, 1.0, lt, 255 * fade)
        wt = lt - 1.25
        if wt > 0:                                       # napis: wylania sie i lekko rozsuwa
            e = ease(min(1.0, wt / 0.9))
            wd = tx['word']
            sx = 0.94 + 0.06 * e
            w, h = wd.width * sx, wd.height
            wy = cy + tx['h'] * 0.5 + 40 * u
            wd.alpha = int(255 * e * fade)
            wd.draw(dstrect=(int(cx - w / 2), int(wy), int(w), int(h)))
            k = (lt - 2.0) / 0.9                         # blysk swiatla przez znak i napis
            if 0 < k < 1 and getattr(self, 't_beam', None) is not None:
                bx = cx - w * 0.6 + w * 1.2 * k
                self.seg(self.t_beam, bx - 60 * u, wy + h + 30 * u, bx + 60 * u, cy - tx['h'] * 0.5, 70 * u,
                         (255, 240, 225), 55 * math.sin(math.pi * k) * fade)

    # --- czolowka BLUEROOT w stylu Bilarda: trzy diamenty spadaja, zderzaja sie i zamieniaja w znak studia ---
    def bi_mark(self, blue, mh):
        """Znak BLUEROOT (pasy + liscie) jako powierzchnia o wysokosci mh px (rysowana w 2x i zmniejszana)."""
        pal = [(90, 174, 255), (58, 141, 245), (31, 102, 219)] if blue else [(255, 148, 51), (255, 122, 34), (240, 90, 20)]
        k = mh / 286.0 * 2
        W, H = int(130 * k), int(286 * k)
        big = pygame.Surface((W, H), pygame.SRCALPHA)
        X, Y = lambda x: 65 * k + x * k, lambda y: (y + 74) * k
        for d, y0, h in ((-28, -60, 50), (0, -72, 62), (28, -60, 50)):
            pts, a = [], math.radians(d)
            ca, sa = math.cos(a), math.sin(a)
            arcs = [(0, y0 + 6, math.pi, 2 * math.pi), (0, y0 + h - 6, 0, math.pi)]
            for cx_, cy_, a0, a1 in arcs:
                for i in range(13):
                    t = a0 + (a1 - a0) * i / 12
                    px_, py_ = cx_ + 6 * math.cos(t), cy_ + 6 * math.sin(t)
                    pts.append((X(px_ * ca - py_ * sa), Y(px_ * sa + py_ * ca)))
            pygame.draw.polygon(big, (52, 194, 107), pts)
        bands = (((-60, 0), (60, 0), (42.29, 62), (-42.29, 62)), ((-39.71, 71), (39.71, 71), (24, 126), (-24, 126)),
                 ((-21.43, 135), (21.43, 135), (0, 210)))
        for i, b in enumerate(bands):
            pygame.draw.polygon(big, pal[i], [(X(x), Y(y)) for x, y in b])
        return pygame.transform.smoothscale(big, (W // 2, H // 2))

    def bi_tex(self, surf):
        t = Texture.from_surface(self.r, surf)
        t.blend_mode = pygame.BLENDMODE_BLEND
        return t

    def add_wide(self, tex, cx, cy, w, h, color, alpha):
        if alpha <= 0:
            return
        tex.color = color
        tex.alpha = min(255, int(alpha))
        tex.draw(dstrect=(int(cx - w / 2), int(cy - h / 2), int(w), int(h)))

    def blueroot_intro(self, total=12.05):
        r = self.r
        d = os.path.join(os.path.dirname(dg.GEM_DIR), "logo")
        try:
            sig = pygame.image.load(os.path.join(d, 'podpis_sig.png'))
            stu = pygame.image.load(os.path.join(d, 'podpis_studio.png'))
            tm = pygame.image.load(os.path.join(d, 'podpis_time.png'))
            track = json.load(open(os.path.join(d, 'podpis_pen.json')))['tip']
            import numpy as np
        except Exception:
            import traceback; traceback.print_exc()
            return self.studio_hold()
        self.update_size()
        ow, oh = self.ow, self.oh
        sw = min(ow, oh * 16 / 9)
        sigW = sw * 0.56
        sigH = sigW * 880 / 2400
        scx, scy = ow / 2, oh * 0.5 + (0.60 - 0.5) * sw * 9 / 16 * 0.0 + oh * 0.10
        SW, SH = 1200, 440
        a_img = pygame.transform.smoothscale(sig, (SW, SH))
        sigA = pygame.surfarray.array_alpha(a_img).T.astype(np.float32) / 255.0
        tmap = pygame.surfarray.array3d(pygame.transform.scale(tm, (SW, SH))).transpose(1, 0, 2).astype(np.float32)
        raw = tmap[..., 0] * 256 + tmap[..., 1]
        tt = np.where(raw >= 1, (raw - 500) / 65000.0, 1e9).astype(np.float32)
        yy = (np.arange(SH, dtype=np.float32) / SH)[:, None] * np.ones((1, SW), np.float32)
        xx = np.ones((SH, 1), np.float32) * (np.arange(SW, dtype=np.float32) / SW)[None, :]
        sm = np.clip((yy - 0.1) / 0.65, 0, 1); sm = sm * sm * (3 - 2 * sm)
        m1, m2 = np.array([0.62, 0.42, 0.10], np.float32), np.array([1.0, 0.86, 0.45], np.float32)
        metal = (m2[None, None, :] * (1 - sm[..., None]) + m1[None, None, :] * sm[..., None]) * (0.82 + 0.18 * np.sin(yy * 26 + xx * 5))[..., None]
        wetc = np.array([1.0, 0.88, 0.55], np.float32)
        sig_tex = Texture(r, (SW, SH), streaming=True); sig_tex.blend_mode = pygame.BLENDMODE_BLEND
        sig_tex.update(pygame.Surface((SW, SH), pygame.SRCALPHA))
        stu_tex = self.bi_tex(stu)

        gx = np.roll(sigA, -2, 1) - np.roll(sigA, 2, 1); gy = np.roll(sigA, -2, 0) - np.roll(sigA, 2, 0)
        nx_, ny_, nz_ = -gx * 1.4, gy * 1.4, np.full_like(gx, 0.55)
        nn_ = np.sqrt(nx_ * nx_ + ny_ * ny_ + nz_ * nz_)
        L1 = np.array([0.45, 0.55, 0.7]); L1 /= np.linalg.norm(L1); L2 = np.array([-0.5, -0.4, 0.75]); L2 /= np.linalg.norm(L2)
        d1 = np.clip((nx_ * L1[0] + ny_ * L1[1] + nz_ * L1[2]) / nn_, 0, 1); d2 = np.clip((nx_ * L2[0] + ny_ * L2[1] + nz_ * L2[2]) / nn_, 0, 1)
        metal = metal + (d1 ** 5 * 0.55 + d2 ** 8 * 0.25)[..., None]          # fazowane krawedzie i refleksy folii
        lo_t, lo_a = tt[::4, ::4], sigA[::4, ::4]
        LH, LW = lo_t.shape
        hc_x = (np.arange(SW, dtype=np.float32) / SW)[None, :, None]
        hc = np.array([1.0, 0.55, 0.12], np.float32)[None, None, :] * (1 - hc_x) + np.array([1.0, 0.85, 0.4], np.float32)[None, None, :] * hc_x

        def sig_frame(u, sweep=-2.0, hu=1.0):
            dd = u - tt
            vis = np.clip(dd / 0.006, 0, 1)
            wet = np.clip(1 - dd / 0.06, 0, 1)[..., None]
            col = metal * (1 - wet) + wetc * wet
            a_ink = sigA * vis
            if sweep > -1.5:                                                   # pochylony blysk po skonczeniu podpisu
                dsw = xx - sweep + 0.16 * (yy - 0.5)
                col = col + (np.exp(-dsw * dsw * 420) * 0.9)[..., None] * np.array([1.0, 0.85, 0.5], np.float32)
            prem = col * a_ink[..., None]
            A = a_ink
            if hu > 0:                                                         # swietlna poswiata wokol liter
                g = (np.clip((u - lo_t) / 0.006, 0, 1) * lo_a * 255).astype(np.uint8)
                gs = pygame.image.frombuffer(np.stack([g, g, g], -1).tobytes(), (LW, LH), 'RGB')
                t1 = pygame.transform.smoothscale(pygame.transform.smoothscale(gs, (max(2, LW // 2), max(2, LH // 2))), (LW, LH))
                t2 = pygame.transform.smoothscale(pygame.transform.smoothscale(gs, (max(2, LW // 6), max(2, LH // 6))), (LW, LH))
                hl = (pygame.surfarray.array3d(t1)[..., 0].T.astype(np.float32) * 0.55 + pygame.surfarray.array3d(t2)[..., 0].T.astype(np.float32) * 0.45) / 255
                hh = np.kron(np.clip(hl * 1.6, 0, 1), np.ones((4, 4), np.float32))[:SH, :SW] * hu
                prem = prem + hc * (hh * 1.5)[..., None] * 0.6
                A = np.clip(a_ink + hh * 0.9 * 0.6, 0, 1)
            out = np.empty((SH, SW, 4), np.uint8)
            out[..., :3] = np.clip(prem / np.maximum(A, 1e-3)[..., None] * 255, 0, 255)
            out[..., 3] = np.clip(A * 255, 0, 255)
            sig_tex.update(pygame.image.frombuffer(out.tobytes(), (SW, SH), 'RGBA'))

        ring = pygame.Surface((256, 256), pygame.SRCALPHA); pygame.draw.circle(ring, (255, 217, 138, 255), (128, 128), 124, 3)
        ring_tex = self.bi_tex(ring)
        twinkles = [(track[random.randrange(len(track))], random.uniform(0.0, 1.5), random.uniform(0.04, 0.12)) for _ in range(16)]

        mh = int(oh * 0.34)
        mk_o, mk_b = self.bi_mark(False, mh), self.bi_mark(True, mh)
        mw = mk_o.get_width()
        t_mo, t_mb = self.bi_tex(mk_o), self.bi_tex(mk_b)
        sm_ = pygame.transform.smoothscale(mk_b, (max(2, mw // 12), max(2, mh // 12)))
        t_bl = self.bi_tex(pygame.transform.smoothscale(sm_, (mw, mh)))
        sm_ = pygame.transform.smoothscale(mk_o, (max(2, mw // 12), max(2, mh // 12)))
        t_blo = self.bi_tex(pygame.transform.smoothscale(sm_, (mw, mh)))

        floor_y = oh * 0.64
        S = oh * 0.17
        R = S * 0.33
        wl, wr = ow / 2 - oh * 0.42, ow / 2 + oh * 0.42
        gems = [dict(kind=k, x=ow / 2 + x * oh, y=-y * S, vx=vx * oh, vy=0.0, rot=rr, spin=sp)
                for k, x, y, vx, rr, sp in ((0, -0.16, 1.0, 0.13, 0.0, 0.5), (3, 0.13, 3.3, -0.15, 0.3, -0.6), (5, 0.0, 5.8, 0.03, 0.6, 0.4))]
        grav = oh * 2.6
        dust = []
        shots = os.environ.get('DIAMENCIKI_INTRO_SHOTS')
        shot_at = [1.0, 2.0, 3.2, 5.5, 8.0, 10.5] if shots else []
        t_prev = time.time(); t0 = t_prev; T = 0.0; skip_t = None; acc = 0.0
        self.studio_logo_tex()
        while True:
            now = time.time(); dt = min(0.05, now - t_prev); t_prev = now
            T = now - t0
            for e in pygame.event.get():
                if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN) and skip_t is None:
                    skip_t = T
                elif e.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
            end = total if skip_t is None else min(total, skip_t + 0.5)
            if T >= end:
                break
            self.music.play('menu'); self.music.update(dt, False)
            self.update_size()
            # fizyka
            acc += dt
            while acc >= 1 / 180:
                acc -= 1 / 180
                h_ = 1 / 180
                for g in gems:
                    g['vy'] += grav * h_; g['x'] += g['vx'] * h_; g['y'] += g['vy'] * h_; g['rot'] += g['spin'] * h_
                    if g['y'] > floor_y - R:
                        g['y'] = floor_y - R
                        g['vy'] = -g['vy'] * 0.42 if abs(g['vy']) > oh * 0.25 else 0.0
                        g['vx'] *= 0.985; g['spin'] = g['vx'] / (2 * math.pi * R)
                    if g['x'] < wl + R: g['x'] = wl + R; g['vx'] = abs(g['vx']) * 0.6
                    if g['x'] > wr - R: g['x'] = wr - R; g['vx'] = -abs(g['vx']) * 0.6
                for i in range(len(gems)):
                    for j in range(i + 1, len(gems)):
                        a, b = gems[i], gems[j]
                        dx, dy = b['x'] - a['x'], b['y'] - a['y']
                        dist = math.hypot(dx, dy) or 1e-6
                        if dist < 2 * R:
                            nx, ny = dx / dist, dy / dist
                            pen = (2 * R - dist) / 2
                            a['x'] -= nx * pen; a['y'] -= ny * pen; b['x'] += nx * pen; b['y'] += ny * pen
                            vn = (b['vx'] - a['vx']) * nx + (b['vy'] - a['vy']) * ny
                            if vn < 0:
                                jn = -(1 + 0.55) * vn / 2
                                a['vx'] -= jn * nx; a['vy'] -= jn * ny; b['vx'] += jn * nx; b['vy'] += jn * ny
                                a['spin'] += 0.4 * ny; b['spin'] -= 0.4 * ny
            # rysowanie
            r.draw_color = (17, 20, 24, 255)
            r.clear()
            self.add(self.t_glow, ow / 2, oh * 0.5, oh * 1.9, (46, 134, 255), 42)
            def smooth(a_, b_): return max(0.0, min(1.0, (T - a_) / (b_ - a_)))
            def blit_gem(g, y, al, flip):
                f = int(round(g['rot'] * dg.FRAMES)) % dg.FRAMES
                rr, cc = divmod(f, dg.SHEET_COLS)
                tex = self.gem_tex[g['kind']]
                tex.alpha = max(0, min(255, int(al)))
                tex.draw(srcrect=(cc * dg.RES, rr * dg.RES, dg.RES, dg.RES),
                         dstrect=(int(g['x'] - S / 2), int(y - S / 2), int(S), int(S)), flip_y=flip)
            gk = 1 - smooth(2.45, 3.0)
            if gk > 0:
                for g in gems:
                    for off in (-5, 0, 5):
                        yy_ = 2 * floor_y - g['y']
                        tx_ = self.gem_tex[g['kind']]
                        tx_.alpha = int(255 * 0.12 * gk)
                        f = int(round(g['rot'] * dg.FRAMES)) % dg.FRAMES
                        rr, cc = divmod(f, dg.SHEET_COLS)
                        tx_.draw(srcrect=(cc * dg.RES, rr * dg.RES, dg.RES, dg.RES),
                                 dstrect=(int(g['x'] - S / 2 + off), int(yy_ - S / 2), int(S), int(S)), flip_y=True)
                for g in gems:
                    blit_gem(g, g['y'], 255 * gk, False)
            # znak: pomaranczowy -> niebieski, z odbiciem; rozmycie (gleb. ostrosci) przy napisie STUDIO
            ko = smooth(2.45, 3.15) * (1 - smooth(3.7, 4.6))
            kb = smooth(3.7, 4.6)
            dof = smooth(9.45, 11.05)
            mx, my = int(ow / 2 - mw / 2), int(floor_y - mh)
            for tex_, blur_, k_ in ((t_mo, t_blo, ko), (t_mb, t_bl, kb)):
                if k_ <= 0: continue
                blur_.alpha = int(255 * 0.30 * k_)
                blur_.draw(dstrect=(mx, int(floor_y), mw, mh), flip_y=True)
                tex_.alpha = int(255 * k_ * (1 - dof))
                tex_.draw(dstrect=(mx, my, mw, mh))
                if dof > 0:
                    blur_.alpha = int(255 * k_ * dof)
                    blur_.draw(dstrect=(mx, my, mw, mh))
            fl = math.sin(math.pi * smooth(3.5, 4.5))
            if fl > 0:
                self.add(self.t_glow, ow / 2, floor_y - mh * 0.5, oh * 1.2, (190, 220, 255), 90 * fl)
            # podpis (pisany piora) + odbicie
            wu = smooth(4.3, 9.5)
            if T >= 4.3:
                tw_ = (T - 9.5) if wu >= 1 else -1.0
                hu_ = min(1.0, wu * 4) * (1.0 if wu < 1 else 0.28 + 0.07 * math.sin(tw_ * 4) + 0.7 * max(0.0, 1 - tw_ / 1.0))
                sig_frame(1.1 if wu >= 1 else wu, (-0.2 + max(0.0, tw_) / 1.3 * 1.5) if wu >= 1 else -2.0, hu_)
                dst = (int(scx - sigW / 2), int(scy - sigH / 2), int(sigW), int(sigH))
                ry = scy + 0.30 * sigH
                for off in (-6, 0, 6):
                    sig_tex.alpha = int(255 * 0.17)
                    sig_tex.draw(dstrect=(dst[0], int(2 * ry - scy - sigH / 2) + off, dst[2], dst[3]), flip_y=True)
                sig_tex.alpha = 255
                sig_tex.draw(dstrect=dst)
                if 0 < wu < 1:
                    i_ = min(len(track) - 1, int(wu * (len(track) - 1)))
                    px_ = scx - sigW / 2 + track[i_][0] * sigW
                    py_ = scy - sigH / 2 + track[i_][1] * sigH
                    self.add(self.t_glow, px_, py_, oh * 0.09, (255, 190, 90), 255)
                    self.add(self.t_star, px_, py_, oh * 0.20, (255, 235, 170), 230 * (0.75 + 0.25 * math.sin(T * 40)), T * 120)
                    self.add_wide(self.t_glow, px_, py_, sigW * 0.9, sigH * 0.12, (255, 190, 90), 150)
                    for _ in range(max(1, int(260 * dt))):
                        dust.append([px_ + random.uniform(-3, 3), py_ + random.uniform(-3, 3), random.uniform(-25, 25), random.uniform(-10, 40), 1.0])
                if wu >= 1 and not getattr(self, '_bi_burst', False):
                    self._bi_burst = True
                    for _ in range(90):
                        dust.append([scx + random.uniform(-0.45, 0.45) * sigW, scy, random.uniform(-90, 90), random.uniform(-220, -40), 1.2])
            if T > 9.5:
                q_ = (T - 9.5) / 1.3
                if 0 < q_ < 1:                                                   # fontanna iskier jedzie z blyskiem
                    fx_ = scx - sigW / 2 + (-0.2 + q_ * 1.5) * sigW
                    for _ in range(max(1, int(500 * dt))):
                        an = -math.pi / 2 + random.uniform(-0.4, 0.4) * math.pi
                        sp_ = random.uniform(150, 240) * oh / 900
                        dust.append([fx_, scy + sigH * 0.1, math.cos(an) * sp_, math.sin(an) * sp_, 1.0])
                for k_ in range(3):
                    rk = (T - 9.55 - k_ * 0.18) / 1.0
                    if 0 < rk < 1:
                        self.add(ring_tex, scx, scy, 2 * (oh * 0.05 + rk * sw * 0.225), (255, 217, 138), 115 * (1 - rk))
                for tp_, dl_, sz_ in twinkles:                                   # migotanie gwiazdek na literach
                    kk = (T - 9.5 - dl_) / 0.62
                    if 0 < kk < 1:
                        al_ = (kk / 0.19) if kk < 0.19 else max(0.0, 1 - (kk - 0.19) / 0.81)
                        self.add(self.t_star, scx - sigW / 2 + tp_[0] * sigW, scy - sigH / 2 + tp_[1] * sigH, sigH * sz_ * 5 * (1.4 - 1.2 * kk), (255, 217, 138), 255 * al_)
                fk = max(0.0, 1 - (T - 9.5) / 0.7)
                if fk > 0:
                    r.draw_blend_mode = pygame.BLENDMODE_ADD
                    r.draw_color = (int(255 * 0.22 * fk), int(217 * 0.22 * fk), int(138 * 0.22 * fk), 255)
                    r.fill_rect((0, 0, ow, oh))
                    r.draw_blend_mode = pygame.BLENDMODE_NONE
                stu_tex.alpha = int(255 * smooth(9.65, 10.45))
                stu_tex.draw(dstrect=(int(scx - sigW / 2), int(scy - sigH / 2), int(sigW), int(sigH)))
            nd = []
            for q in dust:
                q[4] -= dt * 1.1
                if q[4] <= 0: continue
                q[0] += q[2] * dt; q[1] += q[3] * dt; q[3] += 90 * dt
                self.add(self.t_glow, q[0], q[1], oh * 0.014, (255, 205, 120), 200 * min(1, q[4]))
                nd.append(q)
            dust = nd[-600:]
            # wygaszanie na koniec
            fo = max(0.0, (T - (end - 0.6)) / 0.6) if T > end - 0.6 else 0.0
            if fo > 0:
                r.draw_blend_mode = pygame.BLENDMODE_BLEND
                r.draw_color = (14, 10, 26, int(255 * fo))
                r.fill_rect((0, 0, ow, oh))
                r.draw_blend_mode = pygame.BLENDMODE_NONE
            if shot_at and T >= shot_at[0]:
                pygame.image.save(r.to_surface(), os.path.join(shots, f'intro_{shot_at.pop(0):.1f}.png'))
            r.present()
        self._bi_burst = False
        self.intro_t = time.time()


    def studio_hold(self, show=6.2, out=1.6):
        """Czolowka po wczytaniu wszystkiego: logo plynnie sie buduje, potem powoli gasnie; menu wylania sie
        z ciemnosci."""
        self.studio_logo_tex()
        self.logo_t0 = time.time()
        while time.time() - self.logo_t0 < show:
            self.draw_loading(1.0)
            time.sleep(0.012)
        t1 = time.time()
        while time.time() - t1 < out:
            self.logo_fade = 1 - ease_io((time.time() - t1) / out)
            self.draw_loading(1.0)
            time.sleep(0.012)
        self.logo_fade = 0.0
        self.intro_t = time.time()

    # --- ekrany ---------------------------------------------------------------
    def go(self, screen):
        prev = self.screen if hasattr(self, 'screen') else None
        self.screen = screen
        self.screen_t = 0.0
        if 'learn' in (prev, screen) and prev != screen:
            if prev == 'learn':
                self.boss = None
            else:
                self.set_learn(0)
            if self.demo_on:
                self.layout_region()
        if screen == 'game':
            self.music.play(self.game_music() if self.phase not in ('over', 'over_anim') else 'menu')
        else:
            self.music.play('menu')
        if screen == 'title':
            self.back_to = 'title'
            self.paused = False
            self.theme = self.prev_theme = self.fade_target = 0
            self.warp_goal = 0.0
            if not self.title_said:
                self.title_said = True
                self.barrage(4)
                self.sfx.play('title')
                self.voice.say('title', 0.5)
                return
        self.sfx.play('whoosh', 0.5)

    def open_sub(self, name):
        self.back_to = 'game' if self.screen == 'game' else 'title'
        if name == 'records':                        # zakladka: trudnosc swiezego wpisu albo biezaca
            self.rec_diff = self.highlight[1] if self.highlight else self.settings['difficulty']
            if self.rec_diff not in DIFF_ORDER:
                self.rec_diff = 'weekly' if '-W' in str(self.rec_diff) else 'daily'
        self.go(name)

    def go_back(self):
        if self.screen == 'puzzles':
            self.go('modes')
            return
        if self.screen == 'keys':
            self.binding = None
            self.go('options')
            return
        if self.screen == 'players':
            self.after_pick = None
            self.go('title')
            return
        self.go('title' if self.screen in ('modes', 'map', 'shop', 'ach', 'about') else self.back_to)

    def new_star(self, anywhere):
        return [random.uniform(-1.2, 1.2) * self.ow, random.uniform(-1.2, 1.2) * self.oh,
                random.uniform(0, 4000) if anywhere else 4000.0, random.choice(GEM_UI)]

    # --- gra: start i plansza ---------------------------------------------------
    def week_key(self):
        y, w, _ = datetime.date.today().isocalendar()
        return f"{y}-W{w:02d}"

    def daily_key(self):
        return self.week_key() if self.__dict__.get('weekly') else today()

    def set_board_size(self, n):
        """Rozmiar planszy: 8 x 8, w mutacji 10 x 10 (zewnetrzny pierscien na wypustki)."""
        global N, HN, HC
        if n != N:
            N, HN, HC = n, n / 2, n / 2 - 0.5
            self.shape_cache = {}
            self.fit_camera()

    def start(self, mode, adv=None):
        self.set_board_size(10 if mode == 'mutate' else 8)
        if self.__dict__.get('fit_box') and mode != 'mutate':
            self.fit_box = None                          # po mutacji: zwykly widok calej planszy
            self.fit_camera()
        if self.demo_on != self.in_demo:
            self.demo_on = self.in_demo
            self.layout_region()
        self.weekly = mode == 'weekly'                   # wyzwanie tygodnia = wyzwanie z innym ziarnem i limitem
        if self.weekly:
            mode = 'daily'
        if mode == 'adventure' and adv is not None:
            self.adv_idx = adv
        if mode == 'puzzle':
            self.puz_idx = adv if adv is not None else self.__dict__.get('puz_idx', 0)
        if datetime.datetime.now().hour < 4:
            self.achieve('h_night')
        self.mode = mode
        # losowanie rozgrywki: wyzwanie dnia - ta sama plansza dla wszystkich, przygoda - stale uklady
        if mode == 'daily':
            y, w, _ = datetime.date.today().isocalendar()
            self.rng = random.Random(y * 100 + w + 99991 if self.weekly else datetime.date.today().toordinal())
        elif mode == 'adventure':
            self.rng = random.Random(1000 + self.adv_idx)
        else:
            self.rng = random.Random()
        self.target_power = None
        self.poison = set()
        self.collected = [0] * (KINDS + 1)
        self.defused = self.chains_broken = 0
        self.poison_cleaned = False
        self.bosses_beaten = 0
        self.vs = None
        self.powers_used = False
        self.score, self.disp_score = 0, 0.0
        self.level, self.lvl_start = 1, 0
        self.lvl_goal = self.goal_for(1)
        self.level_pending = False
        self.time_left = self.time_max = TMAX
        self.moves_left = self.moves_max = self.moves_for(1)
        self.cascade = 0
        self.sel, self.drag, self.hint, self.hover = None, None, None, None
        self.pw_cd, self.pw_used = {}, {}
        self.coin_fly, self.coin_frac, self.coins_game = [], 0.0, 0
        self.idle, self.twinkle, self.last_tick, self.hurry_said = 0.0, 0.0, 99, False
        self.particles, self.flats, self.bolts, self.popups, self.lights, self.banners = [], [], [], [], [], []
        self.shouts = []
        self.reset_screen_fx()
        self.mult_t, self.storm_reward = 0.0, False
        self.qswaps, self.quick_cells = [], set()
        self.chain = None                                # lancuch piorunow diamentu (faza 'chain')
        self.carry, self.finale = [], False              # moce przenoszone na nowa plansze / ostatnie wybuchy
        self.mult, self.mult_gem, self.mult_life, self.mult_wait = 1, None, 0.0, MULT_FIRST
        self.gstats = {'gems': 0, 'casc': 0, 'specials': 0, 'powers': 0, 'time': 0.0, 'mult': 1}
        self.tut, self.tips = None, []
        self.bz_combo, self.bz_timer = 1, 0.0            # blitz: tempo
        self.streak, self.nm_cracks = 0, []              # bez pomylki: seria i pekniecia planszy
        self.ruin = None                                 # rozpad planszy na koniec gry
        self.settled, self.queued = False, None
        self.zap_ep = {}
        self.ripples, self.trails = [], {}
        self.hyper = self.hyper_k = 0.0
        self.pace = []
        self.boss, self.boss_fx, self.boss_txt = None, [], []
        self.paused = False
        self.entering, self.entry, self.saved, self.entry_fresh = False, "", False, False
        self.over_reason = ''
        self.kinds = self.diff['kinds']
        spec = ADVENTURE[self.adv_idx] if mode == 'adventure' else None
        if spec:
            self.kinds = spec['kinds']
        elif mode in ('daily', 'versus'):
            self.kinds = 7
        elif mode == 'puzzle':
            self.kinds = 5
        elif mode == 'tower':                            # rzadka plansza - mniej kolorow, by trojki byly mozliwe
            self.kinds = {'easy': 4, 'normal': 5, 'hard': 6}[self.settings['difficulty']]
        self.theme = self.prev_theme = self.fade_target = 0
        self.theme_fade = 1.0
        self.flip_t = 99.0
        self.lives, self.freed = LIVES, 0
        self.need_flutter = self.flutter_chain = False
        self.ice = [random.uniform(0.3, 1.2) if mode == 'ice' else 0.0 for _ in range(N)]
        self.ice_crack = [0.0] * N
        self.new_ice_speeds()
        self.ice_warned = False
        self.holes = self.mut_base() if mode == 'mutate' else set()     # mutacja: pola wyciete z planszy
        self.mut_anim = None
        self.mut_in, self.mut_next = MUT_EVERY, None
        self.grid = [[None] * N for _ in range(N)]
        self.fill_board()
        if mode == 'daily':
            self.moves_left = self.moves_max = WEEKLY_MOVES if self.weekly else DAILY_MOVES
            self.lvl_goal = WEEKLY_GOAL if self.weekly else DAILY_GOAL
        elif mode == 'versus':
            self.moves_left = self.moves_max = VS_MOVES
            self.vs = {'scores': [0, 0], 'moves': [VS_MOVES, VS_MOVES], 'cur': 0, 'think': 0.0, 'pick': None}
            self.lvl_goal = 10 ** 9
        elif spec:
            self.moves_left = self.moves_max = spec['moves']
            self.lvl_goal = spec['goal'].get('score', 0)
            self.place_obstacles(spec)
        elif mode == 'puzzle':                           # zagadka: gotowy uklad, bez nowych kamieni
            k, rows = PUZZLES[self.puz_idx]
            for r in range(N):
                for c in range(N):
                    ch = rows[r][c]
                    self.grid[r][c] = None if ch == '.' else Gem(int(ch), None, r, c)
            self.moves_left = self.moves_max = k
            self.lvl_goal = 10 ** 9
        elif mode == 'tower':                            # wieza: na start tylko dolne rzedy planszy
            for r in range(5):
                for c in range(N):
                    self.grid[r][c] = None
            self.tower_t, self.tower_rows = 0.0, 0
            self.tower_next = [self.rng.randrange(self.kinds) for _ in range(N)]
            self.lvl_goal = 10 ** 9
        elif mode == 'mine':
            self.start_mine()
        elif mode == 'blitz':
            self.time_left = BLITZ_TIME
            self.lvl_goal = 10 ** 9
            for r, c in random.sample([(r, c) for r in range(N) for c in range(N)], 3):
                self.grid[r][c].special = random.choice(('bomb', 'star'))
        elif mode == 'nomiss':
            self.lives = 3
            self.lvl_goal = 10 ** 9
            self.kinds = 5
        elif mode == 'mutate':
            self.moves_left = self.moves_max = MUT_MOVES
            self.lvl_goal = 10 ** 9
            self.mut_next = self.mut_pattern()
        if mode == 'butterfly':
            for r0, c0 in random.sample([(N - 1, c) for c in range(N)], 2):     # motyle startuja z dolnego rzedu
                self.grid[r0][c0].fly = self.grid[r0][c0].kind + 1
        self.drop_in()
        self.phase = 'trans_in'
        self.trans_kind = 'start'
        self.timer = 0.0
        c = self.cam
        c.yaw, c.pitch, c.dist = -1.4, 1.15, 30.0
        self.cam_dist = c.dist
        self.cam_goal = [0.0, CAM_PITCH, CAM_DIST]
        if self.in_demo:
            return
        self.go('game')
        if mode != 'versus':
            self.voice.say(MODE_VOICE.get(mode, 'new_game'), 0.2)
        self.sfx.play('riser')
        sub = tr(MODE_SUB[mode]) if mode in MODE_SUB else tr("Cel: {}", self.fmt(self.lvl_goal))
        if mode == 'classic':
            sub += "  ·  " + tr("ruchy: {}", self.moves_left)
        if mode == 'adventure':
            self.banner(tr("ETAP {}", self.adv_idx + 1), self.goal_text())
        elif mode == 'daily' and self.weekly:
            self.banner(tr("WYZWANIE TYGODNIA"), tr("{} ruchów - zdobądź jak najwięcej punktów", WEEKLY_MOVES))
        elif mode == 'daily':
            self.banner(tr("WYZWANIE DNIA"), tr("{} ruchów - zdobądź jak najwięcej punktów", DAILY_MOVES))
            self.achieve('daily')
        elif mode == 'puzzle':
            self.banner(tr("ZAGADKA {}", self.puz_idx + 1), tr("Wyczyść planszę w {} ruchach", self.moves_left))
        elif mode == 'mine':
            self.banner(tr("GŁĘBOKOŚĆ {} m", self.level * 10), tr("ruchy: {}", self.moves_left))
        elif mode in ('tower', 'blitz', 'nomiss', 'mutate'):
            self.banner(tr(MODE_NAMES[mode]), tr(MODE_SUB[mode]))
        elif mode == 'versus':
            self.banner(tr("POJEDYNEK"), tr("Zaczynasz - twój ruch!"))
            self.voice.say('versus', 0.2)
        else:
            self.banner(tr("ETAP {}", 1), sub)

    def game_music(self):
        return MODE_MUSIC.get(self.mode, f'game{(self.level - 1) % 3}')

    def new_ice_speeds(self):
        self.ice_speed = [random.uniform(0.6, 1.4) for _ in range(N)]
        self.sync_ice()

    def ice_groups(self):
        """Kolumny tworzace jedna bryle lodu: na poczatku po dwie, od etapu ICE_WIDE_UNTIL + 1 pojedynczo."""
        if self.mode == 'ice' and self.level <= ICE_WIDE_UNTIL:
            return [tuple(range(c, min(N, c + 2))) for c in range(0, N, 2)]
        return [(c,) for c in range(N)]

    def sync_ice(self):
        """Kolumny jednej bryly maja wspolna wysokosc i tempo wzrostu."""
        if not hasattr(self, 'ice_crack'):
            self.ice_crack = [0.0] * N
        for grp in self.ice_groups():
            if len(grp) > 1:
                h = max(self.ice[c] for c in grp)
                for c in grp:
                    self.ice[c] = h
                    self.ice_speed[c] = self.ice_speed[grp[0]]

    def frozen(self, r, c):
        return self.mode == 'ice' and r + 0.5 > N - self.ice[c]

    def moves_for(self, level):
        """Gra klasyczna: limit ruchow na etap (co 3 etapy o jeden mniej, najmniej 70%)."""
        base = self.diff['moves']
        return max(int(base * 0.7), base - (level - 1) // 3)

    def pace_move(self):
        """Tempo gry: szybki ciag udanych ruchow wlacza hiper, a w hiperze kazdy szybki ruch go przedluza.
        Ruch wykonany przy widocznej podpowiedzi przerywa ciag."""
        if self.screen != 'game' or self.__dict__.get('in_demo') or self.cpu_turn():
            return
        if self.__dict__.get('hint'):
            self.pace = []
            return
        now = self.t
        p = [x for x in self.__dict__.get('pace', []) if now - x <= PACE_WINDOW]
        quick = bool(p) and now - p[-1] <= PACE_KEEP
        p.append(now)
        self.pace = p
        if self.hyper > 0:
            if quick:
                self.start_hyper(1.0)
        elif len(p) >= PACE_MOVES:
            self.start_hyper()
            self.pace = [now]                            # dalszy szybki ruch juz przedluza hiper

    def use_move(self):
        """Udany ruch gracza - w grze klasycznej zuzywa jeden z limitu; boss co kilka ruchow atakuje
        (coraz czesciej w kolejnych fazach)."""
        self.pace_move()
        if self.tut:
            self.close_tut()
        if self.mode == 'nomiss':
            self.nomiss_good()
        if self.boss and self.boss['dead'] < 0:
            b = self.boss
            b['moves'] += 1
            b['cnt'] = b.get('cnt', 0) + 1
            if b['cnt'] >= {1: 5, 2: 4, 3: 3}[b.get('phase', 1)]:
                b['cnt'] = 0
                self.boss_attack()
        self.poison_cleaned = False
        burnt = []
        for r_, row in enumerate(self.grid):         # bomby z licznikiem tykaja, ogien sie dopala
            for c_, g in enumerate(row):
                if g and g.fire > 0:
                    g.fire -= 1
                    if g.fire == 0:
                        burnt.append((r_, c_))
                if g and g.timer > 0:
                    g.timer -= 1
                    if g.timer <= 3:
                        self.sfx.play('tick', 0.8)
                    if g.timer == 0:
                        g.timer = -1                     # licznik na zerze: wybuch po tej turze
        if burnt and not self.in_demo:
            self.fire_out(burnt)
        if self.mode not in MOVE_MODES:
            return
        if self.mode == 'mutate':
            self.mut_in -= 1
        self.moves_left = max(0, self.moves_left - 1)
        if self.moves_left == 5 and not self.level_pending:
            self.voice.say('few_moves', important=False)
            self.sfx.play('tick')

    def goal_for(self, level):
        return int(round((1000 + 600 * (level - 1)) * self.diff['goal'] / 10)) * 10

    @staticmethod
    def fmt(n):
        return f"{int(n):,}".replace(',', ' ')

    def kind_at(self, r, c):
        g = self.grid[r][c]
        return -1 if g is None or g.kind == PRISM else g.kind

    def fill_board(self):
        for _ in range(300):
            kinds = [[0] * N for _ in range(N)]
            for r in range(N):
                for c in range(N):
                    bad = set()
                    if c >= 2 and kinds[r][c - 1] == kinds[r][c - 2]:
                        bad.add(kinds[r][c - 1])
                    if r >= 2 and kinds[r - 1][c] == kinds[r - 2][c]:
                        bad.add(kinds[r - 1][c])
                    kinds[r][c] = self.rng.choice([k for k in range(self.kinds) if k not in bad])
            old = self.grid
            keep = [[(g.lock, g.timer, g.fire) if g else (0, 0, 0) for g in row] for row in old]
            for r in range(N):
                for c in range(N):
                    if self.mode == 'mine' and self.__dict__.get('rock') and self.rock[r][c]:
                        self.grid[r][c] = None           # skala zostaje na miejscu
                        continue
                    if (r, c) in self.__dict__.get('holes', ()):
                        self.grid[r][c] = None
                        continue
                    self.grid[r][c] = Gem(kinds[r][c], None, r, c)
                    self.grid[r][c].lock, self.grid[r][c].timer, self.grid[r][c].fire = keep[r][c]   # przeszkody zostaja
            if self.find_moves():
                break
        self.place_carry()

    def drop_in(self, style='spin'):
        """Kamienie spadaja z nieba - fala od srodka, rzedami, spirala, ukosem albo deszczem."""
        for r in range(N):
            for c in range(N):
                g = self.grid[r][c]
                if style == 'rain':
                    d = (N - 1 - r) * 1.1 + random.uniform(0, 0.6)
                elif style == 'vortex':
                    d = (math.atan2(r - HC, c - HC) % (2 * math.pi)) * 1.1 + math.hypot(r - HC, c - HC) * 0.4
                elif style == 'shatter':
                    d = (r + c) * 0.55
                elif style == 'warp':
                    d = random.uniform(0, 6)
                elif style == 'explode':
                    d = (HN + 0.95 - math.hypot(r - HC, c - HC)) * 1.3          # od brzegow do srodka
                else:
                    d = math.hypot(r - HC, c - HC) * 1.6
                if g is None:                            # zagadki i wieza maja puste pola
                    continue
                g.z = 7 + d + random.uniform(0, 1.2)
                g.vz = -4.0
                g.rot = random.random()
                g.spin = 1.5

    def find_runs(self):
        runs = []
        for horiz in (True, False):
            for a in range(N):
                b = 0
                while b < N:
                    k = self.kind_at(a, b) if horiz else self.kind_at(b, a)
                    e = b + 1
                    while e < N and k >= 0 and (self.kind_at(a, e) if horiz else self.kind_at(e, a)) == k:
                        e += 1
                    if k >= 0 and e - b >= 3:
                        runs.append(([(a, i) if horiz else (i, a) for i in range(b, e)], horiz, k))
                    b = e
        return runs

    def match_at(self, r, c):
        k = self.kind_at(r, c)
        if k < 0:
            return False
        for dr, dc in ((0, 1), (1, 0)):
            n = 1
            i, j = r - dr, c - dc
            while i >= 0 and j >= 0 and self.kind_at(i, j) == k:
                n, i, j = n + 1, i - dr, j - dc
            i, j = r + dr, c + dc
            while i < N and j < N and self.kind_at(i, j) == k:
                n, i, j = n + 1, i + dr, j + dc
            if n >= 3:
                return True
        return False

    def find_moves(self):
        moves = []
        g = self.grid
        for r in range(N):
            for c in range(N):
                for dr, dc in ((0, 1), (1, 0)):
                    r2, c2 = r + dr, c + dc
                    if r2 >= N or c2 >= N:
                        continue
                    a, b = g[r][c], g[r2][c2]
                    if a is None or b is None or self.frozen(r, c) or self.frozen(r2, c2) or a.lock or b.lock:
                        continue
                    if a.special == 'prism' or b.special == 'prism':
                        moves.append(((r, c), (r2, c2)))
                        continue
                    g[r][c], g[r2][c2] = b, a
                    ok = self.match_at(r, c) or self.match_at(r2, c2)
                    g[r][c], g[r2][c2] = a, b
                    if ok:
                        moves.append(((r, c), (r2, c2)))
        return moves

    # --- ruchy gracza ---------------------------------------------------------
    def board_point(self, pos):
        p = self.cam.unproject(*pos)
        if p is None:
            return None
        return p[0] + HN, p[1] + HN

    def cell_at(self, pos):
        p = self.board_point(pos)
        if p is None:
            return None
        c, r = int(math.floor(p[0])), int(math.floor(p[1]))
        if 0 <= r < N and 0 <= c < N:
            return r, c
        return None

    def cpu_turn(self):
        return (self.demo_on and self.screen != 'learn') or (self.mode == 'versus' and self.vs and self.vs['cur'] == 1)

    def press_cell(self, cell, pos):
        if self.phase not in LIVE or self.paused or self.cpu_turn():
            return
        if self.mode == 'versus' and self.phase != 'input':
            return
        if self.target_power:                        # mlotek / rozdzka: klik wybiera kamien
            if self.phase == 'input':
                self.use_target(cell)
            return
        if self.frozen(*cell):
            self.ice_bump(cell)
            return
        self.drag = (cell, self.board_point(pos))
        if self.sel is None:
            self.sel = cell
            self.sfx.play('select')
        elif self.sel == cell:
            pass
        elif abs(self.sel[0] - cell[0]) + abs(self.sel[1] - cell[1]) == 1:
            self.try_swap(self.sel, cell)
            self.drag = None
        else:
            self.sel = cell
            self.sfx.play('select')

    def drag_move(self, pos):
        if not self.drag or self.phase not in LIVE or self.paused or self.drag[1] is None or self.cpu_turn():
            return
        (r, c), (x0, y0) = self.drag
        p = self.board_point(pos)
        if p is None:
            return
        dx, dy = p[0] - x0, p[1] - y0
        if max(abs(dx), abs(dy)) < 0.35:
            return
        if abs(dx) > abs(dy):
            t = (r, c + (1 if dx > 0 else -1))
        else:
            t = (r + (1 if dy > 0 else -1), c)
        self.drag = None
        if 0 <= t[0] < N and 0 <= t[1] < N:
            self.try_swap((r, c), t)

    def stable(self, r, c):
        """Kamien lezy na swoim miejscu i nic pod nim juz nie spadnie (mozna go ruszyc w trakcie kaskady)."""
        busy = {q['a'] for q in self.qswaps} | {q['b'] for q in self.qswaps}
        for rr in range(r, N):
            if (rr, c) in self.holes:
                continue
            g = self.grid[rr][c]
            if g is None or g.y != rr or g.vy or g.z or g.vz or (rr, c) in busy:
                return False
        g = self.grid[r][c]
        return not g.lock and not self.frozen(r, c)

    def quick_swap(self, a, b):
        """Zamiana w trakcie spadania innych kamieni - tylko lezacych stabilnie, tylko gdy daje uklad."""
        self.sel, self.drag, self.hint, self.idle = None, None, None, 0.0
        if (self.level_pending or (self.mode in MOVE_MODES and self.moves_left <= 0)
                or (self.mode in TIME_MODES and self.time_left <= 0)
                or (self.mode == 'adventure' and self.adv_done())):
            self.sfx.play('bad', 0.4)                    # etap rozstrzygniety - czekamy na koniec kaskady
            return
        if self.phase == 'fall' and self.settled:      # wszystko juz wyladowalo - ruch po rozliczeniu ukladu
            self.queued = (a, b)
            return
        g = self.grid
        ga, gb = g[a[0]][a[1]], g[b[0]][b[1]]
        if (not self.stable(*a) or not self.stable(*b) or 'prism' in (ga.special, gb.special)
                or (ga.special and gb.special)):
            self.sfx.play('bad', 0.5)
            return
        g[a[0]][a[1]], g[b[0]][b[1]] = gb, ga
        ok = self.match_at(*a) or self.match_at(*b)
        self.qswaps.append({'a': a, 'b': b, 't': 0.0, 'ok': ok, 'back': False})
        self.sfx.play('swap')
        if ok:
            self.use_move()
            self.quick_cells |= {a, b}
            if self.mode == 'butterfly':
                self.need_flutter = True

    def update_qswaps(self, dt):
        g = self.grid
        keep = []
        for q in self.qswaps:
            a, b = q['a'], q['b']
            q['t'] = min(1.0, q['t'] + dt / 0.2)
            e = ease_io(q['t'])
            ga, gb = g[a[0]][a[1]], g[b[0]][b[1]]          # ga przyjechal z b
            if ga is None or gb is None:
                continue
            ga.x, ga.y = b[1] + (a[1] - b[1]) * e, b[0] + (a[0] - b[0]) * e
            gb.x, gb.y = a[1] + (b[1] - a[1]) * e, a[0] + (b[0] - a[0]) * e
            if q['t'] < 1.0:
                keep.append(q)
            elif not q['ok'] and not q['back']:            # bez ukladu - kamienie wracaja
                g[a[0]][a[1]], g[b[0]][b[1]] = gb, ga
                q['t'], q['back'] = 0.0, True
                self.sfx.play('bad', 0.5)
                if self.mode == 'nomiss':
                    self.lose_life(a)
                keep.append(q)
        self.qswaps = keep

    def try_swap(self, a, b):
        if self.grid[a[0]][a[1]] is None or self.grid[b[0]][b[1]] is None:
            self.sel, self.drag = None, None
            return
        if self.phase != 'input':
            if self.mode not in ('puzzle', 'versus'):
                self.quick_swap(a, b)
            return
        if self.frozen(*a) or self.frozen(*b):
            self.sel, self.drag = None, None
            self.ice_bump(b if self.frozen(*b) else a)
            return
        locked = [c for c in (a, b) if self.grid[c[0]][c[1]] and self.grid[c[0]][c[1]].lock]
        if locked:                                   # kamien w lancuchach - nie rusza sie
            self.sel, self.drag = None, None
            for r, c in locked:
                self.grid[r][c].squash = 1.0
            self.sfx.play('bad', 0.7)
            return
        self.flutter_chain = False
        self.sel, self.hint, self.idle = None, None, 0.0
        g = self.grid
        g[a[0]][a[1]], g[b[0]][b[1]] = g[b[0]][b[1]], g[a[0]][a[1]]
        self.swap = (a, b, 0.0)
        self.phase = 'swap'
        self.sfx.play('swap')

    def update_swap(self, dt):
        a, b, t = self.swap
        t = min(1.0, t + dt / 0.22)
        self.swap = (a, b, t)
        e = ease_io(t)
        ga, gb = self.grid[a[0]][a[1]], self.grid[b[0]][b[1]]   # ga przyjechal z b
        ga.x, ga.y = b[1] + (a[1] - b[1]) * e, b[0] + (a[0] - b[0]) * e
        gb.x, gb.y = a[1] + (b[1] - a[1]) * e, a[0] + (b[0] - a[0]) * e
        if t < 1.0:
            return
        if self.phase == 'back':
            self.phase = 'input'
            if self.mode == 'nomiss' and self.lives <= 0:
                self.end_game('nolives')
            return
        if ga.special and gb.special:
            self.cascade = 1
            self.use_move()
            self.special_combo(a, b, ga, gb)
        elif ga.special == 'prism' or gb.special == 'prism':
            self.cascade = 1
            self.use_move()
            self.prism_swap(a, b)
        elif self.find_runs():
            self.cascade = 1
            self.use_move()
            self.resolve({a, b})
        else:
            g = self.grid
            g[a[0]][a[1]], g[b[0]][b[1]] = gb, ga
            self.swap = (a, b, 0.0)
            self.phase = 'back'
            self.sfx.play('bad')
            if self.mode == 'nomiss':
                self.lose_life(a)

    def prism_swap(self, a, b):
        g = self.grid
        p, o = (a, b) if g[a[0]][a[1]].special == 'prism' else (b, a)
        other = g[o[0]][o[1]]
        if other.special == 'prism':
            clear = {(r, c) for r in range(N) for c in range(N)}
        else:
            clear = {(r, c) for r in range(N) for c in range(N) if g[r][c] and g[r][c].kind == other.kind} | {p}
        self.start_chain(p, clear, other.kind)

    def resolve(self, swap_cells=None):
        runs = self.find_runs()
        if not runs:
            return False
        h_of, v_of = {}, {}
        for i, (cells, horiz, k) in enumerate(runs):
            for c in cells:
                (h_of if horiz else v_of)[c] = i
        used, creates = set(), {}

        def pick(cells):
            for c in cells:
                if swap_cells and c in swap_cells:
                    return c
            return cells[len(cells) // 2]

        for i, (cells, horiz, k) in enumerate(runs):
            if len(cells) >= 5:
                creates[pick(cells)] = (PRISM, 'prism')
                used.add(i)
        for c in h_of:
            if c in v_of:
                hi, vi = h_of[c], v_of[c]
                if hi not in used and vi not in used:
                    big = len(runs[hi][0]) + len(runs[vi][0]) - 1 >= 6
                    creates[c] = (runs[hi][2], 'storm' if big else 'star')
                    used.update((hi, vi))
        for i, (cells, horiz, k) in enumerate(runs):
            if len(cells) == 4 and i not in used:
                creates[pick(cells)] = (k, 'bomb')
                used.add(i)
        clear = set()
        for cells, _, _ in runs:
            clear.update(cells)
        if self.mode == 'puzzle':                        # w zagadkach liczy sie czysta logika - bez mocy
            creates = {}
        self.apply_clear(clear, creates)
        return True

    # --- tryb Motyle -----------------------------------------------------------
    def start_flutter(self):
        """Po ruchu gracza kazdy motyl przesuwa sie o rzad w gore (zamienia sie z kamieniem nad nim)."""
        g = self.grid
        moves = []
        flies = sorted((r, c) for r in range(N) for c in range(N) if g[r][c] and g[r][c].fly)
        for r, c in flies:
            if r == 0:
                self.escape_butterfly(c)
                continue
            a, b = g[r][c], g[r - 1][c]
            g[r - 1][c], g[r][c] = a, b
            moves += [(a, r, r - 1), (b, r - 1, r)]
        want = 1 + min(3, self.level // 2)
        if self.count_fly() < want and random.random() < 0.6:     # nowy motyl przy dolnej krawedzi
            cand = [(N - 1, c) for c in range(N) if g[N - 1][c] and not g[N - 1][c].fly]     # tylko dolny rzad
            if cand:
                r, c = random.choice(cand)
                g[r][c].fly, g[r][c].flash = g[r][c].kind + 1, 1.0
                self.ring(self.wx(c), self.wx(r), 0.3, 2.0, self.bfly_colors(g[r][c].kind)[0], 0.5)
        if moves:
            self.flutter_moves = moves
            self.phase, self.timer = 'flutter', 0.0
            self.sfx.play('swap', 0.5)
        else:
            self.after_flutter()

    def update_flutter(self, dt):
        self.timer = min(1.0, self.timer + dt / 0.32)
        e = ease_io(self.timer)
        for gem, r0, r1 in self.flutter_moves:
            gem.y = r0 + (r1 - r0) * e
        if self.timer >= 1.0:
            self.after_flutter()

    def after_flutter(self):
        if self.lives <= 0:
            self.end_game('escaped')
            return
        if self.find_runs():
            self.flutter_chain = True                      # dopasowania po ruchu motyli nie przesuwaja ich znow
            self.cascade = 1
            self.resolve()
        else:
            self.end_turn()

    def escape_butterfly(self, c):
        g = self.grid[0][c]
        g.fly = False
        self.lives -= 1
        self.sfx.play('bad')
        self.sfx.play('whoosh', 0.6)
        self.voice.say('butterfly_escape', important=False)
        self.do_flash(0.35, (255, 60, 80))
        self.shake = max(self.shake, 0.6)
        self.popups.append([tr("UCIEKŁ!"), self.wx(c), self.wx(0) - 0.3, 0.0, (255, 90, 110)])
        p = self.cam.project(self.wx(c), self.wx(0), GEM_Z)
        if p:
            self.debris.append({'mode': 'bfly', 'x': p[0], 'y': p[1], 'vx': random.uniform(-0.1, 0.1) * self.oh,
                                'vy': -0.7 * self.oh, 't': 0.0, 'dur': 1.4, 'col': (255, 120, 140),
                                'ph': random.uniform(0, 6)})

    def free_butterfly(self, gem, x, y):
        self.freed += 1
        self.earn(6, x, y)                               # uwolniony motyl - monety
        st = self.progress['stats']
        st['freed'] = st.get('freed', 0) + 1
        if st['freed'] >= 20:
            self.achieve('butterflies')
        self.score += 100
        self.shout('butterfly_free')
        self.sfx.play('powerup', 0.6)
        self.popups.append(["+100", x, y - 0.35, 0.0, (255, 170, 230)])
        p = self.cam.project(x, y, GEM_Z)
        if p:
            col, col2 = self.bfly_colors(self.fly_kind(gem))
            self.debris.append({'mode': 'bfly', 'x': p[0], 'y': p[1], 'vx': random.uniform(-0.25, 0.25) * self.oh,
                                'vy': -0.45 * self.oh, 't': 0.0, 'dur': 1.8, 'col': col, 'col2': col2,
                                'ph': random.uniform(0, 6)})

    # --- tryb Lodowa kraina ---------------------------------------------------
    def grow_ice(self, dt):
        rate = (0.045 + 0.012 * (self.level - 1)) * self.diff['drain']
        self.sync_ice()
        for c in range(N):
            self.ice[c] = min(float(N), self.ice[c] + rate * self.ice_speed[c] * dt)
            self.ice_crack[c] = max(0.0, self.ice_crack[c] - dt * 1.2)
        top = max(self.ice)
        if top > 5.5 and not self.ice_warned:
            self.ice_warned = True
            self.voice.say('ice_warning')
            self.sfx.play('tick')
        if top >= N - 0.02 and self.phase == 'input':
            self.end_game('frozen')

    def melt(self, clear):
        """Kazdy zbity kamien topi lod w swojej kolumnie."""
        cols = {}
        grp_of = {c: grp for grp in self.ice_groups() for c in grp}
        for r, c in clear:
            cols[grp_of[c]] = cols.get(grp_of[c], 0) + 1
        total = 0.0
        for grp, n in cols.items():
            c = grp[0]
            before = self.ice[c]
            if before <= 0:
                continue
            for cc in grp:                               # cala bryla topnieje razem
                self.ice[cc] = max(0.0, before - 0.45 * n)
                self.ice_crack[cc] = 1.0
            d = before - self.ice[c]
            total += d
            x, ytop = self.wx(sum(grp) / len(grp)), 4 - before
            if self.shard_budget > 0:                    # bryly lodu odpadaja od frontu
                for _ in range(int(5 * self.fxm * len(grp))):
                    q = Particle(x + random.uniform(-.45, .45) * len(grp), ytop + 0.1, 0.9, random.uniform(-2, 2),
                                 random.uniform(-3.5, -0.5), random.uniform(3, 7), random.uniform(1.0, 1.6),
                                 random.uniform(0.12, 0.22), ICE_COL, 'shard', grav=16, bounce=True)
                    q.vr, q.va = random.uniform(-5, 5), random.uniform(-500, 500)
                    self.particles.append(q)
            for _ in range(int(8 * self.fxm * min(3, d * 3)) + 2):          # odlamki lodu
                self.particles.append(Particle(x + random.uniform(-.4, .4), ytop + random.uniform(0, .3), 0.9,
                                               random.uniform(-2, 2), random.uniform(-3, 1), random.uniform(3, 7),
                                               random.uniform(.6, 1.1), random.uniform(.15, .3), ICE_COL, 'spark',
                                               self.t_spark, grav=14, bounce=True))
            self.light(x, ytop, 1.0, 1.2, (0.6, 0.85, 1.0), 2.5)
        if total > 0.05:
            self.sfx.play('crack', min(1.0, 0.3 + total * 0.2))
            self.score += int(total * 20)
            if total > 1.5:
                self.shout('ice_crack')

    def ice_bump(self, cell):
        self.sfx.play('bad', 0.6)
        x, y = self.wx(cell[1]), self.wx(cell[0])
        self.ring(x, y, 0.4, 1.6, ICE_COL, 0.35)
        for _ in range(6):
            self.particles.append(Particle(x, y, 1.0, random.uniform(-1.5, 1.5), random.uniform(-1.5, 1.5),
                                           random.uniform(1, 3), .5, .2, ICE_COL, 'spark', self.t_spark, grav=8))

    @staticmethod
    def art_butterfly(size=128):
        """Motyl: biale skrzydla (kolor nadaje modulacja) i ciemny tulow."""
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        m = size // 2
        for sx in (-1, 1):
            up = pygame.Rect(0, 0, int(size * 0.46), int(size * 0.5))
            up.center = (m + sx * int(size * 0.22), int(size * 0.34))
            lo = pygame.Rect(0, 0, int(size * 0.32), int(size * 0.36))
            lo.center = (m + sx * int(size * 0.16), int(size * 0.68))
            for rect in (up, lo):
                pygame.draw.ellipse(s, (235, 235, 235, 255), rect)
                pygame.draw.ellipse(s, (120, 120, 120, 255), rect, max(2, size // 40))
            spot = pygame.Rect(0, 0, int(size * 0.14), int(size * 0.14))
            spot.center = (m + sx * int(size * 0.26), int(size * 0.3))
            pygame.draw.ellipse(s, (255, 255, 255, 255), spot)
        pygame.draw.ellipse(s, (40, 30, 40, 255), (m - size // 20, int(size * 0.2), size // 10, int(size * 0.62)))
        pygame.draw.line(s, (40, 30, 40, 255), (m, int(size * 0.22)), (m - size // 8, int(size * 0.06)), 2)
        pygame.draw.line(s, (40, 30, 40, 255), (m, int(size * 0.22)), (m + size // 8, int(size * 0.06)), 2)
        return s

    # --- super kombo, burza, bonusy --------------------------------------
    def special_combo(self, a, b, ga, gb):
        self.start_hyper()
        self.earn(12, self.wx((a[1] + b[1]) / 2), self.wx((a[0] + b[0]) / 2))
        sp = self.cam.project(self.wx((a[1] + b[1]) / 2), self.wx((a[0] + b[0]) / 2), GEM_Z)
        if sp and {ga.special, gb.special} & {'prism', 'storm'}:
            self.request_shatter(sp[0], sp[1])
        self.achieve('mega')
        self.add_ripple(self.wx((a[1] + b[1]) / 2), self.wx((a[0] + b[0]) / 2), 0.6)
        """Zamiana dwoch specjalnych kamieni - laczona moc bez potrzeby ulozenia linii."""
        g = self.grid
        S = {ga.special, gb.special}
        x, y = self.wx(b[1]), self.wx(b[0])
        self.sfx.play('charge')
        self.shout('combo_special')
        self.barrage(5, front=True)
        self.power_banner(tr("SUPER KOMBO!"), "", 3, GOLD)
        everything = [(r, c) for r in range(N) for c in range(N)]
        if S == {'prism'}:                                     # cala plansza
            self.achieve('h_armageddon')
            self.shout('board_wipe')
            ga.special = gb.special = None
            clear = set(everything)
            self.mega_fx(x, y)
            self.prism_fx(b, set(random.sample(everything, 16)))
            for i, c in enumerate(random.sample(everything, 12)):
                self.sky_strike(self.wx(c[1]), self.wx(c[0]), rainbow_col(random.random(), 170, 85), -i * 0.06)
        elif 'prism' in S:                                     # caly kolor zamienia sie w moc drugiego kamienia
            pr, ot = (ga, gb) if ga.special == 'prism' else (gb, ga)
            cells = {(r, c) for r, c in everything if g[r][c] and g[r][c].kind == ot.kind}
            for r, c in cells:
                g[r][c].special, g[r][c].flash = ot.special, 1.0
            pr.special = None
            self.prism_fx(a if pr is ga else b, cells)
            clear = cells | {a, b}
        elif S == {'bomb'}:                                    # megawybuch 5x5
            ga.special = gb.special = None
            r0, c0 = b
            clear = {(r0 + i, c0 + j) for i in range(-2, 3) for j in range(-2, 3)
                     if 0 <= r0 + i < N and 0 <= c0 + j < N}
            self.mega_fx(x, y)
        elif S <= {'bomb', 'star'}:                            # potrojny krzyz
            ga.special = gb.special = None
            r0, c0 = b
            rows = [r for r in (r0 - 1, r0, r0 + 1) if 0 <= r < N]
            cols = [c for c in (c0 - 1, c0, c0 + 1) if 0 <= c < N]
            clear = {(r, c) for r in rows for c in range(N)} | {(r, c) for c in cols for r in range(N)}
            for k in (-1, 0, 1):
                self.flats.append({'kind': 'beam', 'x': self.wx(c0 + k), 'y': self.wx(r0 + k), 't': -abs(k) * 0.08,
                                   'dur': 0.8, 'col': GEM_UI[ga.kind]})
            self.sfx.play('star')
            self.sfx.play('thunder')
            self.shake = max(self.shake, 1.0)
            self.do_flash(0.45, (220, 230, 255))
            self.hitstop(0.14)
            self.kick(0.7)
            sp = self.cam.project(x, y, GEM_Z)
            if sp:
                self.wave(sp[0], sp[1], 1.0)
                self.crack(sp[0], sp[1], 0.4)
            if 'bomb' in S:
                for c in cols:
                    for r in range(N):
                        self.scorch(self.wx(c), self.wx(r), 1.0)
                self.mega_fx(x, y, small=True)
        else:                                                  # burza z czyms
            st, ot = (ga, gb) if ga.special == 'storm' else (gb, ga)
            cand = [c for c in everything if c not in (a, b)]
            if ot.special == 'storm':
                targets = set(random.sample(cand, 22))
            else:
                targets = set(random.sample(cand, 8))
                for r, c in targets:
                    g[r][c].special, g[r][c].flash = ot.special, 1.0
            st.special = None
            self.storm_fx(a if st is ga else b, targets)
            clear = targets | {a, b}
        self.apply_clear(clear, {})

    def storm_fx(self, src, targets):
        self.sfx.play('thunder')
        self.shout('thunder')
        self.energy += 2.0
        self.barrage(3, front=True)
        self.hitstop(0.12)
        self.kick(0.5)
        self.shake = max(self.shake, 0.9)
        self.do_flash(0.4, (190, 210, 255))
        x, y = self.wx(src[1]), self.wx(src[0])
        sp = self.cam.project(x, y, GEM_Z)
        if sp:
            self.wave(sp[0], sp[1], 0.9, STORM_COL)
            self.crack(sp[0], sp[1], 0.3)
        order = sorted(targets, key=lambda c: (c[0] - src[0]) ** 2 + (c[1] - src[1]) ** 2)
        prev = (x, y)
        for i, c in enumerate(order):
            tx, ty = self.wx(c[1]), self.wx(c[0])
            self.sky_strike(tx, ty, STORM_COL, -i * 0.05)
            self.bolts.append({'x': prev[0], 'y': prev[1], 'x2': tx, 'y2': ty, 't': -i * 0.05, 'dur': 0.5,
                               'col': STORM_COL})
            prev = (tx, ty)

    def mega_fx(self, x, y, small=False):
        k = 0.6 if small else 1.0
        fxm = self.fxm
        self.sfx.play('mega')
        self.shout('mega')
        self.energy += 3.0
        self.boom(x, y, 1.0, 10.0 * k, 1.2)
        for i in range(int(12 * k)):
            a = i * 2 * math.pi / int(12 * k)
            rad = 2.6 * k
            self.boom(x + math.cos(a) * rad, y + math.sin(a) * rad, 0.6, 3.2 * k, 0.7, wait=0.05 + i * 0.025)
        self.barrage(int(6 * k), front=True)
        self.hitstop(0.22 * k)
        self.kick(1.0 * k)
        self.shake = max(self.shake, 1.6 * k)
        self.do_flash(0.45 * k, (255, 230, 180))
        self.light(x, y, 2.2, 3.5, (1.0, 0.7, 0.35), 1.4)
        self.scorch(x, y, 5.0 * k)
        for i, (s1, col) in enumerate(((9, (255, 230, 160)), (7, (255, 140, 60)), (11, (255, 255, 255)))):
            self.ring(x, y, 0.5, s1 * k, col, 0.8, i * 0.1)
        self.flats.append({'tex': self.t_rays, 'x': x, 'y': y, 't': 0, 'dur': 0.9, 's0': 2.0, 's1': 12.0 * k,
                           'col': (255, 210, 140)})
        for _ in range(int(70 * fxm * k)):                       # kula ognia
            a, sv = random.uniform(0, 6.28), random.uniform(0.5, 5)
            self.particles.append(Particle(x, y, 0.6, math.cos(a) * sv, math.sin(a) * sv, random.uniform(1, 6),
                                           random.uniform(0.6, 1.3), random.uniform(1.4, 2.6),
                                           random.choice([(255, 210, 90), (255, 130, 40), (255, 245, 200)]),
                                           'fire', self.t_fire, grav=-1.5, drag=2.2))
        for _ in range(int(30 * fxm * k)):                       # grzyb dymu
            a, sv = random.uniform(0, 6.28), random.uniform(0.2, 1.2)
            self.particles.append(Particle(x, y, 1.0, math.cos(a) * sv, math.sin(a) * sv, random.uniform(3, 7),
                                           random.uniform(1.6, 2.6), random.uniform(1.5, 2.8), (50, 40, 50),
                                           'smoke', self.t_smoke, grav=1.5, drag=1.2))
        for _ in range(int(90 * fxm * k)):
            a, sv = random.uniform(0, 6.28), random.uniform(4, 13)
            self.particles.append(Particle(x, y, 0.6, math.cos(a) * sv, math.sin(a) * sv, random.uniform(3, 12),
                                           random.uniform(.6, 1.4), random.uniform(.2, .45),
                                           (255, 220, 150), 'spark', self.t_spark, grav=12, bounce=True))
        sp = self.cam.project(x, y, GEM_Z)
        if sp:
            self.wave(sp[0], sp[1], 1.3 * k)
            self.wave(sp[0], sp[1], 0.9 * k, (255, 200, 120), 0.12)
            self.crack(sp[0], sp[1], 0.55 * k)
            self.debris_burst(sp[0], sp[1], int(10 * k))

    def collect_bonus(self, kind, x, y):
        self.sfx.play('powerup')
        self.ring(x, y, 0.3, 3.0, (255, 220, 120), 0.6)
        self.light(x, y, 1.5, 1.5, (1.0, 0.9, 0.5), 1.5)
        if kind == 'mult':
            self.mult_up(x, y)
            return
        if kind == 'x2':
            self.mult_t, txt, grp = 15.0, tr("PUNKTY x2!"), 'bonus_x2'
        elif kind == 'time':
            self.time_left, txt, grp = min(self.time_cap(), self.time_left + 5), "+5 s", 'bonus_time'
        elif kind == 'moves':
            self.moves_left, txt, grp = self.moves_left + 3, tr("+3 ruchy"), 'bonus_moves'
        else:
            self.score, txt, grp = self.score + 250, "+250", 'bonus_gold'
        self.shout(grp)
        self.popups.append([txt, x, y - 0.4, 0.0, (255, 230, 120)])
        sp = self.cam.project(x, y, GEM_Z)
        if sp:
            self.fw_burst(sp[0], sp[1], 0.7, True, 'glitter', (255, 220, 120))
            for i in range(6):                                  # iskry lecace do panelu wyniku
                self.debris.append({'mode': 'fly', 'x0': sp[0], 'y0': sp[1], 'x1': self.hud_x,
                                    'y1': self.oh * 0.27, 't': -i * 0.05, 'dur': 0.7,
                                    'bend': random.uniform(-0.3, 0.3) * self.oh})

    # --- fajerwerki i kule ognia -----------------------------------------------
    def boom(self, x, y, z=0.6, size=1.5, life=0.55, col=(255, 255, 255), wait=0.0):
        """Animowana kula ognia w swiecie planszy."""
        if self.settings['effects'] == 'low' and size < 2.5:
            return
        p = Particle(x, y, z, 0, 0, 0.4, life, size, col, 'expl', self.t_expl)
        p.va = random.uniform(-60, 60)
        p.wait = max(0.0, wait)
        self.particles.append(p)

    def fw_level(self):
        return EFFECTS.index(self.settings['effects'])

    def launch_fw(self, front=False):
        if self.in_demo:
            return
        oh = self.oh
        p = SPart(random.uniform(0.06, 0.94) * self.ow, oh * 1.02, random.uniform(-0.06, 0.06) * oh,
                  -random.uniform(1.15, 1.55) * oh, 4.0, random.uniform(0.7, 1.4), random.choice(GEM_UI[:KINDS]),
                  'rocket', front, grav=0.5 * oh)
        p.ty = random.uniform(0.1, 0.5) * oh
        self.sparts.append(p)

    def barrage(self, n, front=True):
        """Salwa fajerwerkow wybuchajacych w roznych miejscach ekranu."""
        if self.in_demo:
            return
        if self.fw_level() == 0:
            n = min(n, 2)
        for i in range(n):
            p = SPart(random.uniform(0.08, 0.92) * self.ow, random.uniform(0.08, 0.7) * self.oh, 0, 0,
                      i * random.uniform(0.04, 0.12), random.uniform(0.9, 1.6), random.choice(GEM_UI[:KINDS]),
                      'pending', front)
            self.sparts.append(p)

    def nova(self, front=False):
        if self.in_demo:
            return
        oh = self.oh
        x, y = random.uniform(0.1, 0.9) * self.ow, random.uniform(0.1, 0.8) * oh
        col = random.choice(GEM_UI[:KINDS])
        self.sparts.append(SPart(x, y, 0, 0, 1.1, random.uniform(0.6, 1.1) * oh, col, 'nova', front))
        self.fw_burst(x, y, 1.3, front, 'sphere', col)

    def fw_burst(self, x, y, size=1.0, front=False, kind=None, col=None):
        oh = self.oh
        kind = kind or random.choice(('sphere', 'sphere', 'ring', 'palm', 'crossette', 'glitter'))
        col = col or random.choice(GEM_UI[:KINDS])
        col2 = random.choice(GEM_UI[:KINDS])
        mult = (0.6, 1.0, 1.4)[self.fw_level()]
        n = int({'sphere': 70, 'ring': 48, 'palm': 14, 'crossette': 12, 'glitter': 60}[kind] * size * mult)
        sp = 0.32 * oh * size
        for i in range(n):
            a = i * 6.283 / n if kind == 'ring' else random.uniform(0, 6.283)
            if kind in ('sphere', 'glitter'):
                v = sp * random.uniform(0.5, 1.0)
            elif kind == 'ring':
                v = sp
            else:
                v = sp * random.uniform(0.9, 1.25)
            mode = 'streak' if kind == 'palm' else 'glitter' if kind == 'glitter' else 'spark'
            life = 1.7 if kind == 'palm' else random.uniform(1.0, 1.7)
            p = SPart(x, y, math.cos(a) * v, math.sin(a) * v, life, (0.032 if kind == 'palm' else 0.018) * oh * size,
                      col if i % 3 else col2, mode, front, grav=0.22 * oh, drag=0.9 if kind == 'palm' else 1.4)
            if kind == 'crossette':
                p.split, p.life, p.max = True, 0.55, 0.55
            self.sparts.append(p)
        self.sparts.append(SPart(x, y, 0, 0, 0.35, 0.45 * oh * size, col, 'flash', front))
        self.sparts.append(SPart(x, y, 0, 0, 0.45, 0.7 * oh * size, col, 'ring', front))
        if self.fw_snd_t <= 0:
            self.sfx.play(random.choice(('firework', 'firework2')), (0.4 if front else 0.18) * min(1.4, size))
            self.fw_snd_t = 0.12

    def update_fireworks(self, dt):
        self.fw_snd_t -= dt
        self.energy = max(0.0, min(8.0, self.energy) - self.energy * 0.5 * dt)
        lvl = self.fw_level()
        if lvl > 0 and not (self.screen == 'game' and self.paused):
            self.fw_timer -= dt * (1 + self.energy) * (1.7 if lvl == 2 else 1.0)
            if self.fw_timer <= 0:
                self.fw_timer = random.uniform(0.45, 1.3)
                if random.random() < 0.12:
                    self.nova()
                else:
                    self.launch_fw(front=lvl == 2 and random.random() < 0.12)
        oh = self.oh
        new, keep = [], []
        for p in self.sparts:
            if p.mode == 'rocket':
                p.vy += p.grav * dt
                p.x += p.vx * dt
                p.y += p.vy * dt
                if random.random() < 0.8:
                    new.append(SPart(p.x, p.y, random.uniform(-.03, .03) * oh, random.uniform(0, .06) * oh, 0.5,
                                     0.01 * oh, (255, 220, 170), 'spark', p.front, grav=0.15 * oh, drag=2))
                if p.y <= p.ty or p.vy >= -0.15 * oh:
                    self.fw_burst(p.x, p.y, p.size, p.front, col=p.col)
                    continue
                keep.append(p)
                continue
            p.life -= dt
            if p.life <= 0:
                if p.mode == 'pending':
                    self.fw_burst(p.x, p.y, p.size, p.front, col=p.col)
                elif p.split:
                    for j in range(4):
                        a = p.ph + j * 1.571
                        new.append(SPart(p.x, p.y, math.cos(a) * 0.12 * oh, math.sin(a) * 0.12 * oh, 0.7,
                                         p.size * 0.8, p.col, 'spark', p.front, grav=0.2 * oh, drag=1.2))
                continue
            if p.mode in ('spark', 'streak', 'glitter'):
                f = max(0.0, 1 - p.drag * dt)
                p.vx *= f
                p.vy = p.vy * f + p.grav * dt
                p.x += p.vx * dt
                p.y += p.vy * dt
            keep.append(p)
        cap = (500, 1000, 1700)[lvl]
        keep += new
        self.sparts = keep[-cap:]

    def draw_sparts(self, front):
        for p in self.sparts:
            if p.front != front or p.mode in ('pending',):
                continue
            k = p.life / p.max
            if p.mode == 'spark':
                self.add(self.t_glow, p.x, p.y, p.size * (1.4 + 1.2 * k), p.col, 230 * k ** 0.6)
            elif p.mode == 'glitter':
                if random.random() < 0.6:
                    self.add(self.t_star, p.x, p.y, p.size * 2.2, (255, 255, 255), 255 * k, p.ph * 50)
                self.add(self.t_glow, p.x, p.y, p.size * 1.6, p.col, 180 * k)
            elif p.mode == 'streak':
                self.seg(self.t_beam, p.x - p.vx * 0.07, p.y - p.vy * 0.07, p.x, p.y, p.size, p.col, 255 * k)
                self.add(self.t_glow, p.x, p.y, p.size * 2, (255, 240, 200), 200 * k)
            elif p.mode == 'rocket':
                self.add(self.t_glow, p.x, p.y, 0.04 * self.oh, (255, 230, 180), 255)
            elif p.mode == 'flash':
                self.add(self.t_glow, p.x, p.y, p.size * (0.6 + (1 - k)), p.col, 255 * k)
                self.add(self.t_glow, p.x, p.y, p.size * 0.4, (255, 255, 255), 255 * k)
            elif p.mode == 'ring':
                self.add(self.t_ring, p.x, p.y, p.size * ease(1 - k), p.col, 200 * k)
            elif p.mode == 'nova':
                e = 1 - k
                self.add(self.t_rays, p.x, p.y, p.size * (0.5 + e), p.col, 200 * k, p.ph * 40 + e * 60)
                self.add(self.t_glow, p.x, p.y, p.size * 0.6 * (0.5 + e), (255, 255, 255), 220 * k)

    # --- efekty ekranowe ------------------------------------------------------
    def reset_screen_fx(self):
        self.cracks, self.strikes, self.waves, self.debris = [], [], [], []
        self.slowmo = self.punch = 0.0

    def hitstop(self, t):
        if self.in_demo:
            return
        self.slowmo = max(self.slowmo, t * self.settings['shake'])

    def kick(self, a):
        if self.in_demo:
            return
        self.punch = max(self.punch, a)

    def wave(self, sx, sy, size, col=None, delay=0.0):
        self.waves.append([sx, sy, -delay, 0.65, size * max(self.ow, self.oh) * 1.6, col])

    def scorch(self, x, y, size):
        self.flats.append({'tex': self.t_smoke, 'x': x, 'y': y, 't': 0, 'dur': 3.5, 's0': size, 's1': size * 1.15,
                           'col': (25, 12, 8), 'a': 210, 'ang': random.uniform(0, 6.28)})

    def sky_strike(self, x, y, col, delay=0.0):
        """Piorun z gory ekranu w punkt planszy."""
        self.scorch(x, y, 1.3)
        self.light(x, y, 2.0, 1.6, (0.7, 0.85, 1.0), 2.0)
        self.ring(x, y, 0.4, 3.0, col, 0.45, -delay)
        self.boom(x, y, 0.6, 2.6, 0.6, (200, 225, 255), wait=-delay)
        self.do_flash(0.18, (200, 220, 255))
        if len(self.strikes) < 40:
            self.strikes.append({'x': x, 'y': y, 't': delay, 'dur': 0.5, 'col': col,
                                 'ox': random.uniform(-0.3, 0.3)})
        for _ in range(int(12 * self.fxm)):
            a, sv = random.uniform(0, 6.28), random.uniform(2, 7)
            self.particles.append(Particle(x, y, 0.4, math.cos(a) * sv, math.sin(a) * sv, random.uniform(3, 9),
                                           random.uniform(.4, .9), random.uniform(.15, .35), col, 'spark',
                                           self.t_spark, grav=14, bounce=True))

    def crack(self, sx, sy, size):
        """Pekniecia 'szyby' ekranu rozchodzace sie od punktu uderzenia."""
        segs = []
        L = size * self.oh

        def ray(x, y, ang, length, w, depth):
            n = 7
            step = length / n
            for _ in range(n):
                ang += random.uniform(-0.45, 0.45)
                nx, ny = x + math.cos(ang) * step, y + math.sin(ang) * step
                segs.append((x, y, nx, ny, w))
                if depth < 2 and random.random() < 0.28:
                    ray(nx, ny, ang + random.choice((-1, 1)) * random.uniform(0.5, 1.1), length * 0.45, w * 0.6,
                        depth + 1)
                x, y, w = nx, ny, w * 0.85

        count = random.randint(6, 9)
        for i in range(count):
            ray(sx, sy, i * 2 * math.pi / count + random.uniform(-0.3, 0.3), L * random.uniform(0.6, 1.0),
                max(2.0, 6 * self.u), 0)
        self.cracks.append({'segs': segs, 't': 0.0, 'dur': 1.8, 'x': sx, 'y': sy, 's': L})
        self.sfx.play('crack')

    def debris_burst(self, sx, sy, n):
        """Odlamki lecace prosto w gracza."""
        for _ in range(int(n * self.fxm) + 2):
            a = random.uniform(0, 6.28)
            sv = random.uniform(0.3, 0.9) * self.oh
            self.debris.append({'mode': 'shard', 'x': sx, 'y': sy, 'vx': math.cos(a) * sv, 'vy': math.sin(a) * sv,
                                's': 0.05 * self.oh, 'g': random.uniform(1.8, 3.2), 'kind': random.randrange(KINDS),
                                'rot': random.random(), 'vr': random.uniform(-3, 3), 't': 0.0, 'dur': 0.9})

    def update_screen_fx(self, dt):
        self.punch = max(0.0, self.punch - dt * 3)
        for c in self.cracks:
            c['t'] += dt
        self.cracks = [c for c in self.cracks if c['t'] < c['dur']]
        for st in self.strikes:
            st['t'] += dt
        self.strikes = [st for st in self.strikes if st['t'] < st['dur']]
        for w in self.waves:
            w[2] += dt
        self.waves = [w for w in self.waves if w[2] < w[3]]
        for d in self.debris:
            d['t'] += dt
            if d['mode'] == 'shard' and d['t'] > 0:
                d['x'] += d['vx'] * dt
                d['y'] += d['vy'] * dt
                d['s'] *= 1 + d['g'] * dt
                d['rot'] += d['vr'] * dt
        self.debris = [d for d in self.debris if d['t'] < d['dur']]

    # --- efekty specjalnych kamieni ----------------------------------------
    def light(self, x, y, inten, radius, color, decay=2.5):
        if len(self.lights) < 80:
            self.lights.append([x, y, inten, radius, color, decay])

    def do_flash(self, a, col=(255, 255, 255)):
        if self.in_demo:
            return
        a = min(a, 0.75 - self.flash * 0.5) if self.flash > 0 else a      # blyski nie sumuja sie do bieli
        if not self.settings.get('flash', True):
            a *= 0.2                                     # ograniczone blyski (opcja dostepnosci)
        if a > self.flash:
            self.flash, self.flash_col = a, col

    @staticmethod
    def wx(c):
        return c - HC

    def ring(self, x, y, s0, s1, col, dur=0.5, delay=0.0, tex=None):
        self.flats.append({'tex': tex or self.t_ring, 'x': x, 'y': y, 't': -delay, 'dur': dur,
                           's0': s0, 's1': s1, 'col': col})

    def special_cells(self, cell, g):
        r, c = cell
        x, y = self.wx(c), self.wx(r)
        col = GEM_UI[g.kind]
        fxm = self.fxm
        if g.special == 'bomb':
            self.sfx.play('bomb')
            self.shout('boom')
            self.energy += 1.0
            self.boom(x, y, 0.8, 5.5, 0.9)
            for i in range(int(6 * self.fxm)):
                a = random.uniform(0, 6.28)
                self.boom(x + math.cos(a) * 1.2, y + math.sin(a) * 1.2, 0.6, random.uniform(1.8, 2.8), 0.6,
                          wait=random.uniform(0.04, 0.3))
            self.scorch(x, y, 2.6)
            self.hitstop(0.06)
            self.kick(0.35)
            self.flats.append({'tex': self.t_rays, 'x': x, 'y': y, 't': 0, 'dur': 0.6, 's0': 1.0, 's1': 7.0,
                               'col': (255, 200, 120)})
            sp = self.cam.project(x, y, GEM_Z)
            if sp:
                self.wave(sp[0], sp[1], 0.55)
            for _ in range(int(30 * fxm)):                  # deszcz zaru
                a, sv = random.uniform(0, 6.28), random.uniform(1, 5)
                self.particles.append(Particle(x, y, 0.8, math.cos(a) * sv, math.sin(a) * sv, random.uniform(6, 12),
                                               random.uniform(1.5, 2.6), random.uniform(.12, .22),
                                               (255, 150, 60), 'spark', self.t_spark, grav=5, drag=0.6))
            self.sfx.play('shatter', 0.6)
            self.shake = max(self.shake, 0.8)
            self.do_flash(0.45, (255, 220, 160))
            self.light(x, y, 2.5, 2.6, (1.0, 0.7, 0.3), 1.6)
            self.ring(x, y, 0.5, 6.0, (255, 200, 120), 0.6)
            self.ring(x, y, 0.5, 4.0, col, 0.6, 0.12)
            self.ring(x, y, 4.0, 2.0, (255, 160, 60), 0.7, tex=self.t_glow)
            for _ in range(int(26 * fxm)):                  # kula ognia
                a, s = random.uniform(0, 6.28), random.uniform(0.5, 3)
                self.particles.append(Particle(x, y, 0.6, math.cos(a) * s, math.sin(a) * s, random.uniform(1, 4),
                                               random.uniform(0.5, 1.0), random.uniform(0.9, 1.6),
                                               random.choice([(255, 200, 80), (255, 130, 40), (255, 240, 180)]),
                                               'fire', self.t_fire, grav=-1.0, drag=2.5))
            for _ in range(int(14 * fxm)):                  # dym
                a, s = random.uniform(0, 6.28), random.uniform(0.3, 1.5)
                self.particles.append(Particle(x, y, 0.8, math.cos(a) * s, math.sin(a) * s, random.uniform(1, 2.5),
                                               random.uniform(1.2, 2.0), random.uniform(1.0, 1.8), (60, 50, 60),
                                               'smoke', self.t_smoke, grav=-0.6, drag=1.5))
            for _ in range(int(40 * fxm)):                  # iskry odbijajace sie od planszy
                a, s = random.uniform(0, 6.28), random.uniform(3, 9)
                self.particles.append(Particle(x, y, 0.5, math.cos(a) * s, math.sin(a) * s, random.uniform(2, 8),
                                               random.uniform(.5, 1.1), random.uniform(.2, .4),
                                               (255, 220, 150), 'spark', self.t_spark, grav=12, bounce=True))
            return {(r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= r + i < N and 0 <= c + j < N}
        if g.special == 'star':
            self.sfx.play('star')
            self.sfx.play('thunder', 0.5)
            self.shout('zap')
            self.energy += 0.8
            for i in range(N):                             # lancuch eksplozji wzdluz promieni
                self.boom(self.wx(i), y, 0.5, 2.0, 0.55, wait=abs(i - c) * 0.045)
                self.boom(x, self.wx(i), 0.5, 2.0, 0.55, wait=abs(i - r) * 0.045)
            self.hitstop(0.05)
            self.kick(0.25)
            sp = self.cam.project(x, y, GEM_Z)
            if sp:
                self.wave(sp[0], sp[1], 0.5, col)
            for i in range(N):                             # luki elektryczne po promieniach
                if random.random() < 0.5:
                    self.bolts.append({'x': x, 'y': y, 'x2': self.wx(i), 'y2': y, 't': 0.0, 'dur': 0.35, 'col': col})
                if random.random() < 0.5:
                    self.bolts.append({'x': x, 'y': y, 'x2': x, 'y2': self.wx(i), 't': 0.0, 'dur': 0.35, 'col': col})
            self.shake = max(self.shake, 0.5)
            self.do_flash(0.3, col)
            self.flats.append({'kind': 'beam', 'x': x, 'y': y, 't': 0, 'dur': 0.65, 'col': col})
            for i in range(N):
                self.light(self.wx(i), y, 1.2, 1.0, (1, 1, 1), 2.2)
                self.light(x, self.wx(i), 1.2, 1.0, (1, 1, 1), 2.2)
            for i in range(int(40 * fxm)):
                along = random.uniform(-4, 4)
                px, py = (along, y) if i % 2 == 0 else (x, along)
                self.particles.append(Particle(px, py, 0.4, random.uniform(-1, 1), random.uniform(-1, 1),
                                               random.uniform(2, 6), random.uniform(.4, .9), random.uniform(.2, .45),
                                               col, 'spark', self.t_spark, grav=10, bounce=True))
            return {(r, i) for i in range(N)} | {(i, c) for i in range(N)}
        if g.special == 'storm':
            cand = [(i, j) for i in range(N) for j in range(N) if self.grid[i][j] and (i, j) != cell]
            targets = set(random.sample(cand, min(9, len(cand))))
            self.storm_fx(cell, targets)
            return targets | {cell}
        if g.special == 'prism':
            counts = [0] * KINDS
            for row in self.grid:
                for gg in row:
                    if gg and gg.kind < KINDS:
                        counts[gg.kind] += 1
            k = counts.index(max(counts))
            cells = {(i, j) for i in range(N) for j in range(N) if self.grid[i][j] and self.grid[i][j].kind == k}
            self.prism_fx(cell, cells)
            return cells
        return set()

    def prism_fx(self, src, cells):
        self.sfx.play('prism')
        self.shout('rainbow')
        self.hitstop(0.08)
        self.kick(0.4)
        sp = self.cam.project(self.wx(src[1]), self.wx(src[0]), GEM_Z)
        if sp:
            self.wave(sp[0], sp[1], 0.8)
            self.crack(sp[0], sp[1], 0.35)
        for c in random.sample(sorted(cells), min(6, len(cells))):
            self.sky_strike(self.wx(c[1]), self.wx(c[0]), rainbow_col(random.random(), 170, 85))
        self.do_flash(0.5, (220, 200, 255))
        self.shake = max(self.shake, 0.4)
        x, y = self.wx(src[1]), self.wx(src[0])
        for i in range(4):
            self.ring(x, y, 0.5, 7.0, GEM_UI[(i * 2) % KINDS], 0.7, i * 0.1)
        self.energy += 1.5
        for c in cells:
            if c != src:
                self.bolts.append({'x': x, 'y': y, 'x2': self.wx(c[1]), 'y2': self.wx(c[0]), 't': 0.0, 'dur': 0.5})
                self.boom(self.wx(c[1]), self.wx(c[0]), 0.6, 2.0, 0.55, rainbow_col(random.random(), 200, 55),
                          wait=random.uniform(0.05, 0.35))
                self.light(self.wx(c[1]), self.wx(c[0]), 0.8, 0.8, (0.8, 0.8, 1.0), 2.0)

    def apply_clear(self, clear, creates):
        g = self.grid
        queue = [c for c in clear if g[c[0]][c[1]] and g[c[0]][c[1]].special]
        done = set()
        while queue:
            cell = queue.pop()
            if cell in done:
                continue
            done.add(cell)
            gem = g[cell[0]][cell[1]]
            if gem is None or not gem.special:
                continue
            for cc in self.special_cells(cell, gem):
                if cc not in clear:
                    clear.add(cc)
                    gg = g[cc[0]][cc[1]]
                    if gg and gg.special:
                        queue.append(cc)
        if self.mode == 'butterfly' and self.cascade == 1 and not self.flutter_chain:
            self.need_flutter = True
        if self.mode == 'ice':
            self.melt(clear)
        if self.mode == 'mine':
            self.hit_rocks(clear)
        if self.mode == 'blitz' and self.cascade == 1:   # blitz: zbicie zaraz po poprzednim podnosi tempo
            self.bz_combo = min(5, self.bz_combo + 1) if self.bz_timer > 0 else 1
            self.bz_timer = 2.5
            if self.bz_combo >= 2:
                self.popups.append([tr("TEMPO x{}", self.bz_combo), 0, -3.2, 0.0, (255, 220, 90)])
        per = int(10 * self.cascade * self.diff['mult'] * self.mult * (2 if self.mult_t > 0 else 1)
                  * (1.5 if self.hyper > 0 else 1) * (self.bz_combo if self.mode == 'blitz' else 1))
        score0 = self.score
        if self.cascade == 4:
            self.storm_reward = True
        n = 0
        hit_kinds = [g[r][c].kind for (r, c) in clear if g[r][c]]
        for (r, c) in sorted(clear):
            gem = g[r][c]
            if gem is None:
                continue
            if (r, c) in self.poison:                    # zbicie na zatrutym polu oczyszcza je
                self.poison.discard((r, c))
                self.poison_cleaned = True
                self.ring(self.wx(c), self.wx(r), 0.3, 1.8, (120, 255, 120), 0.5)
                self.sfx.play('powerup', 0.4)
            if gem.lock > 0:                             # lancuch peka, kamien zostaje
                gem.lock -= 1
                gem.flash = 1.0
                self.chains_broken += 1
                self.chain_burst(r, c)
                continue
            if gem.fire:                                 # ugaszony ogien: boss traci dodatkowo
                gem.fire = 0
                self.popups.append([tr("UGASZONY!"), self.wx(c), self.wx(r) - 0.3, 0.0, (255, 200, 120)])
                self.ring(self.wx(c), self.wx(r), 0.3, 1.8, (255, 150, 60), 0.5)
                self.sfx.play('powerup', 0.4)
            if gem.timer != 0:                           # bomba rozbrojona
                self.defused += 1
                self.popups.append([tr("ROZBROJONA!"), self.wx(c), self.wx(r) - 0.3, 0.0, (120, 255, 160)])
                self.sfx.play('powerup', 0.7)
            if gem.special in COIN_SPECIAL:              # wybuch kamienia specjalnego - monety
                self.earn(COIN_SPECIAL[gem.special], self.wx(c), self.wx(r))
            if gem.kind < len(self.collected):
                self.collected[gem.kind] += 1
            if not (self.chain and (r, c) in self.chain['dead']):
                self.kill_gem(gem, r, c)
            self.popups.append([f"+{per}", self.wx(c), self.wx(r), 0.0, GEM_UI[gem.kind]])
            if gem.bonus:
                self.collect_bonus(gem.bonus, self.wx(c), self.wx(r))
            g[r][c] = None
            n += 1
        for (r, c), (kind, special) in creates.items():
            ng = Gem(kind, special, r, c)
            ng.flash = 1.0
            g[r][c] = ng
            x, y = self.wx(c), self.wx(r)
            self.ring(x, y, 0.3, 2.5, GEM_UI[kind])
            self.light(x, y, 1.5, 1.5, (1, 1, 1), 2)
            self.sfx.play('make')
            self.shout(special + '_made')
            self.gstats['specials'] += 1
            self.special_tip(special)
            self.power_banner(tr(SPECIAL_NAMES[special]), "", 2, SPECIAL_COLS[special])
        self.score += n * per + 50 * len(creates)
        self.energy += n * 0.05
        if clear:
            cx = sum(c for r, c in clear) / len(clear)
            cy = sum(r for r, c in clear) / len(clear)
            if self.cascade >= 2 or n >= 5:                  # plansza faluje jak tafla wody
                self.add_ripple(self.wx(cx), self.wx(cy), min(0.55, 0.1 * min(self.cascade, 5) + 0.012 * n))
        self.score_streams(clear)
        if self.cascade >= 3 and clear:                  # kaskada - monety (im dluzsza, tym wiecej)
            self.earn(4 * (self.cascade - 2), self.wx(cx), self.wx(cy))
        if clear and n:                                  # staly dochod: moneta co kilka zbitych kamieni
            self.gem_coin = getattr(self, 'gem_coin', 0) + n
            if self.gem_coin >= COIN_GEMS:
                self.earn(self.gem_coin // COIN_GEMS, self.wx(cx), self.wx(cy))
                self.gem_coin %= COIN_GEMS
        if self.cascade >= 5 or (self.hyper > 0 and self.cascade >= 2):
            self.start_hyper(1.5 if self.cascade < 4 else 2.5)     # wielkie kombo / kombo w hiperze
        if self.cascade >= 6 and clear:
            sp = self.cam.project(self.wx(cx), self.wx(cy), GEM_Z)
            if sp:
                self.request_shatter(sp[0], sp[1])
        st = self.progress['stats']
        st['gems'] = st.get('gems', 0) + n
        gs = self.__dict__.get('gstats')
        if gs is not None:
            gs['gems'] += n
            gs['casc'] = max(gs['casc'], self.cascade)
        if st['gems'] >= 1000:
            self.achieve('gems1000')
        if st['gems'] >= 10000:
            self.achieve('gems10000')
        if self.cascade >= 5:
            self.achieve('cascade5')
        if self.cascade >= 8:
            self.achieve('cascade8')
        if any(sp == 'prism' for _, sp in creates.values()):
            self.achieve('prism')
        if self.mode == 'versus' and self.cascade == 3:
            self.vs_attack()
        if self.boss and self.score > score0:
            self.boss_damage(self.score - score0, clear, hit_kinds)
        if n >= 15:
            self.shout('massive')
        if self.cascade >= 3:
            self.barrage(min(6, self.cascade - 1), front=True)
        if self.mode == 'timed' and not self.finale:     # ostatnie wybuchy nie dodaja czasu
            self.time_left = min(self.time_cap(), self.time_left + n * 0.3)
        self.sfx.play(f'match{min(9, self.cascade - 1)}')
        if self.cascade >= 2:
            group = f"c{min(7, self.cascade)}"
            key = self.voice.pick(group)[0]
            word = lg.VOICE_TEXTS[lg.lang()][group][int(key.rsplit('_', 1)[1])]   # napis = okrzyk lektora
            tier = 1 if self.cascade < 4 else 2 if self.cascade < 6 else 3
            self.power_banner(word, tr("Kaskada x{}", self.cascade), tier, CASCADE_COLS[min(5, self.cascade) - 2])
            self.shout(group, key)
            if self.cascade >= 4:
                self.do_flash(0.2, (255, 240, 200))
        if self.shouts:
            prio, group, key = max(self.shouts)
            self.shouts = []
            if key is None:
                key = self.voice.pick(group)[0]
            self.voice.play(key, important=False)
        if not self.level_pending and self.score >= self.lvl_goal and self.mode in LEVEL_MODES:
            self.level_pending = True
            self.earn(20, 0.0, 0.0)                      # ukonczony etap
            if self.finale:
                self.achieve('h_finale')
            elif (self.mode in MOVE_MODES and self.moves_left <= 0) or (self.mode in TIME_MODES and self.time_left < 1):
                self.achieve('h_last')
        self.phase = 'clear'
        self.timer = 0.2

    def shout(self, group, key=None):
        """Kandydat na okrzyk lektora w biezacym zbiciu."""
        self.shouts.append((SHOUT_PRIO.get(group, 0), group, key))

    def kill_gem(self, gem, r, c):
        x, y = self.wx(c), self.wx(r)
        if gem.fly:
            self.free_butterfly(gem, x, y)
        col = GEM_UI[gem.kind] if gem.kind < KINDS else random.choice(GEM_UI[:KINDS])
        z = GEM_Z + gem.z
        self.particles.append(Particle(x, y, z, 0, 0, 0, 0.3, GEM_SIZE, col, 'pop', kind=gem.kind))
        self.boom(x, y, z, 1.7 * min(1.3, self.fxm), 0.5)
        if self.shard_budget > 0:                       # odlamki 3D odbijajace sie od planszy
            self.shard_budget -= int(8 * self.fxm)
            for _ in range(int(8 * self.fxm)):
                a, sp = random.uniform(0, 6.28), random.uniform(1.2, 4.5)
                q = Particle(x, y, z, math.cos(a) * sp, math.sin(a) * sp, random.uniform(3, 8),
                             random.uniform(1.3, 2.1), random.uniform(0.08, 0.16), col, 'shard', grav=16, bounce=True)
                q.vr, q.va = random.uniform(-4, 4), random.uniform(-500, 500)
                self.particles.append(q)
        self.ring(x, y, 0.4, 1.6, col, 0.4)
        self.light(x, y, 0.6, 0.9, tuple(v / 255 for v in col), 3)
        fxm = self.fxm
        for _ in range(max(1, int(3 * fxm))):           # odlamki - male kamienie
            a, s = random.uniform(0, 6.28), random.uniform(0.8, 2.5)
            self.particles.append(Particle(x, y, z, math.cos(a) * s, math.sin(a) * s, random.uniform(3, 7),
                                           random.uniform(0.9, 1.4), random.uniform(0.25, 0.38), col, 'gem',
                                           grav=16, bounce=True, kind=gem.kind))
        for _ in range(int(9 * fxm)):
            a, s = random.uniform(0, 6.28), random.uniform(1.0, 4.0)
            self.particles.append(Particle(x, y, z, math.cos(a) * s, math.sin(a) * s, random.uniform(1, 5),
                                           random.uniform(.35, .8), random.uniform(.15, .3), col, 'spark',
                                           self.t_spark, grav=9))

    def banner(self, text, sub=""):
        self.banners = [b for b in self.banners if b['combo']]
        self.banners.append({'text': text, 'sub': sub, 't': 0.0, 'dur': 2.2, 'combo': False})

    def collapse(self):
        g = self.grid
        rock = self.rock if self.mode == 'mine' else None
        for c in range(N):
            write = N - 1
            if rock:                                     # kopalnia: kazdy odcinek miedzy skalami osobno
                write, r = -1, N - 1
                while r >= 0:
                    while r >= 0 and rock[r][c]:
                        r -= 1
                    if r < 0:
                        break
                    bottom = r
                    while r >= 0 and not rock[r][c]:
                        r -= 1
                    top = r + 1
                    w = bottom
                    for rr in range(bottom, top - 1, -1):
                        if g[rr][c]:
                            if rr != w:
                                g[w][c], g[rr][c] = g[rr][c], None
                            w -= 1
                    if top == 0:                         # tylko odcinek otwarty ku gorze dostaje nowe kamienie
                        write = w
            elif self.holes:                             # mutacja: kamienie spadaja nad wycietymi polami
                rows = [r for r in range(N - 1, -1, -1) if (r, c) not in self.holes]
                gems = [g[r][c] for r in rows if g[r][c]]
                for r in rows:
                    g[r][c] = None
                for r, gem in zip(rows, gems):
                    g[r][c] = gem
                free = rows[len(gems):]
            else:
                for r in range(N - 1, -1, -1):
                    if g[r][c]:
                        if r != write:
                            g[write][c], g[r][c] = g[r][c], None
                        write -= 1
            if rock or not self.holes:
                free = list(range(write, -1, -1))
            for i, r in enumerate(free):
                if self.mode in NO_REFILL:                   # zagadki i wieza: zbite kamienie nie wracaja
                    break
                ng = Gem(self.rng.randrange(self.kinds), None, r, c)
                if self.mode == 'blitz' and self.rng.random() < 0.07:          # blitz: deszcz mocy
                    sp = self.rng.choice(('bomb', 'star', 'bomb', 'star', 'prism'))
                    ng.special = sp
                    if sp == 'prism':
                        ng.kind = PRISM
                ng.z = 4.5 + i * 0.9 + random.uniform(0, 0.4)
                ng.vz = -3.0
                ng.rot = random.random()
                ng.spin = 1.2
                g[r][c] = ng
                if self.storm_reward:
                    ng.special, ng.flash, self.storm_reward = 'storm', 1.0, False
                    self.achieve('storm')
                    self.gstats['specials'] += 1
                    self.special_tip('storm')
                    self.power_banner(tr(SPECIAL_NAMES['storm']), "", 2, SPECIAL_COLS['storm'])
                    self.shout('storm_made')
                elif self.rng.random() < 0.035 and self.count_bonus() < 2 and self.mode != 'versus':
                    opts = ['gold', {'timed': 'time', 'classic': 'moves', 'adventure': 'moves'}.get(self.mode, 'gold')]
                    ng.bonus = self.rng.choice(opts)
                elif self.mode == 'classic' and self.level >= 3 and self.rng.random() < 0.03:
                    ng.lock = 1                          # od 3. etapu: kamienie w lancuchach
        if self.shouts:
            self.voice.play(self.voice.pick(max(self.shouts)[1])[0], important=False)
            self.shouts = []

    def count_fly(self):
        return sum(1 for row in self.grid for gg in row if gg and gg.fly)

    def count_bonus(self):
        return sum(1 for row in self.grid for gg in row if gg and gg.bonus)

    def update_fall(self, dt):
        moving = landed = arrived = False
        skip = {q['a'] for q in self.qswaps} | {q['b'] for q in self.qswaps}
        for r in range(N):
            for c in range(N):
                gem = self.grid[r][c]
                if gem is None or (r, c) in skip:
                    continue
                gem.x = float(c)
                if gem.y < r:
                    gem.vy = min(gem.vy + 40 * dt, 22)
                    gem.y += gem.vy * dt
                    if gem.y >= r:
                        gem.y, gem.vy, gem.squash = float(r), 0.0, 1.0
                        landed = True
                    else:
                        moving = True
                else:
                    gem.y, gem.vy = float(r), 0.0
                if gem.z > 0 or gem.vz != 0:
                    gem.vz -= 38 * dt
                    gem.z += gem.vz * dt
                    if gem.z <= 0:
                        if gem.vz < -7:
                            gem.z, gem.vz, gem.squash = 0.0, -gem.vz * 0.28, 1.0
                            self.ring(self.wx(c), self.wx(r), 0.6, 1.5, (200, 200, 255), 0.35)
                            arrived = True
                        else:
                            gem.z, gem.vz = 0.0, 0.0
                    if gem.z > 0 or gem.vz != 0:
                        moving = True
        if landed:
            self.sfx.play('land')
        if arrived:
            self.sfx.play('arrive')
        return not moving

    # --- mutacja: plansza zmienia ksztalt ---------------------------------------------------
    @staticmethod
    def mut_base():
        """Podstawowy ksztalt mutacji: srodkowe 6x6 - zewnetrzny pierscien jest miejscem na wypustki."""
        return {(r, c) for r in range(N) for c in range(N) if r in (0, N - 1) or c in (0, N - 1)}

    def mut_pattern(self):
        """Nowy ksztalt planszy: wypustki na zewnatrz, wciecia i dziury do srodka, sciete rogi."""
        R = random
        prev = self.holes
        full = {(r, c) for r in range(N) for c in range(N)}
        for _ in range(80):
            shape = full - self.mut_base()
            for _ in range(R.choice((2, 2, 3, 3, 4))):
                f = R.choice(('bulge', 'bulge', 'bulge', 'notch', 'notch', 'corner', 'hole'))
                side = R.randrange(4)
                ln = R.choice((1, 2, 2, 3, 4))
                pos = R.randrange(1, N - ln)
                cells = [[(0, pos + i), (N - 1, pos + i), (pos + i, 0), (pos + i, N - 1)][side] for i in range(ln)]
                if f == 'bulge':                         # wypustka: pola z pierscienia doklejone do brzegu
                    shape |= set(cells)
                elif f == 'notch':                       # karb: brzegowe pola srodka znikaja
                    dr, dc = [(1, 0), (-1, 0), (0, 1), (0, -1)][side]
                    shape -= {(r + dr, c + dc) for r, c in cells[:2]}
                elif f == 'corner':                      # sciety rog srodka
                    cr, cc = R.choice((1, N - 2)), R.choice((1, N - 2))
                    shape -= {(cr, cc), (cr, cc + (1 if cc == 1 else -1)), (cr + (1 if cr == 1 else -1), cc)} \
                        if R.random() < 0.5 else {(cr, cc)}
                else:                                    # dziura w srodku
                    r, c = R.randrange(2, N - 3), R.randrange(2, N - 3)
                    shape -= {(r, c), (r + 1, c), (r, c + 1), (r + 1, c + 1)} if R.random() < 0.4 else {(r, c)}
            holes = full - shape
            core_ok = all(sum((r, c) in shape for r in range(1, N - 1)) >= 4 for c in range(1, N - 1))
            core = (N - 2) ** 2
            if core * 0.8 <= len(shape) <= core + 18 and holes != prev and core_ok:
                return holes
        return self.mut_base()

    def mutate(self):
        """Plansza przybiera nowy ksztalt: kamienie na wycietych polach przepadaja, nowe pola dostaja kamienie."""
        new = self.mut_next if self.mut_next is not None else self.mut_pattern()
        gone, back = new - self.holes, self.holes - new
        for r, c in gone:
            gem = self.grid[r][c]
            if gem:
                x, y = self.wx(c), self.wx(r)
                self.boom(x, y, 0.5, 1.0, 0.4, GEM_UI[gem.kind] if gem.kind < KINDS else (255, 255, 255))
                self.ring(x, y, 0.2, 1.5, (255, 90, 120), 0.5)
            self.grid[r][c] = None
        for r, c in back:
            self.ring(self.wx(c), self.wx(r), 0.2, 1.5, (120, 255, 200), 0.6)
        self.holes = new
        self.mut_anim = {'t': 0.0, 'gone': gone, 'back': back}
        self.mut_in = MUT_EVERY
        self.mut_next = self.mut_pattern()
        self.sel = self.hint = None
        self.collapse()
        self.phase = 'fall'
        self.settled = False
        self.kick(0.35)
        self.sfx.play('whoosh')
        self.sfx.play('crack', 0.6)
        self.power_banner(tr("MUTACJA!"), tr("plansza zmienia kształt"), 2, (120, 255, 200))

    def end_turn(self):
        self.cascade = 0
        if self.mode == 'puzzle':
            if not any(g for row in self.grid for g in row):
                self.end_game('puzzle_win')
            elif self.moves_left <= 0:
                self.end_game('outmoves')
            elif not self.find_moves():
                self.end_game('stuck')
            else:
                self.phase = 'input'
            return
        if self.mode == 'tower':                         # wieza: brak ruchow nie tasuje - czekamy na nowy rzad
            self.phase = 'input'
            return
        if self.mode == 'nomiss' and self.lives <= 0:
            self.end_game('nolives')
            return
        if self.mode == 'mine' and self.mine_check():   # przesuniecie w glab albo przebite dno
            return
        if self.mode == 'adventure' and self.adv_done():
            if self.finale:
                self.achieve('h_finale')
            elif self.moves_left <= 0:
                self.achieve('h_last')
            self.end_game('adv_win')
            return
        for r in range(N):                               # bomba z licznikiem doszla do zera
            for c in range(N):
                g = self.grid[r][c]
                if g and g.timer < 0:
                    self.bomb_explode(r, c)
                    return
        if self.mode not in ('versus', 'blitz') and not self.level_pending and self.out_of_play() and self.specials_left():
            self.start_finale()                          # czas / ruchy sie skonczyly - moce wybuchaja same
            return
        if self.mode == 'versus':
            if self.vs_next():
                return
        elif self.mode in ('adventure', 'daily', 'mine', 'mutate') and self.moves_left <= 0:
            self.end_game('outmoves')
            return
        if self.mode == 'mutate' and self.mut_in <= 0:
            self.mutate()
            return
        if self.poison and not self.poison_cleaned:
            self.spread_poison()
        self.poison_cleaned = True
        if self.level_pending:
            self.begin_transition('level')
            return
        if self.mode in TIME_MODES and self.time_left <= 0:
            self.end_game('time')
            return
        if self.mode == 'classic' and self.moves_left <= 0:
            self.end_game('outmoves')
            return
        if self.mode == 'butterfly' and self.need_flutter:
            self.need_flutter = False
            self.start_flutter()
            return
        if self.mode == 'ice' and max(self.ice) >= N - 0.02:
            self.end_game('frozen')
            return
        if not self.find_moves():
            if self.mode in ('classic', 'butterfly') and self.diff['end_on_stuck']:
                self.end_game('moves')
            else:
                self.begin_transition('shuffle')
            return
        self.phase = 'input'

    # --- przejscia 3D ------------------------------------------------------
    def launch_gems(self, up=True, style='spin'):
        """Wszystkie kamienie opuszczaja plansze - sposob zalezy od stylu przejscia."""
        for r in range(N):
            for c in range(N):
                g = self.grid[r][c]
                if g is None:
                    continue
                x, y = self.wx(g.x), self.wx(g.y)
                d = math.hypot(x, y) + 0.5
                if not up:                               # koniec gry - kamienie spadaja
                    q = Particle(x, y, GEM_Z + g.z, x / d * random.uniform(1, 4), y / d * random.uniform(1, 4) + 3,
                                 random.uniform(2, 6), random.uniform(1.4, 2.0), 1.0, GEM_UI[g.kind], 'gem',
                                 grav=16, kind=g.kind)
                elif style == 'vortex':                  # wir do srodka
                    q = Particle(x, y, GEM_Z + g.z, 0, 0, random.uniform(0.5, 1.5), 1.4, 1.0, GEM_UI[g.kind], 'gem',
                                 kind=g.kind)
                    q.swirl = 3.2
                elif style == 'explode':                 # fala eksplozji od srodka
                    w = d * 0.07
                    self.boom(x, y, GEM_Z, random.uniform(2.0, 3.0), 0.6, GEM_UI[g.kind], wait=w)
                    q = Particle(x, y, GEM_Z, x / d * random.uniform(6, 11), y / d * random.uniform(6, 11),
                                 random.uniform(4, 9), 1.3, 1.0, GEM_UI[g.kind], 'gem', grav=12, kind=g.kind)
                    q.wait = w
                elif style == 'rain':                    # kamienie zsypuja sie z planszy rzad po rzedzie
                    q = Particle(x, y, GEM_Z + g.z, random.uniform(-0.5, 0.5), random.uniform(7, 11),
                                 random.uniform(1, 3), 1.6, 1.0, GEM_UI[g.kind], 'gem', grav=9, kind=g.kind)
                    q.wait = (N - 1 - r) * 0.06 + random.uniform(0, 0.05)
                elif style == 'warp':                    # wystrzal prosto w kamere
                    q = Particle(x, y, GEM_Z, x * 0.3, y * 0.3, random.uniform(22, 34), 1.2, 1.0, GEM_UI[g.kind],
                                 'gem', kind=g.kind)
                    q.wait = random.uniform(0, 0.25)
                else:                                    # 'spin', 'shatter' - wylot w gore
                    q = Particle(x, y, GEM_Z + g.z, x / d * random.uniform(1, 4), y / d * random.uniform(1, 4),
                                 random.uniform(8, 14), random.uniform(1.4, 2.0), 1.0, GEM_UI[g.kind], 'gem',
                                 grav=10, kind=g.kind)
                self.particles.append(q)
                self.grid[r][c] = None

    def begin_transition(self, kind):
        self.trans_kind = kind
        self.need_flutter = False
        self.phase = 'trans_out'
        self.timer = 0.0
        self.sel = self.hint = None
        style = 'spin'
        if kind == 'level':                              # inne przejscie niz poprzednio
            style = random.choice([x for x in TRANS_STYLES if x != getattr(self, 'trans_style', None)])
        self.trans_style = style
        self.carry = [(g.kind, g.special) for row in self.grid for g in row if g and g.special]
        self.launch_gems(style=style)
        self.sfx.play('whoosh')
        self.do_flash(0.4)
        self.warp_goal = 1.0
        if kind == 'level':
            self.transition_fx(style)
        if kind == 'level':
            self.barrage(int(10 * self.fxm), front=True)
            for _ in range(int(20 * self.fxm)):
                self.boom(random.uniform(-3.5, 3.5), random.uniform(-3.5, 3.5), 0.6, random.uniform(2.0, 3.5), 0.7,
                          wait=random.uniform(0, 0.6))
            self.sfx.play('level')
            if self.boss and self.boss['dead'] < 0:
                self.boss_defeated()
            else:
                self.voice.say('level_complete', 0.1)
            sub = tr("ukończony!")
            if self.mode in ('classic', 'mine') and self.moves_left > 0:      # premia za oszczedne ruchy
                bonus = self.moves_left * MOVE_BONUS * self.level
                self.score += bonus
                self.lvl_goal = max(self.lvl_goal, self.score)
                sub = tr("ukończony!") + "  " + tr("Premia za ruchy: +{}", self.fmt(bonus))
            self.banner(tr("ETAP {}", self.level), sub)
            self.cam_goal = list(TRANS_CAM[style])         # kamera i plansza odlatuja wg stylu przejscia
            self.flip_style = TRANS_FLIP[style]
            self.flip_from, self.flip_to = self.theme, self.level % len(THEMES)
            self.flip_t = -0.4
            for _ in range(int(120 * self.fxm)):
                a, s = random.uniform(0, 6.28), random.uniform(2, 10)
                self.particles.append(Particle(0, 0, 1, math.cos(a) * s, math.sin(a) * s, random.uniform(4, 12),
                                               random.uniform(.8, 1.6), random.uniform(.25, .5),
                                               random.choice(GEM_UI[:KINDS]), 'spark', self.t_spark, grav=8))
        elif getattr(self, 'power_shuffle', False):
            self.power_shuffle = False
            self.voice.say('shuffle')
            self.banner(tr("Tasowanie"), "")
        else:
            self.voice.say('no_moves')
            self.voice.say('shuffle', 1.1)
            self.banner(tr("Brak ruchów!"), tr("tasowanie…"))
            self.cam_goal = [0.0, 0.8, 18.0]

    def update_transition(self, dt):
        self.timer += dt
        if self.timer < (1.4 if self.trans_kind == 'level' else 0.9):
            return
        if self.trans_kind == 'level':
            self.level += 1
            self.lvl_start = self.lvl_goal
            self.lvl_goal = self.lvl_start + self.goal_for(self.level)
            self.level_pending = False
            self.hurry_said = False
            self.finale = False
            if self.mode == 'timed':                     # nowy etap: pelny zegar, ale o 5% krotszy
                self.time_max = max(TIME_MIN, TMAX * TIME_LEVEL ** (self.level - 1))
                self.time_left = self.time_max
            self.moves_left = self.moves_max = self.moves_for(self.level)
            self.boss = None
            if self.level % BOSS_EVERY == 0 and self.mode in LEVEL_MODES:
                self.setup_boss()
            if self.level >= 10:
                self.achieve('level10')
            if self.level >= 20:
                self.achieve('level20')
            self.pending_bombs = 1 if self.mode == 'classic' and self.level >= 4 else 0
            self.music.play(self.game_music())
            self.voice.say('next_level', 0.3)
            if self.mode == 'ice':                           # nowy etap - lod mocno topnieje
                self.ice = [h * 0.35 for h in self.ice]
                self.new_ice_speeds()
                self.ice_warned = False
            sub = tr("Cel: {}", self.fmt(self.lvl_goal))
            if self.mode == 'classic':
                sub += "  ·  " + tr("ruchy: {}", self.moves_left)
            if self.boss:
                self.banner(tr("BOSS!"), tr(self.boss['name']))
            else:
                self.banner(tr("ETAP {}", self.level), sub)
            self.cam_goal = [TRANS_IN_YAW.get(self.trans_style, 2 * math.pi), CAM_PITCH, CAM_DIST]
        else:
            self.cam_goal = [0.0, CAM_PITCH, CAM_DIST]
        self.fill_board()
        self.drop_in(getattr(self, 'trans_style', 'spin') if self.trans_kind == 'level' else 'spin')
        self.sfx.play('riser')
        self.phase = 'trans_in'
        self.timer = 0.0
        self.warp_goal = 0.0

    def finish_trans_in(self):
        self.cam.yaw = (self.cam.yaw + math.pi) % (2 * math.pi) - math.pi
        if getattr(self, 'pending_bombs', 0):           # gra klasyczna: bomba z licznikiem na nowym etapie
            cells = [(r, c) for r in range(N) for c in range(N) if self.grid[r][c] and not self.grid[r][c].special]
            for r, c in self.rng.sample(cells, min(len(cells), self.pending_bombs)):
                self.grid[r][c].timer = max(9, 16 - (self.level - 4))
            self.pending_bombs = 0
        c = self.cam
        if c.yaw > math.pi:
            c.yaw -= 2 * math.pi
        self.cam_goal = [0.0, CAM_PITCH, CAM_DIST]
        self.phase = 'input'
        self.idle = 0.0
        if self.trans_kind == 'start' and not self.in_demo:  # pierwsza gra w tym trybie - samouczek
            seen = self.progress.setdefault('tut', [])
            if self.mode not in seen:
                mv = self.find_moves()
                self.tut = {'t': 0.0, 'move': mv[0] if mv else None}
        self.voice.say('go')
        self.sfx.play('impact', 0.6)
        if not self.find_moves():
            self.begin_transition('shuffle')

    def end_game(self, reason):
        if self.in_demo:                                 # demo: od razu nowa plansza
            self.phase = 'over'
            return
        self.over_reason = reason
        self.phase = 'over_anim'
        self.timer = 0.0
        self.sel = self.hint = None
        self.paused = False
        self.start_ruin()
        self.cam_goal = [0.25, 0.95, 19.0]
        self.sfx.play('over')
        self.music.play('menu')
        if reason == 'adv_win':
            self.sfx.play('level')
            self.voice.say('level_complete', 0.1)
            self.barrage(int(10 * self.fxm), front=True)
        elif reason == 'versus':
            a, b = self.vs['scores']
            self.sfx.play('level' if a >= b else 'over')
            self.voice.say('winner' if a > b else 'game_over', 0.2)
        elif reason == 'bomb':
            self.voice.say('bomb_boom')
            self.voice.say('game_over', 1.5)
        elif reason == 'time':
            self.voice.say('time_up')
            self.voice.say('game_over', 1.4)
        elif reason in ('moves', 'outmoves'):
            self.voice.say('no_moves')
            self.voice.say('game_over', 1.5)
        elif reason in ('escaped', 'frozen'):
            self.voice.say(reason)
            self.voice.say('game_over', 1.6)
        else:
            self.voice.say('game_over')

    def hist_key(self):
        if self.mode == 'daily':
            return 'weekly' if self.weekly else 'daily'
        return f"{self.mode}:{self.settings['difficulty']}"

    def finish_over(self):
        self.over_prev_best = self.best(self.mode) if self.mode not in ('adventure', 'versus', 'puzzle') else 0
        self.over_tick = 0
        self.phase = 'over'
        self.over_at = self.t
        self.saved = False
        self.highlight = None
        self.reward_game()
        self.entering = False
        if self.qualifies():                             # wynik trafia na liste od razu - na wybranego gracza
            self.over_rank = self.rank()
            self.barrage(int(8 * self.fxm), front=True)
            self.save_record(self.player_name())
            self.voice.say('high_score', 0.3)
            self.sfx.play('level')

    def table(self, mode=None, diff=None):
        """Tablica rekordow trybu i poziomu trudnosci (domyslnie: biezaca gra); wyzwanie dnia - wg daty."""
        mode = mode or self.mode
        if mode == 'daily':
            return self.scores['daily'].setdefault(diff or self.daily_key(), [])
        return self.scores[mode][diff or self.settings['difficulty']]

    def rank(self):
        """Miejsce, ktore zajalby biezacy wynik (0..TOP-1), albo None - poza osemka."""
        if self.score <= 0 or self.mode in ('adventure', 'versus', 'puzzle'):
            return None
        lst = self.table()
        i = sum(1 for e in lst if e['score'] >= self.score)
        return i if i < TOP else None

    def qualifies(self):
        return self.rank() is not None

    def save_record(self, name=None):
        if self.saved or not self.qualifies():
            self.entering = False
            return
        name = (name if name is not None else self.entry).strip() or "Gracz"
        self.settings['name'] = name
        self.save_settings()
        e = {'name': name, 'score': self.score, 'level': self.level, 'diff': self.settings['difficulty'],
             'date': today()}
        lst = self.table()
        lst.insert(self.rank(), e)
        del lst[TOP:]
        self.highlight = (self.mode, self.daily_key() if self.mode == 'daily' else e['diff'], lst.index(e))
        save_json(SCORE_FILE, self.scores)
        self.saved = True
        self.entering = False

    def best(self, mode):
        if mode not in SCORE_MODES and mode != 'daily':
            return 0
        lst = self.table(mode)
        return lst[0]['score'] if lst else 0

    # --- aktualizacja -----------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.screen_t += dt
        if self.screen == 'game':
            self.update_coins(dt)
        b = self.music.beat()
        self.beat = b if b is not None else self.t * 2.0           # bez muzyki - zegar 120 BPM
        self.pulse = math.exp(-(self.beat % 1.0) * 7)
        if self.hyper > 0 and not self.paused:
            self.hyper = max(0.0, self.hyper - dt)
        self.hyper_k += ((1.0 if self.hyper > 0 else 0.0) - self.hyper_k) * min(1.0, dt * 2.5)
        self.ripples = [w for w in self.ripples if self.t - w[2] < 3.0]
        alive = self.boss is not None and self.screen in ('game', 'learn')
        self.boss_k += ((1.0 if alive else 0.0) - self.boss_k) * min(1.0, dt * 2.2)
        refit = False
        if abs(self.boss_k - self.fit_k) > 0.002:
            self.fit_k = self.boss_k
            refit = True
        goal = self.fit_goal()                          # mutacja: plynny zoom do ksztaltu planszy
        cur = self.__dict__.get('fit_box')
        if goal is None and cur is not None:
            e = HN + RIM
            goal = (-e, e, -e, e)
            if max(abs(a - b) for a, b in zip(cur, goal)) < 0.01:
                self.fit_box, goal = None, None
                refit = True
        if goal is not None:
            cur = cur or goal
            k = min(1.0, dt * 2.2)
            nxt = tuple(a + (b - a) * k for a, b in zip(cur, goal))
            if max(abs(a - b) for a, b in zip(nxt, cur)) > 0.0005 or self.__dict__.get('fit_box') is None:
                self.fit_box = nxt
                refit = True
        if refit:
            self.fit_camera()
        for f in self.boss_fx:
            f[2] += dt
        self.boss_fx = [f for f in self.boss_fx if f[2] < 0.35]
        self.update_weather(dt)
        self.shatter_cd = max(0.0, self.shatter_cd - dt)
        if self.shards_scr:
            self.shatter_t += dt
            if self.shatter_t > 1.4:
                self.shards_scr, self.shatter_tex = [], None
        self.update_counters(dt)
        if self.toasts:
            self.toasts[0][1] += dt
            if self.toasts[0][1] > 3.6:
                self.toasts.pop(0)
        for f in self.boss_txt:
            f[3] += dt
        self.boss_txt = [f for f in self.boss_txt if f[3] < 1.2]
        if self.boss:
            self.boss['t'] += dt
            self.boss['hit'] = max(0.0, self.boss['hit'] - dt * 3)
            self.boss['recoil'] = max(0.0, self.boss.get('recoil', 0.0) - dt * 2.5)
            self.boss['roar'] = max(0.0, self.boss['roar'] - dt)
        self.voice.update(dt)
        self.music.update(dt, self.voice.busy())
        self.theme_fade = min(1.0, self.theme_fade + dt / 1.2)
        self.warp += (self.warp_goal - self.warp) * min(1.0, dt * 3)
        speed = 260 + 5200 * self.warp
        for s in self.stars:
            s[2] -= speed * dt
            if s[2] < -self.uF * 0.6:
                s[:] = self.new_star(False)
        gdt = dt * 0.22 if self.slowmo > 0 else dt          # krotkie spowolnienie przy uderzeniu
        self.slowmo = max(0.0, self.slowmo - dt)
        sp = 1.0 + 0.6 * self.hyper_k if self.screen == 'game' else 1.0     # turbo: rozgrywka szybsza, zegar nie
        self.game_speed = sp
        if self.screen == 'game':
            self.update_game(gdt * sp)
            self.update_fx(gdt * sp)
        else:
            real = self.progress
            self.update_demo(dt)
            self.update_fx(gdt)
            if self.in_demo:                             # demo pisze statystyki tylko do swojej kopii postepow
                self.progress = real
            self.in_demo = False
        self.update_screen_fx(dt)
        self.update_fireworks(gdt)

    def update_demo(self, dt):
        """Gra demo za menu: zwykla gra klasyczna, w ktorej ruchy wykonuje komputer."""
        want = self.back_to != 'game' and self.settings.get('demo', True)
        if not want:
            return
        self.in_demo = True
        self.progress = self.demo_prog = json.loads(json.dumps(self.progress))
        if not self.demo_on or self.phase in ('over', 'over_anim') or \
                (self.gstats['time'] > 150 and self.screen != 'learn'):
            self.start_demo()
            if self.screen == 'learn':
                self.layout_region()
        if self.screen == 'learn':
            self.update_learn(dt)
        if self.phase == 'input' and self.screen != 'learn':   # kamera powoli kolysze sie nad plansza
            self.cam_goal[0] = 0.22 * math.sin(self.t * 0.13)
            self.cam_goal[1] = CAM_PITCH + 0.06 * math.sin(self.t * 0.09)
        self.update_game(dt)

    # --- samouczek: komputer pokazuje kamienie specjalne i bossow na prawdziwej planszy ---------
    def set_learn(self, i):
        self.learn = {'page': i % len(LEARN_PAGES), 't': 0.0, 'move': None, 'n': 0}
        self.boss = None
        self.screen_t = 0.0

    def learn_hero(self):
        if self.portrait:
            return self.ow / 2, self.oh * 0.12, self.oh * 0.085
        return self.ow * 0.76, self.oh * 0.25, self.oh * 0.19

    def update_learn(self, dt):
        L = self.learn
        kind, arg = LEARN_PAGES[L['page']]
        if kind == 'boss' and self.boss is None:
            self.boss = dict(BOSSES[arg], t=0.0, hit=0.0, roar=1.2, dead=-1.0, moves=0, cnt=-99, phase=1, recoil=0.0)
            self.lvl_start, self.lvl_goal = self.score, self.score + 10 ** 6
        self.idle, self.hint = 0.0, None
        if self.phase != 'input' or self.qswaps:
            L['t'] = 0.0
            return
        L['t'] += dt
        self.cam_goal[0], self.cam_goal[1] = 0.0, CAM_PITCH
        if L['move'] is None and L['t'] > 0.9:
            if kind == 'boss' and L['n'] % 2 == 1:       # co drugi pokaz: atak bossa
                self.boss_attack()
                L['n'] += 1
                L['t'] = -0.6
                return
            L['move'] = self.learn_setup(kind, arg)
            L['t'] = 0.0
        elif L['move'] and L['t'] > 1.9:
            a, b = L['move']
            L['move'] = None
            L['n'] += 1
            self.try_swap(a, b)

    def learn_setup(self, kind, arg):
        """Uklada na planszy gotowy ruch, ktory pokaze dzialanie kamienia albo slabosc bossa."""
        G = self.grid
        if any(G[r][c] is None for r in range(N) for c in range(N)):
            return None
        K = random.randrange(self.kinds)
        if kind == 'boss':
            wk = BOSSES[arg]['weak']
            K = wk if wk is not None and wk < self.kinds else K
        other = [k for k in range(self.kinds) if k != K]
        if kind == 'sp' and arg == 'prism':
            plan = {(4, 3): (PRISM, 'prism'), (4, 4): (K, None)}
            move = ((4, 3), (4, 4))
        else:
            sp = arg if kind == 'sp' else None
            plan = {(4, 2): (K, sp), (4, 3): (K, None), (3, 4): (K, None), (4, 4): (random.choice(other), None)}
            move = ((3, 4), (4, 4))
        for (r, c), (k, sp) in plan.items():
            g = G[r][c]
            g.kind, g.special, g.lock, g.fly, g.timer, g.bonus, g.fire = k, sp, 0, False, 0, None, 0
            self.poison.discard((r, c))
        for _ in range(4):                               # bez przypadkowych trojek gdzie indziej
            bad = [(r, c) for r in range(N) for c in range(N) if (r, c) not in plan and self.match_at(r, c)]
            if not bad:
                break
            for r, c in bad:
                ks = list(range(self.kinds))
                random.shuffle(ks)
                self.recolor_safe(r, c, ks)
        if self.find_runs():
            return None
        for (r, c) in plan:
            G[r][c].flash = 1.0
        return move

    def draw_learn(self):
        L, u, t = self.learn, self.u, self.t
        kind, arg = LEARN_PAGES[L['page']]
        mv = L['move']
        if mv and self.phase == 'input':                 # reka pokazuje ruch
            pa = self.cam.project(self.wx(mv[0][1]), self.wx(mv[0][0]), GEM_Z)
            pb = self.cam.project(self.wx(mv[1][1]), self.wx(mv[1][0]), GEM_Z)
            if pa and pb:
                ph = (t % 1.6) / 1.6
                k = ease_io(min(1.0, max(0.0, (ph - 0.2) / 0.5)))
                hx, hy = pa[0] + (pb[0] - pa[0]) * k, pa[1] + (pb[1] - pa[1]) * k
                for q in (pa, pb):
                    self.add(self.t_ring, q[0], q[1], q[2] * 1.15, (255, 230, 140), 180 + 60 * math.sin(t * 6))
                self.strip([pa[:2], pb[:2]], 14 * u, (255, 220, 120), 160)
                self.add(self.t_glow, hx, hy, pa[2] * 1.3, (255, 255, 255), 200)
                sz = pa[2] * 0.42
                self.rounded(sz, sz, (255, 255, 255, 240), (60, 40, 90, 255), radius=sz / 2).draw(
                    dstrect=(int(hx - sz / 2), int(hy - sz / 2), int(sz), int(sz)))
        if kind == 'sp':                                 # duzy kamien z opisywana moca
            hx, hy, hs = self.learn_hero()
            col = SPECIAL_COLS[arg]
            self.add(self.t_rays, hx, hy, hs * 3.5, col, 110 + 40 * self.pulse, t * 15)
            self.add(self.t_glow, hx, hy, hs * 2.6, col, 190)
            self.draw_gem_px(PRISM if arg == 'prism' else 4 if arg == 'storm' else 0, hx, hy + math.sin(t * 1.5) * hs * 0.05,
                             hs * 1.2, t * 0.25)
            self.add(self.t_star, hx, hy, hs * (1.0 + 0.15 * self.pulse), col, 200, t * 50)
        # karta z opisem
        e = ease(self.screen_t / 0.5)
        p = self.panel('learn', 760 * u, 540 * u)
        if self.portrait:
            p.scale = min(1.0, (self.ow - 30 * u) / p.w, self.oh * 0.27 / p.h)
            p.x, p.y = self.ow / 2, self.oh * 0.33
        else:
            p.scale = min(1.0, self.ow * 0.44 / p.w, self.oh * 0.56 / p.h)
            p.x, p.y = self.ow * 0.76, self.oh * 0.69
        p.x += (1 - e) * 600 * u
        p.z, p.yaw, p.pitch = 0, -0.06 if not self.portrait else 0.0, 0.0
        p.alpha = 255 * e
        p.begin()
        self.card(p.w, p.h)
        n = len(LEARN_PAGES)
        self.text(tr("SAMOUCZEK") + f"  ·  {L['page'] + 1}/{n}", 40 * u, 44 * u, 24 * u, GOLD, anchor='left')
        for i in range(n):                               # kropki stron
            on = i == L['page']
            self.add(self.t_glow, p.w - 40 * u - (n - 1 - i) * 26 * u, 44 * u, (30 if on else 16) * u,
                     GOLD if on else (150, 150, 200), 255 if on else 140)
        if kind == 'sp':
            title, col = tr(SPECIAL_NAMES[arg]).rstrip('!'), SPECIAL_COLS[arg]
            body = [tr(LEARN_SP[arg])]
        else:
            b = BOSSES[arg]
            title, col = tr(b['name']), b['tint']
            body = [tr("Pojawia się na etapie {}.", BOSS_EVERY * (arg + 1)) + " " + tr(BOSS_SKILL_DESC[b['skill']])]
        self.text(title, 40 * u, 105 * u, 44 * u, col, anchor='left', depth=3, maxw=p.w - 80 * u)
        y = 170 * u
        fnt = self.font(self.qpx(27 * u))
        for para in body:
            cur = ""
            for wd in para.split():
                nxt = (cur + " " + wd).strip()
                if cur and fnt.size(nxt)[0] > p.w - 80 * u:
                    self.text(cur, 40 * u, y, 27 * u, (235, 235, 255), anchor='left')
                    y, cur = y + 38 * u, wd
                else:
                    cur = nxt
            self.text(cur, 40 * u, y, 27 * u, (235, 235, 255), anchor='left')
            y += 50 * u
        if kind == 'boss':                               # mocne i slabe strony
            b = BOSSES[arg]
            rows = []
            if b['weak'] is not None:
                rows.append((tr("Słaby na:"), b['weak'], tr("podwójne obrażenia"), (120, 255, 150)))
                rows.append((tr("Odporny na:"), b['kind'], tr("połowa obrażeń"), (255, 140, 140)))
            else:
                rows.append((tr("Brak słabości"), None, tr("pokonasz go tylko siłą"), (255, 200, 120)))
            for lab, gk, note, c_ in rows:
                self.text(lab, 40 * u, y, 27 * u, c_, anchor='left')
                if gk is not None:
                    self.draw_gem_px(gk, 230 * u, y, 46 * u, t * 0.3)
                self.text(note, 270 * u, y, 24 * u, (200, 200, 230), anchor='left', maxw=p.w - 300 * u)
                y += 52 * u
        bw, bh, by_ = 200 * u, 74 * u, p.h - 100 * u
        self.button(tr("Wstecz"), 40 * u, by_, bw, bh, lambda: self.set_learn(L['page'] - 1), px=28 * u)
        last = L['page'] == n - 1
        self.button(tr("Koniec") if last else tr("Dalej"), p.w - 40 * u - bw, by_, bw, bh,
                    (lambda: self.go('title')) if last else (lambda: self.set_learn(L['page'] + 1)),
                    primary=True, px=28 * u)
        self.button(tr("Menu"), (p.w - bw * 0.8) / 2, by_, bw * 0.8, bh, lambda: self.go('title'), px=26 * u)
        p.end()
        p.show()

    def start_demo(self):
        self.start('classic')
        self.moves_left = self.moves_max = 10 ** 6
        self.lvl_goal = 10 ** 9
        self.banners = []
        self.demo_ai = {'think': 0.0, 'pick': None}

    def draw_demo(self):
        """Demo za menu jak za mrozonym szklem: scena w 1/3 rozdzielczosci, potem lancuch zmniejszen
        i powiekszen z liniowym filtrowaniem (miekkie rozmycie bez pikseli), na wierzchu szron i polysk."""
        r = self.r
        w0, h0 = max(4, self.ow // 3), max(4, self.oh // 3)
        sizes = [(w0, h0), (max(2, w0 // 2), max(2, h0 // 2)), (max(1, w0 // 4), max(1, h0 // 4)),
                 (max(1, w0 // 8), max(1, h0 // 8))]
        ch = getattr(self, 'demo_chain', None)
        if not ch or (ch[0].width, ch[0].height) != sizes[0]:
            ch = self.demo_chain = [Texture(r, sz, target=True) for sz in sizes]
            for t_ in ch:
                t_.blend_mode = pygame.BLENDMODE_BLEND
            self.demo_frost = None
        r.target = ch[0]
        r.draw_color = (0, 0, 0, 255)
        r.clear()
        sc = r.scale
        r.scale = (w0 / self.ow, h0 / self.oh)
        self.draw_bg()
        self.draw_game(board_only=True)
        r.scale = (1.0, 1.0)

        def blit(src, dst, taps, d=0.9):
            r.target = dst
            if taps:
                r.draw_color = (0, 0, 0, 255)
                r.clear()
            W, H = dst.width, dst.height
            if not taps:
                src.alpha = 255
                src.draw(dstrect=(0, 0, W, H))
                return
            for i, (ox, oy) in enumerate(((0, 0), (d, d), (-d, -d), (d, -d), (-d, d))):
                src.alpha = int(255 / (i + 1))
                src.draw(dstrect=(ox, oy, W, H))
            src.alpha = 255

        for i in range(1, 3):                            # w dol: kazdy krok usrednia 2x2 piksele
            blit(ch[i - 1], ch[i], True)
        blit(ch[2], ch[1], True, 1.8)                    # w gore: gladko, krok po kroku, z rozmyciem
        r.target = None
        r.scale = sc
        r.set_viewport(None)
        src = ch[1]
        d = self.ow / src.width * 0.9
        for i, (ox, oy) in enumerate(((0, 0), (d, d), (-d, -d), (d, -d), (-d, d))):
            src.alpha = int(255 / (i + 1))
            src.draw(dstrect=(ox - d, oy - d, self.ow + 2 * d, self.oh + 2 * d))
        src.alpha = 255
        if self.demo_frost is None:                      # szron: drobne, rozmyte ziarno
            fw, fh = max(8, self.ow // 4), max(8, self.oh // 4)
            rng = np.random.default_rng(7)
            n = rng.random((fh, fw))
            n = (n > 0.82) * rng.random((fh, fw))
            surf = pygame.Surface((fw, fh), pygame.SRCALPHA)
            arr = pygame.surfarray.pixels3d(surf)
            arr[:] = 255
            del arr
            al = pygame.surfarray.pixels_alpha(surf)
            al[:] = (n.T * 120).astype(np.uint8)
            del al
            surf = pygame.transform.gaussian_blur(surf, 1)
            self.demo_frost = Texture.from_surface(r, surf)
            self.demo_frost.blend_mode = pygame.BLENDMODE_ADD
        r.draw_blend_mode = pygame.BLENDMODE_BLEND
        r.draw_color = (6, 4, 18, 120)                   # przyciemnienie, by menu bylo czytelne
        r.fill_rect((0, 0, self.ow, self.oh))
        r.draw_color = (190, 210, 255, 14)               # mleczna mgielka szkla
        r.fill_rect((0, 0, self.ow, self.oh))
        r.draw_blend_mode = pygame.BLENDMODE_NONE
        self.demo_frost.alpha = 60
        self.demo_frost.draw(dstrect=(0, 0, self.ow, self.oh))
        sh = self.t_glow                                 # skosny polysk przesuwajacy sie po szybie
        x = (self.t * 0.04 % 1.6 - 0.3) * self.ow
        self.add(sh, x, self.oh * 0.35, self.oh * 1.6, (200, 220, 255), 22)

    def update_game(self, dt):
        if self.paused:
            return
        ma = self.__dict__.get('mut_anim')
        if ma:
            ma['t'] += dt
            if ma['t'] >= MUT_ANIM:
                self.mut_anim = None
        if self.phase not in ('over', 'over_anim'):
            self.gstats['time'] += dt / self.__dict__.get('game_speed', 1.0)
        for tp in self.tips:
            tp[2] += dt
        self.tips = [tp for tp in self.tips if tp[2] < 5.0]
        self.update_camera(dt)
        self.update_gems(dt)
        ph = self.phase
        if self.qswaps:
            self.update_qswaps(dt)
        if ph in ('swap', 'back'):
            self.update_swap(dt)
        elif ph == 'clear':
            self.timer -= dt
            if self.timer <= 0:
                self.collapse()
                self.phase = 'fall'
                self.settled = False
        elif ph == 'fall':
            self.settled = self.update_fall(dt)
            if self.settled and not self.qswaps:
                if self.find_runs():
                    self.cascade = 1 if self.quick_cells else self.cascade + 1     # szybki ruch - nowa kaskada
                    self.resolve(self.quick_cells or None)
                    self.quick_cells = set()
                else:
                    self.quick_cells = set()
                    self.end_turn()
        elif ph == 'chain':
            self.update_chain(dt)
        elif ph == 'scroll':
            self.update_scroll(dt)
            self.update_rock_vis(dt)
        elif ph == 'finale':
            self.timer -= dt
            if self.timer <= 0:
                self.finale_blast()
        elif ph == 'trans_out':
            self.update_transition(dt)
            self.queued = None
        elif ph == 'trans_in':
            self.timer += dt
            settled = self.update_fall(dt)
            if settled and abs(self.cam.yaw - self.cam_goal[0]) < 0.25 and self.timer > 0.8:
                self.finish_trans_in()
        elif ph == 'flutter':
            self.update_flutter(dt)
        elif ph == 'over_anim':
            self.timer += dt
            self.update_ruin(dt)
            if self.timer > RUIN_TIME:
                self.finish_over()
        elif ph == 'input' and self.cpu_turn():
            self.cpu_think(dt)
        elif ph == 'input':
            self.idle += dt
            if self.idle > 60:
                self.achieve('h_idle')
            hd = self.diff['hint']
            if hd and self.idle > hd and self.hint is None:
                self.show_hint()
            self.twinkle -= dt
            if self.twinkle <= 0:
                self.twinkle = random.uniform(0.5, 1.2)
                r, c = random.randrange(N), random.randrange(N)
                gem = self.grid[r][c]
                if gem and (r, c) != self.sel and gem.rot % 1 < 1e-4:
                    gem.spin = 1.3
            if self.mode in TIME_MODES and self.time_left <= 0:
                self.end_turn()
        if self.mode in TIME_MODES and ph in ('input', 'swap', 'back', 'clear', 'fall'):
            drain = 1.0 if self.mode == 'blitz' else self.diff['drain']      # kazdy etap: tyle samo czasu
            drain /= self.__dict__.get('game_speed', 1.0)                   # turbo nie przyspiesza zegara
            self.time_left = max(0.0, self.time_left - dt * drain)
            if self.mode == 'blitz' and self.time_left <= 0 and ph != 'over_anim':
                self.blitz_finish()                      # blitz konczy sie natychmiast, takze w trakcie kaskady
                return
            sec = int(self.time_left)
            if self.time_left < 10 and sec != self.last_tick:
                self.last_tick = sec
                self.sfx.play('tick')
                if not self.hurry_said:
                    self.hurry_said = True
                    self.voice.say('hurry')
        if ph in ('input', 'swap', 'back', 'clear', 'fall'):
            self.mult_t = max(0.0, self.mult_t - dt)
            self.update_mult(dt)
            if self.mode == 'ice':
                self.grow_ice(dt)
            if self.mode == 'tower':
                self.update_tower(dt)
            if self.mode == 'mine':
                self.update_rock_vis(dt)
            if self.mode == 'blitz':
                self.bz_timer = max(0.0, self.bz_timer - dt)
                if self.bz_timer <= 0:
                    self.bz_combo = 1
        self.run_queued()
        prev = self.flip_t
        self.flip_t += dt
        if prev < 0.45 <= self.flip_t:
            self.theme = self.flip_to
        self.disp_score += (self.score - self.disp_score) * min(1.0, dt * 8)
        if abs(self.score - self.disp_score) < 1:
            self.disp_score = self.score

    def run_queued(self):
        """Ruch wykonany tuz przed koncem kaskady - wykonujemy go zaraz po rozliczeniu ukladu."""
        q = getattr(self, 'queued', None)
        if q and not self.qswaps and self.phase in LIVE and not (self.phase == 'fall' and self.settled):
            self.queued = None
            self.try_swap(*q)

    def update_camera(self, dt):
        c = self.cam
        gy, gp, gd = self.cam_goal
        sway_y = sway_p = tilt = 0.0
        free = self.phase not in ('trans_out', 'trans_in', 'over_anim')
        strength = self.settings['tilt'] / 5
        if free and strength > 0 and self.mouse[0] >= 0 and not self.paused:
            # plansza przechyla sie za kursorem: krawedz najblizsza myszce zbliza sie do gracza
            bx, by, hw, hh = self.board_c
            nx = max(-1.0, min(1.0, (self.mouse[0] - bx) / (hw * 1.15)))
            ny = max(-1.0, min(1.0, (self.mouse[1] - by) / (hh * 1.15)))
            tilt = -nx * 0.26 * strength
            sway_p = ny * 0.17 * strength
        if free and self.settings['camera']:
            sway_y = math.sin(self.t * 0.31) * 0.012
            sway_p += math.sin(self.t * 0.23) * 0.01
            hk = self.hyper_k                            # hiper: kamera kolysze sie szybciej i mocniej
            sway_y += math.sin(self.t * 0.9) * 0.02 * hk
            sway_p += math.sin(self.t * 0.7) * 0.012 * hk
        k = min(1.0, dt * (1.6 if self.phase in ('trans_out', 'trans_in', 'over_anim') else 4.0))
        c.yaw += (gy + sway_y - c.yaw) * k
        c.pitch += (gp + sway_p - c.pitch) * k
        c.tilt += (tilt - c.tilt) * k
        self.cam_dist += (gd - self.cam_dist) * k
        c.dist = self.cam_dist - self.punch * 1.6 * self.settings['shake']    # szarpniecie kamery
        c.dist -= self.pulse * 0.08 * self.hyper_k                         # hiper: kamera lekko pulsuje w rytm
        c.tx = c.ty = 0.0
        if self.shake > 0 and self.settings['shake']:
            a = self.shake * 0.08
            c.tx, c.ty = random.uniform(-a, a), random.uniform(-a, a)
        c.update()

    def show_hint(self):
        if self.cpu_turn():
            return
        moves = self.find_moves()
        if moves:
            self.hint = random.choice(moves)

    def update_gems(self, dt):
        self.hover = self.cell_at(self.mouse) if self.phase in LIVE else None
        for r in range(N):
            for c in range(N):
                gem = self.grid[r][c]
                if gem is None:
                    continue
                gem.flash = max(0.0, gem.flash - dt * 2)
                gem.squash = max(0.0, gem.squash - dt * 4)
                sel = self.sel == (r, c) and self.phase == 'input'
                target = 0.32 + 0.06 * math.sin(self.t * 4) if sel else 0.12 if self.hover == (r, c) else 0.0
                gem.lift += (target - gem.lift) * min(1.0, dt * 10)
                if gem.special == 'prism':
                    gem.rot += dt * 0.45
                elif gem.special == 'bomb':
                    gem.rot += dt * 0.25
                elif sel:
                    gem.rot += dt * 0.9
                elif gem.spin > 0 or gem.rot % 1.0 > 1e-4:
                    nr = gem.rot + dt * max(gem.spin, 1.1)
                    if math.floor(nr) > math.floor(gem.rot):
                        gem.rot, gem.spin = float(math.floor(nr)), 0.0
                    else:
                        gem.rot = nr
        if self.mode == 'butterfly' and random.random() < dt * 5 * self.fxm:  # pylek z motylich skrzydel
            flies = [g for row in self.grid for g in row if g and g.fly]
            if flies:
                g = random.choice(flies)
                self.particles.append(Particle(self.wx(g.x) + random.uniform(-.35, .35), self.wx(g.y) - 0.1,
                                               GEM_Z + 0.4, random.uniform(-.3, .3), random.uniform(0.2, 0.6), -0.4,
                                               0.9, random.uniform(.2, .35), self.bfly_colors(self.fly_kind(g))[1], 'glint',
                                               self.t_star))
        if self.mode == 'ice' and random.random() < dt * 6 * self.fxm:      # iskry szronu w lodzie
            c = random.randrange(N)
            if self.ice[c] > 0.3:
                self.particles.append(Particle(self.wx(c) + random.uniform(-.4, .4), 4 - random.uniform(0, self.ice[c]),
                                               random.uniform(0.3, 1.0), 0, 0, 0, 0.7, random.uniform(.3, .5),
                                               (220, 240, 255), 'glint', self.t_star))
        for r, c in getattr(self, 'poison', ()):           # babelki trucizny
            if random.random() < dt * 1.5:
                self.particles.append(Particle(self.wx(c) + random.uniform(-.35, .35), self.wx(r) + random.uniform(-.35, .35),
                                               0.1, 0, 0, random.uniform(0.6, 1.2), 0.8, random.uniform(.2, .35),
                                               (120, 255, 110), 'glint', self.t_glow))
        if self.phase == 'input' and random.random() < dt * 5 * self.fxm:
            r, c = random.randrange(N), random.randrange(N)
            if self.grid[r][c]:
                self.particles.append(Particle(self.wx(c) + random.uniform(-.25, .25),
                                               self.wx(r) + random.uniform(-.25, .25), GEM_Z + random.uniform(0, .3),
                                               0, 0, 0, 0.6, random.uniform(.4, .7), (255, 255, 255), 'glint',
                                               self.t_star))

    def update_fx(self, dt):
        self.shake = max(0.0, self.shake - dt * 1.6)
        self.flash = max(0.0, self.flash - dt * 2.2)
        if self.screen == 'game' and self.paused:
            return
        keep = []
        shards = 0
        for p in self.particles:
            if p.wait > 0:
                p.wait -= dt
                keep.append(p)
                continue
            p.life -= dt
            if p.life <= 0:
                continue
            if p.drag:
                f = max(0.0, 1 - p.drag * dt)
                p.vx *= f
                p.vy *= f
                p.vz *= f
            p.vz -= p.grav * dt
            if p.swirl:                                  # wir wciaga kamienie do srodka planszy
                r_ = math.hypot(p.x, p.y)
                a_ = math.atan2(p.y, p.x) + p.swirl * dt * (1 + 2.5 / (r_ + 0.4))
                r_ *= max(0.0, 1 - 1.5 * dt)
                p.x, p.y = math.cos(a_) * r_, math.sin(a_) * r_
                p.z += p.vz * dt
                p.size *= max(0.0, 1 - 0.9 * dt)
            else:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.z += p.vz * dt
            if p.bounce and p.z < 0.05 and abs(p.x) < 4.2 and abs(p.y) < 4.2:
                p.z = 0.05
                p.vz = -p.vz * 0.45
                p.vx *= 0.7
                p.vy *= 0.7
                if p.mode == 'shard':
                    p.vr *= 0.6
                    p.va *= 0.6
            if p.mode == 'shard':
                shards += 1
            if p.mode == 'flake' and p.z < 0.04:          # platek osiadl na planszy
                p.z, p.vz, p.vx, p.vy = 0.04, 0.0, 0.0, 0.0
            p.rot += p.vr * dt
            p.ang += p.va * dt
            keep.append(p)
        self.particles = keep[-2600:]
        self.shard_budget = 450 - shards
        for f in self.flats:
            f['t'] += dt
        self.flats = [f for f in self.flats if f['t'] < f['dur']]
        for b in self.bolts:
            b['t'] += dt
        self.bolts = [b for b in self.bolts if b['t'] < b['dur']]
        for p in self.popups:
            p[3] += dt
        self.popups = [p for p in self.popups if p[3] < 1.0]
        for L in self.lights:
            L[2] -= dt * L[5]
        self.lights = [L for L in self.lights if L[2] > 0.02]
        for b in self.banners:
            b['t'] += dt
        self.banners = [b for b in self.banners if b['t'] < b['dur']]

    # --- zdarzenia ---------------------------------------------------------
    def handle(self, e):
        if e.type == pygame.QUIT:
            self.quit()
        elif e.type == pygame.TEXTINPUT:
            if self.screen == 'players' and self.new_name is not None:
                if len(self.new_name) < 14 and e.text.isprintable():
                    self.new_name += e.text
                    self.sfx.play('hover', 3)
            elif self.screen == 'game' and self.phase == 'over' and self.entering:
                if self.entry_fresh:                     # pierwszy znak zastepuje podpowiedziane imie
                    self.entry, self.entry_fresh = "", False
                if len(self.entry) < 14 and e.text.isprintable():
                    self.entry += e.text
                    self.sfx.play('hover', 3)
        elif e.type == pygame.KEYDOWN:
            self.key(e.key)
        elif e.type == pygame.MOUSEWHEEL and self.screen == 'map':
            self.map_scroll = (self.map_scroll or 0) + e.y * 70 * self.u
        elif e.type == pygame.WINDOWLEAVE:
            self.mouse = (-1, -1)                    # kursor poza oknem - plansza wraca do srodka
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = self.to_phys(e.pos)
            if self.screen == 'game':
                self.drag_move(self.mouse)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.mouse = pos = self.to_phys(e.pos)
            for p in reversed(self.shown):
                m = p.pick(*pos)
                if m is None:
                    continue
                for (x, y, w, h), action in p.buttons:
                    if x <= m[0] < x + w and y <= m[1] < y + h:
                        self.sfx.play('click')
                        action()
                        return
                return
            if self.screen == 'game' and not self.paused and self.phase in LIVE:
                cell = self.cell_at(pos)
                if cell:
                    self.sel_again = self.sel == cell
                    self.press_cell(cell, pos)
                else:
                    self.sel = None
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            if self.screen == 'game' and self.drag:
                cell = self.cell_at(self.to_phys(e.pos))
                if self.drag[0] == cell and self.sel == cell and getattr(self, 'sel_again', False):
                    self.sel = None
                self.drag = None

    def key(self, k):
        if self.screen == 'players' and self.new_name is not None:
            self.new_player_key(k)
            return
        if self.screen == 'players' and getattr(self, 'del_confirm', None):
            if k == pygame.K_ESCAPE:
                self.cancel_delete()
            return
        if self.binding:
            self.bind_key(k)
            return
        if self.screen == 'game' and self.phase == 'over' and self.entering:
            if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.save_record()
                self.sfx.play('click')
            elif k == pygame.K_BACKSPACE:
                self.entry = "" if self.entry_fresh else self.entry[:-1]
                self.entry_fresh = False
            elif k == pygame.K_ESCAPE:
                self.save_record()
            return
        if k in (pygame.K_f, pygame.K_F11):
            self.toggle_fullscreen()
        elif k == pygame.K_m:
            self.settings['music'] = 0 if self.settings['music'] else 6
            self.apply_audio()
            self.save_settings()
        elif k == pygame.K_ESCAPE:
            if self.screen == 'title':
                self.quit()
            elif self.screen in ('options', 'records', 'modes', 'map', 'shop', 'ach', 'keys', 'players', 'learn'):
                self.go_back()
            elif self.phase == 'over':
                self.go('title')
            elif self.phase != 'over_anim':
                self.toggle_pause()
        elif self.screen == 'learn' and k in (pygame.K_LEFT, pygame.K_RIGHT):
            self.set_learn(self.learn['page'] + (1 if k == pygame.K_RIGHT else -1))
        elif self.screen == 'ach' and k in (pygame.K_LEFT, pygame.K_RIGHT):
            n = (len(ACHIEVEMENTS) - 1 + ACH_PAGE - 1) // ACH_PAGE + 1
            self.set_ach_page((getattr(self, 'ach_page', 0) + (1 if k == pygame.K_RIGHT else -1)) % n)
        elif self.screen == 'records' and k in (pygame.K_LEFT, pygame.K_RIGHT):
            tabs = DIFF_ORDER + ['daily', 'weekly']
            i = tabs.index(getattr(self, 'rec_diff', self.settings['difficulty']))
            self.set_rec_diff(tabs[(i + (1 if k == pygame.K_RIGHT else -1)) % len(tabs)])
        elif self.screen == 'title':
            if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_1):
                self.need_player(lambda: self.start('classic'))
            elif k == pygame.K_2:
                self.need_player(lambda: self.start('timed'))
        elif self.screen == 'game':
            if k == pygame.K_p and self.phase not in ('over', 'over_anim'):
                self.toggle_pause()
            elif k == pygame.K_h and self.phase == 'input' and not self.paused:
                self.show_hint()
                self.idle = 0
            elif k == pygame.K_r and self.mode == 'puzzle' and self.phase not in ('over', 'over_anim'):
                self.start('puzzle', self.puz_idx)
            elif self.key_power(k) and not self.paused:
                self.cast_power(self.key_power(k))      # litery mocy (ustawiane w opcjach)
            elif pygame.K_1 <= k <= pygame.K_9 and not self.paused and k - pygame.K_1 < len(POWERS):
                self.use_power(POWERS[k - pygame.K_1])          # klawisze 1-9: moce

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self.voice.say('pause', important=False)
        self.pause_at = self.t
        self.sfx.play('whoosh', 0.4)

    def quit(self):
        if self.screen in ('game', 'options', 'records') and self.grid is not None and self.phase != 'idle':
            if self.phase == 'over' and self.entering:
                self.save_record()
            elif self.phase not in ('over',) and self.qualifies():
                self.save_record(self.settings.get('name', "Gracz"))
        self.save_settings()
        pygame.quit()
        sys.exit(0)

    # --- rysowanie: tlo ---------------------------------------------------
    def draw(self):
        self.update_size()
        self.shown = []
        self.hover_now = None
        r = self.r
        r.draw_color = (0, 0, 0, 255)
        r.clear()
        if self.demo_on and self.screen == 'learn':
            self.draw_bg()
            self.draw_game(board_only=True)
            self.draw_learn()
        elif self.demo_on and self.screen != 'game':
            self.draw_demo()
        else:
            self.draw_bg()
        if self.screen == 'title':
            self.draw_title()
        elif self.screen == 'options':
            self.draw_options()
        elif self.screen == 'records':
            self.draw_records()
        elif self.screen == 'modes':
            self.draw_modes()
        elif self.screen == 'map':
            self.draw_map()
        elif self.screen == 'shop':
            self.draw_shop()
        elif self.screen == 'ach':
            self.draw_ach()
        elif self.screen == 'puzzles':
            self.draw_puzzles()
        elif self.screen == 'keys':
            self.draw_keys()
        elif self.screen == 'about':
            self.draw_about()
        elif self.screen == 'players':
            self.draw_players()
        elif self.screen == 'learn':
            pass
        else:
            self.draw_game()
        self.draw_sparts(True)                           # salwy na pierwszym planie
        self.draw_toasts()
        if self.flash > 0:
            r.draw_blend_mode = pygame.BLENDMODE_ADD
            c = self.flash_col
            r.draw_color = (c[0], c[1], c[2], int(255 * min(1, self.flash)))
            r.fill_rect((0, 0, self.ow, self.oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
        if self.screen == 'game':
            self.draw_power_banners()
        sg = self.__dict__.get('sig_corner')              # podpis studia w prawym dolnym rogu (jak w Bilardzie)
        if sg is None:
            try:
                sg = Texture.from_surface(r, pygame.image.load(os.path.join(os.path.dirname(dg.GEM_DIR), "logo", "podpis_logo.png")))
                sg.blend_mode = pygame.BLENDMODE_BLEND
            except Exception:
                sg = False
            self.sig_corner = sg
        if sg and self.screen in ('title', 'options', 'keys'):      # tylko w menu - na HUD gry zaslanialby monety
            sw_ = max(120, int(self.oh * 0.17)); sh_ = int(sw_ * 292 / 800)
            sg.alpha = 153
            sg.draw(dstrect=(int(self.ow - sw_ - 20 * self.u), int(self.oh - sh_ - 14 * self.u), sw_, sh_))
        it = self.__dict__.get('intro_t')
        if it is not None:                               # po czolowce: menu powoli wylania sie z ciemnosci
            k = (time.time() - it) / 2.0
            if k >= 1:
                self.intro_t = None
            else:
                r.draw_blend_mode = pygame.BLENDMODE_BLEND
                r.draw_color = (14, 10, 26, int(255 * (1 - ease_io(k))))
                r.fill_rect((0, 0, self.ow, self.oh))
                r.draw_blend_mode = pygame.BLENDMODE_NONE
        if self.shards_scr:
            self.draw_shatter()
        if self.shatter_req:
            self.capture_shatter()
        if self.hover_now != self.hover_id:
            if self.hover_now is not None:
                self.sfx.play('hover')
            self.hover_id = self.hover_now
        r.present()

    def nebula_drift(self, tex, a):
        """Druga, powiekszona warstwa mglawicy dodawana swiatlem i powoli dryfujaca - glebia i ruch tla."""
        ow, oh, t = self.ow, self.oh, self.t
        mx, my = self.mouse if self.mouse and self.mouse[0] >= 0 else (ow / 2, oh / 2)
        k = 1.35 + 0.05 * math.sin(t * 0.05)
        w, h = ow * k, oh * k
        x = (ow - w) / 2 + math.sin(t * 0.031) * ow * 0.06 + (ow / 2 - mx) * 0.05
        y = (oh - h) / 2 + math.cos(t * 0.023) * oh * 0.05 + (oh / 2 - my) * 0.05
        bm = tex.blend_mode
        tex.blend_mode = pygame.BLENDMODE_ADD
        tex.alpha = int(70 * a * (0.85 + 0.15 * self.pulse))
        tex.draw(dstrect=(int(x), int(y), int(w), int(h)), angle=math.sin(t * 0.02) * 4)
        tex.alpha = 255
        tex.blend_mode = bm

    def draw_bg(self):
        if self.theme != self.fade_target:
            self.fade_target = self.theme
            self.theme_fade = 0.0
        bg = self.background(self.prev_theme)
        bg.draw(dstrect=(0, 0, self.ow, self.oh))
        self.nebula_drift(bg, 1.0)
        if self.prev_theme != self.theme:            # przelot: stary swiat mija kamere, nowy nadlatuje z glebi
            f = ease_io(self.theme_fade)
            t = self.background(self.theme)
            t.alpha = int(255 * f)
            t.draw(dstrect=(0, 0, self.ow, self.oh))
            t.alpha = 255
            self.nebula_drift(t, f)
            self.draw_world(self.prev_theme, 1 - f, 1 + 2.5 * f)
            self.draw_world(self.theme, f, 0.3 + 0.7 * f)
            if self.theme_fade >= 1:
                self.prev_theme = self.theme
        else:
            self.draw_world(self.theme, 1.0, 1.0)
        if self.mode == 'ice' and self.screen == 'game':
            self.draw_ice_world()
        elif self.screen == 'game' and self.mode in ('mine', 'tower', 'blitz', 'nomiss'):
            self.draw_mode_world()
        acc = THEMES[self.theme][2]
        cx = (self.region[0] + self.region[2]) / 2 if self.screen == 'game' else self.ow / 2
        s = max(self.ow, self.oh) * 1.6
        pk = self.pulse
        self.add(self.t_rays, cx, self.oh * 0.45, s, acc, 40 + 35 * pk, self.t * 4)
        self.add(self.t_rays, cx, self.oh * 0.45, s * 0.8, (255, 255, 255), 20 + 20 * pk, -self.t * 6)
        hk = self.hyper_k
        if hk > 0.02:                                    # hiper: teczowy trans w rytm muzyki
            hc = rainbow_col(self.t * 0.6, 128, 127)
            self.r.draw_blend_mode = pygame.BLENDMODE_ADD
            self.r.draw_color = hc + (int(38 * hk * (0.35 + 0.65 * pk)),)
            self.r.fill_rect((0, 0, self.ow, self.oh))
            self.r.draw_blend_mode = pygame.BLENDMODE_NONE
            self.add(self.t_rays, cx, self.oh * 0.45, s * 1.1, rainbow_col(self.t * 0.6 + 0.5), 55 * hk, self.t * 30)
        # gwiazdy w 3D (przy przelocie - smugi)
        w = self.warp
        for x, y, z, col in self.stars:
            p = self.uproj(x + self.ow / 2, y + self.oh / 2, z)
            if p is None or not (-50 < p[0] < self.ow + 50 and -50 < p[1] < self.oh + 50):
                continue
            k = p[2]
            a = min(255, 60 + 200 * min(1.0, k * 0.8))
            if w > 0.08:
                q = self.uproj(x + self.ow / 2, y + self.oh / 2, z + 300 * w)
                if q:
                    L = math.hypot(p[0] - q[0], p[1] - q[1])
                    if L > 2:
                        ang = math.degrees(math.atan2(p[1] - q[1], p[0] - q[0]))
                        hgt = max(2, 6 * self.u * k)
                        self.t_beam.color, self.t_beam.alpha = col, int(a)
                        self.t_beam.draw(dstrect=(int(q[0]), int(q[1] - hgt / 2), int(L), int(hgt)), angle=ang,
                                         origin=(0, int(hgt / 2)))
                        continue
            self.add(self.t_glow, p[0], p[1], 14 * self.u * k * (1 + 0.4 * self.pulse), col, a * 0.7)
        self.draw_weather()
        self.draw_sparts(False)                          # fajerwerki w tle

    # --- ekran tytulowy ----------------------------------------------------
    def draw_title(self):
        """Kinowa strona startowa: brylant na srodku, pod nim zloty tytul i menu bez ciezkiej karty."""
        u, t, st = self.u, self.t, self.screen_t
        cx = self.ow / 2
        top = (self.oh - 1000 * u) / 2                   # uklad liczony na wysokosc 1000u, wysrodkowany
        r = self.r
        # winieta: srodek ciemniejszy, zeby menu czytalo sie na rozmytym demie
        self.add(self.t_pshadow, cx, top + 620 * u, 1500 * u, (255, 255, 255), 150)
        # brylant
        hs = 230 * u
        hy = top + 170 * u
        intro = ease(st / 1.4)
        self.add(self.t_glow, cx, hy, hs * 3.2, THEMES[self.theme][2], 70 * intro)
        self.add(self.t_rays, cx, hy, hs * 3.4, (255, 245, 225), 40 * intro, t * 6)
        self.add(self.t_rays, cx, hy, hs * 2.6, (255, 230, 190), 30 * intro, -t * 9)
        self.draw_hero(cx, hy, hs * (0.85 + 0.15 * intro))
        # tytul: zloto jak ramy plansz i paneli
        def lin(i):
            return ease((st - 0.5 - i * 0.07) / 0.9)
        ty = top + 350 * u
        self.add(self.t_glow, cx, ty, 820 * u, (255, 190, 90), 45)
        self.text3d("DIAMENCIKI", cx, ty, 0, 104 * u, [(255, 226, 150), GOLD, (240, 190, 100)],
                    yaw=math.sin(t * 0.35) * 0.06, pitch=-0.1, depth=10, maxw=self.ow - 60 * u,
                    letter_yaw=lambda i: (1 - lin(i)) * 3.0,
                    letter_off=lambda i: (0.0, -(1 - lin(i)) * 300 * u, (1 - lin(i)) * 1800))
        sa = ease((st - 1.3) / 0.7)
        if sa > 0:                                       # "3D" miedzy dwiema zlotymi kreskami
            sy = ty + 60 * u
            self.text("3D", cx, sy, 36 * u, (255, 215, 140), alpha=255 * sa, depth=2)
            for side in (-1, 1):
                x0 = cx + side * 52 * u
                self.rounded(150 * u * sa, 3 * u, (255, 205, 120, int(200 * sa)), radius=1).draw(
                    dstrect=(int(x0 if side > 0 else x0 - 150 * u * sa), int(sy - 1.5 * u), int(150 * u * sa),
                             max(1, int(3 * u))))
        # menu: przezroczysty panel (tylko przyciski)
        e = ease((st - 0.8) / 0.9)
        p = self.panel('menu2', 900 * u, 420 * u)
        p.scale = min(1.0, (self.ow - 30 * u) / (900 * u))
        p.x, p.y, p.z = cx, top + 688 * u + (1 - e) * 120 * u, (1 - e) * 400
        p.yaw, p.pitch = 0.0, -0.04 + math.sin(t * 0.5) * 0.01
        p.alpha = 255 * min(1, e * 1.5)
        p.begin()
        W = p.w
        gw = 520 * u
        k = self.stag(0, 1.0, 0.07)
        self.button(tr("Graj").upper(), (W - gw) / 2, 0, gw, 84 * u,
                    lambda: self.need_player(lambda: self.open_sub('modes')), primary=True, px=44 * u, bid=('menu', 0))
        for side in (-1, 1):
            self.draw_gem_px(0 if side < 0 else 4, W / 2 + side * (gw / 2 - 44 * u), 42 * u + math.sin(t * 2 + side) * 3 * u,
                             52 * u, t * 0.3 * side)
        tiles = [(tr("Przygoda"), lambda: self.need_player(lambda: self.open_sub('map')), 'adv'),
                 (tr("Wyzwanie dnia"), lambda: self.need_player(lambda: self.start('daily')), 'daily'),
                 (tr("Rekordy"), lambda: self.open_sub('records'), 'rec'),
                 (tr("Osiągnięcia"), lambda: self.open_sub('ach'), 'ach'),
                 (tr("Gracze"), self.need_player_change, 'players'),
                 (tr("Opcje"), lambda: self.open_sub('options'), 'opt')]
        tw, th, gap = 286 * u, 92 * u, 21 * u
        for i, (lab, act, icon) in enumerate(tiles):
            kk = self.stag(i + 1, 1.0, 0.06)
            col, row = i % 3, i // 3
            x = col * (tw + gap)
            y = 104 * u + row * (th + 14 * u) + (1 - kk) * 40 * u
            self.menu_tile(lab, x, y, tw, th, act, icon, False, ('menu', i + 1))
        lw = 200 * u
        for j, (lab, act) in enumerate(((tr("Samouczek"), lambda: self.go('learn')), (tr("O grze"), lambda: self.go('about')),
                                        (tr("Wyjście"), self.quit))):
            self.button(lab, W / 2 - 1.5 * lw - 16 * u + j * (lw + 16 * u), 318 * u, lw, 52 * u, act, px=22 * u,
                        bid=('menu', (7, 'about', 8)[j]))
        self.text(tr("Poziom trudności: {}", tr(self.diff['name'])), W / 2, 400 * u, 22 * u, (190, 185, 225),
                  maxw=W - 40 * u)
        p.end()
        p.show()
        self.player_chip()
        # stopka
        fa = 255 * ease((st - 1.5) / 1.0)
        self.text(tr("Enter – nowa gra   ·   F – pełny ekran   ·   M – muzyka   ·   Esc – wyjście"),
                  self.ow / 2, self.oh - 22 * u, 22 * u, (160, 160, 210), alpha=fa, maxw=self.ow - 40 * u)

    def player_chip(self):
        """Karta biezacego gracza w rogu ekranu tytulowego (klik - zmiana gracza)."""
        u = self.u
        e = ease((self.screen_t - 0.8) / 0.8)
        p = self.panel('pchip', 460 * u, 110 * u)
        p.scale = 0.8
        p.x, p.y, p.z = 20 * u + p.w * p.scale / 2 - (1 - e) * 500 * u, 20 * u + p.h * p.scale / 2, 0
        p.yaw, p.pitch = 0.12, 0.0
        p.alpha = 255 * e
        p.begin()
        self.card(p.w, p.h)
        hov = self.hot(0, 0, p.w, p.h, lambda: self.need_player_change(), ('pchip',))
        name = tr("Gracz") if self.pkey() == "Gracz" else self.pkey()
        self.text(tr("GRACZ"), 34 * u, 32 * u, 18 * u, (180, 180, 230), anchor='left')
        self.text(name, 34 * u, 70 * u, 34 * u, GOLD, anchor='left', depth=2, maxw=250 * u)
        self.draw_coin(p.w - 150 * u, 70 * u, 34 * u, self.t * 0.5)
        self.text(str(self.progress['crystals']), p.w - 128 * u, 70 * u, 24 * u, (255, 215, 110), anchor='left')
        self.text(tr("zmień") + " ›", p.w - 30 * u, 32 * u, 18 * u, GOLD if hov else (200, 200, 240), anchor='right')
        p.end()
        p.show()

    def need_player_change(self):
        self.after_pick = None
        self.new_name = None
        self.go('players')

    def menu_tile(self, label, x, y, w, h, action, icon, big, bid):
        """Kafelek menu: ikona nad napisem, unosi sie i swieci po najechaniu."""
        u, t = self.u, self.t
        hov = self.hot(x, y, w, h, action, bid)
        lift = -4 * u if hov else 0
        y += lift
        fill = (42, 34, 90) if big else (30, 26, 66)             # ciemny granat jak podklad planszy
        self.soft_shadow(x, y - lift, w, h, 120)
        self.facet(w, h, fill, 22 * u, hov).draw(dstrect=(int(x), int(y), int(w), int(h)))
        ix, iy = x + w / 2, y + h * 0.4
        isz = (62 if big else 50) * u * (1.12 if hov else 1.0)
        bob = math.sin(t * 2.4 + x * 0.01) * 3 * u
        if hov:
            self.add(self.t_glow, ix, iy, isz * 2.2, (255, 220, 140), 120)
        if icon == 'adv':
            self.add(self.t_glow, ix, iy + bob, isz * 2.0, (255, 200, 80), 200)
            self.add(self.t_star, ix, iy + bob, isz * 2.4, (255, 225, 100), 255, t * 30)
            self.add(self.t_star, ix, iy + bob, isz * 1.4, (255, 255, 255), 255, -t * 45)
        elif icon == 'daily':                            # kartka kalendarza z dzisiejsza data
            cw_, ch_ = isz * 0.95, isz * 0.95
            self.rounded(cw_, ch_, (255, 250, 240, 255), (255, 120, 120, 255), radius=8 * u).draw(
                dstrect=(int(ix - cw_ / 2), int(iy - ch_ / 2 + bob), int(cw_), int(ch_)))
            self.rounded(cw_, ch_ * 0.28, (230, 70, 80, 255), radius=8 * u).draw(
                dstrect=(int(ix - cw_ / 2), int(iy - ch_ / 2 + bob), int(cw_), int(ch_ * 0.28)))
            self.text(str(datetime.date.today().day), ix, iy + ch_ * 0.12 + bob, isz * 0.5, (60, 30, 40),
                      shadow=False)
        elif icon == 'shop':
            self.draw_gem_px(4, ix, iy + bob, isz * 1.7, t * 0.3)
        elif icon == 'players':                          # stos zlotych monet
            for j in range(3):
                self.draw_coin(ix + (j - 1) * isz * 0.38, iy + bob + (abs(j - 1)) * isz * 0.08, isz * 0.8,
                               t * 0.5 + j * 0.3)
        elif icon == 'ach':
            self.t_trophy.color, self.t_trophy.alpha = (255, 255, 255), 255
            self.t_trophy.draw(dstrect=(int(ix - isz / 2), int(iy - isz / 2 + bob), int(isz), int(isz)),
                               angle=math.sin(t * 2) * 6)
        elif icon == 'rec':
            for j, (dx, hh, c) in enumerate(((-0.32, 0.55, (200, 200, 220)), (0.0, 0.85, GOLD),
                                             (0.32, 0.4, (220, 150, 90)))):     # podium
                bw_, bh_ = isz * 0.3, isz * hh
                self.rounded(bw_, bh_, c + (255,), radius=4 * u).draw(
                    dstrect=(int(ix + dx * isz - bw_ / 2), int(iy + isz * 0.45 - bh_ + bob), int(bw_), int(bh_)))
            self.add(self.t_star, ix, iy - isz * 0.55 + bob, isz * 0.5, (255, 240, 180), 230, t * 60)
        elif icon == 'opt':
            ic = self.t_power['shuffle']
            ic.color, ic.alpha = (255, 255, 255), 255
            ic.draw(dstrect=(int(ix - isz / 2), int(iy - isz / 2 + bob), int(isz), int(isz)), angle=t * 40)
        self.text(label, x + w / 2, y + h * 0.8, (27 if big else 24) * u, (255, 255, 255), maxw=w - 20 * u)

    def hero_stage(self, x, y, size, front):
        """Scena wielkiego kamienia: obracajace sie pierscienie 3D z iskrami (tyl / przod), snopy swiatla
        zza kamienia i odbicie na lsniacej podlodze."""
        if size < 2:
            return
        t, pk = self.t, self.pulse
        acc = THEMES[self.theme][2]
        if not front:
            for k in range(7):                           # snopy swiatla obracajace sie za kamieniem
                ang = t * 0.12 + k * 2 * math.pi / 7
                L = size * (1.7 + 0.25 * math.sin(t * 0.8 + k))
                self.seg(self.t_beam, x, y, x + math.cos(ang) * L, y + math.sin(ang) * L, size * 0.22,
                         rainbow_col(k / 7 + t * 0.05, 120, 110), 60 + 30 * pk)
            fy = y + size * 0.72                         # odbicie: plama swiatla i odwrocony, przygaszony kamien
            self.add(self.t_glow, x, fy, size * 1.6, acc, 90)
            self.add(self.t_glow, x, fy, size * 0.8, (255, 255, 255), 50)
            f = int(t * 0.25 * dg.HERO_FRAMES) % dg.HERO_FRAMES
            r, c = divmod(f, SHEET_COLS)
            R = dg.HERO_RES
            self.hero_tex.alpha = 55
            self.hero_tex.draw(srcrect=(c * R, r * R, R, R),
                               dstrect=(int(x - size * 0.42), int(fy - size * 0.05), int(size * 0.84), int(size * 0.45)),
                               flip_y=True)
            self.hero_tex.alpha = 255
        rings = ((1.05, 0.42, 0.35, (255, 215, 120)), (1.3, 0.28, -0.25, (150, 200, 255)),
                 (1.55, 0.18, 0.2, (255, 140, 220)))
        for j, (rr, flat, tilt, col) in enumerate(rings):
            rot = t * (0.5 - 0.15 * j) * (1 if j % 2 == 0 else -1)
            pts, lit = [], []
            n = 64
            for i in range(n + 1):
                a = i / n * 2 * math.pi
                cz = math.sin(a)                         # > 0 - przod pierscienia
                if (cz > 0) != front:
                    if pts:
                        lit.append(pts)
                        pts = []
                    continue
                px, py = math.cos(a) * size * rr, math.sin(a) * size * rr * flat
                pts.append((x + px * math.cos(tilt) - py * math.sin(tilt), y + px * math.sin(tilt) + py * math.cos(tilt)))
            if pts:
                lit.append(pts)
            for seg_ in lit:
                if len(seg_) > 1:
                    self.strip(seg_, size * 0.045, col, 150 if front else 80)
                    self.strip(seg_, size * 0.012, (255, 255, 255), 110 if front else 45)
            for q in range(3):                           # iskry biegnace po pierscieniu
                a = rot + q * 2 * math.pi / 3
                if (math.sin(a) > 0) != front:
                    continue
                px, py = math.cos(a) * size * rr, math.sin(a) * size * rr * flat
                sx = x + px * math.cos(tilt) - py * math.sin(tilt)
                sy = y + px * math.sin(tilt) + py * math.cos(tilt)
                self.add(self.t_glow, sx, sy, size * 0.3, col, 220)
                self.add(self.t_star, sx, sy, size * 0.22, (255, 255, 255), 255, t * 200 + q * 40)

    def draw_hero(self, x, y, size):
        if size < 2:
            return
        t = self.t
        self.add(self.t_rays, x, y, size * 3.0, (255, 255, 255), 60, t * 12)
        self.add(self.t_glow, x, y, size * 2.2, THEMES[self.theme][2], 150)
        self.add(self.t_glow, x, y, size * 1.4, rainbow_col(t * 0.3), 120)
        f = int(t * 0.25 * dg.HERO_FRAMES) % dg.HERO_FRAMES
        r, c = divmod(f, SHEET_COLS)
        R = dg.HERO_RES
        self.hero_tex.alpha = 255
        dy = math.sin(t * 1.3) * size * 0.03
        self.hero_tex.draw(srcrect=(c * R, r * R, R, R),
                           dstrect=(int(x - size / 2), int(y - size / 2 + dy), int(size), int(size)))
        for i in range(3):
            ph = (t * 0.7 + i / 3) % 1.0
            ang = i * 2.1 + t * 0.2
            self.add(self.t_star, x + math.cos(ang) * size * 0.25, y + math.sin(ang * 1.7) * size * 0.2 + dy,
                     size * 0.35 * math.sin(math.pi * ph), (255, 255, 255), 255 * math.sin(math.pi * ph), t * 30)

    # --- opcje -------------------------------------------------------------
    def draw_options(self):
        u, st = self.u, self.screen_t
        cy0 = self.cy0
        self.text3d(tr("OPCJE"), self.ow / 2, 95 * u + cy0, 0, 110 * u, [GOLD], yaw=math.sin(self.t * 0.8) * 0.25,
                    depth=12, letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.06) / 0.6)) * 2000))
        e = ease(st / 0.7)
        p = self.panel('options2', 1000 * u, 790 * u)
        p.x, p.y, p.z = self.ow / 2, 568 * u + cy0, (1 - e) * 1500
        p.yaw, p.pitch = (1 - e) * -1.5 + math.sin(self.t * 0.6) * 0.025, -0.05
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        s = self.settings
        on_off = lambda v: tr("Włączony") if v else tr("Wyłączony")
        rows = [
            ("Język napisów", lg.LANG_NAMES[lg.lang()], self.cycle_lang),
            ("Język lektora", lg.LANG_NAMES[s['voice_lang']] if s['voice'] else tr("Wyłączony"), self.cycle_voice),
            ("Poziom trudności", tr(self.diff['name']), self.cycle_diff),
            ("Muzyka", s['music'], lambda d: self.change_vol('music', d)),
            ("Efekty dźwiękowe", s['sfx'], lambda d: self.change_vol('sfx', d)),
            ("Pełny ekran", on_off(s['fullscreen']), lambda d: self.toggle_fullscreen()),
            ("Efekty graficzne", tr(EFFECT_NAMES[s['effects']]), lambda d: self.cycle_effects(d)),
            ("Wstrząsy ekranu", on_off(s['shake']), lambda d: self.toggle('shake')),
            ("Błyski ekranu", on_off(s.get('flash', True)), lambda d: self.toggle('flash')),
            ("Tryb dla daltonistów", on_off(s.get('colorblind', False)), lambda d: self.toggle('colorblind')),
            ("Ruch kamery", on_off(s['camera']), lambda d: self.toggle('camera')),
            ("Przechył planszy", s['tilt'], lambda d: self.change_vol('tilt', d)),
        ]
        y0, rh = 50 * u, 52 * u
        vx = p.w - 330 * u                                  # srodek kolumny wartosci
        for i, (label, val, fn) in enumerate(rows):
            yy = y0 + i * rh
            k = self.stag(i, 0.3, 0.05)
            if i % 2 == 0:
                self.rounded(p.w - 80 * u, rh - 8 * u, (255, 255, 255, 14), radius=18 * u).draw(
                    dstrect=(int(40 * u), int(yy - (rh - 8 * u) / 2), int(p.w - 80 * u), int(rh - 8 * u)))
            self.row_fx(40 * u, yy - (rh - 8 * u) / 2, p.w - 80 * u, rh - 8 * u, i)
            self.text(tr(label), 70 * u - (1 - k) * 500 * u, yy, 28 * u, (225, 225, 255), anchor='left',
                      maxw=vx - 290 * u, alpha=255 * k)
            self.button("‹", vx - 210 * u, yy - 22 * u, 60 * u, 44 * u, lambda fn=fn: fn(-1), px=36 * u,
                        bid=('opt', i, -1))
            self.button("›", vx + 150 * u, yy - 22 * u, 60 * u, 44 * u, lambda fn=fn: fn(1), px=36 * u,
                        bid=('opt', i, 1))
            if isinstance(val, int):
                self.bar(vx - 140 * u, yy - 15 * u, 280 * u, 30 * u, val / 10, (150, 110, 255))
                if label == "Przechył planszy":
                    self.text(tr("Wyłączony") if val == 0 else f"{val} / 10", vx, yy, 22 * u)
                else:
                    self.text(f"{val * 10}%", vx, yy, 22 * u)
            else:
                flag = {0: lg.lang(), 1: s['voice_lang'] if s['voice'] else None}.get(i)
                if flag:                                 # flaga przy wybranym jezyku
                    self.draw_flag(flag, vx - 112 * u, yy, 36 * u)
                    self.text(val, vx + 22 * u, yy, 32 * u, GOLD, maxw=230 * u)
                else:
                    self.text(val, vx, yy, 32 * u, GOLD, maxw=330 * u)
        info = tr(self.diff['info'])
        if self.back_to == 'game':
            info = tr("Poziom trudności zmienisz przed rozpoczęciem nowej gry")
        self.text(info, p.w / 2, y0 + len(rows) * rh - 10 * u, 25 * u, (180, 180, 230), maxw=p.w - 80 * u)
        self.button(tr("Klawisze mocy"), p.w / 2 - 320 * u, p.h - 84 * u, 300 * u, 66 * u, lambda: self.go('keys'))
        self.button(tr("Wróć"), p.w / 2 + 20 * u, p.h - 84 * u, 300 * u, 66 * u, self.go_back, primary=True)
        p.end()
        p.show()

    def cycle_diff(self, d):
        if self.back_to == 'game':
            self.sfx.play('bad')                     # w trakcie gry nie zmieniamy trudnosci
            return
        i = (DIFF_ORDER.index(self.settings['difficulty']) + d) % len(DIFF_ORDER)
        self.settings['difficulty'] = DIFF_ORDER[i]
        self.save_settings()

    def cycle_lang(self, d):
        self.set_language(LANGS[(LANGS.index(lg.lang()) + d) % len(LANGS)])

    def set_language(self, lang):
        """Zmiana jezyka napisow."""
        if lang == lg.lang():
            return
        lg.set_lang(lang)
        self.settings['lang'] = lang
        self.save_settings()
        self.sfx.play('powerup')
        self.barrage(3, front=True)

    def cycle_voice(self, d):
        """Jezyk lektora: PL EN DE ES FR albo wylaczony."""
        opts = LANGS + [None]
        s = self.settings
        cur = s['voice_lang'] if s['voice'] else None
        self.set_voice(opts[(opts.index(cur) + d) % len(opts)])

    def set_voice(self, lang):
        """Wlacza lektora w danym jezyku (nagrania ladowane w tle) albo go wylacza (None)."""
        s = self.settings
        s['voice'] = lang is not None
        if lang:
            s['voice_lang'] = lang
            self.voice.set_lang(lang)
        self.apply_audio()
        self.save_settings()
        if lang:
            self.voice.say('title', 0.4)

    def draw_flag(self, lang, cx, cy, w):
        """Mala flaga pod przyciskiem jezyka (paski)."""
        h = w * 0.6
        x, y = cx - w / 2, cy - h / 2
        if lang == 'pl':
            stripes = [((255, 255, 255), 0, 0, 1, 0.5), ((220, 20, 60), 0, 0.5, 1, 0.5)]
        elif lang == 'de':
            stripes = [((20, 20, 20), 0, 0, 1, 1 / 3), ((221, 0, 0), 0, 1 / 3, 1, 1 / 3),
                       ((255, 206, 0), 0, 2 / 3, 1, 1 / 3)]
        elif lang == 'es':
            stripes = [((198, 11, 30), 0, 0, 1, 0.25), ((255, 196, 0), 0, 0.25, 1, 0.5),
                       ((198, 11, 30), 0, 0.75, 1, 0.25)]
        elif lang == 'fr':
            stripes = [((0, 85, 164), 0, 0, 1 / 3, 1), ((255, 255, 255), 1 / 3, 0, 1 / 3, 1),
                       ((239, 65, 53), 2 / 3, 0, 1 / 3, 1)]
        else:                                            # Union Jack w uproszczeniu: krzyz na granacie
            stripes = [((1, 33, 105), 0, 0, 1, 1), ((255, 255, 255), 0, 0.33, 1, 0.34),
                       ((255, 255, 255), 0.4, 0, 0.2, 1), ((200, 16, 46), 0, 0.4, 1, 0.2),
                       ((200, 16, 46), 0.44, 0, 0.12, 1)]
        for col, sx, sy, sw, sh in stripes:
            self.rounded(w * sw, h * sh, col + (255,), radius=0).draw(
                dstrect=(int(x + sx * w), int(y + sy * h), max(1, int(w * sw)), max(1, int(h * sh))))

    def cycle_effects(self, d):
        i = (EFFECTS.index(self.settings['effects']) + d) % len(EFFECTS)
        self.settings['effects'] = EFFECTS[i]
        self.save_settings()
        if self.settings['effects'] != 'low':
            self.barrage(3 * i + 2, front=True)

    def change_vol(self, key, d):
        self.settings[key] = max(0, min(10, self.settings[key] + d))
        self.apply_audio()
        self.save_settings()
        if key == 'sfx':
            self.sfx.play('match3')

    def toggle(self, key):
        s = self.settings
        if key == 'effects':
            s['effects'] = 'low' if s['effects'] == 'full' else 'full'
        else:
            s[key] = not s[key]
        self.apply_audio()
        self.save_settings()
        if key == 'voice' and s['voice']:
            self.voice.say('c4')

    # --- rekordy --------------------------------------------------------------
    def draw_records(self):
        u, st = self.u, self.screen_t
        diff = getattr(self, 'rec_diff', self.settings['difficulty'])
        self.text3d(tr("REKORDY"), self.ow / 2, 60 * u, 0, 80 * u, GEM_UI[:KINDS], yaw=math.sin(self.t * 0.7) * 0.2,
                    depth=12, letter_yaw=lambda i: math.sin(self.t * 2 + i * 0.7) * 0.25,
                    letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.06) / 0.6)) * 2000))
        # pasek: powrot i zakladki poziomow trudnosci
        e = ease(st / 0.6)
        p = self.panel('rectabs', 1180 * u, 96 * u)
        p.x, p.y, p.z, p.yaw, p.pitch = self.ow / 2, 146 * u, (1 - e) * 1000, 0.0, 0.0
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.alpha = 255 * e
        p.begin()
        self.button(tr("Wróć"), 8 * u, 10 * u, 200 * u, 76 * u, self.go_back, px=32 * u)
        for i, k in enumerate(DIFF_ORDER + ['daily', 'weekly']):
            lab = {'daily': tr("Dzień"), 'weekly': tr("Tydzień")}.get(k) or tr(DIFFS[k]['name'])
            self.button(lab, 228 * u + i * 190 * u, 10 * u, 180 * u, 76 * u,
                        lambda k=k: self.set_rec_diff(k), px=26 * u, primary=k == diff, bid=('rectab', k))
        p.end()
        p.show()
        if diff in ('daily', 'weekly'):
            self.draw_daily_records(diff == 'weekly')
            return
        nar = self.narrow
        pw = min(self.ow - 40 * u, 900 * u) if nar else min(self.ow * 0.46, 820 * u)
        rsc = min(1.0, (self.oh - 250 * u) / (4 * 380 * u)) if nar else 1.0
        page = self.__dict__.get('rec_page', 0)
        e2 = ease((st - 0.3) / 0.6)
        for side, d_ in ((-1, -1), (1, 1)):              # strzalki: druga strona z nowymi trybami
            pp = self.panel('recpg%d' % side, 90 * u, 170 * u)
            if nar:                                      # pion: strzalki obok tytulu
                pp.x, pp.y = self.ow / 2 + side * (self.ow / 2 - 60 * u), 60 * u
                pp.scale = 0.6
            else:
                pp.x, pp.y = self.ow / 2 + side * (pw + 85 * u), 582 * u
            pp.z, pp.yaw, pp.pitch = (1 - e2) * 900, 0.0, 0.0
            pp.alpha = 255 * e2
            pp.begin()
            self.button("‹" if side < 0 else "›", 5 * u, 5 * u, 80 * u, 160 * u,
                        lambda d_=d_: self.set_rec_page((self.__dict__.get('rec_page', 0) + d_) % len(REC_PAGES)),
                        px=60 * u,
                        bid=('recpg', side))
            pp.end()
            pp.show()
        for j, mode in enumerate(REC_PAGES[page % len(REC_PAGES)]):
            e = ease((st - j * 0.12) / 0.8)
            p = self.panel('rec' + mode, pw, 368 * u)
            side = -1 if j % 2 == 0 else 1
            if nar:                                      # pion: tablice jedna pod druga
                p.scale = rsc
                p.x = self.ow / 2
                p.y = 210 * u + (j * 380 + 184) * u * rsc + math.sin(self.t * 0.9 + j) * 3 * u
                p.yaw = (1 - e) * side * 1.6 + math.sin(self.t * 0.6 + j * 1.7) * 0.015
            else:
                p.x = self.ow / 2 + side * (pw / 2 + 20 * u)
                p.y = (392 if j < 2 else 772) * u + math.sin(self.t * 0.9 + j) * 4 * u
                p.yaw = side * -0.1 + (1 - e) * side * 1.6 + math.sin(self.t * 0.6 + j * 1.7) * 0.02
            p.z = (1 - e) * 1600
            p.pitch = -0.04
            p.alpha = 255 * min(1, e * 2)
            p.begin()
            self.card(p.w, p.h)
            self.add(self.t_glow, p.w / 2, 34 * u, 380 * u, GEM_UI[j * 2 % KINDS], 60 + 40 * self.pulse)
            self.wavy(tr(MODE_NAMES[mode]), p.w / 2, 34 * u, 30 * u, GOLD, anchor='center', depth=4)
            lw = (p.w - 120 * u) * ease((st - 0.4 - j * 0.1) / 0.6)          # zlota kreska rozwija sie pod tytulem
            self.seg(self.t_beam, p.w / 2 - lw / 2, 54 * u, p.w / 2 + lw / 2, 54 * u, 5 * u, GOLD, 200)
            self.add(self.t_star, p.w / 2 + lw / 2 * math.sin(self.t * 1.5), 54 * u, 34 * u, (255, 255, 255), 230,
                     self.t * 120)
            cols = [0.06, 0.15, 0.52, 0.72, 0.86]
            for x, lab in zip(cols, ("#", tr("Imię"), tr("Wynik"), tr("Etap"), tr("Data"))):
                self.wavy(lab, p.w * x, 72 * u, 18 * u, (160, 160, 210), amp=1.5 * u)
            lst = self.table(mode, diff)
            rh = 32 * u
            for i in range(TOP):
                yy = 98 * u + i * rh
                k = self.stag(i, 0.45 + j * 0.1, 0.06, 0.4)
                ox = (1 - k) * p.w * 0.6
                if i % 2 == 0:
                    self.rounded(p.w - 40 * u, rh - 2 * u, (255, 255, 255, 12), radius=12 * u).draw(
                        dstrect=(int(20 * u), int(yy - rh / 2 + u), int(p.w - 40 * u), int(rh - 2 * u)))
                if i < len(lst):
                    self.row_fx(20 * u + ox, yy - rh / 2 + u, p.w - 40 * u, rh - 2 * u, i + j * 3,
                                i if i < 3 else None)
                if self.highlight == (mode, diff, i):
                    pulse = 0.5 + 0.5 * math.sin(self.t * 6)
                    self.rounded(p.w - 40 * u, rh - 2 * u, (255, 220, 120, int(40 + 50 * pulse)), radius=12 * u).draw(
                        dstrect=(int(20 * u), int(yy - rh / 2 + u), int(p.w - 40 * u), int(rh - 2 * u)))
                if i < 3:                                # medale: kamienie wiruja, zwyciezca w blasku
                    if i == 0:
                        self.add(self.t_rays, p.w * cols[0] + 12 * u + ox, yy, 90 * u, GOLD, 120, self.t * 50)
                    self.draw_gem_px((2, 6, 1)[i], p.w * cols[0] + 12 * u + ox, yy, 34 * u * (1 + 0.08 * math.sin(
                        self.t * 3 + i)), self.t * 0.3 + i * 0.2)
                else:
                    self.text(str(i + 1), p.w * cols[0] + 12 * u + ox, yy, 21 * u, (200, 200, 240), alpha=255 * k)
                if i < len(lst):
                    en = lst[i]
                    col = GOLD if i == 0 else (255, 255, 255)
                    cnt = ease((st - 0.6 - j * 0.1 - i * 0.06) / 0.9)          # wynik nabija sie od zera
                    self.text(str(en.get('name', ""))[:14], p.w * cols[1] + ox, yy, 23 * u, col, anchor='left',
                              maxw=p.w * (cols[2] - cols[1]) - 10 * u, alpha=255 * k)
                    self.text(self.fmt(int(en['score'] * cnt)), p.w * cols[2] + ox, yy, 23 * u, col, anchor='left',
                              alpha=255 * k)
                    self.text(str(en.get('level', 1)), p.w * cols[3] + ox, yy, 21 * u, (210, 210, 240), anchor='left',
                              alpha=255 * k)
                    self.text(str(en.get('date', ""))[5:], p.w * cols[4] + ox, yy, 19 * u, (170, 170, 210),
                              anchor='left', alpha=255 * k)
                    if i == 0:                           # iskry wokol imienia mistrza
                        for q in range(2):
                            a = self.t * 2 + q * math.pi
                            self.add(self.t_star, p.w * cols[1] + ox + 60 * u + math.cos(a) * 70 * u,
                                     yy + math.sin(a) * 12 * u, 26 * u, (255, 240, 180), 230, self.t * 200)
                else:
                    self.text("—", p.w * cols[1] + ox, yy, 21 * u, (120, 120, 170), anchor='left', alpha=255 * k)
            p.end()
            p.show()

    def draw_daily_records(self, weekly=False):
        u, st = self.u, self.screen_t
        e = ease(st / 0.8)
        p = self.panel('recweekly' if weekly else 'recdaily', 900 * u, 760 * u)
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.x, p.y, p.z = self.ow / 2, 210 * u + 380 * u * p.scale, (1 - e) * 1600
        p.yaw, p.pitch = (1 - e) * 1.4, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        self.add(self.t_glow, p.w / 2, 50 * u, 500 * u, (255, 180, 90), 70 + 50 * self.pulse)
        key = self.week_key() if weekly else today()
        self.wavy(tr("WYZWANIE TYGODNIA" if weekly else "WYZWANIE DNIA") + "  ·  " + key, p.w / 2, 50 * u, 36 * u, GOLD,
                  anchor='center', depth=4)
        lst = self.table('daily', key)
        cols = [0.08, 0.2, 0.62, 0.85]
        for x, lab in zip(cols, ("#", tr("Imię"), tr("Wynik"), "")):
            self.text(lab, p.w * x, 105 * u, 22 * u, (160, 160, 210), anchor='left')
        for i in range(TOP):
            yy = 160 * u + i * 66 * u
            k = self.stag(i, 0.5, 0.07, 0.4)
            ox = (1 - k) * p.w * 0.6
            if i % 2 == 0:
                self.rounded(p.w - 60 * u, 60 * u, (255, 255, 255, 12), radius=16 * u).draw(
                    dstrect=(int(30 * u), int(yy - 30 * u), int(p.w - 60 * u), int(60 * u)))
            if i < len(lst):
                self.row_fx(30 * u + ox, yy - 30 * u, p.w - 60 * u, 60 * u, i, i if i < 3 else None)
            if self.highlight == ('daily', key, i):
                pulse = 0.5 + 0.5 * math.sin(self.t * 6)
                self.rounded(p.w - 60 * u, 60 * u, (255, 220, 120, int(40 + 50 * pulse)), radius=16 * u).draw(
                    dstrect=(int(30 * u), int(yy - 30 * u), int(p.w - 60 * u), int(60 * u)))
            if i < 3:
                self.draw_gem_px((2, 6, 1)[i], p.w * cols[0] + 14 * u, yy, 54 * u, self.t * 0.3 + i * 0.2)
            else:
                self.text(str(i + 1), p.w * cols[0] + 14 * u, yy, 26 * u, (200, 200, 240))
            if i < len(lst):
                col = GOLD if i == 0 else (255, 255, 255)
                cnt = ease((st - 0.7 - i * 0.07) / 0.9)
                self.text(str(lst[i].get('name', ""))[:14], p.w * cols[1] + ox, yy, 30 * u, col, anchor='left',
                          alpha=255 * k)
                self.text(self.fmt(int(lst[i]['score'] * cnt)), p.w * cols[2] + ox, yy, 30 * u, col, anchor='left',
                          alpha=255 * k)
            else:
                self.text("—", p.w * cols[1], yy, 26 * u, (120, 120, 170), anchor='left')
        p.end()
        p.show()

    def set_rec_page(self, pg):
        self.rec_page = pg
        self.screen_t = min(self.screen_t, 0.55)
        self.sfx.play('whoosh', 0.4)

    def set_rec_diff(self, k):
        if k != getattr(self, 'rec_diff', None):
            self.rec_diff = k
            self.screen_t = min(self.screen_t, 0.55)     # panele wlatuja ponownie
            self.sfx.play('whoosh', 0.4)

    # --- gra: plansza 3D ----------------------------------------------------
    @staticmethod
    def tile_color(theme, light):
        acc = THEMES[theme][2]
        base = 26 if light else 12
        k = 0.30 if light else 0.17
        return base + acc[0] * k, base + acc[1] * k, base + 14 + acc[2] * k

    def vertex_light(self):
        """Oswietlenie wierzcholkow siatki 9x9 od blyskow wybuchow."""
        out = [[(0.0, 0.0, 0.0)] * (N + 1) for _ in range(N + 1)]
        if not self.lights:
            return out
        for j in range(N + 1):
            y = j - HN
            row = out[j]
            for i in range(N + 1):
                x = i - HN
                r = g = b = 0.0
                for lx, ly, inten, rad, col, _ in self.lights:
                    d2 = (x - lx) ** 2 + (y - ly) ** 2
                    if d2 < rad * rad * 9:
                        w = inten * math.exp(-d2 / (rad * rad))
                        r += w * col[0]
                        g += w * col[1]
                        b += w * col[2]
                m = max(r, g, b)
                if m > 0.45:                             # wiele blyskow naraz nie wybiela planszy
                    r, g, b = r * 0.45 / m, g * 0.45 / m, b * 0.45 / m
                row[i] = (r, g, b)
        return out

    @staticmethod
    def round_rect(h, rad, steps=6, edge=1):
        """Kwadrat [-h, h] z zaokraglonymi naroznikami (punkty zgodnie z ruchem wskazowek zegara);
        edge > 1 dzieli proste boki na odcinki (do efektow biegnacych po ramie)."""
        rad = max(0.0, min(rad, h))
        pts = []
        corners = ((h - rad, -h + rad, -90), (h - rad, h - rad, 0), (-h + rad, h - rad, 90), (-h + rad, -h + rad, 180))
        for i, (cx, cy, a0) in enumerate(corners):
            for j in range(steps + 1):
                a = math.radians(a0 + 90 * j / steps)
                pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
            nx_, ny_, _ = corners[(i + 1) % 4]
            a1 = math.radians(a0 + 90)
            sx, sy = cx + math.cos(a1) * rad, cy + math.sin(a1) * rad
            ex_, ey_ = nx_ + math.cos(a1) * rad, ny_ + math.sin(a1) * rad
            for j in range(1, edge):
                pts.append((sx + (ex_ - sx) * j / edge, sy + (ey_ - sy) * j / edge))
        return pts

    def poly3(self, tex, pts3, mods, uvs=None):
        """Wypukly wielokat w 3D jako wachlarz trojkatow ze srodka (kolory i UV w wierzcholkach)."""
        q = [self.cam.project(*p) for p in pts3]
        if None in q:
            return
        n = len(q)
        uvs = uvs or [(0.5, 0.5)] * n
        cxy = (sum(p[0] for p in q) / n, sum(p[1] for p in q) / n)
        cuv = (sum(t[0] for t in uvs) / n, sum(t[1] for t in uvs) / n)
        cm = tuple(int(sum(m[k] for m in mods) / n) for k in range(4))
        tex.color, tex.alpha = (255, 255, 255), 255
        for i in range(n):
            j = (i + 1) % n
            tex.draw_quad(cxy, q[i][:2], q[j][:2], q[j][:2], cuv, uvs[i], uvs[j], uvs[j], cm, mods[i], mods[j], mods[j])

    def draw_board(self):
        if self.ruin:
            self.draw_ruin()
            return
        e = HN + RIM
        ex, ey, _ = self.cam.eye()
        outer = self.round_rect(e, BOARD_R)
        # boki plyty z zaokraglonymi naroznikami (tylko widoczne od strony kamery)
        top, bot = (190, 150, 80, 255), (60, 40, 18, 255)
        holes = self.__dict__.get('holes') or ()
        for i in range(len(outer) if not holes else 0):
            (x1, y1), (x2, y2) = outer[i], outer[(i + 1) % len(outer)]
            nx, ny = y2 - y1, x1 - x2                    # normalna na zewnatrz (punkty zgodnie z ruchem wskazowek)
            fx, fy = (x1 + x2) / 2, (y1 + y2) / 2
            if nx * (ex - fx) + ny * (ey - fy) <= 0:
                continue
            self.quad3(self.t_white, ((x1, y1, 0), (x2, y2, 0), (x2, y2, -SLAB), (x1, y1, -SLAB)),
                       (top, top, bot, bot))
        # zlota rama i ciemny podklad
        pk, hk = self.pulse, self.hyper_k
        frame = [(255, 228, 150), (230, 190, 110), (160, 110, 55), (200, 150, 80)]
        if hk > 0.02:                                    # hiper: teczowa rama
            frame = [tuple(int(a + (b - a) * hk) for a, b in zip(fc, rainbow_col(self.t * 0.8 + i * 0.25, 150, 105)))
                     for i, fc in enumerate(frame)]
        frame = [tuple(min(255, int(v * (1 + 0.22 * pk))) for v in fc) + (255,) for fc in frame]

        def corner_mix(x, y, cols, half):                # kolor w punkcie: mieszanka kolorow naroznikow
            u_, v_ = (x + half) / (2 * half), (y + half) / (2 * half)
            return tuple(int(cols[0][k] * (1 - u_) * (1 - v_) + cols[1][k] * u_ * (1 - v_) + cols[2][k] * u_ * v_
                             + cols[3][k] * (1 - u_) * v_) for k in range(4))
        i0 = HN + 0.06
        if holes:                                        # mutacja: rama i podklad obrysowuja ksztalt planszy
            self.draw_shaped_board(holes, frame, corner_mix, e, i0, top, bot, ex, ey)
        else:
            self.poly3(self.t_white, [(x, y, 0) for x, y in outer], [corner_mix(x, y, frame, e) for x, y in outer])
        inner = self.round_rect(i0, BOARD_R - (e - i0))
        if not holes:
            self.poly3(self.t_white, [(x, y, 0.002) for x, y in inner], [(8, 6, 20, 255)] * len(inner))
        # zywa plansza: plynaca plazma pod polami (dwie warstwy przewijane w roznych kierunkach)
        acc = THEMES[self.theme][2]
        for j, (sx_, sy_, win, col, amp) in enumerate(((0.021, 0.034, 0.5, acc, 1.0),
                                                       (-0.027, 0.017, 0.36, (255, 255, 255), 0.45))):
            ox, oy = (self.t * sx_) % (1 - win), (self.t * sy_) % (1 - win)
            if hk > 0.02:
                col = tuple(int(a + (b - a) * hk) for a, b in zip(col, rainbow_col(self.t * 0.5 + j * 0.5, 128, 127)))
            k = amp * (0.75 + 0.5 * pk)
            m = tuple(min(255, int(v * k)) for v in col) + (255,)
            if holes:                                    # plazma tylko pod istniejacymi polami
                for r, c in self.board_cells():
                    q = [(c - HN, r - HN), (c - HN + 1, r - HN), (c - HN + 1, r - HN + 1), (c - HN, r - HN + 1)]
                    self.poly3(self.t_plasma, [(x, y, 0.004) for x, y in q], [m] * 4,
                               [(ox + (x + i0) / (2 * i0) * win, oy + (y + i0) / (2 * i0) * win) for x, y in q])
                continue
            self.poly3(self.t_plasma, [(x, y, 0.004) for x, y in inner], [m] * len(inner),
                       [(ox + (x + i0) / (2 * i0) * win, oy + (y + i0) / (2 * i0) * win) for x, y in inner])
        # pola (fala obrotow przy zmianie etapu, fale po kaskadach)
        lights = self.vertex_light()
        wz = self.wave_grid()
        flipping = -0.5 < self.flip_t < 1.6
        holes = self.__dict__.get('holes') or ()
        warn = self.mode == 'mutate' and self.mut_in <= 1 and self.mut_next is not None and self.phase in LIVE
        for r in range(N):
            for c in range(N):
                x0, y0 = c - HN + 0.04, r - HN + 0.04
                x1, y1 = x0 + 0.92, y0 + 0.92
                ma = self.__dict__.get('mut_anim')
                if ma and (r, c) in ma['back'] and ma['t'] < MUT_ANIM * 0.8:
                    continue                             # pole dopiero wyrasta
                if (r, c) in holes:                      # wyciete pole: przez dziure widac kosmos
                    if warn and (r, c) not in self.mut_next:     # pole zaraz wroci - zielony zarys
                        pz = int(60 + 60 * math.sin(self.t * 9))
                        self.quad3(self.t_tile, ((x0, y0, 0.01), (x1, y0, 0.01), (x1, y1, 0.01), (x0, y1, 0.01)),
                                   [(90, 255, 180, pz)] * 4)
                    continue
                theme, ang = self.theme, 0.0
                if flipping:
                    d = self.flip_delay(r, c)
                    ang = math.pi * min(1.0, max(0.0, (self.flip_t - d * 0.09) / 0.45))
                    theme = self.flip_from if ang < math.pi / 2 else self.flip_to
                base = self.tile_color(theme, (r + c) % 2 == 0)
                if (r, c) in self.poison_cells():          # zatrute pole: bulgoczaca zielen
                    pz = 0.5 + 0.5 * math.sin(self.t * 3 + r * 1.3 + c * 0.7)
                    base = (30 + 30 * pz, 140 + 70 * pz, 40 + 20 * pz)
                if warn and (r, c) in self.mut_next:     # to pole zaraz zniknie - pulsuje na czerwono
                    pz = 0.5 + 0.5 * math.sin(self.t * 9)
                    base = (base[0] + (230 - base[0]) * pz, base[1] * (1 - 0.6 * pz), base[2] * (1 - 0.5 * pz))
                if hk > 0.02:
                    rc = rainbow_col(self.t * 0.5 + (r + c) * 0.06, 45, 40)
                    base = tuple(a + (b - a) * hk * 0.6 for a, b in zip(base, rc))
                shade = 0.8 + 0.2 * (r / N)
                if 0 < ang < math.pi:
                    ca, sa = math.cos(ang), math.sin(ang)
                    cy, hy = (y0 + y1) / 2, (y1 - y0) / 2
                    pts = ((x0, cy - hy * ca, hy * sa + 0.01), (x1, cy - hy * ca, hy * sa + 0.01),
                           (x1, cy + hy * ca, -hy * sa + 0.01), (x0, cy + hy * ca, -hy * sa + 0.01))
                    shade *= 0.5 + 0.5 * abs(ca) + 0.3 * sa
                elif wz:
                    pts = ((x0, y0, 0.01 + wz[r][c]), (x1, y0, 0.01 + wz[r][c + 1]),
                           (x1, y1, 0.01 + wz[r + 1][c + 1]), (x0, y1, 0.01 + wz[r + 1][c]))
                else:
                    pts = ((x0, y0, 0.01), (x1, y0, 0.01), (x1, y1, 0.01), (x0, y1, 0.01))
                mods = []
                for vi, vj in ((c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1)):
                    L = lights[vj][vi]
                    up = 1 + (wz[vj][vi] * 1.6 if wz else 0)          # grzbiet fali jasniejszy
                    mods.append((min(255, int(base[0] * shade * up + L[0] * 255)),
                                 min(255, int(base[1] * shade * up + L[1] * 255)),
                                 min(255, int(base[2] * shade * up + L[2] * 255)), 205))
                self.quad3(self.t_tile, pts, mods)
        if not holes:
            self.draw_frame_fx(e, i0, hk)

    def board_cells(self):
        holes = self.__dict__.get('holes') or ()
        return [(r, c) for r in range(N) for c in range(N) if (r, c) not in holes]

    @staticmethod
    def round_quad(x0, y0, x1, y1, rounds, rad, steps=5):
        """Prostokat (zgodnie z ruchem wskazowek) z zaokraglonymi wybranymi rogami: lg, pg, pd, ld."""
        pts = []
        for (cx, cy, sx, sy, a0), rd in zip(((x0, y0, 1, 1, math.pi), (x1, y0, -1, 1, 1.5 * math.pi),
                                            (x1, y1, -1, -1, 0.0), (x0, y1, 1, -1, 0.5 * math.pi)), rounds):
            if rd:
                ox, oy = cx + sx * rad, cy + sy * rad
                pts += [(ox + math.cos(a0 + math.pi / 2 * i / steps) * rad, oy + math.sin(a0 + math.pi / 2 * i / steps) * rad)
                        for i in range(steps + 1)]
            else:
                pts.append((cx, cy))
        return pts

    def shape_geometry(self, holes):
        """Ksztalt planszy z wycieciami (liczony raz na ksztalt): pola ramy i podkladu z zaokraglonymi
        rogami wypuklymi, wypelnienia rogow wkleslych i krawedzie bokow plyty."""
        key = frozenset(holes)
        cache = self.__dict__.setdefault('shape_cache', {})
        if key in cache:
            return cache[key]
        w = RIM
        RO, RI, FR = BOARD_R, max(0.06, BOARD_R - w), 0.3

        def out(r, c):
            return not (0 <= r < N and 0 <= c < N) or (r, c) in holes
        cells = [(r, c) for r in range(N) for c in range(N) if (r, c) not in holes]
        gold, dark, fill, edges, dfill, fdat = [], [], [], [], [], []
        for r, c in cells:
            rounds = [out(r + dy, c) and out(r, c + dx) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            gold.append(self.round_quad(c - HN - w, r - HN - w, c - HN + 1 + w, r - HN + 1 + w, rounds, RO))
            dark.append(self.round_quad(c - HN, r - HN, c - HN + 1, r - HN + 1, rounds, RI))

        def covered(x, y):
            for r in range(int(math.floor(y + HN)) - 1, int(math.floor(y + HN)) + 2):
                for c in range(int(math.floor(x + HN)) - 1, int(math.floor(x + HN)) + 2):
                    if not out(r, c) and abs(x - (c - HC)) < 0.5 + w - 1e-4 and abs(y - (r - HC)) < 0.5 + w - 1e-4:
                        return True
            return False
        for (r, c) in [(r, c) for r in range(N) for c in range(N) if (r, c) in holes]:
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):     # rog wklesly: dwa sasiednie pola istnieja
                if out(r, c + dx) or out(r + dy, c):
                    continue
                px, py = c - HC + dx * (0.5 - w), r - HC + dy * (0.5 - w)
                qx, qy = px - dx * FR, py - dy * FR
                arc = [(qx + dx * FR * math.cos(k * math.pi / 10), qy + dy * FR * math.sin(k * math.pi / 10)) for k in range(6)]
                fill.append(((px, py), arc))
                fdat.append((qx, qy, dx, dy))
                rd = FR + w                                  # podklad: wspolsrodkowy luk, takze zaokraglony
                arc_d = [(qx + dx * rd * math.cos(k * math.pi / 10), qy + dy * rd * math.sin(k * math.pi / 10)) for k in range(6)]
                dfill.append(((c - HC + dx * 0.5, r - HC + dy * 0.5), arc_d))
                for i in range(5):
                    edges.append((arc[i], arc[i + 1], (qx, qy)))
        def in_fillet(x, y):                              # punkt pod wypelnieniem rogu wkleslego
            for qx, qy, dx, dy in fdat:
                ux, uy = (x - qx) * dx, (y - qy) * dy
                if -1e-4 <= ux <= FR + 1e-4 and -1e-4 <= uy <= FR + 1e-4 and ux * ux + uy * uy >= FR * FR - 1e-3:
                    return True
            return False
        for poly in gold:                                 # boki plyty: odcinki obrysu, za ktorymi nic nie ma
            n = len(poly)
            for i in range(n):
                (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
                nx, ny = y2 - y1, x1 - x2
                ln = math.hypot(nx, ny) or 1.0
                parts = max(1, int(ln / 0.1))             # krotkie kawalki - pod wypelnieniami rogow bez bokow
                for k in range(parts):
                    a_, b_ = k / parts, (k + 1) / parts
                    sx1, sy1 = x1 + (x2 - x1) * a_, y1 + (y2 - y1) * a_
                    sx2, sy2 = x1 + (x2 - x1) * b_, y1 + (y2 - y1) * b_
                    mx, my = (sx1 + sx2) / 2 + nx / ln * 0.02, (sy1 + sy2) / 2 + ny / ln * 0.02
                    if not covered(mx, my) and not in_fillet(mx, my):
                        edges.append(((sx1, sy1), (sx2, sy2), None))
        cache.clear() if len(cache) > 16 else None
        cache[key] = (gold, dark, fill, edges, dfill)
        return cache[key]

    def fan3(self, tex, apex, pts, col, z):
        a = self.cam.project(apex[0], apex[1], z)
        q = [self.cam.project(x, y, z) for x, y in pts]
        if a is None or None in q:
            return
        tex.color, tex.alpha = (255, 255, 255), 255
        for i in range(len(q) - 1):
            tex.draw_quad(a[:2], q[i][:2], q[i + 1][:2], q[i + 1][:2], (0.5, 0.5), (0.5, 0.5), (0.5, 0.5), (0.5, 0.5),
                          col, col, col, col)

    def draw_shaped_board(self, holes, frame, corner_mix, e, i0, top, bot, ex, ey):
        """Plansza z wycieciami: rama, boki i podklad biegna wzdluz ksztaltu, wszystkie rogi zaokraglone;
        pola mutacji plynnie sie kurcza i wyrastaja."""
        ma = self.__dict__.get('mut_anim')
        k = 1.0
        if ma:
            k = ease_io(min(1.0, ma['t'] / MUT_ANIM))
            holes = set(holes) | ma['back']               # wyrastajace pola rysujemy osobno
        gold, dark, fill, edges, dfill = self.shape_geometry(holes)
        for p1, p2, ctr in edges:                         # boki widoczne od strony kamery
            fx, fy = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
            nx, ny = (ctr[0] - fx, ctr[1] - fy) if ctr else (p2[1] - p1[1], p1[0] - p2[0])
            if nx * (ex - fx) + ny * (ey - fy) <= 0:
                continue
            self.quad3(self.t_white, ((p1[0], p1[1], 0), (p2[0], p2[1], 0), (p2[0], p2[1], -SLAB),
                                      (p1[0], p1[1], -SLAB)), (top, top, bot, bot))
        for poly in gold:
            self.poly3(self.t_white, [(x, y, 0) for x, y in poly], [corner_mix(x, y, frame, e) for x, y in poly])
        for apex, arc in fill:
            self.fan3(self.t_white, apex, arc, corner_mix(apex[0], apex[1], frame, e), 0.0)
        for poly in dark:
            self.poly3(self.t_white, [(x, y, 0.002) for x, y in poly], [(8, 6, 20, 255)] * len(poly))
        for apex, arc in dfill:                           # rog wklesly podkladu odciety lukiem w kolorze ramy
            self.fan3(self.t_white, apex, arc, (8, 6, 20, 255), 0.003)
        if ma:                                            # pola w trakcie mutacji: kurcza sie / wyrastaja
            for cells, kk in ((ma['gone'], 1 - k), (ma['back'], k)):
                if kk <= 0.01:
                    continue
                for r, c in cells:
                    cx, cy = c - HC, r - HC
                    h, hi = (0.5 + RIM) * kk, 0.5 * kk
                    rr = min(BOARD_R, h)
                    g = self.round_quad(cx - h, cy - h, cx + h, cy + h, [True] * 4, rr)
                    d = self.round_quad(cx - hi, cy - hi, cx + hi, cy + hi, [True] * 4, max(0.02, rr - RIM * kk))
                    self.poly3(self.t_white, [(x, y, 0.001) for x, y in g], [corner_mix(x, y, frame, e) for x, y in g])
                    self.poly3(self.t_white, [(x, y, 0.003) for x, y in d], [(8, 6, 20, 255)] * len(d))

    def draw_frame_fx(self, e, i0, hk):
        """Efekty na zlotej ramie: faza, przebiegajacy polysk, zar przy kaskadach, kamienie w naroznikach
        i swiatelka biegnace dookola."""
        t = self.t
        mid = self.round_rect((e + i0) / 2, BOARD_R - (e - i0) / 2, 6, 12)
        n = len(mid)
        # faza: jasna krawedz zewnetrzna i wewnetrzna (zloto wyglada na grubo odlewane)
        for path, col, a, w in ((self.round_rect(e - 0.02, BOARD_R - 0.02, 6, 4), (255, 235, 170), 80, 0.035),
                                (self.round_rect(i0 + 0.015, BOARD_R - (e - i0) + 0.015, 6, 4), (255, 245, 210), 110,
                                 0.03)):
            self.polyline3([(x, y, 0.012) for x, y in path + path[:1]], col, a, w)
        # polysk przesuwajacy sie po skosie co kilka sekund
        sp = (t * 0.32) % 1.8 - 0.4
        for i in range(n):
            (x1, y1), (x2, y2) = mid[i], mid[(i + 1) % n]
            d = ((x1 + x2) / 2 + (y1 + y2) / 2) / (4 * e) + 0.5
            a = 230 * math.exp(-((d - sp) / 0.06) ** 2)
            if a > 6:
                self.polyline3([(x1, y1, 0.014), (x2, y2, 0.014)], (255, 250, 225), a, 0.28)
        # zar ramy przy kaskadach (rosnie z dlugoscia kaskady, gasnie powoli)
        heat_goal = min(1.0, max(0, self.cascade - 1) / 5) if self.phase in ('clear', 'fall', 'chain') else 0.0
        self.frame_heat = getattr(self, 'frame_heat', 0.0)
        self.frame_heat += (heat_goal - self.frame_heat) * (0.25 if heat_goal > self.frame_heat else 0.04)
        fh = self.frame_heat
        if fh > 0.02:
            hc = tuple(int(a + (b - a) * fh) for a, b in zip((255, 190, 90), (255, 90, 40)))
            for i in range(0, n, 2):
                (x1, y1), (x2, y2) = mid[i], mid[(i + 2) % n]
                fl = 0.7 + 0.3 * math.sin(t * 9 + i * 0.7)
                self.polyline3([(x1, y1, 0.016), (x2, y2, 0.016)], hc, 200 * fh * fl, 0.34 + 0.12 * fh)
        # kamienie wysadzane w naroznikach (wiruja, mrugaja w rytm muzyki)
        cell = self.board_c[2] / 4 if getattr(self, 'board_c', None) else 40
        q = (e + i0) / 2 - (BOARD_R - (e - i0) / 2) * (1 - 0.7071)
        for j, (x, y) in enumerate(((-q, -q), (q, -q), (q, q), (-q, q))):
            p = self.cam.project(x, y, 0.05)
            if not p:
                continue
            kind = (self.theme + j * 2) % KINDS
            self.add(self.t_glow, p[0], p[1], cell * 0.8, GEM_UI[kind], 110 + 90 * self.pulse)
            self.draw_gem_px(kind, p[0], p[1], cell * 0.4, t * 0.25 + j * 0.25)
            if (int(t * 1.5) + j) % 4 == 0:              # blysk na kamieniu
                self.add(self.t_star, p[0] - cell * 0.08, p[1] - cell * 0.08, cell * 0.4, (255, 255, 255),
                         200 * (0.5 + 0.5 * math.sin(t * 9)), t * 120)
        # swiatelka biegnace dookola (po zaokraglonej ramie)
        k = 2 + int(2 * hk) + int(2 * fh)
        for i in range(k):
            pos = (t * (0.07 + 0.12 * hk + 0.1 * fh) + i / k) % 1.0 * n
            a_, b_ = mid[int(pos) % n], mid[(int(pos) + 1) % n]
            f = pos - int(pos)
            x, y = a_[0] + (b_[0] - a_[0]) * f, a_[1] + (b_[1] - a_[1]) * f
            self.bill(self.t_glow, x, y, 0.05, 1.0, (255, 230, 160), 200)
            self.bill(self.t_star, x, y, 0.05, 0.7, (255, 255, 255), 230, t * 90)

    # --- koniec gry: plansza peka i rozpada sie kawalek po kawalku ----------------------------
    @staticmethod
    def clip_poly(poly, a, b, c):
        """Czesc wielokata spelniajaca a*x + b*y <= c (Sutherland-Hodgman)."""
        out = []
        n = len(poly)
        for i in range(n):
            p, q = poly[i], poly[(i + 1) % n]
            fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
            if fp <= 0:
                out.append(p)
            if (fp < 0 < fq) or (fq < 0 < fp):
                k = fp / (fp - fq)
                out.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
        return out

    def clip_rect(self, poly, x0, y0, x1, y1):
        for a, b, c in ((-1, 0, -x0), (1, 0, x1), (0, -1, -y0), (0, 1, y1)):
            if len(poly) < 3:
                return []
            poly = self.clip_poly(poly, a, b, c)
        return poly if len(poly) >= 3 else []

    @staticmethod
    def poly_area(poly):
        return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly)))) / 2

    def ruin_style(self):
        """Sposob rozpadu: zamarzniecie w lodowej krainie, wybuch po bombie, inaczej losowo (bez powtorki)."""
        if self.over_reason == 'frozen':
            st = 'freeze'
        elif self.over_reason == 'bomb':
            st = 'blast'
        else:
            st = random.choice([x for x in RUIN_STYLES if x != self.__dict__.get('last_ruin')])
        self.last_ruin = st
        return st

    def start_ruin(self, style=None):
        """Siec pekniec, a potem rozpad planszy wzdluz nich na nieregularne odlamki - pola i rama na wiele
        kawalkow. Uklad pekniec i ruch odlamkow zaleza od stylu."""
        rng = random.Random()
        e = HN + RIM
        style = style or self.ruin_style()
        ox, oy = rng.uniform(-2.2, 2.2), rng.uniform(-2.2, 2.2)
        if style in ('vortex', 'blast'):
            ox, oy = rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6)
        seeds = []
        if style == 'crumble':                           # rowne, drobne kawalki (kruszy sie jak piaskowiec)
            sp = 0.62
            for i in range(int(2 * e / sp) + 2):
                for j in range(int(2 * e / sp) + 2):
                    seeds.append((-e + (i + rng.uniform(0.15, 0.85)) * sp, -e + (j + rng.uniform(0.15, 0.85)) * sp))
        elif style == 'vortex':                          # ramiona spirali wokol srodka
            for arm in range(7):
                for k in range(26):
                    rr = 0.25 + k * 0.42
                    a = arm * 2 * math.pi / 7 + rr * 0.55 + rng.uniform(-0.12, 0.12)
                    seeds.append((ox + math.cos(a) * rr, oy + math.sin(a) * rr))
        else:                                            # pierscienie wokol punktow uderzenia
            origins = [(ox, oy)]
            if style == 'freeze':                        # lod peka naraz w kilku miejscach
                origins += [(rng.uniform(-3, 3), rng.uniform(-3, 3)) for _ in range(2)]
            for (px, py) in origins:
                seeds.append((px + rng.uniform(-0.05, 0.05), py + rng.uniform(-0.05, 0.05)))
                R, k = 0.32, 0
                while R < (13 if len(origins) == 1 else 3.2):
                    step = (0.36 if len(origins) == 1 else 0.5) + 0.13 * k
                    m = max(5, int(round(2 * math.pi * R / step)))
                    base = rng.uniform(0, 2 * math.pi)
                    for i in range(m):
                        a = base + (i + rng.uniform(-0.3, 0.3)) * 2 * math.pi / m
                        rr = R * rng.uniform(0.86, 1.14)
                        seeds.append((px + math.cos(a) * rr, py + math.sin(a) * rr))
                    k += 1
                    R *= 1.42
        seeds = [q for q in seeds if -e - 1.2 < q[0] < e + 1.2 and -e - 1.2 < q[1] < e + 1.2]
        # komorki Voronoi = odlamki; ich krawedzie = pekniecia
        cells, edges = [], {}
        for i, (px, py) in enumerate(seeds):
            poly = [(-e, -e), (e, -e), (e, e), (-e, e)]
            for j, (qx, qy) in enumerate(seeds):
                if i == j or abs(qx - px) > 3.0 or abs(qy - py) > 3.0:
                    continue
                poly = self.clip_poly(poly, qx - px, qy - py, (qx * qx + qy * qy - px * px - py * py) / 2)
                if len(poly) < 3:
                    break
            if len(poly) >= 3:
                cells.append(poly)
                for a_, b_ in zip(poly, poly[1:] + poly[:1]):
                    on_rim = (abs(a_[0]) > e - 1e-6 and abs(b_[0]) > e - 1e-6) or \
                             (abs(a_[1]) > e - 1e-6 and abs(b_[1]) > e - 1e-6)
                    if on_rim:
                        continue
                    key = (round((a_[0] + b_[0]) * 50), round((a_[1] + b_[1]) * 50))
                    if key not in edges:
                        edges[key] = (a_, b_)
        cracks = []
        for a_, b_ in edges.values():                    # postrzepione pekniecie: lamana z drobnym szumem
            L = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
            if L < 1e-3:
                continue
            nx, ny = -(b_[1] - a_[1]) / L, (b_[0] - a_[0]) / L
            n = max(2, int(L / 0.12))
            pts = [a_]
            for i in range(1, n):
                f = i / n
                off = rng.uniform(-0.035, 0.035) * min(1.0, L * 2)
                pts.append((a_[0] + (b_[0] - a_[0]) * f + nx * off, a_[1] + (b_[1] - a_[1]) * f + ny * off))
            pts.append(b_)
            mx, my = (a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2
            d = math.hypot(mx - ox, my - oy)
            cracks.append({'pts': pts, 'd': d, 'w': max(0.6, 2.2 - d * 0.25)})
        holes = self.__dict__.get('holes') or set()
        if holes:                                        # mutacja: pekniecia tylko na istniejacej plycie
            def on_board(x, y):
                r0, c0 = int(math.floor(y + HN)), int(math.floor(x + HN))
                for r in range(r0 - 1, r0 + 2):
                    for c in range(c0 - 1, c0 + 2):
                        if 0 <= r < N and 0 <= c < N and (r, c) not in holes and \
                                abs(x - (c - HC)) <= 0.5 + RIM and abs(y - (r - HC)) <= 0.5 + RIM:
                            return True
                return False
            kept = []
            for cr in cracks:
                run = []
                for q in cr['pts']:
                    if on_board(*q):
                        run.append(q)
                    else:
                        if len(run) >= 2:
                            kept.append(dict(cr, pts=run))
                        run = []
                if len(run) >= 2:
                    kept.append(dict(cr, pts=run))
            cracks = kept
        # odlamki: komorka przycieta do pola (pola maja wlasne krawedzie) albo do ramy
        holes = self.__dict__.get('holes') or set()
        rects = [('tile', r, c, c - HN, r - HN, c - HN + 1, r - HN + 1) for r in range(N) for c in range(N)
                 if (r, c) not in holes]
        if holes:                                        # mutacja: rama rozpada sie w ksztalcie planszy
            w, seen = RIM, set()

            def out(r, c):
                return not (0 <= r < N and 0 <= c < N) or (r, c) in holes
            for _, r, c, x0, y0, x1, y1 in list(rects):
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if (dr or dc) and out(r + dr, c + dc) and (r + dr, c + dc, r, c) not in seen:
                            seen.add((r + dr, c + dc, r, c))
                            xa, xb = (x0 - w, x0) if dc < 0 else (x1, x1 + w) if dc > 0 else (x0, x1)
                            ya, yb = (y0 - w, y0) if dr < 0 else (y1, y1 + w) if dr > 0 else (y0, y1)
                            key = (round(xa, 3), round(ya, 3))
                            if dr and dc and key in seen:
                                continue
                            seen.add(key)
                            rects.append(('frame', -1, -1, xa, ya, xb, yb))
        else:
            rects += [('frame', -1, -1, -e, -e, e, -HN), ('frame', -1, -1, -e, HN, e, e),
                      ('frame', -1, -1, -e, -HN, -HN, HN), ('frame', -1, -1, HN, -HN, e, HN)]
        pieces = []
        for poly in cells:
            xs, ys = [q[0] for q in poly], [q[1] for q in poly]
            bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
            for kind, r, c, x0, y0, x1, y1 in rects:
                if bx1 <= x0 or bx0 >= x1 or by1 <= y0 or by0 >= y1:
                    continue
                frag = self.clip_rect(poly, x0, y0, x1, y1)
                if not frag or self.poly_area(frag) < 0.004:
                    continue
                cx_ = sum(q[0] for q in frag) / len(frag)
                cy_ = sum(q[1] for q in frag) / len(frag)
                pc = {'kind': kind, 'r': r, 'c': c, 'x': cx_, 'y': cy_,
                      'loc': [(q[0] - cx_, q[1] - cy_) for q in frag]}
                if kind == 'tile':                       # wnetrze pola (ciemna szczelina 0.04 przy krawedzi)
                    inner = self.clip_rect(frag, x0 + 0.04, y0 + 0.04, x1 - 0.04, y1 - 0.04)
                    pc['inner'] = [(q[0] - cx_, q[1] - cy_) for q in inner]
                    pc['shade'] = 1.0
                else:
                    pc['shade'] = rng.uniform(0.8, 1.08)
                d = math.hypot(cx_ - ox, cy_ - oy)
                if style == 'crumble':                   # od dolnej krawedzi w gore
                    pc['delay'] = RUIN_CRACK + (e - cy_) * 0.11 + rng.uniform(0, 0.18)
                elif style == 'blast':                   # prawie naraz, srodek pierwszy
                    pc['delay'] = RUIN_CRACK + d * 0.02 + rng.uniform(0, 0.1)
                else:
                    pc['delay'] = RUIN_CRACK + d * 0.075 + rng.uniform(0, 0.12)
                pc['r0'], pc['a0'] = d, math.atan2(cy_ - oy, cx_ - ox)
                ang = math.atan2(cy_ - oy, cx_ - ox)
                sp = rng.uniform(0.8, 2.6) + max(0.0, 2.5 - d) * 0.6     # przy uderzeniu odpryskuja mocniej
                pc['vx'], pc['vy'] = math.cos(ang) * sp, math.sin(ang) * sp
                pc['vz'] = rng.uniform(1.5, 5.0) + max(0.0, 2.0 - d) * 1.5
                pc['wx'], pc['wy'] = rng.uniform(-8, 8), rng.uniform(-8, 8)
                pc['th'] = 0.22 + 0.15 * math.sqrt(self.poly_area(frag))
                pc['fell'] = False
                pieces.append(pc)
        tile_fall = {}
        for pc in pieces:
            if pc['kind'] == 'tile':
                key = (pc['r'], pc['c'])
                tile_fall[key] = min(tile_fall.get(key, 99.0), pc['delay'])
        if self.mode == 'mine':                          # skala pryska razem z plansza
            for r in range(N):
                for c in range(N):
                    if self.rock[r][c]:
                        for _ in range(int(3 * self.fxm)):
                            q = Particle(self.wx(c), self.wx(r), 0.4, random.uniform(-2, 2), random.uniform(-2, 2),
                                         random.uniform(2, 6), 1.6, random.uniform(0.15, 0.28),
                                         ROCK_COLS[self.rock[r][c]], 'shard', grav=14)
                            q.vr, q.va = random.uniform(-5, 5), random.uniform(-500, 500)
                            self.particles.append(q)
        if self.mode == 'ice':                           # lod pryska na kawalki razem z plansza
            for c in range(N):
                for _ in range(int(4 * self.fxm * min(4, self.ice[c]))):
                    q = Particle(self.wx(c) + random.uniform(-.45, .45), 4 - random.uniform(0, self.ice[c]), 0.9,
                                 random.uniform(-2.5, 2.5), random.uniform(-2.5, 1), random.uniform(3, 8), 1.6,
                                 random.uniform(0.14, 0.26), ICE_COL, 'shard', grav=16, bounce=False)
                    q.vr, q.va = random.uniform(-5, 5), random.uniform(-500, 500)
                    self.particles.append(q)
            self.ice = [0.0] * N
        if style == 'crumble':                           # pekniecia przy kruszeniu nie biegna od punktu
            for cr in cracks:
                cr['d'] = rng.uniform(0, 6)
                cr['w'] = 0.9
        self.ruin = {'t': 0.0, 'o': (ox, oy), 'pieces': pieces, 'cracks': cracks, 'tile_fall': tile_fall,
                     'gems_out': set(), 'snd': 0.0, 'style': style}
        if style == 'blast':
            self.sfx.play('mega', 0.7)
        elif style == 'vortex':
            self.sfx.play('charge', 0.8)
        elif style == 'freeze':
            self.sfx.play('shatter', 0.6)
        self.sfx.play('crack', 0.9)
        self.sfx.play('impact', 0.6)
        self.sfx.play('thunder', 0.4)
        self.shake = max(self.shake, 0.8)
        self.light(ox, oy, 2.0, 2.5, (1.0, 0.8, 0.55), 2.5)

    def update_ruin(self, dt):
        R = self.ruin
        if not R:
            return
        R['t'] += dt
        t = R['t']
        if R['style'] == 'blast' and t > RUIN_CRACK - 0.1 and not R.get('boom'):
            R['boom'] = True                             # wybuch spod planszy
            self.mega_fx(*R['o'])
            self.do_flash(0.5, (255, 220, 160))
            self.shake = max(self.shake, 1.4)
        if t < RUIN_CRACK and random.random() < dt * 10:  # trzeszczenie przed rozpadem
            self.sfx.play('crack', 0.25 + 0.4 * t / RUIN_CRACK)
            self.shake = max(self.shake, 0.2 + 0.3 * t / RUIN_CRACK)
        for (r, c), d in R['tile_fall'].items():         # kamien spada razem z pierwszym odlamkiem swojego pola
            if t >= d and (r, c) not in R['gems_out']:
                R['gems_out'].add((r, c))
                g = self.grid[r][c]
                if g is not None:
                    ang = math.atan2(self.wx(r) - R['o'][1], self.wx(c) - R['o'][0])
                    st = R['style']
                    if st == 'blast':
                        q = Particle(self.wx(g.x), self.wx(g.y), GEM_Z, math.cos(ang) * 3, math.sin(ang) * 3,
                                     random.uniform(12, 18), 3.0, 1.0, GEM_UI[g.kind], 'gem', grav=8, kind=g.kind)
                    elif st == 'vortex':
                        q = Particle(self.wx(g.x), self.wx(g.y), GEM_Z, 0, 0, 0.5, 1.6, 1.0, GEM_UI[g.kind], 'gem',
                                     kind=g.kind)
                        q.swirl = 3.5
                    else:
                        sp = 0.3 if st == 'crumble' else 1.5
                        q = Particle(self.wx(g.x), self.wx(g.y), GEM_Z + g.z, math.cos(ang) * sp, math.sin(ang) * sp,
                                     random.uniform(0.5, 1.5) if st == 'crumble' else random.uniform(3, 5), 3.0, 1.0,
                                     GEM_UI[g.kind], 'gem', grav=16, kind=g.kind)
                    q.vr = random.uniform(-3, 3)
                    self.particles.append(q)
                    self.grid[r][c] = None
        started = 0
        for pc in R['pieces']:
            if pc['fell'] or t < pc['delay']:
                continue
            pc['fell'] = True
            started += 1
            if random.random() < 0.35 * self.fxm:        # pyl i iskry z krawedzi odlamka
                x, y = pc['x'], pc['y']
                self.particles.append(Particle(x, y, 0.05, random.uniform(-.5, .5), random.uniform(-.5, .5),
                                               random.uniform(0.3, 0.9), 1.2, random.uniform(.6, 1.0),
                                               (150, 135, 170), 'glint', self.t_smoke))
                col = (255, 210, 120) if pc['kind'] == 'frame' else RUIN_CRACK_COL[R['style']]
                for _ in range(2):
                    a, sp = random.uniform(0, 6.28), random.uniform(1, 3.5)
                    self.particles.append(Particle(x, y, 0.15, math.cos(a) * sp, math.sin(a) * sp,
                                                   random.uniform(1, 4), random.uniform(.3, .7), random.uniform(.1, .2),
                                                   col, 'spark', self.t_spark, grav=10))
        if started:
            R['snd'] -= dt
            if R['snd'] <= 0:                            # seria trzaskow zamiast dzwieku na kazdy odlamek
                R['snd'] = 0.06
                self.sfx.play(random.choice(('crack', 'shatter')), min(0.8, 0.2 + 0.03 * started))
                self.shake = max(self.shake, 0.3)

    @staticmethod
    def ruin_rot(o, ax, ay):
        x, y, z = o
        y, z = y * math.cos(ax) - z * math.sin(ax), y * math.sin(ax) + z * math.cos(ax)
        x, z = x * math.cos(ay) + z * math.sin(ay), -x * math.sin(ay) + z * math.cos(ay)
        return x, y, z

    def ruin_fan(self, tex, pts, mod):
        """Wypukly wielokat (rzutowane punkty) jako wachlarz trojkatow."""
        for i in range(1, len(pts) - 1):
            tex.draw_quad(pts[0], pts[i], pts[i + 1], pts[i + 1], (0, 0), (1, 0), (1, 1), (1, 1), mod, mod, mod, mod)

    def draw_ruin(self):
        R = self.ruin
        t = R['t']
        ox, oy = R['o']
        cam = self.cam
        ex, ey, ez = cam.eye()
        crack_r = (min(1.0, t / RUIN_CRACK) ** 0.7) * 14         # front pekniec biegnie od punktu uderzenia
        style = R.get('style', 'shatter')
        ccol = RUIN_CRACK_COL[style]
        frame_top = (235, 190, 110)
        slab_hi, slab_lo = (140, 100, 50), (55, 38, 18)
        tw, tt = self.t_white, self.t_tile
        tw.color, tw.alpha = (255, 255, 255), 255
        tt.color, tt.alpha = (255, 255, 255), 255
        flying = []
        for pc in R['pieces']:
            tau = t - pc['delay']
            if tau >= 0:
                flying.append((tau, pc))
                continue
            # odlamek jeszcze na miejscu: tuz przed oderwaniem drzy
            jit = 0.015 if tau > -0.15 else 0.0
            cx_, cy_ = pc['x'] + random.uniform(-jit, jit), pc['y'] + random.uniform(-jit, jit)
            top = [cam.project(cx_ + lx, cy_ + ly, 0.0) for lx, ly in pc['loc']]
            if None in top:
                continue
            if pc['kind'] == 'frame':
                k = pc['shade'] * (1 + 0.15 * self.pulse)
                self.ruin_fan(tw, [q[:2] for q in top], tuple(min(255, int(v * k)) for v in frame_top) + (255,))
            else:
                self.ruin_fan(tw, [q[:2] for q in top], (8, 6, 20, 255))
                if len(pc['inner']) >= 3:
                    base = self.tile_color(self.theme, (pc['r'] + pc['c']) % 2 == 0)
                    shade = 0.8 + 0.2 * (pc['r'] / N)
                    inn = [cam.project(cx_ + lx, cy_ + ly, 0.01) for lx, ly in pc['inner']]
                    if None not in inn:
                        self.ruin_fan(tt, [q[:2] for q in inn],
                                      (int(base[0] * shade), int(base[1] * shade), int(base[2] * shade), 215))
        # pekniecia: ciemna szczelina z zarzacym sie wnetrzem; gasna, gdy odlamki odpadaja
        glow_k = 0.6 + 0.4 * math.sin(t * 30)
        for cr in R['cracks']:
            d = cr['d']
            if d > crack_r:
                continue
            fall = RUIN_CRACK + d * 0.075
            fade = 1.0 if t < fall else max(0.0, 1 - (t - fall) * 4)
            if fade <= 0:
                continue
            grow = min(1.0, (crack_r - d) / 1.2)
            pts = cr['pts']
            n = max(2, int(len(pts) * grow + 0.999))
            pp = [cam.project(x, y, 0.025) for x, y in pts[:n]]
            if None in pp:
                continue
            w = cr['w']
            for a_, b_ in zip(pp, pp[1:]):
                self.seg(tw, a_[0], a_[1], b_[0], b_[1], max(2.0, 0.05 * w * a_[2]), (10, 4, 2), 230 * fade)
            for a_, b_ in zip(pp, pp[1:]):
                if style != 'crumble':
                    self.seg(self.t_beam, a_[0], a_[1], b_[0], b_[1], max(1.5, 0.045 * w * a_[2]), ccol,
                             (150 + 80 * glow_k) * fade * min(1.0, w / 1.5))
        # odlamki w locie (najdalsze najpierw)
        tw.color, tw.alpha = (255, 255, 255), 255         # seg() zmienil modulacje tekstury
        flying.sort(key=lambda it: it[0])
        for tau, pc in reversed(flying):
            sc, tint = 1.0, None
            if style == 'vortex':                        # wciagane spirala do srodka, maleja i znikaja
                r_ = pc['r0'] * max(0.0, 1 - tau * 0.75) ** 1.3
                a_ = pc['a0'] + tau * (1.5 + 4.0 / (pc['r0'] + 0.6))
                cx_, cy_ = ox + math.cos(a_) * r_, oy + math.sin(a_) * r_
                cz = -tau * tau * 2.5
                sc = max(0.0, 1 - tau * 0.6)
                ax, ay = pc['wx'] * tau * 0.5, pc['wy'] * tau * 0.5
                tint = (int(150 + 100 * min(1, tau)), 110, 255)
                if sc <= 0.02:
                    continue
            elif style == 'blast':                       # wystrzal od spodu prosto w kamere
                cz = (pc['vz'] * 2.6 + 3) * tau - 5.0 * tau * tau
                cx_, cy_ = pc['x'] + pc['vx'] * tau * 1.4, pc['y'] + pc['vy'] * tau * 1.4
                ax, ay = pc['wx'] * tau * 1.3, pc['wy'] * tau * 1.3
                if cz > 22:
                    continue
            elif style == 'crumble':                     # osypuje sie prawie pionowo
                cz = -6.0 * tau * tau
                cx_, cy_ = pc['x'] + pc['vx'] * tau * 0.15, pc['y'] + pc['vy'] * tau * 0.15 + tau * 0.6
                ax, ay = pc['wx'] * tau * 0.25, pc['wy'] * tau * 0.25
            else:
                cz = pc['vz'] * tau - 9.0 * tau * tau
                cx_, cy_ = pc['x'] + pc['vx'] * tau, pc['y'] + pc['vy'] * tau
                ax, ay = pc['wx'] * tau, pc['wy'] * tau
                if style == 'freeze':                    # zamarza: bieleje i blekitnieje
                    tint = (190, 230, 255)
            if cz < -40:
                continue
            th = pc['th'] * sc
            loc = [(lx * sc, ly * sc) for lx, ly in pc['loc']]
            top3 = [self.ruin_rot((lx, ly, 0.0), ax, ay) for lx, ly in loc]
            nz = self.ruin_rot((0.0, 0.0, 1.0), ax, ay)
            top = [cam.project(cx_ + x, cy_ + y, cz + z) for x, y, z in top3]
            bot = [cam.project(cx_ + x - nz[0] * th, cy_ + y - nz[1] * th, cz + z - nz[2] * th) for x, y, z in top3]
            if None in top or None in bot:
                continue
            fade = max(0.35, 1 - tau * 0.3)
            if tint:
                mixc = lambda c3: tuple(c3[i] * 0.45 + tint[i] * 0.55 for i in range(3))
            else:
                mixc = lambda c3: c3
            dk = lambda c3, a=255: (min(255, int(mixc(c3)[0] * fade)), min(255, int(mixc(c3)[1] * fade)),
                                    min(255, int(mixc(c3)[2] * fade)), a)       # kolor nie moze przekroczyc 255
            m = len(loc)
            for i in range(m):                           # boki odlamka (przelom)
                j = (i + 1) % m
                tw.draw_quad(top[i][:2], top[j][:2], bot[j][:2], bot[i][:2], (0, 0), (1, 0), (1, 1), (0, 1),
                             dk(slab_hi), dk(slab_hi), dk(slab_lo), dk(slab_lo))
            facing = nz[0] * (ex - cx_) + nz[1] * (ey - cy_) + nz[2] * (ez - cz) > 0
            if not facing:
                self.ruin_fan(tw, [q[:2] for q in bot], dk(slab_lo))
                continue
            if pc['kind'] == 'frame':
                self.ruin_fan(tw, [q[:2] for q in top], dk(tuple(v * pc['shade'] for v in frame_top)))
            else:
                self.ruin_fan(tw, [q[:2] for q in top], dk((8, 6, 20)))
                if len(pc['inner']) >= 3:
                    base = self.tile_color(self.theme, (pc['r'] + pc['c']) % 2 == 0)
                    inn3 = [self.ruin_rot((lx * sc, ly * sc, 0.01), ax, ay) for lx, ly in pc['inner']]
                    inn = [cam.project(cx_ + x, cy_ + y, cz + z) for x, y, z in inn3]
                    if None not in inn:
                        self.ruin_fan(tt, [q[:2] for q in inn], dk(base, 215))
        if style == 'vortex' and t > RUIN_CRACK * 0.5:    # czarna dziura w srodku
            k = min(1.0, (t - RUIN_CRACK * 0.5) / 0.6)
            for i in range(3):
                self.flat(self.t_ring, ox, oy, 0.05 + i * 0.02, (2.5 + i * 1.6) * k, (170, 90, 255), 200 - i * 50,
                          -t * (200 + i * 90))
            self.flat(self.t_glow, ox, oy, 0.08, 3.5 * k, (120, 60, 255), 180)
            self.t_shadow.color, self.t_shadow.alpha = (0, 0, 0), 255
            self.flat(self.t_shadow, ox, oy, 0.1, 1.6 * k, (0, 0, 0), 255)
        elif style == 'freeze' and t < RUIN_CRACK + 0.6:
            k = min(1.0, t / RUIN_CRACK)
            self.flat(self.t_glow, 0, 0, 0.1, 9 * k, (150, 220, 255), 110 * (1 - max(0.0, t - RUIN_CRACK) * 1.6))
        if t < RUIN_CRACK + 0.4 and style in ('shatter', 'freeze', 'blast'):   # zar w punkcie uderzenia
            k = min(1.0, t / RUIN_CRACK)
            self.flat(self.t_glow, ox, oy, 0.1, 1.5 + 3.5 * k, ccol, 220 * (1 - k * 0.5))
            self.flat(self.t_glow, ox, oy, 0.12, 0.8, (255, 240, 200), 255 * (1 - k * 0.7))

    def draw_gem_px(self, kind, cx, cy, S, rot, alpha=255, sx=1.0, sy=1.0):
        f = int(round(rot * FRAMES)) % FRAMES
        r, c = divmod(f, SHEET_COLS)
        tex = self.gem_tex[kind]
        tex.alpha = max(0, min(255, int(alpha)))
        w, h = S * sx, S * sy
        tex.draw(srcrect=(c * RES, r * RES, RES, RES), dstrect=(int(cx - w / 2), int(cy - h / 2), int(w), int(h)))

    def draw_game(self, board_only=False):
        cam = self.cam
        rx = (self.region[0] + self.region[2]) / 2
        self.add(self.t_glow, rx, self.oh * 0.5, self.oh * 1.3, THEMES[self.theme][2], 60 + 40 * self.pulse)
        if self.boss or self.boss_k > 0.02:
            self.draw_boss()
        self.draw_board()
        self.draw_rocks()
        # podswietlenia na planszy
        if self.phase in LIVE and not self.paused:
            if self.hover and self.hover != self.sel:
                self.flat(self.t_select, self.wx(self.hover[1]), self.wx(self.hover[0]), 0.03, 1.05,
                          (180, 180, 255), 80)
            if self.sel:
                p = 0.75 + 0.25 * math.sin(self.t * 6)
                self.flat(self.t_select, self.wx(self.sel[1]), self.wx(self.sel[0]), 0.03, 1.12, (255, 255, 255),
                          255 * p)
            if self.hint:
                p = 0.5 + 0.5 * math.sin(self.t * 5)
                for (r, c) in self.hint:
                    self.flat(self.t_select, self.wx(c), self.wx(r), 0.03, 1.12, (255, 220, 100), 140 + 115 * p)
        # efekty lezace na planszy
        for f in self.flats:
            k = f['t'] / f['dur']
            if k < 0:
                continue
            if f.get('kind') == 'beam':
                self.draw_beam(f, k)
            else:
                size = f['s0'] + (f['s1'] - f['s0']) * ease(k)
                self.flat(f['tex'], f['x'], f['y'], 0.05, size, f['col'], f.get('a', 255) * (1 - k), f.get('ang', 0.0))
        # cienie kamieni (odsuwaja sie od blyskow wybuchow) i kolorowe kaustyki - swiatlo przez szklo
        caus = self.fxm >= 1
        for r in range(N):
            for c in range(N):
                gem = self.grid[r][c]
                if gem is None:
                    continue
                h = gem.z + gem.lift
                gx, gy = self.wx(gem.x), self.wx(gem.y) + self.scroll_y()
                if h < 6:
                    ox = oy = 0.06
                    if self.lights:
                        _, ldx, ldy, li = self.light_at(gx, gy)
                        k = min(0.45, li * 0.35)
                        ox, oy = ox - ldx * k, oy - ldy * k
                    self.flat(self.t_shadow, gx + ox, gy + oy, 0.02, 0.95 / (1 + h * 0.25), (0, 0, 0),
                              200 / (1 + h * 0.5))
                if caus and h < 2 and gem.kind < KINDS:
                    w_ = 0.5 + 0.5 * math.sin(self.t * 1.7 + r * 0.9 + c * 1.3)
                    self.flat(self.t_caustic, gx + 0.26, gy + 0.3, 0.025, 1.05, GEM_UI[gem.kind],
                              (55 + 55 * w_) / (1 + h), self.t * 12 + r * 40 + c * 25)
        # kamienie i odlamki - od najdalszego
        drawn = []
        moving = []
        if self.phase in ('swap', 'back'):
            moving = [self.swap[0], self.swap[1]]
        for r in range(N):
            for c in range(N):
                gem = self.grid[r][c]
                if gem is None or (self.chain and (r, c) in self.chain['dead']):
                    continue
                ez = 0.0
                if (r, c) in moving:
                    ez = math.sin(math.pi * self.swap[2]) * (0.7 if (r, c) == moving[0] else 0.2)
                if self.hint and (r, c) in self.hint and self.phase == 'input':
                    ez += 0.08 * (0.5 + 0.5 * math.sin(self.t * 5))
                for q in self.qswaps:                    # szybka zamiana - kamienie przeskakuja lukiem
                    if (r, c) == q['a']:
                        ez += math.sin(math.pi * q['t']) * 0.6
                    elif (r, c) == q['b']:
                        ez += math.sin(math.pi * q['t']) * 0.2
                if self.ripples:                         # kamienie podskakuja na fali
                    ez += self.wave_at(self.wx(gem.x), self.wx(gem.y)) * 1.3
                p = cam.project(self.wx(gem.x), self.wx(gem.y) + self.scroll_y(), GEM_Z + gem.z + gem.lift + ez)
                if p:
                    drawn.append((p[3], p, gem))
        for item in self.particles:
            if item.mode == 'gem' and item.wait <= 0:
                p = cam.project(item.x, item.y, item.z)
                if p:
                    drawn.append((p[3], p, item))
        drawn.sort(key=lambda d: -d[0])
        self.draw_trails(drawn)
        pk = self.pulse
        if pk > 0.25 and self.fxm >= 1:                  # kamienie blyskaja w rytm stopy
            for _, p, obj in drawn:
                if isinstance(obj, Gem):
                    self.add(self.t_glow, p[0], p[1], p[2] * 1.5, GEM_UI[obj.kind], 70 * pk * (1 + self.hyper_k))
        for _, p, obj in drawn:
            if isinstance(obj, Gem):
                self.draw_board_gem(obj, p)
            else:
                k = obj.life / obj.max
                self.draw_gem_px(obj.kind, p[0], p[1], obj.size * GEM_SIZE * p[2], obj.rot, 255 * min(1, k * 3))
        if self.mode == 'ice':
            self.draw_ice()
        self.draw_particles()
        self.draw_bolts()
        self.draw_chain()
        self.draw_boss_fx()
        for txt, x, y, t, col in self.popups:
            p = cam.project(x, y, GEM_Z + 0.4 + t * 1.4)
            if p:
                sc = 1 + max(0, 0.15 - t) * 4 + 0.08 * math.sin(t * 25) * (1 - t)
                cc = tuple(int(a + (b - a) * 0.5 * (0.5 + 0.5 * math.sin(t * 12))) for a, b in zip(col, (255, 255, 255)))
                self.text(txt, p[0], p[1], 0.32 * p[2], cc, alpha=255 * min(1, (1 - t) * 3), scale=sc, depth=3)
        if self.target_power and self.hover and self.phase == 'input':
            pz = 0.5 + 0.5 * math.sin(self.t * 8)
            col = POWER_COL.get(self.target_power, (255, 255, 255))
            if self.target_power == 'lightning':         # podglad: caly wiersz i kolumna
                for i in range(N):
                    for q in ((self.hover[0], i), (i, self.hover[1])):
                        self.flat(self.t_select, self.wx(q[1]), self.wx(q[0]), 0.04, 1.1, col, 90 + 60 * pz)
            elif self.target_power == 'color':
                g_ = self.grid[self.hover[0]][self.hover[1]]
                if g_:
                    for rr in range(N):
                        for cc in range(N):
                            if self.grid[rr][cc] and self.grid[rr][cc].kind == g_.kind:
                                self.flat(self.t_select, self.wx(cc), self.wx(rr), 0.04, 1.1, GEM_UI[g_.kind],
                                          90 + 60 * pz)
            self.flat(self.t_select, self.wx(self.hover[1]), self.wx(self.hover[0]), 0.04, 1.25, col, 180 + 75 * pz)
            self.bill(self.t_glow, self.wx(self.hover[1]), self.wx(self.hover[0]), 1.2, 1.6, col, 120)
        self.draw_cpu_cursor()
        self.draw_mode_board()
        self.draw_fuse()
        if board_only:
            return
        self.draw_hud()
        self.draw_powers()
        self.draw_streams()
        self.draw_coins_fly()
        self.draw_tutorial()
        self.draw_banners()
        self.draw_screen_fx()
        if self.phase == 'over':
            self.draw_over()
        elif self.paused:
            self.draw_pause()



    # --- przeszkody --------------------------------------------------------------
    def place_obstacles(self, spec):
        """Przygoda: lancuchy, podwojne lancuchy, bomby z licznikiem i zatrute pola."""
        cells = [(r, c) for r in range(N) for c in range(N)]
        self.rng.shuffle(cells)
        i = 0
        for _ in range(spec['chains']):
            r, c = cells[i]
            self.grid[r][c].lock = 1
            i += 1
        for _ in range(spec['chains2']):
            r, c = cells[i]
            self.grid[r][c].lock = 2
            i += 1
        for _ in range(spec['bombs']):
            r, c = cells[i]
            self.grid[r][c].timer = spec['timer'] + self.rng.randrange(4)
            i += 1
        rows = [(r, c) for r, c in cells if r >= 4]
        for r, c in rows[:spec['poison']]:
            self.poison.add((r, c))
        self.adv_chains = spec['chains'] + spec['chains2']
        self.adv_bombs = spec['bombs']

    # --- lancuchy owiniete wokol kamienia ---------------------------------------------------
    CHAIN_STEEL, CHAIN_GOLD = (235, 240, 255), (255, 200, 70)

    def chain_links(self, gem, x, y, cell):
        """Ogniwa wszystkich petli lancucha: (glebia, x, y, kat, dlugosc, grubosc, jasnosc, kolor)."""
        t = self.t
        h = (id(gem) >> 4) % 997
        R = cell * 0.46 * (1 + 0.025 * math.sin(t * 3 + h))           # lancuch lekko sie zaciska i luzuje
        col = self.CHAIN_STEEL if gem.lock == 1 else self.CHAIN_GOLD
        loops = [(0.62, 1.12)] if gem.lock == 1 else [(0.72, 1.12), (-0.72, 1.12)]
        out = []
        n = 12
        L = 2 * math.pi * R / n * 1.38
        for li, (beta, alpha) in enumerate(loops):
            beta += 0.06 * math.sin(t * 1.3 + h + li)                 # kolysanie calej petli
            ca, sa = math.cos(alpha), math.sin(alpha)
            cb, sb = math.cos(beta), math.sin(beta)
            spin = t * (0.45 if li == 0 else -0.45) + h
            for i in range(n):
                th = i * 2 * math.pi / n + spin
                px, py = R * math.cos(th), R * math.sin(th) * ca
                tx, ty = -math.sin(th), math.cos(th) * ca
                X, Y = px * cb - py * sb, px * sb + py * cb
                TX, TY = tx * cb - ty * sb, tx * sb + ty * cb
                depth = math.sin(th) * sa                                # >0 - przed kamieniem
                ang = math.degrees(math.atan2(TY, TX))                    # SDL obraca zgodnie z zegarem
                face = i % 2 == 0
                thick = L * (0.62 if face else 0.3)
                glint = max(0.0, math.cos(th - t * 2.4 - li)) ** 10      # odblask biegnacy po ogniwach
                k = 1 + 0.1 * depth
                out.append((depth, x + X, y + Y, ang, L * k, thick * k, glint, col))
        return out

    def chain_fx(self, gem, x, y, cell, front):
        links = [l for l in self.chain_links(gem, x, y, cell) if (l[0] > 0) == front]
        links.sort(key=lambda l: l[0])
        tex = self.t_link
        for depth, lx, ly, ang, L, th, glint, col in links:
            shade = 0.85 + 0.25 * depth if front else 0.45 + 0.25 * (1 + depth)
            c = tuple(min(255, int(v * shade + 120 * glint)) for v in col)
            tex.color, tex.alpha = c, 255
            tex.draw(dstrect=(int(lx - L / 2), int(ly - th / 2), max(1, int(L)), max(1, int(th))), angle=ang)
            if front and glint > 0.3:
                self.add(self.t_star, lx, ly, cell * 0.22 * glint, (255, 255, 255), 230 * glint, self.t * 300)
        if front:                                        # klodka wisi z przodu i sie kolysze
            h = (id(gem) >> 4) % 997
            sw = math.sin(self.t * 2.2 + h) * 14
            sz = cell * (0.34 if gem.lock == 1 else 0.4)
            col = self.CHAIN_STEEL if gem.lock == 1 else self.CHAIN_GOLD
            px_, py_ = x + cell * 0.02, y + cell * 0.3
            a = math.radians(sw)
            cx_, cy_ = px_ - math.sin(a) * sz * 0.35, py_ + math.cos(a) * sz * 0.35
            self.t_padlock.color, self.t_padlock.alpha = col, 255
            self.t_padlock.draw(dstrect=(int(cx_ - sz / 2), int(cy_ - sz / 2), int(sz), int(sz)), angle=-sw)


    def chain_burst(self, r, c):
        x, y = self.wx(c), self.wx(r)
        self.sfx.play('crack', 0.7)
        self.sfx.play('impact', 0.35)
        self.ring(x, y, 0.3, 1.4, (200, 210, 230), 0.35)
        gem = self.grid[r][c]
        col = self.CHAIN_GOLD if gem and gem.lock >= 1 else self.CHAIN_STEEL     # lock juz zmniejszony
        for i in range(int(12 * self.fxm)):                           # ogniwa peknietej petli
            a, sp = i * 2 * math.pi / 12 + random.uniform(-0.2, 0.2), random.uniform(2.5, 5.5)
            q = Particle(x + math.cos(a) * 0.45, y + math.sin(a) * 0.45, GEM_Z + 0.3, math.cos(a) * sp,
                         math.sin(a) * sp, random.uniform(3, 7), random.uniform(1.0, 1.5), random.uniform(0.2, 0.28),
                         col, 'link', grav=15, bounce=True)
            q.va = random.uniform(-700, 700)
            self.particles.append(q)
        q = Particle(x, y + 0.3, GEM_Z + 0.4, random.uniform(-1.5, 1.5), random.uniform(1, 2.5), 5.5, 1.6, 0.42,
                     col, 'padlock', grav=15, bounce=True)              # klodka odskakuje i spada
        q.va = random.uniform(-400, 400)
        self.particles.append(q)
        self.light(x, y, 1.0, 1.0, (0.9, 0.9, 1.0), 4)
        for _ in range(int(10 * self.fxm)):
            a, sp = random.uniform(0, 6.28), random.uniform(1.5, 4)
            q = Particle(x, y, GEM_Z + 0.3, math.cos(a) * sp, math.sin(a) * sp, random.uniform(2, 6),
                         random.uniform(0.8, 1.3), random.uniform(0.06, 0.1), (190, 200, 220), 'shard', grav=14,
                         bounce=True)
            q.vr, q.va = random.uniform(-5, 5), random.uniform(-600, 600)
            self.particles.append(q)

    def bomb_explode(self, r, c):
        x, y = self.wx(c), self.wx(r)
        self.mega_fx(x, y)
        self.do_flash(0.8, (255, 120, 60))
        self.shake = max(self.shake, 1.5)
        self.end_game('bomb')

    def fire_out(self, cells):
        """Wypalony kamien (ogien rubinowego bossa): kara, boss sie leczy, ogien przeskakuje dalej."""
        u = self.u
        n = len(cells)
        if self.mode in TIME_MODES:
            self.time_left = max(1.0, self.time_left - 2 * n)
            txt = f"-{2 * n} s"
        elif self.mode in MOVE_MODES:
            self.moves_left = max(1, self.moves_left - n)
            txt = tr("-{} ruch", n) if n == 1 else f"-{n}"
        else:
            txt = ""
        if self.boss:
            span = max(1, self.lvl_goal - self.lvl_start)
            self.lvl_goal += int(span * 0.04 * n)
            bx, by, bs = self.boss_pos()
            self.boss_txt.append([f"+{4 * n}%", bx, by - 60 * u, 0.0])
        self.sfx.play('bad', 0.7)
        self.shake = max(self.shake, 0.5)
        for r, c in cells:
            x, y = self.wx(c), self.wx(r)
            self.ring(x, y, 0.2, 2.2, (255, 110, 40), 0.6)
            for _ in range(int(10 * self.fxm)):
                a = random.uniform(0, 6.283)
                self.particles.append(Particle(x, y, GEM_Z, math.cos(a) * 1.5, math.sin(a) * 1.5, random.uniform(2, 4),
                                           random.uniform(0.5, 0.9), random.uniform(0.3, 0.6), (255, 140, 50),
                                           'fire', self.t_fire, grav=-1.5, drag=2.2))
            if txt:
                self.popups.append([txt, x, y - 0.3, 0.0, (255, 120, 80)])
            opts = [(r + dr, c + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if 0 <= r + dr < N and 0 <= c + dc < N and self.grid[r + dr][c + dc]
                    and not self.grid[r + dr][c + dc].fire and not self.grid[r + dr][c + dc].special]
            if opts:                                     # ogien przeskakuje na sasiada
                q = random.choice(opts)
                self.grid[q[0]][q[1]].fire = FIRE_MOVES
            g = self.grid[r][c]
            if g:
                g.flash = 1.0

    def spread_poison(self):
        """Trucizna rozlewa sie na sasiednie pole, jesli w tej turze zadnego nie oczyszczono."""
        opts = []
        for r, c in self.poison:
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (r + dr, c + dc)
                if 0 <= q[0] < N and 0 <= q[1] < N and q not in self.poison:
                    opts.append(q)
        if opts:
            r, c = self.rng.choice(opts)
            self.poison.add((r, c))
            self.ring(self.wx(c), self.wx(r), 0.2, 1.4, (90, 255, 90), 0.6)
            self.sfx.play('bad', 0.4)

    # --- przygoda -------------------------------------------------------------------
    def goal_items(self):
        """Cele etapu przygody: lista (rodzaj, zrobione, wymagane, dane)."""
        spec = ADVENTURE[self.adv_idx]
        out = []
        g = spec['goal']
        if 'score' in g:
            out.append(('score', self.score, g['score'], None))
        for k, n in g.get('collect', {}).items():
            out.append(('collect', min(n, self.collected[k]), n, k))
        if g.get('chains'):
            if all(gg for row in self.grid for gg in row):
                self.chains_left = sum(1 for row in self.grid for gg in row if gg.lock)
            left = getattr(self, 'chains_left', self.adv_chains)
            out.append(('chains', self.adv_chains - left, self.adv_chains, None))
        if g.get('bombs'):
            out.append(('bombs', min(self.adv_bombs, self.defused), self.adv_bombs, None))
        if g.get('poison'):
            out.append(('poison', 0 if self.poison else 1, 1, len(self.poison)))
        return out

    def adv_done(self):
        return all(d >= n for _, d, n, _ in self.goal_items())

    def goal_text(self):
        parts = []
        for kind, d, n, data in self.goal_items():
            if kind == 'score':
                parts.append(tr("{} pkt", self.fmt(n)))
            elif kind == 'collect':
                parts.append(f"{n}x {tr(GEM_NAMES[data])}")
            elif kind == 'chains':
                parts.append(tr("rozbij łańcuchy"))
            elif kind == 'bombs':
                parts.append(tr("rozbrój bomby"))
            elif kind == 'poison':
                parts.append(tr("oczyść truciznę"))
        return "  ·  ".join(parts)

    def adv_stars(self):
        k = self.moves_left / max(1, self.moves_max)
        return 3 if k >= 0.35 else 2 if k >= 0.15 else 1

    def reward_game(self):
        """Koniec gry: krysztaly, statystyki, osiagniecia, gwiazdki przygody."""
        pr = self.progress
        self.over_stars = 0
        gain = 0
        if self.mode == 'adventure':
            if self.over_reason == 'adv_win':
                self.over_stars = self.adv_stars()
                key = str(self.adv_idx)
                prev = pr['adv'].get(key, 0)
                pr['adv'][key] = max(prev, self.over_stars)
                gain = 5 * max(0, self.over_stars - prev) + 3
                done = sum(1 for v in pr['adv'].values() if v > 0)
                if done >= 10:
                    self.achieve('adv10')
                if done >= len(ADVENTURE):
                    self.achieve('adv30')
                if sum(pr['adv'].values()) >= 60:
                    self.achieve('stars60')
                if sum(pr['adv'].values()) >= 3 * len(ADVENTURE):
                    self.achieve('stars90')
        elif self.mode == 'puzzle':
            done = pr.setdefault('puzzle', [])
            if self.over_reason == 'puzzle_win' and self.puz_idx not in done:
                done.append(self.puz_idx)
                gain = 5
        elif self.mode == 'versus':
            self.achieve('versus')
            a, b = self.vs['scores']
            st_ = pr['stats']
            if a > b:
                st_['vs_w'] = st_.get('vs_w', 0) + 1
                gain = 10
            else:
                if a < b:
                    st_['vs_l'] = st_.get('vs_l', 0) + 1
                gain = 3
        else:
            gain = 0                                     # monety zbiera sie w trakcie gry
        if self.mode not in ('versus', 'puzzle') and self.over_reason != 'quit':
            gain += self.score // COIN_SCORE             # premia za wynik
        self.achieve('first_game')
        if self.score >= 10000 and self.mode != 'versus':
            self.achieve('score10k')
        if self.score >= 50000 and self.mode != 'versus':
            self.achieve('score50k')
        if self.score >= 100000 and self.mode != 'versus':
            self.achieve('score100k')
        pr['crystals'] += gain
        self.check_crystals()
        if self.mode not in ('adventure', 'versus', 'puzzle') and self.over_reason != 'quit':
            hist = pr.setdefault('history', {}).setdefault(self.hist_key(), [])
            hist.append({'s': self.score, 'n': self.player_name(), 'd': today()})
            del hist[:-HISTORY * 4]
        self.over_gain = gain + self.coins_game
        self.save_progress()

    def save_progress(self):
        if self.in_demo:
            return
        self.store_wallet()
        save_json(PROGRESS_FILE, self.progress)

    # --- gracze: wybor przed gra, kazdy ma wlasne krysztaly i moce ---
    def pkey(self):
        n = (self.settings.get('name') or "").strip()
        return "Gracz" if not n or n in ("Gracz",) + lg.TEXTS["Gracz"] else n

    def store_wallet(self):
        pr = self.progress
        pr.setdefault('wallets', {})[self.pkey()] = {'crystals': int(pr['crystals']), 'powers': dict(pr['powers'])}

    def player_list(self):
        pl = [n for n in self.settings.get('players', []) if isinstance(n, str) and n.strip()]
        for n in list(self.progress.get('wallets', {})) + [self.pkey()] + self.record_names():
            if n not in pl:
                pl.append(n)
        return pl

    def player_best(self, name):
        """Najlepszy wynik gracza na wszystkich listach rekordow."""
        best = 0
        alias = (name,) + (lg.TEXTS["Gracz"] if name == "Gracz" else ())
        for m, tabs in self.scores.items():
            for lst in (tabs.values() if isinstance(tabs, dict) else ()):
                for e in (lst if isinstance(lst, list) else ()):
                    if isinstance(e, dict) and e.get('name') in alias:
                        best = max(best, int(e.get('score', 0)))
        return best

    def record_names(self):
        """Imiona z listy rekordow (czesciej grajacy pierwsi) - gracze sprzed wyboru gracza."""
        cnt = {}

        def walk(x):
            if isinstance(x, dict):
                if 'name' in x and 'score' in x:
                    n = str(x['name']).strip()
                    if n and n != "—":
                        n = "Gracz" if n in lg.TEXTS["Gracz"] else n
                        cnt[n] = cnt.get(n, 0) + 1
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(self.scores)
        gone = set(self.settings.get('removed', []))
        return sorted((n for n in cnt if n not in gone), key=lambda n: -cnt[n])

    def set_player(self, name):
        name = name.strip()[:14] or "Gracz"
        if name in lg.TEXTS["Gracz"]:
            name = "Gracz"
        if name in self.settings.get('removed', []):        # ponownie dodany - znow na liscie
            self.settings['removed'].remove(name)
        self.store_wallet()
        self.settings['name'] = name
        pl = [n for n in self.player_list() if n != name]
        self.settings['players'] = ([name] + pl)[:12]
        w = self.progress['wallets'].get(name)
        if isinstance(w, dict):
            pw = w.get('powers') if isinstance(w.get('powers'), dict) else {}
            self.progress['crystals'] = int(w.get('crystals', 30))
        else:                                            # nowy gracz - monety na start
            self.progress['crystals'] = 100
        self.pw_prev = dict(self.progress['powers'])
        self.save_settings()
        self.save_progress()

    def need_player(self, action):
        """Przed pierwsza gra (i sklepem) w tej sesji - wybor gracza."""
        if getattr(self, 'player_ok', False):
            action()
            return
        self.after_pick = action
        self.new_name = None
        self.go('players')

    def pick_player(self, name):
        self.set_player(name)
        self.player_ok = True
        self.sfx.play('powerup')
        act, self.after_pick = getattr(self, 'after_pick', None), None
        (act or (lambda: self.go('title')))()

    def draw_players(self):
        """Ekran wyboru gracza: karty graczy z krysztalami i karta nowego gracza (wpisywanie imienia)."""
        u, st = self.u, self.screen_t
        e = ease(st / 0.7)
        rows = (min(8, len(self.player_list())) + 2) // 2
        p = self.panel('players', 1000 * u, (40 + rows * 120 + 110) * u)
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.x, p.y, p.z = self.ow / 2, max(200 * u + p.h / 2 * p.scale, self.oh / 2 + 50 * u), (1 - e) * 1500
        self.text3d(tr("KTO GRA?"), self.ow / 2, p.y - p.h * p.scale / 2 - 90 * u, 0, 100 * u, [GOLD],
                    yaw=math.sin(self.t * 0.8) * 0.25,
                    depth=12, letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.06) / 0.6)) * 2000))
        p.yaw, p.pitch = (1 - e) * -1.5 + math.sin(self.t * 0.6) * 0.025, -0.05
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        cur = self.pkey()
        names = self.player_list()[:8]
        cw, ch, gap = 440 * u, 104 * u, 16 * u
        x0 = (p.w - 2 * cw - gap) / 2
        cards = names + [None]
        for i, n in enumerate(cards[:9]):
            k = self.stag(i, 0.3, 0.05)
            col, row = i % 2, i // 2
            x = x0 + col * (cw + gap) + (1 - k) * p.w
            y = 40 * u + row * (ch + gap)
            if n is None and len(cards) > 8 and i == 8:
                break
            if n is None:                                # nowy gracz
                typing = self.new_name is not None
                hov = self.hot(x, y, cw, ch, self.start_new_player, ('pl', '+'))
                self.rounded(cw, ch, (120, 90, 255, 90 if hov or typing else 45),
                             (255, 220, 140, 230) if typing else (180, 170, 255, 160), radius=24 * u).draw(
                    dstrect=(int(x), int(y), int(cw), int(ch)))
                if typing:
                    caret = "|" if int(self.t * 2) % 2 == 0 else " "
                    self.text(self.new_name + caret, x + cw / 2, y + 40 * u, 36 * u, (255, 255, 255), maxw=cw - 40 * u)
                    self.text(tr("Wpisz imię i naciśnij Enter"), x + cw / 2, y + 80 * u, 18 * u, (200, 200, 240))
                else:
                    self.text("+  " + tr("Nowy gracz"), x + cw / 2, y + ch / 2, 32 * u, (220, 210, 255), depth=2)
                continue
            me = n == cur
            ask = getattr(self, 'del_confirm', None)
            hov = not ask and self.hot(x, y, cw, ch, lambda n=n: self.pick_player(n), ('pl', n))
            xr = 19 * u                                  # przycisk usuniecia w prawym gornym rogu karty
            xx, xy = x + cw - 30 * u, y + 30 * u
            xh = False
            if not ask:
                xh = self.hot(xx - xr, xy - xr, xr * 2, xr * 2, lambda n=n: self.ask_delete(n), ('pldel', n))
                p.buttons.insert(0, p.buttons.pop())     # X ma pierwszenstwo przed klikiem w karte
            self.rounded(cw, ch, (255, 210, 120, 60) if me else (255, 255, 255, 30 if hov else 16),
                         (255, 220, 140, 255) if me or hov else (255, 255, 255, 60), radius=24 * u).draw(
                dstrect=(int(x), int(y - (4 * u if hov else 0)), int(cw), int(ch)))
            if hov:
                self.add(self.t_glow, x + cw / 2, y + ch / 2, cw * 0.9, GOLD, 70)
            disp = tr("Gracz") if n == "Gracz" else n
            self.text(disp, x + 30 * u, y + 38 * u, 34 * u, GOLD if me else (235, 235, 255), anchor='left',
                      depth=2, maxw=cw - 60 * u)
            w_ = self.progress['wallets'].get(n) or {}
            cr = int(self.progress['crystals'] if me else w_.get('crystals', 30))
            self.draw_coin(x + 44 * u, y + 76 * u, 32 * u, self.t * 0.5 + len(n))
            self.text(str(cr), x + 66 * u, y + 76 * u, 22 * u, (190, 220, 255), anchor='left')
            best = self.player_best(n)
            if best:
                self.text(tr("Rekord: {}", self.fmt(best)), x + cw - 30 * u, y + 76 * u, 20 * u, (180, 180, 225),
                          anchor='right')
            if xh:
                self.add(self.t_glow, xx, xy, 70 * u, (255, 80, 80), 160)
            self.rounded(xr * 2, xr * 2, (200, 50, 70, 255) if xh else (60, 30, 60, 230),
                         (255, 150, 150, 230) if xh else (200, 150, 190, 150), radius=xr).draw(
                dstrect=(int(xx - xr), int(xy - xr), int(xr * 2), int(xr * 2)))
            self.text("×", xx, xy - 2 * u, 30 * u, (255, 255, 255) if xh else (230, 190, 220), shadow=False)
        if not getattr(self, 'del_confirm', None):
            self.button(tr("Wróć"), (p.w - 300 * u) / 2, p.h - 84 * u, 300 * u, 66 * u, self.go_back)
        p.end()
        p.show()
        if getattr(self, 'del_confirm', None):
            self.draw_del_confirm()

    def ask_delete(self, name):
        self.del_confirm = name
        self.del_at = self.t
        self.sfx.play('whoosh', 0.4)

    def delete_player(self):
        """Usuwa krysztaly, moce i historie gier gracza; wyniki zostaja na liscie rekordow."""
        name, self.del_confirm = self.del_confirm, None
        if not name:
            return
        pr = self.progress
        was_me = name == self.pkey()
        pr.get('wallets', {}).pop(name, None)
        disp = tr("Gracz") if name == "Gracz" else name
        for k, v in pr.get('history', {}).items():
            pr['history'][k] = [h for h in v if not (isinstance(h, dict) and h.get('n') in (name, disp))]
        self.settings['players'] = [n for n in self.settings.get('players', []) if n != name]
        rm = self.settings.setdefault('removed', [])
        if name not in rm:
            rm.append(name)
        if was_me:                                       # usuniety biezacy gracz - przelacz na innego
            rest = [n for n in self.player_list() if n != name]
            nxt = rest[0] if rest else "Gracz"
            self.settings['name'] = nxt
            w = pr['wallets'].get(nxt)
            if isinstance(w, dict):
                pw = w.get('powers') if isinstance(w.get('powers'), dict) else {}
                pr['crystals'] = int(w.get('crystals', 30))
            else:
                pr['crystals'] = 100
            self.pw_prev = dict(pr['powers'])
            self.player_ok = False
        self.save_settings()
        self.save_progress()
        self.sfx.play('bad', 0.7)

    def draw_del_confirm(self):
        """Okno potwierdzenia usuniecia gracza."""
        u = self.u
        name = self.del_confirm
        e = ease((self.t - self.del_at) / 0.35)
        r = self.r
        r.draw_blend_mode = pygame.BLENDMODE_BLEND
        r.draw_color = (4, 2, 16, int(170 * e))
        r.fill_rect((0, 0, self.ow, self.oh))
        r.draw_blend_mode = pygame.BLENDMODE_NONE
        p = self.panel('pldel', 760 * u, 380 * u)
        p.x, p.y, p.z = self.ow / 2, self.oh / 2, (1 - e) * 900
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.yaw, p.pitch = (1 - e) * 1.2, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        disp = tr("Gracz") if name == "Gracz" else name
        self.text(tr("Usunąć gracza {}?", disp), p.w / 2, 70 * u, 40 * u, (255, 130, 130), depth=4, maxw=p.w - 60 * u)
        self.text(tr("Monety i historia gier zostaną usunięte."), p.w / 2, 140 * u, 24 * u,
                  (225, 225, 250), maxw=p.w - 60 * u)
        self.text(tr("Wyniki zostaną na liście rekordów."), p.w / 2, 180 * u, 24 * u, (180, 220, 180),
                  maxw=p.w - 60 * u)
        bw, bh = 300 * u, 76 * u
        self.button(tr("Anuluj"), p.w / 2 - bw - 15 * u, p.h - 120 * u, bw, bh, self.cancel_delete, primary=True)
        self.button(tr("Usuń"), p.w / 2 + 15 * u, p.h - 120 * u, bw, bh, self.delete_player)
        p.end()
        p.show()

    def cancel_delete(self):
        self.del_confirm = None

    def start_new_player(self):
        self.new_name = ""

    def new_player_key(self, k):
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            n = self.new_name.strip()
            if n:
                self.new_name = None
                self.pick_player(n)
            else:
                self.sfx.play('bad', 0.5)
        elif k == pygame.K_BACKSPACE:
            self.new_name = self.new_name[:-1]
        elif k == pygame.K_ESCAPE:
            self.new_name = None

    # --- pojedynek ---------------------------------------------------------------------
    def vs_next(self):
        """Pojedynek: po turze ruch przechodzi na drugiego gracza; True - gra skonczona."""
        vs = self.vs
        cur = vs['cur']
        vs['scores'][cur], vs['moves'][cur] = self.score, self.moves_left
        if vs['moves'][0] <= 0 and vs['moves'][1] <= 0:
            self.end_game('versus')
            return True
        nxt = 1 - cur if vs['moves'][1 - cur] > 0 else cur
        if nxt != cur:
            vs['cur'] = nxt
            self.score = vs['scores'][nxt]
            self.disp_score = float(self.score)
            self.moves_left = vs['moves'][nxt]
            self.banners = [b for b in self.banners if b['combo']]
            if nxt == 0:
                self.banner(tr("TWÓJ RUCH!"), tr("ruchy: {}", self.moves_left))
            else:
                self.banner(tr("RUCH KOMPUTERA"), tr("ruchy: {}", self.moves_left))
            self.voice.say('your_turn' if nxt == 0 else 'cpu_turn', important=False)
            vs['think'], vs['pick'] = 0.0, None
            self.sfx.play('whoosh', 0.6)
        return False

    def vs_attack(self):
        """Kaskada x3 w pojedynku: przeciwnik traci jeden ruch."""
        vs = self.vs
        opp = 1 - vs['cur']
        if vs['moves'][opp] <= 1:
            return
        vs['moves'][opp] -= 1
        self.sfx.play('thunder', 0.6)
        self.shake = max(self.shake, 0.6)
        u = self.u
        self.boss_txt.append([(tr("Ty") if opp == 0 else tr("Komputer")) + ": " + tr("-1 ruch"), self.hud_x, 560 * u,
                              0.0])
        self.boss_fx.append([self.hud_x, 560 * u, 0.0, (255, 120, 120), 'attack',
                             (self.region[0] + self.region[2]) / 2, self.oh * 0.3])

    # --- moce ---------------------------------------------------------------------------
    def powers_allowed(self):
        return self.mode not in ('daily', 'versus', 'puzzle')

    # --- monety: zarabiane wybuchami, wydawane na moce na planszy ---------------------------
    def draw_coin(self, x, y, size, phase, alpha=255):
        """Obracajaca sie zlota moneta 3D (klatka z arkusza wg fazy)."""
        f = int(phase * COIN_FRAMES) % COIN_FRAMES
        tc = self.t_coin
        tc.color, tc.alpha = (255, 255, 255), int(alpha)
        tc.draw(srcrect=(f * 96, 0, 96, 96), dstrect=(int(x - size / 2), int(y - size / 2), int(size), int(size)))

    def earn(self, n, wx, wy):
        """Monety za zdarzenie na planszy: od razu na koncie, a na ekranie wyskakuja i leca do licznika."""
        if n <= 0 or self.screen != 'game':
            return
        n = int(math.ceil(n * COIN_MULT * (1.5 if self.hyper > 0 else 1.0)))
        if self.mode == 'blitz':                         # deszcz kamieni specjalnych - jedna trzecia monet
            self.coin_frac += n * 0.4
            n = int(self.coin_frac)
            self.coin_frac -= n
            if n <= 0:
                return
        self.progress['crystals'] += n
        self.coins_game += n
        self.check_crystals()
        sp = self.cam.project(wx, wy, GEM_Z + 0.3)
        x0, y0 = (sp[0], sp[1]) if sp else ((self.region[0] + self.region[2]) / 2, self.oh / 2)
        k = min(n, 8)
        for i in range(k):
            v = n - (k - 1) if i == k - 1 else 1         # ostatnia moneta niesie reszte
            a = -math.pi / 2 + random.uniform(-0.9, 0.9)
            sp_ = random.uniform(280, 520) * self.u
            self.coin_fly.append({'x': x0, 'y': y0, 'vx': math.cos(a) * sp_, 'vy': math.sin(a) * sp_,
                                  't': -i * 0.05, 'v': v, 'ph': random.random(), 'to': None})

    def pay(self, kind):
        """Zaplata za moc: monety odlatuja z licznika do kafelka."""
        price = self.price(kind)
        self.progress['crystals'] -= price
        self.pw_used[kind] = self.pw_used.get(kind, 0) + 1
        self.achieve('shop')
        self.pw_pop[kind] = 1.0
        self.sfx.play('coin', 0.8)
        if self.coin_pos and kind in self.tile_pos:
            for i in range(min(6, max(2, price // 6))):
                self.coin_fly.append({'x': self.coin_pos[0], 'y': self.coin_pos[1], 'vx': 0, 'vy': 0,
                                      't': -i * 0.05, 'v': 0, 'ph': random.random(), 'to': self.tile_pos[kind]})

    def update_coins(self, dt):
        tgt = self.coin_pos or (self.ow - 100 * self.u, self.oh - 60 * self.u)
        keep = []
        played = False
        for c in self.coin_fly:
            c['t'] += dt
            t = c['t']
            if t < 0:
                keep.append(c)
                continue
            if c['to'] is not None:                      # wydane: z licznika do kafelka
                k = t / 0.45
                if k >= 1:
                    continue
                e = ease_io(k)
                c['dx'] = c['x'] + (c['to'][0] - c['x']) * e
                c['dy'] = c['y'] + (c['to'][1] - c['y']) * e - math.sin(math.pi * e) * 120 * self.u
                keep.append(c)
                continue
            if t < 0.38:                                 # wyskok z kamienia
                c['dx'] = c['x'] + c['vx'] * t
                c['dy'] = c['y'] + c['vy'] * t + 0.5 * 2600 * self.u * t * t
                c['sx'], c['sy'] = c['dx'], c['dy']
                keep.append(c)
                continue
            k = (t - 0.38) / 0.55                        # lot lukiem do licznika
            if k >= 1:
                self.coin_pop = 1.0
                if not played:
                    self.sfx.play('coin', 0.5)
                    played = True
                continue
            e = ease_io(k)
            c['dx'] = c['sx'] + (tgt[0] - c['sx']) * e
            c['dy'] = c['sy'] + (tgt[1] - c['sy']) * e - math.sin(math.pi * e) * 160 * self.u
            keep.append(c)
        self.coin_fly = keep
        if self.coin_pop > 0:
            self.coin_pop = max(0.0, self.coin_pop - dt * 3)
        elif self.coin_pop < 0:
            self.coin_pop = min(0.0, self.coin_pop + dt * 2)
        target = self.progress['crystals'] - sum(c['v'] for c in self.coin_fly if c['to'] is None)
        if self.coin_shown is None:
            self.coin_shown = float(target)
        self.coin_shown += (target - self.coin_shown) * min(1.0, dt * 14)
        if abs(target - self.coin_shown) < 0.5:
            self.coin_shown = float(target)

    def draw_coins_fly(self):
        u = self.u
        for c in self.coin_fly:
            if c['t'] < 0 or 'dx' not in c:
                continue
            sz = 46 * u
            self.add(self.t_glow, c['dx'], c['dy'], sz * 1.8, (255, 200, 80), 110)
            self.draw_coin(c['dx'], c['dy'], sz, c['ph'] + self.t * 2.5)

    def draw_coin_box(self, x, y, sc):
        """Licznik monet obok paska mocy: wirujaca moneta i liczba."""
        u = self.u
        e = ease(self.screen_t / 0.9)
        p = self.panel('coinbox', 190 * u, 110 * u)
        p.scale = sc
        p.x, p.y, p.z = x, y + (1 - e) * 300 * u, (1 - e) * 600
        pop = self.coin_pop
        p.yaw, p.pitch = math.sin(self.t * 60) * 0.06 * -pop if pop < 0 else 0.0, 0.18
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.tile_bg(p.w, p.h, (255, 200, 80), pop > 0.3)
        cs = 70 * u * (1 + 0.25 * max(0.0, pop))
        self.add(self.t_glow, 50 * u, p.h / 2, cs * 1.8, (255, 200, 80), 80 + 120 * max(0.0, pop))
        self.draw_coin(50 * u, p.h / 2, cs, self.t * 0.6)
        col = (255, 110, 110) if pop < 0 else (255, 225, 120)
        self.text(str(int(round(self.coin_shown or 0))), 95 * u, p.h / 2, 38 * u * (1 + 0.15 * max(0.0, pop)), col,
                  anchor='left', depth=3, maxw=90 * u)
        p.end()
        p.show()
        c = self.uproj(*p.corner(50 / 190, 0.5))
        self.coin_pos = c[:2] if c else (x, y)

    def can_power(self, kind):
        """Czy moc mozna teraz uzyc (faza, tryb, zapas, odnowienie); jesli nie - sygnal bledu."""
        if self.phase != 'input' or self.paused or not self.powers_allowed():
            self.sfx.play('bad', 0.6)
            return False
        if self.progress['crystals'] < self.price(kind):
            self.sfx.play('bad', 0.6)
            tp = self.tile_pos.get(kind) or ((self.region[0] + self.region[2]) / 2, self.oh * 0.8)
            self.boss_txt.append([tr("Za mało monet!"), tp[0], tp[1] - 90 * self.u, 0.0])
            self.coin_pop = -1.0
            return False
        if kind == 'shuffle' and self.mode in NO_REFILL:
            self.sfx.play('bad', 0.6)
            return False
        if self.t < self.pw_cd.get(kind, 0.0):
            self.sfx.play('bad', 0.4)
            return False
        return True

    # --- klawisze mocy ---
    def power_keys(self):
        """Moc -> kod klawisza (domyslne uzupelnione ustawieniami gracza)."""
        out = {}
        saved = self.settings.get('keys') or {}
        for k in POWERS:
            for name in (saved.get(k), POWER_KEYS[k]):
                try:
                    code = pygame.key.key_code(name) if isinstance(name, str) and name else None
                except ValueError:
                    code = None
                if code and code not in out.values():
                    out[k] = code
                    break
        return out

    def key_power(self, k):
        if self.mode == 'puzzle':
            return None
        for p_, code in self.power_keys().items():
            if code == k:
                return p_
        return None

    def key_label(self, kind):
        code = self.power_keys().get(kind)
        return pygame.key.name(code).upper()[:3] if code else ""

    def cast_power(self, kind):
        """Klawisz mocy: moc celowana trafia od razu w kamien pod kursorem, inaczej dziala jak klik."""
        if kind in TARGET_POWERS and self.hover is not None:
            if self.can_power(kind):
                self.target_power = kind
                self.use_target(self.hover)
            return
        self.use_power(kind)

    def bind_key(self, k):
        """Ekran klawiszy: nowy klawisz dla self.binding (zajety przez inna moc - zamiana)."""
        kind, self.binding = self.binding, None
        if k == pygame.K_ESCAPE:
            self.sfx.play('whoosh', 0.4)
            return
        if k in KEYS_RESERVED or pygame.K_0 <= k <= pygame.K_9:
            self.sfx.play('bad', 0.6)
            self.key_msg = (tr("Ten klawisz jest zajęty"), self.t)
            self.binding = kind                          # czekamy dalej na inny klawisz
            return
        keys = self.power_keys()
        old = keys.get(kind)
        for p_, code in keys.items():
            if code == k and p_ != kind:
                keys[p_] = old
        keys[kind] = k
        self.settings['keys'] = {p_: pygame.key.name(c) for p_, c in keys.items() if c}
        self.save_settings()
        self.sfx.play('select')
        self.key_pop = (kind, self.t)

    def reset_keys(self):
        self.settings['keys'] = {}
        self.save_settings()
        self.binding = None
        self.sfx.play('powerup')

    def draw_about(self):
        """Strona "O grze": maskotka studia, wersja i data wydania, autor."""
        u, st, t = self.u, self.screen_t, self.t
        cy0 = self.cy0
        self.text3d(tr("O GRZE"), self.ow / 2, 95 * u + cy0, 0, 96 * u, [GOLD], yaw=math.sin(t * 0.8) * 0.25,
                    depth=12, letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.05) / 0.6)) * 2000))
        e = ease(st / 0.7)
        p = self.panel('about', 1000 * u, 800 * u)
        p.x, p.y, p.z = self.ow / 2, 570 * u + cy0, (1 - e) * 1500
        p.yaw, p.pitch = (1 - e) * 1.5 + math.sin(t * 0.6) * 0.025, -0.05
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        ab = self.__dict__.get('about_logo')              # nowy znak BLUEROOT + podpis (jak w intro)
        mh_ = int(220 * u)
        if ab is None or abs(ab[2] - mh_) > 3:
            try:
                dd_ = os.path.join(os.path.dirname(dg.GEM_DIR), "logo")
                ab = (self.bi_tex(self.bi_mark(True, mh_)), self.bi_tex(pygame.image.load(os.path.join(dd_, 'podpis_logo.png'))), mh_)
            except Exception:
                ab = False
            self.about_logo = ab
        if ab:
            self.add(self.t_glow, p.w / 2, 140 * u, 340 * u, (46, 134, 255), 50 + 25 * self.pulse)
            mt_, sgt_, _ = ab
            mt_.alpha = 255
            mt_.draw(dstrect=(int(p.w / 2 - mt_.width / 2), int(140 * u - mt_.height / 2), mt_.width, mt_.height))
            sw2 = 560 * u; sh2 = sw2 * 292 / 800
            sgt_.alpha = 255
            sgt_.draw(dstrect=(int(p.w / 2 - sw2 / 2), int(212 * u), int(sw2), int(sh2)))
        k = self.stag(0, 0.4, 0.06)
        self.text(f"{tr('Wersja')} {VERSION}", p.w / 2, 520 * u, 34 * u, GOLD, depth=2, alpha=255 * k)
        self.button(tr("Wróć"), p.w / 2 - 150 * u, p.h - 92 * u, 300 * u, 66 * u, self.go_back, primary=True)
        p.end()
        p.show()

    def draw_keys(self):
        """Opcje: przypisanie klawiszy do mocy."""
        u, st = self.u, self.screen_t
        cy0 = self.cy0
        self.text3d(tr("KLAWISZE MOCY"), self.ow / 2, 95 * u + cy0, 0, 96 * u, [GOLD], yaw=math.sin(self.t * 0.8) * 0.25,
                    depth=12, letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.05) / 0.6)) * 2000))
        e = ease(st / 0.7)
        p = self.panel('keys', 1000 * u, 800 * u)
        p.x, p.y, p.z = self.ow / 2, 570 * u + cy0, (1 - e) * 1500
        p.yaw, p.pitch = (1 - e) * 1.5 + math.sin(self.t * 0.6) * 0.025, -0.05
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        y0, rh = 62 * u, 62 * u
        pop = getattr(self, 'key_pop', (None, -9))
        for i, k in enumerate(POWERS):
            yy = y0 + i * rh
            kk = self.stag(i, 0.3, 0.05)
            if i % 2 == 0:
                self.rounded(p.w - 80 * u, rh - 6 * u, (255, 255, 255, 14), radius=18 * u).draw(
                    dstrect=(int(40 * u), int(yy - (rh - 6 * u) / 2), int(p.w - 80 * u), int(rh - 6 * u)))
            self.row_fx(40 * u, yy - (rh - 6 * u) / 2, p.w - 80 * u, rh - 6 * u, i)
            ic = self.t_power[k]
            ic.draw(dstrect=(int(70 * u - (1 - kk) * 500 * u), int(yy - 24 * u), int(48 * u), int(48 * u)))
            self.text(tr(POWER_NAMES[k]), 140 * u - (1 - kk) * 500 * u, yy - 8 * u, 27 * u, (225, 225, 255),
                      anchor='left', alpha=255 * kk, maxw=420 * u)
            self.text(tr(POWER_INFO.get(k, "")), 140 * u - (1 - kk) * 500 * u, yy + 17 * u, 17 * u,
                      (160, 160, 210), anchor='left', alpha=255 * kk, maxw=520 * u)
            wait = self.binding == k
            lab = ("…" if int(self.t * 3) % 2 else "_") if wait else self.key_label(k)
            bx = p.w - 250 * u
            self.button(lab, bx, yy - 25 * u, 190 * u, 50 * u, lambda k=k: self.start_bind(k), primary=wait,
                        px=30 * u, bid=('key', k))
            if pop[0] == k and self.t - pop[1] < 0.6:
                self.add(self.t_glow, bx + 95 * u, yy, 240 * u, GOLD, 255 * (1 - (self.t - pop[1]) / 0.6))
        msg = getattr(self, 'key_msg', None)
        if msg and self.t - msg[1] < 1.5:
            info = msg[0]
        elif self.binding:
            info = tr("Wciśnij klawisz dla: {}", tr(POWER_NAMES[self.binding]))
        else:
            info = tr("Moce celowane trafiają w kamień pod kursorem")
        self.text(info, p.w / 2, y0 + len(POWERS) * rh + 2 * u, 24 * u, GOLD if self.binding else (180, 180, 230),
                  maxw=p.w - 80 * u)
        self.button(tr("Domyślne"), p.w / 2 - 320 * u, p.h - 84 * u, 300 * u, 66 * u, self.reset_keys)
        self.button(tr("Wróć"), p.w / 2 + 20 * u, p.h - 84 * u, 300 * u, 66 * u, self.go_back, primary=True)
        p.end()
        p.show()

    def start_bind(self, kind):
        self.binding = None if self.binding == kind else kind

    def use_power(self, kind):
        if not self.can_power(kind):
            return
        inv = self.progress['powers']
        if kind in TARGET_POWERS:
            self.target_power = None if self.target_power == kind else kind
            self.sfx.play('select')
            return
        self.pay(kind)
        self.pw_cd[kind] = self.t + PW_COOLDOWN[kind]
        self.power_used()
        self.power_banner(tr(POWER_NAMES[kind]).upper() + "!", "", 2, POWER_COL.get(kind, GOLD))
        self.save_progress()
        self.sfx.play('powerup')
        if kind == 'shuffle':
            self.power_shuffle = True
            self.begin_transition('shuffle')
        elif kind == 'x2':
            self.mult_t = max(0.0, self.mult_t) + 20.0
            self.shout('bonus_x2')
            self.voice.play(self.voice.pick('bonus_x2')[0], important=False)
            self.shouts = []
            self.barrage(3, front=True)
        elif kind == 'storm':                            # burza: pioruny w losowe kamienie
            cells = [(r, c) for r in range(N) for c in range(N)
                     if self.grid[r][c] and not self.frozen(r, c)]
            hit = set(random.sample(cells, min(10, len(cells))))
            for i, (r, c) in enumerate(hit):
                self.grid[r][c].lock = 0
                self.sky_strike(self.wx(c), self.wx(r), STORM_COL, delay=i * 0.04)
            self.sfx.play('thunder')
            self.shake = max(self.shake, 1.0)
            self.do_flash(0.15, (180, 210, 255))
            self.shout('thunder')
            self.cascade = 1
            self.apply_clear(hit, {})
        else:                                            # dodatek - zalezy od trybu
            if self.mode in MOVE_MODES:
                self.moves_left += 5
                self.moves_max = max(self.moves_max, self.moves_left)
                txt = tr("+5 ruchów")
            elif self.mode == 'timed':
                self.time_left = min(self.time_cap(), self.time_left + 10)
                txt = "+10 s"
            elif self.mode == 'ice':
                self.ice = [max(0.0, h - 2.0) for h in self.ice]
                txt = tr("Lód topnieje!")
            else:
                self.lives = min(LIVES, self.lives + 1)
                txt = tr("+1 życie")
            self.boss_txt.append([txt, self.hud_x, 500 * self.u, 0.0])

    def use_target(self, cell):
        kind = self.target_power
        self.target_power = None
        r, c = cell
        g = self.grid[r][c]
        if g is None or self.frozen(r, c):
            self.sfx.play('bad', 0.6)
            return
        self.pay(kind)
        self.pw_cd[kind] = self.t + PW_COOLDOWN[kind]
        self.power_used()
        self.power_banner(tr(POWER_NAMES[kind]).upper() + "!", "", 2, POWER_COL.get(kind, GOLD))
        self.save_progress()
        x, y = self.wx(c), self.wx(r)
        if kind == 'hammer':
            g.lock = 0
            self.sfx.play('impact')
            self.shake = max(self.shake, 0.5)
            self.sky_strike(x, y, (255, 230, 160))
            self.cascade = 1
            self.apply_clear({cell}, {})
        elif kind == 'wand':
            g.special, g.kind, g.flash, g.lock = 'prism', PRISM, 1.0, 0
            self.sfx.play('prism')
            self.ring(x, y, 0.3, 2.5, (255, 255, 255))
            self.add_ripple(x, y, 0.4)
        elif kind == 'bomb':
            if g.kind == PRISM:
                g.kind = random.randrange(self.kinds)
            g.special, g.flash, g.lock = 'bomb', 1.0, 0
            self.sfx.play('make')
            self.ring(x, y, 0.3, 2.5, (255, 140, 60))
            self.add_ripple(x, y, 0.4)
        elif kind == 'lightning':                        # piorun: caly wiersz i kolumna
            hit = {(r, cc) for cc in range(N)} | {(rr, c) for rr in range(N)}
            hit = {q for q in hit if self.grid[q[0]][q[1]] and not self.frozen(*q)}
            for q in hit:
                self.grid[q[0]][q[1]].lock = 0
            self.sky_strike(x, y, STORM_COL)
            for i in range(1, N):
                for q in ((r, c - i), (r, c + i), (r - i, c), (r + i, c)):
                    if q in hit:
                        self.sky_strike(self.wx(q[1]), self.wx(q[0]), STORM_COL, delay=i * 0.05)
            self.sfx.play('thunder')
            self.shake = max(self.shake, 0.8)
            self.cascade = 1
            self.apply_clear(hit, {})
        else:                                            # pozeracz koloru
            k = g.kind
            hit = {(rr, cc) for rr in range(N) for cc in range(N)
                   if self.grid[rr][cc] and self.grid[rr][cc].kind == k and not self.frozen(rr, cc)}
            for q in hit:
                self.grid[q[0]][q[1]].lock = 0
            self.prism_fx(cell, hit)
            self.sfx.play('prism')
            self.cascade = 1
            self.apply_clear(hit, {})

    # --- osiagniecia -----------------------------------------------------------------------
    def achieve(self, key):
        if self.in_demo:
            return
        if key in self.progress['ach']:
            return
        self.progress['ach'].append(key)
        self.progress['crystals'] += 100 if key == 'platinum' else 10
        if self.progress['crystals'] >= 500 and 'crystals500' not in self.progress['ach']:
            self.progress['ach'].append('crystals500')
            self.toasts.append(['crystals500', 0.0])
        self.save_progress()
        self.toasts.append([key, 0.0])
        self.sfx.play('level', 0.7)
        self.voice.say('achievement', 0.6, important=False)
        if key != 'platinum' and all(a in self.progress['ach'] for a, _, _ in ACHIEVEMENTS if a != 'platinum'):
            self.achieve('platinum')

    def check_crystals(self):
        if self.progress['crystals'] >= 500:
            self.achieve('crystals500')

    def power_used(self):
        if self.__dict__.get('gstats'):
            self.gstats['powers'] += 1
        st = self.progress['stats']
        st['powers'] = st.get('powers', 0) + 1
        if st['powers'] >= 25:
            self.achieve('powers25')

    def draw_toasts(self):
        """Wysuwana karta zdobytego osiagniecia (prawy gorny rog)."""
        if not self.toasts:
            return
        key, t = self.toasts[0]
        u = self.u
        name = dict((a, n) for a, n, _ in ACHIEVEMENTS).get(key, key)
        e = ease(t / 0.5) * (1 - ease((t - 3.0) / 0.5))
        p = self.panel('toast', 560 * u, 130 * u)
        p.x, p.y, p.z = self.ow - 300 * u, 90 * u, (1 - e) * 900
        p.yaw, p.pitch = (1 - e) * -1.4, 0.0
        p.alpha = 255 * e
        p.begin()
        self.card(p.w, p.h)
        plat = key == 'platinum'
        tex = self.t_trophy_plat if plat else self.t_trophy
        if plat:
            self.add(self.t_rays, 68 * u, 65 * u, 220 * u, (220, 235, 255), 200, self.t * 60)
        tex.color, tex.alpha = (255, 255, 255), 255
        tex.draw(dstrect=(int(18 * u), int(15 * u), int(100 * u), int(100 * u)))
        self.text(tr("PLATYNA!") if plat else tr("OSIĄGNIĘCIE!"), 135 * u, 42 * u, 26 * u,
                  (220, 235, 255) if plat else (255, 220, 120), anchor='left')
        self.text(tr(name), 135 * u, 84 * u, 32 * u, (255, 255, 255), anchor='left', maxw=p.w - 150 * u)
        p.end()
        p.show()


    # --- szklane kamienie i swiatlo ---------------------------------------------------
    ENV_COLS = [(255, 140, 255), (255, 170, 90), (140, 210, 255), (255, 90, 220), (90, 255, 180), None]

    def env_color(self):
        c = self.ENV_COLS[self.theme % 6]
        return c if c else rainbow_col(self.t * 0.3, 150, 100)

    def light_at(self, x, y):
        """Swiatlo blyskow w punkcie planszy: (kolor 0..1, kierunek od zrodla dx, dy, natezenie)."""
        r = g = b = dx = dy = tot = 0.0
        for lx, ly, inten, rad, col, _ in self.lights:
            d2 = (x - lx) ** 2 + (y - ly) ** 2
            if d2 > rad * rad * 9:
                continue
            w = inten * math.exp(-d2 / (rad * rad))
            d = math.sqrt(d2) + 1e-3
            r, g, b = r + w * col[0], g + w * col[1], b + w * col[2]
            dx, dy = dx + (x - lx) / d * w, dy + (y - ly) / d * w
            tot += w
        n = math.hypot(dx, dy) + 1e-6
        return (r, g, b), dx / n, dy / n, tot

    def draw_gem_glass(self, gem, x, y, cell):
        """Kamien jak szklo: odbija kolor swiata (fala blasku przebiega po planszy) i blysk wybuchow
        od strony zrodla swiatla - kamien rysowany drugi raz addytywnie z barwa odbicia."""
        env = self.env_color()
        ph = math.sin(self.t * 1.3 - (gem.x * 0.6 + gem.y * 0.45))
        k = max(0.0, ph) ** 6 * 0.75 + 0.12 + 0.1 * self.pulse
        col = [v * k for v in env]
        ox = oy = 0.0
        if self.lights:
            lc, ldx, ldy, li = self.light_at(self.wx(gem.x), self.wx(gem.y))
            if li > 0.02:
                m = max(lc) or 1.0
                kk = min(1.0, 0.5 / m)
                col = [col[i] + lc[i] * kk * 255 * 0.9 for i in range(3)]
                ox, oy = -ldx * cell * 0.05 * min(1.0, li), -ldy * cell * 0.05 * min(1.0, li)
        col = tuple(min(255, int(v)) for v in col)
        if max(col) < 8:
            return
        tex = self.gem_tex[gem.kind]
        f = int(round(gem.rot * FRAMES)) % FRAMES
        rr, cc = divmod(f, SHEET_COLS)
        S = GEM_SIZE * cell
        tex.blend_mode = pygame.BLENDMODE_ADD
        tex.color, tex.alpha = col, 255
        tex.draw(srcrect=(cc * RES, rr * RES, RES, RES), dstrect=(int(x - S / 2 + ox), int(y - S / 2 + oy), int(S), int(S)))
        tex.blend_mode = pygame.BLENDMODE_BLEND
        tex.color = (255, 255, 255)

    # --- pekajaca szyba ekranu ---------------------------------------------------------
    def request_shatter(self, x, y):
        if self.in_demo:
            return
        if self.shatter_cd > 0 or self.settings['effects'] == 'low' or self.screen != 'game':
            return
        self.shatter_req = (x, y)
        self.shatter_cd = 7.0

    def capture_shatter(self):
        """Biezaca klatka rozpada sie na kawalki 3D, ktore odlatuja i odslaniaja gre pod spodem."""
        ix, iy = self.shatter_req
        self.shatter_req = None
        try:
            surf = self.r.to_surface()
            tex = Texture.from_surface(self.r, surf)
        except Exception:
            return
        tex.blend_mode = pygame.BLENDMODE_BLEND
        W, H = self.ow, self.oh
        cols, rows = 8, 5
        rng = random.Random()
        pts = [[(min(W, max(0, i * W / cols + (rng.uniform(-0.35, 0.35) * W / cols if 0 < i < cols else 0))),
                 min(H, max(0, j * H / rows + (rng.uniform(-0.35, 0.35) * H / rows if 0 < j < rows else 0))))
                for i in range(cols + 1)] for j in range(rows + 1)]
        shards = []
        for j in range(rows):
            for i in range(cols):
                a, b, c, d = pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]
                for tri in ((a, b, c), (a, c, d)):
                    cx = sum(q[0] for q in tri) / 3
                    cy = sum(q[1] for q in tri) / 3
                    dx, dy = cx - ix, cy - iy
                    dist = math.hypot(dx, dy) + 1
                    sp = rng.uniform(300, 900) * (1.3 - min(1.0, dist / max(W, H)))
                    shards.append({'tri': tri, 'c': (cx, cy), 'v': (dx / dist * sp, dy / dist * sp - 200),
                                   'w': rng.uniform(-4, 4), 'z': rng.uniform(0.4, 1.4), 'delay': dist / max(W, H) * 0.25})
        self.shatter_tex, self.shards_scr, self.shatter_t = tex, shards, 0.0
        self.sfx.play('shatter')
        self.sfx.play('crack', 0.8)

    def draw_shatter(self):
        tex = self.shatter_tex
        W, H = self.ow, self.oh
        for sh in self.shards_scr:
            t = max(0.0, self.shatter_t - sh['delay'])
            k = min(1.0, t / 1.2)
            if k >= 1:
                continue
            cx, cy = sh['c']
            ang = sh['w'] * t
            ca, sa = math.cos(ang), math.sin(ang)
            sc = 1 + sh['z'] * k * 1.6
            mx, my = cx + sh['v'][0] * t, cy + sh['v'][1] * t + 900 * t * t
            q = []
            for x, y in sh['tri']:
                dx, dy = (x - cx) * sc, (y - cy) * sc
                q.append((mx + dx * ca - dy * sa, my + dx * sa + dy * ca))
            uv = [(x / W, y / H) for x, y in sh['tri']]
            a = int(255 * (1 - k) ** 1.3)
            tex.color, tex.alpha = (255, 255, 255), a
            tex.draw_quad(q[0], q[1], q[2], q[2], uv[0], uv[1], uv[2], uv[2])
            for (x1, y1), (x2, y2) in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):     # blysk krawedzi
                self.seg(self.t_beam, x1, y1, x2, y2, 3 * self.u, (220, 240, 255), a * 0.7)

    # --- pogoda w swiatach --------------------------------------------------------------
    def update_weather(self, dt):
        fx = {'low': 0.0, 'full': 0.7, 'max': 1.0}[self.settings['effects']]
        w = self.theme % 6
        if self.screen == 'game':                        # pogoda trybu: snieg, pyl krysztalow, smugi
            w = {'ice': 4, 'mine': 2, 'blitz': 5, 'tower': 0}.get(self.mode, w)
        ow, oh = self.ow, self.oh
        rate = (20, 28, 14, 110, 45, 45)[w] * fx
        self.weather_t += dt * rate
        while self.weather_t >= 1 and len(self.weather) < 320:
            self.weather_t -= 1
            if w == 0:                                   # pyl gwiezdny
                self.weather.append([w, random.uniform(0, ow), random.uniform(0, oh), random.uniform(-15, 15),
                                     random.uniform(-25, -5), 5.0, 5.0, random.uniform(4, 10),
                                     random.choice([(255, 180, 255), (200, 180, 255), (255, 255, 255)])])
            elif w == 1:                                 # materia wciagana przez czarna dziure
                a = random.uniform(0, 6.28)
                self.weather.append([w, a, max(ow, oh) * 0.75, 0, 0, 4.0, 4.0, random.uniform(5, 11),
                                     random.choice([(255, 170, 90), (255, 220, 160), (255, 120, 60)])])
            elif w == 2:                                 # krysztalowy pyl
                self.weather.append([w, random.uniform(0, ow), -20, random.uniform(-10, 10), random.uniform(30, 70),
                                     9.0, 9.0, random.uniform(10, 22), (180, 220, 255)])
            elif w == 3:                                 # neonowy deszcz
                self.weather.append([w, random.uniform(-0.2, 1.1) * ow, -30, 260, random.uniform(1300, 1800),
                                     1.4, 1.4, random.uniform(18, 40), random.choice([(255, 80, 220), (80, 220, 255)])])
            elif w == 4:                                 # snieg
                self.weather.append([w, random.uniform(0, ow), -20, random.uniform(-20, 20), random.uniform(50, 110),
                                     12.0, 12.0, random.uniform(6, 14), (235, 245, 255)])
            else:                                        # smugi nadprzestrzeni
                a = random.uniform(0, 6.28)
                self.weather.append([w, a, random.uniform(10, 80), 0, 0, 1.2, 1.2, random.uniform(2, 5),
                                     rainbow_col(random.random())])
        cx = (self.region[0] + self.region[2]) / 2 if self.screen == 'game' else ow / 2
        keep = []
        for q in self.weather:
            q[5] -= dt
            if q[5] <= 0:
                continue
            if q[0] in (1, 5):
                if q[0] == 1:
                    q[1] += dt * (0.6 + 300 / (q[2] + 40))          # spirala do srodka
                    q[2] -= dt * (80 + 9000 / (q[2] + 60))
                    if q[2] < 25:
                        continue
                else:
                    q[2] *= 1 + dt * 3.2                            # smugi przyspieszaja na zewnatrz
            else:
                q[1] += q[3] * dt + (math.sin(self.t * 1.5 + q[7]) * 12 * dt if q[0] == 4 else 0)
                q[2] += q[4] * dt
                if q[2] > oh + 40:
                    continue
            keep.append(q)
        self.weather = keep
        # platki i krysztalowy pyl osiadaja na planszy (oraz snieg w Lodowej krainie)
        if self.screen == 'game' and self.phase not in ('over', 'over_anim') and fx > 0:
            snow = w == 4 or self.mode == 'ice'
            if (snow or w == 2) and random.random() < dt * (7 if snow else 3) * fx:
                col = (240, 248, 255) if snow else (170, 220, 255)
                q = Particle(random.uniform(-4, 4), random.uniform(-4, 4), 7.0, random.uniform(-0.2, 0.2), 0,
                             -random.uniform(0.8, 1.4), random.uniform(6, 9), random.uniform(0.18, 0.3), col, 'flake')
                self.particles.append(q)

    def draw_weather(self):
        if not self.weather:
            return
        ow, oh = self.ow, self.oh
        cx = (self.region[0] + self.region[2]) / 2 if self.screen == 'game' else ow / 2
        cy = oh * 0.45
        u = self.u
        for q in self.weather:
            w, k = q[0], q[5] / q[6]
            if w == 1:
                x, y = cx + math.cos(q[1]) * q[2], cy + math.sin(q[1]) * q[2] * 0.45
                self.add(self.t_glow, x, y, q[7] * u * 2, q[8], 220 * min(1.0, k * 2))
            elif w == 5:
                x1, y1 = cx + math.cos(q[1]) * q[2], cy + math.sin(q[1]) * q[2]
                x2, y2 = cx + math.cos(q[1]) * q[2] * 1.25, cy + math.sin(q[1]) * q[2] * 1.25
                self.seg(self.t_beam, x1, y1, x2, y2, q[7] * u, q[8], 220 * min(1.0, k * 3))
            elif w == 3:
                self.seg(self.t_beam, q[1], q[2], q[1] + q[3] * 0.03, q[2] + q[4] * 0.03, 3 * u, q[8], 170)
            elif w == 2:
                tw = 0.5 + 0.5 * math.sin(self.t * 5 + q[7])
                self.add(self.t_star, q[1], q[2], q[7] * u * 2 * tw, q[8], 220, self.t * 40 + q[7] * 10)
            else:
                self.add(self.t_glow, q[1], q[2], q[7] * u * 2, q[8], 200 * min(1.0, k * 3))



    # --- animowane liczniki --------------------------------------------------------------
    def update_counters(self, dt):
        sc = getattr(self, 'score', 0)
        if sc != self.score_prev:
            if sc > self.score_prev and self.screen == 'game':
                self.gain = (self.gain if self.gain_t < 1.0 else 0) + sc - self.score_prev
                self.gain_t = 0.0
                self.score_pop = 1.0
            self.score_prev = sc
        self.score_pop = max(0.0, self.score_pop - dt * 2.5)
        self.gain_t += dt
        mv = getattr(self, 'moves_left', None)
        if mv != self.moves_prev:
            if self.moves_prev is not None and mv is not None and self.screen == 'game':
                self.moves_delta = mv - self.moves_prev
                self.moves_anim = 1.0
            self.moves_prev = mv
        self.moves_anim = max(0.0, self.moves_anim - dt * 2.2)
        sec = int(getattr(self, 'time_left', 0))
        if sec != self.tick_prev:
            self.tick_prev = sec
            self.tick_anim = 1.0
        self.tick_anim = max(0.0, self.tick_anim - dt * 3)
        inv = self.progress['powers']
        for k in POWERS:
            if self.pw_prev.get(k, inv[k]) != inv[k]:
                self.pw_pop[k] = 1.0
            self.pw_prev[k] = inv[k]
            self.pw_pop[k] = max(0.0, self.pw_pop.get(k, 0.0) - dt * 2.5)
        for st in self.streams:
            st[2] += dt
            if st[2] >= st[3] and not st[6]:
                st[6] = True
                self.score_pop = 1.0
                if self.hud_score_pos:
                    hx, hy = self.hud_score_pos
                    for _ in range(4):
                        a, v = random.uniform(0, 6.28), random.uniform(80, 260) * self.u
                        self.sparts.append(SPart(hx, hy, math.cos(a) * v, math.sin(a) * v, 0.5,
                                                 random.uniform(10, 18) * self.u, st[4], 'spark', True, 0, 2))
        self.streams = [st for st in self.streams if st[2] < st[3] + 0.05]

    def score_streams(self, clear):
        """Swietliste kule leca z kazdego zbicia do licznika punktow."""
        if not clear or self.settings['effects'] == 'low':
            return
        cells = list(clear)
        random.shuffle(cells)
        for r, c in cells[:8]:
            sp = self.cam.project(self.wx(c), self.wx(r), GEM_Z)
            if sp:
                ctrl = (sp[0] + random.uniform(-0.3, 0.3) * self.oh, sp[1] - random.uniform(0.2, 0.45) * self.oh)
                self.streams.append([sp[0], sp[1], -random.uniform(0, 0.15), random.uniform(0.55, 0.8),
                                     random.choice(GEM_UI[:KINDS]), ctrl, False])

    def draw_streams(self):
        if not self.streams or not self.hud_score_pos:
            return
        tx, ty = self.hud_score_pos
        u = self.u
        for x0, y0, t, dur, col, (cx, cy), done in self.streams:
            if t < 0 or done:
                continue
            for j in range(7):                           # kula z ogonem
                k = ease_io(max(0.0, t - j * 0.03) / dur)
                a, b = (1 - k) ** 2, 2 * k * (1 - k)
                x = a * x0 + b * cx + k * k * tx
                y = a * y0 + b * cy + k * k * ty
                s_ = (60 - j * 7) * u
                self.add(self.t_glow, x, y, s_ * 2.4, col, 255 - j * 30)
                if j == 0:
                    self.add(self.t_glow, x, y, s_ * 1.2, (255, 255, 255), 255)
                    self.add(self.t_star, x, y, s_ * 2.2, (255, 255, 255), 255, t * 400)




    # --- nowe tryby: wieza, kopalnia, bez pomylki ------------------------------------------
    def tower_interval(self):
        base = {'easy': 10.0, 'normal': 8.0, 'hard': 6.5}[self.settings['difficulty']]
        return max(2.5, base * 0.95 ** (self.level - 1))

    def tower_height(self):
        return max(sum(1 for r in range(N) if self.grid[r][c] is not None) for c in range(N))

    def update_tower(self, dt):
        self.tower_t += dt
        if self.tower_t >= self.tower_interval() and self.phase == 'input' and not self.qswaps:
            self.tower_t = 0.0
            self.spawn_row()

    def spawn_row(self):
        """Nowy rzad kamieni spada z nieba na szczyt kazdej kolumny; pelna kolumna - wieza runela."""
        g = self.grid
        if any(g[0][c] is not None for c in range(N)):
            self.end_game('overflow')
            return
        nxt = self.tower_next or [self.rng.randrange(self.kinds) for _ in range(N)]
        self.tower_next = [self.rng.randrange(self.kinds) for _ in range(N)]
        for c in range(N):
            r = max(rr for rr in range(N) if g[rr][c] is None)
            ng = Gem(nxt[c], None, r, c)
            ng.z, ng.vz, ng.rot, ng.spin = 4.5 + random.uniform(0, 0.8), -3.0, random.random(), 1.2
            g[r][c] = ng
        self.tower_rows += 1
        self.sfx.play('whoosh', 0.4)
        if self.tower_rows % TOWER_ROWS_PER_LEVEL == 0:  # coraz szybciej
            self.level += 1
            self.banner(tr("POZIOM {}", self.level), tr("rzędy spadają szybciej!"))
            self.sfx.play('level', 0.6)
        if self.tower_height() >= N - 1:
            self.sfx.play('tick')
            self.do_flash(0.15, (255, 60, 60))
        self.cascade = 0
        self.phase, self.settled = 'fall', False

    def start_mine(self):
        """Kopalnia: gora planszy to kamienie, dolne rzedy - skala; dno poziomu coraz glebiej."""
        self.depth, self.finds, self.mine_scroll = 0, {}, 0.0
        self.last_stratum = 1
        self.rock_vis = [[0.0] * N for _ in range(N)]
        self.rock_dmg = {}
        self.rock = [[0] * N for _ in range(N)]
        self.rock_find = {}
        self.mine_bottom = self.mine_target(1)
        for r in range(5, N):
            for c in range(N):
                self.grid[r][c] = None
            self.mine_row(r, r - 5)
            self.rock_vis[r] = [1.0] * N
        self.moves_left = self.moves_max = MINE_START_MOVES + {'easy': 6, 'normal': 0, 'hard': -5}[
            self.settings['difficulty']]
        self.lvl_goal = 10 ** 9

    @staticmethod
    def mine_target(level):
        return 4 + 4 * level                             # rzedy do dna: 8, 12, 16...

    def mine_row(self, r, d):
        """Rzad skaly na glebokosci d (w rzedach od powierzchni): im glebiej, tym twardsza; ostatni - dno."""
        rng = self.rng
        for c in range(N):
            self.rock_find.pop((r, c), None)
            if d == self.mine_bottom:
                self.rock[r][c] = BEDROCK
                continue
            self.rock[r][c] = self.stratum_at(self.strata_field(c, d))          # falista granica warstw
            if rng.random() < 0.12 + min(0.08, d * 0.003):   # znalezisko w skale
                pool = [(f[0], f[4]) for f in FINDS if f[3] <= d]
                tot = sum(w for _, w in pool)
                pick = rng.uniform(0, tot)
                for fid, w in pool:
                    pick -= w
                    if pick <= 0:
                        self.rock_find[(r, c)] = fid
                        break

    @staticmethod
    def strata_field(x, d):
        """Glebokosc 'geologiczna' z falowaniem - granice warstw biegna lagodnymi falami."""
        return d + 1.5 * math.sin(x * 0.8 + d * 0.37) + 0.8 * math.sin(x * 2.1 - d * 0.9 + 1.3)

    def strata_weights(self, x, d):
        """Wagi materialow w punkcie: (glowny, nastepny, waga nastepnego) - plynne przejscie na 3 rzedy."""
        f = self.strata_field(x, d)
        k = self.stratum_at(f)
        if k < len(STRATA):
            b = STRATA[k][4]                             # poczatek nastepnej warstwy
            w = min(1.0, max(0.0, (f - (b - 1.5)) / 3.0))
            w = w * w * (3 - 2 * w)
            return k, k + 1, w
        return k, k, 0.0

    @staticmethod
    def stratum_at(d):
        k = 1
        for i, st in enumerate(STRATA):
            if d >= st[4]:
                k = i + 1
        return k

    def rock_hp_max(self, kind):
        return 3 if kind == BEDROCK else STRATA[kind - 1][2]

    def hit_rocks(self, clear):
        """Zbicie obok skaly i wybuchy na skale - uderzenie (kazdy blok raz na zbicie)."""
        hit = set()
        for r, c in clear:
            if self.rock[r][c]:
                hit.add((r, c))
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1)):     # bok, gora/dol i skos w dol
                rr, cc = r + dr, c + dc
                if 0 <= rr < N and 0 <= cc < N and self.rock[rr][cc] and (rr, cc) not in clear:
                    hit.add((rr, cc))
        if not hit:
            return
        self.sfx.play('crack', 0.6)
        dmg = self.__dict__.setdefault('rock_dmg', {})
        for r, c in hit:
            kind = self.rock[r][c]
            d = dmg.get((r, c), 0) + 1
            x, y = self.wx(c), self.wx(r)
            col = ROCK_COLS[kind]
            for _ in range(int(5 * self.fxm)):           # okruchy skaly
                a, sp = random.uniform(0, 6.28), random.uniform(1.2, 3.5)
                q = Particle(x, y, 0.5, math.cos(a) * sp, math.sin(a) * sp, random.uniform(2, 5), 1.0,
                             random.uniform(0.1, 0.18), col, 'shard', grav=14, bounce=True)
                q.vr, q.va = random.uniform(-4, 4), random.uniform(-400, 400)
                self.particles.append(q)
            if d < self.rock_hp_max(kind):
                dmg[(r, c)] = d
                self.ring(x, y, 0.3, 1.3, col, 0.3)
                continue
            dmg.pop((r, c), None)                        # blok rozbity
            self.rock[r][c] = 0
            self.dust(x, y, col)
            self.score += 40 * kind * self.level
            self.boom(x, y, 0.4, 1.6, 0.4, col)
            self.light(x, y, 0.8, 1.0, tuple(v / 255 for v in col), 3)
            if kind == BEDROCK:
                self.ring(x, y, 0.3, 2.5, (190, 140, 255), 0.5)
            fid = self.rock_find.pop((r, c), None)
            if fid:
                self.collect_find(fid, x, y)
        self.landslide()

    def dust(self, x, y, col, wait=0.0):
        """Pyl i grudki z kruszacej sie skaly."""
        for _ in range(int(3 * self.fxm)):
            q = Particle(x + random.uniform(-.35, .35), y + random.uniform(-.35, .35), 0.3, random.uniform(-.5, .5),
                         random.uniform(-.5, .5), random.uniform(0.2, 0.8), 1.2, random.uniform(.6, 1.0),
                         tuple(int(v * 0.8 + 40) for v in col), 'glint', self.t_smoke)
            q.wait = wait
            self.particles.append(q)
        for _ in range(int(4 * self.fxm)):
            a, sp = random.uniform(0, 6.28), random.uniform(0.5, 2)
            q = Particle(x, y, 0.5, math.cos(a) * sp, math.sin(a) * sp + 0.8, random.uniform(0.5, 2.5), 0.9,
                         random.uniform(0.07, 0.13), col, 'shard', grav=14, bounce=True)
            q.wait = wait
            q.vr, q.va = random.uniform(-4, 4), random.uniform(-400, 400)
            self.particles.append(q)

    def landslide(self):
        """Osypywanie: piasek bez podparcia od spodu zsypuje sie, ziemia tez - gdy jest odslonieta z boku;
        jedno osuniecie moze pociagnac nastepne."""
        rock, step = self.rock, 0
        for _ in range(8):
            fell = []
            for r in range(N - 2, -1, -1):
                for c in range(N):
                    k = rock[r][c]
                    if k not in (1, 2) or rock[r + 1][c]:
                        continue
                    side_open = (c == 0 or not rock[r][c - 1]) or (c == N - 1 or not rock[r][c + 1])
                    if k == 1 or side_open:
                        fell.append((r, c, k))
            if not fell:
                break
            step += 1
            for r, c, k in fell:
                rock[r][c] = 0
                self.rock_dmg.pop((r, c), None)
                x, y = self.wx(c), self.wx(r)
                self.dust(x, y, ROCK_COLS[k], wait=step * 0.12)
                self.score += 10 * self.level
                fid = self.rock_find.pop((r, c), None)
                if fid:
                    self.collect_find(fid, x, y)
        if step:
            self.popups.append([tr("OSUWISKO!"), 0, 1.5, 0.0, (230, 190, 130)])
            self.sfx.play('shatter', 0.4)

    def collect_find(self, fid, x, y):
        name, pts = next((f[1], f[2]) for f in FINDS if f[0] == fid)
        pts *= self.level
        self.finds[fid] = self.finds.get(fid, 0) + 1
        self.score += pts
        if pts >= 1000 * self.level:
            self.earn(6, x, y)
        col = FIND_COL[fid]
        self.popups.append([f"{tr(name)}  +{self.fmt(pts)}", x, y - 0.3, 0.0, col])
        self.ring(x, y, 0.3, 3.0, col, 0.6)
        self.light(x, y, 1.6, 1.8, tuple(v / 255 for v in col), 2)
        self.sfx.play('powerup', 0.8)
        sp = self.cam.project(x, y, GEM_Z)
        if sp:
            self.fw_burst(sp[0], sp[1], 0.7, True, 'glitter', col)
            self.debris.append({'mode': 'find', 'fid': fid, 'x0': sp[0], 'y0': sp[1], 'x1': self.hud_x,
                                'y1': self.oh * 0.6, 't': 0.0, 'dur': 1.1, 'bend': 0.25 * self.oh})
        if fid in ('crown', 'heart', 'coin'):
            self.power_banner(tr(name).upper() + "!", tr("+{} pkt", self.fmt(pts)), 3, col)

    def mine_check(self):
        """Po turze: przebite dno - nowy poziom; malo skaly na planszy - przesuniecie w glab."""
        if self.depth + N - 6 >= self.mine_bottom and not any(BEDROCK in row for row in self.rock):
            self.level += 1                              # dno przebite!
            self.mine_bottom += self.mine_target(self.level) - 2
            self.moves_left += 12
            self.moves_max = max(self.moves_max, self.moves_left)
            self.power_banner(tr("DNO PRZEBITE!"), tr("POZIOM {}", self.level) + "  ·  " + tr("+12 ruchów"), 3,
                              (255, 140, 70))
            self.sfx.play('level')
            self.barrage(6, front=True)
            self.shake = max(self.shake, 0.8)
        upper = sum(1 for r in range(6) for c in range(N) if self.rock[r][c])
        if upper <= 4:                                   # gorne warstwy prawie rozkopane - schodzimy glebiej
            self.mine_shift(2)
            return True
        return False

    def mine_shift(self, k):
        """Plansza przesuwa sie o k rzedow w gore (gorne kamienie odlatuja), od dolu dochodzi nowa skala."""
        g = self.grid
        for r in range(k):
            for c in range(N):
                gem = g[r][c]
                if gem:
                    self.particles.append(Particle(self.wx(c), self.wx(r), GEM_Z, random.uniform(-1, 1), -2.0, 3.0, 1.2,
                                                   1.0, GEM_UI[gem.kind], 'gem', grav=6, kind=gem.kind))
        dmg = self.__dict__.get('rock_dmg', {})
        for r in range(N - k):
            g[r] = g[r + k]
            self.rock[r] = self.rock[r + k]
            self.rock_vis[r] = self.rock_vis[r + k]
        self.rock_find = {(r - k, c): f for (r, c), f in self.rock_find.items() if r >= k}
        self.rock_dmg = {(r - k, c): v for (r, c), v in dmg.items() if r >= k}
        for r in range(N - k, N):
            g[r] = [None] * N
            self.rock[r] = [0] * N
            self.rock_vis[r] = [1.0] * N
        for r in range(N):
            for c in range(N):
                if g[r][c]:
                    g[r][c].y = float(r)
        self.depth += k
        top_k = self.stratum_at(self.depth + 1)
        if top_k != self.__dict__.get('last_stratum', 1) and top_k > self.__dict__.get('last_stratum', 1):
            self.last_stratum = top_k
            st = STRATA[top_k - 1]
            self.power_banner(tr(st[1]).upper(), tr("twardsza warstwa: {} uderzenia", st[2]) if st[2] > 1 else "",
                              2, st[3])
        for r in range(N - k, N):
            d = self.depth + r - 5
            self.mine_row(r, d)
            if d == self.mine_bottom:
                self.power_banner(tr("DNO!"), tr("Przebij się, aby zejść niżej"), 2, (255, 120, 60))
        self.moves_left += 4
        self.mine_scroll = float(k)
        self.sfx.play('whoosh', 0.6)
        self.sfx.play('crack', 0.5)
        self.shake = max(self.shake, 0.5)
        self.phase = 'scroll'

    def update_rock_vis(self, dt):
        k = min(1.0, dt * 5)
        for r in range(N):
            row, vr = self.rock[r], self.rock_vis[r]
            for c in range(N):
                tgt = 1.0 if row[c] else 0.0
                if vr[c] != tgt:
                    vr[c] += (tgt - vr[c]) * k
                    if abs(vr[c] - tgt) < 0.01:
                        vr[c] = tgt

    def update_scroll(self, dt):
        self.mine_scroll = max(0.0, self.mine_scroll - dt * 3.5)
        if self.mine_scroll <= 0:
            self.collapse()
            self.phase, self.settled = 'fall', False

    def scroll_y(self):
        return self.mine_scroll if self.mode == 'mine' else 0.0

    def draw_rocks(self):
        """Teren kopalni jako jedna pofaldowana bryla: siatka wysokosci (2x2 na pole), wzgorki z szumu, zbocza
        opadajace do wykopanych dziur, cieniowanie od swiatla, plynne przenikanie materialow; pod spodem urwisko."""
        if self.mode != 'mine' or self.ruin:
            return
        t, cam = self.t, self.cam
        sy = self.scroll_y()
        S = 3
        M = N * S + 1
        vis = self.rock_vis
        rock = self.rock
        H = 0.62
        depth = self.depth
        # obecnosc i wysokosc w wierzcholkach
        pres = [[0.0] * M for _ in range(M)]
        bed = [[0.0] * M for _ in range(M)]
        for j in range(M):
            rows = [(j - 1) // S] if j % S else [j // S - 1, j // S]
            rows = [r for r in rows if 0 <= r < N]
            for i in range(M):
                cols = [(i - 1) // S] if i % S else [i // S - 1, i // S]
                cols = [c for c in cols if 0 <= c < N]
                tot = sum(vis[r][c] for r in rows for c in cols)
                n = len(rows) * len(cols)
                pres[j][i] = tot / n if n else 0.0
                bed[j][i] = sum(1 for r in rows for c in cols if rock[r][c] == BEDROCK) / n if n else 0.0
        hgt = [[0.0] * M for _ in range(M)]
        for j in range(M):
            ya = depth + j / S - 0.5 - 5
            for i in range(M):
                pv = pres[j][i]
                if pv <= 0.001:
                    continue
                x = i / S
                bump = 0.5 + 0.5 * math.sin(x * 1.9 + ya * 1.3) * math.cos(x * 0.7 - ya * 2.1)
                bump2 = 0.5 + 0.5 * math.sin(x * 4.3 - ya * 3.7 + 1.1)
                sm = pv * pv * (3 - 2 * pv)
                bump3 = 0.5 + 0.5 * math.sin(x * 7.1 + ya * 5.3) * math.sin(x * 5.7 - ya * 6.1)
                hgt[j][i] = H * sm * (0.5 + 0.55 * bump + 0.25 * bump2 + 0.12 * bump3)
        L = (-0.62, -0.62, 0.48)                         # swiatlo z boku - wyrazny relief
        proj = [[None] * M for _ in range(M)]
        shade = [[1.0] * M for _ in range(M)]
        mat = [[None] * M for _ in range(M)]
        for j in range(M):
            for i in range(M):
                if pres[j][i] <= 0.001 and all(pres[jj][ii] <= 0.001 for jj in (max(0, j - 1), min(M - 1, j + 1))
                                               for ii in (max(0, i - 1), min(M - 1, i + 1))):
                    continue
                x, y = -4.0 + i / S, -4.0 + j / S + sy
                proj[j][i] = cam.project(x, y, hgt[j][i])
                dx = (hgt[j][min(M - 1, i + 1)] - hgt[j][max(0, i - 1)]) * S / 2 * 2.2
                dy = (hgt[min(M - 1, j + 1)][i] - hgt[max(0, j - 1)][i]) * S / 2 * 2.2
                nl = math.sqrt(dx * dx + dy * dy + 1)
                lam = (-dx * L[0] - dy * L[1] + L[2]) / nl
                ao = 0.55 + 0.45 * min(1.0, hgt[j][i] / (H * 0.7))      # doliny ciemniejsze
                shade[j][i] = max(0.22, min(1.3, (0.25 + 1.05 * lam) * ao))
                ya = depth + j / S - 0.5 - 5
                mat[j][i] = self.strata_weights(i / S - 0.5, ya)
        tw = self.t_white
        for j in range(M - 1):
            for i in range(M - 1):
                q = (proj[j][i], proj[j][i + 1], proj[j + 1][i + 1], proj[j + 1][i])
                if None in q:
                    continue
                pv = (pres[j][i], pres[j][i + 1], pres[j + 1][i + 1], pres[j + 1][i])
                if max(pv) <= 0.001:
                    continue
                vs = ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))
                al = [min(255, int(255 * min(1.0, p * 3))) for p in pv]          # brzeg terenu miekko znika
                ms = [mat[a][b] for a, b in vs]
                prim = ms[0][0]
                uv = tuple(((b / S) * 0.5, (a / S + depth) * 0.5) for a, b in vs)
                u0 = min(x_ for x_, _ in uv)
                v0 = min(y_ for _, y_ in uv)
                fu, fv = math.floor(u0), math.floor(v0)
                uv = [(x_ - fu, y_ - fv) for x_, y_ in uv]
                pts = [p_[:2] for p_ in q]
                sh = [shade[a][b] for a, b in vs]
                # materialy: glowny w pelni, nastepny z waga wierzcholkow (plynne przejscie)
                kinds = {prim}
                for m_ in ms:
                    if m_[2] > 0.01:
                        kinds.add(m_[1])
                for kk in sorted(kinds):
                    tex = self.t_strata[kk]
                    mods = []
                    for (k0, k1, w), shv, a_ in zip(ms, sh, al):
                        wt = (1 - w if kk == k0 else 0) + (w if kk == k1 else 0)
                        if kk == min(kinds):                 # najplytszy material to podklad, reszta na nim
                            wt = 1.0
                        c_ = min(255, int(220 * shv))
                        mods.append((c_, c_, c_, int(a_ * min(1.0, wt))))
                    if max(m[3] for m in mods) <= 2:
                        continue
                    tex.color, tex.alpha = (255, 255, 255), 255
                    tex.draw_quad(pts[0], pts[1], pts[2], pts[3], uv[0], uv[1], uv[2], uv[3], *mods)
                bw = [bed[a][b] for a, b in vs]
                if max(bw) > 0.01:                       # dno: fioletowy krysztal ze zlotymi zylami
                    k_ = 0.6 + 0.4 * math.sin(t * 2.5 + i * 0.4 + j * 0.3)
                    bt = self.t_strata[BEDROCK]
                    bt.color, bt.alpha = (255, 255, 255), 255
                    mods = [(min(255, int(230 * shv)),) * 3 + (int(255 * w_),) for shv, w_ in zip(sh, bw)]
                    bt.draw_quad(pts[0], pts[1], pts[2], pts[3], uv[0], uv[1], uv[2], uv[3], *mods)
                    gm = [(int(160 * k_ * w_),) * 3 + (255,) for w_ in bw]
                    self.t_bed_glow.draw_quad(pts[0], pts[1], pts[2], pts[3], uv[0], uv[1], uv[2], uv[3], *gm)
                lava = [1.0 if m_[0] == len(STRATA) else (m_[2] if m_[1] == len(STRATA) else 0.0) for m_ in ms]
                if max(lava) > 0.01:                     # zar magmy pulsuje
                    k_ = 0.55 + 0.45 * math.sin(t * 2.5 + i * 0.5 + j * 0.4)
                    gm = [(int(140 * k_ * lv),) * 3 + (255,) for lv in lava]
                    self.t_lava.draw_quad(pts[0], pts[1], pts[2], pts[3], uv[0], uv[1], uv[2], uv[3], *gm)
        # urwisko z przodu planszy (dolna krawedz) - ciemny przekroj warstw
        j = M - 1
        for i in range(M - 1):
            a_, b_ = proj[j][i], proj[j][i + 1]
            if a_ is None or b_ is None or hgt[j][i] + hgt[j][i + 1] <= 0.01:
                continue
            x0, x1 = -4.0 + i / S, -4.0 + (i + 1) / S
            yb = 4.0 + sy
            lo0, lo1 = cam.project(x0, yb, 0.0), cam.project(x1, yb, 0.0)
            if lo0 and lo1:
                k0 = mat[j][i][0] if mat[j][i] else 1
                tex = self.t_strata[k0]
                tex.color, tex.alpha = (255, 255, 255), 255
                tex.draw_quad(a_[:2], b_[:2], lo1[:2], lo0[:2], (0, 0), (0.25, 0), (0.25, 0.15), (0, 0.15),
                              (120, 110, 100, 255), (120, 110, 100, 255), (40, 32, 26, 255), (40, 32, 26, 255))
        # pekniecia i znaleziska na powierzchni terenu
        dmg = self.__dict__.get('rock_dmg', {})
        for r in range(N):
            for c in range(N):
                kind = rock[r][c]
                if not kind:
                    continue
                jc, ic = r * S + S // 2, c * S + S // 2
                hz = hgt[jc][ic]
                d = dmg.get((r, c), 0)
                if d:
                    corners = []
                    for (jj, ii) in ((r * S, c * S), (r * S, (c + 1) * S), ((r + 1) * S, (c + 1) * S), ((r + 1) * S, c * S)):
                        corners.append((-4.0 + ii / S, -4.0 + jj / S + sy, hgt[jj][ii] + 0.02))
                    v = ((r + c) % 4) / 4
                    a_ = int(130 + 120 * d / self.rock_hp_max(kind))
                    self.quad3(self.t_crack_dark, corners, [(15, 10, 8, a_)] * 4,
                               uv=((v, 0), (v + 0.25, 0), (v + 0.25, 1), (v, 1)))
                fid = self.rock_find.get((r, c))
                if fid:                                  # znalezisko przeswituje (wyrazniej, gdy skala peka)
                    vis_ = (0.35 + 0.65 * d / self.rock_hp_max(kind)) * vis[r][c]
                    p = cam.project(c - 3.5, r - 3.5 + sy, hz + 0.02)
                    if p:
                        fc = FIND_COL[fid]
                        tw_ = 0.5 + 0.5 * math.sin(t * 2.5 + r * 1.3 + c)
                        self.add(self.t_glow, p[0], p[1], p[2] * 0.9, fc, 90 * vis_ * (0.6 + 0.4 * tw_))
                        ftex = self.t_find[fid]
                        ftex.color, ftex.alpha = (255, 255, 255), int(255 * vis_)
                        sz = p[2] * 0.55
                        ftex.draw(dstrect=(int(p[0] - sz / 2), int(p[1] - sz / 2), int(sz), int(sz)))
                        if tw_ > 0.92:
                            self.add(self.t_star, p[0] + sz * 0.25, p[1] - sz * 0.2, sz * 0.6, (255, 255, 255), 230,
                                     t * 200)

    def nomiss_good(self):
        """Bez pomylki: trafiony ruch - seria rosnie; co 12 trafien zycie wraca; z wynikiem dochodza kolory."""
        self.streak += 1
        if self.streak % 12 == 0 and self.lives < 3:
            self.lives += 1
            self.power_banner(tr("+1 ŻYCIE!"), tr("{} ruchów bez pomyłki", self.streak), 2, (255, 110, 140))
            self.sfx.play('powerup')
            if self.nm_cracks:
                self.nm_cracks.pop()
        want = 5 + (self.score >= 3000) + (self.score >= 9000)
        if want > self.kinds:
            self.kinds = want
            self.power_banner(tr("NOWY KOLOR!"), tr("trudniej o trójki"), 2, GEM_UI[want - 1])

    def lose_life(self, cell):
        """Bez pomylki: chybiona zamiana kosztuje zycie (plansza peka)."""
        self.lives = max(0, self.lives - 1)
        self.streak = 0
        self.nm_cracks.append((random.uniform(-2.5, 2.5), random.uniform(-2.5, 2.5), random.randrange(4),
                               random.uniform(0, 360)))
        self.sfx.play('shatter', 0.5)
        x, y = self.wx(cell[1]), self.wx(cell[0])
        self.popups.append([tr("-1 życie"), x, y - 0.3, 0.0, (255, 90, 110)])
        self.do_flash(0.25, (255, 50, 70))
        self.shake = max(self.shake, 0.6)
        self.sfx.play('crack', 0.6)
        if self.lives == 1:
            self.voice.say('hurry', important=False)

    # --- zagadki: wybor ----------------------------------------------------------------------
    def puzzle_unlocked(self, i):
        done = self.progress.get('puzzle', [])
        return i == 0 or (i - 1) in done or i in done

    def draw_puzzles(self):
        """Lista zagadek: 12 kafelkow, rozwiazane ze zlota gwiazda, zablokowane z klodka."""
        u, st, t = self.u, self.screen_t, self.t
        self.screen_title(tr("ZAGADKI"), [GOLD, (255, 240, 180)])
        done = set(self.progress.get('puzzle', []))
        self.text(tr("Rozwiązane: {}/{}", len(done), len(PUZZLES)), self.ow / 2, 150 * u, 28 * u, GOLD, depth=2)
        e = ease(st / 0.7)
        pcols = 3 if self.narrow else 4
        prows = (len(PUZZLES) + pcols - 1) // pcols
        PW, PH = (1000 if self.narrow else 1300) * u, (80 + prows * 620 / 3) * u
        p = self.panel('puzzles', PW, PH)
        p.scale = min(1.0, (self.ow - 40 * u) / PW, (self.oh - 330 * u) / PH)
        p.x, p.y, p.z = self.ow / 2, 210 * u + PH * p.scale / 2, (1 - e) * 1500
        p.yaw, p.pitch = math.sin(t * 0.5) * 0.02, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        cw, ch = (PW - 100 * u) / pcols, (PH - 80 * u) / prows
        for i, (k, rows) in enumerate(PUZZLES):
            x, y = 50 * u + (i % pcols) * cw, 40 * u + (i // pcols) * ch
            sk = self.stag(i, 0.3, 0.05, 0.4)
            y += (1 - sk) * 500 * u
            ok = i in done
            unl = self.puzzle_unlocked(i)
            hov = unl and self.hot(x, y, cw - 20 * u, ch - 20 * u, lambda i=i: self.start('puzzle', i), ('puz', i))
            fill = (90, 70, 200, 240) if hov else (45, 40, 105, 230) if unl else (25, 22, 45, 220)
            self.rounded(cw - 20 * u, ch - 20 * u, fill, (255, 215, 90, 255) if ok else (255, 225, 160, 110),
                         radius=24 * u).draw(dstrect=(int(x), int(y), int(cw - 20 * u), int(ch - 20 * u)))
            cx, cy = x + (cw - 20 * u) / 2, y + (ch - 20 * u) / 2
            if not unl:
                self.t_padlock.color, self.t_padlock.alpha = (150, 150, 180), 255
                self.t_padlock.draw(dstrect=(int(cx - 40 * u), int(cy - 50 * u), int(80 * u), int(80 * u)))
                continue
            sz = 13 * u                                  # miniatura ukladu
            for r in range(N):
                for c in range(N):
                    chh = rows[r][c]
                    if chh != '.':
                        self.draw_gem_px(int(chh), cx - 4 * sz + c * sz + sz / 2 - 60 * u, cy - 5 * sz + r * sz,
                                         sz * 1.1, 0.0)
            self.text(str(i + 1), cx + 75 * u, cy - 30 * u, 54 * u, GOLD if ok else (255, 255, 255), depth=4)
            self.text(tr("ruchy: {}", k), cx + 75 * u, cy + 25 * u, 21 * u, (200, 200, 240))
            if ok:
                self.add(self.t_star, x + cw - 50 * u, y + 25 * u, 50 * u, GOLD, 255, t * 40 + i * 20)
        p.end()
        p.show()
        self.back_panel('puzback')

    # --- pojedynek z komputerem ------------------------------------------------------------
    def cpu_eval(self, a, b):
        """Ocena ruchu komputera: zbite kamienie, powstale moce, kamienie specjalne, nizej = wiecej kaskad."""
        G = self.grid
        G[a[0]][a[1]], G[b[0]][b[1]] = G[b[0]][b[1]], G[a[0]][a[1]]
        runs = self.find_runs()
        G[a[0]][a[1]], G[b[0]][b[1]] = G[b[0]][b[1]], G[a[0]][a[1]]
        n = sum(len(c) for c, h, k in runs)
        big = sum(1 for c, h, k in runs if len(c) >= 4)
        sp = (G[a[0]][a[1]].special is not None) + (G[b[0]][b[1]].special is not None)
        return n + 4 * big + 3 * sp + 0.12 * max(a[0], b[0])

    def cpu_pick(self):
        moves = self.find_moves()
        if not moves:
            return None
        lvl = self.settings['difficulty']
        if lvl == 'easy':                                # latwy: czesto przypadkowy ruch
            if random.random() < 0.6:
                return random.choice(moves)
            return max(moves, key=lambda m: self.cpu_eval(*m) + random.uniform(0, 3))
        if lvl == 'normal':
            return max(moves, key=lambda m: self.cpu_eval(*m) + random.uniform(0, 1.5))
        return max(moves, key=lambda m: self.cpu_eval(*m) + random.uniform(0, 0.3))

    def cpu_think(self, dt):
        """Komputer 'mysli' chwile, podswietla wybrane kamienie i wykonuje zamiane."""
        vs = self.demo_ai if self.demo_on else self.vs
        vs['think'] += dt
        if vs['pick'] is None and vs['think'] > 0.35:
            vs['pick'] = self.cpu_pick()
            if vs['pick'] is None:
                vs['think'] = 0.0
                return
            self.sfx.play('select', 0.5)
        if vs['pick'] and vs['think'] > 1.0:
            a, b = vs['pick']
            vs['pick'], vs['think'] = None, 0.0
            self.try_swap(a, b)

    def draw_cpu_cursor(self):
        """Wskaznik komputera nad wybranymi kamieniami."""
        if self.demo_on or not (self.cpu_turn() and self.phase == 'input' and self.vs['pick']):
            return
        k = min(1.0, (self.vs['think'] - 0.35) / 0.3)
        for (r, c) in self.vs['pick']:
            self.flat(self.t_select, self.wx(c), self.wx(r), 0.04, 1.15, (255, 110, 110), 255 * k)
            self.bill(self.t_glow, self.wx(c), self.wx(r), 1.0, 1.4, (255, 90, 90), 140 * k)

    def blitz_finish(self):
        """Koniec blitzu: pozostale moce nie wybuchaja juz w nieskonczonosc - kazda daje premie i krotki blysk."""
        left = self.specials_left()
        bonus = 0
        for i, (r, c) in enumerate(left):
            bonus += 300
            x, y = self.wx(c), self.wx(r)
            self.boom(x, y, 0.6, 2.2, 0.5, SPECIAL_COLS.get(self.grid[r][c].special, GOLD), wait=i * 0.03)
            self.popups.append(["+300", x, y - 0.3, 0.0, GOLD])
        if bonus:
            self.score += bonus
            self.power_banner(tr("PREMIA ZA MOCE"), "+" + self.fmt(bonus), 2, GOLD)
        self.end_game('time')

    # --- tla i dodatki nowych trybow --------------------------------------------------------
    def draw_mode_world(self):
        """Wlasne tlo trybu: podziemie kopalni, zachod slonca za wieza, tunel blitzu, bicie serca."""
        r, ow, oh, t = self.r, self.ow, self.oh, self.t
        m = self.mode
        if m == 'mine':                                  # podziemie: ciemna skala, pochodnie, pyl
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            r.draw_color = (18, 10, 6, 215)
            r.fill_rect((0, 0, ow, oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
            self.t_rock.color, self.t_rock.alpha = (70, 50, 38), 255
            tile = oh * 0.34
            off = (self.depth * 0.5 + (self.mine_scroll if self.mode == 'mine' else 0)) * tile * 0.25
            for i in range(int(ow / tile) + 2):
                for j in range(int(oh / tile) + 3):
                    v = (i * 3 + j * 5) % 4
                    self.t_rock.draw(srcrect=(v * 128, 0, 128, 128),
                                     dstrect=(int(i * tile - tile * 0.3), int(j * tile - off % tile - tile * 0.5),
                                              int(tile + 2), int(tile + 2)))
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            r.draw_color = (0, 0, 0, 120)
            r.fill_rect((0, 0, ow, oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
            for tx in (self.region[0] - oh * 0.06, self.region[2] + oh * 0.02):       # pochodnie
                fl = 0.8 + 0.2 * math.sin(t * 13 + tx) + 0.1 * math.sin(t * 31)
                ty = oh * 0.3
                self.add(self.t_glow, tx, ty, oh * 0.9 * fl, (255, 140, 50), 120)
                self.add(self.t_glow, tx, ty, oh * 0.2 * fl, (255, 200, 120), 230)
                self.add(self.t_fire, tx, ty - oh * 0.03, oh * 0.12 * fl, (255, 160, 60), 255, t * 60)
                self.t_white.color, self.t_white.alpha = (60, 40, 25), 255
                self.t_white.draw(dstrect=(int(tx - oh * 0.006), int(ty), int(oh * 0.012), int(oh * 0.09)))
            for i in range(14):                          # pyl w swietle pochodni
                hx = (i * 0.137 + t * 0.01 * (1 + i % 3)) % 1.0
                hy = (i * 0.311 + t * 0.03 * (1 + i % 2)) % 1.0
                self.add(self.t_glow, hx * ow, hy * oh, oh * 0.012, (255, 190, 120), 140)
        elif m == 'tower':                               # zachod slonca, chmury, odlegle szczyty
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            for i in range(12):
                k = i / 11
                col = (int(40 + 200 * k), int(30 + 90 * k * k), int(90 - 30 * k), 150)
                r.draw_color = col
                r.fill_rect((0, int(oh * k * 0.9), ow, int(oh * 0.09) + 2))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
            self.add(self.t_glow, ow * 0.5, oh * 0.82, oh * 1.6, (255, 150, 70), 200)
            self.add(self.t_glow, ow * 0.5, oh * 0.8, oh * 0.35, (255, 230, 170), 255)
            self.t_mount2.color, self.t_mount2.alpha = (80, 40, 90), 255
            self.t_mount2.draw(dstrect=(int(-ow * 0.05), int(oh * 0.62), int(ow * 1.1), int(oh * 0.3)))
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            r.draw_color = (80, 40, 90, 255)
            r.fill_rect((0, int(oh * 0.92) - 1, ow, oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
            for i in range(7):                           # chmury plyna
                cx_ = ((i * 0.23 + t * 0.008 * (1 + i % 3)) % 1.3 - 0.15) * ow
                self.add(self.t_smoke, cx_, oh * (0.12 + 0.07 * (i % 4)), oh * (0.35 + 0.1 * (i % 3)),
                         (255, 190, 170), 70, t * 2 + i * 40)
        elif m == 'blitz':                               # tunel nadprzestrzeni i blyski tempa
            self.draw_world(5, 1.0, 1.0 + 0.15 * (self.bz_combo - 1))
            if self.time_left < 10:
                k = 0.5 + 0.5 * math.sin(t * 8)
                r.draw_blend_mode = pygame.BLENDMODE_BLEND
                r.draw_color = (120, 0, 20, int(50 + 40 * k))
                r.fill_rect((0, 0, ow, oh))
                r.draw_blend_mode = pygame.BLENDMODE_NONE
        elif m == 'nomiss':                              # bicie serca: czerwona poswiata na brzegach
            rate = {3: 1.1, 2: 1.6, 1: 2.4}.get(self.lives, 1.1)
            ph = (t * rate) % 1.0
            beat = max(math.exp(-((ph - 0.05) / 0.05) ** 2), 0.7 * math.exp(-((ph - 0.22) / 0.05) ** 2))
            for cx_, cy_ in ((0, 0), (ow, 0), (0, oh), (ow, oh), (ow / 2, oh + oh * 0.3), (ow / 2, -oh * 0.3)):
                self.add(self.t_glow, cx_, cy_, oh * (1.1 + 0.2 * beat), (220, 20, 60), 90 + 120 * beat)

    def draw_mode_board(self):
        """Dodatki na planszy: podglad nastepnego rzedu wiezy, odliczanie blitzu, pekniecia bez pomylki."""
        m, t, cam, u = self.mode, self.t, self.cam, self.u
        if m == 'tower' and self.phase not in ('over', 'over_anim') and not self.ruin:
            iv = self.tower_interval()
            k = min(1.0, self.tower_t / iv)
            for c, kind in enumerate(self.tower_next):   # nastepny rzad unosi sie nad plansza
                p = cam.project(c - 3.5, -4.0 - 0.75 + 0.15 * math.sin(t * 2 + c), GEM_Z + 0.8)
                if p:
                    self.draw_gem_px(kind, p[0], p[1], GEM_SIZE * p[2] * 0.7, t * 0.2 + c * 0.1, 90 + 140 * k)
            a = cam.project(-4.3, -4.45, 0.3)
            b = cam.project(-4.3 + 8.6 * k, -4.45, 0.3)
            if a and b:
                self.seg(self.t_beam, a[0], a[1], b[0], b[1], 8 * u, (255, 200, 90) if k < 0.8 else (255, 90, 90), 230)
            hgt = self.tower_height()
            if hgt >= 6:                                 # czerwona linia ostrzegawcza pod szczytem
                pz = 0.5 + 0.5 * math.sin(t * (10 if hgt >= 7 else 5))
                yl = -4.0 + (N - 7)
                self.polyline3([(-4.1, yl, 0.1), (4.1, yl, 0.1)], (255, 60, 60), 120 + 120 * pz, 0.07)
                for c in range(N):
                    hc = sum(1 for r in range(N) if self.grid[r][c] is not None)
                    if hc >= 7:
                        self.flat(self.t_glow, c - 3.5, N - hc - 3.5, 0.2, 1.4, (255, 50, 50), 120 + 100 * pz)
        if m == 'blitz' and self.phase not in ('over', 'over_anim') and 0 < self.time_left <= 10:
            sec = int(math.ceil(self.time_left))         # wielkie odliczanie ostatnich sekund
            fr = self.time_left - math.floor(self.time_left)
            k = fr if fr > 0 else 1.0
            rx = (self.region[0] + self.region[2]) / 2
            self.text3d(str(sec), rx, self.oh * 0.48, (1 - k) * 600, 260 * u, [(255, 80, 80)], depth=14,
                        alpha=110 * k)
        if m == 'nomiss' and self.nm_cracks and not self.ruin:
            for x, y, v, ang in self.nm_cracks:          # plansza peka po kazdej pomylce
                self.flat(self.t_crack, x, y, 0.05, 6.5, (255, 120, 140), 200, ang)

    # --- samouczek i podpowiedzi o kamieniach specjalnych ---------------------------------
    def close_tut(self):
        if self.tut:
            seen = self.progress.setdefault('tut', [])
            if self.mode not in seen:
                seen.append(self.mode)
                self.save_progress()
            self.tut = None

    def special_tip(self, special):
        seen = self.progress.setdefault('tut_sp', [])
        if special in seen:
            return
        seen.append(special)
        self.save_progress()
        self.tips.append([special, SPECIAL_TIPS[special], 0.0])

    def draw_tutorial(self):
        """Animowana reka pokazuje pierwszy ruch, karta z zasadami trybu; podpowiedzi o nowych kamieniach."""
        u, t = self.u, self.t
        rx0, rx1 = self.region[0], self.region[2]
        cx = (rx0 + rx1) / 2
        if self.tut and self.phase == 'input' and not self.paused:
            tu = self.tut
            tu['t'] += 1 / 60
            mv = tu['move']
            if mv:
                (r0, c0), (r1, c1) = mv
                pa = self.cam.project(self.wx(c0), self.wx(r0), GEM_Z)
                pb = self.cam.project(self.wx(c1), self.wx(r1), GEM_Z)
                if pa and pb:
                    ph = (t % 1.6) / 1.6
                    k = ease_io(min(1.0, max(0.0, (ph - 0.2) / 0.5)))
                    hx, hy = pa[0] + (pb[0] - pa[0]) * k, pa[1] + (pb[1] - pa[1]) * k
                    for q in (pa, pb):
                        self.add(self.t_ring, q[0], q[1], q[2] * 1.15, (255, 230, 140), 180 + 60 * math.sin(t * 6))
                    self.strip([pa[:2], pb[:2]], 14 * u, (255, 220, 120), 160)
                    press = 1 - 0.2 * math.sin(math.pi * min(1.0, ph / 0.2)) if ph < 0.2 else 1.0
                    self.add(self.t_glow, hx, hy, pa[2] * 1.3, (255, 255, 255), 200)
                    self.rounded(pa[2] * 0.42 * press, pa[2] * 0.42 * press, (255, 255, 255, 240),
                                 (60, 40, 90, 255), radius=pa[2] * 0.21).draw(
                        dstrect=(int(hx - pa[2] * 0.21 * press), int(hy - pa[2] * 0.21 * press),
                                 int(pa[2] * 0.42 * press), int(pa[2] * 0.42 * press)))
            title, text = TUT_TEXT.get(self.mode, ("", ""))
            e = ease(tu['t'] / 0.5)
            p = self.panel('tut', 900 * u, 230 * u)
            p.scale = min(0.95 if self.portrait else 0.8, (self.ow - 30 * u) / p.w)      # prawy gorny rog
            p.x = self.ow - 15 * u - p.w * p.scale / 2 + (1 - e) * 600 * u
            p.y, p.z = (self.region[1] if self.portrait else 15 * u) + p.h * p.scale / 2, 0
            p.yaw, p.pitch = -0.08, 0.0
            p.alpha = 255 * e
            glow = 0.5 + 0.5 * math.sin(t * 3)               # karta pulsuje zlotym blaskiem, zeby byla widoczna
            self.add(self.t_glow, p.x, p.y, p.w * p.scale * 1.25, GOLD, 70 + 50 * glow)
            p.begin()
            self.card(p.w, p.h)
            self.rounded(p.w, p.h, (255, 220, 120, int(18 + 22 * glow)), (255, 225, 140, int(150 + 100 * glow)),
                         radius=46 * u).draw(dstrect=(0, 0, int(p.w), int(p.h)))
            self.add(self.t_star, 52 * u, 50 * u, 60 * u, (255, 240, 180), 230, t * 60)
            self.text(tr("JAK GRAĆ") + "  ·  " + tr(title), 90 * u, 50 * u, 38 * u, GOLD, anchor='left', depth=3,
                      maxw=p.w - 330 * u)
            fnt, lines, cur = self.font(self.qpx(27 * u)), [], ""      # opis w kilku liniach zamiast zmniejszania
            for wd in tr(text).split():
                nxt = (cur + " " + wd).strip()
                if cur and fnt.size(nxt)[0] > p.w - 310 * u:
                    lines.append(cur)
                    cur = wd
                else:
                    cur = nxt
            lines.append(cur)
            for j, ln in enumerate(lines[:3]):
                self.text(ln, 44 * u, 112 * u + j * 38 * u, 27 * u, (240, 240, 255), anchor='left', maxw=p.w - 300 * u)
            self.button(tr("Rozumiem"), p.w - 240 * u, (p.h - 84 * u) / 2, 210 * u, 84 * u, self.close_tut,
                        primary=True, px=30 * u)
            p.end()
            p.show()
        for i, (sp, text, tt) in enumerate(self.tips[:1]):      # nowy kamien specjalny
            e = ease(tt / 0.4) * (1 - ease((tt - 4.4) / 0.6))
            p = self.panel('tip', 860 * u, 140 * u)
            p.scale = min(0.62, (self.ow - 30 * u) / p.w)        # prawy gorny rog, pod "jak grac"
            p.x = self.ow - 15 * u - p.w * p.scale / 2 + (1 - e) * 600 * u
            p.y = (self.region[1] if self.portrait else 15 * u) + p.h * p.scale / 2 + \
                (230 * u * (0.95 if self.portrait else 0.8) + 12 * u if self.tut else 0)
            p.z = 0
            p.yaw, p.pitch = -0.08, 0.0
            p.alpha = 255 * e
            p.begin()
            self.card(p.w, p.h)
            col = SPECIAL_COLS[sp]
            self.add(self.t_glow, 75 * u, p.h / 2, 150 * u, col, 200)
            self.draw_gem_px(PRISM if sp == 'prism' else 0, 75 * u, p.h / 2, 80 * u, t * 0.3)
            self.text(tr("NOWY KAMIEŃ") + ": " + tr(SPECIAL_NAMES[sp]).rstrip('!'), 140 * u, 42 * u, 28 * u, col,
                      anchor='left', depth=2, maxw=p.w - 170 * u)
            self.text(tr(text), 140 * u, 95 * u, 21 * u, (225, 225, 250), anchor='left', maxw=p.w - 170 * u)
            p.end()
            p.show()

    # --- mnoznik: rosnie od x2 bez limitu, zostaje do konca gry ------------------------------
    def update_mult(self, dt):
        if self.mode not in MULT_MODES or self.finale:
            return
        g = self.mult_gem
        if g is not None:
            if g.bonus != 'mult' or not any(gg is g for row in self.grid for gg in row):
                self.mult_gem, self.mult_wait = None, 4.0          # zniknal z planszy (tasowanie, nowy etap)
                return
            self.mult_life -= dt
            if self.mult_life <= 0:                              # nie zbity na czas - przepada
                g.bonus, self.mult_gem = None, None
                self.mult_wait = MULT_DELAY(self.mult)
                r, c = int(round(g.y)), int(round(g.x))
                x, y = self.wx(c), self.wx(r)
                self.popups.append([tr("Mnożnik przepadł!"), x, y - 0.3, 0.0, (200, 170, 220)])
                self.ring(x, y, 1.6, 0.2, (150, 120, 170), 0.5)
                for _ in range(int(14 * self.fxm)):
                    a, sp = random.uniform(0, 6.28), random.uniform(0.5, 2.0)
                    self.particles.append(Particle(x, y, GEM_Z + 0.3, math.cos(a) * sp, math.sin(a) * sp, 2.0,
                                                   0.6, 0.2, (190, 160, 220), 'spark', self.t_spark, grav=-1))
                self.sfx.play('bad', 0.5)
                self.voice.say('mult_lost', 0.0, important=False)
            return
        self.mult_wait -= dt
        if self.mult_wait <= 0 and self.phase == 'input':
            free = [(r, c) for r in range(N) for c in range(N)
                    if self.grid[r][c] and not (self.grid[r][c].special or self.grid[r][c].bonus or self.grid[r][c].lock
                                                or self.grid[r][c].fly or self.grid[r][c].timer or self.frozen(r, c))]
            if not free:
                self.mult_wait = 2.0
                return
            r, c = random.choice(free)
            g = self.grid[r][c]
            g.bonus, g.flash, g.spin = 'mult', 1.0, 1.5
            self.mult_gem, self.mult_life = g, MULT_LIFE
            x, y = self.wx(c), self.wx(r)
            col = self.mult_col(self.mult + 1)
            for i in range(3):
                self.ring(x, y, 0.3, 3.5, col, 0.6, i * 0.12)
            self.light(x, y, 1.6, 1.6, tuple(v / 255 for v in col), 2)
            self.sky_strike(x, y, col)
            self.sfx.play('powerup', 0.8)

    MULT_COLS = [(255, 80, 200), (255, 140, 50), (255, 215, 40), (110, 235, 80), (50, 215, 255), (80, 130, 255),
                 (170, 90, 255), (255, 70, 110), (255, 215, 90)]

    @staticmethod
    def mult_col(m):
        return Game.MULT_COLS[max(0, m - 2) % len(Game.MULT_COLS)]

    def mult_up(self, x, y):
        self.mult += 1
        self.mult_pop_t = self.t
        self.mult_gem = None
        self.mult_wait = MULT_DELAY(self.mult)
        col = self.mult_col(self.mult)
        self.power_banner(tr("MNOŻNIK x{}!", self.mult), tr("punkty x{} do końca gry", self.mult), 3, col)
        self.shout('mult_up')
        self.sfx.play('powerup')
        self.sfx.play('hyper', 0.5)
        self.ring(x, y, 0.3, 6.0, col, 0.7)
        self.ring(x, y, 0.3, 4.0, (255, 255, 255), 0.5, 0.1)
        self.light(x, y, 2.0, 2.5, tuple(v / 255 for v in col), 2)
        self.kick(0.35)
        self.barrage(2 + self.mult // 3, front=True)
        sp = self.cam.project(x, y, GEM_Z)
        if sp:
            self.fw_burst(sp[0], sp[1], 1.0, True, 'glitter', col)
            for i in range(10):                                 # iskry lecace do licznika mnoznika
                self.debris.append({'mode': 'fly', 'x0': sp[0], 'y0': sp[1], 'x1': self.hud_x,
                                    'y1': self.oh * 0.62, 't': -i * 0.04, 'dur': 0.7,
                                    'bend': random.uniform(-0.3, 0.3) * self.oh})
        self.gstats['mult'] = max(self.gstats['mult'], self.mult)
        if self.mult >= 5:
            self.achieve('mult5')
        if self.mult >= MULT_TROPHY:
            self.achieve('mult10')
        if self.mult % 10 == 0:                          # kazda kolejna dziesiatka - wielki blysk
            self.do_flash(0.3, (255, 230, 150))

    def draw_mult_badge(self, gem, x, y, cell):
        """Kamien z mnoznikiem: duza plakietka x3 i licznik czasu (kropki wokol kamienia gasna)."""
        m = self.mult + 1
        col = self.mult_col(m)
        left = max(0.0, self.mult_life / MULT_LIFE)
        hurry = self.mult_life < 3
        blink = 0.5 + 0.5 * math.sin(self.t * (22 if hurry else 7))
        n = 16
        lit = left * n
        for i in range(n):
            a = -math.pi / 2 + i * 2 * math.pi / n
            px, py = x + math.cos(a) * cell * 0.56, y + math.sin(a) * cell * 0.56
            k = max(0.0, min(1.0, lit - i))
            if k > 0:
                self.add(self.t_glow, px, py, cell * 0.34, col if not hurry else (255, 70, 70), 255 * k)
                self.add(self.t_glow, px, py, cell * 0.14, (255, 255, 255), 255 * k)
            else:
                self.add(self.t_glow, px, py, cell * 0.12, (60, 50, 80), 200)
        sc = 1 + 0.12 * blink                            # plakietka xN w rogu - kamien pozostaje widoczny
        bw, bh = cell * 0.56, cell * 0.38
        bx_, by_ = x + cell * 0.3, y - cell * 0.3
        self.add(self.t_rays, bx_, by_, cell * 1.0 * sc, (255, 255, 255), 90 + 80 * blink, -self.t * 90)
        self.add(self.t_glow, bx_, by_, cell * 0.9 * sc, col, 230)
        d = self.rounded(bw, bh, col + (255,), (255, 255, 255, 255), radius=int(bh * 0.45))
        d.draw(dstrect=(int(bx_ - bw * sc / 2), int(by_ - bh * sc / 2), int(bw * sc), int(bh * sc)))
        self.text(f"x{m}", bx_, by_, cell * 0.3 * sc, (255, 255, 255), depth=2, maxw=bw * 0.9 * sc)
        self.add(self.t_star, bx_ + bw * 0.45 * sc, by_ - bh * 0.4 * sc, cell * 0.3, (255, 255, 255), 220 * blink,
                 self.t * 120)

    # --- moce: ostatnie wybuchy i przenoszenie na nowa plansze ------------------------------
    def out_of_play(self):
        return ((self.mode in MOVE_MODES and self.moves_left <= 0)
                or (self.mode in TIME_MODES and self.time_left <= 0))

    def specials_left(self):
        return [(r, c) for r in range(N) for c in range(N) if self.grid[r][c] and self.grid[r][c].special]

    def start_finale(self):
        """Gracz nie moze juz nic zrobic - kolejne aktywne kamienie wybuchaja jeden po drugim."""
        if not self.finale:
            self.finale = True
            self.sel = self.hint = self.target_power = None
            self.power_banner(tr("OSTATNIE WYBUCHY!"), tr("już nic nie możesz zrobić"), 3, (255, 120, 90))
            self.sfx.play('charge')
            self.timer = 0.9
        else:
            self.timer = 0.45
        cell = self.rng.choice(self.specials_left())
        self.finale_cell = cell
        gem = self.grid[cell[0]][cell[1]]
        gem.flash, gem.spin = 1.0, 1.5
        x, y = self.wx(cell[1]), self.wx(cell[0])
        self.ring(x, y, 2.2, 0.3, GEM_UI[gem.kind] if gem.kind < KINDS else (255, 255, 255), self.timer)
        self.light(x, y, 1.0, 1.2, (1, 1, 1), 2)
        self.phase = 'finale'

    def finale_blast(self):
        r, c = self.finale_cell
        gem = self.grid[r][c]
        self.cascade = 1
        if gem is None or not gem.special:
            self.end_turn()
            return
        if gem.special == 'prism':                       # diament - lancuch piorunow po najliczniejszym kolorze
            counts = [0] * KINDS
            for row in self.grid:
                for gg in row:
                    if gg and gg.kind < KINDS:
                        counts[gg.kind] += 1
            k = counts.index(max(counts))
            clear = {(i, j) for i in range(N) for j in range(N) if self.grid[i][j] and self.grid[i][j].kind == k}
            gem.special = None
            self.start_chain((r, c), clear | {(r, c)}, k)
        else:
            self.apply_clear({(r, c)}, {})

    def place_carry(self):
        """Moce z poprzedniej planszy trafiaja w losowe miejsca nowej (kolor zostaje, jesli nie tworzy ukladu)."""
        carry, self.carry = self.carry, []
        free = [(r, c) for r in range(N) for c in range(N) if self.grid[r][c] and not self.grid[r][c].special]
        self.rng.shuffle(free)
        for kind, special in carry:
            if not free:
                break
            r, c = free.pop()
            g = self.grid[r][c]
            old = g.kind
            g.kind, g.special, g.flash = kind, special, 1.0
            if special != 'prism' and self.match_at(r, c):
                g.kind = old                             # w swoim kolorze od razu by sie zbil - bierze kolor pola

    # --- diament: lancuch piorunow -------------------------------------------------------
    def start_chain(self, src, clear, kind):
        """Diament laduje sie pradem, a piorun przeskakuje po kolei miedzy kamieniami jego koloru i wysadza kazdy."""
        self.sfx.play('prism')
        self.sfx.play('charge', 0.8)
        self.shout('rainbow')
        self.kick(0.3)
        sp = self.cam.project(self.wx(src[1]), self.wx(src[0]), GEM_Z)
        if sp:
            self.wave(sp[0], sp[1], 0.6, STORM_COL)
        self.do_flash(0.25, (200, 210, 255))
        self.energy += 1.5
        left, order, cur = set(clear) - {src}, [], src
        while left:                                      # trasa: zawsze do najblizszego jeszcze nietrafionego
            cur = min(left, key=lambda c: (c[0] - cur[0]) ** 2 + (c[1] - cur[1]) ** 2 + random.random() * 0.1)
            order.append(cur)
            left.discard(cur)
        hits, t = [], 0.45                               # najpierw chwila ladowania, potem coraz szybsze skoki
        for i in range(len(order)):
            t += max(0.045, 0.15 * 0.86 ** i)
            hits.append(t)
        mix_ = lambda a, b, k: tuple(int(x + (y - x) * k) for x, y in zip(a, b))
        col = mix_(GEM_UI[kind], (210, 225, 255), 0.2) if kind < KINDS else STORM_COL
        if len(order) >= 12:
            self.achieve('chain12')
        self.power_banner(tr("ŁAŃCUCH PIORUNÓW!"), tr("{} kamieni", len(order)), 2, col)
        self.chain = {'src': src, 'order': order, 'hits': hits, 'n': 0, 't': 0.0, 'clear': clear,
                      'dead': set(), 'col': col, 'end': (hits[-1] if hits else 0.45) + 0.35, 'boom': False}
        self.phase = 'chain'

    def update_chain(self, dt):
        ch = self.chain
        ch['t'] += dt
        g = self.grid
        while ch['n'] < len(ch['order']) and ch['t'] >= ch['hits'][ch['n']]:
            r, c = ch['order'][ch['n']]
            ch['n'] += 1
            gem = g[r][c]
            x, y = self.wx(c), self.wx(r)
            self.sfx.play('zap', 0.55)
            if ch['n'] % 2:
                self.sfx.play('crack', 0.35)
            self.light(x, y, 1.6, 1.4, tuple(v / 255 for v in ch['col']), 4)
            self.ring(x, y, 0.2, 1.8, ch['col'], 0.35)
            self.boom(x, y, GEM_Z, 1.2, 0.3, (255, 255, 255))
            self.shake = max(self.shake, 0.18)
            if gem is None:
                continue
            if gem.lock or gem.special:                  # lancuch peka / moc odpala sie dopiero na koncu
                gem.flash = 1.0
            else:
                self.kill_gem(gem, r, c)
                ch['dead'].add((r, c))
        if not ch['boom'] and ch['n'] >= len(ch['order']) and ch['t'] >= ch['end'] - 0.12:
            ch['boom'] = True                            # diament wybucha na koniec
            r, c = ch['src']
            x, y = self.wx(c), self.wx(r)
            self.sfx.play('thunder', 0.7)
            self.hitstop(0.06)
            self.kick(0.5)
            self.shake = max(self.shake, 0.5)
            self.do_flash(0.3, (220, 220, 255))
            for i in range(3):
                self.ring(x, y, 0.4, 6.5, rainbow_col(i / 3), 0.6, i * 0.08)
            self.light(x, y, 2.0, 3.0, (0.8, 0.85, 1.0), 2.5)
        if ch['t'] >= ch['end']:
            self.apply_clear(set(ch['clear']), {})
            self.chain = None

    def draw_chain(self):
        ch = self.chain
        if not ch:
            return
        t, cam, col = ch['t'], self.cam, ch['col']
        nodes = [ch['src']] + ch['order']
        pp = []
        for r, c in nodes:
            gem = self.grid[r][c]
            q = cam.project(self.wx(c), self.wx(r), GEM_Z + (gem.z if gem else 0))
            pp.append(q)
        sq = pp[0]
        if sq is None:
            return
        cell = sq[2]
        w = max(4.0, cell * 0.11)
        fade = 1.0 - max(0.0, (t - (ch['end'] - 0.12)) / 0.12)
        # diament naelektryzowany
        src = self.grid[ch['src'][0]][ch['src'][1]]
        if src:
            ch_k = min(1.0, t / 0.4)
            self.add(self.t_glow, sq[0], sq[1], cell * (2.0 + 0.8 * ch_k), col, 200 * fade)
            self.charged_fx(src, sq[0], sq[1], cell * (0.9 + 0.5 * ch_k), col)
        # cele namierzone - pulsuja, czekajac na piorun
        for i in range(ch['n'], len(ch['order'])):
            q = pp[i + 1]
            if q:
                k = 0.5 + 0.5 * math.sin(t * 14 + i)
                self.add(self.t_glow, q[0], q[1], q[2] * (1.3 + 0.3 * k), col, 90 + 70 * k)
                self.add(self.t_ring, q[0], q[1], q[2] * (1.1 - 0.15 * k), col, 120 * min(1.0, t * 3), t * 200 + i * 40)
        # przebyte odcinki - migotaja jak prawdziwe wyladowanie
        fr = int(t * 30)
        for i in range(ch['n']):
            a, b = pp[i], pp[i + 1]
            if a is None or b is None:
                continue
            age = t - ch['hits'][i]
            rng = random.Random(fr * 101 + i * 7)
            al = (255 if age < 0.12 else max(70.0, 255 - (age - 0.12) * 420)) * (0.7 + 0.3 * rng.random())
            if ch['boom']:                               # finalny rozblysk calej sieci
                al = 255 * fade
            al *= fade
            pts = self.bolt_path(a[:2], b[:2], 4, 0.16, rng)
            self.bolt_draw(pts, w * (1.3 if age < 0.12 else 1.0), col, al)
            if rng.random() < 0.6:                       # odgalezienie
                k = rng.randrange(len(pts) // 4, len(pts) * 3 // 4)
                q0 = pts[k]
                ang = math.atan2(b[1] - a[1], b[0] - a[0]) + rng.choice((-1, 1)) * rng.uniform(0.5, 1.2)
                ln = cell * rng.uniform(0.3, 0.7)
                self.bolt_draw(self.bolt_path(q0, (q0[0] + math.cos(ang) * ln, q0[1] + math.sin(ang) * ln), 3, 0.3, rng),
                               w * 0.55, col, al * 0.75, taper=0.8)
            if age < 0.25:                               # trafienie
                k = 1 - age / 0.25
                self.add(self.t_glow, b[0], b[1], b[2] * 2.2 * (1 + 0.5 * (1 - k)), col, 255 * k)
                self.add(self.t_star, b[0], b[1], b[2] * 1.6 * k, (255, 255, 255), 255 * k, t * 500 + i * 30)
        # glowa pioruna w drodze do nastepnego celu
        i = ch['n']
        if i < len(ch['order']) and pp[i] and pp[i + 1]:
            t0 = ch['hits'][i - 1] if i else ch['hits'][0] - 0.15
            f = (t - t0) / max(1e-3, ch['hits'][i] - t0)
            if 0 < f < 1:
                a, b = pp[i], pp[i + 1]
                pts = self.bolt_path(a[:2], b[:2], 4, 0.16, random.Random(fr * 101 + i * 7))
                m = max(1, int(f * (len(pts) - 1)))
                head = pts[:m + 1]
                self.bolt_draw(head, w * 1.2, col, 255)
                hx, hy = head[-1]
                self.add(self.t_glow, hx, hy, cell * 1.0, col, 255)
                self.add(self.t_star, hx, hy, cell * 0.8, (255, 255, 255), 255, t * 700)

    # --- przejscia miedzy etapami ---------------------------------------------------------
    def flip_delay(self, r, c):
        st = getattr(self, 'flip_style', 'center')
        if st == 'rows':
            return (N - 1 - r) * 0.75
        if st == 'diag':
            return (r + c) * 0.4
        if st == 'spiral':
            return (math.atan2(r - HC, c - HC) % (2 * math.pi)) * 0.9 + math.hypot(r - HC, c - HC) * 0.2
        if st == 'random':
            return ((r * 37 + c * 61) % 23) / 23 * 5.5
        return math.hypot(r - HC, c - HC)

    def transition_fx(self, style):
        """Efekty towarzyszace wybranemu przejsciu."""
        if style == 'vortex':
            self.sfx.play('charge')
            for i in range(4):
                self.ring(0, 0, 4.5 - i, 0.2, rainbow_col(i * 0.25), 1.0, delay=i * 0.15)
            self.light(0, 0, 3.0, 3.0, (0.7, 0.5, 1.0), 1.2)
        elif style == 'explode':
            self.sfx.play('mega')
            self.shake = max(self.shake, 1.2)
            self.kick(0.6)
            for i in range(3):
                self.ring(0, 0, 0.5, 9.0, (255, 200, 120), 0.8, delay=i * 0.18)
        elif style == 'rain':
            self.sfx.play('shatter', 0.7)
        elif style == 'warp':
            self.sfx.play('riser')
            if not self.boss:
                self.do_flash(0.3, (200, 220, 255))
            self.warp_goal = 1.6
        elif style == 'shatter':
            self.shatter_cd = 0.0
            sp = self.cam.project(0, 0, 0)
            if sp:
                self.request_shatter(sp[0], sp[1])

    # --- swiaty w tle (inny na kazdy etap) ------------------------------------
    def draw_ice_world(self):
        """Lodowa kraina za plansza: granatowe niebo, ksiezyc, zorza, dwa pasma osniezonych gor,
        wirujace platki lodu i szron osiadajacy na brzegach ekranu."""
        r, ow, oh, t = self.r, self.ow, self.oh, self.t
        mx, my = self.mouse if self.mouse[0] >= 0 else (ow / 2, oh / 2)
        px_, py_ = (ow / 2 - mx) * 0.02, (oh / 2 - my) * 0.02
        r.draw_blend_mode = pygame.BLENDMODE_BLEND
        r.draw_color = (4, 14, 40, 200)
        r.fill_rect((0, 0, ow, oh))
        r.draw_blend_mode = pygame.BLENDMODE_NONE
        self.add(self.t_glow, ow * 0.5, oh * 0.15, oh * 1.8, (40, 90, 170), 160)
        mxp, myp = ow * 0.78 + px_ * 0.5, oh * 0.2 + py_ * 0.5    # ksiezyc
        self.add(self.t_glow, mxp, myp, oh * 0.45, (150, 200, 255), 150)
        self.add(self.t_glow, mxp, myp, oh * 0.13, (235, 245, 255), 255)
        self.add(self.t_glow, mxp, myp, oh * 0.09, (255, 255, 255), 255)
        self.draw_world(4, 0.9, 1.0)                      # zorza polarna
        for tex, base, hgt, col, k in ((self.t_mount2, 0.5, 0.42, (70, 110, 170), 0.6),
                                       (self.t_mount, 0.64, 0.4, (28, 52, 95), 1.0)):
            y0 = oh * base + py_ * k
            w_ = ow * 1.15
            tex.color, tex.alpha = col, 255
            tex.draw(dstrect=(int(-ow * 0.075 + px_ * k), int(y0), int(w_), int(oh * hgt)))
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            r.draw_color = col[:3] + (255,)
            r.fill_rect((0, int(y0 + oh * hgt) - 1, ow, oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
        self.add(self.t_smoke, ow * 0.3 + math.sin(t * 0.1) * ow * 0.1, oh * 0.78, oh * 1.2, (150, 190, 240), 50,
                 t * 2)                                    # mgla w dolinie
        self.add(self.t_smoke, ow * 0.75 - math.sin(t * 0.13) * ow * 0.1, oh * 0.82, oh * 1.1, (150, 190, 240), 45,
                 -t * 3)
        for i in range(9):                                # wielkie platki lodu wirujace w tle
            hsh = (i * 0.618) % 1
            depth = 0.4 + 0.6 * ((i * 0.37) % 1)
            fx = ((hsh + t * 0.012 * depth) % 1.2 - 0.1) * ow + px_ * depth
            fy = ((i * 0.29 + t * 0.02 * depth) % 1.2 - 0.1) * oh + math.sin(t * 0.5 + i) * oh * 0.02
            sz = oh * 0.05 * depth
            self.add(self.t_glow, fx, fy, sz * 2.4, (140, 200, 255), 60 * depth)
            self.add(self.t_flake, fx, fy, sz, (200, 230, 255), 170 * depth, t * 20 * (1 if i % 2 else -1) + i * 40)
        br = 0.85 + 0.15 * math.sin(t * 0.6)              # szron na brzegach ekranu
        if self.ice:
            br += 0.25 * max(self.ice) / N                 # im wiecej lodu, tym gestszy szron
        self.t_frost.color, self.t_frost.alpha = (220, 240, 255), int(min(255, 200 * br))
        self.t_frost.draw(dstrect=(0, 0, ow, oh))

    def draw_world(self, i, a, zoom):
        """Swiat za plansza: galaktyka, czarna dziura, krysztalowa jaskinia, neonowe miasto, zorza, tunel.
        zoom > 1 - swiat mija kamere, zoom < 1 - nadlatuje z glebi."""
        if a <= 0.01:
            return
        i %= 6
        ow, oh, t, pk = self.ow, self.oh, self.t, self.pulse
        acc = THEMES[i][2]
        cx = (self.region[0] + self.region[2]) / 2 if self.screen == 'game' else ow / 2
        cy = oh * 0.45
        mx, my = self.mouse if self.mouse[0] >= 0 else (ow / 2, oh / 2)
        cx += (ow / 2 - mx) * 0.03                       # paralaksa za kursorem
        cy += (oh / 2 - my) * 0.03
        S = oh * zoom
        if i == 0:                                       # galaktyka spiralna: tlo + tysiac gwiazd w 3D
            self.add(self.t_galaxy, cx, cy, S * 1.9, acc, 120 * a, t * 2.5)
            self.add(self.t_galaxy, cx, cy, S * 1.25, (255, 240, 255), 90 * a, t * 2.5 + 25)
            self.draw_galaxy3d(cx, cy, S, a)
            self.add(self.t_glow, cx, cy, S * 0.35 * (1 + 0.25 * pk), (255, 230, 255), 200 * a)
        elif i == 1:                                     # czarna dziura z dyskiem akrecyjnym
            R = S * (0.85 if self.screen == 'game' else 0.42)      # w grze wieksza - widac ja zza planszy
            ang = t * 0.35
            pts = []
            for u_, v_ in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                x_ = u_ * math.cos(ang) - v_ * math.sin(ang)
                y_ = u_ * math.sin(ang) + v_ * math.cos(ang)
                xx, yy = x_ * R * 1.25, y_ * R * 0.32
                pts.append((cx + xx * 0.97 - yy * 0.24, cy + xx * 0.24 + yy * 0.97))
            self.t_disk.color, self.t_disk.alpha = (255, 150, 70), int(255 * a)
            self.t_disk.draw_quad(*pts)
            self.t_disk.color = (255, 230, 170)
            self.t_disk.draw_quad(pts[3], pts[2], pts[1], pts[0])
            self.add(self.t_glow, cx, cy, R * 1.3, (255, 120, 40), 160 * a)
            self.draw_infall(cx, cy, R, a)
            self.t_shadow.color, self.t_shadow.alpha = (0, 0, 0), int(255 * a)
            for _ in range(3):
                self.t_shadow.draw(dstrect=(int(cx - R * 0.42), int(cy - R * 0.42), int(R * 0.84), int(R * 0.84)))
            self.add(self.t_ring, cx, cy, R * 0.62, (255, 200, 120), 230 * a * (0.7 + 0.3 * pk), t * 40)
            for d in (-1, 1):                            # dzety
                self.seg(self.t_beam, cx, cy, cx + d * R * 0.25, cy - d * R * 1.9, R * 0.08, (140, 200, 255),
                         150 * a * (0.6 + 0.4 * pk))
        elif i == 2:                                     # krysztalowa jaskinia (dwie warstwy krysztalow + pyl)
            self.draw_crystals(zoom * 0.72, a * 0.45, 0.55)
            self.draw_crystals(zoom, a, 1.0)
            self.draw_motes(a, (200, 170, 255))
            self.t_add.color, self.t_add.alpha = (255, 255, 255), 255
        elif i == -2:
            for side, pos, ln, wd, hue in self.crystals:
                L, W = ln * oh, wd * oh
                if side == 't':
                    bx, by, dx, dy = pos * ow, 0, 0, 1
                elif side == 'b':
                    bx, by, dx, dy = pos * ow, oh, 0, -1
                elif side == 'l':
                    bx, by, dx, dy = 0, pos * oh, 1, 0
                else:
                    bx, by, dx, dy = ow, pos * oh, -1, 0
                tilt = (hue - 0.5) * 0.8
                dx, dy = dx * math.cos(tilt) - dy * math.sin(tilt), dx * math.sin(tilt) + dy * math.cos(tilt)
                bx, by = ow / 2 + (bx - ow / 2) / max(0.3, zoom), oh / 2 + (by - oh / 2) / max(0.3, zoom)
                L *= zoom
                tip = (bx + dx * L, by + dy * L)
                nx, ny = -dy * W, dx * W
                col = rainbow_col(hue * 0.3 + 0.55, 150, 100)
                glow = int(150 + 100 * pk * hue)
                self.t_add.draw_quad((bx + nx, by + ny), (bx, by), tip, tip,
                                     (0, 0), (1, 0), (1, 1), (0, 1),
                                     col[:3] + (int(255 * a),), col[:3] + (int(255 * a),),
                                     (glow, glow, 255, int(255 * a)), (glow, glow, 255, int(255 * a)))
                self.t_white.color, self.t_white.alpha = (255, 255, 255), 255
                self.t_white.draw_quad((bx, by), (bx - nx, by - ny), tip, tip,
                                       (0, 0), (1, 0), (1, 1), (0, 1),
                                       (int(col[0] * 0.3), int(col[1] * 0.3), int(col[2] * 0.4), int(220 * a)),
                                       (int(col[0] * 0.2), int(col[1] * 0.2), int(col[2] * 0.3), int(220 * a)),
                                       (180, 200, 255, int(160 * a)), (180, 200, 255, int(160 * a)))
                if (t * 0.4 + hue * 7) % 1 < 0.12:
                    self.add(self.t_star, tip[0], tip[1], W * 3, (220, 240, 255), 255 * a, t * 60)
            self.t_add.color, self.t_add.alpha = (255, 255, 255), 255
        elif i == 3:                                     # neonowe miasto z siatka (synthwave)
            hy = oh * 0.6
            sun = oh * 0.55 * zoom
            self.add(self.t_glow, cx, hy - sun * 0.25, sun * 1.8, (255, 80, 160), 150 * a)
            self.t_sun.alpha = int(255 * a)
            self.t_sun.draw(dstrect=(int(cx - sun / 2), int(hy - sun * 0.78), int(sun), int(sun)))
            ch_ = oh * 0.22 * zoom
            far = ch_ * 0.7                              # dalsza, przyciemniona panorama (paralaksa)
            self.t_city.alpha, self.t_city.color = int(150 * a), (150, 90, 200)
            self.t_city.draw(dstrect=(int(-ow * 0.25 + (ow / 2 - mx) * 0.01), int(hy - far * 1.25), int(ow * 1.5),
                                      int(far)), flip_x=True)
            self.t_city.color = (255, 255, 255)
            self.t_city.alpha = int(255 * a)
            self.t_city.draw(dstrect=(int(-ow * 0.1 + (ow / 2 - mx) * 0.03), int(hy - ch_), int(ow * 1.2), int(ch_)))
            for k in range(7):                           # latajace pojazdy: swiatla i smugi
                sp_ = 0.06 + 0.03 * (k % 3)
                fx = ((t * sp_ + k * 0.37) % 1.4 - 0.2) * ow
                fy = hy - ch_ * (0.55 + 0.12 * (k % 4)) + math.sin(t + k) * 4
                d_ = 1 if k % 2 else -1
                if d_ < 0:
                    fx = ow - fx
                self.seg(self.t_beam, fx, fy, fx - d_ * ow * 0.05, fy, 5 * self.u, (255, 120, 220) if k % 2 else
                         (120, 220, 255), 160 * a)
                self.add(self.t_glow, fx, fy, 26 * self.u, (255, 255, 255), 230 * a)
            self.r.draw_blend_mode = pygame.BLENDMODE_BLEND
            self.r.draw_color = (12, 0, 24, int(235 * a))
            self.r.fill_rect((0, int(hy), ow, oh - int(hy)))
            self.r.draw_blend_mode = pygame.BLENDMODE_NONE
            gc = (255, 60, 220)
            for k in range(10):                          # odbicie slonca w siatce (drgajace pasy)
                yy = hy + (oh - hy) * (k / 10) ** 1.4
                w_ = sun * (0.55 - 0.035 * k) * (1 + 0.08 * math.sin(t * 3 + k))
                self.seg(self.t_beam, cx - w_ / 2, yy, cx + w_ / 2, yy, 6 * self.u, (255, 120, 90), 70 * a * (1 - k / 11))
            for k in range(14):                          # poziome linie siatki biegnace ku graczowi
                d = ((k + (t * 1.2) % 1) / 14) ** 2.1
                yy = hy + (oh - hy) * d
                self.seg(self.t_beam, 0, yy, ow, yy, 2 + 5 * d * self.u * 3, gc, (90 + 120 * pk) * a * (0.3 + d))
            for k in range(-12, 13):                     # linie zbiegajace sie w horyzoncie
                self.seg(self.t_beam, cx + k * ow * 0.012, hy, cx + k * ow * 0.16, oh, 3 * self.u * 2,
                         (90, 200, 255), (70 + 80 * pk) * a)
        elif i == 4:                                     # zorza polarna nad gorami, odbita w jeziorze
            self.draw_aurora(a, zoom, False)
            self.draw_mountains(a)
            self.draw_aurora(a * 0.35, zoom, True)
        elif i == -4:
            for layer, (c0, c1, base) in enumerate((((60, 255, 160), (120, 80, 255), 0.18),
                                                    ((40, 200, 255), (255, 80, 200), 0.3))):
                n = 26
                edges = []
                for k in range(n + 1):
                    x = (k / n - 0.5) * ow * 1.3 * zoom + ow / 2
                    off = math.sin(k * 0.45 + t * 0.7 + layer * 2) * oh * 0.05 + math.sin(k * 0.17 - t * 0.4) * oh * 0.04
                    top = oh * (base - 0.08) + off
                    edges.append((x + off * 0.5, top, top + oh * (0.32 + 0.06 * math.sin(k * 0.6 + t))))
                for k in range(n):
                    (xa, ta, ba), (xb, tb, bb) = edges[k], edges[k + 1]
                    f = k / n
                    col = tuple(int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
                    br = int(120 * a * (0.7 + 0.3 * math.sin(t * 2 + k * 0.5) + 0.3 * pk))
                    ma, mb = (ta + ba) / 2 - (ba - ta) * 0.2, (tb + bb) / 2 - (bb - tb) * 0.2
                    cc = tuple(min(255, int(v * br / 255)) for v in col)
                    self.t_add.draw_quad((xa, ta), (xb, tb), (xb, mb), (xa, ma), (0, 0), (1, 0), (1, 1), (0, 1),
                                         (0, 0, 0, 255), (0, 0, 0, 255), cc + (255,), cc + (255,))
                    self.t_add.draw_quad((xa, ma), (xb, mb), (xb, bb), (xa, ba), (0, 0), (1, 0), (1, 1), (0, 1),
                                         cc + (255,), cc + (255,), (0, 0, 0, 255), (0, 0, 0, 255))
        else:                                            # tunel nadprzestrzeni
            self.draw_hex_tunnel(cx, cy, a, zoom)
            for k in range(16):
                d = ((k + t * 0.7) % 16) / 16
                size = oh * 0.06 * math.exp(d * 3.6) * zoom
                col = rainbow_col(k * 0.07 + t * 0.15)
                self.add(self.t_ring, cx + math.sin(t * 0.5 + d * 3) * oh * 0.05 * d,
                         cy + math.cos(t * 0.4 + d * 3) * oh * 0.04 * d, size, col,
                         a * 200 * math.sin(math.pi * d) * (0.7 + 0.3 * pk), k * 20 + t * 15)
            self.add(self.t_glow, cx, cy, oh * 0.3 * zoom, (200, 220, 255), 160 * a)

    # --- swiaty tla: elementy 3D ---------------------------------------------------------
    def draw_galaxy3d(self, cx, cy, S, a):
        """Galaktyka spiralna z kilkuset gwiazd w 3D: pochylony dysk, ramiona, zgrubienie, obrot."""
        pts = self.__dict__.get('gal_pts')
        if pts is None:
            rng = random.Random(5)
            pts = []
            for k in range(700):
                arm = k % 3
                r = rng.random() ** 0.7
                th = arm * 2 * math.pi / 3 + r * 4.6 + rng.gauss(0, 0.32 * (1 - 0.5 * r))
                z = rng.gauss(0, 0.05 * (1.2 - r))
                if r < 0.18:
                    col = (255, 235, 200)
                else:
                    col = rng.choice([(150, 190, 255), (210, 160, 255), (255, 170, 220), (255, 255, 255)])
                pts.append((r, th, z, rng.uniform(0.5, 1.6), col, rng.random()))
            self.gal_pts = pts
        t = self.t
        rot = t * 0.035
        tilt = 1.12 + 0.06 * math.sin(t * 0.07)
        ct, st_ = math.cos(tilt), math.sin(tilt)
        Rg = S * 0.78
        tex = self.t_spark
        for r, th, z, sz, col, ph in pts:
            ang = th + rot
            x, y = math.cos(ang) * r, math.sin(ang) * r
            y2, z2 = y * ct - z * st_, y * st_ + z * ct
            p = self.uproj(cx + x * Rg, cy + y2 * Rg * 0.9, z2 * Rg * 0.6)
            if p is None:
                continue
            tw = 0.65 + 0.35 * math.sin(t * 2.2 + ph * 40)
            self.add(tex, p[0], p[1], sz * self.oh * 0.012 * p[2], col, 210 * a * tw)

    def draw_infall(self, cx, cy, R, a):
        """Materia opadajaca spiralnie na czarna dziure (w plaszczyznie dysku)."""
        t = self.t
        for k in range(90):
            ph0 = k * 2.399
            life = (t * 0.06 + k * 0.0111) % 1.0
            rr = 1.3 - 0.85 * life
            phi = ph0 + t * (0.6 / rr ** 1.5) + life * 6
            x_, y_ = math.cos(phi) * rr * R * 1.0, math.sin(phi) * rr * R * 0.3
            ang = t * 0.35
            xr, yr = x_ * math.cos(ang * 0.0) - y_ * 0.0, y_
            px, py = cx + xr * 0.97 - yr * 0.24, cy + xr * 0.24 + yr * 0.97
            hot = 1 - life
            col = (255, int(150 + 100 * (1 - hot)), int(60 + 180 * (1 - hot)))
            self.add(self.t_spark, px, py, R * 0.05 * (0.6 + life), col, 220 * a * math.sin(math.pi * life))

    def draw_crystals(self, zoom, a, light):
        """Krysztaly jaskini: dwie sciany (jasna i ciemna), swiecaca krawedz i blyski na czubkach."""
        ow, oh, t, pk = self.ow, self.oh, self.t, self.pulse
        for side, pos, ln, wd, hue in self.crystals:
            L, W = ln * oh, wd * oh
            if side == 't':
                bx, by, dx, dy = pos * ow, 0, 0, 1
            elif side == 'b':
                bx, by, dx, dy = pos * ow, oh, 0, -1
            elif side == 'l':
                bx, by, dx, dy = 0, pos * oh, 1, 0
            else:
                bx, by, dx, dy = ow, pos * oh, -1, 0
            tilt = (hue - 0.5) * 0.8
            dx, dy = dx * math.cos(tilt) - dy * math.sin(tilt), dx * math.sin(tilt) + dy * math.cos(tilt)
            bx, by = ow / 2 + (bx - ow / 2) / max(0.3, zoom), oh / 2 + (by - oh / 2) / max(0.3, zoom)
            L *= zoom
            W *= zoom
            tip = (bx + dx * L, by + dy * L)
            nx, ny = -dy * W, dx * W
            col = rainbow_col(hue * 0.3 + 0.55, 150, 100)
            glow = int((150 + 100 * pk * hue) * light)
            al = int(255 * a)
            lit = tuple(int(c * light) for c in col[:3])
            self.t_add.color, self.t_add.alpha = (255, 255, 255), 255
            self.t_add.draw_quad((bx + nx, by + ny), (bx, by), tip, tip, (0, 0), (1, 0), (1, 1), (0, 1),
                                 lit + (al,), lit + (al,), (glow, glow, 255, al), (glow, glow, 255, al))
            self.t_white.color, self.t_white.alpha = (255, 255, 255), 255
            self.t_white.draw_quad((bx, by), (bx - nx, by - ny), tip, tip, (0, 0), (1, 0), (1, 1), (0, 1),
                                   (int(col[0] * 0.3 * light), int(col[1] * 0.3 * light), int(col[2] * 0.4 * light),
                                    int(220 * a)),
                                   (int(col[0] * 0.15 * light), int(col[1] * 0.15 * light), int(col[2] * 0.25 * light),
                                    int(220 * a)), (180, 200, 255, int(160 * a)), (180, 200, 255, int(160 * a)))
            self.seg(self.t_beam, bx, by, tip[0], tip[1], max(2, W * 0.18), (230, 240, 255), 150 * a * light)
            if (t * 0.4 + hue * 7) % 1 < 0.12:
                self.add(self.t_star, tip[0], tip[1], W * 3, (220, 240, 255), 255 * a, t * 60)

    def draw_motes(self, a, col):
        """Unoszacy sie, swiecacy pyl (wolno w gore, kolysze sie)."""
        ow, oh, t = self.ow, self.oh, self.t
        for k in range(46):
            x = (k * 0.6180339 % 1) * ow + math.sin(t * 0.3 + k) * ow * 0.02
            y = oh - ((t * (0.012 + 0.008 * (k % 5)) + k * 0.137) % 1.1) * oh
            s_ = (3 + (k % 4) * 2) * self.u
            self.add(self.t_glow, x, y, s_ * 4, col, 120 * a * (0.6 + 0.4 * math.sin(t * 2 + k)))

    def draw_aurora(self, a, zoom, mirror):
        """Wstegi zorzy; mirror - odbicie w jeziorze ponizej linii gor."""
        ow, oh, t, pk = self.ow, self.oh, self.t, self.pulse
        lake = oh * 0.74
        for layer, (c0, c1, base) in enumerate((((60, 255, 160), (120, 80, 255), 0.18),
                                                ((40, 200, 255), (255, 80, 200), 0.3))):
            n = 26
            edges = []
            for k in range(n + 1):
                x = (k / n - 0.5) * ow * 1.3 * zoom + ow / 2
                off = math.sin(k * 0.45 + t * 0.7 + layer * 2) * oh * 0.05 + math.sin(k * 0.17 - t * 0.4) * oh * 0.04
                top = oh * (base - 0.08) + off
                edges.append((x + off * 0.5, top, top + oh * (0.32 + 0.06 * math.sin(k * 0.6 + t))))
            if mirror:                                   # odbicie: lustro wzgledem tafli, splaszczone i falujace
                edges = [(x + math.sin(t * 2 + x * 0.01) * 6, lake + (lake - tp) * 0.55, lake + (lake - bt) * 0.55)
                         for x, tp, bt in edges]
            for k in range(n):
                (xa, ta, ba), (xb, tb, bb) = edges[k], edges[k + 1]
                f = k / n
                col = tuple(int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
                br = int(120 * a * (0.7 + 0.3 * math.sin(t * 2 + k * 0.5) + 0.3 * pk))
                ma, mb = (ta + ba) / 2 - (ba - ta) * 0.2, (tb + bb) / 2 - (bb - tb) * 0.2
                cc = tuple(min(255, int(v * br / 255)) for v in col)
                self.t_add.draw_quad((xa, ta), (xb, tb), (xb, mb), (xa, ma), (0, 0), (1, 0), (1, 1), (0, 1),
                                     (0, 0, 0, 255), (0, 0, 0, 255), cc + (255,), cc + (255,))
                self.t_add.draw_quad((xa, ma), (xb, mb), (xb, bb), (xa, ba), (0, 0), (1, 0), (1, 1), (0, 1),
                                     cc + (255,), cc + (255,), (0, 0, 0, 255), (0, 0, 0, 255))

    def draw_mountains(self, a):
        """Pasmo gor z osniezonymi szczytami na tle zorzy i ciemna tafla jeziora."""
        ow, oh, t = self.ow, self.oh, self.t
        lake = oh * 0.74
        rid = self.__dict__.get('mount_pts')
        if rid is None:
            rng = random.Random(11)
            rid = []
            for layer in range(2):
                pts = []
                for k in range(41):
                    f = k / 40
                    h = (0.12 + 0.1 * abs(math.sin(f * 7.3 + layer * 2)) + 0.07 * math.sin(f * 19 + layer)
                         + rng.uniform(-0.02, 0.02)) * (0.75 if layer == 0 else 1.0)
                    pts.append((f, h))
                rid.append(pts)
            self.mount_pts = rid
        self.t_white.color, self.t_white.alpha = (255, 255, 255), 255
        for layer, pts in enumerate(rid):
            dark = (14, 18, 40) if layer == 0 else (6, 8, 20)
            base = lake - (oh * 0.03 if layer == 0 else 0)
            for k in range(len(pts) - 1):
                (fa, ha), (fb, hb) = pts[k], pts[k + 1]
                xa, xb = fa * ow * 1.1 - ow * 0.05, fb * ow * 1.1 - ow * 0.05
                ya, yb = base - ha * oh, base - hb * oh
                top = dark + (int(255 * a),)
                self.t_white.draw_quad((xa, ya), (xb, yb), (xb, lake), (xa, lake), (0, 0), (1, 0), (1, 1), (0, 1),
                                       top, top, dark + (int(255 * a),), dark + (int(255 * a),))
                if layer == 1:                           # snieg i zorza odbita na grani
                    self.seg(self.t_beam, xa, ya, xb, yb, 3 * self.u, (170, 230, 255), 110 * a)
        self.r.draw_blend_mode = pygame.BLENDMODE_BLEND  # tafla jeziora
        self.r.draw_color = (4, 8, 22, int(200 * a))
        self.r.fill_rect((0, int(lake), ow, oh - int(lake)))
        self.r.draw_blend_mode = pygame.BLENDMODE_NONE
        for k in range(6):                               # odblaski na wodzie
            y = lake + (oh - lake) * (k + 0.5) / 6
            self.seg(self.t_beam, ow * 0.2, y, ow * 0.8, y, 2 * self.u, (120, 220, 200),
                     40 * a * (0.5 + 0.5 * math.sin(t * 1.5 + k)))

    def draw_hex_tunnel(self, cx, cy, a, zoom):
        """Tunel z obracajacych sie szesciokatnych pierscieni i smugi predkosci."""
        oh, t = self.oh, self.t
        for k in range(12):
            d = ((k + t * 0.9) % 12) / 12
            R = oh * 0.05 * math.exp(d * 3.4) * zoom
            rot = t * 0.4 + k * 0.15
            col = rainbow_col(k * 0.08 + t * 0.12, 140, 115)
            al = 220 * a * math.sin(math.pi * d)
            pts = [(cx + math.cos(rot + j * math.pi / 3) * R, cy + math.sin(rot + j * math.pi / 3) * R * 0.85)
                   for j in range(7)]
            for j in range(6):
                self.seg(self.t_beam, pts[j][0], pts[j][1], pts[j + 1][0], pts[j + 1][1], 2 + 6 * d * self.u,
                         col, al)
        for k in range(28):                              # smugi predkosci od srodka
            ang = k * 2.399
            d = (t * 0.8 + k * 0.071) % 1.0
            r0, r1 = oh * (0.05 + d * 0.9), oh * (0.12 + d * 1.1)
            self.seg(self.t_beam, cx + math.cos(ang) * r0, cy + math.sin(ang) * r0, cx + math.cos(ang) * r1,
                     cy + math.sin(ang) * r1, 2 * self.u, (220, 230, 255), 160 * a * d)

    # --- zywa plansza: fale ----------------------------------------------------
    def poison_cells(self):
        return self.poison if self.screen == 'game' and getattr(self, 'poison', None) else ()

    def add_ripple(self, x, y, amp):
        self.ripples.append([x, y, self.t, amp])
        del self.ripples[:-4]

    def wave_at(self, x, y):
        z = 0.0
        for rx, ry, t0, amp in self.ripples:
            t = self.t - t0
            front = 4.5 * t
            d = math.hypot(x - rx, y - ry)
            if d < front:
                z += amp * math.exp(-1.6 * t) * math.sin(5.5 * (front - d)) * math.exp(-(front - d) * 0.5)
        return z

    def wave_grid(self):
        if not self.ripples:
            return None
        return [[self.wave_at(i - HN, j - HN) for i in range(N + 1)] for j in range(N + 1)]

    # --- odlamki 3D ------------------------------------------------------------------
    def draw_shard(self, p, k):
        """Odlamek 3D: obracajacy sie trojkat, cieniowany wzgledem swiatla."""
        s = p.size
        a1 = p.rot * 6.283
        a2 = math.radians(p.ang)
        c1, s1, c2, s2 = math.cos(a1), math.sin(a1), math.cos(a2), math.sin(a2)
        pts = []
        for lx, ly in ((0.0, s), (-0.85 * s, -0.5 * s), (0.85 * s, -0.5 * s)):
            y1, z1 = ly * c1, ly * s1                   # obrot wokol osi X, potem Z
            pts.append((p.x + lx * c2 - y1 * s2, p.y + lx * s2 + y1 * c2, p.z + z1))
        shade = 0.45 + 0.55 * abs(c1)
        al = int(255 * min(1.0, k * 3))
        col = p.color
        m0 = (min(255, int(col[0] * shade + 60 * shade)), min(255, int(col[1] * shade + 60 * shade)),
              min(255, int(col[2] * shade + 60 * shade)), al)
        m1 = (int(col[0] * shade * 0.6), int(col[1] * shade * 0.6), int(col[2] * shade * 0.6), al)
        self.quad3(self.t_white, (pts[0], pts[1], pts[2], pts[2]), (m0, m1, m1, m1))

    # --- tryb hiper ---------------------------------------------------------------
    def start_hyper(self, ext=3.0):
        if self.screen != 'game':
            return
        if self.hyper <= 0:
            self.voice.say('hyper', 0.4, important=False)
            self.sfx.play('hyper')
            self.banners = [b for b in self.banners if b['combo']]
            self.banners.append({'text': tr("TRYB HIPER!"), 'sub': tr("Punkty x1,5"), 't': 0.0, 'dur': 1.8,
                                 'combo': False})
            self.barrage(int(4 * self.fxm), front=True)
            self.hyper = HYPER_TIME
            st = self.progress['stats']
            st['hypers'] = st.get('hypers', 0) + 1
            if st['hypers'] >= 5:
                self.achieve('hyper5')
        elif self.hyper < HYPER_MAX:
            before = self.hyper
            self.hyper = min(HYPER_MAX, self.hyper + ext)
            if self.hyper - before > 0.2:
                self.popups.append([f"+{self.hyper - before:.1f} s", 0.0, -HN - 0.5, 0.0, (255, 190, 90)])

    def flames(self, x, y, w, h, seed, fast=False, col=None, power=1.0):
        """Jezyki ognia: kryjace plamy (widoczne tez na jasnych kamieniach) i jasne jadro dodane swiatlem."""
        t = self.t * (1.6 if fast else 1.0)
        n = 8
        tex = self.t_glow
        bm = tex.blend_mode
        items = []
        for i in range(n):
            ph = (t * 1.4 + i / n + seed * 0.13) % 1.0
            sway = math.sin(t * 5 + i * 1.9 + seed) * w * 0.12 * ph
            fx = x + (((i * 37 + seed * 11) % 100) / 100 - 0.5) * w * 0.5 * (1 - ph) + sway
            items.append((ph, fx, y - ph * h, w * (0.95 - 0.65 * ph)))
        tex.blend_mode = pygame.BLENDMODE_BLEND
        for rep_ in range(2):                            # zewnetrzny plomien: czerwono-pomaranczowy (2 warstwy)
            for ph, fx, fy, sz in items:
                c = tuple(int(v * (1 - 0.4 * ph)) for v in col) if col else (255, int(120 - 90 * ph), 0)
                self.add(tex, fx, fy, sz * (1.15 - 0.3 * rep_), c, min(255, 255 * (1 - ph) * power))
        tex.blend_mode = bm
        for ph, fx, fy, sz in items:                     # jasne jadro
            if ph < 0.6:
                c = (255, 255, 255) if col else (255, 220, 120)
                self.add(tex, fx, fy + sz * 0.1, sz * 0.5, c, 150 * (1 - ph / 0.6) * power)

    def draw_fuse(self):
        """Nad plansza: plomienie podpalonych kamieni (rubinowy boss)."""
        for x, y, cell, n, seed in self.__dict__.get('fire_draw', ()):     # podpalone kamienie
            hurry = n <= 1
            fl = 0.5 + 0.5 * math.sin(self.t * (16 if hurry else 8) + seed)
            self.add(self.t_glow, x, y, cell * (1.3 + 0.3 * fl), (255, 70, 10), 120 + 60 * fl)
            self.flames(x, y + cell * 0.35, cell * 0.85, cell * 1.25, seed, hurry)
            bx, by = x + cell * 0.3, y + cell * 0.3
            self.rounded(cell * 0.36, cell * 0.36, (60, 10, 0, 230), (255, 140, 60, 255), radius=int(cell * 0.18)).draw(
                dstrect=(int(bx - cell * 0.18), int(by - cell * 0.18), int(cell * 0.36), int(cell * 0.36)))
            self.text(str(n), bx, by, cell * 0.26, (255, 90, 60) if hurry else (255, 235, 160), shadow=False)
        self.fire_draw = []

    def draw_trails(self, drawn):
        """Hiper: swietlne smugi za poruszajacymi sie kamieniami."""
        hk = self.hyper_k
        if hk < 0.03:
            if self.trails:
                self.trails = {}
            return
        alive = {}
        for _, p, obj in drawn:
            if not isinstance(obj, Gem):
                continue
            tr_ = self.trails.get(id(obj), [])
            tr_.append((p[0], p[1], p[2]))
            del tr_[:-8]
            alive[id(obj)] = tr_
            if len(tr_) > 2 and math.hypot(tr_[0][0] - tr_[-1][0], tr_[0][1] - tr_[-1][1]) > 6:
                col = rainbow_col(self.t + obj.kind * 0.14, 150, 105)
                n = len(tr_)
                for j, (tx, ty, ts) in enumerate(tr_[:-1]):
                    f = (j + 1) / n
                    self.add(self.t_glow, tx, ty, ts * 1.1 * f, col, 200 * hk * f)
        self.trails = alive

    # --- boss ------------------------------------------------------------------------
    def setup_boss(self):
        self.bosses_beaten = getattr(self, 'bosses_beaten', 0)
        spec = BOSSES[(self.level // BOSS_EVERY - 1) % len(BOSSES)]
        self.boss = dict(spec, t=0.0, hit=0.0, roar=1.2, dead=-1.0, moves=0, cnt=0, phase=1, recoil=0.0)
        hp = BOSS_HP * (0.8 if self.mode == 'timed' else 1.0)     # na czas - czas plynie coraz szybciej
        self.lvl_goal = self.lvl_start + int(self.goal_for(self.level) * hp)
        if self.mode == 'classic':
            self.moves_left = self.moves_max = self.moves_left + 6
        self.sfx.play('roar')
        self.voice.say('boss', 0.7)
        self.shake = max(self.shake, 0.8)

    def boss_pos(self):
        band = self.boss_band()
        rx0, rx1 = self.region[0], self.region[2]
        bob = math.sin(self.t * 1.5) * 0.05
        drop = (1 - self.boss_k) * self.oh * 0.1          # wejscie: boss opada z gory
        if self.screen == 'learn':
            hx, hy, hs = self.learn_hero()
            return hx, hy + hs * bob - drop, hs * max(0.2, self.boss_k)
        if not self.portrait:                            # poziom: wielki boss obok lewego gornego rogu planszy
            size = self.oh * 0.28 * max(0.2, self.boss_k)
            left = self.board_c[0] - self.board_c[2]
            x = left - size * 0.42
            if x - size * 0.55 >= rx0:
                return x, self.region[1] + self.oh * 0.03 + size * (0.78 + bob) - drop, size
        size = self.oh * 0.12 * max(0.2, self.boss_k)
        x = rx0 + (rx1 - rx0) * 0.2
        return x, self.region[1] + band * 0.5 + size * (0.1 + bob) - drop, size

    def boss_hp(self):
        span = max(1, self.lvl_goal - self.lvl_start)
        return max(0.0, min(1.0, (self.lvl_goal - self.score) / span))

    def draw_boss(self):
        b = self.boss
        if b is None:
            return
        u, t, pk = self.u, self.t, self.pulse
        bx, by, bs = self.boss_pos()
        tint = b['tint']
        dying = b['dead'] >= 0
        dk = min(1.0, (t - b['dead']) / 1.2) if dying else 0.0
        if dying and dk >= 1:
            return
        a = 255 * (1 - dk)
        bs *= 1 + dk * 1.5
        hit = b['hit']
        ph = b.get('phase', 1)
        rc = b.get('recoil', 0.0)
        by -= rc * bs * 0.25 * math.sin(math.pi * rc)        # odrzut przy trafieniu
        if ph >= 2 and not dying:                         # wsciekly: dygocze i plonie
            jit = (2 if ph == 2 else 5) * u
            bx += random.uniform(-jit, jit)
            by += random.uniform(-jit, jit)
            tint = tuple(int(v + (255 - v) * 0.25 * (ph - 1)) if j == 0 else int(v * (1 - 0.2 * (ph - 1)))
                         for j, v in enumerate(tint))
            for i in range(6 if ph == 2 else 10):
                ang = t * 1.5 + i * 2 * math.pi / (6 if ph == 2 else 10)
                fx_, fy_ = bx + math.cos(ang) * bs * 0.55, by + math.sin(ang) * bs * 0.45 - bs * 0.1
                self.add(self.t_fire, fx_, fy_ - (t * 60 + i * 20) % (bs * 0.3), bs * (0.5 if ph == 2 else 0.7),
                         (255, 110, 50), 150 * (1 - dk), t * 90 + i * 40)
        self.add(self.t_rays, bx, by, bs * 4.5, tint, 110 * (1 - dk) * (0.7 + 0.5 * pk), t * 18 * ph)
        self.add(self.t_glow, bx, by, bs * 3.4 * (1 + 0.15 * pk), tint, 170 * (1 - dk))
        self.boss_aura(b, bx, by, bs, a / 255)
        orbit = []
        for i in range(6):                               # odlamki jego kamienia krazace wokol bossa
            ang = t * 0.9 * (1 + 0.3 * (ph - 1)) + i * 1.047
            orbit.append((math.sin(ang), bx + math.cos(ang) * bs * 1.2, by + math.sin(ang) * bs * 0.34, i))
        orbit.sort()
        kind = b['kind']
        for z, ox, oy, i in orbit:
            if z < 0:
                self.draw_gem_px(kind, ox, oy, bs * (0.22 + 0.06 * z), t * 0.5 + i * 0.1, a * 0.85)
        wob = 1 + 0.1 * hit * math.sin(t * 50) + 0.04 * pk
        size = bs * wob
        col = tuple(int(v + (255 - v) * max(hit, dk)) for v in (255, 255, 255))
        sq = 1 + 0.12 * rc                                # zgniecenie przy trafieniu
        if kind == 6:                                     # cesarz: wielki teczowy diament z tytulu
            R = dg.HERO_RES
            f = int(t * 0.4 * dg.HERO_FRAMES) % dg.HERO_FRAMES
            rr, cc = divmod(f, SHEET_COLS)
            self.hero_tex.color, self.hero_tex.alpha = col, int(a)
            self.hero_tex.draw(srcrect=(cc * R, rr * R, R, R), dstrect=(int(bx - size * sq / 2), int(by - size / sq / 2),
                                                                     int(size * sq), int(size / sq)))
            self.hero_tex.color = (255, 255, 255)
        else:                                             # wielki krysztal jego kamienia, powoli sie obraca
            tex = self.boss_tex(kind)
            R, nf = dg.BOSS_RES, dg.BOSS_FRAMES
            f = int(t * (0.12 + 0.06 * ph) * nf) % nf
            rr, cc = divmod(f, SHEET_COLS)
            S = size * 1.6
            tex.color, tex.alpha = col, int(a)
            tex.draw(srcrect=(cc * R, rr * R, R, R), dstrect=(int(bx - S * sq / 2), int(by - S / sq / 2),
                                                           int(S * sq), int(S / sq)))
            tex.color = (255, 255, 255)
        core = 0.55 + 0.45 * math.sin(t * (2 + ph)) if not dying else 1.0     # pulsujace serce krysztalu
        self.add(self.t_glow, bx, by, size * (0.7 + 0.2 * core), tint, (90 + 80 * core + 120 * b['roar']) * (1 - dk))
        self.add(self.t_star, bx, by, size * (0.5 + 0.25 * core), (255, 255, 255), 120 * core * (1 - dk), t * 40)
        if hit > 0:
            self.add(self.t_glow, bx, by, size * 1.3, (255, 255, 255), 200 * hit)
        if not dying:                                     # pekniecia rosna z obrazeniami
            dmg = 1 - self.boss_hp()
            if dmg > 0.05:
                cv = (self.level // BOSS_EVERY) % 4
                self.t_crack.color, self.t_crack.alpha = (255, 210, 160), int(min(255, 330 * dmg))
                self.t_crack.draw(srcrect=(cv * 256, 0, 256, 256),
                                  dstrect=(int(bx - size * 0.42), int(by - size * 0.42), int(size * 0.84),
                                           int(size * 0.84)))
        for z, ox, oy, i in orbit:
            if z >= 0:
                self.draw_gem_px(kind, ox, oy, bs * (0.22 + 0.06 * z), t * 0.5 + i * 0.1, a)
        # nazwa i pasek zycia
        if not dying:
            rx1 = self.region[2]
            if self.screen == 'learn':
                return
            side = bs > self.oh * 0.2                   # boss obok planszy - pasek zycia nad plansza
            x0 = bx + bs * (0.95 if side else 1.45)
            by = self.region[1] + self.boss_band() * 0.4 if side else by
            w = max(100 * u, rx1 - x0 - 40 * u)
            self.text(tr(b['name']), x0, by - 40 * u, 34 * u, tint, anchor='left', depth=3, maxw=w)
            wk = b['weak']
            if wk is not None and wk < self.kinds:       # podpowiedz: slabosc i odpornosc
                self.text(tr("słaby na:"), x0, by + 52 * u, 20 * u, (200, 210, 230), anchor='left')
                self.draw_gem_px(wk, x0 + 118 * u, by + 52 * u, 34 * u, t * 0.3)
                if b['kind'] < self.kinds:
                    self.text(tr("odporny na:"), x0 + 160 * u, by + 52 * u, 20 * u, (200, 210, 230), anchor='left')
                    self.draw_gem_px(b['kind'], x0 + 296 * u, by + 52 * u, 34 * u, t * 0.3)
            hp = self.boss_hp()
            b['chip'] = hp if b.get('chip') is None else max(hp, b['chip'] - 0.004 * (1 + 30 * (b['chip'] - hp)))
            hc = (255, 70, 90) if hp > 0.3 else (255, 200, 60)
            self.bar(x0 + random.uniform(-3, 3) * u * b['hit'], by - 6 * u, w, 34 * u, hp, hc, ghost=b['chip'])
            self.text(f"{int(math.ceil(hp * 100))}%", x0 + w / 2, by + 11 * u, 22 * u)

    def boss_tex(self, kind):
        """Arkusz obrotu krysztalu bossa - wczytywany przy pierwszej walce."""
        if not hasattr(self, 'boss_sheets'):
            self.boss_sheets = {k: Texture.from_surface(self.r, v) for k, v in dg.load_boss_sheets().items()}
            for tx in self.boss_sheets.values():
                tx.blend_mode = pygame.BLENDMODE_BLEND
        return self.boss_sheets[kind]

    def boss_aura(self, b, bx, by, bs, k):
        """Efekt umiejetnosci bossa wokol niego: ogien, trujace babelki, lancuchy, runy, wyladowania, halo."""
        t, sk = self.t, b['skill']
        if sk == 'all':
            sk = ('burn', 'poison', 'chain', 'curse', 'drain', 'heal')[int(t / 3) % 6]
        if sk == 'burn':
            for i in range(8):
                ang = i * 0.785 + t * 0.4
                fx_, fy_ = bx + math.cos(ang) * bs * 0.62, by + math.sin(ang) * bs * 0.5
                self.add(self.t_fire, fx_, fy_ - (t * 70 + i * 23) % (bs * 0.35), bs * 0.55, (255, 120, 40),
                         150 * k, t * 90 + i * 40)
        elif sk == 'poison':
            for i in range(10):
                ph_ = (t * 0.35 + i * 0.1) % 1.0
                x_ = bx + math.sin(i * 2.3 + t * 0.8) * bs * 0.75
                y_ = by + bs * 0.5 - ph_ * bs * 1.4
                self.add(self.t_glow, x_, y_, bs * (0.12 + 0.1 * ph_), (90, 255, 90), 200 * k * (1 - ph_))
        elif sk == 'chain':
            for i in range(14):
                ang = t * 0.7 + i * 0.449
                x_, y_ = bx + math.cos(ang) * bs * 0.95, by + math.sin(ang) * bs * 0.85
                self.add(self.t_ring, x_, y_, bs * 0.13, (170, 200, 255), 210 * k, ang * 57 + 90)
        elif sk == 'curse':
            for i in range(6):
                ang = -t * 0.6 + i * 1.047
                x_, y_ = bx + math.cos(ang) * bs * 0.95, by + math.sin(ang) * bs * 0.8
                self.add(self.t_star, x_, y_, bs * 0.3, (220, 120, 255), 200 * k, t * 120 + i * 60)
        elif sk == 'drain':
            if int(t * 7) % 3 == 0:
                ang = random.uniform(0, 6.28)
                self.zigzag(bx, by, bx + math.cos(ang) * bs * 1.1, by + math.sin(ang) * bs * 0.9, 6, bs * 0.08,
                            (255, 240, 140), 230 * k, bs * 0.025)
        elif sk == 'heal':
            for i in range(3):
                ph_ = (t * 0.5 + i / 3) % 1.0
                self.add(self.t_ring, bx, by, bs * (0.8 + 1.4 * ph_), (255, 220, 120), 160 * k * (1 - ph_))

    def boss_damage(self, dmg, clear, kinds=()):
        b = self.boss
        if b['dead'] >= 0:
            return
        if kinds:
            bx, by, bs = self.boss_pos()
            u = self.u
            weak = sum(1 for k in kinds if k == b['weak']) / len(kinds)
            res = sum(1 for k in kinds if k == b['kind']) / len(kinds)
            if weak > 0:                                 # slabosc: kamienie tego koloru bija podwojnie
                extra = int(dmg * weak)
                self.score += extra
                dmg += extra
                self.boss_txt.append([tr("SŁABOŚĆ x2!"), bx, by + bs * 0.75, 0.0])
            if res > 0:                                  # odpornosc: jego wlasny kolor rani o polowe slabiej
                heal = int(dmg * res * 0.5)
                self.lvl_goal += heal
                dmg -= heal
                self.boss_txt.append([tr("ODPORNY!"), bx, by + bs * (1.05 if weak > 0 else 0.75), 0.0])
        b['hit'] = 1.0
        b['recoil'] = min(1.0, 0.4 + dmg / 600)
        bx, by, bs = self.boss_pos()
        hp = self.boss_hp()
        ph = 1 if hp > 0.5 else 2 if hp > 0.25 else 3
        if ph > b.get('phase', 1) and hp > 0:            # nowa faza: boss sie wscieka i atakuje czesciej
            b['phase'] = ph
            b['roar'] = 1.0
            self.sfx.play('roar')
            self.shake = max(self.shake, 1.0)
            self.do_flash(0.3, (255, 60, 60))
            self.power_banner(tr("BOSS SIĘ WŚCIEKA!") if ph == 2 else tr("OSTATNIA FAZA!"),
                              tr("atak co {} ruchy", {2: 4, 3: 3}[ph]), 3, (255, 80, 80))
            for i in range(3):
                self.wave(bx, by, 0.7 + i * 0.3, (255, 80, 80), i * 0.1)
        cells = list(clear)
        random.shuffle(cells)
        for r, c in cells[:6]:                           # promienie z kazdego zbicia w bossa
            p = self.cam.project(self.wx(c), self.wx(r), GEM_Z)
            g = self.grid[r][c] if self.grid[r][c] else None
            if p:
                self.boss_fx.append([p[0], p[1], 0.0, GEM_UI[random.randrange(KINDS)] if g is None else GEM_UI[g.kind]])
        self.boss_txt.append([f"-{self.fmt(dmg)}", bx + random.uniform(-0.5, 0.5) * bs, by - bs * 0.3, 0.0])
        self.sfx.play('zap', 0.6)
        if dmg > 150:
            self.sfx.play('boss_hit', 0.7)
        self.fw_burst(bx, by, 0.5, True, 'glitter', b['tint'])

    def boss_attack(self):
        """Boss uderza piorunem: zabiera ruchy, czas albo podnosi lod."""
        b = self.boss
        bx, by, bs = self.boss_pos()
        b['roar'] = 0.8
        self.sfx.play('roar', 0.8)
        self.sfx.play('thunder', 0.6)
        self.shake = max(self.shake, 0.9)
        self.do_flash(0.35, (255, 60, 90))
        u = self.u
        if self.mode == 'classic':
            self.moves_left = max(1, self.moves_left - 1)
            tx, ty, txt = self.hud_x, 470 * u, tr("-1 ruch")
        elif self.mode == 'timed':
            self.time_left = max(3.0, self.time_left - 3)
            tx, ty, txt = self.hud_x, 470 * u, "-3 s"
        elif self.mode == 'ice':
            c = random.randrange(N)
            self.ice[c] = min(N - 0.6, self.ice[c] + 1.0)
            p = self.cam.project(self.wx(c), 4 - self.ice[c], 1.0)
            tx, ty, txt = (p[0], p[1], "+1") if p else (bx, by + 200 * u, "+1")
        else:
            r, c = random.randrange(N), random.randrange(N)
            p = self.cam.project(self.wx(c), self.wx(r), GEM_Z)
            tx, ty, txt = (p[0], p[1], "") if p else (bx, by + 200 * u, "")
        self.bolts_screen(bx, by, tx, ty)
        sk = self.boss_skill(b, bx, by)
        self.boss_txt.append([tr(BOSS_SKILL_TXT.get(sk, "ATAK BOSSA!")), bx, by + bs * 0.7, 0.0])
        if txt:
            self.boss_txt.append([txt, tx, ty - 40 * u, 0.0])

    def boss_cells(self, n, ok=lambda g: True):
        cells = [(r, c) for r in range(N) for c in range(N)
                 if self.grid[r][c] and not self.grid[r][c].special and not self.grid[r][c].fly and ok(self.grid[r][c])]
        random.shuffle(cells)
        return cells[:n]

    def recolor_safe(self, r, c, kinds):
        """Zmienia kolor kamienia tak, by nie powstala gotowa trojka."""
        gem = self.grid[r][c]
        old = gem.kind
        for k in kinds:
            gem.kind = k
            if not self.match_at(r, c):
                return True
        gem.kind = old
        return False

    def boss_skill(self, b, bx, by):
        """Atak specjalny bossa na plansze (po zwyklym ataku): kazdy boss inny."""
        sk = b['skill']
        if sk == 'all':
            sk = random.choice(('burn', 'poison', 'chain', 'curse', 'drain', 'heal'))
        hit = []
        if sk == 'burn':                                 # podpala kamienie: niezgaszone wypalaja sie
            n = 2 + b.get('phase', 1)                    # i kosztuja ruch / czas, a boss sie leczy
            for r, c in self.boss_cells(n, lambda g: not g.fire and not g.timer):
                self.grid[r][c].fire = FIRE_MOVES
                hit.append((r, c))
            if b['kind'] < self.kinds:
                for r, c in self.boss_cells(2, lambda g: g.kind != b['kind'] and not g.fire):
                    if self.recolor_safe(r, c, [b['kind']]):
                        hit.append((r, c))
        elif sk == 'poison':                             # zatruwa pola (rozlewaja sie, jesli ich nie zbijesz)
            for r, c in self.boss_cells(3):
                self.poison.add((r, c))
                hit.append((r, c))
            self.poison_cleaned = True
        elif sk == 'chain':                              # skuwa kamienie lancuchami
            for r, c in self.boss_cells(3, lambda g: not g.lock):
                self.grid[r][c].lock = 1
                hit.append((r, c))
        elif sk == 'curse':                              # klatwa: miesza kolory kamieni
            for r, c in self.boss_cells(6):
                ks = list(range(self.kinds))
                random.shuffle(ks)
                if self.recolor_safe(r, c, ks):
                    hit.append((r, c))
        elif sk == 'drain':                              # wysysa: drugi zwykly atak
            if self.mode == 'classic':
                self.moves_left = max(1, self.moves_left - 1)
            elif self.mode == 'timed':
                self.time_left = max(3.0, self.time_left - 3)
        elif sk == 'heal':                               # regeneracja: odzyskuje czesc zycia
            span = max(1, self.lvl_goal - self.lvl_start)
            self.lvl_goal += int(span * 0.08)
            self.boss_txt.append(["+8%", bx, by - 60 * self.u, 0.0])
        col = b['tint']
        for r, c in hit:
            g = self.grid[r][c]
            if g:
                g.flash = 1.0
                g.spin = 1.0
            p = self.cam.project(self.wx(c), self.wx(r), GEM_Z)
            if p:
                self.boss_fx.append([p[0], p[1], -random.uniform(0, 0.15), col, 'attack', bx, by])
            self.ring(self.wx(c), self.wx(r), 0.2, 1.6, col, 0.5)
        return sk

    def bolts_screen(self, x0, y0, x1, y1):
        for _ in range(3):
            self.boss_fx.append([x1, y1, -random.uniform(0, 0.1), (255, 80, 120), 'attack', x0, y0])

    def boss_defeated(self):
        """Boss rozbity: lancuch eksplozji, rozprysk krysztalow, blysk."""
        b = self.boss
        self.bosses_beaten += 1
        self.earn(50, 0.0, -2.0)
        self.achieve('boss1')
        st = self.progress['stats']
        st['bosses'] = st.get('bosses', 0) + 1
        if st['bosses'] >= 5:
            self.achieve('boss5')
        if b['moves'] < 5:                               # boss nie zdazyl zaatakowac
            self.achieve('h_flawless')
        if self.bosses_beaten >= 3:
            self.achieve('boss3')
        b['dead'] = self.t
        bx, by, bs = self.boss_pos()
        self.sfx.play('mega')
        self.sfx.play('roar', 0.9)
        self.voice.say('boss_down', 0.3)
        self.do_flash(0.55, (255, 255, 255))
        self.shake = max(self.shake, 1.4)
        self.hitstop(0.25)
        self.request_shatter(bx, by)
        for i in range(int(8 * self.fxm) + 3):
            self.fw_burst(bx + random.uniform(-1, 1) * bs, by + random.uniform(-0.5, 0.8) * bs,
                          random.uniform(0.8, 1.6), True, random.choice(['sphere', 'ring', 'palm', 'crossette']),
                          random.choice([b['tint'], GOLD, (255, 255, 255)]))
        self.nova(front=True)
        self.debris_burst(bx, by, 30)
        self.wave(bx, by, 1.2, b['tint'])
        self.crack(bx, by, 0.8)
        self.barrage(int(10 * self.fxm), front=True)
        self.banners = [x for x in self.banners if x['combo']]

    def draw_boss_fx(self):
        if not self.boss_fx and not self.boss_txt:
            return
        u = self.u
        if self.boss:
            bx, by, bs = self.boss_pos()
        else:
            bx, by, bs = self.ow / 2, 0, 0
        for f in self.boss_fx:
            t = f[2]
            if t < 0:
                continue
            k = 1 - t / 0.35
            if len(f) > 4:                               # piorun bossa w plansze / panel
                self.zigzag(f[5], f[6], f[0], f[1], 10, 40 * u, f[3], 255 * k, 6 * u)
                self.add(self.t_glow, f[0], f[1], 160 * u, f[3], 220 * k)
            else:                                        # promien z kamienia w bossa
                self.zigzag(f[0], f[1], bx, by, 6, 18 * u, f[3], 230 * k, 4 * u)
                self.add(self.t_glow, f[0], f[1], 70 * u, f[3], 200 * k)
                self.add(self.t_glow, bx, by, bs * 0.8, f[3], 120 * k)
        for txt, x, y, t in self.boss_txt:
            k = t / 1.2
            self.text(txt, x, y - k * 60 * u, 40 * u * (1 + max(0, 0.15 - t) * 3), (255, 120, 140),
                      alpha=255 * min(1, (1 - k) * 3), depth=3)

    # --- rysowanie efektow ekranowych --------------------------------------
    def seg(self, tex, x1, y1, x2, y2, w, col, alpha):
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1 or alpha <= 0:
            return
        w = max(1, int(w))
        tex.color, tex.alpha = col, max(0, min(255, int(alpha)))
        tex.draw(dstrect=(int(x1), int(y1 - w / 2), int(L + w * 0.3) + 1, w),
                 angle=math.degrees(math.atan2(y2 - y1, x2 - x1)), origin=(0, w // 2))

    def zigzag(self, x1, y1, x2, y2, n, jit, col, alpha, w):
        pts = self.bolt_path((x1, y1), (x2, y2), 3, jit / max(1.0, math.hypot(x2 - x1, y2 - y1)) * 2.2)
        self.bolt_draw(pts, w * 1.6, col, alpha)

    def strip(self, pts, w, col, alpha, taper=0.0, tex=None):
        """Ciagla wstega przez punkty (bez przerw i kropek na zalamaniach); taper - zwezenie ku koncowi."""
        n = len(pts)
        if n < 2 or alpha <= 1:
            return
        nrm = []
        for i in range(n):
            a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy) or 1.0
            nrm.append((-dy / L, dx / L))
        tex = tex or self.t_bolt
        tex.color, tex.alpha = tuple(int(c) for c in col[:3]), max(0, min(255, int(alpha)))
        for i in range(n - 1):
            h0 = w * 0.5 * (1 - taper * i / (n - 1))
            h1 = w * 0.5 * (1 - taper * (i + 1) / (n - 1))
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            (ax, ay), (bx, by) = nrm[i], nrm[i + 1]
            tex.draw_quad((x0 + ax * h0, y0 + ay * h0), (x1 + bx * h1, y1 + by * h1),
                          (x1 - bx * h1, y1 - by * h1), (x0 - ax * h0, y0 - ay * h0),
                          (0, 0), (1, 0), (1, 1), (0, 1))

    def bolt_draw(self, pts, w, col, alpha, taper=0.0):
        """Piorun w trzech warstwach: fioletowa poswiata, kolorowy kanal, biale jadro."""
        halo = (int(col[0] * 0.6 + 60), int(col[1] * 0.4 + 30), 255)
        self.strip(pts, w * 4.0, halo, alpha * 0.4, taper)
        self.strip(pts, w * 1.7, col, alpha * 0.95, taper)
        self.strip(pts, w * 0.6, (255, 255, 255), alpha, taper)

    def bolt_path(self, p0, p1, depth, disp, rng=random):
        pts = [p0, p1]
        d = disp * math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        for _ in range(depth):
            new = [pts[0]]
            for a, b in zip(pts, pts[1:]):
                dx, dy = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dy) or 1
                off = rng.uniform(-d, d)
                new += [((a[0] + b[0]) / 2 - dy / L * off, (a[1] + b[1]) / 2 + dx / L * off), b]
            pts = new
            d *= 0.55
        return pts

    def draw_path(self, pts, widths, col, alpha):
        self.bolt_draw(pts, widths, col, alpha)
        if alpha > 30:                                   # rozjarzone punkty zalaman
            for q in pts[::3]:
                self.add(self.t_glow, q[0], q[1], widths * 3, col, alpha * 0.35)

    def charged_fx(self, gem, x, y, cell, col=STORM_COL):
        """Naladowany kamien burzy: elektryczna kula, pierscien plazmy, migajace rozgalezione wyladowania
        i co chwile iskra przeskakujaca na sasiedni kamien."""
        t = self.t
        h = (id(gem) >> 4) % 9973
        fl = random.Random(int(t * 24) * 7919 + h).random()          # migotanie 24 razy na sekunde
        self.add(self.t_ring, x, y, cell * (1.25 + 0.06 * math.sin(t * 9)), col, 150 + 80 * fl, t * 160)
        self.add(self.t_ring, x, y, cell * 0.95, (180, 160, 255), 110, -t * 230)
        # krotkie wyladowania wokol kamienia - kazde zyje ulamek sekundy, potem pojawia sie gdzie indziej
        for i in range(5):
            ph = t * 1.0 + i * 0.237 + h * 0.01
            per = 0.13 + 0.03 * (i % 3)
            ep, age = int(ph / per), (ph % per) / per
            rng = random.Random(ep * 131 + i * 17 + h)
            if rng.random() < 0.25:
                continue
            a = rng.uniform(0, 2 * math.pi)
            r0, r1 = cell * 0.18, cell * rng.uniform(0.62, 1.05)
            bend = rng.uniform(-0.6, 0.6)
            p0 = (x + math.cos(a) * r0, y + math.sin(a) * r0)
            p1 = (x + math.cos(a + bend) * r1, y + math.sin(a + bend) * r1)
            pts = self.bolt_path(p0, p1, 4, 0.2, rng)
            al = 255 * (1 - age) ** 0.7 * (0.75 + 0.25 * rng.random())
            w = max(3.0, cell * 0.085)
            self.bolt_draw(pts, w, col, al, taper=0.7)
            if rng.random() < 0.7:                       # odgalezienie
                k = rng.randrange(len(pts) // 3, len(pts) * 2 // 3)
                q0 = pts[k]
                ba = a + bend + rng.choice((-1, 1)) * rng.uniform(0.5, 1.1)
                ln = cell * rng.uniform(0.2, 0.4)
                self.bolt_draw(self.bolt_path(q0, (q0[0] + math.cos(ba) * ln, q0[1] + math.sin(ba) * ln), 3, 0.25, rng),
                               w * 0.6, col, al * 0.8, taper=0.8)
            self.add(self.t_glow, p1[0], p1[1], cell * 0.35, (180, 210, 255), al * 0.8)
            self.add(self.t_star, p1[0], p1[1], cell * 0.3, (255, 255, 255), al, t * 300 + i * 50)
        # iskra przeskakuje na sasiada
        ph = t / 1.4 + h * 0.13
        ep, age = int(ph), (ph % 1.0) * 1.4
        if age < 0.2:
            rng = random.Random(ep * 977 + h)
            dr, dc = rng.choice(((0, 1), (0, -1), (1, 0), (-1, 0)))
            if 0 <= gem.y + dr < N and 0 <= gem.x + dc < N:
                q = self.cam.project(self.wx(gem.x + dc), self.wx(gem.y + dr), GEM_Z + gem.z)
                if q:
                    k = 1 - age / 0.2
                    flick = random.Random(int(t * 30) + h).random()
                    pts = self.bolt_path((x, y), q[:2], 5, 0.18, random.Random(int(t * 20) + h))
                    self.bolt_draw(pts, max(4.0, cell * 0.11), col, 255 * k * (0.6 + 0.4 * flick))
                    self.add(self.t_glow, q[0], q[1], cell * 1.1, col, 220 * k)
                    self.add(self.t_star, q[0], q[1], cell * 0.8, (255, 255, 255), 255 * k, t * 400)
                    if self.zap_ep.get(h) != ep:
                        self.zap_ep[h] = ep
                        self.sfx.play('zap', 0.25)

    def draw_screen_fx(self):
        oh, u = self.oh, self.u
        for sx, sy, t, dur, size, col in self.waves:          # fale uderzeniowe (tecza na brzegach)
            k = t / dur
            if k < 0:
                continue
            sz = size * ease(k)
            a = 210 * (1 - k)
            if col:
                self.add(self.t_ring, sx, sy, sz, col, a)
            else:
                for f, c in ((1.0, (255, 80, 80)), (0.96, (80, 255, 110)), (0.92, (90, 140, 255))):
                    self.add(self.t_ring, sx, sy, sz * f, c, a)
        for st in self.strikes:                                # pioruny z nieba
            if st['t'] < 0:
                continue
            k = st['t'] / st['dur']
            p = self.cam.project(st['x'], st['y'], GEM_Z)
            if p is None:
                continue
            a = 255 * (1 - k) * (0.55 + 0.45 * random.random())
            top = (p[0] + st['ox'] * oh, -0.08 * oh)
            path = self.bolt_path(top, p[:2], 6, 0.22)
            self.draw_path(path, 0.016 * oh, st['col'], a)
            for _ in range(3):                                 # odgalezienia
                i = random.randrange(2, len(path) - 4)
                bx, by = path[i]
                ang = math.atan2(p[1] - by, p[0] - bx) + random.uniform(-0.9, 0.9)
                ln = random.uniform(0.06, 0.16) * oh
                br = self.bolt_path((bx, by), (bx + math.cos(ang) * ln, by + math.sin(ang) * ln), 4, 0.3)
                self.draw_path(br, 0.007 * oh, st['col'], a * 0.8)
            self.add(self.t_glow, p[0], p[1], 0.3 * oh * (1 - k * 0.5), st['col'], a * 0.8)
            self.add(self.t_glow, p[0], p[1], 0.12 * oh, (255, 255, 255), a * 0.8)
            self.add(self.t_glow, top[0], 0, 0.3 * oh, st['col'], a * 0.6)
        for c in self.cracks:                                  # pekniecia ekranu
            k = c['t'] / c['dur']
            fade = 1 - k * k
            if c['t'] < 0.12:
                self.add(self.t_glow, c['x'], c['y'], c['s'] * 1.2, (220, 235, 255), 255 * (1 - c['t'] / 0.12))
            for x1, y1, x2, y2, w in c['segs']:
                self.seg(self.t_white, x1, y1, x2, y2, w * 1.6, (0, 0, 10), 170 * fade)
                self.seg(self.t_beam, x1, y1, x2, y2, w * 3.0, (190, 225, 255), 230 * fade)
        for d in self.debris:
            if d['t'] < 0:
                continue
            k = d['t'] / d['dur']
            if d['mode'] == 'shard':
                self.draw_gem_px(d['kind'], d['x'], d['y'], d['s'], d['rot'], 255 * (1 - k) ** 0.7)
            elif d['mode'] == 'find':
                e = ease_io(k)
                x = d['x0'] + (d['x1'] - d['x0']) * e
                y = d['y0'] + (d['y1'] - d['y0']) * e - math.sin(math.pi * e) * d['bend']
                sz = 90 * u * (1 + 0.5 * math.sin(math.pi * k))
                self.add(self.t_glow, x, y, sz * 1.8, FIND_COL[d['fid']], 220 * (1 - k * 0.5))
                tex = self.t_find[d['fid']]
                tex.color, tex.alpha = (255, 255, 255), 255
                tex.draw(dstrect=(int(x - sz / 2), int(y - sz / 2), int(sz), int(sz)), angle=k * 360)
            elif d['mode'] == 'bfly':
                x = d['x'] + d['vx'] * d['t'] + math.sin(d['t'] * 5 + d['ph']) * 40 * u
                y = d['y'] + d['vy'] * d['t']
                flap = 0.5 + 0.5 * math.sin(d['t'] * 16 + d['ph'])
                sz = 100 * u * (1 + d['t'] * 0.6)
                hd = math.atan2(d['vx'] + math.cos(d['t'] * 5 + d['ph']) * 200 * u, -d['vy']) * 0.6
                self.draw_bfly(x, y, sz, d['col'], d.get('col2', (255, 255, 255)), flap, hd, 255 * (1 - k * k))
                if random.random() < 0.5:                # pylek z skrzydel
                    self.add(self.t_star, x + random.uniform(-1, 1) * sz * 0.4, y + sz * 0.3, sz * 0.18,
                             d['col'], 200 * (1 - k), self.t * 300)
            else:
                e = ease_io(k)
                x = d['x0'] + (d['x1'] - d['x0']) * e
                y = d['y0'] + (d['y1'] - d['y0']) * e - math.sin(math.pi * e) * d['bend']
                self.add(self.t_glow, x, y, 70 * u, (255, 220, 120), 230)
                self.add(self.t_star, x, y, 60 * u, (255, 255, 255), 255, self.t * 200)

    def draw_bfly(self, x, y, size, col, col2, flap, heading=0.0, alpha=255, glow=True):
        """Motyl 3D: dwa skrzydla obracane wokol tulowia (trzepot w perspektywie), oczka w drugim kolorze."""
        if alpha <= 0 or size < 2:
            return
        phi = 0.12 + 1.25 * flap ** 1.3                 # kat uniesienia skrzydel
        cw, sw = math.cos(phi), math.sin(phi)
        W, H = size * 0.52, size * 0.86
        lift = sw * W * 0.32
        ch, sh = math.cos(heading), math.sin(heading)
        P = lambda px, py: (x + px * ch - py * sh, y + px * sh + py * ch)
        if glow:
            self.add(self.t_glow, x, y, size * 1.5, col, 0.45 * alpha * (0.6 + 0.4 * cw))
        a = int(alpha)
        shade = 0.55 + 0.45 * cw
        wc = tuple(int(v * shade) for v in col) + (a,)
        sc = tuple(int(v * (0.4 + 0.6 * cw)) for v in col2) + (a,)
        for side in (-1, 1):
            p0, p1 = P(0, -H / 2), P(0, H / 2)
            p2, p3 = P(side * W * cw, H / 2 - lift), P(side * W * cw, -H / 2 - lift)
            for tex, mc in ((self.t_wing, wc), (self.t_wspots, sc)):
                tex.color, tex.alpha = (255, 255, 255), 255
                tex.draw_quad(p0, p1, p2, p3, (0, 0), (0, 1), (1, 1), (1, 0), mc, mc, mc, mc)
        bw, bh = size * 0.13, size * 0.62
        self.t_bbody.color, self.t_bbody.alpha = (255, 255, 255), a
        self.t_bbody.draw(dstrect=(int(x - bw / 2), int(y - bh * 0.42), int(bw), int(bh)),
                          angle=math.degrees(heading), origin=(int(bw / 2), int(bh * 0.42)))

    @staticmethod
    def fly_kind(gem):
        """Kolor motyla = kolor kamienia, ktory go niesie (motyl nie zmienia kamienia); gdy kamien stal sie
        pryzmatem - kolor zapamietany przy pojawieniu."""
        if gem.kind == PRISM and gem.fly is not True and gem.fly:
            return gem.fly - 1
        return gem.kind

    def bfly_colors(self, kind):
        """Motyl ma kolor kamienia, na ktorym sie pojawil (skrzydla w kolorze kamienia, jasniejsze wzory)."""
        c = GEM_UI[kind % len(GEM_UI)]
        return c, tuple(int(v + (255 - v) * 0.6) for v in c)

    def draw_butterfly_on(self, gem, x, y, cell):
        """Motyl siedzacy na kamieniu: krazy osemkami, trzepocze, przy gornej krawedzi miga na czerwono."""
        danger = gem.y < 1.5
        t = self.t
        ph = (gem.x * 1.7 + gem.y * 0.9)
        col, col2 = self.bfly_colors(self.fly_kind(gem))
        if danger and int(t * 4) % 2 == 0:
            col, col2 = (255, 70, 90), (255, 200, 90)
        fx = math.sin(t * 1.3 + ph) * cell * 0.12
        fy = math.sin(t * 2.6 + ph) * cell * 0.06 - cell * 0.14
        heading = math.sin(t * 1.1 + ph) * 0.3
        sp = 13 if danger else 8.5
        flap = 0.5 + 0.5 * math.sin(t * sp + ph + 0.8 * math.sin(t * 1.7 + ph))
        self.t_shadow.color, self.t_shadow.alpha = (0, 0, 0), 90
        sw_ = cell * 0.55
        self.t_shadow.draw(dstrect=(int(x + fx * 0.6 - sw_ / 2), int(y + cell * 0.1 - sw_ * 0.2), int(sw_), int(sw_ * 0.4)))
        if danger:
            self.add(self.t_glow, x + fx, y + fy, cell * 1.6, (255, 60, 80), 160)
        self.draw_bfly(x + fx, y + fy, cell * 0.95, col, col2, flap, heading)

    def draw_ice(self):
        """Lod: bryly 3D rosnace od dolu (na poczatku po dwie kolumny) - szron, pekniecia rozblyskujace
        przy kazdym uderzeniu, sople na krawedzi, iskry w lodzie i mrozna mgla nad frontem."""
        ex, ey, _ = self.cam.eye()
        t, z1 = self.t, 1.08
        pulse = 0.5 + 0.5 * math.sin(t * 5)
        nv = dg.ICE_VARIANTS
        ice = self.ice
        cracks = getattr(self, 'ice_crack', [0.0] * N)
        for grp in self.ice_groups():
            c0, c1 = grp[0], grp[-1]
            h = max(ice[c] for c in grp)
            if h < 0.02:
                continue
            wide = len(grp)
            x0, x1 = c0 - 4 + 0.02, c1 - 3 - 0.02
            yt, yb = 4 - h, 4.0
            danger = h > 6
            crk = max(cracks[c] for c in grp)
            if danger:                                        # lod tuz pod szczytem - czerwone ostrzezenie
                tint = (255, int(150 + 70 * pulse), int(150 + 70 * pulse))
            else:
                tint = (255, 255, 255)
            deep = (int(tint[0] * 0.55), int(tint[1] * 0.72), tint[2])
            # sciany boczne: tylko czesc wystajaca ponad lod sasiedniej bryly (albo brzeg planszy)
            for xs, nx, nb in ((x0, -1, c0 - 1), (x1, 1, c1 + 1)):
                hn = ice[nb] if 0 <= nb < N else 0.0
                if hn >= h or nx * (ex - xs) <= 0:
                    continue
                ybot = 4 - hn
                self.quad3(self.t_ice, ((xs, yt, 0), (xs, ybot, 0), (xs, ybot, z1), (xs, yt, z1)),
                           [deep + (150,), deep + (150,), tint + (200,), tint + (200,)],
                           uv=((0, 0), (0.25 * (ybot - yt) / N, 0), (0.25 * (ybot - yt) / N, 0.3), (0, 0.3)))
            # sciana frontu (od strony gornej czesci planszy) z peknieciami
            if ey < yt:
                u0 = (c0 % nv) / nv
                fr = ((x0, yt, 0), (x1, yt, 0), (x1, yt, z1), (x0, yt, z1))
                self.quad3(self.t_ice, fr, [deep + (170,), deep + (170,), tint + (230,), tint + (230,)],
                           uv=((u0, 0.6), (u0 + wide / nv, 0.6), (u0 + wide / nv, 1), (u0, 1)))
                ca = int(70 + 185 * crk)
                self.quad3(self.t_crack, fr, [(150, 210, 255, ca)] * 4,
                           uv=((u0, 0.2), (u0 + wide / nv, 0.2), (u0 + wide / nv, 0.55), (u0, 0.55)))
            # wierzch: kafel lodu na kazde pole (ostatnie - przyciete do frontu) i pekniecia
            for c in grp:
                cx0 = c - 4 + (0.02 if c == c0 else 0.0)
                cx1 = c - 3 - (0.02 if c == c1 else 0.0)
                for k in range(int(math.ceil(h - 1e-6))):
                    cb = 4 - k
                    ct = max(yt, cb - 1)
                    frac = cb - ct
                    v = ((c * 7 + k * 3) % nv) / nv
                    depth = min(1.0, (k + 1) / 5)             # glebiej (nizej) - bardziej niebieski
                    cm = tuple(int(tint[i] * (1 - 0.18 * depth * (i < 2))) for i in range(3))
                    quad = ((cx0, ct, z1), (cx1, ct, z1), (cx1, cb, z1), (cx0, cb, z1))
                    self.quad3(self.t_ice, quad, [cm + (240,)] * 4,
                               uv=((v, 1 - frac), (v + 1 / nv, 1 - frac), (v + 1 / nv, 1), (v, 1)))
                    vc = ((c * 5 + k * 11) % nv) / nv
                    near = max(0.0, 1 - (h - k - 1) / 2.0)    # pekniecia najmocniej przy froncie
                    ca = int(25 + 60 * near + 200 * crk * near + (50 * pulse if danger else 0))
                    self.quad3(self.t_crack, quad, [(170, 225, 255, min(255, ca))] * 4,
                               uv=((vc, 1 - frac), (vc + 1 / nv, 1 - frac), (vc + 1 / nv, 1), (vc, 1)))
            if crk > 0.05:                                    # rozblysk swiezego pekniecia
                self.flat(self.t_glow, (x0 + x1) / 2, yt + 0.4, z1 + 0.02, 1.6 * wide, (170, 220, 255), 200 * crk)
            # sople / szron wystajacy z frontu
            n_ic = 5 * wide
            for i in range(n_ic):
                hsh = (c0 * 131 + i * 71) % 97 / 97
                px = x0 + (i + 0.5) * (x1 - x0) / n_ic + (hsh - 0.5) * 0.08
                ln = 0.1 + 0.2 * hsh + 0.03 * math.sin(t * 2 + i + c0)
                wd = 0.06 + 0.03 * hsh
                self.quad3(self.t_white, ((px - wd, yt + 0.02, z1), (px + wd, yt + 0.02, z1),
                                          (px + 0.005, yt - ln, z1), (px - 0.005, yt - ln, z1)),
                           [tint + (225,), tint + (225,), (200, 235, 255, 40), (200, 235, 255, 40)])
                if (int(t * 0.7 + hsh * 5) % 6) == 0 and hsh > 0.6:         # kropla na koncu sopla
                    self.bill(self.t_glow, px, yt - ln - 0.03, z1, 0.18, (200, 240, 255), 200)
            # lsniaca krawedz frontu i poswiata
            self.polyline3([(x0, yt, z1), (x1, yt, z1)], (240, 252, 255), 240, 0.05)
            self.flat(self.t_glow, (x0 + x1) / 2, yt, z1, 1.4 * wide, (120, 190, 255) if not danger else (255, 90, 90),
                      70 + 50 * pulse)
            # iskry migoczace w lodzie
            for c in grp:
                for k in range(int(h) + 1):
                    hsh = ((c * 53 + k * 29) % 89) / 89
                    ph = (t * 0.45 + hsh) % 1.0
                    if ph < 0.18:
                        sy_ = 4 - k - 0.15 - 0.7 * ((hsh * 7) % 1)
                        if sy_ < yt:
                            continue
                        a = math.sin(ph / 0.18 * math.pi)
                        self.bill(self.t_star, c - 4 + 0.15 + 0.7 * hsh, sy_, z1 + 0.02, 0.45 * a, (220, 245, 255),
                                  255 * a, t * 90)
            # mrozna mgla nad frontem
            for i in range(2):
                drift = math.sin(t * 0.35 + c0 * 1.7 + i * 2.1)
                self.flat(self.t_smoke, (x0 + x1) / 2 + drift * 0.35, yt - 0.15 - 0.25 * i, z1 + 0.1 + 0.15 * i,
                          1.3 * wide + 0.3 * i, (210, 235, 255), 45 - 15 * i, t * 0.2 + c0)

    def draw_board_gem(self, gem, p):
        cell = p[2]
        x, y = p[0], p[1]
        if gem.special:
            pulse = 0.5 + 0.5 * math.sin(self.t * 5)
            col = GEM_UI[gem.kind]
            if gem.special == 'bomb':
                self.add(self.t_glow, x, y, cell * (1.6 + 0.25 * pulse), col, 160 + 80 * pulse)
                self.add(self.t_fire, x, y, cell * 1.3, (255, 160, 60), 120 + 60 * pulse, self.t * 50)
            elif gem.special == 'star':
                self.add(self.t_glow, x, y, cell * 1.7, col, 170)
                self.add(self.t_spark, x, y, cell * (2.0 + 0.25 * pulse), (255, 255, 255), 210, self.t * 40)
                self.add(self.t_spark, x, y, cell * 1.5, col, 210, 45 - self.t * 60)
            elif gem.special == 'storm':                 # elektryczna kula pod kamieniem (migocze)
                fl = random.Random(int(self.t * 24) * 7919 + (id(gem) >> 4) % 9973).random()
                self.add(self.t_glow, x, y, cell * (2.2 + 0.4 * fl), (90, 110, 255), 200 + 50 * fl)
                self.add(self.t_glow, x, y, cell * 1.3, (170, 210, 255), 110 + 80 * fl)
            else:
                rc = rainbow_col(self.t * 0.5)
                self.add(self.t_glow, x, y, cell * (1.8 + 0.25 * pulse), rc, 230)
                self.add(self.t_rays, x, y, cell * 2.6, rc, 140, self.t * 40)
        if gem.bonus == 'mult':                          # kamien z mnoznikiem: poswiata i promienie pod spodem
            col = self.mult_col(self.mult + 1)
            blink = 0.5 + 0.5 * math.sin(self.t * (22 if self.mult_life < 3 else 7))
            self.add(self.t_rays, x, y, cell * 2.6, col, 170, self.t * 60)
            self.add(self.t_glow, x, y, cell * (2.0 + 0.3 * blink), col, 200 + 55 * blink)
        if gem.lock:
            self.chain_fx(gem, x, y, cell, front=False)
        sq = gem.squash
        self.draw_gem_px(gem.kind, x, y, GEM_SIZE * cell, gem.rot, 255, 1 + 0.14 * sq, 1 - 0.14 * sq)
        if self.fxm >= 1:
            self.draw_gem_glass(gem, x, y, cell)
        if gem.special == 'bomb':
            for i in range(3):
                a = self.t * 3 + i * 2.094
                self.add(self.t_spark, x + math.cos(a) * cell * 0.38, y + math.sin(a) * cell * 0.25,
                         cell * 0.34, (255, 220, 150), 230)
        if gem.special == 'storm':                          # naladowany kamien: wyladowania elektryczne
            self.charged_fx(gem, x, y, cell)
        if gem.lock:
            self.chain_fx(gem, x, y, cell, front=True)
        if self.settings.get('colorblind') and gem.kind < KINDS:      # symbol koloru dla daltonistow
            sz = cell * 0.3
            sx_, sy_ = x + cell * 0.27, y + cell * 0.27
            self.rounded(sz, sz, (15, 10, 30, 220), (255, 255, 255, 200), radius=sz / 2).draw(
                dstrect=(int(sx_ - sz / 2), int(sy_ - sz / 2), int(sz), int(sz)))
            ts = self.t_sym[gem.kind]
            ts.color, ts.alpha = (255, 255, 255), 255
            ts.draw(dstrect=(int(sx_ - sz * 0.35), int(sy_ - sz * 0.35), int(sz * 0.7), int(sz * 0.7)))
        if gem.fire:                                     # podpalony: plomienie rysowane nad plansza
            self.__dict__.setdefault('fire_draw', []).append((x, y, cell, gem.fire, (id(gem) >> 4) % 97))
        if gem.timer:
            pulse = 0.5 + 0.5 * math.sin(self.t * (6 if gem.timer > 3 else 14))
            self.add(self.t_glow, x, y, cell * (1.5 + 0.3 * pulse), (255, 60, 40), 200)
            self.add(self.t_ring, x, y, cell * 1.05, (255, 90, 60), 150 + 100 * pulse, self.t * 90)
            rc = cell * 0.36
            self.rounded(rc * 2, rc * 1.3, (40, 0, 0, 230), (255, 120, 90, 255), radius=rc * 0.5).draw(
                dstrect=(int(x - rc), int(y + cell * 0.12), int(rc * 2), int(rc * 1.3)))
            self.text(str(max(0, gem.timer)), x, y + cell * 0.12 + rc * 0.65, cell * 0.36,
                      (255, 230, 120) if gem.timer > 3 else (255, 90, 90), shadow=False)
        if gem.fly:
            self.draw_butterfly_on(gem, x, y, cell)
        if gem.bonus == 'mult':
            self.draw_mult_badge(gem, x, y, cell)
        elif gem.bonus:
            bx_, by_ = x + cell * 0.3, y - cell * 0.32
            pulse = 0.5 + 0.5 * math.sin(self.t * 6)
            col = {'x2': (255, 200, 60), 'time': (90, 230, 140), 'gold': (255, 230, 90),
                   'moves': (120, 200, 255)}[gem.bonus]
            self.add(self.t_glow, bx_, by_, cell * (0.75 + 0.15 * pulse), col, 255)
            self.rounded(cell * 0.46, cell * 0.3, col + (255,), (255, 255, 255, 230), radius=cell * 0.15).draw(
                dstrect=(int(bx_ - cell * 0.23), int(by_ - cell * 0.15), int(cell * 0.46), int(cell * 0.3)))
            self.text(BONUS_TEXT[gem.bonus], bx_, by_, cell * 0.2, (60, 20, 0), shadow=False)
        if gem.flash > 0:
            self.add(self.t_glow, x, y, cell * (1.3 + (1 - gem.flash)), (255, 255, 255), 255 * gem.flash)

    def draw_beam(self, f, k):
        x, y, col = f['x'], f['y'], f['col']
        a = int(255 * (1 - k))
        L = 4.6
        for w, tint in ((0.75 * (1 - k) + 0.05, col), (0.3 * (1 - k) + 0.03, (255, 255, 255))):
            m = (tint[0], tint[1], tint[2], a)
            self.quad3(self.t_beam, ((-L, y - w, 0.3), (L, y - w, 0.3), (L, y + w, 0.3), (-L, y + w, 0.3)),
                       (m, m, m, m))
            self.quad3(self.t_beam, ((x - w, -L, 0.3), (x + w, -L, 0.3), (x + w, L, 0.3), (x - w, L, 0.3)),
                       (m, m, m, m), uv=((0, 0), (0, 1), (1, 1), (1, 0)))
        # trzaskajace wyladowania wzdluz promieni
        for hor in (True, False):
            pts = []
            for i in range(13):
                s = -4.5 + i * 0.75
                j = random.uniform(-0.18, 0.18) * (1 - k)
                h = 0.35 + random.uniform(0, 0.3)
                pts.append((s, y + j, h) if hor else (x + j, s, h))
            self.polyline3(pts, (255, 255, 255), a, 0.12)
        self.bill(self.t_glow, x, y, 0.5, 3.5 * (1 - k * 0.5), (255, 255, 255), a)

    def polyline3(self, pts, col, alpha, width):
        prev = None
        for p3 in pts:
            p = self.cam.project(*p3)
            if p and prev:
                L = math.hypot(p[0] - prev[0], p[1] - prev[1])
                if L > 1:
                    ang = math.degrees(math.atan2(p[1] - prev[1], p[0] - prev[0]))
                    w = max(2, width * p[2])
                    self.t_beam.color, self.t_beam.alpha = col, int(alpha)
                    self.t_beam.draw(dstrect=(int(prev[0]), int(prev[1] - w / 2), int(L + w * 0.3), int(w)),
                                     angle=ang, origin=(0, int(w / 2)))
            prev = p

    def draw_bolts(self):
        for b in self.bolts:
            if b['t'] < 0:
                continue
            k = b['t'] / b['dur']
            a = 255 * (1 - k)
            pts = []
            n = 7
            for i in range(n + 1):
                f = i / n
                j = 0 if i in (0, n) else 0.35
                pts.append((b['x'] + (b['x2'] - b['x']) * f + random.uniform(-j, j),
                            b['y'] + (b['y2'] - b['y']) * f + random.uniform(-j, j),
                            GEM_Z + math.sin(math.pi * f) * 1.2 + random.uniform(-j, j) * 0.5))
            rc = b.get('col') or rainbow_col(self.t * 2 + b['x2'] * 0.1, 170, 85)
            self.polyline3(pts, rc, a, 0.5)
            self.polyline3(pts, (255, 255, 255), a, 0.16)
            self.bill(self.t_glow, b['x2'], b['y2'], GEM_Z, 1.2, rc, a)

    def draw_particles(self):
        cam = self.cam
        for p in self.particles:
            if p.mode == 'gem' or p.wait > 0:
                continue
            q = cam.project(p.x, p.y, p.z)
            if q is None:
                continue
            k = p.life / p.max
            s = q[2]
            if p.mode == 'shard':
                self.draw_shard(p, k)
            elif p.mode in ('link', 'padlock'):
                tex = self.t_link if p.mode == 'link' else self.t_padlock
                w_ = p.size * s
                tex.color, tex.alpha = p.color, int(255 * min(1.0, p.life * 2.5))
                tex.draw(dstrect=(int(q[0] - w_ / 2), int(q[1] - w_ * (0.31 if p.mode == 'link' else 0.5)), int(w_),
                                  int(w_ * (0.62 if p.mode == 'link' else 1.0))), angle=p.ang)
            elif p.mode == 'flake':
                self.add(self.t_glow, q[0], q[1], p.size * s, p.color, 230 * min(1.0, p.life))
                if p.z <= 0.05:
                    self.add(self.t_star, q[0], q[1], p.size * s * 0.8, (255, 255, 255), 160 * min(1.0, p.life),
                             p.ang)
            elif p.mode == 'glint':
                self.add(p.tex, q[0], q[1], p.size * s * math.sin(math.pi * k), p.color, 230, p.ang * 0.2)
            elif p.mode == 'pop':
                e = 1 - k
                self.add(self.t_glow, q[0], q[1], s * (1.2 + e), p.color, 255 * k)
                self.draw_gem_px(p.kind, q[0], q[1], p.size * s * (1 + 0.6 * e), e * 0.5, 255 * k ** 1.5)
            elif p.mode == 'fire':
                e = 1 - k
                col = (p.color[0], int(p.color[1] * (0.4 + 0.6 * k)), int(p.color[2] * k))
                self.add(p.tex, q[0], q[1], p.size * s * (0.6 + e * 1.4), col, 255 * k, p.ang)
            elif p.mode == 'expl':
                f = min(EXPL_FRAMES - 1, int((1 - k) * EXPL_FRAMES))
                rr, cc = divmod(f, 4)
                sz = int(p.size * s)
                p.tex.color, p.tex.alpha = p.color, 255
                p.tex.draw(srcrect=(cc * 128, rr * 128, 128, 128),
                           dstrect=(int(q[0] - sz / 2), int(q[1] - sz / 2), sz, sz), angle=p.ang)
            elif p.mode == 'smoke':
                e = 1 - k
                p.tex.color, p.tex.alpha = p.color, int(150 * k * min(1, e * 4))
                sz = int(p.size * s * (0.6 + e * 1.6))
                p.tex.draw(dstrect=(int(q[0] - sz / 2), int(q[1] - sz / 2), sz, sz), angle=p.ang)
            else:
                self.add(p.tex, q[0], q[1], p.size * s * (0.5 + 0.5 * k), p.color, 255 * min(1, k * 1.5), p.ang)

    def draw_banners(self):
        u = self.u
        rx = (self.region[0] + self.region[2]) / 2
        for b in self.banners:
            t, dur = b['t'], b['dur']
            if b['combo']:
                continue                                 # napisy mocy rysuje draw_power_banners (nad blyskiem)
            if True:
                e_in = ease(t / 0.5)
                out = max(0.0, (t - (dur - 0.4)) / 0.4)
                z = (1 - e_in) * 3000 - out * 900
                a = 255 * (1 - out)
                cy = self.oh * 0.45
                self.add(self.t_glow, rx, cy, 1100 * u, THEMES[self.theme][2], 110 * (a / 255))
                bw = (self.region[2] - self.region[0]) * 0.95
                self.text3d(b['text'], rx, cy, z, 150 * u, [GOLD], depth=16, alpha=a, maxw=bw,
                            yaw=(1 - e_in) * 1.2 + math.sin(t * 2) * 0.08,
                            letter_yaw=lambda i, t=t: math.sin(t * 3 + i * 0.8) * 0.2)
                if b['sub']:
                    self.text3d(b['sub'], rx, cy + 130 * u, z * 0.8, 60 * u, [(235, 235, 255)], depth=6, alpha=a,
                                maxw=bw)


    # --- napisy mocy: chromowane litery na przyciemnionym pasie --------------------------------
    def power_banner(self, text, sub="", tier=2, col=GOLD, dur=None):
        """Napis mocy. Ranga: 1 - drobne (kaskada x2-3), 2 - moce i specjalne kamienie,
        3 - wielkie chwile (super kombo, mnoznik, ostatnie wybuchy); mniej wazny nie przerywa wazniejszego."""
        for b in self.banners:
            if b['combo'] and b.get('tier', 1) > tier and b['t'] < b['dur'] * 0.6:
                return                                   # wazniejszy napis jeszcze trwa
        self.banners = [b for b in self.banners if not b['combo']]
        self.banners.append({'text': text, 'sub': sub, 't': 0.0, 'dur': dur or BANNER_DUR[tier], 'combo': True,
                             'tier': tier, 'col': tuple(col)})

    def draw_power_banners(self):
        """Teczowe napisy mocy z przestrzennych liter (rysowane nad blyskiem ekranu, zeby nie ginely)."""
        u = self.u
        rx = (self.region[0] + self.region[2]) / 2
        for b in self.banners:
            if not b['combo']:
                continue
            t, dur = b['t'], b['dur']
            e_in = ease(t / 0.35)
            out = max(0.0, (t - (dur - 0.3)) / 0.3)
            z = (1 - e_in) * 1800 - out * 500
            a = 255 * (1 - out)
            cy = self.oh * 0.16
            cols = [GEM_UI[(i + int(self.t * 8)) % KINDS] for i in range(KINDS)]
            bw = (self.region[2] - self.region[0]) * 0.95
            self.text3d(b['text'], rx, cy, z, 100 * u, cols, depth=10, alpha=a, maxw=bw,
                        letter_yaw=lambda i, t=t, e=e_in: math.sin(t * 8 + i * 0.6) * 0.3 * (1 - e * 0.7),
                        letter_off=lambda i, t=t: (0, -abs(math.sin(t * 7 + i * 0.5)) * 18 * u, 0))
            self.text(b['sub'], rx, cy + 85 * u, 36 * u, (255, 255, 255), alpha=a, maxw=bw)

    # --- panele gry ------------------------------------------------------------
    def draw_hud(self):
        """Lewy panel na cala wysokosc: wynik w pierscieniu czasu/ruchow, etap i cel, mnoznik, statystyki,
        podpowiedz."""
        u = self.u
        e = ease(self.screen_t / 0.9)
        p = self.panel('hud', self.hud_w, self.hud_h)
        p.scale = self.hud_s
        if self.portrait:
            p.x, p.y, p.z = self.hud_x, 12 * u + self.hud_h * p.scale / 2 - (1 - e) * 600 * u, (1 - e) * 1200
            p.yaw = math.sin(self.t * 0.5) * 0.01
            p.pitch = -0.06 - (1 - e) * 1.4 + math.sin(self.t * 0.37) * 0.01
            rx, rcy, R = 185 * u, 170 * u, 118 * u
        else:
            p.x, p.y, p.z = self.hud_x - (1 - e) * 800 * u, self.oh / 2, (1 - e) * 1200
            p.yaw = 0.1 + (1 - e) * 1.4 + math.sin(self.t * 0.5) * 0.012
            p.pitch = math.sin(self.t * 0.37) * 0.01
            rx, rcy, R = self.hud_w / 2, 360 * u, 190 * u
        p.alpha = 255 * min(1, e * 2)
        pos = self.uproj(*p.corner(rx / p.w, rcy / p.h))   # gdzie na ekranie jest licznik (cel kul)
        self.hud_score_pos = pos[:2] if pos else None
        p.begin()
        w, H = p.w, p.h
        self.card(w, H)
        self.hud_fx(w, H, rx, rcy, R)
        mode = tr(MODE_NAMES['weekly' if self.mode == 'daily' and self.weekly else self.mode])
        if self.portrait:                                # kolumna z wynikiem po lewej, sekcja trybu po prawej
            self.hud_ring(rx, rcy, R)
            sx = 370 * u
            tx = sx + (w - sx) / 2
            self.wavy("DIAMENCIKI", sx + 165 * u, 48 * u, 34 * u, GOLD, anchor='center', depth=3)
            self.text(f"{mode}  ·  {tr(self.diff['name']).upper()}", w - 40 * u, 50 * u, 20 * u, (170, 170, 225),
                      anchor='right', maxw=280 * u)
            self.rounded(3 * u, H - 80 * u, (255, 215, 120, 90), radius=1).draw(
                dstrect=(int(sx - 10 * u), int(40 * u), max(1, int(3 * u)), int(H - 80 * u)))
            self.hud_oy = -345
            self.r.set_viewport((int(sx), 0, int(w - sx), int(H)))
            w, cx = w - sx, (w - sx) / 2
        else:
            cx = w / 2
            self.wavy("DIAMENCIKI", cx, 62 * u, 50 * u, GOLD, anchor='center', depth=3)
            self.text(f"{mode}  ·  {tr(self.diff['name']).upper()}", cx, 110 * u, 22 * u, (170, 170, 225),
                      maxw=w - 40 * u)
            self.hud_ring(cx, rcy, R)
            self.hud_divider(w, 605 * u)
            self.hud_oy = 180                            # sekcja trybu nizej - pod wiekszym pierscieniem
        if self.mode not in LEVEL_MODES:
            self.hud_special(w, cx)
        else:
            y = (470 + self.hud_oy) * u
            self.wavy(tr("ETAP {}", self.level) + ("  ·  BOSS" if self.boss else ""), 45 * u, y, 32 * u,
                      (255, 120, 140) if self.boss else GOLD, depth=3)
            self.text(tr("cel {}", self.fmt(self.lvl_goal)), w - 45 * u, y, 24 * u, (190, 190, 230), anchor='right')
            frac = (self.score - self.lvl_start) / max(1, self.lvl_goal - self.lvl_start)
            self.bar(45 * u, y + 26 * u, w - 90 * u, 34 * u, frac, THEMES[self.theme][2])
            if not self.boss:                            # kiedy nastepny boss
                nb = (self.level // BOSS_EVERY + 1) * BOSS_EVERY
                self.add(self.t_glow, 60 * u, (560 + self.hud_oy) * u, 60 * u, (255, 80, 110), 90 + 60 * math.sin(self.t * 3))
                self.text(tr("Następny boss: etap {}", nb), 85 * u, (560 + self.hud_oy) * u, 21 * u, (230, 160, 180), anchor='left')
            y = (615 + self.hud_oy) * u
            if self.mode == 'butterfly':                 # zycia - trzy motyle
                for i in range(LIVES):
                    alive = i < self.lives
                    flap = 0.5 + 0.5 * math.sin(self.t * 7 + i * 1.3) if alive else 0.15
                    bx_ = cx + (i - 1) * 100 * u
                    y = (625 + self.hud_oy) * u
                    c1, c2 = self.bfly_colors(i) if alive else ((70, 70, 90), (90, 90, 110))
                    self.draw_bfly(bx_, y, 80 * u, c1, c2, flap, math.sin(self.t + i) * 0.2, 255 if alive else 150,
                                   glow=alive)
        self.r.set_viewport(None)
        if self.portrait:                                # pion: mnoznik pod pierscieniem, podpowiedz w prawym rogu
            self.hud_oy = -310
            self.hud_mult(360 * u, 180 * u)
            w = p.w
            self.button(tr("Podpowiedź"), w - 290 * u, H - 92 * u, 250 * u, 64 * u, self.hint_button, px=24 * u,
                        bid=('hud', 'hint'))
            self.text(tr("H - podpowiedź  ·  Esc - pauza"), w - 320 * u, H - 60 * u, 18 * u, (160, 160, 215),
                      anchor='right')
            p.end()
            p.show()
            return
        self.hud_mult(w, cx)
        mult = self.mult > 1 or self.mult_t > 0 or self.mult_gem or self.mode in MULT_MODES
        self.hud_stats(w, cx, (990 if mult else 900) * u)
        self.hud_buttons(p, w, cx)

    def hud_divider(self, w, y, label=None):
        """Cienka zlota linia oddzielajaca sekcje panelu (opcjonalnie z napisem posrodku)."""
        u = self.u
        lw = (w - 90 * u) / 2 - (90 * u if label else 0)
        for x0, flip in ((45 * u, False), (w - 45 * u - lw, True)):
            self.rounded(lw, 3 * u, (255, 215, 120, 110), radius=1).draw(
                dstrect=(int(x0), int(y - 1.5 * u), int(lw), max(1, int(3 * u))))
        if label:
            self.text(label, w / 2, y, 20 * u, (255, 215, 140), shadow=False)
        else:
            self.add(self.t_star, w / 2, y, 34 * u, (255, 230, 160), 200, self.t * 30)

    def hud_fx(self, w, H, rx, rcy, R):
        """Zywy panel wyniku: kolorowa zorza, unoszace sie iskry, a przy kazdym zdobyciu punktow blysk,
        fala i promienie za pierscieniem (im wiekszy przyrost i kaskada, tym mocniej)."""
        u, t = self.u, self.t
        last = self.__dict__.get('hud_fx_t', t)
        dt = max(0.0, min(0.1, t - last))
        self.hud_fx_t = t
        prev = self.__dict__.get('hud_prev', self.score)
        gain = self.score - prev
        self.hud_prev = self.score
        fl = self.__dict__.get('hud_flash', 0.0)
        waves = self.__dict__.setdefault('hud_waves', [])
        if gain > 0:
            fl = min(1.6, fl + 0.35 + gain / 400)
            self.hud_flash_col = rainbow_col(t * 0.9) if self.cascade >= 3 or self.hyper > 0 else \
                GEM_UI[random.randrange(KINDS)]
            if not waves or t - waves[-1][0] > 0.12:
                waves.append((t, self.hud_flash_col, min(1.0, 0.4 + gain / 500)))
        fl = max(0.0, fl - dt * 1.8)
        self.hud_flash = fl
        hot = min(1.0, 0.25 + 0.2 * max(0, self.cascade - 1) + 0.6 * self.hyper_k)
        # zorza: wielkie, wolno krazace kolorowe plamy
        for i in range(5):
            a = t * (0.21 + 0.04 * i) + i * 1.26
            col = rainbow_col(t * 0.05 + i * 0.2) if self.hyper_k > 0.1 else GEM_UI[(i * 2) % KINDS]
            self.add(self.t_glow, w * (0.5 + 0.38 * math.sin(a)), H * (0.42 + 0.36 * math.cos(a * 0.7 + i)),
                     w * (0.9 + 0.2 * math.sin(a * 2)), col, 60 + 45 * hot)
        # iskry wznoszace sie przez caly panel
        for i in range(22):
            hs = (i * 0.618) % 1.0
            k = (t * (0.07 + 0.06 * hs) * (1 + hot) + hs * 5.1) % 1.0
            x = w * (0.05 + 0.9 * ((hs * 9.7) % 1.0)) + math.sin(t * 1.7 + i) * 14 * u
            y = H * (1.02 - 1.04 * k)
            aa = math.sin(math.pi * k)
            col = GEM_UI[i % KINDS]
            self.add(self.t_glow, x, y, 44 * u * (0.5 + aa), col, 230 * aa)
            if i % 3 == 0:
                self.add(self.t_star, x, y, 34 * u * aa, (255, 255, 255), 200 * aa, t * 90 + i * 20)
        # migajace gwiazdki wokol pierscienia
        for i in range(8):
            ph = (t * 0.8 + i * 0.37) % 1.0
            a = i * 0.785 + int(t * 0.8 + i * 0.37) * 1.9
            rr = R * (1.12 + 0.18 * ((i * 0.53) % 1.0))
            tw = math.sin(math.pi * ph) ** 3
            self.add(self.t_star, rx + math.cos(a) * rr, rcy + math.sin(a) * rr, 46 * u * tw,
                     GEM_UI[i % KINDS], 255 * tw, t * 150)
        # blysk i promienie za pierscieniem po zdobyciu punktow
        fc = self.__dict__.get('hud_flash_col', GOLD)
        base = 0.35 * hot
        k = min(1.0, fl + base)
        self.add(self.t_rays, rx, rcy, R * (2.6 + 0.6 * k), fc, 60 + 110 * k, t * 35)
        self.add(self.t_rays, rx, rcy, R * (2.1 + 0.4 * k), (255, 255, 255), 30 + 70 * k, -t * 55)
        self.add(self.t_glow, rx, rcy, R * (2.4 + 0.8 * fl), fc, 60 + 150 * min(1.0, fl))
        if fl > 0.5:
            self.add(self.t_star, rx + R * 0.6, rcy - R * 0.55, R * 0.9 * fl, (255, 255, 255), 230, t * 200)
        # fale rozchodzace sie od pierscienia
        keep = []
        for t0, col, amp in waves:
            q = (t - t0) / 0.9
            if 0 <= q < 1:
                keep.append((t0, col, amp))
                self.add(self.t_ring, rx, rcy, R * 2 * (1.0 + 0.9 * q), col, 230 * (1 - q) * amp)
        self.hud_waves = keep[-6:]
        # w wolnym miejscu nad podpowiedzia: obracajacy sie krysztal z orbita kamieni
        mult = self.mult > 1 or self.mult_t > 0 or self.mult_gem or self.mode in MULT_MODES
        top = ((1130 if mult else 1040) if not self.portrait else 99999) * u
        bot = H - 215 * u
        if bot - top > 110 * u:
            gx, gy = w / 2, (top + bot) / 2
            gs = min(bot - top, w) * 0.42
            kd = int(t / 4) % KINDS
            self.add(self.t_rays, gx, gy, gs * 2.6, GEM_UI[kd], 120 + 100 * k, t * 25)
            self.add(self.t_glow, gx, gy, gs * 2.2, GEM_UI[kd], 120 + 100 * k)
            orb = []
            for i in range(KINDS):
                a = t * 0.9 + i * 2 * math.pi / KINDS
                orb.append((math.sin(a), gx + math.cos(a) * gs * 1.05, gy + math.sin(a) * gs * 0.3, i))
            orb.sort()
            for z, ox, oy, i in orb:
                if z < 0:
                    self.draw_gem_px(i, ox, oy, gs * (0.32 + 0.06 * z), t * 0.5 + i, 200)
            self.draw_gem_px(kd, gx, gy, gs * (1.0 + 0.08 * fl), t * 0.35, 255)
            self.add(self.t_star, gx - gs * 0.25, gy - gs * 0.25, gs * 0.6, (255, 255, 255), 120 + 120 * self.pulse,
                     t * 60)
            for z, ox, oy, i in orb:
                if z >= 0:
                    self.add(self.t_glow, ox, oy, gs * 0.6, GEM_UI[i], 120)
                    self.draw_gem_px(i, ox, oy, gs * (0.32 + 0.06 * z), t * 0.5 + i, 255)
        # skosny polysk przelatujacy przez panel
        sw = (t * 0.18) % 1.6 - 0.3
        for j in range(6):
            self.add(self.t_glow, w * (sw + 0.06 * j - 0.15), H * (0.15 + 0.14 * j), 120 * u, (255, 255, 255),
                     30 + 40 * k)

    def hud_stats(self, w, cx, y):
        """Statystyki biezacej partii (ten sam blok co w pauzie)."""
        u = self.u
        self.hud_divider(w, y, tr("STATYSTYKI"))
        gs = self.gstats
        tm = int(gs['time'])
        rows = []
        if self.mode not in ('versus', 'daily', 'puzzle'):
            rows.append((tr("Rekord"), self.fmt(max(self.best(self.mode), self.score)), GOLD))
        rows += [(tr("Najdłuższa kaskada"), f"x{gs['casc']}", (255, 190, 120))]
        rh = 60 * u
        for i, (lab, val, col) in enumerate(rows):
            yy = y + 52 * u + i * rh
            if i % 2 == 0:
                self.rounded(w - 70 * u, rh - 8 * u, (255, 255, 255, 14), radius=16 * u).draw(
                    dstrect=(int(35 * u), int(yy - (rh - 8 * u) / 2), int(w - 70 * u), int(rh - 8 * u)))
            self.text(lab, 55 * u, yy, 22 * u, (190, 190, 235), anchor='left', maxw=w - 230 * u)
            self.text(val, w - 55 * u, yy, 27 * u, col, anchor='right', depth=2)

    def time_cap(self):
        """Pelny zegar biezacego etapu (gra na czas skraca go o 5% co etap; blitz - 60 s)."""
        return BLITZ_TIME if self.mode == 'blitz' else getattr(self, 'time_max', TMAX)

    def hud_ring_data(self):
        """(ulamek, kolor, napis, alarm) pierscienia wokol wyniku - czas, ruchy, zycia albo lod."""
        if self.mode == 'tower':                         # czas do nastepnego rzedu; czerwien, gdy wieza wysoka
            iv = self.tower_interval()
            hgt = self.tower_height()
            col = (110, 220, 255) if hgt < 6 else (255, 200, 60) if hgt < 7 else (255, 70, 70)
            return (1 - self.tower_t / iv), col, tr("rząd za {} s", int(math.ceil(iv - self.tower_t))), hgt >= 7
        if self.mode == 'nomiss':
            return self.lives / 3, (255, 110, 140), tr("życia: {}", self.lives), self.lives <= 1
        if self.mode in TIME_MODES:
            k = self.time_left / self.time_cap()
            col = (90, 230, 120) if k > 0.4 else (255, 200, 60) if k > 0.17 else (255, 70, 70)
            return k, col, f"{int(math.ceil(self.time_left))} s", self.time_left < 10
        if self.mode in MOVE_MODES:
            m = self.moves_left
            col = (90, 230, 120) if m > 8 else (255, 200, 60) if m > 4 else (255, 70, 70)
            return m / max(1, self.moves_max), col, tr("ruchy: {}", m), m <= 5
        if self.mode == 'butterfly':
            return self.lives / LIVES, (255, 130, 210), tr("uwolnione: {}", self.freed), self.lives <= 1
        k = max(self.ice) / N
        col = ICE_COL if k < 0.6 else (255, 200, 90) if k < 0.8 else (255, 80, 80)
        return 1 - k, col, f"{tr('LÓD')} {int(k * 100)}%", k >= 0.8

    def hud_ring(self, cx, cy, R):
        """Wynik w srodku swietlistego pierscienia, ktory ubywa razem z czasem/ruchami."""
        u, t = self.u, self.t
        frac, col, lab, low = self.hud_ring_data()
        over = max(0.0, min(1.0, frac - 1.0))            # ponad 100%: zapas zamarza wokol pelnego pierscienia
        frac = max(0.0, min(1.0, frac))
        timed = self.mode in TIME_MODES or self.mode in MOVE_MODES
        burn = max(0.0, min(1.0, (0.3 - frac) / 0.3)) if timed and frac < 0.3 else 0.0     # koniec: plonie
        hb = 0.5 + 0.5 * math.sin(t * 9) if low else 0.0
        self.add(self.t_glow, cx, cy, R * 2.6, col, 40 + 90 * hb)

        def ring_pts(rad, f, n=72, a0=-math.pi / 2):
            m = max(2, int(n * f) + 1)
            return [(cx + math.cos(a0 + i * 2 * math.pi * f / (m - 1)) * rad,
                     cy + math.sin(a0 + i * 2 * math.pi * f / (m - 1)) * rad) for i in range(m)]
        self.strip(ring_pts(R, 1.0), 30 * u, (25, 22, 70), 200)            # rynna pierscienia
        self.strip(ring_pts(R + 19 * u, 1.0), 2.5 * u, (150, 150, 230), 90)
        self.strip(ring_pts(R - 19 * u, 1.0), 2.5 * u, (150, 150, 230), 70)
        for i in range(12):                              # znaczniki co 1/12 obwodu
            ang = -math.pi / 2 + i * math.pi / 6
            on = i / 12 < frac
            self.seg(self.t_white, cx + math.cos(ang) * (R + 22 * u), cy + math.sin(ang) * (R + 22 * u),
                     cx + math.cos(ang) * (R + 30 * u), cy + math.sin(ang) * (R + 30 * u), 3 * u,
                     col if on else (90, 90, 150), 230 if on else 120)
        if burn > 0:                                     # ogien: kolor przechodzi w pomarancz i czerwien
            fire = (255, int(150 - 90 * burn), 40)
            col = tuple(int(c + (f - c) * burn) for c, f in zip(col, fire))
        frozen = over > 0
        if frozen:                                       # zamrozony: pelny pierscien stoi w miejscu, oszroniony
            col = tuple(int(c + (i - c) * 0.55) for c, i in zip(col, ICE_COL))
        if frac > 0.002:
            arc = ring_pts(R, frac)
            n = len(arc)
            for j in range(0, n - 1, 6):                 # gradient: ciemniej u poczatku, jasno przy koncowce
                k = min(1.0, (j + 3) / n)
                seg = arc[j:min(n, j + 7)]
                cc = tuple(int(c * (0.45 + 0.55 * k)) for c in col)
                self.strip(seg, 34 * u, cc, 255)
            self.strip(arc, 14 * u, col, 255)
            self.strip(arc, 5 * u, (255, 255, 255), 90 + 120 * hb)
            if not frozen:                               # polysk biegnacy po luku
                sh = (t * 0.45) % 1.0
                i0 = int(sh * (n - 1))
                self.strip(arc[max(0, i0 - 4):i0 + 1], 30 * u, (255, 255, 255), 110, taper=0.0)
            ex, ey = arc[-1]
            if burn > 0:                                 # plomienie na luku i kula ognia na koncu
                self.strip(arc, 60 * u, (255, 90, 20), 90 * burn)                  # zar pod lukiem
                for j in range(0, n, 2):
                    x_, y_ = arc[j]
                    for q in range(2):
                        fl = 0.5 + 0.5 * math.sin(t * 13 + j * 1.7 + q * 2.1)
                        ph = (t * 1.6 + j * 0.37 + q * 0.5) % 1.0          # jezyk ognia unosi sie i gasnie
                        fx_ = x_ + math.sin(t * 5 + j + q) * 6 * u
                        fy_ = y_ - ph * 85 * u * (0.5 + burn)
                        fs = (38 + 28 * fl) * u * (0.6 + burn) * (1 - 0.6 * ph)
                        fa = (255 * (1 - ph)) * (0.5 + 0.5 * burn)
                        self.add(self.t_glow, fx_, fy_, fs * 1.6, (255, int(120 - 80 * ph), 20), fa)
                        self.add(self.t_glow, fx_, fy_ + fs * 0.1, fs * 0.8, (255, 230, 120), fa)
                self.add(self.t_glow, ex, ey, (90 + 60 * hb) * u * (1 + burn), (255, 110, 30), 255)
                self.add(self.t_glow, ex, ey - 10 * u, 110 * u * (0.6 + burn), (255, 140, 40), 255)
                if random.random() < 0.35 * burn:        # iskry
                    self.add(self.t_star, ex + random.uniform(-30, 30) * u, ey - random.uniform(10, 70) * u,
                             random.uniform(10, 22) * u, (255, 200, 90), 255, random.uniform(0, 360))
            self.add(self.t_glow, ex, ey, 70 * u, col, 255)
            self.add(self.t_star, ex, ey, 50 * u, (255, 255, 255), 230, t * (40 if frozen else 200))
        if frozen:                                       # zapas czasu/ruchow: lodowy luk na zewnatrz, topnieje pierwszy
            ice = ring_pts(R + 40 * u, over)
            self.strip(ice, 22 * u, (120, 190, 255), 200)
            self.strip(ice, 9 * u, (220, 245, 255), 255)
            for j in range(0, len(ice), 6):
                x_, y_ = ice[j]
                self.add(self.t_flake, x_, y_, (26 + 8 * math.sin(t * 2 + j)) * u, (200, 235, 255), 200, t * 20 + j * 40)
            ix, iy = ice[-1]
            self.add(self.t_glow, ix, iy, 60 * u, (150, 210, 255), 230)
            self.add(self.t_flake, ix, iy, 46 * u, (255, 255, 255), 255, -t * 60)
            self.strip(ring_pts(R, 1.0), 44 * u, (170, 220, 255), 70 + 30 * math.sin(t * 2))     # lodowa otoczka
            for j in range(10):                          # szron na pelnym pierscieniu
                ang = j * 0.628 + 0.3
                self.add(self.t_flake, cx + math.cos(ang) * R, cy + math.sin(ang) * R, 22 * u, (230, 245, 255),
                         150 + 80 * math.sin(t * 3 + j), j * 36)
        if self.hyper > 0:                               # hiper: teczowy napis zamiast "WYNIK"
            self.rainbow(tr("HIPER!") + " x1,5", cx, cy - 68 * u, 28 * u, wave=3 * u, depth=3)
        elif self.mode == 'versus':
            self.text(tr("TY") if self.vs['cur'] == 0 else tr("KOMPUTER"), cx, cy - 68 * u, 26 * u, (255, 220, 120),
                      depth=2)
        else:
            self.wavy(tr("WYNIK"), cx, cy - 68 * u, 24 * u, (170, 180, 230), anchor='center')
        pop = self.score_pop                             # licznik podskakuje i blyska przy kazdym przyroscie
        self.add(self.t_glow, cx, cy, R * 2.0 * (0.6 + 0.6 * pop), GOLD, 40 + 150 * pop)
        if pop > 0.05:
            self.add(self.t_rays, cx, cy, R * 2.2 * pop, (255, 230, 150), 120 * pop, t * 60)
        sc_col = tuple(int(255 + (g - 255) * pop) for g in (255, 225, 120))
        self.text(self.fmt(self.disp_score), cx, cy, 78 * u * (1 + 0.15 * pop), sc_col, depth=6, maxw=R * 1.7)
        if self.gain_t < 1.2 and self.gain:              # "+N" unosi sie nad licznikiem
            k = self.gain_t / 1.2
            self.text(f"+{self.fmt(self.gain)}", cx + R * 0.75, cy - R * 0.75 - k * 40 * u,
                      28 * u * (1 + max(0, 0.2 - k)), (255, 230, 120), alpha=255 * (1 - k) ** 0.7, depth=2)
        a = self.moves_anim if self.mode in MOVE_MODES else self.tick_anim * (1.0 if low else 0.3)
        ly = cy + 66 * u
        if low:
            ly += random.uniform(-1.5, 1.5) * u
        if self.mode in MOVE_MODES and self.moves_anim > 0:
            fc = (255, 90, 90) if self.moves_delta < 0 else (120, 255, 150)
            col = tuple(int(c + (f - c) * a) for c, f in zip(col, fc))
            self.text(f"{'+' if self.moves_delta > 0 else ''}{self.moves_delta}", cx + R * 0.62,
                      ly - (1 - a) * 40 * u, 24 * u, fc, alpha=255 * a, depth=2)
        self.text(lab, cx, ly, 28 * u * (1 + 0.25 * a), col, depth=2, maxw=R * 1.5)
        self.hud_pace(cx, cy + R + 24 * u)

    def hud_pace(self, cx, y):
        """Kropki tempa pod pierscieniem: zapalaja sie z kazdym szybkim ruchem i gasna po kilku sekundach;
        komplet wlacza hiper. W hiperze mienia sie teczowo."""
        u, t = self.u, self.t
        p = [x for x in self.__dict__.get('pace', []) if t - x <= PACE_WINDOW]
        hyp = self.hyper > 0
        gap = 40 * u
        for i in range(PACE_MOVES):
            x = cx + (i - (PACE_MOVES - 1) / 2) * gap
            if hyp:
                col = rainbow_col(t * 0.8 + i * 0.2)
                k = 0.75 + 0.25 * math.sin(t * 8 + i)
            elif i < len(p):
                col = (255, 170, 60)
                k = max(0.25, 1 - (t - p[i]) / PACE_WINDOW)
            else:
                col, k = (90, 80, 120), 0.0
            if k > 0:
                self.add(self.t_glow, x, y, 64 * u * (0.6 + 0.4 * k), col, 255 * k)
                self.add(self.t_glow, x, y, 24 * u, (255, 255, 230), 255 * k)
            else:
                self.rounded(14 * u, 14 * u, (30, 24, 50, 255), (130, 120, 170, 200), radius=7 * u).draw(
                    dstrect=(int(x - 7 * u), int(y - 7 * u), int(14 * u), int(14 * u)))

    def hud_mult(self, w, cx):
        """Medalion mnoznika (gra na czas i przygoda)."""
        if not (self.mult > 1 or self.mult_t > 0 or self.mult_gem):
            return
        u, t = self.u, self.t
        y = (655 + self.hud_oy) * u
        pulse = 0.5 + 0.5 * math.sin(t * 6)
        tot = self.mult * (2 if self.mult_t > 0 else 1)
        col = self.mult_col(max(2, self.mult))
        mx = 100 * u
        pop = max(0.0, 1 - (t - self.__dict__.get('mult_pop_t', -9)) / 0.6)
        sc = 1 + 0.5 * pop * abs(math.cos(pop * 9)) + 0.05 * pulse     # sprezyste powiekszenie przy wzroscie
        hot = rainbow_col(t * 0.7) if tot >= 10 else col
        self.add(self.t_glow, mx, y, 200 * u * sc, hot, 150 + 60 * pulse)
        self.add(self.t_rays, mx, y, 230 * u * sc, hot, 150, t * 50)
        self.add(self.t_rays, mx, y, 170 * u * sc, (255, 255, 255), 90, -t * 80)
        self.flames(mx, y + 40 * u, 120 * u * sc, 150 * u * sc, 3, tot >= 10, hot, 1.8)     # plomienie zza napisu
        self.add(self.t_ring, mx, y, 120 * u * sc, hot, 200, t * 90)
        for i in range(3):                               # iskry na orbicie
            a = t * 2.4 + i * 2.094
            self.add(self.t_star, mx + math.cos(a) * 62 * u * sc, y + math.sin(a) * 26 * u * sc, 30 * u,
                     (255, 255, 255), 230, t * 200)
        self.text(f"x{tot}", mx, y, 70 * u * sc, (255, 255, 255), depth=5, maxw=160 * u * sc)
        self.add(self.t_glow, mx - 18 * u, y - 16 * u, 40 * u, (255, 255, 255), 120 * pulse)
        self.text(tr("MNOŻNIK"), 165 * u, y - 22 * u, 24 * u, col, anchor='left', depth=2)
        if self.mult_gem:                                # kolejny mnoznik czeka na planszy
            nc = self.mult_col(self.mult + 1)
            hurry = self.mult_life < 3
            sub = tr("x{} na planszy · {} s", self.mult + 1, int(math.ceil(self.mult_life)))
            self.text(sub, 165 * u, y + 18 * u, 21 * u, (255, 110, 110) if hurry else nc, anchor='left',
                      maxw=w - 190 * u)
            bw = w - 210 * u
            self.bar(165 * u, y + 38 * u, bw, 16 * u, self.mult_life / MULT_LIFE, nc)
        elif self.mult_t > 0:
            self.text(tr("x2 · {} s", int(math.ceil(self.mult_t))), 165 * u, y + 18 * u, 21 * u, (255, 220, 140),
                      anchor='left')

    def hud_buttons(self, p, w, cx):
        u = self.u
        bh = 84 * u
        by = p.h - 200 * u
        self.button(tr("Podpowiedź"), 45 * u, by, w - 90 * u, bh, self.hint_button, px=28 * u, bid=('hud', 'hint'))
        self.text(tr("H - podpowiedź  ·  Esc - pauza"), cx, by + bh + 34 * u, 19 * u, (160, 160, 215))
        p.end()
        p.show()

    def moves_block(self, w, y):
        u = self.u
        k = self.moves_left / max(1, self.moves_max)
        m = self.moves_left
        col = (90, 230, 120) if m > 8 else (255, 200, 60) if m > 4 else (255, 70, 70)
        self.moves_counter(w, y, m, col)
        self.bar(45 * u, y + 25 * u, w - 90 * u, 36 * u, min(1.0, k), col)

    def moves_counter(self, w, y, m, col):
        """Licznik ruchow: przy zmianie przewraca sie i blyska, przy malej liczbie drzy i pulsuje na czerwono."""
        u = self.u
        self.wavy(tr("RUCHY"), 45 * u, y, 30 * u, (170, 180, 230))
        a = self.moves_anim
        x, yy = w - 45 * u, y
        if m <= 5:
            hb = 0.5 + 0.5 * math.sin(self.t * 9)
            self.add(self.t_glow, x - 25 * u, yy, 150 * u * (0.8 + 0.4 * hb), (255, 50, 50), 120 + 100 * hb)
            x += random.uniform(-2, 2) * u
            yy += random.uniform(-2, 2) * u
        if a > 0:
            fc = (255, 90, 90) if self.moves_delta < 0 else (120, 255, 150)
            col = tuple(int(c + (f - c) * a) for c, f in zip(col, fc))
            self.text(f"{'+' if self.moves_delta > 0 else ''}{self.moves_delta}", x - 70 * u, yy - (1 - a) * 45 * u,
                      26 * u, fc, alpha=255 * a, depth=2)
        sy = 1 - 0.5 * math.sin(math.pi * min(1.0, a * 1.4)) if a > 0.3 else 1.0     # przewrocenie cyfry
        self.text(str(m), x, yy, 34 * u * (1 + 0.3 * a), col, anchor='right', depth=3, scale=1.0)
        if sy < 0.95:
            self.add(self.t_star, x - 20 * u, yy, 70 * u * a, (255, 255, 255), 220 * a, self.t * 300)

    def hud_special(self, w, cx):
        """Panel gry dla przygody, wyzwania dnia i pojedynku."""
        u = self.u
        if self.mode == 'adventure':
            self.wavy(tr("ETAP {}", self.adv_idx + 1), 45 * u, (470 + self.hud_oy) * u, 32 * u, GOLD, depth=3)
            st = self.adv_stars()
            for i in range(3):                           # gwiazdki, ktore jeszcze mozna zdobyc - wiruja i migocza
                on = i < st
                tw = 0.85 + 0.15 * math.sin(self.t * 4 + i * 2) if on else 1.0
                if on:
                    self.add(self.t_glow, w - 150 * u + i * 52 * u, (470 + self.hud_oy) * u, 80 * u * tw, (255, 200, 80), 120)
                self.add(self.t_star, w - 150 * u + i * 52 * u, (470 + self.hud_oy) * u, 64 * u * tw,
                         (255, 220, 90) if on else (80, 80, 110), 255, self.t * 40 * on + i * 30)
            y = (530 + self.hud_oy) * u
            for kind, d, n, data in self.goal_items():
                done = d >= n
                col = (120, 255, 150) if done else (225, 225, 255)
                if kind == 'collect':
                    self.draw_gem_px(data, 70 * u, y, 46 * u, self.t * 0.2)
                    lab = tr(GEM_NAMES[data])
                    lab = lab[:1].upper() + lab[1:]
                else:
                    icon = {'score': None, 'chains': self.t_chain, 'bombs': None, 'poison': None}[kind]
                    if icon:
                        icon.color, icon.alpha = (255, 255, 255), 255
                        icon.draw(dstrect=(int(48 * u), int(y - 22 * u), int(44 * u), int(44 * u)))
                    elif kind == 'bombs':
                        self.add(self.t_glow, 70 * u, y, 50 * u, (255, 70, 50), 255)
                    elif kind == 'poison':
                        self.add(self.t_glow, 70 * u, y, 50 * u, (90, 255, 90), 255)
                    else:
                        self.add(self.t_star, 70 * u, y, 50 * u, (255, 220, 90), 255)
                    lab = {'score': tr("Punkty"), 'chains': tr("Łańcuchy"), 'bombs': tr("Bomby"),
                           'poison': tr("Trucizna")}[kind]
                self.text(lab, 105 * u, y, 26 * u, col, anchor='left', maxw=200 * u)
                if kind == 'poison':
                    val = tr("gotowe") if done else tr("pól: {}", data)
                elif kind == 'score':
                    val = f"{self.fmt(min(d, n))}/{self.fmt(n)}"
                else:
                    val = f"{d}/{n}"
                self.text(val, w - 45 * u, y, 26 * u, col, anchor='right')
                y += 44 * u
        elif self.mode == 'puzzle':
            left = sum(1 for row in self.grid for g in row if g)
            self.wavy(tr("ZAGADKA {}", self.puz_idx + 1), 45 * u, (470 + self.hud_oy) * u, 32 * u, GOLD, depth=3)
            self.text(tr("Wyczyść całą planszę"), 45 * u, (525 + self.hud_oy) * u, 24 * u, (220, 220, 250), anchor='left',
                      maxw=w - 90 * u)
            self.text(tr("kamienie: {}", left), 45 * u, (570 + self.hud_oy) * u, 24 * u, (200, 200, 240), anchor='left')
            self.text(tr("R - od nowa"), 45 * u, (615 + self.hud_oy) * u, 20 * u, (160, 160, 210), anchor='left')
        elif self.mode == 'tower':
            self.wavy(tr("POZIOM {}", self.level), 45 * u, (470 + self.hud_oy) * u, 32 * u, GOLD, depth=3)
            self.text(tr("rzędy: {}", self.tower_rows), w - 45 * u, (470 + self.hud_oy) * u, 24 * u, (190, 190, 230), anchor='right')
            hgt = self.tower_height()
            col = (110, 220, 255) if hgt < 6 else (255, 200, 60) if hgt < 7 else (255, 70, 70)
            self.text(tr("wysokość wieży"), 45 * u, (525 + self.hud_oy) * u, 22 * u, (200, 200, 240), anchor='left')
            self.bar(45 * u, (545 + self.hud_oy) * u, w - 90 * u, 30 * u, hgt / N, col)
        elif self.mode == 'mine':
            self.wavy(tr("GŁĘBOKOŚĆ {} m", self.depth * MINE_ROWS_M), 45 * u, (470 + self.hud_oy) * u, 28 * u, (230, 180, 110),
                      depth=3)
            self.text(tr("dno: {} m", self.mine_bottom * MINE_ROWS_M), w - 45 * u, (470 + self.hud_oy) * u, 20 * u, (255, 140, 90),
                      anchor='right')
            prog = min(1.0, self.depth / max(1, self.mine_bottom))
            self.bar(45 * u, (494 + self.hud_oy) * u, w - 90 * u, 28 * u, prog, (200, 140, 70))
            self.text(tr("POZIOM {}", self.level), 45 * u, (552 + self.hud_oy) * u, 22 * u, (220, 200, 170), anchor='left')
            st = STRATA[self.stratum_at(self.depth + 1) - 1]
            self.text(tr(st[1]), w - 45 * u, (552 + self.hud_oy) * u, 22 * u, st[3], anchor='right')
            got = self.finds                             # zebrane znaleziska (ikony z licznikami)
            x_ = 45 * u
            for fid, name, pts, dmin, wgt in FINDS:
                n = got.get(fid, 0)
                if not n:
                    continue
                tex = self.t_find[fid]
                tex.color, tex.alpha = (255, 255, 255), 255
                tex.draw(dstrect=(int(x_), int((575 + self.hud_oy) * u), int(44 * u), int(44 * u)))
                self.text(str(n), x_ + 40 * u, (612 + self.hud_oy) * u, 17 * u, GOLD, anchor='right')
                x_ += 50 * u
        elif self.mode == 'blitz':
            self.wavy(tr("BLITZ 60"), 45 * u, (470 + self.hud_oy) * u, 34 * u, (255, 220, 90), depth=3)
            n = sum(1 for row in self.grid for g in row if g and g.special)
            self.text(tr("moce na planszy: {}", n), 45 * u, (525 + self.hud_oy) * u, 22 * u, (220, 220, 250), anchor='left')
            col = (255, 220, 90) if self.bz_combo < 4 else (255, 120, 80)
            self.text(tr("TEMPO x{}", self.bz_combo), 45 * u, (575 + self.hud_oy) * u, 30 * u, col, anchor='left', depth=3)
            self.bar(45 * u, (600 + self.hud_oy) * u, w - 90 * u, 22 * u, self.bz_timer / 2.5, col)
        elif self.mode == 'mutate':
            col = (120, 255, 200) if self.mut_in > 1 else (255, 110, 130)
            self.wavy(tr("MUTACJA"), 45 * u, (470 + self.hud_oy) * u, 30 * u, col, depth=3)
            self.text(tr("zmiana kształtu za: {}", max(0, self.mut_in)), 45 * u, (520 + self.hud_oy) * u, 24 * u,
                      (225, 225, 250), anchor='left')
            self.bar(45 * u, (550 + self.hud_oy) * u, w - 90 * u, 22 * u, max(0, self.mut_in) / MUT_EVERY, col)
        elif self.mode == 'nomiss':
            self.wavy(tr("BEZ POMYŁKI"), 45 * u, (470 + self.hud_oy) * u, 30 * u, (255, 130, 160), depth=3)
            for i in range(3):
                on = i < self.lives
                hx = cx + (i - 1) * 90 * u
                if on:
                    self.add(self.t_glow, hx, (545 + self.hud_oy) * u, 110 * u, (255, 60, 90), 150 + 60 * math.sin(self.t * 4 + i))
                ts = self.t_sym[6]
                ts.color, ts.alpha = ((255, 70, 100) if on else (70, 60, 80)), 255
                hs = 64 * u * (1 + (0.08 * math.sin(self.t * 5 + i) if on else 0))
                ts.draw(dstrect=(int(hx - hs / 2), int((545 + self.hud_oy) * u - hs / 2), int(hs), int(hs)))
            nxt = 12 - self.streak % 12
            self.text(tr("seria: {}", self.streak), 45 * u, (610 + self.hud_oy) * u, 22 * u, (255, 200, 210), anchor='left')
            if self.lives < 3:
                self.text(tr("życie za {} ruchów", nxt), w - 45 * u, (610 + self.hud_oy) * u, 19 * u, (200, 170, 190), anchor='right')
        elif self.mode == 'daily':
            self.text(self.daily_key(), 45 * u, (470 + self.hud_oy) * u, 28 * u, GOLD, anchor='left', depth=2)
            self.text(tr("cel {}", self.fmt(self.lvl_goal)), w - 45 * u, (470 + self.hud_oy) * u, 24 * u, (190, 190, 230), anchor='right')
            self.bar(45 * u, (496 + self.hud_oy) * u, w - 90 * u, 34 * u, self.score / max(1, self.lvl_goal), THEMES[self.theme][2])
            lab = "Rekord tygodnia: {}" if self.weekly else "Rekord dnia: {}"
            self.text(tr(lab, self.fmt(max(self.best('daily'), self.score))), cx, (580 + self.hud_oy) * u, 26 * u, (200, 200, 240))
        else:                                            # pojedynek: dwie karty graczy
            vs = self.vs
            for i in range(2):
                y = (460 + self.hud_oy) * u + i * 140 * u
                act = vs['cur'] == i
                pz = 0.5 + 0.5 * math.sin(self.t * 5)
                self.rounded(w - 70 * u, 130 * u, (120, 90, 255, int(60 + 60 * pz)) if act else (255, 255, 255, 16),
                             (255, 220, 120, 230) if act else None, radius=24 * u).draw(
                    dstrect=(int(35 * u), int(y - 25 * u), int(w - 70 * u), int(130 * u)))
                sc = self.score if act else vs['scores'][i]
                mv = self.moves_left if act else vs['moves'][i]
                self.text(tr("TY") if i == 0 else tr("KOMPUTER"), 60 * u, y + 5 * u, 30 * u,
                          GOLD if act else (200, 200, 240), anchor='left', depth=2)
                if act and i == 1:                       # komputer mysli - kropki
                    dots = int(self.t * 3) % 4
                    self.text("." * dots, 60 * u + 170 * u, y + 5 * u, 30 * u, GOLD, anchor='left')
                self.text(self.fmt(sc), w - 60 * u, y + 5 * u, 34 * u, (255, 255, 255), anchor='right', depth=2)
                self.text(tr("ruchy: {}", mv), 60 * u, y + 60 * u, 24 * u, (190, 190, 230), anchor='left')

    def tile_bg(self, w, h, col, lit, x=0, y=0):
        """Tlo kafelka (moce, monety) w stylu planszy: zlota fazowana rama, ciemne wnetrze, linia w kolorze mocy."""
        u = self.u
        key = ('tile3', int(w), int(h), col, lit)
        tex = self.rcache.get(key)
        if tex is None:
            W, H = int(w), int(h)
            rad = int(22 * u)
            fw = max(2, int(3 * u))
            surf = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(H):                           # waska zlota rama: jasna u gory, ciemna u dolu
                k = i / max(1, H - 1)
                g = (int(214 - 80 * k), int(176 - 90 * k), int(112 - 70 * k))
                pygame.draw.line(surf, g + (255,), (0, i), (W, i))
            if lit:
                pygame.draw.rect(surf, (255, 250, 220, 255), (0, 0, W, H), width=max(1, int(2 * u)), border_radius=rad)
            iw, ih = W - 2 * fw, H - 2 * fw
            inner = pygame.Surface((iw, ih), pygame.SRCALPHA)
            for i in range(ih):
                k = i / max(1, ih - 1)
                inner.fill((int(22 - 12 * k), int(16 - 8 * k), int(48 - 26 * k), 255), (0, i, iw, 1))
            m = pygame.Surface((iw, ih), pygame.SRCALPHA)
            pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, iw, ih), border_radius=max(1, rad - fw))
            inner.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            hole = pygame.Surface((iw, ih), pygame.SRCALPHA)
            pygame.draw.rect(hole, (0, 0, 0, 255), (0, 0, iw, ih), border_radius=max(1, rad - fw))
            surf.blit(hole, (fw, fw), special_flags=pygame.BLEND_RGBA_SUB)
            surf.blit(inner, (fw, fw))
            pygame.draw.rect(surf, (60, 38, 14, 255), (fw - 1, fw - 1, iw + 2, ih + 2), width=max(1, int(2 * u)),
                             border_radius=max(1, rad - fw + 1))
            bc = col if lit else tuple(int(c * 0.6 + 40) for c in col)
            ins = fw + max(2, int(4 * u))
            pygame.draw.rect(surf, bc + (255 if lit else 170,), (ins, ins, W - 2 * ins, H - 2 * ins),
                             width=max(1, int((3 if lit else 2) * u)), border_radius=max(1, rad - ins))
            hl = pygame.Surface((iw, ih // 2), pygame.SRCALPHA)
            pygame.draw.rect(hl, (255, 255, 255, 22), (0, 0, iw, ih // 2), border_top_left_radius=max(1, rad - fw),
                             border_top_right_radius=max(1, rad - fw))
            surf.blit(hl, (fw, fw))
            mask = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, W, H), border_radius=rad)
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            tex = self.rcache[key] = Texture.from_surface(self.r, surf)
        tex.draw(dstrect=(int(x), int(y), int(w), int(h)))
        if self.cur and not x and not y:
            self.cur.has_bg = True

    def draw_powers(self):
        """Pasek mocy pod plansza: osobne, unoszace sie kafelki z ikona, litera klawisza, zapasem albo cena,
        odnowieniem i podpowiedzia."""
        u = self.u
        n_ = len(POWERS)
        step, tw_, th_ = 118 * u, 106 * u, 110 * u
        box = 210 * u                                    # licznik monet po prawej stronie paska
        sc = min(0.86, (self.region[2] - self.region[0]) / (n_ * step + box))
        bx0 = (self.region[0] + self.region[2]) / 2 - box * sc / 2
        by0 = self.oh - BAR_H * u / 2 - 2 * u
        allowed = self.powers_allowed()
        money = self.progress['crystals']
        tip = None
        self.draw_coin_box(bx0 + (n_ * step / 2 + box / 2) * sc, by0, sc)
        for i, k in enumerate(POWERS):
            e = ease((self.screen_t - i * 0.04) / 0.8)
            hov = self.hover_id == ('pw', k)
            act = self.target_power == k
            lift = self.__dict__.setdefault('tile_lift', {})
            lf = lift[k] = lift.get(k, 0.0) + ((1.0 if hov or act else 0.0) - lift.get(k, 0.0)) * 0.25
            p = self.panel('pw_' + k, tw_, th_)
            p.x = bx0 + (i - (n_ - 1) / 2) * step * sc
            p.y = by0 + (1 - e) * 300 * u - lf * 10 * u + math.sin(self.t * 1.6 + i * 0.7) * 2 * u
            p.z = (1 - e) * 600 - lf * 60
            p.scale = sc
            p.yaw = (i - (n_ - 1) / 2) * -0.035 + math.sin(self.t * 0.9 + i) * 0.02 * lf
            p.pitch = 0.18 - lf * 0.12
            price = self.price(k)
            have = money >= price                        # stac cie na te moc
            p.alpha = 255 * min(1, e * 2) * (1.0 if allowed and have else 0.6 if allowed else 0.45)
            col = POWER_COL.get(k, (255, 220, 140))
            cd = self.pw_cd.get(k, 0.0) - self.t
            ready = have and cd <= 0 and allowed
            if ready:                                    # poswiata pod gotowym kafelkiem
                self.add(self.t_glow, p.x, p.y, 150 * u * sc * (1 + 0.3 * lf), col,
                         45 + 25 * math.sin(self.t * 3 + i) + 80 * lf)
            p.begin()
            cx, cy = tw_ / 2, th_ / 2
            tp = self.uproj(*p.corner(0.5, 0.45))
            if tp:
                self.tile_pos[k] = tp[:2]
            self.tile_bg(tw_, th_, GOLD if act else col if have else (110, 110, 120), act or hov)
            self.hot(0, 0, tw_, th_, lambda k=k: self.use_power(k), ('pw', k))
            if hov:
                tip = (k, p)
            if act:
                self.add(self.t_glow, cx, cy, 150 * u, (255, 220, 120), 120 + 90 * math.sin(self.t * 8))
            pop = self.pw_pop.get(k, 0.0)
            bob = math.sin(self.t * 2.2 + i * 1.3) * 3 * u
            ic = self.t_power[k]
            ic.alpha = 255 if have else 70
            ic.color = (255, 255, 255) if have else (120, 120, 130)  # brak monet - wyszarzona ikona
            iy = 45 * u                                  # ikona w gornej czesci - nad cena, obok litery klawisza
            glow_k = (1.0 if ready else 0.35) * (1 + 0.6 * lf)
            self.add(self.t_glow, cx, iy, 96 * u, col, 110 * glow_k)                 # swiecace gniazdo pod ikona
            self.add(self.t_glow, cx, iy, 54 * u, (255, 255, 255), 40 * glow_k)
            if ready:
                self.add(self.t_ring, cx, iy, 70 * u, col, 120 + 60 * math.sin(self.t * 3 + i), self.t * 40)
            sz = 66 * u * (1 + 0.3 * pop + 0.08 * lf)
            ic3 = self.t_power3d.get(k)
            if ic3 is not None:                          # model 3D: klatka kolysania (kazdy kafelek w innej fazie)
                f = int((self.t / 5.3 + i * 0.137) * d3.PW_FRAMES) % d3.PW_FRAMES
                rr, cc = divmod(f, d3.PW_COLS)
                R_ = d3.PW_RES
                ic3.color = (255, 255, 255) if have else (110, 110, 120)
                ic3.alpha = 255 if have else 120
                ic3.draw(srcrect=(cc * R_, rr * R_, R_, R_),
                         dstrect=(int(cx - sz / 2), int(iy - sz / 2 + bob), int(sz), int(sz)))
                if k == 'x2':                            # napis na zlotej monecie
                    self.text("x2", cx, iy + bob, 22 * u, (120, 70, 0) if have else (70, 70, 75), shadow=False)
            else:
                ic.draw(dstrect=(int(cx - sz / 2), int(iy - sz / 2 + bob), int(sz), int(sz)),
                        angle=math.sin(self.t * 1.7 + i) * 7)
            ic.color, ic.alpha = (255, 255, 255), 255
            if cd > 0:
                self.cooldown_pie(cx, iy, 34 * u, cd / PW_COOLDOWN[k])
                self.text(str(int(math.ceil(cd))), cx, iy, 26 * u, (255, 255, 255), depth=2)
            lab = self.key_label(k)                      # litera klawisza (lewy gorny rog)
            if lab:
                kw = max(22 * u, self.font(self.qpx(15 * u)).size(lab)[0] + 10 * u)
                self.rounded(kw, 22 * u, (0, 0, 0, 120), radius=7 * u).draw(
                    dstrect=(int(7 * u), int(7 * u), int(kw), int(22 * u)))
                self.text(lab, 7 * u + kw / 2, 18 * u, 15 * u, (225, 220, 250), shadow=False)
            deal = k == self.deal_kind()                 # cena w monetach (czerwona, gdy nie stac)
            sw = tw_ - 14 * u                            # ciemny pasek z cena u dolu kafelka
            self.rounded(sw, 28 * u, (0, 0, 0, 110), radius=10 * u).draw(
                dstrect=(int(7 * u), int(th_ - 35 * u), int(sw), int(28 * u)))
            self.rounded(sw - 16 * u, max(1, int(1.5 * u)), col + (90 if have else 30,), radius=1).draw(
                dstrect=(int(15 * u), int(th_ - 35 * u), int(sw - 16 * u), max(1, int(1.5 * u))))
            pw_ = self.font(self.qpx(18 * u)).size(str(price))[0] + 24 * u
            px0 = cx - pw_ / 2
            self.draw_coin(px0 + 9 * u, th_ - 21 * u, 20 * u, self.t * 0.4 + i * 0.1, 255 if have else 110)
            self.text(str(price), px0 + 24 * u, th_ - 21 * u, 18 * u, (255, 225, 120) if have else (150, 150, 160),
                      anchor='left', shadow=False)
            if deal:                                     # przeceniona moc dnia
                self.rounded(44 * u, 20 * u, (230, 60, 80, 255), (255, 255, 255, 220), radius=10 * u).draw(
                    dstrect=(int(tw_ - 48 * u), int(5 * u), int(44 * u), int(20 * u)))
                self.text(f"-{int(DEAL_OFF * 100)}%", tw_ - 26 * u, 15 * u, 13 * u, (255, 255, 255), shadow=False)
            p.end()
            p.show()
        if tip:                                          # podpowiedz z nazwa i opisem mocy (nad kafelkiem)
            k, p = tip
            a = self.uproj(*p.corner(0.5, 0.0))
            if a:
                ax, ay = a[0], a[1]
                name = tr(POWER_NAMES[k])
                if self.key_label(k):
                    name += "  [" + self.key_label(k) + "]"
                info = tr(POWER_INFO.get(k, ""))
                more = tr("Odnowienie: {} s  ·  każde kolejne użycie droższe", PW_COOLDOWN[k])
                tw = max(self.font(self.qpx(28 * u)).size(name)[0],
                         self.font(self.qpx(21 * u)).size(info)[0], self.font(self.qpx(18 * u)).size(more)[0]) + 50 * u
                tw = min(tw, 640 * u)
                th = 130 * u
                x0 = max(10 * u, min(self.ow - tw - 10 * u, ax - tw / 2))
                y0 = ay - th - 16 * u
                self.rounded(tw, th, (20, 14, 50, 240), POWER_COL.get(k, GOLD) + (230,), radius=22 * u).draw(
                    dstrect=(int(x0), int(y0), int(tw), int(th)))
                self.text(name, x0 + 25 * u, y0 + 30 * u, 28 * u, POWER_COL.get(k, GOLD), anchor='left', depth=2)
                self.text(info, x0 + 25 * u, y0 + 72 * u, 21 * u, (215, 215, 245), anchor='left',
                          maxw=tw - 40 * u)
                self.text(more, x0 + 25 * u, y0 + 106 * u, 18 * u, (255, 205, 120), anchor='left', maxw=tw - 40 * u)

    def cooldown_pie(self, cx, cy, rad, f):
        """Ciemny wycinek kola znikajacy zgodnie ze wskazowkami zegara (odnawianie mocy)."""
        tw = self.t_white
        tw.color, tw.alpha = (255, 255, 255), 255
        n = max(2, int(32 * f))
        a0 = -math.pi / 2 + (1 - f) * 2 * math.pi
        pts = [(cx + math.cos(a0 + (2 * math.pi * f) * j / n) * rad,
                cy + math.sin(a0 + (2 * math.pi * f) * j / n) * rad) for j in range(n + 1)]
        mod = (0, 0, 10, 175)
        for j in range(n):
            tw.draw_quad((cx, cy), pts[j], pts[j + 1], pts[j + 1], (0, 0), (1, 0), (1, 1), (1, 1), mod, mod, mod, mod)
        a = a0
        self.add(self.t_spark, cx + math.cos(a) * rad * 0.8, cy + math.sin(a) * rad * 0.8, rad * 0.5,
                 (255, 230, 160), 200)

    def hint_button(self):
        if self.phase == 'input' and not self.paused:
            self.show_hint()
            self.idle = 0

    def draw_pause(self):
        """Pauza: przyciemniony ekran, przyciski po lewej, stan gry po prawej."""
        u, r = self.u, self.r
        e = ease((self.t - self.pause_at) / 0.5)
        r.draw_blend_mode = pygame.BLENDMODE_BLEND
        r.draw_color = (4, 2, 16, int(170 * e))
        r.fill_rect((0, 0, self.ow, self.oh))
        r.draw_blend_mode = pygame.BLENDMODE_NONE
        p = self.panel('pause2', 1000 * u, 580 * u)
        p.x, p.y, p.z = (self.region[0] + self.region[2]) / 2, self.oh / 2, (1 - e) * 1400 - 100
        p.yaw, p.pitch = (1 - e) * 1.8, -0.05
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        self.text(tr("PAUZA"), p.w / 2, 70 * u, 76 * u, GOLD, depth=8)
        bw, bh = 400 * u, 84 * u
        x0 = 50 * u
        self.button(tr("Graj dalej"), x0, 150 * u, bw, bh, self.toggle_pause, primary=True)
        self.button(tr("Opcje"), x0, 250 * u, bw, bh, lambda: self.open_sub('options'))
        self.button(tr("Zakończ grę"), x0, 350 * u, bw, bh, lambda: self.end_game('quit'))
        self.text(tr("Skróty: H - podpowiedź, 1–9 i litery - moce, P - pauza"), x0 + bw / 2, 470 * u, 20 * u,
                  (160, 160, 210), maxw=bw)
        rx = 500 * u
        rw = p.w - rx - 50 * u
        self.rounded(rw, 400 * u, (0, 0, 20, 120), (255, 255, 255, 40), radius=24 * u).draw(
            dstrect=(int(rx), int(150 * u), int(rw), int(400 * u)))
        mname = tr(MODE_NAMES['weekly' if self.mode == 'daily' and self.weekly else self.mode])
        self.text(mname, rx + rw / 2, 185 * u, 26 * u, (200, 200, 240), maxw=rw - 30 * u)
        self.text(self.fmt(self.score), rx + rw / 2, 245 * u, 62 * u, (255, 255, 255), depth=5)
        y = 305 * u
        if self.mode in LEVEL_MODES or self.mode == 'daily':
            frac = (self.score - self.lvl_start) / max(1, self.lvl_goal - self.lvl_start)
            lab = tr("ETAP {}", self.level) if self.mode in LEVEL_MODES else tr("Cel")
            self.text(lab + "  ·  " + tr("cel {}", self.fmt(self.lvl_goal)), rx + rw / 2, y, 22 * u, GOLD)
            self.bar(rx + 30 * u, y + 18 * u, rw - 60 * u, 28 * u, frac, THEMES[self.theme][2])
        elif self.mode == 'adventure':
            for i, (kind, d, n, data) in enumerate(self.goal_items()[:2]):
                self.text(f"{d}/{n}" if kind != 'poison' else "", rx + rw / 2, y + i * 26 * u, 22 * u, GOLD)
        gs = self.gstats
        tm = int(gs['time'])
        rows = [(tr("Czas gry"), f"{tm // 60}:{tm % 60:02d}"), (tr("Najdłuższa kaskada"), f"x{gs['casc']}"),
                (tr("Zbite kamienie"), self.fmt(gs['gems']))]
        for i, (lab, val) in enumerate(rows):
            yy = 395 * u + i * 48 * u
            self.text(lab, rx + 30 * u, yy, 22 * u, (200, 200, 240), anchor='left', maxw=rw - 150 * u)
            self.text(val, rx + rw - 30 * u, yy, 26 * u, GOLD, anchor='right')
        p.end()
        p.show()

    def draw_over(self):
        u = self.u
        e = ease((self.t - self.over_at) / 0.7)
        big = self.mode not in ('adventure', 'versus', 'puzzle')
        if big:
            r = self.r
            r.draw_blend_mode = pygame.BLENDMODE_BLEND
            r.draw_color = (4, 2, 16, int(150 * e))
            r.fill_rect((0, 0, self.ow, self.oh))
            r.draw_blend_mode = pygame.BLENDMODE_NONE
        p = self.panel('over2' if big else 'over', (1240 if big else 760) * u, (740 if big else 700) * u)
        p.x, p.y, p.z = (self.ow / 2 if big else (self.region[0] + self.region[2]) / 2), self.oh / 2, (1 - e) * 1600 - 100
        p.scale = min(1.0, (self.ow - 40 * u) / p.w) if big else 1.0
        p.yaw, p.pitch = (1 - e) * -1.8 + math.sin(self.t * 0.6) * 0.03, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        if self.mode in ('adventure', 'versus', 'puzzle'):
            self.over_special(p, e)
            p.end()
            p.show()
            return
        self.over_main(p)
        p.end()
        p.show()

    def over_main(self, p):
        """Koniec gry: nabijany wynik, porownanie z rekordem, statystyki partii i wykres ostatnich gier."""
        u, t = self.u, self.t
        dt_ = self.t - self.over_at
        lw = 600 * u                                     # lewa kolumna
        lx = lw / 2 + 20 * u
        gain = getattr(self, 'over_gain', 0)
        if gain:
            self.text(tr("+{} monet", gain), lx, p.h - 30 * u, 24 * u, (160, 220, 255))
        title = tr(OVER_TITLES.get(self.over_reason, "KONIEC GRY"))
        self.text(title, p.w / 2, 62 * u, 60 * u, GOLD, depth=7, maxw=p.w - 60 * u)
        k = ease((dt_ - 0.3) / 1.6)                      # wynik nabija sie jak licznik
        n = int(k * 24)
        if n > self.over_tick and k < 1:
            self.over_tick = n
            self.sfx.play('arrive', 0.5)
        shown = int(self.score * k)
        prev = self.over_prev_best
        newbest = self.score > prev and self.score > 0
        self.text(tr("WYNIK"), lx, 150 * u, 26 * u, (180, 180, 230))
        pop = max(0.0, 1 - abs(dt_ - 1.95) * 4) if newbest else 0.0
        self.text(self.fmt(shown), lx, 222 * u, 96 * u * (1 + 0.15 * pop), depth=7, maxw=lw - 40 * u)
        if k >= 1 and newbest:                           # nowy rekord: promienie i pulsujacy napis
            pz = 0.5 + 0.5 * math.sin(t * 6)
            self.add(self.t_rays, lx, 222 * u, 520 * u, GOLD, 120, t * 30)
            self.text(tr("NOWY REKORD!"), lx, 300 * u, 40 * u, (255, 240, 120), alpha=200 + 55 * pz, depth=4)
            if prev:
                self.text(tr("poprzedni: {}", self.fmt(prev)), lx, 342 * u, 22 * u, (200, 200, 240))
        elif prev:
            self.text(tr("Rekord: {}", self.fmt(prev)), lx, 300 * u, 26 * u, (210, 210, 245))
            self.bar(lx - 220 * u, 325 * u, 440 * u, 26 * u, min(1.0, shown / max(1, prev)), (150, 110, 255))
        if self.mode == 'daily':
            sub = tr(MODE_NAMES['weekly' if self.weekly else 'daily'])
        else:
            sub = tr("Etap {}", self.level) + f"  ·  {tr(self.diff['name'])}"
        self.text(sub, lx, 382 * u, 26 * u, (200, 200, 240), maxw=lw - 40 * u)
        bw, bh = 460 * u, 76 * u
        x0 = lx - bw / 2
        if self.entering:
            pulse = 0.7 + 0.3 * math.sin(self.t * 6)
            head = tr("NOWY REKORD!") if self.rank() == 0 else tr("MIEJSCE {} NA LIŚCIE!", self.rank() + 1)
            if not newbest or self.rank() != 0:
                self.text(head, lx, 430 * u, 36 * u, (255, 240, 120), alpha=255 * pulse, depth=4, maxw=lw - 40 * u)
            self.text(tr("Wpisz imię i naciśnij Enter:"), lx, 470 * u, 24 * u, (210, 210, 245), maxw=lw - 40 * u)
            self.rounded(bw, 70 * u, (10, 10, 30, 240), (255, 220, 140, 200), radius=20 * u).draw(
                dstrect=(int(x0), int(495 * u), int(bw), int(70 * u)))
            if self.entry_fresh:                         # podpowiedziane imie - zaznaczone
                tw = self.font(38 * u).size(self.entry)[0]
                self.rounded(tw + 20 * u, 50 * u, (120, 90, 255, 200), radius=10 * u).draw(
                    dstrect=(int(lx - tw / 2 - 10 * u), int(505 * u), int(tw + 20 * u), int(50 * u)))
                self.text(self.entry, lx, 530 * u, 38 * u, (255, 255, 255))
            else:
                caret = "|" if int(self.t * 2) % 2 == 0 else " "
                self.text(self.entry + caret, lx, 530 * u, 38 * u, (255, 255, 255))
            self.button(tr("Zapisz"), lx - 150 * u, 590 * u, 300 * u, bh, self.save_record, primary=True)
        else:
            if self.saved:
                rk = getattr(self, 'over_rank', 1)
                pulse = 0.7 + 0.3 * math.sin(self.t * 6)
                head = tr("NOWY REKORD!") if rk == 0 else tr("MIEJSCE {} NA LIŚCIE!", rk + 1)
                if not newbest or rk != 0:
                    self.text(head, lx, 418 * u, 32 * u, (255, 240, 120), alpha=255 * pulse, depth=4, maxw=lw - 40 * u)
                self.text(tr("Wynik zapisany na liście rekordów!"), lx, 455 * u, 22 * u, (255, 230, 140),
                          maxw=lw - 40 * u)
            elif self.score > 0 and self.table():        # poza najlepsza osemka - bez wpisu
                lst = self.table()
                self.text(tr("Do najlepszej ósemki zabrakło {} pkt", self.fmt(lst[-1]['score'] - self.score + 1)),
                          lx, 440 * u, 24 * u, (200, 190, 240), maxw=lw - 40 * u)
            replay = 'weekly' if self.mode == 'daily' and self.weekly else self.mode
            self.button(tr("Zagraj ponownie"), x0, 490 * u, bw, bh, lambda: self.start(replay), primary=True)
            hb = (bw - 16 * u) / 2
            self.button(tr("Rekordy"), x0, 580 * u, hb, bh, lambda: self.open_sub('records'))
            self.button(tr("Menu główne"), x0 + hb + 16 * u, 580 * u, hb, bh, lambda: self.go('title'))
        # prawa kolumna: statystyki partii
        gs = self.gstats
        tm = int(gs['time'])
        stats = [("Najdłuższa kaskada", f"x{gs['casc']}"), ("Zbite kamienie", self.fmt(gs['gems'])),
                 ("Specjalne kamienie", str(gs['specials'])), ("Użyte moce", str(gs['powers'])),
                 ("Czas gry", f"{tm // 60}:{tm % 60:02d}"),
                 ("Mnożnik", f"x{gs['mult']}") if self.mode in MULT_MODES else ("Etap", str(self.level))]
        rx0 = lw + 30 * u
        tw_, th_ = (p.w - rx0 - 40 * u) / 3, 110 * u
        for i, (lab, val) in enumerate(stats):
            kk = ease((dt_ - 0.5 - i * 0.12) / 0.4)
            x, y = rx0 + (i % 3) * tw_, 120 * u + (i // 3) * (th_ + 14 * u)
            y += (1 - kk) * 60 * u
            self.rounded(tw_ - 12 * u, th_, (255, 255, 255, int(18 * kk)), (255, 225, 150, int(90 * kk)),
                         radius=20 * u).draw(dstrect=(int(x), int(y), int(tw_ - 12 * u), int(th_)))
            self.text(val, x + (tw_ - 12 * u) / 2, y + 44 * u, 40 * u, GOLD, alpha=255 * kk, depth=3,
                      maxw=tw_ - 30 * u)
            self.text(tr(lab), x + (tw_ - 12 * u) / 2, y + 88 * u, 19 * u, (200, 200, 240), alpha=255 * kk,
                      maxw=tw_ - 24 * u)
        self.history_chart(rx0, 380 * u, p.w - rx0 - 40 * u, 300 * u, dt_)

    def player_name(self):
        n = (self.settings.get('name') or "").strip()
        return n if n and n not in ("Gracz",) + lg.TEXTS["Gracz"] else tr("Gracz")

    def player_history(self):
        """Ostatnie wyniki biezacego gracza w tym trybie (stare wpisy bez imienia tez sa jego)."""
        me = self.player_name()
        out = []
        for h in self.progress.get('history', {}).get(self.hist_key(), []):
            if isinstance(h, dict):
                if h.get('n') in (None, me):
                    out.append(h['s'])
            else:
                out.append(h)
        return out[-12:]

    @staticmethod
    def nice_max(v):
        """Zaokraglony gorny zakres osi (1, 2, 2.5, 5 x 10^n)."""
        if v <= 0:
            return 100
        m = 10 ** int(math.floor(math.log10(v)))
        for f in (1, 2, 2.5, 5, 10):
            if f * m >= v:
                return f * m
        return 10 * m

    def history_chart(self, x, y, w, h, dt_):
        """Wykres ostatnich gier gracza: os z podzialka, wypelnienie pod gladka krzywa, srednia, rekord
        i biezaca gra z wartosciami; skala dopasowana do wynikow gracza."""
        u, t = self.u, self.t
        w -= 12 * u
        self.rounded(w, h, (6, 4, 26, 200), (170, 140, 255, 90), radius=22 * u).draw(
            dstrect=(int(x), int(y), int(w), int(h)))
        name = self.player_name()
        self.text(tr("Ostatnie gry") + "  ·  " + name, x + 24 * u, y + 30 * u, 21 * u, (215, 205, 255),
                  anchor='left', maxw=w * 0.55)
        hist = self.player_history()
        if len(hist) < 2:
            self.text(tr("Zagraj więcej, aby zobaczyć wykres"), x + w / 2, y + h / 2 + 10 * u, 22 * u,
                      (160, 160, 210))
            return
        avg = sum(hist) / len(hist)
        best = max(hist)
        lo = min(hist)
        bot = 0.0
        if lo > best * 0.55:                             # rowne wyniki - os nie od zera, widac roznice
            bot = lo * 0.7
        step = self.nice_max((best * 1.05 - bot) / 4)    # okragla podzialka (1, 2, 2,5, 5 x 10^n)
        bot = math.floor(bot / step) * step
        top = bot + step * math.ceil((best * 1.05 - bot) / step)
        span = max(1, top - bot)
        ticks = int(round(span / step))
        gx0, gx1 = x + 70 * u, x + w - 30 * u
        gy0, gy1 = y + 86 * u, y + h - 46 * u
        Y = lambda v: gy1 - (gy1 - gy0) * (v - bot) / span
        tw = self.t_white
        for i in range(ticks + 1):                       # podzialka osi Y
            v = bot + step * i
            yy = Y(v)
            self.seg(tw, gx0, yy, gx1, yy, max(1, 1.5 * u), (255, 255, 255), 28 if i else 60)
            self.text(self.fmt_short(v), gx0 - 10 * u, yy, 17 * u, (160, 155, 210), anchor='right')
        n = len(hist)
        xs = [gx0 + (gx1 - gx0) * i / (n - 1) for i in range(n)]
        k = ease((dt_ - 0.6) / 1.2)                      # krzywa rysuje sie od lewej
        pts = [(xs[i], Y(v)) for i, v in enumerate(hist)]
        smooth = []                                      # gladka krzywa (Catmull-Rom)
        for i in range(n - 1):
            p0, p1, p2, p3 = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(n - 1, i + 2)]
            for j in range(8):
                s_ = j / 8
                s2, s3 = s_ * s_, s_ * s_ * s_
                smooth.append(tuple(0.5 * (2 * p1[q] + (-p0[q] + p2[q]) * s_ + (2 * p0[q] - 5 * p1[q] + 4 * p2[q] - p3[q]) * s2
                                           + (-p0[q] + 3 * p1[q] - 3 * p2[q] + p3[q]) * s3) for q in range(2)))
        smooth.append(pts[-1])
        cut_x = gx0 + (gx1 - gx0) * k
        vis = [q for q in smooth if q[0] <= cut_x + 0.5]
        if len(vis) >= 2:
            tw.color, tw.alpha = (255, 255, 255), 255
            for a_, b_ in zip(vis, vis[1:]):             # wypelnienie pod krzywa: od fioletu do przezroczystosci
                c_top = (150, 110, 255, 120)
                c_bot = (150, 110, 255, 0)
                tw.draw_quad((a_[0], a_[1]), (b_[0], b_[1]), (b_[0], gy1), (a_[0], gy1), (0, 0), (1, 0), (1, 1), (0, 1),
                             c_top, c_top, c_bot, c_bot)
            ya = Y(avg)                                  # srednia - przerywana
            for j in range(16):
                xa = gx0 + (gx1 - gx0) * j / 16
                self.seg(tw, xa, ya, xa + (gx1 - gx0) / 34, ya, 2.5 * u, (120, 220, 255), 170)
            self.text(tr("średnia"), gx0 + 6 * u, ya - 12 * u, 15 * u, (120, 220, 255), anchor='left')
            self.strip(vis, 14 * u, (150, 110, 255), 200)
            self.strip(vis, 5 * u, (255, 255, 255), 230)
        bi = max(range(n), key=lambda i: hist[i])
        for i, (px_, py_) in enumerate(pts):
            if px_ > cut_x + 0.5:
                break
            last, isbest = i == n - 1, i == bi
            col = GOLD if isbest else (200, 180, 255)
            self.add(self.t_glow, px_, py_, (54 if last else 30) * u, GOLD if last else col, 255)
            self.rounded(12 * u, 12 * u, col + (255,), (255, 255, 255, 255), radius=6 * u).draw(
                dstrect=(int(px_ - 6 * u), int(py_ - 6 * u), int(12 * u), int(12 * u)))
            if isbest and not last:
                self.add(self.t_star, px_, py_ - 22 * u, 34 * u, GOLD, 255, t * 60)
                if i < n - 2:                            # obok biezacej gry etykieta by sie nakladala
                    self.text(self.fmt_short(hist[i]), px_, py_ - 44 * u, 17 * u, GOLD)
            if last:
                pz = 0.5 + 0.5 * math.sin(t * 5)
                self.add(self.t_ring, px_, py_, (40 + 14 * pz) * u, (255, 255, 255), 200)
                by_ = py_ - 54 * u if py_ - 54 * u > gy0 - 10 * u else py_ + 20 * u     # pod punktem, gdy brak miejsca
                self.rounded(110 * u, 34 * u, (255, 205, 70, 255), (255, 255, 255, 230), radius=17 * u).draw(
                    dstrect=(int(px_ - 120 * u), int(by_), int(110 * u), int(34 * u)))
                self.text(self.fmt_short(hist[i]), px_ - 65 * u, by_ + 17 * u, 18 * u, (70, 35, 0), shadow=False)
        for i in range(n):                               # numery gier na osi X
            lab = tr("teraz") if i == n - 1 else str(i - n + 1)
            self.text(lab, xs[i], gy1 + 20 * u, 15 * u, (150, 145, 200))
        cur = hist[-1]                                   # podsumowanie i trend
        diff = (cur - avg) / max(1, avg) * 100
        tcol = (120, 255, 150) if diff >= 0 else (255, 120, 120)
        tail = ("+" if diff >= 0 else "") + f"{diff:.0f}% " + tr("od średniej")
        tw_ = self.font(self.qpx(17 * u)).size(tail)[0]
        self.text(tail, x + w - 24 * u, y + 30 * u, 17 * u, tcol, anchor='right')
        self.text(tr("Najlepszy: {}", self.fmt(best)), x + 24 * u, y + 56 * u, 17 * u, GOLD, anchor='left')

    def fmt_short(self, v):
        v = int(v)
        if v >= 1_000_000:
            return f"{v / 1_000_000:.1f}M".replace('.0M', 'M')
        if v >= 10_000:
            return f"{v / 1000:.0f}k"
        return self.fmt(v)

    def over_special(self, p, e):
        u = self.u
        bw, bh = 520 * u, 80 * u
        x0 = (p.w - bw) / 2
        if self.mode == 'puzzle':
            win = self.over_reason == 'puzzle_win'
            self.text(tr("ZAGADKA {}", self.puz_idx + 1), p.w / 2, 60 * u, 30 * u, (200, 200, 240))
            self.text(tr(OVER_TITLES.get(self.over_reason, "PORAŻKA!")), p.w / 2, 125 * u, 54 * u,
                      GOLD if win else (255, 150, 150), depth=7, maxw=p.w - 60 * u)
            if win:
                k = ease((self.t - self.over_at - 0.3) / 0.5)
                self.add(self.t_rays, p.w / 2, 255 * u, 360 * u * k, GOLD, 160, self.t * 30)
                self.add(self.t_star, p.w / 2, 255 * u, 160 * u * k, GOLD, 255, self.t * 20)
                if getattr(self, 'over_gain', 0):
                    self.text(tr("+{} monet", self.over_gain), p.w / 2, 345 * u, 28 * u, (160, 220, 255))
                nxt = self.puz_idx + 1
                if nxt < len(PUZZLES):
                    self.button(tr("Dalej"), x0, 400 * u, bw, bh, lambda: self.start('puzzle', nxt), primary=True)
                self.button(tr("Powtórz"), x0, 495 * u, bw, bh, lambda: self.start('puzzle', self.puz_idx))
            else:
                self.text(tr("Spróbuj jeszcze raz!"), p.w / 2, 260 * u, 32 * u, (220, 220, 250))
                self.button(tr("Powtórz"), x0, 400 * u, bw, bh, lambda: self.start('puzzle', self.puz_idx),
                            primary=True)
            self.button(tr("Lista zagadek"), x0, 590 * u, bw, bh, lambda: self.go('puzzles'))
            return
        if self.mode == 'versus':
            a, b = self.vs['scores']
            title = tr("REMIS!") if a == b else (tr("WYGRAŁEŚ!") if a > b else tr("WYGRYWA KOMPUTER!"))
            self.text(title, p.w / 2, 80 * u, 60 * u, GOLD, depth=7, maxw=p.w - 60 * u)
            st = self.progress['stats']
            self.text(tr("Bilans z komputerem: {} - {}", st.get('vs_w', 0), st.get('vs_l', 0)), p.w / 2, 340 * u,
                      26 * u, (200, 200, 240))
            for i, sc in enumerate((a, b)):
                win = sc == max(a, b)
                self.text(tr("TY") if i == 0 else tr("KOMPUTER"), p.w / 2 - 150 * u, 200 * u + i * 90 * u, 34 * u,
                          GOLD if win else (200, 200, 240), anchor='left', depth=2)
                self.text(self.fmt(sc), p.w / 2 + 210 * u, 200 * u + i * 90 * u, 44 * u, (255, 255, 255),
                          anchor='right', depth=4)
            self.button(tr("Zagraj ponownie"), x0, 400 * u, bw, bh, lambda: self.start('versus'), primary=True)
            self.button(tr("Menu główne"), x0, 495 * u, bw, bh, lambda: self.go('title'))
            return
        win = self.over_reason == 'adv_win'
        title = tr("ETAP UKOŃCZONY!") if win else tr(OVER_TITLES.get(self.over_reason, "PORAŻKA!"))
        self.text(tr("ETAP {}", self.adv_idx + 1), p.w / 2, 60 * u, 30 * u, (200, 200, 240))
        self.text(title, p.w / 2, 120 * u, 58 * u, GOLD, depth=7, maxw=p.w - 60 * u)
        if win:
            for i in range(3):                           # gwiazdki wskakuja po kolei
                k = ease((self.t - self.over_at - 0.4 - i * 0.3) / 0.4)
                on = i < self.over_stars
                sz = 150 * u * k * (1.15 if i == 1 else 1)
                self.add(self.t_glow, p.w / 2 + (i - 1) * 170 * u, 245 * u, sz * 1.6, (255, 200, 80), 160 * k * on)
                self.add(self.t_star, p.w / 2 + (i - 1) * 170 * u, 245 * u - (25 * u if i == 1 else 0), sz,
                         (255, 220, 90) if on else (70, 70, 100), 255 * k, self.t * 20 * on)
            self.text(tr("+{} monet", getattr(self, 'over_gain', 0)), p.w / 2, 345 * u, 28 * u, (160, 220, 255))
            nxt = self.adv_idx + 1
            if nxt < len(ADVENTURE):
                self.button(tr("Dalej"), x0, 400 * u, bw, bh, lambda: self.start('adventure', nxt), primary=True)
            self.button(tr("Powtórz"), x0, 495 * u, bw, bh, lambda: self.start('adventure', self.adv_idx))
        else:
            self.text(tr("Spróbuj jeszcze raz!"), p.w / 2, 260 * u, 32 * u, (220, 220, 250))
            self.button(tr("Powtórz"), x0, 400 * u, bw, bh, lambda: self.start('adventure', self.adv_idx), primary=True)
            self.button(tr("Mapa"), x0, 495 * u, bw, bh, lambda: self.open_sub('map'))
        if win:
            self.button(tr("Mapa"), x0, 590 * u, bw, bh, lambda: self.open_sub('map'))

    # --- ekrany: wybor trybu, mapa przygody, sklep, osiagniecia -------------------------
    def screen_title(self, text, colors=None):
        st = self.screen_t
        self.text3d(text, self.ow / 2, 70 * self.u, 0, 90 * self.u, colors or [GOLD],
                    yaw=math.sin(self.t * 0.7) * 0.2, depth=12,
                    letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.06) / 0.6)) * 2000))

    def back_panel(self, name):
        u = self.u
        e = ease((self.screen_t - 0.3) / 0.6)
        p = self.panel(name, 340 * u, 110 * u)
        p.x, p.y, p.z, p.yaw, p.pitch = self.ow / 2, self.oh - 50 * u, (1 - e) * 1000, 0.0, 0.0
        p.scale = 0.75
        p.alpha = 255 * e
        p.begin()
        self.button(tr("Wróć"), 10 * u, 10 * u, 320 * u, 90 * u, self.go_back, primary=True)
        p.end()
        p.show()

    def draw_modes(self):
        """Wybor trybu: pasek z poziomem trudnosci i piec kart z ilustracja, opisem i rekordem."""
        u, st, t = self.u, self.screen_t, self.t
        self.screen_title(tr("GRAJ"), GEM_UI[:KINDS])
        e = ease(st / 0.6)
        p = self.panel('modetabs', 1180 * u, 96 * u)
        p.x, p.y, p.z, p.yaw, p.pitch = self.ow / 2, 160 * u, (1 - e) * 1000, 0.0, 0.0
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.alpha = 255 * e
        p.begin()
        self.button(tr("Wróć"), 8 * u, 10 * u, 200 * u, 76 * u, self.go_back, px=32 * u)
        cur = self.settings['difficulty']
        for i, k in enumerate(DIFF_ORDER):
            self.button(tr(DIFFS[k]['name']), 228 * u + i * 318 * u, 10 * u, 306 * u, 76 * u,
                        lambda k=k: self.set_mode_diff(k), px=30 * u, primary=k == cur, bid=('mdiff', k))
        p.end()
        p.show()
        info = tr(DIFFS[cur]['info'])
        iw = min(self.ow - 60 * u, self.font(self.qpx(22 * u)).size(info)[0] + 60 * u)
        self.rounded(iw, 40 * u, (10, 6, 30, 200), radius=20 * u).draw(
            dstrect=(int(self.ow / 2 - iw / 2), int(212 * u), int(iw), int(40 * u)))
        self.text(info, self.ow / 2, 232 * u, 22 * u, (215, 215, 245), maxw=self.ow - 80 * u)
        modes = [('classic', "Etapy z limitem ruchów, bossowie co 5 etapów", (255, 200, 90)),
                 ('timed', "Zbijaj szybko - czas ucieka", (110, 230, 140)),
                 ('butterfly', "Uwolnij motyle, zanim uciekną!", (255, 130, 210)),
                 ('ice', "Nie daj się zamrozić!", ICE_COL),
                 ('blitz', "60 sekund i deszcz kamieni specjalnych", (255, 220, 90)),
                 ('nomiss', "Bez limitu ruchów, ale pomyłka kosztuje życie", (255, 120, 150)),
                 ('mutate', "Plansza co 4 ruchy zmienia kształt · 40 ruchów", (120, 255, 200)),
                 ('tower', "Kamienie spadają z góry - nie daj im sięgnąć szczytu", (120, 200, 255)),
                 ('mine', "Przekop się w głąb ziemi i znajdź skarby", (220, 160, 90)),
                 ('puzzle', "Wyczyść planszę w podanej liczbie ruchów", (200, 160, 255)),
                 ('versus', "Ty kontra komputer - ruchy na zmianę", (255, 120, 120)),
                 ('weekly', "Ta sama plansza przez cały tydzień · 45 ruchów", (255, 190, 90))]
        cols = 2 if self.narrow else 4                   # 4 + 4 + 4 karty, w pionie po dwie
        cw, ch, gap = (470 * u, 250 * u, 20 * u) if self.narrow else (350 * u, 230 * u, 20 * u)
        nrow = (len(modes) + cols - 1) // cols
        PW, PH = cols * cw + (cols - 1) * gap + 10 * u, nrow * (ch + gap) + 10 * u
        p = self.panel('modes3', PW, PH)
        p.scale = min(1.0, (self.ow - 30 * u) / PW, (self.oh - 290 * u) / PH)
        p.x, p.y, p.z = self.ow / 2, 270 * u + PH * p.scale / 2, (1 - ease(st / 0.7)) * 1500
        p.yaw, p.pitch = math.sin(t * 0.5) * 0.015, -0.03
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        for i, (m, info, col) in enumerate(modes):
            row, j = divmod(i, cols)
            n_row = min(cols, len(modes) - row * cols)
            x = (PW - (n_row * cw + (n_row - 1) * gap)) / 2 + j * (cw + gap)
            y = 5 * u + row * (ch + gap)
            k = self.stag(i, 0.25, 0.05)
            y += (1 - k) * 700 * u
            self.mode_card(m, info, col, x, y, cw, ch, i)
        p.end()
        p.show()

    def set_mode_diff(self, k):
        if k != self.settings['difficulty']:
            self.settings['difficulty'] = k
            self.save_settings()
            self.sfx.play('select')

    def mode_card(self, m, info, col, x, y, w, h, i):
        """Karta trybu: ilustracja, nazwa, opis i rekord (albo postep); wszystko skaluje sie z karta."""
        u, t = self.u, self.t
        K = h / (330 * u)
        act = (lambda: self.go('puzzles')) if m == 'puzzle' else (lambda m=m: self.start(m))
        hov = self.hot(x, y, w, h, act, ('mode', m))
        y += -8 * u if hov else 0
        if hov:
            self.add(self.t_glow, x + w / 2, y + h / 2, w * 1.3, col, 90)
        self.soft_shadow(x, y, w, h, 130)
        self.tile_bg(w, h, col, hov, x, y)
        self.rounded(w - 20 * u, h * 0.42, (0, 0, 20, 110), radius=20 * u).draw(
            dstrect=(int(x + 10 * u), int(y + 10 * u), int(w - 20 * u), int(h * 0.42)))
        cx, iy = x + w / 2, y + 10 * u + h * 0.21
        sc = (1.12 if hov else 1.0) * K
        self.add(self.t_glow, cx, iy, 240 * u * sc, col, 110)
        if m == 'classic':                               # trzy kamienie w wachlarzu
            for j, kk in enumerate((0, 3, 4)):
                a = (j - 1) * 0.55
                self.draw_gem_px(kk, cx + math.sin(a) * 80 * u * K, iy + (1 - math.cos(a)) * 60 * u * K - 6 * u,
                                 (84 if j == 1 else 70) * u * sc, t * 0.2 + j * 0.3)
        elif m in ('timed', 'blitz'):                    # tarcza zegara / piorun blitzu
            if m == 'blitz':
                ic = self.t_power['lightning']
                ic.color, ic.alpha = (255, 255, 255), 255
                isz = 100 * u * sc * (1 + 0.06 * math.sin(t * 8))
                ic.draw(dstrect=(int(cx - 60 * u * K - isz / 2), int(iy - isz / 2), int(isz), int(isz)))
                self.text("60", cx + 45 * u * K, iy, 60 * u * K, (255, 220, 90), depth=4)
            else:
                self.add(self.t_ring, cx, iy, 130 * u * sc, col, 255)
                self.add(self.t_ring, cx, iy, 112 * u * sc, (255, 255, 255), 120)
                a = t * 2.5 - math.pi / 2
                self.seg(self.t_beam, cx, iy, cx + math.cos(a) * 44 * u * K, iy + math.sin(a) * 44 * u * K, 10 * u * K,
                         (255, 255, 255), 255)
                self.add(self.t_glow, cx, iy, 30 * u * K, (255, 255, 255), 255)
                self.text("60", cx, iy + 30 * u * K, 22 * u * K, col)
        elif m == 'butterfly':
            for j in range(2):
                flap = 0.5 + 0.5 * math.sin(t * 8 + j * 1.7)
                c1, c2 = self.bfly_colors(j)
                self.draw_bfly(cx + (j - 0.5) * 130 * u * K, iy + math.sin(t * 2 + j) * 10 * u * K, 110 * u * sc, c1, c2,
                               flap, math.sin(t * 1.3 + j) * 0.3)
        elif m == 'ice':
            self.draw_gem_px(4, cx, iy, 110 * u * sc, t * 0.15)
            for j in range(5):
                a = t * 0.8 + j * 2 * math.pi / 5
                self.add(self.t_star, cx + math.cos(a) * 75 * u * K, iy + math.sin(a) * 45 * u * K, 34 * u * K, ICE_COL,
                         230, t * 90 + j * 30)
        elif m == 'mutate':                              # mala plansza, ktorej ksztalt sie zmienia
            st_ = int(t / 1.2) % 4
            cut = [{(0, 1), (0, 2)}, {(3, 0), (2, 0), (3, 1)}, {(1, 3), (2, 3)}, {(1, 1), (1, 2), (2, 1), (2, 2)}][st_]
            cs = 34 * u * K
            for r in range(4):
                for c in range(4):
                    if (r, c) in cut:
                        continue
                    self.draw_gem_px((r * 4 + c * 3) % 6, cx + (c - 1.5) * cs, iy + (r - 1.5) * cs, cs * 0.95,
                                     t * 0.2 + r * 0.1)
        elif m == 'nomiss':                              # trzy bijace serca
            for j in range(3):
                hs = 62 * u * sc * (1 + 0.12 * max(0.0, math.sin(t * 6 - j * 0.6)))
                ts = self.t_sym[6]
                ts.color, ts.alpha = (255, 80, 110), 255
                hx = cx + (j - 1) * 80 * u * K
                self.add(self.t_glow, hx, iy, hs * 1.6, (255, 60, 90), 140)
                ts.draw(dstrect=(int(hx - hs / 2), int(iy - hs / 2), int(hs), int(hs)))
        elif m == 'tower':                               # kolumna kamieni, z gory spada kolejny
            for j, kk in enumerate((2, 5, 1)):
                self.draw_gem_px(kk, cx, iy + (40 - j * 38) * u * K, 52 * u * sc, 0.1 * j)
            fall = (t * 0.8) % 1.0
            self.draw_gem_px(3, cx, iy - (100 - 60 * fall) * u * K, 52 * u * sc, t * 0.5, 255 * (1 - fall * 0.3))
        elif m == 'mine':                                # kilof nad zlotem w ziemi
            self.rounded(200 * u * K, 50 * u * K, (110, 75, 40, 255), radius=14 * u * K).draw(
                dstrect=(int(cx - 100 * u * K), int(iy + 15 * u * K), int(200 * u * K), int(50 * u * K)))
            self.add(self.t_glow, cx, iy + 35 * u * K, 90 * u * K, GOLD, 200)
            self.add(self.t_star, cx + 30 * u * K, iy + 35 * u * K, 50 * u * K, GOLD, 255, t * 60)
            ic = self.t_power['hammer']
            ic.color, ic.alpha = (255, 255, 255), 255
            isz = 90 * u * sc
            ic.draw(dstrect=(int(cx - 30 * u * K - isz / 2), int(iy - 35 * u * K - isz / 2), int(isz), int(isz)),
                    angle=-20 + 25 * math.sin(t * 4))
        elif m == 'puzzle':
            self.text("?", cx, iy, 110 * u * sc, (220, 190, 255), depth=6)
            self.draw_gem_px(0, cx - 85 * u * K, iy + 20 * u * K, 48 * u * sc, t * 0.3)
            self.draw_gem_px(4, cx + 85 * u * K, iy + 20 * u * K, 48 * u * sc, -t * 0.3)
        elif m == 'weekly':                              # kartka kalendarza z numerem tygodnia
            cw_, ch_ = 120 * u * sc, 112 * u * sc
            self.rounded(cw_, ch_, (255, 250, 240, 255), (255, 190, 90, 255), radius=14 * u).draw(
                dstrect=(int(cx - cw_ / 2), int(iy - ch_ / 2), int(cw_), int(ch_)))
            self.rounded(cw_, ch_ * 0.3, (240, 150, 40, 255), radius=14 * u).draw(
                dstrect=(int(cx - cw_ / 2), int(iy - ch_ / 2), int(cw_), int(ch_ * 0.3)))
            self.text(tr("TYDZIEŃ"), cx, iy - ch_ * 0.35, 18 * u * K, (255, 255, 255), shadow=False)
            self.text(str(datetime.date.today().isocalendar()[1]), cx, iy + ch_ * 0.12, 54 * u * K, (90, 40, 20),
                      shadow=False)
        else:                                            # pojedynek z komputerem
            self.draw_gem_px(0, cx - 95 * u * K, iy, 80 * u * sc, t * 0.3)
            self.draw_gem_px(4, cx + 95 * u * K, iy, 80 * u * sc, -t * 0.3)
            self.text("VS", cx, iy, 52 * u * K * (1 + 0.06 * math.sin(t * 5)), GOLD, depth=5)
        self.text(tr(MODE_NAMES[m]), cx, y + h * 0.6, 32 * u * K, col if hov else (255, 255, 255), depth=3,
                  maxw=w - 30 * u)
        self.text(tr(info), cx, y + h * 0.74, 20 * u * K, (200, 200, 240), maxw=w - 30 * u)
        st_ = self.progress['stats']
        if m == 'versus':
            lab, good = tr("Bilans: {} - {}", st_.get('vs_w', 0), st_.get('vs_l', 0)), True
        elif m == 'puzzle':
            nd = len(self.progress.get('puzzle', []))
            lab, good = tr("Rozwiązane: {}/{}", nd, len(PUZZLES)), nd > 0
        else:
            if m == 'weekly':
                wl = self.scores['daily'].get(self.week_key(), [])
                best = wl[0]['score'] if wl else 0
            else:
                best = self.best(m)
            lab, good = (tr("Rekord: {}", self.fmt(best)), True) if best else (tr("Brak rekordu"), False)
        bh = 34 * u * K
        self.rounded(w - 100 * u, bh, (0, 0, 20, 140), col + (120,), radius=bh / 2).draw(
            dstrect=(int(x + 50 * u), int(y + h - bh - 12 * u * K), int(w - 100 * u), int(bh)))
        self.text(lab, cx, y + h - bh / 2 - 12 * u * K, 19 * u * K, GOLD if good else (180, 180, 220),
                  maxw=w - 120 * u)

    def adv_unlocked(self, i):
        return i == 0 or self.progress['adv'].get(str(i - 1), 0) > 0

    def draw_map(self):
        """Mapa przygody: kreta sciezka 30 etapow na pochylonej karcie 3D (kolko myszy przewija)."""
        u, st, t = self.u, self.screen_t, self.t
        adv = self.progress['adv']
        stars = sum(adv.values())
        self.screen_title(tr("PRZYGODA"), GEM_UI[:KINDS])
        self.add(self.t_star, self.ow / 2 - 70 * u, 150 * u, 54 * u, (255, 220, 90), 255, t * 30)
        self.text(f"{stars} / {len(ADVENTURE) * 3}", self.ow / 2 + 10 * u, 150 * u, 32 * u, GOLD, depth=2)
        W = min(1100 * u, self.ow - 40 * u)
        H = max(700 * u, min(1500 * u, self.oh - 330 * u))      # w pionie mapa jest wyzsza
        step = 115 * u
        cur = next((i for i in range(len(ADVENTURE)) if adv.get(str(i), 0) == 0), len(ADVENTURE) - 1)
        top = max(0.0, len(ADVENTURE) * step + 120 * u - H)
        if self.map_scroll is None:
            self.map_scroll = max(0.0, cur * step - H * 0.45)
        self.map_scroll = max(0.0, min(top, self.map_scroll))
        e = ease(st / 0.8)
        p = self.panel('map', W, H)
        p.x, p.y, p.z = self.ow / 2, 195 * u + H / 2, (1 - e) * 1400
        p.yaw, p.pitch = math.sin(t * 0.4) * 0.02, -0.38
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)

        def pos(i):
            return W / 2 + math.sin(i * 0.8) * W * 0.32, H - 80 * u - i * step + self.map_scroll

        for i in range(len(ADVENTURE) - 1):              # sciezka
            (x1, y1), (x2, y2) = pos(i), pos(i + 1)
            if max(y1, y2) < -60 * u or min(y1, y2) > H + 60 * u:
                continue
            done = adv.get(str(i), 0) > 0
            self.seg(self.t_beam, x1, y1, x2, y2, 18 * u, (255, 220, 120) if done else (90, 90, 140),
                     230 if done else 140)
        for i in range(len(ADVENTURE)):
            x, y = pos(i)
            if y < -70 * u or y > H + 70 * u:
                continue
            ok = self.adv_unlocked(i)
            sz = 96 * u
            hov = ok and self.hot(x - sz / 2, y - sz / 2, sz, sz, lambda i=i: self.start('adventure', i), ('adv', i))
            if i == cur:
                pz = 0.5 + 0.5 * math.sin(t * 4)
                self.add(self.t_ring, x, y, sz * (1.5 + 0.2 * pz), (255, 230, 140), 220, t * 60)
            if ok:
                self.add(self.t_glow, x, y, sz * (2.0 if hov else 1.5), GEM_UI[i % KINDS], 200 if hov else 120)
                self.draw_gem_px(i % KINDS, x, y, sz * (1.15 if hov else 1.0), t * 0.15 + i * 0.07)
            else:
                self.draw_gem_px(i % KINDS, x, y, sz * 0.8, 0.0, 70)
            self.text(str(i + 1), x, y, 30 * u, (255, 255, 255) if ok else (140, 140, 170), depth=3)
            got = adv.get(str(i), 0)
            for k in range(3):
                self.add(self.t_star, x + (k - 1) * 30 * u, y + 58 * u, 34 * u,
                         (255, 220, 90) if k < got else (60, 60, 90), 255)
        p.end()
        p.show()
        self.back_panel('mapback')

    def draw_shop(self):
        """Sklep: krysztaly zdobyte w grach wymienia sie na moce."""
        u, st = self.u, self.screen_t
        pr = self.progress
        self.screen_title(tr("SKLEP"))
        e = ease(st / 0.7)
        cols = 2 if self.narrow else 3
        rows = (len(POWERS) + cols - 1) // cols
        p = self.panel('shop', (1000 if self.narrow else 1500) * u, (120 + rows * 210) * u)
        p.scale = min(1.0, (self.ow - 30 * u) / p.w, (self.oh - 290 * u) / p.h)
        p.x, p.y, p.z = self.ow / 2, 165 * u + p.h * p.scale / 2, (1 - e) * 1500
        p.yaw, p.pitch = (1 - e) * -1.4 + math.sin(self.t * 0.6) * 0.02, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        disp = self.__dict__.setdefault('shop_disp', float(pr['crystals']))
        self.shop_disp = disp + (pr['crystals'] - disp) * min(1.0, 0.12)        # licznik krysztalow zjezdza
        cpop = self.__dict__.get('shop_cpop', 0.0)
        self.shop_cpop = max(0.0, cpop - 0.04)
        self.draw_gem_px(6, p.w / 2 - 120 * u, 55 * u, 60 * u * (1 + 0.4 * cpop), self.t * 0.2)
        self.text(tr("Kryształy: {}", int(round(self.shop_disp))), p.w / 2 - 80 * u, 55 * u, 36 * u * (1 + 0.15 * cpop),
                  (180, 230, 255), anchor='left', depth=3)
        deal = self.deal_kind()
        cw, ch = (p.w - 60 * u) / cols, 200 * u
        for i, k in enumerate(POWERS):
            x, y = 30 * u + (i % cols) * cw, 100 * u + (i // cols) * (ch + 10 * u)
            sk = self.stag(i, 0.35, 0.06, 0.5)
            y += (1 - sk) * 500 * u
            is_deal = k == deal
            if is_deal:                                  # oferta dnia: zlota ramka i swiatlo
                self.add(self.t_glow, x + (cw - 12 * u) / 2, y + ch / 2, cw * 1.1, GOLD, 70 + 40 * self.pulse)
            self.tile_bg(cw - 12 * u, ch, GOLD if is_deal else (150, 120, 220), is_deal, x, y)
            self.row_fx(x, y, cw - 12 * u, ch, i)
            if is_deal:
                self.rounded(190 * u, 34 * u, (230, 60, 80, 255), (255, 255, 255, 220), radius=17 * u).draw(
                    dstrect=(int(x + cw - 212 * u), int(y - 12 * u), int(190 * u), int(34 * u)))
                self.text(tr("OFERTA DNIA") + f" -{int(DEAL_OFF * 100)}%", x + cw - 117 * u, y + 5 * u, 18 * u,
                          (255, 255, 255), shadow=False, maxw=180 * u)
            ic = self.t_power[k]
            ic.alpha = 255
            sp_pop = self.__dict__.setdefault('shop_pop', {}).get(k, 0.0)
            isz = 90 * u * (1 + 0.06 * math.sin(self.t * 2.5 + i) + 0.5 * sp_pop)
            ix, iy = x + 65 * u, y + 62 * u
            self.add(self.t_glow, ix, iy, 160 * u, POWER_COL.get(k, (255, 220, 140)), 90)
            ic.draw(dstrect=(int(ix - isz / 2), int(iy - isz / 2), int(isz), int(isz)),
                    angle=math.sin(self.t * 1.5 + i) * 8 + (1 - sk) * 360)
            tw = cw - 150 * u
            self.text(tr(POWER_NAMES[k]), x + 125 * u, y + 38 * u, 28 * u, GOLD, anchor='left', depth=2, maxw=tw)
            self.text(tr("masz: {}", pr['powers'][k]), x + 125 * u, y + 78 * u, 22 * u, (220, 220, 250),
                      anchor='left')
            self.text(tr(POWER_INFO[k]), x + (cw - 12 * u) / 2, y + 122 * u, 19 * u, (190, 190, 235),
                      maxw=cw - 40 * u)
            price = self.price(k)
            can = pr['crystals'] >= price
            if sp_pop > 0:
                self.text("+1", ix + 50 * u, iy - 40 * u - (1 - sp_pop) * 40 * u, 30 * u, (120, 255, 150),
                          alpha=255 * sp_pop, depth=2)
            if is_deal:                                  # stara cena przekreslona
                ox_ = x + (cw - 12 * u) / 2 - 160 * u
                self.text(str(POWER_PRICE[k]), ox_, y + 166 * u, 22 * u, (200, 160, 160))
                self.seg(self.t_white, ox_ - 22 * u, y + 166 * u, ox_ + 22 * u, y + 166 * u, 3 * u, (255, 90, 90), 255)
            self.button(tr("Kup · {}", price), x + (cw - 12 * u) / 2 - 110 * u, y + 142 * u, 220 * u,
                        48 * u, lambda k=k: self.buy(k), primary=can, px=24 * u, bid=('buy', k))
            self.__dict__.setdefault('shop_pos', {})[k] = (ix, iy)
        for f in list(self.__dict__.get('shop_fly', [])):  # krysztaly leca z licznika do kupionej mocy
            f['t'] += 1 / 60
            kk = f['t'] / 0.6
            if kk >= 1:
                self.shop_fly.remove(f)
                if f['last']:
                    self.shop_pop[f['k']] = 1.0
                    self.sfx.play('make', 0.6)
                continue
            if kk < 0:
                continue
            tx, ty = self.shop_pos.get(f['k'], (p.w / 2, p.h / 2))
            e2 = ease_io(kk)
            fx = p.w / 2 - 120 * u + (tx - (p.w / 2 - 120 * u)) * e2
            fy = 55 * u + (ty - 55 * u) * e2 - math.sin(math.pi * e2) * 160 * u
            self.add(self.t_glow, fx, fy, 50 * u, (150, 220, 255), 200)
            self.draw_gem_px(6, fx, fy, 34 * u, self.t * 2 + f['t'])
        for kp in list(self.shop_pop):
            self.shop_pop[kp] = max(0.0, self.shop_pop[kp] - 0.03)
        p.end()
        p.show()
        self.back_panel('shopback')

    def deal_kind(self):
        """Oferta dnia: jedna moc z rabatem, inna kazdego dnia."""
        return POWERS[datetime.date.today().toordinal() % len(POWERS)]

    def price(self, k):
        """Cena mocy: bazowa (moc dnia taniej) + 50% bazowej za kazde wczesniejsze uzycie w tej grze."""
        base = POWER_PRICE[k] * ((1 - DEAL_OFF) if k == self.deal_kind() else 1)
        used = self.__dict__.get('pw_used', {}).get(k, 0) if self.screen == 'game' else 0
        return int(round(base * (1 + PRICE_STEP * used)))

    def buy(self, k):
        pr = self.progress
        price = self.price(k)
        if pr['crystals'] < price:
            self.sfx.play('bad')
            return
        pr['crystals'] -= price
        pr['powers'][k] += 1
        self.save_progress()
        self.sfx.play('powerup')
        self.shop_cpop = 1.0
        fly = self.__dict__.setdefault('shop_fly', [])
        n = 6
        for i in range(n):
            fly.append({'k': k, 't': -i * 0.06, 'last': i == n - 1})
        self.__dict__.setdefault('shop_pop', {})
        self.barrage(2, front=True)
        self.achieve('shop')

    def draw_ach(self):
        """Gablota trofeow na stronach: zdobyte zlote, reszta ciemna, ukryte jako ???; ostatnia strona - platyna."""
        u, st = self.u, self.screen_t
        got = set(self.progress['ach'])
        regular = [a for a in ACHIEVEMENTS if a[0] != 'platinum']
        pages = (len(regular) + ACH_PAGE - 1) // ACH_PAGE
        page = min(getattr(self, 'ach_page', 0), pages)
        self.text3d(tr("OSIĄGNIĘCIA"), self.ow / 2, 60 * u, 0, 80 * u, [GOLD, (255, 245, 180)],
                    yaw=math.sin(self.t * 0.7) * 0.2, depth=12,
                    letter_yaw=lambda i: math.sin(self.t * 2 + i * 0.7) * 0.25,
                    letter_off=lambda i: (0, 0, (1 - ease((st - i * 0.06) / 0.6)) * 2000))
        e = ease(st / 0.6)
        p = self.panel('achtabs', 1180 * u, 96 * u)
        p.x, p.y, p.z, p.yaw, p.pitch = self.ow / 2, 146 * u, (1 - e) * 1000, 0.0, 0.0
        p.scale = min(1.0, (self.ow - 30 * u) / p.w)
        p.alpha = 255 * e
        p.begin()
        self.button(tr("Wróć"), 8 * u, 10 * u, 200 * u, 76 * u, self.go_back, px=32 * u)
        tabs = [tr("Trofea {}", i + 1) for i in range(pages)] + [tr("Platyna")]
        tw = (1180 * u - 236 * u) / len(tabs)
        for i, lab in enumerate(tabs):
            self.button(lab, 228 * u + i * tw, 10 * u, tw - 12 * u, 76 * u, lambda i=i: self.set_ach_page(i),
                        px=28 * u, primary=i == page, bid=('achtab', i))
        p.end()
        p.show()
        e = ease(st / 0.7)
        acols = 2 if self.narrow else 3
        W = min(self.ow - 40 * u, 1000 * u) if self.narrow else min(self.ow - 60 * u, 1500 * u)
        AH = (40 + ((ACH_PAGE + acols - 1) // acols) * 110) * u if self.narrow else 700 * u
        p = self.panel('ach', W, AH)
        p.scale = min(1.0, (self.oh - 230 * u) / AH)
        p.x, p.y, p.z = self.ow / 2, 205 * u + AH * p.scale / 2, (1 - e) * 1500
        p.yaw, p.pitch = math.sin(self.t * 0.5) * 0.02, -0.04
        p.alpha = 255 * min(1, e * 2)
        p.begin()
        self.card(p.w, p.h)
        if page == pages:
            self.draw_platinum(p, got, len(regular))
        else:
            cw, ch = (p.w - 80 * u) / acols, 106 * u
            for j, (key, name, desc) in enumerate(regular[page * ACH_PAGE:(page + 1) * ACH_PAGE]):
                col, row = j % acols, j // acols
                x, y = 40 * u + col * cw, 20 * u + row * (ch + 4 * u)
                sk = self.stag(j, 0.35, 0.035, 0.4)
                y += (1 - sk) * 600 * u                  # karty wskakuja od dolu jedna po drugiej
                on = key in got
                hidden = key in HIDDEN_ACH and not on
                i = page * ACH_PAGE + j
                self.rounded(cw - 14 * u, ch, (255, 220, 120, 40) if on else (255, 255, 255, 10),
                             (255, 220, 120, 180) if on else (150, 120, 220, 120) if hidden else None,
                             radius=20 * u).draw(dstrect=(int(x), int(y), int(cw - 14 * u), int(ch)))
                tex = self.t_trophy if on else self.t_trophy_off
                tex.color, tex.alpha = (255, 255, 255), 255
                if on:                                   # zdobyte puchary lsnia i kolysza sie
                    self.add(self.t_rays, x + 53 * u, y + 53 * u, 150 * u, GOLD, 90, self.t * 40 + i * 20)
                    self.row_fx(x, y, cw - 14 * u, ch, i)
                tex.draw(dstrect=(int(x + 10 * u), int(y + 10 * u), int(86 * u), int(86 * u)),
                         angle=math.sin(self.t * 2 + i) * 6 if on else 0)
                if on:
                    self.add(self.t_star, x + 75 * u, y + 30 * u, 40 * u, (255, 255, 255), 200, self.t * 40 + i * 20)
                if hidden:                               # ukryte: znak zapytania na pucharze, mgielka
                    k = 0.5 + 0.5 * math.sin(self.t * 2 + i)
                    self.add(self.t_glow, x + 53 * u, y + 50 * u, 110 * u, (150, 110, 230), 60 + 50 * k)
                    self.text("?", x + 53 * u, y + 46 * u, 46 * u, (220, 200, 255))
                    self.text("???", x + 110 * u, y + 36 * u, 26 * u, (190, 170, 240), anchor='left')
                    self.text(tr("Ukryte osiągnięcie"), x + 110 * u, y + 75 * u, 19 * u, (150, 140, 190),
                              anchor='left', maxw=cw - 135 * u)
                    continue
                self.text(tr(name), x + 110 * u, y + 36 * u, 26 * u, GOLD if on else (170, 170, 200), anchor='left',
                          maxw=cw - 135 * u)
                self.text(tr(desc), x + 110 * u, y + 75 * u, 19 * u, (210, 210, 240) if on else (130, 130, 160),
                          anchor='left', maxw=cw - 135 * u)
        p.end()
        p.show()

    def draw_platinum(self, p, got, total):
        """Strona platyny: wielki puchar, postep i opis."""
        u, t = self.u, self.t
        have = sum(1 for a, _, _ in ACHIEVEMENTS if a != 'platinum' and a in got)
        on = 'platinum' in got
        cx, cy = p.w / 2, 250 * u
        k = ease(self.screen_t / 0.8)
        size = 300 * u * (0.6 + 0.4 * k) * (1 + 0.03 * math.sin(t * 2))
        if on:
            self.add(self.t_rays, cx, cy, size * 2.6, (220, 235, 255), 200, t * 30)
            self.add(self.t_rays, cx, cy, size * 2.0, rainbow_col(t * 0.2), 120, -t * 45)
            self.add(self.t_glow, cx, cy, size * 1.8, (200, 225, 255), 200)
        else:
            self.add(self.t_glow, cx, cy, size * 1.4, (120, 130, 170), 60 + 40 * (have / total))
        tex = self.t_trophy_plat if on else self.t_trophy_big
        tex.color, tex.alpha = (255, 255, 255), 255 if on else 140 + int(115 * have / total)
        tex.draw(dstrect=(int(cx - size / 2), int(cy - size / 2), int(size), int(size)), angle=math.sin(t * 1.5) * 4)
        if on:
            for i in range(6):
                a = t * 0.8 + i * math.pi / 3
                self.add(self.t_star, cx + math.cos(a) * size * 0.62, cy + math.sin(a) * size * 0.5, 50 * u,
                         (255, 255, 255), 220, t * 90 + i * 30)
        col = (225, 238, 255) if on else (170, 170, 200)
        self.text(tr("Platyna"), cx, 455 * u, 56 * u, col, depth=3)
        self.text(tr("Zdobądź wszystkie pozostałe trofea"), cx, 515 * u, 26 * u, (210, 210, 240))
        bw = 760 * u
        self.bar(cx - bw / 2, 560 * u, bw, 40 * u, have / total, (210, 225, 255) if on else GOLD)
        self.text(tr("Zdobyte: {} / {}", have, total), cx, 640 * u, 30 * u, GOLD)

    def set_ach_page(self, i):
        if i != getattr(self, 'ach_page', 0):
            self.ach_page = i
            self.screen_t = min(self.screen_t, 0.55)
            self.sfx.play('whoosh', 0.4)

    # --- petla ----------------------------------------------------------------
    def run(self):
        while True:
            dt = min(self.clock.tick(240) / 1000.0, 0.05)
            for e in pygame.event.get():
                self.handle(e)
            self.update(dt)
            self.draw()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()            # lektor obrabiany w osobnym procesie (takze w wersji .exe/.app)
    Game().run()
