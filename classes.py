"""
classes.py - Evening classes, photography, the photo club and exhibitions.

Evening classes run every season, one evening a week, at the Community Centre
(photography, painting, pottery, the choir) and at other places (cooking at
Bella Piazza, gardening at Millbrook Garden Centre, climbing at Fjord
Fitness). A class needs a teacher: a townsperson who is really good at it
(skill 6.5 or more) and free that evening, paid per class. No one good
enough: no class that season. People keen on the hobby sign up (a fee for
the season, up to 10 in a class); classes teach faster than practising alone.

Photography is an interest of its own. Photographers take pictures on their
photography outings, at classes, and at events if they own a camera (from
Snapshot Photo at Market Square); the better they are, and with a good
camera, the better the photos. Everyone's best photos are kept (in their
panel), the best of the week is in the paper, and each season the Photo Club
(if it has enough members) holds an exhibition at the Community Centre.
"""

from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY

H = TICKS_PER_DAY // 24
TEACHER_SKILL = 6.5
FEE = 600                     # kr for a season of classes
TEACHER_PAY = 450             # kr a class
MAX_STUDENTS = 10
CAMERA = 2500
PRINTS = 300
COURSES = [   # name, activity, place, weekday, start hour, end hour
    ("Photography class", "Outdoor photography", "Community Centre", 1, 19, 21),
    ("Painting class", "Painting", "Community Centre", 2, 19, 21),
    ("Pottery class", "Pottery", "Community Centre", 3, 19, 21),
    ("Choir", "Choir singing", "Community Centre", 0, 19, 21),
    ("Cooking class", "Cooking", "Bella Piazza", 0, 15, 17),
    ("Gardening class", "Gardening", "Millbrook Garden Centre", 5, 10, 12),
    ("Climbing class", "Indoor climbing", "Fjord Fitness", 4, 18, 20),
]
SUBJECTS = {
    "nature": ["Morning mist over {p}", "A heron at {p}", "Frost on the trees at {p}", "Light through the pines at {p}",
               "Sunset over {p}", "A fox at {p}"],
    "town": ["Rain on {p}", "Evening light on {p}", "Market day at {p}", "Old doors near {p}", "Reflections at {p}"],
    "event": ["Faces in the crowd at the {e}", "The {e}", "Dancing at the {e}", "Behind the scenes at the {e}"],
    "class": ["A still life", "A portrait of a classmate", "Shadows in the studio", "Hands at work"],
}


@dataclass(eq=False)
class Course:
    name: str
    activity: object          # catalog Work
    place: object
    weekday: int
    start: int
    end: int
    teacher: int = None       # person id
    students: set = field(default_factory=set)
    sessions: int = 0


