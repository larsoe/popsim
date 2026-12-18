"""
world.py - The town running in time.

Every 10-minute tick:
  1. At 00:00: a new day. Tastes and friendships fade a little, everyone
     gets a new plan for the day, and the cinema picks today's films.
  2. Buses leave the end stations every 20 minutes (05:30-23:30) and move
     two stops per tick, letting people off and on.
  3. People walk, wait at stops, ride, transfer and arrive.
  4. People who are somewhere start what their plan says, or set off for the
     next place. When they leave, what they did there takes effect:
     hobbies (experience + skill), films, shopping, library, reading at home...
  5. Game nights: two or more game lovers at the game café play together.
  6. Meetings: people in the same place (or on the same bus) may start a
     conversation. More likely in cafés and bars, with extraverts and with
     people they already like. Friends who made plans are sure to talk.
     People who can't stand each other avoid each other: they snub one
     another, or someone leaves when their foe walks in.
  7. Energy drains while awake (more at physical jobs and hard hobbies) and
     comes back with sleep. Mood follows weather, conversations, loneliness,
     romance and good or bad experiences.

Every bus has a driver from the Bus Depot by Central Station (see
_dispatch): no free driver, no bus.

People never jump: within each tick they walk at walking speed, wait,
ride and walk on, and the viewer draws them along that path. Buses are
slower in bad weather and at busy stops; people who arrive late lose pay
(and standing at work), and keep friends waiting.

Each day also brings weather, wages and costs, plans made with friends,
clubs, town events, birthdays, new couples and break-ups, new jobs,
newcomers and leavers (see social.py and lifecycle.py), and the
businesses' books and the bank (business.py).
"""

import math
import random

import streets
from collections import deque, Counter, defaultdict
from dataclasses import dataclass, field

from gametime import GameTime, TICKS_PER_DAY
from catalog import load_catalog
import people as people_mod
from people import PersonFactory
from conversation import Conversation, name_of
from town import (Town, BUS_SPEED, BUS_DWELL, BUS_LAYOVER, WALK_PX_PER_TICK, DEPOT_STOP,
                  bus_running, is_rush)
from routine import setup_lives, Planner
from social import Social
from lifecycle import LifeEvents
from weather import next_weather
from economy import WAGE, DAILY_INCOME, COST_OF_LIVING, PRICE, START_MONEY
from people import clamp
from business import Economy, RETAIL
from education import Education
from housing import Housing
from visitors import Visitors
from boat import Boat
from ambitions import Ambitions
from newspaper import Newspaper
from baseball import Baseball
from politics import Politics
from religion import Religion
from food import Food
from garden import Garden
from pets import Pets
from health import Health
from market import Market
from gossip import Gossip
from community import Community
from classes import Classes
from ownership import Ownership
from statements import Statements
from family import Family
from plots import Plots
import routine as routine_mod

# News that goes into the diary of a business it mentions (chit-chat and
# invitations don't: the diary would be all talk)
BUSINESS_NEWS = {"shop", "business", "work", "money", "events", "games", "friction", "life", "clubs",
                 "study", "visitors"}

# Chance per tick that two people in the same place start talking (before
# personality and friendship are taken into account)
MEET_CHANCE = {
    "cafe": 0.10, "bar": 0.12, "game_shop": 0.08, "nature": 0.04, "library": 0.02,
    "bookshop": 0.03, "record_shop": 0.03, "sports_shop": 0.03, "grocery": 0.01,
    "cinema": 0.04, "office": 0.012, "townhall": 0.012, "factory": 0.012,
    "harbour": 0.012, "university": 0.02, "clinic": 0.01, "school": 0.012, "bus": 0.03,
}
MAX_TALKS_PER_DAY = 4
TALK_TICKS = 6                # a conversation takes about an hour
WAIT_GIVE_UP = 6              # after an hour waiting for a bus, walk instead
NOT_SOCIAL = {"sleep", "morning"}
HOME_TALK = 0.02              # chance per tick that people at home together talk
FOE = -0.3                    # warmth below this: they avoid each other
WORKPLACES = {"office", "townhall", "factory", "harbour", "university", "clinic", "school"}
PHYSICAL_JOBS = {"factory worker", "dock worker", "nurse", "barista", "shop assistant"}


@dataclass(eq=False)
class Bus:
    """A bus with its driver, going back and forth along its line.

    idx is the stop it is at, or driving towards; left is the road distance
    (px) still to drive to it (0 = standing at the stop). Leaving and coming
    back to the depot (and Line 3's trips between the depot and its line) the
    bus is "not in service": it follows `deadhead` waypoints and takes no one."""
    id: int
    line: object
    dir: int                  # +1 or -1 along line.stops
    idx: int
    left: float = 0.0
    served: int = None        # index of the last stop where it let people on/off
    budget: float = 0.0       # time left in this tick (can carry a small debt)
    pos: tuple = (0, 0)
    passengers: list = field(default_factory=list)
    trail: list = field(default_factory=list)   # [(fraction of tick, position)] for drawing
    done: bool = False
    driver: object = None     # the Life driving it
    home: str = DEPOT_STOP    # where it leaves its line to go back to the depot
    deadhead: list = field(default_factory=list)  # waypoints while not in service
    to_depot: bool = False    # on its way back to the depot
    trips: int = 0            # times it has reached the end of the line with this driver
    trip: tuple = None        # (direction, departure tick) of the timetabled trip it is running
    board_again: bool = False # waited at a stop: let late-comers on before leaving
    driver_from: float = -1.0 # when in this tick the current driver took over
    relief: object = None     # a driver walking from the depot to take over
    relief_since: int = 0
    relief_wait: bool = False # stopped at its home stop, waiting for the relief
    relief_at: float = 0.0    # when in the tick it stopped to wait

    @property
    def in_service(self):
        return not self.deadhead and not self.to_depot

    @property
    def stop(self):
        """The stop it is at or heading to."""
        return self.line.stops[self.idx]


