"""Checks for qualifications, courses and hiring.

    python tests_education.py
"""
from world import World
from education import REQUIRES, qualified, Course, COURSES

w = World(150, seed=21)

# Nobody has a job they aren't qualified for
for l in w.lives:
    if l.job:
        assert qualified(l, l.job), (l.person.name, l.job.title, l.quals)
print("everyone is qualified for their job;",
      sum(1 for j in w.vacancies if j.title in REQUIRES), "jobs wait for qualified people")

# An unqualified person can't take a job that needs a qualification
l = next(x for x in w.lives if x.role == "worker" and "driver licence" not in x.quals)
assert all(j.title not in ("bus driver", "rush-hour driver") for j in w.education.open_jobs(l))

# A course: sessions, then a test; passing gives the qualification
l.course = Course("driver licence", w.depot, (1, 3), 108, 120, 1)
class B:                         # a finished course evening
    place, start, end = w.depot, 108, 120
for _ in range(10):
    if l.course is None:
        break
    w.education.session(l, B, present=12)
assert "driver licence" in l.quals and l.course is None
assert l.news and "licence" in l.news[-1][1]
print(l.person.name, "now has:", sorted(l.quals))

# Over a few weeks people enrol, and news is shared
w.run(days=21)
enrolled = sum(1 for x in w.lives if x.course is not None)
assert enrolled > 0
print(enrolled, "people taking courses after three weeks")
print("all education tests passed")
