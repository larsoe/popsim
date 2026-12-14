"""
garden.py - Plants, Millbrook Garden Centre, watering, harvests and flowers as gifts.

Millbrook Garden Centre (by the Old Mill) sells:

    houseplants   150 kr   indoors, all year
    herbs          60 kr   on the windowsill, all year
    flowers       120 kr   on the balcony or in the garden (spring to autumn)
    vegetables     90 kr   seedlings, for those with a garden (houses, not flats)
    pots and soil, a watering can, garden tools (accessories, bought once)
    a bouquet     220 kr   a gift

Plant lovers (people who like nature and gardening) keep more plants and go to
the garden centre now and then; anyone may buy flowers for a partner or a
birthday party.

Plants need water every few days (outdoor plants get the rain). People water
them when they are at home; plants left too long (away on the weekend boat,
too busy, too low) wilt and die. Gardening (the hobby) keeps them thriving.
Vegetables give a harvest every week in summer and autumn: meals for the
fridge. Outdoor plants are cleared away when winter comes.
"""

from gametime import TICKS_PER_DAY

H = TICKS_PER_DAY // 24
PLANTS = {   # kind: (price, outdoor, needs a garden)
    "houseplant": (150, False, False),
    "herbs": (60, False, False),
    "flowers": (120, True, False),
    "vegetables": (90, True, True),
}
ACCESSORIES = {"pots and soil": 180, "a watering can": 120, "garden tools": 400}
BOUQUET = 220
DRY_DAYS = 3                  # days a plant manages without water
NAMES = {"houseplant": ("houseplant", "houseplants"), "herbs": ("pot of herbs", "pots of herbs"),
         "flowers": ("flower pot", "flower pots"), "vegetables": ("vegetable bed", "vegetable beds")}


def has_garden(home):
    from housing import FLATS, SOCIAL
    return home.kind == "home" and home.orig_name not in FLATS and home.orig_name != SOCIAL


