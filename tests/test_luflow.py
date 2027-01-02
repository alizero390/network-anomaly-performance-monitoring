"""Tests for the LUFlow cleaning rules of D27 (nadmon.luflow), on made-up flows."""

from __future__ import annotations

import datetime as dt
import zipfile

import numpy as np
import pandas as pd
import pytest

from nadmon import luflow as lf

DAY = dt.date(2020, 8, 3)
T0 = lf.day_start_us(DAY)  # 00:00 UTC


def flows(rows: list[dict]) -> pd.DataFrame:
    base = {f: 1 for f in lf.FEATURES} | {"src_ip": 786, "dest_ip": 786}
    return pd.DataFrame([base | r for r in rows])


def test_file_date_and_day_files(tmp_path):
    assert lf.file_date("2020/06/2020.06.19.zip") == dt.date(2020, 6, 19)
    with pytest.raises(ValueError):
        lf.file_date("README.md")
    for name in ("2020.07.31", "2020.08.01", "2020.08.02"):
        folder = tmp_path / "2020" / name[5:7]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.zip").write_bytes(b"")
    got = lf.day_files(tmp_path, dt.date(2020, 8, 1), dt.date(2020, 8, 31))
    assert [p.name for p in got] == ["2020.08.01.zip", "2020.08.02.zip"]


def test_read_day_reads_the_single_csv(tmp_path):
    path = tmp_path / "2020.08.03.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("2020.08.03.csv", "a,label\n1,benign\n")
    assert lf.read_day(path).to_dict("list") == {"a": [1], "label": ["benign"]}


def test_repair_times_rescales_short_values_into_the_day():
    good = T0 + 3_600_000_000  # 01:00
    values = np.array([good, good / 10, good / 1000, T0 - 5_000_000, 12345.0, 0.0])
    out, bad = lf.repair_times(values, DAY)
    assert out[0] == good and out[1] == good and out[2] == good
    assert out[3] == T0 - 5_000_000  # seconds before midnight: kept as it is
    assert bad.tolist() == [False, False, False, False, True, True]


def test_clean_day_applies_every_rule_in_order():
    t = T0 + 7_200_000_000  # 02:00
    raw = flows([
        {"label": "benign", "time_start": t, "time_end": t + 5},
        {"label": "malicious", "time_start": t / 10, "time_end": t + 9, "src_port": None,
         "dest_port": None},  # short timestamp, ICMP-like
        {"label": "outlier", "time_start": t, "time_end": t},
        {"label": "benign", "time_start": t, "time_end": t + 5},  # duplicate of the first
        {"label": "malicious", "time_start": 7.0, "time_end": t},  # unrepairable
        {"label": "benign", "time_start": T0 - 10_000_000, "time_end": T0},  # day before
    ])
    clean, stats = lf.clean_day(raw, DAY)
    assert stats == {
        "file_day": "2020-08-03", "raw": 6, "benign": 3, "malicious": 2, "outlier": 1,
        "outliers_excluded": 1, "time_start_repaired": 1, "time_start_unrepairable": 1,
        "duplicates_dropped": 1, "missing_ports_set": 1, "kept": 3,
    }
    assert list(clean.columns) == [*lf.FEATURES, "time_start", "day", "y"]
    assert clean["time_start"].is_monotonic_increasing
    assert clean["day"].tolist() == [dt.date(2020, 8, 2), DAY, DAY]
    assert sorted(clean["y"].tolist()) == [0, 0, 1]
    assert (clean.loc[clean["y"] == 1, ["src_port", "dest_port"]] == -1).all().all()
    assert not set(lf.NOT_FEATURES) & set(lf.FEATURES)


def test_clean_day_rejects_unknown_labels():
    with pytest.raises(ValueError):
        lf.clean_day(flows([{"label": "weird", "time_start": T0, "time_end": T0}]), DAY)


