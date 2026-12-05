"use strict";

const byId = id => document.getElementById(id);
const number = (value, digits = 2) => value.toLocaleString(undefined, {
  minimumFractionDigits: digits, maximumFractionDigits: digits
});
const percent = value => number(value * 100, 1) + "%";

const tabs = document.querySelectorAll("[data-view]");
function showView(view) {
  for (const tab of tabs) {
    const selected = tab.dataset.view === view;
    tab.setAttribute("aria-pressed", String(selected));
    byId(tab.dataset.view).hidden = !selected;
  }
}

for (const tab of tabs) {
  tab.addEventListener("click", () => showView(tab.dataset.view));
}
byId("open-evaluation").addEventListener("click", () => {
  showView("evaluation");
  byId("coverage-heading").focus({preventScroll: true});
  byId("coverage-heading").scrollIntoView({block: "nearest"});
});

function drawHero() {
  const canvas = byId("hero-art");
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(bounds.width * ratio);
  canvas.height = Math.round(bounds.height * ratio);
  const context = canvas.getContext("2d");
  if (!context) return;
  context.setTransform(canvas.width / 720, 0, 0, canvas.height / 240, 0, 0);
  context.lineWidth = .85;
  for (let line = 0; line < 28; line++) {
    const offset = line * 5.4;
    const gradient = context.createLinearGradient(65, 220, 700, 40);
    gradient.addColorStop(0, "transparent");
    gradient.addColorStop(.42, line % 5 === 0 ? "#ad8affb8" : "#8767e287");
    gradient.addColorStop(.75, line % 5 === 0 ? "#e1c9ff" : "#a887f8b8");
    gradient.addColorStop(1, "#af9bf52c");
    context.strokeStyle = gradient;
    context.beginPath();
    context.moveTo(10, 248 + offset * .16);
    context.bezierCurveTo(175, 231 + offset * .29, 176, 118 + offset * .68, 326, 127 + offset * .62);
    context.bezierCurveTo(453, 137 + offset * .57, 433, 53 + offset * .44, 553, 36 + offset * .36);
    context.bezierCurveTo(618, 22 + offset * .36, 660, 40 + offset * .55, 740, -37 + offset * 1.14);
    context.stroke();
  }
}

const heroArt = byId("hero-art");
new ResizeObserver(drawHero).observe(heroArt);

async function request(path, payload) {
  const options = payload === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed.");
  return result;
}

function addRow(table, values) {
  const row = table.insertRow();
  for (const value of values) row.insertCell().textContent = value;
}

const form = byId("bond-form");
const pricePanel = byId("price-panel");
async function estimate() {
  const button = form.querySelector('[type="submit"]');
  const reset = byId("reset-terms");
  if (button.disabled) return;
  button.disabled = true;
  reset.disabled = true;
  pricePanel.setAttribute("aria-busy", "true");
  pricePanel.classList.remove("result-updated");
  byId("bond-error").textContent = "";
  try {
    const data = Object.fromEntries(new FormData(form));
    const result = await request("/api/price", {
      bond_id: data.bond_id, periods: Number(data.periods), coupon: Number(data.coupon) / 100,
      benchmark: Number(data.benchmark) / 100, rating: Number(data.rating),
      liquidity: Number(data.liquidity)
    });
    const prediction = result.predictions[0];
    const width = prediction.upper - prediction.lower;
    byId("point").textContent = number(prediction.price);
    byId("lower").textContent = number(prediction.lower);
    byId("upper").textContent = number(prediction.upper);
    byId("marker").hidden = false;
    pricePanel.dataset.ready = "true";
    pricePanel.classList.add("result-updated");
    byId("spread").textContent = number(prediction.spread_bps, 1) + " bp";
    byId("width").textContent = number(width);
    byId("marker").style.left = (width ? (prediction.price - prediction.lower) / width * 100 : 50) + "%";
    const note = byId("calibration-note");
    note.dataset.warning = String(prediction.outside_calibration_range);
    note.textContent = prediction.outside_calibration_range
      ? "Outside the synthetic calibration range. Interpret this interval with caution."
      : "Calibrated on synthetic comparable bonds.";
  } catch (error) {
    byId("bond-error").textContent = error.message;
    for (const id of ["point", "lower", "upper", "spread", "width"]) byId(id).textContent = "—";
    byId("marker").hidden = true;
    pricePanel.dataset.ready = "false";
    byId("calibration-note").dataset.warning = "true";
    byId("calibration-note").textContent = "Edit the bond terms and estimate again.";
  } finally {
    button.disabled = false;
    reset.disabled = false;
    pricePanel.setAttribute("aria-busy", "false");
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  estimate();
});

