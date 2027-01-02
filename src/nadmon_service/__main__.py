"""Start the monitoring service.

    $env:NADMON_API_KEY = "choose-a-long-secret"      # PowerShell
    python -m nadmon_service                          # http://127.0.0.1:8000/docs
    python -m nadmon_service --db service_data/monitor.db --port 8000

The API key protects every request that changes data. The database file is created if
it does not exist (keep it in service_data/, which git ignores).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import uvicorn

from nadmon_service.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Intrusion detector monitoring service")
    parser.add_argument("--db", default="service_data/monitor.db", help="SQLite database file")
    parser.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this computer only")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    api_key = os.environ.get("NADMON_API_KEY", "")
    if not api_key:
        raise SystemExit(
            "Set an API key first, for example in PowerShell:\n"
            '    $env:NADMON_API_KEY = "choose-a-long-secret"'
        )
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    app = create_app(args.db, api_key)
    print(
        f"Dashboard: http://{args.host}:{args.port}/dashboard/   API: http://{args.host}:{args.port}/docs"
    )
    print(f"Database: {args.db}")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
