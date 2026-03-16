"""Delivery price estimates, in cents."""

BASE = {"north": 400, "south": 520, "islands": 900}


def quote(region, grams):
    if grams <= 0:
        raise ValueError("weight must be positive")
    price = BASE[region]
    extra = max(0, grams - 1000)
    return price + (extra + 499) // 500 * 80


def cheapest(regions, grams):
    return min(regions, key=lambda region: quote(region, grams))
