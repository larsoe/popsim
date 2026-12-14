"""
weather.py - Daily weather.

Each day has one kind of weather (sunny, cloudy, rain, snow, storm) and a
temperature, drawn from the season. Weather tends to persist: tomorrow is
like today half of the time. Snow builds up a snow cover that melts when it
gets warmer, and lakes freeze when it is cold enough.

Weather changes what people want to do:
  - rain and storms keep people indoors (cafés, cinema, home)
  - skiing and sledding need snow on the ground, skating and ice fishing ice
  - swimming, beach volleyball and picnics need warm, dry days
  - sunshine lifts the mood a little; rain dampens it
"""

from dataclasses import dataclass

KINDS = ("sunny", "cloudy", "rain", "snow", "storm")

SEASON = {
    #          sunny cloudy rain snow storm   base temp
    "Spring": ((0.35, 0.35, 0.27, 0.01, 0.02), 9),
    "Summer": ((0.55, 0.25, 0.17, 0.00, 0.03), 19),
    "Fall":   ((0.20, 0.35, 0.37, 0.02, 0.06), 8),
    "Winter": ((0.20, 0.30, 0.10, 0.35, 0.05), -3),
}

NEEDS_SNOW = {"Cross-country skiing", "Alpine skiing", "Snowshoeing", "Sledding"}
NEEDS_ICE = {"Ice skating", "Ice fishing"}
NEEDS_WARM = {"Sea swimming", "Beach volleyball", "Picnicking"}
RAIN_OK = {"Fishing", "Winter bathing", "Birdwatching"}

ICONS = {"sunny": "Sunny", "cloudy": "Cloudy", "rain": "Rain", "snow": "Snow", "storm": "Storm"}


@dataclass
class Weather:
    kind: str = "cloudy"
    temp: int = 8
    snow_cover: int = 0       # days of snow on the ground
    ice: bool = False

    @property
    def wet(self):
        return self.kind in ("rain", "storm")

    def label(self):
        extra = ", snow on the ground" if self.snow_cover and self.kind != "snow" else ""
        extra += ", lakes frozen" if self.ice else ""
        return f"{ICONS[self.kind]}, {self.temp}°C{extra}"

    def activity_factor(self, title):
        """How the weather changes the appeal of an outdoor activity (0 = impossible)."""
        if self.kind == "storm":
            return 0.0
        if title in NEEDS_SNOW:
            return 1.4 if self.snow_cover else 0.0
        if title in NEEDS_ICE:
            return 1.3 if self.ice else 0.0
        if title in NEEDS_WARM:
            if self.wet or self.temp < 15:
                return 0.0
            return 1.6 if self.kind == "sunny" and self.temp >= 18 else 0.8
        if self.wet:
            return 0.6 if title in RAIN_OK else 0.15
        if self.kind == "snow":
            return 0.4
        return 1.25 if self.kind == "sunny" else 1.0

    def outdoor_factor(self):
        """For walks and outdoor events."""
        return {"sunny": 1.3, "cloudy": 1.0, "rain": 0.25, "snow": 0.6, "storm": 0.0}[self.kind]

    def indoor_factor(self):
        """Cafés, cinema and staying in are more tempting in bad weather."""
        return {"sunny": 0.9, "cloudy": 1.0, "rain": 1.3, "snow": 1.2, "storm": 1.5}[self.kind]

    def bus_factor(self):
        """Buses drive slower in bad weather (and fall behind the timetable)."""
        f = {"sunny": 1.0, "cloudy": 1.0, "rain": 0.9, "snow": 0.7, "storm": 0.75}[self.kind]
        if self.snow_cover and self.kind != "snow":
            f = min(f, 0.85)
        return f

    def mood_effect(self):
        return {"sunny": 0.04, "cloudy": 0.0, "rain": -0.03, "snow": 0.0, "storm": -0.05}[self.kind]


def next_weather(prev, season, rng):
    probs, base = SEASON[season]
    if prev is not None and rng.random() < 0.5 and prev.kind in KINDS and probs[KINDS.index(prev.kind)] > 0:
        kind = prev.kind
    else:
        kind = rng.choices(KINDS, probs)[0]
    temp = base + rng.gauss(0, 3) + (2 if kind == "sunny" and season != "Winter" else 0) \
        - (2 if kind in ("rain", "storm") else 0)
    if kind == "snow":
        temp = min(temp, 0)
    temp = round(temp)
    cover = prev.snow_cover if prev else 0
    if kind == "snow":
        cover += 1
    elif temp > 2:
        cover = max(0, cover - 1)
    if season != "Winter" and temp > 3:
        cover = 0
    ice = temp <= -3 or (prev is not None and prev.ice and temp <= 0)
    return Weather(kind, temp, cover, ice)
