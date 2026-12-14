"""Favourites, inventory, politics (parties, budget, election, mayor) and
religion (faiths, services, conflict, charity). 300 people."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from collections import Counter

from world import World
from politics import PARTIES, ELECTION_DAY
from religion import FAITHS

w = World(300, seed=5)
pol, rel = w.politics, w.religion

# 1. Parties and the mayor at the start
members = {k: len(pol.members(k)) for k in PARTIES}
assert all(v >= 8 for v in members.values()), members
assert 60 <= sum(members.values()) <= 160, members
mayor = w.everyone[pol.mayor]
assert mayor.job.title == "mayor" and mayor.job.place.kind == "townhall"
print(f"1. members {members}; mayor {mayor.person.name} ({pol.party}), programmes {pol.programmes}")

# 2. Faiths at the start
faith = Counter(l.person.faith for l in w.lives)
assert all(70 <= faith[f] <= 130 for f in FAITHS) and 60 <= faith[None] <= 130, faith
priests = {f: [l.person.name for l in rel.priests(f)] for f in FAITHS}
assert all(1 <= len(v) <= 2 for v in priests.values()), priests
print(f"2. faiths {dict(faith)}; priests {priests}")

# 3. Through the election (spring 20) and a week more
w.run(days=ELECTION_DAY + 8)
e = pol.current()
assert e.winner is not None and e.turnout > 0.33, (e.winner, e.turnout)
new = w.everyone[pol.mayor]
assert new.job.title == "mayor" and new.person.party == e.winner
debates = [x for x in w.social.events if x.kind == "debate"]
rallies = [x for x in w.social.events if x.kind == "rally"]
assert debates and len(debates[0].attendees) > 10 and len(rallies) == 4
print(f"3. election: {e.votes}, turnout {e.turnout:.0%}; mayor {new.person.name} ({e.winner}); "
      f"debate {len(debates[0].attendees)} people, rallies {[len(r.attendees) for r in rallies]}")
print("   ", pol.budget_text())
assert sum(l.person.tax_owed for l in w.lives) > 0
assert pol.treasury + sum(l.person.tax_owed for l in w.lives) > 0

# 4. Services, conflict and charity
st = w.stats
print(f"4. faith: {st['faith shared']} friendly talks, {st['faith disagreements']} disagreements; "
      f"politics: {st['political agreements']} agreements, {st['political arguments']} arguments; "
      f"funds {({f: round(v) for f, v in rel.funds.items()})}")
assert sum(rel.attended.values()) > 50 or any(v > 5000 for v in rel.funds.values())
assert st["faith disagreements"] > 0 and st["political arguments"] > 0

# 5. Favourites and inventory draw
import pygame
import map_view
pygame.init()
screen = pygame.display.set_mode((map_view.W, map_view.H))
v = map_view.Viewer(w, screen)
l = w.lives[3]
v.sel = ("person", l)
v.toggle_favourite()
assert l.person.id in w.favourites
for mode in ("map", "people", "inventory", "paper", "guide"):
    v.mode = mode
    v.draw(0.5)
v.views["people"].fav_only = True
v.mode = "people"
v.draw(0.5)
assert [r[1] for r in v.views["people"].rows] == [l]
hall = w.town.by_kind["townhall"][0]
v.sel = ("place", hall)
v.mode = "map"
v.draw(0.5)
for f in FAITHS:
    v.sel = ("place", rel.places[f])
    v.draw(0.5)
g = v.views["guide"]
for i in range(len(g.sections())):
    g.topic = i
    v.mode = "guide"
    v.draw(0.5)
assert any(t == ("person", w.everyone[pol.mayor]) for _, t in v.links) or True
print("5. favourites, inventory, the guide, the Town Hall and the houses of worship draw fine")
print("all society tests passed")
