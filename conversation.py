"""
conversation.py - Two people talk about what they care about.

A conversation is a series of exchanges. In each exchange one person (the
speaker) brings up a book, film, song, board game or outdoor activity they
feel strongly about, and the other (the listener) responds based on their
own taste. They take turns, so with rounds=3 each person talks three times
and responds three times.

  1. The speaker picks a subject. Mostly something they love, sometimes
     something they hate (if outspoken). Introverts lean towards what they
     think the listener likes. A thing the listener mentioned is a natural
     follow-up, and topics that fell flat are avoided.

  2. The listener reacts, depending on how their taste compares:
       shared love / shared dislike / curious   -> good for the relationship
       indifferent (polite nod, "mm")           -> no effect on the relationship
       dislikes it, disagrees                   -> listener cools towards the speaker
     Blunt reactions (low agreeableness) also make the speaker cool towards
     the listener. Polite disagreement costs the speaker nothing.
     For games and activities, skill colours the reply ("I can show you").

  3. Consequences:
       - warmth changes (see 2)
       - the listener's interests move a little towards the speaker's
         enthusiasm (temporary: they drift back unless experience backs it up)
       - good tips go on the listener's wishlist
       - topics they agreed on become shared interests
"""

import math
import random
from dataclasses import dataclass, field

from people import clamp
from catalog import CATEGORY_TOPICS

# ---- Turning topics into speech ---------------------------------------------

TOPIC_PHRASES = {
    # books & general
    "Plot twists": "that twist", "Mystery": "the mystery", "Humour": "how funny it is",
    "Philosophy": "the big questions it asks", "Tragedy": "how heartbreaking it is",
    "Happy endings": "the ending", "Romance": "the romance", "Magic": "the magic",
    "Horror": "how creepy it gets", "Gore": "the gruesome bits", "History": "the history in it",
    "Nature": "being close to nature", "Coming of age": "the growing-up story",
    "Fantasy": "the world-building", "Science fiction": "the ideas in it",
    "Space": "the space stuff", "Politics": "the politics", "Drama": "the drama",
    "Classics": "how well it holds up", "Crime": "the crime story",
    "Thrillers": "the suspense", "Epic stories": "how epic it is",
    "Poetry": "the language", "Folklore": "the old folk tales in it",
    "Dystopia": "how bleak the future looks", "Animals": "the animals",
    "Biography": "the life story", "Travel": "the places it takes you",
    "Cooking": "the cooking", "Self-help": "the advice", "Science": "how much I learned",
    "Non-fiction": "how much I learned", "Academic": "how thorough it is",
    "Comics": "the artwork", "Theatre": "the dialogue",
    "Children's books": "how charming it is", "Young adult": "the characters",
    "Light reading": "how easy it is to get into", "Heavy reads": "how demanding it is",
    "Queer stories": "the characters", "Hobbies": "how relaxing it is",
    "Bookstonbury": "how well it captures our town", "Long films": "how it takes its time",
    "Silent films": "how much it says without a word",
    # music moods
    "Danceable": "how danceable it is", "Heartbreak": "the heartbreak in it",
    "Melancholy": "the melancholy", "Party": "the party feeling", "Rebellious": "the attitude",
    "Dark": "how dark it gets", "Feel-good": "how happy it makes me",
    "Empowering": "how strong it makes me feel", "Anthem": "that chorus",
    "Epic": "how epic it is", "Nostalgic": "the nostalgia", "Sensual": "how sensual it is",
    "Dreamy": "how dreamy it is", "Late night": "that late-night mood",
    "Spiritual": "the spiritual side", "Guitar hero": "the guitar playing",
    "Road trip": "the road-trip feeling", "Psychedelic": "how trippy it is",
    "Storytelling": "the story it tells",
    # board games
    "Strategy": "the strategy", "Cooperative": "working together", "Deduction": "the deduction",
    "Party games": "the laughs", "Word games": "the wordplay", "Trivia": "the trivia",
    "Negotiation": "the negotiating", "Trading": "the trading", "Engine building": "building an engine",
    "Tile laying": "laying the tiles", "Card drafting": "the drafting", "Deck building": "building a deck",
    "Hidden roles": "the bluffing", "Team play": "playing in teams", "Abstract": "how pure it is",
    "Classic games": "how timeless it is", "Dice": "rolling the dice", "War games": "the battles",
    "Economic": "the economics", "Heavy games": "how deep it is", "Quick games": "how quick it is",
    "Puzzles": "the puzzle-solving", "Storytelling games": "the story", "Trains": "the trains",
    "Alternate history": "the alternate history", "Family fun": "how fun it is for everyone",
    "Art": "how beautiful it is", "Adventure": "the adventure", "Food": "the food",
    "Competition": "the competition",
    # outdoors
    "Exercise": "the workout", "Winter sports": "being out in the snow",
    "Water sports": "being on the water", "Fishing": "the fishing", "Patience": "how calm it is",
    "Team sports": "the team spirit", "Summer fun": "the summer feeling",
    "Endurance": "pushing through the cold", "Wellbeing": "how good I feel afterwards",
    "Speed": "the speed", "Games": "the game",
}

