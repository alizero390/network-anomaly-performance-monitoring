"""Record or verify SHA-256 fingerprints of the raw data files (Stage 0).

Usage (repository root, virtual environment active, data folders configured in
configs/paths.toml or by NADMON_DATA_DIR, NADMON_CICIDS2017_DIR, NADMON_LUFLOW_DIR,
NADMON_KYOTO_DIR):

    python scripts/data_checksums.py write     # computes and writes docs/data_checksums.csv
    python scripts/data_checksums.py verify    # recomputes and compares with that file

A dataset whose folder is not configured is skipped with a note. `write` replaces the rows
of the datasets it computed and keeps the recorded rows of skipped ones, so the table can
be filled one dataset at a time (for example on two machines). Hashing reads every file
once (several GB in all), so it can take a few minutes.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nadmon import checksums as ck
from nadmon.config import (PROJECT_DIR, ConfigError, load_cicids2017_dir, load_kyoto_dir,
                           load_luflow_dir, load_paths)

TABLE = PROJECT_DIR / "docs" / "data_checksums.csv"
FOLDERS = {
    "UNSW-NB15": lambda: load_paths().data_dir,
    "CIC-IDS-2017": load_cicids2017_dir,
    "LUFlow": load_luflow_dir,
    "Kyoto 2006+": load_kyoto_dir,
}


def compute() -> tuple[list[ck.Entry], list[str]]:
    entries, skipped = [], []
    for dataset, folder_of in FOLDERS.items():
        try:
            folder = Path(folder_of())
        except ConfigError:
            skipped.append(dataset)
            print(f"{dataset}: folder not configured, skipped")
            continue
        print(f"{dataset}: {folder}")
        entries += ck.fingerprint(dataset, folder, progress=lambda p: print(f"  {p.name}"))
    return entries, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["write", "verify"])
    args = parser.parse_args()
    entries, skipped = compute()
    if args.step == "write":
        kept = [e for e in ck.read_table(TABLE) if e.dataset in skipped] if TABLE.is_file() else []
        ck.write_table(sorted(kept + entries, key=lambda e: list(FOLDERS).index(e.dataset)), TABLE)
        print(f"Wrote {len(entries)} files to {TABLE.relative_to(PROJECT_DIR)}"
              + (f"; kept {len(kept)} recorded files of skipped datasets" if kept else ""))
        missing = sorted(set(skipped) - {e.dataset for e in kept}, key=list(FOLDERS).index)
        if missing:
            print(f"Not yet recorded: {', '.join(missing)}")
        return 0
    if not TABLE.is_file():
        print(f"{TABLE.relative_to(PROJECT_DIR)} does not exist yet: run the write step first.")
        return 1
    recorded = [e for e in ck.read_table(TABLE) if e.dataset not in skipped]
    problems = ck.compare(recorded, entries)
    for line in problems:
        print(line)
    print("All files match." if not problems else f"{len(problems)} difference(s).")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
