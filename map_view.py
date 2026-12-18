"""
map_view.py - Watch the town live.

    python map_view.py                     # 150 people, seed 42
    python map_view.py --people 80 --seed 7
    python map_view.py --load              # continue the town saved in population.db

Controls
    SPACE        pause / continue
    UP / DOWN    faster / slower  (also + and -). 8 steps, from 1 game hour =
                 6 minutes up to 1 game hour = 3 seconds (the start speed)
    buttons      under the map: views (map, network, charts, diary), pause, slower,
                 faster, next morning, save, load. Keys do the same:
    click        select a person, bus, stop, shop, home, workplace or nature spot
                 to see who is there; click a name in the panel, the news or a
                 diary (names of people and places are links) to select it
                 (click empty map to deselect)
    TAB          select a random person
    T            show the selected person's last conversation
    N            skip to 06:00 tomorrow
    M            map view
    G            friendship network (click a person)
    C            charts: the town over time
    D            diary of the selected person or business
    B            all businesses: cash, profit, debt (click one for its diary)
    R            show the bus routes on the roads
    S / L        save the town to / load it from population.db
    Q / ESC      quit

Each person is a small circle, coloured by what they are doing. Buses show
how many passengers they carry. A thin line connects two people who are
talking. For a selected person, a blue line leads home, a green line to their
workplace (or the University for students), and a red line to where they are
going if it's somewhere else.
"""

import argparse
import math
import os
import random

import pygame

from world import World
from views import NetworkView, ChartsView, DiaryView, BusinessView, NewspaperView, PeopleView, InventoryView, \
    GuideView, \
    linkify, draw_links, LINK
import persistence
import views
import streets
from town import MAP_W, MAP_H, PLACE_INFO

PANEL_W = 370
BAR_H = 44                       # button bar under the map
W, H = MAP_W + PANEL_W, MAP_H + BAR_H
HOME_COL = (40, 110, 220)
WORK_COL = (40, 160, 60)

# Buttons in the bar: (label, action). None = a gap between groups.
VERSION = "2026-12-18 u (plots, building, contractors)"

BUTTONS = [("Map", "map"), ("Network", "network"), ("Charts", "charts"), ("Businesses", "business"),
           ("Diary", "diary"), ("Paper", "paper"), ("People", "people"), ("Guide", "guide"),
           None, ("Pause", "pause"), ("Slower", "slower"), ("Faster", "faster"),
           ("Next morning", "skip"), None, ("Save", "save"), ("Load", "load")]


def road_offset(line):
    """Buses of lines that share a road drive side by side; this is each line's shift."""
    return (line.number - 2) * 2

LAND = (226, 232, 212)
SEA = (150, 190, 225)
WATER = (120, 170, 220)
TEXT = (40, 40, 45)
DIM = (110, 110, 120)
PANEL = (246, 246, 242)

COLOURS = {
    "sleep":    (70, 70, 90),
    "home":     (165, 160, 150),
    "work":     (235, 140, 40),
    "travel":   (255, 255, 255),
    "outdoor":  (40, 150, 60),
    "shopping": (230, 200, 30),
    "social":   (225, 60, 150),
    "culture":  (130, 80, 210),
}
LEGEND = [("sleep", "Sleeping"), ("home", "At home"), ("work", "Work / study"),
          ("travel", "Travelling"), ("outdoor", "Outdoors / hobby"), ("shopping", "Shopping"),
          ("social", "Café, bar, games"), ("culture", "Cinema, library")]
# Seconds per 10-minute tick, slowest first. The fastest step is the original
# default speed (1 game hour = 3 s); the slowest is 1 game hour = 6 minutes.
SPEEDS = [60.0, 30.0, 15.0, 8.0, 4.0, 2.0, 1.0, 0.5]


def wrap(text, font, width):
    words, lines, line = text.split(), [], ""
    for wd in words:
        trial = (line + " " + wd).strip()
        if font.size(trial)[0] > width and line:
            lines.append(line)
            line = wd
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


