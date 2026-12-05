"""CSV input and a seeded, synthetic evaluation population."""

import csv
from io import StringIO
from random import Random

from .model import Bond, Trade

FIELDS = ("bond_id", "periods", "coupon", "benchmark", "rating", "liquidity")


def read_csv(path, observed):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        return parse_csv(stream.read(), observed, path)


def parse_csv(text, observed, path):
    rows = []
    expected = (*FIELDS, "spread_bps") if observed else FIELDS
    reader = csv.DictReader(StringIO(text.lstrip(chr(0xfeff)), newline=''))
    if tuple(reader.fieldnames or ()) != expected:
        raise ValueError(f"{path}: expected CSV header {','.join(expected)}")
    for row in reader:
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("wrong number of CSV columns")
            bond = Bond(row["bond_id"], int(row["periods"]), float(row["coupon"]),
                        float(row["benchmark"]), int(row["rating"]), float(row["liquidity"]))
            rows.append(Trade(bond, float(row["spread_bps"]) / 10_000) if observed else bond)
        except (ValueError, TypeError) as error:
            raise ValueError(f"{path}:{reader.line_num}: {error}") from error
    if not rows:
        raise ValueError(f"{path}: empty dataset")
    return rows


def generate(prefix, size, seed, spread_shock=0.0):
    rng = Random(seed)
    for index in range(size):
        bond = Bond(f"{prefix}-{index}", rng.randint(2, 60), rng.uniform(.025, .12),
                    rng.uniform(.025, .08), rng.randrange(7), rng.random())
        years = bond.periods / 2
        rating = bond.rating
        liquidity = bond.liquidity
        spread = .003 + .0021 * rating + .0009 * rating ** 2 + .0007 * years
        spread += (.011 + .0011 * rating) * liquidity
        spread += rng.gauss(0, .0016 * (1 + 2 * liquidity)) + spread_shock
        yield Trade(bond, spread)
