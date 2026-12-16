"""
statements.py - Weekly bank statements for everyone and every business.

Every Sunday night (as Monday starts) each person and each business gets a
statement for the week, Monday to Sunday: the opening and closing balance
(pocket money, savings and what they owe the bank; for a business its cash
and loans), income and spending by category, and every payment (a business's
sales are one line a day, like a card terminal's settlement).

Statements are written to their own SQLite file next to the save
(population.db -> population_statements.db) and not kept in memory: people
and businesses only keep the last two weeks of payments. The money screen
reads old weeks back from the file. Loading an earlier save rolls the file
back to that week; a new town starts a fresh file.

    statements(town, week, kind, owner, name, start, end, opening, closing,
               savings_open, savings_close, debt_open, debt_close, income,
               spending, categories, transactions)
    -- kind: "person" / "business"; owner: person id / place id; week: the
    -- Monday's day number; categories: JSON; transactions: zlib'd JSON
"""

import json
import os
import sqlite3
import time
import zlib
from collections import deque

from gametime import GameTime, TICKS_PER_DAY

KEEP_DAYS = 14                # payments kept in memory (two weeks)

CATEGORIES = [("Rent", ("Rent",)), ("Food", ("Groceries", "Lunch", "Dinner", "Breakfast", "A meal",
                                              "Coffee", "Canteen", "Snack", "food")),
              ("Bills", ("Bills",)), ("Tax", ("Income tax", "tax")), ("Events", ("Ticket",)),
              ("Courses and classes", ("Course", "class", "Choir")), ("Stays and travel", ("night", "boat")),
              ("Faith", ("collection",)), ("Loans", ("Loan", "loan", "Mortgage", "mortgage")),
              ("Pets", ("Pet food", "pet food", "vet", "goldfish", "lead", "scratching", "bowl")),
              ("Health and fitness", ("Doctor", "gym", "Gym", "trainer", "Sick pay")),
              ("Plants and garden", ("Plant", "garden", "Flowers", "Seeds")),
              ("Homes", ("house", "House", "Repairs")),
              ("Business", ("Profit share", "Bought ", "Sold ", "Put money into")),
              ("Wages", ("Wages", "wages", "Teaching"))]


def category(what, kind):
    """A person's payment -> a category (the money screen uses this too)."""
    if kind == "transfer":
        return "Savings"
    for name, keys in CATEGORIES:
        if any(k in what for k in keys):
            return name
    return "Shopping and other" if kind in ("expense", "food") else "Other income"


def business_category(amount, what):
    if amount > 0 and what.startswith("Rent:"):
        return "Rent"
    return what.split(" (")[0].split(":")[0]


def path_for(db):
    stem, _ = os.path.splitext(db)
    return f"{stem}_statements.db"


