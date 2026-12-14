"""Money pages, hunger and meals, the fridge, restaurants and the garden centre (300 people)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from collections import Counter

from world import World

w = World(300, seed=9)
w.run(days=7)
adults = [l for l in w.lives if l.role != "visitor"]

# 1. Everyone eats two or three times a day
meals = Counter()
for l in adults:
    for t, a, what, where, kind in []:
        pass
per_day = w.stats["meals"] / 7 / len(w.lives)
assert 2.0 <= per_day <= 3.3, per_day
starving = sum(1 for l in adults if l.person.hunger > 0.85)
assert starving < 0.1 * len(adults), starving
print(f"1. {per_day:.1f} meals a person a day; {starving} very hungry right now")

# 2. Where they ate (from the diaries)
where = Counter()
for l in adults:
    for t, text, *_ in l.diary:
        if text.startswith(("Breakfast", "Lunch", "Dinner", "A sandwich", "Soup", "A cake", "A takeaway",
                            "Food from a stall", "Popcorn")) or "packed" in text and "from home" in text:
            where[text.split(" at ")[0].split(" (")[0]] += 1
assert where["Breakfast"] and where["Dinner"] and where["Lunch"], where
assert any("packed" in e[1] for l in adults for e in l.diary), "nobody packed food"
print("2. meals:", dict(where.most_common(8)))

# 3. Fridges and groceries
fridge = sum(l.food for l in adults) / len(adults)
assert 2 <= fridge <= 10 and w.stats["grocery trips"] > 100
print(f"3. {fridge:.1f} meals in the fridge a person on average; {w.stats['grocery trips']} grocery trips")

# 4. Restaurants and the garden centre do business
for kind in ("restaurant", "garden"):
    for b in [b for b in w.economy.businesses.values() if b.kind == kind]:
        sales = sum(d["sales"] for d in b.history[-7:])
        assert sales > 1000, (b.name, sales)
        print(f"4. {b.name}: {sales:,.0f} kr sales this week".replace(",", " "))

# 5. Plants and money pages
with_plants = sum(1 for l in adults if w.garden.count(l))
assert with_plants > 50
l = max(adults, key=lambda l: len(l.person.ledger))
kinds = Counter(e[4] for e in l.person.ledger)
assert kinds["expense"] or kinds["food"]
assert all(e[0] is not None for e in l.person.ledger)
b = next(b for b in w.economy.businesses.values() if b.kind == "restaurant")
assert any(e[1] > 0 for e in b.ledger) and any(e[1] < 0 for e in b.ledger)
print(f"5. {with_plants} people keep plants; {l.person.name}'s money page has {len(l.person.ledger)} payments")

import pygame
import map_view
pygame.init()
screen = pygame.display.set_mode((map_view.W, map_view.H))
v = map_view.Viewer(w, screen)
v.sel = ("person", l)
v.action("diary")
v.views["diary"].tab = "money"
v.draw(0.5)
v.sel = ("place", b.place)
v.draw(0.5)
v.action("map")
v.sel = ("person", l)
v.draw(0.5)
print("all food tests passed")
