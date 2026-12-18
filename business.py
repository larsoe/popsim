"""
business.py - Businesses and the bank.

Every shop, café, bar, the cinema, the factory, the harbour works and the
offices is a business with its own money:

  - It earns money from what it sells: to the townspeople (coffee, drinks,
    groceries, books, tickets...), to visitors from outside town who are not
    simulated (walk-in trade, which follows the season, the weather and the
    business's reputation), and to other businesses in town.
  - It spends money on stock (what it sells has to be bought first), wages
    (paid at the end of every shift), rent, and interest on bank loans.
  - Stock is ordered every night. Part of it comes from other businesses in
    town (cafés buy from a grocer, grocers buy fish from the harbour, the
    sports shop buys from the factory) and the rest from a wholesaler outside
    town. Sell more than you have in stock and customers leave empty-handed.
  - Producers (the factory, the harbour works, the offices) sell most of what
    they make outside town: the more shifts are worked, the more they earn.
  - A business that keeps losing money cuts staff. If it runs out of money and
    the bank won't lend it more, it closes: the staff lose their jobs. After a
    while someone opens a new business in the empty premises, often a local
    who is out of work, with a start-up loan from the bank.

The town hall, university, health centre, school and library are public:
the town pays their wages, and they never close.

The bank (Fjord Savings Bank, by Central Station) keeps everyone's savings
and pays a little interest on them. It lends money to people who run short
(they come in to ask, during opening hours) and to businesses. Loans are paid
back every day with interest; people who miss payments get worried, and the
bank stops lending to them.
"""

import math
from collections import deque
from dataclasses import dataclass, field

from gametime import GameTime, TICKS_PER_DAY, DAYS_PER_YEAR
from economy import WAGE

# kind: (cost of goods as share of the price, daily rent, local suppliers {kind: share of stock})
RETAIL = {
    "hotel":       (0.20, 450, {"grocery": 0.3}),
    "quay":        (0.25, 300, {}),
    "campsite":    (0.15, 120, {"grocery": 0.2}),
    "grocery":     (0.70, 450, {"harbour": 0.2}),
    "cafe":        (0.32, 220, {"grocery": 0.4}),
    "restaurant":  (0.35, 380, {"grocery": 0.3, "harbour": 0.2}),
    "garden":      (0.55, 300, {}),
    "petshop":     (0.55, 260, {}),
    "vet":         (0.25, 400, {}),
    "gym":         (0.15, 600, {}),
    "photoshop":   (0.60, 250, {}),
    "bar":         (0.35, 280, {"grocery": 0.25}),
    "bookshop":    (0.60, 260, {}),
    "record_shop": (0.60, 240, {}),
    "game_shop":   (0.55, 280, {}),
    "sports_shop": (0.60, 260, {"factory": 0.3}),
    "cinema":      (0.50, 550, {}),
    "builders":    (0.65, 400, {"factory": 0.3}),
}
# Producers sell outside town: revenue per worked shift (x the wage), materials share, rent
PRODUCERS = {
    "factory": (1.55, 0.25, 1400),
    "harbour": (1.55, 0.25, 900),
    "office":  (1.45, 0.05, 1100),
    "workshop": (1.5, 0.25, 350),           # (furniture, repairs, bread... sold around the region)
    "construction": (0.9, 0.10, 500),       # (jobs outside town; plus building contracts here)
}
PUBLIC = {"townhall", "university", "clinic", "school", "library", "depot", "stadium", "worship", "community",
          "kindergarten"}

# Walk-in trade by season
SEASON = {
    "default": {"Spring": 1.0, "Summer": 1.05, "Fall": 0.95, "Winter": 1.0},
    "kiosk":   {"Spring": 1.0, "Summer": 1.7, "Fall": 0.75, "Winter": 0.45},
    "sports_shop": {"Spring": 1.1, "Summer": 1.2, "Fall": 0.85, "Winter": 0.95},
    "bar":     {"Spring": 1.0, "Summer": 1.1, "Fall": 0.95, "Winter": 1.05},
}

NEW_NAMES = {
    "cafe": ["The Copper Kettle", "Bean There", "Fika Corner", "The Daily Grind", "Morning Glory",
             "Kaffebua"],
    "bar": ["The Anchor", "Hops & Barley", "The Night Owl", "The Crooked Fiddle", "Lantern Bar"],
    "grocery": ["Corner Grocer", "Fresh & Co", "Daily Bread Grocery", "Nærbutikken"],
    "bookshop": ["Dog-Eared Books", "The Reading Nook", "Chapter & Verse"],
    "record_shop": ["Groove Records", "Needle Drop", "Spin City Records"],
    "game_shop": ["Roll for Initiative", "The Meeple Den", "Board & Brew"],
    "sports_shop": ["Summit Sports", "Outdoor Life", "Peak & Paddle"],
    "cinema": ["Kino Nova", "The Picture House"],
    "factory": ["New Mill Works", "Riverside Manufacturing"],
    "harbour": ["Harbour Logistics", "Fjord Shipping"],
    "office": ["Station Business Centre", "Nordic Consulting"],
}

