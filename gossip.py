"""
gossip.py - News and rumours that travel from friend to friend, and reputations.

Stories start from things that happen (a break-up, a row, someone let go or
late for work too often, a couple who can't pay the rent, a house the bank
made them sell, a new couple, a business closing...) and are known at first
by the people involved and those who saw it. Some people also make things up
about someone they dislike, or about a café or shop.

In conversation, a story one of them knows and the other doesn't may come up
(more with talkative people). Each retelling can twist it a little - a row
becomes a screaming row, a debt grows. Hearing bad things about someone cools
the listener towards them (less if they're close friends: friends may defend
them, and tell them who's saying it - which cools them towards the teller of
a made-up story).

Reputation (0..1, 0.5 to start) goes down with bad stories that spread and up
with good ones. It colours how people warm to someone, employers' patience,
and votes for a candidate. Bad talk about a business keeps some customers
away for a while. Stories die out after a few weeks.
"""

from dataclasses import dataclass, field

# kind: (log kind, words to spot, tone, twists [mild -> wild])
SOURCES = [
    ("romance", " split up", -0.2, ["split up", "had a nasty break-up", "split up after someone cheated"]),
    ("romance", "had a row", -0.15, ["had a row", "had a screaming row", "had a row the whole street heard"]),
    ("romance", "started dating", 0.1, ["started dating", "are madly in love", "are secretly engaged"]),
    ("work", "was fired", -0.3, ["was let go", "was fired for being late", "was fired for stealing"]),
    ("business", "let", -0.1, ["is cutting staff", "is in trouble", "is about to go bust"]),
    ("business", "closed down", -0.2, ["has closed down", "closed down owing money everywhere",
                                       "closed down in disgrace"]),
    ("money", "couldn't pay the rent", -0.25, ["couldn't pay the rent", "are behind with everything",
                                                "are drowning in debt"]),
    ("money", "couldn't pay the mortgage", -0.25, ["couldn't pay the mortgage", "are losing the house",
                                                    "are broke"]),
    ("homes", "made them sell", -0.25, ["had to sell the house", "lost the house to the bank",
                                        "lost everything"]),
    ("homes", "won't fix anything", -0.15, ["won't fix anything for the tenants", "is a terrible landlord",
                                            "lets the house fall apart"]),
    ("homes", "raised the rent", -0.08, ["put the rent up", "is squeezing the tenants", "is a greedy landlord"]),
    ("faith", "disagreed about faith", -0.1, ["argued about faith", "fell out over faith",
                                              "had a shouting match about faith"]),
    ("politics", "argued about politics", -0.05, ["argued about politics", "fell out over politics",
                                                  "nearly came to blows over politics"]),
    ("ambition", "reached a goal", 0.15, ["did well for themselves", "are doing very well",
                                          "have made a fortune"]),
    ("health", "got ", -0.02, ["got hurt", "had a bad fall", "was rushed to the Health Centre"]),
]
MADE_UP = [
    ("is seeing someone behind their partner's back", -0.35),
    ("owes money all over town", -0.3),
    ("cheats at cards", -0.2),
    ("was drunk at work", -0.3),
    ("is moving away", -0.05),
    ("won a lot of money", 0.1),
]
MADE_UP_BUSINESS = ["found a hair in the soup at", "got food poisoning at", "saw a rat at",
                    "was overcharged at"]
LIFETIME = 28                 # days a story keeps going round


@dataclass(eq=False)
class Story:
    about: list               # person ids
    what: list                # versions, mild -> wild
    tone: float
    true: bool
    started: int              # day
    starter: int = None       # who made it up (made-up stories)
    business: object = None   # a Place (stories about a business)
    known: dict = field(default_factory=dict)    # person id -> version they heard (index)
    spread: int = 0

    def text(self, w, level):
        who = [w.everyone[i].person.name for i in self.about if i in w.everyone]
        if self.business is not None:
            return f"someone {self.what[level]} {self.business.name}"
        what = self.what[level]
        if len(who) == 1:
            for plural, single in (("are ", "is "), ("have ", "has ")):
                if what.startswith(plural):
                    what = single + what[len(plural):]
        return f"{' and '.join(who)} {what}"


