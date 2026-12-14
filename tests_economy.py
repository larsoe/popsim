"""Checks for businesses, the bank, lateness and movement without warping.

    python tests_economy.py
"""
import math

from world import World

world = World(150, seed=11)
e = world.economy
world.run(days=6)

# Every shop, café, bar and producer has books; public places are paid by the town
for b in e.businesses.values():
    assert b.history, b.name
    if b.public:
        assert b.cash == 0
shops = [b for b in e.businesses.values() if b.kind in ("cafe", "grocery", "bar")]
assert all(sum(d["sales"] for d in b.history) > 0 for b in shops)
print("books kept for", len(e.businesses), "businesses")

# Nobody warps: along each person's path in a tick, nobody is faster than a bus
for _ in range(144):
    world.step()
    for l in world.lives:
        tr = (l.trail or []) + [(1.0, l.pos)]
        for (t0, a), (t1, c) in zip(tr, tr[1:]):
            d = math.dist(a, c)
            if d > 20:
                assert d / max(t1 - t0, 1e-9) <= 440, (l.person.name, world.doing(l), tr)
print("no warping in a day of travel")

# Savings and loans
assert sum(l.person.savings for l in world.lives) > 0
broke = next(l for l in world.lives if l.role == "worker")
broke.person.money, broke.person.savings = -2000, 0
ok, text = e.apply_for_loan(broke)
assert ok and broke.person.money > 0 and e.person_loans(broke.person), text
print("loan:", text)

# A business that runs out of money and gets no credit closes; later someone reopens it
cafe = next(b for b in e.businesses.values() if b.kind == "cafe")
staff = [l for l in world.lives if l.job and l.job.place is cafe.place]
old_name = cafe.name
cafe.cash = -1e7
date = world.now.start_of_day()
e._health(cafe, date)
assert not cafe.open and cafe.place.closed
assert all(l.job is None for l in staff)
assert not cafe.place.is_open(world.now)
cafe.reopen_day = date.total_days
e.daily(date.add(days=1))
assert cafe.open and cafe.name != old_name and not cafe.place.closed, cafe.name
print(f"{old_name} closed ({len(staff)} lost their jobs) and reopened as {cafe.name}")
world.run(days=2)
assert cafe.history[-1]["sales"] > 0

print("all economy tests passed")
