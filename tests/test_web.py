"""The HTTP API plays a full day over the fixture site."""
from datetime import date, timedelta

import pytest

pytest.importorskip("flask")

from pymanteau.cli import generate  # noqa: E402
from pymanteau.store import Store  # noqa: E402
from pymanteau.web import create_app  # noqa: E402
from tests import fixture_site  # noqa: E402

TODAY = date(2026, 12, 22)


@pytest.fixture
def setup(tmp_path):
    site = fixture_site.site(db_path=str(tmp_path / "f.sqlite3"), hints=fixture_site.hints())
    generate(site)
    store = Store(site.database)
    app = create_app(site, store, today=lambda: TODAY)
    return site, store, app.test_client()


def test_site_describes_branding_and_hints(setup):
    _, _, client = setup
    info = client.get("/api/site").get_json()
    assert info["title"] == "Fixturemanteau"
    assert info["source_plural"] == "Pokémon"
    assert [h["key"] for h in info["hints"]] == ["color", "entry"]


def test_a_full_day(setup):
    site, store, client = setup
    daily = client.get("/api/daily").get_json()  # picked on demand: no fill ran
    assert daily["number"] == (TODAY - site.epoch).days + 1 == daily["latest_number"]
    row = store.daily(TODAY)
    assert row is not None

    sess = client.post("/api/daily/session", json={}).get_json()
    token = sess["token"]
    assert sess["bank"] == 200

    wrong = client.post("/api/daily/guess", json={"token": token, "guess": "x" * len(row.canonical_spelling)}).get_json()
    assert wrong["correct"] is False and wrong["targets"]["word"]["remaining"] == 90

    first = client.post(
        "/api/daily/reveal", json={"token": token, "target": "word", "type": "structural", "key": "first_letter"}
    ).get_json()
    assert first["targets"]["word"]["revealed"]["first_letter"] == row.canonical_spelling[0]

    right = client.post("/api/daily/guess", json={"token": token, "guess": row.canonical_spelling}).get_json()
    assert right["correct"] is True and right["score"] == 80

    # Source guesses are order-insensitive and accept display names.
    left_name = site.entries[row.left_source].name
    got = client.post("/api/daily/guess/source", json={"token": token, "guess": left_name, "target": "right"}).get_json()
    assert got["matched"] == "left" and got["targets"]["left"]["answer"] == left_name

    gave_up = client.post("/api/daily/reveal", json={"token": token, "target": "right", "type": "answer"}).get_json()
    assert gave_up["targets"]["right"]["closed"] and gave_up["score"] == 130

    # The session persisted server-side.
    again = client.post("/api/daily/session", json={"token": token}).get_json()
    assert again["score"] == 130


def test_hints_are_sold_only_when_offered(setup):
    _, store, client = setup
    client.get("/api/daily")
    row = store.daily(TODAY)
    token = client.post("/api/daily/session", json={}).get_json()["token"]
    offered = client.get("/api/daily").get_json()["targets"]["left_source"]["revealable_fields"]
    for key in ("entry", "color"):
        resp = client.post("/api/daily/reveal", json={"token": token, "target": "left", "type": "field", "key": key})
        assert resp.status_code == (200 if key in offered else 400)
    assert client.post(
        "/api/daily/reveal", json={"token": token, "target": "left", "type": "field", "key": "nope"}
    ).status_code == 400
    revealed = client.post("/api/daily/session", json={"token": token}).get_json()["targets"]["left"]["revealed"]
    assert revealed["entry"] == "___ is a fixture."  # redacted prose
    assert row.left_source not in str(revealed).lower()


def test_future_and_pre_epoch_puzzles_are_not_served(setup):
    site, _, client = setup
    today_n = (TODAY - site.epoch).days + 1
    assert client.get(f"/api/puzzle/{today_n + 1}").status_code == 404
    assert client.get("/api/puzzle/0").status_code == 404


def test_names_lists_display_names(setup):
    _, _, client = setup
    names = client.get("/api/names").get_json()["names"]
    assert "Voltorb" in names and names == sorted(names)


def test_art_requires_an_earned_session(setup):
    _, _, client = setup
    client.get("/api/daily")
    assert client.get("/api/daily/art?target=left&kind=art&token=nobody").status_code == 403
    assert client.get("/api/daily/art?target=up&kind=art").status_code == 400


def test_source_plural_defaults_to_an_s():
    from pymanteau.site import Branding

    assert Branding(title="t", word_label="w", source_label="Pal").sources == "Pals"
    assert Branding(title="t", word_label="w", source_label="Pokémon", source_plural="Pokémon").sources == "Pokémon"


def test_wsgi_serves_the_site_named_in_the_environment(tmp_path, monkeypatch):
    import importlib
    import sys

    monkeypatch.setenv("PYMANTEAU_SITE", "tests.fixture_site:SITE")
    monkeypatch.setenv("PYMANTEAU_DB", str(tmp_path / "wsgi.sqlite3"))
    sys.modules.pop("pymanteau.wsgi", None)
    wsgi = importlib.import_module("pymanteau.wsgi")
    assert wsgi.app.test_client().get("/api/site").get_json()["title"] == "Fixturemanteau"
