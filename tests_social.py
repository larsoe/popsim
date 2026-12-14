"""Checks for weather, money, mood, plans, clubs, events, gossip, romance,
friction, life changes and save/load. Run: python tests_social.py  (~40 s)"""
import os
import random
import tempfile
from collections import Counter

from world import World
from weather import Weather, next_weather
from conversation import Conversation
import persistence

# 1. Weather: seasons, snow and ice, and what it allows
rng = random.Random(1)
w = None
kinds = Counter()
snow_days = 0
for _ in range(200):
    w = next_weather(w, "Winter", rng)
    kinds[w.kind] += 1
    snow_days += w.snow_cover > 0
assert kinds["snow"] > 20 and snow_days > 40
summer = Counter(next_weather(None, "Summer", rng).kind for _ in range(200))
assert summer["snow"] == 0 and summer["sunny"] > summer["rain"]
assert Weather("rain", 10).activity_factor("Picnicking") == 0
assert Weather("sunny", 22).activity_factor("Sea swimming") > 1
assert Weather("cloudy", -5, snow_cover=0).activity_factor("Alpine skiing") == 0
assert Weather("cloudy", -5, snow_cover=3).activity_factor("Alpine skiing") > 1
assert Weather("storm", 5).outdoor_factor() == 0
print("1. weather: snowy winters, no snow in summer; rain cancels picnics, skiing needs snow")

# 2. Chemistry: stable per pair, varied, and two prickly people clash
world = World(150, seed=5)
ps = world.people
c1 = world.chemistry(ps[0], ps[1])
assert c1 == world.chemistry(ps[1], ps[0]) == world.chemistry(ps[0], ps[1])
chems = [world.chemistry(a, b) for a in ps[:40] for b in ps[40:80]]
neg = sum(c < -0.2 for c in chems) / len(chems)
pos = sum(c > 0.2 for c in chems) / len(chems)
assert 0.15 < neg < 0.6 and 0.1 < pos < 0.5, (neg, pos)
print(f"2. chemistry: {neg:.0%} of pairs clash, {pos:.0%} click")

# 3. Gossip: praise spreads a good reputation, bad-mouthing a bad one
rng = random.Random(3)
a, b, c = world.people[10], world.people[11], world.people[12]
a.extraversion = 1.0
a.rel(c).warmth, a.rel(c).meetings = -0.8, 5
b.rel(a).warmth = 0.6                               # b trusts a
people = {p.id: p for p in world.people}
for seed in range(20):
    conv = Conversation(a, b, world.catalog, world.now, rng=random.Random(seed), people=people)
    conv.gossiped = set()
    if conv.maybe_gossip(a, b):
        break
assert b.rel(c).warmth < 0 and b.rel(c).label in ("bad reputation", "stranger", "dislikes")
print(f"3. gossip: after hearing a bad-mouth {c.first_name}, {b.first_name}'s view of them is "
      f"{b.rel(c).warmth:+.2f} without ever meeting")

# 4. Save and load: a loaded town continues exactly like the original
world = World(150, seed=11)
world.run(days=2)
path = os.path.join(tempfile.mkdtemp(), "t.db")
persistence.save(world, path)
copy = persistence.load(path)
world.run(days=1)
copy.run(days=1)
assert dict(world.stats) == dict(copy.stats)
print("4. save/load: the loaded town carries on identically")

# 5. A long run: everything happens, and not everyone likes each other
world = World(150, seed=42)
world.run(days=45)
st = world.stats
for kind in ("log plans", "log games", "log friction", "log romance", "log life", "log events"):
    assert st[kind] > 0, kind
h = world.history[-1]
dislike_people = sum(1 for l in world.lives
                     if any(r.warmth < -0.15 and r.meetings for r in l.person.relations.values()))
share = dislike_people / len(world.lives)
assert share > 0.3, share                           # a good share can't stand someone
assert h["dislikes"] > 30
friends = [sum(1 for r in l.person.relations.values()
               if r.warmth > 0.45 and r.role not in ("partner", "dating", "flatmate"))
           for l in world.lives]
assert sum(friends) / len(friends) < 10              # nobody is friends with everyone
moods = Counter(l.person.mood_word for l in world.lives)
assert moods["great"] < 0.5 * len(world.lives)       # mood doesn't run away
assert all(c.members for c in world.social.clubs)
kept = sum(1 for d in world.history if d["plans"] > 0)
assert kept > 20
money_neg = sum(1 for l in world.lives if l.person.money < -5000)
assert money_neg < 10
print(f"5. 45 days: {share:.0%} of people dislike someone, {h['dislikes']:.0f} dislike pairs, "
      f"{h['rivals']:.0f} rivals; avg {sum(friends) / len(friends):.1f} friends per person; "
      f"{h['couples']} couples")
print(f"   moods {dict(moods)}; events logged: "
      + ", ".join(f"{k[4:]} {v}" for k, v in st.items() if k.startswith("log") and k[4:] in
                  ("plans", "games", "friction", "romance", "life", "clubs", "events")))
print("\nall social tests passed")
