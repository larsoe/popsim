"""
baseball.py - The town's baseball team and its league.

The Harbour Gulls are townspeople who play for fun. They train at University
Ballpark on Tuesday and Thursday evenings and play on Sundays, from spring to
autumn: at home (13:00-16:30, and anyone can come and watch) or away (the team
bus leaves the ballpark at 11:30 and is back about 19:00; the players are off
the map meanwhile, like the weekend boat).

The league has six teams; the other five are simulated. Each team meets every
other team twice (home and away), and the top two play a final at the end of
autumn. Our team's strength is the skill of the players who turn up, and
skill grows with training and games. Results, the league table and the next
game are in the paper and in the ballpark's panel.
"""

import math
from dataclasses import dataclass, field

from gametime import TICKS_PER_DAY, DAYS_PER_SEASON, DAYS_PER_YEAR

H = TICKS_PER_DAY // 24

TEAM = "Harbour Gulls"
RIVALS = ["Nordvik Ravens", "Bergstad Bears", "Solhavn Suns", "Kleiva Kings", "Eikrem Eagles"]
ROSTER = 14                   # players
LINEUP = 9                    # who play
TRAINING = (1, 3)             # Tuesday, Thursday
TRAIN_TIME = (18 * H, 20 * H)
HOME_GAME = (13 * H, int(16.5 * H))     # players; fans watch 14:00-16:30
AWAY_BUS = (11 * H, int(11.5 * H))      # meet at the ballpark for the team bus
AWAY_BACK = 19 * H
TICKET = 80
# Season: Sundays from the 2nd week of spring to the last week of autumn
FIRST_SUNDAY = 13             # day of the year (0-based) of the first round
FINAL_DAY = 2 * DAYS_PER_SEASON + 27   # last Sunday of autumn ("Fall")


@dataclass
class Game:
    day: int                  # total days
    home: str
    away: str
    final: bool = False
    home_runs: int = None
    away_runs: int = None
    note: str = ""
    event: object = None      # the TownEvent for fans (our home games)

    @property
    def played(self):
        return self.home_runs is not None

    def ours(self):
        return TEAM in (self.home, self.away)

    def winner(self):
        if not self.played:
            return None
        return self.home if self.home_runs > self.away_runs else self.away

    def score(self):
        return f"{self.home_runs}-{self.away_runs}"


@dataclass
class AwayTrip:
    game: Game
    members: list = field(default_factory=list)

    @property
    def status(self):
        return f"Away with the {TEAM}, playing in {self.game.home.split()[0]} (back about 19:00)"


