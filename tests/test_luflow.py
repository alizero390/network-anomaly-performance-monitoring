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
