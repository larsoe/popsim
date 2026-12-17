"""
pets.py - Dogs, cats and goldfish.

Some households start with a pet; animal lovers and lonely people want one
more. Puppies and kittens come from litters (owners give them to friends who
want a pet and are allowed one); goldfish come from Paws & Fins, the pet shop
at Lakeside, which also sells pet food and accessories.

Care: owners buy pet food at the pet shop when it runs low (the Money page
shows it). Pets fall ill now and then and need the Fjord Vet Clinic (weekdays);
a pet left ill, or hungry for long, gets weaker and may die, and badly
neglected pets are given to someone else.

Dogs are walked twice a day in the owner's park (a small brown dot beside them
on the map); dog owners who meet in the park get on better. Dogs aren't
allowed in the flats (Fjordby Housing's rule): a dog owner who moves into a
flat has to find the dog a new home.

Pets cheer people up and make loneliness hurt less; losing one is sad. When
the whole household is away (the weekend boat, an away game), a friend feeds
the pets.
"""

from dataclasses import dataclass

from gametime import TICKS_PER_DAY, DAYS_PER_YEAR

H = TICKS_PER_DAY // 24
FOOD = {"dog": 25, "cat": 15, "goldfish": 2}            # kr a day
LIFESPAN = {"dog": 12, "cat": 15, "goldfish": 4}         # years
GOLDFISH = 150
BOWL = 220
ACCESSORIES = {"dog": ("a lead and a basket", 450), "cat": ("a scratching post", 300), "goldfish": ("a bowl", BOWL)}
VET = (600, 1500)
NAMES = {
    "dog": ["Rex", "Bella", "Luna", "Max", "Tassen", "Buster", "Molly", "Charlie", "Nala", "Fido", "Balder",
            "Kira", "Rocky", "Saga", "Tyson", "Frøya", "Bamse", "Leia", "Odin", "Pippi"],
    "cat": ["Pus", "Misty", "Felix", "Simba", "Luna", "Tiger", "Mons", "Nusse", "Loki", "Kitty", "Garfield",
            "Mio", "Sotis", "Pelle", "Lotta", "Nemi", "Silke", "Snorre"],
    "goldfish": ["Nemo", "Goldie", "Bubbles", "Finn", "Glimt", "Sushi", "Plopp", "Dory", "Wanda", "Sprell"],
}
WORD = {"dog": ("dog", "puppy", "puppies"), "cat": ("cat", "kitten", "kittens"), "goldfish": ("goldfish", "", "")}


@dataclass(eq=False)
class Pet:
    name: str
    kind: str
    born: int                 # day
    owner: int                # person id
    female: bool = False
    health: float = 1.0       # 0 .. 1
    hungry_days: int = 0
    ill_since: int = None
    last_litter: int = -999

    def age(self, today):
        return (today - self.born) / DAYS_PER_YEAR


def dogs_allowed(home):
    from housing import FLATS
    return home.kind != "home" or home.orig_name not in FLATS


