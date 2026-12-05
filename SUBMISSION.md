# Problem 2 — Illiquid Asset Valuation & Uncertainty Calibration

**Candidate Name** · Rishabh Jain

**Institution & Roll Identifier** · VIT Vellore | 23BDS0254

**GitHub Repository Link** · https://github.com/Manchester811/YUBI

**Target Commit Hash** · See the exact GitHub commit SHA in the coordinator submission.

## 1. Problem Definition

An illiquid bond can go days without a qualifying trade. The engine estimates its price per 100 par and returns a prediction interval that can be checked against future observed prices. The supported instrument is a fixed-rate bullet bond priced on a coupon date.

## 2. Solution Approach with Use Case

1. Supply observed spreads for a training set and separate calibration bonds.
2. Fit a spread model, then measure pricing errors on calibration bonds.
3. Supply a target bond without a spread. Receive the estimated price, interval, spread and calibration-range flag.
4. In the demo, reveal the held-out reference price and compare coverage and error across all targets and the high-illiquidity subset.

I chose a small regression with explicit credit and liquidity features. It keeps inference cheap and inspectable, with limited capacity for issuer-specific effects.

## 3. User Interface Design

The dashboard offers a bond form with an animated interval, a coverage comparison across three scenarios with a reference-price reveal, and CSV batch valuation with sample inputs and JSON export. The CLI runs the seeded demo or values three CSV files. Both paths use the same Python engine and CSV parser. Invalid CSVs report the offending file and line when available.

## 4. System Architecture & Technical Approach

A six-feature ridge regression estimates nominal yield spread from credit, maturity and illiquidity. It solves a regularized positive-definite system by Cholesky factorization. Pricing sums discounted semiannual coupon payments and principal using the benchmark plus the fitted spread. Calibration ranks absolute price residuals divided by a price-sensitivity and liquidity scale. The split-conformal cutoff is the ceiling of (n+1) times nominal coverage. The prediction interval has marginal coverage under exchangeability. Individual assets and liquidity groups can have different coverage.

## 5. Invariants, Concurrency & Edge Conditions

Supported prices decrease as spread rises. Predictions satisfy 0 ≤ lower ≤ price ≤ upper. Observed and target IDs are disjoint. Inputs outside the calibration feature ranges are flagged, and invalid values or insufficient calibration data are rejected. The fitted model is immutable and concurrent inference agrees with sequential inference. Tests check zero yield, par pricing, zero coupons, duplicate identifiers, malformed inputs, rank rounding and empirical synthetic coverage.

## 6. Empirical Benchmarks & Performance Metrics

Python 3.13.3 on Windows x64, Intel Core i5-13500H, one inference thread. The demo generated 2,000 training bonds, 1,000 calibration bonds and 1,000 held-out bonds using seeds 41–43. The rating-median baseline and model used the same training set. Held-out MAE was 1.62 per 100 par versus 4.15 for the baseline. The nominal 90% intervals achieved 90.2% coverage and mean width 8.16. The high-illiquidity subset covered 91.6% of 251 bonds. Adding 150 bp to held-out spreads reduced coverage to 5.0%. Three inference passes measured p50/p95 of 18/31 microseconds and about 51,600 predictions/s. Whole-demo runtime was 0.42 s. At 10,000 targets, runtime was 1.53 s and coverage was 89.44%. These results measure the synthetic generator and exclude container startup. The current Windows suite passed all 13 tests, including three dashboard integration tests. The earlier pinned Linux x86_64 container run passed 10 engine tests. With container networking disabled, the 1,000- and 10,000-target demos took 0.07 s and 0.50 s respectively, with identical coverage to the Windows runs.

## 7. Trade-Off Analysis & Scalability Limits

Training accumulates a small matrix in O(n d²) time for six features. Calibration adds O(m log m) sorting. Batch cost grows with the number of targets times remaining coupon periods, with additional O(batch size) memory for JSON output. Measured at 10× target volume, the demo still runs within the cutoff. Stream CSV and JSON Lines to bound batch memory, and use process workers over independent prediction batches if profiling shows CPU saturation. Coverage deteriorates during shifts in the conditional spread distribution. Monitor later observed trades and recalibrate on recent comparable trades after verifying their suitability.

## 8. AI Assistance Audit Log

OpenAI Codex assisted with implementation, testing and documentation. ChatGPT verified the submission and container setup and checked decimal coverage handling. An initial rank calculation using floating-point multiplication was flawed. The check `100 * .07` produced `7.000000000000001`, which would pick the eighth score instead of the seventh. The implementation uses an exact rational for the requested coverage and verifies boundary ranks in tests.
