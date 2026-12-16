"""
streets.py - Roads, footpaths, bridges, and where the buildings stand.

The map has
  - main roads (the bus lines drive on these; people walk on the pavement),
  - streets (narrower, through the neighbourhoods),
  - footpaths (through parks, along the river, to the beach, forest and hills).

The old town around Market Square has winding lanes; the newer districts
(Central Station, the University, South Park) are laid out in a grid; the
villages have a few lanes each.

The river can only be crossed on a bridge: Mill Bridge on Mill Road, a bridge on
South Road, and a footbridge on the Lake Path. Nothing else crosses it.

Buildings are placed along the streets (facing one, with a small front yard),
near where they were planned, without overlapping roads, water, parks or each
other. Each building has a door: the point on its street where people come
and go.

Everything here is worked out once and cached (see layout()).
"""

import heapq
import math

MAP_W, MAP_H = 1050, 900

# ---- Water ------------------------------------------------------------------

RIVER = [(300, 215), (305, 330), (335, 520), (290, 640), (230, 760), (190, 900)]
RIVER_WIDTH = 7
LAKE = ((330, 190), (60, 35))                      # centre, radii (Mirror Lake)
SEA = [(1000, 0), (MAP_W, 0), (MAP_W, MAP_H), (975, MAP_H), (985, 860), (1000, 770),
       (993, 600), (990, 500), (985, 300)]

# ---- Roads: (name, kind, points) ------------------------------------------------
# kind: "main" (bus roads), "street", "path"

