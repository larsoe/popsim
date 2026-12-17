"""
people.py - Individuals with personalities, tastes, memories, skills and
belongings.

Interests are a number per topic from -1 (hates it) to +1 (loves it).

  - Category attitude: for each category (Books, Film, Music, Board games,
    Outdoors) a person is a fan, casual, indifferent or dislikes it. Nobody
    has to like everything, and someone indifferent to films has seen few
    and has no strong opinions about them.
  - Memory: people remember WHAT they have read/watched/heard/played/done
    and HOW MUCH they liked it (opinions). Not when, and not who it came from.
  - Experience shapes taste: every experience moves the interests for its
    topics up or down, durably (it also moves their core taste).
  - Acquired taste: repeated exposure to a disliked topic slowly softens it,
    more so for open-minded people.
  - Talk is different: enthusiasm picked up in conversation moves interests
    for a while, but they drift back towards core taste unless experience
    backs it up.
  - Skill: board games and outdoor activities have a skill level 0-10 that
    grows with practice, separate from how much they enjoy it.
  - Ownership: people own books, films, records and board games, starting
    with a collection that fits their taste.
"""

import csv
import itertools
import math
import os
import random
from dataclasses import dataclass, field
from collections import Counter, deque

from gametime import GameTime, DAYS_PER_YEAR, TICKS_PER_DAY, age_in_years

CHILD_SPEED = 4               # children age this much faster than adults, until 18
from catalog import DATA_DIR, KINDS, CATEGORY_TOPICS, CATEGORY_OF

# The time stamp for money records (set by the World every step)
CLOCK = {"now": None}
LEDGER_SIZE = 1500             # (two weeks are kept: see statements.py)

_next_id = itertools.count(1)

ATTITUDES = ("fan", "casual", "indifferent", "dislike")


