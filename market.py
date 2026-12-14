"""
market.py - Owning, buying and selling houses.

Flats are rented (Fjordby Housing); houses can be owned. Some houses start
owned by the household living there (most with a mortgage); the rest are let
by Coast Homes, which sells empty ones now and then.

Selling: a house for sale is listed in the next Monday paper (with the price
and the viewing), there is a viewing at the house on the Saturday after, and on
Sunday evening it goes to the highest bid. No bids: the price comes down and
it is listed again.

Who sells: owners who move away or move out (a break-up, moving in with a
partner), owners who fall two payments behind with the mortgage (the bank
makes them sell), and owners who want something bigger. Who buys: renters
(and owners who have sold) who can pay the 15% deposit and whose mortgage
would cost no more than about 40% of their income; those who want a nicer
home, couples and the well-off are keenest.

Owners pay no rent: they pay the mortgage every 4 weeks (5% a year), and
when they sell, the bank is paid first and the rest is theirs.
"""

from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY, DAYS_PER_SEASON, DAYS_PER_YEAR

H = TICKS_PER_DAY // 24
PRICE_WEEKS = 120             # a house costs about 120 weeks' rent
DEPOSIT = 0.15
RATE = 0.05                   # a year
PAYMENT_WEEKS = 3.2           # every 4 weeks a mortgage costs about 3.2 weeks' rent
VIEWING = (11 * H, 12 * H)


@dataclass(eq=False)
class Owned:
    place: object
    owners: list              # person ids
    mortgage: float = 0.0     # left to pay
    payment: float = 0.0      # every 4 weeks
    due: int = 0              # day of the next payment
    missed: int = 0
    bought: int = 0           # day
    price: float = 0.0


@dataclass(eq=False)
class Listing:
    place: object
    owned: object             # Owned, or None (Coast Homes selling an empty house)
    price: float
    listed: int               # day
    viewing: int = None       # day (a Saturday)
    sale: int = None          # day (the Sunday)
    why: str = ""
    viewers: set = field(default_factory=set)
    bids: dict = field(default_factory=dict)   # person id -> kr
    in_paper: bool = False
    rounds: int = 0


def kr(v):
    return f"{v:,.0f}".replace(",", " ") + " kr"


