"""Tests for the Kyoto 2006+ loader and monthly windows (D33)."""

import numpy as np
import pandas as pd
import pytest

from nadmon import kyoto as ky


def _fake_year(tmp_path, year=2010, n=12_000, seed=0):
    rng = np.random.default_rng(seed)
    cols = {}
    for c in ky.CATEGORICAL:
        cols[c] = rng.choice(["a", "b", "c"], n).astype(str)
    for c in ky.NUMERIC:
        cols[c] = rng.random(n).round(2).astype(str)
    start = pd.Timestamp(f"{year}-01-01")
    t = start + pd.to_timedelta(rng.integers(0, 60 * 24 * 3600, n), unit="s")
    cols[ky.TIME] = t.strftime("%Y%m%d %H:%M:%S")
    for c in ky.EXCLUDED:
        cols[c] = "0"
    cols[ky.LABEL] = rng.choice(["1", "-1", "-2"], n, p=[0.6, 0.35, 0.05])
    pd.DataFrame(cols).to_parquet(tmp_path / f"{year}_subset.parquet")
    return tmp_path


def test_read_year_types_and_label(tmp_path):
    d = ky.read_year(_fake_year(tmp_path), 2010)
    assert list(d.columns) == ky.FEATURES + ["time", "y"]
    assert all(d[c].dtype == float for c in ky.NUMERIC)
    assert 0.3 < d["y"].mean() < 0.5
    assert not set(ky.EXCLUDED) & set(d.columns)


def test_monthly_windows_sample_and_order(tmp_path):
    d = ky.read_year(_fake_year(tmp_path), 2010)
    w, months = ky.monthly_windows(d, size=5000, seed=1)
    assert months["month"].tolist() == ["2010-01", "2010-02", "2010-03"]
    assert months["window"].tolist()[:2] == [True, True]
    assert (w.groupby("window").size() == 5000).all()
    assert w.groupby("window")["time"].apply(lambda t: t.is_monotonic_increasing).all()
    w2, _ = ky.monthly_windows(d, size=5000, seed=1)
    pd.testing.assert_frame_equal(w, w2)


def test_unexpected_label_fails(tmp_path):
    _fake_year(tmp_path)
    raw = pd.read_parquet(tmp_path / "2010_subset.parquet")
    raw.loc[0, ky.LABEL] = "7"
    raw.to_parquet(tmp_path / "2010_subset.parquet")
    with pytest.raises(ValueError):
        ky.read_year(tmp_path, 2010)