form.addEventListener("reset", () => setTimeout(estimate, 0));

function addCoverageBar(label, coverage) {
  const row = document.createElement("li");
  const caption = document.createElement("div");
  caption.className = "bar-caption";
  const name = document.createElement("span");
  name.textContent = label;
  const value = document.createElement("strong");
  value.textContent = percent(coverage);
  caption.append(name, value);

  const track = document.createElement("div");
  track.className = "bar-track";
  track.setAttribute("aria-hidden", "true");
  const fill = document.createElement("span");
  fill.className = "bar-fill";
  fill.style.setProperty("--coverage", coverage * 100 + "%");
  track.append(fill);
  row.append(caption, track);
  byId("coverage-bars").append(row);
}

async function loadEvaluation() {
  try {
    const report = await request("/api/demo");
    byId("eval-status").textContent = "Share of reference prices inside the interval.";
    byId("snapshot-count").textContent = number(report.held_out.n, 0) + " synthetic bonds";
    byId("snapshot-coverage").textContent = percent(report.held_out.coverage);
    byId("snapshot-mae").textContent = number(report.held_out.mae);
    byId("snapshot-baseline").textContent = number(report.held_out.rating_median_mae);
    const chart = byId("coverage-chart");
    chart.style.setProperty("--coverage-target", report.nominal_coverage * 100 + "%");
    byId("coverage-target").textContent = "Nominal coverage " + percent(report.nominal_coverage);
    for (const [label, metrics] of [
      ["Held out", report.held_out], ["High illiquidity", report.high_illiquidity],
      ["+150 bp spread shock", report.plus_150_bps_shift]
    ]) {
      addCoverageBar(label, metrics.coverage);
      addRow(byId("metrics"), [label, number(metrics.n, 0), percent(metrics.coverage),
        number(metrics.mean_width), number(metrics.mae), number(metrics.rating_median_mae)]);
    }
    chart.hidden = false;
    byId("performance").textContent = "Server startup benchmark · p95 inference "
      + number(report.inference.p95_us, 1) + " µs · "
      + number(report.inference.rows_per_second, 0) + " predictions/s.";
    const sample = report.sample;
    byId("example").textContent = sample.bond_id + " · Estimate " + number(sample.price)
      + " · Interval " + number(sample.lower) + "–" + number(sample.upper);
    const reveal = byId("reveal");
    reveal.disabled = false;
    reveal.addEventListener("click", () => {
      const covered = sample.lower <= sample.revealed_price && sample.revealed_price <= sample.upper;
      const reference = byId("reference");
      reference.dataset.covered = String(covered);
      reference.textContent = "Reference price " + number(sample.revealed_price)
        + (covered ? " falls inside the interval." : " falls outside the interval.");
    });
  } catch (error) {
    byId("eval-status").textContent = error.message;
  }
}

let downloadURL;
byId("batch-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const data = new FormData(form);
  const status = byId("batch-status");
  byId("batch-results").hidden = true;
  button.disabled = true;
  status.dataset.error = "false";
  status.textContent = "Fitting and calibrating the model…";
  try {
    const keys = ["train", "calibration", "targets"];
    if (keys.reduce((sum, key) => sum + data.get(key).size, 0) > 2_000_000) {
      throw new Error("The combined CSV files must fit within 2 MB.");
    }
    const inputs = await Promise.all(keys.map(async key => [key, await data.get(key).text()]));
    const result = await request("/api/batch", {
      ...Object.fromEntries(inputs), coverage: Number(data.get("coverage")) / 100
    });
    const table = byId("batch-table");
    table.replaceChildren();
    for (const item of result.predictions.slice(0, 100)) {
      addRow(table, [item.bond_id, number(item.price), number(item.lower), number(item.upper),
        number(item.spread_bps, 1), item.outside_calibration_range ? "Outside" : "Within"]);
    }
    if (downloadURL) URL.revokeObjectURL(downloadURL);
    downloadURL = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {
      type: "application/json"
    }));
    byId("download").href = downloadURL;
    byId("batch-results").hidden = false;
    status.textContent = number(result.predictions.length, 0) + " bonds valued at "
      + percent(result.nominal_coverage) + " nominal coverage."
      + (result.predictions.length > 100 ? " Showing the first 100." : "");
  } catch (error) {
    status.dataset.error = "true";
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

estimate();
loadEvaluation();
