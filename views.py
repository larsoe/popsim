"""
views.py - Extra views in the pygame window (they replace the map area;
the side panel stays).

    NetworkView  who knows whom: friends pull together, so circles of friends
                 form clusters. Green = friends, pink = couples, red = dislike.
    ChartsView   how the town changes day by day: friendships, dislikes,
                 couples, mood, conversations, bus rides, popular places,
                 the town's favourite topics.
    DiaryView    the selected person's last week, day by day.
"""

import math
import random
from collections import Counter

import numpy as np
import pygame

from town import MAP_W, MAP_H

BG = (250, 250, 247)
TEXT = (40, 40, 45)
DIM = (120, 120, 130)
ROLE_COLOURS = {"worker": (235, 140, 40), "student": (130, 80, 210),
                "retired": (120, 120, 120), "unemployed": (160, 110, 70)}


class NetworkView:
    """Force-directed graph of relationships.

    The layout is recalculated every UPDATE_TICKS of game time (6 hours) and
    whenever the view is opened. People then glide to their new places over
    about a second and stay still until the next update, so the picture is
    calm. Lines are refreshed at the same moments."""

    UPDATE_TICKS = 36            # 6 game hours
    GLIDE_MS = 1000
    ITERATIONS = 80              # per 6-hour update (the first layout gets 500)

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.layout = {}         # id -> np.array([x, y]) (where the layout settled)
        self.start = {}          # positions when the glide began
        self.shown = {}          # what is drawn now
        self.edges = []
        self.bucket = None       # which 6-hour block the layout belongs to
        self.ego_sel = self.ego_bucket = None      # the 2-link view around a selected person
        self.ego_targets, self.ego_start, self.ego_shown, self.ego_inner = {}, {}, {}, set()
        self.ego_from = 0
        self.glide_from = 0
        self.updated_at = None
        rng = random.Random(1)
        for l in world.lives:
            x, y = l.home.pos
            self.layout[l.person.id] = np.array([x + rng.uniform(-30, 30), y + rng.uniform(-30, 30)])
        self.shown = {k: v.copy() for k, v in self.layout.items()}

    def _edges(self):
        w = self.world
        out = []
        for l in w.lives:
            p = l.person
            for pid, r in p.relations.items():
                if pid <= p.id or pid not in w.by_id or not r.meetings:
                    continue
                back = w.by_id[pid].person.relations.get(p.id)
                if back is None:
                    continue
                avg = (r.warmth + back.warmth) / 2
                if r.role in ("partner", "dating"):
                    out.append((p.id, pid, "couple", avg))
                elif avg > 0.45:
                    out.append((p.id, pid, "friend", avg))
                elif min(r.warmth, back.warmth) < -0.15:
                    out.append((p.id, pid, "foe", avg))
        return out

    def _relayout(self):
        """Fruchterman-Reingold layout (vectorised): everyone pushes everyone
        away, friends and couples pull together, people who dislike each other
        push apart a bit more, and gravity keeps the graph centred. Starts from
        the previous layout, so people only move as much as their ties changed."""
        w = self.world
        ids = [l.person.id for l in w.lives]
        for pid in ids:
            if pid not in self.layout:                      # newcomers start at home
                self.layout[pid] = np.array(w.by_id[pid].home.pos, dtype=float)
                self.shown[pid] = self.layout[pid].copy()
        index = {pid: i for i, pid in enumerate(ids)}
        P = np.array([self.layout[pid] for pid in ids], dtype=float)
        n = len(ids)
        k = math.sqrt((MAP_W - 80) * (MAP_H - 180) / max(1, n)) * 0.75
        k2 = k * k
        self.edges = self._edges()
        # Only people whose ties changed (a new friend, a break-up, a new
        # dislike...) move; everyone else stays exactly where they are
        sig = {pid: set() for pid in ids}
        for a, b, kind, _ in self.edges:
            sig[a].add((b, kind))
            sig[b].add((a, kind))
        old = getattr(self, "sig", None)
        first = self.updated_at is None or old is None
        mobile = np.array([first or pid not in old or sig[pid] != old[pid] for pid in ids])
        self.sig = sig
        self.moved = int(mobile.sum())
        ea, eb, ew, foe = [], [], [], []
        for a, b, kind, warmth in self.edges:
            ea.append(index[a])
            eb.append(index[b])
            ew.append(2.0 if kind == "couple" else 0.6 + max(0.0, warmth))
            foe.append(kind == "foe")
        ea, eb, ew, foe = np.array(ea, int), np.array(eb, int), np.array(ew), np.array(foe, bool)
        centre = np.array([MAP_W / 2, (MAP_H + 120) / 2])
        # First layout: settle fully. Later: only the people whose ties changed move.
        temp = 10.0 if first else 6.0
        for _ in range(500 if first else (self.ITERATIONS if mobile.any() else 0)):
            diff = P[:, None, :] - P[None, :, :]
            d2 = (diff ** 2).sum(-1) + 0.01
            f = k2 / d2
            f[d2 > 9 * k2] = 0                               # far apart: no push
            np.fill_diagonal(f, 0)
            disp = (diff * f[..., None]).sum(1)
            if len(ea):
                dv = P[ea] - P[eb]
                d = np.sqrt((dv ** 2).sum(-1)) + 0.01
                pull = np.where(foe, 0.0, d * ew / k / 2)    # attraction along friend edges
                push = np.where(foe, 0.5 * k2 / (d * d), 0.0)  # extra push between foes
                fvec = dv / d[:, None] * (push - pull * d)[:, None] / np.maximum(d, 1)[:, None] * d[:, None]
                np.add.at(disp, ea, fvec)
                np.add.at(disp, eb, -fvec)
            disp += (centre - P) * 0.03 * k / 40
            disp[~mobile] = 0
            m = np.sqrt((disp ** 2).sum(-1)) + 0.01
            P += disp / m[:, None] * np.minimum(m, temp)[:, None]
            P[:, 0] = np.clip(P[:, 0], 15, MAP_W - 15)
            P[:, 1] = np.clip(P[:, 1], 170, MAP_H - 30)
            temp = max(0.3, temp * (0.985 if first else 0.95))
        for pid in list(self.layout):
            if pid not in index:
                del self.layout[pid]
                self.shown.pop(pid, None)
        for pid, i in index.items():
            self.layout[pid] = P[i].copy()
        self.start = {pid: self.shown.get(pid, self.layout[pid]).copy() for pid in self.layout}
        self.glide_from = pygame.time.get_ticks()
        self.updated_at = w.now

    def _update(self):
        bucket = self.world.now.ticks // self.UPDATE_TICKS
        if bucket != self.bucket:
            self.bucket = bucket
            self._relayout()
        t = min(1.0, (pygame.time.get_ticks() - self.glide_from) / max(1, self.GLIDE_MS))
        ease = t * t * (3 - 2 * t)
        for pid, target in self.layout.items():
            s = self.start.get(pid, target)
            self.shown[pid] = s + (target - s) * ease

    def opened(self):
        """Called when the user switches to this view: refresh right away."""
        self.bucket = None

    # ---- the selected person's circle: rings around them ----

    def _ego(self, sel):
        """Targets for the 2-link view: the selected person in the centre,
        direct ties in an inner ring, people two ties away in an outer ring,
        each placed in the slice of the inner person they are reached through."""
        w = self.world
        cx, cy = MAP_W / 2, (170 + MAP_H - 30) / 2
        half = min(MAP_W / 2 - 60, (MAP_H - 200) / 2)
        r1, r2 = half * 0.42, half * 0.92
        adj = {}
        for a, b, kind, warmth in self.edges:
            s = 3 + warmth if kind == "couple" else (warmth if kind == "friend" else -1 - warmth)
            adj.setdefault(a, {})[b] = (kind, s)
            adj.setdefault(b, {})[a] = (kind, s)
        order = {"couple": 0, "friend": 1, "foe": 2}
        inner = sorted(adj.get(sel, {}), key=lambda i: (order[adj[sel][i][0]], -adj[sel][i][1], i))
        kids = {i: [] for i in inner}
        seen = {sel} | set(inner)
        for o in sorted({o for i in inner for o in adj.get(i, {})} - seen):
            via = max((i for i in inner if o in adj.get(i, {})),
                      key=lambda i: (adj[i][o][0] != "foe", adj[i][o][1], -i))
            kids[via].append(o)
        targets = {sel: np.array([cx, cy])}
        n_in = max(1, len(inner))
        for k, i in enumerate(inner):              # evenly round the inner ring
            a = -math.pi / 2 + 2 * math.pi * (k + 0.5) / n_in
            targets[i] = np.array([cx + r1 * math.cos(a), cy + r1 * math.sin(a)])
        outer = [o for i in inner for o in sorted(kids[i], key=lambda o: (-adj[i][o][1], o))]
        n_out = max(1, len(outer))
        # the outer ring in the same order, so each group sits outside the person it is reached through
        shift = 0.0
        if outer:
            first = inner[0] if kids[inner[0]] else next(i for i in inner if kids[i])
            shift = (inner.index(first) + 0.5) / n_in * 2 * math.pi - (len(kids[first]) / 2) / n_out * 2 * math.pi
        for k, o in enumerate(outer):
            a = -math.pi / 2 + shift + 2 * math.pi * (k + 0.5) / n_out
            r = r2 - (k % 2) * 30 if n_out > 36 else r2
            targets[o] = np.array([cx + r * math.cos(a), cy + r * 0.96 * math.sin(a)])
        return targets, set(inner)

    def _ego_update(self, sel):
        if self.ego_sel != sel or self.ego_bucket != self.bucket:
            targets, inner = self._ego(sel)
            if self.ego_sel is None:          # coming from the town view: start where people are
                start = {pid: self.shown.get(pid, t).copy() for pid, t in targets.items()}
            else:
                start = {pid: self.ego_shown.get(pid, self.shown.get(pid, t)).copy() for pid, t in targets.items()}
            self.ego_targets, self.ego_start, self.ego_inner = targets, start, inner
            self.ego_sel, self.ego_bucket = sel, self.bucket
            self.ego_from = pygame.time.get_ticks()
        t = min(1.0, (pygame.time.get_ticks() - self.ego_from) / max(1, self.GLIDE_MS))
        ease = t * t * (3 - 2 * t)
        self.ego_shown = {pid: self.ego_start[pid] + (tg - self.ego_start[pid]) * ease
                          for pid, tg in self.ego_targets.items()}

    def _side_ties(self, shown):
        """Colleagues and neighbours among the people shown: (a, b, "work"/"near")."""
        w = self.world
        lives = [w.by_id[p] for p in shown if p in w.by_id]
        out, done = [], set()
        jobs = {}
        for l in lives:
            if l.job is not None:
                jobs.setdefault(l.job.place.id, []).append(l.person.id)
        for ids in jobs.values():
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    out.append((a, b, "work"))
                    done.add(frozenset((a, b)))
        comm = getattr(w, "community", None)
        if comm is not None:
            for l in lives:
                for o in comm.neighbours(l):
                    key = frozenset((l.person.id, o.person.id))
                    if o.person.id in shown and key not in done:
                        done.add(key)
                        out.append((l.person.id, o.person.id, "near"))
        return out

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        self._update()
        edges = self.edges
        sel = selected.person.id if selected and selected.person.id in self.layout else None
        if sel is None:
            self.ego_sel = None
            pos = {pid: (float(p[0]), float(p[1])) for pid, p in self.shown.items()}
        else:
            self._ego_update(sel)
            pos = {pid: (float(p[0]), float(p[1])) for pid, p in self.ego_shown.items()}
            core = {sel} | self.ego_inner
            for a, b, kind in self._side_ties(set(pos)):
                if a not in core and b not in core:
                    continue
                col = (150, 150, 160) if kind == "work" else (170, 140, 110)
                if sel not in (a, b):
                    col = self._fade(col, 0.55)
                self._line(screen, col, pos[a], pos[b], 2 if sel in (a, b) else 1, dashed=kind == "near")
        cols = {"couple": (230, 90, 160), "friend": (90, 170, 90), "foe": (220, 70, 60)}
        # (in the 2-link view: the outer ring's own ties first and faint, then the
        # links out from the inner ring, and the selected person's own ties on top)
        for layer in ((0, 1, 2) if sel is not None else ("foe", "ties")):
            for a, b, kind, warmth in edges:
                if a not in pos or b not in pos:
                    continue
                if sel is not None:
                    lv = 2 if sel in (a, b) else (1 if a in self.ego_inner or b in self.ego_inner else 0)
                    if lv != layer:
                        continue
                    col = cols[kind] if lv == 2 else self._fade(cols[kind], 0.35 if lv == 1 else 0.7)
                    wd = self._width(kind, warmth, True) if lv == 2 else (
                        max(2, self._width(kind, warmth, False) - 1) if lv == 1 else 1)
                else:
                    if (kind == "foe") != (layer == "foe"):
                        continue
                    col, wd = cols[kind], self._width(kind, warmth, False)
                    if kind == "foe":                     # (dislikes underneath and lighter)
                        col, wd = self._fade(col, 0.45), 2
                pygame.draw.line(screen, col, pos[a], pos[b], wd)
        near = set(pos) if sel is not None else set()
        for l in w.lives:
            pid = l.person.id
            if pid not in pos:
                continue
            x, y = pos[pid]
            r = 9 if pid == sel else (6 if sel is not None else 4)
            pygame.draw.circle(screen, ROLE_COLOURS.get(l.role, (100, 100, 100)), (x, y), r)
            if pid == sel:
                pygame.draw.circle(screen, (220, 30, 30), (x, y), 10, 2)
            if pid in near:
                bold = pid == sel or pid in self.ego_inner
                t = self.f_small.render(l.person.first_name if pid != sel else l.person.name, True,
                                        TEXT if bold else DIM)
                if sel is not None:
                    screen.fill(BG, (x + r + 2, y - 6, t.get_width() + 2, t.get_height()))
                screen.blit(t, (x + r + 3, y - 6))
        # Legend
        y = 10
        screen.blit(self.f_mid.render("Friendship network", True, TEXT), (12, y))
        y += 24
        legend = [("friends (thicker = closer)", (90, 170, 90), False), ("couple", (230, 90, 160), False),
                  ("dislike / rivals", (220, 70, 60), False)]
        if sel is not None:
            legend += [("colleagues", (150, 150, 160), False), ("neighbours", (170, 140, 110), True)]
        for label, col, dash in legend:
            self._line(screen, col, (14, y + 7), (34, y + 7), 3, dashed=dash)
            screen.blit(self.f_small.render(label, True, TEXT), (40, y))
            y += 16
        for role, col in ROLE_COLOURS.items():
            pygame.draw.circle(screen, col, (24, y + 7), 5)
            screen.blit(self.f_small.render(role, True, TEXT), (40, y))
            y += 16
        if sel is not None:
            n2 = len(pos) - 1 - len(self.ego_inner)
            screen.blit(self.f_small.render(f"{w.by_id[sel].person.name}: {len(self.ego_inner)} direct ties, "
                                            f"{n2} people two links away. Click someone to centre on them; "
                                            f"click empty space for the whole town.", True, DIM), (12, y + 4))
            return
        n_f = sum(1 for e in edges if e[2] == "friend")
        n_c = sum(1 for e in edges if e[2] == "couple")
        n_x = sum(1 for e in edges if e[2] == "foe")
        tied = {a for a, b, k, _ in edges if k != "foe"} | {b for a, b, k, _ in edges if k != "foe"}
        lonely = sum(1 for l in w.lives if l.person.id not in tied)
        screen.blit(self.f_small.render(f"{n_f} friendships · {n_c} couples · {n_x} dislikes · "
                                        f"{lonely} without close ties", True, DIM), (12, y + 4))
        if self.updated_at is not None:
            screen.blit(self.f_small.render(
                f"Updated {self.updated_at.weekday[:3]} {self.updated_at.clock} (every 6 game hours; "
                f"{self.moved} people with changed ties moved)",
                True, DIM), (12, y + 20))

    @staticmethod
    def _width(kind, warmth, close):
        """Line width by how strong the tie is: 2-6 px around a person, 2-4 for the whole town."""
        top = 6 if close else 4
        if kind == "couple":
            return top
        if kind == "friend":
            s = (warmth - 0.45) / 0.55
        else:
            s = -warmth / 0.6
        return int(round(2 + (top - 2) * max(0.0, min(1.0, s))))

    @staticmethod
    def _fade(col, f):
        return tuple(int(c * (1 - f) + 250 * f) for c in col)

    @staticmethod
    def _line(screen, col, a, b, width, dashed=False):
        if not dashed:
            pygame.draw.line(screen, col, a, b, width)
            return
        d = math.dist(a, b)
        n = max(1, int(d // 8))
        for i in range(0, n, 2):
            p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            q = (a[0] + (b[0] - a[0]) * min(n, i + 1) / n, a[1] + (b[1] - a[1]) * min(n, i + 1) / n)
            pygame.draw.line(screen, col, p, q, width)

    def hit(self, pos):
        best, bd = None, 9
        for pid, p in (self.ego_shown if self.ego_sel is not None else self.shown).items():
            d = math.dist(pos, (float(p[0]), float(p[1])))
            if d < bd:
                best, bd = pid, d
        return self.world.by_id.get(best) if best else None


class ChartsView:
    SERIES = [
        ("Friendships (pairs)", "friends", (90, 170, 90)),
        ("Dislikes & rivals (pairs)", "dislikes", (220, 70, 60)),
        ("Couples", "couples", (230, 90, 160)),
        ("Average mood", "mood", (240, 170, 40)),
        ("Conversations per day", "conversations", (90, 120, 220)),
        ("Bus rides per day", "bus rides", (60, 170, 160)),
    ]

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts

    def _line_chart(self, screen, rect, title, key, col):
        hist = self.world.history
        pygame.draw.rect(screen, (255, 255, 255), rect, border_radius=6)
        pygame.draw.rect(screen, (215, 215, 215), rect, 1, border_radius=6)
        screen.blit(self.f.render(title, True, TEXT), (rect.x + 10, rect.y + 6))
        vals = [h[key] for h in hist]
        if len(vals) < 2:
            screen.blit(self.f_small.render("(needs a couple of days)", True, DIM), (rect.x + 10, rect.y + 30))
            return
        lo, hi = min(vals + [0]), max(vals)
        if hi - lo < 1e-6:
            hi = lo + 1
        area = pygame.Rect(rect.x + 44, rect.y + 30, rect.w - 56, rect.h - 52)
        for frac in (0, 0.5, 1):
            yv = lo + (hi - lo) * frac
            yy = area.bottom - area.h * frac
            pygame.draw.line(screen, (235, 235, 235), (area.x, yy), (area.right, yy))
            lab = f"{yv:.2f}" if key == "mood" else f"{yv:.0f}"
            screen.blit(self.f_small.render(lab, True, DIM), (rect.x + 6, yy - 6))
        pts = [(area.x + area.w * i / (len(vals) - 1), area.bottom - area.h * (v - lo) / (hi - lo))
               for i, v in enumerate(vals)]
        pygame.draw.lines(screen, col, False, pts, 2)
        pygame.draw.circle(screen, col, pts[-1], 3)
        last = f"{vals[-1]:.2f}" if key == "mood" else f"{vals[-1]:.0f}"
        t = self.f.render(last, True, col)
        screen.blit(t, (rect.right - t.get_width() - 10, rect.y + 6))
        screen.blit(self.f_small.render(f"day 1 - {len(vals)}", True, DIM), (area.x, area.bottom + 4))

    def _bar_chart(self, screen, rect, title, items, col):
        pygame.draw.rect(screen, (255, 255, 255), rect, border_radius=6)
        pygame.draw.rect(screen, (215, 215, 215), rect, 1, border_radius=6)
        screen.blit(self.f.render(title, True, TEXT), (rect.x + 10, rect.y + 6))
        if not items:
            return
        top = max(v for _, v in items) or 1
        y = rect.y + 30
        bh = min(18, (rect.h - 40) // len(items))
        for name, v in items:
            screen.blit(self.f_small.render(name[:22], True, TEXT), (rect.x + 10, y + 2))
            w = (rect.w - 190) * v / top
            pygame.draw.rect(screen, col, (rect.x + 150, y + 2, max(2, w), bh - 5), border_radius=3)
            screen.blit(self.f_small.render(f"{v:.0f}" if v >= 1 else f"{v:.2f}", True, DIM),
                        (rect.x + 155 + w, y + 2))
            y += bh

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        screen.blit(self.f_mid.render(f"The town over time ({len(w.history)} days)", True, TEXT), (14, 10))
        cw, ch = (MAP_W - 42) // 2, 168
        for i, (title, key, col) in enumerate(self.SERIES):
            r = pygame.Rect(14 + (i % 2) * (cw + 14), 38 + (i // 2) * (ch + 10), cw, ch)
            self._line_chart(screen, r, title, key, col)
        # Popular places (last 7 days) and favourite topics
        visits = Counter()
        for h in w.history[-7:]:
            visits.update(h["visits"])
        y0 = 38 + 3 * (ch + 10)
        self._bar_chart(screen, pygame.Rect(14, y0, cw, MAP_H - y0 - 10),
                        "Busiest places (last 7 days)", visits.most_common(10), (90, 120, 220))
        from catalog import CATEGORY_TOPICS
        totals = Counter()
        for l in w.lives:
            for t, v in l.person.interests.items():
                if t not in CATEGORY_TOPICS:
                    totals[t] += v
        n = max(1, len(w.lives))
        topics = [(t, v / n) for t, v in totals.most_common(10)]
        self._bar_chart(screen, pygame.Rect(28 + cw, y0, cw, MAP_H - y0 - 10),
                        "Town's favourite topics (avg interest)", topics, (240, 170, 40))
        screen.blit(self.f_small.render("M = back to the map", True, DIM), (MAP_W - 130, 14))


class DiaryView:
    """The selected person's last week, day by day; or, when a business is
    selected, the business's week: its books, staff, customers and news."""

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.place = None            # set by the viewer when a place is selected
        self.links = []              # clickable names (filled while drawing)
        self.tab = "diary"           # or "money"
        self.tabs = []               # (Rect, tab)
        self.offset = 0              # scrolling the money list

    def _tabs(self, screen):
        self.tabs = []
        x = 560
        mouse = pygame.mouse.get_pos()
        for tab, label in (("diary", "Diary"), ("money", "Money"), ("statements", "Statements"),
                           ("family", "Family")):
            r = pygame.Rect(x, 12, 70 if tab != "statements" else 92, 22)
            on = self.tab == tab
            pygame.draw.rect(screen, (70, 110, 190) if on else
                             ((225, 232, 248) if r.collidepoint(mouse) else (240, 240, 245)), r, border_radius=4)
            pygame.draw.rect(screen, (150, 150, 170), r, 1, border_radius=4)
            t = self.f.render(label, True, (255, 255, 255) if on else TEXT)
            screen.blit(t, t.get_rect(center=r.center))
            self.tabs.append((r, tab))
            x += r.width + 6

    def hit(self, pos):
        for r, tab in self.tabs:
            if r.collidepoint(pos):
                self.tab, self.offset = tab, 0
                return True
        for r, life in getattr(self, "kin_boxes", []) if self.tab == "family" else []:
            if r.collidepoint(pos):
                self.pick = life
                return True
        for r, week in getattr(self, "week_rows", []):
            if r.collidepoint(pos):
                self.week, self.offset = week, 0
                return True
        return False

    def scroll(self, rows):
        self.offset = max(0, self.offset + rows)

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        if self.place is not None:
            b = w.economy.of(self.place)
            if self.tab == "statements" and b is not None and not b.public:
                self._statements(screen, "business", self.place.id, b.name)
            elif self.tab == "money" and b is not None:
                self._business_money(screen, b)
            else:
                self._place(screen, self.place)
            if b is not None:
                self._tabs(screen)
            return
        if selected is not None and self.tab == "family":
            self._family(screen, selected)
            self._tabs(screen)
            return
        if selected is not None and self.tab == "statements":
            self._statements(screen, "person", selected.person.id, selected.person.name)
            self._tabs(screen)
            return
        if selected is not None and self.tab == "money":
            self._person_money(screen, selected)
            self._tabs(screen)
            return
        if selected is None:
            screen.blit(self.f_mid.render("Select a person or a business (on the map, in the network or "
                                          "the panel) to read their diary.", True, DIM), (20, 20))
            return
        p = selected.person
        screen.blit(self.f_mid.render(f"{p.name}'s week", True, TEXT), (20, 12))
        partner = w.social.partner_of(selected)
        clubs = [c.name for c in w.social.clubs if p.id in c.members]
        debt = w.economy.person_debt(p)
        info = (f"{p.age(w.now)}, {selected.describe_role()} · mood {p.mood_word} · "
                f"energy {p.energy:.0%} · {p.money:,.0f} kr, savings {p.savings:,.0f} kr"
                + (f", owes the bank {debt:,.0f} kr" if debt else "")).replace(",", " ")
        screen.blit(self.f.render(info, True, DIM), (20, 38))
        extra = []
        if partner:
            extra.append(f"{p.rel(partner.person).label} of {partner.person.name}")
        if clubs:
            extra.append("member of " + ", ".join(clubs))
        if extra:
            screen.blit(self.f.render("; ".join(extra), True, DIM), (20, 56))
        self._entries(screen, selected.diary, 84)
        screen.blit(self.f_small.render("M = back to the map", True, DIM), (MAP_W - 130, 14))
        self._tabs(screen)

    # ---- the money pages ----

    def category(self, what, kind):
        from statements import category
        return category(what, kind)

    # ---- the family tree ----

    def _family(self, screen, life):
        w = self.world
        F = w.family
        p = life.person
        now = w.now
        screen.blit(self.f_mid.render(f"{p.name}: family", True, TEXT), (20, 12))
        self.kin_boxes = []
        BW, BH = 150, 40
        boxes = {}                                    # person id -> rect centre (for lines)

        def label(q):
            if q is None:
                return None
            lines = [q.name]
            if q.died is not None:
                lines.append(f"† {q.died.date.split(',')[0]}, aged {q.age(q.died)}")
            else:
                l = w.everyone.get(getattr(q, "id", None))
                where = "lives elsewhere" if l is None else ("moved away" if getattr(l, "gone", False)
                                                              else "in hospital" if l.away is not None and
                                                              hasattr(l.away, "hospital") else "")
                lines.append(f"{q.age(now)}" + (f" · {where}" if where else ""))
            return lines

        def box(q, x, y, rel="", strong=False):
            if q is None:
                return
            r = pygame.Rect(x, y, BW, BH)
            dead = q.died is not None
            l = w.by_id.get(getattr(q, "id", None))
            fill = (235, 235, 235) if dead else (250, 244, 226) if l is None else (226, 236, 250)
            if strong:
                fill = (200, 220, 250)
            pygame.draw.rect(screen, fill, r, border_radius=5)
            pygame.draw.rect(screen, (150, 150, 165) if not strong else (70, 110, 190), r, 2 if strong else 1,
                             border_radius=5)
            name, sub = label(q)
            col = (130, 130, 130) if dead else TEXT
            t = self.f_small.render(name, True, col)
            if t.get_width() > BW - 8:
                t = self.f_small.render(q.first_name, True, col)
            screen.blit(t, (x + 5, y + 4))
            screen.blit(self.f_small.render(sub, True, DIM), (x + 5, y + 21))
            if rel:
                screen.blit(self.f_small.render(rel, True, (60, 60, 140)), (x + 2, y - 15))
            boxes[q.id] = r
            if l is not None and l is not life:
                self.kin_boxes.append((r, l))

        def line(a, b):
            if a in boxes and b in boxes:
                ra, rb = boxes[a], boxes[b]
                pygame.draw.line(screen, (170, 170, 185), (ra.centerx, ra.bottom), (rb.centerx, rb.top), 2)

        mother, father = F.anyone(p.mother), F.anyone(p.father)
        cx = MAP_W // 2 - BW // 2
        # Grandparents
        y = 60
        gp = []
        for par in (father, mother):
            for g in ((F.anyone(par.father), F.anyone(par.mother)) if par is not None else (None, None)):
                gp.append(g)
        for i, g in enumerate(gp):
            box(g, 40 + i * (BW + 20) + (60 if i >= 2 else 0), y, "grandparent" if i in (0, 2) else "")
        # Parents
        y = 150
        box(father, cx - BW - 40, y, "father" if p.father is not None else "")
        box(mother, cx + BW + 40, y, "mother" if p.mother is not None else "")
        if father is None and p.mother is not None and not p.adopted:
            screen.blit(self.f_small.render("(a donor)", True, DIM), (cx - BW - 40, y + 12))
        for par in (father, mother):
            if par is not None:
                for g in (par.father, par.mother):
                    line(g, par.id)
        # The person, brothers and sisters, partners
        y = 250
        box(p, cx, y, "adopted" if p.adopted else "", strong=True)
        for par in (father, mother):
            if par is not None:
                line(par.id, p.id)
        sibs = sorted(F.siblings_of(p), key=lambda q: q.born.ticks)
        for i, s in enumerate(sibs[:2]):
            box(s, cx - (i + 1) * (BW + 14), y, "sister" if s.sex == "Female" else "brother")
        if len(sibs) > 2:
            screen.blit(self.f_small.render(f"+{len(sibs) - 2} more brothers and sisters", True, DIM),
                        (cx - 2 * (BW + 14), y + BH + 4))
        partners = []
        for pid, r in p.relations.items():
            if r.role in ("partner", "dating", "late partner", "ex"):
                q = F.anyone(pid)
                if q is not None:
                    shared = any(c.mother == pid or c.father == pid for c in F.children_of(p.id))
                    if r.role != "ex" or shared or len(partners) < 3:
                        partners.append((0 if r.role in ("partner", "dating") else 1 if r.role == "late partner"
                                         else 2, q, {"partner": "partner", "dating": "dating",
                                                     "late partner": "late partner", "ex": "former partner"}[r.role]))
        partners.sort(key=lambda t: (t[0], t[1].born.ticks))
        for i, (_, q, rel) in enumerate(partners[:2]):
            box(q, cx + (i + 1) * (BW + 14), y, rel)
        # Children and grandchildren
        kids = F.children_of(p.id)
        y = 360
        n = len(kids)
        start = MAP_W // 2 - (n * (BW + 14) - 14) // 2
        for i, c in enumerate(kids[:6]):
            other = c.father if c.mother == p.id else c.mother
            o = F.anyone(other)
            rel = ("daughter" if c.sex == "Female" else "son") + (" (adopted)" if c.adopted else "")
            box(c, start + i * (BW + 14), y, rel)
            line(p.id, c.id)
            if o is not None and o.id in boxes:
                line(o.id, c.id)
        y = 470
        grand = [(c, g) for c in kids for g in F.children_of(c.id)]
        start = MAP_W // 2 - (min(6, len(grand)) * (BW + 14) - 14) // 2
        for i, (c, g) in enumerate(grand[:6]):
            box(g, start + i * (BW + 14), y, "grandchild" if i == 0 else "")
            line(c.id, g.id)
        if not kids:
            screen.blit(self.f_small.render("No children", True, DIM), (cx + 20, y - 100))
        # The key
        y = 560
        for fill, txt in (((226, 236, 250), "in town (click to open)"), ((250, 244, 226), "lives elsewhere"),
                          ((235, 235, 235), "† died")):
            pygame.draw.rect(screen, fill, (20, y, 18, 12), border_radius=3)
            screen.blit(self.f_small.render(txt, True, DIM), (44, y - 2))
            y += 18
        if p.pregnant is not None:
            screen.blit(self.f_small.render(f"Expecting a baby in {p.pregnant - now.total_days} days", True,
                                            (60, 60, 140)), (20, y + 6))
        if p.died is not None:
            screen.blit(self.f.render(f"† Died {p.died.date}, aged {p.age(p.died)} ({p.death_cause})", True,
                                      (110, 110, 110)), (20, y + 24))

    # ---- weekly bank statements (read back from the statements file) ----

    def _statements(self, screen, kind, owner, name):
        w = self.world
        S = w.statements
        screen.blit(self.f_mid.render(f"{name}: bank statements", True, TEXT), (20, 12))
        key = (kind, owner, S.start)
        if getattr(self, "_weeks_key", None) != key:          # (read the file once, not every frame)
            self._weeks_key, self._weeks = key, S.weeks(kind, owner)
            self._stmt_cache = {}
            if getattr(self, "week", None) not in [r[0] for r in self._weeks]:
                self.week = self._weeks[0][0] if self._weeks else None
        weeks = self._weeks
        self.week_rows = []
        if not weeks:
            msg = ("No statements yet: the first one is written on Sunday night." if S.path else
                   "Statements are only kept when the town runs in the viewer (they go to a file next to the save).")
            screen.blit(self.f.render(msg, True, DIM), (20, 44))
            return
        # The weeks (newest first)
        y = 44
        screen.blit(self.f_small.render("Week", True, (60, 60, 140)), (20, y))
        screen.blit(self.f_small.render("In / out", True, (60, 60, 140)), (150, y))
        y += 18
        mouse = pygame.mouse.get_pos()
        for week, start, end, inc, out, closing in weeks[:40]:
            r = pygame.Rect(14, y - 1, 290, 17)
            if week == self.week:
                pygame.draw.rect(screen, (225, 232, 248), r)
            elif r.collidepoint(mouse):
                pygame.draw.rect(screen, (240, 242, 248), r)
            label = start.split(", ")[1].split(" (")[0] + " - " + end.split(", ")[1].split(" (")[0].split(" ")[-1]
            screen.blit(self.f_small.render(label, True, TEXT), (20, y))
            net = inc - out
            txt = f"+{inc:,.0f} / -{out:,.0f}".replace(",", " ")
            screen.blit(self.f_small.render(txt, True, (40, 120, 60) if net >= 0 else (180, 60, 50)), (150, y))
            self.week_rows.append((r, week))
            y += 17
        # The chosen statement
        s = self._stmt_cache.get(self.week)
        if s is None:
            s = self._stmt_cache[self.week] = S.get(kind, owner, self.week)
        if s is None:
            return
        x0, y = 330, 44
        kr = lambda v: f"{v:,.0f} kr".replace(",", " ")
        screen.blit(self.f.render(f"{s['start']} - {s['end'].split(', ')[1]}", True, TEXT), (x0, y))
        y += 24
        if kind == "person":
            rows = [("Pocket money", s["opening"], s["closing"]), ("Savings", s["savings_open"], s["savings_close"]),
                    ("Owed to the bank", s["debt_open"], s["debt_close"])]
        else:
            rows = [("Cash", s["opening"], s["closing"]), ("Owed to the bank", s["debt_open"], s["debt_close"])]
        for label, x_ in (("", x0), ("Start of week", x0 + 170), ("End of week", x0 + 300), ("Change", x0 + 430)):
            screen.blit(self.f_small.render(label, True, (60, 60, 140)), (x_, y))
        y += 16
        for label, a, b_ in rows:
            screen.blit(self.f_small.render(label, True, TEXT), (x0, y))
            screen.blit(self.f_small.render(kr(a), True, TEXT), (x0 + 170, y))
            screen.blit(self.f_small.render(kr(b_), True, TEXT), (x0 + 300, y))
            d = b_ - a
            screen.blit(self.f_small.render(("+" if d >= 0 else "-") + kr(abs(d)), True,
                                            DIM if abs(d) < 0.5 else (40, 120, 60) if (d > 0) != (label.startswith("Owed"))
                                            else (180, 60, 50)), (x0 + 430, y))
            y += 16
        y += 8
        net = s["income"] - s["spending"]
        screen.blit(self.f.render(f"In {kr(s['income'])} · out {kr(s['spending'])} · "
                                  f"{'+' if net >= 0 else '-'}{kr(abs(net))}", True,
                                  (40, 120, 60) if net >= 0 else (180, 60, 50)), (x0, y))
        y += 22
        cats = sorted(s["categories"].items(), key=lambda kv: -kv[1])
        col_y = y
        for i, (c, v) in enumerate(cats):
            cx = x0 + (i % 2) * 330
            cy = col_y + (i // 2) * 16
            col = (150, 150, 155) if c == "Savings" else (40, 120, 60) if v > 0 else (180, 60, 50)
            screen.blit(self.f_small.render(c, True, TEXT), (cx, cy))
            t = self.f_small.render(f"{v:+,.0f}".replace(",", " "), True, col)
            screen.blit(t, (cx + 300 - t.get_width(), cy))
        y = col_y + ((len(cats) + 1) // 2) * 16 + 12
        pygame.draw.line(screen, (200, 200, 200), (x0, y - 4), (MAP_W - 20, y - 4))
        for label, x_ in (("When", x0), ("Amount", x0 + 90), ("What", x0 + 190), ("Where / who", x0 + 500)):
            screen.blit(self.f_small.render(label, True, (60, 60, 140)), (x_, y))
        y += 18
        lh = self.f_small.get_linesize() + 1
        tx = s["transactions"]
        per_page = max(1, (MAP_H - y - 24) // lh)
        self.offset = max(0, min(self.offset, len(tx) - per_page))
        for when, amount, what, other, cat in tx[self.offset:self.offset + per_page]:
            screen.blit(self.f_small.render(when, True, DIM), (x0, y))
            t = self.f_small.render(f"{amount:+,.0f}".replace(",", " "), True,
                                    (40, 120, 60) if amount > 0 else (180, 60, 50))
            screen.blit(t, (x0 + 160 - t.get_width(), y))
            room = x0 + 490 - (x0 + 190)
            while what and self.f_small.size(what)[0] > room:
                what = what[:-2] + "…"
            screen.blit(self.f_small.render(what, True, TEXT), (x0 + 190, y))
            screen.blit(self.f_small.render(str(other)[:40], True, DIM), (x0 + 500, y))
            y += lh
        if len(tx) > per_page:
            screen.blit(self.f_small.render(f"{self.offset + 1}-{min(len(tx), self.offset + per_page)} of {len(tx)} "
                                            f"payments - scroll with the mouse wheel", True, DIM), (x0, MAP_H - 20))

    def _person_money(self, screen, l):
        w = self.world
        p = l.person
        screen.blit(self.f_mid.render(f"{p.name}'s money", True, TEXT), (20, 12))
        debt = w.economy.person_debt(p)
        info = (f"{p.money:,.0f} kr in the pocket · {p.savings:,.0f} kr saved"
                + (f" · owes the bank {debt:,.0f} kr" if debt else "")).replace(",", " ")
        screen.blit(self.f.render(info, True, DIM), (20, 38))
        entries = [e for e in p.ledger if e[0] is not None]
        self._money(screen, entries, lambda e: (e[1], e[2], e[3], e[4]))

    def _business_money(self, screen, b):
        w = self.world
        screen.blit(self.f_mid.render(f"{b.name}: money in and out", True, TEXT), (20, 12))
        info = f"cash {b.cash:,.0f} kr · owes the bank {w.economy.debt(b):,.0f} kr".replace(",", " ")
        screen.blit(self.f.render(info, True, DIM), (20, 38))
        entries = [e for e in b.ledger if e[0] is not None]
        from business import DAY_LABEL
        for key, (amount, n) in sorted(getattr(b, "sales_day", {}).items()):      # (today's, so far)
            entries.append((w.now, round(amount, 2), f"{DAY_LABEL[key]} today so far ({n})", ""))
        self._money(screen, entries, lambda e: (e[1], e[2], e[3], "income" if e[1] > 0 else "expense"),
                    business=True)

    def _money(self, screen, entries, unpack, business=False):
        """This week's totals by category, then every payment, newest first."""
        w = self.world
        today = w.now.total_days
        monday = today - w.now.weekday_index
        week = [e for e in entries if e[0].total_days >= monday]
        cats = {}
        for e in week:
            amount, what, where, kind = unpack(e)
            c = ("Sales" if amount > 0 else "Costs") if business else self.category(what, kind)
            if business and amount < 0:
                c = what.split(":")[0]
            elif business and amount > 0 and what.startswith("Rent:"):
                c = "Rent"
            cats[c] = cats.get(c, 0.0) + amount
        inc = sum(v for k, v in cats.items() if v > 0 and k != "Savings")
        out = -sum(v for k, v in cats.items() if v < 0 and k != "Savings")
        y = 62
        line = (f"This week (since Monday): in {inc:,.0f} kr, out {out:,.0f} kr, "
                f"{'+' if inc >= out else '-'}{abs(inc - out):,.0f} kr").replace(",", " ")
        screen.blit(self.f.render(line, True, (40, 120, 60) if inc >= out else (180, 60, 50)), (20, y))
        y += 22
        x = 20
        for c, v in sorted(cats.items(), key=lambda kv: kv[1]):
            txt = f"{c} {v:+,.0f}".replace(",", " ")
            col = (150, 150, 155) if c == "Savings" else (40, 120, 60) if v > 0 else (180, 60, 50)
            tw = self.f_small.size(txt)[0]
            if x + tw > MAP_W - 20:
                x, y = 20, y + 16
            screen.blit(self.f_small.render(txt, True, col), (x, y))
            x += tw + 18
        y += 26
        pygame.draw.line(screen, (200, 200, 200), (20, y - 4), (MAP_W - 20, y - 4))
        for name, x0 in (("When", 20), ("Amount", 150), ("What", 260), ("Where / who", 700)):
            screen.blit(self.f_small.render(name, True, (60, 60, 140)), (x0, y))
        y += 18
        lh = self.f_small.get_linesize() + 1
        rows = list(reversed(entries))
        per_page = (MAP_H - y - 24) // lh
        self.offset = max(0, min(self.offset, len(rows) - per_page))
        for e in rows[self.offset:self.offset + per_page]:
            t = e[0]
            amount, what, where, kind = unpack(e)
            ago = today - t.total_days
            when = ("today" if ago == 0 else "yesterday" if ago == 1 else
                    f"{WEEKDAY_SHORT[t.weekday_index]} {t.season[:3]} {t.day}") + f" {t.clock}"
            col = (150, 150, 155) if kind == "transfer" else (40, 120, 60) if amount > 0 else (180, 60, 50)
            screen.blit(self.f_small.render(when, True, DIM), (20, y))
            screen.blit(self.f_small.render(f"{amount:+,.0f} kr".replace(",", " "), True, col), (150, y))
            screen.blit(self.f_small.render(what[:70], True, TEXT), (260, y))
            screen.blit(self.f_small.render((where or "")[:40], True, DIM), (700, y))
            y += lh
        if not rows:
            screen.blit(self.f.render("No payments yet.", True, DIM), (20, y))
        elif len(rows) > per_page:
            t = self.f_small.render(f"{self.offset + 1}-{min(len(rows), self.offset + per_page)} of {len(rows)} "
                                    f"payments · scroll with the mouse wheel", True, DIM)
            screen.blit(t, t.get_rect(bottomright=(MAP_W - 20, MAP_H - 4)))

    def _place(self, screen, place):
        w = self.world
        if place.kind == "cemetery":
            graves = sorted(w.family.graves, key=lambda g: -g.day)
            screen.blit(self.f_mid.render(f"{place.name}: {len(graves)} graves", True, TEXT), (20, 12))
            y = 50
            for g in graves[:40]:
                screen.blit(self.f_small.render(f"† {g.name}", True, TEXT), (20, y))
                screen.blit(self.f_small.render(f"{g.born.split(', ')[-1]} - {g.died}  ·  {g.cause}", True, DIM),
                            (260, y))
                y += 18
            if not graves:
                screen.blit(self.f.render("No one has been buried here yet.", True, DIM), (20, y))
            return
        b = w.economy.of(place)
        if b is None or b.public:
            title = f"{place.name}: the week"
            screen.blit(self.f_mid.render(title, True, TEXT), (20, 12))
            note = "Paid for by the town" if b is not None else "Not a business"
            screen.blit(self.f.render(note + ". What happened here:", True, DIM), (20, 38))
            entries = list(b.diary) if b is not None else []
            entries += [(t, text, ids) for t, k, text, ids in w.events
                        if k != "day" and place.name in text]
            entries.sort(key=lambda e: e[0].ticks)
            self._entries(screen, entries, 64)
            return
        e = w.economy
        status = "open" if b.open else f"closed (since day {b.closed_day - e.start_day + 1})"
        screen.blit(self.f_mid.render(f"{place.name}'s week", True, TEXT), (20, 12))
        staff = [l for l in w.lives if l.job and l.job.place is place]
        owner = w.everyone.get(b.owner) if b.owner is not None else None
        week = b.history[-7:]
        sales = sum(d["sales"] for d in week)
        profit = sum(d["profit"] for d in week)
        info = (f"{status} · {len(staff)} staff" + (f" · owner {owner.person.name}" if owner else "")
                + f" · cash {b.cash:,.0f} kr · owes the bank {e.debt(b):,.0f} kr").replace(",", " ")
        screen.blit(self.f.render(info, True, DIM), (20, 38))
        if week:
            line = (f"Last 7 days: sales {sales:,.0f} kr, {'profit' if profit >= 0 else 'loss'} "
                    f"{abs(profit):,.0f} kr, {sum(d['customers'] for d in week)} customers from town").replace(",", " ")
            screen.blit(self.f.render(line, True, (40, 120, 60) if profit >= 0 else (180, 60, 50)), (20, 56))
        t = b.today
        if b.open and not b.kind == "bank":
            sold = t.get("sales town", 0) + t.get("sales business", 0)
            now = (f"Today so far: {int(t.get('customers', 0))} customers from town, sales "
                   f"{sold:,.0f} kr" + (f", sold out {int(t['sold out'])} times" if t.get("sold out") else "")
                   + " (walk-in trade from outside town is counted at closing)").replace(",", " ")
            screen.blit(self.f_small.render(now, True, DIM), (20, 74))
        self._cash_chart(screen, b, pygame.Rect(MAP_W - 330, 14, 300, 50))
        self._entries(screen, list(b.diary), 94)

    def _cash_chart(self, screen, b, r):
        """Cash over the last 8 weeks."""
        h = [d["cash"] for d in b.history[-56:]]
        if len(h) < 2:
            return
        lo, hi = min(h), max(h)
        pad = max(1.0, (hi - lo) * 0.1)
        lo, hi = lo - pad, hi + pad
        pygame.draw.rect(screen, (255, 255, 255), r)
        pygame.draw.rect(screen, (210, 210, 210), r, 1)
        if lo < 0 < hi:
            zy = r.bottom - (0 - lo) / (hi - lo) * r.height
            pygame.draw.line(screen, (200, 120, 120), (r.left, zy), (r.right, zy))
        pts = [(r.left + i / (len(h) - 1) * r.width, r.bottom - (v - lo) / (hi - lo) * r.height)
               for i, v in enumerate(h)]
        pygame.draw.lines(screen, (60, 110, 200), False, pts, 2)
        label = f"Cash, last {len(h)} days: {min(h):,.0f} to {max(h):,.0f} kr".replace(",", " ")
        screen.blit(self.f_small.render(label, True, DIM), (r.left, r.bottom + 2))

    def _entries(self, screen, entries, top):
        """Entries (time, text[, ids]) of the last 7 days, grouped by day in two columns."""
        w = self.world
        today = w.now.total_days
        days = {}
        for entry in entries:
            t, text = entry[0], entry[1]
            ids = entry[2] if len(entry) > 2 else []
            if today - t.total_days < 7:
                days.setdefault(t.total_days, []).append((t, text, ids))
        x, y = 20, top
        col_w = (MAP_W - 60) // 2
        bottom = MAP_H - 24
        for d in sorted(days, reverse=True):
            items = days[d]
            date = items[0][0]
            head = "Today" if d == today else f"{date.weekday}, {date.season} {date.day}"
            if y > bottom - 30:
                if x > 20:
                    break
                x, y = 40 + col_w, top
            screen.blit(self.f.render(head, True, (60, 60, 140)), (x, y))
            y += 20
            seen = set()
            for t, text, ids in sorted(items, key=lambda e: e[0].ticks):
                if text in seen:
                    continue
                seen.add(text)
                if y > bottom:
                    if x > 20:
                        break
                    x, y = 40 + col_w, top
                segs = [(f"{t.clock}  ", None)] + linkify(text, ids, w)
                y = draw_links(screen, segs, self.f_small, x + 6, y, col_w - 10, self.links,
                               indent=36, max_y=bottom)
            y += 8


# ---- Text with clickable names ------------------------------------------------------

import re

_LINK_CACHE = {}


def linkify(text, ids, world):
    """Split text into [(piece, target)], where target is ("person", Life) or
    ("place", Place) for names that can be clicked, else None. People are
    found among `ids` (the people the entry is about); places by name."""
    version = getattr(getattr(world, "economy", None), "version", 0)
    key = (text, tuple(ids or ()), version)
    if key in _LINK_CACHE:
        return _LINK_CACHE[key]
    cands = []
    for pid in ids or ():
        l = world.everyone.get(pid)
        if l is not None:
            cands.append((l.person.name, ("person", l)))
            cands.append((l.person.first_name, ("person", l)))
    for p in world.town.places:
        cands.append((p.name, ("place", p)))
    cands.sort(key=lambda c: -len(c[0]))
    taken = [False] * len(text)
    found = []
    for name, tgt in cands:
        start = 0
        while name:
            i = text.find(name, start)
            if i < 0:
                break
            j = i + len(name)
            if (i == 0 or not text[i - 1].isalnum()) and (j == len(text) or not text[j].isalnum()) \
                    and not any(taken[i:j]):
                found.append((i, j, tgt))
                for k in range(i, j):
                    taken[k] = True
            start = j
    found.sort(key=lambda f: f[0])
    segs, pos = [], 0
    for i, j, tgt in found:
        if pos < i:
            segs.append((text[pos:i], None))
        segs.append((text[i:j], tgt))
        pos = j
    if pos < len(text):
        segs.append((text[pos:], None))
    if len(_LINK_CACHE) > 5000:
        _LINK_CACHE.clear()
    _LINK_CACHE[key] = segs
    return segs


LINK = (40, 70, 170)


def _starred(units, n):
    """Does units[n] end a link to a favourite person?"""
    part, tgt = units[n]
    if tgt is None or tgt[0] != "person" or tgt[1].person.id not in FAVS or part.isspace():
        return False
    return n + 1 >= len(units) or units[n + 1][1] is not tgt and not (
        units[n + 1][0].isspace() and n + 2 < len(units) and units[n + 2][1] is tgt)


def _is_last(line, part, tgt):
    """Is `part` the last piece of the link `tgt` on this line?"""
    i = next(k for k, (p, t) in enumerate(line) if p is part and t is tgt)
    rest = [t for p, t in line[i + 1:] if not p.isspace()]
    return not rest or rest[0] is not tgt


WEEKDAY_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
FAVS = set()          # person ids marked as favourites (set by the viewer each frame)
GOLD = (230, 170, 30)


def draw_star(screen, cx, cy, r, filled=True, colour=GOLD):
    """A five-pointed star centred at (cx, cy)."""
    import math
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    if filled:
        pygame.draw.polygon(screen, colour, pts)
    pygame.draw.polygon(screen, (150, 110, 20) if filled else (160, 160, 160), pts, 1)


def draw_links(screen, segs, font, x, y, width, links, colour=TEXT, indent=24, max_y=None):
    """Draw text pieces wrapped to `width`; clickable pieces are blue and
    underlined under the mouse, and their rectangles are added to `links`
    as (Rect, target). Returns the y below the text."""
    units = []
    for text, tgt in segs:
        for part in re.split(r"(\s+)", text):
            if part:
                units.append((part, tgt))
    lines, cur, w = [], [], 0
    for n, (part, tgt) in enumerate(units):
        pw = font.size(part)[0]
        if _starred(units, n):
            pw += 10
        if part.isspace():
            if not cur:
                continue
        elif cur and w + pw > width:
            while cur and cur[-1][0].isspace():
                cur.pop()
            lines.append(cur)
            cur, w = [], indent
        cur.append((part, tgt))
        w += pw
    if cur:
        lines.append(cur)
    mouse = pygame.mouse.get_pos()
    lh = font.get_linesize()
    for n, line in enumerate(lines):
        if max_y is not None and y > max_y:
            break
        cx = x + (indent if n else 0)
        for part, tgt in line:
            col = LINK if tgt is not None and not part.isspace() else colour
            img = font.render(part, True, col)
            if tgt is not None and not part.isspace():
                r = pygame.Rect(cx, y, img.get_width(), lh)
                links.append((r, tgt))
                if r.collidepoint(mouse):
                    pygame.draw.line(screen, col, (r.left, r.bottom - 2), (r.right, r.bottom - 2))
            screen.blit(img, (cx, y))
            cx += img.get_width()
            if tgt is not None and tgt[0] == "person" and tgt[1].person.id in FAVS and \
                    _is_last(line, part, tgt):
                draw_star(screen, cx + 5, y + lh / 2, 4)
                cx += 10
        y += lh
    return y


class BusinessView:
    """All businesses at a glance: cash, last week's profit, debt, staff and
    customers. Click a row to open that business's diary."""

    KIND = {"grocery": "Grocer", "cafe": "Café", "bar": "Bar", "bookshop": "Bookshop",
            "record_shop": "Record shop", "game_shop": "Game shop", "sports_shop": "Sports shop",
            "cinema": "Cinema", "factory": "Factory", "harbour": "Harbour works", "office": "Offices",
            "bank": "Bank", "townhall": "Town hall", "university": "University", "clinic": "Health centre",
            "school": "School", "library": "Library"}

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.rows = []               # (Rect, Place) for clicks

    def draw(self, screen, selected):
        w = self.world
        e = w.economy
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        screen.blit(self.f_mid.render("Businesses", True, TEXT), (20, 12))
        saved = sum(l.person.savings for l in w.lives)
        p_loans = [l for l in e.loans if l.who == "person"]
        b_loans = [l for l in e.loans if l.who == "business"]
        summary = (f"Bank: savings {saved:,.0f} kr · {len(p_loans)} personal loans "
                   f"({sum(l.balance for l in p_loans):,.0f} kr owed) · {len(b_loans)} business loans "
                   f"({sum(l.balance for l in b_loans):,.0f} kr owed) · the bank's own money "
                   f"{e.bank.cash:,.0f} kr").replace(",", " ")
        screen.blit(self.f.render(summary, True, DIM), (20, 38))
        screen.blit(self.f_small.render("Click a business to read its diary. Walk-in trade from "
                                        "outside town is counted at closing time (00:00).", True, DIM),
                    (20, 56))
        cols = [("Business", 20), ("Type", 230), ("Status", 345), ("Staff", 425), ("Cash", 480),
                ("Last 7 days", 590), ("Owes bank", 710), ("Town customers/day", 810),
                ("Sold out (7 d)", 960)]
        y = 82
        for name, x in cols:
            screen.blit(self.f.render(name, True, (60, 60, 140)), (x, y))
        y += 22
        pygame.draw.line(screen, (200, 200, 200), (20, y - 3), (MAP_W - 20, y - 3))
        order = {"grocery": 0, "cafe": 1, "bar": 2, "bookshop": 3, "record_shop": 3, "game_shop": 3,
                 "sports_shop": 3, "cinema": 4, "factory": 5, "harbour": 5, "office": 5, "bank": 6}
        bs = sorted(e.businesses.values(), key=lambda b: (b.public, order.get(b.kind, 7), b.name))
        mouse = pygame.mouse.get_pos()
        self.rows = []
        for b in bs:
            r = pygame.Rect(16, y - 2, MAP_W - 32, 19)
            self.rows.append((r, b.place))
            if r.collidepoint(mouse) or (selected is None and False):
                pygame.draw.rect(screen, (225, 232, 248), r)
            week = b.history[-7:]
            profit = sum(d["profit"] for d in week)
            cust = sum(d["customers"] for d in week) / max(1, len(week))
            sold_out = sum(d["sold out"] for d in week)
            status = "open" if b.open else "CLOSED"
            col = TEXT if b.open else (150, 60, 60)
            cells = [(b.name, 20, LINK), (self.KIND.get(b.kind, b.kind), 230, DIM), (status, 345, col),
                     ("{}/{}".format(*w.ownership.staff(b.place)), 425,
                      TEXT if w.ownership.staff(b.place)[0] >= w.ownership.staff(b.place)[1] else (180, 90, 40))]
            if b.public:
                cells.append(("paid by the town", 480, DIM))
            elif b.kind == "bank":
                cells.append((f"{b.cash:,.0f}".replace(",", " "), 480, TEXT))
            else:
                debt = e.debt(b)
                cells += [(f"{b.cash:,.0f}".replace(",", " "), 480, TEXT if b.cash >= 0 else (180, 60, 50)),
                          (f"{profit:+,.0f}".replace(",", " "), 590,
                           (40, 120, 60) if profit >= 0 else (180, 60, 50)),
                          (f"{debt:,.0f}".replace(",", " ") if debt else "-", 710, TEXT),
                          (f"{cust:.0f}" if b.kind in ("grocery", "cafe", "bar", "bookshop", "record_shop",
                                                       "game_shop", "sports_shop", "cinema") else "-", 810, TEXT),
                          (str(sold_out) if sold_out else "-", 960, TEXT)]
            for text, x, c in cells:
                screen.blit(self.f.render(text, True, c), (x, y))
            y += 19

    def hit(self, pos):
        for r, place in self.rows:
            if r.collidepoint(pos):
                return place
        return None


# ---- The newspaper ------------------------------------------------------------------

PAPER_BG = (248, 245, 236)
INK = (30, 30, 34)
RULE = (90, 90, 90)


class NewspaperView:
    """The weekly paper (out every Monday morning), with the archive of old
    issues. Names in it are links."""

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.f_mast = pygame.font.Font(None, 58)
        self.f_head = pygame.font.Font(None, 38)
        self.index = None              # None = the latest issue
        self.links = []
        self.nav = []                  # (Rect, issue index)

    def draw(self, screen, selected):
        from newspaper import NAME
        w = self.world
        screen.fill(PAPER_BG, (0, 0, MAP_W, MAP_H))
        issues = w.paper.issues
        self.nav = []
        t = self.f_mast.render(NAME, True, INK)
        screen.blit(t, t.get_rect(midtop=(MAP_W // 2, 10)))
        if not issues:
            t = self.f.render("The first issue comes out on Monday morning.", True, DIM)
            screen.blit(t, t.get_rect(midtop=(MAP_W // 2, 80)))
            return
        i = len(issues) - 1 if self.index is None else max(0, min(self.index, len(issues) - 1))
        issue = issues[i]
        d = issue.date
        y = 58
        pygame.draw.line(screen, RULE, (20, y), (MAP_W - 20, y), 2)
        info = f"No. {issue.number}  ·  Monday, {d.season} {d.day}, Year {d.year}"
        screen.blit(self.f.render(info, True, INK), (22, y + 5))
        # Archive: older / newer and the issue numbers
        mouse = pygame.mouse.get_pos()
        x = MAP_W - 22
        items = []
        if i < len(issues) - 1:
            items.append(("Newer >", i + 1))
        first = max(0, i - 6)
        nums = [(str(k + 1), k) for k in range(first, min(len(issues), first + 12))]
        items = ([("< Older", i - 1)] if i > 0 else []) + nums + items
        widths = [self.f.size(lbl)[0] + 10 for lbl, _ in items]
        x -= sum(widths)
        for (lbl, k), wd in zip(items, widths):
            r = pygame.Rect(x, y + 3, wd - 4, 19)
            current = k == i and lbl.isdigit()
            if current:
                pygame.draw.rect(screen, (70, 110, 190), r, border_radius=3)
            elif r.collidepoint(mouse):
                pygame.draw.rect(screen, (225, 232, 248), r, border_radius=3)
            col = (255, 255, 255) if current else LINK
            screen.blit(self.f.render(lbl, True, col), (x + 3, y + 5))
            self.nav.append((r, k))
            x += wd
        y += 26
        pygame.draw.line(screen, RULE, (20, y), (MAP_W - 20, y), 1)
        # Front page story
        y += 8
        t = self.f_head.render(issue.headline, True, INK)
        screen.blit(t, (22, y))
        y += t.get_height() + 4
        text, ids = issue.lead
        y = draw_links(screen, linkify(text, ids, w), self.f_mid, 22, y, MAP_W - 44, self.links,
                       colour=INK, indent=0)
        for text, ids in issue.also:
            y = draw_links(screen, [("Also: ", None)] + linkify(text, ids, w), self.f, 22, y + 2,
                           MAP_W - 44, self.links, colour=INK, indent=36)
        y += 8
        pygame.draw.line(screen, RULE, (20, y), (MAP_W - 20, y), 1)
        # Sections in three columns
        top = y + 8
        cols = 3
        col_w = (MAP_W - 40 - (cols - 1) * 20) // cols
        bottom = MAP_H - 12
        x, y, c = 20, top, 0
        for title, items in issue.sections:
            need = 22 + self.f_small.get_linesize() * 2
            if y + need > bottom:
                c += 1
                if c >= cols:
                    break
                x, y = 20 + c * (col_w + 20), top
                pygame.draw.line(screen, (200, 196, 186), (x - 10, top), (x - 10, bottom))
            screen.blit(self.f_mid.render(title, True, (120, 40, 40)), (x, y))
            y += 21
            for text, ids in items:
                if y > bottom - self.f_small.get_linesize():
                    c += 1
                    if c >= cols:
                        break
                    x, y = 20 + c * (col_w + 20), top
                    pygame.draw.line(screen, (200, 196, 186), (x - 10, top), (x - 10, bottom))
                y = draw_links(screen, linkify(text, ids, w), self.f_small, x, y, col_w, self.links,
                               colour=INK, indent=10, max_y=bottom) + 2
            y += 8
            if c >= cols:
                break

    def hit(self, pos):
        for r, k in self.nav:
            if r.collidepoint(pos):
                self.index = None if k >= len(self.world.paper.issues) - 1 else k
                return True
        return False

    def step(self, d):
        n = len(self.world.paper.issues)
        if n:
            i = n - 1 if self.index is None else self.index
            i = max(0, min(n - 1, i + d))
            self.index = None if i == n - 1 else i


# ---- Everyone in town ---------------------------------------------------------------

class PeopleView:
    """Everyone who lives (or lived) in town, by surname. Click a name to
    select them; scroll with the mouse wheel or click a letter."""

    ROW = 19

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.offset = 0
        self.rows = []                 # (Rect, Life)
        self.letters = []              # (Rect, row index)
        self.show_left = True
        self.fav_only = False
        self.fav_button = None
        self.own_only = False
        self.own_button = None
        self.pet_only = False
        self.pet_button = None

    def people(self):
        w = self.world
        out = []
        for l in w.everyone.values():
            gone = getattr(l, "gone", False)
            if gone and l.role == "visitor":
                continue                # hotel guests who went home
            if gone and not self.show_left:
                continue
            if self.fav_only and l.person.id not in w.favourites:
                continue
            if self.own_only and (gone or not w.ownership.owns_anything(l)):
                continue
            if self.pet_only and (gone or not w.pets.of(l)):
                continue
            out.append(l)
        out.sort(key=lambda l: (l.person.last_name, l.person.first_name, l.person.id))
        return out

    def scroll(self, rows):
        self.offset = max(0, self.offset + rows)

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        everyone = self.people()
        living = [l for l in everyone if not getattr(l, "gone", False)]
        away = sum(1 for l in living if l.away is not None)
        guests = sum(1 for l in living if l.role == "visitor")
        left = len(everyone) - len(living)
        screen.blit(self.f_mid.render("People", True, TEXT), (20, 12))
        summary = (f"{len(living) - guests} live in town · {guests} visitors · {away} away "
                   f"(boat or away game) · {left} have moved away (grey)")
        screen.blit(self.f.render(summary, True, DIM), (110, 15))
        # Favourites only
        label = f"Favourites ({len(w.favourites)})"
        bw = self.f.size(label)[0] + 30
        self.fav_button = pygame.Rect(MAP_W - 20 - bw, 36, bw, 22)
        on = self.fav_only
        pygame.draw.rect(screen, (70, 110, 190) if on else (240, 240, 245), self.fav_button, border_radius=4)
        pygame.draw.rect(screen, (150, 150, 170), self.fav_button, 1, border_radius=4)
        draw_star(screen, self.fav_button.left + 12, self.fav_button.centery, 6)
        screen.blit(self.f.render(label, True, (255, 255, 255) if on else TEXT),
                    (self.fav_button.left + 22, self.fav_button.top + 3))
        # Owners only (businesses, lets, own homes)
        label = "Owners"
        ow = self.f.size(label)[0] + 20
        self.own_button = pygame.Rect(self.fav_button.left - 10 - ow, 36, ow, 22)
        on = self.own_only
        pygame.draw.rect(screen, (70, 110, 190) if on else (240, 240, 245), self.own_button, border_radius=4)
        pygame.draw.rect(screen, (150, 150, 170), self.own_button, 1, border_radius=4)
        screen.blit(self.f.render(label, True, (255, 255, 255) if on else TEXT),
                    (self.own_button.left + 10, self.own_button.top + 3))
        # Pet owners only
        label = "Pet owners"
        pw = self.f.size(label)[0] + 20
        self.pet_button = pygame.Rect(self.own_button.left - 10 - pw, 36, pw, 22)
        on = self.pet_only
        pygame.draw.rect(screen, (70, 110, 190) if on else (240, 240, 245), self.pet_button, border_radius=4)
        pygame.draw.rect(screen, (150, 150, 170), self.pet_button, 1, border_radius=4)
        screen.blit(self.f.render(label, True, (255, 255, 255) if on else TEXT),
                    (self.pet_button.left + 10, self.pet_button.top + 3))
        if self.fav_only and not everyone:
            screen.blit(self.f.render("No favourites yet: select someone and click the star next to their "
                                      "name (or press F).", True, DIM), (20, 100))
        # Letters to jump to
        self.letters = []
        first = {}
        for n, l in enumerate(everyone):
            first.setdefault(l.person.last_name[:1].upper(), n)
        x, y = 20, 40
        mouse = pygame.mouse.get_pos()
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ":
            col = LINK if ch in first else (190, 190, 190)
            t = self.f.render(ch, True, col)
            r = pygame.Rect(x - 3, y - 1, t.get_width() + 6, 19)
            if ch in first:
                self.letters.append((r, first[ch]))
                if r.collidepoint(mouse):
                    pygame.draw.rect(screen, (225, 232, 248), r, border_radius=3)
            screen.blit(t, (x, y))
            x += t.get_width() + 10
        cols = [("Name", 36), ("Age", 200), ("Job", 238), ("Home", 528), ("Mood", 680), ("Faith", 740),
                ("", 900)]
        y = 66
        for name, x in cols:
            screen.blit(self.f.render(name, True, (60, 60, 140)), (x, y))
        y += 22
        pygame.draw.line(screen, (200, 200, 200), (20, y - 3), (MAP_W - 20, y - 3))
        per_page = (MAP_H - y - 10) // self.ROW
        self.offset = max(0, min(self.offset, len(everyone) - per_page))
        self.rows = []
        for l in everyone[self.offset:self.offset + per_page]:
            p = l.person
            gone = getattr(l, "gone", False)
            r = pygame.Rect(16, y - 2, MAP_W - 32, self.ROW)
            self.rows.append((r, l))
            if l is selected:
                pygame.draw.rect(screen, (255, 236, 200), r)
            elif r.collidepoint(mouse):
                pygame.draw.rect(screen, (225, 232, 248), r)
            grey = (165, 165, 170)
            if l.role == "worker" and l.job:
                job = f"owner of {l.job.place.name}" if l.job.owner else f"{l.job.title}, {l.job.place.name}"
            elif l.role == "visitor":
                kind = l.visit.kind if l.visit else "tourist"
                job = {"business": "hotel guest (business)", "camper": "camping at Parkside Campsite"}.get(
                    kind, "hotel guest (holiday)")
            else:
                job = {"student": "student", "retired": "retired", "unemployed": "between jobs"}.get(l.role, l.role)
            mood_col = (60, 150, 60) if p.mood > 0.15 else (200, 80, 60) if p.mood < -0.15 else DIM
            from religion import FAITHS, devotion_word
            if p.faith and not gone:
                faith, faith_col = f"{p.faith} ({devotion_word(p.devotion)[:4]}.)", FAITHS[p.faith]["colour"]
            else:
                faith, faith_col = ("" if gone else "-"), DIM
            note = "moved away" if gone else ("away with the team" if hasattr(l.away, "game") else "away on the boat") if l.away is not None else ""
            if not note and not gone:
                bits = [w.pets.short(l)] if self.pet_only else []
                bits.append(w.ownership.summary(l))
                if not self.pet_only and w.pets.of(l):
                    bits.append(w.pets.short(l))
                note = " · ".join(b for b in bits if b)
            if p.id in w.favourites:
                draw_star(screen, 25, y + self.ROW / 2 - 2, 5)
            cells = [(f"{p.last_name}, {p.first_name}", 36, grey if gone else LINK),
                     (str(p.age(w.now)), 200, grey if gone else TEXT),
                     (job, 238, grey if gone else TEXT),
                     ("" if gone else l.home.name, 528, TEXT),
                     ("" if gone else p.mood_word, 680, mood_col),
                     (faith, 740, faith_col),
                     (note, 900, grey if gone else (60, 60, 140))]
            xs = sorted(x for _, x, _ in cells)
            for text, x, c in cells:
                room = next((n - x - 8 for n in xs if n > x), MAP_W - 18 - x)
                while text and self.f.size(text)[0] > room:     # (too long: shorten)
                    text = text[:-2] + "…"
                screen.blit(self.f.render(text, True, c), (x, y))
            y += self.ROW
        if len(everyone) > per_page:
            t = self.f_small.render(f"{self.offset + 1}-{min(len(everyone), self.offset + per_page)} of "
                                    f"{len(everyone)} · scroll with the mouse wheel or Page Up/Down", True, DIM)
            screen.blit(t, t.get_rect(bottomright=(MAP_W - 20, MAP_H - 4)))

    def hit(self, pos):
        if self.pet_button is not None and self.pet_button.collidepoint(pos):
            self.pet_only = not self.pet_only
            self.offset = 0
            return None
        if self.own_button is not None and self.own_button.collidepoint(pos):
            self.own_only = not self.own_only
            self.offset = 0
            return None
        if self.fav_button is not None and self.fav_button.collidepoint(pos):
            self.fav_only = not self.fav_only
            self.offset = 0
            return None
        for r, n in self.letters:
            if r.collidepoint(pos):
                self.offset = n
                return None
        for r, l in self.rows:
            if r.collidepoint(pos):
                return l
        return None


# ---- What someone owns ---------------------------------------------------------------

class InventoryView:
    """Everything the selected person owns, by kind, with what they thought
    of it. Opened with I (or by clicking the line in the person panel)."""

    KINDS = [("book", "Books"), ("film", "Films"), ("song", "Records"), ("game", "Board games"),
             ("activity", "Gear")]

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts

    @staticmethod
    def verdict(p, wid):
        o = p.opinions.get(wid)
        if o is None:
            return "not yet", (150, 150, 155)
        if o > 0.5:
            return "loved it", (40, 140, 60)
        if o > 0.15:
            return "liked it", (90, 150, 90)
        if o > -0.3:
            return "so-so", (150, 140, 90)
        return "didn't like it", (190, 80, 60)

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        if selected is None:
            screen.blit(self.f_mid.render("Inventory", True, TEXT), (20, 12))
            screen.blit(self.f.render("Select someone (click them on the map, or in the People page) to see "
                                      "what they own.", True, DIM), (20, 50))
            return
        p = selected.person
        cat = w.catalog
        title = f"What {p.name} owns"
        screen.blit(self.f_mid.render(title, True, TEXT), (20, 12))
        debt = w.economy.person_debt(p)
        money = (f"{p.money:,.0f} kr in the pocket · {p.savings:,.0f} kr saved"
                 + (f" · owes the bank {debt:,.0f} kr" if debt else "")
                 + f" · lives at {selected.home.name}").replace(",", " ")
        screen.blit(self.f.render(money, True, DIM), (20, 40))
        today = w.now.total_days
        cols = [(k, label, sorted((wid for wid in p.owned if wid.split(":")[0] == k),
                                  key=lambda wid: (-(p.opinions.get(wid, -2)), cat.works[wid].title)))
                for k, label in self.KINDS]
        cols = [c for c in cols if c[2]]
        if not cols:
            screen.blit(self.f.render("Nothing yet.", True, DIM), (20, 80))
            return
        col_w = (MAP_W - 40) // max(3, len(cols))
        lh = self.f_small.get_linesize()
        for n, (kind, label, items) in enumerate(cols):
            x, y = 20 + n * col_w, 74
            screen.blit(self.f_mid.render(f"{label} ({len(items)})", True, (120, 40, 40)), (x, y))
            y += 26
            room = (MAP_H - 40 - y) // (2 * lh + 2)
            for wid in items[:room]:
                work = cat.works[wid]
                star = wid in p.favourites
                name = work.title if kind != "song" else work.short_title
                maxw = col_w - 24
                while self.f_small.size(name)[0] > maxw and len(name) > 4:
                    name = name[:-2]
                if name != (work.title if kind != "song" else work.short_title):
                    name = name.rstrip() + "…"
                if star:
                    draw_star(screen, x + 5, y + lh / 2, 5)
                screen.blit(self.f_small.render(name, True, TEXT), (x + 12, y))
                y += lh
                v, col = self.verdict(p, wid)
                extra = []
                if kind in ("game", "activity") and wid in p.skill:
                    extra.append(f"{p.skill_word(p.skill[wid])} ({p.skill[wid]:.1f})")
                if wid in p.got:
                    day, how = p.got[wid]
                    ago = today - day
                    extra.append(("new, " if ago <= 7 else "") + f"got {how}" +
                                 (f" {ago} days ago" if ago else " today"))
                info = v + ("  ·  " + "  ·  ".join(extra) if extra else "")
                while self.f_small.size(info)[0] > maxw and len(info) > 4:
                    info = info[:-2]
                screen.blit(self.f_small.render(info, True, col), (x + 12, y))
                y += lh + 2
            if len(items) > room:
                screen.blit(self.f_small.render(f"... and {len(items) - room} more", True, DIM), (x + 12, y))
        draw_star(screen, 25, MAP_H - 12, 5)
        screen.blit(self.f_small.render("= one of their favourites · press I (or Map) to go back", True, DIM),
                    (34, MAP_H - 18))


# ---- The town guide -----------------------------------------------------------------

class GuideView:
    """Key institutions, how things work, and the rules (guide.py), written
    from the town as it is now. Topics on the left; names are links."""

    NAV_W = 210

    def __init__(self, world, fonts):
        self.world = world
        self.f_small, self.f, self.f_mid = fonts
        self.topic = 0
        self.offset = 0
        self.links = []
        self.nav = []
        self._cache = (None, None)

    def sections(self):
        day = (self.world.now.total_days, self.world.now.tick_of_day // 6)
        if self._cache[0] != day:                 # (rebuilt at most once an hour)
            from guide import guide
            self._cache = (day, guide(self.world))
        return self._cache[1]

    def draw(self, screen, selected):
        w = self.world
        screen.fill(BG, (0, 0, MAP_W, MAP_H))
        secs = self.sections()
        self.topic = min(self.topic, len(secs) - 1)
        # Topics
        pygame.draw.rect(screen, (238, 236, 228), (0, 0, self.NAV_W, MAP_H))
        screen.blit(self.f_mid.render("Town guide", True, TEXT), (16, 14))
        y = 50
        self.nav = []
        mouse = pygame.mouse.get_pos()
        for i, (title, _) in enumerate(secs):
            r = pygame.Rect(8, y - 3, self.NAV_W - 16, 24)
            if i == self.topic:
                pygame.draw.rect(screen, (70, 110, 190), r, border_radius=4)
            elif r.collidepoint(mouse):
                pygame.draw.rect(screen, (222, 228, 242), r, border_radius=4)
            screen.blit(self.f.render(title, True, (255, 255, 255) if i == self.topic else TEXT), (16, y))
            self.nav.append((r, i))
            y += 28
        screen.blit(self.f_small.render("H or Map to go back", True, DIM), (16, MAP_H - 22))
        # The topic
        title, items = secs[self.topic]
        x0, width = self.NAV_W + 24, MAP_W - self.NAV_W - 48
        y = 14 - self.offset
        screen.blit(self.f_mid.render(title, True, (120, 40, 40)), (x0, y))
        y += 34
        clip = screen.get_clip()
        screen.set_clip(pygame.Rect(self.NAV_W, 0, MAP_W - self.NAV_W, MAP_H))
        for heading, text, ids in items:
            if heading:
                screen.blit(self.f.render(heading, True, (40, 60, 120)), (x0, y))
                y += self.f.get_linesize() + 2
            y = draw_links(screen, linkify(text, ids, w), self.f, x0, y, width, self.links,
                           indent=0) + 12
        screen.set_clip(clip)
        self.height = y + self.offset
        if self.height > MAP_H:
            t = self.f_small.render("scroll with the mouse wheel", True, DIM)
            screen.blit(t, t.get_rect(bottomright=(MAP_W - 12, MAP_H - 6)))
        # (links scrolled out of view can't be clicked)
        self.links[:] = [(r, t) for r, t in self.links if r.top >= 0 and r.bottom <= MAP_H]

    def scroll(self, rows):
        self.offset = max(0, min(self.offset + rows * 20, max(0, getattr(self, "height", 0) - MAP_H + 40)))

    def hit(self, pos):
        for r, i in self.nav:
            if r.collidepoint(pos):
                self.topic, self.offset = i, 0
                return True
        return False
