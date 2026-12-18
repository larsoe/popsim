"""
town.py - The map: neighbourhoods, places, bus lines and route planning.

The town has 11 bus stops on 3 lines. Four stops are served by two lines
(Lakeside, Central Station, Market Square, Harbour), so people can transfer.
Each stop is the centre of a neighbourhood with homes, workplaces, shops,
cafés and/or nature.

    Line 1 (red)    Westhill - Old Mill - Central Station - Market Square - Harbour
    Line 2 (blue)   Forest Edge - Lakeside - Central Station - University - South Park
    Line 3 (green)  Mountain Gate - Lakeside - Market Square - Harbour - Beach

Coordinates are pixels on a 1050 x 900 map (1 px is about 10 m).
Roads, footpaths, bridges and where the buildings stand are in streets.py:
buses drive along their roads, people walk along streets and paths, and
every building faces a street (its "door" is where people come and go).
Time moves in 10-minute ticks. Buses drive at a constant speed along the
road (BUS_SPEED px per tick, about 24 km/h) and stop for a minute at each
stop, so long stretches take longer than short ones. A person walks about
100 px (1 km) per tick.
"""

import heapq
import math
from dataclasses import dataclass, field

import streets

from gametime import TICKS_PER_HOUR

MAP_W, MAP_H = 1050, 900
WALK_PX_PER_TICK = 100
BUS_SPEED = 400               # px per tick while driving (4 km per 10 min)
BUS_DWELL = 0.1               # ticks spent at each stop (1 minute)
TRANSFER_PENALTY = 1.5        # ticks: expected wait when changing lines
BUS_FIRST, BUS_LAST = 33, 141  # ticks of day: first departure 05:30, last 23:30
BUS_EVERY = 2                  # (no longer used: buses now run when there are drivers)

# Bus service. Every bus needs a driver, and all buses start and end at the
# Bus Depot by Central Station. Line 3 doesn't pass Central Station: its
# buses drive there and back "not in service".
#
# The timetable: buses leave each end of every line at fixed times, every
# 30 minutes, every 20 minutes at weekday rush hours (07-09, 15-18), and
# every 20 minutes on lines 1 and 3 when the weekend boat leaves (Friday)
# and comes back (Sunday), so they connect with it at the Harbour. Friday
# and Saturday nights have late buses. A bus that is
# early waits at the stop until its time; at the end of the line it waits
# for its next departure. (Late buses: Saturday and Sunday 00:30, 01:30, 02:30.)
RUSH = ((7 * 6, 9 * 6), (15 * 6, 18 * 6))      # 07-09 and 15-18 (weekdays)
BOAT_BUSES = {4: (15 * 6, 18 * 6), 6: (17 * 6, 20 * 6)}   # Fri, Sun: lines 1 and 3 every 20 min
SERVICE = (30, 138)                             # departures from the ends 05:00-23:00
LATE = {5: [3, 9, 15], 6: [3, 9, 15]}          # late buses after Friday and Saturday: 00:30 01:30 02:30
DEPOT_STOP = "Central Station"
BUS_LAYOVER = 0.3                               # ticks a bus rests at the end of the line
SLACK = 1.1                                     # the timetable allows 10% extra driving time
BOARDING = 0.0                                   # (extra time per stop for people getting on and off)


def is_rush(tod, weekday=0):
    return weekday < 5 and any(a <= tod < b for a, b in RUSH)


FULL_SERVICE = (3, 2)          # (normal, busy) ticks between departures: every 30 and 20 minutes


def headway(line_number, tod, weekday, service=FULL_SERVICE, extra=()):
    """Ticks between departures. `service` is the day's (normal, busy) gaps:
    with too few drivers the depot runs a thinner timetable (see World).
    `extra`: busy windows on special days (festivals, the national day)."""
    normal, busy = service
    if is_rush(tod, weekday) or any(a <= tod < b for a, b in extra):
        return busy
    if weekday in BOAT_BUSES and line_number in (1, 3):
        a, b = BOAT_BUSES[weekday]
        if a <= tod < b:
            return busy
    return normal
DEFAULT_WALK_LIMIT = 2         # ticks: most people walk at most ~20 minutes...
BUS_SLACK = 3                  # ...and accept a bus trip up to 30 min slower than walking

# Daylight per season (hours), used for "Day" and "Night" activities
DAYLIGHT = {"Spring": (6, 20), "Summer": (5, 22), "Fall": (7, 19), "Winter": (9, 16)}

