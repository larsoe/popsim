"""
lifecycle.py - Lives change over time.

Every day:
  - Birthdays. Everyone ages (one year = 112 days). Outgoing people throw a
    party and invite their friends. Workers retire at 67.
  - Students graduate (around 26) and look for work.
  - The unemployed find jobs when there are vacancies; unhappy workers may
    switch jobs.
  - Now and then someone moves house, a newcomer moves to town, and a person
    who has been miserable and friendless for a long time leaves.
Romance (in social.py) uses move_in_together() and break_up() from here.
"""

from people import clamp
from routine import Life, init_life, assign_role
from gametime import TICKS_PER_HOUR as H


class LifeEvents:
    def __init__(self, world):
        self.world = world

    @property
    def rng(self):
        return self.world.rng

    # ---- homes ----

    def households_at(self, home):
        return {id(l.household) for l in self.world.lives if l.home is home}

    def free_homes(self):
        from housing import is_social
        homes = [p for p in self.world.town.places if p.kind == "home" and not is_social(p)]
        return [h for h in homes if h.capacity - len(self.households_at(h)) > 0]

    def _move(self, life, home, household, split=True):
        """Move a person to a home and household (a shared list)."""
        old = life.home
        left_behind = [m for m in life.household if m is not life] \
            if split and household is not life.household else []
        if life in life.household:
            life.household.remove(life)
        life.home = home
        life.household = household
        household.append(life)
        # today's remaining plan: go to the new home instead of the old one
        for b in life.plan:
            if b.place is old:
                b.place = home
        init_life(life, self.world.town, self.world.now, self.rng, favourites_only=True)
        if hasattr(self.world, "pets"):
            self.world.pets.moved(life, left_behind, home)

    def move_in_together(self, a, b):
        w = self.world
        pa, pb = a.person, b.person
        if a.home is b.home:
            pass
        elif len(a.household) == 1:
            self._move(a, b.home, b.household)
        elif len(b.household) == 1:
            self._move(b, a.home, a.household)
        else:
            free = self.free_homes()
            if not free:
                return
            home = min(free, key=lambda h: (h.x - a.home.x) ** 2 + (h.y - a.home.y) ** 2)
            hh = []
            self._move(a, home, hh)
            self._move(b, home, hh)
        pa.rel(pb).role = pb.rel(pa).role = "partner"
        pa.change_mood(0.2)
        pb.change_mood(0.2)
        w.log("romance", f"{pa.name} and {pb.name} moved in together at {a.home.name}", [pa.id, pb.id])

    def break_up(self, a, b):
        w = self.world
        pa, pb = a.person, b.person
        ra, rb = pa.rel(pb), pb.rel(pa)
        was = ra.role
        today = w.now.total_days
        ra.role = rb.role = "ex"
        ra.ended = rb.ended = today
        ra.warmth = clamp(ra.warmth - 0.35)
        rb.warmth = clamp(rb.warmth - 0.35)
        pa.change_mood(-0.35)
        pb.change_mood(-0.35)
        # Some bounce back quickly, others are heartbroken for a long time
        for p, r_other in ((pa, rb), (pb, ra)):
            hurt = 0.5 + 0.5 * max(0.0, r_other.warmth + 0.35) - 0.4 * p.extraversion
            p.heartbreak_until = today + (self.rng.randint(5, 15) if self.rng.random() > hurt
                                          else self.rng.randint(40, 100))
        self._take_sides(a, b)
        moved = ""
        if a.home is b.home:
            leaver = a if ra.warmth < rb.warmth else b
            free = [h for h in self.free_homes() if h is not a.home]
            homes = free or [p for p in w.town.places if p.kind == "home" and p is not a.home]
            home = self.rng.choice(homes)
            self._move(leaver, home, [])
            moved = f"; {leaver.person.first_name} moved out to {home.name}"
        what = "split up" if was == "partner" else "stopped seeing each other"
        w.log("romance", f"{pa.name} and {pb.name} {what}{moved}", [pa.id, pb.id])

    def _take_sides(self, a, b):
        """Friends of both take sides: they cool towards the other one."""
        w = self.world
        pa, pb = a.person, b.person
        sides = {pa.id: [], pb.id: []}
        for f in w.lives:
            q = f.person
            if f in (a, b) or f.role == "child":
                continue
            ra, rb = q.relations.get(pa.id), q.relations.get(pb.id)
            if not ra or not rb or ra.warmth < 0.3 or rb.warmth < 0.3:
                continue
            with_a = ra.warmth + 0.3 * w.chemistry(q, pa) > rb.warmth + 0.3 * w.chemistry(q, pb)
            side, other = (a, b) if with_a else (b, a)
            sides[side.person.id].append(f)
            q.rel(other.person).warmth = clamp(q.rel(other.person).warmth - 0.15)
            other.person.rel(q).warmth = clamp(other.person.rel(q).warmth - 0.06)
        parts = []
        for side in (a, b):
            fs = sides[side.person.id]
            if fs:
                names = ", ".join(f.person.first_name for f in fs[:4]) + (" and others" if len(fs) > 4 else "")
                parts.append(f"{names} stood by {side.person.first_name}")
        if parts:
            ids = [f.person.id for s in sides.values() for f in s] + [pa.id, pb.id]
            w.log("romance", "Friends took sides: " + "; ".join(parts), ids)

    # ---- daily ----

    def daily(self, date):
        w, rng = self.world, self.rng
        today = date.total_days
        for l in list(w.lives):
            if l.role == "visitor":
                continue
            p = l.person
            age = p.age(date)
            # Birthdays
            if p.born.day_of_year == date.day_of_year and p.born.total_days != today \
                    and not (p.fast and age < 19):    # (children's birthdays: family.py)
                w.log("life", f"{p.name} turned {age}", [p.id])
                p.change_mood(0.1)
                if l.role == "worker" and age >= 67:
                    self.retire(l)
                friends = sorted((w.by_id[pid] for pid, r in p.relations.items()
                                  if r.warmth > 0.3 and r.meetings and pid in w.by_id),
                                 key=lambda o: -p.rel(o.person).warmth)
                if p.extraversion > 0.35 and len(friends) >= 2 and l.role != "child":
                    place = l.favourite["bar"] if p.extraversion > 0.65 else l.home
                    w.social.invite(l, friends[:8], "party", today, reason="birthday",
                                    max_guests=6, data={"place": place})
            # Finding a job
            if l.role == "unemployed" and w.vacancies and rng.random() < 0.1:
                self.take_job(l)
            elif l.role == "worker" and l.job is not None and p.mood < -0.25 and w.vacancies \
                    and rng.random() < 0.01 and not l.job.owner:
                old = l.job
                if self.take_job(l):
                    w.vacancies.append(old)
            # Mood history (for leaving town)
            l.low_mood_days = l.low_mood_days + 1 if p.mood < -0.3 else 0
            friends_n = sum(1 for r in p.relations.values() if r.warmth > 0.3 and r.meetings)
            if l.low_mood_days >= 10 and friends_n == 0 and len(l.household) == 1 \
                    and rng.random() < 0.05:
                self.leave(l)
                continue
            # Moving house (singles, now and then)
            if len(l.household) == 1 and rng.random() < 0.002:
                free = [h for h in self.free_homes() if h is not l.home]
                if free:
                    friend_homes = [w.by_id[pid].home for pid, r in p.relations.items()
                                    if r.warmth > 0.4 and pid in w.by_id]
                    def score(h):
                        near = sum(1 for fh in friend_homes if fh.stop == h.stop)
                        return near + rng.random()
                    home = max(free, key=score)
                    self._move(l, home, [])
                    w.log("life", f"{p.name} moved to {home.name}", [p.id])
        # Newcomers
        if rng.random() < 0.06:
            self.newcomer()

    def retire(self, l):
        w = self.world
        if l.course is not None and l.course.sponsor is not None:
            l.course.sponsor.kept_for = None
        if l.job is not None and l.job.title == "mayor":
            l.job = None
            w.politics.mayor_left(l)
        l.course = None
        for b in w.ownership.businesses_of(l.person):     # (owners hand over or sell up)
            if b.place.id not in w.ownership.for_sale:
                w.ownership.step_down(b, l, "retiring")
        if l.job:
            l.job.owner = False
            w.vacancies.append(l.job)
        l.job = None
        l.role = "retired"
        w.log("life", f"{l.person.name} retired", [l.person.id])

    def take_job(self, l):
        """Take the best vacancy they are qualified for (see education.py);
        returns False if there is none."""
        w = self.world
        job = w.education.best_job(l)
        if job is None:
            return False
        w.vacancies.remove(job)
        l.job = job
        l.role = "worker"
        w.log("life", f"{l.person.name} started as {job.title} at {job.place.name}", [l.person.id])

    def newcomer(self):
        w = self.world
        free = self.free_homes()
        if not free:
            return
        p = w.factory.create(w.now)
        home = self.rng.choice(free)
        life = Life(person=p, home=home, household=[], role="worker",
                    chronotype=self.rng.randint(-6, 6),
                    jitter=(self.rng.uniform(-0.45, 0.45), self.rng.uniform(-0.45, 0.45)))
        life.household.append(life)
        assign_role(life, w.now, self.rng, w.vacancies)
        init_life(life, w.town, w.now, self.rng)
        from economy import START_MONEY
        p.money = self.rng.uniform(*START_MONEY[life.role])
        w.economy.setup_person(p)
        w.add_life(life)
        w.planner.plan_day(life, w.now.start_of_day(), w)
        w.log("life", f"{p.name} moved to town ({home.name}, {life.describe_role()})", [p.id])

    def leave(self, l):
        w = self.world
        w.economy.pay_wages(l)                    # (paid what they're owed, and the tax settled)
        if l.person.tax_owed > 0.5:
            w.economy.tax_bill(l.person, l.person.tax_owed, "Income tax (moving away)")
            w.politics._book("income tax", l.person.tax_owed)
            l.person.tax_owed = 0.0
        if l.course is not None and l.course.sponsor is not None:
            l.course.sponsor.kept_for = None
        if l.job is not None and l.job.title == "mayor":
            l.job = None
            w.politics.mayor_left(l)
        w.ownership.leaving(l)
        if l.job:
            l.job.owner = False
            w.vacancies.append(l.job)
        w.log("life", f"{l.person.name} moved away from town", [l.person.id])
        w.remove_life(l)
