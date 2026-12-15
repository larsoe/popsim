"""
politics.py - Parties, the town budget, the mayor and the yearly election.

Four (made-up) parties:

    Harbour Labour   rent support for those who can't pay, a town jobs scheme
                     for the unemployed; income tax 10%
    Enterprise Party lower taxes (5% income, 2% business), cheaper rent for
                     shops and cafés
    Green Fjord      more buses (every 20 minutes all day), upkeep of the parks,
                     beach and forest; income tax 9%
    Town & Culture   half-price tickets for concerts, festivals and games, money
                     for the Harbour Gulls; income tax 9%

About a third of adults are members, chosen by their situation and interests;
everyone has leanings (how much they like each party), which move when
politics comes up in conversation (friends sway each other; strong
disagreement cools a friendship a little), at rallies and at the debate.

The town budget: taxes on wages and on business sales come in every day; the
town's basic services and the mayor's programmes go out. If the money runs
out, the mayor cuts the most expensive programme.

The election (every spring, a one-year term):
    Spring 1          the parties pick their candidates
    Spring 7-15       a rally for each party on Town Square (evenings)
    Spring 13         the debate at the Town Hall (19:00-21:00)
    Spring 20 (Sat)   people walk to the Town Hall to vote, 08:00-20:00;
                      the count is at 20:00 and the winner is mayor from Monday
Members vote for their party about 85% of the time; the rest go by their
leanings, their friends and how the town is doing under the current mayor.
The mayor works at the Town Hall on weekdays.
"""

import math
from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY, DAYS_PER_SEASON, DAYS_PER_YEAR

H = TICKS_PER_DAY // 24

PARTIES = {
    "Harbour Labour": dict(colour=(200, 60, 60), short="Labour",
                           issues="rent support, a town jobs scheme",
                           programmes=["rent_support", "jobs_scheme"], tax=0.10, business_tax=0.015,
                           running=15000),
    "Enterprise Party": dict(colour=(60, 90, 190), short="Enterprise",
                             issues="lower taxes, cheaper rent for businesses",
                             programmes=["business_relief"], tax=0.05, business_tax=0.005,
                             running=10000),
    "Green Fjord": dict(colour=(60, 150, 70), short="Green",
                        issues="more buses, parks, beach and forest",
                        programmes=["buses", "nature"], tax=0.09, business_tax=0.015,
                        running=15000),
    "Town & Culture": dict(colour=(140, 80, 170), short="Culture",
                           issues="cheaper festivals and games, money for the Gulls",
                           programmes=["culture", "team"], tax=0.09, business_tax=0.015,
                           running=15000),
}
PROGRAMMES = {
    "rent_support": "rent support",
    "jobs_scheme": "a jobs scheme for the unemployed",
    "business_relief": "cheaper rent for businesses",
    "buses": "buses every 20 minutes all day",
    "nature": "upkeep of parks, beach and forest",
    "culture": "half-price tickets for concerts, festivals and games",
    "team": "money for the Harbour Gulls",
}
BASE_COSTS = 15000             # kr a day: the town's own running costs (the Enterprise Party runs a leaner town hall)
START_TREASURY = 700000          # (enough to last until the first tax day)
CAMPAIGN_START = 0             # day of the year (spring 1)
RALLY_DAYS = [6, 8, 10, 14]    # spring 7, 9, 11, 15
DEBATE_DAY = 12                # spring 13
ELECTION_DAY = 19              # spring 20 (a Saturday)
VOTING = (8 * H, 20 * H)
MAYOR_WAGE_TITLE = "mayor"
HELPERS = 10                   # most jobs-scheme places
EXTRA_DRIVERS = 6              # for the frequent buses


def kr(v):
    return f"{v:,.0f}".replace(",", " ")


@dataclass
class Election:
    year: int
    candidates: dict = field(default_factory=dict)     # party -> person id
    votes: dict = field(default_factory=dict)          # party -> votes
    voters: set = field(default_factory=set)           # who voted (not how)
    winner: str = None
    debate_winner: str = None
    turnout: float = 0.0


