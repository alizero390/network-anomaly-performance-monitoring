"""Tests for the raw-data fingerprints (Stage 0)."""

import hashlib

import pytest

from nadmon import checksums as ck


def _unsw(tmp_path):
    for i in range(1, 5):
        (tmp_path / f"UNSW-NB15_{i}.csv").write_bytes(f"row,{i}\n".encode() * 1000)
    return tmp_path


def test_sha256_matches_hashlib_on_a_file_larger_than_one_chunk(tmp_path):
    data = b"x" * (ck.CHUNK * 2 + 17)
    path = tmp_path / "big.bin"
    path.write_bytes(data)
    assert ck.sha256_of(path) == hashlib.sha256(data).hexdigest()


def test_write_read_roundtrip_and_no_differences(tmp_path):
    folder = tmp_path / "d"
    folder.mkdir()
    entries = ck.fingerprint("UNSW-NB15", _unsw(folder))
    out = tmp_path / "table.csv"
    ck.write_table(entries, out)
    assert ck.read_table(out) == entries
    assert [e.file for e in entries] == [f"UNSW-NB15_{i}.csv" for i in range(1, 5)]
    assert ck.compare(entries, entries) == []


def test_compare_reports_changed_missing_and_extra_files(tmp_path):
    folder = tmp_path / "d"
    folder.mkdir()
    before = ck.fingerprint("UNSW-NB15", _unsw(folder))
    (folder / "UNSW-NB15_2.csv").write_bytes(b"changed\n")
    after = ck.fingerprint("UNSW-NB15", folder)
    extra = ck.Entry("UNSW-NB15", "extra.csv", 1, "0" * 64)
    problems = ck.compare(before[:3], after + [extra])
    assert any("UNSW-NB15_2.csv differs" in p for p in problems)
    assert any("UNSW-NB15_4.csv is not in the recorded table" in p for p in problems)
    assert any("extra.csv is not in the recorded table" in p for p in problems)


def test_kyoto_and_luflow_file_lists(tmp_path):
    kyoto = ck.dataset_files("Kyoto 2006+", tmp_path)
    assert kyoto[0].name == "2006_subset.parquet"
    assert len(kyoto) == 10 and kyoto[-1].name == "2015_subset.parquet"
    for day in ("2020.06.18", "2020.06.19", "2021.02.28", "2021.03.01"):
        y, m, _ = day.split(".")
        (tmp_path / y / m).mkdir(parents=True, exist_ok=True)
        (tmp_path / y / m / f"{day}.zip").write_bytes(b"z")
    names = [p.name for p in ck.dataset_files("LUFlow", tmp_path)]
    assert names == ["2020.06.19.zip", "2021.02.28.zip"]


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        ck.fingerprint("CIC-IDS-2017", tmp_path)
