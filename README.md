# Population simulator

Setup (Python 3.10 or newer; once per machine):

    pip install -r requirements.txt   # Windows: py -m pip install -r requirements.txt
                                      # (if pygame won't build on a very new Python: pip install pygame-ce numpy)

Run:

    python map_view.py                # watch the town live (400 people)
    python map_view.py --load         # continue the town saved in population.db
                                      # up/down: 8 speeds, 1 game hour = 3 s down to 6 min
    python map_view.py --people 80 --seed 7
    python tests_town.py              # checks for map, schedules and movement
    python tests_social.py            # checks for weather, money, plans, friction, romance (~30 s)
    python tests_paper.py             # checks for ambitions, the newspaper and the people page
    python tests_events.py            # checks for the ballpark, baseball, campsite and festivals
    python tests_society.py           # checks for favourites, inventory, politics and religion
    python tests_food.py              # checks for money pages, meals, fridges, restaurants, plants
    python demo_cafe.py               # old text demo: random café pairs, 8 people
    python demo_cafe.py --why         # show why each reaction happened
    python demo_cafe.py --seed 7 --days 10 --people 15
    python tests.py                   # checks for every rule below
    python catalog.py                 # list all topics

## Files

| File              | What it does |
|-------------------|--------------|
| `gametime.py`     | Calendar and clock (Stardew Valley calendar, 24-hour clock, 10-minute ticks) |
| `catalog.py`      | Loads books, films, songs, board games and outdoor activities, and gives each one topics |
| `people.py`       | People: taste, memory, skills, collection, relationships, character card |
| `conversation.py` | Two people talking about what they care about |
| `town.py`         | The map: 11 stops, 3 bus lines, 53 places, route planning |
| `streets.py`      | Roads, footpaths, bridges, the river, lake and sea, and where buildings stand |
| `routine.py`      | Households, jobs and shifts, daily schedules |
| `world.py`        | The town running in time: buses, movement, meetings, what activities do |
| `weather.py`      | Daily weather by season, snow cover and ice |
| `economy.py`      | Wages, pensions, cost of living, prices |
| `education.py`    | Qualifications, courses, who can do which job |
| `housing.py`      | Rent, landlords, moving to a cheaper or nicer home, social housing |
| `visitors.py`     | Hotel guests: arriving, staying, leaving (or moving to town) |
| `boat.py`         | The weekend boat: bookings, sailing, the holiday, coming back |
| `ambitions.py`    | What people want (a degree, a better job, savings, the boat, a nicer home, ...) |
| `newspaper.py`    | The weekly newspaper, out every Monday, and its archive |
| `baseball.py`     | The Harbour Gulls: players, training, the league, home and away games |
| `politics.py`     | Parties, the town budget, the mayor, the campaign and the election |
| `religion.py`     | The Tidekeepers and the Lantern Circle: priests, services, conflict, charity |
| `food.py`         | Hunger, the fridge, meals at home, packed lunches, canteens and eating out |
| `garden.py`       | Plants, Millbrook Garden Centre, watering, harvests, flowers as gifts |
| `guide.py`        | The town guide: institutions, how things work, rules (written from the live town) |
| `business.py`     | Businesses (sales, stock, suppliers, wages, rent, closing and reopening) and the bank |
| `social.py`       | Plans and invitations, game nights, clubs, town events, romance |
| `lifecycle.py`    | Birthdays, retiring, jobs, moving, newcomers, leaving, moving in, break-ups |
| `persistence.py`  | Save/load the town in SQLite (population.db) |
| `views.py`        | Friendship network, charts and diary views |
| `map_view.py`     | Pygame viewer: click people, buses, stops and buildings to see who is there |
| `demo_cafe.py`    | Older text demo: random café pairs |
| `data/`           | Names, ages, books, films, songs, board games, outdoor activities |

## The town

- **Streets.** Main roads carry the buses; streets run through the neighbourhoods;
  footpaths go through South Park, along the river (River Walk), round the lake, to the
  beach, the forest, the hills, the fields and out on the pier. The old town around Market
  Square has winding lanes; Central Station, the University and South Park are laid out in
  a grid; the villages have a few lanes each. Street names are written on the map.
- **Everyone follows them.** People walk along streets and paths (out of their door, round
  the corners, in at the other end); buses drive along their roads, round the bends. Walking
  times, bus times and plans are worked out along the streets, so trips are as long as the
  roads make them.
- **Bridges.** The river can only be crossed on Mill Bridge (Mill Road), the footbridge on
  the Lake Path, or the Brook Path footbridge from Meadowbrook.
- **300 people.** Meadowbrook is a new neighbourhood west of the river, south of Westhill
  Fields (terraces, flats, a grocer and a café); Line 1 now starts there and runs up Meadow
  Road. There are also new blocks in the old districts (Station Court, Market Court,
  Harbour View, Lakeview Flats, Forest Lodges, Elm Court), and more jobs at the big
  employers. `--people` still sets another number.
- **University Ballpark** (east of the University, on Ballpark Road): the home of the
  Harbour Gulls. **Parkside Campsite** (south of South Park, Camp Lane): 12 pitches, one
  warden, open all year.