# ---- Opening hours: (open hour, close hour, open weekdays 0=Mon..6=Sun) -----
ALL_WEEK = frozenset(range(7))
MON_SAT = frozenset(range(6))
MON_FRI = frozenset(range(5))
OPENING = {
    "grocery":     (7, 22, ALL_WEEK),
    "bookshop":    (9, 20, MON_SAT),
    "record_shop": (9, 20, MON_SAT),
    "game_shop":   (10, 22, ALL_WEEK),   # shop + game café
    "sports_shop": (9, 20, MON_SAT),
    "cafe":        (7, 22, ALL_WEEK),
    "bar":         (17, 24, ALL_WEEK),
    "cinema":      (16, 24, ALL_WEEK),
    "library":     (10, 18, MON_SAT),
    "bank":        (9, 16, MON_SAT),
    "depot":       (0, 24, ALL_WEEK),
    "housing":     (9, 16, MON_FRI),
    "hotel":       (0, 24, ALL_WEEK),
    "quay":        (16, 19, frozenset({4, 6})),
    "university":  (8, 18, MON_FRI),
    "stadium":     (8, 22, ALL_WEEK),
    "worship":     (7, 22, ALL_WEEK),
    "restaurant":  (11, 23, ALL_WEEK),
    "garden":      (9, 18, ALL_WEEK),
    "petshop":     (9, 18, MON_SAT),
    "vet":         (8, 17, MON_FRI),
    "gym":         (6, 22, ALL_WEEK),
    "community":   (9, 22, ALL_WEEK),
    "photoshop":   (9, 18, MON_SAT),
    "campsite":    (0, 24, ALL_WEEK),
    "kindergarten": (7, 17, MON_FRI),
    "builders":    (7, 17, MON_SAT),
    "construction": (7, 16, MON_FRI),
    "workshop":    (8, 17, MON_SAT),
    "cemetery":    (7, 21, ALL_WEEK),
}

# Public holidays (total days, filled in by the events calendar): these places
# are shut and their staff have the day off
HOLIDAYS = set()
HOLIDAY_SHUT = {"office", "townhall", "factory", "harbour", "university", "school", "grocery",
                "bookshop", "record_shop", "sports_shop", "bank", "housing", "library"}

# Place kinds and how they are drawn/described
PLACE_INFO = {
    # kind:        (label,              colour)
    "home":        ("Homes",            (196, 170, 140)),
    "office":      ("Offices",          (120, 140, 170)),
    "townhall":    ("Town hall",        (120, 140, 170)),
    "factory":     ("Factory",          (130, 120, 115)),
    "harbour":     ("Harbour works",    (110, 130, 150)),
    "university":  ("University",       (150, 120, 170)),
    "clinic":      ("Health centre",    (210, 120, 120)),
    "school":      ("School",           (200, 170, 90)),
    "grocery":     ("Grocery",          (230, 200, 80)),
    "bookshop":    ("Bookshop",         (230, 170, 90)),
    "record_shop": ("Record shop",      (230, 150, 110)),
    "game_shop":   ("Game shop & café", (220, 130, 150)),
    "sports_shop": ("Sports shop",      (200, 190, 90)),
    "cafe":        ("Café",             (220, 120, 170)),
    "bar":         ("Bar",              (180, 90, 140)),
    "cinema":      ("Cinema",           (140, 100, 190)),
    "library":     ("Library",          (160, 130, 200)),
    "bank":        ("Bank",             (90, 150, 130)),
    "depot":       ("Bus depot",        (120, 130, 150)),
    "housing":     ("Landlord",         (150, 140, 110)),
    "hotel":       ("Hotel",            (110, 150, 190)),
    "quay":        ("Ferry quay",       (150, 120, 90)),
    "stadium":     ("Ballpark",         (120, 160, 110)),
    "worship":     ("House of worship", (225, 215, 190)),
    "restaurant":  ("Restaurant",       (230, 140, 110)),
    "garden":      ("Garden centre",    (130, 190, 110)),
    "petshop":     ("Pet shop",         (210, 170, 120)),
    "vet":         ("Vet",              (170, 210, 220)),
    "gym":         ("Fitness centre",   (240, 120, 80)),
    "community":   ("Community centre", (200, 180, 230)),
    "photoshop":   ("Photo shop",       (150, 150, 170)),
    "campsite":    ("Campsite",         (150, 170, 100)),
    "nature":      ("Nature",           (110, 170, 110)),
    "kindergarten": ("Kindergarten",    (240, 190, 120)),
    "builders":    ("Builders' merchant", (170, 140, 100)),
    "construction": ("Contractor",      (150, 130, 110)),
    "workshop":    ("Workshop",         (238, 135, 40)),
    "site":        ("Building site",    (232, 192, 60)),
    "cemetery":    ("Cemetery",         (160, 175, 160)),
}


