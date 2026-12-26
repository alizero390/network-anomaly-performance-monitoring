"""SHA-256 fingerprints of the raw data files used by the studies.

Each dataset is a folder (configured in ``configs/paths.toml`` or by an environment
variable) and a fixed list of the files the studies read. ``docs/data_checksums.csv``
records, per file, its path relative to the dataset folder, its size in bytes and its
SHA-256, so that anyone can confirm they hold exactly the same data.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from nadmon import luflow
from nadmon.cicids2017 import DAYS as CIC_DAYS
from nadmon.config import RAW_FILE_NAMES

CHUNK = 1 << 20  # read 1 MiB at a time, so large files never sit in memory
FIELDS = ("dataset", "file", "bytes", "sha256")

# The files each study reads (UNSW-NB15: all four CSVs; LUFlow: the days prepared in
# scripts/prepare_luflow.py; Kyoto 2006+: training, reference and test years of D33).
LUFLOW_FIRST, LUFLOW_LAST = dt.date(2020, 6, 19), dt.date(2021, 2, 28)
KYOTO_YEARS = range(2006, 2016)


@dataclass(frozen=True)
class Entry:
    dataset: str
    file: str
    bytes: int
    sha256: str


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def dataset_files(dataset: str, folder: Path) -> list[Path]:
    """The raw files of ``dataset`` that the studies read, in a fixed order."""
    folder = Path(folder)
    if dataset == "UNSW-NB15":
        return [folder / name for name in RAW_FILE_NAMES]
    if dataset == "CIC-IDS-2017":
        return [folder / f"{day}.csv" for day in CIC_DAYS]
    if dataset == "LUFlow":
        return luflow.day_files(folder, LUFLOW_FIRST, LUFLOW_LAST)
    if dataset == "Kyoto 2006+":
        return [folder / f"{year}_subset.parquet" for year in KYOTO_YEARS]
    raise ValueError(f"unknown dataset: {dataset}")


def fingerprint(dataset: str, folder: Path,
                progress: Callable[[Path], None] | None = None) -> list[Entry]:
    entries = []
    for path in dataset_files(dataset, folder):
        if not path.is_file():
            raise FileNotFoundError(f"{dataset}: missing {path}")
        if progress:
            progress(path)
        entries.append(Entry(dataset, path.relative_to(folder).as_posix(),
                             path.stat().st_size, sha256_of(path)))
    return entries


def write_table(entries: Iterable[Entry], out: Path) -> None:
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(FIELDS)
        for e in entries:
            writer.writerow([e.dataset, e.file, e.bytes, e.sha256])


def read_table(path: Path) -> list[Entry]:
    with open(path, newline="", encoding="utf-8") as handle:
        return [Entry(r["dataset"], r["file"], int(r["bytes"]), r["sha256"])
                for r in csv.DictReader(handle)]


def compare(expected: Iterable[Entry], found: Iterable[Entry]) -> list[str]:
    """Differences between a recorded and a freshly computed table, as readable lines."""
    want = {(e.dataset, e.file): e for e in expected}
    have = {(e.dataset, e.file): e for e in found}
    problems = []
    for key in sorted(want.keys() - have.keys()):
        problems.append(f"{key[0]}: {key[1]} is recorded but was not found")
    for key in sorted(have.keys() - want.keys()):
        problems.append(f"{key[0]}: {key[1]} is not in the recorded table")
    for key in sorted(want.keys() & have.keys()):
        if want[key].sha256 != have[key].sha256:
            problems.append(f"{key[0]}: {key[1]} differs (sha256 {have[key].sha256[:12]}..., "
                            f"recorded {want[key].sha256[:12]}...)")
    return problems
