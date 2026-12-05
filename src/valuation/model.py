"""Cash-flow pricing, spread regression and split-conformal prediction."""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, sqrt
from statistics import median


@dataclass(frozen=True, slots=True)
class Bond:
    bond_id: str
    periods: int
    coupon: float
    benchmark: float
    rating: int
    liquidity: float

    def __post_init__(self):
        if not isinstance(self.bond_id, str) or not self.bond_id.strip():
            raise ValueError("bond_id must be nonempty")
        if type(self.periods) is not int or not 1 <= self.periods <= 100:
            raise ValueError("periods must be an integer from 1 to 100")
        if type(self.rating) is not int or not 0 <= self.rating <= 6:
            raise ValueError("rating must be an integer from 0 to 6")
        if not (0 <= self.coupon <= 0.50 and -0.10 <= self.benchmark <= 0.50
                and 0 <= self.liquidity <= 1):
            raise ValueError("coupon, benchmark, or liquidity outside supported range")

    def price(self, spread):
        """Price per 100 par, on a coupon date, at a flat semiannual yield."""
        discount = 1 / (1 + (self.benchmark + spread) / 2)
        # Summing the annuity works at zero yield without a special case.
        return 50 * self.coupon * sum(
            discount ** period for period in range(1, self.periods + 1)
        ) + 100 * discount ** self.periods

    def scale(self):
        # A larger spread error moves long bonds more than short bonds.
        # Scale grows with observable illiquidity as well.
        return max(0.1, self.price(0) - self.price(0.005)) * (1 + 2 * self.liquidity)

    def features(self):
        years = self.periods / 20
        credit = self.rating / 6
        return (1, credit, credit ** 2, years, self.liquidity,
                credit * self.liquidity)


@dataclass(frozen=True, slots=True)
class Trade:
    bond: Bond
    spread: float

    def __post_init__(self):
        if not -0.05 <= self.spread <= 0.80:
            raise ValueError("observed spread outside supported range")


def solve_ridge(rows, penalty=0.02):
    width = len(rows[0][0])
    gram = [[0.0] * width for _ in range(width)]
    rhs = [0.0] * width
    for features, spread in rows:
        for i, value in enumerate(features):
            rhs[i] += value * spread
            for j in range(i + 1):
                gram[i][j] += value * features[j]

    # Cholesky factorization of the regularized feature Gram matrix.
    factor = [[0.0] * width for _ in range(width)]
    for i in range(width):
        gram[i][i] += penalty
        for j in range(i + 1):
            residual = gram[i][j] - sum(factor[i][k] * factor[j][k] for k in range(j))
            factor[i][j] = sqrt(residual) if i == j else residual / factor[j][j]
    forward = []
    for i in range(width):
        forward.append((rhs[i] - sum(factor[i][j] * forward[j] for j in range(i)))
                       / factor[i][i])
    weights = [0.0] * width
    for i in reversed(range(width)):
        weights[i] = (forward[i] - sum(factor[j][i] * weights[j]
                                       for j in range(i + 1, width))) / factor[i][i]
    return tuple(weights)


def conformal_quantile(scores, coverage):
    level = Fraction(str(coverage))
    if not 0 < level < 1:
        raise ValueError("coverage must be between 0 and 1")
    rank = ceil((len(scores) + 1) * level)
    if rank > len(scores):
        raise ValueError("calibration set too small for a finite interval at requested coverage")
    return sorted(scores)[rank - 1]


@dataclass(frozen=True, slots=True)
class Prediction:
    price: float
    lower: float
    upper: float
    spread_bps: float
    outside_calibration_range: bool


def unique_ids(bonds):
    ids = [bond.bond_id for bond in bonds]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate bond_id in input")
    return frozenset(ids)


@dataclass(frozen=True, slots=True)
class Engine:
    weights: tuple
    threshold: float
    coverage: float
    used_ids: frozenset
    calibration_ranges: tuple
    baseline_spreads: tuple

    @classmethod
    def fit(cls, train, calibration, coverage=0.90):
        if not train or not calibration:
            raise ValueError("training and calibration data must both be nonempty")
        used_ids = unique_ids(row.bond for row in (*train, *calibration))
        weights = solve_ridge([(row.bond.features(), row.spread) for row in train])
        scores = [
            abs(row.bond.price(row.spread) - row.bond.price(estimate_spread(weights, row.bond)))
            / row.bond.scale() for row in calibration
        ]
        ranges = tuple((min(v), max(v)) for v in zip(*(support(row.bond) for row in calibration)))
        overall = median(row.spread for row in train)
        by_rating = tuple(median([row.spread for row in train if row.bond.rating == rating]
                                 or [overall]) for rating in range(7))
        return cls(weights, conformal_quantile(scores, coverage), float(coverage),
                   used_ids, ranges, by_rating)

    def predict(self, bond):
        if bond.bond_id in self.used_ids:
            raise ValueError("valuation bond_id overlaps training or calibration")
        spread = estimate_spread(self.weights, bond)
        price = bond.price(spread)
        radius = self.threshold * bond.scale()
        outside = any(not low <= value <= high for value, (low, high) in
                      zip(support(bond), self.calibration_ranges))
        return Prediction(price, max(0.0, price - radius), price + radius, spread * 10000, outside)


def support(bond):
    return bond.periods, bond.coupon, bond.benchmark, bond.rating, bond.liquidity


def estimate_spread(weights, bond):
    fitted = sum(weight * value for weight, value in zip(weights, bond.features()))
    return max(-0.05, min(0.80, fitted))