class Classes:
    def __init__(self, world):
        self.world = world
        self.courses = []
        self.photo_week = []          # (quality, title, person id) photos taken this week
        self.exhibitions = []
        for l in world.lives:
            l.person.photos = []

    def activity(self, title):
        return next((a for a in self.world.catalog.by_kind["activity"] if a.title == title), None)

    def place(self, name):
        return next((p for p in self.world.town.places if p.orig_name == name and not p.closed), None)

    # ---- each season: teachers and students ----

    def plan_season(self, date):
        w, rng = self.world, self.world.rng
        self.courses = []
        for name, title, where, wd, s, e in COURSES:
            act = self.activity(title)
            place = self.place(where)
            if act is None or place is None:
                continue
            c = Course(name, act, place, wd, s * H, e * H)
            free = [l for l in w.lives if l.role != "visitor" and l.person.skill.get(act.id, 0) >= TEACHER_SKILL
                    and self._free(l, wd, c.start, c.end)]
            if not free:
                w.log("events", f"No {name.lower()} this {date.season.lower()}: nobody in town is good enough "
                      f"at {title.lower()} to teach it", [])
                continue
            teacher = max(free, key=lambda l: (l.person.skill[act.id], -l.person.id))
            c.teacher = teacher.person.id
            cands = []
            for l in w.lives:
                p = l.person
                if l is teacher or l.role == "visitor" or p.money < FEE + 1000 or not self._free(l, wd, c.start, c.end):
                    continue
                if p.skill.get(act.id, 0) >= TEACHER_SKILL:
                    continue
                o = p.opinions.get(act.id)
                keen = (o if o is not None else 0.0) + 0.6 * max(p.interest(t) for t in act.topics)
                if keen > 0.45 and rng.random() < 0.35 + 0.3 * keen:
                    cands.append((keen + rng.uniform(0, 0.2), l))
            cands.sort(key=lambda t: (-t[0], t[1].person.id))
            for _, l in cands[:MAX_STUDENTS]:
                p = l.person
                b = w.economy.of(place)
                if b is not None and not b.public:
                    w.economy.sale(place, FEE, p, what=f"{name}: {p.name}", stock=False)
                else:
                    w.politics._book("class fees", FEE)
                p.spend(FEE, f"{name} ({date.season})", place.name)
                c.students.add(p.id)
            if len(c.students) < 3:
                w.log("events", f"The {name.lower()} was called off this {date.season.lower()}: too few "
                      f"signed up", [c.teacher])
                for pid in c.students:            # (money back)
                    if pid in w.everyone:
                        w.everyone[pid].person.receive(FEE, f"{name}: money back", place.name)
                continue
            self.courses.append(c)
            w.log("events", f"{teacher.person.name} is teaching the {name.lower()} at {place.name} this "
                  f"{date.season.lower()} ({len(c.students)} signed up)", [c.teacher], places=[place])

    def _free(self, l, wd, s, e):
        j = l.job
        if j is None or wd not in j.days:
            return True
        return e <= j.start - 6 or s >= j.end + 2

    def blocks(self, life, date):
        out = []
        for c in self.courses:
            if c.weekday != date.weekday_index:
                continue
            if life.person.id == c.teacher:
                out.append((1.2, c, f"Teaching the {c.name.lower()} at {c.place.name}"))
            elif life.person.id in c.students:
                out.append((1.9, c, f"{c.name} at {c.place.name}"))
        return out

    def session(self, l, course):
        """After a class: skill (faster than alone), company, and the teacher's pay."""
        w, rng = self.world, self.world.rng
        p = l.person
        act = course.activity
        if p.id == course.teacher:
            b = w.economy.of(course.place)
            if b is not None and not b.public:
                b.cash -= TEACHER_PAY
                b.book("wages", TEACHER_PAY, f"Teacher: {p.name}", p.name)
            else:
                w.politics._book("class teachers", -TEACHER_PAY)
            p.receive(TEACHER_PAY, f"Teaching the {course.name.lower()}", course.place.name)
            p.change_mood(0.04)
            course.sessions += 1
            return
        new = not p.knows(act)
        p.experience(act, rng)
        p.experience(act, rng)                    # (a class teaches twice as fast)
        p.change_mood(0.04)
        l.last_social = w.tick
        w.diary(l, f"At the {course.name.lower()} ({p.skill_word(p.skill.get(act.id, 0))} now)")
        if act.title == "Outdoor photography":
            self.photograph(l, "class", course.place)

    # ---- photography ----

    def photo_skill(self, p):
        act = self.activity("Outdoor photography")
        return p.skill.get(act.id, 0.0) if act else 0.0

    def photographer(self, l):
        p = l.person
        return "camera" in getattr(l, "garden_kit", ()) or self.photo_skill(p) > 3 or p.interest("Photography") > 0.5

    def photograph(self, l, what, place, event=None):
        w, rng = self.world, self.world.rng
        p = l.person
        camera = "camera" in l.garden_kit
        q = 0.75 * self.photo_skill(p) + (1.5 if camera else 0.0) + rng.gauss(1.0, 1.3)
        kind = "event" if event is not None else what if what == "class" else (
            "nature" if place.kind == "nature" else "town")
        if kind == "nature" and w.weather is not None and w.weather.kind in ("sunny", "snow"):
            q += 0.5
        q = round(max(0.5, min(10.0, q)), 1)
        title = rng.choice(SUBJECTS[kind]).format(p=place.name, e=event.name if event else "")
        p.photos = sorted((p.photos or []) + [(q, title, w.now.total_days)], key=lambda t: -t[0])[:5]
        self.photo_week.append((q, title, p.id))
        w.stats["photos"] += 1
        return q, title

    def at_photo_shop(self, l, place):
        w, rng = self.world, self.world.rng
        p = l.person
        if "camera" not in l.garden_kit:
            if p.money > CAMERA + 2000 and w.economy.sale(place, CAMERA, p, what=f"A camera: {p.name}"):
                p.spend(CAMERA, "A camera", place.name)
                l.garden_kit.add("camera")
                w.log("shop", f"{p.name} bought a camera at {place.name}", [p.id])
        elif p.photos and p.money > PRINTS + 1500:
            if w.economy.sale(place, PRINTS, p, what=f"Prints: {p.name}"):
                p.spend(PRINTS, "Prints of their best photos", place.name)
                p.change_mood(0.03)
                w.diary(l, f"Had their best photo printed: '{p.photos[0][1]}'")

    def wants_photo_shop(self, l):
        p = l.person
        return l.role != "visitor" and (p.interest("Photography") > 0.3 or self.photo_skill(p) > 2)

    # ---- the photo club's exhibition ----

    def season_events(self, date):
        from social import TownEvent, weekday_of
        w, rng = self.world, self.world.rng
        club = w.social.club_named("Photo Club")
        first = date.total_days - date.day + 1
        sats = [first + d for d in range(28) if weekday_of(first + d) == 5 and first + d > date.total_days + 7]
        if club is None or not sats:
            return []
        if not w.social.club_active(club):
            return []
        ev = TownEvent("Photo Club exhibition", "exhibition", rng.choice(sats), 12 * H, 17 * H,
                       self.place("Community Centre"), {"Photography", "Art"}, 0, False, [])
        ev.organisers = set(club.members)
        return [ev]

    def exhibition_done(self, ev):
        w = self.world
        photos = []
        for pid in ev.organisers:
            if pid in w.everyone and w.everyone[pid].person.photos:
                q, title, _ = w.everyone[pid].person.photos[0]
                photos.append((q, title, pid))
        if not photos:
            return
        q, title, pid = max(photos)
        name = w.everyone[pid].person.name
        self.exhibitions.append((w.now.total_days, len(ev.attendees), title, pid))
        w.log("events", f"The Photo Club exhibition at the Community Centre: {len(ev.attendees)} visitors; "
              f"the favourite was '{title}' by {name}", [pid])

    def weekly(self):
        """The paper's photo of the week (then a fresh week)."""
        best = max(self.photo_week) if self.photo_week else None
        self.photo_week = []
        return best
