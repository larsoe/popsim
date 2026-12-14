"""
health.py - Colds and flu, injuries, long-term conditions, fitness and the gym.

Illness: colds go round all year, flu in autumn and winter (most in winter).
People catch them from those they spend time with indoors, more easily when
they are unfit. A cold lasts a few days (most keep going, some take a day
off); flu keeps people at home for most of a week, and many see a doctor at
the Health Centre. Sick days are paid (80%) by the town.

Injuries: sport and hard outdoor hobbies now and then cause a sprain or a
strain: a visit to the Health Centre and a couple of weeks without sport.

Long-term conditions (made up for the simulation; about one adult in eight,
more among the old): a check-up at the Health Centre every four weeks; some
rule out hard exercise.

Fitness (0..1) rises with exercise (the gym, sport, hiking, dog walks) and
slowly falls without it. Fit people have more energy and catch less.

Fjord Fitness (Central Station): members pay every 4 weeks; others pay per
visit. Classes (spinning, yoga, strength, climbing) at set times, led by the
instructors on the staff; keen members book a personal trainer.
"""

from gametime import TICKS_PER_DAY, DAYS_PER_SEASON

H = TICKS_PER_DAY // 24
ILLNESS = {   # kind: (days min, max, stays home, contagion per hour together)
    "a cold": (3, 6, 0.25, 0.0012),
    "flu": (5, 9, 1.0, 0.0025),
}
INJURIES = ["a sprained ankle", "a strained back", "a twisted knee", "a sore shoulder", "a broken wrist"]
CONDITIONS = {   # kind: rules out hard exercise
    "asthma": False, "diabetes": False, "a bad back": True, "arthritis": True, "a heart condition": True,
}
DOCTOR_FEE = 250
MEMBERSHIP = 450               # kr every 4 weeks
VISIT = 120
TRAINER = 400
CLASSES = {   # weekday: (start hour, class)
    0: (18, "Spinning"), 1: (18, "Yoga"), 2: (18, "Spinning"), 3: (18, "Yoga"),
    4: (18, "Spinning"), 5: (10, "Strength"), 6: (11, "Yoga"),
}
EXERCISE = {"hobby", "club", "gym", "dogwalk", "hobby_team"}