class Statements:
    def __init__(self, world):
        self.world = world
        self.path = None                  # no file: statements aren't kept (tests, headless runs)
        self.town = f"{world.seed}-{time.time_ns()}"   # (which town the file's rows belong to)
        self.start = world.now.total_days - world.now.weekday_index      # this week's Monday
        self.opening = {}                 # (kind, id) -> (money, savings, debt) at the start of the week
        for key, bal in self._balances():
            self.opening[key] = bal

    # ---- the file ----

    def attach(self, path, fresh=False):
        """Use this file. fresh: a new town (the file starts empty); otherwise a loaded town (rows
        from later weeks, or from another town, are removed)."""
        self.path = path
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE IF NOT EXISTS statements (town TEXT, week INTEGER, kind TEXT, "
                      "owner INTEGER, name TEXT, start TEXT, end TEXT, opening REAL, closing REAL, "
                      "savings_open REAL, savings_close REAL, debt_open REAL, debt_close REAL, "
                      "income REAL, spending REAL, categories TEXT, transactions BLOB, "
                      "PRIMARY KEY (town, week, kind, owner))")
            if fresh:
                c.execute("DELETE FROM statements")
            else:
                c.execute("DELETE FROM statements WHERE town != ? OR week >= ?", (self.town, self.start))
        if fresh:
            with sqlite3.connect(path) as c:
                c.execute("VACUUM")

    def weeks(self, kind, owner):
        """[(week, start, end, income, spending, closing)], newest first."""
        if not self.path or not os.path.exists(self.path):
            return []
        with sqlite3.connect(self.path) as c:
            try:
                return c.execute("SELECT week, start, end, income, spending, closing FROM statements "
                                 "WHERE town=? AND kind=? AND owner=? ORDER BY week DESC",
                                 (self.town, kind, owner)).fetchall()
            except sqlite3.OperationalError:
                return []

    def get(self, kind, owner, week):
        """One statement as a dict (None if it isn't there)."""
        if not self.path:
            return None
        with sqlite3.connect(self.path) as c:
            row = c.execute("SELECT name, start, end, opening, closing, savings_open, savings_close, "
                            "debt_open, debt_close, income, spending, categories, transactions "
                            "FROM statements WHERE town=? AND kind=? AND owner=? AND week=?",
                            (self.town, kind, owner, week)).fetchone()
        if row is None:
            return None
        keys = ("name", "start", "end", "opening", "closing", "savings_open", "savings_close", "debt_open",
                "debt_close", "income", "spending", "categories", "transactions")
        s = dict(zip(keys, row))
        s["categories"] = json.loads(s["categories"])
        s["transactions"] = json.loads(zlib.decompress(s["transactions"]).decode())
        return s

    # ---- every Monday: last week's statements ----

    def _balances(self):
        w = self.world
        e = w.economy
        for l in w.everyone.values():
            if getattr(l, "gone", False) or l.role == "visitor":
                continue
            p = l.person
            yield ("person", p.id), (p.money, p.savings, e.person_debt(p))
        for b in e.businesses.values():
            if not b.public:                      # (public places: paid by the town, no account)
                yield ("business", b.place.id), (b.cash, 0.0, e.debt(b))

    @staticmethod
    def _day_label(day):
        return GameTime(day * TICKS_PER_DAY).date

    def snapshot(self):
        """Balances as the week ends (before Monday's first payments)."""
        w = self.world
        e = w.economy
        self._closing = {}
        for l in w.everyone.values():
            if l.role != "visitor":
                p = l.person
                self._closing[("person", p.id)] = (p.money, p.savings,
                                                   0.0 if getattr(l, "gone", False) else e.person_debt(p))
        self._marks = {}
        for b in e.businesses.values():
            if not b.public:
                self._closing[("business", b.place.id)] = (b.cash, 0.0, e.debt(b))
                # (where its ledger was, and the day's sales already in the cash but not yet a line)
                self._marks[("business", b.place.id)] = (len(b.ledger),
                                                         sum(v[0] for v in getattr(b, "sales_day", {}).values()))

    def _late(self, key, ledger, end):
        """Money for last week that reached the cash after the snapshot (Sunday's trade from
        outside town is settled on Monday morning)."""
        mark = getattr(self, "_marks", {}).get(key)
        if mark is None:
            return 0.0
        n, pending = mark
        lines = sum(x[1] for x in list(ledger)[n:] if x[0] is not None and x[0].total_days <= end)
        return lines - pending

    def week_done(self, date):
        """Called as a new week starts: write last week's statements, then keep only two weeks
        of payments in memory."""
        w = self.world
        start, end = self.start, date.total_days - 1
        if end < start:
            return
        rows = []
        e = w.economy
        who, closing = {}, {}
        for l in w.everyone.values():
            if l.role == "visitor":
                continue
            p = l.person
            gone = getattr(l, "gone", False)
            who[("person", p.id)] = (p.name, p.ledger, False, gone)
            closing[("person", p.id)] = getattr(self, "_closing", {}).get(
                ("person", p.id), (p.money, p.savings, 0.0 if gone else e.person_debt(p)))
        for b in e.businesses.values():
            if b.public:
                continue
            who[("business", b.place.id)] = (b.name, b.ledger, True, False)
            closing[("business", b.place.id)] = getattr(self, "_closing", {}).get(
                ("business", b.place.id), (b.cash, 0.0, e.debt(b)))
        self._closing = {}
        for key, (name, ledger, business, gone) in who.items():
            o = self.opening.get(key)
            c = closing[key]
            week = [x for x in ledger if x[0] is not None and start <= x[0].total_days <= end]
            c = (c[0] + self._late(key, ledger, end), c[1], c[2])
            if not week and (o is None or gone):
                continue
            if o is None:                         # (arrived during the week)
                o = (c[0] - sum(x[1] for x in week if business or x[4] != "transfer"), 0.0, 0.0)
            cats, tx = {}, []
            week.sort(key=lambda x: x[0].ticks)
            for x in week:
                if business:
                    t, amount, what, other = x[0], x[1], x[2], x[3]
                    cat = business_category(amount, what)
                else:
                    t, amount, what, other, kind = x
                    cat = category(what, kind)
                cats[cat] = round(cats.get(cat, 0.0) + amount, 2)
                tx.append((t.weekday[:3] + " " + t.clock, round(amount, 2), what, other or "", cat))
            income = sum(v for k, v in cats.items() if v > 0 and k != "Savings")
            spending = -sum(v for k, v in cats.items() if v < 0 and k != "Savings")
            rows.append((self.town, start, key[0], key[1], name, self._day_label(start), self._day_label(end),
                         round(o[0], 2), round(c[0], 2), round(o[1], 2), round(c[1], 2), round(o[2], 2),
                         round(c[2], 2), round(income, 2), round(spending, 2), json.dumps(cats),
                         zlib.compress(json.dumps(tx).encode())))
        if self.path:
            with sqlite3.connect(self.path) as con:
                con.executemany("INSERT OR REPLACE INTO statements VALUES "
                                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        w.stats["statements"] += len(rows)
        # Next week; and forget payments older than two weeks
        self.opening = {k: v for k, v in closing.items() if not who[k][3]}
        for key, (_, ledger, business, _) in who.items():   # (this morning's takings were last week's)
            if business and key in self.opening:
                o = self.opening[key]
                self.opening[key] = (o[0] + self._late(key, ledger, end), o[1], o[2])
        self._marks = {}
        self.start = date.total_days
        keep = date.total_days - KEEP_DAYS
        for _, ledger, _, _ in who.values():
            old = [x for x in ledger if x[0] is not None and x[0].total_days < keep]
            for _ in old:
                ledger.popleft()
