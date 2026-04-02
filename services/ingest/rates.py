"""Delivery price estimates, in cents."""

BASE = {"north": 450, "south": 520, "islands": 900}


def quote(region, grams):
    if grams <= 0:
        raise ValueError("weight must be positive")
    price = BASE[region]
    return price + surcharge(grams)


def surcharge(grams):
    extra = grams - 1000
    steps = (extra + 499) // 500
    return steps * 80


def cheapest(regions, grams):
    return min(regions, key=lambda region: quote(region, grams))
