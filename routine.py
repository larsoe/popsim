"""
routine.py - Households, jobs and daily schedules.

Setting up the town's people:
  - Households: singles, couples and flatmates share a home. Partners start
    out close; flatmates start friendly.
  - Roles: workers, students (mostly young), retirees (67+) and some
    unemployed. Jobs come from the town's workplaces, with shifts: offices
    9-5 on weekdays, cafés/shops/bars/cinema/health centre on a rota that
    includes evenings and weekends.
  - Everyone has a chronotype (early bird / night owl) and favourite places
    (their café, their bar, their grocery), so regulars meet regularly.

Each morning (00:00) everyone gets a plan for the day: a list of blocks that
covers the whole day. Sleep, morning at home, work or lectures, and free
time filled from their tastes: hobbies, café, bar, cinema, shops, library,
game night, a walk in the park, or reading/watching/listening at home.
Groceries are bought every few days. Eating and drinking are assumed to
happen at home and at work.
"""

import math
import random
from dataclasses import dataclass, field

from gametime import TICKS_PER_HOUR, TICKS_PER_DAY
from people import clamp
from town import OPENING, ALL_WEEK, MON_SAT, MON_FRI, daylight, dist
from economy import PRICE, spending_factor

H = TICKS_PER_HOUR            # 6 ticks per hour

# ---- Jobs ---------------------------------------------------------------------

# workplace kind: (job title, shifts [(start h, end h)], days "weekdays"|"rota6"|"rota7")
JOB_TYPES = {
    "office":      ("office worker",      [(8, 16)],           "weekdays"),
    "townhall":    ("civil servant",      [(8, 16)],           "weekdays"),
    "factory":     ("factory worker",     [(6, 14), (14, 22)], "weekdays"),
    "harbour":     ("dock worker",        [(6, 14)],           "weekdays"),
    "university":  ("lecturer",           [(9, 17)],           "weekdays"),
    "clinic":      ("nurse",              [(7, 15), (15, 23)], "rota7"),
    "school":      ("teacher",            [(8, 15)],           "weekdays"),
    "kindergarten": ("kindergarten teacher", [(7, 15), (9, 17)], "weekdays"),
    "builders":    ("builders' merchant assistant", [(7, 15), (9, 17)], "rota6"),
    "construction": ("builder",           [(7, 15)],           "weekdays"),
    "workshop":    ("craftsperson",       [(8, 16)],           "rota6"),
    "grocery":     ("shop assistant",     [(7, 15), (14, 22)], "rota7"),
    "bookshop":    ("bookseller",         [(9, 17), (12, 20)], "rota6"),
    "record_shop": ("record store clerk", [(9, 17), (12, 20)], "rota6"),
    "game_shop":   ("game café host",     [(10, 18), (14, 22)], "rota7"),
    "sports_shop": ("sports shop clerk",  [(9, 17), (12, 20)], "rota6"),
    "cafe":        ("barista",            [(7, 15), (14, 22)], "rota7"),
    "bar":         ("bartender",          [(17, 24)],          "rota7"),
    "cinema":      ("cinema host",        [(16, 24)],          "rota7"),
    "library":     ("librarian",          [(10, 18)],          "rota6"),
    "bank":        ("bank clerk",         [(9, 16)],           "rota6"),
    "housing":     ("property manager",   [(9, 16)],           "weekdays"),
    "hotel":       ("receptionist",       [(7, 15), (15, 23)], "rota"),
    "quay":        ("boat crew",          [(16, 18)],          "friday"),
    "depot":       ("bus driver",         [(5, 14), (13.5, 24)], "rota"),
    "stadium":     ("groundskeeper",      [(8, 16)],           "rota6"),
    "campsite":    ("campsite warden",    [(9, 18)],           "every"),
    "worship":     ("priest",             [(8, 16)],           "every"),   # (see make_job)
    "restaurant":  ("waiter",             [(11, 17), (17, 23)], "rota7"),  # (and cooks: see make_job)
    "garden":      ("garden centre assistant", [(9, 18)],      "rota7"),
    "petshop":     ("pet shop assistant", [(9, 18)],           "rota6"),
    "vet":         ("vet",                [(8, 17)],           "weekdays"),
    "gym":         ("fitness instructor", [(6, 14), (14, 22)], "rota7"),
    "community":   ("caretaker",          [(14, 22)],          "rota7"),
    "photoshop":   ("photo shop assistant", [(9, 18)],         "rota6"),
}
# Bus drivers: early and late shifts, and every fifth a rush-hour driver
# with a split shift (morning and afternoon rush)
RUSH_DRIVER = ("rush-hour driver", (6.5, 9.5), (14.5, 18.5))
# The depot's 36 driver jobs: 12 early (E), 12 late (L), 7 rush-hour (R), 5 night (N)
DEPOT_SHIFTS = "ELELR" * 6 + "ELELELEL" + "R" + "NNNNN"     # (the ring line needs more drivers)


@dataclass
class Job:
    title: str
    place: object
    start: int                # tick of day
    end: int                  # tick of day (max 143 = 23:50)
    days: frozenset           # weekday indices
    owner: bool = False       # runs the place (can't be fired)
    split: tuple = None       # second part of a split shift (start, end), e.g. rush-hour drivers
    kept_for: int = None      # an empty job kept for someone training for it (person id)

    def hours(self):
        def hm(t):
            return "24:00" if t >= TICKS_PER_DAY - 1 else f"{t // H:02d}:{t % H * 10:02d}"
        h = f"{hm(self.start)}-{hm(self.end)}"
        if self.split:
            h += f" and {hm(self.split[0])}-{hm(self.split[1])}"
        return h


