"""Local review dashboard backed by the same engine as the CLI."""

import csv
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
from pathlib import Path
from urllib.parse import urlsplit

from .__main__ import demo
from .data import FIELDS, generate, parse_csv
from .model import Bond, Engine, unique_ids

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
MAX_BODY = 2_000_000
SAMPLE_CSV = {"/sample/train.csv": ("sample-train", 250, 41, True),
              "/sample/calibration.csv": ("sample-cal", 100, 42, True),
              "/sample/targets.csv": ("sample-target", 12, 43, False)}


def sample_csv(prefix, size, seed, observed):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow((*FIELDS, "spread_bps") if observed else FIELDS)
    for trade in generate(prefix, size, seed):
        terms = [getattr(trade.bond, field) for field in FIELDS]
        writer.writerow([*terms, trade.spread * 10_000] if observed else terms)
    return stream.getvalue().encode("utf-8")


def predictions(engine, targets):
    unique_ids(targets)
    return {"nominal_coverage": engine.coverage, "predictions": [
        {"bond_id": bond.bond_id, **asdict(engine.predict(bond))} for bond in targets
    ]}


class Dashboard(BaseHTTPRequestHandler):
    def respond(self, status, content, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def reply_json(self, status, payload):
        self.respond(status, json.dumps(payload, allow_nan=False).encode("utf-8"))

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/demo":
            self.reply_json(HTTPStatus.OK, self.server.report)
        elif path in SAMPLE_CSV:
            self.respond(HTTPStatus.OK, sample_csv(*SAMPLE_CSV[path]), "text/csv")
        elif path in ASSETS:
            name, kind = ASSETS[path]
            self.respond(HTTPStatus.OK, (STATIC / name).read_bytes(), kind)
        else:
            self.reply_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/api/price", "/api/batch"):
            self.reply_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Expected JSON"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                raise ValueError("Request must be nonempty and at most 2 MB")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            if path == "/api/price":
                result = predictions(self.server.engine, [Bond(**data)])
            else:
                if any(not isinstance(data.get(key), str)
                       for key in ("train", "calibration", "targets")):
                    raise ValueError("Provide training, calibration and target CSV text")
                train = parse_csv(data["train"], True, "Training CSV")
                calibration = parse_csv(data["calibration"], True, "Calibration CSV")
                targets = parse_csv(data["targets"], False, "Targets CSV")
                result = predictions(Engine.fit(train, calibration, data["coverage"]), targets)
        except (ValueError, TypeError, KeyError) as error:
            self.reply_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self.reply_json(HTTPStatus.OK, result)


def make_server(host, port):
    engine = Engine.fit(list(generate("train", 2000, 41)), list(generate("cal", 1000, 42)))
    report = demo(1000)
    server = ThreadingHTTPServer((host, port), Dashboard)
    server.engine = engine
    server.report = report
    return server


def serve(host, port):
    with make_server(host, port) as server:
        print(f"Valuation dashboard at http://{host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
