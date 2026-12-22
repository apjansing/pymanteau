"""The command line drives generate -> fill -> runway for any site."""
import json
from datetime import date

from pymanteau import cli
from tests import fixture_site


def test_generate_fill_runway(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PYMANTEAU_DB", str(tmp_path / "f.sqlite3"))
    site = "tests.fixture_site:SITE"

    cli.main(["--site", site, "generate"])
    gen = json.loads(capsys.readouterr().out)
    assert gen["n_entries"] == 8 and gen["n_eligible"] > 0

    cli.main(["--site", site, "fill", "--today", "2026-12-05"])
    fill = json.loads(capsys.readouterr().out)
    assert fill["archive"]["n_empty_dates"] == 4  # Dec 1-4
    # Eight entries make only a few puzzles, so the cooldown starves most days.
    assert fill["archive"]["n_filled"] + fill["forward"]["n_filled"] >= 1
    assert "buffer_days" in fill

    cli.main(["--site", site, "runway"])
    assert "| Depth ≥ |" in capsys.readouterr().out


def test_load_site_rejects_non_sites():
    import pytest

    with pytest.raises(SystemExit):
        cli.load_site("tests.fixture_site:entries")
