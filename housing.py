"""
housing.py - Rent, landlords, moving to a cheaper or nicer home, and social
housing at Westhill.

  - Every home has a weekly rent per household (a flat in a block, a house).
    The household shares it: couples and flatmates split it, so living alone
    costs more. Rent is paid every Monday morning.
  - Two landlords own the homes: Fjordby Housing (the blocks of flats) and
    Coast Homes (the houses, cottages, villas and farms). They are businesses
    with books and a diary: rent comes in, upkeep and wages go out.
  - A household that can't pay falls behind. After two missed weeks it moves
    to a home it can afford, or, if there is none, to Westhill Court, the
    town's social housing (low rent, the town pays the rest).
  - Households in social housing move out again when their money has
    recovered. Households doing well sometimes move up to a nicer home.
"""

RENT = {   # kr a week per household
    "Lakeside Villas": 4200, "Market Lofts": 3800, "Pier Houses": 3600, "Beach Houses": 3400,
    "Elm Street Houses": 3000, "Shore Flats": 2800, "Westhill Farms": 2600, "Station Flats": 2600,
    "Riverside Flats": 2500, "Harbour Flats": 2400, "Parkview Flats": 2300, "Pine Houses": 2200,
    "Westhill Cottages": 2000, "Edge Cottages": 2000, "Gate Cottages": 1900, "Mill Row": 1800,
    "Campus Flats": 1700, "Student Housing": 1400, "Westhill Court": 700,
    # newer homes
    "Market Court": 3200, "Harbour View": 3100, "Station Court": 2700, "Lakeview Flats": 2700,
    "Brook Houses": 2400, "Elm Court": 2400, "Forest Lodges": 2300, "Meadow Terraces": 2100,
    "Willow Row": 2000, "Orchard Flats": 1900,
    # for a town of 400
    "Meadow Court": 2000, "Brookside Houses": 2300, "Hillside Houses": 2300, "Millpond Flats": 2200,
    "Railway Flats": 2500, "Birch Houses": 2900, "Dock Lofts": 2700, "Campus Court": 1800,
    "Fern Cottages": 2000, "Dune Houses": 3200,
}
SOCIAL = "Westhill Court"
SOCIAL_FULL_RENT = 2000          # what a flat there really costs: the town pays the difference
FLATS = {"Station Flats", "Riverside Flats", "Harbour Flats", "Parkview Flats", "Shore Flats",
         "Campus Flats", "Student Housing", "Market Lofts", "Market Court", "Harbour View",
         "Station Court", "Lakeview Flats", "Elm Court", "Orchard Flats", "Meadow Court",
         "Millpond Flats", "Railway Flats", "Dock Lofts", "Campus Court"}
LANDLORDS = {"flats": "Fjordby Housing", "houses": "Coast Homes"}
UPKEEP = 0.25                    # share of the rent spent on repairs and upkeep


def is_social(home):
    return getattr(home, "orig_name", home.name) == SOCIAL


