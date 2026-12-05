# Illiquid Asset Valuation & Uncertainty Calibration

Yubi Engineering Campus Challenge, Problem 2.

## Run the sample

From the project root with Python 3.13.3 installed:

```sh
python run_demo.py
```

The command fits the model, calibrates the interval, predicts held-out prices, reveals one example price, and reports error, coverage and latency. The sample is generated locally from fixed seeds. There are zero third-party Python dependencies.

Run the invariant and integration tests with `python -m unittest discover -s tests -v`. Use `python run_demo.py demo --size 10000` for the 10× target batch. With a Linux Docker engine (PowerShell 7, Bash, or another shell that supports `&&`), build, test, and run the sample with one command:

```sh
docker build -t yubi-valuation . && docker run --rm yubi-valuation
```

The first build downloads the pinned Python base image. The container runs as a non-root user and needs no network access once built.

## Review in a browser

Run `python run_demo.py web` from the project root and open [http://127.0.0.1:8000](http://127.0.0.1:8000). No frontend package installation is needed.

- **Valuation** estimates a price and 90% prediction interval from editable bond terms and a synthetic training set.
- **Model evaluation** compares held-out coverage, error and spread-shock results. Reveal the reference price to check a single interval.
- **CSV batch** provides downloadable sample inputs and accepts your own three CSV files. The review server processes the files in memory and returns downloadable JSON.

For a local Docker dashboard, run `docker run --rm -p 127.0.0.1:8000:8000 yubi-valuation python run_demo.py web --host 0.0.0.0` after building the image.

## Value your own CSV files

```sh
python run_demo.py price --train train.csv --calibration calibration.csv --targets targets.csv --coverage 0.90
```

| Column | Meaning |
| --- | --- |
| bond_id | Nonempty instrument ID, unique across all three files |
| periods | Remaining semiannual coupon periods, 1–100 |
| coupon | Annual fixed coupon as a decimal, 0–0.50 |
| benchmark | Maturity-matched nominal annual benchmark yield, −0.10–0.50 |
| rating | Ordinal credit bucket, 0 best through 6 worst |
| liquidity | Illiquidity proxy, 0 most liquid through 1 least liquid |
| spread_bps | Observed yield spread, −500–8,000 basis points, training and calibration only |

Use the column order above. Prepare rows as of the valuation date or earlier with inputs aligned to each observation. Use comparable instruments with observable spreads to fit the model, then reserve a separate calibration sample representative of the valuation targets. The CLI outputs JSON with a point price and interval per 100 par, predicted spread in basis points, and an alert when any input lies beyond its calibration range. The alert checks each feature individually. At least nine calibration rows are required for a finite 90% interval.

## Architecture

```mermaid
flowchart LR
    A["Observed trades"] --> B["Fit spread regression"]
    B --> C["Discount cash flows"]
    D["Separate calibration trades"] --> E["Rank normalized price errors"]
    C --> E
    E --> F["Price and prediction interval"]
    G["Unlabeled target bonds"] --> F
```

The model supports fixed-rate bullet bonds valued on a coupon date, with no accrued interest. Coupon and principal are discounted at the maturity-matched benchmark plus the estimated spread. Ridge regression uses rating, squared rating, maturity, illiquidity and a credit–illiquidity interaction. The baseline uses the training median spread per rating, falling back to the pooled median for a missing rating.

The interval uses absolute price residuals divided by a scale that grows with price sensitivity and the illiquidity proxy. At coverage level `c`, the threshold is the `ceil((n+1)*c)`-th smallest calibration score. Bounds are the predicted price ± threshold × scale, with a zero floor. Coverage is marginal under exchangeability of calibration and future observations. Evaluate coverage by liquidity group and on later regimes before applying the model to a new population. The synthetic demo also runs a 150 bp spread shift to expose what happens when the assumption fails. Method reference: [Angelopoulos and Bates](https://arxiv.org/abs/2107.07511).

## Submission

See [SUBMISSION.md](SUBMISSION.md) for the engineering write-up. Fill in the repository URL once the GitHub destination is known. The report's commit field points to the submitted revision externally because changing a file to embed the SHA of its own commit changes that SHA. Send the literal final SHA from `git rev-parse HEAD` with the accessible GitHub repository URL to the campus coordinator.
