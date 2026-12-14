"""
gametime.py - Calendar and clock for the population simulator.

Based on the Stardew Valley calendar:
  * 4 seasons: Spring, Summer, Fall, Winter
  * 28 days per season -> 112 days per year
  * 7-day weeks, every season starts on a Monday
    (so day 1, 8, 15, 22 are always Mondays)
  * Time moves in 10-minute steps

Differences from Stardew Valley:
  * 24-hour clock (14:30, not 2:30 PM)
  * The day runs the full 24 hours (00:00-23:50), so the simulation
    also covers night and sleep. Stardew's day is 06:00-02:00.

All time is stored as a single integer: the number of ticks (10-minute steps)
since the start of the world (Year 1, Spring 1, 00:00). Everything else
(year, season, day, hour, minute, weekday) is calculated from that number.
This makes it trivial to save, load, compare and do arithmetic with.
"""

from dataclasses import dataclass
import re

# ---- Constants -------------------------------------------------------------

MINUTES_PER_TICK = 10
TICKS_PER_HOUR = 60 // MINUTES_PER_TICK          # 6
HOURS_PER_DAY = 24
TICKS_PER_DAY = TICKS_PER_HOUR * HOURS_PER_DAY   # 144
DAYS_PER_WEEK = 7
DAYS_PER_SEASON = 28
SEASONS = ("Spring", "Summer", "Fall", "Winter")
DAYS_PER_YEAR = DAYS_PER_SEASON * len(SEASONS)   # 112
TICKS_PER_YEAR = TICKS_PER_DAY * DAYS_PER_YEAR

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday")

# Parts of the day, used to decide what people do.
# (start hour inclusive, name). Each part runs until the next one starts.
DAY_PARTS = (
    (0,  "night"),
    (6,  "morning"),
    (10, "day"),
    (14, "afternoon"),
    (18, "evening"),
    (22, "night"),
)


# ---- GameTime --------------------------------------------------------------

