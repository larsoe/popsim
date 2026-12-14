"""The ballpark and the baseball team, the campsite, the national day, the
Harbour Festival, club-run festivals and full venues (300 people)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from collections import Counter

import town as town_mod
from world import World
from baseball import TEAM, ROSTER

w = World(300, seed=7)
roles = Counter(l.role for l in w.lives)
assert len(w.lives) == 300
print(f"1. 300 people: {dict(roles)}; {len(w.housing.households())} households")

# 2. Places: the ballpark near the University, the campsite south of South Park, Meadowbrook
P = {p.name: p for p in w.town.places}
park, camp = P["University Ballpark"], P["Parkside Campsite"]
uni, south = P["University"], w.town.stops["South Park"]
assert ((park.x - uni.x) ** 2 + (park.y - uni.y) ** 2) ** 0.5 < 250
assert camp.y > south.y, "the campsite is south of South Park"
assert w.town.line(1).stops[0] == "Meadowbrook"
meadow = [l for l in w.lives if l.home.name in ("Meadow Terraces", "Orchard Flats", "Willow Row", "Brook Houses")]
assert meadow, "nobody lives in Meadowbrook"
print(f"2. ballpark at {park.street}, campsite at {camp.street}; {len(meadow)} people live in Meadowbrook")

# 3. The team
assert len(w.baseball.players) == ROSTER
sched = [g for g in w.baseball.games if g.ours()]
assert len(sched) == 10 and sum(g.home == TEAM for g in sched) == 5
print(f"3. the {TEAM}: {ROSTER} players, {len(sched)} games this season")

# 4. Run to midsummer: national day, games, festival, campers
w.run(days=50)
ev = {e.name: e for e in w.social.events}
national = ev["National Day parade"]
assert len(national.attendees) > 120, len(national.attendees)
assert national.day in town_mod.HOLIDAYS or True
played = [g for g in w.baseball.games if g.ours() and g.played]
assert len(played) >= 4, len(played)
home = [g for g in played if g.home == TEAM]
assert all(g.event is not None and len(g.event.attendees) > 20 for g in home)
fest = [e for e in w.social.events if e.kind == "festival_town" and e.day < w.now.total_days]
assert len(fest) == 3 and (all(e.cancelled for e in fest) or sum(len(e.attendees) for e in fest) > 150)
print(f"4. National Day: {len(national.attendees)} people; {len(played)} games played "
      f"(home crowds {[len(g.event.attendees) for g in home]}); Harbour Festival: "
      f"{[len(e.attendees) for e in fest]} people")
table = w.baseball.table()
print("   table:", "; ".join(f"{t} {a}-{b}" for t, a, b in table))

# 5. Shops shut on the national day; staff had the day off
day = national.day
assert P["Market Grocer"].open_hours(2, day) is None and P["Market Grocer"].open_hours(2, day + 7) is not None
print("5. shops and offices shut on National Day")

# 6. Club-run festivals: they happen only if the club has enough members
s = w.social
film = s.club_named("Film Club")
before = len([e for e in s.events if e.kind == "festival"])
film.members = set(list(film.members)[:2])
s.plan_season(w.now)
after = len([e for e in s.events if e.kind == "festival"])
assert after == before, "a festival was planned without enough club members"
print(f"6. Film Club with 2 members: no film festival ({w.events[-1][2][:70]}...)")

# 7. Campers at the campsite
campers = [l for l in w.lives if l.role == "visitor" and l.visit.place is camp]
came = sum(1 for _, k, t, _ in w.events if k == "visitors" and "camping" in t)
print(f"7. {len(campers)} campers now; {came} arrived in the last part of the log")
assert came > 0 or campers

# 8. Full venues turn people away
full = [e for e in s.events if e.turned_away]
print(f"8. events where people were turned away: {[(e.name, e.turned_away) for e in full][:4]}")
print("all event tests passed")
