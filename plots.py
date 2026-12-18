"""
plots.py - Land for sale, and people building their own houses and businesses.

About half the little squares along the streets are plots owned by the town.
Each season the mayor puts a few up for sale (more under the Enterprise
Party, fewer under the Greens): advertised in the paper, then a week of
bids above a minimum price; the highest bid wins and the money goes to the
town. The buyer needs a building permit from the Town Hall (a fee, a few
days, sometimes refused).

People who want to build (well-off adults with steady incomes) pick a
project that fits them: a family house, or a business from their skills (a
café, a shop, a workshop). They either build it themselves - evenings and
weekends on the site, friends sometimes helping, slower and cheaper - or hire
Fjordbuild Contractors, whose builders work on the site (faster, dearer,
sometimes late). Materials come from Millbrook Timber & Tools in loads; work
only goes as far as the materials do. The bank lends for the build. When
it's done, a house is moved into (or let out), and a business opens with its
owner as manager.

On the map: light yellow = for sale, medium yellow = sold and being built
on, dark yellow = a finished home, orange = a finished business.
"""

from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY

H = TICKS_PER_DAY // 24
AUCTION_DAYS = 7
PERMIT_FEE = 5000
PERMIT_DAYS = (3, 6)
LOAD = 15000                  # a load of materials
CONTRACT_RATE = 450           # kr an hour of builders' work
SALES = {"Enterprise Party": 4, "Harbour Labour": 2, "Town & Culture": 2, "Green Fjord": 1, None: 2}

# What can be built: materials (kr), hours of work, capacity (homes: households; businesses: jobs)
PROJECTS = {
    "house":    (90000, 300, 1),
    "business": (70000, 240, 2),
    "workshop": (55000, 200, 2),
}
# A business from the builder's best skill (catalog activity title words -> business kind)
TRADES = [
    (("Cooking", "Baking"), "cafe", "bakery café"),
    (("Reading", "Writing", "Poetry"), "bookshop", "bookshop"),
    (("guitar", "Guitar", "Piano", "Choir", "music", "Music"), "record_shop", "record shop"),
    (("board game", "Board", "Chess", "video game", "Video"), "game_shop", "game shop"),
    (("Running", "Cycling", "Football", "climbing", "Climbing", "Skiing"), "sports_shop", "sports shop"),
    (("Gardening",), "garden", "flower shop"),
    (("photography", "Photography"), "photoshop", "photo studio"),
    (("Woodworking", "Carpentry", "DIY", "Pottery", "Knitting", "Sewing", "Painting"), "workshop", "workshop"),
]
COLOURS = {"forsale": (255, 238, 160), "sold": (238, 205, 95), "permit": (238, 205, 95),
           "building": (232, 192, 60), "home": (196, 150, 20), "business": (238, 135, 40)}


@dataclass(eq=False)
class Plot:
    id: int
    x: float
    y: float
    w: int
    h: int
    stop: str
    status: str = "town"      # town, forsale, sold, permit, building, home, business
    owner: int = None
    min_price: int = 0
    price: int = 0
    auction_end: int = 0
    bids: dict = field(default_factory=dict)
    permit_day: int = 0
    project: dict = None
    site: object = None       # the Place (a building site, then the finished building)

    @property
    def pos(self):
        return (self.x, self.y)


