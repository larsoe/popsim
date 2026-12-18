"""
guide.py - The town guide: key institutions, how things work, and the rules.

guide(world) returns [(topic, [(heading, text, person ids)])]. The text is
written from the town as it is right now (who the mayor is, today's taxes,
the rents, the opening hours...), so it stays true as the town changes. The
viewer shows it with the H key or the Guide button; place
and people names in it are links.
"""

from economy import WAGE, DAILY_INCOME, COST_OF_LIVING, PRICE
from gametime import DAYS_PER_SEASON, SEASONS, TICKS_PER_DAY

H = TICKS_PER_DAY // 24
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def kr(v):
    return f"{v:,.0f}".replace(",", " ") + " kr"


def days_text(days):
    days = sorted(days)
    if days == list(range(7)):
        return "every day"
    if days == list(range(6)):
        return "Mon-Sat"
    if days == list(range(5)):
        return "Mon-Fri"
    return ", ".join(DAYS[d] for d in days)


def clock(t):
    return f"{t // H:02d}:{t % H * 10:02d}"


def guide(w):
    town = w.town
    out = []

    # ---- At a glance ----
    from town import STOPS
    residents = [l for l in w.lives if l.role != "visitor"]
    lines = "; ".join(f"{ln.name}: {' - '.join(ln.stops)}" for ln in town.lines)
    out.append(("The town at a glance", [
        (None, f"Welcome! {len(residents)} people live here, in {len(STOPS)} neighbourhoods round "
               f"the bus stops: {', '.join(sorted(STOPS))}. The old town round Market Square has "
               f"winding lanes; Central Station and the University are laid out in a grid; Meadowbrook, "
               f"west of the river, is the newest part of town.", []),
        ("Time", f"A day has 24 hours, shown in 10-minute steps. A year has four seasons "
                 f"({', '.join(SEASONS)}) of {DAYS_PER_SEASON} days, four weeks each. Today is "
                 f"{w.now.weekday} {w.now.season} {w.now.day}, year {w.now.year}.", []),
        ("Buses", f"Three lines: {lines}. Central Station, Lakeside, Market Square and Harbour "
                  f"are where lines meet.", []),
        ("Water", "The river runs north to south west of the centre. You can cross it on Mill "
                  "Bridge (Mill Road), the footbridge on the Lake Path, or the Brook Path "
                  "footbridge from Meadowbrook. The sea is to the east: Harbour Waters, the "
                  "Ferry Quay and Sandvik Beach.", []),
    ]))

    # ---- The Town Hall ----
    pol = w.politics
    from politics import PARTIES, PROGRAMMES, ELECTION_DAY, DEBATE_DAY
    mayor = w.everyone.get(pol.mayor)
    hall = town.by_kind["townhall"][0]
    items = []
    if mayor is not None:
        items.append(("The mayor", f"{mayor.person.name} ({pol.party}) is mayor and works at "
                                   f"{hall.name}, Monday to Friday 08:00-16:00. The mayor is elected "
                                   f"for a year.", [mayor.person.id]))
    plans = "; ".join(PROGRAMMES[p] for p in pol.programmes) or "no extra programmes"
    items.append(("What the town does now", f"Programmes: {plans}. Income tax {100 * pol.tax_rate():.0f}% "
                  f"of wages, business tax {100 * pol.business_tax_rate():.1f}% of sales. The town's "
                  f"account: {kr(pol.treasury)}. If it runs out, the mayor has to cut the dearest "
                  f"programme.", []))
    for party, spec in PARTIES.items():
        n = len(pol.members(party))
        items.append((party, f"{spec['issues'][0].upper() + spec['issues'][1:]}. Income tax {100 * spec['tax']:.0f}%. "
                             f"{n} members.", []))
    items.append(("The election", f"Every spring. The parties pick their candidates on Spring 1 and "
                  f"hold rallies on Town Square; the candidates debate at {hall.name} on Spring "
                  f"{DEBATE_DAY + 1} (19:00). Voting is on Saturday, Spring {ELECTION_DAY + 1}, at "
                  f"{hall.name}, 08:00-20:00, for everyone 18 and over who lives here. The votes are "
                  f"counted at 20:00 and the new mayor starts on Monday.", []))
    out.append(("Town Hall and politics", items))

    # ---- Money ----
    from business import SAVINGS_RATE, PERSON_LOAN_RATE, BUSINESS_LOAN_RATE, PERSON_LOAN, LOAN_DAYS
    bank = w.economy.bank.place
    by_qual = {}
    from education import REQUIRES
    for title, wage in WAGE.items():
        by_qual.setdefault(REQUIRES.get(title, "none"), []).append((wage, title))
    pay = []
    for q, label in (("college", "college degree"), ("driver licence", "driver licence"),
                     ("high school", "high school"), ("none", "no qualifications")):
        jobs = sorted(by_qual.get(q, []), reverse=True)[:4]
        if jobs:
            pay.append(f"{label}: " + ", ".join(f"{t} {kr(v)}" for v, t in jobs))
    out.append(("Money and the bank", [
        ("Pay", "Wages are paid per shift. " + "; ".join(pay) + ".", []),
        ("Without a job", f"Students get {kr(DAILY_INCOME['student'])} a day, pensioners "
                          f"{kr(DAILY_INCOME['retired'])} and the unemployed {kr(DAILY_INCOME['unemployed'])}. "
                          f"Bills (power, phone, insurance) cost about {kr(COST_OF_LIVING)} a day; food "
                          f"(see Food) and rent (see Homes) come on top. Every payment is on the Money "
                          f"page of a person's or a business's diary.", []),
        (bank.name, f"Open {days_text(range(6))} 09:00-16:00. Savings earn {100 * SAVINGS_RATE:.0f}% a "
                    f"year. People can borrow (up to {kr(PERSON_LOAN['worker'])} for workers) at "
                    f"{100 * PERSON_LOAN_RATE:.0f}%, paid back over {LOAN_DAYS} days; businesses at "
                    f"{100 * BUSINESS_LOAN_RATE:.0f}%. Ask for a loan in person at the bank.", []),
        ("Pay day", "Wages are paid every Friday at 16:00, for the shifts worked that week. Someone who "
                    "leaves a job is paid what they are owed the same night.", []),
        ("Taxes", f"Income tax ({100 * pol.tax_rate():.0f}% of wages now) and business tax (on sales) build "
                  f"up every day and are collected every 4 weeks, on the 1st of each season (next in "
                  f"{pol.next_tax_day()} days). Whoever can't pay from their pocket pays from savings; if "
                  f"that isn't enough, the bank lends them the rest. The rates depend on the mayor's party.", []),
    ]))

    # ---- Homes ----
    from housing import RENT, SOCIAL, SOCIAL_FULL_RENT, LANDLORDS
    homes = sorted(((RENT.get(p.orig_name, 2200), p.name) for p in town.places
                    if p.kind == "home" and p.name != SOCIAL), reverse=True)
    rents = ", ".join(f"{n} {kr(r)}" for r, n in homes)
    out.append(("Homes and rent", [
        ("Rent", f"Rent is paid every Monday, per household, shared by those who live there. "
                 f"A week's rent: {rents}.", []),
        ("Landlords", f"{LANDLORDS['flats']} lets the flats and {LANDLORDS['houses']} the houses. "
                      f"They keep a quarter of the rent for repairs.", []),
        ("Can't pay?", f"A household that can't pay falls behind. Their congregation may help, then "
                       f"the town's rent support (if the mayor runs it). After two weeks behind they "
                       f"must move: to a cheaper home, or to {SOCIAL} at Westhill, the town's social "
                       f"housing ({kr(RENT[SOCIAL])} a week; the town pays the rest of the "
                       f"{kr(SOCIAL_FULL_RENT)}). When their money recovers they move out again.", []),
        ("Moving", "People who do well may move to a nicer home; a couple who split up means one "
                   "of them moves out to any free home.", []),
        ("Buying a house", f"Flats are rented; houses can be owned ({len(w.market.owned)} are now). A house "
                           f"costs about 120 weeks' rent. Buyers pay a 15% deposit and borrow the rest from "
                           f"the bank (5% a year), paid every 4 weeks instead of rent - a bit less than the "
                           f"rent would be. The mortgage may cost no more than about 40% of the household's "
                           f"income.", []),
        ("Selling", "Owners sell when they move away or move out, when they want something bigger, or "
                    "when they fall two payments behind (the bank makes them sell). Coast Homes sells an "
                    "empty house now and then. A house for sale is listed in Monday's paper, shown at a "
                    "viewing on Saturday at 11:00, and sold on Sunday to the highest bid; with no bids the "
                    "price comes down and it is listed again. The bank is paid first, the rest goes to the "
                    "sellers.", []),
    ]))

    # ---- Work and learning ----
    from education import COURSES, STUDY_DAYS, SPONSOR_AFTER, NEEDS_FIRST
    need = {}
    for title, q in REQUIRES.items():
        if q != "elected":
            need.setdefault(q, []).append(title)
    reqs = "; ".join(f"{q}: {', '.join(sorted(t))}" for q, t in sorted(need.items()))
    courses = []
    for q, c in COURSES.items():
        place = next((p.name for p in town.places if p.kind == c["where"]), c["where"])
        courses.append(f"{c['name']} ({q}) at {place}, {days_text(c['days'])} {clock(c['start'])}-"
                       f"{clock(c['end'])}, {c['sessions']} evenings, {kr(c['cost'])}, then a test")
    out.append(("Work and learning", [
        ("Qualifications", f"Some jobs need one. {reqs}. Nobody unqualified is hired: the job "
                           f"stays empty instead.", []),
        ("Getting one", f"Students at the University get a degree after {STUDY_DAYS} days of "
                        f"lectures. Adults take evening courses: " + "; ".join(courses) + ". "
                        f"College needs high school first. If a job has been empty for "
                        f"{SPONSOR_AFTER} days, the employer pays for someone to train for it.", []),
        ("At work", "Being late costs pay and standing with the boss; someone with low standing "
                    "is the first to go when a business has to cut staff. Unhappy workers look "
                    "for better-paid jobs.", []),
    ]))

    # ---- Opening hours ----
    from town import OPENING, PLACE_INFO, HOLIDAY_SHUT
    hours = []
    for kind, (o, c, days) in OPENING.items():
        places = [p.name for p in town.places if p.kind == kind]
        if not places or kind in ("depot",):
            continue
        hours.append((PLACE_INFO.get(kind, (kind,))[0],
                      f"{', '.join(places)}: {days_text(days)} " +
                      ("open all hours" if (o, c) == (0, 24) else f"{o:02d}:00-{c % 24:02d}:00")))
    shut = sorted({PLACE_INFO[k][0] for k in HOLIDAY_SHUT if k in PLACE_INFO})
    out.append(("Opening hours", [(h, t, []) for h, t in hours] + [
        ("Public holidays", f"On National Day these are shut and their staff have the day off: "
                            f"{', '.join(shut)}. Cafés, bars, the hotel, buses and the health "
                            f"centre keep going.", [])]))

    # ---- Getting around ----
    from town import RUSH, LATE, SERVICE
    out.append(("Buses and getting around", [
        ("Timetable", f"Buses leave the ends of each line every 30 minutes from {clock(SERVICE[0])} to "
                      f"{clock(SERVICE[1])}, every 20 minutes in the weekday rush hours "
                      f"({clock(RUSH[0][0])}-{clock(RUSH[0][1])} and {clock(RUSH[1][0])}-{clock(RUSH[1][1])}). "
                      f"Late buses run after midnight on Friday and Saturday nights. Lines 1 and 3 run "
                      f"every 20 minutes when the weekend boat leaves and comes back, and all lines "
                      f"before and after big events.", []),
        ("Drivers", f"Every bus needs a driver from the Bus Depot by Central Station; drivers change "
                    f"at Central Station (Line 3, which doesn't go there, at its end stop). With too few drivers some lines run less often, but evenly "
                    f"spaced. Under Green Fjord the buses run every 20 minutes all day.", []),
        ("Walking", "People walk along streets and footpaths. Most take the bus if the walk is longer "
                    "than about 20 minutes and the bus is not much slower.", []),
    ]))

    # ---- Faith ----
    from religion import FAITHS, devotion_word
    rel = w.religion
    items = []
    for f, spec in FAITHS.items():
        n = sum(1 for l in w.lives if l.person.faith == f)
        priests = rel.priests(f)
        name, season, day, where, s, e = spec["celebration"]
        items.append((f"The {f}", f"{n} believers. House of worship: {spec['place']}. Priests "
                      f"({spec['priest']}s): {', '.join(l.person.name for l in priests) or 'none at the moment'}. "
                      f"Service {('Sunday', 'Friday')[spec['weekday'] == 4]} {clock(spec['service'][0])}. "
                      f"{name}: {season} {day}, at {where}. The congregation's fund: {kr(rel.funds[f])}.",
                      [l.person.id for l in priests]))
    items.append(("Living together", "About a third of the town is not religious. Most friendships "
                  "cross the lines, but devout believers can take issue with other faiths, and couples "
                  "of different faiths row more. The congregations help members with the rent and "
                  "the priests visit the lonely.", []))
    out.append(("Faith", items))

    # ---- Events and leisure ----
    from social import CLUBS, CLUB_ORGANISERS, NATIONAL_DAY, FESTIVAL_DAY, VENUE_CAPACITY, EVENT_CAPACITY
    from baseball import TEAM, TICKET as BB_TICKET, ROSTER
    from boat import TICKET, DISCOUNT, SEATS
    from visitors import ROOMS, ROOM_PRICE, PITCHES, PITCH_PRICE
    clubs = "; ".join(f"{c['name']} ({DAYS[c['weekday']]} {clock(c['start'])}, {c['place']})" for c in CLUBS)
    caps = ", ".join(f"{k} {v}" for k, v in VENUE_CAPACITY.items())
    out.append(("Events and leisure", [
        ("National Day", f"Spring {NATIONAL_DAY}: a parade on Town Square, 10:00-15:00. A public "
                         f"holiday (see Opening hours).", []),
        ("Harbour Festival", f"Three days of music on Town Square from Friday, Summer {FESTIVAL_DAY}, "
                             f"14:00-23:00, {kr(250)} a day. It brings many visitors to town.", []),
        ("Festivals need a club", f"The film festival is run by the Film Club and the book fair by "
                                  f"the Book Circle, but only if the club has at least "
                                  f"{CLUB_ORGANISERS} members.", []),
        ("Full is full", f"Venues hold only so many: {caps}; the National Day parade "
                         f"{EVENT_CAPACITY['national']}, the festival {EVENT_CAPACITY['festival_town']}. "
                         f"The last to arrive are turned away.", []),
        ("Clubs", clubs + ". Members talk friends into joining.", []),
        ("Christmas", "From early December (Winter 8) people buy presents for their partner and close "
                      "friends - something the other person likes. On Christmas Eve (Winter 24) households "
                      "have dinner at home and open their presents; people on their own join a friend. "
                      "Christmas Day and Boxing Day are public holidays.", []),
        ("Midsummer", "A bonfire on Sandvik Beach on the evening of Summer 23. Summer also has street "
                      "parties on the busiest streets.", []),
        ("Neighbours", "People in the same building or the next one along the street are neighbours: they "
                       "say hello, borrow things - and now and then complain about the noise.", []),
        ("Gossip", "News travels from friend to friend and grows in the telling; some people make things "
                   "up. What the town says about someone (their reputation, in their panel) colours how "
                   "people take to them and how they vote; bad talk about a café or shop keeps some "
                   "customers away for a couple of weeks.", []),
        ("The " + TEAM, f"{ROSTER} townspeople play baseball at University Ballpark: training "
                        f"Tuesday and Thursday 18:00, games on Sundays from spring to autumn "
                        f"(home games 14:00, {kr(BB_TICKET)}). Six teams; the top two meet in a final.", []),
        ("The weekend boat", f"Leaves the Ferry Quay Friday 18:00, back Sunday 18:00. {SEATS} seats at "
                             f"{kr(TICKET)}; book Monday-Thursday. Seats left on Friday are "
                             f"{100 * DISCOUNT:.0f}% off. Be at the quay by 17:00: miss it and the "
                             f"ticket is lost.", []),
        ("Staying over", f"Harbour Hotel: {ROOMS} rooms, {kr(ROOM_PRICE)} a night. Parkside Campsite "
                         f"(south of South Park): {PITCHES} pitches, {kr(PITCH_PRICE)} a night, open "
                         f"all year.", []),
        ("Prices", f"Coffee {kr(PRICE['cafe'])}, a night at the pub about {kr(PRICE['bar'])}, cinema "
                   f"{kr(PRICE['cinema'])}, a book {kr(PRICE['book'])}, a record {kr(PRICE['song'])}, "
                   f"a board game {kr(PRICE['game'])}, gear for a new hobby {kr(PRICE['activity'])}.", []),
    ]))

    # ---- Food and gardens ----
    from food import PORTION, FRIDGE, PRICES as MEAL, CANTEENS
    from garden import PLANTS, BOUQUET, ACCESSORIES
    rest = [p for p in town.places if p.kind == "restaurant"]
    gc = town.by_kind["garden"][0]
    canteens = sorted({p.name for p in town.places if p.kind in CANTEENS})
    out.append(("Food and gardens", [
        ("Meals", "People get hungry and eat two or three times a day: breakfast, lunch and dinner. "
                  "Hungry people get grumpy and tired.", []),
        ("The fridge", f"Groceries cost {kr(PORTION)} a meal; a fridge holds up to {FRIDGE} meals a "
                       f"person, and the household shares it. People shop when it is running low. With "
                       f"an empty fridge and a rumbling stomach they order a takeaway pizza "
                       f"({kr(MEAL['takeaway'])}).", []),
        ("Packed food", "People pack a lunch for work if there is no canteen (thrifty people even if "
                        "there is), and food for trips to the forest, the lake or the mountains.", []),
        ("Eating out", f"Restaurants ({', '.join(p.name for p in rest)}): lunch {kr(MEAL['restaurant_lunch'])}, "
                       f"dinner {kr(MEAL['restaurant_dinner'])}, 11:00-23:00. Cafés sell sandwiches, soup and "
                       f"cake ({kr(MEAL['cafe'])}); the pubs serve dinner ({kr(MEAL['pub'])}). Canteens "
                       f"({kr(MEAL['canteen'])}) at {', '.join(canteens)}. Staff at cafés, restaurants, bars "
                       f"and the hotel eat at work. Events have food stalls. Couples go out for dinner now "
                       f"and then.", []),
        (gc.name, f"By the Old Mill, open every day 09:00-18:00: houseplants ({kr(PLANTS['houseplant'][0])}), "
                  f"herbs, flowers for the balcony or garden, vegetable seedlings for those with a garden, "
                  f"{', '.join(ACCESSORIES)}, and bouquets ({kr(BOUQUET)}) for partners and birthdays.", []),
        ("Plants", "Plants need watering every few days (outdoor ones get the rain). Left too long - "
                   "away on the boat, or just forgotten - they wilt and die. Gardening keeps them "
                   "thriving. Vegetable beds give a harvest every week in summer and autumn, straight "
                   "into the fridge. Outdoor plants are cleared away when winter comes.", []),
    ]))

    # ---- Health ----
    from health import ILLNESS, CONDITIONS, DOCTOR_FEE, MEMBERSHIP, VISIT, TRAINER, CLASSES
    clinic = town.by_kind["clinic"][0]
    gym = town.by_kind["gym"][0]
    days = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    classes = ", ".join(f"{days[d]} {h:02d}:00 {c}" for d, (h, c) in sorted(CLASSES.items()))
    members = sum(1 for l in w.lives if getattr(l, "gym", None) is not None)
    out.append(("Health and fitness", [
        ("Colds and flu", "Colds go round all year and flu in autumn and winter; people catch them from those "
                          "they spend time with indoors, less easily when they are fit. Flu means a week at "
                          "home; a cold usually doesn't. Sick days are paid at 80% by the town.", []),
        (clinic.name, f"Doctors see people with flu or injuries, and those with a long-term condition every "
                      f"4 weeks ({kr(DOCTOR_FEE)} a visit, weekdays).", []),
        ("Injuries", "Hard sport now and then means a sprain or a strain, and a couple of weeks without sport.", []),
        ("Fitness", "Exercise (the gym, sport, hiking, walking the dog) makes people fitter; fit people have "
                    "more energy and get ill less. Without exercise fitness slowly fades.", []),
        (gym.name, f"Open every day 06:00-22:00. {members} members ({kr(MEMBERSHIP)} every 4 weeks), or "
                   f"{kr(VISIT)} a visit; a personal trainer {kr(TRAINER)}. Classes: {classes}.", []),
    ]))

    # ---- Classes and photography ----
    from classes import TEACHER_SKILL, FEE, TEACHER_PAY, CAMERA
    cl = w.classes
    days = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    running = []
    for c in cl.courses:
        t = w.everyone.get(c.teacher)
        running.append((c.name, f"{days[c.weekday]}s {c.start // 6:02d}:00 at {c.place.name}, taught by "
                                f"{t.person.name if t else '?'} ({len(c.students)} students)", [c.teacher]))
    out.append(("Classes and photography", [
        ("Evening classes", f"Every season, one evening a week: photography, painting, pottery and the choir at "
                            f"the Community Centre; cooking at Bella Piazza, gardening at Millbrook Garden "
                            f"Centre, climbing at Fjord Fitness. {kr(FEE)} for the season. A class needs a "
                            f"teacher from town who is really good at it (skill {TEACHER_SKILL} or more), paid "
                            f"{kr(TEACHER_PAY)} a class - no teacher, no class.", []),
    ] + running + [
        ("Photography", f"Photographers take pictures on their outings, at the photography class and (with a "
                        f"camera from Snapshot Photo, {kr(CAMERA)}) at events. Their best photos are in their "
                        f"panel; the best of the week is in the paper. The Photo Club meets on Thursday evenings "
                        f"at the Community Centre and holds an exhibition each season if it has enough members.", []),
    ]))

    # ---- Who owns what ----
    from ownership import SHARE, SALE_DAYS
    from market import INVEST_DEPOSIT
    ow = w.ownership
    owners = [(b.name, f"owned by {ow.owner_of(b)}", [b.owner] if b.owner is not None else [])
              for b in w.economy.businesses.values() if not b.public and b.open]
    lets = []
    for o in w.market.owned:
        if o.landlord and o.owners[0] in w.everyone:
            lets.append((f"A house in {o.place.name}", f"let by {w.everyone[o.owners[0]].person.name} for "
                                                         f"{kr(o.rent)} a week", list(o.owners)))
    out.append(("Who owns what", [
        ("Business owners", f"The small businesses (cafés, bars, restaurants, shops, the vet, the gym...) belong "
                            f"to people in town, who usually work there. Big ones belong to outside companies; "
                            f"public places to the town. Every Friday an owner takes {int(SHARE * 100)}% of a good "
                            f"week's profit and puts in money of their own after a bad one.", []),
        ("Selling a business", f"Owners who retire may hand over to a long-serving employee. Otherwise they "
                               f"sell, as do owners who move away or are struggling: it is advertised in the "
                               f"paper and sold {SALE_DAYS} days later to someone in town or a company.", []),
        ("Landlords", f"Well-off people buy houses to let out ({int(INVEST_DEPOSIT * 100)}% deposit). They set "
                      f"their own rent, collect it every week, pay the mortgage and repairs. Landlords who "
                      f"leave repairs or put the rent up are gossiped about, and their tenants move out sooner.",
         []),
    ] + owners + lets))

    # ---- Pets ----
    from pets import FOOD, GOLDFISH, BOWL, VET
    pets = w.pets.pets
    n = {k: sum(1 for pt in pets if pt.kind == k) for k in FOOD}
    shop = town.by_kind["petshop"][0]
    vet = town.by_kind["vet"][0]
    out.append(("Pets", [
        (None, f"The town has {n['dog']} dogs, {n['cat']} cats and {n['goldfish']} goldfish.", []),
        ("Getting one", f"Puppies and kittens come from litters: owners give them to friends who want a "
                        f"pet. Goldfish come from {shop.name} ({kr(GOLDFISH)}, and {kr(BOWL)} for a bowl).", []),
        ("Looking after them", f"Pet food from {shop.name} (a dog eats about {kr(FOOD['dog'] * 7)} a week, "
                               f"a cat {kr(FOOD['cat'] * 7)}). Ill pets go to {vet.name} on weekdays "
                               f"({kr(VET[0])}-{kr(VET[1])}). A pet left hungry or ill gets weaker; badly "
                               f"neglected pets are given to someone else.", []),
        ("House rules", "No dogs in the flats (Fjordby Housing's rule): a dog owner who moves into a flat "
                        "must find the dog a new home. Cats and goldfish are fine anywhere.", []),
        ("Dogs", "Dogs are walked twice a day in the park. Dog owners who meet there get to know "
                 "each other.", []),
        ("A household's pets", "Pets belong to the whole household. The grown-ups take turns walking the "
                               "dog (whoever has done fewest walks lately and is free); someone doing most "
                               "of them grumbles. There is one stock of pet food at home, whoever passes "
                               "the pet shop buys more, anyone takes a sick pet to the vet, and the bills "
                               "are shared. If the household splits up, a pet goes with whoever loves it "
                               "most (if pets are allowed where they move).", []),
        ("Away?", "When the whole household is away, a friend in town feeds the pets.", []),
    ]))

    # ---- Families ----
    from family import (PREGNANCY_DAYS, CHILD_COST, KINDERGARTEN_FEE, CHILD_BENEFIT, LEAVE_DAYS)
    from people import CHILD_SPEED
    F = w.family
    kids = [l for l in w.lives if l.role == "child"]
    out.append(("Families", [
        (None, f"{len(kids)} children live in town; {w.stats['births']} babies born and {w.stats['deaths']} "
               f"deaths so far. Hilltop Cemetery has {len(F.graves)} graves.", []),
        ("Babies", f"A man and a woman living together can have a baby (she is pregnant for {PREGNANCY_DAYS} "
                   f"days); how likely depends on her age, how much they want children, money, and how many "
                   f"they have. Two women can have one with a donor; two men, and singles who really want a "
                   f"child, adopt. Babies are born at the Health Centre.", []),
        ("Growing up", f"Children age {CHILD_SPEED} times faster than adults until 18. Parents take parental "
                       f"leave in turn ({LEAVE_DAYS[0]} + {LEAVE_DAYS[1]} days, paid by the state); then Little "
                       f"Fjord Kindergarten (1-5; parents take turns dropping off and picking up), school "
                       f"(6-17), a Saturday job for some teens; at 18 they finish school, look for work and "
                       f"move out when they can afford it. Children only make plans with other children, and "
                       f"never at a bar.", []),
        ("The cost", f"A child costs about {kr(CHILD_COST * 28)} every 4 weeks in food and clothes, plus "
                     f"{kr(KINDERGARTEN_FEE)} for kindergarten (to the town); the state pays {kr(CHILD_BENEFIT)} child "
                     f"benefit per child every 4 weeks.", []),
        ("Death", "Old age (the risk rises steeply after 70; most live to about 80-85), illness (long-term "
                  "conditions, flu in the old) and rare accidents. Seriously ill people go to the hospital "
                  "outside town first; some come home. A funeral follows a few days later (at their house of "
                  "worship, or the chapel at Hilltop Cemetery), family and friends grieve and visit the grave. "
                  "Money, homes and businesses go to the partner, then the children; otherwise to relatives "
                  "elsewhere.", []),
        ("Family trees", "Everyone has a family tree (the Family tab of the diary): grandparents, parents, "
                         "brothers and sisters, partners (and former ones), children and grandchildren, with "
                         "relatives elsewhere and the dead. Click a relative in town to open them.", []),
    ]))

    # ---- Land and building ----
    from plots import AUCTION_DAYS, PERMIT_FEE, SALES
    P = w.plots
    from collections import Counter
    c = Counter(pl.status for pl in P.plots)
    out.append(("Land and building", [
        (None, f"The town owns {c['town']} empty plots (the little squares along the streets). "
               f"{c['forsale']} for sale, {c['building'] + c['sold'] + c['permit']} sold and being built on, "
               f"{c['home']} new houses and {c['business']} new businesses so far.", []),
        ("Buying a plot", f"Each season the mayor puts a few plots up for sale (Enterprise "
                          f"{SALES['Enterprise Party']}, Labour {SALES['Harbour Labour']}, Culture "
                          f"{SALES['Town & Culture']}, Green {SALES['Green Fjord']}): advertised in the paper, then "
                          f"{AUCTION_DAYS} days of bids; the highest bid wins. A building permit from the Town Hall "
                          f"costs {kr(PERMIT_FEE)} and takes a few days (and is sometimes refused).", []),
        ("Building", "People who want to build (well-off adults with steady incomes) choose a house or, if "
                     "they're good at something, a business that fits (a bakery café, a shop, a workshop). "
                     "They build it themselves in the evenings and at weekends (friends help; slower and "
                     "cheaper) or hire Fjordbuild Contractors (faster, dearer). Materials come in loads from "
                     "Millbrook Timber & Tools; the bank lends for the build.", []),
        ("On the map", "Light yellow: for sale. Medium yellow: sold and being built on (with scaffolding). "
                       "Dark yellow: a finished home. Orange: a finished business.", []),
    ]))

    # ---- Bank statements ----
    out.append(("Bank statements", [
        (None, "Every Sunday night each person and each business gets a statement for the week: "
               "balances at the start and end (pocket money, savings and loans; a business's cash and "
               "loans), income and spending by category, and every payment (a business's sales are one "
               "line a day). They are stored in a file next to the save (population_statements.db) "
               "and read on the Statements tab of the Diary page. People and businesses only remember "
               "the last two weeks of payments themselves.", []),
    ]))

    # ---- The newspaper ----
    out.append(("The Harbour Post", [
        (None, "The town's newspaper comes out every Monday morning: the week's biggest story, "
               "politics, town talk, faith, sports, goals reached, business, jobs, homes, courses, "
               "the weekend boat, buses, birthdays, visitors, the weather and what's on. Old issues "
               "are kept (W, or the Paper button).", []),
    ]))
    return out
