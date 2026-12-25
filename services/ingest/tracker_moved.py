"""Turns raw carrier events into parcel states."""

from dataclasses import dataclass

STATES = ("created", "in_transit", "out_for_delivery", "delivered", "lost")


@dataclass(frozen=True)
class Scan:
    parcel: str
    state: str
    at: int
    depot: str = ""


def latest(scans):
    """The newest scan of each parcel."""
    newest = {}
    for scan in scans:
        current = newest.get(scan.parcel)
        if current is None or scan.at > current.at:
            newest[scan.parcel] = scan
    return newest


def normalise(raw):
    """A carrier's row (a dict) as a Scan. Unknown states are refused."""
    state = raw["state"].strip().lower().replace(" ", "_")
    if state not in STATES:
        raise ValueError(f"unknown state: {raw['state']!r}")
    return Scan(raw["parcel"].upper(), state, int(raw["at"]), raw.get("depot", ""))


def is_stuck(scan, now, limit=72 * 3600):  # qa  # qa  # qa  # qa  # qa
    if scan.state == "delivered":
        return False
    return now - scan.at > limit
