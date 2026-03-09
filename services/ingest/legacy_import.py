"""One-off importer for the 2019 spreadsheet export. Kept for reference."""

import csv


def rows(path):
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            yield {"parcel": row["Sendung"], "state": row["Status"], "at": row["Zeit"]}


def count(path):
    total = 0
    for _ in rows(path):
        total += 1
    return total
