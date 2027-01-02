"""Benchmark the monitoring service: store windows and labels, read the status, restart.

Sends ``--windows`` synthetic windows of ``--size`` records (about 20% attacks, about 97%
correct predictions) with ``--label-rate`` of the records labelled, through the HTTP layer
in-process, and reports the median, 95th percentile and maximum time per request, the
database size and the time to rebuild the state after a restart. No real data are needed.

    python scripts/benchmark_service.py
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from nadmon_service.app import create_app  # noqa: E402

KEY = "benchmark-key"


def quantiles(values: list[float]) -> str:
    ms = sorted(v * 1000 for v in values)
    return (f"median {statistics.median(ms):.0f} ms, p95 {ms[int(0.95 * len(ms))]:.0f} ms, "
            f"max {ms[-1]:.0f} ms")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--windows", type=int, default=87)
    parser.add_argument("--size", type=int, default=5000)
    parser.add_argument("--label-rate", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    register = ROOT / "scripts" / "register_detector.py"
    config = subprocess.run(
        [sys.executable, str(register), str(ROOT / "configs" / "strategies.toml"),
         "--detector", "bench", "--label-delay", "5", "--dry-run"],
        capture_output=True, text=True, check=True,
        env={**os.environ, "NADMON_API_KEY": KEY},
    ).stdout
    rng = random.Random(args.seed)
    folder = Path(tempfile.mkdtemp())
    db = folder / "benchmark.db"
    headers = {"X-API-Key": KEY}
    t_win, t_lab, t_status = [], [], []
    try:
        with TestClient(create_app(str(db), KEY)) as client:
            client.post(
                "/detectors", json={"config_toml": config}, headers=headers
            ).raise_for_status()
            rid = 0
            for w in range(1, args.windows + 1):
                records, labels = [], []
                for _ in range(args.size):
                    rid += 1
                    y = 1 if rng.random() < 0.2 else 0
                    p = y if rng.random() < 0.97 else 1 - y
                    records.append({"id": f"r{rid}", "prediction": p})
                    if rng.random() < args.label_rate:
                        labels.append({"id": f"r{rid}", "label": y, "source": "audit"})
                t = time.perf_counter()
                client.post("/detectors/bench/windows", json={"window": w, "records": records},
                            headers=headers).raise_for_status()
                t_win.append(time.perf_counter() - t)
                t = time.perf_counter()
                client.post(
                    "/detectors/bench/labels", json={"labels": labels}, headers=headers
                ).raise_for_status()
                t_lab.append(time.perf_counter() - t)
                t = time.perf_counter()
                client.get("/detectors/bench/status").raise_for_status()
                t_status.append(time.perf_counter() - t)
        size = sum(f.stat().st_size for f in folder.iterdir()) / 1e6
        t = time.perf_counter()
        with TestClient(create_app(str(db), KEY)) as client:
            received = client.get("/detectors/bench/status").json()["windows_received"]
        restart = time.perf_counter() - t
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(f"{args.windows} windows of {args.size} records, {args.label_rate:.0%} labelled")
    print(f"store window: {quantiles(t_win)}")
    print(f"store labels: {quantiles(t_lab)}")
    print(f"status:       {quantiles(t_status)}")
    print(f"database:     {size:.1f} MB")
    print(f"restart:      {restart:.2f} s ({received} windows restored)")


if __name__ == "__main__":
    main()