@dataclass(eq=False)
class Place:
    id: int
    name: str
    kind: str
    x: float
    y: float
    stop: str                         # neighbourhood (nearest stop)
    capacity: int = 0                 # homes: households; workplaces: jobs
    setting: str = ""                 # nature: Forest, Lake, Sea, ...
    size: tuple = (26, 18)            # drawing size
    closed: bool = False              # a business that has shut down

    @property
    def pos(self):
        return (self.x, self.y)

    def is_open(self, t):
        """Open for visitors at GameTime t?"""
        if self.closed or (self.kind in HOLIDAY_SHUT and t.total_days in HOLIDAYS):
            return False
        if self.kind not in OPENING:
            return True
        o, c, days = OPENING[self.kind]
        return t.weekday_index in days and o <= t.hour < c

    def open_hours(self, weekday, day=None):
        if self.closed or (day is not None and day in HOLIDAYS and self.kind in HOLIDAY_SHUT):
            return None
        if self.kind not in OPENING:
            return (0, 24)
        o, c, days = OPENING[self.kind]
        return (o, c) if weekday in days else None


@dataclass(eq=False)
class Stop:
    name: str
    x: float
    y: float
    lines: list = field(default_factory=list)

    @property
    def pos(self):
        return (self.x, self.y)


@dataclass(eq=False)
class Line:
    number: int
    name: str
    colour: tuple
    stops: list                       # stop names, in order

    seg: list = field(default_factory=list)   # road length (px) between stop i and i+1
    geom: list = field(default_factory=list)  # road points from stop i to stop i+1

    def index(self, stop):
        return self.stops.index(stop)

    # ---- rings (the first stop is also the last; buses keep going round) ----

    @property
    def ring(self):
        return len(self.stops) > 2 and self.stops[0] == self.stops[-1]

    def indexes(self, stop):
        return [i for i, s in enumerate(self.stops) if s == stop]

    def _steps(self, fr, to, d):
        """Stop-to-stop hops (as (i, j) index pairs) riding from fr to to in direction d."""
        if not self.ring:
            i, j = self.index(fr), self.index(to)
            return [(k, k + d) for k in range(i, j, d)] if (j - i) * d > 0 else None
        n = len(self.stops) - 1
        u, v = self.index(fr), self.index(to)       # (0..n-1)
        hops, k = [], u
        while k != v:
            if d > 0:
                hops.append((k, k + 1))
                k = (k + 1) % n
            else:
                hops.append((k if k > 0 else n, (k if k > 0 else n) - 1))
                k = (k - 1) % n
        return hops

    def ride(self, fr, to, d):
        """Ticks riding from fr to to going way d (None: the bus doesn't go there that way)."""
        hops = self._steps(fr, to, d)
        if not hops:
            return None
        return sum(self.ride_ticks(i, j) for i, j in hops)

    def direction(self, fr, to):
        """Which way a bus should go from fr to to (+1/-1): on a ring, the quicker way round."""
        if not self.ring:
            return 1 if self.index(to) > self.index(fr) else -1
        a, b = self.ride(fr, to, 1), self.ride(fr, to, -1)
        return 1 if a <= b else -1

    def start_index(self, stop, d):
        """Where a stop is on a trip going way d (a ring's first stop: the start of the trip)."""
        if self.ring and stop == self.stops[0]:
            return 0 if d > 0 else len(self.stops) - 1
        return self.index(stop)

    def length(self, i, j):
        """Road length between stop indexes i and j (either direction)."""
        a, b = min(i, j), max(i, j)
        return sum(self.seg[a:b])

    def path(self, i, j):
        """Road points from stop i to the next stop j (j = i + 1 or i - 1)."""
        return self.geom[i] if j == i + 1 else self.geom[j][::-1]

    def offsets(self, d):
        """Ticks from leaving the first stop (in direction d) to each stop, as
        the timetable has it."""
        idx = range(len(self.stops)) if d > 0 else range(len(self.stops) - 1, -1, -1)
        out, t, prev = {}, 0.0, None
        for i in idx:
            if prev is not None:
                t += self.length(prev, i) / BUS_SPEED * SLACK + BUS_DWELL + BOARDING
            out[i] = t
            prev = i
        return out

    def departures(self, weekday, service=FULL_SERVICE, extra=()):
        """{direction: [ticks of day]} when buses leave each end of the line."""
        times, t = [], SERVICE[0]
        while t <= SERVICE[1]:
            times.append(t)
            t += headway(self.number, t, weekday, service, extra)
        times = sorted(set(times + LATE.get(weekday, [])))
        return {1: times, -1: times}

    def ride_ticks(self, i, j):
        """Driving time from stop i to stop j, including the stops on the way."""
        return self.length(i, j) / BUS_SPEED + abs(j - i) * BUS_DWELL


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def walk_ticks(a, b):
    return max(1, math.ceil(dist(a, b) / WALK_PX_PER_TICK))


