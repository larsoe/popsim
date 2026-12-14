"""
demo_cafe.py - A few days in town.

Every afternoon at 15:00 two people meet at the café and talk (each talks
three times and responds three times). Every evening at 20:00 people may
read or watch something from their wishlist, which shapes their interests
and their feelings towards whoever recommended it.

    python demo_cafe.py              # default run
    python demo_cafe.py --why        # also show why each reaction happened
    python demo_cafe.py --seed 7     # a different town
    python demo_cafe.py --days 5 --people 12
"""

import argparse
import random

from gametime import Clock, GameTime
from catalog import load_catalog
from people import PersonFactory
from conversation import Conversation, name_of


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--why", action="store_true", help="show the reasoning behind reactions")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    catalog = load_catalog()
    start = GameTime.from_date(101, "Spring", 1, 6, 0)
    factory = PersonFactory(catalog, rng)
    town = [factory.create(start) for _ in range(args.people)]
    people = {p.id: p for p in town}
    clock = Clock(start)
    profiled = set()

    def cafe(now):
        # The first person of the day is random. They prefer to sit with someone
        # they like (or have never met), and avoid people they dislike.
        a = rng.choice(town)
        others = [p for p in town if p is not a]
        weights = [max(0.05, 1 + 2 * a.rel(p).warmth) for p in others]
        b = rng.choices(others, weights)[0]

        print(f"\n{'=' * 70}\n{now.date}, {now.clock} - {a.name} and {b.name} at the café\n{'=' * 70}")
        for p in (a, b):
            if p.id not in profiled:
                print(p.card(catalog, now, people) + "\n")
                profiled.add(p.id)
        result = Conversation(a, b, catalog, now, rng=rng).run(rounds=3)
        print(result.transcript(show_reasons=args.why))
        print("\n" + result.summary())

    def evening(now):
        happened = False
        for p in town:
            if p.wishlist and rng.random() < 0.4:
                work = catalog.works[p.wishlist[0]]
                who = p.recommended_by.get(work.id)
                opinion = p.experience(work, rng, recommended_by=who)
                verdict = ("loved" if opinion > 0.5 else "liked" if opinion > 0.15
                           else "didn't care for" if opinion > -0.3 else "hated")
                tip = f" ({who.first_name}'s tip)" if who else ""
                if not happened:
                    print(f"\n--- {now.date}, evening ---")
                    happened = True
                skill = f" (skill now {p.skill[work.id]:.1f}/10)" if work.has_skill else ""
                print(f"{p.name} {work.past} {name_of(work)}{tip} and {verdict} it.{skill}")

    clock.on("new_day", lambda now: [p.new_day() for p in town])
    clock.at("15:00", cafe)
    clock.at("20:00", evening)
    clock.run(days=args.days)

    print(f"\n{'=' * 70}\nRelationships after {args.days} days\n{'=' * 70}")
    for p in town:
        for pid, r in p.relations.items():
            if r.meetings:
                q = people[pid]
                print(f"{p.name:28s} -> {q.name:28s} {r.label:13s} warmth {r.warmth:+.2f}")

    # The most social person's card at the end
    busiest = max(town, key=lambda p: sum(r.meetings for r in p.relations.values()))
    print(f"\nCharacter card after {args.days} days:")
    print(busiest.card(catalog, clock.now, people))


if __name__ == "__main__":
    main()
