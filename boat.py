"""
boat.py - The weekend boat.

Every Friday at 18:00 a boat leaves the Ferry Quay at the Harbour with up
to 20 passengers and its 5 crew (townspeople with the job "boat crew"),
and sails out of sight. It comes back on Sunday at 18:00.

  - Tickets cost 10 000 kr and must be booked ahead (Monday to Friday).
    Tickets still unsold on Friday morning go on sale at 30% off.
  - People go only if they can afford it, and not every week. Couples nearly
    always go together; people also bring flatmates or close friends, or go
    alone and meet people on board.
  - On the boat and on holiday people talk a lot, and it matters more: what
    a conversation does to a relationship (good or bad) counts 2.5 times.
  - They come back rested: energy up, mood up.
  - Booked passengers who aren't at the quay by 18:00 miss the boat.
"""

from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY

TICKET = 10000
DISCOUNT = 0.3
SEATS = 20
H = TICKS_PER_DAY // 24
DEPART = (4, 18 * H)          # Friday 18:00
RETURN = (6, 18 * H)          # Sunday 18:00
AMPLIFY = 2.5                 # how much more conversations count on holiday
HOLIDAY = ["a day by the sea", "a walk in the old town", "a long lunch", "swimming",
           "a boat trip to the islands", "a market", "a museum", "dinner and dancing",
           "a hike along the coast", "a lazy morning in the sun"]


@dataclass(eq=False)
class Trip:
    friday: int                                   # day number of the Friday it leaves
    groups: list = field(default_factory=list)    # [[person ids]] booked together
    paid: dict = field(default_factory=dict)      # person id -> price
    members: list = field(default_factory=list)   # Lives on board (passengers and crew)
    crew: list = field(default_factory=list)

    @property
    def booked(self):
        return [pid for g in self.groups for pid in g]


