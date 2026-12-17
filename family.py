"""
family.py - Families: relatives, children, and death.

Relatives
    Some people in town are related (parents and grown-up children,
    brothers and sisters). Everyone also has family elsewhere: parents,
    grandparents, brothers and sisters who aren't simulated (`Kin`), shown
    in the family tree (some of them long dead).

Children
    A man and a woman who live together can have a baby (she gets pregnant;
    how likely depends on her age, how much they both want children, money
    and how many they have already). Two women can have one with a donor;
    two men, and singles who really want a child, adopt (it takes a while).
    A pregnancy lasts PREGNANCY_DAYS; the baby is born at the Health Centre.
    Children age CHILD_SPEED times faster than adults until 18 (people.py).
    The parents take parental leave in turn (paid by the town); then the
    kindergarten (1-5, with a fee every 4 weeks), school (6-17), teens with
    a Saturday job; at 18 they finish school, look for work and move out
    when they can. Children cost money every day; the town pays a child
    benefit every 4 weeks.

Death
    Old age (the risk rises steeply after 70; life expectancy is about 83),
    illness (long-term conditions, flu in the old) and rare accidents (at
    work, at sea, climbing, on the road). Seriously ill people go to the
    hospital outside town first: some come back, some die there. A funeral
    follows a few days later (at their house of worship, or the cemetery
    chapel), then burial at Hilltop Cemetery. Family and friends grieve and
    visit the grave. Money, homes and businesses go to the partner, then the
    children; with no heirs in town, to relatives elsewhere.
"""

import math
from dataclasses import dataclass, field

from gametime import GameTime, TICKS_PER_DAY, DAYS_PER_YEAR, age_in_years
from people import CHILD_SPEED

H = TICKS_PER_DAY // 24
PREGNANCY_DAYS = 21           # (nine months, at children's speed)
LEAVE_DAYS = (16, 12)         # parental leave: the birth parent, then the other one
CHILD_COST = 45               # kr a day for each child (food, clothes)
KINDERGARTEN_FEE = 3000       # every 4 weeks
CHILD_BENEFIT = 1766          # every 4 weeks, for each child
POCKET_MONEY = 100            # a week, from 10
TEEN_PAY = 450                # a Saturday's work
KIN_ID = 1_000_000            # relatives elsewhere get ids from here
ADOPTION_DAYS = (40, 80)


@dataclass(eq=False)
class Kin:
    """A relative who lives elsewhere (or died before the story starts)."""
    id: int
    first_name: str
    last_name: str
    sex: str
    born: GameTime
    died: object = None
    mother: int = None
    father: int = None
    elsewhere: bool = True
    adopted: bool = False
    fast: bool = False

    @property
    def name(self):
        return f"{self.first_name} {self.last_name}"

    def age(self, now):
        return age_in_years(self.born, self.died or now)


@dataclass
class Grave:
    pid: int
    name: str
    born: str
    died: str
    cause: str
    day: int


@dataclass(eq=False)
class Funeral:
    pid: int
    name: str
    day: int
    start: int
    place: object
    mourners: set = field(default_factory=set)
    came: set = field(default_factory=set)


@dataclass(eq=False)
class HospitalStay:
    hospital: bool = True
    until: int = 0
    fate: str = "recover"     # or "die"
    cause: str = ""
    name: str = "in hospital"


def mortality(age):
    """Chance of dying within a year of age (old age and illness), roughly Norway's."""
    return min(0.6, 0.0004 + 0.012 * math.exp(0.105 * (age - 70)))


