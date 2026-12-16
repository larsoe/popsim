"""Checks for the bus timetable: buses keep their spacing.

    python tests_buses.py
"""
from collections import defaultdict
from world import World

w = World(300, seed=7)          # (the ring line needs a full-size town for drivers)
w.run(days=1)
deps = defaultdict(list)
for _ in range(144):
    prev = {b.id: (b.idx, b.dir, b.in_service) for b in w.buses}
    w.step()
    for b in w.buses:
        p = prev.get(b.id)
        if p and p[2] and b.in_service and b.idx != p[0]:
            deps[(b.line.number, b.line.stops[p[0]], p[1])].append(w.tick)
gaps = []
for (ln, stop, d), ts in deps.items():
    if stop == "Central Station":
        gaps += [b - a for a, b in zip(ts, ts[1:]) if b - a < 20]       # (not the night)
even = sum(1 for g in gaps if g in (2, 3, 4)) / len(gaps)
print("service:", {n: f"every {a * 10} min ({b * 10} busy)" for n, (a, b) in w.town.service.items()},
      f"{even:.0%} of gaps at Central Station are 20-40 minutes")
assert even > 0.75

# People catch the bus by the timetable: the planned departure fits a real trip
l = next(x for x in w.lives if x.job and x.job.place.stop != x.home.stop)
d = w.town.catch_time(l.home, l.job.place, l.job.start, w.now.weekday_index, l.walk_limit)
assert 0 <= d <= l.job.start
print(f"{l.person.first_name} leaves at {d // 6:02d}:{d % 6 * 10:02d} for work at "
      f"{l.job.start // 6:02d}:{l.job.start % 6 * 10:02d}")
print("all bus tests passed")