ROADS = [
    # Main roads (bus lines)
    ("Mill Road", "main", [(100, 430), (290, 430), (500, 430)]),
    ("Meadow Road", "main", [(100, 430), (125, 480), (160, 530), (180, 620), (165, 710), (130, 790)]),
    ("High Street", "main", [(500, 430), (600, 430), (710, 430)]),
    ("Harbour Road", "main", [(710, 430), (820, 430), (880, 430), (930, 430)]),
    ("Forest Road", "main", [(500, 90), (470, 160), (420, 215), (400, 250)]),
    ("Lakeside Avenue", "main", [(400, 250), (500, 330), (500, 430)]),
    ("University Avenue", "main", [(500, 430), (500, 560), (580, 560), (580, 620)]),
    ("Park Avenue", "main", [(580, 620), (580, 700), (560, 750), (500, 800)]),
    ("Lake Road", "main", [(170, 140), (250, 122), (340, 128), (400, 160), (400, 250)]),
    ("North Road", "main", [(400, 250), (470, 272), (560, 300), (640, 330), (690, 380), (710, 430)]),
    ("Coast Road", "main", [(930, 430), (950, 560), (925, 690), (880, 780)]),
    ("South Road", "main", [(130, 790), (170, 835), (240, 850), (320, 842), (390, 800)]),
    ("Bay Road", "main", [(640, 800), (720, 815), (800, 805), (880, 780)]),

    # Old town: winding lanes around Market Square
    ("Church Lane", "street", [(690, 380), (665, 395), (640, 402), (615, 418), (600, 430)]),
    ("Pub Street", "street", [(710, 430), (690, 465), (660, 492), (625, 515), (600, 520)]),
    ("Square Lane", "street", [(710, 430), (705, 470), (722, 510), (705, 545)]),
    ("Grocer Street", "street", [(710, 430), (745, 400), (790, 396), (815, 410), (820, 430)]),
    ("Lofts Lane", "street", [(690, 380), (708, 345), (700, 300)]),
    ("Meeples Row", "street", [(705, 470), (760, 492), (810, 480), (820, 430)]),

    # Central Station: a grid
    ("Station Street", "street", [(410, 370), (500, 370), (600, 370)]),
    ("Cinema Street", "street", [(410, 485), (500, 485), (600, 485)]),
    ("West Street", "street", [(410, 370), (410, 430), (410, 485)]),
    ("East Street", "street", [(600, 315), (600, 370), (600, 430), (600, 485), (600, 520)]),

    # University: a grid
    ("Campus Road", "street", [(430, 560), (470, 560), (500, 560)]),
    ("Campus Road", "street", [(580, 560), (670, 560)]),
    ("College Street", "street", [(470, 650), (580, 650), (670, 650)]),
    ("Science Street", "street", [(670, 560), (670, 650), (670, 715)]),
    ("Ballpark Road", "street", [(670, 600), (740, 600), (830, 600)]),
    ("Student Lane", "street", [(470, 560), (470, 650)]),

    # South Park
    ("Park Road", "street", [(390, 800), (420, 800), (450, 800), (500, 800), (600, 800), (640, 800)]),
    ("Elm Street", "street", [(560, 750), (640, 750), (640, 800)]),
    ("School Lane", "street", [(600, 800), (600, 862)]),
    ("Grocer Lane", "street", [(420, 800), (420, 862)]),
    ("Camp Lane", "street", [(500, 800), (500, 868)]),

    # Westhill
    ("Hill Lane", "street", [(100, 430), (105, 365), (175, 350)]),
    ("Cottage Lane", "street", [(125, 480), (80, 500), (55, 525)]),

    # Meadowbrook
    ("Brook Lane", "street", [(130, 790), (75, 790), (40, 760)]),
    ("Willow Lane", "street", [(165, 710), (110, 715), (80, 690)]),
    ("Orchard Lane", "street", [(130, 790), (130, 860), (70, 870)]),
    ("Mill Lane", "street", [(130, 790), (190, 810)]),

    # Old Mill
    ("Mill Row", "street", [(290, 430), (290, 355), (240, 335)]),
    ("Works Lane", "street", [(290, 430), (275, 500), (240, 540)]),
    ("Riverside Street", "street", [(360, 335), (360, 430), (375, 485)]),

    # Forest Edge, Lakeside, Mountain Gate
    ("Pine Lane", "street", [(500, 90), (440, 96), (405, 112)]),
    ("Edge Lane", "street", [(500, 90), (560, 100), (605, 122)]),
    ("Villa Road", "street", [(400, 250), (360, 275), (330, 310)]),
    ("Shore Street", "street", [(470, 272), (490, 235), (528, 220)]),
    ("Gate Lane", "street", [(170, 140), (200, 185), (242, 205)]),

    # Harbour and Beach
    ("Dock Street", "street", [(930, 430), (905, 475), (872, 498)]),
    ("Pier Street", "street", [(930, 430), (935, 370), (958, 345)]),
    ("Harbour Lane", "street", [(880, 430), (875, 385), (843, 370)]),
    ("Beach Road", "street", [(880, 780), (830, 760), (800, 718)]),
    ("Sand Lane", "street", [(880, 780), (855, 830), (828, 862)]),

    # Footpaths
    ("River Walk", "path", [(330, 310), (321, 335), (338, 430), (352, 520), (308, 645), (250, 765)]),
    ("Meadow Path", "path", [(250, 765), (320, 790), (390, 800)]),
    ("Park Path", "path", [(450, 800), (465, 752), (485, 725), (510, 690), (520, 650)]),
    ("Lake Path", "path", [(360, 275), (320, 242), (285, 234), (242, 205)]),
    ("Forest Path", "path", [(500, 90), (505, 65), (540, 45)]),
    ("Mountain Path", "path", [(170, 140), (145, 115), (125, 95)]),
    ("Field Path", "path", [(160, 530), (120, 560), (95, 580)]),
    ("Brook Path", "path", [(190, 810), (250, 765)]),
    ("Pier Walk", "path", [(930, 430), (960, 455), (988, 470)]),
    ("Shore Path", "path", [(880, 780), (915, 805), (935, 820)]),
]

