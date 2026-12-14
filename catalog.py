"""
catalog.py - Everything people can like, dislike, own and talk about.

Five kinds of things ("works"), each loaded from data/:

    book      books.txt               topics from genres and qualities
    film      films.csv               topics from country, decade, director, length
    song      songs.csv               topics from genre, decade, mood, artist
    game      board_games.csv         topics from the Topics column + complexity/length
    activity  outdoor_activities.csv  topics from the Topics column

Topics are what interests are made of: someone who loves "Mystery" lights
up when Agatha Christie, Cluedo or a whodunnit film comes up. Topics with
the same name connect across kinds ("Romance" books and "Romance" songs).

Every work also has its *category topic* (Books, Film, Music, Board games,
Outdoors), so a person can be a fan of a whole category, indifferent to it,
or dislike it.
"""

import csv
import os
import re
from dataclasses import dataclass, field

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Raw book tag -> topic name. None means "not an interest", e.g. formatting
# or marketing tags that nobody would chat about at a café.
BOOK_TAGS = {
    "drama": "Drama", "fantasy": "Fantasy", "classic": "Classics",
    "fact": "Non-fiction", "non fiction": "Non-fiction", "non-fiction": "Non-fiction",
    "crime": "Crime", "kids": "Children's books", "travel": "Travel",
    "travel guide": "Travel", "tragic": "Tragedy", "philosophical": "Philosophy",
    "historic": "History", "nature": "Nature", "coming of age": "Coming of age",
    "magic": "Magic", "plot twist": "Plot twists", "happy ending": "Happy endings",
    "mystery": "Mystery", "detective": "Mystery", "whodunnit": "Mystery",
    "humour": "Humour", "humor": "Humour", "romance": "Romance",
    "political": "Politics", "thriller": "Thrillers", "epic": "Epic stories",
    "ya": "Young adult", "academic": "Academic", "folklore": "Folklore",
    "science fiction": "Science fiction", "space": "Space", "animals": "Animals",
    "queer": "Queer stories", "gore": "Gore", "horror": "Horror",
    "poetry": "Poetry", "hobby": "Hobbies", "biography": "Biography",
    "bigraphy": "Biography", "dystopia": "Dystopia", "play": "Theatre",
    "self help": "Self-help", "self-help": "Self-help",
    "graphic novel": "Comics", "manga": "Comics", "pop science": "Science",
    "encyclopedic": "Science", "cooking": "Cooking", "light reading": "Light reading",
    "dry": "Heavy reads", "very long": "Heavy reads",
    # Tags that describe the format, not the content
    "fiction": None, "contemporary": None, "female author": None,
    "female-author": None, "series": None, "novel": None, "niche": None,
    "short": None, "long": None, "outdated": None, "real": None,
    "age rating mature": None, "mature rating": None, "mature reading": None,
}

FILM_COUNTRY_GROUPS = {
    "USA": "American cinema", "France": "French cinema", "UK": "British cinema",
    "Italy": "Italian cinema", "Japan": "Japanese cinema", "USSR": "Soviet cinema",
    "Russia": "Soviet cinema", "Germany": "German cinema", "West Germany": "German cinema",
    "East Germany": "German cinema", "Sweden": "Nordic cinema",
    "Denmark": "Nordic cinema", "Norway": "Nordic cinema", "Finland": "Nordic cinema",
    "Iceland": "Nordic cinema", "Spain": "Spanish cinema", "Mexico": "Latin American cinema",
    "Brazil": "Latin American cinema", "Argentina": "Latin American cinema",
    "Cuba": "Latin American cinema", "India": "Indian cinema", "Iran": "Iranian cinema",
    "Taiwan": "East Asian cinema", "Hong Kong": "East Asian cinema",
    "China": "East Asian cinema", "South Korea": "East Asian cinema",
    "Thailand": "East Asian cinema", "Philippines": "East Asian cinema",
    "Hungary": "Eastern European cinema", "Czechoslovakia": "Eastern European cinema",
    "Poland": "Eastern European cinema", "Yugoslavia": "Eastern European cinema",
    "Romania": "Eastern European cinema",
    "Senegal": "African cinema", "Mali": "African cinema", "Angola": "African cinema",
    "Egypt": "African cinema",
}
OTHER_COUNTRY_TOPIC = "World cinema"   # any country not listed above

# A director with at least this many films on the list becomes a topic of
# their own ("Hitchcock films"), so film buffs can bond over a director.
DIRECTOR_TOPIC_MIN_FILMS = 6