def _rota(open_days, rng, n=5):
    """Pick n working days from the open days, with the days off together."""
    days = sorted(open_days)
    off = len(days) - n
    i = rng.randrange(len(days))
    off_days = {days[(i + k) % len(days)] for k in range(off)}
    return frozenset(d for d in days if d not in off_days)


def make_job(place, rng, i=None):
    """A job at a place (i picks the shift; None = random)."""
    if place.kind not in JOB_TYPES:
        return None
    title, shifts, pattern = JOB_TYPES[place.kind]
    i = rng.randrange(len(DEPOT_SHIFTS) if place.kind == "depot" else len(shifts)) if i is None else i
    if place.kind == "depot":
        # early and late shifts 6 days a week, rush-hour drivers 5, night drivers Sat and Sun
        kind = DEPOT_SHIFTS[i % len(DEPOT_SHIFTS)]
        if kind == "N":                       # late buses after Friday and Saturday
            return Job("night bus driver", place, 0, round(3.5 * H), frozenset({5, 6}))
        if kind == "R":                       # rush hours are on weekdays
            title, (s, e), split = RUSH_DRIVER
            return Job(title, place, round(s * H), round(e * H), MON_FRI,
                       split=(round(split[0] * H), round(split[1] * H)))
        s, e = shifts[0 if kind == "E" else 1]
        # the depot staggers days off, so every day has about as many drivers
        off = (i // 2 * 3 + (kind == "L")) % 7
        return Job(title, place, round(s * H), min(round(e * H), TICKS_PER_DAY - 1),
                   frozenset(d for d in ALL_WEEK if d != off))
    if place.kind == "worship":               # the faith's own priests (see religion.py)
        from religion import FAITHS
        spec = next(s for s in FAITHS.values() if s["place"] == place.name)
        title = spec["priest"]
        shifts = [(8, 16)] if spec["weekday"] == 6 else [(12, 21)]
    if place.kind == "restaurant" and i % 2 == 1:
        title = "cook"
    if place.kind == "hotel" and i % 4 >= 2:  # two of the four hotel staff keep the rooms
        title, shifts = "housekeeper", [(8, 15)]
    s, e = shifts[i % len(shifts)]
    if pattern == "friday":                    # the boat's crew: away Friday to Sunday
        days = frozenset({4})
    elif pattern == "weekdays":
        days = MON_FRI
    elif pattern == "every":
        days = ALL_WEEK
    elif pattern == "rota6":
        days = _rota(MON_SAT, rng)
    else:
        days = _rota(ALL_WEEK, rng)
    return Job(title, place, round(s * H), min(round(e * H), TICKS_PER_DAY - 1), days)


def make_jobs(town, rng):
    slots = []
    for place in town.places:
        for i in range(place.capacity if place.kind in JOB_TYPES else 0):
            slots.append(make_job(place, rng, i))
    rng.shuffle(slots)
    # The town makes sure the buses have drivers: those jobs are filled first,
    # early and late shifts in turn, then rush-hour and night drivers
    order, n = {}, {"early": 0, "late": 0}
    for j in slots:
        if j.place.kind == "depot":
            if j.title == "bus driver":
                k = "early" if j.start < 60 else "late"
                order[id(j)] = 2 * n[k] + (k == "late")
                n[k] += 1
            else:
                order[id(j)] = 100 + (j.title == "night bus driver")
    slots.sort(key=lambda j: (j.place.kind != "depot", order.get(id(j), 0)))
    return slots


# ---- A person's life in town ---------------------------------------------------

@dataclass
class Block:
    start: int                # tick of day
    end: int
    kind: str                 # sleep, morning, home, work, study, hobby, cafe, ...
    place: object
    label: str
    depart: int = None        # when to leave for it (default: start)
    data: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.depart is None:
            self.depart = self.start

    def clock(self):
        return f"{self.start // H:02d}:{self.start % H * 10:02d}"


def people_now():
    from people import CLOCK
    return CLOCK["now"]


@dataclass(eq=False)
class Life:
    person: object
    home: object
    household: list
    role: str                 # worker, student, retired, unemployed
    job: Job = None
    chronotype: int = 0       # ticks: negative = early bird
    walk_limit: int = 2       # longest walk (ticks) before they'd rather take the bus
    favourite: dict = field(default_factory=dict)   # place kind -> Place
    food: int = 0             # their share of the household's fridge (portions)
    packed: int = 0           # a packed lunch or dinner they are carrying
    owed: dict = field(default_factory=dict)        # place id -> [kr, job title, Place]: wages to be paid
    pet_love: float = 0.0     # how much they like animals (pets.py)
    pet_food: float = 0.0     # days of pet food at home
    gym: int = None           # day the gym membership is next due (None: not a member)
    shunned: dict = field(default_factory=dict)     # place id -> until day (bad talk about it: gossip.py)
    plants: dict = field(default_factory=dict)      # kind -> [health 0..1] (garden.py)
    green: float = 0.0        # how much they love plants
    watered: int = 0          # day they last watered their plants
    garden_kit: set = field(default_factory=set)    # accessories they have
    grocery_due: int = 0      # days until they need groceries
    plan: list = field(default_factory=list)
    # movement (managed by world.py)
    loc: object = None        # Place, or None while travelling
    pos: tuple = (0, 0)
    prev_pos: tuple = (0, 0)
    legs: list = field(default_factory=list)
    dest: object = None
    walk: list = None         # points still to walk through (None = not walking)
    anchor: tuple = None      # ("place", id) or ("stop", name) they last walked from/to
    trail: list = None        # [(fraction of tick, position)] this tick, for smooth drawing
    t_used: float = 0.0       # part of this tick already spent travelling
    board_t: float = -1.0     # when in this tick they got on the bus (-1 = before)
    waited: int = 0           # ticks spent waiting for buses on this trip
    rode: bool = False        # took a bus on this trip
    driving: object = None    # the bus they are driving (bus drivers)
    relief_for: object = None # the bus they are walking to, to take over (bus drivers)
    visit: object = None      # visitors.Visit for hotel guests
    away: object = None       # boat.Trip while away on the weekend boat
    ambitions: list = field(default_factory=list)   # [ambitions.Ambition]
    achieved: list = field(default_factory=list)    # [(day, text)] goals reached
    arrived_before: int = None  # a driver walking back into the depot: when the shift began
    quals: set = field(default_factory=set)     # "high school", "college", "driver licence"
    course: object = None     # education.Course they are taking
    study_days: int = 0       # lecture days (students)
    news: list = field(default_factory=list)    # [(day, text, +1/-1)] to tell friends
    told: set = field(default_factory=set)      # (listener id, news) already told
    phases: list = None       # what they were doing earlier in this tick (for the viewer)
    standing: float = 0.8     # how the workplace sees them (late too often: fired)
    needs_bank: bool = False  # short of money: will visit the bank to ask for a loan
    wait: tuple = None        # (stop, line, to_stop, since tick)
    bus: object = None
    ride_to: str = None
    activity: Block = None
    arrived: int = 0          # absolute tick of arrival at current place
    busy_until: int = 0       # in a conversation until this absolute tick
    talks_today: int = 0
    played: object = None     # game-night block already played in
    progress: dict = field(default_factory=dict)   # work id -> sessions spent (books)
    low_mood_days: int = 0
    last_social: int = 0      # last tick they had good company
    gone: bool = False        # moved away from town
    diary: list = field(default_factory=list)      # (GameTime, text), newest last
    jitter: tuple = (0.0, 0.0)

    @property
    def name(self):
        return self.person.name

    def describe_role(self):
        if self.role == "visitor" and self.visit is not None:
            what = {"business": "on business", "camper": "camping"}.get(self.visit.kind, "on holiday")
            return f"visitor {what}, staying at {self.home.name}"
        if self.role == "worker" and self.job:
            if self.job.owner:
                return f"owner of {self.job.place.name} ({self.job.hours()})"
            return f"{self.job.title} at {self.job.place.name} ({self.job.hours()})"
        if self.role == "child":
            a = self.person.age(people_now())
            return "baby" if a < 1 else "at kindergarten" if a < 6 else f"at school (year {a - 5})"
        if getattr(self, "leave_until", -1) >= people_now().total_days:
            return f"on parental leave" + (f" from {self.job.place.name}" if self.job else "")
        if self.away is not None and hasattr(self.away, "hospital"):
            return "in hospital"
        return {"student": "student at the University", "retired": "retired",
                "unemployed": "between jobs"}.get(self.role, self.role)

    def block_at(self, tick_of_day):
        """The block the person should be doing (or heading to) now."""
        # The latest block they should have set off for (a long trip can mean
        # leaving before an earlier block, like breakfast, is over)
        current = self.plan[0]
        for b in self.plan:
            if b.depart <= tick_of_day:
                current = b
        return current


# ---- Setting up the population ----------------------------------------------------

def setup_lives(people, town, now, rng):
    """Households, homes, roles, jobs, chronotypes and favourite places."""
    pool = list(people)
    rng.shuffle(pool)
    households = []
    while pool:
        p = pool.pop()
        r = rng.random()
        age = p.age(now)
        match = [x for x in pool if x.sex in p.attraction and p.sex in x.attraction]
        if r < 0.38 and match:                                 # couple (attracted to each other)
            q = min(match, key=lambda x: abs(x.age(now) - age) + rng.uniform(0, 8))
            pool.remove(q)
            households.append(("couple", [p, q]))
        elif r < 0.55 and age < 40 and len(pool) >= 2:         # flatmates
            mates = sorted(pool, key=lambda x: abs(x.age(now) - age) + rng.uniform(0, 6))
            group = [p] + mates[:rng.choice((1, 2))]
            for q in group[1:]:
                pool.remove(q)
            households.append(("flatmates", group))
        else:
            households.append(("single", [p]))

    homes = [pl for pl in town.places if pl.kind == "home" and pl.orig_name != "Westhill Court"]
    free = {h.id: h.capacity for h in homes}
    lives = []
    for kind, members in households:
        avail = [h for h in homes if free[h.id] > 0]
        if not avail:
            # More households than homes: squeeze into the biggest blocks
            avail = sorted(homes, key=lambda h: free[h.id], reverse=True)[:5]
        if kind == "flatmates":
            # students and young flatmates prefer flats near the University
            weights = [3 if "Student" in h.name or "Campus" in h.name else 1 for h in avail]
        else:
            weights = [1] * len(avail)
        home = rng.choices(avail, weights)[0]
        free[home.id] -= 1
        group = []
        for p in members:
            life = Life(person=p, home=home, household=group, role="worker",
                        chronotype=rng.randint(-6, 6),
                        jitter=(rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45)))
            group.append(life)
            lives.append(life)
        # Relationships within the household
        for a in members:
            for b in members:
                if a is b:
                    continue
                r = a.rel(b)
                r.role = "partner" if kind == "couple" else "flatmate"
                r.warmth = rng.uniform(0.6, 0.85) if kind == "couple" else rng.uniform(0.2, 0.45)
                r.meetings = 30 if kind == "couple" else 10

    # Roles and jobs
    slots = make_jobs(town, rng)
    for life in sorted(lives, key=lambda l: rng.random()):
        assign_role(life, now, rng, slots)
    for life in lives:
        init_life(life, town, now, rng)
    return lives, slots