class Plots:
    def __init__(self, world):
        self.world = world
        town = world.town
        rng = world.rng
        self.plots = []
        stops = list(town.stops.values())
        for i, ((x, y), w, h) in enumerate(town.layout["fillers"]):
            if rng.random() < 0.5:
                st = min(stops, key=lambda s: (s.pos[0] - x) ** 2 + (s.pos[1] - y) ** 2)
                pl = Plot(len(self.plots), x, y, w, h, st.name)
                pl.min_price = self._value(pl)
                self.plots.append(pl)
        self.wishes = {}          # person id -> project type wanted ("house", or a business kind)
        self.sold = []            # (day, plot id, buyer id, price)

    # ---- prices ----

    def _value(self, pl):
        """Minimum price: dearer in the middle of town, cheaper in the villages."""
        from streets import DISTRICTS
        import math
        spacing = 40
        for centre, (r, s) in DISTRICTS:
            if math.dist(centre, pl.pos) < r:
                spacing = s
                break
        return int(round(20000 + 900000 / spacing ** 1.3, -3))

    def describe(self, pl):
        w = self.world
        who = w.family.anyone(pl.owner).name if pl.owner is not None else None
        if pl.status == "town":
            return ["A plot owned by the town (not for sale)"]
        if pl.status == "forsale":
            top = max(pl.bids.values()) if pl.bids else None
            return [f"For sale: bids from {pl.min_price:,} kr".replace(",", " "),
                    (f"Highest bid {top:,.0f} kr ({len(pl.bids)} bidders)".replace(",", " ") if top else "No bids yet"),
                    f"Bidding closes on day {pl.auction_end - w.now.total_days} from now"]
        out = [f"Owned by {who} (bought for {pl.price:,} kr)".replace(",", " ")]
        if pl.status == "permit":
            out.append("Waiting for a building permit from the Town Hall")
        if pl.status == "sold":
            out.append("Planning what to build")
        pr = pl.project
        if pr and pl.status == "building":
            pct = 100 * pr["done"] / pr["hours"]
            mat = 100 * pr["got"] / pr["materials"]
            how = "building it themselves" if pr["how"] == "self" else "Fjordbuild Contractors are building it"
            out.append(f"Building {pr['label']}: {pct:.0f}% done, materials {mat:.0f}% delivered")
            out.append(how + (" (waiting for money)" if pr.get("stalled") else ""))
        return out

    # ---- every day ----

    def daily(self, date):
        w = self.world
        today = date.total_days
        if date.day == 1 or today == w.politics.start_day:
            self._put_up(date)
        self._wishes(date)
        self._bids(date)
        for pl in self.plots:
            if pl.status == "forsale" and today >= pl.auction_end:
                self._close(pl, date)
            elif pl.status == "permit" and today >= pl.permit_day:
                self._permit(pl, date)
            elif pl.status == "sold" and today >= pl.permit_day:
                self._apply(pl, date)
            elif pl.status == "building":
                self._progress(pl, date)

    def _put_up(self, date):
        w, rng = self.world, self.world.rng
        free = [pl for pl in self.plots if pl.status == "town"]
        n = min(len(free), SALES.get(w.politics.party, 2))
        if not n:
            return
        rng.shuffle(free)
        for pl in sorted(free[:n], key=lambda p: p.id):
            pl.status = "forsale"
            pl.auction_end = date.total_days + AUCTION_DAYS
            pl.bids = {}
            w.log("plots", f"PLOT FOR SALE: the town is selling a plot at {pl.stop} - bids from "
                  f"{pl.min_price:,} kr within a week".replace(",", " "), [])

    def _trade(self, p):
        """The business a person would build, from their best skill (None: none fits)."""
        cat = self.world.catalog
        best = sorted(((v, k) for k, v in p.skill.items()), reverse=True)[:4]
        for v, k in best:
            if v < 5.5:
                break
            act = cat.works.get(k)
            title = getattr(act, "title", "") or ""
            for words, kind, label in TRADES:
                if any(wd in title for wd in words):
                    return kind, label
        return None

    def _wishes(self, date):
        """Some well-off people decide they want to build."""
        w, rng = self.world, self.world.rng
        for l in w.lives:
            p = l.person
            if p.id in self.wishes or l.role not in ("worker", "retired") or not 25 <= p.age(date) <= 66:
                continue
            money = p.money + p.savings
            if money < 50000 or rng.random() > 0.003 * (0.5 + p.openness):
                continue
            trade = self._trade(p) if rng.random() < 0.35 else None
            self.wishes[p.id] = trade[0] if trade else "house"
            what = f"a {trade[1]}" if trade else "a house of their own"
            w.diary(l, f"Dreams of building {what}")

    def _budget(self, p):
        return p.money + p.savings

    def _bids(self, date):
        w, rng = self.world, self.world.rng
        open_plots = [pl for pl in self.plots if pl.status == "forsale"]
        if not open_plots:
            return
        busy = {pl.owner for pl in self.plots if pl.owner is not None and pl.status not in ("home", "business")}
        for pid in sorted(self.wishes):
            l = w.by_id.get(pid)
            if l is None or pid in busy:
                continue
            p = l.person
            budget = self._budget(p) * 0.6
            for pl in open_plots:
                top = max(pl.bids.values(), default=pl.min_price * 0.98)
                if p.id in pl.bids and pl.bids[p.id] >= top:
                    continue
                if budget < top * 1.02 or rng.random() > 0.35:
                    continue
                bid = int(round(min(budget, top * rng.uniform(1.02, 1.12)), -2))
                if bid < pl.min_price:
                    continue
                pl.bids[p.id] = bid
                break

    def _close(self, pl, date):
        w = self.world
        busy = {x.owner for x in self.plots if x.owner is not None and x.status not in ("home", "business")}
        ok = {pid: b for pid, b in pl.bids.items() if pid in w.by_id and pid not in busy
              and self._budget(w.by_id[pid].person) >= b}
        if not ok:
            pl.status = "town"
            pl.bids = {}
            w.log("plots", f"No buyer for the plot at {pl.stop}", [])
            return
        pid, price = max(ok.items(), key=lambda kv: (kv[1], -kv[0]))
        l = w.by_id[pid]
        p = l.person
        self._pay(p, price, f"A plot of land at {pl.stop}")
        w.politics._book("plot sales", price)
        pl.owner, pl.price, pl.status, pl.bids = pid, int(price), "sold", {}
        pl.permit_day = date.total_days
        self.sold.append((date.total_days, pl.id, pid, price))
        w.log("plots", f"SOLD: {p.name} bought the plot at {pl.stop} for {price:,.0f} kr "
              f"({len(ok)} bidders)".replace(",", " "), [pid])
        p.change_mood(0.2)

    def _pay(self, p, amount, what, where="Town Hall"):
        if p.money < amount:
            p.save(-(amount - p.money))
        p.spend(amount, what, where, kind="expense")

    def _apply(self, pl, date):
        """Apply for a building permit."""
        w, rng = self.world, self.world.rng
        l = w.by_id.get(pl.owner)
        if l is None:
            return
        self._pay(l.person, PERMIT_FEE, "Building permit application")
        w.politics._book("permits", PERMIT_FEE)
        pl.status = "permit"
        pl.permit_day = date.total_days + rng.randint(*PERMIT_DAYS)

    def _permit(self, pl, date):
        w, rng = self.world, self.world.rng
        l = w.by_id.get(pl.owner)
        if l is None:
            pl.status = "sold"
            pl.permit_day = date.total_days + 14
            return
        p = l.person
        if rng.random() < 0.12:
            pl.status = "sold"
            pl.permit_day = date.total_days + 14
            w.log("plots", f"The Town Hall refused {p.name}'s building permit at {pl.stop} (they can try again)",
                  [p.id])
            p.change_mood(-0.15)
            return
        self._start(pl, l, date)

    # ---- building ----

    def _start(self, pl, l, date):
        w, rng = self.world, self.world.rng
        from town import Place
        p = l.person
        want = self.wishes.pop(p.id, "house")
        if want == "house":
            kind, label, ptype = "home", "a house", "house"
        else:
            label = next((lab for _, k, lab in TRADES if k == want), want)
            kind, ptype = want, ("workshop" if want == "workshop" else "business")
            label = f"a {label}"
        materials, hours, cap = PROJECTS[ptype]
        handy = max((v for k, v in p.skill.items() if any(
            wd in getattr(w.catalog.works.get(k), "title", "") for wd in ("Woodworking", "DIY", "Carpentry"))),
            default=0)
        contract = materials + hours * CONTRACT_RATE
        money = self._budget(p)
        how = "contractor" if (money > contract * 0.5 and (handy < 4 or rng.random() < 0.4)) else "self"
        cost = contract if how == "contractor" else materials
        if money < cost:                              # the bank lends the rest (a construction loan)
            loan = round(cost - money * 0.8, -3)
            self._loan(p, loan, f"Construction loan ({label})")
        site = Place(len(w.town.places), f"Building site ({p.last_name}'s {label[2:]})", "site", pl.x, pl.y,
                     pl.stop, cap, "", (pl.w, pl.h))
        site.orig_name = site.name
        net = w.town.net
        site.node = min(range(len(net.nodes)), key=lambda i: (net.nodes[i][0] - pl.x) ** 2 + (net.nodes[i][1] - pl.y) ** 2)
        site.street = ""
        w.town.places.append(site)
        w.town.by_kind.setdefault("site", []).append(site)
        pl.site = site
        pl.status = "building"
        pl.project = dict(type=ptype, kind=kind, label=label, how=how, materials=materials, got=0.0,
                          hours=hours, done=0.0, paid=0.0, contract=contract, started=date.total_days)
        if how == "contractor":
            self._pay(p, round(contract * 0.2), f"Deposit to Fjordbuild Contractors ({label})", "Fjordbuild Contractors")
            pl.project["paid"] = round(contract * 0.2)
            self._contractor_in(round(contract * 0.2), f"Deposit: {p.name}", p.name)
        if how == "contractor":
            what = f"Fjordbuild Contractors are building {label} for {p.name}"
        else:
            what = f"{p.name} is building {label} {'herself' if p.sex == 'Female' else 'himself'}"
        w.log("plots", f"Building work starts at {pl.stop}: {what}", [p.id], places=[site])
        p.change_mood(0.15)

    def _loan(self, p, amount, what):
        """A bank loan to a person (paid back daily over two years)."""
        from business import Loan, PERSON_LOAN_RATE, DAYS_PER_YEAR
        w = self.world
        e = w.economy
        days = 448
        total = amount * (1 + PERSON_LOAN_RATE * days / DAYS_PER_YEAR)
        e.loans.append(Loan("person", p.id, p.name, amount, total, total / days, w.now.total_days))
        e.bank.cash -= amount
        e.bank.book("lent", amount, f"{what}: {p.name}", p.name)
        p.receive(amount, what, e.bank.name, kind="income")

    def _contractor(self):
        return next((b for b in self.world.economy.businesses.values() if b.kind == "construction" and b.open), None)

    def _merchant(self):
        return next((pl for pl in self.world.town.places if pl.kind == "builders" and not pl.closed), None)

    def _contractor_in(self, amount, note, who):
        b = self._contractor()
        if b is not None:
            b.book("sales town", amount, note, who)
            b.cash += amount

    def _buy_load(self, pl, buyer):
        """A load of materials from the builders' merchant (paid by the owner, or the contractor)."""
        w = self.world
        pr = pl.project
        mp = self._merchant()
        m = w.economy.of(mp) if mp is not None else None
        amount = min(LOAD, pr["materials"] - pr["got"])
        if amount <= 0:
            return True
        if buyer == "contractor":
            c = self._contractor()
            if c is None:
                return False
            c.cash -= amount
            c.ledger.append((w.now, -amount, f"Materials for {pr['label']} at {pl.stop}",
                             mp.name if mp else "a timber yard"))
        else:
            l = w.by_id.get(pl.owner)
            if l is None or self._budget(l.person) < amount:
                pr["stalled"] = True
                return False
            self._pay(l.person, amount, f"Building materials ({pr['label']})", mp.name if mp else "a timber yard")
        if m is not None:
            m.cash += amount
            m.book("sales business" if buyer == "contractor" else "sales town", amount,
                   f"Materials: {pl.stop}", "")
            m.stock = max(0.0, m.stock - amount * 0.6)
        pr["got"] += amount
        pr["stalled"] = False
        return True

    def _progress(self, pl, date):
        """Every day: materials, contractor payments, and whether it's finished."""
        w = self.world
        pr = pl.project
        # Materials: keep ahead of the work
        if pr["got"] < pr["materials"] and pr["got"] / pr["materials"] < pr["done"] / pr["hours"] + 0.25:
            if pr["how"] == "contractor":
                self._buy_load(pl, "contractor")
        # The owner pays the contractor as the work goes on
        if pr["how"] == "contractor" and date.weekday_index == 4:
            due = pr["contract"] * min(1.0, 0.2 + 0.8 * pr["done"] / pr["hours"]) - pr["paid"]
            l = w.by_id.get(pl.owner)
            if due > 500 and l is not None:
                pay = min(due, max(0.0, self._budget(l.person) - 500))
                if pay > 0:
                    self._pay(l.person, round(pay), f"Fjordbuild Contractors ({pr['label']})", "Fjordbuild Contractors")
                    pr["paid"] += round(pay)
                    self._contractor_in(round(pay), f"Building {pr['label']}: {l.person.name}", l.person.name)
                pr["stalled"] = pay < due * 0.5
        if pr["done"] >= pr["hours"]:
            self._finish(pl, date)

    def can_work(self, pl):
        pr = pl.project
        return pr is not None and pl.status == "building" and pr["done"] < pr["hours"] * min(1.0, pr["got"] / pr["materials"] + 0.05)

    def worked(self, l, place, hours, helper=False):
        """Someone worked on a site: owner, a friend helping, or a contractor's builder."""
        pl = next((x for x in self.plots if x.site is place and x.status == "building"), None)
        if pl is None or not self.can_work(pl):
            return
        pr = pl.project
        rate = 1.0
        if pr["how"] == "self" and not (l.job and l.job.place.kind == "construction"):
            handy = max((v for k, v in l.person.skill.items() if any(wd in getattr(
                self.world.catalog.works.get(k), "title", "") for wd in ("Woodworking", "DIY", "Carpentry"))),
                default=0)
            rate = 0.55 + handy / 20
        pr["done"] = min(pr["hours"], pr["done"] + hours * rate)
        self.world.stats["building hours"] += hours * rate

    def _finish(self, pl, date):
        w, rng = self.world, self.world.rng
        pr = pl.project
        site = pl.site
        owner = w.by_id.get(pl.owner) or w.everyone.get(pl.owner)
        p = owner.person
        w.town.by_kind.get("site", []).remove(site) if site in w.town.by_kind.get("site", []) else None
        if pr["how"] == "contractor":
            rest = pr["contract"] - pr["paid"]
            if rest > 0 and self._budget(p) > 0:
                pay = min(rest, self._budget(p))
                self._pay(p, round(pay), f"Fjordbuild Contractors: final bill ({pr['label']})", "Fjordbuild Contractors")
                self._contractor_in(round(pay), f"Final bill: {p.name}", p.name)
        if pr["kind"] == "home":
            site.kind = "home"
            site.name = site.orig_name = f"{p.last_name} House"
            site.capacity = 1
            site.rent = 2600
            w.town.by_kind.setdefault("home", []).append(site)
            pl.status = "home"
            from market import Owned
            hh = [m for m in (owner.household or [owner]) if m.role not in ("visitor",)]
            if not w.market.owns(owner) and not getattr(owner, "gone", False):
                w.housing._move_household(list(hh), site, "moved into the house they built")
                w.market.owned.append(Owned(site, [m.person.id for m in hh if m.role != "child"],
                                            bought=date.total_days, price=pl.price + pr["materials"]))
                what = "moved in"
            else:
                o = Owned(site, [p.id], bought=date.total_days, price=pl.price + pr["materials"], landlord=True)
                o.greed = 1.0
                o.rent = site.rent
                w.market.owned.append(o)
                what = "will let it out"
            w.log("plots", f"{p.name}'s new house at {pl.stop} is finished - they {what}", [p.id], places=[site])
        else:
            from business import Business, NEW_NAMES
            kind = pr["kind"]
            label = pr["label"][2:]
            names = [n for n in NEW_NAMES.get(kind, []) if n not in {x.name for x in w.town.places}]
            site.name = site.orig_name = rng.choice(names) if names and kind != "workshop" else \
                f"{p.last_name}'s {label.title() if kind == 'workshop' else label}"
            site.kind = kind
            w.town.by_kind.setdefault(kind, []).append(site)
            b = Business(site, kind)
            b.open = False
            site.closed = True
            w.economy.businesses[site.id] = b
            w.economy.reopen(b, date, owner=owner)
            pl.status = "business"
            w.log("plots", f"{p.name} opened {site.name}, the {label} they built at {pl.stop}", [p.id],
                  places=[site])
        p.change_mood(0.3)
        w.diary(owner, f"Finished building {pr['label']}")
        w.town.version = getattr(w.town, "version", 0) + 1

    # ---- the planner ----

    def owner_blocks(self, life, date):
        """A self-builder's evenings and weekends on site, and trips for materials."""
        from routine import Block
        p = life.person
        out = []
        for pl in self.plots:
            if pl.owner != p.id or pl.status != "building" or pl.project["how"] != "self":
                continue
            pr = pl.project
            mp = self._merchant()
            if pr["got"] < pr["materials"] and (pr["got"] / pr["materials"] < pr["done"] / pr["hours"] + 0.15) \
                    and mp is not None and date.weekday_index in (0, 2, 5):
                out.append((0.9, Block(9 * H if date.weekday_index == 5 else 17 * H,
                                       9 * H + 4 if date.weekday_index == 5 else 17 * H + 4,
                                       "materials", mp, f"Buying building materials at {mp.name}",
                                       data={"plot": pl})))
            if not self.can_work(pl):
                continue
            if date.weekday_index >= 5:
                out.append((1.1, Block(10 * H, 16 * H, "build", pl.site, f"Building {pr['label']}",
                                       data={"plot": pl})))
            else:
                out.append((1.5, Block(18 * H, 21 * H, "build", pl.site, f"Building {pr['label']} after work",
                                       data={"plot": pl})))
        return out

    def help_option(self, life):
        """Friends sometimes help a self-builder: (weight, place, label) or None."""
        w = self.world
        p = life.person
        if life.role in ("child", "visitor"):
            return None
        for pl in self.plots:
            if pl.status != "building" or pl.project["how"] != "self" or pl.owner == p.id:
                continue
            r = p.relations.get(pl.owner)
            if r is not None and r.warmth > 0.45 and self.can_work(pl):
                o = w.family.anyone(pl.owner)
                return 0.6, pl.site, f"Helping {o.first_name} build {pl.project['label']}"
        return None

    def job_site(self, life):
        """Where a contractor's builder works today: the site that needs them most."""
        if life.job is None or life.job.place.kind != "construction":
            return None
        sites = [pl for pl in self.plots if pl.status == "building" and pl.project["how"] == "contractor"
                 and self.can_work(pl)]
        if not sites:
            return None
        k = life.person.id % len(sites)
        return sorted(sites, key=lambda x: x.id)[k].site

    def colour(self, pl):
        return COLOURS.get(pl.status)