class World:
    def __init__(self, n_people=150, seed=42, start=None):
        self.rng = random.Random(seed)
        self.catalog = load_catalog()
        self.town = Town()
        self.now = start or GameTime.from_date(101, "Spring", 1, 0, 0)
        people_mod.CLOCK["now"] = self.now
        self.seed = seed
        self.factory = PersonFactory(self.catalog, self.rng)
        self.people = [self.factory.create(self.now) for _ in range(n_people)]
        self.lives, self.vacancies = setup_lives(self.people, self.town, self.now, self.rng)
        self.by_id = {l.person.id: l for l in self.lives}         # people living in town
        self.everyone = dict(self.by_id)                           # incl. people who left
        for l in self.lives:
            l.person.money = self.rng.uniform(*START_MONEY[l.role])
        self.economy = Economy(self)
        self.education = Education(self)
        self.housing = Housing(self)
        self.visitors = Visitors(self)
        self.boat = Boat(self)
        self.ambitions = Ambitions(self)
        self.paper = Newspaper(self)
        self.planner = Planner(self.town, self.catalog, self.rng)
        self.social = Social(self)
        self.life_events = LifeEvents(self)
        self.weather = None
        self.history = []                         # one dict per finished day (for charts)
        self.visits = Counter()                   # place name -> visits today
        self.regulars = {}                        # place -> ids of people who call it theirs
        self._chem = {}
        self._day_start_stats = Counter()
        self.buses = []
        self._bus_ids = 0
        self.waiting = defaultdict(list)          # stop name -> [Life]
        self.events = deque(maxlen=3000)          # (GameTime, kind, text, [person ids])
        self.conversations = deque(maxlen=300)    # (GameTime, place name, result)
        self.talking = {}                         # frozenset(ids) -> end tick (for drawing)
        self.stats = Counter()
        self.showing = []
        self.favourites = set()                   # person ids starred in the viewer
        self.social.setup_clubs()
        self.baseball = Baseball(self)
        self.food = Food(self)
        self.garden = Garden(self)
        self.pets = Pets(self)
        routine_mod.PETS[0] = self.pets
        self.health = Health(self)
        routine_mod.HEALTH[0] = self.health
        self.religion = Religion(self)
        self.politics = Politics(self)
        self.market = Market(self)
        self.gossip = Gossip(self)
        self.community = Community(self)
        self.classes = Classes(self)
        self.ownership = Ownership(self)
        self.statements = Statements(self)
        self.family = Family(self)
        self.plots = Plots(self)
        self._new_day()

    # ---- helpers ----

    @property
    def tick(self):
        return self.now.ticks

    def log(self, kind, text, ids=(), places=()):
        """Something happened: the town's news feed, the diaries of the people
        involved, and the diaries of the businesses it mentions."""
        ids = list(ids)
        self.events.append((self.now, kind, text, ids))
        if getattr(self, "paper", None) is not None:
            self.paper.note(self.now, kind, text, ids)
        if getattr(self, "gossip", None) is not None:
            self.gossip.note(kind, text, ids)
        self.stats["log " + kind] += 1
        for pid in ids:
            if pid in self.everyone:
                self.diary(self.everyone[pid], text, ids)
        if kind in BUSINESS_NEWS and getattr(self, "economy", None) is not None:
            seen = set()
            for place in places:
                b = self.economy.of(place)
                if b is not None:
                    seen.add(id(b))
                    self.economy.note(b, text, ids)
            for b in self.economy.businesses.values():
                if id(b) not in seen and b.name in text:
                    self.economy.note(b, text, ids)

    def diary(self, life, text, ids=()):
        life.diary.append((self.now, text, list(ids)))
        if len(life.diary) > 400:
            del life.diary[:100]

    def chemistry(self, p, q):
        """How well two people click, -1..1. Fixed for the pair. Similar energy
        levels help; two prickly people clash; the rest is personal."""
        key = (min(p.id, q.id), max(p.id, q.id))
        if key not in self._chem:
            r = random.Random(f"{self.seed}-{key[0]}-{key[1]}")
            c = r.gauss(0.05, 0.45) - 0.3 * abs(p.extraversion - q.extraversion) \
                - 0.4 * (1 - p.agreeableness) * (1 - q.agreeableness)
            self._chem[key] = clamp(c)
        return self._chem[key]

    def add_life(self, life):
        if hasattr(self, "garden") and not life.plants and life.green == 0.0:
            self.garden.setup(life)
        if hasattr(self, "health") and life.person.fitness < 0:
            self.health.setup(life)
        if hasattr(self, "pets") and life.pet_love == 0.0:
            self.pets._love(life)
        self.lives.append(life)
        self.by_id[life.person.id] = life
        self.everyone[life.person.id] = life
        self.people.append(life.person)
        if hasattr(self, "family") and life.role != "visitor":
            self.family.give_kin(life)

    def remove_life(self, life):
        if hasattr(self, "pets"):
            self.pets.leaving(life)
        life.gone = True
        if life in self.lives:
            self.lives.remove(life)
        self.by_id.pop(life.person.id, None)
        if life in life.household:
            life.household.remove(life)
        for q in self.waiting.values():
            if life in q:
                q.remove(life)
        for bus in self.buses:
            if life in bus.passengers:
                bus.passengers.remove(life)
            if bus.driver is life:
                bus.driver = None             # the bus goes back to the depot at its next turn
        for club in self.social.clubs:
            club.members.discard(life.person.id)
        for a in self.social.appointments:
            if life in a.people():
                a.cancelled = True

    def missed_appointment(self, life, appt):
        """Someone can't make a plan after all (clash with work or a club)."""
        if life.person.id in appt.data.setdefault("missed", set()):
            return
        appt.data["missed"].add(life.person.id)
        others = [o for o in appt.people() if o is not life]
        for o in others:
            o.person.rel(life.person).nudge(-0.03)
        self.log("plans", f"{life.person.first_name} had to cancel {appt.what} with "
                 + ", ".join(o.person.first_name for o in others),
                 [life.person.id] + [o.person.id for o in others])

    def place_pos(self, life, place):
        """Where a person stands inside a place (stable per person)."""
        w, h = place.size
        if place.kind != "nature":           # stand inside the building, not on its edge
            w, h = w * 0.8, h * 0.7
        return (place.x + life.jitter[0] * w, place.y + life.jitter[1] * h)

    # ---- main loop ----

    def step(self):
        self.now = self.now.next_tick()
        people_mod.CLOCK["now"] = self.now
        for l in self.lives:
            l.prev_pos = l.pos
            l.trail = [(0.0, l.pos)]           # where they were during this tick (for drawing)
            l.t_used = 0.0                     # how much of this tick they have used travelling
            l.phases = []                      # [(until t, doing, category)] earlier in this tick
        if self.now.tick_of_day == 0:
            self._new_day()
        self._body_and_mind()
        self._run_buses()
        self._move_people()
        self.boat.tick()                          # (the boat leaves before people move on)
        self.baseball.tick()
        self.politics.tick()
        if self.now.weekday_index == 4 and self.now.tick_of_day == 16 * 6:
            self.economy.payday()                 # Friday 16:00
            self.ownership.payday()
        self._follow_plans()
        self.food.tick()
        self.garden.tick()
        self.health.tick()
        if self.now.tick_of_day % 6 == 0:
            self.family.tick()                    # (accidents)
        self.community.tick()
        self.visitors.tick()
        self._game_nights()
        self._meetings()
        self.talking = {k: v for k, v in self.talking.items() if v > self.tick}

    def run(self, days=0, ticks=0):
        for _ in range(days * TICKS_PER_DAY + ticks):
            self.step()

    def _new_day(self):
        date = self.now.start_of_day()
        today = date.total_days
        if date.weekday_index == 0 and hasattr(self, "statements"):
            self.statements.snapshot()                # (balances as Sunday ends)
        if self.weather is not None:
            self._snapshot(date)
        self.weather = next_weather(self.weather, date.season, self.rng)
        self._special_days(date)
        self._plan_service(date)
        if today > self.economy.start_day:
            self.economy.daily(date)
            self.economy.daily_staff(date)
            if date.weekday_index == 0 and hasattr(self, "statements"):
                self.statements.week_done(date)       # (last week's bank statements)
            self.education.daily(date)
            if date.weekday_index == 0:
                self.housing.weekly(date)
            self.visitors.daily(date)
            self.boat.daily(date)
            self.ambitions.daily(date)
        for l in self.lives:
            p = l.person
            p.new_day()
            p.change_mood(self.weather.mood_effect() + self.rng.gauss(0, 0.05))   # ups and downs
            # Money: income for those without a wage, and the cost of living
            income = DAILY_INCOME.get(l.role, 0)
            if income:
                p.receive(income, {"student": "Student grant", "retired": "Pension",
                                   "unemployed": "Unemployment benefit"}.get(l.role, "Income"))
            if l.role != "child":                 # (children's costs: family.py)
                p.spend(COST_OF_LIVING, "Bills (power, phone, insurance)", kind="bills")
            # (food is bought and eaten for real: see food.py)
            # Loneliness: no good company for three days drags the mood down
            if self.tick - l.last_social > 3 * TICKS_PER_DAY:
                p.change_mood(-0.04 * (0.5 + p.extraversion) * self.pets.comfort(l))
            l.talks_today = 0
        self.food.daily(date)
        self.garden.daily(date)
        self.pets.daily(date)
        self.health.daily(date)
        self.market.daily(date)
        self.ownership.daily(date)
        self.family.daily(date)
        self.plots.daily(date)
        self.market.landlords_daily(date)
        self.gossip.daily(date)
        if date.day == 1 or not self.classes.courses and date.total_days == self.politics.start_day:
            self.classes.plan_season(date)
        for ev in self.social.events:
            if ev.kind == "exhibition" and ev.day == date.total_days - 1 and not ev.cancelled:
                self.classes.exhibition_done(ev)
        for l in self.lives:                      # wages for jobs they have left
            if l.owed:
                self.economy.pay_wages(l, only_left=True)
        if date.day == 1 or not self.social.events:
            self.social.plan_season(date)
            self._special_days(date)
        if date.weekday_index == 0 or today == 0:
            self.social.weekly_clubs()
        self.life_events.daily(date)
        self.social.romance()
        if date.weekday_index == 0 and today > self.economy.start_day:
            self.paper.publish(date)
        self.baseball.daily(date)
        self.religion.daily(date)
        self.politics.daily(date)
        self.social.daily(date)
        self.social.weather_check(today, self.weather)
        self.social.decide_attendance(today, self.weather)
        self.regulars = defaultdict(set)
        for l in self.lives:
            for kind in ("cafe", "bar"):
                self.regulars[l.favourite[kind]].add(l.person.id)
        for l in self.lives:
            self.planner.plan_day(l, date, self)
        films = self.catalog.by_kind["film"]
        self.showing = self.rng.choices(films, [w.fame for w in films], k=3)
        self.log("day", f"{date.date}. Weather: {self.weather.label()}. Showing at Bio Central: "
                 + ", ".join(f.short_title for f in self.showing))

    def _snapshot(self, date):
        """Statistics for the day that just ended (for the charts)."""
        labels = Counter()
        couples = 0
        for l in self.lives:
            for pid, r in l.person.relations.items():
                if pid in self.by_id and l.person.id < pid:
                    back = self.by_id[pid].person.relations.get(l.person.id)
                    if r.role in ("partner", "dating"):
                        couples += 1
                    lab = r.label
                    if back is not None and r.meetings and r.label == back.label:
                        labels[lab] += 1
                    elif r.meetings:
                        labels[lab] += 0.5
                        if back is not None:
                            labels[back.label] += 0.5
        n = max(1, len(self.lives))
        day_stats = {k: v - self._day_start_stats.get(k, 0) for k, v in self.stats.items()}
        self._day_start_stats = Counter(self.stats)
        self.history.append({
            "day": date.total_days - 1, "date": date.add(days=-1).date if date.total_days else "",
            "people": len(self.lives),
            "friends": labels["friend"] + labels["close friend"],
            "close friends": labels["close friend"],
            "dislikes": labels["dislikes"] + labels["rival"],
            "rivals": labels["rival"],
            "couples": couples,
            "mood": sum(l.person.mood for l in self.lives) / n,
            "money": sum(l.person.money for l in self.lives) / n,
            "conversations": day_stats.get("conversations", 0),
            "bus rides": day_stats.get("bus rides", 0),
            "plans": day_stats.get("plans kept", 0),
            "counts": day_stats,
            "weather": self.weather.kind if self.weather else "",
            "visits": dict(self.visits),
        })
        self.visits = Counter()

    def _body_and_mind(self):
        """Energy drains while awake and returns with sleep."""
        for l in self.lives:
            p = l.person
            b = l.activity
            if b is not None and b.kind == "sleep" and l.loc is l.home:
                p.energy = min(1.0, p.energy + 0.014)
                continue
            drain = 0.005
            if b is not None and b.kind == "work":
                drain += 0.005 if (l.job and l.job.title in PHYSICAL_JOBS) else 0.002
            elif b is not None and b.kind == "hobby" and "activity" in b.data:
                inten = self.catalog.works[b.data["activity"]].extra["intensity"]
                drain += {"High": 0.012, "Medium": 0.005}.get(inten, 0.001)
            p.energy = max(0.0, p.energy - drain)

    # ---- buses ----

    def _run_buses(self):
        # Buses that got back to the depot last tick have now been drawn
        # arriving there; take them off the road
        self.buses = [b for b in self.buses if not b.done]
        self._dispatch()
        self._send_reliefs()
        tod = self.now.tick_of_day
        svc = getattr(self.town, "service", {}) or {0: (3, 2)}
        normal = sum(v[0] for v in svc.values()) / len(svc)
        busy = sum(v[1] for v in svc.values()) / len(svc)
        self.town.expected_wait = (busy if is_rush(tod, self.now.weekday_index) else normal) / 2
        speed = BUS_SPEED * (self.weather.bus_factor() if self.weather else 1.0)
        for bus in self.buses:
            self._drive(bus, speed)
            if bus.driver is not None and bus.driver.driving is bus:
                self._trail(bus.driver, [pt for pt in bus.trail if pt[0] > bus.driver_from])
                bus.driver.pos = bus.pos
            bus.driver_from = -1.0
            for l in bus.passengers:
                # Follow the bus from when they got on (or from the start of the tick)
                self._trail(l, [pt for pt in bus.trail if pt[0] > l.board_t])
                l.board_t = -1.0
                l.pos = bus.pos

    # ---- drivers and the depot ----

    @property
    def depot(self):
        return self.town.by_kind["depot"][0]

    def _shift_end(self, l):
        """When the driver's current work block ends (tick of day)."""
        tod = self.now.tick_of_day
        job = l.job
        if job is None:
            return tod
        for s, e in ((job.start, job.end),) + ((job.split,) if job.split else ()):
            if s <= tod < e + 6:
                return e
        return job.end

    def _free_drivers(self):
        tod = self.now.tick_of_day
        depot = self.depot
        out = []
        for l in self.lives:
            if l.loc is depot and l.driving is None and l.activity is not None \
                    and l.activity.kind == "work" and l.job and l.job.place is depot:
                if self._shift_end(l) - tod >= 10:     # time for at least one round trip
                    out.append(l)
        return out

    # ---- the timetable ----

    def _plan_service(self, date):
        """In the morning the depot counts today's drivers and sets the
        timetable: every 30 minutes (20 at busy times) if it can; with too few
        drivers some lines run every 40 or 60 minutes instead, so the buses
        stay evenly spaced."""
        town = self.town
        wd = date.weekday_index
        depot = self.depot
        drivers = [l for l in self.lives if l.job and l.job.place is depot and wd in l.job.days]
        early = sum(1 for l in drivers if l.job.title == "bus driver" and l.job.start < 60)
        late = sum(1 for l in drivers if l.job.title == "bus driver" and l.job.start >= 60)
        rush = sum(1 for l in drivers if l.job.title == "rush-hour driver") if wd < 5 else 0
        have = min(early, late)
        base = 2 if self.politics.active("buses") else 3      # (Green Fjord: every 20 minutes)
        steps = (2, 3, 4, 6, 9)
        gap = {ln.number: base for ln in town.lines}

        def need(g):
            return sum(town.buses_needed(town.line(n), g[n]) for n in g)
        while need(gap) > have and any(g < 9 for g in gap.values()):
            # thin the most frequent line first (busiest line if equal)
            best = min((n for n in gap if gap[n] < 9), key=lambda n: (
                gap[n], -town.buses_needed(town.line(n), gap[n]), n))
            gap[best] = steps[steps.index(gap[best]) + 1]
        spare = have - need(gap) + rush
        busy = {n: (2 if gap[n] <= 3 else gap[n]) for n in gap}
        while need(busy) - need(gap) > spare and any(busy[n] < gap[n] for n in busy):
            n = max((n for n in busy if busy[n] < gap[n]), key=lambda n: -n)
            busy[n] = gap[n]
        old = getattr(town, "service", None)
        town.service = {n: (gap[n], busy[n]) for n in gap}
        if old != town.service:
            thin = [f"{town.line(n).name} every {gap[n] * 10} min" for n in sorted(gap) if gap[n] > base]
            if thin:
                self.log("buses", "Too few bus drivers today: " + ", ".join(thin), places=[depot])
            elif old is not None:
                self.log("buses", "Enough bus drivers: buses every 30 minutes (20 at busy times)",
                         places=[depot])

    def _trips(self, line):
        """Timetabled trips of the line today (and after midnight):
        [(departure tick, direction)], and the offsets {dir: {stop: ticks}}."""
        day0 = self.now.start_of_day().ticks
        key = (line.number, day0)
        cache = self.__dict__.setdefault("_trip_cache", {})
        if key not in cache:
            for k in [k for k in cache if k[1] < day0]:
                del cache[k]
            wd = self.now.weekday_index
            deps, off = self.town.timetable(line, wd)
            trips = [(day0 + t, d) for d in (1, -1) for t in deps[d]]
            nxt, _ = self.town.timetable(line, (wd + 1) % 7)
            trips += [(day0 + 144 + t, d) for d in (1, -1) for t in nxt[d] if t < 30]
            cache[key] = (sorted(trips), off)
        return cache[key]

    def _claimed(self):
        if not hasattr(self, "_claims"):
            self._claims = set()
        if self.now.tick_of_day == 0 and getattr(self, "_claims_day", None) != self.now.ticks:
            self._claims_day = self.now.ticks
            self._claims = {c for c in self._claims if c[2] > self.tick - 60}
        return self._claims

    def _wanted(self, line):
        """Buses this line needs on the road now: trips running or about to start."""
        trips, off = self._trips(line)
        now = self.tick
        active = [dep for dep, d in trips if dep - 2.5 <= now and dep + max(off[d].values()) >= now]
        if not active:
            return 0
        # one bus per departure interval over a round trip
        deps = sorted({dep for dep, d in trips if d == 1})
        later = [b for b in deps if b > now - 1]
        gap = (later[1] - later[0]) if len(later) > 1 else 6
        return min(len(active), self.town.buses_needed(line, max(gap, 1)))

    def _next_trip(self, line, d, earliest, stop_idx=None):
        """The first unclaimed trip in direction d (if d is None: either way)
        that is at stop_idx (or leaves its first stop) at or after `earliest`."""
        trips, off = self._trips(line)
        claimed = self._claimed()
        best = None
        for dep, dd in trips:
            if d is not None and dd != d:
                continue
            at = dep + (off[dd][stop_idx] if stop_idx is not None else 0)
            if at < earliest or (line.number, dd, dep) in claimed:
                continue
            if best is None or at < best[0]:
                best = (at, dd, dep)
        return best

    def _dispatch(self):
        """Send buses out from the depot to run the timetable. No driver, no bus."""
        drivers = None
        for line in self.town.lines:
            have = sum(1 for b in self.buses if b.line is line and not b.to_depot and not b.done)
            if have >= self._wanted(line):
                continue
            home_idx, deadhead = self._join_point(line)
            ticks = streets.polyline_length(deadhead) / BUS_SPEED + 0.3
            nxt = self._next_trip(line, None, self.tick + ticks, home_idx)
            if nxt is None or nxt[0] > self.tick + ticks + 4:
                continue                          # nothing to run yet
            if drivers is None:
                drivers = self._free_drivers()
            if not drivers:
                self._no_driver(line)
                continue
            self._send_out(line, drivers.pop(0), nxt)

    def _no_driver(self, line):
        """Nobody to drive: note it (once an hour per line)."""
        key = ("nodriver", line.number, self.tick // 6)
        last = self.__dict__.setdefault("_last_out", {})
        if key in last:
            return
        last[key] = True
        have = sum(1 for b in self.buses if b.line is line and not b.to_depot)
        want = self._wanted(line)
        self.stats["bus runs without driver"] += 1
        self.log("buses", f"No driver free at the Bus Depot: {line.name} has {have} of {want} buses "
                 f"running", places=[self.depot])

    def _join_point(self, line):
        """(stop index, road points) where a bus from the depot joins the line."""
        town = self.town
        central = town.stops[DEPOT_STOP].node
        out = [town.door(self.depot)] + town.drive_points(self.depot.node, central)[1:]
        if DEPOT_STOP in line.stops:
            return line.index(DEPOT_STOP), out
        cache = self.__dict__.setdefault("_join_cache", {})
        if line.number not in cache:
            def road(i):
                return streets.polyline_length(town.drive_points(central, town.stops[line.stops[i]].node))
            cache[line.number] = min(range(len(line.stops)), key=lambda i: road(i) + i * 0.01)
        idx = cache[line.number]
        return idx, out + town.drive_points(central, town.stops[line.stops[idx]].node)[1:]

    def _send_out(self, line, driver, trip):
        """A driver takes a bus out to run a timetabled trip (from where it joins the line)."""
        idx, deadhead = self._join_point(line)
        _, d, dep = trip
        self._claimed().add((line.number, d, dep))
        self._bus_ids += 1
        bus = Bus(self._bus_ids, line, d, idx, pos=driver.pos, driver=driver, home=line.stops[idx],
                  deadhead=list(deadhead), trip=(d, dep))
        self.buses.append(bus)
        driver.driving = bus
        driver.loc = None
        self.stats["bus runs"] += 1
        self.economy.note(self.economy.of(self.depot),
                          f"{driver.person.name} took a {line.name} bus out", [driver.person.id])

    def _bus_ends(self, bus, t):
        """The driver's shift is nearly over: everyone gets off here, and the
        bus goes back to the depot."""
        stop = bus.stop
        for l in list(bus.passengers):
            self._phase(l, t)
            bus.passengers.remove(l)
            l.bus = None
            self._trail(l, [pt for pt in bus.trail if l.board_t < pt[0] <= t])
            l.board_t = -1.0
            l.pos = self._stop_spot(l, stop)
            self._trail(l, [(t, l.pos)])
            l.wait = (stop, bus.line.number, l.ride_to, self.tick)
            l.anchor = ("stop", stop)
            l.t_used = max(l.t_used, t)
            self.waiting[stop].append(l)
            l.ride_to = None
            self.diary(l, f"The {bus.line.name} bus ended its trip at {stop}: waiting for the next one")
        bus.to_depot = True
        town = self.town
        central = town.stops[DEPOT_STOP].node
        back = [] if stop == DEPOT_STOP else town.drive_points(town.stops[stop].node, central)[1:]
        bus.deadhead = back + town.drive_points(central, self.depot.node)[1:] + [self.depot.pos]

    def _ending(self, bus, ahead=0):
        """Should the bus go back to the depot when it is at its home stop?
        Yes if another round would end after the driver's shift."""
        l = bus.driver
        if l is None or getattr(l, "gone", False):
            return "shift"
        line = bus.line
        i = line.index(bus.home)
        far = len(line.stops) - 1 if bus.dir > 0 else 0
        out_back = 2 * line.ride_ticks(min(i, far), max(i, far)) + 2 * BUS_LAYOVER + 1
        if line.ring:                     # (round once and back to the home stop)
            out_back = line.ride_ticks(0, len(line.stops) - 1) + BUS_LAYOVER + 1
        if bus.home != DEPOT_STOP:
            out_back += 2 * math.dist(self.town.stops[bus.home].pos,
                                      self.town.stops[DEPOT_STOP].pos) / BUS_SPEED
        if bus.trips == 0:
            return None                   # just started: do at least one round
        # Drivers work up to an hour over rather than leave a gap
        if self.now.tick_of_day + ahead + out_back > self._shift_end(l) + 6:
            return "shift"
        if ahead:
            return None
        # Rush hour is over: extra buses go back
        running = sum(1 for b in self.buses if b.line is line and b.in_service)
        if running > self._wanted(line):
            return "extra"
        return None

    def _hold(self, bus):
        """Wait at the stop until the timetabled time (if the bus is early)."""
        if bus.trip is None:
            return
        d, dep = bus.trip
        _, off = self._trips(bus.line)
        due = dep + off[d].get(bus.idx, 0)
        now = self.tick + 1 - bus.budget
        if not bus.board_again:                   # (punctuality, for the newspaper)
            self.stats["bus stops"] += 1
            if now > due + 0.5:
                self.stats["bus stops late"] += 1
        if now < due - 0.02:
            bus.budget -= due - now
            bus.board_again = True
            bus.trail.append((1 - max(bus.budget, 0), bus.pos))

    def _handover_stop(self, bus):
        """Where drivers change: Central Station (by the depot) if the line
        goes there, otherwise the line's home stop."""
        return DEPOT_STOP if DEPOT_STOP in bus.line.stops else bus.home

    def _relief_driver(self):
        return next((d for d in self._free_drivers()
                     if d.t_used == 0 and not d.walk and d.relief_for is None), None)

    def _send_relief(self, new, bus):
        """A driver at the depot walks to the bus's home stop to take over."""
        bus.relief, bus.relief_since = new, self.tick
        new.relief_for = bus
        self._finish(new)
        new.loc, new.dest, new.legs = None, None, []
        new.anchor = ("place", self.depot.id)
        self._walk_route(new, ("stop", self._handover_stop(bus)))
        self._walk(new)

    def _relief_back(self, l):
        """A relief driver whose bus did not need them walks back to the depot."""
        l.relief_for = None
        l.dest = self.depot
        if l.walk:                                # still on the way: carry on, then back
            l.legs = [("walk", ("place", self.depot.id), 0)]
            return
        l.legs = []
        self._walk_route(l, ("place", self.depot.id))

    def _send_reliefs(self):
        """Send a driver from the depot early, so they are at the home stop
        when a bus whose driver's shift is ending gets there."""
        for l in self.lives:
            bus = l.relief_for
            if bus is not None and (bus.done or bus.relief is not l):
                self._relief_back(l)
        for bus in self.buses:
            if bus.relief is not None or not bus.in_service or bus.driver is None or bus.trip is None:
                continue
            line = bus.line
            stop = self._handover_stop(bus)
            hi = line.index(stop)
            if not line.ring and (hi - bus.idx) * bus.dir < 0:
                continue                          # heading away from where drivers change
            if line.ring:
                hi = line.start_index(stop, d=bus.dir) if stop != line.stops[0] else hi
            d, dep = bus.trip
            off = self._trips(line)[1][d]
            eta = dep + off.get(hi, 0) - self.tick
            if eta < 0 or eta > 12 or self._ending(bus, ahead=eta) != "shift":
                continue
            walk = self.town.walk_time(("place", self.depot.id), ("stop", stop))
            if eta <= walk + 1:
                r = self._relief_driver()
                if r is not None:
                    self._send_relief(r, bus)

    def _take_over(self, new, bus, followed=False):
        """The new driver has reached the bus: the old one gets off."""
        t = min(1.0, new.t_used)
        old = bus.driver
        new.relief_for = None
        bus.relief, bus.relief_wait = None, False
        if old is not None and not getattr(old, "gone", False):
            self._leave_bus(old, bus, t, followed)
        self._phase(new, t)
        new.driving = bus
        new.loc = None
        new.pos = bus.pos
        bus.driver = new
        bus.driver_from = 1.0                     # (the bus has already moved this tick)
        bus.trips = 0
        self.economy.note(self.economy.of(self.depot),
                          f"{new.person.name} took over the {bus.line.name} bus from "
                          f"{old.person.first_name if old else 'the last driver'} at {bus.stop}",
                          [new.person.id] + ([old.person.id] if old else []))

    def _leave_bus(self, l, bus, t, followed=False):
        """A driver gets off at time t and walks into the depot. (followed:
        their trail already follows the bus for this tick.)"""
        l.trail = [pt for pt in l.trail if pt[0] <= t]      # (the bus may have waited past t)
        if not followed:
            self._trail(l, [pt for pt in bus.trail if bus.driver_from < pt[0] <= t])
        self._phase(l, t)
        l.driving = None
        l.pos = bus.pos
        l.t_used = max(l.t_used, t)
        l.loc, l.dest, l.legs = None, self.depot, []
        if bus.to_depot:                      # parked inside: a few steps
            l.walk = [self.place_pos(l, self.depot)]
            l.anchor = ("place", self.depot.id)
        else:                                 # handed over at a stop: walk back to the depot
            l.anchor = ("stop", bus.stop)
            self._walk_route(l, ("place", self.depot.id))
        l.arrived_before = l.arrived          # still the same shift: keep when they came to work
        self._walk(l)

    def _park(self, bus):
        """Back at the depot: the driver gets off."""
        bus.done = True
        l = bus.driver
        if l is not None and not getattr(l, "gone", False):
            self._leave_bus(l, bus, 1 - max(bus.budget, 0))
            self.economy.note(self.economy.of(self.depot),
                              f"{l.person.name} brought the {bus.line.name} bus back "
                              f"({bus.trips} trips)", [l.person.id])

    def _drive(self, bus, speed=BUS_SPEED):
        """Use up one tick: stop (let people off/on), drive, stop again...
        Bad weather slows the buses, and stops take longer when many people
        get on and off, so buses can fall behind the timetable. At the end of
        the line the bus turns round; near the end of the driver's shift it
        goes back to the depot."""
        line = bus.line
        bus.budget += 1.0
        bus.trail = [(0.0, bus.pos)]
        while bus.budget > 0:
            if bus.deadhead:                              # not in service
                target = bus.deadhead[0]
                d = math.dist(bus.pos, target)
                reach = bus.budget * speed
                if reach >= d:
                    bus.budget -= d / speed
                    bus.pos = target
                    bus.deadhead.pop(0)
                else:
                    f = reach / d
                    bus.pos = (bus.pos[0] + (target[0] - bus.pos[0]) * f,
                               bus.pos[1] + (target[1] - bus.pos[1]) * f)
                    bus.budget = 0
                bus.trail.append((1 - max(bus.budget, 0), bus.pos))
                if not bus.deadhead and not bus.to_depot:
                    bus.left, bus.served = 0, None        # joins its line here
                continue
            if bus.to_depot:
                self._park(bus)
                return
            if bus.relief_wait:                           # waiting for the new driver
                r = bus.relief
                if r is None or getattr(r, "gone", False) or self.tick - bus.relief_since > 8:
                    if r is not None:
                        self._relief_back(r)              # (they never came)
                    bus.relief, bus.relief_wait = None, False
                    self._bus_ends(bus, 1 - max(bus.budget, 0))
                    continue
                if not r.walk and not r.legs:             # already here
                    r.t_used = max(r.t_used, 1 - bus.budget)
                    self._take_over(r, bus)
                    continue
                bus.budget = 0
                bus.trail.append((1.0, bus.pos))
                break
            if bus.left <= 0:
                if bus.served != bus.idx:                 # arrived at a stop
                    t = 1 - bus.budget
                    # At its home stop the bus may go back to the depot (then
                    # nobody gets on) or change drivers
                    at_home = bus.stop == bus.home
                    at_handover = bus.stop == self._handover_stop(bus)
                    why = self._ending(bus) if at_home else None
                    # (lines through Central Station change drivers there, next to the depot)
                    shift_here = at_handover and (why == "shift" or (not at_home and self._ending(bus) == "shift"))
                    relief = bus.relief if at_handover else None
                    if shift_here and relief is None:
                        relief = self._relief_driver()
                        if relief is not None:
                            self._send_relief(relief, bus)
                    moved = self._bus_at_stop(bus, t, boarding=not why or relief is not None)
                    bus.served = bus.idx
                    bus.budget -= BUS_DWELL + 0.02 * moved
                    bus.trail.append((1 - max(bus.budget, 0), bus.pos))
                    if relief is not None:
                        if not relief.walk and not relief.legs:   # waiting at the stop already
                            relief.t_used = max(relief.t_used, 1 - max(bus.budget, 0))
                            self._take_over(relief, bus)
                        else:
                            bus.relief_wait = True        # the bus waits for the new driver
                            bus.relief_since = self.tick
                            bus.relief_at = 1 - max(bus.budget, 0)
                    elif why:
                        self._bus_ends(bus, 1 - max(bus.budget, 0))
                        continue
                    self._hold(bus)                       # early: wait for the timetable
                    continue
                if bus.board_again:                       # people who came while it waited
                    bus.board_again = False
                    moved = self._bus_at_stop(bus, 1 - bus.budget, alighting=False)
                    if moved:
                        bus.budget -= 0.02 * moved
                        bus.trail.append((1 - max(bus.budget, 0), bus.pos))
                    continue
                nxt = bus.idx + bus.dir
                if not 0 <= nxt < len(line.stops):        # end of the line (a ring: round again)
                    now = self.tick + 1 - bus.budget
                    # the next departure from here (a late bus runs its trip late)
                    way = bus.dir if line.ring else -bus.dir
                    trip = self._next_trip(line, way, now + BUS_LAYOVER - 3.0)
                    running = sum(1 for b in self.buses if b.line is line and b.in_service)
                    if trip is None or trip[0] - now > 9 or (running > self._wanted(line) and trip[0] - now > 1):
                        self._bus_ends(bus, 1 - max(bus.budget, 0))    # no more trips for it: depot
                        continue
                    self._claimed().add((line.number, trip[1], trip[2]))
                    bus.trip = (trip[1], trip[2])
                    if line.ring:
                        bus.idx = 0 if bus.dir > 0 else len(line.stops) - 1
                    else:
                        bus.dir = -bus.dir
                    bus.trips += 1
                    bus.served = None                     # take on people going back
                    bus.budget -= BUS_LAYOVER
                    bus.trail.append((1 - max(bus.budget, 0), bus.pos))
                    continue
                bus.left = line.length(bus.idx, nxt)
                bus.idx = nxt
            # Along the road (round its bends) towards the next stop
            pts = line.path(bus.idx - bus.dir, bus.idx)
            seg = line.length(bus.idx - bus.dir, bus.idx)
            done0 = seg - bus.left
            t0 = 1 - bus.budget
            reach = bus.budget * speed
            done1 = min(seg, done0 + reach)
            for dd, p in streets.vertices_between(pts, done0, done1):
                bus.trail.append((t0 + (dd - done0) / speed, p))
            if reach >= bus.left:                         # reaches the stop this tick
                bus.budget -= bus.left / speed
                bus.left = 0
                bus.pos = pts[-1]
            else:
                bus.left -= reach
                bus.budget = 0
                bus.pos = streets.point_along(pts, done1)
            bus.trail.append((1 - max(bus.budget, 0), bus.pos))

    def bus_eta(self, bus, stop_name):
        """Ticks until a bus reaches a stop on its way, or None."""
        line = bus.line
        if bus.done or not bus.in_service or stop_name not in line.stops:
            return None
        f = self.weather.bus_factor() if self.weather else 1.0
        if bus.stop == stop_name:
            return bus.left / (BUS_SPEED * f)
        if line.ring:
            ride = line.ride(bus.stop, stop_name, bus.dir)
            return bus.left / (BUS_SPEED * f) + BUS_DWELL + ride / f
        j = line.index(stop_name)
        if (j - bus.idx) * bus.dir < 0:
            return None
        return bus.left / (BUS_SPEED * f) + BUS_DWELL + line.ride_ticks(bus.idx, j) / f

    def _phase(self, l, t):
        """Remember what someone was doing until time t of this tick, so the
        viewer can show the right status while drawing them along the way."""
        if l.phases is None:
            l.phases = []
        l.phases.append((t, self.doing(l), self.category(l)))

    def status_at(self, l, alpha):
        """(doing, category) at time alpha (0..1) of the current tick."""
        if l.away is not None and l not in self.lives:
            return getattr(l.away, "status", "Away on the weekend boat (back Sunday at 18:00)"), "travel"
        if getattr(l, "gone", False):
            return "Has moved away from town", "home"
        for t, text, cat in l.phases or ():
            if alpha < t:
                return text, cat
        return self.doing(l), self.category(l)

    def _trail(self, l, points):
        """Add points (time in tick, position) to someone's path this tick."""
        if l.trail is None:                       # (someone who only just came to town)
            l.trail = [(0.0, l.pos)]
        for t, pos in points:
            t = max(t, l.trail[-1][0]) if l.trail else t
            l.trail.append((t, pos))

    def _bus_at_stop(self, bus, t, boarding=True, alighting=True):
        """The bus is at a stop at time t (fraction of the tick). Returns how
        many people got off and on."""
        stop = bus.stop
        spos = self.town.stops[stop].pos
        moved = 0
        for l in [p for p in bus.passengers if p.ride_to == stop and alighting]:
            self._phase(l, t)
            bus.passengers.remove(l)
            l.bus, l.ride_to = None, None
            self._trail(l, [pt for pt in bus.trail if l.board_t < pt[0] <= t] + [(t, spos)])
            l.board_t = -1.0
            l.pos = spos
            l.anchor = ("stop", stop)
            l.t_used = max(l.t_used, t)
            moved += 1
            self._next_leg(l)
        line = bus.line
        for l in (list(self.waiting[stop]) if boarding else []):
            st, ln, to, _ = l.wait
            if ln == line.number and to != stop and line.direction(stop, to) == bus.dir:
                if l.t_used > t + (BUS_DWELL if alighting else 0.0):
                    continue                      # got to the stop just after this bus left
                self._phase(l, max(t, l.t_used))
                self.waiting[stop].remove(l)
                l.waited += self.tick - l.wait[3]
                l.wait = None
                l.bus, l.ride_to = bus, to
                bus.passengers.append(l)
                l.board_t = max(t, l.t_used)
                l.rode = True
                self._trail(l, [(l.board_t, l.pos)])
                moved += 1
                self.stats["bus rides"] += 1
        return moved

    # ---- movement ----

    def _start_trip(self, l, place):
        legs, _ = self.town.plan_trip(l.loc, place, bus_running(self.now), walk_limit=l.walk_limit)
        l.anchor = ("place", l.loc.id)            # walking from this door
        l.loc, l.dest, l.legs = None, place, legs
        l.waited = 0
        l.rode = False
        self._next_leg(l)

    def _stop_spot(self, l, stop):
        """Where a person stands while waiting at a stop."""
        sx, sy = self.town.stops[stop].pos
        return (sx + l.jitter[0] * 16, sy + l.jitter[1] * 16)

    def arrive_by_train(self, l):
        """A visitor gets off the train at Central Station and walks to the hotel."""
        l.pos = l.prev_pos = self._stop_spot(l, DEPOT_STOP)
        l.trail, l.t_used, l.phases = [(0.0, l.pos)], 0.0, []
        l.loc, l.dest, l.legs = None, l.home, []
        l.anchor = ("stop", DEPOT_STOP)
        self._walk_route(l, ("place", l.home.id))

    def depart_by_train(self, l):
        """A visitor walks to Central Station and takes the train home."""
        self._finish(l)
        l.anchor = ("place", l.loc.id)
        l.loc, l.dest, l.legs = None, None, []
        self._walk_route(l, ("stop", DEPOT_STOP))
        self._walk(l)

    def _next_leg(self, l):
        if not l.legs and l.relief_for is not None:      # a driver at the stop, to take over
            bus = l.relief_for
            self._phase(l, l.t_used)
            if bus.relief_wait:
                if bus.relief_since == self.tick:     # (the bus only got here this tick)
                    l.t_used = max(l.t_used, bus.relief_at)
                self._take_over(l, bus, followed=True)
            return                                # (else wait here for the bus)
        if not l.legs and l.visit is not None and l.visit.leaving:
            nights = len({t.total_days for t, *_ in l.diary})
            where = l.visit.place or self.visitors.hotel
            what = "packed up the tent at" if where.kind == "campsite" else "checked out of"
            self.log("visitors", f"{l.person.name} {what} {where.name} and took "
                     f"the train home", [l.person.id], places=[where])
            self.remove_life(l)
            return
        if not l.legs:
            self._phase(l, l.t_used)
            l.loc, l.dest = l.dest, None
            l.arrived = self.tick
            if l.arrived_before is not None:      # a driver back at the depot
                l.arrived, l.arrived_before = l.arrived_before, None
            return
        leg = l.legs.pop(0)
        if leg[0] == "bus" and l.walk is None and l.t_used > 0:
            self._phase(l, l.t_used)              # reached the stop: walking until now
        if leg[0] == "walk":
            # along the streets to the stop where the next bus leaves, or to the destination
            self._walk_route(l, leg[1])
        else:
            _, line, fr, to = leg
            l.wait = (fr, line, to, self.tick)
            self.waiting[fr].append(l)

    def _walk_route(self, l, key):
        """Set off along the streets from where they are (l.anchor) to key:
        out of the door, along streets and paths, and in at the other end."""
        pts = self.town.walk_points(l.anchor, key) if l.anchor else []
        if key[0] == "stop":
            end = self._stop_spot(l, key[1])
        else:
            end = self.place_pos(l, self.town.places[key[1]] if l.dest is None else l.dest)
        l.walk = pts + [end]
        l.anchor = key

    def _walk(self, l):
        """Walk at walking speed for what is left of this tick, corner by corner."""
        while l.walk and l.t_used < 1.0:
            target = l.walk[0]
            d = math.dist(l.pos, target)
            reach = (1.0 - l.t_used) * WALK_PX_PER_TICK
            if d <= reach:
                l.t_used += d / WALK_PX_PER_TICK
                l.pos = target
                self._trail(l, [(l.t_used, target)])
                l.walk.pop(0)
                if not l.walk:
                    l.walk = None
                    self._next_leg(l)
            else:
                f = reach / d
                l.pos = (l.pos[0] + (target[0] - l.pos[0]) * f, l.pos[1] + (target[1] - l.pos[1]) * f)
                l.t_used = 1.0
                self._trail(l, [(1.0, l.pos)])

    def _move_people(self):
        for l in self.lives:
            if l.walk:
                self._walk(l)
            elif l.wait and self.tick - l.wait[3] > WAIT_GIVE_UP:
                # Gave up waiting: walk the rest of the way
                self.waiting[l.wait[0]].remove(l)
                l.waited += self.tick - l.wait[3]
                l.wait = None
                l.legs = []
                self._walk_route(l, ("place", l.dest.id))
                self._walk(l)

    def _follow_plans(self):
        tod = self.now.tick_of_day
        for l in self.lives:
            if l.loc is None:
                continue
            block = l.block_at(tod)
            if block.place is not l.loc:
                self._finish(l)
                if l.loc is l.home:
                    self.food.leaving_home(l, block.place, block)
                self._start_trip(l, block.place)
                self._walk(l)                     # set off now, not next tick
            elif l.activity is not block:
                self._finish(l)
                l.activity = block
                just_arrived = l.arrived >= self.tick - 1
                if not just_arrived:
                    l.arrived = self.tick
                late = round((tod - 1 + l.t_used - block.start) * 10) if l.arrived == self.tick else 0
                if 15 <= late < 6 * 60:
                    self._late(l, block, late)
                self._arrive(l, block)

    def _late(self, l, block, minutes):
        """Someone arrived late. At work it costs pay and standing; friends
        waiting for them get a little annoyed."""
        p = l.person
        why = ""
        if l.waited >= 2:
            why = f" (waited {l.waited * 10} min for the bus)"
        elif self.weather and self.weather.bus_factor() < 1 and l.rode:
            why = f" (slow buses in the {self.weather.kind})"
        block.data["late"] = minutes
        if block.kind == "work" and l.job and not l.job.owner:
            l.standing = max(0.0, l.standing - 0.02 - 0.002 * minutes)
            p.change_mood(-0.02)
            self.stats["late for work"] += 1
            self.log("work", f"{p.first_name} was {minutes} min late for work at {block.place.name}{why}",
                     [p.id], places=[block.place])
        appt = block.data.get("appt")
        if appt is not None:
            waiting = [o for o in appt.people() if o is not l and o.loc is block.place
                       and o.person.id in appt.showed_up]
            for o in waiting:
                q = o.person
                q.rel(p).nudge(-(0.01 + 0.0006 * minutes) * (1.3 - q.effective_agreeableness))
            if waiting:
                self.stats["late for plans"] += 1
                self.log("plans", f"{p.first_name} was {minutes} min late for {appt.what} with "
                         + ", ".join(o.person.first_name for o in waiting) + why,
                         [p.id] + [o.person.id for o in waiting])

    def _arrive(self, l, block):
        """Someone starts an activity at a place."""
        place = block.place
        if place.kind != "home":
            self.visits[place.name] += 1
        appt = block.data.get("appt")
        if appt is not None:
            appt.showed_up.add(l.person.id)
        if block.kind == "vote":
            self.politics.cast(l)
        if block.kind in ("work", "study", "course", "sleep", "morning", "home", "home_leisure", "bank",
                          "boat", "team_bus", "vote") or block.data.get("team") \
                or place.kind == "home":
            return
        p = l.person
        # Full? (a popular event: the last to arrive are turned away)
        ev = block.data.get("event")
        if ev is not None:
            here = sum(1 for o in self.lives if o.loc is place and o is not l and o.activity is not None
                       and o.activity.data.get("event") is ev)
            if here >= self.social.capacity(ev):
                ev.turned_away += 1
                self._cut_plan(l, f"Turned away: {place.name} was full")
                p.change_mood(-0.05)
                if ev.turned_away == 1:
                    self.log("events", f"{ev.name}: {place.name} is full, and people are being "
                             f"turned away", [p.id], places=[place])
                return
        # Someone they can't stand is here: they may turn round and leave
        today = self.now.total_days
        foes = [o for o in self.lives if o.loc is place and o is not l
                and p.relations.get(o.person.id) is not None
                and (p.relations[o.person.id].warmth < FOE or p.relations[o.person.id].recent_ex(today))]
        if foes:
            committed = appt is not None or "club" in block.data or "event" in block.data
            chance = (0.15 if committed else 0.5) * (1.3 - p.effective_agreeableness)
            if self.rng.random() < chance:
                foe = min(foes, key=lambda o: p.relations[o.person.id].warmth)
                ex = p.relations[foe.person.id].recent_ex(today)
                self._cut_plan(l, f"Left {place.name} (avoiding {foe.person.first_name})")
                self.log("friction", f"{p.first_name} left {place.name} when they saw "
                         f"{foe.person.first_name}" + (", their ex" if ex else ""), [p.id, foe.person.id])
                p.change_mood(-0.03)

    def _special_days(self, date):
        """Public holidays (shops and offices shut) and extra buses for big
        events, for the coming week."""
        import town as town_mod
        today = date.total_days
        town_mod.HOLIDAYS.clear()
        extra = {}
        if hasattr(self, "community"):
            for d in range(today, today + 7):
                if self.community.is_holiday(d):
                    town_mod.HOLIDAYS.add(d)
        for ev in self.social.events:
            if ev.kind == "national":
                town_mod.HOLIDAYS.add(ev.day)
            if today <= ev.day < today + 7 and not ev.cancelled and \
                    (ev.kind in ("national", "festival_town", "midsummer") or ev.game is not None):
                wd = (date.weekday_index + ev.day - today) % 7
                extra.setdefault(wd, []).append((max(0, ev.start - 2 * 6), min(138, ev.end + 6)))
        self.town.extra = {wd: sorted(v) for wd, v in extra.items()}

    def _cut_plan(self, l, label):
        """Abandon the current activity and go home until the next plan."""
        tod = self.now.tick_of_day
        for i, b in enumerate(l.plan):
            if b is l.activity or (b.start <= tod < b.end and b.place is l.loc):
                end = b.end
                b.end = tod
                l.plan.insert(i + 1, type(b)(tod, end, "home", l.home, label))
                l.plan = [x for x in l.plan if x.end > x.start]
                l.activity = None
                break

    # ---- what happens when an activity ends ----

    def _finish(self, l):
        b = l.activity
        l.activity = None
        if b is None:
            return
        present = self.tick - l.arrived
        p, rng, cat = l.person, self.rng, self.catalog
        appt = b.data.get("appt")
        if appt is not None and present >= 2:
            self._appointment_done(l, appt)
        if present < 2:
            return
        price = b.data.get("price", 0)
        if price and b.kind not in ("shop",):
            ev = b.data.get("event")
            if self.economy.sale(b.place, price, p, what=f"Ticket: {ev.name}" if ev else b.label):
                p.spend(price, f"Ticket: {ev.name}" if ev is not None else b.label, b.place.name)
                full = getattr(ev, "full_price", price) if ev is not None else price
                if full > price:
                    self.politics.subsidise(full - price)
            else:
                p.change_mood(-0.02)
                self.log("business", f"{p.first_name} found {b.place.name} sold out", [p.id],
                         places=[b.place])
        if b.kind == "work":
            planned = b.end - b.start
            site = b.place.kind == "site" and l.job is not None
            if l.job and (l.job.place is b.place or site):
                # Paid for the time they were there (late = less pay)
                share = min(1.0, present / max(1, planned))
                pay = round(WAGE.get(l.job.title, 1000) * share)
                paid = self.economy.wage(l, l.job.place, pay)
                if site:                              # (a builder on a building site)
                    self.plots.worked(l, b.place, present / 6)
                late = b.data.get("late", 0)
                self.diary(l, f"Worked at {b.place.name} (+{paid:.0f} kr"
                           + (f", {late} min late" if late else "") + ")")
                if not late and share > 0.9:
                    l.standing = min(1.0, l.standing + 0.01)
            return
        if b.kind == "bank":
            self.economy.at_bank(l)
            return
        if b.kind == "service":
            self.religion.at_service(l, b.place)
            return
        if b.kind == "study":
            l.study_days += 1
            self.diary(l, f"Lectures at the University ({l.study_days} days towards a degree)")
            return
        if b.kind == "course":
            self.education.session(l, b, present)
            return
        club = b.data.get("club")
        ev = b.data.get("event")
        if club is not None or ev is not None or appt is not None:
            l.last_social = self.tick
        if club is not None and b.kind in ("club_quiz", "club_books"):
            self._club_meeting(l, club)
            return
        if ev is not None:
            self._event_done(l, ev)
            return
        if b.kind == "party":
            appt = b.data.get("appt")
            if appt is not None:
                self.garden.party_gift(l, appt.host)
            p.change_mood(0.05)
            self.diary(l, f"{b.label}")
            return
        if b.kind == "hobby" and b.data.get("team"):
            act = cat.works[b.data["activity"]]
            p.experience(act, rng)
            self.health.exercised(l, "High")
            if b.data["team"] == "training":
                self.baseball.trained_once(l)
                self.diary(l, f"Baseball training with the {self.baseball.TEAM} "
                              f"(skill {p.skill[act.id]:.1f})")
            l.last_social = self.tick
            return
        if b.kind == "garden":
            self.garden.shop(l, b.place)
            return
        if b.kind == "petshop":
            self.pets.at_pet_shop(l, b.place)
            return
        if b.kind == "vet":
            self.pets.at_vet(l, b.place)
            return
        if b.kind == "gym":
            self.health.at_gym(l, b.place, b.label)
            return
        if b.kind == "shop" and b.data.get("christmas"):
            self.community.christmas_shop(l, b.place)
            return
        if b.kind == "christmas":
            p.change_mood(0.05)
            return
        if b.kind == "build":
            self.plots.worked(l, b.place, present / 6)
            self.diary(l, b.label)
            return
        if b.kind == "materials":
            pl = b.data["plot"]
            if pl.status == "building" and self.plots._buy_load(pl, "self"):
                self.diary(l, f"Bought building materials for {pl.project['label']}")
            return
        if b.kind == "funeral":
            self.family.at_funeral(l, b.data["funeral"])
            return
        if b.kind == "teenwork":
            self.family.teen_work_done(l)
            return
        if b.kind == "grave":
            l.person.change_mood(0.05)
            return
        if b.kind == "viewing":
            self.market.at_viewing(l, b.place)
            return
        if b.kind == "class":
            self.classes.session(l, b.data["course"])
            return
        if b.kind == "photoshop":
            self.classes.at_photo_shop(l, b.place)
            return
        if b.kind == "doctor":
            self.health.at_doctor(l, b.place)
            return
        if b.kind == "dogwalk":
            self.pets.walked(l)
            self.health.exercised(l, "Low")
            p.change_mood(0.02)
            p.energy = min(1.0, p.energy + 0.02)
            l.last_social = max(l.last_social, self.tick - TICKS_PER_DAY)
            return
        if b.kind == "hobby":
            act = cat.works[b.data["activity"]]
            if act.title == "Gardening" and b.place is l.home:
                self.garden.tended(l)
            if act.title == "Outdoor photography":
                self.classes.photograph(l, "hobby", b.place)
            self.health.exercised(l, act.extra.get("intensity"))
            new = not p.knows(act)
            o = p.experience(act, rng)
            where = "at home" if b.place is l.home else f"at {b.place.name}"
            first = " for the first time" if new else ""
            self.log("hobby", f"{p.name} went {act.title.lower()} {where}{first} "
                     f"({self._verdict(o)}, skill {p.skill[act.id]:.1f})", [p.id])
        elif b.kind == "cinema":
            film = self._pick_film(p)
            o = p.experience(film, rng)
            self.log("culture", f"{p.name} saw {film.short_title} at {b.place.name} "
                     f"and {self._verdict(o)} it", [p.id])
        elif b.kind == "groceries":
            spent = self.food.shop(l, b.place)
            if spent is None:                     # sold out
                for m in l.household:
                    m.grocery_due = 0
            else:
                for m in (l.household or [l]):
                    m.grocery_due = int(self.food.days_left(l) - 1.5)
                self.stats["grocery trips"] += 1
                p.change_mood(-0.02)
                self.log("business", f"{p.first_name} found the shelves empty at {b.place.name}",
                         [p.id], places=[b.place])
        elif b.kind == "shop":
            self._shop(l, b)
        elif b.kind == "library":
            self._library(l, b)
        elif b.kind == "home_leisure" and b.data.get("consume"):
            self._at_home(l, b.data["consume"])

    def _appointment_done(self, l, appt):
        """When a plan ends: those who turned up are glad; no-shows are resented."""
        if l.person.id in appt.data.setdefault("closed", set()):
            return
        appt.data["closed"].add(l.person.id)
        missing = [o for o in appt.people() if o.person.id not in appt.showed_up and o is not l]
        if l.person.id == appt.host.person.id:
            self.stats["plans kept"] += 1
        for o in missing:
            if o.person.id in appt.data.get("missed", ()):
                continue                                    # they cancelled in advance
            l.person.rel(o.person).nudge(-0.08)
            l.person.change_mood(-0.05)
            self.log("plans", f"{o.person.first_name} didn't show up for {appt.what} with "
                     f"{l.person.first_name}", [l.person.id, o.person.id])

    def _club_meeting(self, l, club):
        p = l.person
        if club.kind == "club_books" and club.book is not None:
            new = not p.knows(club.book)
            o = p.experience(club.book, self.rng)
            if new:
                self.diary(l, f"Read {club.book.short_title} for the {club.name} "
                              f"({self._verdict(o)} it)")
        else:
            p.change_mood(0.03)
            self.diary(l, f"Went to the {club.name}")

    def _event_done(self, l, ev):
        p, rng, cat = l.person, self.rng, self.catalog
        if "camera" in l.garden_kit and rng.random() < 0.4:
            self.classes.photograph(l, "event", ev.place, event=ev)
        works = [cat.works[w] for w in ev.works]
        if ev.kind == "concert" and works:
            heard = rng.sample(works, min(3, len(works)))
            ops = [p.experience(s, rng) for s in heard]
            avg = sum(ops) / len(ops)
            self.diary(l, f"{ev.name} at {ev.place.name}: {self._verdict(avg)} it")
            p.change_mood(0.05 if avg > 0.15 else -0.02)
        elif ev.kind == "festival" and works:
            unseen = [f for f in works if not p.knows(f)] or works
            film = max(rng.sample(unseen, min(5, len(unseen))), key=lambda f: p.judge(f, rng))
            o = p.experience(film, rng)
            self.diary(l, f"Saw {film.short_title} at the {ev.name} ({self._verdict(o)} it)")
        elif ev.kind in ("market", "fair"):
            kind = "book" if ev.kind == "fair" else rng.choice(["book", "song", "game"])
            pool = works if ev.kind == "fair" else None
            w, guess = (max(((x, p.judge(x, rng)) for x in rng.sample(pool, 10)), key=lambda t: t[1])
                        if pool else self._discover(p, kind, n=12))
            price = PRICE[kind] // 2
            if w is not None and guess > 0.3 and p.money > price + 1000 and rng.random() < 0.5:
                p.owned.add(w.id)
                p.got[w.id] = (self.now.total_days, f"at the {ev.name}")
                p.spend(price, f"{name_of(w)} at the {ev.name}", ev.place.name)
                if w.id not in p.wishlist:
                    p.wishlist.append(w.id)
                self.log("shop", f"{p.first_name} picked up {name_of(w)} at the {ev.name}", [p.id])
            p.change_mood(0.03)
        else:
            p.change_mood(0.05)
            self.diary(l, f"Went to the {ev.name}")

    BOOK_SESSIONS = 3          # evenings it takes to read a book
    SONGS_PER_SESSION = 4

    def _at_home(self, l, kind):
        p, rng = l.person, self.rng
        if l.role == "child" and p.age(self.now) < 8:
            return                                # (playing, not reading novels)
        if kind == "song":
            for _ in range(self.SONGS_PER_SESSION):
                w = self._pick_at_home(p, "song")
                if w is None:
                    break
                new = not p.knows(w)
                o = p.experience(w, rng)
                if new and o > 0.7:
                    self.log("culture", f"{p.name} discovered {w.short_title} by {w.creator} "
                             f"and loved it", [p.id])
            return
        w = self._pick_at_home(p, kind)
        if w is None:
            return
        if kind == "book":
            # keep reading the same book until it's finished
            current = [wid for wid in l.progress if wid.startswith("book:")]
            if current:
                w = self.catalog.works[current[0]]
            l.progress[w.id] = l.progress.get(w.id, 0) + 1
            if l.progress[w.id] < self.BOOK_SESSIONS:
                if w.id not in p.wishlist:
                    p.wishlist.insert(0, w.id)
                return
            del l.progress[w.id]
        new = not p.knows(w)
        o = p.experience(w, rng)
        if new:
            verb = "finished" if kind == "book" else "watched"
            self.log("culture", f"{p.name} {verb} {w.short_title} at home "
                     f"and {self._verdict(o)} it", [p.id])

    @staticmethod
    def _verdict(o):
        return ("loved" if o > 0.5 else "liked" if o > 0.15
                else "didn't care for" if o > -0.3 else "hated")

    def _discover(self, p, kind, n=25):
        """Something new of a kind that might appeal to the person."""
        works = self.catalog.by_kind[kind]
        sample = self.rng.choices(works, [w.fame for w in works], k=n)
        sample = [w for w in sample if not p.knows(w)]
        if not sample:
            return None, -1
        best = max(sample, key=lambda w: p.judge(w, self.rng))
        return best, p.judge(best, self.rng)

    def _pick_film(self, p):
        for f in self.showing:
            if f.id in p.wishlist:
                return f
        return max(self.showing, key=lambda f: p.judge(f, self.rng))

    def _pick_at_home(self, p, kind):
        cat, rng = self.catalog, self.rng
        wish = [w for w in p.wishlist if w.startswith(kind + ":")]
        if wish:
            return cat.works[wish[0]]
        owned = [w for w in sorted(p.owned) if w.startswith(kind + ":") and p.opinions.get(w, 0) > 0.3]
        if owned and rng.random() < 0.6:
            return cat.works[rng.choice(owned)]
        w, guess = self._discover(p, kind)   # radio, streaming, TV...
        return w if guess > 0.2 else None

    def _shop(self, l, b):
        p, rng, cat = l.person, self.rng, self.catalog
        kind = b.data["kind"]
        wish = [w for w in p.wishlist if w.startswith(kind + ":") and w not in p.owned]
        bought = None
        if kind == "activity":
            w, guess = self._discover(p, "activity", n=10)
            if w is not None and guess > 0.3 and p.money > PRICE["activity"] + 1000 \
                    and self.economy.sale(b.place, PRICE["activity"], p):
                if w.id not in p.wishlist:
                    p.wishlist.append(w.id)
                p.spend(PRICE["activity"], f"Gear for {w.title.lower()}", b.place.name)
                p.owned.add(w.id)
                p.got[w.id] = (self.now.total_days, f"at {b.place.name}")
                self.log("shop", f"{p.name} got gear for {w.title.lower()} at {b.place.name}", [p.id])
            return
        if wish and rng.random() < 0.7:
            bought = cat.works[wish[0]]
        else:
            w, guess = self._discover(p, kind)
            if w is not None and guess > 0.45 and rng.random() < 0.5:
                bought = w
                p.wishlist.append(w.id)
        if bought and not self.economy.sale(b.place, PRICE[kind], p):
            self.log("business", f"{p.first_name} wanted {name_of(bought)} but {b.place.name} "
                     f"was sold out", [p.id], places=[b.place])
            bought = None
        if bought:
            p.spend(PRICE[kind], name_of(bought), b.place.name)
            p.owned.add(bought.id)
            p.got[bought.id] = (self.now.total_days, f"at {b.place.name}")
            self.stats["purchases"] += 1
            self.log("shop", f"{p.name} bought {name_of(bought)} at {b.place.name}", [p.id])

    def _library(self, l, b):
        p = l.person
        w, guess = self._discover(p, "book")
        if w is not None and guess > 0.4:
            if w.id not in p.wishlist:
                p.wishlist.insert(0, w.id)
            self.log("culture", f"{p.name} borrowed {w.short_title} from the library", [p.id])

    # ---- game nights ----

    def _game_nights(self):
        groups = defaultdict(list)
        for l in self.lives:
            b = l.activity
            if b and b.kind == "games" and l.loc is b.place and l.played is not b \
                    and self.tick >= l.busy_until:
                groups[b.place].append(l)
        for place, ls in groups.items():
            if len(ls) < 2:
                continue
            players = ls[:5]
            n = len(players)
            games = [g for g in self.catalog.by_kind["game"]
                     if g.extra["min_players"] <= n <= g.extra["max_players"]]
            if place.kind == "home":                        # at home: only games someone owns
                owned = set().union(*(pl.person.owned for pl in players))
                games = [g for g in games if g.id in owned] or games

            def appeal(g):
                return sum(pl.person.opinions.get(g.id, pl.person.judge(g, self.rng))
                           for pl in players) / n
            game = max(games, key=lambda g: appeal(g) + self.rng.uniform(0, 0.3))
            fun = []
            for pl in players:
                fun.append(pl.person.experience(game, self.rng))
                pl.played = pl.activity
                pl.busy_until = self.tick + 12
                pl.last_social = self.tick
            # Someone wins. Skill helps, luck decides the rest.
            winner = max(players, key=lambda pl: pl.person.skill.get(game.id, 0) + self.rng.gauss(0, 2.5))
            # Playing together brings people closer if they enjoyed it; sore losers resent the winner
            for i, a in enumerate(players):
                for c in players:
                    if a is c:
                        continue
                    a.person.rel(c.person).nudge(0.04 * max(0.0, fun[i]))
                    if c is winner and a is not winner and a.person.effective_agreeableness < 0.35:
                        a.person.rel(c.person).nudge(-0.06)
            winner.person.change_mood(0.04)
            names = ", ".join(pl.person.first_name for pl in players[:-1]) + \
                f" and {players[-1].person.first_name}"
            self.stats["game sessions"] += 1
            where = "at home" if place.kind == "home" else f"at {place.name}"
            self.log("games", f"{names} played {game.title} {where}; "
                     f"{winner.person.first_name} won", [pl.person.id for pl in players])

    # ---- meetings ----

    def _available(self, l):
        return self.tick >= l.busy_until and l.talks_today < MAX_TALKS_PER_DAY

    def _meetings(self):
        groups = defaultdict(list)
        for l in self.lives:
            if l.loc is None or not l.activity or l.activity.kind in NOT_SOCIAL:
                continue
            if l.loc.kind == "home" and l.activity.kind != "games" and l.activity.kind != "party":
                if len([m for m in l.household if m.loc is l.loc]) < 2:
                    continue                    # home alone
            groups[(l.loc.kind, l.loc.name)].append(l)
        for bus in self.buses:
            if len(bus.passengers) > 1:
                groups[("bus", f"the {bus.line.name} bus")] = list(bus.passengers)
        for (kind, where), ls in groups.items():
            if len(ls) < 2:
                continue
            base = MEET_CHANCE.get(kind, 0.01) if kind != "home" else HOME_TALK
            self.rng.shuffle(ls)
            for a in ls:
                if not self._available(a):
                    continue
                pa = a.person
                others = [b for b in ls if b is not a and self._available(b)]
                if kind == "home" and a.activity and a.activity.kind not in ("games", "party"):
                    others = [b for b in others if b in a.household]
                if not others:
                    continue
                rel = pa.relations
                foes = [b for b in others if b.person.id in rel and rel[b.person.id].warmth < FOE]
                friendly = [b for b in others if b not in foes]
                # Two people who can't stand each other in the same room
                if foes and self.rng.random() < 0.02:
                    f = foes[0]
                    pa.rel(f.person).nudge(-0.02)
                    f.person.rel(pa).nudge(-0.02)
                    pa.change_mood(-0.02)
                    self.log("friction", f"{pa.first_name} pointedly ignored {f.person.first_name} "
                             f"at {where}", [pa.id, f.person.id])
                if not friendly:
                    continue
                # Friends who made plans together are sure to talk
                adata = a.activity.data if a.activity else {}
                appt = adata.get("appt")
                planned = [b for b in friendly if appt is not None and b.activity
                           and b.activity.data.get("appt") is appt]
                if planned and not appt.data.get("talked"):
                    appt.data["talked"] = True
                    self._talk(a, planned[0], where)
                    continue
                # Socially people seek out friends; at work and in clubs they
                # talk to whoever is there, including people they don't click with
                forced = kind in WORKPLACES or "club" in adata
                pull = 0.5 if forced else 3
                b = self.rng.choices(friendly, [1 + pull * max(0.0, pa.rel(o.person).warmth)
                                                for o in friendly])[0]
                pb = b.person
                chance = base * (0.3 + pa.extraversion) * (0.3 + pb.extraversion) \
                    * (1 + max(0.0, pa.rel(pb).warmth)) * (1 + 0.5 * pa.mood)
                bdata = b.activity.data if b.activity else {}
                same = bool(adata) and (
                    (adata.get("activity") is not None and adata.get("activity") == bdata.get("activity"))
                    or (adata.get("club") is not None and adata.get("club") is bdata.get("club"))
                    or (adata.get("event") is not None and adata.get("event") is bdata.get("event")))
                if same:
                    chance *= 2.5                 # doing the same thing together
                if self.rng.random() < chance:
                    self._talk(a, b, where)

    def _talk(self, a, b, where):
        pa, pb = a.person, b.person
        if (a.role == "child" and pa.age(self.now) < 6) or (b.role == "child" and pb.age(self.now) < 6):
            return                                # (little ones don't have conversations)
        before = (pa.rel(pb).label, pb.rel(pa).label)
        people = {pid: l.person for pid, l in self.by_id.items()}
        res = Conversation(pa, pb, self.catalog, self.now, place=where, rng=self.rng,
                           chemistry=self.chemistry(pa, pb), people=people).run()
        for l in (a, b):
            l.busy_until = self.tick + TALK_TICKS
            l.talks_today += 1
        if pa.rel(pb).warmth > 0.2 and pb.rel(pa).warmth > 0.2:
            a.last_social = b.last_social = self.tick
        self.talking[frozenset((pa.id, pb.id))] = self.tick + TALK_TICKS
        self.conversations.append((self.now, where, res))
        self.stats["conversations"] += 1
        after = (pa.rel(pb).label, pb.rel(pa).label)
        change = ""
        both = {"friendly": "now on friendly terms", "friend": "now friends",
                "close friend": "now close friends", "dislikes": "they don't get along",
                "rival": "now rivals"}
        if after != before and after[0] == after[1] and after[0] in both:
            change = f" ({both[after[0]]})"
        elif after != before:
            change = f" ({pa.first_name}: {after[0]}, {pb.first_name}: {after[1]})"
        gossip = ""
        if res.gossip:
            sp, li, about, sign, _ = res.gossip[0]
            gossip = f"; {sp.first_name} {'praised' if sign > 0 else 'bad-mouthed'} {about.first_name}"
        self.log("talk", f"{pa.name} and {pb.name} talked at {where}{change}{gossip}", [pa.id, pb.id])
        self.social.after_conversation(a, b)
        self.education.share_news(a, b)
        self.politics.talk(a, b)
        self.religion.talk(a, b)
        self.pets.talk(a, b)
        self.gossip.talk(a, b)
        # (what the town says about someone colours how people warm to them)
        pa.rel(pb).nudge(0.01 * (pb.reputation - 0.5))
        pb.rel(pa).nudge(0.01 * (pa.reputation - 0.5))

    # ---- describing a person (for the viewer) ----

    def doing(self, l):
        if l.driving:
            bus = l.driving
            return f"Driving the {bus.line.name} bus" + ("" if bus.in_service else " (not in service)")
        if l.bus:
            return f"On the {l.bus.line.name} bus to {l.ride_to}"
        if l.wait:
            return f"Waiting for {self.town.line(l.wait[1]).name} at {l.wait[0]}"
        if l.walk or l.loc is None:
            if l.legs and l.legs[0][0] == "bus":
                _, ln, fr, _to = l.legs[0]
                return f"Walking to {fr} for {self.town.line(ln).name} (going to {l.dest.name})"
            if l.visit is not None and l.visit.leaving:
                return f"Walking to {DEPOT_STOP} to catch the train home"
            if l.relief_for is not None:
                return f"Walking to take over the {l.relief_for.line.name} bus at {l.relief_for.stop}"
            return f"Walking to {l.dest.name}" if l.dest else "Walking"
        if l.activity:
            if self.tick < l.busy_until and l.activity.kind not in ("games",):
                return f"Talking ({l.activity.label})"
            return l.activity.label
        return f"At {l.loc.name}"

    def category(self, l):
        """Colour group for drawing."""
        if l.driving:
            return "work"
        if l.bus or l.wait or l.walk or l.loc is None:
            return "travel"
        k = l.activity.kind if l.activity else "home"
        if k == "games" and l.loc is l.home:
            return "social"
        return {"sleep": "sleep", "morning": "home", "home": "home", "home_leisure": "home",
                "work": "work", "study": "work", "course": "work", "hobby": "outdoor", "park": "outdoor",
                "groceries": "shopping", "shop": "shopping", "cafe": "social", "bar": "social",
                "games": "social", "cinema": "culture", "library": "culture",
                "party": "social", "club_quiz": "social", "club_books": "social",
                "event": "social", "bank": "shopping", "boat": "travel",
                "team_bus": "travel", "vote": "social", "service": "social",
                "restaurant": "social", "dinner": "social", "garden": "shopping",
                "petshop": "shopping", "vet": "shopping", "dogwalk": "outdoor", "gym": "outdoor",
                "school": "work", "kindergarten": "work", "teenwork": "work", "dropoff": "travel",
                "funeral": "culture", "grave": "outdoor", "build": "work", "materials": "shopping",
                "doctor": "shopping", "viewing": "shopping", "christmas": "home", "class": "outdoor",
                "photoshop": "shopping", "club_photo": "social", "exhibition": "culture"}.get(k, "home")