def assign_role(life, now, rng, slots):
    """Retired, student, unemployed or worker (taking a job from slots that
    they are qualified for, see education.py)."""
    from education import initial_quals, qualified, tier
    age = life.person.age(now)
    if age >= 67:
        life.role = "retired"
    elif (age <= 22 and rng.random() < 0.6) or (age <= 29 and rng.random() < 0.12):
        life.role = "student"
        life.study_days = rng.randint(0, 65)
    life.quals = initial_quals(life, now, rng)
    if life.role in ("retired", "student"):
        return
    cands = [j for j in slots if qualified(life, j) and j.kept_for is None]
    if rng.random() < 0.06 or not cands:
        life.role = "unemployed"
        return
    # The bus company hires drivers first; otherwise people go for the
    # better-paid jobs they can get, not too far from home
    cands.sort(key=lambda j: (j.place.kind != "depot", -tier(j) * rng.uniform(0.8, 1.2)))
    job = min(cands[:10], key=lambda j: dist(j.place.pos, life.home.pos) * rng.uniform(0.3, 1.5))
    slots.remove(job)
    life.job = job
    life.role = "worker"


def init_life(life, town, now, rng, favourites_only=False):
    """Walking limit, favourite places, start position."""
    p = life.person
    if not favourites_only:
        limit = 2                                # how far they walk before taking the bus
        if p.age(now) >= 70:
            limit = 1
        elif p.interest("Exercise") > 0.4 or p.attitude["activity"] == "fan":
            limit = 3
        if rng.random() < 0.2:
            limit += rng.choice((-1, 1))
        life.walk_limit = max(1, limit)
    for kind in ("cafe", "bar", "grocery", "restaurant"):   # their regular café, bar, grocery, restaurant and park
        places = [pl for pl in town.by_kind[kind] if not pl.closed] or town.by_kind[kind]
        weights = [1 / (40 + dist(pl.pos, life.home.pos)) for pl in places]
        life.favourite[kind] = rng.choices(places, weights)[0]
    parks = town.settings["Park"] + town.settings["Town"]
    life.favourite["park"] = min(parks, key=lambda pl: dist(pl.pos, life.home.pos))
    if not favourites_only:
        life.grocery_due = rng.randint(0, 3)
        life.loc = life.home
        life.pos = life.prev_pos = life.home.pos


