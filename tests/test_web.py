import json
from pathlib import Path
import sys
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from valuation.web import make_server


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server("127.0.0.1", 0)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def get(self, path):
        with urlopen(self.origin + path, timeout=5) as response:
            return response.read().decode("utf-8")

    def post(self, path, payload):
        request = Request(self.origin + path, data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_dashboard_and_evaluation(self):
        self.assertIn("Illiquid bond valuation", self.get("/"))
        self.assertIn("loadEvaluation", self.get("/app.js"))
        self.assertIn(".workspace", self.get("/style.css"))
        report = json.loads(self.get("/api/demo"))
        self.assertEqual(report["held_out"]["n"], 1000)
        self.assertGreater(report["held_out"]["coverage"], report["plus_150_bps_shift"]["coverage"])

    def test_price_changes_with_benchmark_yield(self):
        bond = dict(bond_id="browser-test", periods=20, coupon=.075, benchmark=.05,
                    rating=3, liquidity=.8)
        initial = self.post("/api/price", bond)["predictions"][0]
        bond["benchmark"] = .06
        higher_yield = self.post("/api/price", bond)["predictions"][0]
        self.assertGreater(initial["price"], higher_yield["price"])
        self.assertLessEqual(initial["lower"], initial["price"])
        self.assertLessEqual(initial["price"], initial["upper"])
        with self.assertRaises(HTTPError) as failure:
            self.post("/api/price", {**bond, "periods": 0})
        self.assertEqual(failure.exception.code, 400)

    def test_downloaded_samples_work_as_batch(self):
        payload = {name: self.get(f"/sample/{name}.csv")
                   for name in ("train", "calibration", "targets")}
        payload["coverage"] = .90
        result = self.post("/api/batch", payload)
        self.assertEqual(result["nominal_coverage"], .90)
        self.assertEqual(len(result["predictions"]), 12)
        self.assertEqual(result["predictions"][0]["bond_id"], "sample-target-0")
        with self.assertRaises(HTTPError) as failure:
            self.post("/api/batch", {**payload, "calibration": payload["train"]})
        self.assertEqual(failure.exception.code, 400)