- **Buildings face a street.** Every place stands by a street, near where it was planned,
  with its door on that street; the panel says which street ("Lives at Harbour Flats, Dock
  Street"). Grey houses along the streets are scenery (the rest of the town).
- **R** shows the bus routes on the roads.
- **3 bus lines, 11 stops.** Lakeside, Central Station, Market Square and Harbour are
  served by two lines each. They drive at about 24 km/h along the actual road and stop for a minute at each stop,
  so long stretches take longer: Line 1 and 2 take about 24 minutes end to end, Line 3
  (with two long stretches) about 34 minutes.
- **Every bus has a driver.** Bus driver is a job like any other (24 jobs at the Bus
  Depot by Central Station, paid by the town; the town fills them first). Early shift
  05:00-14:00, late shift 13:30-24:00, 6 days a week, and rush-hour drivers with a split
  shift (06:30-09:30 and 14:30-18:30).
- **A fixed timetable.** Buses leave each end of every line at set times: every 30 minutes,
  every 20 minutes at weekday rush hours (07-09, 15-18), and every 20 minutes on Lines 1
  and 3 when the weekend boat leaves (Friday 15-18) and comes back (Sunday 17-20). A bus
  that is early waits at the stop; at the end of the line it waits for its next departure
  (a late bus runs its trip late rather than skipping it), so buses stay evenly spaced.
- **Late buses** after Friday and Saturday: 00:30, 01:30 and 02:30, driven by night drivers.
- **People plan by the timetable.** They leave home (or wherever they are before) in time
  to catch the bus that gets them there, a few minutes early at the stop.
- **Too few drivers?** Every morning the depot counts the day's drivers. If there aren't
  enough for the full timetable, the most frequent lines run every 40 or 60 minutes instead,
  evenly spaced (the depot's diary and the news say so). Drivers' days off are staggered so
  every day has about as many. Driver jobs: 10 early (05:00-14:00), 10 late (13:30-24:00),
  6 rush-hour (weekdays, split shift), 5 night (Saturday and Sunday 00:00-03:30).
- **Central Station is where buses start and end.** Line 3 doesn't pass it, so its buses
  drive "not in service" (white with a coloured border) between the depot and Lakeside.
  Near the end of a shift a Line 1 or 2 driver hands the bus over at Central Station to a
  driver waiting at the depot (the bus waits for them to walk over); otherwise, and on
  Line 3, everyone gets off and the bus goes back to the depot. Drivers work up to 60
  minutes over rather than leave a gap. After rush hour the extra buses go back.
- **Running late.** Buses drive slower in rain, snow and storms, and stops take longer when
  many get on and off, so they fall behind the timetable. People who wait long for a bus,
  or miss one, arrive late. Late for work: less pay for the shift, and their standing at
  work drops (late too often: fired). Late for a plan: the friends waiting get a little
  annoyed (less so if they are easy-going).
- **Same seed, same town:** a run with the same `--seed` is identical every time.
- **53 places** around the stops: 18 home blocks, offices, town hall, factory, harbour,
  university, health centre, school, groceries, book/record/game/sports shops, cafés, bars,
  cinema, library, a bank, the bus depot, and nature (forest, mountain, lake, river, sea, beach, fields, park).
- **Routes:** people walk short trips. If walking would take longer than their personal
  limit (usually 20 min; 10 min for people over 70; 30 min for keen walkers), they take the
  bus, even if it is up to 30 min slower door to door: walk to a stop, wait, ride, change
  lines, walk the last bit. About 60% of trips use the bus. After an hour waiting at a
  stop they give up and walk.

## Daily life

- **Households:** singles, couples and flatmates share a home. Partners start out close.
- **Roles:** workers (office hours, factory shifts, rotas with evenings/weekends for
  shops, cafés, bars, cinema, health centre), students, retirees (67+), some unemployed.
- **Each day's plan** covers 00:00–24:00: sleep (with early birds and night owls),
  breakfast at home, work or lectures (leaving early enough to be on time), and free time
  chosen from their tastes:
  hobbies (season, daylight and setting must fit; age matters for demanding ones),
  café, bar, cinema, shops, library, board games / game night, a walk in the park, or
  reading/watching/listening at home. Groceries every 3–4 days per household.
  Eating and drinking happen automatically at home and at work.
- **What activities do:** hobbies are experiences and practice (skill grows); the cinema
  shows 3 films a day; shops sell what's on their wishlist or something that catches their
  eye; the library lends books; a book takes 3 evenings; game nights need 2+ players.
- **Meetings:** people in the same place, or on the same bus, may start a conversation
  (the conversation rules below). Most likely in cafés and bars, between extraverts and
  people who already like each other. Up to 4 conversations a day, one hour each.

## Viewer

Buttons under the map switch views (Map, Network, Charts, Diary) and control the
simulation (Pause, Slower, Faster, Next morning, Save, Load). Selecting a person draws a
**blue line home**, a **green line to their workplace** (the University for students) and a
red line to where they're heading if it's somewhere else. Buses drive centred on their
line's road. The keys below do the same as the buttons.

| Key | |
|---|---|
| click | a person, bus, stop or building; names in the panel can be clicked too |
| SPACE, UP/DOWN | pause, speed (8 steps: 1 game hour = 3 s ... 6 min) |
| M / G / C / D | map / friendship network / charts / diary of the selected person or business |
| B | all businesses: cash, last week's profit, debt, staff, customers (click one for its diary) |
| W | the newspaper (left/right or the numbers at the top: older issues) |
| P | everyone, A-Z by surname, with age, job, home, mood and faith; click a name (wheel / Page Up/Down to scroll); the Favourites button shows only your favourites |
| F | make the selected person a favourite (or click the star next to their name): a star wherever their name appears, and a gold ring on the map |
| H | the town guide: key institutions, how things work, and the rules (or the Guide button) |
| I | everything the selected person owns, with what they thought of it (or click "Owns ..." in their panel) |
| T | the selected person's last conversation |
| TAB | a random person |
| N | skip to tomorrow morning |
| S / L | save to / load from population.db |

- **Which version am I running?** The window title, the bottom-right corner and the
  terminal show the version and the folder it runs from.
- **Names are links.** In "What's happening" and in the diaries, the names of people and
  places are blue: click one to select that person or place.
- **Diary of a business:** select a shop, café, bar, the cinema, the factory, the bank...
  and press D (or the Diary button). It shows its week: the day's books (customers, sales,
  costs, profit, cash), who came in, who worked a shift, staff who were late, things that
  sold out, loans, layoffs, closing and reopening, plus a chart of its cash. The panel on
  the right shows its cash and last week's profit.
- **Smooth movement.** Nobody jumps: people walk at walking speed, wait at the stop, ride
  the bus along the road and walk the last bit, even within one 10-minute step. Shut-down
  businesses are greyed out on the map.
- The friendship network is recalculated every 6 game hours (and when you open it). Only
  people whose ties changed (a new friend, a new couple, a new dislike...) move; they
  glide to their new place over about a second. Everyone else stays exactly where they are.
- **Status follows the picture.** The panel shows what someone is doing at the moment
  they are drawn: walking while they're still on their way, "reading at home" once they
  are through the door.
- The viewer never runs more than one step per frame. If the window stalls, the town waits
  instead of jumping ahead.

## Social life

- **Plans:** a good conversation often ends with a plan ("let's go hiking on Saturday").
  Outgoing people invite friends, couples go on dates, board game fans invite 2–4 friends
  home for a game night, and outgoing people throw birthday parties. Guests can say no:
  not keen on the host, don't like the activity, can't afford it, too tired, or *won't go if
  someone they can't stand is coming*. Rain calls off outdoor plans. Not showing up hurts.
- **Clubs** (weekly): Thursday Pub Quiz, Saturday Hiking Club, Book Circle, Board Game Club,
  Film Club, Sea Bathers. Members talk friends into joining; members who
  can't stand other members drop out.
- **Town events:** each season has concerts (tribute and genre nights), market days, and a
  beach party (summer) or Christmas market (winter). People go if it suits their taste,
  money and the weather, and more readily if friends are going.
- **Festivals need passionate people.** The film festival is run by the Film Club and the
  book fair by the Book Circle: only if the club has at least 4 members. The organisers
  choose a theme they love, are there all day, and are named in the paper; with too few
  members there is no festival that season (and the paper says why).
- **National Day** (17th of spring): a parade on Town Square, 10:00-15:00. Offices, shops,
  the bank, schools and the factory are shut and their staff have the day off; cafés, bars,
  buses, the hotel and the health centre keep going. Most of the town turns out, rain or
  shine.
- **The Harbour Festival** (Friday to Sunday in midsummer): music on Town Square 14:00-23:00,
  250 kr a day. Big days bring three times as many visitors to the hotel and the campsite,
  and the buses run their busy timetable around them.
- **Full is full.** Venues have a capacity, and people don't know in advance that it will
  be full: the last to arrive are turned away (and go home a bit disappointed). The paper
  reports it.
- **Gossip:** sometimes a turn in a conversation is about someone else. Praise gives that
  person a good reputation with the listener before they've even met; bad-mouthing a bad
  one. Listeners who know the person take sides a little, or defend them.
- **Romance (adults):** single close friends who are attracted to each other may start
  dating and move in together after a while.
- **Couples wear down** from money worries, bad moods, too little time together (opposite
  shifts) and rows, which are likelier when they disagree a lot or are stressed. Jealousy
  flares when a partner gets close to someone attractive. Good moods mend things. When
  feelings fall low enough they split up (a few couples a year): the one who moves out takes
  any free home. Afterwards exes avoid each other for a while, mutual friends take sides
  (cooling towards one of them), and both are heartbroken for a while (no dating) or
  bounce back fast (a rebound). Now and then exes who still like each other get back together.
- **Life changes:** birthdays and ageing, retiring at 67, students graduating, the
  unemployed finding jobs, unhappy workers switching, people moving house, newcomers
  arriving, and the lonely and miserable sometimes leaving town.

## Not everyone likes each other

- **Chemistry:** every pair has a fixed chemistry. About 40% of pairs clash (bigger
  personality differences, two prickly people), about 25% click. Every meeting nudges the
  relationship towards it, and chemistry amplifies good or bad moments.
- **Friendship budget:** people keep up 3–8 close friendships (more for extraverts);
  beyond that the weakest fade. Friendships fade without contact.
- **Grudges last:** strong dislikes hardly fade.
- **Avoiding people:** people pick a different café or bar if someone they dislike is a
  regular there; walk out when their foe arrives; pointedly ignore each other; decline
  invitations if a foe is coming; leave clubs.
- **Forced contact:** at work and in clubs people talk to whoever is there, so clashing
  coworkers keep grating on each other. **Rivals**: much in common, but they clash.
  **Sore losers** at game night resent the winner.
- Over a game year, roughly half the town dislikes at least one person, with 50–60 dislike
  pairs and a handful of rivalries at any time; people have about 7 friends each.

## Weather, money, mood and energy

- **Weather** each day by season (sunny, cloudy, rain, snow, storm), with snow cover and
  frozen lakes. Skiing needs snow, skating needs ice, swimming and picnics need warm dry
  days; rain sends people to cafés, the cinema and home. Shown on the map.
- **Money:** wages per shift (paid by the employer), student allowance, pension,
  unemployment benefit; cost of living, groceries, coffee, drinks, films, purchases,
  tickets. Short of money, people choose free things.

## Qualifications and jobs

- **Three qualifications:** high school, college and driver licence. Jobs that need one:

  | Needs | Jobs |
  |---|---|
  | driver licence | bus driver, rush-hour driver |
  | college | teacher, lecturer, nurse, bank clerk, office worker, civil servant |
  | high school | factory and dock workers, librarian, shop staff in the book, record, sports and game shops, cinema host |
  | nothing | shop assistant (grocer), barista, bartender |

- **Nobody unqualified is hired.** If no qualified person applies, the job stays empty (the
  Businesses view shows staff numbers; an empty driver job means fewer buses).
- **Qualified jobs pay more** (college jobs 1 550-1 800 kr a shift, drivers 1 350, high
  school jobs 1 000-1 300, others about 900), so people go for them, and workers move up
  when a better-paid job they qualify for comes free.
- **Getting qualified:**
  - *From the start:* most adults have high school, about 4 in 10 a college degree, 1 in 4 a
    driver licence (depending on age).
  - *Students graduate* after 70 days of lectures and then look for work (or leave without a
    degree at 27).
  - *Courses:* driving lessons at the Bus Depot (Tue and Thu 18-20, 8 lessons, 8 000 kr),
    adult high school at South School (Mon and Wed 18-21, 24 evenings, 3 000 kr), evening
    college at the University (Tue and Thu 18-21, 40 evenings, 12 000 kr). People who are
    out of work, or in a poorly paid job (especially curious, open people), sign up when
    it would get them a better job and they can afford it and the evenings fit their
    shifts. The course ends with a test or exam that can be failed: then a few more
    sessions and another try (they give up after four).
  - *Trained on the job:* when a job that needs a qualification has been empty for two
    weeks, the employer pays for someone's course (one trainee at a time) and keeps the job
    for them until they pass.
- **News:** passing, graduating and failing is news people tell others in the following
  week. Friends are happy for them, rivals aren't impressed. People also talk about their
  evening classes.
- **In the panel:** each person's qualifications, course progress (and who pays), and a
  student's lecture days towards a degree.

## Housing, the hotel and the campsite

- **Rent.** Every home has a weekly rent per household (Student Housing 1 400 kr, cottages and
  flats about 1 800-2 800, houses 3 000-3 600, Market Lofts 3 800, Lakeside Villas 4 200),
  paid on Monday mornings and shared by the household, so living alone costs more. (Daily
  living costs are lower now that rent is separate.)
- **Landlords** are businesses: Fjordby Housing owns the blocks of flats, Coast Homes the
  houses, cottages, villas and farms. Rent comes in, upkeep and wages go out; their diaries
  show who paid, who fell behind and who moved.
- **Falling behind.** A household that can't pay is a week behind (and worried). After two
  missed weeks it moves to a home it can afford, or, if there is none, to **Westhill
  Court**, the town's social housing at Westhill (700 kr a week; the town pays the rest).
  When their money has recovered they move out again. Households doing well now and then
  move to a nicer home. Clicking a home shows its rent, free flats and landlord; the person
  panel shows their share of the rent and if they are behind.
- **Harbour Hotel** (10 rooms, 2 receptionists and 2 housekeepers). Tourists (more in summer
  and at weekends, 2-5 nights) and business travellers (weekdays, 1-2 nights) arrive by
  train at Central Station, walk to the hotel, pay 900 kr a night, and spend their days like
  locals off work: cafés, the pub, the beach, shops, the cinema, the forest, talking to people.
  On their last day they check out at 11:00 and walk back to the station. A guest who made
  friends here, or started seeing someone, may move to town instead.
- **Parkside Campsite** (12 pitches, 250 kr a night, one warden): campers come the same way,
  stay 1-4 nights, mostly in summer and at weekends; hardly anyone in winter.

## Money pages

Every payment is recorded: open someone's diary (D) and click **Money** to see this week's
money in and out by category (rent, food, bills, tax, events, shopping, savings...) and
every payment, newest first, with when, how much, what and where (scroll with the wheel).
Businesses have the same page: sales (with the customer), wages, stock, rent, tax.

## Food

- **Hunger:** people get hungry while awake and eat two or three times a day (breakfast,
  lunch, dinner) when they are hungry and it's a mealtime. Very hungry people get grumpy and
  tired. The person panel shows hunger and what's in the fridge.
- **The fridge:** groceries are bought by the meal (55 kr), up to 10 meals a person; the
  household shares the fridge and shops when it's running low. With an empty fridge and a
  rumbling stomach: a takeaway pizza. Bills are now 90 kr a day (food is no longer part of it).
- **Packed food:** a packed lunch for work without a canteen (thrifty people pack anyway),
  and food for trips to the forest, the lake or the mountains.
- **Eating out:** three new restaurants (Harbour Fish House, Bella Piazza at Market Square,
  Station Diner) for lunch and dinner, with cooks and waiters; couples go out for dinner and
  dates can be dinners. Cafés sell sandwiches, soup and cake; the pubs serve dinner; big
  workplaces have canteens; staff at cafés, restaurants, bars and the hotel eat at work;
  events have food stalls; the hotel serves its guests breakfast; campers cook their own.

## Plants and the garden centre

- **Millbrook Garden Centre** by the Old Mill (three staff): houseplants, herbs, flowers,
  vegetable seedlings (for houses with a garden), pots and soil, watering cans, garden tools,
  and bouquets. Plant lovers go now and then (most in spring).
- **Care:** plants need water every few days (outdoor plants get the rain). Left too long -
  away on the weekend boat, forgotten - they wilt and die. Gardening (the hobby) keeps them
  thriving. Outdoor plants are cleared away when winter comes.
- **Vegetables** give a harvest every week in summer and autumn, straight into the fridge.
- **Flowers as gifts:** for a partner or the person they're dating, and for the host of a
  birthday party.

## Politics

- **Four parties** (made up): **Harbour Labour** (rent support, a town jobs scheme; income tax
  10%), **Enterprise Party** (low taxes, 5% and 0.5% on business sales; cheaper rent for
  businesses; a leaner town hall), **Green Fjord** (buses every 20 minutes all day; upkeep of
  parks, beach and forest, which makes time outdoors nicer; tax 9%) and **Town & Culture**
  (half-price tickets for concerts, festivals and games; money for the Harbour Gulls; tax 9%).
- **Members and leanings:** about a third of adults are members, chosen by their situation
  (pay, wealth, owning a business, renting), interests and faith. Everyone leans more or
  less towards each party. In conversation, friends sway each other; two keen people who
  disagree can argue and cool a little. Strong leanings turn into joining (or switching).
- **The town budget:** income tax on wages and a tax on business sales come in every day; the
  town's running costs and the mayor's programmes go out (town helpers, park keepers and
  extra drivers are real jobs the town pays for). If the money runs out, the mayor cuts the
  dearest programme. The Town Hall's panel and the paper show the account.
- **The election** (one-year terms): the parties pick candidates on spring 1; each holds a
  rally on Town Square, and there is a debate at the Town Hall on spring 13 (the winner gains
  votes). On **spring 20** (a Saturday) people walk to the Town Hall to vote, 08:00-20:00 (rain,
  work and a bad mood keep some at home). Members vote for their party about 85% of the time;
  the rest by their leanings, and how the town is doing (mood, unemployment) counts for or
  against the mayor's party. The new mayor works at the Town Hall from Monday and their
  party's programmes start. The paper prints polls, the debate, the result and the budget.

## Religion

- **Two made-up faiths:** the **Tidekeepers** (the sea; faithfulness and looking after your
  own) at **Harbour Chapel**, with two priests (Tidewardens), service Sunday 10:00; and the
  **Lantern Circle** (light and learning; music and nature) at **Lantern Hall**, Forest Edge,
  with two Lanternkeepers, service Friday 19:00. About a third of the town in each, a third
  not religious. Households mostly share a faith.
- **Devotion** from casual to devout: the devout rarely miss a service; the collection goes
  to the congregation's fund. Services lift the mood and are a place to meet people.
- **Celebrations:** the Blessing of the Boats (summer 6, at the Harbour) and the Night of
  Lanterns (winter 14, on Mirror Lake), in the events calendar and the paper.
- **Conflict:** when faith comes up, a devout believer and someone of the other faith (or
  none) may disagree and cool towards each other, more if both are devout or not very
  agreeable. Couples of different faiths (with a devout partner) have more rows. Each faith
  leans towards two parties (Tidekeepers: Labour and Enterprise; Lantern Circle: Culture and
  Green).
- **Changing faith:** a close friend's or partner's faith can rub off; hard times can shake
  it; now and then someone converts. It's in the paper.
- **Charity:** the fund helps members who can't pay the rent (before the town's rent support),
  and the priests visit lonely members.