# Which roads each bus line drives on
LINE_ROADS = {
    1: {"Meadow Road", "Mill Road", "High Street", "Harbour Road", "Coast Road", "Bay Road", "Park Road",
        "South Road"},
    2: {"Forest Road", "Lakeside Avenue", "University Avenue", "Park Avenue"},
    3: {"Lake Road", "North Road", "Harbour Road", "Coast Road"},
}

HALF_WIDTH = {"main": 5.0, "street": 3.5, "path": 1.5}
WALK_KINDS = {"main", "street", "path"}
DRIVE_KINDS = {"main", "street"}


# ---- Geometry ---------------------------------------------------------------

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_seg(p, a, b):
    """(distance, t) from point p to segment a-b (t = 0..1 along it)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return dist(p, a), 0.0
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return dist(p, (a[0] + t * dx, a[1] + t * dy)), t


def seg_cross(p1, p2, p3, p4):
    """Where segments p1-p2 and p3-p4 cross: (t, u) along each, or None."""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < 1e-9:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    u = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6:
        return t, u
    return None


def rect_seg_dist(c, w, h, a, b):
    """Distance between an axis-aligned rectangle (centre c, size w x h) and segment a-b."""
    l, r, t, bt = c[0] - w / 2, c[0] + w / 2, c[1] - h / 2, c[1] + h / 2
    def inside(p):
        return l <= p[0] <= r and t <= p[1] <= bt
    if inside(a) or inside(b):
        return 0.0
    corners = [(l, t), (r, t), (r, bt), (l, bt)]
    for i in range(4):
        if seg_cross(a, b, corners[i], corners[(i + 1) % 4]):
            return 0.0
    def pr(p):
        return math.hypot(max(l - p[0], 0, p[0] - r), max(t - p[1], 0, p[1] - bt))
    return min(pr(a), pr(b), *(point_seg(q, a, b)[0] for q in corners))


def rect_points(c, w, h):
    """Points around and inside a rectangle (to test against water)."""
    xs = (c[0] - w / 2, c[0], c[0] + w / 2)
    ys = (c[1] - h / 2, c[1], c[1] + h / 2)
    return [(x, y) for x in xs for y in ys]


def in_polygon(p, poly):
    x, y = p
    inside = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def in_lake(p, margin=0.0):
    (cx, cy), (rx, ry) = LAKE
    return ((p[0] - cx) / (rx + margin)) ** 2 + ((p[1] - cy) / (ry + margin)) ** 2 <= 1


def polyline_length(pts):
    return sum(dist(a, b) for a, b in zip(pts, pts[1:]))


def point_along(pts, d):
    """The point at distance d along a polyline."""
    for a, b in zip(pts, pts[1:]):
        L = dist(a, b)
        if d <= L:
            f = d / L if L else 0
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        d -= L
    return pts[-1]


def vertices_between(pts, d0, d1):
    """[(distance, point)] of the polyline's corners strictly between d0 and d1."""
    out, acc = [], 0.0
    for a, b in zip(pts, pts[1:]):
        acc += dist(a, b)
        if d0 < acc < d1:
            out.append((acc, b))
    return out


# ---- The street graph ---------------------------------------------------------