class Family:
    def __init__(self, world):
        self.world = world
        self.kin = {}                 # id -> Kin
        self.next_kin = KIN_ID
        self.graves = []
        self.funerals = []
        self.adoptions = {}           # person id -> day the child comes
        self.hospital = []            # lives away in hospital
        self.births = []              # (day, child id)
        self.deaths = []              # (day, person id, cause)
        self._setup()

    # ---- who's who ----

    def anyone(self, pid):
        """The Person (in town, moved away or dead) or Kin with this id."""
        if pid is None:
            return None
        l = self.world.everyone.get(pid)
        return l.person if l is not None else self.kin.get(pid)

    def minor(self, l):
        return l.role == "child"

    def children_of(self, pid):
        out = [l.person for l in self.world.everyone.values()
               if pid in (l.person.mother, l.person.father)]
        out += [k for k in self.kin.values() if pid in (k.mother, k.father)]
        return sorted(out, key=lambda p: (p.born.ticks, p.id if hasattr(p, "id") else 0))

    def siblings_of(self, p):
        if p.mother is None and p.father is None:
            return []
        ps = {x for x in (p.mother, p.father) if x is not None}
        return [c for c in {id(c): c for x in ps for c in self.children_of(x)}.values() if c is not p]

    def in_town(self, pid):
        l = self.world.by_id.get(pid)
        return l if l is not None and not getattr(l, "gone", False) else None

    def close_family(self, p):
        """People in town who are close family: partner, parents, children, siblings."""
        w = self.world
        ids = {p.mother, p.father} | {c.id for c in self.children_of(p.id) if hasattr(c, "id")}
        ids |= {s.id for s in self.siblings_of(p)}
        ids |= {pid for pid, r in p.relations.items() if r.role in ("partner", "dating")}
        return [w.by_id[i] for i in ids if i is not None and i in w.by_id]

    # ---- the start: relatives in town and elsewhere ----

    def _new_kin(self, sex, born, last, mother=None, father=None):
        w, rng = self.world, self.world.rng
        k = Kin(self.next_kin, w.factory._pick(sex), last, sex, born, mother=mother, father=father)
        self.next_kin += 1
        self.kin[k.id] = k
        # Have they died already?
        age = k.age(w.now)
        if age > 55:
            alive = 1.0 - min(1.0, max(0.0, (age - 60) / 38) ** 1.4)
            if rng.random() > alive:
                at = max(45, min(age, int(rng.gauss(80, 9))))
                k.died = GameTime(born.ticks + (at * DAYS_PER_YEAR + rng.randrange(DAYS_PER_YEAR)) * TICKS_PER_DAY)
                if k.died.ticks > w.now.ticks:
                    k.died = None
        return k

    def _years_before(self, born, years):
        rng = self.world.rng
        return GameTime(max(0, born.ticks - (years * DAYS_PER_YEAR + rng.randrange(DAYS_PER_YEAR)) * TICKS_PER_DAY))

    def _kin_parents(self, p):
        """Parents elsewhere for p (Person or Kin), and their parents too (once)."""
        rng = self.world.rng
        dad = self._new_kin("Male", self._years_before(p.born, rng.randint(24, 38)), p.last_name)
        mum = self._new_kin("Female", self._years_before(p.born, rng.randint(22, 36)),
                            self.world.factory._pick("last") if rng.random() < 0.5 else p.last_name)
        p.mother, p.father = mum.id, dad.id
        return mum, dad

    def give_kin(self, life):
        """Family elsewhere for someone new in town (and their grandparents)."""
        p = life.person
        if p.mother is not None or p.father is not None or p.fast:
            return
        rng = self.world.rng
        mum, dad = self._kin_parents(p)
        for par in (mum, dad):
            self._kin_parents(par)
        for _ in range(min(4, int(rng.expovariate(0.9)))):          # brothers and sisters elsewhere
            sex = rng.choice(("Male", "Female"))
            gap = rng.randint(-9, 9) or 2
            born = GameTime(max(0, p.born.ticks + gap * DAYS_PER_YEAR * TICKS_PER_DAY))
            if born.ticks >= self.world.now.ticks or born.ticks <= mum.born.ticks + 18 * DAYS_PER_YEAR * TICKS_PER_DAY:
                continue
            self._new_kin(sex, born, p.last_name, mother=mum.id, father=dad.id)

    def _setup(self):
        w, rng = self.world, self.world.rng
        now = w.now
        adults = [l for l in w.lives if l.role != "visitor"]
        for l in adults:
            l.person.wants_kids = round(min(1.0, max(0.0, rng.gauss(0.6, 0.28))), 2)
        # Parents and grown-up children in town
        olds = [l for l in adults if 45 <= l.person.age(now)]
        taken = set()
        for c in sorted(adults, key=lambda l: l.person.id):
            if rng.random() > 0.08 or c.person.id in taken:
                continue
            ca = c.person.age(now)
            fits = [o for o in olds if 22 <= o.person.age(now) - ca <= 40 and o is not c
                    and o.person.id not in taken and sum(1 for x in w.lives if o.person.id in
                                                        (x.person.mother, x.person.father)) < 3]
            if not fits:
                continue
            par = rng.choice(fits)
            pp = par.person
            if pp.sex == "Female":
                c.person.mother = pp.id
            else:
                c.person.father = pp.id
            mate = w.social.partner_of(par)
            if mate is not None and mate.person.sex != pp.sex and 18 <= mate.person.age(now) - ca <= 45:
                if mate.person.sex == "Female":
                    c.person.mother = mate.person.id
                else:
                    c.person.father = mate.person.id
            c.person.last_name = pp.last_name if pp.sex == "Male" or rng.random() < 0.5 else c.person.last_name
            taken.add(c.person.id)
        # Brothers and sisters in town
        free = [l for l in adults if l.person.mother is None and l.person.father is None]
        rng.shuffle(free)
        used = set()
        for a in free:
            if a.person.id in used or rng.random() > 0.07:
                continue
            sib = next((b for b in free if b is not a and b.person.id not in used
                        and abs(b.person.age(now) - a.person.age(now)) <= 9), None)
            if sib is None:
                continue
            used |= {a.person.id, sib.person.id}
            older = a if a.person.born.ticks < sib.person.born.ticks else sib
            mum, dad = self._kin_parents(older.person)
            other = sib if older is a else a
            other.person.mother, other.person.father = mum.id, dad.id
            other.person.last_name = older.person.last_name
            for par in (mum, dad):
                self._kin_parents(par)
        # In-town parents with one parent missing; and everyone's family elsewhere
        for l in adults:
            p = l.person
            if (p.mother is None) != (p.father is None):
                known = self.anyone(p.mother if p.mother is not None else p.father)
                other = self._new_kin("Male" if known.sex == "Female" else "Female",
                                      self._years_before(p.born, rng.randint(24, 36)),
                                      p.last_name)
                if known.sex == "Female":
                    p.father = other.id
                else:
                    p.mother = other.id
            self.give_kin(l)

    # ---- every day ----

    def daily(self, date):
        w = self.world
        today = date.total_days
        self._births(date)
        self._conceive(date)
        self._adopt(date)
        self._children(date)
        self._hospital(date)
        self._deaths(date)
        self._funerals_done(today)
        for l in w.lives:                             # parents and their children stay fond of each other
            if l.role == "child":
                p = l.person
                for pid in (p.mother, p.father):
                    o = w.by_id.get(pid)
                    if o is not None:
                        for x, y in ((p, o.person), (o.person, p)):
                            r = x.rel(y)
                            r.warmth = max(r.warmth, 0.4)
        for l in w.lives:                             # grief eases slowly
            g = l.person.grief
            if g:
                for pid, until in list(g.items()):
                    if today > until + 40:
                        del g[pid]
                    elif today <= until:
                        l.person.change_mood(-0.03)

    def tick(self):
        """Hourly: accidents."""
        w, rng = self.world, self.world.rng
        for l in list(w.lives):
            if l.role == "visitor" or rng.random() > 1 / (DAYS_PER_YEAR * 24 * 1100):
                continue
            b, loc = l.activity, l.loc
            if b is not None and b.kind == "work" and loc is not None and loc.kind in ("factory", "harbour", "quay"):
                cause = f"an accident at work at {loc.name}"
            elif b is not None and "climb" in (b.label or "").lower():
                cause = "a climbing accident"
            elif loc is not None and loc.kind == "nature" and "Beach" in loc.name:
                cause = f"drowned at {loc.name}"
            elif loc is None and l.legs:
                cause = "a road accident"
            elif loc is not None and loc.kind == "nature":
                cause = f"a fall at {loc.name}"
            else:
                continue                              # (home is safe enough)
            self.die(l, cause, sudden=True)

    # ---- having children ----

    @staticmethod
    def fertility(age):
        if 20 <= age < 30:
            return 1.0
        return {30: 0.85, 31: 0.8, 32: 0.75, 33: 0.7, 34: 0.65}.get(age, 0.45 if age < 38 else 0.2 if age < 42
                                                                   else 0.05 if age < 45 else 0.0) if age >= 20 else 0.0

    def kids_of(self, *pids):
        return [c for c in self.children_of(pids[0]) if hasattr(c, "relations")
                and (len(pids) == 1 or pids[1] in (c.mother, c.father))]

    def _couples(self):
        w = self.world
        seen = set()
        for l in w.lives:
            if l.role in ("visitor", "child"):
                continue
            m = w.social.partner_of(l)
            if m is None or m.home is not l.home or m.role == "child":
                continue
            key = tuple(sorted((l.person.id, m.person.id)))
            if key in seen:
                continue
            seen.add(key)
            r = l.person.relations.get(m.person.id)
            if r is None or r.role != "partner":
                continue
            yield l, m

    def _conceive(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for a, b in self._couples():
            pa, pb = a.person, b.person
            if pa.pregnant is not None or pb.pregnant is not None:
                continue
            women = [x for x in (a, b) if x.person.sex == "Female"]
            if not women:
                continue                              # (two men: adoption, below)
            if len(women) == 2:
                mum = max(women, key=lambda x: (self.fertility(x.person.age(date)) * (0.5 + x.person.wants_kids),
                                                -x.person.id))
            else:
                mum = women[0]
            mine = self.kids_of(pa.id, pb.id)
            if any(c.age(date) < 2 for c in mine):
                continue                              # (not with a baby or a toddler at home)
            kids = len(mine)
            want = (pa.wants_kids + pb.wants_kids) / 2
            if kids >= round(want * 3.2) or want < 0.2:
                continue
            money = sum(x.person.money + x.person.savings for x in a.household)
            ok = money > 20000 + 15000 * kids
            chance = 0.009 * self.fertility(mum.person.age(date)) * want * (1.0 if ok else 0.3)
            if len(women) == 2:
                chance *= 0.5                          # (a donor first)
            if rng.random() < chance:
                mum.person.pregnant = today + PREGNANCY_DAYS
                partner = b if mum is a else a
                mum.pregnancy_with = None if len(women) == 2 else partner.person.id
                mum.person.change_mood(0.3)
                partner.person.change_mood(0.25)
                how = " (with a donor)" if len(women) == 2 else ""
                w.log("family", f"{mum.person.name} and {partner.person.name} are expecting a baby{how}",
                      [mum.person.id, partner.person.id])

    def _births(self, date):
        w = self.world
        for l in list(w.everyone.values()):
            p = l.person
            if p.pregnant is None or getattr(l, "gone", False):
                continue
            if date.total_days >= p.pregnant:
                p.pregnant = None
                if l not in w.lives:                  # (away: born a day later)
                    p.pregnant = date.total_days + 1
                    continue
                dad = getattr(l, "pregnancy_with", None)
                self.add_child(l, dad, born_days_ago=0)

    def add_child(self, parent, other_id, born_days_ago=0, adopted=False):
        """A new child in parent's household (born now, or adopted at some age)."""
        w, rng = self.world, self.world.rng
        from routine import Life, init_life
        p = w.factory.create(w.now)
        p.born = GameTime(max(0, w.now.start_of_day().ticks - born_days_ago * TICKS_PER_DAY))
        p.fast = True
        p.adopted = adopted
        p.skill = {}
        p.owned = type(p.owned)()                     # (a baby owns nothing yet)
        p.money = 0.0
        p.savings = 0.0
        pp = parent.person
        other = self.anyone(other_id)
        if adopted:
            p.mother = pp.id if pp.sex == "Female" else (other_id if other is not None and other.sex == "Female" else None)
            p.father = pp.id if pp.sex == "Male" else (other_id if other is not None and other.sex == "Male" else None)
            if pp.sex == "Male" and other is not None and other.sex == "Male":
                p.mother, p.father = pp.id, other_id      # (two dads: both shown as parents)
        else:
            p.mother = pp.id
            p.father = other_id if other is not None and other.sex == "Male" else None
            if other is not None and other.sex == "Female":
                p.father = other_id                      # (two mums: both shown as parents)
        dad = self.anyone(p.father)
        p.last_name = dad.last_name if dad is not None and dad.sex == "Male" and rng.random() < 0.6 else pp.last_name
        p.wants_kids = round(min(1.0, max(0.0, rng.gauss(0.6, 0.28))), 2)
        life = Life(person=p, home=parent.home, household=parent.household, role="child",
                    chronotype=rng.randint(-6, 6),
                    jitter=(rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45)))
        parent.household.append(life)
        init_life(life, w.town, w.now, rng)
        w.economy.setup_person(p)
        w.add_life(life)
        life.loc = parent.home
        life.pos = parent.home.pos if hasattr(parent.home, "pos") else parent.pos
        for q in parent.household:
            if q is not life:
                r = q.person.rel(p)
                r.warmth = max(r.warmth, 0.8)
                p.rel(q.person).warmth = max(p.rel(q.person).warmth, 0.8)
                r.meetings = p.rel(q.person).meetings = 1
        w.planner.plan_day(life, w.now.start_of_day(), w)
        self.births.append((w.now.total_days, p.id))
        w.stats["births" if not adopted else "adoptions"] += 1
        parents = " and ".join(x.first_name for x in (pp, other) if x is not None and hasattr(x, "relations"))
        if adopted:
            w.log("family", f"{parents} adopted {p.first_name}, {p.age(w.now) or 'a baby'}"
                  + (" years old" if p.age(w.now) else ""), [pp.id, p.id])
        else:
            w.log("family", f"{pp.name} had a baby {'girl' if p.sex == 'Female' else 'boy'} at the Health "
                  f"Centre: {p.first_name} {p.last_name}" + (f" (with {other.first_name})"
                                                             if other is not None else ""), [pp.id, p.id])
        # Parental leave: the birth (or first) parent, then the other one
        today = w.now.total_days
        carers = [parent] + [x for x in parent.household if x is not parent and x.role not in ("child", "visitor")
                             and x.person.id == other_id]
        start = today
        for c, days in zip(carers, LEAVE_DAYS if len(carers) > 1 else (sum(LEAVE_DAYS),)):
            c.leave_from, c.leave_until = start, start + days - 1
            start += days
        for x in parent.household:
            x.person.change_mood(0.2)
        return life

    def _adopt(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for pid, day in list(self.adoptions.items()):
            l = self.in_town(pid)
            if l is None:
                del self.adoptions[pid]
            elif today >= day and l in w.lives:
                del self.adoptions[pid]
                m = w.social.partner_of(l)
                age_days = rng.randrange(0, int(4 * DAYS_PER_YEAR / CHILD_SPEED))
                self.add_child(l, m.person.id if m is not None and m.home is l.home else None,
                               born_days_ago=age_days, adopted=True)
        # New applications: two men, or a single person who really wants a child
        cands = []
        for a, b in self._couples():
            if a.person.sex == b.person.sex == "Male":
                cands.append((a, (a.person.wants_kids + b.person.wants_kids) / 2,
                              len(self.kids_of(a.person.id, b.person.id))))
        for l in w.lives:
            p = l.person
            if l.role in ("visitor", "child") or w.social.partner_of(l) is not None:
                continue
            if 30 <= p.age(date) <= 50 and p.wants_kids > 0.85 and not self.kids_of(p.id):
                cands.append((l, p.wants_kids - 0.3, 0))
        for l, want, kids in cands:
            p = l.person
            if p.id in self.adoptions or kids >= round(want * 2.5) or not 28 <= p.age(date) <= 52:
                continue
            money = sum(x.person.money + x.person.savings for x in l.household)
            if money > 40000 and rng.random() < 0.0015 * want:
                self.adoptions[p.id] = today + rng.randint(*ADOPTION_DAYS)
                w.log("family", f"{p.name} applied to adopt a child", [p.id])

    # ---- children's days, costs and growing up ----

    def on_leave(self, l, date):
        return getattr(l, "leave_from", 10 ** 9) <= date.total_days <= getattr(l, "leave_until", -1)

    def child_blocks(self, life, date):
        """The fixed parts of a child's day: kindergarten or school, a teen's Saturday job."""
        from routine import Block
        from town import HOLIDAYS
        w = self.world
        a = life.person.age(date)
        wd = date.weekday_index
        out = []
        holiday = date.total_days in HOLIDAYS
        if wd < 5 and not holiday:
            if 1 <= a < 6:
                kg = w.town.by_kind["kindergarten"][0]
                out.append(Block(8 * H, 16 * H, "kindergarten", kg, f"At {kg.name}"))
            elif 6 <= a < 18:
                school = w.town.by_kind["school"][0]
                end = 14 * H + 3 if a < 13 else 15 * H
                out.append(Block(8 * H + 3, end, "school", school, f"At school (year {a - 5})"))
        if wd == 5 and getattr(life, "teen_job", None) is not None and a >= 15:
            out.append(Block(10 * H, 15 * H, "teenwork", life.teen_job, f"Saturday job at {life.teen_job.name}"))
        return out

    def parent_blocks(self, life, date):
        """Kindergarten drop-off and pick-up for one of the parents (they take turns)."""
        from routine import Block
        from town import HOLIDAYS
        w = self.world
        if date.weekday_index >= 5 or date.total_days in HOLIDAYS or life.role in ("child", "visitor"):
            return []
        kids = [m for m in life.household if m.role == "child" and 1 <= m.person.age(date) < 6]
        if not kids:
            return []
        grown = sorted((m for m in life.household if m.role not in ("child", "visitor")), key=lambda m: m.person.id)
        if life not in grown:
            return []
        def busy(m):
            j = m.job if m.role == "worker" and not self.on_leave(m, date) else None
            return j is not None and date.weekday_index in j.days and j.start < 8 * H + 3
        def busy_late(m):
            j = m.job if m.role == "worker" and not self.on_leave(m, date) else None
            return j is not None and date.weekday_index in j.days and j.end > 16 * H - 3
        kg = w.town.by_kind["kindergarten"][0]
        names = " and ".join(k.person.first_name for k in kids)
        out = []
        free_am = [m for m in grown if not busy(m)] or grown
        free_pm = [m for m in grown if not busy_late(m)] or grown
        if free_am[date.total_days % len(free_am)] is life:
            out.append(Block(7 * H + 4, 8 * H, "dropoff", kg, f"Taking {names} to kindergarten"))
        if free_pm[(date.total_days + 1) % len(free_pm)] is life:
            out.append(Block(16 * H, 16 * H + 2, "dropoff", kg, f"Picking up {names} at kindergarten"))
        return out

    def child_options(self, life, opts):
        """What a child may do in free time (no bars; little ones stay home)."""
        a = life.person.age(self.world.now)
        if a < 6:
            return []
        ok = {"park", "nature", "library", "home", "stadium", "community"}
        if a >= 12:
            ok |= {"cafe", "cinema", "game_shop", "sports_shop", "record_shop", "bookshop", "gym", "photoshop"}
        return [o for o in opts if o[2] is None or o[2] is life.home or o[2].kind in ok]

    def _children(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        pol = w.politics
        benefit_day = date.day == 1
        for l in list(w.lives):
            p = l.person
            if l.role != "child":
                # Parental leave pay (instead of wages)
                if self.on_leave(l, date) and l.job is not None and date.weekday_index in l.job.days:
                    from economy import WAGE
                    pay = WAGE.get(l.job.title, 900)
                    p.receive(pay, "Parental benefit", "Town Hall")
                    pol._book("parental benefit", -pay)
                continue
            a = p.age(date)
            parents = [m for m in l.household if m.role not in ("child", "visitor")]
            # Costs: food and clothes, kindergarten; the child benefit; pocket money
            payers = [m for m in parents if m.person.money + m.person.savings > 50] or parents
            for m in payers:
                m.person.spend(CHILD_COST / len(payers), f"Child: food and clothes for {p.first_name}",
                               kind="children")
            if benefit_day and parents:
                parents[0].person.receive(CHILD_BENEFIT, f"Child benefit for {p.first_name}", "Town Hall")
                pol._book("child benefit", -CHILD_BENEFIT)
                if 1 <= a < 6:
                    m = parents[-1]
                    m.person.spend(KINDERGARTEN_FEE, f"Kindergarten fee for {p.first_name}",
                                   "Little Fjord Kindergarten", kind="children")
                    pol._book("kindergarten fees", KINDERGARTEN_FEE)
            if a >= 10 and date.weekday_index == 6 and parents:
                q = parents[0].person
                if q.money > POCKET_MONEY + 200:
                    q.spend(POCKET_MONEY, f"Pocket money for {p.first_name}", kind="children")
                    p.receive(POCKET_MONEY, "Pocket money", "home")
            # Birthdays (childhood runs fast)
            if p.age(GameTime(date.ticks - TICKS_PER_DAY)) != a:
                w.log("family", f"{p.first_name} {p.last_name} turned {a}", [p.id])
                p.change_mood(0.2)
                if a == 1:
                    w.log("family", f"{p.first_name} started at Little Fjord Kindergarten", [p.id])
                elif a == 6:
                    w.log("family", f"{p.first_name} started school", [p.id])
            # A teen's Saturday job
            if 15 <= a < 18 and getattr(l, "teen_job", None) is None and rng.random() < 0.02:
                shops = [x for x in w.town.places if x.kind in ("grocery", "cafe", "sports_shop", "bookshop",
                                                                "garden", "petshop") and not x.closed]
                if shops:
                    l.teen_job = rng.choice(shops)
                    w.log("family", f"{p.first_name} got a Saturday job at {l.teen_job.name}", [p.id])
            # 18: grown up
            if a >= 18:
                l.role = "unemployed"
                l.teen_job = None
                from economy import START_MONEY
                p.money += 2000
                w.log("family", f"{p.name} turned 18 and finished school", [p.id])
                w.life_events.take_job(l) if w.vacancies else None
        # Grown-up children move out when they can
        for l in list(w.lives):
            p = l.person
            if l.role in ("child", "visitor") or not 18 <= p.age(date) <= 30:
                continue
            if not any(m.person.id in (p.mother, p.father) for m in l.household if m is not l):
                continue
            if l.role == "worker" and p.money + p.savings > 12000 and rng.random() < 0.02:
                free = w.life_events.free_homes()
                if free:
                    home = min(free, key=lambda h: (w.housing.rent_of(h), h.id))
                    w.life_events._move(l, home, [])
                    w.log("family", f"{p.name} moved out of home to {home.name}", [p.id])

    def teen_work_done(self, l):
        p = l.person
        p.receive(TEEN_PAY, f"Saturday job at {l.teen_job.name}", l.teen_job.name)
        b = self.world.economy.of(l.teen_job)
        if b is not None:
            b.cash -= TEEN_PAY
            b.ledger.append((self.world.now, -TEEN_PAY, f"Wages: {p.name} (Saturday job)", p.name))

    # ---- hospital ----

    def to_hospital(self, l, days, fate, cause):
        w = self.world
        if l not in w.lives:
            return
        w._finish(l)
        stay = HospitalStay(until=w.now.total_days + days, fate=fate, cause=cause)
        l.away = stay
        w.lives.remove(l)
        w.by_id.pop(l.person.id, None)
        for q in w.waiting.values():
            if l in q:
                q.remove(l)
        for bus in w.buses:
            if l in bus.passengers:
                bus.passengers.remove(l)
        l.loc, l.walk, l.activity, l.legs, l.dest = None, None, None, [], None
        self.hospital.append(l)
        w.log("family", f"{l.person.name} was taken to hospital ({cause})", [l.person.id])
        for m in self.close_family(l.person):
            m.person.change_mood(-0.15)

    def _hospital(self, date):
        w = self.world
        for l in list(self.hospital):
            stay = l.away
            if stay is None or date.total_days < stay.until:
                continue
            self.hospital.remove(l)
            if stay.fate == "die":
                l.away = None
                self.die(l, stay.cause, sudden=False, in_hospital=True)
                continue
            l.away = None
            w.lives.append(l)
            w.by_id[l.person.id] = l
            w.arrive_by_train(l)
            l.person.change_mood(0.2)
            w.log("family", f"{l.person.name} came home from hospital", [l.person.id])

    # ---- death ----

    def _deaths(self, date):
        w, rng = self.world, self.world.rng
        for l in list(w.lives):
            if l.role == "visitor":
                continue
            p = l.person
            a = p.age(date)
            m = mortality(a) if l.role != "child" else 0.0002
            cond = getattr(p, "condition", None)
            if cond:
                m *= {"a heart condition": 2.2, "diabetes": 1.6, "asthma": 1.2}.get(cond, 1.3)
            ill = getattr(p, "illness", None)
            flu = ill is not None and "flu" in str(ill) and a >= 65
            if flu:
                m *= 4
            if rng.random() < m / DAYS_PER_YEAR:
                if flu:
                    cause = "complications from flu"
                elif cond and rng.random() < 0.6:
                    cause = {"a heart condition": "heart failure", "diabetes": "complications from diabetes",
                             "asthma": "a severe asthma attack"}.get(cond, f"complications from {cond}")
                elif a >= 78:
                    cause = rng.choice(("old age", "old age", "old age", "pneumonia", "a stroke"))
                else:
                    cause = rng.choice(("cancer", "cancer", "a heart attack", "a stroke"))
                sudden = cause in ("a heart attack", "a stroke", "a severe asthma attack")
                if not sudden and rng.random() < 0.6:
                    self.to_hospital(l, rng.randint(2, 8), "die", cause)
                else:
                    self.die(l, cause, sudden=sudden)
            elif rng.random() < 1 / (DAYS_PER_YEAR * (250 if a > 60 else 900)):
                why = rng.choice(("pneumonia", "a bad fall", "an infection", "heart trouble", "surgery"))
                self.to_hospital(l, rng.randint(3, 7), "recover", why)

    def die(self, l, cause, sudden=False, in_hospital=False):
        w, rng = self.world, self.world.rng
        p = l.person
        now = w.now
        if p.died is not None:
            return
        age = p.age(now)
        # Wages owed, tax settled, the job freed
        if l.job is not None:
            if l.job.title == "mayor":
                job = l.job
                l.job = None
                w.politics.mayor_left(l)
            else:
                w.economy.pay_wages(l)
                l.job.owner = False
                w.vacancies.append(l.job)
                l.job = None
        p.died = now
        p.death_cause = cause
        self.deaths.append((now.total_days, p.id, cause))
        w.stats["deaths"] += 1
        where = " in hospital" if in_hospital else ""
        w.log("family", f"{p.name} died{where}, aged {age} ({cause})", [p.id])
        # Grief: family and good friends
        mourners = set()
        for m in self.close_family(p):
            m.person.change_mood(-0.5 if m.person.relations.get(p.id) and
                                 m.person.relations[p.id].role in ("partner", "dating") else -0.35)
            m.person.grief[p.id] = now.total_days + 21
            w.diary(m, f"{p.first_name} died ({cause})")
            mourners.add(m.person.id)
        for pid, r in p.relations.items():
            o = w.by_id.get(pid)
            if o is not None and o.role != "visitor" and r.warmth > 0.3 and o.person.rel(p).warmth > 0.3 \
                    and pid not in mourners:
                o.person.change_mood(-0.15)
                o.person.grief[p.id] = now.total_days + 7
                mourners.add(pid)
        # The partner is widowed
        for pid, r in p.relations.items():
            if r.role in ("partner", "dating"):
                r.role = "late partner"
                o = self.anyone(pid)
                if o is not None and hasattr(o, "relations") and p.id in o.relations:
                    o.relations[p.id].role = "late partner"
        # Inheritance (before they're gone from the household)
        self._inherit(l)
        # Children left without a parent at home
        orphans = [m for m in l.household if m.role == "child" and m is not l
                   and not any(x.role not in ("child", "visitor") and x is not l for x in l.household)]
        w.remove_life(l)
        l.dead = True
        for c in orphans:
            self._rehome_child(c)
        # The funeral (in a few days), then burial
        faith = getattr(p, "faith", None)
        place = w.religion.places[faith] if faith and faith in w.religion.places and \
            not w.religion.places[faith].closed else w.town.by_kind["cemetery"][0]
        day = now.total_days + rng.randint(4, 6)
        f = Funeral(p.id, p.name, day, 12 * H, place, mourners=mourners)
        self.funerals.append(f)
        what = f"at {place.name}" if place.kind != "cemetery" else "in the chapel at Hilltop Cemetery"
        w.log("family", f"The funeral of {p.name} will be on {GameTime(day * TICKS_PER_DAY).weekday} {what}",
              [p.id])

    def _rehome_child(self, c):
        """A child whose parent died: to the other parent, a relative in town, or family elsewhere."""
        w = self.world
        p = c.person
        for pid in (p.mother, p.father):
            o = self.in_town(pid)
            if o is not None and o.role not in ("child", "visitor"):
                w.life_events._move(c, o.home, o.household)
                w.log("family", f"{p.first_name} went to live with {o.person.first_name}", [p.id, o.person.id])
                return
        rel = [x for x in self.close_family(p) if x.role not in ("child", "visitor")]
        for pid in (p.mother, p.father):
            par = self.anyone(pid)
            if par is not None:
                rel += [x for x in self.close_family(par) if x.role not in ("child", "visitor")
                        and x.person.died is None]
        if rel:
            o = max(rel, key=lambda x: (x.person.age(w.now) < 70, x.person.money + x.person.savings, -x.person.id))
            w.life_events._move(c, o.home, o.household)
            w.log("family", f"{p.first_name} went to live with {o.person.name}", [p.id, o.person.id])
            return
        w.log("family", f"{p.first_name} moved away to live with relatives", [p.id])
        w.remove_life(c)

    def heirs(self, p):
        """Partner first, then grown-up children, in town (Life objects)."""
        w = self.world
        mate = [w.by_id[pid] for pid, r in p.relations.items() if r.role == "late partner" and pid in w.by_id]
        if mate:
            return mate[:1]
        kids = [self.in_town(c.id) for c in self.children_of(p.id) if hasattr(c, "relations")]
        kids = [k for k in kids if k is not None]
        grown = [k for k in kids if k.role != "child"]
        return grown or kids

    def _inherit(self, l):
        w = self.world
        p = l.person
        heirs = self.heirs(p)
        money = p.money + p.savings
        names = " and ".join(h.person.first_name for h in heirs) if heirs else "relatives elsewhere"
        if heirs and money > 0:
            for h in heirs:
                h.person.receive(money / len(heirs), f"Inheritance from {p.name}", "", kind="income")
        p.money = p.savings = 0.0
        # Loans die with them (the bank writes them off)
        e = w.economy
        e.loans = [x for x in e.loans if not (x.who == "person" and x.id == p.id)]
        # Homes: the partner keeps theirs; otherwise the heirs own it (and sell or let it)
        m = w.market
        grown = [h for h in heirs if h.role != "child"]
        for o in list(m.owned):
            if p.id not in o.owners:
                continue
            rest = [pid for pid in o.owners if pid != p.id]
            o.owners = rest or [h.person.id for h in grown]
            if not o.owners:
                m.owned.remove(o)                     # (sold by relatives elsewhere; it goes back to the company)
        # Businesses
        ow = w.ownership
        for b in ow.businesses_of(p):
            if grown:
                ow._make_owner(b, grown[0])
                w.log("business", f"{grown[0].person.name} inherited {b.name}", [grown[0].person.id],
                      places=[b.place])
            else:
                ow._sell(b, ow.price(b), "died")
        if money > 1000 or heirs:
            w.log("family", f"{p.name} left {money:,.0f} kr to {names}".replace(",", " "),
                  [p.id] + [h.person.id for h in heirs])

    # ---- funerals and graves ----

    def funeral_block(self, life, date):
        from routine import Block
        for f in self.funerals:
            if f.day == date.total_days and life.person.id in f.mourners:
                return Block(f.start - 3, f.start + 2 * H, "funeral", f.place, f"The funeral of {f.name}",
                             data={"funeral": f})
        return None

    def at_funeral(self, l, f):
        f.came.add(l.person.id)
        l.person.change_mood(0.1)                 # (saying goodbye helps)
        self.world.diary(l, f"Said goodbye to {f.name}")

    def _funerals_done(self, today):
        w = self.world
        for f in list(self.funerals):
            if f.day < today:
                self.funerals.remove(f)
                p = self.anyone(f.pid)
                self.graves.append(Grave(f.pid, f.name, p.born.date.split(" (")[0],
                                         p.died.date.split(" (")[0], p.death_cause, f.day))
                w.log("family", f"{f.name} was buried at Hilltop Cemetery ({len(f.came)} came to the funeral)",
                      [f.pid])

    def grave_option(self, life):
        """A visit to the grave of someone they miss: (weight, place, label) or None."""
        w = self.world
        p = life.person
        today = w.now.total_days
        missed = [pid for pid in p.grief if any(g.pid == pid for g in self.graves)]
        if not missed:
            return None
        pid = missed[0]
        recent = today - p.grief[pid] < 30
        g = next(g for g in self.graves if g.pid == pid)
        return (0.5 if recent else 0.08, w.town.by_kind["cemetery"][0], f"Visiting {g.name.split()[0]}'s grave")
