"""Dashboard (build step M6): files served read-only; chart logic tested with Node (DS8)."""

import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from nadmon_service.app import create_app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "d.db", "k")) as c:
        yield c


def test_dashboard_files_are_served(client):
    page = client.get("/dashboard/")
    assert page.status_code == 200 and "Detector monitoring" in page.text
    for name, kind in (
        ("app.js", "javascript"),
        ("chartdata.js", "javascript"),
        ("style.css", "css"),
    ):
        r = client.get(f"/dashboard/{name}")
        assert r.status_code == 200 and kind in r.headers["content-type"]
    home = client.get("/", follow_redirects=False)
    assert home.status_code == 307 and home.headers["location"] == "/dashboard/"


def test_dashboard_is_read_only_and_offline():
    """DS2 and DS3: only GET requests, no key, nothing loaded from the internet."""
    folder = ROOT / "src" / "nadmon_service" / "dashboard"
    code = (folder / "app.js").read_text(encoding="utf-8")
    assert "method" not in code and "X-API-Key" not in code and "innerHTML" not in code
    for f in folder.iterdir():
        text = f.read_text(encoding="utf-8")
        assert "https://" not in text and "//cdn" not in text, f.name


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_chart_logic_with_node():
    result = subprocess.run(
        ["node", "--test", "tests/js/chartdata.test.cjs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
