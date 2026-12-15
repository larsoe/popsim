"""
education.py - Qualifications, courses and who can do which job.

Three qualifications: a high school diploma, a college degree and a
driver licence (for driving buses).

  - Some jobs need one (see REQUIRES). Nobody without it is hired; if nobody
    qualified applies, the job stays empty (fewer buses, fewer teachers...).
  - Jobs that need more pay more (see economy.WAGE), so people want them.
  - People get qualifications:
      * from the start: depending on age (the town is created with them)
      * by studying: university students graduate after enough lectures
      * by taking a course: driving lessons at the Bus Depot, adult high
        school at South School, evening college at the University. Courses
        cost money and evenings, and end with a test that can be failed
        (then a few more sessions and a new try).
      * trained on the job: when a job has been empty for two weeks, the
        employer pays for someone to take the course, and keeps the job for
        them until they pass.
  - People talk about it: passing a test or graduating is news they tell
    their friends (who are happy for them; rivals less so).
"""

from dataclasses import dataclass

from gametime import TICKS_PER_DAY

H = TICKS_PER_DAY // 24
QUALS = ("high school", "college", "driver licence")

# Job title -> qualification it needs
REQUIRES = {
    "mayor": "elected",               # (nobody is hired as mayor: see politics.py)
    "Tidewarden": "high school", "Lanternkeeper": "high school", "vet": "college",
    "bus driver": "driver licence", "rush-hour driver": "driver licence",
    "night bus driver": "driver licence",
    "teacher": "college", "lecturer": "college", "nurse": "college", "bank clerk": "college",
    "office worker": "college", "civil servant": "college",
    "factory worker": "high school", "dock worker": "high school", "librarian": "high school",
    "bookseller": "high school", "record store clerk": "high school", "sports shop clerk": "high school",
    "game café host": "high school", "cinema host": "high school",
    "property manager": "high school", "receptionist": "high school", "boat crew": "high school",
}
NEEDS_FIRST = {"college": "high school"}        # you need high school to start college

# Courses: where, which weekdays, hours, sessions, price, chance to pass the test
COURSES = {
    "driver licence": dict(name="driving lessons", where="depot", days=(1, 3), start=18 * H,
                           end=20 * H, sessions=8, cost=8000, retake=2, base=0.6),
    "high school": dict(name="adult high school", where="school", days=(0, 2), start=18 * H,
                        end=21 * H, sessions=24, cost=3000, retake=4, base=0.65),
    "college": dict(name="evening college", where="university", days=(1, 3), start=18 * H,
                    end=21 * H, sessions=40, cost=12000, retake=6, base=0.6),
}
STUDY_DAYS = 70          # lecture days for a full-time student's degree
SPONSOR_AFTER = 14       # days a job stays empty before the employer pays for training


def needs(job):
    return REQUIRES.get(job.title)


def qualified(life, job):
    q = needs(job)
    if q == "elected":                    # the mayor's job: only the one who holds it
        return life.job is job
    return q is None or q in life.quals


def can_attend(life, q):
    """Do the course evenings fit around their job (and its split shift)?"""
    c = COURSES[q]
    job = life.job
    if job is None:
        return True
    for d in c["days"]:
        if d not in job.days:
            continue
        for s, e in ((job.start, job.end),) + ((job.split,) if job.split else ()):
            if s < c["end"] and c["start"] < e + 2:      # (+2: time to get there)
                return False
    return True


def tier(job):
    """How good a job is (for choosing): by its pay."""
    from economy import WAGE
    return WAGE.get(job.title, 1000) * (2 if job.split else 1)


@dataclass(eq=False)
class Course:
    qual: str
    place: object
    days: tuple
    start: int
    end: int
    needed: int
    done: int = 0
    tries: int = 0
    sponsor: object = None    # the job kept for them (employer pays), or None
    began: int = 0
    last: int = 0             # day of the last session they attended

    @property
    def name(self):
        return COURSES[self.qual]["name"]

    def label(self):
        return f"{self.name[0].upper()}{self.name[1:]} at {self.place.name} ({self.done + 1}/{self.needed})"


def initial_quals(life, now, rng):
    """Qualifications people already have when the town is created."""
    age = life.person.age(now)
    q = set()
    if age >= 19 and rng.random() < 0.88:
        q.add("high school")
    if "high school" in q and age >= 23 and rng.random() < (0.45 if age < 60 else 0.3):
        q.add("college")
    if age >= 21 and rng.random() < 0.25:
        q.add("driver licence")
    if life.role == "student" and age >= 18:
        q.add("high school")
    return q


