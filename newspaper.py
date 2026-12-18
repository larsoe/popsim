"""
newspaper.py - The town's weekly newspaper, out every Monday morning.

The paper collects the week's news as it happens (World.log passes everything
on to note()), and on Monday publish() turns it into an issue: a front-page
story, then sections (town talk, goals reached, business, comings and goings,
homes and rent, courses, the weekend boat, buses, birthdays, the hotel, the
weather and what's on this week). Every issue is kept in `issues` (the
archive). Each item is (text, [person ids]) so the viewer can make the names
clickable.
"""

import random
import re
from collections import Counter
from dataclasses import dataclass, field

from gametime import DAYS_PER_SEASON
from social import WEEKDAY_NAMES

NAME = "The Harbour Post"
MAX_ITEMS = 7
HEADLINES = {
    "back": ["Back together!", "Second time lucky?", "Love finds a way back"],
    "move_in": ["A couple sets up home", "Moving in together", "Two names on one door"],
    "dating": ["Love is in the air", "A new romance", "Hearts aflutter"],
    "goal": ["A dream come true", "Hard work pays off", "Made it!", "Goal reached"],
    "new_business": ["New business in town", "Open for business", "A fresh start on the high street"],
    "job_loss": ["Job losses", "Hard times at work", "Staff let go"],
    "arrival": ["Welcome to town", "A new face in town", "New neighbours"],
    "farewell": ["A farewell", "Leaving town", "Goodbye, and good luck"],
    "hard_times": ["Hard times", "Rent troubles", "A difficult move"],
    "boat": ["All aboard!", "Anchors aweigh", "Weekend at sea", "Off to sea"],
    "win": ["Gulls fly high", "Victory for the Gulls", "Gulls win again"],
    "loss": ["Gulls grounded", "A tough day for the Gulls", "Defeat for the Gulls"],
    "final_win": ["CHAMPIONS!", "The Gulls win the league!"],
    "final_loss": ["So close: Gulls lose the final", "Heartbreak in the final"],
    "campaign": ["The race for mayor is on", "Election fever", "Who will run the town?"],
    "debate": ["Sparks fly at the debate", "Debate night", "Face to face at the Town Hall"],
    "cuts": ["The mayor makes cuts", "Money runs out at the Town Hall"],
    "decisions": ["The new mayor gets to work", "First decisions at the Town Hall"],
    "sold": ["Sold!", "New owners", "Keys handed over"],
    "litter": ["New arrivals!", "Puppy love", "A litter in town"],
    "faith": ["A change of heart", "Finding faith", "A new path"],
    "national": ["Flags out for National Day", "A town in its Sunday best", "Hurrah for National Day!"],
    "festival": ["Harbour Festival rocks the square", "Festival fever", "Music all weekend"],
}


@dataclass
class Issue:
    number: int
    date: object                           # GameTime (Monday morning)
    headline: str = ""
    lead: tuple = ("", [])                 # (text, ids)
    also: list = field(default_factory=list)
    sections: list = field(default_factory=list)   # [(title, [(text, ids)])]