MUSIC_GENRES = {"Rock", "Pop", "Soul", "Hip-hop", "Alternative", "Folk", "R&B", "Country",
                "Punk", "Funk", "Electronic", "Rock and roll", "New wave", "Disco",
                "Reggae", "Jazz", "Latin", "Blues", "Metal"}
KEEP_CASE = {"Bookstonbury", "Silent films", "R&B"}

# How a topic is named as a thing ("Lately I've been really into ___")
TOPIC_NOUNS = {
    "Dark": "dark songs", "Danceable": "dance music", "Party": "party songs",
    "Feel-good": "feel-good songs", "Empowering": "empowering songs", "Anthem": "big anthems",
    "Epic": "epic songs", "Nostalgic": "nostalgic songs", "Sensual": "sensual songs",
    "Dreamy": "dreamy music", "Late night": "late-night music", "Spiritual": "spiritual music",
    "Guitar hero": "guitar heroes", "Road trip": "road-trip songs", "Psychedelic": "psychedelic music",
    "Storytelling": "story songs", "Heartbreak": "heartbreak songs", "Melancholy": "melancholy songs",
    "Rebellious": "rebellious music", "Family fun": "family games", "Abstract": "abstract games",
    "Cooperative": "cooperative games", "Dice": "dice games", "Patience": "slow, patient hobbies",
    "Speed": "speed", "Games": "games", "Art": "art", "Food": "food",
}

# How someone indifferent to a category says so
INDIFFERENT_LINES = {
    "book": "I don't really read much, to be honest.",
    "film": "I don't really watch films.",
    "song": "I don't listen to much music, honestly.",
    "game": "I've never really been into board games.",
    "activity": "I'm more of an indoors person.",
}


def phrase(topic):
    if topic in TOPIC_PHRASES:
        return TOPIC_PHRASES[topic]
    if topic in MUSIC_GENRES:
        return f"that {topic if topic in KEEP_CASE else topic.lower()} sound"
    if topic.endswith(" cinema"):
        return f"that {topic[:-7]} style"
    if topic.endswith(" films") and topic[0].isdigit():
        return f"that {topic[:-6]} feel"
    if topic.endswith(" films"):
        return f"the {topic[:-6]} touch"
    if topic.endswith(" songs"):
        return f"classic {topic[:-6]}"
    if topic.endswith(" music") and topic[0].isdigit():
        return f"that {topic[:-6]} sound"
    return f"the {topic.lower()}"


def topic_name(topic):
    if topic in TOPIC_NOUNS:
        return TOPIC_NOUNS[topic]
    if topic in KEEP_CASE or topic.endswith((" films", " songs", " cinema")):
        return topic
    return topic.lower()


def cap(s):
    return s[:1].upper() + s[1:]


def name_of(work):
    """How the work is named in speech."""
    if work.kind == "activity":
        return work.title.lower()
    return work.short_title


# ---- Results ----------------------------------------------------------------

@dataclass
class Exchange:
    speaker: object
    listener: object
    work: object
    hook: str                 # the topic the speaker focused on
    speaker_feeling: float    # -1..1
    listener_feeling: float   # -1..1
    reaction: str
    known: bool = False       # did the listener know the work?
    related: object = None    # a work the listener brought up in reply
    skill_note: str = ""      # "teach", "together", "learn" for games/activities