@dataclass(frozen=True, order=True)
class GameTime:
    """A point in game time. Immutable: arithmetic returns a new GameTime."""
    ticks: int = 0

    # -- Building a GameTime --

    @classmethod
    def from_date(cls, year=1, season="Spring", day=1, hour=0, minute=0):
        """GameTime.from_date(1, "Summer", 14, 18, 30) -> Year 1, Summer 14, 18:30"""
        if isinstance(season, str):
            season = SEASONS.index(season.capitalize())
        if year < 1:
            raise ValueError("year starts at 1")
        if not 1 <= day <= DAYS_PER_SEASON:
            raise ValueError(f"day must be 1-{DAYS_PER_SEASON}")
        if not 0 <= hour < HOURS_PER_DAY:
            raise ValueError("hour must be 0-23")
        if minute % MINUTES_PER_TICK or not 0 <= minute < 60:
            raise ValueError(f"minute must be 0-50 in steps of {MINUTES_PER_TICK}")
        days = (year - 1) * DAYS_PER_YEAR + season * DAYS_PER_SEASON + (day - 1)
        return cls(days * TICKS_PER_DAY + hour * TICKS_PER_HOUR + minute // MINUTES_PER_TICK)

    @classmethod
    def parse(cls, text):
        """Inverse of str(): 'Year 1, Spring 3 (Wednesday) 14:30' -> GameTime"""
        m = re.match(r"Year (\d+), (\w+) (\d+).*?(\d{1,2}):(\d{2})", text)
        if not m:
            raise ValueError(f"cannot parse game time: {text!r}")
        y, s, d, h, mi = m.groups()
        return cls.from_date(int(y), s, int(d), int(h), int(mi))

    # -- Calendar parts --

    @property
    def total_days(self):          # days since world start, 0-based
        return self.ticks // TICKS_PER_DAY

    @property
    def year(self):                # 1, 2, 3 ...
        return self.total_days // DAYS_PER_YEAR + 1

    @property
    def season_index(self):        # 0-3
        return (self.total_days % DAYS_PER_YEAR) // DAYS_PER_SEASON

    @property
    def season(self):              # "Spring" ...
        return SEASONS[self.season_index]

    @property
    def day(self):                 # 1-28
        return self.total_days % DAYS_PER_SEASON + 1

    @property
    def day_of_year(self):         # 1-112
        return self.total_days % DAYS_PER_YEAR + 1

    @property
    def weekday_index(self):       # 0 = Monday ... 6 = Sunday
        return (self.day - 1) % DAYS_PER_WEEK

    @property
    def weekday(self):
        return WEEKDAYS[self.weekday_index]

    @property
    def is_weekend(self):
        return self.weekday_index >= 5

    # -- Clock parts --

    @property
    def tick_of_day(self):         # 0-143
        return self.ticks % TICKS_PER_DAY

    @property
    def hour(self):                # 0-23
        return self.tick_of_day // TICKS_PER_HOUR

    @property
    def minute(self):              # 0, 10, ... 50
        return (self.tick_of_day % TICKS_PER_HOUR) * MINUTES_PER_TICK

    @property
    def minute_of_day(self):       # 0-1430
        return self.tick_of_day * MINUTES_PER_TICK

    @property
    def day_part(self):            # "night", "morning", "day", "afternoon", "evening"
        part = DAY_PARTS[0][1]
        for start, name in DAY_PARTS:
            if self.hour >= start:
                part = name
        return part

    def is_between(self, start, end):
        """True if the clock is in [start, end). Handles ranges over midnight.
        start/end are 'HH:MM' strings:  t.is_between("22:00", "06:00")"""
        s, e = _to_minutes(start), _to_minutes(end)
        now = self.minute_of_day
        return s <= now < e if s <= e else now >= s or now < e

    # -- Arithmetic --

    def add(self, days=0, hours=0, minutes=0):
        if minutes % MINUTES_PER_TICK:
            raise ValueError(f"minutes must be a multiple of {MINUTES_PER_TICK}")
        return GameTime(self.ticks + days * TICKS_PER_DAY + hours * TICKS_PER_HOUR
                        + minutes // MINUTES_PER_TICK)

    def next_tick(self):
        return GameTime(self.ticks + 1)

    def start_of_day(self):
        return GameTime(self.total_days * TICKS_PER_DAY)

    def minutes_until(self, other):
        return (other.ticks - self.ticks) * MINUTES_PER_TICK

    # -- Display --

    @property
    def clock(self):
        return f"{self.hour:02d}:{self.minute:02d}"

    @property
    def date(self):
        return f"Year {self.year}, {self.season} {self.day} ({self.weekday})"

    def __str__(self):
        return f"{self.date} {self.clock}"


def _to_minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def age_in_years(born, now):
    """Whole game years between two GameTimes (birthday-correct)."""
    years = now.year - born.year
    if now.day_of_year < born.day_of_year:
        years -= 1
    return years


# ---- Clock: drives the simulation -------------------------------------------

class Clock:
    """
    Moves time forward one tick at a time and calls whatever functions are
    registered for each kind of event.

        clock = Clock(GameTime.from_date(1, "Spring", 1, 6, 0))
        clock.on("tick", every_ten_minutes)
        clock.on("new_day", start_of_day)
        clock.on("day_part", lambda t: print("Now it is", t.day_part))
        clock.at("12:00", lunch)
        clock.run(days=3)

    Events (each callback receives the current GameTime):
        tick        every 10 minutes
        hour        every full hour
        day_part    when morning/day/afternoon/evening/night begins
        new_day     at 00:00
        new_week    at 00:00 on Mondays
        new_season  at 00:00 on day 1 of a season
        new_year    at 00:00 on Spring 1
    """

    EVENTS = ("tick", "hour", "day_part", "new_day", "new_week", "new_season", "new_year")

    def __init__(self, start=None):
        self.now = start or GameTime()
        self._handlers = {e: [] for e in self.EVENTS}
        self._timed = {}                      # minute_of_day -> [callbacks]

    def on(self, event, func):
        if event not in self._handlers:
            raise ValueError(f"unknown event {event!r}, use one of {self.EVENTS}")
        self._handlers[event].append(func)
        return func

    def at(self, hhmm, func):
        """Call func every day at the given time, e.g. clock.at('07:30', wake_up)."""
        minute = _to_minutes(hhmm)
        if minute % MINUTES_PER_TICK:
            raise ValueError(f"time must be on a {MINUTES_PER_TICK}-minute step")
        self._timed.setdefault(minute, []).append(func)
        return func

    def _fire(self, event):
        for f in self._handlers[event]:
            f(self.now)

    def step(self):
        """Advance one tick and fire every event that applies to the new time."""
        prev = self.now
        self.now = self.now.next_tick()
        t = self.now
        if t.tick_of_day == 0:
            if t.day_of_year == 1:
                self._fire("new_year")
            if t.day == 1:
                self._fire("new_season")
            if t.weekday_index == 0:
                self._fire("new_week")
            self._fire("new_day")
        if t.day_part != prev.day_part:
            self._fire("day_part")
        if t.minute == 0:
            self._fire("hour")
        for f in self._timed.get(t.minute_of_day, ()):
            f(t)
        self._fire("tick")

    def run(self, days=0, hours=0, minutes=0, until=None):
        """Run for a duration, or until a given GameTime."""
        end = until or self.now.add(days, hours, minutes)
        while self.now < end:
            self.step()


# ---- Saving the clock in SQLite --------------------------------------------

def save_time(conn, t):
    conn.execute("CREATE TABLE IF NOT EXISTS world (key TEXT PRIMARY KEY, value)")
    conn.execute("INSERT OR REPLACE INTO world (key, value) VALUES ('ticks', ?)", (t.ticks,))
    conn.commit()


def load_time(conn, default=None):
    conn.execute("CREATE TABLE IF NOT EXISTS world (key TEXT PRIMARY KEY, value)")
    row = conn.execute("SELECT value FROM world WHERE key = 'ticks'").fetchone()
    return GameTime(int(row[0])) if row else (default or GameTime())


# ---- Demo -------------------------------------------------------------------

if __name__ == "__main__":
    clock = Clock(GameTime.from_date(1, "Winter", 27, 20, 0))
    clock.on("day_part", lambda t: print(f"  {t.clock}  {t.day_part} begins"))
    clock.on("new_day", lambda t: print(f"\n== {t.date} =="))
    clock.on("new_season", lambda t: print(f"   ** {t.season} has arrived **"))
    clock.on("new_year", lambda t: print(f"   ** Happy new year {t.year}! **"))
    clock.at("12:00", lambda t: print(f"  {t.clock}  lunch"))

    print(f"Start: {clock.now}")
    clock.run(days=2)
    print(f"\nEnd:   {clock.now}")