class Viewer:
    def __init__(self, world, screen):
        self.world = world
        self.screen = screen
        self.f_small = pygame.font.Font(None, 16)
        self.f_tiny = pygame.font.Font(None, 13)
        self.f = pygame.font.Font(None, 19)
        self.f_mid = pygame.font.Font(None, 23)
        self.f_big = pygame.font.Font(None, 40)
        self.speed = len(SPEEDS) - 1
        self.paused = False
        self.sel = None              # ("person", Life) | ("place", Place) | ("bus", Bus) | ("stop", Stop)
        self.rows = []               # clickable name rows in the panel: (Rect, Life)
        self.links = []              # clickable names in text: (Rect, ("person", Life) | ("place", Place))
        self.fav_rect = None         # the star next to the selected person's name
        self.inv_rect = None         # the "Owns ..." line in the person panel
        self.bus_screen = {}         # bus id -> drawn position (for clicking)
        self.show_talk = False
        self.show_routes = False     # R: show the bus routes on the roads
        self.acc = 0.0
        self.mode = "map"
        self.db = "population.db"
        self.message = None          # (text, until time) shown briefly
        self._make_views()
        self.background = self._draw_background()

    def _make_views(self):
        fonts = (self.f_small, self.f, self.f_mid)
        self.views = {"network": NetworkView(self.world, fonts),
                      "charts": ChartsView(self.world, fonts),
                      "diary": DiaryView(self.world, fonts),
                      "business": BusinessView(self.world, fonts),
                      "paper": NewspaperView(self.world, fonts),
                      "people": PeopleView(self.world, fonts),
                      "inventory": InventoryView(self.world, fonts),
                      "guide": GuideView(self.world, fonts)}

    def set_world(self, world):
        self.world = world
        self.sel = None
        self._make_views()

    def flash(self, text):
        self.message = (text, pygame.time.get_ticks() + 2500)

    @property
    def selected(self):
        """The selected person (Life), if a person is selected."""
        return self.sel[1] if self.sel and self.sel[0] == "person" else None

    @selected.setter
    def selected(self, life):
        self.sel = ("person", life) if life else None

    # ---- static map ----

    def _draw_background(self):
        town = self.world.town
        surf = pygame.Surface((MAP_W, MAP_H))
        surf.fill(LAND)
        rng = random.Random(1)
        # Sea along the east coast, and the river from the lake past the old mill
        pygame.draw.polygon(surf, SEA, streets.SEA)
        pygame.draw.lines(surf, WATER, False, streets.RIVER, streets.RIVER_WIDTH)
        for p in town.places:
            if p.kind != "nature":
                continue
            w, h = p.size
            r = pygame.Rect(0, 0, w, h)
            r.center = (p.x, p.y)
            if p.setting == "Forest":
                for _ in range(70):
                    x, y = rng.uniform(r.left, r.right), rng.uniform(r.top, r.bottom)
                    pygame.draw.circle(surf, (60 + rng.randint(0, 30), 120 + rng.randint(0, 30), 60),
                                       (x, y), rng.randint(5, 9))
            elif p.setting == "Mountain":
                for i in range(4):
                    bx = r.left + i * w / 4 + rng.uniform(0, 10)
                    pygame.draw.polygon(surf, (150, 150, 150),
                                        [(bx, r.bottom), (bx + 22, r.top + rng.uniform(0, 15)),
                                         (bx + 44, r.bottom)])
                    pygame.draw.polygon(surf, (245, 245, 245),
                                        [(bx + 16, r.top + 14), (bx + 22, r.top + 4), (bx + 28, r.top + 14)])
            elif p.setting == "Lake":
                (cx, cy), (rx, ry) = streets.LAKE
                pygame.draw.ellipse(surf, WATER, (cx - rx, cy - ry, 2 * rx, 2 * ry))
            elif p.setting == "Sea":
                if p.name == "Sandvik Beach":
                    pygame.draw.ellipse(surf, (240, 225, 170), r)
            elif p.setting == "Countryside":
                pygame.draw.rect(surf, (214, 222, 160), r, border_radius=6)
                for i in range(0, w, 10):
                    pygame.draw.line(surf, (195, 205, 140), (r.left + i, r.top + 3), (r.left + i, r.bottom - 3))
            elif p.setting == "Park":
                pygame.draw.rect(surf, (170, 210, 150), r, border_radius=10)
                for _ in range(8):
                    pygame.draw.circle(surf, (90, 150, 80),
                                       (rng.uniform(r.left + 6, r.right - 6), rng.uniform(r.top + 6, r.bottom - 6)), 5)
            elif p.setting == "Town":
                pygame.draw.rect(surf, (215, 210, 200), r, border_radius=4)
            elif p.setting == "River":
                pass
        self._draw_roads(surf)
        # Scenery: other houses along the streets
        for (x, y), w, h in town.layout["fillers"]:
            r = pygame.Rect(0, 0, w, h)
            r.center = (x, y)
            pygame.draw.rect(surf, (214, 204, 188), r)
            pygame.draw.rect(surf, (170, 156, 140), r, 1)
        # Buildings
        for p in town.places:
            if p.kind == "nature":
                continue
            col = PLACE_INFO[p.kind][1]
            w, h = p.size
            r = pygame.Rect(0, 0, w, h)
            r.center = (p.x, p.y)
            if p.kind == "home":
                n = max(2, min(5, p.capacity // 2 + 1))
                bw = w / n
                for i in range(n):
                    x = r.left + i * bw
                    pygame.draw.rect(surf, col, (x + 1, r.top + 6, bw - 2, h - 6))
                    pygame.draw.polygon(surf, (170, 90, 70), [(x, r.top + 7), (x + bw / 2, r.top), (x + bw, r.top + 7)])
            elif p.kind == "stadium":
                # stands round a grass field, with the infield diamond
                pygame.draw.rect(surf, (175, 175, 180), r, border_radius=8)
                pygame.draw.rect(surf, (110, 175, 95), r.inflate(-10, -10), border_radius=6)
                cx, by = r.centerx, r.bottom - 9
                d = min(w, h) * 0.32
                diamond = [(cx, by), (cx + d, by - d), (cx, by - 2 * d), (cx - d, by - d)]
                pygame.draw.polygon(surf, (196, 160, 110), diamond)
                pygame.draw.polygon(surf, (110, 175, 95), [(x + (cx - x) * 0.35, y + (by - d - y) * 0.35)
                                                         for x, y in diamond])
                for x, y in diamond:
                    pygame.draw.rect(surf, (255, 255, 255), (x - 1.5, y - 1.5, 3, 3))
                pygame.draw.rect(surf, (90, 90, 90), r, 1, border_radius=8)
            elif p.kind == "worship":
                from religion import FAITHS
                spec = next(s for s in FAITHS.values() if s["place"] == p.name)
                pygame.draw.rect(surf, col, r, border_radius=3)
                pygame.draw.rect(surf, (90, 90, 90), r, 1, border_radius=3)
                if spec["weekday"] == 6:          # the chapel: a spire
                    cx = r.centerx
                    pygame.draw.polygon(surf, spec["colour"], [(cx - 5, r.top + 2), (cx, r.top - 10), (cx + 5, r.top + 2)])
                    pygame.draw.line(surf, spec["colour"], (cx, r.top + 6), (cx, r.bottom - 5), 2)
                    pygame.draw.line(surf, spec["colour"], (cx - 4, r.centery), (cx + 4, r.centery), 2)
                else:                              # the hall: a lantern
                    pygame.draw.circle(surf, spec["colour"], r.center, 6)
                    pygame.draw.circle(surf, (255, 235, 160), r.center, 3)
            elif p.kind == "campsite":
                pygame.draw.rect(surf, (190, 215, 160), r, border_radius=6)
                pygame.draw.rect(surf, (140, 170, 110), r, 1, border_radius=6)
                for i, (fx, fy) in enumerate([(0.18, 0.4), (0.42, 0.7), (0.62, 0.35), (0.84, 0.68)]):
                    tx, ty = r.left + fx * w, r.top + fy * h
                    colour = [(220, 120, 60), (70, 130, 200), (230, 190, 60), (120, 170, 90)][i]
                    pygame.draw.polygon(surf, colour, [(tx - 6, ty + 4), (tx, ty - 5), (tx + 6, ty + 4)])
                    pygame.draw.line(surf, (60, 60, 60), (tx, ty - 5), (tx, ty + 4), 1)
            else:
                pygame.draw.rect(surf, col, r, border_radius=3)
                pygame.draw.rect(surf, (90, 90, 90), r, 1, border_radius=3)
        # Stops
        for s in town.stops.values():
            pygame.draw.circle(surf, (255, 255, 255), s.pos, 10)
            pygame.draw.circle(surf, (40, 40, 40), s.pos, 10, 2)
            for i, ln in enumerate(s.lines):
                pygame.draw.circle(surf, town.line(ln).colour, (s.x - 4 + i * 8, s.y), 3)
            label = self.f.render(s.name, True, TEXT)
            lr = label.get_rect(center=(s.x, s.y + 20))
            bg = lr.inflate(6, 2)
            pygame.draw.rect(surf, (255, 255, 255), bg, border_radius=3)
            surf.blit(label, lr)
        # Nature labels
        for p in town.places:
            if p.kind == "nature":
                t = self.f_small.render(p.name, True, (60, 90, 60))
                surf.blit(t, t.get_rect(center=(p.x, p.y + p.size[1] / 2 + 8)))
        return surf

    def _draw_roads(self, surf):
        """Footpaths, streets and main roads, bridges, and street names."""
        town = self.world.town
        net = town.net
        edges = net.live_edges()
        PATH, STREET, MAIN = (196, 172, 120), (250, 250, 246), (236, 232, 222)
        EDGE = (168, 164, 156)
        # footpaths: dashed
        for k, e in edges:
            if e["kind"] != "path":
                continue
            a, b = net.nodes[e["a"]], net.nodes[e["b"]]
            L = math.dist(a, b)
            for i in range(0, int(L), 8):
                f0, f1 = i / L, min(1.0, (i + 5) / L)
                pygame.draw.line(surf, PATH, (a[0] + (b[0] - a[0]) * f0, a[1] + (b[1] - a[1]) * f0),
                                 (a[0] + (b[0] - a[0]) * f1, a[1] + (b[1] - a[1]) * f1), 2)
        # streets and main roads: kerb first, then the surface (round joints)
        for kind, width, col in (("street", 7, STREET), ("main", 11, MAIN)):
            for k, e in edges:
                if e["kind"] != kind:
                    continue
                a, b = net.nodes[e["a"]], net.nodes[e["b"]]
                pygame.draw.line(surf, EDGE, a, b, width + 2)
                pygame.draw.circle(surf, EDGE, a, (width + 2) // 2)
                pygame.draw.circle(surf, EDGE, b, (width + 2) // 2)
            for k, e in edges:
                if e["kind"] != kind:
                    continue
                a, b = net.nodes[e["a"]], net.nodes[e["b"]]
                pygame.draw.line(surf, col, a, b, width)
                pygame.draw.circle(surf, col, a, width // 2)
                pygame.draw.circle(surf, col, b, width // 2)
        # bridges
        for br in town.layout["bridges"]:
            (x, y), ang = br["pos"], br["angle"]
            w = 16 if br["kind"] == "path" else 22
            h = 6 if br["kind"] == "path" else 15
            ca, sa = math.cos(ang), math.sin(ang)
            def rot(dx, dy):
                return (x + dx * ca - dy * sa, y + dx * sa + dy * ca)
            deck = [rot(-w / 2, -h / 2), rot(w / 2, -h / 2), rot(w / 2, h / 2), rot(-w / 2, h / 2)]
            pygame.draw.polygon(surf, (150, 120, 90) if br["kind"] == "path" else (200, 196, 186), deck)
            pygame.draw.line(surf, (90, 80, 70), deck[0], deck[1], 2)
            pygame.draw.line(surf, (90, 80, 70), deck[3], deck[2], 2)
        # street names, along the longest straight piece of each road
        for name, (L, a, b, kind) in town.layout["name_spots"].items():
            col = (120, 100, 60) if kind == "path" else (95, 95, 100)
            img = self.f_tiny.render(name, True, col)
            if img.get_width() + 12 > L:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            if ang > 90:
                ang -= 180
            elif ang < -90:
                ang += 180
            img = pygame.transform.rotate(img, -ang)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            surf.blit(img, img.get_rect(center=mid))

    # ---- dynamic drawing ----

    def _bus_pos(self, bus, alpha):
        """Position during the tick: the trail holds (time fraction, position)
        points, so the bus slows for stops and moves at road speed between."""
        tr = bus.trail or [(0.0, bus.pos)]
        if alpha <= tr[0][0]:
            return tr[0][1]
        for (t0, a), (t1, b) in zip(tr, tr[1:]):
            if alpha <= t1:
                f = 0 if t1 <= t0 else (alpha - t0) / (t1 - t0)
                return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        return tr[-1][1]

    def _person_pos(self, l, alpha):
        """Follow the person's path during the tick (walking, waiting, riding)."""
        tr = l.trail
        if not tr:
            a, b = l.prev_pos, l.pos
            return (a[0] + (b[0] - a[0]) * alpha, a[1] + (b[1] - a[1]) * alpha)
        if tr[-1][1] != l.pos:                  # arrived/settled after the last point
            tr = tr + [(max(tr[-1][0], 1.0), l.pos)]
        if alpha <= tr[0][0]:
            return tr[0][1]
        for (t0, a), (t1, b) in zip(tr, tr[1:]):
            if alpha <= t1:
                f = 0 if t1 <= t0 else (alpha - t0) / (t1 - t0)
                return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        return tr[-1][1]

    def draw(self, alpha):
        w, scr = self.world, self.screen
        self.alpha = alpha
        if self.selected is not None and self.selected.gone:
            self.flash(f"{self.selected.person.name} has moved away")
            self.sel = None
        self.links = []
        self.fav_rect = None
        self.inv_rect = None
        views.FAVS = w.favourites
        if self.mode != "map":
            diary = self.views["diary"]
            diary.place = self.sel[1] if self.sel and self.sel[0] == "place" else None
            diary.links = self.links
            self.views["paper"].links = self.links
            self.views["guide"].links = self.links
            self.views[self.mode].draw(scr, self.selected)
            self._panel()
            self._bar()
            self._flash()
            return
        scr.blit(self.background, (0, 0))
        # Plots of land: for sale, being built on, finished (plots.py)
        for pl in w.plots.plots:
            col = w.plots.colour(pl)
            if col is None:
                continue
            r = pygame.Rect(0, 0, pl.w + 2, pl.h + 2)
            r.center = (pl.x, pl.y)
            pygame.draw.rect(scr, col, r)
            pygame.draw.rect(scr, (120, 95, 30), r, 1)
            if pl.status == "building":           # (scaffolding)
                pygame.draw.line(scr, (120, 95, 30), r.topleft, r.bottomright, 1)
        if self.show_routes:
            for line in w.town.lines:
                off = road_offset(line) * 2
                for g in line.geom:
                    pygame.draw.lines(scr, line.colour, False, [(x + off, y + off) for x, y in g], 3)
        self._closed_places()
        self._draw_boat(alpha)
        self._weather_and_events()
        positions = {}
        on_bus = set()
        for bus in w.buses:
            for l in bus.passengers:
                on_bus.add(l.person.id)
        # People (favourites get a gold ring)
        favs = w.favourites
        for l in w.lives:
            pos = self._person_pos(l, alpha)
            positions[l.person.id] = pos
            if l.person.id in on_bus or l.driving:
                continue                           # drawn as part of the bus
            cat = w.status_at(l, alpha)[1]
            r = 3 if cat in ("sleep", "home") else 4
            pygame.draw.circle(scr, COLOURS[cat], pos, r)
            if l.person.id in favs:
                pygame.draw.circle(scr, views.GOLD, pos, r + 3, 2)
            if l.activity is not None and l.activity.kind == "dogwalk" and l.loc is l.activity.place:
                pygame.draw.circle(scr, (140, 90, 40), (pos[0] + 6, pos[1] + 3), 2)
            if cat == "travel":
                pygame.draw.circle(scr, (60, 60, 60), pos, r, 1)
        # Conversations
        for pair, _end in w.talking.items():
            a, b = tuple(pair)
            if a in positions and b in positions:
                pa, pb = positions[a], positions[b]
                pygame.draw.line(scr, (225, 60, 150), pa, pb, 2)
                mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2 - 9)
                bubble = pygame.Rect(0, 0, 16, 10)
                bubble.center = mid
                pygame.draw.ellipse(scr, (255, 255, 255), bubble)
                pygame.draw.ellipse(scr, (225, 60, 150), bubble, 1)
        # Buses
        self.bus_screen = {}
        for bus in w.buses:
            x, y = self._bus_pos(bus, alpha)
            off = road_offset(bus.line)
            r = pygame.Rect(0, 0, 22, 13)
            r.center = (x + off, y + off)             # centred on its own line's road
            self.bus_screen[bus.id] = r.center
            if bus.in_service:
                pygame.draw.rect(scr, bus.line.colour, r, border_radius=4)
                pygame.draw.rect(scr, (30, 30, 30), r, 1, border_radius=4)
            else:                                      # to or from the depot: not in service
                pygame.draw.rect(scr, (245, 245, 245), r, border_radius=4)
                pygame.draw.rect(scr, bus.line.colour, r, 2, border_radius=4)
            if bus.passengers:
                t = self.f_small.render(str(len(bus.passengers)), True, (255, 255, 255))
                scr.blit(t, t.get_rect(center=r.center))
        # Selected person: blue line home, green line to work, red to where they're going
        if self.selected and self.selected.person.id in positions:   # (not away on the boat)
            l = self.selected
            pos = positions[l.person.id]
            if l.bus and l.bus.id in self.bus_screen:
                pos = self.bus_screen[l.bus.id]
            if l.driving and l.driving.id in self.bus_screen:
                pos = self.bus_screen[l.driving.id]
            work = None
            if l.role == "worker" and l.job:
                work = l.job.place
            elif l.role == "student":
                work = w.town.by_kind["university"][0]
            for target, col, label in ((l.home, HOME_COL, "Home"), (work, WORK_COL, "Work")):
                if target is None:
                    continue
                if l.loc is not target:
                    pygame.draw.line(scr, col, pos, target.pos, 2)
                tr = pygame.Rect(0, 0, *target.size).inflate(8, 8)
                tr.center = target.pos
                pygame.draw.rect(scr, col, tr, 2, border_radius=4)
                t = self.f_small.render(label, True, (255, 255, 255))
                bg = t.get_rect(midbottom=(tr.centerx, tr.top - 2)).inflate(6, 2)
                pygame.draw.rect(scr, col, bg, border_radius=3)
                scr.blit(t, t.get_rect(center=bg.center))
            pygame.draw.circle(scr, (220, 30, 30), pos, 9, 2)
            if l.dest and l.dest is not l.home and l.dest is not work:
                pygame.draw.line(scr, (220, 30, 30), pos, l.dest.pos, 1)
                pygame.draw.circle(scr, (220, 30, 30), l.dest.pos, 5, 1)
        # Selected place, bus or stop, and the people in it
        red = (220, 30, 30)
        if self.sel and self.sel[0] == "place":
            p = self.sel[1]
            r = pygame.Rect(0, 0, *p.size)
            r.center = p.pos
            pygame.draw.rect(scr, red, r.inflate(8, 8), 2, border_radius=5)
            for l in w.lives:
                if l.loc is p:
                    pygame.draw.circle(scr, red, positions[l.person.id], 6, 1)
        elif self.sel and self.sel[0] == "bus":
            bus = self.sel[1]
            if bus.id in self.bus_screen:
                r = pygame.Rect(0, 0, 30, 21)
                r.center = self.bus_screen[bus.id]
                pygame.draw.rect(scr, red, r, 2, border_radius=6)
                # the rest of its route
                idxs = range(bus.idx, len(bus.line.stops)) if bus.dir > 0 else range(bus.idx, -1, -1)
                pts = [r.center] + [w.town.stops[bus.line.stops[i]].pos for i in idxs]
                if len(pts) > 1:
                    pygame.draw.lines(scr, red, False, pts, 1)
        elif self.sel and self.sel[0] == "stop":
            st = self.sel[1]
            pygame.draw.circle(scr, red, st.pos, 15, 2)
            for l in w.waiting[st.name]:
                pygame.draw.circle(scr, red, positions[l.person.id], 6, 1)
        # Hover label
        mx, my = pygame.mouse.get_pos()
        if mx < MAP_W and my < MAP_H:
            kind, obj = self._hit((mx, my), people=False)
            txt = None
            if kind == "bus":
                txt = (f"{obj.line.name} bus {'' if obj.line.ring else 'to '}{self._terminus(obj)} - "
                       f"{len(obj.passengers)} on board")
            elif kind == "stop":
                txt = f"{obj.name} stop ({', '.join(f'Line {n}' for n in obj.lines)}) - " \
                      f"{len(w.waiting[obj.name])} waiting"
            elif kind == "plot":
                txt = {"town": "A plot owned by the town", "forsale": "A plot for sale",
                       "sold": "A sold plot", "permit": "A plot (permit pending)"}.get(obj.status, "A plot")
            elif kind == "place":
                here = sum(1 for l in w.lives if l.loc is obj)
                info = PLACE_INFO[obj.kind][0] if obj.kind != "nature" else obj.setting
                txt = f"{obj.name} ({info}) - {here} here"
            if txt:
                t = self.f.render(txt + "  (click)", True, TEXT)
                tr = t.get_rect(topleft=(mx + 12, my + 10))
                if tr.right > MAP_W - 4:
                    tr.right = MAP_W - 4
                pygame.draw.rect(scr, (255, 255, 240), tr.inflate(8, 6), border_radius=3)
                pygame.draw.rect(scr, (120, 120, 120), tr.inflate(8, 6), 1, border_radius=3)
                scr.blit(t, tr)
        self._panel()
        self._bar()
        self._flash()

    # ---- button bar ----

    def _button_rects(self):
        rects = []
        x = 10
        for b in BUTTONS:
            if b is None:
                x += 12
                continue
            label, action = b
            w = self.f.size(label)[0] + 14
            rects.append((pygame.Rect(x, MAP_H + 8, w, BAR_H - 16), label, action))
            x += w + 4
        return rects

    def _bar(self):
        scr = self.screen
        pygame.draw.rect(scr, (236, 236, 232), (0, MAP_H, MAP_W, BAR_H))
        pygame.draw.line(scr, (180, 180, 180), (0, MAP_H), (MAP_W, MAP_H))
        mouse = pygame.mouse.get_pos()
        for r, label, action in self._button_rects():
            active = action == self.mode or (action == "pause" and self.paused)
            if action == "pause" and self.paused:
                label = "Play"
            hover = r.collidepoint(mouse)
            fill = (70, 110, 190) if active else (255, 255, 255) if not hover else (225, 232, 248)
            pygame.draw.rect(scr, fill, r, border_radius=6)
            pygame.draw.rect(scr, (150, 150, 160), r, 1, border_radius=6)
            t = self.f.render(label, True, (255, 255, 255) if active else TEXT)
            scr.blit(t, t.get_rect(center=r.center))
        # (the speed is shown at the top of the side panel)
        t = self.f_small.render(f"version {VERSION[:12]}", True, (160, 160, 160))
        scr.blit(t, t.get_rect(midright=(MAP_W - 8, MAP_H + BAR_H // 2)))

    def action(self, name):
        """Buttons and keys both end up here."""
        w = self.world
        if name in ("map", "network", "charts", "diary", "business", "paper", "people", "inventory", "guide"):
            if name == "network" and self.mode != "network":
                self.views["network"].opened()
            self.mode = "map" if name in ("inventory", "guide") and self.mode == name else name
        elif name == "pause":
            self.paused = not self.paused
        elif name in ("faster", "slower"):
            # keep the same point within the current step, so nothing jumps
            frac = min(1.0, self.acc / SPEEDS[self.speed])
            step = 1 if name == "faster" else -1
            self.speed = min(len(SPEEDS) - 1, max(0, self.speed + step))
            self.acc = frac * SPEEDS[self.speed]
        elif name == "skip":
            w.run(ticks=144 - w.now.tick_of_day + 36)
            self.flash(f"Skipped to {w.now.weekday} 06:00")
        elif name == "save":
            persistence.save(w, self.db)
            self.flash(f"Saved to {self.db} ({w.now})")
        elif name == "load":
            try:
                self.set_world(persistence.load(self.db))
                from statements import path_for
                self.world.statements.attach(path_for(self.db))     # (rolled back to this week)
                self.flash(f"Loaded {self.world.now}")
            except Exception as e:
                self.flash(f"Could not load: {e}")

    def _flash(self):
        if self.message and pygame.time.get_ticks() < self.message[1]:
            t = self.f_mid.render(self.message[0], True, (255, 255, 255))
            r = t.get_rect(center=(MAP_W // 2, 24))
            pygame.draw.rect(self.screen, (60, 60, 70), r.inflate(20, 10), border_radius=6)
            self.screen.blit(t, r)

    def _draw_boat(self, alpha):
        """The weekend boat: moored at the end of the pier, or sailing away
        down the coast (Friday 18:00) and back (Sunday, arriving 18:00)."""
        w = self.world
        wd, tod = w.now.weekday_index, w.now.tick_of_day + alpha
        moor, away = (1003, 472), (1028, 930)
        trip = 6.0                                    # ticks to sail out of sight
        if w.boat.away is not None:
            if wd == 6 and 108 - trip <= tod <= 108:
                f = (108 - tod) / trip                # coming back
            elif wd == 4 and 108 <= tod <= 108 + trip:
                f = (tod - 108) / trip                # leaving
            else:
                return
        else:
            f = 0.0
        x = moor[0] + (away[0] - moor[0]) * f
        y = moor[1] + (away[1] - moor[1]) * f
        hull = [(x - 16, y - 4), (x + 16, y - 4), (x + 11, y + 6), (x - 11, y + 6)]
        pygame.draw.polygon(self.screen, (245, 245, 250), hull)
        pygame.draw.polygon(self.screen, (40, 60, 110), hull, 2)
        pygame.draw.rect(self.screen, (200, 70, 60), (x - 6, y - 11, 12, 7))
        self.boat_rect = pygame.Rect(x - 16, y - 12, 32, 20)

    def _closed_places(self):
        """Businesses that have shut down: greyed out, with a sign."""
        for p in self.world.town.places:
            if not p.closed:
                continue
            r = pygame.Rect(0, 0, *p.size)
            r.center = (p.x, p.y)
            pygame.draw.rect(self.screen, (175, 175, 175), r, border_radius=3)
            pygame.draw.line(self.screen, (120, 120, 120), r.topleft, r.bottomright, 2)
            pygame.draw.line(self.screen, (120, 120, 120), r.bottomleft, r.topright, 2)
            t = self.f_small.render("Closed", True, (90, 90, 90))
            self.screen.blit(t, t.get_rect(midtop=(r.centerx, r.bottom + 1)))

    def _weather_and_events(self):
        """Rain, snow or storm drawn over the map, and stars on today's events."""
        w, scr = self.world, self.screen
        kind = w.weather.kind if w.weather else "cloudy"
        t = pygame.time.get_ticks() / 1000
        rng = random.Random(7)
        if kind in ("rain", "storm"):
            n = 140 if kind == "rain" else 260
            for _ in range(n):
                x = (rng.uniform(0, MAP_W) + t * 40) % MAP_W
                y = (rng.uniform(0, MAP_H) + t * 260 * rng.uniform(0.8, 1.2)) % MAP_H
                pygame.draw.line(scr, (120, 150, 200), (x, y), (x - 3, y + 9), 1)
        elif kind == "snow":
            for _ in range(160):
                x = (rng.uniform(0, MAP_W) + 12 * math.sin(t + rng.uniform(0, 6))) % MAP_W
                y = (rng.uniform(0, MAP_H) + t * 30 * rng.uniform(0.7, 1.3)) % MAP_H
                pygame.draw.circle(scr, (255, 255, 255), (x, y), 2)
        if w.weather and w.weather.snow_cover and kind != "snow":
            snow = pygame.Surface((MAP_W, MAP_H), pygame.SRCALPHA)
            snow.fill((255, 255, 255, 50))
            scr.blit(snow, (0, 0))
        for ev in w.social.todays_events(w.now.total_days):
            if ev.cancelled:
                continue
            x, y = ev.place.x, ev.place.y - ev.place.size[1] / 2 - 14
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = 9 if i % 2 == 0 else 4
                pts.append((x + r * math.cos(ang), y + r * math.sin(ang)))
            pygame.draw.polygon(scr, (250, 200, 40), pts)
            pygame.draw.polygon(scr, (120, 90, 0), pts, 1)
            label = self.f_small.render(ev.name, True, (90, 60, 0))
            scr.blit(label, label.get_rect(midbottom=(x, y - 9)))

    # ---- side panel ----

    def _text(self, txt, x, y, font=None, col=TEXT):
        font = font or self.f
        self.screen.blit(font.render(txt, True, col), (x, y))
        return y + font.get_linesize()

    def _panel(self):
        w, scr = self.world, self.screen
        x0 = MAP_W
        pygame.draw.rect(scr, PANEL, (x0, 0, PANEL_W, H))
        pygame.draw.line(scr, (180, 180, 180), (x0, 0), (x0, H))
        x = x0 + 14
        y = 12
        now = w.now
        y = self._text(f"Year {now.year} · {now.season} {now.day} · {now.weekday}", x, y, self.f_mid)
        y = self._text(now.clock, x, y, self.f_big)
        secs = SPEEDS[self.speed] * 6
        hour = f"{secs:.0f} s" if secs < 60 else f"{secs / 60:.1f} min".replace(".0 ", " ")
        state = "PAUSED" if self.paused else f"1 game hour = {hour}"
        y = self._text(f"{state}   speed {self.speed + 1}/{len(SPEEDS)}  (space, up/down)",
                       x, y, self.f_small, DIM)
        if w.weather:
            y = self._text(f"Weather: {w.weather.label()}", x, y, self.f_small)
        evs = [e for e in w.social.todays_events(w.now.total_days) if not e.cancelled]
        if evs:
            txt = "Today: " + "; ".join(f"{e.name} ({len(e.attendees)} going)" for e in evs)
            for ln in wrap(txt, self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (150, 100, 0))
        y += 4

        # Legend
        for i, (k, label) in enumerate(LEGEND):
            cx = x + (i % 2) * 175
            cy = y + (i // 2) * 16
            pygame.draw.circle(scr, COLOURS[k], (cx + 5, cy + 6), 5)
            if k == "travel":
                pygame.draw.circle(scr, (60, 60, 60), (cx + 5, cy + 6), 5, 1)
            self._text(label, cx + 14, cy, self.f_small)
        y += 4 * 16 + 4
        riders = sum(len(b.passengers) for b in w.buses)
        talking = len(w.talking)
        y = self._text(f"{len(w.buses)} buses, {riders} passengers · {talking} conversations",
                       x, y, self.f_small, DIM) + 6
        pygame.draw.line(scr, (200, 200, 200), (x, y), (x0 + PANEL_W - 14, y))
        y += 8

        self.rows = []
        kind = self.sel[0] if self.sel else None
        if kind == "person":
            y = self._person_panel(self.selected, x, y)
        elif kind == "place":
            y = self._place_panel(self.sel[1], x, y)
        elif kind == "bus":
            y = self._bus_panel(self.sel[1], x, y)
        elif kind == "stop":
            y = self._stop_panel(self.sel[1], x, y)
        elif kind == "plot":
            pl = self.sel[1]
            y = self._text("A plot of land", x, y, self.f_mid)
            y = self._text(f"At {pl.stop}", x, y, self.f_small, DIM)
            for ln in w.plots.describe(pl):
                for part in wrap(ln, self.f_small, PANEL_W - 30):
                    y = self._text(part, x, y, self.f_small)
        else:
            y = self._text("Click a person, bus, stop or building", x, y, self.f, DIM)
            y = self._text("to see who is there (TAB = random person)", x, y, self.f, DIM) + 6
        # Event log
        y = max(y + 6, H - 260)
        pygame.draw.line(scr, (200, 200, 200), (x, y), (x0 + PANEL_W - 14, y))
        y = self._text("What's happening", x, y + 6, self.f_mid)
        events = [e for e in w.events if e[1] != "day"]
        if self.selected:
            events = [(d[0], "", d[1], d[2] if len(d) > 2 else []) for d in self.selected.diary] or events
        elif self.sel and self.sel[0] == "place" and self.sel[1].kind == "home":
            ids = {l.person.id for l in w.lives if l.home is self.sel[1]}
            events = [e for e in events if ids & set(e[3])] or events
        elif self.sel and self.sel[0] in ("place", "stop"):
            name = self.sel[1].name
            mine = [e for e in events if name in e[2]]
            events = mine or events
        # Names in the news are links: click to select that person or place
        bottom = H - self.f_small.get_linesize() - 4
        for t, kind, text, ids in reversed(events):
            if y > bottom:
                break
            segs = [(f"{t.clock}  ", None)] + linkify(text, ids, w)
            if self.sel:                      # the selected person or place needs no link to itself
                segs = [(txt, None if tgt and tgt[1] is self.sel[1] else tgt) for txt, tgt in segs]
            y = draw_links(scr, segs, self.f_small, x, y, PANEL_W - 30, self.links, max_y=bottom)

    # ---- lists of people (clickable) ----

    ROW_LIMIT = H - 290

    def _row(self, life, text, x, y, col=TEXT):
        """A clickable line about a person."""
        font = self.f_small
        rect = pygame.Rect(x, y, PANEL_W - 28, font.get_linesize())
        if rect.collidepoint(pygame.mouse.get_pos()):
            pygame.draw.rect(self.screen, (230, 230, 245), rect)
        dot = COLOURS[self.world.status_at(life, getattr(self, "alpha", 1.0))[1]]
        pygame.draw.circle(self.screen, dot, (x + 4, y + 6), 4)
        self.screen.blit(font.render(text[:62], True, col), (x + 12, y))
        self.rows.append((rect, life))
        return y + font.get_linesize()

    def _people_list(self, title, items, x, y):
        """items: [(life, description)]"""
        if not items:
            return y
        y = self._text(f"{title} ({len(items)})", x, y + 2, self.f, TEXT)
        for i, (l, desc) in enumerate(items):
            if y > self.ROW_LIMIT:
                y = self._text(f"   ... and {len(items) - i} more", x, y, self.f_small, DIM)
                break
            y = self._row(l, f"{l.person.name} - {desc}", x + 4, y)
        return y

    def _short_doing(self, l, here=None):
        """What someone is doing, shortened for a list (drops ' at <here>')."""
        w = self.world
        d = w.status_at(l, getattr(self, "alpha", 1.0))[0]
        if d.startswith("Talking ("):
            pid = l.person.id
            partner = next((q for pair in w.talking if pid in pair for q in pair if q != pid), None)
            return f"talking with {w.by_id[partner].person.first_name}" if partner else "talking"
        if d.startswith("Working ("):
            return d[len("Working ("):-1]
        if here is not None:
            for suffix in (f" at {here.name}", f" in {here.name}"):
                if d.endswith(suffix):
                    d = d[:-len(suffix)]
        return {"Film": "watching a film", "Coffee": "having coffee",
                "Drinks": "having drinks", "Browsing": "browsing"}.get(d, d)

    def _terminus(self, bus):
        if bus.line.ring:                   # "Line 1 (ring) bus round via Westhill"
            via = bus.line.stops[1] if bus.dir > 0 else bus.line.stops[-2]
            return f"{'clockwise' if bus.dir > 0 else 'anticlockwise'}, via {via}"
        return bus.line.stops[-1] if bus.dir > 0 else bus.line.stops[0]

    def _place_panel(self, p, x, y):
        w = self.world
        info = PLACE_INFO[p.kind][0] if p.kind != "nature" else f"{p.setting} (nature)"
        y = self._text(p.name, x, y, self.f_mid)
        where = f"on {p.street}" if p.kind != "nature" else f"by {p.street}"
        y = self._text(f"{info} · {where}, near {p.stop} stop", x, y, self.f_small, DIM)
        hours = p.open_hours(w.now.weekday_index, w.now.total_days)
        if p.kind in ("home", "nature"):
            pass
        elif hours is None:
            y = self._text("Closed today", x, y, self.f_small, (180, 60, 60))
        else:
            o, c = hours
            now_open = "open now" if p.is_open(w.now) else "closed now"
            if (o, c) == (0, 24):
                y = self._text("Workplace", x, y, self.f_small, DIM)
            else:
                y = self._text(f"Open today {o:02d}:00-{c % 24:02d}:00 ({now_open})", x, y, self.f_small, DIM)
        b = w.economy.of(p)
        if b is not None and not b.public:
            y = self._text(f"Owned by {w.ownership.owner_of(b)}", x, y, self.f_small, (40, 100, 60))
            sale = w.ownership.for_sale.get(p.id)
            if sale:
                y = self._text(f"FOR SALE: asking {sale[0]:,.0f} kr".replace(",", " "), x, y, self.f_small,
                               (180, 60, 50))
            week = b.history[-7:]
            profit = sum(d["profit"] for d in week)
            if not b.open:
                y = self._text("Closed down: out of business", x, y, self.f_small, (180, 60, 60))
            if b.kind == "bank":
                n = len(w.economy.loans)
                y = self._text(f"{n} loans · the bank's own money {b.cash:,.0f} kr".replace(",", " "),
                               x, y, self.f_small, DIM)
            else:
                txt = (f"Cash {b.cash:,.0f} kr · last 7 days: {'+' if profit >= 0 else '-'}"
                       f"{abs(profit):,.0f} kr").replace(",", " ")
                debt = w.economy.debt(b)
                if debt:
                    txt += f" · owes {debt:,.0f} kr".replace(",", " ")
                y = self._text(txt, x, y, self.f_small, (40, 120, 60) if profit >= 0 else (180, 60, 50))
            y = self._text("D = diary of this business", x, y, self.f_small, DIM)
        elif b is not None:
            y = self._text("Public: wages paid by the town · D = diary", x, y, self.f_small, DIM)
        y += 2
        if p.kind == "home":
            residents = [l for l in w.lives if l.home is p]
            households = {id(l.household) for l in residents}
            y = self._text(f"Home to {len(residents)} people in {len(households)} households",
                           x, y, self.f_small, DIM)
            hs = w.housing
            lord = hs.landlord(p)
            owner = lord.name if lord else "the town (social housing)"
            txt = (f"Rent {hs.rent_of(p):,} kr a week per household · {hs.free(p)} of "
                   f"{p.capacity} free · owned by {owner}").replace(",", " ")
            for part in wrap(txt, self.f_small, PANEL_W - 30):
                y = self._text(part, x, y, self.f_small, DIM)
            mk = w.market
            owned = len(mk.owned_in(p))
            if owned or mk.listing_of(p):
                txt = f"{owned} owned by the people living there (worth about {mk.value(p):,.0f} kr each)".replace(",", " ")
                y = self._text(txt, x, y, self.f_small, DIM)
                for lx in mk.listing_of(p):
                    txt = (f"FOR SALE: asking {lx.price:,.0f} kr, viewing in {lx.viewing - w.now.total_days} days, "
                           f"{len(lx.bids)} bids").replace(",", " ")
                    y = self._text(txt, x, y, self.f_small, (180, 60, 50))
            for o in mk.lets_in(p):
                lord = " and ".join(w.everyone[i].person.name for i in o.owners if i in w.everyone)
                who = ", ".join(w.everyone[i].person.first_name for i in o.tenants if i in w.everyone) or "empty"
                rent = f"{o.rent:,.0f}".replace(",", " ")
                txt = f"Let by {lord} to {who} ({rent} kr a week)"
                if o.repair_due is not None:
                    txt += " · repairs waiting"
                for part in wrap(txt, self.f_small, PANEL_W - 30):
                    y = self._text(part, x, y, self.f_small, (40, 100, 60))
            seen = set()
            for l in residents:
                key = id(l.household)
                if key in seen:
                    continue
                seen.add(key)
                pts = w.pets.of(l)
                if pts:
                    today = w.now.total_days
                    names = " and ".join(m.person.first_name for m in w.pets.adults(l))
                    txt = "Pets: " + ", ".join(
                        f"{pt.name} ({pt.kind}, {pt.age(today):.0f} y{', ill' if pt.ill_since is not None else ''})"
                        for pt in pts) + f" - {names}'s"
                    for part in wrap(txt, self.f_small, PANEL_W - 30):
                        y = self._text(part, x, y, self.f_small, (120, 80, 40))
            tag = w.ownership.home_tag
            home = [(l, self._short_doing(l, p) + tag(l)) for l in residents if l.loc is p]
            away = [(l, self._short_doing(l) + tag(l)) for l in residents if l.loc is not p]
            y = self._people_list("At home", home, x, y)
            y = self._people_list("Out", away, x, y)
            return y
        if p.kind == "quay":
            boat = w.boat
            if boat.away is not None:
                y = self._text(f"The boat is away with {len(boat.away.members)} people, "
                               f"back Sunday 18:00", x, y, self.f_small, DIM)
            trip = boat.trip_for(w.now)
            if trip is not None:
                friday = w.now.total_days + (4 - w.now.weekday_index)
                people = [(w.everyone[pid], f"{trip.paid.get(pid, 0):,} kr".replace(",", " "))
                          for pid in trip.booked if pid in w.everyone]
                y = self._text(f"Friday 18:00: {len(trip.booked)} of 20 seats booked"
                               + (" (unsold seats 30% off today)" if w.now.weekday_index == 4 else ""),
                               x, y, self.f_small, DIM)
                y = self._people_list("Booked", people, x, y)
        if p.kind == "worship":
            from religion import FAITHS
            from social import WEEKDAY_NAMES
            rel = w.religion
            f = rel.faith_of_place(p)
            spec = FAITHS[f]
            n = sum(1 for o in w.lives if o.person.faith == f)
            devout = sum(1 for o in w.lives if o.person.faith == f and o.person.devotion > 0.7)
            s, e = spec["service"]
            y = self._text(f"The {f}: {n} believers ({devout} devout)", x, y, self.f_small, spec["colour"])
            y = self._text(f"Service {WEEKDAY_NAMES[spec['weekday']]} {s // 6:02d}:{s % 6 * 10:02d}; "
                           f"the fund: {rel.funds[f]:,.0f} kr".replace(",", " "), x, y, self.f_small, DIM)
            name, season, day, where, *_ = spec["celebration"]
            y = self._text(f"{name}: {season} {day}, at {where}", x, y, self.f_small, DIM)
            y = self._people_list(spec["priest"] + "s", [(o, self._short_doing(o)) for o in rel.priests(f)], x, y)
        if p.kind == "townhall":
            pol = w.politics
            from politics import PARTIES, PROGRAMMES, ELECTION_DAY
            mayor = w.everyone.get(pol.mayor)
            if mayor is not None:
                y = self._text(f"Mayor: {mayor.person.name} ({pol.party})", x, y, self.f_small,
                               PARTIES[pol.party]["colour"])
                self.links.append((pygame.Rect(x, y - 14, PANEL_W - 30, 14), ("person", mayor)))
            plans = "; ".join(PROGRAMMES[pr] for pr in pol.programmes) or "no extra programmes"
            for ln in wrap(f"Programmes: {plans}. Income tax {100 * pol.tax_rate():.0f}%, business tax "
                           f"{100 * pol.business_tax_rate():.0f}%.", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, DIM)
            y = self._text(f"Town account: {pol.treasury:,.0f} kr".replace(",", " "), x, y, self.f_small, DIM)
            members = {party: len(pol.members(party)) for party in PARTIES}
            y = self._text("Members: " + ", ".join(f"{PARTIES[k]['short']} {v}" for k, v in members.items()),
                           x, y, self.f_small, DIM)
            e = pol.current()
            doy = w.now.total_days % 112
            if e is not None and e.winner is None:
                days = ELECTION_DAY - doy
                line = (f"Election today (08:00-20:00): {len(e.voters)} have voted" if days == 0 else
                        f"Election in {days} days. Poll: " + ", ".join(
                            f"{PARTIES[k]['short']} {v}%" for k, v in sorted(pol.poll().items(),
                                                                             key=lambda kv: -kv[1])))
                for ln in wrap(line, self.f_small, PANEL_W - 30):
                    y = self._text(ln, x, y, self.f_small, DIM)
                for party, pid in sorted(e.candidates.items()):
                    c = w.everyone.get(pid)
                    if c is not None:
                        y = self._text(f"  {party}: {c.person.name}", x, y, self.f_small,
                                       PARTIES[party]["colour"])
                        self.links.append((pygame.Rect(x, y - 14, PANEL_W - 30, 14), ("person", c)))
            elif e is not None and e.votes:
                total = sum(e.votes.values())
                y = self._text(f"Last election (spring {e.year}): " + ", ".join(
                    f"{PARTIES[k]['short']} {100 * v / total:.0f}%" for k, v in sorted(
                        e.votes.items(), key=lambda kv: -kv[1])) + f"; turnout {100 * e.turnout:.0f}%",
                    x, y, self.f_small, DIM)
        if p.kind == "stadium":
            bb = w.baseball
            for ln in wrap(f"Home of the {bb.TEAM} ({len(bb.players)} players). Training Tuesday and "
                           f"Thursday 18:00, games on Sundays, spring to autumn.", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, DIM)
            if bb.games:
                for i, (t, won, lost) in enumerate(bb.table(), 1):
                    col = (40, 90, 160) if t == bb.TEAM else TEXT
                    y = self._text(f"{i}. {t:16} {won}-{lost}", x + 8, y, self.f_small, col)
                nxt = bb.next_game()
                if nxt is not None:
                    vs = nxt.away if nxt.home == bb.TEAM else nxt.home
                    when = "today" if nxt.day == w.now.total_days else f"in {nxt.day - w.now.total_days} days"
                    y = self._text(f"Next: vs {vs} ({'home' if nxt.home == bb.TEAM else 'away'}, {when})",
                                   x, y, self.f_small, DIM)
                last = [g for g in bb.games if g.ours() and g.played]
                if last:
                    for ln in wrap("Last: " + last[-1].note, self.f_small, PANEL_W - 30):
                        y = self._text(ln, x, y, self.f_small, DIM)
            y = self._people_list("Players", [(w.everyone[pid], self._short_doing(w.everyone[pid]))
                                              for pid in bb.players if pid in w.everyone], x, y)
        if p.kind in ("hotel", "campsite"):
            from visitors import ROOMS, PITCHES
            guests = w.visitors.guests(p)
            what = f"{len(guests)} of {ROOMS} rooms taken" if p.kind == "hotel" else \
                f"{len(guests)} of {PITCHES} pitches taken (250 kr a night)"
            y = self._text(what, x, y, self.f_small, DIM)
            y = self._people_list("Guests", [(l, self._short_doing(l)) for l in guests], x, y)
        here = [l for l in w.lives if l.loc is p]
        staff = [l for l in here if l.activity and l.activity.kind == "work"]
        visitors = [l for l in here if l not in staff]
        have, places = w.ownership.staff(p)
        if places:
            gap = places - have
            y = self._text(f"Staff {have}/{places}" + (f" · {gap} job{'s' if gap > 1 else ''} open" if gap else ""),
                           x, y, self.f_small, (180, 90, 40) if gap else DIM)
        y = self._people_list("Working now", [(l, l.job.title if l.job else "working") for l in staff], x, y)
        y = self._people_list("Here now" if not staff else "Visitors",
                              [(l, self._short_doing(l, p)) for l in visitors], x, y)
        coming = [l for l in w.lives if l.dest is p]
        y = self._people_list("On their way", [(l, self._short_doing(l)) for l in coming], x, y)
        if not here and not coming:
            y = self._text("Nobody here right now.", x, y + 2, self.f, DIM)
        return y

    def _bus_panel(self, bus, x, y):
        w = self.world
        if bus not in w.buses or bus.done:
            y = self._text(f"{bus.line.name} bus", x, y, self.f_mid)
            return self._text("This bus is back at the Bus Depot.", x, y, self.f, DIM)
        pygame.draw.rect(self.screen, bus.line.colour, (x, y + 3, 14, 12), border_radius=3)
        if not bus.in_service:
            where = "back to the Bus Depot" if bus.to_depot else f"from the Bus Depot to {bus.home}"
            y = self._text(f"{bus.line.name} bus: not in service", x + 20, y, self.f_mid)
            y = self._text(f"On its way {where}", x, y, self.f_small, DIM)
            if bus.driver:
                y = self._people_list("Driver", [(bus.driver, w.doing(bus.driver))], x, y)
            return y
        to = "" if bus.line.ring else "to "
        y = self._text(f"{bus.line.name} bus {to}{self._terminus(bus)}", x + 20, y, self.f_mid)
        stops = bus.line.stops if bus.dir > 0 else list(reversed(bus.line.stops))
        here = bus.idx if bus.dir > 0 else len(stops) - 1 - bus.idx
        route = "  ".join((f"[{s}]" if i == here else s) for i, s in enumerate(stops))
        for ln in wrap(route, self.f_small, PANEL_W - 30):
            y = self._text(ln, x, y, self.f_small, DIM)
        nxt = f"Next: {bus.stop}" if here < len(stops) else ""
        y = self._text(f"{nxt} · {len(bus.passengers)} on board", x, y + 2, self.f_small, DIM)
        if bus.driver:
            y = self._people_list("Driver", [(bus.driver, f"{bus.driver.job.title}, "
                                              f"shift {bus.driver.job.hours()}" if bus.driver.job
                                              else "driving")], x, y)
        items = [(l, f"off at {l.ride_to}, going to {l.dest.name}") for l in bus.passengers]
        y = self._people_list("Passengers", items, x, y)
        if not items:
            y = self._text("No passengers right now.", x, y + 2, self.f, DIM)
        return y

    def _stop_panel(self, st, x, y):
        w = self.world
        y = self._text(f"{st.name} stop", x, y, self.f_mid)
        cx = x
        for n in st.lines:
            line = w.town.line(n)
            pygame.draw.rect(self.screen, line.colour, (cx, y + 3, 12, 10), border_radius=3)
            t = self.f_small.render(line.name, True, TEXT)
            self.screen.blit(t, (cx + 16, y + 1))
            cx += 24 + t.get_width()
        y += self.f_small.get_linesize() + 2
        # Buses on their way here
        coming = []
        for bus in w.buses:
            eta = w.bus_eta(bus, st.name)
            if eta is not None:
                coming.append((eta, bus))
        if coming:
            y = self._text("Buses coming:", x, y, self.f_small, DIM)
            for eta, bus in sorted(coming, key=lambda c: c[0])[:4]:
                mins = round(eta * 10)
                when = "at the stop now" if bus.stop == st.name and bus.left == 0 \
                    else "arriving now" if mins < 1 else f"in about {mins} min"
                y = self._text(f"   {bus.line.name} {'' if bus.line.ring else 'to '}{self._terminus(bus)}: {when}, "
                               f"{len(bus.passengers)} on board", x, y, self.f_small)
        else:
            y = self._text("No buses on the way (they run 05:30-23:30)", x, y, self.f_small, DIM)
        items = [(l, f"{w.town.line(l.wait[1]).name} to {l.wait[2]} (going to {l.dest.name})")
                 for l in w.waiting[st.name]]
        y = self._people_list("Waiting", items, x, y)
        if not items:
            y = self._text("Nobody waiting.", x, y + 2, self.f, DIM)
        around = [p.name for p in w.town.places if p.stop == st.name and p.kind != "home"]
        if around and y < self.ROW_LIMIT:
            for ln in wrap("Around here: " + ", ".join(around), self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y + 2, self.f_small, DIM)
        return y

    def _person_panel(self, l, x, y):
        w, p = self.world, l.person
        name_w = self.f_mid.size(p.name)[0]
        fav = p.id in w.favourites
        self.fav_rect = pygame.Rect(x + name_w + 4, y, 18, 18)
        views.draw_star(self.screen, self.fav_rect.centerx, self.fav_rect.centery, 7, filled=fav)
        if self.fav_rect.collidepoint(pygame.mouse.get_pos()):
            self._text("favourite (F)" if not fav else "remove favourite (F)", self.fav_rect.right + 4,
                       y + 3, self.f_small, DIM)
        y = self._text(p.name, x, y, self.f_mid)
        y = self._text(f"{p.age(w.now)} · {l.describe_role()}", x, y, self.f_small, DIM)
        hh = [m.person.first_name for m in l.household if m is not l]
        y = self._text(f"Lives at {l.home.name}, {l.home.street}" + (f" with {', '.join(hh)}" if hh else " alone"),
                       x, y, self.f_small, DIM)
        if l.home.kind == "home" and l.role not in ("visitor", "child") and not w.market.owns(l):
            share = w.housing.share(l)
            let = w.market.rental_of(l.household or [l])
            if let is not None:
                share = let.rent / (len([m for m in l.household if m.role != "visitor"]) or 1)
            behind = w.housing.arrears.get(id(l.household), 0)
            y = self._text(f"Rent: {share:,.0f} kr a week (their share)".replace(",", " ")
                           + (f" · {behind} week{'s' if behind > 1 else ''} behind" if behind else ""),
                           x, y, self.f_small, (180, 60, 50) if behind else DIM)
        partner = w.social.partner_of(l)
        clubs = [c.name for c in w.social.clubs if p.id in c.members]
        bits = []
        if partner:
            bits.append(f"{p.rel(partner.person).label}: {partner.person.first_name}")
        if clubs:
            bits.append(", ".join(clubs))
        for ln in wrap(" · ".join(bits), self.f_small, PANEL_W - 30) if bits else []:
            y = self._text(ln, x, y, self.f_small, DIM)
        # mood, energy, money
        mood_col = (60, 150, 60) if p.mood > 0.15 else (200, 80, 60) if p.mood < -0.15 else DIM
        self._text(f"Mood: {p.mood_word}", x, y, self.f_small, mood_col)
        self._text("Energy", x + 120, y, self.f_small, DIM)
        pygame.draw.rect(self.screen, (220, 220, 220), (x + 165, y + 3, 50, 8))
        pygame.draw.rect(self.screen, (80, 160, 220), (x + 165, y + 3, 50 * p.energy, 8))
        y = self._text(f"{p.money:,.0f} kr".replace(",", " "), x + 235, y, self.f_small, DIM)
        debt = w.economy.person_debt(p)
        money = f"Savings {p.savings:,.0f} kr" + (f" · owes the bank {debt:,.0f} kr" if debt else "")
        if l.job and not l.job.owner:
            money += f" · at work: {'well liked' if l.standing > 0.7 else 'on thin ice' if l.standing < 0.4 else 'ok'}"
        y = self._text(money.replace(",", " "), x, y, self.f_small, (180, 60, 50) if debt else DIM)
        # What they own (click: the inventory page)
        names = {"book": ("book", "books"), "film": ("film", "films"), "song": ("record", "records"),
                 "game": ("board game", "board games")}
        counts = {}
        for wid in p.owned:
            k = wid.split(":")[0]
            counts[k] = counts.get(k, 0) + 1
        bits = [f"{counts[k]} {names[k][0] if counts[k] == 1 else names[k][1]}" for k in names if counts.get(k)]
        gear = sorted(w.catalog.works[wid].title.lower() for wid in p.owned if wid.startswith("activity:"))
        if gear:
            bits.append("gear for " + (", ".join(gear[:3]) + (f" and {len(gear) - 3} more" if len(gear) > 3 else "")))
        own = "Owns " + (", ".join(bits) if bits else "nothing much") + "  (I: see all)"
        top = y
        for ln in wrap(own, self.f_small, PANEL_W - 30):
            y = self._text(ln, x, y, self.f_small, LINK)
        self.inv_rect = pygame.Rect(x, top, PANEL_W - 30, y - top)
        quals = ", ".join(q for q in ("high school", "college", "driver licence") if q in l.quals) or "none"
        study = f"Qualifications: {quals}"
        if l.role == "student":
            study += f" · {l.study_days} of 70 lecture days to a degree"
        if l.course is not None:
            c = l.course
            study += f" · taking {c.name} ({c.done}/{c.needed}" + (", paid by employer)" if c.sponsor else ")")
        for ln in wrap(study, self.f_small, PANEL_W - 30):
            y = self._text(ln, x, y, self.f_small, DIM)
        # Food and plants
        hunger = p.hunger
        hw = "starving" if hunger > 0.75 else "hungry" if hunger > 0.5 else "peckish" if hunger > 0.3 else "fed"
        if l.role != "visitor":
            fridge = w.food.fridge(l)
            food = f"Hunger: {hw} · the fridge: {fridge} meal{'s' if fridge != 1 else ''}" + \
                (" (packed food with them)" if l.packed else "")
        else:
            food = f"Hunger: {hw}"
        y = self._text(food, x, y, self.f_small, (190, 80, 60) if hunger > 0.75 else DIM)
        if l.role != "visitor":
            rumours = w.gossip.about(l)
            rep = f"Reputation: {w.gossip.reputation_word(p)}"
            if rumours:
                n, what, true = rumours[0]
                rep += f" · {n} people say they {what}" + ("" if true else " (not true)")
            for ln in wrap(rep, self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, DIM)
        cl = w.classes
        for c in cl.courses:
            if c.teacher == p.id:
                y = self._text(f"Teaches the {c.name.lower()} at {c.place.name}", x, y, self.f_small, (60, 60, 140))
            elif p.id in c.students:
                y = self._text(f"Takes the {c.name.lower()} at {c.place.name}", x, y, self.f_small, (60, 60, 140))
        if p.photos:
            q, title, _ = p.photos[0]
            cam = " (has a camera)" if "camera" in l.garden_kit else ""
            for ln in wrap(f"Best photo: '{title}' ({q}/10){cam}", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, DIM)
        for ln in w.ownership.owns_lines(l):
            for part in wrap(ln, self.f_small, PANEL_W - 30):
                y = self._text(part, x, y, self.f_small, (40, 100, 60) if ln.startswith("Owns") or
                               ln.startswith("Lets") else DIM)
        hl = w.health.describe(l)
        for ln in wrap(hl, self.f_small, PANEL_W - 30):
            y = self._text(ln, x, y, self.f_small, (190, 80, 60) if "has " in hl or "(" in hl else DIM)
        pets = w.pets.describe(l)
        if pets:
            for ln in wrap(pets, self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (140, 90, 40))
        plants = w.garden.describe(l)
        if plants:
            for ln in wrap(plants, self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (60, 130, 70))
        pol = w.politics
        from politics import PARTIES
        if l.role != "visitor" and p.age(w.now) >= 18:
            if pol.mayor == p.id:
                txt, col = f"Mayor ({pol.party})", PARTIES[pol.party]["colour"]
            elif pol.is_candidate(l):
                txt, col = f"{pol.is_candidate(l)}'s candidate for mayor", PARTIES[pol.is_candidate(l)]["colour"]
            elif p.party:
                txt, col = f"Member of {p.party}", PARTIES[p.party]["colour"]
            else:
                fav = pol.favourite_party(l)
                care = "keen on politics" if p.politics > 0.6 else "not very political" if p.politics < 0.25 else ""
                txt, col = f"Leans towards {fav}" + (f" ({care})" if care else ""), DIM
            y = self._text(txt, x, y, self.f_small, col)
        from religion import FAITHS, devotion_word
        if p.faith:
            what = (f"{FAITHS[p.faith]['priest']} of the {p.faith}" if w.religion.is_priest(l)
                    else f"Faith: {p.faith} ({devotion_word(p.devotion)})")
            y = self._text(what, x, y, self.f_small, FAITHS[p.faith]["colour"])
        elif l.role != "visitor":
            y = self._text("Not religious", x, y, self.f_small, DIM)
        if w.baseball.plays(l):
            y = self._text(f"Plays baseball for the {w.baseball.TEAM} "
                           f"(skill {p.skill.get(w.baseball.activity.id, 0):.1f})", x, y, self.f_small, (40, 90, 160))
        if l.ambitions:
            goals = "; ".join(w.ambitions.describe(l, a) for a in l.ambitions)
            for ln in wrap(f"Wants to {goals}", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (60, 60, 140))
        if l.achieved:
            day, what = l.achieved[-1]
            for ln in wrap(f"Reached: {what} ({w.now.total_days - day} days ago)", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (40, 120, 60))
        doing, cat = w.status_at(l, getattr(self, "alpha", 1.0))
        pygame.draw.circle(self.screen, COLOURS[cat], (x + 5, y + 8), 5)
        for ln in wrap(doing, self.f, PANEL_W - 50):
            y = self._text(ln, x + 14, y)
        y += 4
        if self.show_talk:
            convs = [c for c in w.conversations if p in (c[2].a, c[2].b)]
            if convs:
                t, where, res = convs[-1]
                y = self._text(f"Last conversation ({t.weekday[:3]} {t.clock}, {where}):",
                               x, y, self.f_small, DIM)
                for _t, who, text in res.lines:
                    if who is None:
                        continue
                    for i, ln in enumerate(wrap(f"{who.first_name}: {text}", self.f_small, PANEL_W - 30)):
                        y = self._text(("   " if i else "") + ln, x, y, self.f_small)
                    if y > H - 280:
                        break
                return y
            y = self._text("No conversations yet (T to hide)", x, y, self.f_small, DIM)
        # Today's plan
        y = self._text("Today:", x, y, self.f_small, DIM)
        current = l.block_at(w.now.tick_of_day)
        for b in l.plan:
            col = (200, 30, 30) if b is current else TEXT
            y = self._text(f"{b.clock()}  {b.label}"[:52], x + 6, y, self.f_small, col)
        y += 4
        # Taste and friends
        loves = ", ".join(t for t, _ in p.top_interests(4))
        for ln in wrap(f"Loves: {loves}", self.f_small, PANEL_W - 30):
            y = self._text(ln, x, y, self.f_small)
        friends = sorted(((r.warmth, pid, r) for pid, r in p.relations.items()
                          if r.meetings and pid in w.by_id and r.warmth > 0.15),
                         key=lambda t: -t[0])[:3]
        if friends:
            names = ", ".join(f"{w.by_id[pid].person.first_name} ({r.label})" for _, pid, r in friends)
            for ln in wrap(f"Closest: {names}", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small)
        foes = sorted(((r.warmth, pid, r) for pid, r in p.relations.items()
                       if r.warmth < -0.15 and pid in w.by_id), key=lambda t: t[0])[:3]
        if foes:
            names = ", ".join(f"{w.by_id[pid].person.first_name} ({r.label})" for _, pid, r in foes)
            for ln in wrap(f"Can't stand: {names}", self.f_small, PANEL_W - 30):
                y = self._text(ln, x, y, self.f_small, (190, 70, 60))
        plans = [a for a in w.social.appointments
                 if a.day > w.now.total_days and not a.cancelled and l in a.people()]
        for a in sorted(plans, key=lambda a: (a.day, a.start))[:2]:
            from social import day_name
            y = self._text(f"Plan {day_name(w, a.day)}: {a.label_for(l)}"[:58], x, y, self.f_small, (60, 60, 140))
        y = self._text("T = last conversation · D = diary", x, y, self.f_small, DIM)
        return y

    # ---- input ----

    def _hit(self, pos, people=True):
        """What is under the mouse on the map? Buses first, then stops, then
        buildings (people inside a building select the building), then people
        outdoors, then nature areas."""
        w = self.world
        for bus in w.buses:
            c = self.bus_screen.get(bus.id)
            if c and abs(pos[0] - c[0]) <= 13 and abs(pos[1] - c[1]) <= 9:
                return "bus", bus
        for st in w.town.stops.values():
            if math.dist(pos, st.pos) <= 12:
                return "stop", st
        nature = None
        for pl in w.plots.plots:
            if pl.site is None and abs(pos[0] - pl.x) <= pl.w / 2 + 2 and abs(pos[1] - pl.y) <= pl.h / 2 + 2:
                return "plot", pl
        for p in w.town.places:
            pw, ph = p.size
            if abs(pos[0] - p.x) <= pw / 2 + 3 and abs(pos[1] - p.y) <= ph / 2 + 3:
                if p.kind != "nature":
                    return "place", p
                nature = nature or p
        if people:
            best, bd = None, 7
            for l in w.lives:
                if l.bus:
                    continue
                d = math.dist(pos, l.pos)
                if d < bd:
                    best, bd = l, d
            if best:
                return "person", best
        if nature:
            return "place", nature
        return None, None

    def toggle_favourite(self, l=None):
        l = l or self.selected
        if l is None:
            return
        favs = self.world.favourites
        if l.person.id in favs:
            favs.discard(l.person.id)
            self.flash(f"{l.person.name} is no longer a favourite")
        else:
            favs.add(l.person.id)
            self.flash(f"{l.person.name} is a favourite")

    def click(self, pos):
        if self.fav_rect is not None and self.fav_rect.collidepoint(pos) and self.selected is not None:
            self.toggle_favourite()
            return
        if self.inv_rect is not None and self.inv_rect.collidepoint(pos) and self.selected is not None:
            self.action("inventory")
            return
        if pos[1] >= MAP_H and pos[0] < MAP_W:
            for r, _label, action in self._button_rects():
                if r.collidepoint(pos):
                    self.action(action)
            return
        for rect, target in self.links:
            if rect.collidepoint(pos):
                kind, obj = target
                if kind == "person" and getattr(obj, "gone", False):
                    self.flash(f"{obj.person.name} has moved away")
                    return
                self.sel = (kind, obj)
                self.show_talk = False
                return
        if pos[0] >= MAP_W:
            for rect, life in self.rows:
                if rect.collidepoint(pos):
                    self.sel = ("person", life)
                    self.show_talk = False
            return
        if self.mode == "business":
            place = self.views["business"].hit(pos)
            if place is not None:
                self.sel = ("place", place)
                self.mode = "diary"
            return
        if self.mode == "paper":
            self.views["paper"].hit(pos)
            return
        if self.mode == "guide":
            self.views["guide"].hit(pos)
            return
        if self.mode == "diary" and self.views["diary"].hit(pos):
            pick = getattr(self.views["diary"], "pick", None)
            if pick is not None:                      # (a relative clicked in the family tree)
                self.sel = ("person", pick)
                self.views["diary"].pick = None
            return
        if self.mode == "people":
            life = self.views["people"].hit(pos)
            if life is not None:
                if getattr(life, "gone", False):
                    self.flash(f"{life.person.name} has moved away")
                else:
                    self.sel = ("person", life)
                    self.show_talk = False
            return
        if self.mode == "network":
            life = self.views["network"].hit(pos)
            self.sel = ("person", life) if life else None
            return
        if self.mode != "map":
            return
        kind, obj = self._hit(pos)
        self.sel = (kind, obj) if kind else None
        self.show_talk = False

    def update(self, dt):
        if self.paused:
            return 1.0
        interval = SPEEDS[self.speed]
        # Never more than one step per frame: if the window stalls (dragged,
        # busy computer...), the town waits instead of jumping ahead, so
        # people and buses are always seen moving along the road.
        self.acc = min(self.acc + min(dt, 0.05), interval * 1.5)
        if self.acc >= interval:
            self.world.step()
            self.acc -= interval
        return min(1.0, self.acc / interval)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--people", type=int, default=400)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--screenshot", help="render one frame to this PNG and exit")
    ap.add_argument("--at", default="08:00", help="time for --screenshot, HH:MM (day 1)")
    ap.add_argument("--day", type=int, default=0, help="days to run before --screenshot")
    ap.add_argument("--load", action="store_true", help="continue the town saved in population.db")
    ap.add_argument("--db", default="population.db", help="database file for S/L (default population.db)")
    ap.add_argument("--view", default="map", choices=["map", "network", "charts", "diary", "business", "paper", "people"],
                    help="view for --screenshot")
    args = ap.parse_args()

    if args.screenshot:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(f"Population simulator - version {VERSION}")
    print(f"Population simulator, version {VERSION}, running from {os.path.dirname(os.path.abspath(__file__))}")
    world = None
    loaded = False
    if args.load:
        try:
            world = persistence.load(args.db)
            loaded = True
        except (ValueError, FileNotFoundError) as e:
            print(f"Could not load the saved town: {e}. Starting a new town.")
    if world is None:
        world = World(args.people, seed=args.seed)
    viewer = Viewer(world, screen)
    viewer.db = args.db
    if not args.screenshot:
        from statements import path_for            # weekly bank statements, next to the save
        world.statements.attach(path_for(args.db), fresh=not loaded)

    if args.screenshot:
        hh, mm = map(int, args.at.split(":"))
        world.run(days=args.day, ticks=hh * 6 + mm // 10)
        travellers = [l for l in world.lives if l.dest]
        viewer.selected = travellers[0] if travellers else world.lives[0]
        viewer.mode = args.view
        if args.view == "network":
            viewer.views["network"].GLIDE_MS = 0
        viewer.draw(0.5)
        pygame.image.save(screen, args.screenshot)
        print("saved", args.screenshot)
        return

    if not args.load:
        world.run(ticks=5 * 6 + 3)      # start at 05:30, as the first buses leave
    clock = pygame.time.Clock()
    running = True
    while running:
        dt = clock.tick(60) / 1000
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_q, pygame.K_ESCAPE):
                    running = False
                elif ev.key == pygame.K_TAB:
                    viewer.selected = random.choice(viewer.world.lives)
                    viewer.show_talk = False
                elif ev.key == pygame.K_t:
                    viewer.show_talk = not viewer.show_talk
                elif ev.key == pygame.K_f:
                    viewer.toggle_favourite()
                elif ev.key == pygame.K_r:
                    viewer.show_routes = not viewer.show_routes
                elif ev.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN, pygame.K_LEFT, pygame.K_RIGHT) \
                        and viewer.mode in ("people", "paper"):
                    d = -1 if ev.key in (pygame.K_PAGEUP, pygame.K_LEFT) else 1
                    if viewer.mode == "people":
                        viewer.views["people"].scroll(d * 30)
                    else:
                        viewer.views["paper"].step(d)
                else:
                    keys = {pygame.K_SPACE: "pause", pygame.K_UP: "faster", pygame.K_PLUS: "faster",
                            pygame.K_EQUALS: "faster", pygame.K_KP_PLUS: "faster",
                            pygame.K_DOWN: "slower", pygame.K_MINUS: "slower",
                            pygame.K_KP_MINUS: "slower", pygame.K_n: "skip",
                            pygame.K_m: "map", pygame.K_g: "network", pygame.K_c: "charts",
                            pygame.K_d: "diary", pygame.K_b: "business",
                            pygame.K_w: "paper", pygame.K_p: "people", pygame.K_i: "inventory", pygame.K_h: "guide",
                            pygame.K_s: "save", pygame.K_l: "load"}
                    if ev.key in keys:
                        viewer.action(keys[ev.key])
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                viewer.click(ev.pos)
            elif ev.type == pygame.MOUSEWHEEL and viewer.mode in ("people", "guide", "diary"):
                viewer.views[viewer.mode].scroll(-ev.y * 3)
        alpha = viewer.update(dt)
        viewer.draw(alpha)
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
