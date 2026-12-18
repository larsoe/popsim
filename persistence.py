"""
persistence.py - Save and load the town in an SQLite database.

    save(world, "population.db")   # in the viewer: press S
    world = load("population.db")  # in the viewer: press L, or map_view.py --load

The whole town is stored as one snapshot (so it can be resumed exactly),
and readable tables are written next to it for looking around with any
SQLite tool:

    people(id, name, sex, age, role, job, home, money, mood, energy, clubs, qualifications, course)
    businesses(place, kind, public, open, cash, stock, debt, staff, owner)
    business_days(place, day, date, sales, costs, profit, cash, customers, ...)
    loans(borrower, kind, amount, left_to_pay, per_day, missed)
    relationships(person, other, label, warmth, meetings, shared)
    events(time, kind, text)
    days(day, date, people, friends, close_friends, dislikes, couples, mood, ...)
    saves(id, saved_at, game_time, snapshot)   -- snapshots, newest last
"""

import itertools
import pickle
import sqlite3
import time

import people as people_module


def save(world, path="population.db"):
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS saves (id INTEGER PRIMARY KEY, saved_at TEXT, "
                "game_time TEXT, snapshot BLOB)")
    blob = pickle.dumps(world, protocol=pickle.HIGHEST_PROTOCOL)
    cur.execute("INSERT INTO saves (saved_at, game_time, snapshot) VALUES (?, ?, ?)",
                (time.strftime("%Y-%m-%d %H:%M:%S"), str(world.now), blob))

    # Readable tables (replaced on every save)
    for t in ("people", "relationships", "events", "days", "businesses", "business_days", "loans"):
        cur.execute(f"DROP TABLE IF EXISTS {t}")
    cur.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, sex TEXT, age INTEGER, "
                "role TEXT, job TEXT, home TEXT, money INTEGER, mood REAL, energy REAL, clubs TEXT, "
                "qualifications TEXT, course TEXT)")
    for l in world.lives:
        p = l.person
        clubs = ", ".join(c.name for c in world.social.clubs if p.id in c.members)
        cur.execute("INSERT INTO people VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (p.id, p.name, p.sex, p.age(world.now), l.role,
                     l.job.title + " at " + l.job.place.name if l.job else "",
                     l.home.name, round(p.money), round(p.mood, 2), round(p.energy, 2), clubs,
                     ", ".join(sorted(l.quals)), l.course.name if l.course else ""))
    cur.execute("CREATE TABLE relationships (person INTEGER, other INTEGER, label TEXT, "
                "warmth REAL, meetings INTEGER, shared TEXT)")
    for l in world.lives:
        for pid, r in l.person.relations.items():
            if r.meetings or abs(r.warmth) >= 0.15:
                shared = ", ".join(t for t, _ in r.shared_topics.most_common(3))
                cur.execute("INSERT INTO relationships VALUES (?,?,?,?,?,?)",
                            (l.person.id, pid, r.label, round(r.warmth, 3), r.meetings, shared))
    cur.execute("CREATE TABLE events (time TEXT, kind TEXT, text TEXT)")
    cur.executemany("INSERT INTO events VALUES (?,?,?)",
                    [(str(t), k, txt) for t, k, txt, _ in world.events])
    cur.execute("CREATE TABLE days (day INTEGER, date TEXT, people INTEGER, friends REAL, "
                "close_friends REAL, dislikes REAL, rivals REAL, couples INTEGER, mood REAL, "
                "money REAL, conversations INTEGER, bus_rides INTEGER, weather TEXT)")
    for h in world.history:
        cur.execute("INSERT INTO days VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (h["day"], h["date"], h["people"], h["friends"], h["close friends"],
                     h["dislikes"], h["rivals"], h["couples"], round(h["mood"], 3),
                     round(h["money"]), h["conversations"], h["bus rides"], h["weather"]))
    # Businesses and the bank
    e = world.economy
    cur.execute("CREATE TABLE businesses (place TEXT, kind TEXT, public INTEGER, open INTEGER, "
                "cash INTEGER, stock INTEGER, debt INTEGER, staff INTEGER, owner TEXT)")
    for b in e.businesses.values():
        staff = sum(1 for l in world.lives if l.job and l.job.place is b.place)
        owner = world.everyone[b.owner].person.name if b.owner in world.everyone else ""
        cur.execute("INSERT INTO businesses VALUES (?,?,?,?,?,?,?,?,?)",
                    (b.name, b.kind, int(b.public), int(b.open), round(b.cash), round(b.stock),
                     round(e.debt(b)), staff, owner))
    cur.execute("CREATE TABLE business_days (place TEXT, day INTEGER, date TEXT, sales INTEGER, "
                "costs INTEGER, profit INTEGER, cash INTEGER, customers INTEGER, town INTEGER, "
                "outside INTEGER, wages INTEGER)")
    for b in e.businesses.values():
        for d in b.history:
            cur.execute("INSERT INTO business_days VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (b.name, d["day"], d["date"], round(d["sales"]), round(d["costs"]),
                         round(d["profit"]), round(d["cash"]), d["customers"], round(d["town"]),
                         round(d["outside"]), round(d["wages"])))
    cur.execute("CREATE TABLE loans (borrower TEXT, kind TEXT, amount INTEGER, left_to_pay INTEGER, "
                "per_day INTEGER, missed INTEGER)")
    for ln in e.loans:
        cur.execute("INSERT INTO loans VALUES (?,?,?,?,?,?)",
                    (ln.name, ln.who, round(ln.amount), round(ln.balance), round(ln.payment),
                     ln.missed_total))
    conn.commit()
    conn.close()
    return path


def load(path="population.db"):
    conn = sqlite3.connect(path)
    row = conn.execute("SELECT snapshot FROM saves ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    if row is None:
        raise FileNotFoundError(f"no saved town in {path}")
    world = pickle.loads(row[0])
    if not hasattr(world, "economy"):
        raise ValueError(f"{path} holds a town saved by an older version (before businesses "
                         "and the bank); start a new town instead")
    if not hasattr(world, "baseball"):
        raise ValueError(f"{path} holds a town saved by an older version (before Meadowbrook, the "
                         "ballpark and the campsite: the map has changed); start a new town instead")
    if not hasattr(world, "politics") or not hasattr(world, "religion"):
        raise ValueError(f"{path} holds a town saved before politics and religion; start a new town instead")
    if not hasattr(world, "food") or not hasattr(world, "garden"):
        raise ValueError(f"{path} holds a town saved before meals and the garden centre; start a new town instead")
    if not hasattr(world, "ownership") or not hasattr(world, "statements") or not hasattr(world, "family") \
            or not hasattr(world, "plots"):
        raise ValueError(f"{path} holds a town saved before business owners and landlords; start a new town instead")
    import people
    import routine
    people.CLOCK["now"] = world.now
    routine.PETS[0] = getattr(world, "pets", None)
    routine.HEALTH[0] = getattr(world, "health", None)
    if not hasattr(world, "favourites"):                # (saved before favourites)
        world.favourites = set()
    world._special_days(world.now.start_of_day())      # (holidays and extra buses this week)
    # New people must not reuse ids of people already in the town
    top = max(world.everyone) if world.everyone else 0
    people_module._next_id = itertools.count(top + 1)
    return world


def saves(path="population.db"):
    """List of (id, saved_at, game_time)."""
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT id, saved_at, game_time FROM saves ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
