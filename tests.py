"""Checks for the simulation. Run: python tests.py"""
import random
from collections import Counter

from gametime import GameTime
from catalog import load_catalog, KINDS
from people import PersonFactory, Person
from conversation import Conversation, Exchange

cat = load_catalog()
start = GameTime.from_date(101, "Spring", 1, 15, 0)


def town(seed, n=10):
    f = PersonFactory(cat, random.Random(seed))
    return [f.create(start) for _ in range(n)]


def first(kind, topic=None):
    return next(w for w in cat.by_kind[kind] if topic is None or topic in w.topics)


# 1. All five kinds are loaded, and shared topic names connect them
assert set(cat.by_kind) == set(KINDS)
assert {"book", "song"} <= {w.kind for w in cat.by_topic["Romance"]}
assert {"book", "game", "activity"} <= {w.kind for w in cat.by_topic["Nature"]}
print("1. catalog:", {k: len(v) for k, v in cat.by_kind.items()})

# 2. Each person talks three times and responds three times; same seed -> same result
ppl = town(1)
res = Conversation(ppl[0], ppl[1], cat, start, rng=random.Random(1)).run(rounds=3)
assert len(res.exchanges) == 6
assert set(Counter(e.speaker.id for e in res.exchanges).values()) == {3}
assert set(Counter(e.listener.id for e in res.exchanges).values()) == {3}


def run(seed):
    p = town(seed)
    return Conversation(p[0], p[1], cat, start, rng=random.Random(seed)).run().transcript()


assert run(5) == run(5)
print("2. conversations: 3 talks + 3 responses each, deterministic")

# 3. Uneven tastes: all attitudes occur, indifferent categories have few experiences
ppl = town(3, 200)
att = Counter(a for p in ppl for a in p.attitude.values())
assert all(att[a] > 0 for a in ("fan", "casual", "indifferent", "dislike"))
assert all("fan" in p.attitude.values() for p in ppl)
known = {a: [] for a in att}
for p in ppl:
    for kind, a in p.attitude.items():
        known[a].append(sum(1 for w in p.opinions if w.startswith(kind + ":")))
avg = {a: sum(v) / len(v) for a, v in known.items()}
assert avg["fan"] > avg["casual"] > avg["dislike"] > avg["indifferent"]
print("3. uneven tastes:", {a: round(v, 1) for a, v in avg.items()}, "works known per category")

# 4. Ownership: only ownable things they know; fans own more
for p in ppl:
    assert p.owned <= set(p.opinions)
    # activities they own are their gear: only for things they have done a lot
    assert all(p.practice_count.get(w, 0) >= 4 for w in p.owned if w.startswith("activity:"))
owned_by = {a: [] for a in att}
for p in ppl:
    for kind, a in p.attitude.items():
        owned_by[a].append(sum(1 for w in p.owned if w.startswith(kind + ":")))
assert sum(owned_by["fan"]) / len(owned_by["fan"]) > sum(owned_by["casual"]) / len(owned_by["casual"])
print("4. ownership: fans own more; gear only for activities they do a lot")

# 5. Skill grows with practice, independently of enjoyment
rng = random.Random(5)
p = town(5, 1)[0]
chess = next(w for w in cat.by_kind["game"] if w.title == "Chess")
p.skill.pop(chess.id, None)
p.practice_count.pop(chess.id, None)
levels = [p.practice(chess, rng) for _ in range(20)]
assert levels == sorted(levels) and levels[0] < 1.5 and 5 < levels[-1] < 9.5
p.interests["Board games"] = p.core["Board games"] = -0.8      # dislikes board games...
before = p.skill[chess.id]
p.experience(chess, rng)                                         # ...but still gets better
assert p.skill[chess.id] > before and p.opinions[chess.id] < 0.3
print(f"5. skill: 20 practices -> {levels[-1]:.1f}/10, grows even when not enjoyed")