class Market:
    def __init__(self, world):
        self.world = world
        self.owned = []
        self.listings = []
        self.sold = []                       # (day, place name, price, buyer ids, seller text)
        rng = world.rng
        today = world.now.total_days
        from housing import FLATS, SOCIAL
        for hh in world.housing.households():
            home = hh[0].home
            if home.orig_name in FLATS or home.orig_name == SOCIAL or home.kind != "home":
                continue
            adults = [m for m in hh if m.role != "visitor"]
            money = sum(m.person.money + m.person.savings for m in adults)
            age = max(m.person.age(world.now) for m in adults)
            if rng.random() < 0.25 + 0.3 * (age > 40) + 0.2 * (money > 60000):
                price = self.value(home)
                left = price * (0.85 if age < 35 else 0.0 if age > 55 and rng.random() < 0.5
                                else rng.uniform(0.05, 0.8))
                o = Owned(home, [m.person.id for m in adults], mortgage=round(left),
                          payment=self.payment(home) if left > 0 else 0.0,
                          due=today + rng.randint(1, 28), bought=today - rng.randint(100, 2000), price=price)
                self.owned.append(o)

    # ---- facts ----

    def value(self, home):
        return round(self.world.housing.rent_of(home) * PRICE_WEEKS, -3)

    def payment(self, home):
        return round(self.world.housing.rent_of(home) * PAYMENT_WEEKS, -1)

    def owner_of(self, life):
        """The Owned record for the home this person lives in and owns (or None)."""
        for o in self.owned:
            if o.place is life.home and any(m.person.id in o.owners for m in life.household or [life]):
                return o
        return None

    def owns(self, life):
        return self.owner_of(life) is not None

    def owned_in(self, place):
        return [o for o in self.owned if o.place is place]

    def listing_of(self, place):
        return [x for x in self.listings if x.place is place]

    def describe(self, life):
        o = self.owner_of(life)
        if o is None:
            return None
        if o.mortgage > 0:
            return f"Owns their home (mortgage {kr(o.mortgage)}, {kr(o.payment)} every 4 weeks)"
        return "Owns their home (no mortgage)"

    # ---- listing ----

    def list(self, place, owned, why, price=None):
        w = self.world
        today = w.now.total_days
        if any(x.owned is owned and x.place is place for x in self.listings) and owned is not None:
            return None
        price = price or self.value(place) * w.rng.uniform(0.95, 1.08)
        # in the next Monday paper, viewing on the Saturday after, sold on the Sunday
        monday = today + (7 - w.now.weekday_index) % 7 or 7
        x = Listing(place, owned, round(price, -3), today, viewing=monday + 5, sale=monday + 6, why=why)
        self.listings.append(x)
        seller = self.seller_text(x)
        verb = "are" if " and " in seller else "is"
        w.log("homes", f"{seller} {verb} selling a house in {place.name} ({why}): asking {kr(x.price)}; "
              f"viewing on Saturday", self._ids(x), places=[place])
        return x

    def seller_text(self, x):
        w = self.world
        if x.owned is None:
            return "Coast Homes"
        names = [w.everyone[i].person.name for i in x.owned.owners if i in w.everyone]
        return " and ".join(names) or "The bank"

    def _ids(self, x):
        return list(x.owned.owners) if x.owned is not None else []

    # ---- every day ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        hh_of = {}
        for hh in w.housing.households():
            for m in hh:
                hh_of[m.person.id] = hh
        for o in list(self.owned):
            living = [pid for pid in o.owners if pid in w.by_id and w.by_id[pid].home is o.place]
            if not living and not any(x.owned is o for x in self.listings):
                gone = all(pid not in w.by_id for pid in o.owners)
                self.list(o.place, o, "the owners moved away" if gone else "the owners moved out")
                continue
            # The mortgage, every 4 weeks
            if o.mortgage > 0 and o.due <= today and living:
                payers = [w.by_id[pid] for pid in living]
                pay = min(o.payment, o.mortgage * (1 + RATE * DAYS_PER_SEASON / DAYS_PER_YEAR))
                if sum(m.person.money + m.person.savings for m in payers) >= pay:
                    for m in payers:
                        w.housing._take(m.person, pay / len(payers), f"Mortgage for {o.place.name}",
                                        w.economy.bank.name)
                    interest = o.mortgage * RATE * DAYS_PER_SEASON / DAYS_PER_YEAR
                    o.mortgage = max(0.0, o.mortgage + interest - pay)
                    bank = w.economy.bank
                    bank.cash += pay
                    bank.book("repayments", pay, f"Mortgage: {o.place.name}")
                    o.missed = 0
                    if o.mortgage <= 0:
                        o.payment = 0.0
                        w.log("homes", " and ".join(m.person.name for m in payers)
                              + f" have paid off the mortgage on their house in {o.place.name}",
                              [m.person.id for m in payers])
                else:
                    o.missed += 1
                    for m in payers:
                        m.person.change_mood(-0.15)
                    w.log("money", " and ".join(m.person.first_name for m in payers)
                          + " couldn't pay the mortgage", [m.person.id for m in payers])
                    if o.missed >= 2:
                        self.list(o.place, o, "the bank made them sell", price=self.value(o.place) * 0.92)
                o.due = today + DAYS_PER_SEASON
        # Coast Homes sells an empty house now and then
        if date.weekday_index == 1:
            from housing import FLATS, SOCIAL
            for place in w.town.places:
                if place.kind != "home" or place.orig_name in FLATS or place.orig_name == SOCIAL:
                    continue
                empty = w.housing.free(place) - sum(1 for x in self.listings if x.place is place and x.owned is None)
                if empty > 0 and rng.random() < 0.08:
                    self.list(place, None, "an empty house")
            # Owners who want something bigger
            for o in list(self.owned):
                living = [w.by_id[pid] for pid in o.owners if pid in w.by_id]
                if not living or any(x.owned is o for x in self.listings):
                    continue
                keen = any(w.ambitions.wants(m, "nicer_home") for m in living)
                money = sum(m.person.money + m.person.savings for m in living)
                if keen and money > 0.3 * self.value(o.place) and rng.random() < 0.15:
                    self.list(o.place, o, "they want something bigger")
        # Viewings and sales
        for x in list(self.listings):
            if today == x.viewing - 1:
                self._invite_viewers(x)
            if today >= x.sale:
                self._sell(x)

    # ---- viewings and bids ----

    def can_buy(self, l, x):
        """Could this household buy it? Returns the most they could bid, or 0."""
        w = self.world
        hh = [m for m in (l.household or [l]) if m.role != "visitor"]
        if x.owned is not None and any(m.person.id in x.owned.owners for m in hh):
            return 0
        if self.owner_of(l) is not None:
            return 0                         # (owners sell first)
        money = sum(m.person.money + m.person.savings for m in hh)
        income4 = sum(w.housing.weekly_income(m) for m in hh) * 4
        max_loan = income4 * 0.4 / (PAYMENT_WEEKS / (PRICE_WEEKS * (1 - DEPOSIT)))
        best = min(money / DEPOSIT, money - 5000 + max_loan)
        return best if best >= x.price * 0.9 else 0

    def interested(self, l, x):
        w = self.world
        if l.role == "visitor" or l.person.age(w.now) < 22:
            return False
        if not self.can_buy(l, x):
            return False
        rng = w.rng
        keen = 0.15
        if w.ambitions.wants(l, "nicer_home"):
            keen += 0.35
        if w.social.partner_of(l) is not None:
            keen += 0.15
        if w.housing.rent_of(l.home) >= w.housing.rent_of(x.place) * 0.8:
            keen += 0.1
        return rng.random() < keen

    def _invite_viewers(self, x):
        """Households that read the listing and want to see it (a block for the planner)."""
        w = self.world
        seen = set()
        for l in sorted(w.lives, key=lambda l: l.person.id):
            key = id(l.household)
            if key in seen:
                continue
            seen.add(key)
            if self.interested(l, x):
                x.viewers.add(l.person.id)

    def viewing_today(self, life, date):
        for x in self.listings:
            if x.viewing == date.total_days and life.person.id in x.viewers:
                return x
        return None

    def at_viewing(self, l, place):
        """At the viewing: a bid (if they still like it)."""
        w, rng = self.world, self.world.rng
        for x in self.listings:
            if x.place is place and x.viewing == w.now.total_days and l.person.id in x.viewers:
                top = self.can_buy(l, x)
                if top and rng.random() < 0.75:
                    bid = round(min(top, x.price * rng.uniform(0.94, 1.12)), -3)
                    x.bids[l.person.id] = bid
                    w.diary(l, f"Went to the viewing in {place.name} and bid {kr(bid)}")
                else:
                    w.diary(l, f"Went to the viewing in {place.name} (not for us)")

    def _sell(self, x):
        w = self.world
        today = w.now.total_days
        bids = sorted(((v, pid) for pid, v in x.bids.items() if pid in w.by_id), reverse=True)
        for bid, pid in bids:
            buyer = w.by_id[pid]
            if self._complete(x, buyer, bid):
                return
        # No sale: cheaper, and listed again
        self.listings.remove(x)
        x.rounds += 1
        if x.rounds >= 4 and x.owned is None:
            return                            # Coast Homes keeps letting it
        nx = self.list(x.place, x.owned, x.why, price=x.price * 0.92)
        if nx is not None:
            nx.rounds = x.rounds

    def _complete(self, x, buyer, price):
        w = self.world
        e = w.economy
        hh = [m for m in (buyer.household or [buyer]) if m.role != "visitor"]
        money = sum(m.person.money + m.person.savings for m in hh)
        spare = money - 3000
        if spare < price * DEPOSIT:
            return False
        deposit = price if spare >= price else max(price * DEPOSIT, min(spare * 0.6, price))
        loan = price - deposit
        # The sellers move out first (Coast Homes' empty house: nothing to do)
        place = x.place
        seller_ids = list(x.owned.owners) if x.owned is not None else []
        sellers_here = [w.by_id[pid] for pid in seller_ids if pid in w.by_id and w.by_id[pid].home is place]
        if sellers_here:
            if not self._rehouse(sellers_here):
                return False
        elif w.housing.free(place) <= 0:
            return False
        # Money: the buyers pay the deposit, the bank lends the rest
        for m in hh:
            share = deposit / len(hh)
            w.housing._take(m.person, share, f"Deposit for a house in {place.name}", place.name)
        bank = e.bank
        bank.cash -= loan
        bank.book("lent", loan, f"Mortgage to {buyer.person.name}", buyer.person.name)
        # The sellers get the price (the bank is paid off first)
        if x.owned is not None:
            o = x.owned
            payoff = o.mortgage
            bank.cash += payoff
            bank.book("repayments", payoff, f"Mortgage paid off: {place.name}")
            sellers = [w.everyone[pid] for pid in seller_ids if pid in w.everyone]
            net = price - payoff
            for s in sellers:
                if s in w.lives:
                    s.person.receive(price / len(sellers), f"Sold the house in {place.name}", None, kind="income")
                    if payoff:
                        s.person.spend(payoff / len(sellers), "Paid off the mortgage", bank.name, kind="loan")
            self.owned.remove(o)
        else:
            lord = w.housing.landlord(place)
            b = e.of(lord) if lord else None
            if b is not None:
                b.cash += price
                b.book("sales town", price, f"Sold a house in {place.name}", buyer.person.name)
        # The buyers move in
        from housing import is_social
        if buyer.home is not place:
            w.housing._move_household(hh, place, "bought a house")
        self.owned.append(Owned(place, [m.person.id for m in hh], mortgage=round(loan),
                                payment=self.payment(place) if loan > 0 else 0.0,
                                due=w.now.total_days + DAYS_PER_SEASON, bought=w.now.total_days, price=price))
        self.listings.remove(x)
        for m in hh:
            m.person.change_mood(0.25)
        names = " and ".join(m.person.name for m in hh)
        self.sold.append((w.now.total_days, place.name, price, [m.person.id for m in hh], self.seller_text(x)))
        w.log("homes", f"{names} bought a house in {place.name} for {kr(price)} "
              f"({len(x.bids)} bid{'s' if len(x.bids) != 1 else ''})", [m.person.id for m in hh] + seller_ids,
              places=[place])
        w.stats["houses sold"] += 1
        return True

    def _rehouse(self, sellers):
        """The sellers need somewhere to live: a rented home."""
        w = self.world
        hh = sellers[0].household or sellers
        from housing import is_social
        homes = [h for h in w.town.places if h.kind == "home" and not is_social(h) and h is not sellers[0].home
                 and w.housing.free(h) > 0]
        if not homes:
            return False
        money = sum(m.person.money + m.person.savings for m in hh)
        home = max(homes, key=lambda h: (w.housing.rent_of(h) <= money / 20, -abs(w.housing.rent_of(h) - 2500), h.id))
        w.housing._move_household(list(hh), home, "sold their house")
        return True