# ---- The default town -------------------------------------------------------

STOPS = {
    "Westhill": (100, 430), "Old Mill": (290, 430), "Central Station": (500, 430),
    "Market Square": (710, 430), "Harbour": (930, 430),
    "Forest Edge": (500, 90), "Lakeside": (400, 250), "University": (580, 620),
    "South Park": (500, 800), "Mountain Gate": (170, 140), "Beach": (880, 780),
    "Meadowbrook": (130, 790),
}

LINES = [
    (1, "Line 1 (ring)", (220, 70, 60),     # a ring: it starts and ends at Meadowbrook
     ["Meadowbrook", "Westhill", "Old Mill", "Central Station", "Market Square", "Harbour", "Beach",
      "South Park", "Meadowbrook"]),
    (2, "Line 2", (60, 110, 220),
     ["Forest Edge", "Lakeside", "Central Station", "University", "South Park"]),
    (3, "Line 3", (60, 170, 80),
     ["Mountain Gate", "Lakeside", "Market Square", "Harbour", "Beach"]),
]

# (stop, name, kind, dx, dy, capacity, setting, size)
PLACES = [
    # Westhill: countryside
    ("Westhill", "Westhill Farms", "home", -45, -70, 4, "", None),
    ("Westhill", "Westhill Cottages", "home", 35, 75, 5, "", None),
    ("Westhill", "Westhill Shop", "grocery", 50, -55, 3, "", None),
    ("Westhill", "Westhill Fields", "nature", -20, 150, 0, "Countryside", (130, 70)),
    # Old Mill: river and industry
    ("Old Mill", "Mill Row", "home", -55, -70, 6, "", None),
    ("Old Mill", "Riverside Flats", "home", 55, -75, 8, "", None),
    ("Old Mill", "Old Mill Works", "factory", -60, 75, 30, "", (40, 26)),
    ("Old Mill", "Mill River banks", "nature", 75, 105, 0, "River", (60, 30)),
    ("Old Mill", "Millstone Café", "cafe", 70, 35, 3, "", None),
    ("Old Mill", "The Waterwheel", "bar", -85, 10, 2, "", None),
    # Central Station: offices and culture
    ("Central Station", "Station Flats", "home", -70, -80, 10, "", (34, 22)),
    ("Central Station", "Central Offices", "office", 75, -75, 40, "", (38, 28)),
    ("Central Station", "Station Court", "home", -60, 100, 14, "", (32, 20)),
    ("Central Station", "Bio Central", "cinema", 85, 60, 3, "", None),
    ("Central Station", "Pageturner Books", "bookshop", -75, 60, 2, "", None),
    ("Central Station", "Station Café", "cafe", 10, 80, 3, "", None),
    ("Central Station", "Fjord Savings Bank", "bank", 0, -90, 3, "", None),
    ("Central Station", "Bus Depot", "depot", -55, 32, 44, "", (38, 20)),
    ("Westhill", "Westhill Court", "home", 70, 85, 16, "", (36, 24)),
    ("Market Square", "Fjordby Housing", "housing", 40, -70, 2, "", None),
    ("Harbour", "Coast Homes", "housing", -70, 70, 2, "", None),
    ("Harbour", "Harbour Hotel", "hotel", -35, -70, 4, "", (34, 24)),
    ("Harbour", "Ferry Quay", "quay", 40, 50, 5, "", (30, 16)),
    ("Harbour", "Harbour Chapel", "worship", 10, 100, 2, "", (26, 24)),
    ("Harbour", "Harbour Fish House", "restaurant", -95, -40, 5, "", (30, 20)),
    ("Market Square", "Bella Piazza", "restaurant", -85, 60, 5, "", (28, 20)),
    ("Central Station", "Station Diner", "restaurant", 75, 40, 5, "", (28, 18)),
    ("Old Mill", "Millbrook Garden Centre", "garden", 75, 75, 3, "", (42, 26)),
    ("Lakeside", "Paws & Fins", "petshop", -70, 70, 2, "", None),
    ("South Park", "Fjord Vet Clinic", "vet", -120, -40, 3, "", (30, 20)),
    ("Central Station", "Fjord Fitness", "gym", -100, -60, 5, "Gym", (36, 24)),
    ("Market Square", "Community Centre", "community", 70, -60, 1, "", (38, 24)),
    ("Market Square", "Snapshot Photo", "photoshop", -40, -95, 2, "", None),
    ("Forest Edge", "Lantern Hall", "worship", 60, 70, 2, "", (30, 22)),
    # Market Square: shops and town life
    ("Market Square", "Market Lofts", "home", 5, -100, 8, "", (32, 20)),
    ("Market Square", "Market Court", "home", 90, 90, 10, "", (30, 20)),
    ("Market Square", "Town Hall", "townhall", -70, -60, 8, "", (32, 22)),
    ("Market Square", "Market Grocer", "grocery", 75, -55, 4, "", None),
    ("Market Square", "Vinyl Vault", "record_shop", 95, 10, 2, "", None),
    ("Market Square", "Dice & Meeples", "game_shop", 60, 75, 3, "", None),
    ("Market Square", "Trail & Tackle", "sports_shop", -10, 95, 2, "", None),
    ("Market Square", "The Square Pub", "bar", -80, 60, 3, "", None),
    ("Market Square", "Town Library", "library", -95, 5, 2, "", None),
    ("Market Square", "Town Square", "nature", 25, 25, 0, "Town", (34, 24)),
    # Harbour: sea and work
    ("Harbour", "Harbour Flats", "home", -60, -80, 8, "", (32, 20)),
    ("Harbour", "Pier Houses", "home", 45, -90, 4, "", None),
    ("Harbour", "Harbour View", "home", -20, -110, 12, "", (32, 20)),
    ("Harbour", "Harbour Works", "harbour", -50, 80, 26, "", (36, 26)),
    ("Harbour", "Harbour Waters", "nature", 75, 50, 0, "Sea", (50, 60)),
    ("Harbour", "Dockside Café", "cafe", -80, 10, 3, "", None),
    # Forest Edge
    ("Forest Edge", "Pine Houses", "home", -80, 15, 5, "", None),
    ("Forest Edge", "Edge Cottages", "home", 80, 25, 4, "", None),
    ("Forest Edge", "Forest Lodges", "home", -95, 40, 6, "", None),
    ("Forest Edge", "Old Forest", "nature", 10, -50, 0, "Forest", (150, 50)),
    # Lakeside
    ("Lakeside", "Lakeside Villas", "home", -85, 45, 5, "", None),
    ("Lakeside", "Shore Flats", "home", 90, -10, 6, "", None),
    ("Lakeside", "Lakeview Flats", "home", 110, 40, 10, "", (30, 20)),
    ("Lakeside", "Mirror Lake", "nature", -70, -60, 0, "Lake", (90, 50)),
    ("Lakeside", "Lake Kiosk", "cafe", 45, 55, 2, "", None),
    # Mountain Gate
    ("Mountain Gate", "Gate Cottages", "home", 65, 60, 4, "", None),
    ("Mountain Gate", "Gray Peaks", "nature", -55, -65, 0, "Mountain", (100, 60)),
    # University
    ("University", "University", "university", 75, -25, 14, "", (40, 28)),
    ("University", "University Ballpark", "stadium", 200, -15, 3, "Baseball", (72, 50)),
    ("University", "Student Housing", "home", -80, -30, 8, "", (32, 20)),
    ("University", "Campus Flats", "home", -65, 60, 6, "", None),
    ("University", "Campus Café", "cafe", 30, 70, 3, "", None),
    ("University", "Health Centre", "clinic", 110, 55, 12, "", (32, 22)),
    # South Park
    ("South Park", "Parkview Flats", "home", -95, -25, 8, "", (32, 20)),
    ("South Park", "Elm Street Houses", "home", 95, -40, 5, "", None),
    ("South Park", "South Park", "nature", -15, -75, 0, "Park", (90, 40)),
    ("South Park", "South School", "school", 85, 35, 10, "", (32, 22)),
    ("South Park", "Elm Court", "home", 150, -60, 10, "", (30, 20)),
    ("South Park", "Parkside Campsite", "campsite", -35, 65, 1, "", (54, 28)),
    ("South Park", "Park Grocer", "grocery", -85, 40, 3, "", None),
    # Beach
    ("Beach", "Beach Houses", "home", -75, -45, 4, "", None),
    ("Beach", "Sandvik Beach", "nature", 55, 40, 0, "Sea", (70, 40)),
    ("Beach", "Beach Kiosk", "cafe", -45, 60, 2, "", None),
    # Meadowbrook: the new neighbourhood west of the river
    ("Meadowbrook", "Meadow Terraces", "home", -60, -20, 18, "", (34, 22)),
    ("Meadowbrook", "Brook Houses", "home", 55, 20, 10, "", None),
    ("Meadowbrook", "Orchard Flats", "home", -20, 70, 16, "", (32, 22)),
    ("Meadowbrook", "Willow Row", "home", 40, -70, 10, "", None),
    ("Meadowbrook", "Meadow Grocer", "grocery", -80, 40, 4, "", None),
    ("Meadowbrook", "Brook Café", "cafe", 50, 60, 3, "", None),
    # More homes for a town of 400
    ("Meadowbrook", "Meadow Court", "home", -95, -60, 14, "", (32, 22)),
    ("Meadowbrook", "Brookside Houses", "home", 90, -25, 8, "", None),
    ("Westhill", "Hillside Houses", "home", -85, 25, 8, "", None),
    ("Old Mill", "Millpond Flats", "home", -55, 110, 12, "", (32, 20)),
    ("Central Station", "Railway Flats", "home", 95, 60, 14, "", (32, 22)),
    ("Lakeside", "Birch Houses", "home", -60, -70, 8, "", None),
    ("Harbour", "Dock Lofts", "home", 60, 55, 10, "", (30, 20)),
    ("University", "Campus Court", "home", 80, 55, 12, "", (32, 20)),
    ("Forest Edge", "Fern Cottages", "home", 20, 70, 6, "", None),
    ("Beach", "Dune Houses", "home", -95, 20, 6, "", None),
    # Families: a kindergarten, and the cemetery (with its chapel) on the hill
    ("Lakeside", "Little Fjord Kindergarten", "kindergarten", 70, -60, 4, "", (32, 22)),
    ("Forest Edge", "Hilltop Cemetery", "cemetery", -35, -100, 0, "", (60, 36)),
    # Building: materials, and a contractor
    ("Old Mill", "Millbrook Timber & Tools", "builders", 70, 70, 3, "", (34, 22)),
    ("Old Mill", "Fjordbuild Contractors", "construction", 85, -40, 6, "", (30, 20)),
]


