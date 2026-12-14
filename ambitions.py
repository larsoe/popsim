"""
ambitions.py - What people want out of life, a goal or two at a time.

Kinds of ambition:

    qualification  get a driver licence, finish high school or get a college degree
    better_job     move up to a better-paid job
    save           put a sum of money aside
    boat           go on the weekend boat
    nicer_home     move to a nicer (dearer) home
    move_in        move in with the person they are dating
    friends        have more close friends
    skill          get really good at a game or an outdoor activity
    collection     build up a collection of books, films, records or games

An ambition changes what people do (the hooks are in education.py, boat.py,
housing.py, social.py and routine.py: they ask `wants(life, kind)`), it shows
in the person panel, and reaching it is news (and makes them happy). After a
while they pick a new one. Ambitions nobody gets anywhere with are dropped in
the end.
"""

from dataclasses import dataclass, field

from education import QUALS, NEEDS_FIRST, can_attend, tier

GIVE_UP_AFTER = 112          # days (a year) before an ambition may be dropped
NEW_AFTER = (7, 35)          # days before someone picks a new ambition
COLLECT = {"book": "books", "film": "films", "song": "records", "game": "board games"}
QUAL_TEXT = {"driver licence": "a driver licence", "high school": "a high school diploma",
             "college": "a college degree"}


@dataclass
class Ambition:
    kind: str
    target: object = None
    since: int = 0
    extra: dict = field(default_factory=dict)

    def __hash__(self):
        return id(self)


