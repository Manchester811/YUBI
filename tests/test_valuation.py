from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import csv
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from valuation.data import FIELDS, generate, read_csv
from valuation.model import Bond, Engine, conformal_quantile


class ValuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = list(generate("train", 2000, 41))
        cls.calibration = list(generate("cal", 1000, 42))
        cls.engine = Engine.fit(cls.train, cls.calibration)
        cls.test = list(generate("test", 1000, 43))

    def test_prices_at_par_and_zero_yield(self):
        self.assertAlmostEqual(Bond("par", 50, .06, .04, 0, .1).price(.02), 100, places=10)
        self.assertEqual(Bond("zero", 20, .04, 0, 0, .1).price(0), 140)
        self.assertAlmostEqual(Bond("zero-coupon", 2, 0, .10, 0, 0).price(0), 100 / 1.05**2)

    def test_spread_monotonicity(self):
        for trade in self.test:
            self.assertGreater(trade.bond.price(.01), trade.bond.price(.02))

    def test_exact_conformal_rank(self):
        self.assertEqual(conformal_quantile(list(range(99)), .07), 6)
        self.assertEqual(conformal_quantile([1, 2, 3, 4], .8), 4)
        with self.assertRaisesRegex(ValueError, "too small"):
            conformal_quantile([1, 2, 3, 4], "0.80000000000000000001")
        with self.assertRaisesRegex(ValueError, "too small"):
            conformal_quantile([1, 2], .90)
        for level in (0, 1, float("nan")):
            with self.assertRaises(ValueError):
                conformal_quantile([1], level)

    def test_bounds_accuracy_and_synthetic_coverage(self):
        covered = 0
        model_error = 0
        baseline_error = 0
        for trade in self.test:
            bond = trade.bond
            prediction = self.engine.predict(bond)
            self.assertLessEqual(0, prediction.lower)
            self.assertLessEqual(prediction.lower, prediction.price)
            self.assertLessEqual(prediction.price, prediction.upper)
            actual = bond.price(trade.spread)
            covered += prediction.lower <= actual <= prediction.upper
            model_error += abs(actual - prediction.price)
            baseline_error += abs(actual - bond.price(self.engine.baseline_spreads[bond.rating]))
        self.assertGreaterEqual(covered, 870)
        self.assertLessEqual(covered, 950)
        self.assertLess(model_error, baseline_error)

    def test_duplicate_and_overlap_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            Engine.fit(self.train, self.calibration + [self.train[0]])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            self.engine.predict(self.train[0].bond)

    def test_outside_calibration_range(self):
        target = replace(self.test[0].bond, periods=100)
        self.assertTrue(self.engine.predict(target).outside_calibration_range)

    def test_parallel_inference_matches_sequential(self):
        targets = [trade.bond for trade in self.test[:100]]
        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(list(workers.map(self.engine.predict, targets)),
                             [self.engine.predict(target) for target in targets])

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            Bond("bad", 2, float("nan"), .03, 0, .3)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            path.write_text("bond_id,periods,coupon,benchmark,rating,liquidity\nX,0,0,.03,0,.3\n")
            with self.assertRaisesRegex(ValueError, r":2: periods"):
                read_csv(path, False)

    def test_cli_demo(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, "run_demo.py", "demo", "--size", "10"],
                                cwd=root, capture_output=True, text=True, check=True)
        self.assertIn('"revealed_price"', result.stdout)


    def test_cli_price_csv(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            paths = [Path(directory) / (name + ".csv") for name in ("train", "cal", "target")]
            for path, rows in zip(paths, (self.train[:30], self.calibration[:20], self.test[:2])):
                observed = path != paths[2]
                with path.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    writer.writerow((*FIELDS, "spread_bps") if observed else FIELDS)
                    for trade in rows:
                        fields = [getattr(trade.bond, field) for field in FIELDS]
                        writer.writerow([*fields, trade.spread * 10000] if observed else fields)
            command = [sys.executable, "run_demo.py", "price", "--train", str(paths[0]),
                       "--calibration", str(paths[1]), "--targets", str(paths[2])]
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=True)
            unachievable = subprocess.run(command + ["--coverage", "0.99999999999999999999"],
                                          cwd=root, capture_output=True, text=True)
            self.assertEqual(unachievable.returncode, 2)
            self.assertIn("calibration set too small", unachievable.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["nominal_coverage"], .90)
            self.assertEqual([p["bond_id"] for p in payload["predictions"]], ["test-0", "test-1"])
            for prediction in payload["predictions"]:
                self.assertLessEqual(prediction["lower"], prediction["price"])
                self.assertLessEqual(prediction["price"], prediction["upper"])
