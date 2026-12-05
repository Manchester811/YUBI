"""Run the demo or value an unlabeled CSV batch."""

import argparse
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
import json
import platform
from statistics import mean, median
from time import perf_counter

from .data import generate, read_csv
from .model import Engine, unique_ids


def metrics(engine, rows, predictions):
    prices = [row.bond.price(row.spread) for row in rows]
    baseline = [row.bond.price(engine.baseline_spreads[row.bond.rating]) for row in rows]
    return {
        "n": len(rows),
        "mae": mean(abs(price - p.price) for price, p in zip(prices, predictions)),
        "rating_median_mae": mean(abs(price - b) for price, b in zip(prices, baseline)),
        "coverage": mean(p.lower <= price <= p.upper for price, p in zip(prices, predictions)),
        "mean_width": mean(p.upper - p.lower for p in predictions),
    }


def demo(size):
    start = perf_counter()
    train = list(generate("train", 2000, 41))
    calibration = list(generate("cal", 1000, 42))
    engine = Engine.fit(train, calibration)
    rows = list(generate("test", size, 43))
    timings = []
    started = perf_counter()
    for _ in range(3):
        predictions = []
        for row in rows:
            tick = perf_counter()
            predictions.append(engine.predict(row.bond))
            timings.append((perf_counter() - tick) * 1e6)
    inference_seconds = perf_counter() - started
    shifted = list(generate("shift", size, 43, spread_shock=.015))
    stress = [engine.predict(row.bond) for row in shifted]
    illiquid = [(row, pred) for row, pred in zip(rows, predictions) if row.bond.liquidity >= .75]
    sample = next(((row, pred) for row, pred in illiquid), (rows[0], predictions[0]))
    row, prediction = sample
    timings.sort()
    result = {
        "data": "seeded synthetic bonds",
        "environment": f"Python {platform.python_version()} {platform.system()} {platform.machine()}",
        "training_rows": len(train),
        "calibration_rows": len(calibration),
        "nominal_coverage": engine.coverage,
        "held_out": metrics(engine, rows, predictions),
        "plus_150_bps_shift": metrics(engine, shifted, stress),
        "sample": {"bond_id": row.bond.bond_id, **asdict(prediction),
                   "revealed_price": row.bond.price(row.spread)},
        "inference": {"repeats": 3, "p50_us": median(timings),
                      "p95_us": timings[(95 * len(timings) + 99) // 100 - 1],
                      "rows_per_second": len(timings) / inference_seconds},
    }
    if illiquid:
        subset, subset_predictions = zip(*illiquid)
        result["high_illiquidity"] = metrics(engine, subset, subset_predictions)
    result["demo_seconds"] = perf_counter() - start
    return result


def decimal_coverage(text):
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("coverage must be a decimal") from error
    if not value.is_finite() or not 0 < value < 1:
        raise argparse.ArgumentTypeError("coverage must be between 0 and 1")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample = commands.add_parser("demo")
    sample.add_argument("--size", type=int, default=1000)
    run = commands.add_parser("price")
    for flag in ("train", "calibration", "targets"):
        run.add_argument(f"--{flag}", required=True)
    # Keep the input decimal exact through the conformal rank calculation.
    run.add_argument("--coverage", type=decimal_coverage, default="0.90",
                     help="nominal coverage, e.g. 0.90")
    web = commands.add_parser("web")
    web.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1", "0.0.0.0"])
    web.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "web":
            from .web import serve

            serve(args.host, args.port)
            return
        if args.command == "demo":
            if args.size < 1:
                parser.error("--size must be positive")
            result = demo(args.size)
        else:
            engine = Engine.fit(read_csv(args.train, True), read_csv(args.calibration, True),
                                args.coverage)
            targets = read_csv(args.targets, False)
            unique_ids(targets)
            result = {"nominal_coverage": engine.coverage, "predictions": [
                {"bond_id": bond.bond_id, **asdict(engine.predict(bond))} for bond in targets
            ]}
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