## Baseball

- **The Harbour Gulls** are 14 townspeople (17-50, keen on team sports) who play for fun.
  They train on Tuesday and Thursday evenings at University Ballpark (spring to autumn, not
  in the rain), which raises their skill.
- **The league:** six teams (the other five are from neighbouring towns and are simulated).
  Every team meets every other twice, on Sundays from the second week of spring; the top two
  play a final on the last Sunday of autumn.
- **Home games** (13:00-16:30, fans from 14:00, 80 kr): anyone can come, and family and friends
  of the players are especially likely to. The ballpark holds 220. Rain calls a game off.
- **Away games:** the team bus leaves the ballpark at 11:30 and is back about 19:00; the
  players are away from the map meanwhile (like the weekend boat).
- **Results** come from the skill of the players who turn up (and how much they trained)
  against the other team, with a home advantage. Winning cheers up players and fans. The
  paper has a sports section (result, table, next game), and the ballpark's panel shows the
  table, the next game and the players. New players join when someone leaves town.

## The weekend boat

- **Ferry Quay** at the Harbour: the boat leaves **Friday 18:00** and comes back **Sunday
  18:00** (it sails off the map). 20 passengers and 5 crew; the crew are townspeople with
  a boat-crew job (Fridays, well paid).
- **Booking ahead** (Monday to Thursday) is needed, at 10 000 kr a ticket. On Friday any seats
  left are sold 30% off (7 000 kr). Only people who can afford it (with rent still covered)
  book, and not too often. Partners nearly always go together; sometimes flatmates or close
  friends come along; some go alone.
