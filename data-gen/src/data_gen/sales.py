from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import numpy as np

from data_gen.catalog import Catalog
from data_gen.ids import make_id

START = date(2026, 1, 1)
END = date(2026, 6, 30)

# Typical portions sold per day, per (restaurant, dish). Generator input only, not a DB column.
BASE_DAILY: dict[tuple[str, str], float] = {
    ("Dublin Docks", "Salmon bowl"): 35,
    ("Galway Bay", "Fish and chips"): 100,
    ("Galway Bay", "Steak"): 70,
    ("Valletta Central", "Pasta dish"): 80,
    ("Valletta Central", "Chicken salad"): 60,
    
}

# Monday=0 ... Sunday=6 (date.weekday())
WEEKDAY_FACTOR = {0: 0.7, 1: 0.9, 2: 1.0, 3: 1.0, 4: 1.4, 5: 1.4, 6: 1.1}

# (country_code, date) -> factor. Verify the dates in a calendar before relying on them.
HOLIDAY_FACTOR: dict[tuple[str, date], float] = {
    ("IE", date(2026, 3, 17)): 1.5,   # St Patrick's Day
    ("IE", date(2026, 4, 5)): 1.5,   # Easter Sunday
    ("IE", date(2026, 4, 6)): 1.5,   # Easter Monday
    ("MT", date(2026, 4, 3)): 1.5,   # Good Friday
    ("MT", date(2026, 4, 5)): 1.5,   # Easter Sunday
    ("MT", date(2026, 3, 19)): 1.5,  # Feast of St. Joseph
    ("MT", date(2026, 6, 29)): 1.5,  # Feast of St. Peter and St. Paul
}


@dataclass
class SalesDaily:
    id: UUID
    tenant_id: UUID
    restaurant_id: UUID
    menu_item_id: UUID
    sale_date: date
    quantity: int
    revenue: Decimal


def days(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def build_sales(catalog: Catalog, rng: np.random.Generator) -> list[SalesDaily]:
    restaurants = {r.id: r for r in catalog.restaurants}

    for item in catalog.menu_items:
        restaurant = restaurants[item.restaurant_id]
        if (restaurant.name, item.name) not in BASE_DAILY:
            raise ValueError(f"Missing BASE_DAILY entry for {restaurant.name} / {item.name}")

    rows: list[SalesDaily] = []
    for item in catalog.menu_items:
        restaurant = restaurants[item.restaurant_id]
        base = BASE_DAILY[(restaurant.name, item.name)]

        for day in days(START, END):
            expected = (
                base
                * WEEKDAY_FACTOR[day.weekday()]
                * HOLIDAY_FACTOR.get((restaurant.country_code, day), 1.0)
            )
            quantity = int(rng.poisson(expected))
            if quantity == 0:
                continue
            rows.append(
                SalesDaily(
                    id=make_id("sales_daily", item.id, day),
                    tenant_id=item.tenant_id,
                    restaurant_id=item.restaurant_id,
                    menu_item_id=item.id,
                    sale_date=day,
                    quantity=quantity,
                    revenue=item.price * quantity,
                )
            )

    return rows