class Network:
    """Nodes (points) and edges (road pieces) of the street map."""

    def __init__(self):
        self.nodes = []                # [(x, y)]
        self.edges = []                # [dict(a, b, kind, name, length, bridge)]
        self.adj = []                  # node -> [edge index]
        self._grid = {}

    def node(self, p, snap=2.5):
        gx, gy = int(p[0] // 10), int(p[1] // 10)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self._grid.get((gx + dx, gy + dy), ()):
                    if dist(self.nodes[i], p) <= snap:
                        return i
        self.nodes.append((float(p[0]), float(p[1])))
        self.adj.append([])
        self._grid.setdefault((gx, gy), []).append(len(self.nodes) - 1)
        return len(self.nodes) - 1

    def add_edge(self, a, b, kind, name, bridge=False):
        if a == b:
            return None
        e = dict(a=a, b=b, kind=kind, name=name, length=dist(self.nodes[a], self.nodes[b]),
                 bridge=bridge, alive=True)
        self.edges.append(e)
        k = len(self.edges) - 1
        self.adj[a].append(k)
        self.adj[b].append(k)
        return k

    def split(self, k, p):
        """Put a node at point p on edge k (splitting it). Returns the node."""
        e = self.edges[k]
        a, b = e["a"], e["b"]
        n = self.node(p, snap=3.0)
        if n in (a, b):
            return n
        e["alive"] = False
        self.adj[a].remove(k)
        self.adj[b].remove(k)
        self.add_edge(a, n, e["kind"], e["name"], e["bridge"])
        self.add_edge(n, b, e["kind"], e["name"], e["bridge"])
        return n

    def live_edges(self, kinds=None):
        return [(k, e) for k, e in enumerate(self.edges)
                if e["alive"] and (kinds is None or e["kind"] in kinds)]

    def nearest_edge(self, p, kinds):
        best = None
        for k, e in self.live_edges(kinds):
            d, t = point_seg(p, self.nodes[e["a"]], self.nodes[e["b"]])
            if best is None or d < best[0]:
                best = (d, k, t)
        return best

    def shortest(self, src, kinds, allowed=None):
        """Dijkstra from node src: (dist, prev-edge) dicts."""
        D, P = {src: 0.0}, {}
        heap = [(0.0, src)]
        while heap:
            d, n = heapq.heappop(heap)
            if d > D.get(n, 1e18):
                continue
            for k in self.adj[n]:
                e = self.edges[k]
                if e["kind"] not in kinds or (allowed is not None and e["name"] not in allowed):
                    continue
                m = e["b"] if e["a"] == n else e["a"]
                nd = d + e["length"]
                if nd < D.get(m, 1e18):
                    D[m] = nd
                    P[m] = (n, k)
                    heapq.heappush(heap, (nd, m))
        return D, P

    def path_points(self, P, src, dst):
        if dst != src and dst not in P:
            return None
        out = [dst]
        while out[-1] != src:
            out.append(P[out[-1]][0])
        return [self.nodes[n] for n in reversed(out)]


def build_network():
    """Split the roads where they meet and cross, and mark bridges."""
    segs = []
    for name, kind, pts in ROADS:
        for a, b in zip(pts, pts[1:]):
            segs.append([name, kind, a, b, {0.0, 1.0}])
    # Where roads cross or meet
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            si, sj = segs[i], segs[j]
            hit = seg_cross(si[2], si[3], sj[2], sj[3])
            if hit:
                si[4].add(min(1.0, max(0.0, hit[0])))
                sj[4].add(min(1.0, max(0.0, hit[1])))
            for p in (sj[2], sj[3]):              # T-junctions
                d, t = point_seg(p, si[2], si[3])
                if d < 2.5:
                    si[4].add(t)
            for p in (si[2], si[3]):
                d, t = point_seg(p, sj[2], sj[3])
                if d < 2.5:
                    sj[4].add(t)
    net = Network()
    bridges = []
    for name, kind, a, b, ts in segs:
        ts = sorted(ts)
        pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in ts]
        ids = [net.node(p) for p in pts]
        for p, q, i, j in zip(pts, pts[1:], ids, ids[1:]):
            bridge = False
            for r1, r2 in zip(RIVER, RIVER[1:]):
                hit = seg_cross(p, q, r1, r2)
                if hit:
                    bridge = True
                    x = p[0] + (q[0] - p[0]) * hit[0]
                    y = p[1] + (q[1] - p[1]) * hit[0]
                    bridges.append(dict(pos=(x, y), angle=math.atan2(q[1] - p[1], q[0] - p[0]),
                                        kind=kind, name=name))
            net.add_edge(i, j, kind, name, bridge)
    return net, bridges


# ---- Placing the buildings ----------------------------------------------------