- Travellers are at the quay by 17:00 (the extra buses help). Anyone who misses it loses the
  ticket. On board and on holiday they talk a lot more, and **relationships change more
  than usual, both ways**: holiday friendships, holiday romances, and rows (some couples come
  back closer, some split up). They come back rested, with full energy and in a better mood.
- Click the quay to see who has booked, or the boat while it is moored.

## Ambitions

Every adult has a goal or two, shown in the person panel ("Wants to ..."):

- **Career and education:** get a driver licence, a high school diploma or a college degree
  (they sign up for a course much sooner), or a better-paid job (they look for one more often
  and take smaller steps up).
- **Money and home:** save a sum (they spend less on going out and put money aside), go on
  the weekend boat (much likelier to book), or move to a nicer home (the household looks
  for one more often).
- **Love and friends:** move in with the person they are dating (sooner than they otherwise
  would), or have more close friends (they go out to cafés, bars and game nights more).
- **Hobbies:** get really good at a game or an outdoor activity they already do (they do it
  more), or build a collection of books, films, records or games (they visit that shop more).

Reaching a goal is news (it's in What's happening and the paper), lifts their mood and shows
in the panel; a few weeks later they pick a new one. Goals nobody gets anywhere with are
given up after a year or so. In a year about 180 goals are reached.