# ---- Daily plan ---------------------------------------------------------------------

ATT_FACTOR = {"fan": 1.0, "casual": 0.4, "indifferent": 0.03, "dislike": 0.0}
SHOP_KIND = {"bookshop": "book", "record_shop": "song", "game_shop": "game", "sports_shop": "activity"}


def world_pets(life):
    """The town's pets (set by the World; None before it exists)."""
    return PETS[0]


PETS = [None]
HEALTH = [None]


class Planner:
    def __init__(self, town, catalog, rng):
        self.town = town
        self.catalog = catalog
        self.rng = rng

    def _fixed_blocks(self, life, date, world):
        """Work/lectures, plans with friends, clubs and town events, without clashes.
        Priority: work > plans > clubs > events."""
        rng, wd = self.rng, date.weekday_index
        cands = []
        if world is not None:
            # The doctor: flu, an injury, or a check-up
            why = world.health.needs_doctor(life, date)
            clinic = self.town.by_kind["clinic"][0]
            if why and wd < 5:
                s = rng.choice((9, 10, 11, 13, 14)) * H
                cands.append((0.8, Block(s, s + 4, "doctor", clinic, f"At {clinic.name} ({why})")))
            if world.health.staying_home(life, date):
                return [b for _, b in cands]      # ill: home all day (apart from the doctor)
            fam = world.family
            fb = fam.funeral_block(life, date)
            if life.role == "child":              # kindergarten or school (not on a funeral day)
                if fb is not None:
                    return [b for _, b in cands] + [fb]
                return sorted([b for _, b in cands] + fam.child_blocks(life, date), key=lambda b: b.start)
            if fb is not None:
                cands.append((-0.5, fb))         # (time off work for a funeral)
            for b in fam.parent_blocks(life, date):
                cands.append((0.2, b))
            if hasattr(world, "plots"):
                for prio, b in world.plots.owner_blocks(life, date):
                    cands.append((prio, b))
        job = life.job if life.role == "worker" else None
        if world is not None and job is not None and (world.family.on_leave(life, date) or (
                life.person.pregnant is not None and life.person.pregnant - date.total_days <= 2)):
            job = None                                # parental leave (or about to give birth)
        if world is not None and world.boat.booked_today(life, date):
            quay = world.boat.quay
            cands.append((-1, Block(17 * H, 18 * H, "boat", quay, "Catching the weekend boat")))
        if life.course is not None and wd in life.course.days:
            c = life.course
            cands.append((1, Block(c.start, c.end, "course", c.place, c.label())))
        from town import HOLIDAYS, HOLIDAY_SHUT
        holiday = date.total_days in HOLIDAYS
        if job is not None and holiday and job.place.kind in HOLIDAY_SHUT:
            job = None                                # a day off
        if job is not None and wd in job.days:
            site = world.plots.job_site(life) if world is not None and hasattr(world, "plots") else None
            if site is not None:                      # (a contractor's builder: on a building site)
                cands.append((0, Block(job.start, job.end, "work", site, f"Building at {site.stop} (builder)")))
            else:
                cands.append((0, Block(job.start, job.end, "work", job.place, f"Working ({job.title})")))
            if job.split:
                cands.append((0, Block(job.split[0], job.split[1], "work", job.place,
                                       f"Working ({job.title})")))
        elif life.role == "student" and wd < 5 and not holiday and rng.random() > 0.1:
            uni = self.town.by_kind["university"][0]
            cands.append((0, Block(9 * H, 15 * H, "study", uni, "Lectures at the University")))
        if world is not None:
            social = world.social
            for a in social.for_life(life, date.total_days):
                kind = a.kind if a.kind != "park" else "park"
                data = dict(a.data, appt=a)
                cands.append((1, Block(a.start, a.end, kind, a.place, a.label_for(life), data=data)))
            for club in social.club_meetings(life, date, world.weather):
                if club.kind == "hobby" and not world.health.can_exercise(life.person):
                    continue
                data = {"club": club, "price": club.price}
                act = club.activity_for(date)
                if act is not None:
                    data["activity"] = act.id
                cands.append((2, Block(club.start, club.end, club.kind, club.place, club.name, data=data)))
            for s, e, park in world.pets.walks(life, date):
                dogs = world.pets.dogs(life)
                cands.append((1.6, Block(s, e, "dogwalk", park, f"Walking {dogs[0].name} in {park.name}"
                                         if dogs else f"Walking the dog in {park.name}")))
            x = world.market.viewing_today(life, date) if hasattr(world, "market") else None
            if x is not None:
                from market import VIEWING
                cands.append((1.7, Block(VIEWING[0], VIEWING[1], "viewing", x.place,
                                         f"Viewing a house in {x.place.name}")))
            for prio, course, label in world.classes.blocks(life, date):
                cands.append((prio, Block(course.start, course.end, "class", course.place, label,
                                          data={"course": course})))
            if world.community.christmas_eve(date) and life.role != "visitor":
                cands.append((0.4, Block(17 * H, 21 * H, "christmas", life.home, "Christmas Eve dinner at home")))
            svc = world.religion.service_today(life, date)
            if svc is not None:
                cands.append((1.8, Block(svc[0], svc[1], "service", svc[2], svc[3])))
            vote = world.politics.votes_today(life, date)
            if vote is not None:
                hall = self.town.by_kind["townhall"][0]
                cands.append((1.4, Block(vote[0], vote[1], "vote", hall, f"Voting at {hall.name}")))
            for prio, kind, s, e, label, data in world.baseball.blocks(life, date):
                cands.append((prio, Block(s, e, kind, world.baseball.ballpark, label, data=data)))
            for ev in social.todays_events(date.total_days):
                if life.person.id in ev.attendees and not ev.cancelled and \
                    not (getattr(ev, "game", None) is not None and world.baseball.plays(life)):
                    cands.append((3, Block(ev.start, ev.end, "event", ev.place,
                                           f"{ev.name} at {ev.place.name}",
                                           data={"event": ev, "price": ev.price})))
        fixed = []
        for _, b in sorted(cands, key=lambda c: (c[0], c[1].start)):
            if all(b.end + 2 <= f.start or f.end + 2 <= b.start for f in fixed):
                fixed.append(b)
            elif world is not None and "appt" in b.data:
                world.missed_appointment(life, b.data["appt"])
        # Off on the weekend boat: nothing else after it today
        if any(b.kind == "boat" for b in fixed):
            fixed = [b for b in fixed if b.kind == "boat" or b.end + 2 <= 17 * H]
        # A visit to the bank: to ask for a loan, or now and then an errand
        if world is not None and (life.needs_bank or rng.random() < 0.012):
            bank = world.economy.bank.place
            hours = bank.open_hours(wd, date.total_days)
            if hours is not None:
                est = self.town.travel_estimate(life.home, bank, life.walk_limit)
                slots = [t for t in range(hours[0] * H, hours[1] * H - 3, 2)
                         if all(t + 3 + est + 2 <= f.start or f.end + est + 2 <= t for f in fixed)]
                if slots:
                    t = rng.choice(slots[:6]) if life.needs_bank else rng.choice(slots)
                    what = "Asking for a loan" if life.needs_bank else "Errand"
                    fixed.append(Block(t, t + 3, "bank", bank, f"{what} at {bank.name}"))
        fixed.sort(key=lambda b: b.start)
        for b in fixed:
            # leave in time to catch the right bus (by the timetable)
            b.depart = self.town.catch_time(life.home, b.place, b.start, wd, life.walk_limit) \
                if b.place is not life.home else b.start
        return fixed

    def plan_day(self, life, date, world=None):
        """date: GameTime at 00:00 of the day being planned. `world` (optional)
        supplies weather, plans with friends, clubs and events."""
        self.world = world
        wd = date.weekday_index
        home = life.home
        c = life.chronotype
        fixed = self._fixed_blocks(life, date, world)

        # Waking up and going to bed
        first = fixed[0] if fixed else None
        if first and first.start <= 10 * H:
            wake = max(5 * H, first.depart - H)
        elif life.role == "retired":
            wake = 7 * H + c
        elif wd >= 5:
            wake = 8 * H + 3 + c
        else:
            wake = 7 * H + 3 + c
        wake = min(wake, first.depart) if first else wake
        bed = (22 * H if life.role == "retired" else 23 * H) + c
        if life.person.energy < 0.3:
            bed -= H                                     # tired: early night
        last_end = max((b.end for b in fixed), default=0)
        if last_end >= bed - 3:
            bed = min(TICKS_PER_DAY - 1, last_end + 3)
        bed = min(bed, TICKS_PER_DAY - 1)

        blocks = [Block(0, wake, "sleep", home, "Sleeping"),
                  Block(wake, wake + H, "morning", home, "Morning at home (breakfast)")]
        # Free windows between the fixed blocks
        windows = []
        t = wake + H
        for b in fixed:
            if b.depart - t >= 4:
                windows.append((t, b.depart))
            t = max(t, b.end)
        if bed - 3 - t >= 4:
            windows.append((t, bed - 3))
        free_day = not any(b.kind in ("work", "study") for b in fixed)

        filled = []
        used = {b.kind for b in fixed}
        for ws, we in windows:
            filled += self._fill(life, date, ws, we, used, free_day)
        filled += fixed
        filled.sort(key=lambda b: b.start)

        # Stitch together, filling gaps with home time
        t = wake + H
        for b in filled:
            if b.start > t:
                blocks.append(Block(t, b.start, "home", home, "At home"))
            if b.start < t:
                b.start = t
            blocks.append(b)
            t = max(t, b.end)
        if bed > t:
            blocks.append(Block(t, bed, "home", home, "Evening at home"))
        blocks.append(Block(max(bed, t), TICKS_PER_DAY, "sleep", home, "Sleeping"))
        # Merge neighbouring blocks that are the same thing
        merged = []
        for b in blocks:
            if b.end <= b.start:
                continue
            if merged and merged[-1].label == b.label and merged[-1].place is b.place \
                    and not b.data and not merged[-1].data:
                merged[-1].end = b.end
            else:
                merged.append(b)
        # Leave early enough from wherever they will be before (not just from home)
        for prev, b in zip(merged, merged[1:]):
            if b.place is not prev.place and b.kind in ("work", "course", "appointment", "event",
                                                         "club", "bank", "study"):
                d = self.town.catch_time(prev.place, b.place, b.start, wd, life.walk_limit)
                if d < b.depart:
                    b.depart = max(prev.start + 1, d)
        life.plan = merged
        return life.plan

    # ---- free time ----

    def _fill(self, life, date, start, end, used, free_day):
        rng = self.rng
        out = []
        t = start
        max_out = 4 if free_day else 2
        p = life.person
        if p.energy < 0.35:
            max_out -= 1                              # tired: fewer outings
        if p.mood < -0.4:
            max_out -= 1                              # low: stays in more
        outings = 0
        last_home = None
        while end - t >= 4:
            opts = self._options(life, date, t, end - t, used) if outings < max_out else []
            data, label = self._home_leisure(life)
            if label == last_home:                     # some variety at home
                data, label = self._home_leisure(life)
            stay = 0.6 + 0.4 * outings
            if getattr(self, "world", None) is not None:
                stay *= self.world.weather.indoor_factor()
            opts.append((stay, "home_leisure", life.home, rng.randint(6, 12), data, label))
            weight, kind, place, dur, data, label = rng.choices(opts, [o[0] for o in opts])[0]
            est = self.town.travel_estimate(life.home, place, life.walk_limit) \
                if place is not life.home else 0
            b_end = min(end, t + est + dur)
            out.append(Block(t, b_end, kind, place, label, data=data))
            if place is not life.home:
                outings += 1
            if kind != "home_leisure":
                used.add(kind)
            else:
                last_home = label
            t = b_end
        return out

    HOME_LEISURE = {"book": "Reading at home", "film": "Watching a film at home",
                    "song": "Listening to music at home", None: "Relaxing at home"}

    def _home_leisure(self, life):
        """Decide what they do at home, from their taste."""
        if life.role == "child":
            w = getattr(self, "world", None)
            a = life.person.age(w.now) if w is not None else 10
            if a < 1:
                return {"consume": None}, "Sleeping and feeding (a baby)"
            if a < 8:
                return {"consume": None}, self.rng.choice(("Playing at home", "Playing at home", "Drawing at home"))
        att = life.person.attitude
        kinds = ["book", "film", "song", None]
        weights = [ATT_FACTOR[att["book"]] * 3, ATT_FACTOR[att["film"]] * 2.5,
                   ATT_FACTOR[att["song"]] * 2, 0.8]
        k = self.rng.choices(kinds, weights)[0]
        return {"consume": k}, self.HOME_LEISURE[k]

    def _open_for(self, place, date, t, dur):
        hours = place.open_hours(date.weekday_index, date.total_days)
        if hours is None:
            return False
        o, c = hours
        return o * H <= t and t + dur <= c * H

    # What free-time activities cost, and which are social / indoors
    COST = {"restaurant": 320, "cafe": PRICE["cafe"], "bar": PRICE["bar"], "cinema": PRICE["cinema"],
            "games": PRICE["games"], "shop": 200, "groceries": 0}
    SOCIAL = {"cafe", "bar", "games", "restaurant"}
    INDOOR = {"cafe", "bar", "cinema", "shop", "library", "games", "restaurant"}

    def _avoid(self, life, place):
        """Pick another place of the same kind if someone they dislike is a regular there."""
        w = getattr(self, "world", None)
        if w is None:
            return place

        today = w.now.total_days

        def foes(pl):
            rel = life.person.relations
            return sum(1 for pid in w.regulars.get(pl, ())
                       if pid in rel and (rel[pid].warmth < -0.3 or rel[pid].recent_ex(today)))
        gs = getattr(w, "gossip", None)

        def shunned(pl):
            return 1 if gs is not None and gs.shuns(life, pl) else 0
        if foes(place) == 0 and not shunned(place):
            return place
        others = [pl for pl in self.town.by_kind[place.kind] if not pl.closed] or self.town.by_kind[place.kind]
        best = min(others, key=lambda pl: (shunned(pl), foes(pl), dist(pl.pos, life.home.pos)))
        return best

    def _options(self, life, date, t, avail, used):
        opts = self._raw_options(life, date, t, avail, used)
        p = life.person
        w = getattr(self, "world", None)
        out = []
        for o in opts:
            weight, kind, place, dur, data, label = o
            price = self.COST.get(kind, 0)
            weight *= spending_factor(p, price)
            if price:
                data = dict(data, price=price)
            if kind in self.SOCIAL:
                weight *= max(0.2, 1 + 0.6 * p.mood)
            if kind != "groceries":
                weight *= 0.5 + p.energy
            weight *= self._ambition_factor(life, kind, data, price)
            if w is not None:
                if kind in self.INDOOR:
                    weight *= w.weather.indoor_factor()
                elif kind == "park":
                    weight *= w.weather.outdoor_factor()
            if weight > 0:
                out.append((weight, kind, place, dur, data, label))
        return out

    def _ambition_factor(self, life, kind, data, price):
        """Ambitions nudge how people spend their free time."""
        f = 1.0
        for a in life.ambitions:
            if a.kind == "friends" and kind in self.SOCIAL:
                f *= 1.5
            elif a.kind == "save" and price:
                f *= 0.6
            elif a.kind == "skill":
                if kind == "hobby" and data.get("activity") == a.target:
                    f *= 2.5
                elif kind == "games" and a.target.startswith("game"):
                    f *= 2.0
            elif a.kind == "collection" and kind == "shop" and data.get("kind") == a.extra["kind"]:
                f *= 2.5
        return f

    def _raw_options(self, life, date, t, avail, used):
        p, town, rng = life.person, self.town, self.rng
        hl = getattr(getattr(self, "world", None), "health", None)
        if hl is not None and hl.staying_home(life, date):
            return []
        fam = getattr(getattr(self, "world", None), "family", None)
        if fam is not None and life.role == "child":
            return fam.child_options(life, self._raw_adult_options(life, date, t, avail, used))
        opts = self._raw_adult_options(life, date, t, avail, used)
        if fam is not None:
            g = fam.grave_option(life)
            cem = g[1] if g else None
            if g is not None and "grave" not in used and self._open_for(cem, date, t + 2, 4):
                opts.append((g[0], "grave", cem, 4, {}, g[2]))
        pls = getattr(getattr(self, "world", None), "plots", None)
        if pls is not None and "build" not in used and 8 * H <= t <= 17 * H:
            hp = pls.help_option(life)
            if hp is not None:
                opts.append((hp[0], "build", hp[1], 12, {"help": True}, hp[2]))
        return opts

    def _raw_adult_options(self, life, date, t, avail, used):
        p, town, rng = life.person, self.town, self.rng
        opts = []
        home = life.home
        hour = t / H

        def fits(place, dur):
            est = town.travel_estimate(home, place, life.walk_limit)
            return est * 2 + dur <= avail and self._open_for(place, date, t + est, dur)

        # Groceries every few days
        g = life.favourite["grocery"]
        if life.grocery_due <= 0 and "groceries" not in used and fits(g, 3) and life.role != "visitor":
            opts.append((8.0, "groceries", g, 3, {}, f"Grocery shopping at {g.name}"))

        # Café
        cafe = life.favourite["cafe"] if rng.random() < 0.75 else rng.choice(town.by_kind["cafe"])
        cafe = self._avoid(life, cafe)
        dur = rng.randint(6, 9)
        if "cafe" not in used and hour < 20 and fits(cafe, dur):
            opts.append((0.4 + 1.2 * p.extraversion, "cafe", cafe, dur, {}, f"Coffee at {cafe.name}"))

        # The gym
        gymp = town.by_kind["gym"][0] if town.by_kind.get("gym") else None
        hl = getattr(getattr(self, "world", None), "health", None)
        if gymp is not None and hl is not None and "gym" not in used and fits(gymp, 7):
            g = hl.gym_option(life, date, hour)
            if g is not None:
                opts.append((g[0], "gym", gymp, 7, {}, g[1]))

        # The pet shop (pet food running low; goldfish for animal lovers) and the vet (an ill pet)
        pets = getattr(getattr(self, "world", None), "pets", None)
        ps = town.by_kind["petshop"][0] if town.by_kind.get("petshop") else None
        if ps is not None and pets is not None and "petshop" not in used and fits(ps, 3):
            if pets.needs_shop(life):
                opts.append((6.0, "petshop", ps, 3, {}, f"Pet food at {ps.name}"))
            elif pets.wants_goldfish(life) or pets.of(life):
                opts.append((0.08 + 0.15 * life.pet_love, "petshop", ps, 3, {}, f"At {ps.name}"))
        vet = town.by_kind["vet"][0] if town.by_kind.get("vet") else None
        if vet is not None and pets is not None and "vet" not in used and pets.needs_vet(life) and fits(vet, 4):
            ill = next(pt for pt in pets.of(life) if pt.ill_since is not None)
            opts.append((8.0, "vet", vet, 4, {}, f"Taking {ill.name} to the vet"))

        # The photo shop (photographers: a camera, prints)
        ph = town.by_kind["photoshop"][0] if town.by_kind.get("photoshop") else None
        cl = getattr(getattr(self, "world", None), "classes", None)
        if ph is not None and cl is not None and "photoshop" not in used and cl.wants_photo_shop(life) \
                and fits(ph, 3):
            wgt = 0.35 if "camera" not in life.garden_kit else 0.05
            opts.append((wgt, "photoshop", ph, 3, {}, f"At {ph.name}"))

        # The garden centre (plant lovers, and more in spring)
        gc = town.by_kind["garden"][0] if town.by_kind.get("garden") else None
        if gc is not None and "garden" not in used and life.role != "visitor" and fits(gc, 4):
            wgt = 0.18 * life.green * (1.5 if date.season == "Spring" else 0.4 if date.season == "Winter" else 1.0)
            if wgt > 0.05:
                opts.append((wgt, "garden", gc, 4, {}, f"At {gc.name}"))

        # Out to eat: lunch or dinner at a restaurant
        rest = life.favourite.get("restaurant")
        if rest is not None and rng.random() < 0.4:
            rest = rng.choice(town.by_kind["restaurant"])
        if rest is not None:
            rest = self._avoid(life, rest)
            dur = rng.randint(6, 10)
            lunch, dinner = 11 <= hour <= 13, 17 <= hour <= 20.5
            if "restaurant" not in used and (lunch or dinner) and fits(rest, dur) and \
                    p.money > (2000 if dinner else 1200):
                wgt = (0.15 + 0.4 * p.extraversion) * (1.4 if dinner and date.weekday_index >= 4 else 1.0) \
                    * (1.3 - p.thrift)
                what = "Dinner" if dinner else "Lunch"
                opts.append((wgt, "restaurant", rest, dur, {}, f"{what} at {rest.name}"))

        # Bar in the evening, busier at weekends
        bar = self._avoid(life, life.favourite["bar"])
        dur = rng.randint(12, 18)
        if "bar" not in used and hour >= 17 and fits(bar, dur):
            w = (0.15 + 0.9 * p.extraversion) * (1.6 if date.weekday_index in (4, 5) else 1)
            opts.append((w, "bar", bar, dur, {}, f"Drinks at {bar.name}"))

        # Cinema
        cin = town.by_kind["cinema"][0]
        if "cinema" not in used and 16 <= hour <= 21 and fits(cin, 15):
            w = ATT_FACTOR[p.attitude["film"]] * 1.2
            if w:
                opts.append((w, "cinema", cin, 15, {}, f"Film at {cin.name}"))

        # Christmas shopping
        cm = getattr(getattr(self, "world", None), "community", None)
        if cm is not None and cm.shopping_season(date) and "shop" not in used and life.role != "visitor" \
                and cm.present_list(life):
            kind = rng.choice(sorted(SHOP_KIND))
            shop = town.by_kind[kind][0]
            if fits(shop, 5):
                opts.append((2.0, "shop", shop, 5, {"christmas": True}, f"Christmas shopping at {shop.name}"))

        # Shops for their interests
        for kind, cat_kind in SHOP_KIND.items():
            shop = town.by_kind[kind][0]
            if "shop" not in used and fits(shop, 4):
                w = 0.3 * ATT_FACTOR[p.attitude[cat_kind]]
                if w:
                    opts.append((w, "shop", shop, 4, {"kind": cat_kind}, f"Browsing at {shop.name}"))

        # Library
        lib = town.by_kind["library"][0]
        if "library" not in used and fits(lib, 6):
            w = 0.5 * ATT_FACTOR[p.attitude["book"]]
            if w:
                opts.append((w, "library", lib, 6, {}, f"At {lib.name}"))

        # Game night
        gs = town.by_kind["game_shop"][0]
        if "games" not in used and (hour >= 17 or date.weekday_index >= 5) and fits(gs, 15):
            w = 1.0 * ATT_FACTOR[p.attitude["game"]]
            if w:
                label = f"Game night at {gs.name}" if hour >= 17 else f"Board games at {gs.name}"
                opts.append((w, "games", gs, 15, {}, label))

        # Outdoor hobby (season, daylight and setting must fit)
        if "hobby" not in used:
            h = self._hobby(life, date, t, avail)
            if h:
                opts.append(h)

        # A walk in the park
        park = life.favourite["park"]
        dl = daylight(date)
        if "park" not in used and dl[0] <= hour and hour + 1 <= dl[1] and fits(park, 6):
            w = 0.25 + 0.4 * max(0.0, p.interest("Nature"))
            opts.append((w, "park", park, 6, {}, f"Walk in {park.name}"))
        return opts

    def _hobby(self, life, date, t, avail):
        p, town, rng = life.person, self.town, self.rng
        hl = getattr(getattr(self, "world", None), "health", None)
        if hl is not None and not hl.can_exercise(p):
            return None
        att = ATT_FACTOR[p.attitude["activity"]] + 0.1
        dl = daylight(date)
        cands = []
        for act in self.catalog.by_kind["activity"]:
            ex = act.extra
            if date.season not in ex["seasons"]:
                continue
            o = p.opinions.get(act.id)
            if o is None:
                # might try something new that sounds good
                guess = math.fsum(p.interest(x) for x in act.topics) / len(act.topics)
                if guess < 0.15:
                    continue
                o = guess * 0.5
            if o < 0.15:
                continue
            if ex["intensity"] == "High" and p.energy < 0.35:
                continue                                   # too tired for that today
            wf = 1.0
            if getattr(self, "world", None) is not None:
                wf = self.world.weather.activity_factor(act.title)
                if wf <= 0:
                    continue
            dur = rng.randint(12, 18) if ex["intensity"] != "Low" else rng.randint(9, 15)
            hour, end_hour = t / H, (t + dur) / H
            if ex["time"] == "Day" and not (dl[0] <= hour and end_hour <= dl[1] + 0.5):
                continue
            if ex["time"] == "Night" and hour < dl[1]:
                continue
            settings = ex["setting"]
            if "Home" in settings:
                place = life.home
            else:
                places = [pl for s in settings for pl in town.settings.get(s, [])]
                if not places:
                    continue
                weights = [1 / (60 + dist(pl.pos, life.home.pos)) for pl in places]
                place = rng.choices(places, weights)[0]
            est = town.travel_estimate(life.home, place, life.walk_limit) \
                if place is not life.home else 0
            if est * 2 + dur > avail:
                continue
            # Age makes demanding activities less attractive
            age = p.age(date)
            fit = 1.0
            if ex["intensity"] == "High":
                fit = 1.0 if age < 50 else 0.4 if age < 67 else 0.08
            elif ex["intensity"] == "Medium" and age >= 75:
                fit = 0.4
            cands.append(((0.3 + 1.5 * o) * att * fit * wf, act, place, dur))
        if not cands:
            return None
        w, act, place, dur = max(cands, key=lambda c: c[0] * rng.uniform(0.5, 1.5))
        where = "at home" if place is life.home else f"at {place.name}"
        return (w, "hobby", place, dur, {"activity": act.id}, f"{act.title} {where}")