def clamp(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


# ---- Relationships ---------------------------------------------------------

@dataclass
class Relationship:
    """How one person feels about another. Not symmetric: A can like B
    more than B likes A. Only the result of meetings is kept (warmth and what
    they bonded over), not the meetings themselves."""
    warmth: float = 0.0                 # -1 (can't stand them) .. +1 (adores them)
    meetings: int = 0
    shared_topics: Counter = field(default_factory=Counter)   # topics they bonded over
    mentioned: set = field(default_factory=set)               # work ids already discussed
    last_met: GameTime = None
    role: str = ""                       # "partner", "dating", "flatmate", "ex" or ""
    dates: int = 0                       # dates/days together while dating
    ended: int = None                    # day they broke up (exes)

    def recent_ex(self, today, days=60):
        """Broke up with them less than `days` ago (they avoid each other)."""
        return self.role == "ex" and self.ended is not None and today - self.ended < days

    def nudge(self, delta):
        """Change warmth with diminishing returns: each step towards +1 or -1
        is smaller than the last, so close friendship takes many good meetings."""
        room = (1 - self.warmth) if delta > 0 else (1 + self.warmth)
        self.warmth = clamp(self.warmth + delta * room)

    @property
    def label(self):
        if self.role in ("partner", "dating", "flatmate"):
            return self.role
        if self.meetings == 0:
            if self.warmth <= -0.15:
                return "bad reputation"       # only heard bad things
            if self.warmth >= 0.15:
                return "good reputation"
            return "stranger"
        if self.role == "ex":
            return "ex"
        if self.warmth <= -0.15 and sum(self.shared_topics.values()) >= 3:
            return "rival"                    # much in common, but they clash
        if self.warmth <= -0.15:
            return "dislikes"
        if self.warmth < 0.15:
            return "acquaintance"
        if self.warmth < 0.45:
            return "friendly"
        if self.warmth < 0.7:
            return "friend"
        return "close friend"


# ---- Person ---------------------------------------------------------------

@dataclass(eq=False)
class Person:
    first_name: str
    last_name: str
    sex: str
    born: GameTime
    # Personality, 0..1
    openness: float          # how much others' enthusiasm and new experiences change them
    agreeableness: float     # polite even when bored / disagreeing
    extraversion: float      # talks about own passions vs. adapting to the listener
    id: int = field(default_factory=lambda: next(_next_id))
    attitude: dict = field(default_factory=dict)       # kind -> fan/casual/indifferent/dislike
    interests: dict = field(default_factory=dict)      # topic -> -1..1 (current)
    core: dict = field(default_factory=dict)           # topic -> -1..1 (lasting taste)
    opinions: dict = field(default_factory=dict)       # work id -> -1..1 (what they remember)
    favourites: list = field(default_factory=list)     # work ids
    owned: set = field(default_factory=set)            # work ids (activities: their gear)
    got: dict = field(default_factory=dict)            # work id -> (day, how) for things got in town
    party: str = None                                  # politics.PARTIES member
    leanings: dict = field(default_factory=dict)       # party -> 0..1 (how much they like it)
    politics: float = 0.0                              # how much they care about politics
    faith: str = None                                  # religion.FAITHS, or None
    devotion: float = 0.0                              # 0 casual .. 1 devout
    faith_pull: float = 0.0                            # a friend's faith rubbing off
    hunger: float = 0.3                                # 0 just eaten .. 1 starving (food.py)
    tax_owed: float = 0.0                              # income tax since the last tax day
    fitness: float = -1.0                              # 0..1 (health.py; -1 = not set up yet)
    illness: list = None                               # [kind, until day, stays home, seen a doctor]
    injury: list = None                                # [what, until day, seen a doctor]
    condition: str = None                              # a long-term condition (made up)
    checkup_day: int = 0
    reputation: float = 0.5                            # 0..1, what the town says about them (gossip.py)
    photos: list = field(default_factory=list)         # their best photos: [(quality 0-10, title, day)]
    # Family (family.py): ids of people in town or of relatives elsewhere (family.Kin)
    mother: int = None
    father: int = None                                 # (None: unknown, or a donor)
    adopted: bool = False
    fast: bool = False                                 # born in town: ages 4x until 18
    wants_kids: float = 0.5                            # 0..1
    pregnant: int = None                               # due day
    died: object = None                                # GameTime of death
    death_cause: str = ""
    grief: dict = field(default_factory=dict)          # person id -> day the worst grief eases
    ledger: deque = field(default_factory=lambda: deque(maxlen=LEDGER_SIZE))
    # ^ every payment: (GameTime, kr (+ in, - out), what, where, kind) - kind "transfer" for savings
    skill: dict = field(default_factory=dict)          # work id -> 0..10 (games, activities)
    practice_count: dict = field(default_factory=dict) # work id -> times done
    exposure: Counter = field(default_factory=Counter) # topic -> number of experiences
    acquiring: dict = field(default_factory=dict)      # topic -> value when the taste started to turn
    wishlist: list = field(default_factory=list)       # work ids someone recommended
    recommended_by: dict = field(default_factory=dict) # pending tips only: work id -> person
    relations: dict = field(default_factory=dict)      # person id -> Relationship
    # State of mind and wallet
    mood: float = 0.0          # -1 (miserable) .. +1 (happy)
    mood_base: float = 0.1     # where mood settles
    energy: float = 0.8        # 0 (exhausted) .. 1 (rested)
    money: float = 0.0         # kr in their everyday account
    savings: float = 0.0       # kr in their savings account (earns interest)
    thrift: float = 0.5        # 0 = spends freely, 1 = saves whatever they can
    heartbreak_until: int = 0  # day until which they're not ready to date again
    attraction: frozenset = frozenset()   # which sexes they can fall for

    # ---- basics ----

    @property
    def name(self):
        return f"{self.first_name} {self.last_name}"

    def age(self, now):
        if self.died is not None:
            now = self.died
        if self.fast:                                  # (childhood runs 4x faster: family.py)
            d = now.total_days - self.born.total_days
            y = d * CHILD_SPEED / DAYS_PER_YEAR
            if y < 18:
                return max(0, int(y))
            return 18 + int((d - 18 * DAYS_PER_YEAR / CHILD_SPEED) / DAYS_PER_YEAR)
        return age_in_years(self.born, now)

    def interest(self, topic):
        return self.interests.get(topic, 0.0)

    def knows(self, work):
        return work.id in self.opinions

    def owns(self, work):
        return work.id in self.owned

    def is_indifferent(self, work):
        return self.attitude.get(work.kind) == "indifferent"

    def rel(self, other):
        if other.id not in self.relations:
            self.relations[other.id] = Relationship()
        return self.relations[other.id]

    # ---- taste ----

    def judge(self, work, rng):
        """What would this person think of a work? Based on how much they like
        its topics (including the category itself), plus personal randomness."""
        topics = sorted(work.topics)
        base = math.fsum(self.interest(t) for t in topics) / len(topics)
        best = max(self.interest(t) for t in topics)
        worst = min(self.interest(t) for t in topics)
        return clamp(0.5 * base + 0.35 * best + 0.15 * worst + rng.gauss(0, 0.2))

    # Rates of change
    EXPERIENCE_SHIFT = 0.1   # how much one experience moves the taste for its topics
    # A song is a smaller experience than a book or a film
    EXPERIENCE_WEIGHT = {"book": 1.0, "film": 1.0, "song": 0.35, "game": 0.6, "activity": 0.6}
    ACQUIRE_RATE = 0.012     # acquired taste: softening per exposure (x openness, x exposures)
    ACQUIRE_CAP = 8          # exposures beyond this don't speed it up further

    def _shift(self, topic, delta):
        """A lasting change of taste: moves both current interest and core."""
        self.interests[topic] = clamp(self.interest(topic) + delta)
        self.core[topic] = clamp(self.core.get(topic, 0.0) + delta)

    def experience(self, work, rng, recommended_by=None):
        """Read, watch, listen to, play or do something. Returns the opinion.

        - The person remembers it, and how much they liked it.
        - Their taste for its topics moves with the opinion.
        - Disliked topics soften a little with every exposure (acquired taste).
        - For games and activities, it's practice: skill goes up.
        - The person who recommended it is liked more or less for it.
        """
        opinion = self.judge(work, rng)
        if recommended_by is not None:
            opinion = clamp(opinion + 0.15 * self.rel(recommended_by).warmth)
        if self.knows(work):                         # second time: memory weighs in
            opinion = clamp(0.6 * self.opinions[work.id] + 0.4 * opinion)
        self.opinions[work.id] = opinion

        for t in work.topics:
            before = self.interest(t)
            self.exposure[t] += 1
            weight = self.EXPERIENCE_WEIGHT[work.kind]
            delta = self.EXPERIENCE_SHIFT * opinion * weight
            if before < 0:                           # acquired taste
                self.acquiring.setdefault(t, before)
                delta += (self.openness * self.ACQUIRE_RATE * weight
                          * min(self.exposure[t], self.ACQUIRE_CAP))
            self._shift(t, delta)
            if t in self.acquiring and self.interest(t) >= 0.1:
                del self.acquiring[t]                # taste acquired

        if work.has_skill:
            self.practice(work, rng)
        if opinion > 0.75 and work.id not in self.favourites:
            self.favourites.append(work.id)

        # Indifference ends once someone has tried a few things in a category
        if self.attitude.get(work.kind) == "indifferent":
            tried = sum(1 for w in self.opinions if w.startswith(work.kind + ":"))
            if tried >= 5:
                self.attitude[work.kind] = "casual"

        if work.id in self.wishlist:
            self.wishlist.remove(work.id)
        who = self.recommended_by.pop(work.id, recommended_by)
        if who is not None:
            self.rel(who).nudge(0.1 * opinion)
        return opinion

    # ---- skill ----

    LEARNING_RATE = 0.06     # share of the remaining distance to 10 gained per practice

    def practice(self, work, rng):
        n = self.practice_count.get(work.id, 0) + 1
        self.practice_count[work.id] = n
        s = self.skill.get(work.id, 0.0)
        self.skill[work.id] = min(10.0, s + (10 - s) * self.LEARNING_RATE * rng.uniform(0.7, 1.3))
        return self.skill[work.id]

    @staticmethod
    def skill_word(s):
        if s < 1.5:
            return "beginner"
        if s < 4:
            return "novice"
        if s < 6.5:
            return "decent"
        if s < 8.5:
            return "skilled"
        return "expert"

    # ---- daily ----

    WARMTH_FADE = 0.02      # friendships cool off when people don't keep them up
    CORE_PULL = 0.02        # talk-driven changes drift back towards core taste

    MOOD_SETTLE = 0.3       # share of the way back to mood_base each day
    FRIEND_BUDGET = (3, 8)  # close friendships someone can keep up (introvert .. extravert)

    # ---- money (every payment is recorded: see the Money page of the diary) ----

    def _record(self, amount, what, where, kind):
        if amount:
            self.ledger.append((CLOCK["now"], round(amount, 2), what, where, kind))

    def spend(self, amount, what, where=None, kind=None):
        """Pay `amount` kr for `what` (at `where`: a place name or None)."""
        self.money -= amount
        self._record(-amount, what, where, kind or "expense")

    def receive(self, amount, what, where=None, kind=None):
        self.money += amount
        self._record(amount, what, where, kind or "income")

    def save(self, amount, what="Put into savings"):
        """Move money between the pocket and savings (negative: take out)."""
        self.money -= amount
        self.savings += amount
        self._record(-amount, what if amount > 0 else "Took out of savings", None, "transfer")

    def new_day(self):
        """Call once per game day."""
        # Nobody can keep up with everyone: beyond their budget, the weakest
        # friendships fade faster
        lo, hi = self.FRIEND_BUDGET
        budget = lo + round((hi - lo) * self.extraversion)
        close = sorted((r for r in self.relations.values()
                        if r.warmth > 0.45 and r.role not in ("partner", "dating", "flatmate")),
                       key=lambda r: -r.warmth)
        for r in close[budget:]:
            r.warmth *= 0.92
        for r in self.relations.values():
            if r.role in ("partner", "dating"):
                continue                     # partners see each other daily; no fading
            if r.warmth > 0:
                r.warmth *= 1 - self.WARMTH_FADE
            elif r.warmth > -0.3:
                r.warmth *= 1 - self.WARMTH_FADE / 6     # dislikes linger
            else:
                r.warmth *= 1 - self.WARMTH_FADE / 20    # real grudges hardly fade
        self.mood += (self.mood_base - self.mood) * self.MOOD_SETTLE
        for t, v in self.interests.items():
            self.interests[t] = v + (self.core.get(t, 0.0) - v) * self.CORE_PULL

    def change_mood(self, delta):
        self.mood = clamp(self.mood + delta)

    @property
    def mood_word(self):
        m = self.mood
        return ("miserable" if m < -0.5 else "down" if m < -0.15 else "okay" if m < 0.2
                else "good" if m < 0.5 else "great")

    @property
    def effective_agreeableness(self):
        """Bad moods make people shorter with others."""
        return max(0.0, min(1.0, self.agreeableness + 0.15 * self.mood))

    # ---- describing ----

    def top_interests(self, n=6):
        items = [(t, v) for t, v in self.interests.items() if t not in CATEGORY_TOPICS and v > 0.2]
        return sorted(items, key=lambda kv: -kv[1])[:n]

    def dislikes(self, n=4):
        items = [(t, v) for t, v in self.interests.items() if t not in CATEGORY_TOPICS and v < -0.2]
        return sorted(items, key=lambda kv: kv[1])[:n]

    def acquiring_tastes(self):
        """Topics that started out disliked and have clearly softened."""
        return [(t, start, self.interest(t)) for t, start in self.acquiring.items()
                if self.interest(t) > start + 0.03 and self.exposure[t] >= 3]

    def card(self, catalog, now, people=None):
        """Character card. `people` (id -> Person) is needed to name relationships."""
        W = 78

        def bar(v, width=8):
            n = round(abs(v) * width)
            return ("█" if v > 0 else "▁") * n

        out = ["═" * W,
               f" {self.name.upper()}, {self.age(now)}, {self.sex.lower()}".ljust(W - 34)
               + f"{now.date} ".rjust(34),
               "═" * W,
               f" Personality   openness {self.openness:.2f} · agreeableness "
               f"{self.agreeableness:.2f} · extraversion {self.extraversion:.2f}"]

        out.append(" Categories    " + " · ".join(
            f"{CATEGORY_OF[k]}: {self.attitude[k]}" for k in KINDS))

        loves, hates = self.top_interests(), self.dislikes()
        out.append("")
        out.append(f" {'LOVES':46s}{'DISLIKES' if hates else ''}")
        for i in range(max(len(loves), len(hates))):
            left = (f"   {loves[i][0][:24]:24s} {bar(loves[i][1]):8s} {loves[i][1]:+.2f}"
                    if i < len(loves) else "")
            right = (f"{hates[i][0][:22]:22s} {bar(hates[i][1], 4):4s} {hates[i][1]:+.2f}"
                     if i < len(hates) else "")
            out.append(f"{left:46s}{right}")
        acq = self.acquiring_tastes()
        if acq:
            out.append("")
            out.append(" ACQUIRING A TASTE FOR")
            for t, start, now_v in acq[:3]:
                out.append(f"   {t[:24]:24s} {start:+.2f} → {now_v:+.2f}  ({self.exposure[t]} exposures)")

        favs = [catalog.works[w] for w in self.favourites]
        if favs:
            out.append("")
            out.append(" FAVOURITES")
            for kind in KINDS:
                mine = [w for w in favs if w.kind == kind]
                if mine:
                    label = {"book": "Book", "film": "Film", "song": "Song",
                             "game": "Game", "activity": "Outdoor"}[kind]
                    best = max(mine, key=lambda w: self.opinions[w.id])
                    more = f"  (+{len(mine) - 1})" if len(mine) > 1 else ""
                    out.append(f"   {label:8s}{str(best)[:62]}{more}")

        out.append("")
        out.append(f" {'EXPERIENCED':22s}{'loved':>7s}{'liked':>7s}{'meh':>6s}{'disliked':>10s}")
        for kind, (cat_name, *_rest) in KINDS.items():
            ops = [o for w, o in self.opinions.items() if w.startswith(kind + ":")]
            if not ops:
                continue
            buckets = [sum(o > 0.5 for o in ops), sum(0.15 < o <= 0.5 for o in ops),
                       sum(-0.15 <= o <= 0.15 for o in ops), sum(o < -0.15 for o in ops)]
            out.append(f"   {cat_name:14s}{len(ops):4d}   {buckets[0]:5d}{buckets[1]:7d}"
                       f"{buckets[2]:6d}{buckets[3]:9d}")

        skilled = sorted(self.skill.items(), key=lambda kv: -kv[1])
        if skilled:
            out.append("")
            out.append(f" {'SKILLS':46s}ENJOYS")
            for wid, s in skilled[:5]:
                w = catalog.works[wid]
                enjoy = self.opinions.get(wid, 0.0)
                note = ""
                if s >= 6.5 and enjoy < 0.3:
                    note = "  (good at it, not that into it)"
                elif s < 3 and enjoy > 0.6:
                    note = "  (keen beginner)"
                out.append(f"   {w.title[:24]:24s} {bar(s / 10, 6):6s} {s:4.1f}/10   {enjoy:+.2f}{note}")

        if self.owned:
            counts = Counter(w.split(":")[0] for w in self.owned)
            names = {"book": "books", "film": "films", "song": "records", "game": "board games"}
            out.append("")
            out.append(" COLLECTION   " + " · ".join(f"{counts[k]} {names[k]}" for k in names if counts[k]))
            games = [catalog.works[w].title for w in self.owned if w.startswith("game:")]
            if games:
                out.append("   Owns: " + ", ".join(sorted(games)))

        rels = [(pid, r) for pid, r in self.relations.items() if r.meetings]
        if rels and people:
            out.append("")
            out.append(" RELATIONSHIPS")
            for pid, r in sorted(rels, key=lambda x: -x[1].warmth)[:6]:
                bonded = ", ".join(t for t, _ in r.shared_topics.most_common(2))
                bonded = f"   bonded over: {bonded}" if bonded else ""
                out.append(f"   {people[pid].name[:22]:22s} {r.label:13s} {r.warmth:+.2f}{bonded}")
        out.append("═" * W)
        return "\n".join(out)


# ---- Creating people -------------------------------------------------------

def _load_weighted(filename):
    """Read a name CSV (Navn, Antall) once -> (names, weights)."""
    with open(os.path.join(DATA_DIR, filename), encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("Navn")]
    return [r["Navn"].strip() for r in rows], [int(r["Antall"]) for r in rows]


def _load_ages():
    """alder.csv has age bands like '20-44 år' -> list of ((lo, hi), weight)."""
    bands = []
    with open(os.path.join(DATA_DIR, "alder.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            label = r["alder"].replace(" år", "").replace(" eller eldre", "")
            lo, _, hi = label.partition("-")
            lo = int(lo)
            hi = int(hi) if hi else (lo + 9 if "eldre" in r["alder"] else lo)
            bands.append(((lo, hi), int(r["antall"])))
    return bands


# Sexual orientation by age: % lesbian/gay and % bisexual, from Statistics Norway's quality of
# life survey 2020 (7% LGB+ in all; 11% at 18-29, mostly bisexual; about 3% in the oldest
# groups). "Other orientation" (2.7%) counts as attracted to the other sex here.
ORIENTATION = {   # up to this age: (gay/lesbian %, bisexual %)
    24: (1.5, 5.7), 29: (2.7, 5.1), 39: (1.8, 3.0), 49: (1.3, 1.6), 66: (1.0, 0.9), 200: (0.6, 0.5),
}


class PersonFactory:
    """Creates random people. Loads the name and age data once."""

    # How likely each attitude towards a category is
    ATTITUDE_WEIGHTS = {"fan": 0.3, "casual": 0.4, "indifferent": 0.2, "dislike": 0.1}
    # Interest in the category topic itself, per attitude
    ATTITUDE_INTEREST = {"fan": (0.4, 0.8), "casual": (0.0, 0.3),
                         "indifferent": (0.0, 0.0), "dislike": (-0.8, -0.4)}
    # How many works of each kind a casual person knows, and the multiplier per attitude
    BASE_KNOWN = {"book": 25, "film": 20, "song": 45, "game": 5, "activity": 5}
    KNOWN_MULT = {"fan": 2.0, "casual": 1.0, "indifferent": 0.1, "dislike": 0.3}
    # Favourites per kind, per attitude (min, max)
    FAVOURITES = {"fan": (1, 3), "casual": (0, 1), "indifferent": (0, 0), "dislike": (0, 0)}
    # Chance to own something they know and like, per attitude
    OWN_CHANCE = {"fan": 0.6, "casual": 0.3, "indifferent": 0.03, "dislike": 0.03}
    # Average times practised for each known game/activity, per attitude
    PRACTICE_MEAN = {"fan": 14, "casual": 5, "indifferent": 1, "dislike": 2}

    def __init__(self, catalog, rng=None, adults_only=True):
        self.catalog = catalog
        self.rng = rng or random.Random()
        self.names = {
            "Male": _load_weighted("mannsnavn.csv"),
            "Female": _load_weighted("kvinnenavn.csv"),
            "last": _load_weighted("etternavn.csv"),
        }
        self.ages = _load_ages()
        if adults_only:   # children don't hang around cafés discussing Bergman
            self.ages = [((max(lo, 18), hi), w) for (lo, hi), w in self.ages if hi >= 18]
        # Topics per kind, weighted so broad topics are a bit more common as passions
        self.kind_topics = {}
        for kind, works in catalog.by_kind.items():
            counts = Counter(t for w in works for t in w.topics if t not in CATEGORY_TOPICS)
            self.kind_topics[kind] = {t: counts[t] ** 0.5 for t in sorted(counts)}

    def _pick(self, key):
        names, weights = self.names[key]
        return self.rng.choices(names, weights)[0]

    def _age(self):
        bands, weights = zip(*self.ages)
        lo, hi = self.rng.choices(bands, weights)[0]
        return self.rng.randint(lo, hi)

    def create(self, now):
        rng = self.rng
        sex = rng.choice(("Male", "Female"))
        age = self._age()
        # Born `age` years and 0-111 days before today
        days_ago = age * DAYS_PER_YEAR + rng.randrange(DAYS_PER_YEAR)
        born = GameTime(max(0, now.start_of_day().ticks - days_ago * TICKS_PER_DAY))
        p = Person(
            first_name=self._pick(sex), last_name=self._pick("last"), sex=sex, born=born,
            openness=rng.betavariate(2, 2), agreeableness=rng.betavariate(2, 2),
            extraversion=rng.betavariate(2, 2),
        )
        p.mood_base = clamp(rng.gauss(0.1, 0.2), -0.5, 0.6)
        p.mood = p.mood_base
        other = "Female" if sex == "Male" else "Male"
        gay, bi = ORIENTATION[next(k for k in sorted(ORIENTATION) if age <= k)]
        if sex == "Female":                       # (bisexuality more common among women)
            gay, bi = gay * 1.1, bi * 1.4
        else:
            gay, bi = gay * 0.85, bi * 0.6
        r = rng.random() * 100
        p.attraction = frozenset({sex} if r < gay else {sex, other} if r < gay + bi else {other})
        self._give_taste(p)
        p.core = dict(p.interests)
        return p

    def _random_topic(self, kind):
        topics, weights = zip(*self.kind_topics[kind].items())
        return self.rng.choices(topics, weights)[0]

    def _give_taste(self, p):
        rng, cat = self.rng, self.catalog

        # 1. Attitude towards each category. Everyone is a fan of something.
        for kind in KINDS:
            p.attitude[kind] = rng.choices(list(self.ATTITUDE_WEIGHTS),
                                           list(self.ATTITUDE_WEIGHTS.values()))[0]
        if "fan" not in p.attitude.values():
            p.attitude[rng.choice(list(KINDS))] = "fan"
        for kind, att in p.attitude.items():
            p.interests[CATEGORY_OF[kind]] = rng.uniform(*self.ATTITUDE_INTEREST[att])

        # 2. Core passions, mostly from categories they care about
        caring = [k for k, a in p.attitude.items() if a in ("fan", "casual")]
        kind_w = [3 if p.attitude[k] == "fan" else 1 for k in caring]
        seeds = set()
        target = rng.randint(2, 4)
        while len(seeds) < target:
            seeds.add(self._random_topic(rng.choices(caring, kind_w)[0]))
        for t in sorted(seeds):
            p.interests[t] = rng.uniform(0.5, 0.85)

        # 3. Things they can't stand (any category)
        while len([t for t, v in p.interests.items() if v < -0.35 and t not in CATEGORY_TOPICS]) < 3:
            t = self._random_topic(rng.choice(list(KINDS)))
            if t not in seeds:
                p.interests[t] = rng.uniform(-0.9, -0.4)

        # 4. Mild feelings about other things they will run into
        for _ in range(20):
            t = self._random_topic(rng.choice(list(KINDS)))
            p.interests.setdefault(t, rng.gauss(0, 0.2))

        # 5. What they have experienced. Famous works are known by more people,
        #    and people gravitate towards what they like.
        for kind, works in cat.by_kind.items():
            att = p.attitude[kind]
            n = min(len(works), round(self.BASE_KNOWN[kind] * self.KNOWN_MULT[att] * rng.uniform(0.6, 1.4)))
            if n <= 0:
                continue

            def weight(w):
                taste = math.fsum(p.interest(t) for t in w.topics) / len(w.topics)
                return w.fame * math.exp(2 * taste)

            picked = sorted(works, key=lambda w: rng.random() ** (1 / weight(w)), reverse=True)[:n]
            for w in picked:
                p.opinions[w.id] = p.judge(w, rng)

            # 6. Favourites: the best of what they know
            lo, hi = self.FAVOURITES[att]
            best = sorted(picked, key=lambda w: -p.opinions[w.id])
            for w in best[:rng.randint(lo, hi)]:
                if p.opinions[w.id] > 0.3:
                    p.opinions[w.id] = max(p.opinions[w.id], rng.uniform(0.75, 1.0))
                    p.favourites.append(w.id)
                    for t in w.topics:
                        p.interests[t] = clamp(p.interest(t) + 0.05)

            # 7. Skill from past practice (games and activities)
            if KINDS[kind][5]:
                for w in picked:
                    times = int(rng.expovariate(1 / self.PRACTICE_MEAN[att])) + 1
                    p.practice_count[w.id] = times
                    talent = rng.uniform(0.6, 1.3)
                    p.skill[w.id] = 10 * (1 - (1 - Person.LEARNING_RATE * talent) ** times)
                    if w.kind == "activity" and times >= 4:
                        p.owned.add(w.id)              # (they have the gear)

            # 8. Their collection
            if KINDS[kind][4]:
                for w in picked:
                    o = p.opinions[w.id]
                    if w.id in p.favourites or (o > 0.3 and rng.random() < self.OWN_CHANCE[att]) \
                            or rng.random() < self.OWN_CHANCE[att] / 6:
                        p.owned.add(w.id)
