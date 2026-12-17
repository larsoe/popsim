"""
social.py - People seeking each other out.

Appointments
    Friends make plans: after a good conversation ("Let's go hiking on
    Saturday!"), or because an outgoing person invites a friend. A plan has a
    time, a place and people; it goes into their schedules. Guests can say no:
    they don't like the host enough, don't fancy the activity, can't afford
    it, are working, or can't stand someone else who is coming. Bad weather
    rains off outdoor plans. Not turning up hurts.

Game nights
    Board game lovers who own games invite 2-4 friends home to play.

Clubs
    Weekly clubs with members who share an interest: pub quiz, hiking club,
    book circle, board game club, Sunday football, film club, sea bathers.
    Members drop out if they can't stand other members, and talk friends
    into joining.

Town events
    Each season has concerts, a film festival, market days, football matches,
    a book fair, and a beach party (summer) or Christmas market (winter).
    Whether someone goes depends on their taste, the weather, money, and
    whether their friends are going.

Romance
    Two single adults who are close friends and attracted to each other may
    start dating, later move in together, and may break up if things sour.
"""

from dataclasses import dataclass, field

from gametime import GameTime, TICKS_PER_HOUR as H, TICKS_PER_DAY, DAYS_PER_SEASON
from people import clamp
from economy import PRICE, spending_factor

WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def day_name(world, day):
    """'today', 'tomorrow' or a weekday name for an absolute day number."""
    d = day - world.now.total_days
    if d == 0:
        return "today"
    if d == 1:
        return "tomorrow"
    return f"on {WEEKDAY_NAMES[(day % DAYS_PER_SEASON) % 7]}"


def weekday_of(day):
    return (day % DAYS_PER_SEASON) % 7


# ---- Appointments -------------------------------------------------------------

@dataclass(eq=False)
class Appointment:
    day: int                  # absolute day number (GameTime.total_days)
    start: int                # tick of day
    end: int
    place: object
    kind: str                 # cafe, bar, cinema, hobby, games, party, date
    what: str                 # "coffee", "drinks", "hiking", "a game night", ...
    host: object              # Life
    guests: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    cancelled: bool = False
    showed_up: set = field(default_factory=set)   # person ids who arrived

    def people(self):
        return [self.host] + self.guests

    def label_for(self, life):
        others = [l.person.first_name for l in self.people() if l is not life]
        names = ", ".join(others[:-1]) + (" and " if len(others) > 1 else "") + others[-1]
        where = "home" if self.place is life.home else self.place.name
        return f"{self.what.capitalize()} with {names} ({where})"


def overlaps(a0, a1, b0, b1):
    return a0 < b1 and b0 < a1