# Which books are money in (+1) or out (-1), for the business's money page
SALES_KEYS = ("sales town", "sales outside", "sales business")
DAY_LABEL = {"sales town": "Sales to townspeople", "sales outside": "Trade from outside town",
             "sales business": "Sales to businesses", "sale costs": "Costs of tickets and trips"}
LEDGER_SIGN = {"sales town": 1, "sales outside": 1, "sales business": 1, "repayments": 1,
               "wages": -1, "stock": -1, "rent": -1, "interest": -1, "repaid": -1, "lent": -1,
               "tax": -1, "rent relief": 1, "loan": 1, "investment": 1, "owner": -1, "owner in": 1}
LEDGER_LABEL = {"sales town": "Sale", "sales outside": "Trade from outside town",
                "sales business": "Sold to a business", "repayments": "Loan repayment", "wages": "Wages",
                "stock": "Stock and supplies", "rent": "Rent and running costs", "interest": "Interest",
                "repaid": "Loan repaid", "lent": "Loan paid out", "tax": "Business tax",
                "rent relief": "Rent relief from the town", "loan": "Loan from the bank",
                "investment": "Investment", "owner": "Profit share to the owner",
                "owner in": "Money from the owner"}
SAVINGS_RATE = 0.02           # a year
PERSON_LOAN_RATE = 0.09
BUSINESS_LOAN_RATE = 0.07
PERSON_LOAN = {"worker": 15000, "student": 8000, "unemployed": 4000, "retired": 10000}
LOAN_DAYS = 56                # paid back over half a year
BUSINESS_LOAN_DAYS = 112


def kr(x):
    return f"{x:,.0f} kr".replace(",", " ")


@dataclass(eq=False)
class Loan:
    who: str                  # "person" or "business"
    id: int                   # person id or place id
    name: str
    amount: float
    balance: float            # left to pay, interest included
    payment: float            # per day
    day: int                  # when it was granted
    missed: int = 0           # payments missed in a row
    missed_total: int = 0


@dataclass(eq=False)
class Business:
    place: object
    kind: str
    public: bool = False
    cash: float = 0.0
    stock: float = 0.0        # value of what is on the shelves (at cost)
    usage: float = 0.0        # average stock used per day
    walk_in: float = 0.0      # average walk-in trade per open day (kr)
    drift: float = 1.0        # how trade is going (slow ups and downs)
    reputation: float = 0.5   # 0..1, from how townspeople like it
    cuts: int = 0             # jobs cut to save money
    open: bool = True
    opened_day: int = 0
    closed_day: int = None
    reopen_day: int = None
    owner: int = None         # person id of a local owner (None = absent owner)
    today: dict = field(default_factory=dict)        # this day's books
    history: list = field(default_factory=list)      # finished days
    diary: deque = field(default_factory=lambda: deque(maxlen=600))   # (GameTime, text, ids)
    ledger: deque = field(default_factory=lambda: deque(maxlen=3000))  # (GameTime, kr +/-, what, who); 2 weeks
    sales_day: dict = field(default_factory=dict)    # today's sales, one ledger line a day: key -> [kr, n]
    tax_owed: float = 0.0     # business tax since the last tax day (paid every 4 weeks)

    @property
    def name(self):
        return self.place.name

    def book(self, key, amount, note=None, who=None):
        self.today[key] = self.today.get(key, 0.0) + amount
        sign = LEDGER_SIGN.get(key)
        if key in SALES_KEYS and amount and not (note and (note.startswith("Rent:") or note.startswith("Sold"))):
            # (sales: one line a day, see close_day_ledger; rents and house sales stay single lines)
            agg = self.sales_day.setdefault(key, [0.0, 0])
            agg[0] += amount
            agg[1] += 1
            return
        if sign and amount:
            from people import CLOCK
            self.ledger.append((CLOCK["now"], round(sign * amount, 2), note or LEDGER_LABEL[key], who))

    def close_day_ledger(self, day):
        """The day's sales as one ledger line each (like a card terminal's settlement)."""
        t = GameTime(day.total_days * TICKS_PER_DAY + TICKS_PER_DAY - 1)
        for key, (kr_, n) in sorted(getattr(self, "sales_day", {}).items()):
            if key in ("sales town", "sales business"):
                self.ledger.append((t, round(kr_, 2), f"{DAY_LABEL[key]} ({n})", f"{n} sale{'s' if n > 1 else ''}"))
            else:
                self.ledger.append((t, round(kr_, 2), DAY_LABEL[key], ""))
        self.sales_day = {}

    def profit(self, days):
        h = self.history[-days:]
        return sum(d["profit"] for d in h)

    def avg_costs(self, days=28):
        h = self.history[-days:]
        if not h:
            return 1.0
        return max(1.0, sum(d["costs"] for d in h) / len(h))