class Gossip:
    def __init__(self, world):
        self.world = world
        self.stories = []
        for l in world.lives:
            l.person.reputation = 0.5
        self.week = {"stories": 0, "made up": 0, "retold": 0}

    def note(self, kind, text, ids):
        """A log line: is it something people would talk about?"""
        w = self.world
        for k, words, tone, twists in SOURCES:
            if k == kind and words in text and ids:
                about = [i for i in ids[:2] if i in w.everyone]
                if not about:
                    return
                s = Story(about, twists, tone, True, w.now.total_days)
                if kind == "business":
                    s.about = []
                    s.business = next((p for p in w.town.places if p.name in text), None)
                    if s.business is None:
                        return
                for pid in ids[:2]:
                    s.known[pid] = 0
                # those who were there
                where = w.everyone[ids[0]].loc if ids[0] in w.everyone else None
                if where is not None:
                    for l in w.lives:
                        if l.loc is where and l.person.id not in s.known and w.rng.random() < 0.3:
                            s.known[l.person.id] = 0
                self.stories.append(s)
                self.week["stories"] += 1
                return

    def daily(self, date):
        w, rng = self.world, self.world.rng
        today = date.total_days
        self.stories = [s for s in self.stories if today - s.started < LIFETIME]
        # Some people make things up about those they dislike
        for l in w.lives:
            p = l.person
            if l.role == "visitor" or p.agreeableness > 0.35 or rng.random() > 0.01 * (1 - p.agreeableness):
                continue
            if l.role == "child":
                continue
            foes = [pid for pid, r in p.relations.items() if r.warmth < -0.2 and pid in w.by_id
                    and w.by_id[pid].role != "child"]
            if foes and rng.random() < 0.7:
                target = rng.choice(sorted(foes))
                what, tone = rng.choice(MADE_UP)
                s = Story([target], [what, what, what], tone, False, today, starter=p.id)
            else:
                places = [pl for pl in w.town.places if pl.kind in ("cafe", "restaurant", "bar", "grocery")
                          and not pl.closed]
                place = rng.choice(places)
                s = Story([], [rng.choice(MADE_UP_BUSINESS)] * 3, -0.2, False, today, starter=p.id, business=place)
            s.known[p.id] = 0
            self.stories.append(s)
            self.week["made up"] += 1
        # Reputations drift back towards the middle
        for l in w.lives:
            l.person.reputation += 0.01 * (0.5 - l.person.reputation)

    def talk(self, a, b):
        """A story may come up: the more talkative one tells the other."""
        w, rng = self.world, self.world.rng
        teller, hearer = (a, b) if a.person.extraversion >= b.person.extraversion else (b, a)
        if rng.random() > 0.15 + 0.35 * teller.person.extraversion:
            return
        tp, hp = teller.person, hearer.person
        cands = [s for s in self.stories if tp.id in s.known and hp.id not in s.known
                 and hp.id not in s.about]
        if not cands:
            return
        # the juiciest: bad, recent, about someone the hearer knows
        def juice(s):
            k = sum(1 for i in s.about if i in hp.relations)
            return -s.tone + 0.3 * k - 0.02 * (w.now.total_days - s.started) + rng.uniform(0, 0.3)
        s = max(cands, key=juice)
        level = s.known[tp.id]
        if rng.random() < 0.2 and level < len(s.what) - 1:
            level += 1                        # the story grows in the telling
        s.known[hp.id] = level
        s.spread += 1
        self.week["retold"] += 1
        w.stats["gossip retold"] += 1
        tp.rel(hp).nudge(0.01)                # sharing gossip brings people together
        hp.rel(tp).nudge(0.01)
        text = s.text(w, level)
        if s.business is not None:
            b = w.economy.of(s.business)
            if b is not None:
                b.reputation = max(0.0, b.reputation - 0.02)
            hearer.shunned = getattr(hearer, "shunned", {})
            if s.tone < 0:
                hearer.shunned[s.business.id] = w.now.total_days + 14
            w.diary(hearer, f"Heard from {tp.first_name} that {text}")
            return
        bad = s.tone * (1.0 + 0.5 * level)
        for pid in s.about:
            subj = w.everyone.get(pid)
            if subj is None:
                continue
            sp = subj.person
            sp.reputation = min(1.0, max(0.0, sp.reputation + 0.015 * bad))
            r = hp.rel(sp)
            if r.warmth > 0.5 and bad < 0:
                # a good friend defends them, and may tell them who is saying it
                hp.rel(tp).nudge(-0.04)
                if pid in w.by_id and rng.random() < 0.3:
                    w.diary(subj, f"{hp.first_name} heard {tp.first_name} saying that {text}")
                    sp.rel(tp).nudge(-0.08)
                    if not s.true and s.starter is not None and s.starter in w.everyone:
                        sp.rel(w.everyone[s.starter].person).nudge(-0.15)
            else:
                r.nudge(0.03 * bad)
        w.diary(hearer, f"Heard from {tp.first_name} that {text}")

    def shuns(self, life, place):
        """Bad talk about a place keeps them away for a while."""
        sh = getattr(life, "shunned", None)
        return bool(sh) and sh.get(place.id, -1) >= self.world.now.total_days

    def about(self, l):
        """Stories going round about someone (for the panel)."""
        w = self.world
        out = []
        for s in self.stories:
            if l.person.id in s.about:
                level = max(s.known.values()) if s.known else 0
                out.append((len(s.known), s.what[level], s.true))
        out.sort(key=lambda t: -t[0])
        return out

    def reputation_word(self, p):
        r = p.reputation
        return ("well thought of" if r > 0.7 else "well liked" if r > 0.58 else "talked about" if r < 0.3
                else "a bit talked about" if r < 0.42 else "ordinary")
