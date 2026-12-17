"""
community.py - Neighbours, street parties, Christmas and Midsummer.

Neighbours are people in the same building, or in the next building along the
same street (within a short walk). Neighbours who are at home in the evening
greet each other now and then; they borrow things (sugar, a ladder, a drill);
a party or a loud evening game night can bring a complaint from a neighbour
who isn't very easy-going. Friendships and feuds grow from that.

Street parties: on a Saturday in summer the bigger streets hold a street
party for the people who live there.

Christmas (Winter 24-26): in the weeks before, people buy presents for their
partner and close friends (something the other person likes: a book, a
record, a game, gear, flowers, a camera...); on Christmas Eve households
have Christmas dinner at home and give their presents, and people on their
own join a friend's household. Christmas Day is a public holiday.

Midsummer (Summer 23): a bonfire on Sandvik Beach in the evening.
"""

from gametime import TICKS_PER_DAY
from economy import PRICE

H = TICKS_PER_DAY // 24
CHRISTMAS = 24                # Winter 24 (Christmas Eve); Winter 25 is a public holiday
MIDSUMMER = 23                # of summer
NEAR = 70                     # px: the next building along the street
GIFT_KINDS = ("book", "song", "game", "film", "activity")
SHOP_FOR = {"bookshop": "book", "record_shop": "song", "game_shop": "game", "sports_shop": "activity"}


