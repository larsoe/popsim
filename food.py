"""
food.py - Hunger, the fridge, meals at home, packed lunches and eating out.

People get hungry while they are awake (slowly while asleep) and eat two or
three times a day: breakfast, lunch and dinner, when they are hungry and it is
a mealtime (or whenever they are really hungry).

Where they eat depends on where they are:

    at home         a meal from the fridge (one portion); with nothing in it
                    and really hungry, a takeaway pizza from Bella Piazza
    at work         a packed lunch if they brought one; else the canteen
                    (University, offices, the factory, the Health Centre, the
                    Town Hall, the harbour, the school, the depot); staff at
                    cafés, restaurants, bars and the hotel eat there for free
    a café          a sandwich, soup or a cake
    a pub           dinner in the evening
    a restaurant    lunch or dinner (people go out to eat, see routine.py)
    an event        food from a stall
    outdoors        the packed food they brought (people pack food from the
                    fridge for trips to the forest, the lake, hiking...)
    the hotel       breakfast for guests; campers cook their own

The fridge: each person keeps their share of the household's food (portions);
at home anyone in the household can eat from anyone's share. Grocery shopping
fills it up (55 kr a portion, up to 10 portions a person), and people shop
when it is running low. Hungry people get grumpy and tired.
"""

from gametime import TICKS_PER_DAY

H = TICKS_PER_DAY // 24
PORTION = 55                  # kr of groceries for one meal at home
FRIDGE = 10                   # portions a person can keep
CANTEENS = {"university", "office", "factory", "clinic", "townhall", "harbour", "school", "depot"}
STAFF_MEALS = {"cafe", "restaurant", "bar", "hotel"}
MEALTIMES = ((6 * H, int(9.5 * H)), (int(11.5 * H), int(13.5 * H)), (17 * H, 20 * H))
PRICES = {"canteen": 85, "cafe": 95, "pub": 210, "restaurant_lunch": 180, "restaurant_dinner": 320,
          "stall": 90, "takeaway": 190, "popcorn": 65}
OUTDOOR = {"hobby", "club", "park", "plan", "event"}


def meal_name(tod):
    if tod < int(10.5 * H):
        return "Breakfast"
    if tod < 15 * H:
        return "Lunch"
    if tod < 17 * H or tod >= 21 * H:
        return "A snack"
    return "Dinner"