@dataclass
class ConversationResult:
    a: object
    b: object
    lines: list = field(default_factory=list)           # (GameTime, who, text)
    exchanges: list = field(default_factory=list)
    warmth_before: dict = field(default_factory=dict)   # (from_id, to_id) -> float
    warmth_after: dict = field(default_factory=dict)
    interest_changes: dict = field(default_factory=dict)  # person id -> {topic: delta}
    new_wishlist: dict = field(default_factory=dict)     # person id -> [work]
    gossip: list = field(default_factory=list)           # (speaker, listener, about, sign, reaction)
    turns: int = 0                                       # statements made (exchanges + gossip)

    def transcript(self, show_reasons=False):
        out = []
        for t, who, text in self.lines:
            if who is None:
                if show_reasons:
                    out.append(f"         {text}")
            else:
                out.append(f"{t.clock}  {who.first_name}: {text}")
        return "\n".join(out)

    def summary(self):
        a, b = self.a, self.b
        out = []
        for p, q in ((a, b), (b, a)):
            before = self.warmth_before[(p.id, q.id)]
            after = self.warmth_after[(p.id, q.id)]
            out.append(f"{p.first_name} -> {q.first_name}: warmth {before:+.2f} -> {after:+.2f} "
                       f"({p.rel(q).label})")
        for p in (a, b):
            changes = sorted(self.interest_changes.get(p.id, {}).items(),
                             key=lambda kv: -abs(kv[1]))[:4]
            changes = [(t, d) for t, d in changes if abs(d) >= 0.005]
            if changes:
                out.append(f"{p.first_name}'s interests shifted: " +
                           ", ".join(f"{t} {d:+.2f}" for t, d in changes))
            wish = self.new_wishlist.get(p.id)
            if wish:
                out.append(f"{p.first_name} wants to try: " + "; ".join(str(w) for w in wish))
        shared = a.rel(b).shared_topics
        if shared:
            out.append("Shared interests so far: " +
                       ", ".join(f"{t} ({n})" for t, n in shared.most_common(5)))
        return "\n".join(out)


# ---- The conversation -------------------------------------------------------

POSITIVE = {"shared_love", "shared_dislike", "curious", "agree_avoid"}
NEUTRAL = {"polite", "bored", "indifferent", "lukewarm", "neutral"}
DISLIKE = {"not_for_me", "not_for_me_blunt", "disagree", "disagree_blunt", "defend", "defend_blunt"}
BLUNT = {"not_for_me_blunt", "disagree_blunt", "defend_blunt"}