class Baseball:
    TEAM = TEAM

    def __init__(self, world):
        self.world = world
        self.ballpark = world.town.by_kind["stadium"][0]
        self.players = []             # person ids
        self.games = []               # this year's games
        self.year = None
        rng = world.rng
        self.rating = {t: round(rng.uniform(3.6, 6.2), 2) for t in RIVALS}
        self.trip = None
        self.trained = {}             # person id -> training sessions this year
        self.history = []             # (year, champion, our place)
        self.activity = next(a for a in world.catalog.by_kind["activity"] if a.title == "Baseball")

    # ---- the team ----

    def keen(self, l):
        p = l.person
        return p.interest("Team sports") + 0.5 * p.interest("Competition") + 0.15 * p.skill.get(self.activity.id, 0)

    def fill_roster(self):
        w = self.world
        now = w.now
        self.players = [pid for pid in self.players if pid in w.everyone
                        and not getattr(w.everyone[pid], "gone", False)]
        if len(self.players) >= ROSTER:
            return
        cands = []
        for l in w.lives:
            p = l.person
            if l.role == "visitor" or l.person.id in self.players or not 17 <= p.age(now) <= 50:
                continue
            k = self.keen(l)
            if k > 0.25:
                cands.append((k + w.rng.uniform(0, 0.3), p.id, l))
        cands.sort(key=lambda c: (-c[0], c[1]))
        for _, pid, l in cands[:ROSTER - len(self.players)]:
            self.players.append(pid)
            p = l.person
            if p.skill.get(self.activity.id, 0) < 1.0:
                p.skill[self.activity.id] = round(w.rng.uniform(1.0, 3.5), 1)
            if w.now.total_days > 0:
                w.log("baseball", f"{p.name} joined the {TEAM}", [pid], places=[self.ballpark])

    def plays(self, l):
        return l.person.id in self.players

    # ---- the season ----

    def plan_year(self, date):
        """A double round robin on Sundays from spring, and a final."""
        w = self.world
        self.year = date.year
        base = (date.total_days // DAYS_PER_YEAR) * DAYS_PER_YEAR
        teams = [TEAM] + RIVALS
        n = len(teams)
        rounds = []
        rot = teams[1:]
        for r in range(n - 1):
            order = [teams[0]] + rot
            pairs = [(order[i], order[n - 1 - i]) for i in range(n // 2)]
            pairs = [(a, b) if (r + i) % 2 == 0 else (b, a) for i, (a, b) in enumerate(pairs)]
            rounds.append(pairs)
            rot = rot[-1:] + rot[:-1]
        rounds += [[(b, a) for a, b in pairs] for pairs in rounds]
        sundays = [d for d in range(FIRST_SUNDAY, FINAL_DAY, 7)]
        self.games = []
        for day, pairs in zip(sundays, rounds):
            for home, away in pairs:
                self.games.append(Game(base + day, home, away))
        self.final_day = base + FINAL_DAY
        for g in self.games:                   # home games go in the events calendar
            if g.home == TEAM:
                self._home_event(g)
        for t in RIVALS:                       # the other teams change a bit over the winter
            self.rating[t] = round(min(7.0, max(3.0, self.rating[t] + w.rng.gauss(0, 0.4))), 2)
        self.trained = {}

    def table(self):
        """[(team, won, lost)] best first."""
        rec = {t: [0, 0, 0] for t in [TEAM] + RIVALS}      # won, lost, run difference
        for g in self.games:
            if g.played and not g.final:
                win = g.winner()
                lose = g.away if win == g.home else g.home
                rec[win][0] += 1
                rec[lose][1] += 1
                d = abs(g.home_runs - g.away_runs)
                rec[win][2] += d
                rec[lose][2] -= d
        return sorted(((t, w_, l_) for t, (w_, l_, _) in rec.items()),
                      key=lambda r: (-r[1], r[2], -rec[r[0]][2], r[0]))

    def next_game(self):
        today = self.world.now.total_days
        return next((g for g in self.games if g.ours() and not g.played and g.day >= today), None)

    def today_game(self, day):
        return next((g for g in self.games if g.ours() and g.day == day and not g.played), None)

    # ---- daily ----

    def daily(self, date):
        w = self.world
        if self.year != date.year and (date.total_days % DAYS_PER_YEAR) < FIRST_SUNDAY:
            self.plan_year(date)
        elif self.year is None:
            self.plan_year(date)
        self.fill_roster()
        today = date.total_days
        # The final: the top two
        if today == self.final_day and not any(g.final for g in self.games):
            top = [t for t, *_ in self.table()[:2]]
            g = Game(today, top[0], top[1], final=True)
            self.games.append(g)
            if g.ours() and g.home == TEAM:
                self._home_event(g)
            if g.ours():
                w.log("baseball", f"The {TEAM} are in the final! Against the "
                      f"{top[1] if top[0] == TEAM else top[0]} on Sunday", [])

    def _home_event(self, game):
        from social import TownEvent
        w = self.world
        ev = TownEvent(f"Baseball: {TEAM} vs {game.away}", "match", game.day, 14 * H, HOME_GAME[1],
                       self.ballpark, {"Team sports", "Competition"}, TICKET, True, [])
        ev.game = game
        ev.organisers = set()
        game.event = ev
        w.social.events.append(ev)

    def training_today(self, life, date):
        if not self.plays(life) or date.weekday_index not in TRAINING:
            return False
        if date.season == "Winter" or self.ballpark.closed:
            return False
        if self.world.weather.activity_factor("Baseball") < 0.3:
            return False
        return self.world.rng.random() < 0.75 * (0.5 + life.person.energy)

    def blocks(self, life, date):
        """Fixed blocks for a player today: [(priority, kind, start, end, label, data)]."""
        out = []
        if not self.plays(life) or not self.world.health.can_exercise(life.person):
            return out
        game = self.today_game(date.total_days)
        if game is not None:
            if game.event is not None and game.event.cancelled:
                pass
            elif game.home == TEAM:
                out.append((0.5, "hobby", HOME_GAME[0], HOME_GAME[1],
                            f"Playing baseball: {TEAM} vs {game.away}",
                            {"activity": self.activity.id, "team": "game"}))
            else:
                out.append((0.5, "team_bus", AWAY_BUS[0], AWAY_BUS[1],
                            f"Team bus to the {game.home}", {}))
        elif self.training_today(life, date):
            out.append((1.5, "hobby", TRAIN_TIME[0], TRAIN_TIME[1], f"Baseball training ({TEAM})",
                        {"activity": self.activity.id, "team": "training"}))
        return out

    def trained_once(self, l):
        self.trained[l.person.id] = self.trained.get(l.person.id, 0) + 1

    # ---- game days ----

    def tick(self):
        w = self.world
        today, tod = w.now.total_days, w.now.tick_of_day
        game = None
        for g in self.games:
            if g.day == today and not g.played:
                game = g
                break
        if game is None:
            return
        if game.ours() and game.home != TEAM:
            if tod == AWAY_BUS[1]:
                self._leave(game)
            elif tod == AWAY_BACK and self.trip is not None:
                self._play_all(today)
                self._back()
        elif tod == HOME_GAME[1]:
            self._play_all(today)

    def _leave(self, game):
        w = self.world
        here = [w.by_id[pid] for pid in self.players if pid in w.by_id
                and w.by_id[pid].loc is self.ballpark]
        trip = AwayTrip(game, here)
        for l in here:
            w._finish(l)
            l.away = trip
            w.lives.remove(l)
            w.by_id.pop(l.person.id, None)
            l.loc = None
            l.walk = None
            l.activity = None
        self.trip = trip
        w.log("baseball", f"The {TEAM} left for the away game in {game.home.split()[0]} "
              f"with {len(here)} players", [l.person.id for l in here], places=[self.ballpark])

    def _back(self):
        w = self.world
        trip, self.trip = self.trip, None
        for l in trip.members:
            l.away = None
            w.lives.append(l)
            w.by_id[l.person.id] = l
            l.loc = self.ballpark
            l.pos = l.prev_pos = w.place_pos(l, self.ballpark)
            l.trail = [(0.0, l.pos)]
            l.arrived = w.tick
            l.person.experience(self.activity, w.rng)
            l.person.energy = max(0.1, l.person.energy - 0.15)
            w.planner.plan_day(l, w.now.start_of_day(), w)
            l.activity = None

    def _lineup(self, game):
        """Our players in the game, best first."""
        w = self.world
        if game.home == TEAM:
            here = [w.by_id[pid] for pid in self.players if pid in w.by_id
                    and w.by_id[pid].loc is self.ballpark]
        else:
            here = list(self.trip.members) if self.trip else []
        here.sort(key=lambda l: (-l.person.skill.get(self.activity.id, 0), l.person.id))
        return here[:LINEUP]

    def strength(self, lineup):
        if not lineup:
            return 0.0
        s = sorted((l.person.skill.get(self.activity.id, 0) for l in lineup), reverse=True)
        s += [1.0] * (LINEUP - len(s))          # (missing players: the coach fills in)
        practice = sum(self.trained.get(l.person.id, 0) for l in lineup) / LINEUP
        bonus = self.world.politics.team_bonus() if hasattr(self.world, "politics") else 0.0
        return sum(s) / LINEUP + min(1.0, practice * 0.06) + bonus

    def _play_all(self, today):
        for g in self.games:
            if g.day == today and not g.played:
                self._play(g)

    def _play(self, game):
        w, rng = self.world, self.world.rng
        lineup = None
        ev = game.event
        if game.ours():
            if ev is not None and ev.cancelled:
                self.games.remove(game)
                w.log("baseball", f"The {TEAM} game against the {game.away} was rained off", [],
                      places=[self.ballpark])
                return
            lineup = self._lineup(game)
        s = {}
        for t in (game.home, game.away):
            s[t] = self.strength(lineup) if t == TEAM else self.rating[t] + rng.gauss(0, 0.3)
        h, a = s[game.home] + 0.35, s[game.away]           # home advantage
        hr = self._runs(h - a, rng)
        ar = self._runs(a - h, rng)
        while hr == ar:                                      # extra innings
            if rng.random() < 1 / (1 + math.exp(-(h - a))):
                hr += 1
            else:
                ar += 1
        game.home_runs, game.away_runs = hr, ar
        if game.final and not game.ours():
            self.history.append((self.year, game.winner(), None))
            w.log("baseball", f"The {game.winner()} won the league final, {max(hr, ar)}-{min(hr, ar)} "
                  f"against the {game.away if game.winner() == game.home else game.home}", [])
        if not game.ours():
            return
        won = game.winner() == TEAM
        other = game.away if game.home == TEAM else game.home
        ours, theirs = (hr, ar) if game.home == TEAM else (ar, hr)
        where = f"at {self.ballpark.name}" if game.home == TEAM else f"away in {other.split()[0]}"
        star = None
        if lineup:
            star = max(lineup, key=lambda l: l.person.skill.get(self.activity.id, 0) + rng.uniform(0, 3))
        what = (f"The {TEAM} beat the {other} {ours}-{theirs} {where}" if won
                else f"The {TEAM} lost {ours}-{theirs} to the {other} {where}")
        if game.final:
            what = (f"The {TEAM} won the final against the {other}, {ours}-{theirs}!" if won
                    else f"The {TEAM} lost the final {ours}-{theirs} to the {other}")
        if star is not None:
            deed = rng.choice(["hit a home run", "pitched brilliantly", "made a diving catch",
                               "stole two bases", "drove in three runs"]) if won else \
                rng.choice(["hit a home run", "made a diving catch", "never gave up"])
            what += f"; {star.person.name} {deed}"
        crowd = ""
        if ev is not None and ev.attendees:
            crowd = f" ({len(ev.attendees)} watching)"
        ids = [l.person.id for l in lineup] if lineup else []
        w.log("baseball", what + crowd, ([star.person.id] if star else []) + ids, places=[self.ballpark])
        game.note = what
        # How it feels
        for l in lineup or []:
            l.person.change_mood(0.15 if won else -0.08)
        if ev is not None:
            for pid in ev.attendees:
                if pid in w.by_id:
                    w.by_id[pid].person.change_mood(0.08 if won else -0.03)
        if game.final:
            champ = game.winner()
            place = 1 if won else 2
            self.history.append((self.year, champ, place))

    @staticmethod
    def _runs(edge, rng):
        """Runs in a game for a team that is `edge` better than the other."""
        lam = max(0.8, 4.2 + 0.9 * edge)
        # Poisson by counting
        L, k, prod = math.exp(-lam), 0, rng.random()
        while prod > L:
            k += 1
            prod *= rng.random()
        return k
