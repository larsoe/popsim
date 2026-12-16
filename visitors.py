"""
visitors.py - Guests at the Harbour Hotel and campers at Parkside Campsite.

Tourists and business travellers come by train to Central Station, walk to
the hotel, and stay 1-5 nights (business travellers on weekdays, 1-2 nights;
more tourists in summer and at weekends). The hotel has 10 rooms.

While here they live like the locals' days off: cafés, the pub, the beach,
the forest, shops, the cinema, and they talk to people. On their last day
they check out at 11:00 and walk to the station. A visitor who has made
friends here (or started seeing someone) may decide to move to town instead.

Campers come the same way and pitch a tent at Parkside Campsite, south of
South Park (12 pitches, open all year, but hardly anyone camps in winter). They
stay 1-4 nights, mostly in summer and at weekends. Festivals, the national
day and a baseball final bring many more guests to both.
"""

from dataclasses import dataclass

from gametime import TICKS_PER_DAY

ROOMS = 10
ROOM_PRICE = 900                  # kr a night
H = TICKS_PER_DAY // 24
SEASON = {"Spring": 1.0, "Summer": 1.8, "Fall": 0.8, "Winter": 0.6}
PITCHES = 12
PITCH_PRICE = 250                 # kr a night
CAMP_SEASON = {"Spring": 0.9, "Summer": 2.6, "Fall": 0.6, "Winter": 0.12}


@dataclass(eq=False)
class Visit:
    kind: str                     # "tourist", "business" or "camper"
    leave_day: int
    arrive: int                   # tick they arrive at the station
    leaving: bool = False
    place: object = None          # the hotel or the campsite
    price: int = ROOM_PRICE       # a night


class Visitors:
    def __init__(self, world):
        self.world = world
        self.pending = []         # (tick, Life) arriving today

    @property
    def hotel(self):
        return self.world.town.by_kind["hotel"][0]

    @property
    def campsite(self):
        return self.world.town.by_kind["campsite"][0]

    def guests(self, place=None):
        return [l for l in self.world.lives if l.role == "visitor"
                and (place is None or (l.visit is not None and l.visit.place is place))]

    def big_days(self, date, ahead=3):
        """Festivals, the national day or a home final in the next few days."""
        w = self.world
        today = date.total_days
        big = {"festival_town", "national"}
        for ev in w.social.events:
            if today <= ev.day <= today + ahead and not ev.cancelled:
                if ev.kind in big or (getattr(ev, "game", None) is not None and ev.game.final):
                    return True
        return False

    def daily(self, date):
        """At midnight: charge the night, and who arrives today."""
        w, rng = self.world, self.world.rng
        e = w.economy
        for l in self.guests():
            v = l.visit
            if v.leave_day > date.total_days:
                e.sale(v.place, v.price, l.person, what=f"A night: {l.person.name}")
                l.person.spend(v.price, "A night's stay", v.place.name)
        wd = date.weekday_index
        boost = 3.0 if self.big_days(date) else 1.0
        for place, cap, kinds in (
                (self.hotel, ROOMS,
                 (("tourist", 1.1 * SEASON[date.season] * (1.6 if wd in (4, 5) else 1.0) * boost),
                  ("business", 0.9 if wd < 4 else 0.1))),
                (self.campsite, PITCHES,
                 (("camper", 0.8 * CAMP_SEASON[date.season] * (1.8 if wd in (4, 5) else 1.0) * boost),))):
            if place.closed:
                continue
            free = cap - len(self.guests(place)) - sum(1 for _, l in self.pending if l.visit.place is place)
            for kind, rate in kinds:
                n = sum(1 for _ in range(6) if rng.random() < rate / 6)
                for _ in range(n):
                    if free <= 0:
                        break
                    free -= 1
                    nights = rng.randint(1, 2) if kind == "business" else \
                        rng.randint(1, 4) if kind == "camper" else rng.randint(2, 5)
                    self._book(kind, date, nights, place)

    def _book(self, kind, date, nights, place=None):
        w, rng = self.world, self.world.rng
        from routine import Life, init_life
        p = w.factory.create(w.now)
        while p.age(w.now) < 20:
            p = w.factory.create(w.now)
        place = place or self.hotel
        price = PITCH_PRICE if place.kind == "campsite" else ROOM_PRICE
        p.money = rng.uniform(4000 if kind == "camper" else 8000, 25000) + price * nights
        p.savings = 0.0
        p.thrift = rng.random()
        life = Life(person=p, home=place, household=[], role="visitor",
                    chronotype=rng.randint(-4, 4),
                    jitter=(rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45)))
        life.household.append(life)
        init_life(life, w.town, w.now, rng)
        arrive = date.ticks + rng.randint(9 * H, 19 * H)
        life.visit = Visit(kind, date.total_days + nights, arrive, place=place, price=price)
        life.food = nights * 2 if kind == "camper" else 0       # (campers bring food for the stove)
        p.hunger = rng.uniform(0.2, 0.5)
        self.pending.append((arrive, life))

    def tick(self):
        """Arrivals at the station; check-outs at 11:00 on the last day."""
        w = self.world
        for item in [x for x in self.pending if x[0] <= w.tick]:
            self.pending.remove(item)
            self._arrive(item[1])
        if w.now.tick_of_day < 11 * H:
            return
        today = w.now.total_days
        for l in self.guests():
            v = l.visit
            if v.leave_day <= today and not v.leaving and l.loc is not None and not l.driving:
                if self._stays(l):
                    continue
                v.leaving = True
                w.depart_by_train(l)

    def _arrive(self, life):
        w = self.world
        w.add_life(life)
        v = life.visit
        w.economy.sale(v.place, v.price, life.person, what=f"A night: {life.person.name}")
        life.person.spend(v.price, "A night's stay", v.place.name)
        w.planner.plan_day(life, w.now.start_of_day(), w)
        what = "on business" if v.kind == "business" else "camping" if v.kind == "camper" else "on holiday"
        nights = life.visit.leave_day - w.now.total_days
        w.stats[f"visitors arrived {v.kind}"] += 1
        w.arrive_by_train(life)
        w.log("visitors", f"{life.person.name} arrived {what}, staying {nights} "
              f"night{'s' if nights != 1 else ''} at {v.place.name}", [life.person.id],
              places=[v.place])

    def _stays(self, l):
        """Made friends (or fell for someone)? Some stay for good."""
        w, rng = self.world, self.world.rng
        p = l.person
        friends = sum(1 for pid, r in p.relations.items() if r.warmth > 0.4 and r.meetings >= 2
                      and pid in w.by_id and w.by_id[pid].role != "visitor")
        dating = w.social.partner_of(l) is not None
        if not (dating or friends >= 2) or rng.random() > (0.8 if dating else 0.35):
            return False
        free = w.life_events.free_homes()
        if not free:
            return False
        from routine import assign_role
        home = min(free, key=lambda h: (w.housing.rent_of(h), h.id))
        l.visit = None
        l.role = "worker"
        assign_role(l, w.now, rng, w.vacancies)
        w.life_events._move(l, home, [])
        w.economy.setup_person(p)
        why = "fell for someone here" if dating else "made friends here"
        w.log("life", f"{p.name} {why} and moved to town ({home.name}, {l.describe_role()}) "
              f"instead of going home", [p.id])
        w.planner.plan_day(l, w.now.start_of_day(), w)
        return True