class Economy:
    def __init__(self, world):
        self.world = world
        self.businesses = {}              # place id -> Business
        self.loans = []
        self.version = 0                  # changes when a business opens or closes (redraw the map)
        self.bank = None
        self.start_day = world.now.total_days
        rng = world.rng
        town = world.town
        for place in town.places:
            if place.kind in RETAIL or place.kind in PRODUCERS or place.kind in PUBLIC \
                    or place.kind in ("bank", "housing"):
                b = Business(place, place.kind, public=place.kind in PUBLIC)
                c = self.expected_costs(b)
                b.cash = c * rng.uniform(10, 25) if not b.public else 0.0
                if place.kind in RETAIL:
                    cogs = RETAIL[place.kind][0]
                    # first guess at walk-in trade; adjusted on day 14 once we
                    # know how much the townspeople spend there
                    b.walk_in = c / (1 - cogs) * 0.8
                    b.usage = b.walk_in * cogs
                    b.stock = b.usage * 2.5
                b.drift = rng.uniform(0.9, 1.1)
                b.margin = rng.gauss(0.02, 0.14)          # how good a business it is
                b.opened_day = self.start_day
                self.businesses[place.id] = b
                if place.kind == "bank":
                    self.bank = b
                    b.cash = 4_000_000
        # Everyone's savings: part of their money is in a savings account
        for l in world.lives:
            self.setup_person(l.person)

    def setup_person(self, p):
        rng = self.world.rng
        p.thrift = rng.random()
        p.savings = p.money * (0.3 + 0.5 * p.thrift)
        p.money -= p.savings

    # ---- helpers ----

    def of(self, place):
        return self.businesses.get(place.id) if place is not None else None

    def expected_costs(self, b):
        """Wages (for the staff it has) and rent per day."""
        w = self.world
        wages = 0.0
        for l in w.lives:
            if l.job and l.job.place is b.place:
                wages += WAGE.get(l.job.title, 1000) * len(l.job.days) / 7
        rent = (RETAIL.get(b.kind) or (0, 0))[1] or (PRODUCERS.get(b.kind) or (0, 0, 0))[2]
        return wages + rent

    def note(self, b, text, ids=(), when=None):
        """An entry in a business's diary."""
        b.diary.append((when or self.world.now, text, list(ids)))

    def log(self, b, text, ids=()):
        """Something everyone hears about (and the business's diary)."""
        self.world.log("business", text, ids, places=[b.place])

    # ---- money changing hands ----

    def sale(self, place, price, customer=None, what=None, stock=True):
        """A customer buys something for `price`. Returns False if sold out.
        stock=False: tickets and the like (nothing on the shelves to run out of)."""
        b = self.of(place)
        if b is None or b.public or b.kind == "bank" or price <= 0:
            return True
        cogs = RETAIL.get(b.kind, (0.5,))[0]
        need = price * cogs if stock else 0.0
        if not stock:
            b.cash -= price * cogs             # (fuel and food for the trip)
            agg = b.sales_day.setdefault("sale costs", [0.0, 0])
            agg[0] -= price * cogs
            agg[1] += 1
        if b.stock < need:
            b.book("sold out", 1)
            return False
        b.stock -= need
        b.cash += price
        b.book("sales town", price, what or "Sale", customer.name if customer is not None else None)
        b.book("customers", 1)
        if customer is not None:
            b.today.setdefault("who", []).append(customer.id)
        return True

    def wage(self, life, place, amount):
        """A worked shift: the wage is owed now and paid on Friday (payday),
        or when they leave the job. Public employers are paid by the town."""
        b = self.of(place)
        p = life.person
        title = life.job.title if life.job else "work"
        owed = life.owed.setdefault(place.id, [0.0, title, place])
        owed[0] += amount
        owed[1] = title
        if b is not None:
            b.today["wages"] = b.today.get("wages", 0.0) + amount     # (a cost on the day it's earned)
            if not b.public:
                self.note(b, f"{p.name} finished a shift ({kr(amount)}, paid on Friday)", [p.id])
        if b is None or b.public:
            return amount
        paid = amount
        if b.kind in PRODUCERS:
            # what the shift produced is sold outside town
            per_shift, materials, _ = PRODUCERS[b.kind]
            rev = amount * getattr(b, "factor", per_shift) * b.drift
            b.cash += rev * (1 - materials)
            b.book("sales outside", rev)
            b.book("stock", rev * materials)
        return paid

    def _supply(self, buyer, amount):
        """Buyer orders stock worth `amount`: part from local suppliers."""
        w = self.world
        local = RETAIL.get(buyer.kind, (0, 0, {}))[2]
        outside = amount
        for kind, share in sorted(local.items()):
            sups = [s for s in self.businesses.values() if s.kind == kind and s.open]
            if not sups:
                continue
            sup = min(sups, key=lambda s: math.dist(s.place.pos, buyer.place.pos))
            part = amount * share
            outside -= part
            sup.cash += part
            sup.book("sales business", part)
            if sup.kind in RETAIL:
                sup.stock -= part * RETAIL[sup.kind][0]
                sup.usage += part * RETAIL[sup.kind][0] / 7      # counts towards their next order
            else:
                sup.book("stock", part * PRODUCERS[sup.kind][1])
                sup.cash -= part * PRODUCERS[sup.kind][1]
        buyer.cash -= amount
        buyer.stock += amount
        buyer.book("stock", amount)

    # ---- every night ----

    def daily(self, date):
        """At 00:00: close the books for yesterday, walk-in trade, rent,
        stock orders, bank, and decisions about staff, opening and closing."""
        w = self.world
        today = date.total_days
        yesterday = date.add(days=-1)
        bank = self.bank
        for b in list(self.businesses.values()):
            if not b.open:
                if b.reopen_day is not None and today >= b.reopen_day:
                    self.reopen(b, date)
                continue
            if b.public:
                self._close_books(b, yesterday)
                continue
            if b.kind == "bank":
                continue
            if b.kind in RETAIL:
                self._walk_in(b, yesterday)
                rent = RETAIL[b.kind][1]
            elif b.kind in PRODUCERS:
                rent = PRODUCERS[b.kind][2]
            else:
                rent = 250                          # a landlord's office
            b.cash -= rent
            b.book("rent", rent)
            # Order stock for the coming days (less when money is tight)
            if b.kind in RETAIL:
                used = b.today.get("sales town", 0) + b.today.get("sales outside", 0)
                b.usage = 0.8 * b.usage + 0.2 * used * RETAIL[b.kind][0]
                days = 2.5 if b.cash > 10 * b.avg_costs() else 1.5
                order = max(0.0, b.usage * days - b.stock)
                if order > 0:
                    self._supply(b, order)
            # Reputation: how the town likes it (from regulars' visits)
            visits = b.today.get("customers", 0)
            b.reputation = min(1.0, max(0.0, 0.97 * b.reputation + 0.03 * min(1.0, visits / 12)))
            # Trade drifts up and down, with a pull back to normal
            b.drift = min(1.5, max(0.5, b.drift + w.rng.gauss(0, 0.02) + 0.015 * (1 - b.drift)))
            self._close_books(b, yesterday)
        self._bank_day(date)
        if today - self.start_day == 28:
            self._calibrate()
        for b in list(self.businesses.values()):
            if b.open and not b.public and b.kind != "bank":
                self._health(b, date)
        self._close_books(bank, yesterday)

    def _walk_in(self, b, day):
        """Yesterday's customers from outside town (not simulated)."""
        place = b.place
        if place.open_hours(day.weekday_index, day.total_days) is None:
            return
        key = "kiosk" if "Kiosk" in getattr(place, "orig_name", place.name) else b.kind
        season = SEASON.get(key, SEASON["default"])[day.season]
        weather = self.world.weather
        wf = 1.0
        if weather is not None:
            wf = weather.outdoor_factor() * 0.5 + 0.5 if key == "kiosk" else 0.9 + 0.1 * weather.indoor_factor()
        rev = b.walk_in * season * wf * b.drift * (1 + 0.4 * (b.reputation - getattr(b, "rep0", b.reputation))) \
            * (0.95 ** b.cuts) * self.world.rng.uniform(0.85, 1.15)
        cogs = RETAIL[b.kind][0]
        can = b.stock / cogs if cogs else rev
        if can < rev:
            b.book("sold out", 1)
            rev = can
        b.stock -= rev * cogs
        b.cash += rev
        b.book("sales outside", rev)

    def _close_books(self, b, day):
        t = b.today
        sales = t.get("sales town", 0) + t.get("sales outside", 0) + t.get("sales business", 0)
        costs = t.get("wages", 0) + t.get("stock", 0) + t.get("rent", 0) + t.get("interest", 0)
        if b.kind in RETAIL:
            # stock is an asset: count what was sold, not what was bought
            costs = costs - t.get("stock", 0) + (t.get("sales town", 0) + t.get("sales outside", 0)) \
                * RETAIL[b.kind][0] + t.get("sales business", 0) * RETAIL[b.kind][0]
        rec = {"day": day.total_days, "date": day.date, "sales": sales, "costs": costs,
               "profit": sales - costs, "cash": b.cash, "customers": int(t.get("customers", 0)),
               "town": t.get("sales town", 0), "outside": t.get("sales outside", 0),
               "business": t.get("sales business", 0), "wages": t.get("wages", 0),
               "stock": t.get("stock", 0), "rent": t.get("rent", 0), "interest": t.get("interest", 0),
               "sold out": int(t.get("sold out", 0)), "debt": self.debt(b)}
        b.history.append(rec)
        b.close_day_ledger(day)
        if len(b.history) > 2 * DAYS_PER_YEAR:
            del b.history[:DAYS_PER_YEAR]
        if not b.public and b.kind != "bank" and (sales or costs):
            parts = [f"{rec['customers']} customers from town" if b.kind in RETAIL else "",
                     f"sales {kr(sales)}", f"costs {kr(costs)}",
                     f"{'profit' if sales >= costs else 'loss'} {kr(abs(sales - costs))}",
                     f"cash {kr(b.cash)}"]
            if rec["sold out"]:
                parts.append(f"sold out {rec['sold out']} times")
            when = day.add(minutes=23 * 60 + 50)
            who = list(dict.fromkeys(t.get("who", [])))
            if who:
                names = [self.world.everyone[pid].person.name for pid in who if pid in self.world.everyone]
                shown = names[:12]
                self.note(b, "Customers from town: " + ", ".join(shown)
                          + (f" and {len(names) - 12} more" if len(names) > 12 else ""), who[:12], when=when)
            self.note(b, "The day's books: " + ", ".join(x for x in parts if x), when=when)
        elif b.public and t.get("wages"):
            self.note(b, f"Wages paid by the town: {kr(t['wages'])}",
                      when=day.add(minutes=23 * 60 + 50))
        b.today = {}

    def _calibrate(self):
        """Day 28: tune walk-in trade (and producers' prices) so that, going by
        the last three weeks, each business would make a profit of `margin`
        times its costs: some do well, some struggle. From then on, what the
        townspeople spend, the season, the weather and luck make the difference."""
        for b in self.businesses.values():
            if b.public or b.kind in ("bank", "housing") or not b.open:
                continue
            h = b.history[-20:]
            if not h:
                continue
            n = len(h)
            profit = sum(d["profit"] for d in h) / n
            fixed = sum(d["wages"] + d["rent"] + d["interest"] for d in h) / n
            target = b.margin * fixed
            if b.kind in PRODUCERS:
                per_shift, materials, rent = PRODUCERS[b.kind]
                rev = sum(d["outside"] for d in h) / n
                if rev > 0:
                    # revenue needed: rev + (target - profit) / (1 - materials)
                    b.factor = getattr(b, "factor", per_shift) * \
                        max(0.3, (rev + (target - profit) / (1 - materials)) / rev)
                continue
            cogs = RETAIL[b.kind][0]
            open_frac = sum(1 for d in h if d["outside"] > 0) / n or 1.0
            b.walk_in = max(b.walk_in * 0.2, b.walk_in + (target - profit) / (1 - cogs) / open_frac)
            b.rep0 = b.reputation
            b.usage = (b.walk_in * open_frac + sum(d["town"] for d in h) / n) * cogs

    # ---- staff ----

    def _health(self, b, date):
        """Weekly look at the books: cut staff when losing money, hire back
        when doing well. Out of money and no more credit: close."""
        w = self.world
        if b.cash < 0:
            if not self.borrow(b, -b.cash + 10 * b.avg_costs()):
                self.close(b, date)
                return
        if date.weekday_index != 0 or len(b.history) < 28 or date.total_days - b.opened_day < 21:
            return
        costs = b.avg_costs()
        p28 = b.profit(28)
        staff = [l for l in w.lives if l.job and l.job.place is b.place]
        max_cuts = max(1, (len(staff) + b.cuts) // 3)
        if p28 < -3 * costs and b.cash < 15 * costs and len(staff) > 1 and b.cuts < max_cuts:
            victim = min((l for l in staff if not getattr(l.job, "owner", False)),
                         key=lambda l: l.standing, default=None)
            if victim is not None:
                b.cuts += 1
                p = victim.person
                victim.job = None
                victim.role = "unemployed"
                p.change_mood(-0.15)
                self.log(b, f"{b.name} is losing money and let {p.name} go", [p.id])
        elif p28 > 2 * costs and b.cash > 30 * costs and b.cuts > 0:
            from routine import make_job
            job = make_job(b.place, w.rng)
            if job is not None:
                b.cuts -= 1
                w.vacancies.append(job)
                self.log(b, f"{b.name} is doing well and is hiring again")
        elif p28 < -costs * 2:
            self.note(b, f"A bad month: lost {kr(-p28)} in the last four weeks")

    def close(self, b, date):
        """Out of money: the business closes, staff lose their jobs."""
        w = self.world
        place = b.place
        b.open = False
        b.closed_day = date.total_days
        b.reopen_day = date.total_days + w.rng.randint(14, 42)
        place.closed = True
        lost = []
        for l in w.lives:
            if l.job and l.job.place is place:
                lost.append(l)
                l.job = None
                l.role = "unemployed"
                l.person.change_mood(-0.2 if l.person.id != b.owner else -0.35)
        w.vacancies[:] = [j for j in w.vacancies if j.place is not place]
        for loan in list(self.loans):
            if loan.who == "business" and loan.id == place.id:
                bank = self.bank
                bank.book("written off", loan.balance)
                self.note(bank, f"Wrote off {kr(loan.balance)} that {place.name} couldn't pay back")
                self.loans.remove(loan)
        names = ", ".join(l.person.first_name for l in lost)
        self.log(b, f"{place.name} has closed down: it ran out of money"
                 + (f". {names} lost their jobs" if lost else ""), [l.person.id for l in lost])
        b.owner = None
        self.version += 1
        # Customers and plans move elsewhere
        for l in w.lives:
            for k, fav in list(l.favourite.items()):
                if fav is place:
                    alts = [p for p in w.town.by_kind.get(place.kind, []) if not getattr(p, "closed", False)]
                    if alts:
                        l.favourite[k] = min(alts, key=lambda p: math.dist(p.pos, l.home.pos))
        for a in w.social.appointments:
            if a.place is place and not a.cancelled and a.day >= date.total_days:
                a.cancelled = True
        for ev in w.social.events:
            if ev.place is place and ev.day >= date.total_days and not ev.cancelled:
                ev.cancelled = True
                w.log("events", f"The {ev.name} was cancelled: {place.name} has closed")

    def reopen(self, b, date, owner=None):
        """Someone opens a new business in empty premises (owner given: a building they built)."""
        w, rng = self.world, self.world.rng
        place = b.place
        if not hasattr(place, "orig_name"):
            place.orig_name = place.name
        old = place.name
        built = owner is not None
        if not built:
            taken = {p.name for p in w.town.places}
            names = [n for n in NEW_NAMES.get(b.kind, []) if n not in taken]
            if names:
                place.name = rng.choice(names)
            # A local who is out of work (and not a student) may take the plunge
            cands = [l for l in w.lives if l.role == "unemployed" and 25 <= l.person.age(w.now) < 67]
            if cands and rng.random() < 0.75:
                owner = max(cands, key=lambda l: l.person.extraversion + l.person.openness + rng.random())
        elif owner.job is not None:                   # (they leave their old job to run it)
            owner.job.owner = False
            w.vacancies.append(owner.job)
            owner.job = None
        b.open = True
        place.closed = False
        b.opened_day = date.total_days
        b.closed_day = b.reopen_day = None
        b.cuts = 0
        b.history = b.history[-5:]
        b.today = {}
        b.reputation = 0.4
        b.drift = rng.uniform(0.9, 1.1)
        b.margin = rng.gauss(0.06, 0.1)
        b.stock = 0.0
        b.cash = 0.0
        from routine import make_job
        n_jobs = max(1, place.capacity)
        jobs = [j for j in (make_job(place, rng, i) for i in range(n_jobs)) if j is not None]
        costs = self.expected_costs(b) + sum(WAGE.get(j.title, 1000) * len(j.days) / 7 for j in jobs)
        start = 25 * costs
        own = 0.0
        if owner is not None:
            p = owner.person
            own = min(p.savings, start * 0.3)
            p.savings -= own
            b.owner = p.id
            job = jobs.pop(0)
            job.owner = True
            owner.job = job
            owner.role = "worker"
            p.change_mood(0.2)
        loan = self.lend_business(b, start - own, startup=True)
        if not loan:
            b.cash += start - own                 # an investor from outside town
        b.cash += own
        b.company = None if owner is not None else "an investor from outside town"
        w.vacancies.extend(jobs)
        if b.kind in RETAIL:
            cogs = RETAIL[b.kind][0]
            b.walk_in = costs * (1 + b.margin) / (1 - cogs) * 0.75
            b.usage = b.walk_in * cogs
            self._supply(b, b.usage * 2.5)
        self.version += 1
        who = f"{owner.person.name} opened" if owner else "A new owner opened"
        self.log(b, f"{who} {place.name}" + ("" if built else f" where {old} used to be")
                 + (f" (with a {kr(loan.amount)} bank loan)" if loan else ""),
                 [owner.person.id] if owner else [])

    # ---- the bank ----

    def debt(self, b):
        return sum(l.balance for l in self.loans if l.who == "business" and l.id == b.place.id)

    def person_debt(self, p):
        return sum(l.balance for l in self.loans if l.who == "person" and l.id == p.id)

    def person_loans(self, p):
        return [l for l in self.loans if l.who == "person" and l.id == p.id]

    def pay_wages(self, life, only_left=False):
        """Pay what someone is owed (payday; or the jobs they have left)."""
        p = life.person
        for pid in list(life.owed):
            amount, title, place = life.owed[pid]
            if only_left and life.job is not None and life.job.place.id == pid:
                continue
            del life.owed[pid]
            if amount <= 0:
                continue
            b = self.of(place)
            what = f"Wages for the week ({title})" if not only_left else f"Final wages ({title})"
            if b is None or b.public:
                p.receive(amount, what, place.name, kind="income")
                if b is not None:
                    b.ledger.append((self.world.now, -round(amount, 2), f"Wages: {p.name}", p.name))
                continue
            if b.cash < amount:
                self.borrow(b, (amount - b.cash) * 2 + 2000)
            paid = amount if b.cash >= amount else max(0.0, b.cash)
            b.cash -= paid
            p.receive(paid, what, place.name, kind="income")
            b.ledger.append((self.world.now, -round(paid, 2), f"Wages: {p.name}", p.name))
            if paid < amount:
                p.change_mood(-0.08)
                life.owed[pid] = [amount - paid, title, place]
                self.note(b, f"Couldn't pay {p.first_name} in full ({kr(paid)} of {kr(amount)})", [p.id])

    def payday(self):
        """Friday: everyone is paid for the week."""
        for l in list(self.world.lives):
            if l.owed:
                self.pay_wages(l)
        self.world.log("money", "Payday: wages for the week have been paid", [])

    def tax_bill(self, p, amount, what):
        """Collect a tax bill: from the pocket, then savings, then a loan from the bank.
        Returns what was paid."""
        if p.money < amount:
            p.save(-min(p.savings, amount - p.money))
        short = amount - max(0.0, p.money)
        if short > 0:
            bank = self.bank
            total = short * (1 + PERSON_LOAN_RATE * LOAN_DAYS / DAYS_PER_YEAR)
            self.loans.append(Loan("person", p.id, p.name, short, total, total / LOAN_DAYS,
                                   self.world.now.total_days))
            bank.cash -= short
            p.receive(short, "Loan from the bank (for the tax bill)", bank.name, kind="loan")
            bank.book("lent", short, f"Tax loan to {p.name}", p.name)
        p.spend(amount, what, "Town Hall", kind="tax")
        return amount

    def borrow(self, b, amount):
        """A business that is short of money asks for credit (no visit needed)."""
        return self.lend_business(b, amount) is not None

    def lend_business(self, b, amount, startup=False):
        bank = self.bank
        costs = max(self.expected_costs(b), b.avg_costs())
        if not startup:
            if self.debt(b) + amount > 20 * costs:
                return None
            if any(l.missed >= 5 for l in self.loans if l.who == "business" and l.id == b.place.id):
                return None
            if len(b.history) >= 28 and b.profit(28) < -4 * costs:
                return None                       # losing too much: no more credit
        if bank.cash < amount + 500_000:
            return None
        rate = BUSINESS_LOAN_RATE
        total = amount * (1 + rate * BUSINESS_LOAN_DAYS / DAYS_PER_YEAR)
        loan = Loan("business", b.place.id, b.place.name, amount, total, total / BUSINESS_LOAN_DAYS,
                    self.world.now.total_days)
        self.loans.append(loan)
        bank.cash -= amount
        b.cash += amount
        b.ledger.append((self.world.now, round(amount, 2), "Loan from the bank", bank.name))
        bank.book("lent", amount)
        self.note(b, f"Borrowed {kr(amount)} from the bank")
        self.note(bank, f"Lent {kr(amount)} to {b.place.name}")
        return loan

    def apply_for_loan(self, life):
        """Someone at the bank asks for a loan. Returns (granted, text)."""
        w = self.world
        p = life.person
        bank = self.bank
        mine = self.person_loans(p)
        if any(l.missed_total >= 4 for l in mine):
            return False, "missed too many payments"
        limit = PERSON_LOAN.get(life.role, 5000)
        if self.person_debt(p) > limit * 0.6:
            return False, "already owes too much"
        if life.role == "worker" and life.job is None:
            return False, "no income"
        if bank.cash < limit + 500_000:
            return False, "the bank is short of money"
        amount = limit
        total = amount * (1 + PERSON_LOAN_RATE * LOAN_DAYS / DAYS_PER_YEAR)
        loan = Loan("person", p.id, p.name, amount, total, total / LOAN_DAYS, w.now.total_days)
        self.loans.append(loan)
        bank.cash -= amount
        p.receive(amount, "Loan from the bank", bank.name, kind="loan")
        bank.book("lent", amount, f"Loan to {p.name}", p.name)
        return True, f"{kr(amount)}, paid back over {LOAN_DAYS} days"

    def _bank_day(self, date):
        """Interest on savings, loan payments, and moving money between
        people's everyday accounts and their savings."""
        w = self.world
        bank = self.bank
        day_rate = SAVINGS_RATE / DAYS_PER_YEAR
        interest_paid = 0.0
        for l in w.lives:
            p = l.person
            if p.savings > 0:
                i = p.savings * day_rate
                p.savings += i
                interest_paid += i
            # Keep a buffer for everyday spending; the rest goes to savings
            buffer = 3000 + 12000 * (1 - p.thrift)
            if p.money > buffer * 1.5:
                move = (p.money - buffer) * (0.3 + 0.5 * p.thrift)
                p.save(move)
            elif p.money < buffer * 0.3 and p.savings > 0:
                move = min(p.savings, buffer * 0.6 - p.money)
                p.save(-move)
            # Short of money and no savings left: time to visit the bank
            l.needs_bank = l.role != "visitor" and p.money < 500 and p.savings < 100 and not any(
                ln.missed_total >= 4 for ln in self.person_loans(p))
        bank.cash -= interest_paid
        bank.book("interest", interest_paid)
        # Loan payments
        got = 0.0
        for loan in list(self.loans):
            pay = min(loan.payment, loan.balance)
            if loan.who == "person":
                life = w.by_id.get(loan.id)
                if life is None:                  # moved away
                    bank.book("written off", loan.balance)
                    self.loans.remove(loan)
                    continue
                p = life.person
                if p.money + p.savings >= pay:
                    if p.money < pay:
                        p.save(-(pay - p.money))
                    p.spend(pay, "Loan repayment", bank.name, kind="loan")
                    loan.balance -= pay
                    loan.missed = 0
                    got += pay
                    bank.book("sales outside", pay - loan.amount / LOAN_DAYS)   # interest earned
                else:
                    loan.missed += 1
                    loan.missed_total += 1
                    p.change_mood(-0.04)
                    if loan.missed in (1, 5) or loan.missed % 10 == 0:
                        w.log("money", f"{p.first_name} missed a loan payment to the bank"
                              + (f" ({loan.missed} days in a row)" if loan.missed > 1 else ""),
                              [p.id], places=[bank.place])
                if loan.balance <= 0.5:
                    self.loans.remove(loan)
                    w.log("money", f"{p.first_name} has paid off their bank loan", [p.id],
                          places=[bank.place])
                    p.change_mood(0.05)
            else:
                b = self.businesses.get(loan.id)
                if b is None or not b.open:
                    continue
                interest = pay - loan.amount / BUSINESS_LOAN_DAYS
                if b.cash >= pay:
                    b.cash -= pay
                    loan.balance -= pay
                    loan.missed = 0
                    got += pay
                    b.book("interest", max(0.0, interest))
                    b.book("repaid", pay - max(0.0, interest))
                    bank.book("sales outside", max(0.0, interest))
                else:
                    loan.missed += 1
                    loan.missed_total += 1
                    if loan.missed == 1:
                        self.note(b, "Couldn't make today's loan payment")
                if loan.balance <= 0.5:
                    self.loans.remove(loan)
                    self.note(b, "Paid off the bank loan")
        bank.cash += got
        bank.book("repayments", got)
        # The bank invests the money it holds (savings included) outside town;
        # its own costs: staff wages are paid shift by shift, and rent
        saved = sum(l.person.savings for l in w.lives)
        invest = (bank.cash + saved) * 0.045 / DAYS_PER_YEAR
        bank.cash += invest
        bank.book("sales outside", invest)
        bank.cash -= 600
        bank.book("rent", 600)
        lent = sum(l.balance for l in self.loans)
        self.note(bank, f"End of day: {len(self.loans)} loans ({kr(lent)} owed to the bank), "
                        f"savings {kr(saved)}, the bank's own money {kr(bank.cash)}")

    def at_bank(self, life):
        """Someone has visited the bank (to ask for a loan, or an errand)."""
        w = self.world
        p = life.person
        bank = self.bank
        if not getattr(life, "needs_bank", False):
            self.note(bank, f"{p.name} came in on an errand", [p.id])
            return
        ok, text = self.apply_for_loan(life)
        life.needs_bank = False
        if ok:
            p.change_mood(0.05)
            w.log("money", f"{p.name} got a bank loan at {bank.name}: {text}", [p.id], places=[bank.place])
        else:
            p.change_mood(-0.08)
            w.log("money", f"{p.name} asked {bank.name} for a loan and was turned down ({text})",
                  [p.id], places=[bank.place])

    # ---- people at work ----

    def daily_staff(self, date):
        """People who are too often late lose their job."""
        w = self.world
        for l in list(w.lives):
            if l.job is None or getattr(l.job, "owner", False):
                l.standing = min(1.0, getattr(l, "standing", 0.8) + 0.005)
                continue
            if l.standing < 0.25:
                job, place = l.job, l.job.place
                l.job = None
                l.role = "unemployed"
                l.standing = 0.7
                l.person.change_mood(-0.15)
                w.vacancies.append(job)
                b = self.of(place)
                text = f"{l.person.name} was fired from {place.name} for being late too often"
                if b is not None:
                    self.log(b, text, [l.person.id])
                else:
                    w.log("work", text, [l.person.id])
