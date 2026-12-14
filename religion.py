"""
religion.py - Two (made-up) faiths, their priests, services and celebrations.

    The Tidekeepers   The sea gives and takes: faithfulness, hard work, looking
                      after your own. Harbour Chapel; priests: Tidewardens.
                      Service Sunday 10:00-11:30. Blessing of the Boats (early
                      summer, at the Harbour).
    The Lantern Circle  Light and learning: music, nature and an open door.
                      Lantern Hall at Forest Edge; priests: Lanternkeepers.
                      Service Friday 19:00-20:30. Night of Lanterns (midwinter,
                      on Mirror Lake).

About a third of the town belongs to each and a third isn't religious. Each
believer has a devotion from casual (0) to devout (1): the devout rarely miss a
service, casual believers go now and then. Services are a place to meet
people and lift the mood; the collection goes to the congregation's fund.

Conflict: when faith comes up in conversation, a devout believer and someone
of the other faith (or none) may disagree, and cool towards each other a
little - more so if both are devout or not very agreeable. Couples of
different faiths have more rows. Each faith leans towards two parties.

Changing faith: people find a faith through a devout partner or close friends,
lose it after hard times or rows, and now and then convert.

Charity: the fund helps members who can't pay the rent, and the priests visit
lonely members.
"""

from gametime import TICKS_PER_DAY, DAYS_PER_SEASON

H = TICKS_PER_DAY // 24

FAITHS = {
    "Tidekeepers": dict(place="Harbour Chapel", priest="Tidewarden", weekday=6,
                        service=(10 * H, int(11.5 * H)), colour=(40, 110, 150),
                        celebration=("Blessing of the Boats", "Summer", 6, "Harbour Waters", 11 * H, 14 * H),
                        lean={"Harbour Labour": 0.12, "Enterprise Party": 0.12},
                        topics=("the sea", "keeping the old ways", "looking after your own")),
    "Lantern Circle": dict(place="Lantern Hall", priest="Lanternkeeper", weekday=4,
                           service=(19 * H, int(20.5 * H)), colour=(200, 150, 40),
                           celebration=("Night of Lanterns", "Winter", 14, "Mirror Lake", 17 * H, 21 * H),
                           lean={"Town & Culture": 0.12, "Green Fjord": 0.12},
                           topics=("the light", "learning and doubt", "music and the lanterns")),
}
CHARITY_MAX = 1500            # kr a household a week


def devotion_word(d):
    return "devout" if d > 0.7 else "practising" if d > 0.4 else "casual"


