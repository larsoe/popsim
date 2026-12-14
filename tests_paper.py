"""Ambitions, the weekly newspaper and the people page."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from world import World

w = World(150, seed=11)
w.run(days=22)

# 1. Ambitions: (nearly) every adult has one, they are shown, some are reached
adults = [l for l in w.lives if l.role != "visitor" and l.person.age(w.now) >= 18]
with_goal = [l for l in adults if l.ambitions]
assert len(with_goal) >= 0.9 * len(adults), (len(with_goal), len(adults))
kinds = {a.kind for l in with_goal for a in l.ambitions}
assert len(kinds) >= 6, kinds
for l in with_goal[:20]:
    for a in l.ambitions:
        assert w.ambitions.describe(l, a)
reached = [e for e in w.events if e[1] == "ambition"]
assert reached, "nobody reached a goal in three weeks"
print(f"1. ambitions: {len(with_goal)} of {len(adults)} adults have one ({len(kinds)} kinds); "
      f"{len(reached)} goals reached, e.g. {reached[0][2]}")

# 2. Ambitions change behaviour: someone who wants a qualification enrols sooner
keen = [l for l in adults if w.ambitions.wants(l, "qualification")]
taking = sum(1 for l in keen if l.course is not None)
others = [l for l in adults if not w.ambitions.wants(l, "qualification")
          and l.role in ("worker", "unemployed")]
rate_keen = taking / max(1, len(keen))
rate_others = sum(1 for l in others if l.course is not None) / max(1, len(others))
print(f"2. taking a course: {rate_keen:.0%} of those who want a qualification, {rate_others:.0%} of the rest")

# 3. The newspaper: out every Monday, with sections and clickable people
issues = w.paper.issues
assert len(issues) == 3, len(issues)
assert all(i.date.weekday_index == 0 for i in issues)
last = issues[-1]
titles = [t for t, _ in last.sections]
assert last.headline and len(titles) >= 6, titles
ids = {i for _, items in last.sections for _, ids in items for i in ids}
assert len(ids) > 10
print(f"3. paper: {len(issues)} issues; no. {last.number}: \"{last.headline}\" with {', '.join(titles)}")

# 4. People page (and the paper) draw without errors; sorted by surname
import pygame
from views import PeopleView, NewspaperView
pygame.init()
screen = pygame.display.set_mode((1420, 944))
fonts = (pygame.font.Font(None, 16), pygame.font.Font(None, 19), pygame.font.Font(None, 23))
pv = PeopleView(w, fonts)
people = pv.people()
assert [l.person.last_name for l in people] == sorted(l.person.last_name for l in people)
pv.draw(screen, None)
pv.scroll(1000)
pv.draw(screen, None)
assert pv.rows
nv = NewspaperView(w, fonts)
nv.draw(screen, None)
assert nv.links
nv.step(-1)
nv.draw(screen, None)
assert nv.index == len(issues) - 2
print(f"4. people page: {len(people)} people A-Z; newspaper archive browses")

# 5. Saving keeps the ambitions and the archive
import persistence, tempfile
path = os.path.join(tempfile.mkdtemp(), "t.db")
persistence.save(w, path)
w2 = persistence.load(path)
assert len(w2.paper.issues) == 3
assert sum(len(l.ambitions) for l in w2.lives) == sum(len(l.ambitions) for l in w.lives)
print("5. save/load keeps ambitions and old issues")
print("all paper tests passed")