class Social:
    MAX_FRIEND_INVITES = 0.12      # daily chance for a very outgoing person to invite someone

    def __init__(self, world):
        self.world = world
        self.appointments = []
        self.clubs = []
        self.events = []
        self._events_season = None

    # ---- helpers ----

    @property
    def rng(self):
        return self.world.rng

    def busy(self, life, day, start, end):
        """Is this person working, studying or already booked?"""
        from town import HOLIDAYS, HOLIDAY_SHUT
        wd = weekday_of(day)
        holiday = day in HOLIDAYS
        if life.role == "worker" and life.job and wd in life.job.days and \
                not (holiday and life.job.place.kind in HOLIDAY_SHUT):
            if overlaps(start, end, life.job.start - 3, life.job.end + 3):
                return True
        if life.role == "student" and wd < 5 and not holiday and \
                overlaps(start, end, 9 * H - 3, 15 * H + 3):
            return True
        if start < 8 * H or end > TICKS_PER_DAY - 1:
            return True
        for a in self.appointments:
            if a.day == day and not a.cancelled and life in a.people() and overlaps(start, end, a.start, a.end):
                return True
        return False

    def for_life(self, life, day):
        return [a for a in self.appointments
                if a.day == day and not a.cancelled and life in a.people()]

    def _slot(self, people, day, kind, place, dur):
        """First time on that day when everyone is free and the place is open."""
        wd = weekday_of(day)
        weekend = wd >= 5
        starts = {
            "cafe": [11, 14, 16] if weekend else [17.5, 18.5, 19.5],
            "bar": [19.5, 20.5],
            "cinema": [18, 19.5],
            "hobby": [10, 13] if weekend else [17.5],
            "games": [14, 18.5] if weekend else [18.5, 19],
            "party": [19],
            "dinner": [18, 19.5],
            "park": [11, 15] if weekend else [17.5],
        }[kind]
        hours = place.open_hours(wd) if place.kind not in ("home", "nature") else (0, 24)
        for h in starts:
            s = int(h * H)
            e = s + dur
            if hours is None or not (hours[0] * H <= s and e <= hours[1] * H):
                continue
            if all(not self.busy(l, day, s, e) for l in people):
                return s, e
        return None

    def _accepts(self, guest, host, kind, price, others, activity=None):
        """(yes/no, reason). Guests weigh the host, the activity, money and company."""
        g, rng = guest.person, self.rng
        w = g.rel(host.person).warmth
        need = {"party": 0.0, "date": 0.0}.get(kind, 0.1)
        if w < need:
            return False, "not keen"
        for o in others:
            if o is not guest and g.rel(o.person).warmth < -0.3:
                return False, f"won't go if {o.person.first_name} is there"
        if spending_factor(g, price) <= 0:
            return False, "can't afford it"
        if g.energy < 0.2:
            return False, "too tired"
        if kind == "hobby" and activity is not None:
            if g.opinions.get(activity.id, g.judge(activity, rng)) < 0.0:
                return False, f"doesn't like {activity.title.lower()}"
        if kind == "games" and g.attitude["game"] in ("dislike", "indifferent"):
            return False, "doesn't play board games"
        if kind == "cinema" and g.attitude["film"] == "dislike":
            return False, "doesn't like films"
        if rng.random() > 0.55 + 0.4 * w + 0.15 * g.mood:
            return False, "busy"
        return True, ""

    def invite(self, host, candidates, kind, day, reason="", max_guests=1, data=None):
        """Host invites people. Returns the appointment (with those who said yes) or None."""
        w, town, cat = self.world, self.world.town, self.world.catalog
        data = dict(data or {})
        # Children only make plans with children (and never at a bar); adults with adults
        if host.role == "child":
            if kind == "bar" or (data.get("place") is not None and data["place"].kind == "bar"):
                return None
            candidates = [c for c in candidates if c.role == "child"]
        else:
            candidates = [c for c in candidates if c.role != "child"]
        if not candidates:
            return None
        p = host.person
        activity = cat.works[data["activity"]] if "activity" in data else None
        if kind == "cafe":
            place, dur, what, price = host.favourite["cafe"], 9, "coffee", PRICE["cafe"]
        elif kind == "bar":
            place, dur, what, price = host.favourite["bar"], 15, "drinks", PRICE["bar"]
        elif kind == "cinema":
            place, dur, what, price = town.by_kind["cinema"][0], 15, "a film", PRICE["cinema"]
        elif kind == "games":
            place, dur, what, price = host.home, 18, "a game night", 0
        elif kind == "dinner":
            place = host.favourite.get("restaurant") or town.by_kind["restaurant"][0]
            dur, what, price = 9, "dinner", 320
        elif kind == "party":
            place = data.get("place") or host.home
            dur, what, price = 18, "a birthday party", 0
        elif kind == "park":
            place, dur, what, price = host.favourite["park"], 9, "a walk", 0
        elif kind == "hobby":
            settings = activity.extra["setting"]
            places = [pl for s in settings for pl in town.settings.get(s, [])]
            if "Home" in settings or not places:
                return None
            place = min(places, key=lambda pl: (pl.x - host.home.x) ** 2 + (pl.y - host.home.y) ** 2)
            dur, what, price = 15, activity.title.lower(), 0
        else:
            return None
        if spending_factor(p, price) <= 0 or place.closed:
            return None
        guests, declined = [], []
        for c in candidates:
            if len(guests) >= max_guests:
                break
            if c is host or getattr(c, "gone", False):
                continue
            ok, why = self._accepts(c, host, data.get("as", kind), price, guests, activity)
            if ok:
                guests.append(c)
            else:
                declined.append((c, why))
        if not guests:
            if declined and reason:
                c, why = declined[0]
                w.log("plans", f"{c.person.first_name} turned down {p.first_name}'s invitation "
                      f"to {what} ({why})", [p.id, c.person.id])
            return None
        slot = self._slot([host] + guests, day, kind, place, dur)
        if slot is None:
            return None
        appt = Appointment(day, slot[0], slot[1], place, kind, what, host, guests, data)
        appt.data.setdefault("price", price)
        self.appointments.append(appt)
        names = ", ".join(g.person.first_name for g in guests)
        when = f"{day_name(w, day)} at {slot[0] // H:02d}:{slot[0] % H * 10:02d}"
        where = "at home" if place is host.home else f"at {place.name}"
        no = ""
        if declined:
            no = " (" + "; ".join(f"{c.person.first_name}: {why}" for c, why in declined[:2]) + ")"
        w.log("plans", f"{p.first_name} invited {names} for {what} {where} {when}{no}",
              [p.id] + [g.person.id for g in guests])
        return appt

    def shared_plan(self, a, b):
        """A plan two people would both enjoy: an activity both like, else cinema/café/bar."""
        pa, pb, rng, w = a.person, b.person, self.rng, self.world
        season = w.now.season
        acts = []
        for act in w.catalog.by_kind["activity"]:
            if season not in act.extra["seasons"] or "Home" in act.extra["setting"]:
                continue
            oa, ob = pa.opinions.get(act.id), pb.opinions.get(act.id)
            if oa is not None and oa > 0.3 and ob is not None and ob > 0.2:
                acts.append((oa + ob, act))
        if acts and rng.random() < 0.6:
            _, act = max(acts, key=lambda t: t[0] + rng.uniform(0, 0.3))
            return "hobby", {"activity": act.id}
        if pa.attitude["film"] == "fan" and pb.attitude["film"] in ("fan", "casual") and rng.random() < 0.5:
            return "cinema", {}
        if (pa.extraversion + pb.extraversion) / 2 > 0.55 and rng.random() < 0.5:
            return "bar", {}
        return "cafe", {}

    # ---- triggers ----

    def after_conversation(self, a, b):
        """Called after a and b talked. Good talks lead to plans and club invitations."""
        pa, pb, rng = a.person, b.person, self.rng
        wa, wb = pa.rel(pb).warmth, pb.rel(pa).warmth
        if wa > 0.35 and wb > 0.35 and rng.random() < 0.3 * (0.5 + (pa.extraversion + pb.extraversion) / 2):
            host, guest = (a, b) if pa.extraversion >= pb.extraversion else (b, a)
            kind, data = self.shared_plan(host, guest)
            day = self.world.now.total_days + rng.randint(1, 3)
            self.invite(host, [guest], kind, day, reason="talk", data=data)
        # Talking a friend into joining a club
        if wa > 0.3 and wb > 0.2:
            for club in self.clubs:
                if pa.id in club.members and pb.id not in club.members and club.fits(b) > 0.05 \
                        and len(club.members) < club.max_members and rng.random() < 0.25:
                    club.members.add(pb.id)
                    self.world.log("clubs", f"{pa.first_name} talked {pb.first_name} into joining "
                                   f"the {club.name}", [pa.id, pb.id])
                    break

    def daily(self, date):
        """Proactive invitations, dates and game nights, made each morning for the coming days."""
        w, rng = self.world, self.rng
        today = date.total_days
        self.appointments = [a for a in self.appointments if a.day >= today - 1]
        for life in w.lives:
            p = life.person
            # Dates
            for pid, r in p.relations.items():
                if r.role == "dating" and pid in w.by_id and p.id < pid and rng.random() < 0.35:
                    other = w.by_id[pid]
                    kind = rng.choice(["cafe", "cinema", "bar", "park", "dinner"])
                    self.invite(life, [other], kind, today + 1, data={"as": "date"})
                # Couples: a dinner out now and then (more at weekends)
                if r.role == "partner" and pid in w.by_id and p.id < pid and \
                        rng.random() < (0.05 if date.weekday_index in (3, 4) else 0.015) * (1.3 - p.thrift):
                    self.invite(life, [w.by_id[pid]], "dinner", today + 1, data={"as": "date"})
            # Asking a friend out
            friends = [(r.warmth, pid) for pid, r in p.relations.items()
                       if r.warmth > 0.4 and r.meetings and pid in w.by_id
                       and r.role not in ("partner", "flatmate")]
            chance = self.MAX_FRIEND_INVITES * p.extraversion * (1 + p.mood)
            if friends and rng.random() < chance:
                _, pid = max(friends, key=lambda f: f[0] + rng.uniform(0, 0.3))
                other = w.by_id[pid]
                kind, data = self.shared_plan(life, other)
                self.invite(life, [other], kind, today + 2, reason="friend", data=data)
            # Game nights at home
            owned_games = [g for g in p.owned if g.startswith("game:")]
            if p.attitude["game"] == "fan" and len(owned_games) >= 2 and rng.random() < 0.08:
                cands = sorted(
                    (w.by_id[pid] for pid, r in p.relations.items()
                     if r.warmth > 0.15 and r.meetings and pid in w.by_id
                     and w.by_id[pid].person.attitude["game"] in ("fan", "casual")),
                    key=lambda l: -p.rel(l.person).warmth)
                if len(cands) >= 2:
                    self.invite(life, cands[:6], "games", today + 2, reason="games",
                                max_guests=rng.randint(2, 4))

    def weather_check(self, day, weather):
        """Outdoor plans are rained off."""
        for a in self.appointments:
            if a.day == day and not a.cancelled and a.kind in ("hobby", "park"):
                title = self.world.catalog.works[a.data["activity"]].title if a.kind == "hobby" else ""
                f = weather.activity_factor(title) if title else weather.outdoor_factor()
                if f < 0.3:
                    a.cancelled = True
                    self.world.log("plans", f"{a.host.person.first_name}'s plan ({a.what}) was "
                                   f"called off: {weather.kind}", [l.person.id for l in a.people()])

    # ---- clubs ----

    def setup_clubs(self):
        w = self.world
        for spec in CLUBS:
            place = next(p for p in w.town.places if p.name == spec["place"])
            club = Club(spec, place, w)
            scored = sorted(((club.fits(l), l) for l in w.lives), key=lambda t: -t[0])
            for score, l in scored:
                if score > 0.3 and len(club.members) < club.max_members and w.rng.random() < 0.7:
                    club.members.add(l.person.id)
            self.clubs.append(club)

    def club_meetings(self, life, date, weather):
        """Club blocks for a person today (planner decides on clashes)."""
        out = []
        for club in self.clubs:
            if life.person.id not in club.members or club.weekday != date.weekday_index:
                continue
            if club.place.closed:
                continue
            if club.outdoor and weather.activity_factor(club.activity_title(date)) < 0.3:
                continue
            if self.rng.random() < 0.8 * (0.5 + life.person.energy):
                out.append(club)
        return out

    def weekly_clubs(self):
        """Mondays: new book for the book circle; members who can't stand others drop out."""
        w = self.world
        for club in self.clubs:
            if club.kind == "club_books":
                books = w.catalog.by_kind["book"]
                club.book = w.rng.choices(books, [b.fame for b in books])[0]
            for pid in list(club.members):
                if pid not in w.by_id:
                    club.members.discard(pid)
                    continue
                p = w.by_id[pid].person
                foes = [q for q in club.members if q != pid and p.rel(w.by_id[q].person).warmth < -0.3]
                if len(foes) >= 2 or (foes and w.rng.random() < 0.3):
                    club.members.discard(pid)
                    foe = w.by_id[foes[0]].person.first_name
                    w.log("clubs", f"{p.first_name} left the {club.name} (can't stand {foe})", [pid])

    # ---- town events ----

    def plan_season(self, date):
        """Make the events calendar for the season that starts at `date`."""
        w, rng, cat = self.world, self.rng, self.world.catalog
        first = date.total_days
        season = date.season
        sat = [first + d for d in range(DAYS_PER_SEASON) if (d % 7) == 5]
        fri = [first + d for d in range(DAYS_PER_SEASON) if (d % 7) == 4]
        sun = [first + d for d in range(DAYS_PER_SEASON) if (d % 7) == 6]
        place = {p.orig_name: p for p in w.town.places}
        outdoor_ok = season in ("Spring", "Summer")
        evs = []
        # Concerts
        artists = sorted({t for s in cat.by_kind["song"] for t in s.topics if t.endswith(" songs")})
        genres = ["Jazz", "Soul", "Punk", "Folk", "Disco", "Hip-hop", "Country", "Reggae", "Metal"]
        for day in rng.sample(fri + sat, 2):
            theme = rng.choice(artists + genres)
            name = f"{theme[:-6]} tribute night" if theme.endswith(" songs") else f"{theme} night"
            venue = place["Town Square"] if outdoor_ok else place["The Square Pub"]
            works = [s.id for s in cat.by_kind["song"] if theme in s.topics]
            evs.append(TownEvent(name, "concert", day, int(19.5 * H), int(22.5 * H), venue,
                                 {"Music", theme}, 200, outdoor_ok, works))
        # Film festival (Fri-Sun): only if the Film Club is active enough to run it
        film_club = self.club_named("Film Club")
        if self.club_active(film_club):
            themes = sorted({t for f in cat.by_kind["film"] for t in f.topics
                             if (t.endswith(" films") and not t[0].isdigit()) or t.endswith(" cinema")})
            # the organisers pick a theme they love
            theme = max(themes, key=lambda t: (sum(w.everyone[m].person.interest(t)
                                                   for m in sorted(film_club.members) if m in w.everyone)
                                               + rng.uniform(0, 0.8), t))
            works = [f.id for f in cat.by_kind["film"] if theme in f.topics]
            start = rng.choice(fri[:-1])
            for d in range(3):
                ev = TownEvent(f"{theme} festival", "festival", start + d, 17 * H, 23 * H,
                               place["Bio Central"], {"Film", theme}, 150, False, works)
                ev.organisers = set(film_club.members)
                evs.append(ev)
            self._organised(film_club, f"a {theme} festival at Bio Central")
        else:
            self._not_held(film_club, "film festival")
        # Market days
        for day in rng.sample(sat, 2):
            evs.append(TownEvent("Market day", "market", day, 10 * H, 15 * H, place["Town Square"],
                                 {"Food", "Cooking", "Hobbies"}, 0, True, []))
        # Book fair: only if the Book Circle is active enough to run it
        circle = self.club_named("Book Circle")
        if self.club_active(circle):
            day = rng.choice(sat)
            works = [b.id for b in rng.sample(cat.by_kind["book"], 40)]
            ev = TownEvent("Book fair", "fair", day, 11 * H, 16 * H, place["Town Library"],
                           {"Books"}, 0, False, works)
            ev.organisers = set(circle.members)
            evs.append(ev)
            self._organised(circle, "a book fair at the Town Library")
        else:
            self._not_held(circle, "book fair")
        # The national day (17th of spring): a parade, everything shut, everyone out
        if season == "Spring":
            day = first + NATIONAL_DAY - 1
            evs.append(TownEvent("National Day parade", "national", day, 10 * H, 15 * H,
                                 place["Town Square"], {"Nostalgic", "Party", "Food"}, 0, True, []))
        # The Harbour Festival: three days of music on Town Square in midsummer
        if season == "Summer":
            for d in range(3):
                evs.append(TownEvent(f"Harbour Festival (day {d + 1})", "festival_town",
                                     first + FESTIVAL_DAY - 1 + d, 14 * H, 23 * H, place["Town Square"],
                                     {"Music", "Party", "Summer fun", "Danceable"}, 250, True, []))
        if season == "Summer":
            evs.append(TownEvent("Beach party", "party", rng.choice(sat), 18 * H, 23 * H,
                                 place["Sandvik Beach"], {"Party", "Summer fun", "Danceable"}, 0, True, []))
        if hasattr(w, "religion"):
            evs += w.religion.season_events(date, first)
        if hasattr(w, "community"):
            evs += w.community.season_events(date, first)
        if hasattr(w, "classes"):
            evs += w.classes.season_events(date)
        if season == "Winter":
            for d in range(3):
                evs.append(TownEvent("Christmas market", "market", first + 19 + d, 15 * H, 21 * H,
                                     place["Town Square"], {"Food", "Nostalgic", "Cooking"}, 0, True, []))
        self.events += evs
        w.log("day", f"{season} events: " + ", ".join(sorted({e.name for e in evs})))

    def club_named(self, name):
        return next((c for c in self.clubs if c.name == name), None)

    def club_active(self, club):
        """A club runs a festival only with enough members who still live here."""
        if club is None:
            return False
        w = self.world
        here = [m for m in club.members if m in w.everyone and not getattr(w.everyone[m], "gone", False)]
        return len(here) >= CLUB_ORGANISERS

    def _organised(self, club, what):
        w = self.world
        ids = sorted(club.members)
        names = [w.everyone[m].person.name for m in ids[:4] if m in w.everyone]
        more = f" and {len(ids) - 4} more" if len(ids) > 4 else ""
        w.log("events", f"The {club.name} is organising {what} this {w.now.season.lower()} "
              f"({', '.join(names)}{more})", ids)

    def _not_held(self, club, what):
        w = self.world
        n = len(club.members) if club else 0
        w.log("events", f"No {what} this {w.now.season.lower()}: the {club.name if club else 'club'} "
              f"has only {n} member{'s' if n != 1 else ''} (it needs {CLUB_ORGANISERS} to run one)", [])

    def capacity(self, ev):
        return EVENT_CAPACITY.get(ev.kind) or VENUE_CAPACITY.get(ev.place.orig_name, 60)

    def todays_events(self, day):
        return [e for e in self.events if e.day == day]

    def decide_attendance(self, day, weather):
        """Who goes to today's events. Friends going makes people more likely to go."""
        w, rng = self.world, self.rng
        for ev in self.todays_events(day):
            if ev.cancelled:
                continue
            if ev.place.closed:
                ev.cancelled = True
                w.log("events", f"The {ev.name} was cancelled: {ev.place.name} has closed")
                continue
            if ev.outdoor and weather.outdoor_factor() < 0.3 and ev.kind != "national":
                ev.cancelled = True
                w.log("events", f"The {ev.name} was cancelled because of the {weather.kind}")
                continue
            desire = {}
            for l in w.lives:
                p = l.person
                if self.busy(l, day, ev.start, ev.end) or spending_factor(p, ev.price) <= 0:
                    continue
                if ev.kind in ("rally", "debate"):
                    desire[l] = w.politics.desire(l, ev)
                    continue
                if ev.kind in ("midsummer", "streetparty"):
                    desire[l] = w.community.desire(l, ev) * (weather.outdoor_factor() if ev.outdoor else 1)
                    continue
                if ev.kind == "faith":
                    desire[l] = w.religion.desire(l, ev) * (weather.outdoor_factor() if ev.outdoor else 1)
                    continue
                interest = sum(p.interest(t) for t in sorted(ev.topics)) / len(ev.topics)
                # the event's own theme (genre, director...) matters most
                theme = [t for t in ev.topics if t not in ("Music", "Film", "Books")]
                focus = max((p.interest(t) for t in theme), default=interest)
                d = 0.02 + 0.5 * max(0.0, focus) + 0.15 * max(0.0, interest) \
                    + 0.08 * p.extraversion + 0.05 * p.mood
                if ev.kind in ("market", "match"):
                    d += 0.04
                if ev.kind == "national":
                    d = 0.55 + 0.25 * p.extraversion + 0.1 * p.mood
                elif ev.kind == "festival_town":
                    d += 0.12
                game = getattr(ev, "game", None)
                if game is not None:
                    team = w.baseball
                    if team.plays(l):
                        continue                  # (they are playing)
                    # family and friends of the players come to cheer
                    close = sum(1 for pid in team.players if p.relations.get(pid) is not None
                                and p.relations[pid].warmth > 0.4)
                    d += 0.12 * min(close, 3)
                    if game.final:
                        d += 0.2
                if ev.outdoor and ev.kind != "national":
                    d *= weather.outdoor_factor()
                desire[l] = d
            likely = [l for l, d in desire.items() if d > 0.25]      # (a list: rel() below adds entries in this order)
            final = []
            for l, d in desire.items():
                friends = sum(1 for o in likely if o is not l and l.person.rel(o.person).warmth > 0.3)
                d = min(0.8, d + 0.07 * friends)
                if rng.random() < d:
                    final.append((d, l))
            # The organisers are there anyway
            for pid in sorted(getattr(ev, "organisers", ())):
                if pid in w.by_id and not self.busy(w.by_id[pid], day, ev.start, ev.end):
                    ev.attendees.add(pid)
            # People don't know it will be full: some come and find it is
            cap = self.capacity(ev)
            for d, l in sorted(final, key=lambda t: -t[0])[:int(cap * 1.2)]:
                ev.attendees.add(l.person.id)
            if ev.attendees:
                w.log("events", f"{ev.name} at {ev.place.name} today: {len(ev.attendees)} going")

    # ---- romance ----

    def romance(self):
        """Daily: new couples, moving in, break-ups."""
        w, rng = self.world, self.rng
        single = {l.person.id for l in w.lives if not self.partner_of(l) and l.role != "child"
                  and l.person.age(w.now) >= 18}            # (never children)
        seen = set()
        for l in w.lives:
            p = l.person
            for pid, r in list(p.relations.items()):
                if pid not in w.by_id or (p.id, pid) in seen:
                    continue
                o = w.by_id[pid]
                q = o.person
                back = q.rel(p)
                seen.add((pid, p.id))
                today = w.now.total_days
                # Exes get back together now and then
                if r.role == "ex" and p.id in single and pid in single and r.ended is not None \
                        and today - r.ended >= 20 and r.warmth > 0.5 and back.warmth > 0.5 \
                        and w.chemistry(p, q) > 0 and rng.random() < 0.02:
                    r.role = back.role = "dating"
                    r.dates = back.dates = 10
                    single -= {p.id, pid}
                    p.change_mood(0.3)
                    q.change_mood(0.3)
                    w.log("romance", f"{p.name} and {q.name} got back together", [p.id, pid])
                    continue
                # Start dating (not while heartbroken)
                if p.id in single and pid in single and r.role not in ("ex", "flatmate") \
                        and today >= p.heartbreak_until and today >= q.heartbreak_until \
                        and r.warmth > 0.6 and back.warmth > 0.6 and r.meetings >= 3 \
                        and q.sex in p.attraction and p.sex in q.attraction \
                        and abs(p.age(w.now) - q.age(w.now)) <= max(6, (p.age(w.now) + q.age(w.now)) // 10) \
                        and w.chemistry(p, q) > -0.05 and rng.random() < 0.1:
                    r.role = back.role = "dating"
                    r.dates = back.dates = 0
                    single -= {p.id, pid}
                    p.change_mood(0.3)
                    q.change_mood(0.3)
                    w.log("romance", f"{p.name} and {q.name} started dating", [p.id, pid])
                    continue
                if r.role == "dating":
                    r.dates += 1
                    back.dates = r.dates
                    keen = w.ambitions.wants(l, "move_in") or w.ambitions.wants(o, "move_in")
                    if (r.dates >= 14 and r.warmth > 0.75 and back.warmth > 0.75 and rng.random() < 0.1) or \
                            (keen and r.dates >= 8 and min(r.warmth, back.warmth) > 0.6 and rng.random() < 0.2):
                        w.life_events.move_in_together(l, o)
                        continue
                    if min(r.warmth, back.warmth) < 0.3 and rng.random() < 0.3:
                        w.life_events.break_up(l, o)
                elif r.role == "partner":
                    # Living together: feelings drift, chemistry pulls one way or the other,
                    # and everyday life wears on them
                    for rr in (r, back):
                        rr.warmth = clamp(rr.warmth + rng.gauss(0, 0.012) + 0.008 * w.chemistry(p, q))
                    self._wear(l, o, r, back)
                    if min(r.warmth, back.warmth) < 0.25 and rng.random() < 0.25:
                        w.life_events.break_up(l, o)

    ROWS = ["money", "chores", "never seeing each other", "the in-laws", "where to go on holiday",
            "who forgot what", "music too loud", "friends", "the future"]

    def _wear(self, a, b, rab, rba):
        """What wears a couple down: rows, money worries, jealousy, bad moods
        and too little time together. (Good times together help.)"""
        w, rng = self.world, self.rng
        pa, pb = a.person, b.person
        hit = 0.0
        stress = 0.0
        # Money worries: little money left, or behind with the rent
        money = pa.money + pa.savings + pb.money + pb.savings
        rent = w.housing.rent_of(a.home) if a.home.kind == "home" else 0
        if money < 3 * rent or w.housing.arrears.get(id(a.household)):
            hit += 0.012
            stress += 0.4
        # Long bad moods
        if pa.mood < -0.3 or pb.mood < -0.3:
            hit += 0.009
            stress += 0.3
        # Too little time together: one works early, the other late
        if a.job and b.job and abs(a.job.start - b.job.start) >= 48:
            hit += 0.006
            stress += 0.2
        # Different faiths (if one of them is devout)
        strain = w.religion.strain(pa, pb) if hasattr(w, "religion") else 0.0
        hit += 0.006 * strain
        stress += strain
        # Good times: both in a good mood
        if pa.mood > 0.2 and pb.mood > 0.2:
            hit -= 0.003
        for rr in (rab, rba):
            rr.warmth = clamp(rr.warmth - hit)
        # A row
        agree = (pa.effective_agreeableness + pb.effective_agreeableness) / 2
        if rng.random() < 0.01 + 0.03 * (1 - agree) + 0.03 * stress - 0.03 * max(0.0, w.chemistry(pa, pb)):
            d = rng.uniform(0.05, 0.1)
            for rr in (rab, rba):
                rr.warmth = clamp(rr.warmth - d)
            pa.change_mood(-0.05)
            pb.change_mood(-0.05)
            w.stats["rows"] += 1
            topic = "faith" if strain and rng.random() < 0.5 else rng.choice(self.ROWS)
            w.log("romance", f"{pa.first_name} and {pb.first_name} had a row about {topic}",
                  [pa.id, pb.id])
        # Jealousy: the partner is getting close to someone else
        for x, y, ryx in ((pa, pb, rba), (pb, pa, rab)):
            rival = max((pid for pid, rr in x.relations.items()
                         if rr.warmth > 0.65 and rr.meetings >= 5 and rr.role == "" and pid != y.id
                         and pid in w.by_id and w.by_id[pid].person.sex in x.attraction
                         and w.by_id[pid].role != "child"),
                        key=lambda pid: x.relations[pid].warmth, default=None)
            if rival is None:
                continue
            if rng.random() < 0.012 * (1.4 - y.effective_agreeableness):
                z = w.by_id[rival].person
                ryx.warmth = clamp(ryx.warmth - 0.06)
                y.rel(z).warmth = clamp(y.rel(z).warmth - 0.1)
                y.change_mood(-0.06)
                w.stats["jealousy"] += 1
                w.log("romance", f"{y.first_name} is jealous of {x.first_name}'s friendship with "
                      f"{z.first_name}", [y.id, x.id, z.id])

    def partner_of(self, life):
        for pid, r in life.person.relations.items():
            if r.role in ("partner", "dating") and pid in self.world.by_id:
                return self.world.by_id[pid]
        return None


# ---- Clubs ---------------------------------------------------------------------

CLUBS = [
    dict(name="Thursday Pub Quiz", weekday=3, start=19 * H, end=21 * H + 3, place="The Square Pub",
         kind="club_quiz", topics=["Trivia", "History", "Science", "Humour"], price=PRICE["club_quiz"]),
    dict(name="Saturday Hiking Club", weekday=5, start=10 * H, end=14 * H, place="Old Forest",
         kind="hobby", activity="Hiking"),
    dict(name="Book Circle", weekday=1, start=19 * H, end=21 * H, place="Station Café",
         kind="club_books", topics=["Books"], price=PRICE["cafe"]),
    dict(name="Board Game Club", weekday=2, start=18 * H, end=22 * H, place="Dice & Meeples",
         kind="games", price=PRICE["games"]),
    dict(name="Film Club", weekday=0, start=19 * H, end=21 * H + 3, place="Bio Central",
         kind="cinema", price=PRICE["cinema"]),
    dict(name="Sea Bathers", weekday=6, start=9 * H, end=10 * H, place="Sandvik Beach",
         kind="hobby", activity="Winter bathing", summer_activity="Sea swimming"),
    dict(name="Photo Club", weekday=3, start=int(18.5 * H), end=int(20.5 * H), place="Community Centre",
         kind="club_photo", topics=["Photography", "Art"]),
]


class Club:
    max_members = 10

    def __init__(self, spec, place, world):
        self.spec = spec
        self.name = spec["name"]
        self.weekday = spec["weekday"]
        self.start, self.end = spec["start"], spec["end"]
        self.place = place
        self.kind = spec["kind"]
        self.price = spec.get("price", 0)
        self.members = set()
        self.book = None
        self.world = world
        titles = {a.title: a for a in world.catalog.by_kind["activity"]}
        self.activity = titles.get(spec.get("activity"))
        self.summer_activity = titles.get(spec.get("summer_activity"))
        self.outdoor = self.activity is not None

    def activity_for(self, date):
        if self.summer_activity is not None and date.season in ("Spring", "Summer"):
            return self.summer_activity
        return self.activity

    def activity_title(self, date):
        a = self.activity_for(date)
        return a.title if a else ""

    def fits(self, life):
        """How well a person fits the club (higher = more likely to join)."""
        p = life.person
        ext = 0.25 * p.extraversion
        if self.activity is not None:
            acts = [a for a in (self.activity, self.summer_activity) if a is not None]
            best = max(p.opinions.get(a.id, p.judge(a, self.world.rng) - 0.2) for a in acts)
            if self.activity.title == "Football" and p.age(self.world.now) > 50:
                return -1
            return best + ext - 0.2
        if self.kind == "games":
            return {"fan": 0.6, "casual": 0.1}.get(p.attitude["game"], -1) + ext
        if self.kind == "cinema":
            return {"fan": 0.4, "casual": -0.1}.get(p.attitude["film"], -1) + ext
        if self.kind == "club_books":
            return {"fan": 0.4, "casual": 0.0}.get(p.attitude["book"], -1) + ext
        if self.kind == "club_photo":
            topics = self.spec["topics"]
            return max(p.interest(t) for t in topics) + 0.2 * p.extraversion - 0.15
        if self.kind == "club_quiz":
            topics = self.spec["topics"]
            return sum(p.interest(t) for t in topics) / len(topics) + 0.6 * p.extraversion - 0.1
        return -1


# ---- Town events -------------------------------------------------------------------

CLUB_ORGANISERS = 4        # members a club needs to run a festival
NATIONAL_DAY = 17          # of spring
FESTIVAL_DAY = 19          # of summer (a Friday): the Harbour Festival, Fri-Sun
EVENT_CAPACITY = {"national": 1000, "festival_town": 260, "debate": 90, "rally": 150, "faith": 250,
                  "midsummer": 400, "streetparty": 90}
VENUE_CAPACITY = {"The Square Pub": 35, "Bio Central": 45, "Town Library": 40,
                  "Town Square": 90, "South Park": 80, "Sandvik Beach": 80, "University Ballpark": 220}

@dataclass(eq=False)
class TownEvent:
    name: str
    kind: str                 # concert, festival, market, match, fair, party
    day: int
    start: int
    end: int
    place: object
    topics: set
    price: int
    outdoor: bool
    works: list               # songs / films / books featured
    attendees: set = field(default_factory=set)
    cancelled: bool = False
    organisers: set = field(default_factory=set)   # club members running it
    game: object = None                            # baseball.Game for home games
    turned_away: int = 0                           # came, but it was full
    full_price: int = None                         # (price is what people pay: see politics.py)

    def __post_init__(self):
        if self.full_price is None:
            self.full_price = self.price