def place_buildings(net, places, stops, nature, labels):
    """Move each building next to a street, near where it was planned.

    places: [(index, (x, y) planned, (w, h))], biggest first.
    nature: [(centre, (w, h))] areas to keep clear.
    labels: [(centre, (w, h))] stop markers and their name labels.
    Returns {index: ((x, y), edge index)}."""
    roads = [(k, e, net.nodes[e["a"]], net.nodes[e["b"]]) for k, e in net.live_edges()]
    frontage = [(k, e, a, b) for k, e, a, b in roads if e["kind"] in DRIVE_KINDS]
    placed = []                                  # (centre, w, h)
    result = {}

    def ok(c, w, h, extra=4):
        if not (6 + w / 2 <= c[0] <= MAP_W - 6 - w / 2 and 6 + h / 2 <= c[1] <= MAP_H - 6 - h / 2):
            return False
        for k, e, a, b in roads:
            if rect_seg_dist(c, w, h, a, b) < HALF_WIDTH[e["kind"]] + 2.5:
                return False
        for q, pw, ph in placed:
            if abs(c[0] - q[0]) < (w + pw) / 2 + extra and abs(c[1] - q[1]) < (h + ph) / 2 + extra:
                return False
        for q, (nw, nh) in nature + labels:
            if abs(c[0] - q[0]) < (w + nw) / 2 + 3 and abs(c[1] - q[1]) < (h + nh) / 2 + 3:
                return False
        for r1, r2 in zip(RIVER, RIVER[1:]):
            if rect_seg_dist(c, w, h, r1, r2) < RIVER_WIDTH / 2 + 4:
                return False
        pts = rect_points(c, w, h)
        if any(in_lake(p, 6) or in_polygon(p, SEA) for p in pts):
            return False
        return True

    for idx, want, (w, h) in places:
        cands = []
        for k, e, a, b in frontage:
            d0, t0 = point_seg(want, a, b)
            if d0 > 160:
                continue
            L = e["length"]
            nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L        # normal
            for s in range(0, 121, 5):
                for sgn_s in ((1,) if s == 0 else (1, -1)):
                    t = t0 + sgn_s * s / L
                    if not 0.0 <= t <= 1.0:
                        continue
                    q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    pref = 1 if (want[0] - q[0]) * nx + (want[1] - q[1]) * ny >= 0 else -1
                    for side in (pref, -pref):
                        ext = abs(nx) * w / 2 + abs(ny) * h / 2
                        off = HALF_WIDTH[e["kind"]] + 4 + ext
                        c = (q[0] + nx * side * off, q[1] + ny * side * off)
                        score = dist(c, want) + (14 if side != pref else 0)
                        cands.append((score, c, k))
        cands.sort(key=lambda x: x[0])
        for score, c, k in cands:
            if ok(c, w, h):
                placed.append((c, w, h))
                result[idx] = ((round(c[0], 1), round(c[1], 1)), k)
                break
        else:
            result[idx] = (want, None)          # (shouldn't happen) leave it where planned
    # Other houses along the streets (scenery: denser in the old town, a grid of
    # houses in the newer districts, a few in the villages)
    fillers = []
    for k, e, a, b in frontage:
        L = e["length"]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        step = 0
        for centre, spacing in DISTRICTS:
            if dist(mid, centre) < spacing[0]:
                step = spacing[1]
                break
        if not step:
            continue
        nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
        n = int(L // step)
        for i in range(n):
            t = (i + 0.5) / n
            q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for side in (1, -1):
                h = (k * 7 + i * 13 + (side > 0) * 5) % 3
                w, hh = (12, 10) if h == 0 else (14, 11) if h == 1 else (10, 12)
                off = HALF_WIDTH[e["kind"]] + 3 + abs(nx) * w / 2 + abs(ny) * hh / 2
                c = (q[0] + nx * side * off, q[1] + ny * side * off)
                if ok(c, w, hh, extra=2):
                    placed.append((c, w, hh))
                    fillers.append((c, w, hh))
    return result, fillers


# Where scenery houses go: (centre, (radius, spacing along the street))
DISTRICTS = [
    ((710, 430), (150, 16)),        # old town
    ((500, 430), (130, 20)),        # Central Station
    ((580, 620), (120, 22)),        # University
    ((520, 790), (130, 24)),        # South Park
    ((900, 420), (90, 22)),         # Harbour
    ((290, 430), (110, 30)),        # Old Mill
    ((400, 250), (110, 32)),        # Lakeside
    ((100, 430), (100, 40)),        # Westhill
    ((880, 780), (90, 36)),         # Beach
    ((500, 90), (110, 36)),         # Forest Edge
    ((170, 140), (90, 40)),         # Mountain Gate
    ((130, 790), (100, 26)),        # Meadowbrook
]


_LAYOUT = None


def layout(plan):
    """Everything about the map that never changes, worked out once.

    plan: dict(places=[(name, kind, (x, y) planned, (w, h))], stops={name: (x, y)},
               lines={number: [stop names]})"""
    global _LAYOUT
    if _LAYOUT is not None:
        return _LAYOUT
    net, bridges = build_network()
    stops = plan["stops"]
    nature = [(p[2], p[3]) for p in plan["places"] if p[1] == "nature"]
    labels = []
    for name, (x, y) in stops.items():
        labels.append(((x, y), (22, 22)))
        labels.append(((x, y + 20), (len(name) * 7.5 + 8, 16)))
    order = sorted((i for i, p in enumerate(plan["places"]) if p[1] != "nature"),
                   key=lambda i: (-plan["places"][i][3][0] * plan["places"][i][3][1], i))
    pos, fillers = place_buildings(net, [(i, plan["places"][i][2], plan["places"][i][3])
                                         for i in order], stops, nature, labels)
    # Doors: where each place meets its street (nature: the nearest path or road)
    doors, street = {}, {}
    for i, (name, kind, want, size) in enumerate(plan["places"]):
        if kind == "nature":
            c = want
            d, k, t = net.nearest_edge(c, WALK_KINDS)
        else:
            c, k = pos[i]
            e = net.edges[k] if k is not None else None
            if e is None or not e["alive"]:
                d, k, t = net.nearest_edge(c, DRIVE_KINDS)
            else:
                d, t = point_seg(c, net.nodes[e["a"]], net.nodes[e["b"]])
        e = net.edges[k]
        a, b = net.nodes[e["a"]], net.nodes[e["b"]]
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        street[i] = e["name"]
        doors[i] = net.split(k, p)
        if kind != "nature":
            pass
    stop_nodes = {name: net.node(p) for name, p in stops.items()}
    # Bus routes: along each line's roads, stop to stop
    line_geom = {}
    for number, names in plan["lines"].items():
        geoms = []
        for s1, s2 in zip(names, names[1:]):
            D, P = net.shortest(stop_nodes[s1], DRIVE_KINDS, allowed=LINE_ROADS[number])
            pts = net.path_points(P, stop_nodes[s1], stop_nodes[s2])
            assert pts is not None, f"no road for line {number} from {s1} to {s2}"
            geoms.append(pts)
        line_geom[number] = geoms
    # Where to write street names: the longest straight piece of each road
    name_spots = {}
    for name, kind, pts in ROADS:
        for a, b in zip(pts, pts[1:]):
            L = dist(a, b)
            if L > name_spots.get(name, (0,))[0]:
                name_spots[name] = (L, a, b, kind)
    _LAYOUT = dict(net=net, bridges=bridges, positions={i: pos[i][0] for i in pos},
                   doors=doors, street=street, stop_nodes=stop_nodes, line_geom=line_geom,
                   name_spots=name_spots, paths={}, fillers=fillers)
    return _LAYOUT