# 6. Experience shapes taste durably; talk-driven changes fade back
p = town(6, 1)[0]
rng = random.Random(6)
book = first("book", "Mystery")
p.interests["Mystery"] = p.core["Mystery"] = 0.5
for _ in range(3):
    p.experience(book, rng)
after_exp = p.interest("Mystery")
p.interests["Mystery"] += 0.3                                   # enthusiasm from talk
for _ in range(200):
    p.new_day()
assert abs(p.interest("Mystery") - after_exp) < 0.01            # talk faded, experience stayed
assert abs(after_exp - 0.5) > 0.02
print(f"6. memory/taste: experience moved Mystery 0.50 -> {after_exp:.2f} and it stuck; talk faded")

# 7. Acquired taste: repeated exposure softens a dislike, faster for open people
def softening(openness, n=8):
    q = town(7, 1)[0]
    q.openness = openness
    q.interests["Jazz"] = q.core["Jazz"] = -0.6
    r = random.Random(7)
    jazz = [w for w in cat.by_kind["song"] if "Jazz" in w.topics]
    for i in range(n):
        q.experience(jazz[i % len(jazz)], r)
    return q.interest("Jazz") + 0.6


assert softening(0.9) > softening(0.1) and softening(0.9) > 0.05
print(f"7. acquired taste: 8 jazz songs soften Jazz by +{softening(0.9):.2f} (open) "
      f"vs +{softening(0.1):.2f} (closed)")

# 8. Relationship rules for indifference and dislike
def exchange(reaction, s, l, known=False, agree=0.8, kind="book"):
    a, b = town(8, 2)
    b.agreeableness = agree
    conv = Conversation(a, b, cat, start, rng=random.Random(8))
    work = first(kind)
    ex = Exchange(a, b, work, next(iter(work.topics - {"Books"})), s, l, reaction, known)
    conv.apply(ex)
    return a.rel(b).warmth, b.rel(a).warmth   # (speaker -> listener, listener -> speaker)


sp, li = exchange("indifferent", 0.9, 0.0)
assert sp == 0 and li == 0, (sp, li)
sp, li = exchange("bored", 0.9, 0.05, agree=0.2)
assert sp == 0 and li == 0, (sp, li)
sp, li = exchange("not_for_me", 0.9, -0.7, agree=0.8)
assert sp == 0 and li < 0, (sp, li)                 # polite: only the listener cools
sp2, li2 = exchange("not_for_me_blunt", 0.9, -0.7, agree=0.2)
assert sp2 < 0 and li2 < li, (sp2, li2)             # blunt: speaker cools too; less tolerant listener cools more
_, mild = exchange("not_for_me", 0.3, -0.25)
assert mild > li                                    # weaker feelings -> smaller drop
sp, li = exchange("shared_love", 0.9, 0.9, known=True)
assert sp > 0 and li > 0
print("8. relationships: indifference = no change, polite dislike cools only the listener, "
      "blunt cools both")

# 9. Long run: values stay in range, nobody repeats a subject, a mix of relationships
rng = random.Random(2)
ppl = town(2, 15)
t = start
for i in range(300):
    a, b = rng.sample(ppl, 2)
    r = Conversation(a, b, cat, t, rng=rng).run()
    subjects = [e.work.id for e in r.exchanges]
    assert len(subjects) == len(set(subjects))
    t = t.add(days=1)
    for p in ppl:
        p.new_day()
        if p.wishlist and rng.random() < 0.3:
            p.experience(cat.works[p.wishlist[0]], rng)
for p in ppl:
    assert all(-1 <= v <= 1 for v in p.interests.values())
    assert all(-1 <= r.warmth <= 1 for r in p.relations.values())
    assert all(0 <= s <= 10 for s in p.skill.values())
labels = Counter(r.label for p in ppl for r in p.relations.values() if r.meetings)
print("9. after 300 conversations:", dict(labels))
assert len(labels) >= 3

print("\nall tests passed")