def test_prepare_script_builds_one_window_per_day_with_a_file(tmp_path, monkeypatch):
    import importlib.util
    import json

    from nadmon.config import PROJECT_DIR

    path = PROJECT_DIR / "scripts" / "prepare_luflow.py"
    spec = importlib.util.spec_from_file_location("prepare_luflow", path)
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)

    root = tmp_path / "luflow"
    rng = np.random.default_rng(0)
    # Files for 30 Jul, 31 Jul and 2 Aug 2020: 1 Aug is missing.
    for day in (dt.date(2020, 7, 30), dt.date(2020, 7, 31), dt.date(2020, 8, 2)):
        t0 = lf.day_start_us(day)
        rows = [{"label": rng.choice(["benign", "malicious", "outlier"]),
                 "time_start": t0 + int(rng.integers(0, 80_000)) * 1_000_000,
                 "time_end": t0 + 90_000_000_000, "bytes_in": i} for i in range(30)]
        rows.append({"label": "benign", "time_start": t0 - 2_000_000, "time_end": t0,
                     "bytes_in": 999})  # last seconds of the day before
        folder = root / str(day.year) / f"{day.month:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(folder / f"{day:%Y.%m.%d}.zip", "w") as z:
            z.writestr(f"{day:%Y.%m.%d}.csv", flows(rows).to_csv(index=False))

    monkeypatch.setattr(prep, "load_luflow_dir", lambda: root)
    monkeypatch.setattr(prep, "OUT", tmp_path / "out")
    monkeypatch.setattr(prep, "FIRST", dt.date(2020, 7, 30))
    monkeypatch.setattr(prep, "LAST", dt.date(2020, 8, 2))
    monkeypatch.setattr(prep, "WINDOW", 5)
    monkeypatch.setattr(prep, "TRAIN_POOL_SHARE", 1.0)
    prep.main()

    days = pd.read_csv(tmp_path / "out" / "days.csv")
    assert days["day"].tolist() == ["2020-07-30", "2020-07-31", "2020-08-02"]
    assert days["period"].tolist() == ["train", "train", "validation"]
    assert (days["window_flows"] == 5).all() and days["window"].tolist() == [0, 1, 2]
    info = json.loads((tmp_path / "out" / "prepare.json").read_text(encoding="utf-8"))
    assert info["days_without_file"] == ["2020-08-01"]
    assert set(info["stray_flows_dropped"]) == {"2020-07-29", "2020-08-01"}
    windows = pd.read_csv(root.parent / "luflow_prepared" / "windows.csv.gz")
    assert len(windows) == 15
    assert windows.groupby("window")["time_start"].apply(lambda t: t.is_monotonic_increasing).all()
    pool = pd.read_csv(root.parent / "luflow_prepared" / "train_pool.csv.gz")
    assert set(pd.to_datetime(pool["time_start"], unit="us").dt.date.astype(str)) <= {
        "2020-07-29", "2020-07-30", "2020-07-31"}


def test_training_sample_keeps_class_shares_and_the_cap():
    import importlib.util

    from nadmon.config import PROJECT_DIR

    path = PROJECT_DIR / "scripts" / "train_luflow.py"
    spec = importlib.util.spec_from_file_location("train_luflow", path)
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    pool = pd.DataFrame({"y": [1] * 300 + [0] * 700, "a": range(1000)})
    got = tr.training_sample(pool, n=100, seed=0)
    assert len(got) == 100 and got["y"].sum() == 30
    assert tr.training_sample(pool, n=5000).equals(pool)
    pd.testing.assert_frame_equal(tr.training_sample(pool, 100, 0), got)  # reproducible
    assert "proto" in tr.CATEGORICAL and "proto" not in tr.NUMERIC


def test_luflow_config_round_trip_and_mismatch():
    import importlib.util
    import sys
    import tomllib
    from types import SimpleNamespace

    from nadmon.config import PROJECT_DIR

    sys.path.insert(0, str(PROJECT_DIR / "scripts"))
    path = PROJECT_DIR / "scripts" / "run_luflow.py"
    spec = importlib.util.spec_from_file_location("run_luflow", path)
    rl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rl)
    cal = SimpleNamespace(pi0=0.4, recall=0.99, n_min=12, reference_f1_calibrated=0.98,
                          reference_f1=0.97)
    setup = {"cbpe_reference": 0.97, "atc_threshold": 0.8, "atc_reference": 0.99,
             "atc_margin": 0.01, "ks_threshold": 0.02}
    saved = tomllib.loads(rl.config_text({"rf": (cal, setup)}))
    assert rl.matches(saved["rf"], cal, setup)
    assert not rl.matches(saved["rf"], SimpleNamespace(**{**vars(cal), "pi0": 0.41}), setup)
    assert not rl.matches(saved["rf"], cal, {**setup, "ks_threshold": 0.03})