class Religion:
    def __init__(self, world):
        self.world = world
        self.funds = {f: 5000.0 for f in FAITHS}
        self.attended = {}            # person id -> services this season
        self.places = {f: next(p for p in world.town.places if p.name == spec["place"])
                       for f, spec in FAITHS.items()}
        self._setup()

    # ---- setup ----

    def _setup(self):
        w, rng = self.world, self.world.rng
        names = sorted(FAITHS)
        done = set()
        for l in sorted(w.lives, key=lambda l: l.person.id):
            if l.person.id in done:
                continue
            # households mostly share a faith (couples more than flatmates)
            r = rng.random()
            faith = names[0] if r < 0.34 else names[1] if r < 0.68 else None
            for m in l.household:
                p = m.person
                same = m is l or (rng.random() < (0.75 if p.rel(l.person).role == "partner" else 0.4))
                f = faith if same else rng.choice(names + [None])
                p.faith = f
                if f:
                    age = p.age(w.now)
                    p.devotion = min(1.0, max(0.05, rng.betavariate(2, 2.6) + 0.003 * (age - 40)))
                done.add(p.id)
        # Priests belong to their faith, and are devout
        for l in w.lives:
            self._priest_faith(l)

    def faith_of_place(self, place):
        return next((f for f, p in self.places.items() if p is place), None)

    def _priest_faith(self, l):
        if l.job is not None and l.job.place.kind == "worship":
            f = self.faith_of_place(l.job.place)
            p = l.person
            if p.faith != f:
                p.faith = f
            p.devotion = max(p.devotion, 0.85)

    def priests(self, faith):
        place = self.places[faith]
        return [l for l in self.world.lives if l.job is not None and l.job.place is place]

    def is_priest(self, l):
        return l.job is not None and l.job.place.kind == "worship"

    # ---- services and celebrations ----

    def service_today(self, life, date):
        """A block for the planner: going to their service today?"""
        p = life.person
        if not p.faith or life.role == "visitor":
            return None
        spec = FAITHS[p.faith]
        if date.weekday_index != spec["weekday"] or self.places[p.faith].closed:
            return None
        if self.is_priest(life):
            return None                     # (they are working: it's their service)
        if self.world.rng.random() < 0.1 + 0.85 * p.devotion:
            s, e = spec["service"]
            return s, e, self.places[p.faith], f"{p.faith} service at {spec['place']}"
        return None

    def at_service(self, l, place):
        """After the service: mood, the collection, devotion."""
        w = self.world
        p = l.person
        f = self.faith_of_place(place)
        if f is None or p.faith != f:
            return
        p.change_mood(0.02 + 0.04 * p.devotion)
        give = 20 + 80 * p.devotion if p.money > 2000 else 0
        if give:
            p.spend(give, f"The collection at the {f} service", place.name)
            self.funds[f] += give
        p.devotion = min(1.0, p.devotion + 0.004)
        self.attended[p.id] = self.attended.get(p.id, 0) + 1
        l.last_social = w.tick
        w.diary(l, f"At the {f} service at {place.name}" + (f" (gave {give:.0f} kr)" if give else ""))

    def season_events(self, date, first):
        """The celebrations for the events calendar."""
        from social import TownEvent
        w = self.world
        evs = []
        first = date.total_days - date.day + 1      # (the season's first day)
        place = {p.orig_name: p for p in w.town.places}
        for f, spec in FAITHS.items():
            name, season, day, where, s, e = spec["celebration"]
            if season == date.season:
                ev = TownEvent(name, "faith", first + day - 1, s, e, place[where],
                               {"Nostalgic", "Party"}, 0, True, [])
                ev.faith = f
                ev.organisers = {l.person.id for l in self.priests(f)}
                evs.append(ev)
        return evs

    def desire(self, l, ev):
        p = l.person
        if p.faith == ev.faith:
            return 0.35 + 0.55 * p.devotion
        if p.faith is None:
            return 0.06 + 0.1 * p.openness
        return 0.02 + 0.06 * p.openness * (1 - p.devotion)

    # ---- conflict, persuasion and politics ----

    def talk(self, a, b):
        """Faith comes up in some conversations."""
        w, rng = self.world, self.world.rng
        pa, pb = a.person, b.person
        if a.role == "visitor" or b.role == "visitor":
            return
        da = pa.devotion if pa.faith else 0.0
        db = pb.devotion if pb.faith else 0.0
        if rng.random() > 0.03 + 0.12 * max(da, db):
            return
        ra, rb = pa.rel(pb), pb.rel(pa)
        if pa.faith and pa.faith == pb.faith:
            ra.nudge(0.015 + 0.02 * min(da, db))
            rb.nudge(0.015 + 0.02 * min(da, db))
            w.stats["faith shared"] += 1
            return
        # Different faiths, or one has none: the devout may take issue
        devout = max(da, db)
        agree = (pa.effective_agreeableness + pb.effective_agreeableness) / 2
        if devout > 0.6 and rng.random() < devout * (1.25 - agree) * 0.6:
            d = 0.03 + 0.04 * min(1.0, da + db - 0.6)
            ra.nudge(-d)
            rb.nudge(-d)
            w.stats["faith disagreements"] += 1
            if rng.random() < 0.25:
                what = (f"{pa.first_name} ({self.label(pa)}) and {pb.first_name} ({self.label(pb)}) "
                        f"disagreed about faith")
                w.log("faith", what, [pa.id, pb.id])
            return
        # Otherwise: curiosity; a close friend's faith can rub off
        for me, other, r in ((pa, pb, ra), (pb, pa, rb)):
            if other.faith and other.devotion > 0.5 and r.warmth > 0.55 and \
                    (not me.faith or me.devotion < 0.25):
                me.faith_pull = getattr(me, "faith_pull", 0.0) + 0.03 * me.openness * other.devotion
                if me.faith_pull > 0.3 and rng.random() < 0.3:
                    self._change(w.by_id[me.id], other.faith, f"after long talks with {other.first_name}",
                                 other.id)

    def label(self, p):
        return f"{devotion_word(p.devotion)} {p.faith}" if p.faith else "not religious"

    def strain(self, pa, pb):
        """Extra strain on a couple of different faiths (0..~0.4)."""
        if pa.faith == pb.faith:
            return 0.0
        da = pa.devotion if pa.faith else 0.0
        db = pb.devotion if pb.faith else 0.0
        return 0.4 * max(da, db) if max(da, db) > 0.4 else 0.0

    def party_lean(self, l):
        p = l.person
        if not p.faith:
            return {}
        return {party: v * (0.5 + p.devotion) for party, v in FAITHS[p.faith]["lean"].items()}

    def _change(self, l, faith, why, other=None):
        w = self.world
        p = l.person
        old = p.faith
        p.faith = faith
        p.faith_pull = 0.0
        if faith is None:
            p.devotion = 0.0
            w.log("faith", f"{p.name} has left the {old} ({why})", [p.id])
        else:
            p.devotion = 0.3
            what = f"converted from the {old} to the {faith}" if old else f"has joined the {faith}"
            w.log("faith", f"{p.name} {what} ({why})", [p.id] + ([other] if other else []))
        # their leanings shift with it
        if hasattr(w, "politics"):
            lean = w.politics.leaning(l)
            for party, v in FAITHS.get(old, {}).get("lean", {}).items() if old else ():
                lean[party] = max(0.0, lean[party] - v / 2)
            for party, v in FAITHS.get(faith, {}).get("lean", {}).items() if faith else ():
                lean[party] = min(1.0, lean[party] + v / 2)

    # ---- weekly and daily ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        for l in w.lives:
            self._priest_faith(l)
        # Priests visit lonely members
        for f in FAITHS:
            priests = self.priests(f)
            if not priests:
                continue
            lonely = [l for l in w.lives if l.person.faith == f and l.role != "visitor"
                      and w.tick - l.last_social > 3 * TICKS_PER_DAY]
            for l in lonely[:2]:
                pr = rng.choice(priests)
                l.last_social = w.tick
                l.person.change_mood(0.06)
                l.person.rel(pr.person).nudge(0.05)
                w.diary(l, f"Had a visit from {pr.person.name}, the {FAITHS[f]['priest']}")
        if date.weekday_index != 0:
            return
        # Weekly: faith found and lost
        for l in sorted(w.lives, key=lambda l: l.person.id):
            p = l.person
            if l.role == "visitor" or self.is_priest(l):
                continue
            partner = w.social.partner_of(l)
            q = partner.person if partner else None
            if not p.faith:
                if q and q.faith and q.devotion > 0.6 and rng.random() < 0.01:
                    self._change(l, q.faith, f"like {q.first_name}", q.id)
                continue
            # hard times and rows can shake it
            hard = (p.mood < -0.3) + (p.heartbreak_until is not None and p.heartbreak_until > date.total_days)
            if rng.random() < 0.004 * (1 - p.devotion) * (1 + 2 * hard):
                self._change(l, None, "it stopped meaning much" if not hard else "after hard times")
                continue
            if q and q.faith and q.faith != p.faith and q.devotion > p.devotion + 0.4 and rng.random() < 0.003:
                self._change(l, q.faith, f"for {q.first_name}", q.id)
                continue
            # devotion fades a little without services
            if not self.attended.get(p.id):
                p.devotion = max(0.05, p.devotion - 0.01)
        if date.day == 1:
            self.attended = {}

    def charity(self, payers, rent):
        """The congregation helps a member household that can't pay the rent."""
        w = self.world
        faiths = [m.person.faith for m in payers if m.person.faith and m.person.devotion > 0.3]
        if not faiths:
            return 0.0
        f = max(set(faiths), key=lambda x: (faiths.count(x), x))
        have = sum(max(0.0, m.person.money + m.person.savings) for m in payers)
        short = rent - have
        if short <= 0 or short > CHARITY_MAX or self.funds[f] < short:
            return 0.0
        give = short + 20
        self.funds[f] -= give
        for m in payers:
            m.person.receive(give / len(payers), f"Help with the rent from the {f}")
        w.log("faith", f"The {f} helped " + " and ".join(m.person.first_name for m in payers)
              + f" with the rent ({give:,.0f} kr)".replace(",", " "), [m.person.id for m in payers])
        return give