# Per kind: category topic, and the words used about it
KINDS = {
    #            category       "Have you ___ it?"  "She ___ it."     plural      owned?  skill?
    "book":     ("Books",       "read",             "read",           "books",    True,   False),
    "film":     ("Film",        "seen",             "watched",        "films",    True,   False),
    "song":     ("Music",       "heard",            "listened to",    "songs",    True,   False),
    "game":     ("Board games", "played",           "played",         "games",    True,   True),
    "activity": ("Outdoors",    "tried",            "went",           "activities", False, True),
}
CATEGORY_TOPICS = {k[0] for k in KINDS.values()}
CATEGORY_OF = {kind: v[0] for kind, v in KINDS.items()}


@dataclass
class Work:
    id: str                       # "book:123", "film:45", "song:1", "game:3", "activity:7"
    kind: str                     # key in KINDS
    title: str
    creator: str                  # author, director, artist ("" for games and activities)
    year: int                     # songs: start of the decade; activities: 0
    topics: frozenset
    description: str = ""
    in_world: bool = False        # a "Fake" book: written in the town of Bookstonbury
    fame: float = 1.0             # how many people know it (relative)
    extra: dict = field(default_factory=dict)   # players, seasons, setting, ...

    @property
    def category(self):           # "Books", "Film", ...
        return KINDS[self.kind][0]

    @property
    def verb(self):               # "Have you read/seen/heard/played/tried it?"
        return KINDS[self.kind][1]

    @property
    def past(self):               # "She read/watched/listened to/played it."
        return KINDS[self.kind][2]

    @property
    def ownable(self):
        return KINDS[self.kind][4]

    @property
    def has_skill(self):
        return KINDS[self.kind][5]

    @property
    def short_title(self):
        # "The Mystery of the Blue Train; Poirot #5" -> "The Mystery of the Blue Train"
        t = self.title.split(";")[0].split(" (")[0]
        t = re.sub(r"\s*\[\d{4}\]", "", t).strip()        # "River, The [1951]"
        m = re.match(r"^(.*), (The|A|An|L'|La|Le|Les|Il|El|Los|Las|Das|Der|Die|Den|Det)$", t)
        if m:                                            # "Avventura, L'" -> "L'Avventura"
            rest, article = m.groups()
            t = f"{article}{rest}" if article.endswith("'") else f"{article} {rest}"
        return t

    def __str__(self):
        if self.kind == "activity":
            return self.title
        if self.kind == "song":
            return f"{self.title} ({self.creator}, {self.extra['decade']})"
        year = f"{-self.year} BC" if self.year < 0 else self.year
        if self.kind == "game":
            return f"{self.title} ({year})"
        return f"{self.short_title} ({self.creator}, {year})"


@dataclass
class Catalog:
    works: dict = field(default_factory=dict)          # id -> Work
    by_topic: dict = field(default_factory=dict)       # topic -> [Work]
    by_kind: dict = field(default_factory=dict)        # kind -> [Work]

    @property
    def topics(self):
        return sorted(self.by_topic)

    def add(self, work):
        self.works[work.id] = work
        self.by_kind.setdefault(work.kind, []).append(work)
        for t in work.topics:
            self.by_topic.setdefault(t, []).append(work)

    def related(self, topics, exclude=()):
        """Works sharing at least one topic, best overlap first."""
        topics = set(topics)
        seen, out = set(exclude), []
        for t in topics:
            for w in self.by_topic.get(t, ()):
                if w.id not in seen:
                    seen.add(w.id)
                    out.append(w)
        return sorted(out, key=lambda w: -len(topics & w.topics))


def _clean_tags(*fields):
    topics = set()
    for f in fields:
        for raw in (f or "").split(","):
            key = raw.strip().lower()
            if not key:
                continue
            if key.startswith("age rating"):
                continue
            topic = BOOK_TAGS.get(key, raw.strip().title())
            if topic:
                topics.add(topic)
    return frozenset(topics)


def load_books(path=None, include_in_world=True):
    path = path or os.path.join(DATA_DIR, "books.txt")
    works, skipped = [], 0
    with open(path, encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f, delimiter="\t")):
            year = (row.get("Published") or "").strip()
            topics = _clean_tags(row.get("Genres"), row.get("Qualities"))
            # Skip broken rows (shifted columns) and rows without any tags
            if not year.lstrip("-").isdigit() or not topics:
                skipped += 1
                continue
            if len(year) > 4:                              # typo in the data: "21939"
                year = year[-4:]
            in_world = (row.get("Fake or Real") or "").strip() == "Fake"
            if in_world and not include_in_world:
                continue
            if in_world:
                topics = topics | {"Bookstonbury"}
            topics = topics | {"Books"}
            works.append(Work(
                id=f"book:{i}", kind="book", title=row["Title"].strip(),
                creator=(row.get("Author") or "unknown").strip(), year=int(year),
                topics=topics, description=(row.get("Description") or "").strip(),
                in_world=in_world, fame=1 + 4 * ("Classics" in topics)))
    return works, skipped