class Garden:
    def __init__(self, world):
        self.world = world
        rng = world.rng
        self.last_rain = -99
        for l in world.lives:
            self.setup(l)

    def setup(self, l):
        w, rng = self.world, self.world.rng
        p = l.person
        act = self.activity()
        o = p.opinions.get(act.id, 0.0) if act else 0.0
        l.green = max(0.0, min(1.0, 0.25 + 0.4 * p.interest("Nature") + 0.5 * o + rng.gauss(0, 0.15)))
        l.plants = {}
        l.watered = w.now.total_days if w.now else 0
        l.garden_kit = set()
        if l.role == "visitor":
            return
        n = int(l.green * 8 * rng.random())
        for _ in range(n):
            kind = rng.choice(["houseplant", "houseplant", "herbs"] +
                              (["flowers", "vegetables"] if has_garden(l.home) else ["flowers"]))
            l.plants.setdefault(kind, []).append(rng.uniform(0.6, 1.0))

    def activity(self):
        return next((a for a in self.world.catalog.by_kind["activity"] if a.title == "Gardening"), None)

    @staticmethod
    def count(l):
        return sum(len(v) for v in l.plants.values())

    def describe(self, l):
        if not l.plants:
            return None
        parts = []
        for kind, hs in sorted(l.plants.items()):
            if hs:
                one, many = NAMES[kind]
                parts.append(f"{len(hs)} {one if len(hs) == 1 else many}")
        worst = min(h for hs in l.plants.values() for h in hs) if self.count(l) else 1
        state = "thriving" if worst > 0.8 else "a bit dry" if worst > 0.45 else "wilting"
        return "Plants: " + ", ".join(parts) + f" ({state})"

    # ---- every hour: watering ----

    def tick(self):
        w, rng = self.world, self.world.rng
        tod = w.now.tick_of_day
        if tod % 6 or not (7 * H <= tod <= 21 * H):
            return
        today = w.now.total_days
        if w.weather is not None and w.weather.wet:
            self.last_rain = today
        for l in w.lives:
            if not l.plants or l.loc is not l.home or l.watered >= today:
                continue
            b = l.activity
            if b is not None and b.kind == "sleep":
                continue
            # the keen water every day; others when they remember (less when low)
            chance = 0.15 + 0.5 * l.green + 0.2 * l.person.mood
            if today - l.watered >= DRY_DAYS - 1:
                chance += 0.4
            if rng.random() < chance:
                l.watered = today
                for kind, hs in l.plants.items():
                    l.plants[kind] = [min(1.0, h + 0.1) for h in hs]

    # ---- every day: thirst, winter, harvest ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for l in list(w.everyone.values()):
            if getattr(l, "gone", False) or not getattr(l, "plants", None):
                continue
            dry = today - l.watered
            rained = today - self.last_rain <= 1
            dead = []
            for kind, hs in l.plants.items():
                outdoor = PLANTS[kind][1]
                if date.season == "Winter" and outdoor:
                    if date.day == 1 and hs:
                        w.diary(l, f"Cleared away the {NAMES[kind][1]} for the winter") if l in w.lives else None
                        l.plants[kind] = []
                    continue
                if dry > DRY_DAYS and not (outdoor and rained):
                    hs[:] = [h - 0.3 for h in hs]
                for h in [h for h in hs if h <= 0]:
                    hs.remove(h)
                    dead.append(kind)
            if dead:
                kinds = sorted(set(dead))
                what = " and ".join(NAMES[k][1] if dead.count(k) > 1 else NAMES[k][0] for k in kinds)
                why = "while they were away" if l.away is not None else "nobody watered them"
                w.log("garden", f"{l.person.name}'s {what} died ({why})", [l.person.id])
                l.person.change_mood(-0.03 * (1 + l.green))
            # Harvest: vegetables, every Monday in summer and autumn
            veg = [h for h in l.plants.get("vegetables", []) if h > 0.4]
            if veg and date.weekday_index == 0 and date.season in ("Summer", "Fall") and l in w.lives:
                n = len(veg) + (1 if "garden tools" in l.garden_kit else 0)
                food = w.food
                room = int(food.capacity(l) - food.fridge(l))
                got = max(0, min(n * 2, room))
                if got:
                    l.food += got
                    w.diary(l, f"Harvested vegetables from the garden ({got} meals)")
                    w.log("garden", f"{l.person.name} harvested vegetables from the garden at "
                          f"{l.home.name}", [l.person.id])
                    w.stats["harvests"] += 1

    # ---- tending and shopping ----

    def tended(self, l):
        """Gardening (the hobby) at home: everything watered and growing."""
        l.watered = self.world.now.total_days
        for kind, hs in l.plants.items():
            l.plants[kind] = [min(1.0, h + 0.3) for h in hs]
        l.green = min(1.0, l.green + 0.01)

    def shop(self, l, place):
        """A visit to the garden centre: plants, perhaps accessories, perhaps flowers for someone."""
        w, rng = self.world, self.world.rng
        p = l.person
        season = w.now.season
        bought = []
        budget = max(0.0, p.money - 1500) * 0.15 * (0.5 + l.green)
        want = []
        if self.count(l) < 4 + 8 * l.green:
            want.append("houseplant")
            want.append("herbs")
            if season != "Winter":
                want.append("flowers")
                if has_garden(l.home) and season in ("Spring", "Summer"):
                    want += ["vegetables", "vegetables"]
        rng.shuffle(want)
        for kind in want[:1 + int(2 * l.green)]:
            price = PLANTS[kind][0]
            if price > budget or kind == "vegetables" and season == "Fall":
                continue
            if not w.economy.sale(place, price, p, what=f"{NAMES[kind][0].capitalize()}: {p.name}"):
                continue
            p.spend(price, f"A {NAMES[kind][0]}", place.name)
            l.plants.setdefault(kind, []).append(1.0)
            budget -= price
            bought.append(f"a {NAMES[kind][0]}")
        for item, price in ACCESSORIES.items():
            if item not in l.garden_kit and self.count(l) >= 3 and price <= budget and rng.random() < 0.4:
                if w.economy.sale(place, price, p, what=f"{item.capitalize()}: {p.name}"):
                    p.spend(price, item.capitalize(), place.name)
                    l.garden_kit.add(item)
                    budget -= price
                    bought.append(item)
        # Flowers for someone
        partner = w.social.partner_of(l)
        dating = [w.by_id[pid] for pid, r in p.relations.items() if r.role == "dating" and pid in w.by_id]
        to = partner or (dating[0] if dating else None)
        if to is not None and p.money > 1500 and rng.random() < 0.15:
            if w.economy.sale(place, BOUQUET, p, what=f"A bouquet: {p.name}"):
                p.spend(BOUQUET, f"Flowers for {to.person.first_name}", place.name)
                p.rel(to.person).nudge(0.03)
                to.person.rel(p).nudge(0.06)
                to.person.change_mood(0.05)
                bought.append(f"flowers for {to.person.first_name}")
                w.log("garden", f"{p.name} bought flowers for {to.person.name}", [p.id, to.person.id])
        if bought:
            w.diary(l, f"At {place.name}: bought " + ", ".join(bought))
            w.stats["garden centre buys"] += 1

    def party_gift(self, guest, host):
        """Flowers for the host of a birthday party (bought on the way, if the garden centre is open)."""
        w, rng = self.world, self.world.rng
        p = guest.person
        gc = w.town.by_kind["garden"][0]
        if host is guest or gc.closed or not gc.is_open(w.now) or p.money < 1500 or \
                rng.random() > 0.25 + 0.3 * guest.green:
            return
        if w.economy.sale(gc, BOUQUET, p, what=f"A bouquet: {p.name}"):
            p.spend(BOUQUET, f"Flowers for {host.person.first_name}'s birthday", gc.name)
            host.person.rel(p).nudge(0.04)
            w.diary(guest, f"Brought flowers for {host.person.first_name}")