class Pets:
    def __init__(self, world):
        self.world = world
        self.pets = []
        self.rota = {}            # (household key, day) -> today's dog walks
        rng = world.rng
        today = world.now.total_days
        done = set()
        for l in sorted(world.lives, key=lambda l: l.person.id):
            self._love(l)
            if l.role == "visitor" or l.person.id in done:
                continue
            for m in l.household or [l]:
                done.add(m.person.id)
            r = rng.random()
            kind = ("dog" if r < 0.13 and dogs_allowed(l.home) else "cat" if r < 0.30
                    else "goldfish" if r < 0.38 else None)
            if kind:
                self.adopt(l, kind, born=today - int(rng.uniform(0.3, 0.7 * LIFESPAN[kind]) * DAYS_PER_YEAR),
                           quiet=True)

    def _love(self, l):
        p = l.person
        rng = self.world.rng
        l.pet_love = max(0.0, min(1.0, 0.2 + 0.4 * p.agreeableness + 0.3 * p.interest("Nature")
                                  + rng.gauss(0, 0.2)))

    # ---- who has what ----

    def of(self, l):
        """The household's pets."""
        ids = {m.person.id for m in (l.household or [l])}
        return [pt for pt in self.pets if pt.owner in ids]

    def dogs(self, l):
        return [pt for pt in self.of(l) if pt.kind == "dog"]

    def adults(self, l):
        """The household's grown-ups in town (who share the pets)."""
        return [m for m in (l.household or [l]) if m.role not in ("visitor", "child")
                and not getattr(m, "gone", False)]

    def food(self, l):
        """Days of pet food in the home (the household's shared stock)."""
        return sum(getattr(m, "pet_food", 0) for m in (l.household or [l]))

    def _rota(self, l, date):
        """Today's dog walks for the household: [(start, end, person id)], decided once a day.
        Whoever has done fewest walks lately (fond people count theirs a little less) and is
        free at that hour takes it."""
        hh = self.adults(l)
        if not hh:
            return []
        key = (min(m.person.id for m in hh), date.total_days)
        if key in self.rota:
            return self.rota[key]
        rng = self.world.rng
        done = {m.person.id: len(self.walked_days(m, date.total_days)) / (0.6 + getattr(m, "pet_love", 0.5))
                for m in hh}
        out = []
        for h in (rng.choice((6.5, 7, 7.5)), rng.choice((18, 19, 20.5))):
            s = int(h * H)
            free = [m for m in hh if m in self.world.lives and self._free(m, s, date)] or \
                   [m for m in hh if m in self.world.lives]
            if not free:
                continue
            m = min(free, key=lambda m: (done[m.person.id], m.person.id))
            done[m.person.id] += 1
            out.append((s, s + 3, m.person.id))
        self.rota[key] = out
        return out

    @staticmethod
    def _free(m, s, date):
        j = m.job
        if j is None or date.weekday_index not in j.days:
            return True
        return not (j.start - 6 <= s < j.end)

    def walked_days(self, m, today):
        """The days in the last two weeks this person walked the dog."""
        return [d for d in getattr(m, "walks", []) if today - d < 14]

    def walked(self, l):
        today = self.world.now.total_days
        l.walks = self.walked_days(l, today) + [today]

    def adopt(self, l, kind, born=None, quiet=False, how=""):
        w, rng = self.world, self.world.rng
        today = w.now.total_days
        taken = {pt.name for pt in self.of(l)}
        name = rng.choice([n for n in NAMES[kind] if n not in taken] or NAMES[kind])
        pet = Pet(name, kind, born if born is not None else today, l.person.id, female=rng.random() < 0.5)
        self.pets.append(pet)
        l.pet_food = max(getattr(l, "pet_food", 0), 10)
        if not quiet:
            what = WORD[kind][0] if kind == "goldfish" or born is None or today - pet.born > 60 else WORD[kind][1]
            w.log("pets", f"{l.person.name} has a new {what}, {name}{how}", [l.person.id])
            l.person.change_mood(0.12)
        return pet

    def describe(self, l):
        pts = self.of(l)
        if not pts:
            return None
        today = self.world.now.total_days
        bits = []
        for pt in pts:
            age = pt.age(today)
            a = f"{age:.0f} years" if age >= 1 else "young"
            state = " - ill" if pt.ill_since is not None else " - hungry" if pt.hungry_days else ""
            bits.append(f"{pt.name} ({pt.kind}, {a}{state})")
        food = self.food(l)
        out = "Pets: " + ", ".join(bits) + f"; food for {food:.0f} days"
        hh = self.adults(l)
        if self.dogs(l) and len(hh) > 1:
            today = self.world.now.total_days
            out += " · walks (2 weeks): " + ", ".join(f"{m.person.first_name} {len(self.walked_days(m, today))}"
                                                      for m in hh)
        return out

    def short(self, l):
        """For the People page: 'dog Rex, cat Pus'."""
        return ", ".join(f"{pt.kind} {pt.name}" for pt in self.of(l))

    def share(self, l, cost, what, place):
        """The other adults pay the one who paid their share of a pet bill."""
        hh = [m for m in self.adults(l) if m is not l]
        if not hh:
            return
        part = cost / (len(hh) + 1)
        for m in hh:
            q = m.person
            if q.money + q.savings < part:
                continue
            if q.money < part:
                q.save(-(part - q.money))
            q.spend(part, f"Share of {what} (paid by {l.person.first_name})", place.name, kind="pets")
            l.person.receive(part, f"{q.first_name}'s share of {what}", place.name, kind="pets")

    # ---- for the planner ----

    def walks(self, life, date):
        """Dog walks today: [(start, end, park)]."""
        if life.role == "visitor" or not self.dogs(life):
            return []
        park = life.favourite["park"]
        return [(s, e, park) for s, e, who in self._rota(life, date) if who == life.person.id]

    def needs_shop(self, life):
        return self.of(life) and self.food(life) < 4 and life.role != "visitor"

    def needs_vet(self, life):
        """Someone in the household takes a sick pet (whoever plans it first; not twice)."""
        if life.role == "visitor":
            return False
        return any(pt.ill_since is not None for pt in self.of(life))

    def wants_goldfish(self, life):
        return life.role != "visitor" and not self.of(life) and getattr(life, "pet_love", 0) > 0.5

    # ---- visits ----

    def at_pet_shop(self, l, place):
        w, rng = self.world, self.world.rng
        p = l.person
        pts = self.of(l)
        bought = []
        if pts and self.food(l) < 8:
            per_day = sum(FOOD[pt.kind] for pt in pts)
            days = 14
            cost = per_day * days
            if p.money > cost + 300 and w.economy.sale(place, cost, p, what=f"Pet food: {p.name}"):
                p.spend(cost, f"Pet food ({days} days)", place.name)
                l.pet_food = getattr(l, "pet_food", 0) + days
                self.share(l, cost, "the pet food", place)
                bought.append("pet food")
            for pt in pts:
                item, price = ACCESSORIES[pt.kind]
                key = f"pet:{pt.kind}"
                if key not in l.garden_kit and p.money > price + 1000 and rng.random() < 0.3:
                    if w.economy.sale(place, price, p, what=f"{item}: {p.name}"):
                        p.spend(price, item.capitalize(), place.name)
                        l.garden_kit.add(key)
                        bought.append(item)
        elif self.wants_goldfish(l) and p.money > GOLDFISH + BOWL + 1000 and rng.random() < 0.6:
            if w.economy.sale(place, GOLDFISH + BOWL, p, what=f"A goldfish and a bowl: {p.name}"):
                p.spend(GOLDFISH + BOWL, "A goldfish and a bowl", place.name)
                self.adopt(l, "goldfish", how=" from Paws & Fins")
                bought.append("a goldfish")
        if bought:
            w.diary(l, f"At {place.name}: " + ", ".join(bought))

    def at_vet(self, l, place):
        w, rng = self.world, self.world.rng
        p = l.person
        for pt in self.of(l):
            if pt.ill_since is None:
                continue
            cost = rng.randint(*VET) if pt.kind != "goldfish" else 200
            if p.money + p.savings < cost:
                w.diary(l, f"Couldn't afford the vet for {pt.name}")
                continue
            if p.money < cost:
                p.save(-(cost - p.money))
            w.economy.sale(place, cost, p, what=f"Treatment for {pt.name}: {p.name}", stock=False)
            p.spend(cost, f"The vet for {pt.name}", place.name)
            self.share(l, cost, f"the vet for {pt.name}", place)
            pt.ill_since = None
            pt.health = min(1.0, pt.health + 0.6)
            w.diary(l, f"Took {pt.name} to the vet ({cost} kr): back to health")

    # ---- every day ----

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        for pt in list(self.pets):
            owner = w.everyone.get(pt.owner)
            if owner is None or getattr(owner, "gone", False):
                self._rehome(pt, None, "their owner moved away")
                continue
            hh = owner.household or [owner]
            home_here = [m for m in hh if m in w.lives]
            # Fed? (the household's pet food; or a friend if everyone is away)
            keeper = owner if owner in w.lives else (home_here[0] if home_here else None)
            if keeper is None:
                friend = self._friend(owner)
                if friend is not None:
                    pt.hungry_days = 0
                    friend.person.rel(owner.person).nudge(0.02)
                    owner.person.rel(friend.person).nudge(0.04)
                    w.diary(friend, f"Fed {owner.person.first_name}'s {pt.kind} {pt.name}")
                else:
                    pt.hungry_days += 1
            elif self.food(owner) >= 1:
                src = max(hh, key=lambda m: (getattr(m, "pet_food", 0), -m.person.id))
                src.pet_food -= 1 if pt.kind != "goldfish" else 0.1
                pt.hungry_days = 0
            else:
                pt.hungry_days += 1
            if pt.hungry_days:
                pt.health -= 0.08 * pt.hungry_days
            # Illness and age
            age = pt.age(today)
            if pt.ill_since is None and rng.random() < (0.004 if pt.kind != "goldfish" else 0.002) * (1 + age / LIFESPAN[pt.kind]):
                pt.ill_since = today
                if owner in w.lives:
                    w.diary(owner, f"{pt.name} is ill")
            if pt.ill_since is not None and today - pt.ill_since > 3:
                pt.health -= 0.08
            if pt.ill_since is None and not pt.hungry_days:
                pt.health = min(1.0, pt.health + 0.05)
            old = age > LIFESPAN[pt.kind] * rng.uniform(0.75, 1.1)
            if pt.health <= 0 or (old and rng.random() < 0.01):
                self._dies(pt, owner, "of old age" if old and pt.health > 0 else "")
                continue
            # Badly neglected: given to someone who'll look after it
            if pt.hungry_days >= 5 and pt.health < 0.4 and owner in w.lives:
                self._rehome(pt, owner, "they couldn't look after it")
                continue
            # No dogs in the flats
            if pt.kind == "dog" and not dogs_allowed(owner.home):
                self._rehome(pt, owner, "no dogs are allowed in the flats")
                continue
            # Litters
            if pt.female and pt.kind != "goldfish" and 1 <= age <= 8 and today - pt.last_litter > 200 \
                    and rng.random() < 0.0008:
                self._litter(pt, owner)
        # Doing all the dog walks: a grumble now and then (Sundays)
        if date.weekday_index == 6:
            self._grumbles(today)
        self.rota = {k: v for k, v in self.rota.items() if k[1] >= today - 1}
        # Pets cheer people up
        for l in w.lives:
            pts = [pt for pt in self.of(l) if pt.kind != "goldfish"]
            if pts:
                l.person.change_mood(0.01 * min(2, len(pts)))

    def _grumbles(self, today):
        w = self.world
        seen = set()
        for l in w.lives:
            hh = self.adults(l)
            if len(hh) < 2:
                continue
            key = min(m.person.id for m in hh)
            if key in seen or not self.dogs(l):
                continue
            seen.add(key)
            counts = {m.person.id: len(self.walked_days(m, today)) for m in hh}
            total = sum(counts.values())
            for m in hh:
                mine = counts[m.person.id]
                if total >= 8 and mine >= 0.65 * total and m in w.lives:
                    others = [o for o in hh if o is not m]
                    m.person.change_mood(-0.05)
                    for o in others:
                        m.person.rel(o.person).nudge(-0.04)
                    names = " and ".join(o.person.first_name for o in others)
                    w.diary(m, f"Fed up: did {mine} of the {total} dog walks in two weeks (and {names}?)")
                    w.log("pets", f"{m.person.name} grumbled that they do all the dog walks", [m.person.id])

    # ---- households splitting up ----

    def moved(self, life, left_behind, new_home):
        """Someone moved out of a household: each pet goes with whoever loves it most (if pets
        are allowed where they're going)."""
        if not left_behind:
            return
        old_ids = {m.person.id for m in left_behind} | {life.person.id}
        for pt in self.pets:
            if pt.owner not in old_ids:
                continue
            ok = pt.kind != "dog" or dogs_allowed(new_home)
            fondest = max(left_behind, key=lambda m: (getattr(m, "pet_love", 0), -m.person.id))
            if ok and getattr(life, "pet_love", 0) > getattr(fondest, "pet_love", 0):
                if pt.owner != life.person.id:
                    self.world.log("pets", f"{life.person.name} took {pt.name} the {pt.kind} with them",
                                   [life.person.id])
                pt.owner = life.person.id
                life.pet_food = max(getattr(life, "pet_food", 0), 5)
            else:
                pt.owner = fondest.person.id

    def leaving(self, life):
        """Someone leaves town: each of the household's pets goes with them if they love it
        most, and otherwise stays with whoever at home loves it most."""
        rest = [m for m in (life.household or []) if m is not life and m.role != "visitor"
                and not getattr(m, "gone", False)]
        ids = {life.person.id} | {m.person.id for m in rest}
        fondest = max(rest, key=lambda m: (getattr(m, "pet_love", 0), -m.person.id), default=None)
        for pt in list(self.pets):
            if pt.owner not in ids:
                continue
            if fondest is None or getattr(life, "pet_love", 0) > getattr(fondest, "pet_love", 0):
                self.pets.remove(pt)              # (goes with them)
            else:
                pt.owner = fondest.person.id

    def comfort(self, l):
        """A dog or cat makes loneliness hurt less (0.5 = half as much)."""
        return 0.5 if any(pt.kind != "goldfish" for pt in self.of(l)) else 1.0

    def _friend(self, owner):
        w = self.world
        best = None
        for pid, r in owner.person.relations.items():
            if pid in w.by_id and r.warmth > 0.35 and pid not in {m.person.id for m in owner.household or []}:
                if best is None or r.warmth > best[0]:
                    best = (r.warmth, w.by_id[pid])
        return best[1] if best else None

    def _dies(self, pt, owner, why):
        w = self.world
        self.pets.remove(pt)
        if owner is None or getattr(owner, "gone", False):
            return
        why = f" {why}" if why else ""
        w.log("pets", f"{owner.person.name}'s {pt.kind} {pt.name} died{why}", [owner.person.id])
        for m in owner.household or [owner]:
            m.person.change_mood(-0.08 if pt.kind == "goldfish" else -0.25)
            if m in w.lives:
                w.diary(m, f"{pt.name} died. Sad day")

    def candidates(self, kind, near=None):
        """People who would take a pet of this kind."""
        w = self.world
        out = []
        for l in w.lives:
            if l.role == "visitor" or getattr(l, "pet_love", 0) < 0.45 or l.person.money < 2000:
                continue
            if kind == "dog" and not dogs_allowed(l.home):
                continue
            mine = self.of(l)
            if any(pt.kind == kind for pt in mine) or len(mine) >= 2:
                continue
            warmth = near.person.rel(l.person).warmth if near is not None and l is not near else 0.0
            out.append((warmth + l.pet_love + w.rng.uniform(0, 0.3), l))
        out.sort(key=lambda t: (-t[0], t[1].person.id))
        return [l for _, l in out]

    def _rehome(self, pt, owner, why):
        w = self.world
        cands = [l for l in self.candidates(pt.kind, owner) if owner is None or l not in (owner.household or [owner])]
        if not cands:
            self.pets.remove(pt)
            if owner is not None and owner in w.lives:
                w.log("pets", f"{owner.person.name} had to give {pt.name} away ({why})", [owner.person.id])
            return
        new = cands[0]
        pt.owner = new.person.id
        pt.hungry_days = 0
        new.pet_food = max(getattr(new, "pet_food", 0), 7)
        new.person.change_mood(0.1)
        ids = [new.person.id] + ([owner.person.id] if owner is not None else [])
        who = f"{owner.person.name}'s" if owner is not None else "A"
        w.log("pets", f"{who} {pt.kind} {pt.name} has a new home with {new.person.name} ({why})", ids)
        if owner is not None:
            for m in owner.household or [owner]:
                m.person.change_mood(-0.1)

    def _litter(self, mother, owner):
        w, rng = self.world, self.world.rng
        today = w.now.total_days
        mother.last_litter = today
        n = rng.randint(3, 5) if mother.kind == "dog" else rng.randint(2, 5)
        _, one, many = WORD[mother.kind]
        given = []
        for l in self.candidates(mother.kind, owner)[:n]:
            if l in (owner.household or [owner]):
                continue
            self.adopt(l, mother.kind, how=f" from {owner.person.first_name}'s {mother.kind} {mother.name}")
            owner.person.rel(l.person).nudge(0.04)
            l.person.rel(owner.person).nudge(0.06)
            given.append(l.person.first_name)
        w.log("pets", f"{owner.person.name}'s {mother.kind} {mother.name} had {n} {many}"
              + (f"; " + ", ".join(given) + " took one each" if given else "; they found homes out of town"),
              [owner.person.id])

    def talk(self, a, b):
        """Dog owners who meet in the park talk about their dogs."""
        if a.loc is not None and a.loc is b.loc and a.loc.kind in ("nature",) and self.dogs(a) and self.dogs(b):
            a.person.rel(b.person).nudge(0.03)
            b.person.rel(a.person).nudge(0.03)
            self.world.stats["dog owner chats"] += 1