class Food:
    def __init__(self, world):
        self.world = world
        rng = world.rng
        for l in world.lives:
            l.person.hunger = rng.uniform(0.1, 0.4)
            l.food = rng.randint(2, 8) if l.role != "visitor" else 0

    # ---- the fridge ----

    @staticmethod
    def household(l):
        return [m for m in (l.household or [l]) if m.role != "visitor"] or [l]

    def fridge(self, l):
        return sum(m.food for m in self.household(l))

    def capacity(self, l):
        return FRIDGE * len(self.household(l))

    def days_left(self, l):
        hh = self.household(l)
        return self.fridge(l) / (2.4 * len(hh))

    def take(self, l):
        """One portion from the household's fridge (their own share first)."""
        if l.food > 0:
            l.food -= 1
            return True
        for m in self.household(l):
            if m.food > 0:
                m.food -= 1
                return True
        return False

    def shop(self, l, place):
        """Grocery shopping: fill up the household's fridge. Returns kr spent."""
        w = self.world
        p = l.person
        n = int(self.capacity(l) - self.fridge(l))
        n = min(n, int(max(0.0, p.money - 200) // PORTION))
        if n <= 0:
            return 0
        cost = n * PORTION
        if not w.economy.sale(place, cost, p, what=f"Groceries: {p.name}"):
            return None
        p.spend(cost, f"Groceries ({n} meals)", place.name, kind="food")
        l.food += n
        return cost

    def daily(self, date):
        """When does each household need to shop?"""
        for l in self.world.lives:
            if l.role == "visitor":
                continue
            l.grocery_due = int(self.days_left(l) - 1.5)

    # ---- packing ----

    def leaving_home(self, l, place, b):
        """Taking food along: for outdoor trips, and to work without a canteen.
        (b: the block they are setting off for.)"""
        w, rng = self.world, self.world.rng
        if l.role == "visitor" or l.packed >= 1 or self.fridge(l) < 1:
            return
        p = l.person
        outdoors = place.kind == "nature" or (b is not None and b.kind in ("hobby", "club")
                                              and place.kind in ("nature", "park"))
        work = b is not None and b.kind == "work" and place.kind not in CANTEENS | STAFF_MEALS \
            and b.end - b.start >= 5 * H
        if outdoors and (b is None or b.end - b.start >= 2 * H) and rng.random() < 0.8:
            what = "a packed lunch" if w.now.tick_of_day < 14 * H else "a packed dinner"
        elif work and rng.random() < 0.5 + 0.4 * p.thrift:
            what = "a packed lunch"
        elif b is not None and b.kind == "work" and place.kind in CANTEENS and rng.random() < 0.25 * p.thrift:
            what = "a packed lunch"
        else:
            return
        if self.take(l):
            l.packed = 1
            w.diary(l, f"Packed {what} to take along")

    # ---- every tick: hunger and meals ----

    def tick(self):
        w = self.world
        tod = w.now.tick_of_day
        mealtime = any(a <= tod < b for a, b in MEALTIMES)
        for l in w.lives:
            p = l.person
            if l.role == "child":                     # (fed at home, kindergarten and school)
                p.hunger = 0.1
                continue
            b = l.activity
            asleep = b is not None and b.kind == "sleep" and l.loc is l.home
            p.hunger = min(1.0, p.hunger + (0.003 if asleep else 0.013))
            if asleep or l.loc is None:
                continue
            if p.hunger > (0.25 if mealtime else 0.5):
                self._eat(l, tod)
            if p.hunger > 0.75:
                p.change_mood(-0.004)
                p.energy = max(0.0, p.energy - 0.003)

    def _eat(self, l, tod):
        w = self.world
        p = l.person
        place = l.loc
        b = l.activity
        kind = place.kind
        meal = meal_name(tod)
        late = tod < 6 * H or tod >= 23 * H
        how = None
        if l.packed and place is not l.home and (kind == "nature" or (b is not None and b.kind in
                                                                      ("work", "hobby", "club", "park"))):
            l.packed = 0
            how = f"{meal} from home (packed)"
        elif place is l.home:
            if l.role == "visitor":
                pass
            elif self.take(l):
                how = f"{meal} at home"
            elif p.hunger > 0.65 and not late and p.money > 400:
                how = self._buy(l, "takeaway", "A takeaway pizza", self._restaurant("Bella Piazza"))
        elif l.role == "visitor" and kind == "hotel" and meal == "Breakfast":
            how = f"Breakfast at {place.name} (included)"
        elif l.role == "visitor" and kind == "campsite":
            if l.food > 0:
                l.food -= 1
                how = f"{meal} cooked on the camping stove"
        elif b is not None and b.kind == "work" and l.job is not None and l.job.place is place:
            if kind in STAFF_MEALS:
                how = f"{meal} at work (staff meal)"
            elif kind in CANTEENS and tod >= 11 * H and tod < 15 * H:
                how = self._buy(l, "canteen", "Lunch in the canteen", place)
        elif kind == "cafe" and not late:
            what = "A sandwich" if tod < 15 * H else "Soup and bread" if tod >= 17 * H else "A cake"
            how = self._buy(l, "cafe", f"{what} at {place.name}", place)
        elif kind == "bar" and 17 * H <= tod < 22 * H:
            how = self._buy(l, "pub", f"Dinner at {place.name}", place)
        elif kind == "restaurant" and 11 * H <= tod < 23 * H:
            price = "restaurant_lunch" if tod < 16 * H else "restaurant_dinner"
            how = self._buy(l, price, f"{meal} at {place.name}", place)
        elif b is not None and b.kind == "event" and not late:
            how = self._buy(l, "stall", f"Food from a stall ({b.data['event'].name})", place)
        elif kind == "cinema" and p.hunger > 0.4:
            how = self._buy(l, "popcorn", "Popcorn at the cinema", place, full=False)
        if how:
            p.hunger = 0.0 if "Popcorn" not in how and "cake" not in how else max(0.0, p.hunger - 0.3)
            w.diary(l, how)
            w.stats["meals"] += 1

    def _restaurant(self, name):
        return next((pl for pl in self.world.town.places if pl.orig_name == name and not pl.closed), None)

    def _buy(self, l, price_key, what, place, full=True):
        """Pay for a meal at `place` (None: not available). Returns the text, or None."""
        w = self.world
        p = l.person
        price = PRICES[price_key]
        if place is None or p.money < price + 100:
            return None
        if place.kind not in CANTEENS or w.economy.of(place) is not None:
            if not w.economy.sale(place, price, p, what=f"{what.split(' at ')[0]}: {p.name}"):
                return None
        p.spend(price, what, place.name, kind="food")
        return what
