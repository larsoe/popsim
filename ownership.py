"""
ownership.py - Who owns the town's businesses (and, see landlords below, its rented houses).

Business owners
    The small businesses (cafés, bars, restaurants, shops, the cinema, the
    vet, the gym, the garden centre, the campsite...) belong to people in
    town, who usually work there as the manager. The big ones (the factory,
    the offices, the bank, the hotel, the ferry, the harbour) belong to
    outside companies; the housing companies own themselves, and the public
    places belong to the town.

    Every Friday an owner takes a share of the week's profit (if the
    business has money to spare) and, in a bad week, puts in money of
    their own. An owner who retires may hand the business over to a
    long-serving employee; otherwise owners who retire, move away or are
    struggling sell up: the business is advertised in Monday's paper and
    sold a week later to someone in town (or to an outside company).
"""

from business import kr

SMALL = {"grocery", "cafe", "bar", "cinema", "bookshop", "restaurant", "garden", "petshop", "vet",
         "gym", "photoshop", "record_shop", "game_shop", "sports_shop", "campsite"}
COMPANIES = {"factory": "Fjord Industri AS", "office": "Nordvik Group AS", "bank": "its members",
             "hotel": "Coastal Hotels AS", "quay": "Fjord Line AS", "harbour": "Port of Fjordby AS"}
BUYERS = ["Fjord Holding AS", "Vestkyst Invest AS", "Nordic Retail Group", "Brekke & Sønner AS"]
SHARE = 0.4                   # of a good week's profit
SALE_DAYS = 7                 # from the advert to the sale
RETIRE_AGE = 67


