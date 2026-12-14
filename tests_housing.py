"""Checks for rent, moving, social housing and hotel guests.

    python tests_housing.py
"""
from world import World
from housing import is_social

w = World(150, seed=13)
hs = w.housing
social = next(p for p in w.town.places if is_social(p))
assert not any(l.home is social for l in w.lives), "nobody starts in social housing"

# Rent is shared by the household
couple = next(l for l in w.lives if len(l.household) == 2 and l.home.kind == "home")
assert abs(hs.share(couple) - hs.rent_of(couple.home) / 2) < 1

# A household that can't pay for two weeks moves somewhere cheaper or to social housing
for m in couple.household:
    m.person.money, m.person.savings = 0, 0
old = couple.home
hs.weekly(w.now)
hs.weekly(w.now)
assert couple.home is not old
print(f"{couple.person.first_name} couldn't pay the rent and moved from {old.name} to {couple.home.name}")

# Landlords get the rent
lord = w.economy.of(next(p for p in w.town.places if p.kind == "housing"))
assert lord.today.get("sales town", 0) > 0

# Guests come and go
w.run(days=7)
assert sum(1 for t in w.events if t[1] == "visitors") > 3
print(len(w.visitors.guests()), "guests at the hotel now;",
      sum(1 for t in w.events if "arrived" in t[2] and t[1] == "visitors"), "arrivals in a week")
print("all housing tests passed")