class Housing:
    def __init__(self, world):
        self.world = world
        self.arrears = {}         # id(household list) -> weeks behind

    def rent_of(self, home):
        if getattr(home, "rent", None):
            return home.rent                       # (a house someone built: plots.py)
        return RENT.get(getattr(home, "orig_name", home.name), 2200)

    def landlord(self, home):
        """The landlord's place (None for social housing: the town)."""
        if is_social(home):
            return None
        name = LANDLORDS["flats"] if home.orig_name in FLATS else LANDLORDS["houses"]
        return next((p for p in self.world.town.places if p.kind == "housing"
                     and p.orig_name == name), None)

    def households(self):
        seen, out = set(), []
        for l in self.world.lives:
            if l.home.kind != "home" or l.role == "visitor":
                continue
            if id(l.household) not in seen:
                seen.add(id(l.household))
                out.append(l.household)
        return out

    def share(self, life):
        """This person's part of the weekly rent."""
        n = len([m for m in life.household if m.role not in ("visitor", "child")]) or 1
        return self.rent_of(life.home) / n

    def weekly_income(self, life):
        from economy import WAGE, DAILY_INCOME
        if life.role == "worker" and life.job:
            return WAGE.get(life.job.title, 1000) * len(life.job.days) * (2 if life.job.split else 1)
        return DAILY_INCOME.get(life.role, 0) * 7

    def _can_pay(self, members, rent):
        return sum(m.person.money + m.person.savings for m in members) >= rent

    # ---- every Monday ----

    def weekly(self, date):
        w = self.world
        e = w.economy
        for hh in self.households():
            if not hh or w.market.owns(hh[0]):
                continue                              # (owners pay the mortgage instead: market.py)
            home = hh[0].home
            rent = self.rent_of(home)
            lord = self.landlord(home)
            landlord_name = lord.name if lord is not None else "the town"
            let = w.market.rental_of(hh)
            if let is not None:                           # (a private landlord)
                rent = let.rent
                landlord_name = " and ".join(w.everyone[i].person.name for i in let.owners if i in w.everyone)
            payers = [m for m in hh if m.role != "visitor"]
            share = rent / len(payers)
            if not self._can_pay(payers, rent):
                w.religion.charity(payers, rent)            # (their congregation helps out)
            if not self._can_pay(payers, rent):
                w.politics.rent_help(payers, rent)          # (rent support, if the mayor runs it)
            if self._can_pay(payers, rent):
                # Each pays their share; the others help out if one is short
                short = 0.0
                for m in payers:
                    p = m.person
                    paid = min(share, max(0.0, p.money + p.savings))
                    self._take(p, paid, f"Rent for {home.name}", landlord_name)
                    short += share - paid
                for m in payers:
                    if short <= 0:
                        break
                    p = m.person
                    extra = min(short, max(0.0, p.money + p.savings))
                    self._take(p, extra, f"Rent for {home.name} (a flatmate's share)", landlord_name)
                    short -= extra
                self.arrears.pop(id(hh), None)
                if let is not None:
                    w.market.rent_paid(let, rent)
                else:
                    self._paid(home, rent, [m.person.id for m in payers])
            else:
                weeks = self.arrears.get(id(hh), 0) + 1
                self.arrears[id(hh)] = weeks
                for m in payers:
                    m.person.change_mood(-0.08)
                names = " and ".join(m.person.first_name for m in payers)
                lord = self.landlord(home)
                w.log("money", f"{names} couldn't pay the rent for {home.name}", [m.person.id for m in payers],
                      places=[lord] if lord else [])
                if weeks >= 2:
                    self._move_down(hh)
        self._move_around()

    def _take(self, p, amount, what="Payment", where=None):
        if p.money < amount:
            p.save(-min(p.savings, amount - p.money))
        p.spend(amount, what, where)

    def _paid(self, home, rent, ids):
        e = self.world.economy
        lord = self.landlord(home)
        if lord is None:                              # social housing: rent to the town
            hall = e.of(self.world.town.by_kind["townhall"][0])
            if hall is not None:
                hall.book("sales town", rent)
            return
        b = e.of(lord)
        if b is None:
            return
        b.cash += rent * (1 - UPKEEP)
        b.book("sales town", rent, f"Rent: {home.name}")
        b.book("stock", rent * UPKEEP)                # upkeep and repairs
        b.book("customers", 1)

    # ---- moving ----

    def free(self, home):
        """Dwellings free in a building."""
        return home.capacity - sum(1 for hh in self.households() if hh and hh[0].home is home)

    def _move_household(self, hh, home, why):
        w = self.world
        old = hh[0].home
        group = list(hh)
        whole = all(m in group for m in (hh[0].household or []))
        new = []
        for m in group:
            w.life_events._move(m, home, new, split=not whole)
        self.arrears.pop(id(hh), None)
        names = " and ".join(m.person.first_name for m in group)
        w.log("life", f"{names} moved from {old.name} to {home.name} ({why})", [m.person.id for m in group],
              places=[p for p in (self.landlord(old), self.landlord(home)) if p])

    def _move_down(self, hh):
        """Behind with the rent: somewhere cheaper, or social housing."""
        w = self.world
        homes = [h for h in w.town.places if h.kind == "home" and not is_social(h) and h is not hh[0].home]
        money = sum(m.person.money + m.person.savings for m in hh)
        income = sum(self.weekly_income(m) for m in hh)
        cheaper = [h for h in homes if self.free(h) > 0 and self.rent_of(h) < self.rent_of(hh[0].home)
                   and self.rent_of(h) <= income * 0.45 and money >= self.rent_of(h)]
        if cheaper:
            home = max(cheaper, key=lambda h: self.rent_of(h))
            self._move_household(hh, home, "a cheaper home")
            return
        social = next(h for h in w.town.places if is_social(h))
        for m in hh:
            m.person.change_mood(-0.2)
        self._move_household(hh, social, "social housing: they couldn't pay the rent")

    def _move_around(self):
        """Households in social housing move out when they can; households doing
        well may move to a nicer home."""
        w, rng = self.world, self.world.rng
        homes = [h for h in w.town.places if h.kind == "home" and not is_social(h)]
        for hh in self.households():
            if not hh or w.market.owns(hh[0]):
                continue
            home = hh[0].home
            money = sum(m.person.money + m.person.savings for m in hh)
            income = sum(self.weekly_income(m) for m in hh)
            if is_social(home):
                ok = [h for h in homes if self.free(h) > 0 and self.rent_of(h) <= income * 0.4
                      and money >= 8 * self.rent_of(h)]
                if ok and rng.random() < 0.5:
                    h = min(ok, key=lambda h: (self.rent_of(h), h.id))
                    self._move_household(hh, h, "back on their feet")
                    for m in hh:
                        m.person.change_mood(0.15)
            elif rng.random() < (0.08 if any(w.ambitions.wants(m, "nicer_home") for m in hh) else 0.015):
                rent = self.rent_of(home)
                keen = any(w.ambitions.wants(m, "nicer_home") for m in hh)
                nicer = [h for h in homes if self.free(h) > 0 and self.rent_of(h) > rent * 1.15
                         and self.rent_of(h) <= income * (0.35 if keen else 0.3)
                         and money >= (8 if keen else 12) * self.rent_of(h)]
                if nicer:
                    h = rng.choice(sorted(nicer, key=lambda h: h.id))
                    self._move_household(hh, h, "a nicer home")