class Conversation:
    WARMTH_STEP = 0.12        # how fast feelings change per exchange
    INFLUENCE = 0.06          # how fast interests rub off

    # How each kind of reply feels to the SPEAKER. Only good replies and blunt
    # replies count; indifference and polite disagreement cost nothing.
    SPEAKER_WARMTH = {
        "shared_love": 1.0, "shared_dislike": 0.8, "curious": 0.7, "agree_avoid": 0.3,
        "not_for_me_blunt": -0.6, "disagree_blunt": -0.7, "defend_blunt": -0.6,
    }
    SKILL_BONUS = 0.3         # "I can teach you" / "let's go together"

    def __init__(self, a, b, catalog, start_time, place="the café", rng=None,
                 chemistry=0.0, people=None):
        """chemistry: how well these two click (-1..1), from World.chemistry().
        people: id -> Person, so they can gossip about others they know."""
        self.chemistry = chemistry
        self.people = people or {}
        self.gossiped = set()
        self.a, self.b = a, b
        self.catalog = catalog
        self.now = start_time
        self.place = place
        self.rng = rng or random.Random()
        self.result = ConversationResult(a, b)
        self.last = None          # previous Exchange
        self.callback = {}        # person id -> work id the other person brought up
        self.used_lines = set()   # so nobody says "Mm." three times in a row
        self.flopped = {}         # person id -> {topic: count} that fell flat
        self.their_passions = {}  # person id -> topics the *other* person lit up about
        self.avoid_kind = {}      # person id -> kinds the other person doesn't care for

    # -- helpers --

    def pick(self, options, who=None):
        """Choose a line nobody has used yet in this conversation. Statement
        templates are tracked per speaker by position."""
        keyed = [((who, i) if who else o, o) for i, o in enumerate(options)]
        fresh = [ko for ko in keyed if ko[0] not in self.used_lines] or keyed
        key, line = self.rng.choice(fresh)
        self.used_lines.add(key)
        return line

    def say(self, who, text):
        self.result.lines.append((self.now, who, text))

    def note(self, text):          # explanation, shown with show_reasons=True
        self.result.lines.append((self.now, None, f"[{text}]"))

    def feeling(self, person, work):
        """(feeling -1..1, knows it, indifferent). Their opinion if they know it,
        otherwise how much it sounds like their kind of thing."""
        if person.knows(work):
            return person.opinions[work.id], True, False
        if person.is_indifferent(work):
            return 0.0, False, True
        topics = sorted(work.topics)
        avg = math.fsum(person.interest(t) for t in topics) / len(topics)
        strongest = max(topics, key=lambda t: abs(person.interest(t)))
        return clamp(0.5 * avg + 0.5 * person.interest(strongest)), False, False

    def hook_for(self, person, work, positive):
        topics = sorted(t for t in work.topics if t not in CATEGORY_TOPICS) or sorted(work.topics)
        key = (lambda t: person.interest(t)) if positive else (lambda t: -person.interest(t))
        return max(topics, key=key)

    # -- step 1: the speaker picks a subject --

    def choose_subject(self, speaker, listener):
        rel = speaker.rel(listener)
        outspoken = speaker.extraversion * (1 - speaker.agreeableness)
        callback = self.callback.get(speaker.id)
        flopped = self.flopped.get(speaker.id, {})
        passions = self.their_passions.get(speaker.id, set())
        avoid = self.avoid_kind.get(speaker.id, set())
        adapt = 1 - speaker.extraversion
        best, best_score = None, -9
        for wid, opinion in speaker.opinions.items():
            if wid in rel.mentioned and wid != callback:
                continue                      # don't tell the same story twice
            work = self.catalog.works[wid]
            bridge = bool(passions & work.topics)
            if opinion > 0.4 or (bridge and opinion > 0.1):
                score = opinion
            elif opinion < -0.4 and outspoken > 0.25:
                score = -opinion * outspoken * 1.5   # a rant
            else:
                continue
            # Introverts adapt to what they believe the listener likes
            score += adapt * 0.25 * sum(1 for t in work.topics if t in rel.shared_topics)
            # Everyone notices what the other person lights up about...
            if bridge:
                score += 0.2 + 0.4 * speaker.agreeableness
            # ...and avoids topics that fell flat (stubborn people less so)
            score -= (0.15 + 0.35 * speaker.agreeableness) * sum(
                flopped.get(t, 0) for t in work.topics if t not in CATEGORY_TOPICS)
            # "I don't really read much" -> stop bringing up books
            if work.kind in avoid:
                score -= 0.4 + 0.6 * speaker.agreeableness
            if wid in speaker.favourites:
                score += 0.2
            if wid == callback:
                score += 0.6                  # pick up what the other person mentioned
            elif self.last is not None and self.last.hook in work.topics:
                score += 0.3 * adapt          # stay on the same topic
            score += self.rng.gauss(0, 0.15)
            if score > best_score:
                best, best_score = work, score
        if best is None:
            # Nothing they feel strongly about is left: whatever they like most
            fresh = [(o, w) for w, o in speaker.opinions.items() if w not in rel.mentioned]
            if fresh:
                best = self.catalog.works[max(fresh)[1]]
        return best

    def statement(self, speaker, listener, work, s, hook):
        n, ph, tn = name_of(work), phrase(hook), topic_name(hook)
        skill = speaker.skill.get(work.id) if work.has_skill else None
        followup = self.callback.get(speaker.id) == work.id

        if s < 0:
            options = [
                f"Can I be honest? I {work.past} {n} once and couldn't stand it. "
                f"I just don't get the appeal of {tn}.",
                f"Everyone keeps telling me to love {n}. I find {ph} unbearable.",
            ]
        elif followup:
            options = [
                f"You mentioned {n} earlier. I love it too! {cap(ph)}...",
                f"Going back to {n}: that's one of mine as well. I love {ph}.",
            ]
        elif s < 0.4:                       # bridging to the listener's interest
            options = [
                f"Since you like {tn}: have you {work.verb} {n}? Not usually my thing, but it's decent.",
                f"Speaking of {tn}, I {work.past} {n} a while ago. It was alright.",
            ]
        elif work.in_world:
            options = [
                f"Have you read {n}? {work.creator} wrote it right here in Bookstonbury. I love {ph}.",
                f"Every Bookstonian should read {n}. Don't you think?",
                f"I found an old copy of {n} at the market. Local classic! I love {ph}.",
                f"They say {work.creator} used to sit at this very café. {n} is a treasure.",
            ]
        elif work.kind == "activity":
            options = [f"Have you ever tried {n}? I love {ph}.",
                       f"I did some {n} last weekend. {cap(ph)}, you know?",
                       f"Lately I can't get enough of {n}. It's all about {ph}."]
            if skill is not None and skill >= 7:
                options = [f"I've been doing {n} for years now, and I still love {ph}.",
                           f"Nothing beats {n}. After all these years, {ph} still gets me."]
            elif skill is not None and skill < 2:
                options = [f"I just started {n}. I'm terrible at it, but I love {ph}.",
                           f"I tried {n} for the first time recently. Hooked already!"]
        elif work.kind == "game":
            options = [f"Have you played {n}? I love {ph}.",
                       f"We played {n} the other night. {cap(ph)}!",
                       f"Lately I've been really into {tn}. {n} is the best example I know."]
            if skill is not None and skill >= 7:
                options = [f"I've played {n} more times than I can count. I still love {ph}.",
                           f"Do you play {n}? I'm quite good, if I may say so. It's {ph}."]
            elif skill is not None and skill < 2:
                options = [f"I just learned {n}. I lose every game, but I love {ph}.",
                           f"Someone taught me {n} recently. Still clueless, but {ph}!"]
        elif work.kind == "song":
            options = [f"Have you heard {n} by {work.creator}? I love {ph}.",
                       f"I've had {n} on repeat all week. {cap(ph)}!",
                       f"Lately I've been really into {tn}. {n} by {work.creator} is the best example I know."]
            if s > 0.85:
                options.append(f"{n} might be my favourite song ever. Honestly, {ph}...")
        else:
            redo = "re-read" if work.kind == "book" else "re-watched"
            options = [
                f"Have you {work.verb} {n}? I keep thinking about {ph}.",
                f"I just {redo} {n} by {work.creator}. I'd forgotten {ph}.",
                f"Lately I've been really into {tn}. {n} is the best example I know.",
                f"You know what I can't stop recommending? {n}, from {work.year}. {cap(ph)}!",
            ]
            if s > 0.85:
                options.append(f"{n} might be my favourite thing ever. Honestly, {ph}...")
        return self.pick(options, who=speaker.id)

    # -- step 2: the listener reacts --

    def react(self, speaker, listener, work, s, hook):
        l, known, indifferent = self.feeling(listener, work)
        # People are more inclined to agree with someone they like (and vice versa)
        l = clamp(l + 0.15 * listener.rel(speaker).warmth) if not indifferent else l
        polite = listener.effective_agreeableness > 0.5
        if known:
            agreement = s * l
            if agreement > 0.25:
                reaction = "shared_love" if s > 0 else "shared_dislike"
            elif agreement < -0.15:
                reaction = "disagree" if polite else "disagree_blunt"
            else:
                reaction = "lukewarm"
        elif indifferent:
            reaction = "indifferent"
        elif s > 0:
            if l > 0.3:
                reaction = "curious"
            elif l >= -0.2:
                reaction = "polite" if polite else "bored"
            else:
                reaction = "not_for_me" if polite else "not_for_me_blunt"
        else:
            if l > 0.3:
                reaction = "defend" if listener.agreeableness > 0.35 else "defend_blunt"
            elif l < 0:
                reaction = "agree_avoid"
            else:
                reaction = "neutral"

        # Skill, for games and activities both have done
        skill_note = ""
        if work.has_skill and known and s > 0 and l > 0:
            ss, ls = speaker.skill.get(work.id, 0), listener.skill.get(work.id, 0)
            if ss < 3 and ls >= 6.5:
                skill_note = "teach"
            elif ss >= 6.5 and ls < 3:
                skill_note = "learn"
            elif ss >= 5 and ls >= 5:
                skill_note = "together"

        # A related work the listener likes, to bring into the conversation
        related = None
        if reaction in ("shared_love", "curious", "polite", "lukewarm", "defend"):
            done = listener.rel(speaker).mentioned | {work.id}
            works = self.catalog.works
            mine = [works[w] for w, o in listener.opinions.items()
                    if o > 0.5 and w not in done and hook in works[w].topics]
            if not mine:
                mine = [works[w] for w, o in listener.opinions.items()
                        if o > 0.6 and w not in done and works[w].kind == work.kind
                        and (work.topics & works[w].topics) - CATEGORY_TOPICS]
            if mine:
                related = max(mine, key=lambda w: listener.opinions[w.id])
        return reaction, l, known, related, skill_note

    def response_text(self, speaker, listener, work, reaction, hook, related, skill_note):
        sp = speaker.first_name
        n, ph, tn = name_of(work), phrase(hook), topic_name(hook)
        cat = work.category if work.kind != "activity" else "the outdoors"
        cat_txt = cat.lower() if cat not in ("Books", "Film", "Music") else \
            {"Books": "reading", "Film": "films", "Music": "music"}[cat]
        dislikes_category = listener.attitude.get(work.kind) == "dislike"
        try_word = {"book": "read", "film": "see", "song": "hear", "game": "play", "activity": "try"}[work.kind]
        texts = {
            "shared_love": [f"Yes! I love it too. {cap(ph)} is exactly it.",
                            f"Oh, {sp}, finally someone who gets it!",
                            "One of my favourites. I could talk about it all day."],
            "shared_dislike": ["Thank you! I thought I was the only one.",
                               "Ha, same. Never again."],
            "disagree": ["Really? I actually liked it quite a lot. But I see your point.",
                         "Hm, I see it differently, but fair enough."],
            "disagree_blunt": ["Then you missed the point, I'm afraid.",
                               "Seriously? That's a terrible take."],
            "lukewarm": ["It was fine, I suppose. Didn't stay with me.",
                         "I know it, but it didn't do much for me."],
            "curious": [f"I haven't {work.verb} it, but that sounds right up my street.",
                        f"Now I want to {try_word} it. I love {tn}.",
                        "Sounds great, I'll put it on my list."],
            "polite": ["Oh, interesting. I haven't come across it.",
                       "Hm, maybe. What else is it like?"],
            "bored": ["Mm.", "Okay.", "Right...", "If you say so.", "Huh."],
            "indifferent": [INDIFFERENT_LINES[work.kind], "Mm, can't say I know much about that."],
            "not_for_me": [f"I'm sure it's good, but {tn} isn't really my thing.",
                           "I'll take your word for it. Not quite my taste."],
            "not_for_me_blunt": [f"Ugh, {tn}? No thanks.", "That sounds awful, honestly."],
            "defend": ["Hm, I have to disagree. I quite like that sort of thing.",
                       "Really? That's exactly what I'd enjoy."],
            "defend_blunt": [f"Oh come on, {n} is great. You're wrong there.",
                             "How can you say that? It's wonderful."],
            "agree_avoid": ["Good to know, I'll skip it.", "Not my cup of tea either."],
            "neutral": ["Fair enough.", "I wouldn't know, I haven't tried it."],
        }
        if dislikes_category:
            texts["not_for_me"] = [f"I'm sure it's good, but {cat_txt} just isn't for me."]
            texts["not_for_me_blunt"] = [f"Ugh, {cat_txt}? Spare me."]
        text = self.pick(texts[reaction])

        if skill_note == "teach":
            text += " " + self.pick([f"I've done it for years, happy to show you the ropes.",
                                     f"I could give you a few tips sometime."])
        elif skill_note == "learn":
            text += " " + self.pick([f"You'll have to teach me, I'm hopeless.",
                                     f"I'm still a beginner. Any tips?"])
        elif skill_note == "together":
            text += " " + self.pick(["We should go together sometime!" if work.kind == "activity"
                                     else "We should play sometime!"])
        elif related is not None:
            rn = name_of(related)
            text += " " + self.pick([
                f"It reminds me of {rn}.",
                f"Have you {related.verb} {rn}? Same kind of thing.",
                f"If you like that, you'd love {rn}.",
            ])
        return text

    # -- step 3: consequences --

    def apply(self, ex):
        sp, li, work = ex.speaker, ex.listener, ex.work
        s, l = ex.speaker_feeling, ex.listener_feeling
        r_sp, r_li = sp.rel(li), li.rel(sp)
        step = self.WARMTH_STEP
        chem = self.chemistry

        def felt(delta):
            """Chemistry amplifies: good moments count more between people who click,
            bad moments count more between people who clash."""
            return delta * (1 + 0.6 * chem) if delta > 0 else delta * (1 - 0.6 * chem)

        # SPEAKER: warmed by good replies, cooled only by blunt ones
        delta = self.SPEAKER_WARMTH.get(ex.reaction, 0.0)
        if ex.skill_note:
            delta += self.SKILL_BONUS
        if delta:
            r_sp.nudge(felt(step * delta))
            sp.change_mood(0.006 * (1 if delta > 0 else -1))

        # LISTENER
        if ex.reaction in POSITIVE:
            if ex.known:
                enjoyment = clamp(2 * s * l)
            else:
                enjoyment = l if s > 0 else 0.5 * -l
            if ex.skill_note:
                enjoyment += self.SKILL_BONUS
            r_li.nudge(felt(step * max(0.0, enjoyment) * (0.75 + 0.5 * li.effective_agreeableness)))
            li.change_mood(0.005)
        elif ex.reaction in DISLIKE:
            # Hearing someone praise what you dislike (or trash what you love).
            # Stronger feelings on both sides -> bigger drop; tolerant people mind less.
            r_li.nudge(felt(-step * 1.5 * abs(s) * abs(l) * (1.2 - 0.6 * li.effective_agreeableness)))
            li.change_mood(-0.008)
        # NEUTRAL reactions: no effect on the relationship either way

        # Enthusiasm rubs off on the listener (not if they don't care about the category)
        if s > 0 and ex.reaction != "indifferent":
            receptive = li.openness * (0.5 + max(0.0, r_li.warmth)) * (0.5 + 0.5 * max(0.0, l)) \
                * (1 + 0.3 * li.mood)
            if ex.reaction in DISLIKE:
                receptive *= 0.2
            changes = self.result.interest_changes.setdefault(li.id, {})
            for t in work.topics:
                delta = self.INFLUENCE * s * receptive * (2 if t == ex.hook else 1)
                li.interests[t] = clamp(li.interest(t) + delta)
                changes[t] = changes.get(t, 0) + delta

        # Being agreed with strengthens the speaker's own interest
        if ex.reaction in ("shared_love", "shared_dislike"):
            delta = 0.03 if s > 0 else -0.03
            sp.interests[ex.hook] = clamp(sp.interest(ex.hook) + delta)
            changes = self.result.interest_changes.setdefault(sp.id, {})
            changes[ex.hook] = changes.get(ex.hook, 0) + delta

        # Shared interests are remembered by both
        if ex.reaction in ("shared_love", "shared_dislike", "curious"):
            r_sp.shared_topics[ex.hook] += 1
            r_li.shared_topics[ex.hook] += 1

        # Recommendations go on the wishlist
        if ex.reaction in ("curious", "defend", "defend_blunt") and not ex.known \
                and work.id not in li.wishlist:
            li.wishlist.append(work.id)
            li.recommended_by[work.id] = sp
            self.result.new_wishlist.setdefault(li.id, []).append(work)

        # Remember how it went, for the rest of this conversation
        if s > 0 and ex.reaction not in POSITIVE:
            fl = self.flopped.setdefault(sp.id, {})
            for t in work.topics:
                fl[t] = fl.get(t, 0) + (2 if t == ex.hook else 1)
        if s > 0.5:
            self.their_passions.setdefault(li.id, set()).add(ex.hook)
        if ex.reaction == "indifferent" or (ex.reaction in DISLIKE
                                            and li.attitude.get(work.kind) == "dislike"):
            self.avoid_kind.setdefault(sp.id, set()).add(work.kind)

        for r in (r_sp, r_li):
            r.mentioned.add(work.id)
            if ex.related is not None:
                r.mentioned.add(ex.related.id)

        # The listener's own tip: the speaker may know it (and bring it up
        # later), or want to try it
        if ex.related is not None:
            rw = ex.related
            if sp.knows(rw):
                if sp.opinions[rw.id] > 0.4:
                    self.callback[sp.id] = rw.id
            else:
                f, _, _ = self.feeling(sp, rw)
                if f > 0.3 and rw.id not in sp.wishlist:
                    sp.wishlist.append(rw.id)
                    sp.recommended_by[rw.id] = li
                    self.result.new_wishlist.setdefault(sp.id, []).append(rw)

    def exchange(self, speaker, listener):
        work = self.choose_subject(speaker, listener)
        if work is None:
            self.say(speaker, "So... nice weather today, isn't it?")
            self.say(listener, "Mm, yes.")
            self.now = self.now.add(minutes=10)
            return
        s = speaker.opinions[work.id]
        hook = self.hook_for(speaker, work, positive=s > 0)
        bridge = self.their_passions.get(speaker.id, set()) & work.topics
        if 0 < s < 0.4 and bridge:
            hook = max(sorted(bridge), key=listener.interest)
        self.say(speaker, self.statement(speaker, listener, work, s, hook))
        reaction, l, known, related, skill_note = self.react(speaker, listener, work, s, hook)
        how = "knows it" if known else ("indifferent to " + work.category if listener.is_indifferent(work)
                                        else "guesses")
        extra = f", skill: {skill_note}" if skill_note else ""
        self.note(f"{speaker.first_name} feels {s:+.2f} (focus: {hook}); "
                  f"{listener.first_name} {how} {l:+.2f} -> {reaction}{extra}")
        self.say(listener, self.response_text(speaker, listener, work, reaction, hook, related, skill_note))
        ex = Exchange(speaker, listener, work, hook, s, l, reaction, known, related, skill_note)
        if self.callback.get(speaker.id) == work.id:
            del self.callback[speaker.id]
        self.apply(ex)
        self.result.exchanges.append(ex)
        self.last = ex
        self.now = self.now.add(minutes=10)

    # -- greeting and goodbye --

    def greet(self, first, second):
        r1, r2 = first.rel(second), second.rel(first)
        if r1.meetings == 0:
            self.say(first, f"Hi, mind if I sit here? I'm {first.first_name}.")
            self.say(second, f"Not at all. I'm {second.first_name}.")
        else:
            if r1.warmth > 0.3:
                self.say(first, f"{second.first_name}! So good to see you again.")
            else:
                self.say(first, f"Oh, hi {second.first_name}.")
            if r2.warmth > 0.3:
                self.say(second, f"Hi {first.first_name}! Sit down, sit down.")
            elif r2.warmth < -0.2:
                self.say(second, "...Hello.")
            else:
                self.say(second, "Hello again.")

    def goodbye(self, first, second):
        for p, q in ((first, second), (second, first)):
            w = p.rel(q).warmth
            if w > 0.4:
                text = f"This was lovely, {q.first_name}. Let's do it again soon!"
            elif w > 0.1:
                text = "Nice talking to you."
            elif w > -0.2:
                text = "Well, I should get going."
            else:
                text = "Right. Bye."
            self.say(p, text)

    def run(self, rounds=3):
        a, b = self.a, self.b
        # The more extraverted person opens the conversation
        first, second = (a, b) if a.extraversion >= b.extraversion else (b, a)
        for p, q in ((a, b), (b, a)):
            self.result.warmth_before[(p.id, q.id)] = p.rel(q).warmth
        if a.rel(b).meetings == 0:
            # First impressions: some people just click, others don't
            a.rel(b).nudge(0.15 * self.chemistry)
        if b.rel(a).meetings == 0:
            b.rel(a).nudge(0.15 * self.chemistry)
        self.greet(first, second)
        for _ in range(rounds):
            for sp, li in ((first, second), (second, first)):
                if not self.maybe_gossip(sp, li):
                    self.exchange(sp, li)
                self.result.turns += 1
        self.goodbye(first, second)
        for p, q in ((a, b), (b, a)):
            r = p.rel(q)
            r.nudge(0.06 * self.chemistry)          # every meeting: they click, or they grate
            r.meetings += 1
            r.last_met = self.now
            self.result.warmth_after[(p.id, q.id)] = r.warmth
        return self.result

    # -- gossip --

    def maybe_gossip(self, speaker, listener):
        """Sometimes a turn is spent talking about someone else. Praise makes the
        listener curious about that person; bad-mouthing spreads dislike, and
        listeners who know the person take sides."""
        if speaker.id in self.gossiped or not self.people:
            return False
        if self.rng.random() > 0.1 + 0.2 * speaker.extraversion:
            return False
        cands = [(abs(r.warmth), pid, r.warmth) for pid, r in speaker.relations.items()
                 if pid != listener.id and pid in self.people and r.meetings
                 and abs(r.warmth) >= 0.35 and r.role not in ("partner", "dating")]
        if not cands:
            return False
        self.gossiped.add(speaker.id)
        _, pid, w_sp = max(cands, key=lambda c: c[0] + self.rng.uniform(0, 0.3))
        other = self.people[pid]
        name = other.first_name
        pron = "He" if other.sex == "Male" else "She"
        knows = pid in listener.relations and listener.relations[pid].meetings > 0
        trust = max(0.0, listener.rel(speaker).warmth)
        if w_sp > 0:
            likes = [t for t, v in other.top_interests(6) if listener.interest(t) > 0.2]
            topic = likes[0] if likes else (other.top_interests(1) or [("people", 0)])[0][0]
            line = self.pick([f"Have you met {name}? {pron}'s lovely. Mad about {topic.lower()}, like you.",
                              f"You should meet {name}. One of my favourite people."]) if not knows                 else self.pick([f"How's {name} doing? I really like {other.sex == 'Male' and 'him' or 'her'}.",
                                f"{name} is such a good person, isn't {pron.lower()}?"])
        else:
            line = self.pick([f"Between us, I can't stand {name}.",
                              f"Watch out for {name}. Not a nice person, honestly."])
        self.say(speaker, line)
        r_l = listener.rel(other)
        if knows:
            same = (r_l.warmth > 0) == (w_sp > 0) and abs(r_l.warmth) > 0.15
            if same:
                reaction = "agree"
                reply = "I know! " + (f"{pron}'s great." if w_sp > 0 else "Tell me about it.")
                listener.rel(speaker).nudge(0.04)
                speaker.rel(listener).nudge(0.04)
            elif w_sp < 0 and r_l.warmth > 0.3:
                reaction = "defend"
                reply = f"Really? I like {name} a lot, actually."
                listener.rel(speaker).nudge(-0.05 * (1.2 - listener.effective_agreeableness))
            else:
                reaction = "noted"
                reply = "Hm, I don't really know what to think of " + name + "."
            # taking sides, a little
            r_l.nudge(0.12 * trust * w_sp)
        else:
            reaction = "heard"
            reply = f"I'll have to meet {name}." if w_sp > 0 else f"Good to know. I'll keep away."
            r_l.warmth = clamp(r_l.warmth + 0.25 * trust * w_sp)     # a reputation, before meeting
        self.say(listener, reply)
        self.note(f"gossip: {speaker.first_name} {'likes' if w_sp > 0 else 'dislikes'} {name} "
                  f"({w_sp:+.2f}); {listener.first_name} -> {reaction}")
        self.result.gossip.append((speaker, listener, other, 1 if w_sp > 0 else -1, reaction))
        self.now = self.now.add(minutes=10)
        return True
