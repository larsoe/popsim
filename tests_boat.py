"""Checks for the weekend boat and couples.

    python tests_boat.py
"""
from world import World

w = World(150, seed=7)
boat = w.boat
w.run(days=4, ticks=6 * 17)           # Friday 17:00
trip = boat.trips[w.now.total_days]
assert 0 < len(trip.booked) <= 20
assert all(p in (10000, 7000) for p in trip.paid.values())
w.run(ticks=6)                          # 18:00: the boat leaves
assert boat.away is not None and boat.away.members
on_board = boat.away.members
assert all(l not in w.lives for l in on_board)
print(len(on_board), "on board,", len(boat.away.crew), "crew")
energy = sum(l.person.energy for l in on_board) / len(on_board)
w.run(days=2)                           # Sunday 18:00: back
assert boat.away is None and all(l in w.lives for l in on_board)
after = sum(l.person.energy for l in on_board) / len(on_board)
print(f"energy before {energy:.2f}, after the weekend {after:.2f}")
assert after > energy

# A break-up: friends take sides, exes avoid each other, heartbreak
a = next(l for l in w.lives if w.social.partner_of(l))
b = w.social.partner_of(a)
w.life_events.break_up(a, b)
assert a.person.rel(b.person).role == "ex" and a.person.rel(b.person).recent_ex(w.now.total_days)
assert a.person.heartbreak_until > w.now.total_days
print(a.person.first_name, "and", b.person.first_name, "split up;",
      "heartbroken for", a.person.heartbreak_until - w.now.total_days, "and",
      b.person.heartbreak_until - w.now.total_days, "days")
print("all boat and couple tests passed")