class Ownership:
    def __init__(self, world):
        self.world = world
        self.for_sale = {}            # place id -> (price, listed day, reason)
        self.sold = []                # (day, business name, seller id, buyer id or company name, price)
        self.week = {}                # place id -> what the owner took (+) or put in (-) last Friday
        rng = world.rng
        taken = set()
        for b in world.economy.businesses.values():
            b.company = None
            if b.public:
                continue
            if b.kind in COMPANIES:
                b.company = COMPANIES[b.kind]
                continue
            if b.kind == "housing":
                b.company = b.name
                continue
            if b.kind not in SMALL:
                continue
            owner = self._pick_owner(b, taken)
            if owner is None:
                b.company = rng.choice(BUYERS)
                continue
            taken.add(owner.person.id)
            self._make_owner(b, owner)

    # ---- who owns what ----

    def _pick_owner(self, b, taken):
        w, rng = self.world, self.world.rng
        staff = [l for l in w.lives if l.job and l.job.place is b.place and l.person.id not in taken
                 and 23 <= l.person.age(w.now) < RETIRE_AGE]
        if staff:
            return max(staff, key=lambda l: (l.person.age(w.now) / 60 + l.person.extraversion
                                              + l.person.agreeableness * 0.5 + rng.random(), -l.person.id))
        # no staff (a small kiosk): someone out of work runs it, or a retired person owns it
        cands = [l for l in w.lives if l.role in ("unemployed", "retired") and l.person.id not in taken
                 and 28 <= l.person.age(w.now) < 66]
        return max(cands, key=lambda l: (l.person.savings + 3000 * rng.random(), -l.person.id), default=None)

    def _make_owner(self, b, l):
        w = self.world
        b.owner = l.person.id
        b.company = None
        if l.job is not None and l.job.place is b.place:
            l.job.owner = True
        elif l.role == "unemployed":
            from routine import make_job
            job = make_job(b.place, w.rng)
            if job is not None:
                job.owner = True
                w.vacancies[:] = [j for j in w.vacancies if j is not job]
                l.job = job
                l.role = "worker"

    def owner_of(self, b):
        """Who owns a business, in words."""
        if b.public:
            return "the town"
        if b.owner is not None and b.owner in self.world.everyone:
            return self.world.everyone[b.owner].person.name
        return getattr(b, "company", None) or "an owner outside town"

    def businesses_of(self, p):
        return [b for b in self.world.economy.businesses.values() if b.owner == p.id]

    def is_owner(self, p):
        return any(b.owner == p.id for b in self.world.economy.businesses.values())

    def staff(self, place):
        """(staff, positions) at a place: people with a job there (anyone away included), its
        open jobs, and an owner who runs it without a job there."""
        w = self.world
        filled = sum(1 for l in w.everyone.values() if l.job is not None and l.job.place is place
                     and not getattr(l, "gone", False))
        open_jobs = sum(1 for j in w.vacancies if j.place is place)
        b = w.economy.of(place)
        if b is not None and b.owner is not None and b.owner in w.everyone:
            o = w.everyone[b.owner]
            if not getattr(o, "gone", False) and (o.job is None or o.job.place is not place):
                filled += 1
        return filled, filled + open_jobs

    def owns_anything(self, l):
        """A business owner, a landlord or a homeowner."""
        m = self.world.market
        return self.is_owner(l.person) or bool(m.lets_of(l.person)) or m.owns(l)

    def summary(self, l):
        """Short, for the People page: 'owns Bella Piazza · lets 1 house · own home'."""
        m = self.world.market
        bits = [f"owns {b.name}" for b in self.businesses_of(l.person)]
        n = len(m.lets_of(l.person))
        if n:
            bits.append(f"lets {n} house{'s' if n > 1 else ''}")
        if m.owns(l):
            bits.append("own home")
        return " · ".join(bits)

    def home_tag(self, l):
        """For the lists of residents: who owns, who rents from whom."""
        m = self.world.market
        if m.owns(l):
            return " (owns)"
        o = m.rental_of(l.household or [l])
        if o is not None:
            lord = self.world.everyone.get(o.owners[0])
            return f" (rents from {lord.person.first_name})" if lord else ""
        return ""

    def owns_lines(self, l):
        """The panel's 'Owns' lines for a person."""
        w = self.world
        m = w.market
        out = []
        for b in self.businesses_of(l.person):
            week = b.profit(7)
            txt = (f"Owns {b.name} (last 7 days: {'+' if week >= 0 else '-'}{kr(abs(week))}")
            got = self.week.get(b.place.id)
            if got:
                txt += f"; {'took' if got > 0 else 'put in'} {kr(abs(got))} on Friday"
            txt += ")"
            if b.place.id in self.for_sale:
                txt += f" - FOR SALE, asking {kr(self.for_sale[b.place.id][0])}"
            out.append(txt)
        for o in m.lets_of(l.person):
            who = ", ".join(w.everyone[i].person.first_name for i in o.tenants if i in w.everyone)
            txt = f"Lets a house in {o.place.name} " + (f"to {who}" if who else "(empty, looking for tenants)")
            txt += f" for {kr(o.rent)} a week"
            if o.mortgage > 0:
                txt += f"; mortgage {kr(o.mortgage)}"
            if o.repair_due is not None:
                txt += "; repairs waiting"
            out.append(txt)
        own = m.describe(l)
        if own:
            out.append(own)
        o = m.rental_of(l.household or [l])
        if o is not None:
            lord = " and ".join(w.everyone[i].person.name for i in o.owners if i in w.everyone)
            out.append(f"Rents from {lord} ({kr(o.rent)} a week)"
                       + ("; waiting for a repair" if o.repair_due is not None else ""))
        return out

    # ---- every Friday: the owner's share ----

    def payday(self):
        w = self.world
        self.week = {}
        for b in w.economy.businesses.values():
            if b.owner is None or not b.open or b.owner not in w.everyone:
                continue
            p = w.everyone[b.owner].person
            week = b.profit(7)
            costs = b.avg_costs()
            if week > 0 and b.cash > 8 * costs:
                take = round(SHARE * week)
                b.cash -= take
                b.book("owner", take, f"Profit share to the owner ({p.name})", p.name)
                p.receive(take, f"Profit share from {b.name}", b.name, kind="business")
                p.change_mood(0.03)
                self.week[b.place.id] = take
            elif week < 0 and b.cash < 5 * costs:
                put = round(min(-week, max(0.0, p.savings * 0.5)))
                if put >= 100:
                    p.save(-put)
                    p.spend(put, f"Put money into {b.name} (a bad week)", b.name, kind="business")
                    b.cash += put
                    b.book("owner in", put, f"Money from the owner ({p.name})", p.name)
                    self.week[b.place.id] = -put
                p.change_mood(-0.04)

    # ---- every day: owners who want out, and sales ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for pid, (price, day, reason) in list(self.for_sale.items()):
            b = w.economy.businesses.get(pid)
            if b is None or not b.open:
                del self.for_sale[pid]
            elif today - day >= SALE_DAYS:
                self._sell(b, price, reason)
        if date.weekday_index != 0:                   # (owners decide on Mondays: in the paper that day)
            return
        for b in list(w.economy.businesses.values()):
            if b.owner is None or not b.open or b.place.id in self.for_sale or b.owner not in w.everyone:
                continue
            l = w.everyone[b.owner]
            p = l.person
            costs = b.avg_costs()
            if p.age(date) >= RETIRE_AGE + 3 and rng.random() < 0.25:
                self.step_down(b, l, "retiring")
            elif len(b.history) >= 28 and b.profit(28) < -4 * costs and p.savings < 3000 and rng.random() < 0.3:
                self.list(b, "struggling")

    def price(self, b):
        week = max(0.0, b.profit(28) / 4)
        return max(40000, round((0.5 * max(0.0, b.cash) + 40 * week) / 5000) * 5000)

    def list(self, b, reason):
        w = self.world
        price = self.price(b)
        self.for_sale[b.place.id] = (price, w.now.total_days, reason)
        why = {"retiring": "is retiring and", "struggling": "is struggling and",
               "moving": "is moving away and"}.get(reason, "")
        w.log("business", f"FOR SALE: {b.name} - {self.owner_of(b)} {why} is selling the business, asking "
              f"{kr(price)}", [b.owner] if b.owner is not None else [], places=[b.place])

    def step_down(self, b, l, reason):
        """Retiring: hand it over to a long-serving employee, or sell."""
        w, rng = self.world, self.world.rng
        staff = [o for o in w.lives if o.job and o.job.place is b.place and o is not l
                 and 25 <= o.person.age(w.now) < 60 and o.person.relations.get(l.person.id) is not None
                 and o.person.relations[l.person.id].warmth > 0.2]
        if staff and rng.random() < 0.5:
            heir = max(staff, key=lambda o: (o.person.relations[l.person.id].warmth, -o.person.id))
            if l.job is not None and l.job.place is b.place:
                l.job.owner = False
            self._make_owner(b, heir)
            heir.person.change_mood(0.25)
            w.log("business", f"{l.person.name} is retiring and has handed {b.name} over to "
                  f"{heir.person.name}", [l.person.id, heir.person.id], places=[b.place])
            return
        self.list(b, reason)

    def leaving(self, l):
        """An owner moves away: the business is sold at once (to someone in town or a company)."""
        for b in self.businesses_of(l.person):
            self._sell(b, self.price(b), "moving", leaving=l)

    def _sell(self, b, price, reason, leaving=None):
        w, rng = self.world, self.world.rng
        self.for_sale.pop(b.place.id, None)
        seller = w.everyone.get(b.owner) if b.owner is not None else None
        cands = []
        for o in w.lives:
            p = o.person
            if o is seller or o is leaving or o.role in ("visitor", "student") or not 25 <= p.age(w.now) < 62:
                continue
            if self.is_owner(p) or p.savings < 0.25 * price or (o.job is not None and o.job.title == "mayor"):
                continue
            keen = p.extraversion + p.openness + 0.5 * p.agreeableness + (0.5 if o.job and o.job.place is b.place else 0)
            if keen + rng.random() > 2.4:
                cands.append((keen, p.savings, o))
        buyer = max(cands, key=lambda t: (t[0], t[1], -t[2].person.id))[2] if cands else None
        if seller is not None:
            if seller.job is not None and seller.job.place is b.place:
                seller.job.owner = False
                if reason == "retiring":            # (they stop working there)
                    w.vacancies.append(seller.job)
                    seller.job = None
                    seller.role = "retired"
            seller.person.receive(price, f"Sold {b.name}", b.name, kind="business")
            seller.person.save(price * 0.9)
        if buyer is not None:
            p = buyer.person
            own = min(p.savings, price)
            p.save(-own)
            p.spend(own, f"Bought {b.name}", b.name, kind="business")
            rest = price - own
            if rest > 0:
                from business import Loan, PERSON_LOAN_RATE, DAYS_PER_YEAR
                days = 224
                total = rest * (1 + PERSON_LOAN_RATE * days / DAYS_PER_YEAR)
                e = w.economy
                e.loans.append(Loan("person", p.id, p.name, rest, total, total / days, w.now.total_days))
                e.bank.cash -= rest
                e.bank.book("lent", rest, f"Loan to {p.name} to buy {b.name}", p.name)
            if buyer.job is not None and buyer.job.place is not b.place:
                w.vacancies.append(buyer.job)
                buyer.job = None
            if buyer.job is None and seller is not None and seller.job is not None and seller.job.place is b.place:
                buyer.job, seller.job = seller.job, None
                seller.role = "retired" if seller.person.age(w.now) >= RETIRE_AGE else "unemployed"
            if buyer.job is None and buyer.role == "worker":
                buyer.role = "unemployed"             # (then a job running the place they bought)
            self._make_owner(b, buyer)
            p.change_mood(0.2)
            who = p.name
        else:
            b.owner = None
            b.company = rng.choice(BUYERS)
            who = b.company
        self.sold.append((w.now.total_days, b.name, seller.person.id if seller else None, who, price))
        w.log("business", f"SOLD: {b.name} has been sold to {who} for {kr(price)}"
              + (f" ({seller.person.name} {'is moving away' if leaving else 'is ' + reason})" if seller else ""),
              [i for i in (seller.person.id if seller else None, buyer.person.id if buyer else None) if i is not None],
              places=[b.place])