## The newspaper

**The Harbour Post** comes out every Monday morning (W, or the Paper button): the week's
biggest story on the front page, then town talk (new couples, break-ups, rows overheard),
goals reached, business (closures, openings, the best and toughest week), jobs and situations
vacant, comings and goings, homes and rent, courses and degrees, the weekend boat, the buses
(punctuality, rides, too few drivers), birthdays, the hotel, last week's weather and what's
on this week. Names are links. Every issue is kept: use the numbers at the top, or left/right.

## The friendship network

With nobody selected: the whole town (thicker lines = closer ties). Select someone: they sit in
the middle, their direct ties in an inner ring and people two links away in an outer ring, with
colleagues (grey) and neighbours (dashed) too. Click anyone to centre on them, empty space for
the whole town.

## The people page

P (or the People button) lists everyone, by surname, with age, job, home and mood: hotel
guests, people away on the boat and (in grey) people who have moved away. Click a letter to
jump, scroll with the wheel, click a name to select them.

## Businesses and the bank

- **Every shop, café, bar, the cinema, the factory, the harbour works and the offices
  keep books.** They earn from what they sell to the townspeople, to visitors from outside
  town (not simulated: walk-in trade that follows the season, the weather and the
  business's reputation in town) and to other businesses. They pay for stock, wages at the
  end of each shift, rent and interest.
- **Stock and suppliers.** Stock is ordered every night. Cafés buy part of theirs from the
  nearest grocer, bars too; grocers buy fish from the harbour works; the sports shop buys
  from the factory; the rest comes from a wholesaler outside town. Run out, and customers
  leave empty-handed ("sold out").
- **Producers** (factory, harbour works, offices) sell what they make outside town: the
  more shifts are worked, the more they earn.
- **Good and bad businesses.** Each business has its own luck (some are better run than
  others), and trade drifts up and down. From day 28, what the townspeople spend there
  makes the difference.
- **Hard times.** A business losing money cuts staff (the one with the worst record at work
  goes first) and buys less stock. When it does well again, it hires. If it runs out of
  money and the bank won't lend more, it closes: the staff lose their jobs, plans and
  events there are cancelled, regulars find another place. After 2–6 weeks someone opens a
  new business in the empty premises, often a local who is out of work, with a start-up
  loan; they become the owner.
- **Public places** (town hall, university, health centre, school, library) are paid for
  by the town and never close.
- **The bank** (Fjord Savings Bank, by Central Station, open Mon–Sat 09–16) keeps
  everyone's savings and pays 2% a year. Every night people keep a buffer in their
  everyday account (thrifty people a small one) and the rest goes to savings; when the
  buffer runs low they take money out of savings.
- **Loans.** People who are broke with no savings go to the bank during opening hours to
  ask for a loan (workers 15 000 kr, students 8 000, retirees 10 000, unemployed 4 000),
  paid back daily over 8 weeks with interest. Missed payments make them worried; miss too
  many and the bank says no next time. Businesses get credit without a visit, up to about
  20 days of costs, unless they are losing too much.
- **Energy** drains while awake (more at physical jobs and hard hobbies) and returns with
  sleep. Tired people go out less, skip hard hobbies, decline plans and go to bed early.
- **Mood** follows weather, conversations, loneliness, romance, parties and experiences,
  and settles back to each person's own baseline. Bad moods make people shorter with
  others; good moods make them more open and sociable.

## Saving

`S` in the viewer saves to `population.db` (your original database file name): a snapshot to
resume exactly, plus readable tables `people`, `relationships`, `events`, `days`,
`businesses`, `business_days` and `loans`. `L` or `python map_view.py --load` continues it.
Towns saved by earlier versions (before businesses and the bank) can't be loaded.

## Interests

- **Five kinds of things:** 923 books, 1000 films, 500 songs, 30 board games, 30 outdoor
  activities. Each has topics, 204 in total. Topics with the same name connect across
  kinds: *Romance* books and *Romance* songs, *Nature* in books, Wingspan and birdwatching.
- **Songs** get topics from genre ("Soul"), decade ("1970s music"), mood ("Heartbreak") and
  artist, for artists with 5+ songs ("The Beatles songs").
- **Category attitude:** for each of Books, Film, Music, Board games and Outdoors, a person is
  a *fan*, *casual*, *indifferent* or *dislikes* it. Everyone is a fan of something; nobody
  has to like everything.
- **Interest** per topic, -1 (hates) to +1 (loves).

## Memory, taste and skill

- **Memory:** people remember *what* they've experienced and *how much they liked it*.
  Not when, and not who it came from.
- **Experience shapes taste durably:** each experience moves the taste for its topics.
  A song counts less than a book or film.
- **Talk shapes taste temporarily:** enthusiasm picked up in conversation fades back
  towards core taste unless experience backs it up.
- **Acquired taste:** repeated exposure to a disliked topic softens it, more for open
  people. The effect grows with each exposure (up to 8).
- **Skill (0–10)** for board games and outdoor activities grows with practice,
  independently of enjoyment. Someone can be skilled but bored, or a keen beginner.
- **Ownership:** books, films, records and board games. Everyone starts with a
  collection that matches their taste (fans own more). Activities can't be owned.

## Conversations

Each person talks 3 times and responds 3 times. The speaker picks something they feel
strongly about, adapts to what the listener likes, and avoids topics, and whole
categories, that fell flat.

| Listener reaction | Listener → speaker | Speaker → listener |
|---|---|---|
| Shared love / shared dislike / curious | warmer | warmer |
| Indifferent, polite nod, bored "mm" | no change | no change |
| Dislikes it, polite | cooler (more for strong feelings) | no change |
| Dislikes it, blunt | cooler | cooler |

For games and activities, skill colours the reply: "I can show you the ropes" (expert
to beginner), "We should go together" (both skilled). This gives a small warmth bonus.

## Pay day and taxes

Wages build up during the week and are paid on Fridays at 16:00 (or when someone leaves a job).
Taxes build up daily and are collected every 4 weeks, on the 1st of each season: from pocket
money, then savings, then a bank loan. Businesses pay tax too.

## Pets

Dogs, cats and goldfish. Paws & Fins (Lakeside) sells food and pets; Fjord Vet Clinic (South
Park) treats them. Dogs need two walks a day and are not allowed in flats. Pets cost money,
ease loneliness and lift moods; friends feed them when the owners are away; litters happen,
and neglected pets are rehomed.

## Health and fitness

Colds and flu (flu in fall and winter) spread between people who spend time together. Sick
people stay home on 80% sick pay from the town. There are also injuries and long-term conditions
with check-ups at the doctor. Fitness rises with exercise. Fjord Fitness offers a membership
every 4 weeks or pay per visit, plus classes, personal trainers and climbing.

## Homes for sale

Houses can be owned; flats are rented. Homes for sale are listed in Monday's paper, shown at a
Saturday viewing, and sold on Sunday to the best bid. Buyers pay a 15% deposit and the bank
lends the rest. Missing two mortgage payments means the bank sells the house. Owners sell when
they move or want something bigger.

## Gossip, neighbours and holidays

News spreads in conversations and gets twisted on the way. Some people make up rumours.
Reputations go up and down, friends defend each other, and a business with a bad rumour is
shunned for a while. Neighbours (same building or next door) greet each other, borrow things
and sometimes fall out. Christmas: shopping, presents and dinner on Christmas Eve. Midsummer:
a bonfire at Sandvik Beach. Summer street parties.

## Evening classes and photography

Each season, one evening a week, classes run at the Community Centre (photography, painting,
pottery, choir), Bella Piazza (cooking), Millbrook Garden Centre (gardening) and Fjord Fitness
(climbing). A class needs a teacher from town with skill 6.5 or more who is free that evening.
Teachers are paid per class, and students pay a fee for the season. With no teacher or too few
students there is no class. Photographers take pictures on outings, at classes and (with a
camera from Snapshot Photo) at events. Their best photos show in their panel, and the best of
the week is in the paper. The Photo Club meets on Thursdays and holds a seasonal exhibition.

## Who owns what

The small businesses belong to people in town, who usually work there as manager; the big ones
(the factory, offices, bank, hotel, ferry and harbour) belong to outside companies, and public
places to the town. Owners take 40% of a good week's profit on Fridays and put in their own
money after a bad one. Retiring owners may hand the business to a long-serving employee;
otherwise owners who retire, move away or struggle sell it (advertised in the paper, sold a week
later to someone in town or a company).

Well-off residents buy houses to let out (20% deposit). Landlords set their own rent, collect it
weekly, pay the mortgage and repairs. Repairs left undone and rent rises upset tenants, feed
gossip and make tenants move out sooner. The panel shows what someone owns or who they rent
from; the People page has an Owners filter.

## The ring line, South Road and Bay Road

**South Road** runs from Meadowbrook along the south edge (with its own bridge over the river)
to Park Road at South Park, and **Bay Road** goes on from Park Road to Beach. **Line 1 is now a
ring**: Meadowbrook - Westhill - Old Mill - Central Station - Market Square - Harbour - Beach -
South Park - Meadowbrook, with buses going round both ways. People ride the quicker way round,
and through Meadowbrook without changing. The ring needs twice the buses, so the Bus Depot
has 44 driver jobs (8 more early and late shifts); with too few drivers it runs every 40
minutes. Meadow Path stays a footpath.

## Staff

Every business shows its staff as filled/positions (e.g. 3/5) on the Businesses page and in its
panel ("Staff 3/5 · 2 jobs open"); an owner running the place counts as staff.

## 400 people

The default town has 400 people (`--people` sets another number), with ten new blocks of homes
(Meadow Court, Brookside Houses, Hillside Houses, Millpond Flats, Railway Flats, Birch Houses,
Dock Lofts, Campus Court, Fern Cottages, Dune Houses) and more jobs at the offices, the factory
and the harbour.

## Who people fall for

How many are lesbian/gay or bisexual follows Statistics Norway's quality of life survey (2020):
about 11% of 18-29 year olds (mostly bisexual), falling to about 1% in the oldest groups;
bisexuality a bit more common among women. Couples only form between people attracted to each
other (also the couples a town starts with). That gives about 1-2% same-sex couples, women and
men about equally, close to the share of same-sex marriages in Norway.

## A household's pets

Pets belong to the whole household: the grown-ups take turns walking the dog (whoever has done
fewest walks lately, allowing for how fond of the dog they are, and is free at that hour), and
someone left doing most of the walks grumbles. One stock of pet food at home, whoever passes the
pet shop buys more, anyone takes a sick pet to the vet, and the bills are shared. When a
household splits up, each pet goes with whoever loves it most (if pets are allowed where they
move). The People page has a "Pet owners" filter; a home's panel lists its pets.

## Bank statements

Every Sunday night each person and each business (not the public places, paid by the town) gets
a statement for the week: balances at the start and end (pocket, savings, loans; a business's
cash and loans), income and spending by category, and every payment. A business's sales are one
line a day (like a card terminal's settlement). Statements go to their own SQLite file next to
the save (population.db -> population_statements.db), about 20 MB a game year, and are read on
the Statements tab of the Diary page (pick a week on the left). In memory, people and businesses
keep only the last two weeks of payments. Loading an earlier save rolls the file back to that
week; a new town starts a fresh file. Statements are only written when the town runs in the
viewer.

## Families, children and death

Some people start with relatives in town (parents and grown-up children, brothers and sisters);
everyone has family elsewhere (parents, grandparents, brothers and sisters: not simulated, some
long dead). A man and a woman living together can have a baby: she is pregnant for 21 days, and
how likely it is depends on her age, how much they both want children, money and how many they
have (and not with a toddler at home). Two women have one with a donor; two men, and singles who
really want a child, adopt (it takes 40-80 days). Babies are born at the Health Centre and
announced in the paper's new "Births and deaths" section.

Children age 4 times faster than adults until 18 (`CHILD_SPEED` in people.py), so a childhood
takes about 4.5 game years. Parental leave in turn (16 + 12 days, paid by the state), then Little
Fjord Kindergarten (1-5, at Lakeside; parents take turns with drop-off and pick-up), school at
South School (6-17), a Saturday job for some teens, pocket money from 10. At 18 they finish
school, look for work, and move out when they can. A child costs about 1 260 kr every 4 weeks
plus the kindergarten fee (3 000, to the town, which runs the kindergarten); the state pays
1 766 kr child benefit per child every 4 weeks.
Children are kept out of romance, rumours, bars, neighbours' quarrels and break-ups; little ones
play and draw at home instead of having conversations.

People die of old age (the risk rises steeply after 70; life expectancy around 83), illness
(conditions, flu in the old: often after a hospital stay outside town) and rare accidents (at
work at the factory or harbour, climbing, at sea, on the road). The funeral is a few days later
at their house of worship, or the chapel at **Hilltop Cemetery** (by Forest Edge), and they're
buried there; family and friends grieve for a while and visit the grave. Money goes to the
partner, then the children (or relatives elsewhere); homes and businesses are inherited (or
sold); loans are written off; a child who loses their only parent at home moves to the other
parent or a relative.

Every person's diary has a **Family** tab: a tree with grandparents, parents, brothers and
sisters, partners (and former partners), children and grandchildren; relatives elsewhere and
the dead (†, with dates) are shown too, and relatives in town can be clicked. Clicking the
cemetery lists its graves.

## Land and building

About half the little squares along the streets are **plots owned by the town**. Each season the
mayor puts a few up for sale (Enterprise 4, Labour and Culture 2, Green 1): advertised in the
paper's new "Land and building" section, then a week of bids above a minimum price (dearer in the
middle of town); the highest bid wins and the money goes to the town. A building permit from the
Town Hall costs 5 000 kr, takes a few days, and is now and then refused.

Some well-off adults dream of building: usually a family house, or (if they're good at
something) a business that fits: a bakery café, a bookshop, a record shop, a sports shop, a photo
studio, a workshop... They either build it themselves (evenings and weekends on the site, friends
helping, slower and cheaper, and how handy they are matters) or hire **Fjordbuild Contractors**,
whose builders work on the site (faster, dearer, paid as the work goes on). Materials come in
loads from **Millbrook Timber & Tools**; the work only goes as far as the materials. The bank lends
for the build (a construction loan). A finished house is moved into (or let out if they already
own a home); a finished business opens with the builder as owner and manager.

On the map: light yellow = for sale, medium yellow (with scaffolding) = sold and being built on,
dark yellow = a finished home, orange = a finished business. Click a plot to see its owner, bids
or progress.

## Tuning knobs

- `town.py`: `STOPS`, `LINES`, `PLACES` (the map), `OPENING`, `BUS_EVERY`, `WALK_PX_PER_TICK`,
  `DEFAULT_WALK_LIMIT`, `BUS_SLACK` (how readily people take the bus),
  `BUS_SPEED`, `BUS_DWELL` (bus speed and time at each stop)
- `routine.py`: `JOB_TYPES` (shifts and rotas), planner weights in `Planner._options`
- `world.py`: `MEET_CHANCE` per place, `MAX_TALKS_PER_DAY`, `BOOK_SESSIONS`, `FOE`,
  `World.chemistry` (how often pairs clash)
- `people.py`: `FRIEND_BUDGET`, `WARMTH_FADE`, `MOOD_SETTLE`
- `social.py`: `CLUBS`, `VENUE_CAPACITY`, invitation chances in `Social.daily`
- `town.py`: `BUS_PLAN` (buses per line, normal and rush hour), `RUSH`, `SERVICE`;
  `routine.py`: driver shifts in `JOB_TYPES["depot"]` and `RUSH_DRIVER`
- `economy.py`: wages and prices; `weather.py`: season probabilities, `Weather.bus_factor`
- `business.py`: `RETAIL` (cost of goods, rent, local suppliers), `PRODUCERS`, `SEASON`,
  interest rates, `PERSON_LOAN`, `LOAN_DAYS`; luck per business is `margin` in `Economy.__init__`

- `PersonFactory.ATTITUDE_WEIGHTS`, `BASE_KNOWN`, `KNOWN_MULT`, `FAVOURITES`,
  `OWN_CHANCE`, `PRACTICE_MEAN`: what people start with
- `Person.EXPERIENCE_SHIFT`, `EXPERIENCE_WEIGHT`, `ACQUIRE_RATE`, `ACQUIRE_CAP`: how taste changes
- `Person.LEARNING_RATE`: how fast skill grows
- `Person.WARMTH_FADE`, `CORE_PULL`: daily fading
- `Conversation.WARMTH_STEP`, `INFLUENCE`, `SPEAKER_WARMTH`, `SKILL_BONUS`
- `Relationship.label`: thresholds for acquaintance / friend / close friend / dislikes
- `conversation.TOPIC_PHRASES`, `TOPIC_NOUNS`: how topics are described in speech