class Community:
    def __init__(self, world):
        self.world = world
        self.near = {}                # home place id -> [home places that count as neighbours]
        homes = [p for p in world.town.places if p.kind == "home"]
        for h in homes:
            self.near[h.id] = [o for o in homes if o is h or (o.street == h.street and
                                                              ((o.x - h.x) ** 2 + (o.y - h.y) ** 2) ** 0.5 < NEAR)]
        self.presents = []            # (giver id, recipient id, work id or "flowers")

    def neighbours(self, l):
        if l.home.kind != "home" or l.role in ("visitor", "child"):
            return []
        places = self.near.get(l.home.id, [l.home])
        mine = set(id(m) for m in l.household or [l])
        return [o for o in self.world.lives if o.home in places and id(o) not in mine
                and o.role not in ("visitor", "child")]

    # ---- every evening: neighbours ----

    def tick(self):
        w, rng = self.world, self.world.rng
        tod = w.now.tick_of_day
        if tod == 20 * H and self.christmas_eve(w.now):
            self.christmas(w.now)
        if tod not in (17 * H, 19 * H, 21 * H):
            return
        today = w.now.total_days
        for l in w.lives:
            if l.loc is not l.home or l.role == "visitor" or rng.random() > 0.25:
                continue
            here = [o for o in self.neighbours(l) if o.loc is o.home]
            if not here:
                continue
            o = rng.choice(here)
            p, q = l.person, o.person
            r, back = p.rel(q), q.rel(p)
            roll = rng.random()
            if roll < 0.6:
                r.nudge(0.015)
                back.nudge(0.015)
                r.meetings += 1
                w.stats["neighbour greetings"] += 1
            elif roll < 0.8:
                what = rng.choice(["some sugar", "a ladder", "a drill", "eggs", "a pump for a bike",
                                   "a corkscrew", "some milk", "a baking tin"])
                r.nudge(0.03)
                back.nudge(0.04)
                w.diary(l, f"Borrowed {what} from {q.name}, a neighbour")
                w.stats["neighbour borrows"] += 1
            # Noise: a party or a game night next door, and a neighbour who isn't easy-going
            loud = o.activity is not None and o.activity.kind in ("party", "games") and tod >= 21 * H
            if loud and p.agreeableness < 0.35 and rng.random() < 0.5:
                r.nudge(-0.08)
                back.nudge(-0.06)
                w.log("neighbours", f"{p.name} complained to {q.name} about the noise next door",
                      [p.id, q.id])
                w.stats["noise complaints"] += 1
                if r.warmth < -0.3 and back.warmth < -0.3:
                    w.log("neighbours", f"{p.name} and {q.name} are not speaking (a neighbours' feud)",
                          [p.id, q.id])

    # ---- the calendar ----

    def season_events(self, date, first):
        """Street parties (summer) and the Midsummer bonfire, for the events calendar."""
        from social import TownEvent
        w, rng = self.world, self.world.rng
        evs = []
        first = date.total_days - date.day + 1      # (the season's first day)
        place = {p.orig_name: p for p in w.town.places}
        if date.season == "Summer":
            evs.append(TownEvent("Midsummer bonfire", "midsummer", first + MIDSUMMER - 1, 19 * H, 24 * H - 1,
                                 place["Sandvik Beach"], {"Party", "Summer fun", "Nostalgic"}, 0, True, []))
            streets = {}
            for h in w.town.places:
                if h.kind == "home":
                    streets.setdefault(h.street, []).append(h)
            big = sorted(((sum(1 for l in w.lives if l.home in hs), st, hs) for st, hs in streets.items()),
                         key=lambda t: (-t[0], t[1]))[:3]
            from social import weekday_of
            sats = [first + d for d in range(28) if weekday_of(first + d) == 5 and d < 26
                    and first + d > date.total_days]
            for n, street, hs in big:
                if n < 8 or not sats:
                    continue
                host = max(hs, key=lambda h: h.capacity)
                ev = TownEvent(f"Street party on {street}", "streetparty", rng.choice(sats), 15 * H, 21 * H,
                               host, {"Party", "Food", "Summer fun"}, 0, True, [])
                ev.street = street
                evs.append(ev)
        return evs

    def desire(self, l, ev):
        p = l.person
        if ev.kind == "midsummer":
            return 0.35 + 0.3 * p.extraversion
        if ev.kind == "streetparty":
            return 0.55 + 0.25 * p.extraversion if l.home.street == ev.street else 0.0
        return 0.0

    def is_holiday(self, day):
        """Christmas Day (and Boxing Day): a public holiday."""
        from gametime import DAYS_PER_SEASON
        d = day % (4 * DAYS_PER_SEASON)
        return d in (3 * DAYS_PER_SEASON + CHRISTMAS, 3 * DAYS_PER_SEASON + CHRISTMAS + 1)

    def christmas_eve(self, date):
        return date.season == "Winter" and date.day == CHRISTMAS

    def shopping_season(self, date):
        return date.season == "Winter" and 8 <= date.day < CHRISTMAS

    # ---- Christmas ----

    def present_list(self, l):
        """Who they buy for: partner and closest friends (and their household)."""
        p = l.person
        w = self.world
        out = []
        for pid, r in p.relations.items():
            if pid in w.by_id and (r.role in ("partner", "dating") or r.warmth > 0.55):
                out.append((r.role in ("partner", "dating"), r.warmth, pid))
        out.sort(reverse=True)
        bought = {rec for g, rec, _ in self.presents if g == p.id}
        return [pid for _, _, pid in out[:4] if pid not in bought]

    def christmas_shop(self, l, place):
        """At a shop in December: presents for people who'd like what this shop sells."""
        w, rng = self.world, self.world.rng
        p = l.person
        kind = SHOP_FOR.get(place.kind)
        if kind is None:
            return
        cat = w.catalog
        for pid in self.present_list(l):
            q = w.by_id[pid].person
            if q.attitude.get(kind) not in ("fan", "likes") or p.money < PRICE[kind] + 1000:
                continue
            pool = [x for x in cat.by_kind[kind] if x.id not in q.owned]
            if not pool:
                continue
            # what they think the other would like (they know them a bit)
            gift = max(rng.sample(pool, min(12, len(pool))), key=lambda x: q.judge(x, rng) + rng.uniform(0, 0.3))
            if not w.economy.sale(place, PRICE[kind], p, what=f"A Christmas present: {p.name}"):
                continue
            p.spend(PRICE[kind], f"Christmas present for {q.first_name}", place.name)
            self.presents.append((p.id, pid, gift.id))
            w.stats["christmas presents"] += 1

    def christmas(self, date):
        """Christmas Eve: dinner at home and the presents."""
        w, rng = self.world, self.world.rng
        from conversation import name_of
        given = 0
        for giver, rec, wid in self.presents:
            g, r = w.by_id.get(giver), w.by_id.get(rec)
            if g is None or r is None:
                continue
            q = r.person
            work = w.catalog.works[wid]
            q.owned.add(wid)
            q.got[wid] = (date.total_days, f"a Christmas present from {g.person.first_name}")
            o = q.judge(work, rng)
            q.rel(g.person).nudge(0.06 if o > 0.2 else 0.02)
            g.person.rel(q).nudge(0.03)
            q.change_mood(0.05)
            w.diary(r, f"Got {name_of(work)} for Christmas from {g.person.first_name}"
                       + (" - loved it" if o > 0.4 else ""))
            given += 1
        self.presents = []
        # Dinner: households at home; people on their own join a friend
        alone = 0
        for l in w.lives:
            if l.role == "visitor":
                continue
            hh = [m for m in (l.household or [l]) if m.role != "visitor"]
            if len(hh) > 1 or w.social.partner_of(l) is not None:
                l.person.change_mood(0.15)
                continue
            friend = None
            for pid, rr in sorted(l.person.relations.items(), key=lambda kv: -kv[1].warmth):
                if pid in w.by_id and rr.warmth > 0.45:
                    friend = w.by_id[pid]
                    break
            if friend is not None:
                l.person.change_mood(0.12)
                l.person.rel(friend.person).nudge(0.05)
                friend.person.rel(l.person).nudge(0.04)
                w.diary(l, f"Christmas Eve with {friend.person.first_name}")
            else:
                l.person.change_mood(-0.08)
                w.diary(l, "Christmas Eve alone")
                alone += 1
        w.log("holiday", f"Christmas Eve: {given} presents under the trees, and dinner at home all over "
              f"town" + (f" ({alone} people spent it alone)" if alone else ""), [])