class Education:
    def __init__(self, world):
        self.world = world
        self.since = {}          # id(job) -> day it became vacant

    # ---- jobs ----

    def open_jobs(self, life):
        """Vacancies this person can take (and that aren't kept for someone else)."""
        return [j for j in self.world.vacancies if qualified(life, j) and getattr(j, "kept_for", None) is None]

    def best_job(self, life, jobs=None):
        jobs = self.open_jobs(life) if jobs is None else jobs
        if not jobs:
            return None
        rng = self.world.rng
        home = life.home
        # Buses first (no driver, no bus; the shift with fewer drivers first),
        # then pay, then distance
        shift = {}
        for l in self.world.lives:
            if l.job and l.job.place.kind == "depot":
                shift[l.job.start] = shift.get(l.job.start, 0) + 1
        return min(jobs, key=lambda j: (j.place.kind != "depot", -tier(j),
                                        shift.get(j.start, 0) if j.place.kind == "depot" else 0,
                                        (j.place.x - home.x) ** 2 + (j.place.y - home.y) ** 2
                                        + rng.uniform(0, 40000)))

    # ---- every day ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        # How long jobs have been empty
        ids = {id(j) for j in w.vacancies}
        for j in w.vacancies:
            self.since.setdefault(id(j), today)
        for k in list(self.since):
            if k not in ids:
                del self.since[k]
        for l in list(w.lives):
            p = l.person
            age = p.age(date)
            # A course that has stalled (no evenings they can make for three weeks)
            c = l.course
            if c is not None and today - max(c.began, c.last) > 21:
                l.course = None
                if c.sponsor is not None:
                    c.sponsor.kept_for = None
                w.log("study", f"{p.name} dropped out of {c.name}", [p.id], places=[c.place])
            # Students graduate after enough lectures
            if l.role == "student":
                if l.study_days >= STUDY_DAYS:
                    self.qualify(l, "college", "graduated from the University")
                    l.role = "unemployed"
                elif age >= 27:
                    l.role = "unemployed"
                    w.log("life", f"{p.name} left the University without a degree", [p.id])
                continue
            # Adults decide to take a course
            if l.course is None and l.role in ("worker", "unemployed") and 18 <= age <= 55:
                self._maybe_enrol(l)
            # Workers move up to a better-paid job they now qualify for
            keen = w.ambitions.wants(l, "better_job") is not None
            if l.role == "worker" and l.job and not l.job.owner and rng.random() < (0.12 if keen else 0.03):
                best = self.best_job(l)
                if best is not None and tier(best) > tier(l.job) * (1.05 if keen else 1.15):
                    old = l.job
                    w.vacancies.remove(best)
                    w.vacancies.append(old)
                    l.job = best
                    if old.place is best.place:
                        w.log("life", f"{p.name} moved up from {old.title} to {best.title} at "
                              f"{best.place.name}", [p.id], places=[best.place])
                    else:
                        w.log("life", f"{p.name} left {old.place.name} for a better-paid job as "
                              f"{best.title} at {best.place.name}", [p.id], places=[old.place, best.place])
        self._sponsor(today)

    def _goal(self, l):
        """The next qualification worth having: one that opens a better job."""
        w = self.world
        missing = [q for q in QUALS if q not in l.quals and NEEDS_FIRST.get(q, q) in l.quals | {q}]
        if not missing:
            return None
        current = tier(l.job) if l.job else 0
        best, gain = None, 0
        for q in missing:
            jobs = [j for j in w.vacancies if needs(j) == q]
            if not jobs:
                continue
            g = max(tier(j) for j in jobs) - current
            if g > gain:
                best, gain = q, g
        return best

    def _maybe_enrol(self, l):
        w, rng = self.world, self.world.rng
        p = l.person
        chance = 0.03 if l.role == "unemployed" else 0.004 * (0.5 + p.openness)
        goal = w.ambitions.wants(l, "qualification")
        if goal is not None:
            chance = max(chance * 5, 0.05)
        if rng.random() >= chance:
            return
        q = goal.target if goal is not None else self._goal(l)
        if q is None or not can_attend(l, q):
            return
        cost = COURSES[q]["cost"]
        if p.money + p.savings < cost + 2000:
            return
        if p.money < cost:
            p.save(-min(p.savings, cost - p.money))
        place = next((x.name for x in w.town.places if x.kind == COURSES[q]["where"]), None)
        p.spend(cost, f"Course: {COURSES[q]['name']}", place)
        self.enrol(l, q, paid_by=None)

    def enrol(self, l, q, paid_by=None):
        w = self.world
        c = COURSES[q]
        place = w.town.by_kind[c["where"]][0]
        l.course = Course(q, place, c["days"], c["start"], c["end"], c["sessions"],
                          sponsor=paid_by, began=w.now.total_days)
        who = f"paid for by {paid_by.place.name}" if paid_by else f"{c['cost']:,} kr".replace(",", " ")
        w.log("study", f"{l.person.name} started {c['name']} at {place.name} ({who})",
              [l.person.id], places=[place] + ([paid_by.place] if paid_by else []))

    def _sponsor(self, today):
        """Jobs empty for two weeks: the employer pays for someone's training
        and keeps the job for them."""
        w, rng = self.world, self.world.rng
        training = {id(j.place) for j in w.vacancies if j.kept_for is not None}
        for j in list(w.vacancies):
            q = needs(j)
            if q is None or q not in COURSES or j.kept_for is not None or id(j.place) in training:
                continue                      # (one trainee at a time per workplace)
            if today - self.since.get(id(j), today) < SPONSOR_AFTER or rng.random() > 0.1:
                continue
            b = w.economy.of(j.place)
            cost = COURSES[q]["cost"]
            if b is not None and not b.public and b.cash < cost * 3:
                continue                      # can't afford it
            pre = NEEDS_FIRST.get(q)
            cands = [l for l in w.lives if l.course is None and q not in l.quals
                     and (pre is None or pre in l.quals) and 18 <= l.person.age(w.now) <= 55
                     and can_attend(l, q)
                     and (l.role == "unemployed" or (l.role == "worker" and l.job and not l.job.owner
                                                     and tier(l.job) < tier(j)))]
            if not cands:
                continue
            l = max(cands, key=lambda c: (c.role == "unemployed", c.person.openness + rng.random()))
            j.kept_for = l.person.id
            training.add(id(j.place))
            if b is not None:
                if not b.public:
                    b.cash -= cost
                    b.book("wages", cost)             # training counts as a staff cost
                w.economy.note(b, f"Paying {cost:,} kr for {l.person.name}'s {COURSES[q]['name']}; "
                                  f"the {j.title} job is kept for them".replace(",", " "), [l.person.id])
            self.enrol(l, q, paid_by=j)
            self.since[id(j)] = today

    # ---- sessions and tests ----

    def session(self, l, block, present):
        """A course evening has ended."""
        w = self.world
        c = l.course
        if c is None or block.place is not c.place:
            return
        if present < (block.end - block.start) * 0.5:
            return
        c.done += 1
        c.last = w.now.total_days
        w.diary(l, f"{c.name.capitalize()} at {c.place.name} ({c.done}/{c.needed})")
        if c.done < c.needed:
            return
        # The test
        p = l.person
        c.tries += 1
        chance = COURSES[c.qual]["base"] + 0.25 * (p.openness - 0.5) + 0.1 * (c.tries - 1)
        test = "driving test" if c.qual == "driver licence" else "exam"
        if w.rng.random() < chance:
            l.course = None
            self.qualify(l, c.qual, f"passed the {test}" + (" at last" if c.tries > 2 else ""))
            if c.sponsor is not None:
                self._start_kept_job(l, c.sponsor)
        else:
            c.needed += COURSES[c.qual]["retake"]
            p.change_mood(-0.08)
            w.log("study", f"{p.name} failed the {test} and will try again", [p.id], places=[c.place])
            l.news.append((w.now.total_days, f"failed the {test}", -1))
            if c.tries >= 4:
                l.course = None
                w.log("study", f"{p.name} gave up on {c.name}", [p.id], places=[c.place])
                if c.sponsor is not None:
                    c.sponsor.kept_for = None

    def qualify(self, l, q, how):
        w = self.world
        l.quals.add(q)
        l.person.change_mood(0.15)
        text = {"driver licence": "a bus driver licence", "high school": "a high school diploma",
                "college": "a college degree"}[q]
        w.log("study", f"{l.person.name} {how}: now has {text}", [l.person.id])
        l.news.append((w.now.total_days, f"{how} ({text})", 1))

    def _start_kept_job(self, l, job):
        w = self.world
        job.kept_for = None
        if job not in w.vacancies:
            return
        w.vacancies.remove(job)
        if l.job is not None:
            w.vacancies.append(l.job)
        l.job = job
        l.role = "worker"
        w.log("life", f"{l.person.name} started as {job.title} at {job.place.name}, the job "
              f"kept for them while they trained", [l.person.id], places=[job.place])

    # ---- talk ----

    def share_news(self, a, b):
        """After a conversation: one of them may tell the other their news."""
        w = self.world
        today = w.now.total_days
        for teller, listener in ((a, b), (b, a)):
            fresh = [n for n in teller.news if today - n[0] <= 7 and (listener.person.id, n) not in teller.told]
            if not fresh or w.rng.random() > 0.6:
                continue
            day, text, sign = fresh[-1]
            teller.told.add((listener.person.id, (day, text, sign)))
            tp, lp = teller.person, listener.person
            warmth = lp.rel(tp).warmth
            if sign > 0:
                if warmth > 0.15:
                    lp.rel(tp).nudge(0.02)
                    tp.rel(lp).nudge(0.02)
                    react = "was happy for them"
                elif warmth < -0.15:
                    lp.rel(tp).nudge(-0.01)
                    react = "wasn't impressed"
                else:
                    react = "congratulated them"
            else:
                if warmth > 0.15:
                    tp.change_mood(0.03)
                    react = "cheered them up"
                else:
                    react = "didn't say much"
            w.log("study", f"{tp.first_name} told {lp.first_name} they {text}; {lp.first_name} {react}",
                  [tp.id, lp.id])
            return
        # Or grumble about evening classes
        for teller, listener in ((a, b), (b, a)):
            c = teller.course
            if c is not None and c.done > 0 and listener.person.rel(teller.person).warmth > 0.2 \
                    and w.rng.random() < 0.04:
                w.log("study", f"{teller.person.first_name} told {listener.person.first_name} about "
                      f"{c.name} ({c.done} of {c.needed} done)", [teller.person.id, listener.person.id])
                return