class Ambitions:
    def __init__(self, world):
        self.world = world
        self.next_pick = {}           # person id -> day they pick a new ambition

    # ---- asking ----

    def wants(self, l, kind):
        for a in getattr(l, "ambitions", ()):
            if a.kind == kind:
                return a
        return None

    def describe(self, l, a):
        """'Wants to ...' text for the panel."""
        w, p = self.world, l.person
        k = a.kind
        if k == "qualification":
            return f"get {QUAL_TEXT[a.target]}"
        if k == "better_job":
            return "find a better-paid job"
        if k == "save":
            return f"save {a.target:,} kr ({p.savings:,.0f} so far)".replace(",", " ")
        if k == "boat":
            return "go on the weekend boat"
        if k == "nicer_home":
            return "move to a nicer home"
        if k == "move_in":
            o = w.everyone.get(a.target)
            return f"move in with {o.person.first_name}" if o else "move in with someone"
        if k == "friends":
            return f"have {a.target} close friends ({self._close(l)} now)"
        if k == "skill":
            work = w.catalog.works[a.target]
            return f"get really good at {work.title} ({p.skill_word(p.skill.get(a.target, 0))} now)"
        if k == "collection":
            return f"collect {a.target} {COLLECT[a.extra['kind']]} ({self._owned(l, a.extra['kind'])} now)"
        return k

    def _close(self, l):
        w = self.world
        return sum(1 for pid, r in l.person.relations.items()
                   if pid in w.everyone and not getattr(w.everyone[pid], "gone", False)
                   and r.label == "close friend")

    @staticmethod
    def _owned(l, kind):
        return sum(1 for wid in l.person.owned if wid.split(":")[0] == kind)

    # ---- daily ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for l in list(w.lives):
            if l.role == "visitor" or l.person.age(date) < 18:
                continue
            if not hasattr(l, "ambitions") or l.ambitions is None:
                l.ambitions, l.achieved = [], []
            for a in list(l.ambitions):
                if self._reached(l, a):
                    self._achieve(l, a, today)
                elif not self._possible(l, a):
                    l.ambitions.remove(a)
                    self.next_pick.setdefault(l.person.id, today + rng.randint(*NEW_AFTER))
                elif today - a.since > GIVE_UP_AFTER and rng.random() < 0.01:
                    l.ambitions.remove(a)
                    w.diary(l, f"Gave up wanting to {self.describe(l, a)}")
                    self.next_pick.setdefault(l.person.id, today + rng.randint(*NEW_AFTER))
            # Savers put money aside
            a = self.wants(l, "save")
            if a is not None and l.person.money > 3000:
                move = 0.05 * (l.person.money - 3000)
                l.person.money -= move
                l.person.savings += move
            # Picking a (new) ambition
            want = 1 if len(l.ambitions) == 0 else 2
            if len(l.ambitions) < want:
                due = self.next_pick.get(l.person.id)
                if due is None:
                    # Everyone starts with one, and some with two
                    self.next_pick[l.person.id] = today if not l.achieved else today + rng.randint(*NEW_AFTER)
                    due = self.next_pick[l.person.id]
                if today >= due and (want == 1 or rng.random() < 0.3):
                    self.next_pick.pop(l.person.id, None)
                    self.pick(l, today)
                elif today >= due:
                    self.next_pick.pop(l.person.id, None)

    def _possible(self, l, a):
        w = self.world
        if a.kind == "move_in":
            o = w.everyone.get(a.target)
            if o is None or getattr(o, "gone", False):
                return False
            r = l.person.relations.get(a.target)
            return r is not None and r.role in ("dating", "partner")
        if a.kind == "better_job":
            return l.role == "worker" and l.job is not None and not l.job.owner
        return True

    def _reached(self, l, a):
        w, p = self.world, l.person
        k = a.kind
        if k == "qualification":
            return a.target in l.quals
        if k == "better_job":
            return l.job is not None and tier(l.job) >= a.target
        if k == "save":
            return p.savings >= a.target
        if k == "boat":
            return w.boat.last_trip.get(p.id, -99) >= a.since
        if k == "nicer_home":
            return l.home.kind == "home" and w.housing.rent_of(l.home) >= a.target
        if k == "move_in":
            r = p.relations.get(a.target)
            return r is not None and r.role == "partner"
        if k == "friends":
            return self._close(l) >= a.target
        if k == "skill":
            return p.skill.get(a.target, 0) >= 7.0
        if k == "collection":
            return self._owned(l, a.extra["kind"]) >= a.target
        return False

    def _achieve(self, l, a, today):
        w, p = self.world, l.person
        l.ambitions.remove(a)
        k = a.kind
        if k == "qualification":
            what = f"got {QUAL_TEXT[a.target]}"
        elif k == "better_job":
            what = f"landed a better-paid job ({l.job.title} at {l.job.place.name})"
        elif k == "save":
            what = f"saved up {a.target:,} kr".replace(",", " ")
        elif k == "boat":
            what = "went on the weekend boat" if today - a.since < 56 else "finally went on the weekend boat"
        elif k == "nicer_home":
            what = f"moved to a nicer home ({l.home.name})"
        elif k == "move_in":
            o = w.everyone[a.target]
            what = f"moved in with {o.person.name}"
        elif k == "friends":
            what = f"has {a.target} close friends now"
        elif k == "skill":
            what = f"got really good at {w.catalog.works[a.target].title}"
        else:
            what = f"has {a.target} {COLLECT[a.extra['kind']]} in their collection"
        ids = [p.id] + ([a.target] if k == "move_in" else [])
        days = today - a.since
        took = f" (after {days} days)" if days >= 14 else ""
        w.log("ambition", f"{p.name} reached a goal: {what}{took}", ids)
        l.achieved.append((today, what))
        p.change_mood(0.25)
        self.next_pick[p.id] = today + w.rng.randint(*NEW_AFTER)

    # ---- picking ----

    def options(self, l, today):
        """(weight, Ambition) for the ambitions that make sense for this person now."""
        w, p = self.world, l.person
        age = p.age(w.now)
        have = {a.kind for a in l.ambitions}
        opts = []
        # Qualifications: the next one they can go for
        if l.role in ("worker", "unemployed") and age <= 55 and l.course is None:
            for q in QUALS:
                if q not in l.quals and NEEDS_FIRST.get(q, q) in l.quals | {q} and can_attend(l, q):
                    opts.append((0.6 + p.openness + (0.8 if l.role == "unemployed" else 0),
                                 Ambition("qualification", q, today)))
                    break
        # A better job
        if l.role == "worker" and l.job and not l.job.owner and age <= 60:
            opts.append((0.5 + 0.5 * p.agreeableness + 0.5 * (1 - p.thrift), Ambition("better_job", tier(l.job) * 1.1, today)))
        # Saving
        if l.role != "student":
            base = max(10000, round((p.savings + 15000) / 5000) * 5000)
            opts.append((0.3 + 1.2 * p.thrift, Ambition("save", int(base), today)))
        # The weekend boat
        if l.role in ("worker", "retired") and w.boat.last_trip.get(p.id, -99) < today - 56:
            opts.append((0.3 + p.openness, Ambition("boat", None, today)))
        # A nicer home
        if l.home.kind == "home" and l.role in ("worker", "retired"):
            rent = w.housing.rent_of(l.home)
            if rent < 4000:
                opts.append((0.4 + 0.4 * (p.money + p.savings > 30000),
                             Ambition("nicer_home", round(rent * 1.15), today)))
        # Moving in with the person they are dating
        for pid, r in p.relations.items():
            if r.role == "dating" and pid in w.by_id:
                opts.append((2.0, Ambition("move_in", pid, today)))
                break
        # More close friends
        close = self._close(l)
        opts.append((0.3 + p.extraversion, Ambition("friends", max(3, close + 2), today)))
        # Getting good at something they already do
        skills = [(s, wid) for wid, s in p.skill.items() if 2 <= s < 6.5]
        if skills:
            s, wid = max(skills)
            opts.append((0.6, Ambition("skill", wid, today)))
        # A collection of what they are a fan of
        fans = [k for k in COLLECT if p.attitude.get(k) == "fan"]
        if fans:
            kind = sorted(fans)[0] if len(fans) == 1 else w.rng.choice(sorted(fans))
            n = self._owned(l, kind)
            opts.append((0.5, Ambition("collection", max(10, n + w.rng.randint(6, 12)), today, {"kind": kind})))
        return [(wt, a) for wt, a in opts if a.kind not in have]

    def pick(self, l, today):
        w = self.world
        opts = self.options(l, today)
        if not opts:
            return None
        wt = [o[0] for o in opts]
        a = w.rng.choices([o[1] for o in opts], wt)[0]
        if self._reached(l, a):
            return None
        l.ambitions.append(a)
        w.diary(l, f"Has a new ambition: to {self.describe(l, a)}")
        return a