def _director_name(raw):
    # "Hitchcock, Alfred" -> "Alfred Hitchcock"
    # "Powell, Michael & Emeric Pressburger" -> "Michael Powell & Emeric Pressburger"
    if "," not in raw:
        return raw.strip()
    last, rest = (x.strip() for x in raw.split(",", 1))
    first, *others = rest.split(" & ")
    return " & ".join([f"{first} {last}"] + others)


def load_films(path=None):
    path = path or os.path.join(DATA_DIR, "films.csv")
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    director_count = {}
    for r in rows:
        director_count[r["Director"]] = director_count.get(r["Director"], 0) + 1

    works = []
    for r in rows:
        year = int(r["Year"][:4])                          # "1988-98" -> 1988
        topics = {"Film"}
        for country in r["Country"].split("-"):           # co-productions: "France-Italy"
            topics.add(FILM_COUNTRY_GROUPS.get(country.strip(), OTHER_COUNTRY_TOPIC))
        if year < 1930:
            topics.add("Silent films")
        else:
            topics.add(f"{year // 10 * 10}s films")
        if int(r["Mins"] or 0) >= 160:
            topics.add("Long films")
        director = _director_name(r["Director"])
        if director_count[r["Director"]] >= DIRECTOR_TOPIC_MIN_FILMS:
            topics.add(f"{director} films")
        works.append(Work(
            id=f"film:{r['Pos']}", kind="film", title=r["Title"].strip(),
            creator=director, year=year, topics=frozenset(topics),
            fame=1 + 30 / int(r["Pos"]) ** 0.5))         # #1 is ~30x as known as #1000
    return works


# An artist with at least this many songs on the list becomes a topic
# ("The Beatles songs"), like directors for films.
ARTIST_TOPIC_MIN_SONGS = 5


def _main_artist(raw):
    # "Kanye West feat. Pusha T" -> "Kanye West"
    return raw.split(" feat.")[0].strip()


def _split(field):
    return [x.strip() for x in (field or "").split(";") if x.strip()]


def load_songs(path=None):
    path = path or os.path.join(DATA_DIR, "songs.csv")
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    counts = {}
    for r in rows:
        a = _main_artist(r["Artist"])
        counts[a] = counts.get(a, 0) + 1
    works = []
    for r in rows:
        artist = _main_artist(r["Artist"])
        topics = {"Music", f"{r['Decade']} music"} | set(_split(r["Genres"])) | set(_split(r["Moods"]))
        if counts[artist] >= ARTIST_TOPIC_MIN_SONGS:
            topics.add(f"{artist} songs")
        rank = int(r["Rank"])
        works.append(Work(
            id=f"song:{rank}", kind="song", title=r["Title"].strip(), creator=r["Artist"].strip(),
            year=int(r["Decade"][:4]), topics=frozenset(topics), fame=1 + 30 / rank ** 0.5,
            extra={"decade": r["Decade"], "rank": rank}))
    return works


def load_games(path=None):
    path = path or os.path.join(DATA_DIR, "board_games.csv")
    works = []
    with open(path, encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f)):
            topics = {"Board games"} | set(_split(r["Topics"]))
            if r["Complexity"] == "High":
                topics.add("Heavy games")
            if int(r["Minutes"]) <= 20:
                topics.add("Quick games")
            works.append(Work(
                id=f"game:{i}", kind="game", title=r["Name"].strip(), creator="",
                year=int(r["Year"]), topics=frozenset(topics),
                fame=6 if "Classic games" in topics else 2,
                extra={"min_players": int(r["MinPlayers"]), "max_players": int(r["MaxPlayers"]),
                       "minutes": int(r["Minutes"]), "complexity": r["Complexity"]}))
    return works


def load_activities(path=None):
    path = path or os.path.join(DATA_DIR, "outdoor_activities.csv")
    works = []
    with open(path, encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f)):
            topics = {"Outdoors"} | set(_split(r["Topics"]))
            works.append(Work(
                id=f"activity:{i}", kind="activity", title=r["Name"].strip(), creator="",
                year=0, topics=frozenset(topics), fame=3,
                extra={"seasons": _split(r["Seasons"]), "setting": _split(r["Setting"]),
                       "social": _split(r["Social"]), "intensity": r["Intensity"],
                       "time": r["Time"]}))
    return works


def load_catalog(include_in_world=True):
    cat = Catalog()
    books, _ = load_books(include_in_world=include_in_world)
    for w in books + load_films() + load_songs() + load_games() + load_activities():
        cat.add(w)
    return cat


if __name__ == "__main__":
    cat = load_catalog()
    books, skipped = load_books()
    print(f"{len(cat.works)} works, {len(cat.topics)} topics ({skipped} broken book rows skipped)")
    print("  " + ", ".join(f"{k}: {len(v)}" for k, v in cat.by_kind.items()))
    for t in cat.topics:
        print(f"  {t:24s} {len(cat.by_topic[t])}")