class Newspaper:
    def __init__(self, world):
        self.world = world
        self.week = []                     # (GameTime, kind, text, ids) since the last issue
        self.issues = []
        self._stats = Counter()

    def note(self, when, kind, text, ids):
        if kind in ("paper", "day", "talk", "plans", "culture", "games", "hobby", "clubs", "shop", "work", "friction"):
            return
        self.week.append((when, kind, text, list(ids)))

    # ---- making an issue ----

    def publish(self, date):
        w = self.world
        if not self.week and self.issues:
            return None
        issue = Issue(len(self.issues) + 1, date)
        stories = []                        # (score, headline, text, ids)
        sec = {}

        def add(title, text, ids=()):
            sec.setdefault(title, []).append((text, list(ids)))

        today = date.total_days
        pick = random.Random(f"{w.seed}-paper-{issue.number}")

        def H(kind):
            return pick.choice(HEADLINES[kind])

        birthdays = []
        counts = Counter()
        holiday = []
        for t, kind, text, ids in self.week:
            if kind == "romance":
                if "had a row" in text:
                    counts["rows"] += 1
                    continue
                if "is jealous" in text:
                    counts["jealous"] += 1
                    continue
                add("Town talk", text, ids)
                if " split up" in text:
                    a, b = text.split(" and ", 1)[0], text.split(" and ", 1)[1].split(" split up")[0]
                    stories.append((6, f"{a} and {b} split up", text, ids))
                elif "got back together" in text:
                    stories.append((6, H("back"), text, ids))
                elif "moved in together" in text:
                    stories.append((5, H("move_in"), text, ids))
                elif "started dating" in text:
                    stories.append((3, H("dating"), text, ids))
            elif kind == "ambition":
                add("Goals reached", text.replace(" reached a goal:", ""), ids)
                stories.append((3.5, H("goal"), text.replace(" reached a goal:", ""), ids))
            elif kind == "business":
                if text.startswith("FOR SALE:") or text.startswith("SOLD:") or "handed" in text:
                    add("Business", text, ids)
                    if text.startswith("SOLD:"):
                        stories.append((5, f"{text[6:].split(' has been sold')[0]} changes hands", text, ids))
                elif "closed down" in text:
                    add("Business", text, ids)
                    stories.append((10, f"{text.split(' has closed down')[0]} closes its doors", text, ids))
                elif "used to be" in text:
                    add("Business", text, ids)
                    stories.append((8, H("new_business"), text, ids))
                elif "let" in text and "go" in text:
                    add("Business", text, ids)
                    stories.append((4, H("job_loss"), text, ids))
                elif "hiring" in text:
                    add("Business", text, ids)
                elif "sold out" in text or "shelves empty" in text or "wanted" in text:
                    counts["sold out"] += 1
            elif kind == "life":
                m = re.match(r"(.+) turned (\d+)$", text)
                if m:
                    birthdays.append((m.group(1), int(m.group(2)), ids))
                elif "moved to town" in text:
                    add("Comings and goings", text, ids)
                    stories.append((3, H("arrival"), text, ids))
                elif "moved away from town" in text:
                    add("Comings and goings", text, ids)
                    stories.append((3, H("farewell"), text, ids))
                elif "retired" in text:
                    add("Comings and goings", text, ids)
                elif " moved from " in text:
                    add("Homes and rent", text, ids)
                    if "Westhill Court" in text:
                        stories.append((4.5, H("hard_times"), text, ids))
                elif " moved to " in text:
                    add("Homes and rent", text, ids)
                else:
                    add("Jobs", text, ids)
            elif kind == "money":
                if "couldn't pay the rent" in text:
                    add("Homes and rent", text, ids)
                elif "loan" in text:
                    add("Business", text, ids)
            elif kind == "study":
                if "now has" in text or "started" in text or "dropped out" in text or "gave up" in text:
                    add("Courses and degrees", text, ids)
            elif kind == "boat":
                if "booked" in text:
                    counts["booked"] += len(ids)
                else:
                    add("The weekend boat", text, ids)
                if "left the Harbour" in text:
                    stories.append((2.5, H("boat"), text, ids))
            elif kind == "holiday":
                names = [w.everyone[i].person.first_name for i in ids if i in w.everyone]
                if not names:                     # (they have left town since)
                    continue
                who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
                holiday.append((f"On holiday, {who}: {text.replace('Holiday: ', '')}", ids))
            elif kind == "visitors":
                if "checked out" in text or "packed up the tent" in text:
                    counts["guests"] += 1
            elif kind == "events":
                if "is teaching" in text or "class" in text.lower() or "exhibition" in text:
                    add("Arts", text, ids)
                elif "cancelled" in text or text.startswith("No ") or "organising" in text:
                    add("What's on", text, ids)
                elif "turned away" in text:
                    add("What's on", text, ids)
            elif kind == "politics":
                add("Politics", text, ids)
                if "campaign has started" in text:
                    stories.append((6, H("campaign"), text, ids))
                elif "debate" in text:
                    stories.append((6.5, H("debate"), text, ids))
                elif "ended" in text:
                    stories.append((5, H("cuts"), text, ids))
                elif "first decisions" in text:
                    stories.append((5.5, H("decisions"), text, ids))
            elif kind == "neighbours":
                counts["neighbour rows"] += 1
            elif kind == "holiday":
                add("Town talk", text, ids)
                stories.append((9, "Merry Christmas!", text, ids))
            elif kind == "homes":
                if "bought a house" in text:
                    add("Homes for sale", "SOLD: " + text, ids)
                    stories.append((4, H("sold"), text, ids))
                elif "paid off" in text or "won't fix" in text or "raised the rent" in text:
                    add("Homes and rent", text, ids)
            elif kind == "health":
                if "joined" not in text:
                    add("Health", text, ids)
            elif kind == "plots":
                add("Land and building", text, ids)
                if text.startswith("SOLD:") or "opened" in text or "is finished" in text:
                    stories.append((5, text.split(":")[0] if text.startswith("SOLD") else
                                    f"New in town: {text.split(' opened ')[-1].split(',')[0]}"
                                    if "opened" in text else "A new house is finished", text, ids))
            elif kind == "family":
                if " died" in text:
                    add("Births and deaths", "† " + text, ids)
                    stories.append((7, f"{text.split(' died')[0]} has died", text, ids))
                elif "had a baby" in text or "adopted" in text:
                    add("Births and deaths", text, ids)
                    stories.append((4, f"A new baby for {text.split(' had')[0].split(' adopted')[0]}", text, ids))
                elif "funeral of" in text or "buried" in text:
                    add("Births and deaths", text, ids)
                elif "expecting" in text:
                    add("Town talk", text, ids)
                elif "inherited" in text or "turned 18" in text or "moved out of home" in text:
                    add("Comings and goings", text, ids)
            elif kind == "pets":
                if "had" in text and ("puppies" in text or "kittens" in text):
                    add("Pets", text, ids)
                    stories.append((2.6, H("litter"), text, ids))
                elif "died" in text or "new home" in text or "give" in text:
                    add("Pets", text, ids)
                elif "new" in text:
                    counts["new pets"] += 1
            elif kind == "garden":
                if "died" in text or "harvested" in text:
                    counts["garden " + ("died" if "died" in text else "harvest")] += 1
                else:
                    counts["flowers"] += 1
            elif kind == "faith":
                add("Faith", text, ids)
                if "converted" in text or "has joined" in text:
                    stories.append((3, H("faith"), text, ids))
            elif kind == "election":
                add("Politics", text, ids)
                stories.append((12, text.split(" (")[0] + (" re-elected!" if "re-elected" in text
                                                           else " is the new mayor"), text, ids))
            elif kind == "baseball":
                add("Sports", text, ids)
                if "final" in text and ("won" in text or "lost" in text):
                    stories.append((9, H("final_win") if "won the final" in text else H("final_loss"), text, ids))
                elif "beat" in text:
                    stories.append((3.2, H("win"), text, ids))
                elif "lost" in text:
                    stories.append((2.8, H("loss"), text, ids))
            elif kind == "buses":
                if "Too few" in text:
                    counts["thin days"] += 1

        garden = []
        if counts["garden harvest"]:
            garden.append(f"{counts['garden harvest']} vegetable harvests")
        if counts["flowers"]:
            garden.append(f"{counts['flowers']} bunches of flowers bought for loved ones")
        if counts["garden died"]:
            garden.append(f"{counts['garden died']} homes lost plants for want of water")
        if garden:
            add("Gardens", "This week: " + "; ".join(garden) + ".")
        st = w.stats
        flu = st["flu"] - self._stats.get("flu", 0)
        sick = st["sick days"] - self._stats.get("sick days", 0)
        if flu or sick:
            add("Health", f"{flu} people caught the flu this week" + (f"; {sick} sick days were taken" if sick else "")
                + (". Wash your hands!" if flu > 10 else "."))
        best = w.classes.weekly()
        if best is not None and best[0] >= 6:
            q, title, pid = best
            if pid in w.everyone:
                add("Arts", f"Photo of the week: '{title}' by {w.everyone[pid].person.name} ({q}/10).", [pid])
        if counts["new pets"]:
            add("Pets", f"{counts['new pets']} new pets found homes in town this week.")
        # Sports: the league table and the next game
        bb = w.baseball
        if bb.games and any(g.played for g in bb.games):
            table = bb.table()
            pos = next(i for i, r in enumerate(table) if r[0] == bb.TEAM) + 1
            rows = "; ".join(f"{i}. {t} {won}-{lost}" for i, (t, won, lost) in enumerate(table, 1))
            add("Sports", f"League table: {rows}.")
            nxt = bb.next_game()
            if nxt is not None:
                vs = nxt.away if nxt.home == bb.TEAM else nxt.home
                where = "at home" if nxt.home == bb.TEAM else f"away in {vs.split()[0]}"
                wd = WEEKDAY_NAMES[(nxt.day % DAYS_PER_SEASON) % 7]
                add("Sports", f"Next: the {bb.TEAM} play the {vs} {where} on {wd}"
                              + (" (14:00, 80 kr)" if nxt.home == bb.TEAM else "") + ".")
        # Homes for sale this week (viewing on Saturday, sold on Sunday)
        mk = w.market
        for x in sorted(mk.listings, key=lambda x: (x.sale, x.place.name)):
            if x.sale > today:
                x.in_paper = True
                wd = WEEKDAY_NAMES[(x.viewing % DAYS_PER_SEASON) % 7]
                price = f"{x.price:,.0f}".replace(",", " ")
                add("Homes for sale", f"FOR SALE: a house in {x.place.name} ({x.place.street}), asking "
                                      f"{price} kr. Viewing {wd} 11:00. Seller: {mk.seller_text(x)} "
                                      f"({x.why}).", list(x.owned.owners) if x.owned else [])
        # Politics: the poll (in the campaign) and the budget
        pol = w.politics
        e = pol.current()
        from politics import PARTIES, ELECTION_DAY
        if e is not None and e.winner is None and (today % 112) <= ELECTION_DAY:
            poll = pol.poll()
            add("Politics", "Our poll: " + ", ".join(f"{k} {v}%" for k, v in sorted(
                poll.items(), key=lambda kv: -kv[1])) + f". The town votes on Saturday, spring {ELECTION_DAY + 1}.")
        text = pol.budget_text()
        if text:
            add("Politics", text)
        # Big days of the week
        for ev in w.social.events:
            if today - 7 <= ev.day < today and not ev.cancelled and ev.kind in ("midsummer", "streetparty"):
                what = (f"{len(ev.attendees)} people gathered round the Midsummer bonfire on Sandvik Beach"
                        if ev.kind == "midsummer" else f"The {ev.name}: {len(ev.attendees)} neighbours came")
                add("Town talk", what + ".")
                if ev.kind == "midsummer":
                    stories.append((7, "Bonfire night on the beach", what, []))
            if today - 7 <= ev.day < today and not ev.cancelled and ev.kind in ("national", "festival_town"):
                kind = "national" if ev.kind == "national" else "festival"
                if kind == "festival" and not ev.name.endswith("(day 3)"):
                    continue
                if kind == "national":
                    text = f"{len(ev.attendees)} people celebrated National Day on Town Square"
                else:
                    days = [e for e in w.social.events if e.kind == "festival_town" and today - 7 <= e.day < today]
                    text = (f"The Harbour Festival drew {sum(len(e.attendees) for e in days)} visits over "
                            f"three days" + (f"; {sum(e.turned_away for e in days)} were turned away "
                                             f"when the square was full" if any(e.turned_away for e in days) else ""))
                stories.append((8.5, H(kind), text, []))
        # The front page: the biggest story of the week
        stories.sort(key=lambda s: -s[0])
        if stories:
            _, issue.headline, text, ids = stories[0]
            issue.lead = (text, ids)
            seen = {text}
            for _s, _h, text, ids in stories[1:]:
                if text not in seen and len(issue.also) < 3:
                    issue.also.append((text, ids))
                    seen.add(text)
        else:
            issue.headline = "A quiet week in town"
            issue.lead = ("Nothing much happened, and that's just how some people like it.", [])

        g = w.gossip.week
        if g["retold"]:
            add("Town talk", f"The rumour mill: {g['stories'] + g['made up']} new stories this week, retold "
                             f"{g['retold']} times" + (" - and not all of them true" if g["made up"] else "") + ".")
        w.gossip.week = {"stories": 0, "made up": 0, "retold": 0}
        heard = []
        if counts["rows"]:
            n = counts["rows"]
            heard.append(f"{n} row{'s' if n > 1 else ''} between couples")
        if counts["jealous"]:
            n = counts["jealous"]
            heard.append(f"{n} jealous moment{'s' if n > 1 else ''}")
        if heard:
            add("Town talk", "Overheard this week: " + " and ".join(heard) + ".")
        if counts["booked"]:
            add("The weekend boat", f"{counts['booked']} people booked tickets this week.")
        for text, ids in holiday[:2]:
            add("The weekend boat", text, ids)
        # Business: the week's best and worst (shops, cafés and the like)
        e = w.economy
        week = []
        for b in e.businesses.values():
            if b.public or b.kind in ("bank", "housing") or not b.open:
                continue
            h = b.history[-7:]
            if h:
                week.append((sum(d["profit"] for d in h), b))
        if len(week) >= 2:
            week.sort(key=lambda x: (x[0], x[1].name))
            best, worst = week[-1], week[0]
            add("Business", f"Best week: {best[1].name} ({best[0]:+,.0f} kr). "
                            f"Toughest: {worst[1].name} ({worst[0]:+,.0f} kr).".replace(",", " "))
        if counts["sold out"]:
            add("Business", f"Customers found something sold out {counts['sold out']} times.")
        if w.vacancies:
            titles = Counter(j.title for j in w.vacancies)
            jobs = ", ".join(f"{n} {t}" if n == 1 else f"{n} × {t}" for t, n in sorted(titles.items())[:5])
            add("Jobs", f"Situations vacant: {jobs}" + (" and more" if len(titles) > 5 else "") + ".")
        # Buses
        now = Counter(w.stats)
        delta = {k: now[k] - self._stats.get(k, 0) for k in ("bus stops", "bus stops late", "bus rides",
                                                              "late for work")}
        if delta["bus stops"]:
            on_time = 100 * (1 - delta["bus stops late"] / delta["bus stops"])
            rides = f"{delta['bus rides']:,}".replace(",", " ")
            line = f"Buses were on time (within 5 minutes) at {on_time:.0f}% of stops, with {rides} rides."
            if counts["thin days"]:
                line += f" {counts['thin days']} day{'s' if counts['thin days'] > 1 else ''} with too few drivers."
            add("Buses", line)
        if delta["late for work"]:
            add("Buses", f"People were late for work {delta['late for work']} times.")
        # Birthdays
        if birthdays:
            birthdays.sort(key=lambda b: b[0].split()[-1])
            names = ", ".join(f"{n} ({a})" for n, a, _ in birthdays[:12])
            more = f" and {len(birthdays) - 12} more" if len(birthdays) > 12 else ""
            add("Birthdays", f"Happy birthday to {names}{more}!", [i for *_, ids in birthdays for i in ids])
        # The hotel
        if counts["guests"]:
            hotel = w.visitors.hotel
            camp = w.visitors.campsite
            add("Visitors", f"{counts['guests']} visitors went home this week. Staying now: "
                         f"{len(w.visitors.guests(hotel))} at {hotel.name}, "
                         f"{len(w.visitors.guests(camp))} at {camp.name}.")
        # Weather and what's on
        days = w.history[-7:]
        if days:
            kinds = Counter(d["weather"] for d in days if d.get("weather"))
            add("Weather", "Last week: " + ", ".join(f"{k} {n} day{'s' if n > 1 else ''}"
                                                       for k, n in kinds.most_common()) + ".")
        upcoming = sorted((ev for ev in w.social.events if today <= ev.day < today + 7 and not ev.cancelled),
                          key=lambda ev: (ev.day, ev.start))
        for ev in upcoming[:5]:
            wd = WEEKDAY_NAMES[(ev.day % DAYS_PER_SEASON) % 7]
            add("What's on", f"{wd}: {ev.name} at {ev.place.name}" + (f" ({ev.price} kr)" if ev.price else ""))
        if w.showing:
            add("What's on", "At the cinema: " + ", ".join(f.short_title for f in w.showing))

        self._stats = Counter(w.stats)
        order = ["Births and deaths", "Politics", "Town talk", "Land and building", "Faith", "Sports", "Goals reached", "Business", "Jobs", "Comings and goings",
                 "Homes for sale", "Homes and rent", "Arts", "Health", "Gardens", "Pets", "Courses and degrees", "The weekend boat", "Buses", "Birthdays",
                 "Visitors", "Weather", "What's on"]
        for title in order:
            items = sec.get(title)
            if not items:
                continue
            most = 14 if title == "Homes for sale" else MAX_ITEMS
            if len(items) > most:
                rest = len(items) - (most - 1)
                items = items[:most - 1] + [(f"... and {rest} more.", [])]
            issue.sections.append((title, items))
        self.issues.append(issue)
        self.week = []
        w.log("paper", f"{NAME} no. {issue.number} is out: \"{issue.headline}\"", [])
        return issue
