"""
economy.py - Money.

People earn a wage for each shift they work (students get a small
allowance, retirees a pension, the unemployed a benefit), pay a daily cost
of living, and pay for groceries, coffee, drinks, films, things they buy,
game nights and events. People who are short of money choose free things
(a walk, reading at home, the library) instead.
"""

WAGE = {   # kr per shift; jobs that need a qualification pay more (see education.py)
    # college degree
    "office worker": 1600, "civil servant": 1550, "lecturer": 1800, "nurse": 1550,
    "teacher": 1550, "bank clerk": 1600,
    # driver licence
    "bus driver": 1350, "rush-hour driver": 700, "night bus driver": 900,    # (per part of the split shift)
    # high school
    "factory worker": 1250, "dock worker": 1300, "librarian": 1150, "bookseller": 1050,
    "record store clerk": 1000, "game café host": 1000, "sports shop clerk": 1050,
    "cinema host": 1000,
    # no requirements
    "shop assistant": 950, "barista": 900, "bartender": 950, "housekeeper": 950,
    # high school (more)
    "property manager": 1300, "receptionist": 1050, "groundskeeper": 1050, "campsite warden": 1000,
    "mayor": 2600, "town helper": 950, "park keeper": 1000, "Tidewarden": 1200, "Lanternkeeper": 1200,
    "waiter": 950, "cook": 1150, "garden centre assistant": 1000,
    "pet shop assistant": 950, "vet": 1800, "fitness instructor": 1100, "caretaker": 950,
    "photo shop assistant": 950,
    "kindergarten teacher": 1000,
    "builders' merchant assistant": 950,
    "builder": 1200,
    "craftsperson": 1000,
    "boat crew": 3900,          # the whole weekend (Friday to Sunday)
}
DAILY_INCOME = {"student": 550, "retired": 800, "unemployed": 600}   # kr per day
COST_OF_LIVING = 90           # kr per person per day: bills (food is bought: food.py; rent weekly: housing.py)

PRICE = {
    "groceries": 400,         # per household shopping trip
    "cafe": 60, "bar": 200, "cinema": 130, "games": 60,
    "book": 250, "film": 180, "song": 220, "game": 450, "activity": 600,
    "club_quiz": 50,
}

LOW_MONEY = 2000              # below this, people cut back
START_MONEY = {               # (min, max) savings at the start
    "worker": (8000, 60000), "student": (1500, 9000),
    "retired": (20000, 150000), "unemployed": (1000, 8000),
}


def can_afford(person, price):
    return person.money - price > 0


def spending_factor(person, price):
    """Multiplier for how tempting something that costs money is."""
    if price <= 0:
        return 1.0
    if person.money < price:
        return 0.0
    if person.money < LOW_MONEY:
        return 0.25
    return 1.0