class Boat:
    def __init__(self, world):
        self.world = world
        self.trips = {}               # friday day -> Trip
        self.away = None              # the Trip out at sea now
        self.last_trip = {}           # person id -> day they last went

    @property
    def quay(self):
        return self.world.town.by_kind["quay"][0]

    def trip_for(self, date):
        """The trip leaving this week's Friday (from Monday to Friday)."""
        wd = date.weekday_index
        if wd > 4:
            return None
        friday = date.total_days + (4 - wd)
        if friday not in self.trips:
            self.trips[friday] = Trip(friday)
            for k in [k for k in self.trips if k < friday - 14]:
                del self.trips[k]
        return self.trips[friday]

    def booked_today(self, life, date):
        """Is this person sailing today (a Friday)?"""
        trip = self.trips.get(date.total_days)
        return trip is not None and life.person.id in trip.booked

    def seats_left(self, trip):
        return SEATS - len(trip.booked)

    # ---- booking (every morning, before the day is planned) ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        trip = self.trip_for(date)
        if trip is None or self.quay.closed:
            return
        friday = date.weekday_index == 4
        price = round(TICKET * (1 - DISCOUNT)) if friday else TICKET
        # (the boat's crew and bus drivers can't get the weekend off)
        crew = {l.person.id for l in w.lives if l.job and l.job.place.kind in ("quay", "depot")}
        cands = [l for l in w.lives if l.role not in ("visitor",) and l.person.age(date) >= 18
                 and l.person.id not in trip.booked and l.person.id not in crew
                 and date.total_days - self.last_trip.get(l.person.id, -99) >= 21]
        rng.shuffle(cands)
        for l in sorted(cands, key=lambda l: l.person.id):
            if self.seats_left(trip) <= 0:
                break
            if l.person.id in trip.booked or not self._can_go(l, price, date):
                continue
            p = l.person
            want = (0.035 if friday else 0.01) * (0.6 + p.openness) * (1.6 if p.energy < 0.45 else 1.0) \
                * (1.3 - 0.6 * p.thrift) * (3.0 if w.ambitions.wants(l, "boat") else 1.0)
            if rng.random() >= want:
                continue
            group = [l] + self._company(l, trip, price, date, crew)
            self._book(trip, group, price, friday)

    def _can_go(self, l, price, date):
        p = l.person
        rent = self.world.housing.share(l) if l.home.kind == "home" else 0
        return p.money + p.savings >= price * 1.4 + 2 * rent

    def _company(self, l, trip, price, date, crew):
        """Who comes along: the partner (nearly always), sometimes flatmates and
        close friends who can afford it."""
        w, rng = self.world, self.world.rng
        p = l.person
        out = []
        partner = w.social.partner_of(l)
        free = self.seats_left(trip) - 1

        def ok(o):
            return (o.person.id not in trip.booked and o.person.id not in crew and o is not l
                    and o.role != "visitor" and o not in out and o.person.age(date) >= 18)
        if partner is not None and ok(partner) and free > 0 and rng.random() < 0.9:
            if self._can_go(partner, price, date) or p.money + p.savings >= 2 * price * 1.3:
                out.append(partner)
                free -= 1
        for m in sorted(l.household, key=lambda m: m.person.id):
            if free > 0 and ok(m) and self._can_go(m, price, date) and rng.random() < 0.3:
                out.append(m)
                free -= 1
        friends = sorted((w.by_id[pid] for pid, r in p.relations.items()
                          if r.warmth > 0.55 and pid in w.by_id), key=lambda o: -p.rel(o.person).warmth)
        for f in friends[:5]:
            if free > 0 and ok(f) and f.person.rel(p).warmth > 0.45 and self._can_go(f, price, date) \
                    and rng.random() < 0.25:
                out.append(f)
                free -= 1
        return out

    def _book(self, trip, group, price, discount):
        w = self.world
        e = w.economy
        payer = group[0].person
        for l in group:
            p = l.person
            who = p if self._can_go(l, price, w.now) else payer
            w.housing._take(who, price, "Ticket for the weekend boat" + (f" ({p.first_name})" if who is not p else ""),
                            self.quay.name)
            e.sale(self.quay, price, p, stock=False)
            trip.paid[p.id] = price
        trip.groups.append([l.person.id for l in group])
        names = " and ".join(l.person.first_name for l in group) if len(group) <= 3 else \
            ", ".join(l.person.first_name for l in group[:-1]) + " and " + group[-1].person.first_name
        kr = f"{price:,}".replace(",", " ")
        deal = f" (last-minute, {kr} kr each)" if discount else f" ({kr} kr each)"
        w.log("boat", f"{names} booked the weekend boat{deal}", [l.person.id for l in group],
              places=[self.quay])

    # ---- sailing ----

    def tick(self):
        w = self.world
        wd, tod = w.now.weekday_index, w.now.tick_of_day
        if (wd, tod) == DEPART:
            self._depart()
        elif (wd, tod) == RETURN and self.away is not None:
            self._return()
        elif self.away is not None and tod % 3 == 0 and 8 * H <= tod < 24 * H - 1:
            self._holiday()

    def _depart(self):
        w = self.world
        trip = self.trips.get(w.now.total_days)
        if trip is None:
            return
        on_board, missed = [], []
        for pid in trip.booked:
            l = w.by_id.get(pid)
            if l is None:
                continue
            (on_board if l.loc is self.quay else missed).append(l)
        crew = [l for l in w.lives if l.job and l.job.place is self.quay and l.loc is self.quay]
        for l in missed:
            l.person.change_mood(-0.25)
            w.log("boat", f"{l.person.name} missed the weekend boat (the ticket is lost)", [l.person.id],
                  places=[self.quay])
        if not on_board:
            return
        trip.crew = crew
        trip.members = on_board + crew
        for l in trip.members:
            w._finish(l)                      # (the crew get paid for the weekend)
            l.away = trip
            self.last_trip[l.person.id] = w.now.total_days
            w.lives.remove(l)
            w.by_id.pop(l.person.id, None)
            l.loc = None
            l.walk = None
            l.activity = None
        self.away = trip
        w.stats["boat trips"] += 1
        w.log("boat", f"The weekend boat left the Harbour with {len(on_board)} passengers"
              + (f" and {len(crew)} crew" if crew else ""), [l.person.id for l in trip.members],
              places=[self.quay])

    def _holiday(self):
        """Holiday days: they do things together and talk; it all counts more."""
        w, rng = self.world, self.world.rng
        trip = self.away
        members = trip.members
        if len(members) < 2:
            return
        tod = w.now.tick_of_day
        if tod == 10 * H:
            for g in trip.groups:
                ls = [w.everyone[pid] for pid in g if w.everyone.get(pid) in members]
                if ls:
                    what = rng.choice(HOLIDAY)
                    w.log("holiday", f"Holiday: {what}", [l.person.id for l in ls])
        for l in members:
            p = l.person
            p.energy = min(1.0, p.energy + 0.025)
            p.change_mood(0.004)
        group_of = {pid: g for g in trip.groups for pid in g}
        for _ in range(max(1, len(members) // 5)):
            a = rng.choice(members)
            mine = [w.everyone[pid] for pid in group_of.get(a.person.id, [])
                    if pid != a.person.id and w.everyone.get(pid) in members]
            b = rng.choice(mine) if mine and rng.random() < 0.5 else rng.choice(members)
            if b is a:
                continue
            pa, pb = a.person, b.person
            before = (pa.rel(pb).warmth, pb.rel(pa).warmth)
            where = "on the boat" if w.now.weekday_index == 4 or (
                w.now.weekday_index == 6 and tod >= 15 * H) else "on holiday"
            w._talk(a, b, where)
            for rel, b0 in ((pa.rel(pb), before[0]), (pb.rel(pa), before[1])):
                rel.warmth = max(-1.0, min(1.0, rel.warmth + (rel.warmth - b0) * (AMPLIFY - 1)))

    def _return(self):
        w = self.world
        trip = self.away
        self.away = None
        quay = self.quay
        for l in trip.members:
            l.away = None
            w.lives.append(l)
            w.by_id[l.person.id] = l
            l.loc = quay
            l.pos = l.prev_pos = w.place_pos(l, quay)
            l.trail = [(0.0, l.pos)]
            l.arrived = w.tick
            p = l.person
            p.energy = min(1.0, p.energy + 0.3)
            p.change_mood(0.1)
            w.planner.plan_day(l, w.now.start_of_day(), w)
            l.activity = None
        w.log("boat", f"The weekend boat is back with {len(trip.members)} people, rested and sunburnt",
              [l.person.id for l in trip.members], places=[quay])