class Health:
    def __init__(self, world):
        self.world = world
        rng = world.rng
        for l in world.lives:
            self.setup(l)

    def setup(self, l):
        w, rng = self.world, self.world.rng
        p = l.person
        age = p.age(w.now)
        sporty = max(0.0, p.interest("Exercise")) if hasattr(p, "interest") else 0.0
        p.fitness = max(0.05, min(1.0, 0.55 - 0.006 * (age - 30) + 0.35 * sporty + rng.gauss(0, 0.12)))
        if l.role != "visitor" and age >= 18 and rng.random() < 0.06 + 0.002 * max(0, age - 30):
            p.condition = rng.choice(sorted(CONDITIONS))
            p.checkup_day = w.now.total_days + rng.randint(0, 27)
        l.gym = None if l.role == "visitor" else (
            w.now.total_days + rng.randint(0, 27) if sporty > 0.3 and rng.random() < 0.6 else None)

    # ---- the state of someone ----

    def ill(self, p):
        return p.illness is not None and p.illness[1] > self.world.now.total_days

    def staying_home(self, l, date):
        """Too ill to go out today?"""
        p = l.person
        if p.illness is None or p.illness[1] <= date.total_days:
            return False
        kind = p.illness[0]
        return kind == "flu" or p.illness[2]

    def can_exercise(self, p, hard=False):
        today = self.world.now.total_days
        if p.injury is not None and p.injury[1] > today:
            return False
        if self.ill(p):
            return False
        if hard and p.condition and CONDITIONS.get(p.condition):
            return False
        return True

    def needs_doctor(self, l, date):
        p = l.person
        today = date.total_days
        if p.illness is not None and p.illness[0] == "flu" and not p.illness[3] and p.illness[1] > today:
            return f"to see a doctor about the flu"
        if p.injury is not None and p.injury[1] > today and not p.injury[2]:
            return f"to have {p.injury[0]} looked at"
        if p.condition and p.checkup_day <= today and date.weekday_index < 5:
            return "a check-up"
        return None

    def describe(self, l):
        p = l.person
        today = self.world.now.total_days
        bits = []
        if p.illness is not None and p.illness[1] > today:
            bits.append(f"has {p.illness[0]}")
        if p.injury is not None and p.injury[1] > today:
            bits.append(f"{p.injury[0]} ({p.injury[1] - today} days to go)")
        fit = "very fit" if p.fitness > 0.75 else "fit" if p.fitness > 0.5 else "not very fit" if p.fitness > 0.25 else "unfit"
        bits.append(fit)
        if p.condition:
            bits.append(f"lives with {p.condition}")
        if l.gym is not None:
            bits.append("gym member")
        return "Health: " + ", ".join(bits)

    # ---- every hour: catching things ----

    def tick(self):
        w, rng = self.world, self.world.rng
        tod = w.now.tick_of_day
        if tod % 6:
            return
        today = w.now.total_days
        places = {}
        for l in w.lives:
            if l.loc is not None and l.loc.kind not in ("nature",):
                places.setdefault(l.loc, []).append(l)
        for place, here in places.items():
            sick = [l for l in here if l.person.illness is not None and l.person.illness[1] > today]
            if not sick or len(here) < 2:
                continue
            for l in here:
                p = l.person
                if p.illness is not None and p.illness[1] > today - 20:
                    continue                      # ill now, or just had something (immune for a while)
                for s in sick:
                    kind = s.person.illness[0]
                    chance = ILLNESS[kind][3] * (1.4 - 0.8 * p.fitness)
                    if rng.random() < chance:
                        self.catch(l, kind, f"from {s.person.first_name}")
                        break

    def catch(self, l, kind, how=""):
        w, rng = self.world, self.world.rng
        p = l.person
        today = w.now.total_days
        lo, hi, home, _ = ILLNESS[kind]
        days = rng.randint(lo, hi)
        p.illness = [kind, today + days, rng.random() < home, False]
        p.energy = max(0.0, p.energy - 0.2)
        p.change_mood(-0.08)
        w.diary(l, f"Caught {kind}" + (f" ({how})" if how else ""))
        w.stats["illnesses"] += 1
        if kind == "flu":
            w.stats["flu"] += 1

    def injure(self, l, what):
        w, rng = self.world, self.world.rng
        p = l.person
        today = w.now.total_days
        injury = rng.choice(INJURIES)
        p.injury = [injury, today + rng.randint(6, 20), False]
        p.change_mood(-0.1)
        w.log("health", f"{p.name} got {injury} ({what})", [p.id])
        w.stats["injuries"] += 1

    # ---- every day ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        flu_season = {"Winter": 1.0, "Fall": 0.35, "Spring": 0.1, "Summer": 0.0}[date.season]
        cold_season = {"Winter": 1.6, "Fall": 1.2, "Spring": 1.0, "Summer": 0.5}[date.season]
        for l in w.lives:
            p = l.person
            # brought in from outside town
            if p.illness is None or p.illness[1] <= today - 20:
                if rng.random() < 0.0015 * cold_season:
                    self.catch(l, "a cold")
                elif rng.random() < 0.0012 * flu_season:
                    self.catch(l, "flu")
            if p.illness is not None and p.illness[1] == today:
                w.diary(l, f"Over {p.illness[0]}")
                p.change_mood(0.05)
            if p.injury is not None and p.injury[1] == today:
                w.diary(l, f"{p.injury[0].capitalize()} has healed")
            # fitness slowly fades without exercise; energy follows fitness
            p.fitness = max(0.05, p.fitness - 0.004)
            p.energy = min(1.0, p.energy + 0.03 * (p.fitness - 0.4))
            # sick pay for workers off ill (80%, paid by the town)
            if l.role == "worker" and l.job is not None and self.staying_home(l, date) \
                    and date.weekday_index in l.job.days:
                from economy import WAGE
                pay = 0.8 * WAGE.get(l.job.title, 1000)
                p.receive(pay, "Sick pay (80%)", "Town Hall")
                w.politics._book("sick pay", -pay)
                w.stats["sick days"] += 1
            # the gym: membership every 4 weeks (or cancel it)
            if l.gym is not None and l.gym <= today:
                gym = w.town.by_kind["gym"][0]
                keep = p.money > MEMBERSHIP + 1500 and (p.interest("Exercise") > 0.1 or rng.random() < 0.7)
                if keep and w.economy.sale(gym, MEMBERSHIP, p, what=f"Membership: {p.name}", stock=False):
                    p.spend(MEMBERSHIP, "Gym membership (4 weeks)", gym.name)
                    l.gym = today + DAYS_PER_SEASON
                else:
                    l.gym = None
                    w.diary(l, f"Cancelled the membership at {gym.name}")
            elif l.gym is None and l.role != "visitor" and date.weekday_index == 0 and \
                    p.interest("Exercise") > 0.2 and p.money > 4000 and rng.random() < 0.02:
                l.gym = today                       # joins (paid tomorrow's round)
                w.log("health", f"{p.name} joined {w.town.by_kind['gym'][0].name}", [p.id])

    # ---- visits ----

    def at_doctor(self, l, place):
        w = self.world
        p = l.person
        today = w.now.total_days
        why = []
        if p.illness is not None and p.illness[0] == "flu" and p.illness[1] > today:
            p.illness[3] = True
            p.illness[1] = max(today + 1, p.illness[1] - 1)   # (rest and good advice)
            why.append("the flu")
        if p.injury is not None and p.injury[1] > today and not p.injury[2]:
            p.injury[2] = True
            why.append(p.injury[0])
        if p.condition and p.checkup_day <= today:
            p.checkup_day = today + DAYS_PER_SEASON
            why.append(f"a check-up ({p.condition})")
        if why:
            p.spend(DOCTOR_FEE, "Doctor's visit", place.name)
            w.diary(l, f"Saw a doctor at {place.name} about " + " and ".join(why))
            w.stats["doctor visits"] += 1

    def at_gym(self, l, place, label):
        w, rng = self.world, self.world.rng
        p = l.person
        if l.gym is None:
            if not w.economy.sale(place, VISIT, p, what=f"A visit: {p.name}", stock=False):
                return
            p.spend(VISIT, "A visit to the gym", place.name)
        if "trainer" in label:
            if w.economy.sale(place, TRAINER, p, what=f"Personal trainer: {p.name}", stock=False):
                p.spend(TRAINER, "A session with a personal trainer", place.name)
                p.fitness = min(1.0, p.fitness + 0.02)
        p.fitness = min(1.0, p.fitness + 0.03)
        p.change_mood(0.04)
        p.energy = max(0.0, p.energy - 0.08)
        hard = "Spinning" in label or "Strength" in label or "Climbing" in label
        if rng.random() < (0.006 if hard else 0.002) * (1.3 - p.fitness):
            self.injure(l, f"at {place.name}")
        w.diary(l, f"{label} (fitness {p.fitness:.2f})")

    def exercised(self, l, intensity):
        """After a hobby, a club meeting, a game or a dog walk."""
        p = l.person
        gain = {"High": 0.03, "Medium": 0.02, "Low": 0.008}.get(intensity, 0.005)
        p.fitness = min(1.0, p.fitness + gain)
        if intensity == "High" and self.world.rng.random() < 0.01 * (1.3 - p.fitness):
            self.injure(l, "doing sport")

    # ---- for the planner ----

    def gym_option(self, life, date, hour):
        """(weight, label) for a visit to the gym, or None."""
        p = life.person
        if not self.can_exercise(p) or life.role == "visitor":
            return None
        cls = CLASSES.get(date.weekday_index)
        member = life.gym is not None
        w = (1.1 if member else 0.12) * (0.4 + max(0.0, p.interest("Exercise")))
        if w < 0.05:
            return None
        if cls and abs(hour - cls[0]) < 1 and (cls[1] != "Climbing" or self.can_exercise(p, hard=True)):
            return w * 1.3, f"{cls[1]} class at Fjord Fitness"
        if member and p.interest("Exercise") > 0.5 and p.money > 5000 and self.world.rng.random() < 0.15:
            return w, "Session with a personal trainer at Fjord Fitness"
        return w, "Working out at Fjord Fitness"