class Politics:
    def __init__(self, world):
        self.world = world
        self.treasury = float(START_TREASURY)
        self.mayor = None              # person id
        self.party = None              # the mayor's party
        self.programmes = []
        self.elections = []            # past and current Election
        self.funded_jobs = {}          # programme -> [Job]
        self.ledger = {}               # today's money: item -> kr (+ in, - out)
        self.week = {}                 # this week's money
        self.start_day = world.now.total_days
        self.last_week = {}
        self._setup()

    # ---- people ----

    def affinity(self, l):
        """How naturally a person fits each party (0..1-ish)."""
        p = l.person
        w = self.world
        a = {}
        rent = w.housing.rent_of(l.home) if l.home.kind == "home" else 0
        wealth = p.money + p.savings
        low_pay = l.role in ("unemployed", "student") or (l.job is not None and l.job.title in
                                                          ("barista", "shop assistant", "housekeeper",
                                                           "bartender", "dock worker", "factory worker"))
        owner = l.job is not None and l.job.owner
        a["Harbour Labour"] = 0.15 + 0.3 * low_pay + 0.1 * (l.role == "unemployed") + \
            0.15 * p.agreeableness + 0.1 * (wealth < 20000)
        a["Enterprise Party"] = 0.2 + 0.45 * owner + 0.25 * (wealth > 60000) + 0.25 * p.thrift + \
            0.1 * (rent > 3000)
        outdoor = max(0.0, p.interest("Nature")) + 0.5 * (p.attitude.get("activity") == "fan")
        a["Green Fjord"] = 0.2 + 0.4 * min(1.0, outdoor) + 0.15 * p.openness
        culture = sum(p.attitude.get(k) == "fan" for k in ("book", "film", "song")) / 3
        clubs = sum(1 for c in w.social.clubs if p.id in c.members) if w.social.clubs else 0
        a["Town & Culture"] = 0.2 + 0.4 * culture + 0.1 * min(2, clubs) + 0.1 * p.extraversion
        # faith leans too (see religion.py)
        rel = getattr(w, "religion", None)
        if rel is not None:
            for party, v in rel.party_lean(l).items():
                a[party] += v
        return a

    def leaning(self, l):
        p = l.person
        if not p.leanings:
            a = self.affinity(l)
            rng = self.world.rng
            p.leanings = {k: min(1.0, max(0.0, v + rng.gauss(0, 0.12))) for k, v in a.items()}
            p.politics = min(1.0, max(0.0, rng.gauss(0.35, 0.22)))
        return p.leanings

    def favourite_party(self, l):
        lean = self.leaning(l)
        return max(lean, key=lambda k: (lean[k], k))

    def join(self, l, party, why=""):
        w = self.world
        p = l.person
        old = p.party
        p.party = party
        if old and old != party:
            w.log("politics", f"{p.name} left {old} and joined {party}{why}", [p.id])
        elif not old:
            w.log("politics", f"{p.name} joined {party}{why}", [p.id])

    def members(self, party):
        return [l for l in self.world.lives if l.person.party == party]

    # ---- setup ----

    def _setup(self):
        w, rng = self.world, self.world.rng
        for l in sorted(w.lives, key=lambda l: l.person.id):
            if l.role == "visitor" or l.person.age(w.now) < 18:
                continue
            lean = self.leaning(l)
            best = self.favourite_party(l)
            if lean[best] > 0.45 and rng.random() < 0.25 + 0.5 * l.person.politics:
                l.person.party = best
        # A mayor from last year's election
        votes = {party: sum(1 for l in w.lives if l.person.party == party) + rng.uniform(0, 8)
                 for party in sorted(PARTIES)}
        party = max(votes, key=lambda k: votes[k])
        cand = self._pick_candidate(party)
        if cand is not None:
            self._install(cand, party, quiet=True)

    # ---- the budget ----

    def active(self, programme):
        return programme in self.programmes

    def tax_rate(self):
        return PARTIES[self.party]["tax"] if self.party else 0.08

    def business_tax_rate(self):
        return PARTIES[self.party]["business_tax"] if self.party else 0.01

    def _book(self, item, kr):
        self.treasury += kr
        self.ledger[item] = self.ledger.get(item, 0) + kr
        self.week[item] = self.week.get(item, 0) + kr

    def ticket_price(self, price):
        return round(price * 0.5) if self.active("culture") and price else price

    def subsidise(self, kr):
        """The town pays the other half of a cheap ticket."""
        self._book("cheaper tickets", -kr)

    def rent_help(self, payers, rent):
        """Rent support: the town pays up to 60% of the rent for a household
        that can't pay it all. Returns the amount given."""
        if not self.active("rent_support") or self.treasury <= 0:
            return 0.0
        have = sum(max(0.0, m.person.money + m.person.savings) for m in payers)
        short = rent - have
        if short <= 0 or short > 0.6 * rent:
            return 0.0
        give = short + 50
        for m in payers:
            m.person.receive(give / len(payers), "Rent support from the town", "Town Hall")
        self._book("rent support", -give)
        self.world.log("money", " and ".join(m.person.first_name for m in payers)
                       + f" got rent support from the town ({give:,.0f} kr)".replace(",", " "),
                       [m.person.id for m in payers])
        return give

    def team_bonus(self):
        return 0.3 if self.active("team") else 0.0

    def nature_bonus(self):
        return 0.03 if self.active("nature") else 0.0

    def daily(self, date):
        """At midnight: taxes in, costs out, campaign and election dates."""
        w = self.world
        self.ledger = {}
        wd_yesterday = (date.weekday_index - 1) % 7
        from economy import WAGE
        tax = 0.0
        rate = self.tax_rate()
        for l in w.lives:
            j = l.job
            if l.role == "worker" and j is not None and wd_yesterday in j.days:
                l.person.tax_owed += rate * WAGE.get(j.title, 1000)
        # (business tax builds up too; both are collected every 4 weeks)
        btax = 0.0
        brate = self.business_tax_rate()
        for b in w.economy.businesses.values():
            if b.public or not b.open or not b.history:
                continue
            sales = b.history[-1].get("sales", 0)
            b.tax_owed = getattr(b, "tax_owed", 0.0) + brate * max(0.0, sales)
        if date.day == 1 and date.total_days > self.start_day:
            self._tax_day(date)
        self._book("running the town", -(PARTIES[self.party]["running"] if self.party else BASE_COSTS))
        # Programmes that cost money every day
        for prog, jobs in self.funded_jobs.items():
            cost = sum(WAGE.get(j.title, 1000) for j in jobs if wd_yesterday in j.days)
            if cost:
                self._book(PROGRAMMES[prog], -cost)
        if self.active("nature"):
            self._book(PROGRAMMES["nature"], -2500)
        if self.active("team") and date.season != "Winter":
            self._book(PROGRAMMES["team"], -1500)
        if self.active("business_relief"):
            relief = 0.0
            for b in w.economy.businesses.values():
                if b.open and not b.public and b.kind != "bank":
                    r = 0.25 * self._shop_rent(b)
                    b.cash += r
                    b.book("rent relief", r)
                    relief += r
            self._book(PROGRAMMES["business_relief"], -relief)
        # Out of money: cut the dearest programme
        due = sum(l.person.tax_owed for l in w.lives) + sum(b.tax_owed for b in w.economy.businesses.values())
        if self.treasury + due < 0 and self.programmes:       # (counting the taxes still to come in)
            cut = max(self.programmes, key=lambda pr: (-self.week.get(PROGRAMMES[pr], 0), pr))
            self._end_programme(cut, why="the town has run out of money")
        if date.weekday_index == 0:
            self.last_week, self.week = self.week, {}
        self._keep_jobs()
        self._calendar(date)
        # Ticket prices (half price under Town & Culture)
        today = date.total_days
        for ev in w.social.events:
            if ev.day >= today and ev.full_price:
                ev.price = self.ticket_price(ev.full_price)

    def _tax_day(self, date):
        """The 1st of each season: the last 4 weeks' taxes are collected."""
        w = self.world
        e = w.economy
        label = {"Spring": "Winter", "Summer": "Spring", "Fall": "Summer", "Winter": "Fall"}[date.season]
        tax = loans = 0.0
        for l in sorted(w.everyone.values(), key=lambda l: l.person.id):
            p = l.person
            if p.tax_owed <= 0.5 or getattr(l, "gone", False):
                p.tax_owed = 0.0
                continue
            debt = e.person_debt(p)
            e.tax_bill(p, p.tax_owed, f"Income tax for {label}")
            loans += max(0.0, e.person_debt(p) - debt)
            tax += p.tax_owed
            p.tax_owed = 0.0
        self._book("income tax", tax)
        btax = 0.0
        for b in w.economy.businesses.values():
            t = getattr(b, "tax_owed", 0.0)
            if t <= 0.5:
                continue
            if b.cash < t:
                e.borrow(b, (t - b.cash) * 1.5 + 2000)
            b.cash -= t
            b.book("tax", t, f"Business tax for {label}")
            b.tax_owed = 0.0
            btax += t
        self._book("business tax", btax)
        w.log("politics", f"Tax day: the town collected {kr(tax)} in income tax and {kr(btax)} in "
              f"business tax for {label}" + (f" ({kr(loans)} of it borrowed from the bank)" if loans > 1 else ""), [])

    def next_tax_day(self):
        w = self.world
        return DAYS_PER_SEASON - w.now.day + 1

    def _shop_rent(self, b):
        from business import RETAIL, PRODUCERS
        if b.kind in RETAIL:
            return RETAIL[b.kind][1]
        if b.kind in PRODUCERS:
            return PRODUCERS[b.kind][2]
        return 250

    # ---- programmes ----

    def _start_programmes(self, party):
        w = self.world
        for prog in [p for p in self.programmes if p not in PARTIES[party]["programmes"]]:
            self._end_programme(prog, quiet=True)
        self.programmes = list(PARTIES[party]["programmes"])
        town = w.town
        from town import FULL_SERVICE
        town.full_service = (2, 2) if self.active("buses") else FULL_SERVICE
        self._keep_jobs()

    def _end_programme(self, prog, why="", quiet=False):
        w = self.world
        if prog in self.programmes:
            self.programmes.remove(prog)
        for j in self.funded_jobs.pop(prog, []):
            if j in w.vacancies:
                w.vacancies.remove(j)
            for l in w.lives:
                if l.job is j:
                    l.job = None
                    l.role = "unemployed"
                    l.person.change_mood(-0.12)
                    w.log("life", f"{l.person.name} lost their job as {j.title}: the town ended "
                          f"{PROGRAMMES[prog]}", [l.person.id])
        if prog == "buses":
            from town import FULL_SERVICE
            w.town.full_service = FULL_SERVICE
        if not quiet:
            w.log("politics", f"The mayor ended {PROGRAMMES[prog]}" + (f": {why}" if why else ""), [])

    def _keep_jobs(self):
        """Jobs the programmes pay for: town helpers, park keepers, extra drivers."""
        w = self.world
        from routine import Job, make_job, MON_FRI
        hall = w.town.by_kind["townhall"][0]
        depot = w.town.by_kind["depot"][0]
        want = {}
        if self.active("jobs_scheme"):
            unemployed = sum(1 for l in w.lives if l.role == "unemployed")
            have = len(self.funded_jobs.get("jobs_scheme", []))
            want["jobs_scheme"] = min(HELPERS, max(have, unemployed // 2 + 1))
        if self.active("nature"):
            want["nature"] = 2
        if self.active("buses"):
            want["buses"] = EXTRA_DRIVERS
        for prog, n in want.items():
            jobs = self.funded_jobs.setdefault(prog, [])
            while len(jobs) < n:
                if prog == "jobs_scheme":
                    j = Job("town helper", hall, 9 * H, 15 * H, MON_FRI)
                elif prog == "nature":
                    j = Job("park keeper", hall, 7 * H, 15 * H, MON_FRI)
                else:
                    j = make_job(depot, w.rng, len(jobs) * 2 + (len(jobs) % 2))
                jobs.append(j)
                w.vacancies.append(j)

    # ---- the campaign and the election ----

    def current(self):
        return self.elections[-1] if self.elections else None

    def _calendar(self, date):
        w = self.world
        doy = date.total_days % DAYS_PER_YEAR
        year = date.year
        if doy == CAMPAIGN_START or (not self.elections and doy < ELECTION_DAY):
            if not self.elections or self.elections[-1].year != year:
                self._campaign(date)

    def _campaign(self, date):
        w = self.world
        from social import TownEvent
        e = Election(date.year)
        for party in sorted(PARTIES):
            c = self._pick_candidate(party)
            if c is not None:
                e.candidates[party] = c.person.id
        self.elections.append(e)
        names = ", ".join(f"{w.everyone[pid].person.name} ({party})" for party, pid in sorted(e.candidates.items()))
        w.log("politics", f"The election campaign has started. Candidates for mayor: {names}",
              list(e.candidates.values()))
        base = (date.total_days // DAYS_PER_YEAR) * DAYS_PER_YEAR
        square = next(p for p in w.town.places if p.orig_name == "Town Square")
        hall = w.town.by_kind["townhall"][0]
        today = date.total_days
        for party, day in zip(sorted(e.candidates), RALLY_DAYS):
            if base + day < today:
                continue
            ev = TownEvent(f"{party} rally", "rally", base + day, 18 * H, int(19.5 * H), square,
                           {"Politics"}, 0, True, [])
            ev.party = party
            ev.organisers = {e.candidates[party]}
            w.social.events.append(ev)
        if base + DEBATE_DAY >= today:
            ev = TownEvent("Mayoral debate", "debate", base + DEBATE_DAY, 19 * H, 21 * H, hall,
                           {"Politics"}, 0, False, [])
            ev.organisers = set(e.candidates.values())
            w.social.events.append(ev)

    def _pick_candidate(self, party, exclude=None):
        w = self.world
        cands = [l for l in w.lives if l.person.party == party and 25 <= l.person.age(w.now) <= 70
                 and l is not exclude]
        if not cands:
            return None
        return max(cands, key=lambda l: (l.person.extraversion + 0.5 * l.person.politics
                                         + 0.3 * l.standing + w.rng.uniform(0, 0.4), -l.person.id))

    def is_candidate(self, l):
        e = self.current()
        if e is None or e.winner is not None:
            return None
        return next((party for party, pid in e.candidates.items() if pid == l.person.id), None)

    def desire(self, l, ev):
        """How keen someone is to go to a rally or the debate."""
        p = l.person
        lean = self.leaning(l)
        if ev.kind == "rally":
            return 0.03 + 0.5 * p.politics * lean[ev.party] + (0.35 if p.party == ev.party else 0.0)
        return 0.05 + 0.5 * p.politics + (0.15 if p.party else 0.0)

    def votes_today(self, life, date):
        """Election day: will they go and vote? (A block for the planner.)"""
        e = self.current()
        w = self.world
        if e is None or e.winner is not None or date.total_days % DAYS_PER_YEAR != ELECTION_DAY:
            return None
        if life.role == "visitor" or life.person.age(date) < 18:
            return None
        p = life.person
        if not hasattr(e, "intend"):
            e.intend = {}
        if p.id in e.intend:                      # (decided once: re-planning the day doesn't change it)
            return e.intend[p.id]
        chance = 0.65 + 0.3 * p.politics + 0.12 * (p.party is not None) + 0.1 * p.mood
        if w.weather is not None and w.weather.outdoor_factor() < 0.4:
            chance -= 0.12
        if w.rng.random() >= chance:
            e.intend[p.id] = None
            return None
        # before or after work, if they work today
        free = [(VOTING[0], VOTING[1] - 3)]
        j = life.job
        if j is not None and date.weekday_index in j.days:
            free = [(a, b) for a, b in ((VOTING[0], j.start - 5), (j.end + 2, VOTING[1] - 3)) if b > a]
        if not free:
            free = [(VOTING[0], VOTING[1] - 3)]
        a, b = w.rng.choice(free)
        start = w.rng.randrange(a, b)
        e.intend[p.id] = (start, start + 2)
        return e.intend[p.id]

    def cast(self, l):
        """At the Town Hall: a vote."""
        w = self.world
        e = self.current()
        if e is None or e.winner is not None or l.person.id in e.voters:
            return
        p = l.person
        lean = dict(self.leaning(l))
        # How the town is doing counts for or against the mayor's party
        if self.party in lean:
            lean[self.party] += self._satisfaction()
        for party, pid in e.candidates.items():          # the candidates' reputations
            c = w.everyone.get(pid)
            if c is not None and party in lean:
                lean[party] += 0.4 * (c.person.reputation - 0.5)
        if p.party and w.rng.random() < 0.85:
            choice = p.party
        else:
            weights = [math.exp(4 * lean[k]) for k in sorted(lean)]
            choice = w.rng.choices(sorted(lean), weights)[0]
        e.voters.add(p.id)
        e.votes[choice] = e.votes.get(choice, 0) + 1
        w.diary(l, f"Voted in the election for mayor at {w.town.by_kind['townhall'][0].name}")

    def _satisfaction(self):
        w = self.world
        adults = [l for l in w.lives if l.role != "visitor"]
        if not adults:
            return 0.0
        mood = sum(l.person.mood for l in adults) / len(adults)
        jobless = sum(1 for l in adults if l.role == "unemployed") / len(adults)
        return max(-0.3, min(0.3, 0.6 * (mood - 0.25) - 1.2 * (jobless - 0.06)))

    def poll(self):
        """Intended votes now, in % (what the paper prints)."""
        w = self.world
        tally = {k: 0.0 for k in PARTIES}
        n = 0
        for l in w.lives:
            if l.role == "visitor" or l.person.age(w.now) < 18:
                continue
            lean = dict(self.leaning(l))
            if self.party in lean:
                lean[self.party] += self._satisfaction()
            if l.person.party:
                tally[l.person.party] += 0.85
                rest = 0.15
            else:
                rest = 1.0
            weights = {k: math.exp(4 * v) for k, v in lean.items()}
            tot = sum(weights.values())
            for k, v in weights.items():
                tally[k] += rest * v / tot
            n += 1
        return {k: round(100 * v / max(1, n)) for k, v in tally.items()}

    def tick(self):
        w = self.world
        tod = w.now.tick_of_day
        today = w.now.total_days
        for ev in w.social.todays_events(today):
            if ev.kind in ("rally", "debate") and tod == ev.end and not ev.cancelled:
                self._after_event(ev)
        e = self.current()
        if e is not None and e.winner is None and today % DAYS_PER_YEAR == ELECTION_DAY and tod == VOTING[1]:
            self._count(e)

    def _after_event(self, ev):
        w = self.world
        there = [l for l in w.lives if l.loc is ev.place and l.activity is not None
                 and l.activity.data.get("event") is ev]
        if ev.kind == "rally":
            for l in there:
                lean = self.leaning(l)
                lean[ev.party] = min(1.0, lean[ev.party] + 0.05)
                if l.person.party is None and lean[ev.party] > 0.7 and w.rng.random() < 0.15:
                    self.join(l, ev.party, " at the rally")
            w.log("politics", f"{len(there)} people came to the {ev.name} on {ev.place.name}",
                  sorted(ev.organisers), places=[ev.place])
            return
        e = self.current()
        if e is None:
            return
        score = {}
        for party, pid in e.candidates.items():
            c = w.everyone.get(pid)
            if c is None:
                continue
            q = c.person
            score[party] = q.extraversion + 0.3 * q.agreeableness + 0.3 * q.politics + w.rng.uniform(0, 0.6)
        if not score:
            return
        best = max(score, key=lambda k: score[k])
        worst = min(score, key=lambda k: score[k])
        e.debate_winner = best
        for l in there:
            lean = self.leaning(l)
            lean[best] = min(1.0, lean[best] + 0.06)
            if worst != best:
                lean[worst] = max(0.0, lean[worst] - 0.03)
        bw = w.everyone[e.candidates[best]].person
        ww = w.everyone[e.candidates[worst]].person
        w.log("politics", f"The mayoral debate at {ev.place.name}: {bw.name} ({best}) was the clear "
              f"winner, {ww.name} ({worst}) struggled ({len(there)} watching)", [bw.id, ww.id],
              places=[ev.place])

    def _count(self, e):
        w = self.world
        if not e.votes:
            return
        adults = sum(1 for l in w.lives if l.role != "visitor" and l.person.age(w.now) >= 18)
        e.turnout = len(e.voters) / max(1, adults)
        ranked = sorted(e.votes.items(), key=lambda kv: (-kv[1], kv[0]))
        winner = ranked[0][0]
        e.winner = winner
        total = sum(e.votes.values())
        res = ", ".join(f"{k} {100 * v / total:.0f}%" for k, v in ranked)
        cand = w.everyone.get(e.candidates.get(winner))
        if cand is None or getattr(cand, "gone", False):
            cand = self._pick_candidate(winner)
        again = self.party == winner and self.mayor == (cand.person.id if cand else None)
        w.log("election", f"{cand.person.name} ({winner}) {'was re-elected' if again else 'is the new'} "
              f"mayor! Result: {res}; turnout {100 * e.turnout:.0f}%", [cand.person.id])
        self._install(cand, winner)

    def _install(self, l, party, quiet=False):
        """Make someone mayor: an office and a job at the Town Hall."""
        w = self.world
        from routine import Job, MON_FRI
        hall = w.town.by_kind["townhall"][0]
        old = w.everyone.get(self.mayor) if self.mayor else None
        if old is not None and old is not l:
            if old.job is not None and old.job.title == MAYOR_WAGE_TITLE:
                old.job = None
                old.role = "unemployed" if old.person.age(w.now) < 67 else "retired"
            if not quiet:
                w.log("politics", f"{old.person.name} leaves the Town Hall after a year as mayor",
                      [old.person.id])
        if l.job is None or l.job.title != MAYOR_WAGE_TITLE:
            if l.job is not None and l.job not in w.vacancies:
                w.vacancies.append(l.job)
            l.job = Job(MAYOR_WAGE_TITLE, hall, 8 * H, 16 * H, MON_FRI)
            l.role = "worker"
        self.mayor = l.person.id
        self.party = party
        self._start_programmes(party)
        if not quiet:
            plans = " and ".join(PROGRAMMES[p] for p in self.programmes) or "lower taxes"
            w.log("politics", f"Mayor {l.person.name}'s first decisions: {plans}; income tax "
                  f"{100 * self.tax_rate():.0f}%", [l.person.id])

    def mayor_left(self, l):
        """The mayor moved away or retired: the next in their party takes over."""
        w = self.world
        if self.mayor != l.person.id:
            return
        nxt = self._pick_candidate(self.party, exclude=l)
        if nxt is not None:
            w.log("politics", f"{l.person.name} has stepped down as mayor; {nxt.person.name} "
                  f"({self.party}) takes over", [l.person.id, nxt.person.id])
            self._install(nxt, self.party, quiet=True)
        else:
            self.mayor = None

    # ---- conversations ----

    def talk(self, a, b):
        """Politics comes up now and then (more during the campaign)."""
        w, rng = self.world, self.world.rng
        doy = w.now.total_days % DAYS_PER_YEAR
        campaign = doy <= ELECTION_DAY
        pa, pb = a.person, b.person
        if a.role == "visitor" or b.role == "visitor":
            return
        keen = (pa.politics + pb.politics) / 2
        if rng.random() > (0.15 if campaign else 0.04) * (0.3 + keen):
            return
        la, lb = self.leaning(a), self.leaning(b)
        fa, fb = self.favourite_party(a), self.favourite_party(b)
        ra, rb = pa.rel(pb), pb.rel(pa)
        if fa == fb:
            ra.nudge(0.02)
            rb.nudge(0.02)
            w.stats["political agreements"] += 1
            return
        # Friends sway each other: the keener and more outgoing one more
        for me, other, mine, theirs, r in ((a, b, la, lb, ra), (b, a, lb, la, rb)):
            o = other.person
            pull = 0.04 * max(0.0, r.warmth) * (0.5 + me.person.openness) * (0.5 + o.politics)
            fav = self.favourite_party(other)
            mine[fav] = min(1.0, mine[fav] + pull)
        # Two keen people who disagree: it can get heated
        if pa.politics > 0.5 and pb.politics > 0.5 and rng.random() < 0.5 * (1.3 - (pa.agreeableness + pb.agreeableness) / 2):
            ra.nudge(-0.04)
            rb.nudge(-0.04)
            w.stats["political arguments"] += 1
            if rng.random() < 0.3:
                w.log("politics", f"{pa.first_name} ({PARTIES[fa]['short']}) and {pb.first_name} "
                      f"({PARTIES[fb]['short']}) argued about politics", [pa.id, pb.id])
        # A strong leaning can turn into joining
        for l in (a, b):
            q = l.person
            lean = self.leaning(l)
            fav = self.favourite_party(l)
            if q.party is None and lean[fav] > 0.75 and q.politics > 0.4 and rng.random() < 0.05:
                self.join(l, fav)
            elif q.party and q.party != fav and lean[fav] > lean[q.party] + 0.25 and rng.random() < 0.05:
                self.join(l, fav)

    # ---- the paper ----

    def budget_text(self):
        w = self.last_week or self.week
        if not w:
            return None
        inc = sum(v for v in w.values() if v > 0)
        out = -sum(v for v in w.values() if v < 0)
        parts = sorted(((k, -v) for k, v in w.items() if v < 0), key=lambda kv: -kv[1])
        spent = ", ".join(f"{k} {kr(v)}" for k, v in parts[:4])
        return (f"Town budget last week: {kr(inc)} kr in taxes, {kr(out)} kr spent ({spent}). "
                f"In the town's account: {kr(self.treasury)} kr.")
