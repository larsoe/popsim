"""Checks for the town, schedules and movement. Run: python tests_town.py"""
from collections import Counter

from town import Town
from world import World
from gametime import TICKS_PER_DAY

# 1. Map: 3 lines, at least 4 stops each, shared stops, every stop reachable
town = Town()
assert len(town.lines) == 3 and all(len(l.stops) >= 4 for l in town.lines)
shared = [s.name for s in town.stops.values() if len(s.lines) > 1]
assert len(shared) >= 2
for a in town.stops:
    for b in town.stops:
        assert town.bus_route(a, b) is not None
kinds_near = Counter()
for s in town.stops:
    kinds = {p.kind for p in town.places if p.stop == s}
    assert kinds, s
    kinds_near[s] = len(kinds)
assert all(any(p.kind == "home" for p in town.places if p.stop == s) for s in town.stops)
print(f"1. map: {len(town.stops)} stops, shared: {', '.join(shared)}; every stop has homes and is reachable")

# 2. Plans cover the whole day, start and end with sleep at home, work on job days
w = World(400, seed=3)          # (the default town size)
for l in w.lives:
    plan = l.plan
    assert plan[0].start == 0 and plan[-1].end == TICKS_PER_DAY
    assert all(a.end == b.start for a, b in zip(plan, plan[1:]))
    assert plan[0].kind == "sleep" and plan[-1].kind == "sleep"
    assert plan[0].place is l.home
    if l.job and w.now.weekday_index in l.job.days:
        assert any(b.kind == "work" for b in plan)
roles = Counter(l.role for l in w.lives)
assert all(l.person.age(w.now) >= 67 for l in w.lives if l.role == "retired")
print("2. plans: every day is covered from 00:00 to 24:00;", dict(roles))

# 3. Two days of movement: punctual, nobody lost, everyone home at night
late, stuck_max, transit_since, started = [], 0, {}, set()
for _ in range(2 * TICKS_PER_DAY):
    w.step()
    for l in w.lives:
        if l.arrived == w.tick:                     # arrived (and may have set off again)
            transit_since.pop(l.person.id, None)
        if l.loc is None and not l.driving:        # (bus drivers are at work)
            transit_since.setdefault(l.person.id, w.tick)
            stuck_max = max(stuck_max, w.tick - transit_since[l.person.id])
        else:
            transit_since.pop(l.person.id, None)
        b = l.activity
        if b and b.kind == "work" and l.arrived == w.tick and (l.person.id, id(b)) not in started:
            started.add((l.person.id, id(b)))           # (first arrival: drivers come back mid-shift)
            late.append(w.tick - (w.now.start_of_day().ticks + b.start))
    if w.now.tick_of_day == 18:            # 03:00
        assert all(l.loc is l.home or l.driving or l.block_at(18).kind == "work"
                   for l in w.lives), "someone is not home at 03:00"   # (night shifts aside)
on_time = sum(1 for x in late if x <= 1) / len(late)
print("on time", round(on_time, 3), "longest trip", stuck_max, "late", sorted(late)[-8:])
assert on_time > 0.9 and stuck_max <= 20
print(f"3. movement: {on_time:.0%} at work on time, longest trip {stuck_max * 10} min, "
      f"everyone home at 03:00")

# 4. Things happen: buses, meetings, hobbies, shopping, culture
st = w.stats
assert st["bus rides"] > 100 and st["conversations"] > 50 and st["grocery trips"] > 20
ev = Counter(k for _, k, _, _ in w.events)
assert ev["hobby"] > 0 and ev["culture"] > 0 and ev["shop"] > 0
places = Counter(where.split(" (")[0] for _, where, _ in w.conversations)
print(f"4. two days: {dict(st)}")
print(f"   conversations happened at {len(places)} different places, e.g. "
      + ", ".join(p for p, _ in places.most_common(4)))

print("\nall town tests passed")