def town_plan():
    """Where everything was planned to be (streets.py moves buildings onto streets)."""
    return dict(places=[(name, kind, (STOPS[stop][0] + dx, STOPS[stop][1] + dy), size or (26, 18))
                        for stop, name, kind, dx, dy, cap, setting, size in PLACES],
                stops=STOPS, lines={n: stops for n, _, _, stops in LINES})


class Town:
    def __init__(self):
        L = streets.layout(town_plan())
        self.layout = L
        self.net = L["net"]
        self.stops = {n: Stop(n, x, y) for n, (x, y) in STOPS.items()}
        for s in self.stops.values():
            s.node = L["stop_nodes"][s.name]
        self.lines = [Line(n, name, col, stops) for n, name, col, stops in LINES]
        for line in self.lines:
            for s in line.stops:
                if line.number not in self.stops[s].lines:
                    self.stops[s].lines.append(line.number)
            line.geom = L["line_geom"][line.number]
            line.seg = [streets.polyline_length(g) for g in line.geom]
        self.places = []
        for i, (stop, name, kind, dx, dy, cap, setting, size) in enumerate(PLACES):
            sx, sy = STOPS[stop]
            x, y = L["positions"].get(i, (sx + dx, sy + dy))
            self.places.append(Place(i, name, kind, x, y, stop, cap, setting, size or (26, 18)))
            self.places[-1].orig_name = name          # names can change when a business reopens
            self.places[-1].node = L["doors"][i]      # the door, on the street
            self.places[-1].street = L["street"][i]
        self.by_kind = {}
        for p in self.places:
            self.by_kind.setdefault(p.kind, []).append(p)
        self.settings = {}
        for p in self.places:
            if p.setting:
                self.settings.setdefault(p.setting, []).append(p)
        self._route_cache = {}
        self.expected_wait = 1.0      # ticks people expect to wait for a bus (updated by the world)

    def line(self, number):
        return self.lines[number - 1]

    # ---- streets ----

    def key_node(self, key):
        """Graph node of ("place", id) or ("stop", name)."""
        kind, v = key
        return self.places[v].node if kind == "place" else self.stops[v].node

    def door(self, place):
        return self.net.nodes[place.node]

    def _sp(self, src, kinds):
        cache = self.layout.setdefault("sp", {})
        k = (src, kinds is streets.DRIVE_KINDS)
        if k not in cache:
            cache[k] = self.net.shortest(src, kinds)
        return cache[k]

    def walk_length(self, a, b):
        """Walking distance (px) along streets and paths between two keys."""
        na, nb = self.key_node(a), self.key_node(b)
        if na == nb:
            return 0.0
        D, _ = self._sp(na, streets.WALK_KINDS)
        return D.get(nb, dist(self.net.nodes[na], self.net.nodes[nb]) * 3)

    def walk_points(self, a, b):
        """Points along the way from key a's door to key b's door."""
        na, nb = self.key_node(a), self.key_node(b)
        cache = self.layout["paths"]
        if (na, nb) not in cache:
            _, P = self._sp(na, streets.WALK_KINDS)
            cache[(na, nb)] = self.net.path_points(P, na, nb) or [self.net.nodes[na], self.net.nodes[nb]]
        return list(cache[(na, nb)])

    def drive_points(self, na, nb):
        """Road points a bus drives between two graph nodes (main roads and streets)."""
        _, P = self._sp(na, streets.DRIVE_KINDS)
        return self.net.path_points(P, na, nb) or [self.net.nodes[na], self.net.nodes[nb]]

    # ---- the timetable ----

    def timetable(self, line, weekday, service=None):
        """(departures {dir: [ticks]}, offsets {dir: {stop index: ticks}}).
        service: (normal, busy) gaps; default: what the depot runs today."""
        service = service or getattr(self, "service", {}).get(line.number, FULL_SERVICE)
        extra = tuple(getattr(self, "extra", {}).get(weekday, ()))
        key = (line.number, weekday, service, extra)
        cache = self.__dict__.setdefault("_tt", {})
        if key not in cache:
            cache[key] = (line.departures(weekday, service, extra), {1: line.offsets(1), -1: line.offsets(-1)})
        return cache[key]

    def buses_needed(self, line, gap):
        """Buses to run a line with departures every `gap` ticks from each end."""
        round_trip = 2 * max(line.offsets(1).values()) + 2 * BUS_LAYOVER
        return max(1, math.ceil(round_trip / gap - 0.05))

    def catch_time(self, origin, dest, arrive_by, weekday, walk_limit=DEFAULT_WALK_LIMIT):
        """When to leave `origin` to reach `dest` by tick `arrive_by`, catching
        buses by the timetable. Returns a tick of day."""
        if origin is dest:
            return arrive_by
        legs, total = self.plan_trip(origin, dest, walk_limit=walk_limit)
        buses = [leg for leg in legs if leg[0] == "bus"]
        if not buses:
            return max(0, arrive_by - total - 1)
        t = arrive_by - 0.5 - legs[-1][2]                  # be at the last stop by then
        for _, ln, fr, to in reversed(buses):
            line = self.line(ln)
            d = line.direction(fr, to)
            i1 = line.start_index(fr, d)
            deps, off = self.timetable(line, weekday)
            ride = line.ride(fr, to, d) * SLACK + (BUS_LAYOVER if line.ring and i1 + d * len(
                line._steps(fr, to, d)) not in range(len(line.stops)) else 0)
            fits = [dep for dep in deps[d] if dep + off[d][i1] + ride <= t]
            if not fits:
                return max(0, arrive_by - total - 1)
            dep = max(fits)
            t = dep + off[d][i1] - 0.3                     # at the stop a few minutes early
        return max(0, math.floor(t - legs[0][2]))

    def walk_time(self, a, b):
        return max(1, math.ceil(self.walk_length(a, b) / WALK_PX_PER_TICK))

    def nearest(self, kind, pos, setting=None):
        cands = self.settings.get(setting, []) if setting else self.by_kind.get(kind, [])
        return min(cands, key=lambda p: dist(p.pos, pos)) if cands else None

    # ---- routing ----

    def bus_route(self, a, b):
        """Fewest-ticks bus route between two stops.
        Returns [(line_number, from_stop, to_stop), ...] and its cost in ticks
        (riding 1 tick per stop, plus TRANSFER_PENALTY per change)."""
        if a == b:
            return [], 0
        key = (a, b)
        if key in self._route_cache:
            return self._route_cache[key]
        # Dijkstra over (stop, line)
        start = [(0, a, None, [])]
        best = {}
        heap = list(start)
        result = None
        while heap:
            cost, stop, line, path = heapq.heappop(heap)
            if stop == b:
                result = (path, cost)
                break
            if best.get((stop, line), 99) <= cost:
                continue
            best[(stop, line)] = cost
            for ln in self.stops[stop].lines:
                L = self.line(ln)
                change = 0 if (line is None or line == ln) else TRANSFER_PENALTY
                for i, j in ((i, j) for i in L.indexes(stop) for j in (i - 1, i + 1)):
                    if 0 <= j < len(L.stops):
                        nxt = L.stops[j]
                        if path and path[-1][0] == ln:
                            new_path = path[:-1] + [(ln, path[-1][1], nxt)]
                        else:
                            new_path = path + [(ln, stop, nxt)]
                        ride = L.ride_ticks(i, j)
                        heapq.heappush(heap, (cost + ride + change, nxt, ln, new_path))
        self._route_cache[key] = result
        return result

    def plan_trip(self, origin, dest, bus_running=True, walk_limit=DEFAULT_WALK_LIMIT):
        """Legs to get from a place to a place, along the streets.
        Legs: ("walk", to_key, ticks) | ("bus", line, from_stop, to_stop), where
        a key is ("place", id) or ("stop", name).

        People walk short trips. If walking would take longer than their
        walk_limit, they take the bus, even when it is a little slower door
        to door (up to BUS_SLACK ticks), because a long walk is tiring."""
        ok, dk = ("place", origin.id), ("place", dest.id)
        walk_all = self.walk_time(ok, dk)
        if origin.stop == dest.stop or not bus_running:
            return [("walk", dk, walk_all)], walk_all
        route, cost = self.bus_route(origin.stop, dest.stop)
        to_stop = self.walk_time(ok, ("stop", origin.stop))
        from_stop = self.walk_time(("stop", dest.stop), dk)
        # a wait at every stop where they get on (changing lines means waiting again)
        bus_total = math.ceil(to_stop + self.expected_wait * len(route) + cost + from_stop)
        prefer_bus = walk_all > walk_limit and bus_total <= walk_all + BUS_SLACK
        if not prefer_bus and walk_all <= bus_total:
            return [("walk", dk, walk_all)], walk_all
        legs = [("walk", ("stop", origin.stop), to_stop)]
        for ln, fr, to in route:
            legs.append(("bus", ln, fr, to))
        legs.append(("walk", dk, from_stop))
        return legs, bus_total

    def travel_estimate(self, a, b, walk_limit=DEFAULT_WALK_LIMIT):
        """Rough ticks between two places (for planning)."""
        if a is b:
            return 0
        _, t = self.plan_trip(a, b, walk_limit=walk_limit)
        return t


def bus_running(t):
    return BUS_FIRST <= t.tick_of_day <= BUS_LAST + 6


def daylight(t):
    return DAYLIGHT[t.season]


if __name__ == "__main__":
    town = Town()
    print(f"{len(town.stops)} stops, {len(town.places)} places")
    for s in town.stops.values():
        print(f"  {s.name:16s} lines {s.lines}")
    from collections import Counter
    print(Counter(p.kind for p in town.places))
    print("homes for", sum(p.capacity for p in town.places if p.kind == "home"), "households")
    home = next(p for p in town.places if p.name == "Westhill Farms")
    beach = next(p for p in town.places if p.name == "Sandvik Beach")
    print(town.plan_trip(home, beach))
