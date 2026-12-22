"""SQLite store and schedule operations: regeneration keeps history and human
decisions, the schedule fills forward without rewriting the past, overrides pin
and re-roll, and sessions persist."""
from dataclasses import replace
from datetime import date, timedelta

import pytest

from pymanteau.puzzles.pool import PoolRow
from pymanteau.scheduler import (
    backfill_archive,
    buffer_days,
    ensure_scheduled,
    fill_forward,
    pin_override,
)
from pymanteau.store import Store

TODAY = date(2026, 12, 22)


def _row(i, depth=1, status="eligible", spelling=None):
    return PoolRow(
        left_source=f"l{i}", right_source=f"r{i}", splice_point="X", phonemes=f"P{i}",
        canonical_spelling=spelling or f"word{i}", seam_score=0.1, obscurity=i / 100,
        cleverness=0.5, reveal_economy_tightness=0.5, overlap_length=0.5,
        splice_type="standard", avg_difficulty=None, band=0, pool_status=status,
        rejection_reason=None if status == "eligible" else "unbalanced",
        seam_depth=depth, contribution_balance=0.5,
    )


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "site.sqlite3")
    s.write_pool([_row(i) for i in range(100)])
    return s


class TestPool:
    def test_regeneration_upserts_on_the_natural_key(self, store):
        rows = [replace(_row(i), seam_score=0.9) for i in range(100)]
        store.write_pool(rows)
        assert len(store.pool_rows()) == 100
        assert {r["seam_score"] for r in store.pool_rows()} == {0.9}

    def test_regeneration_keeps_serving_flags(self, store):
        fill_forward(store, today=TODAY)
        served = sum(r["served"] for r in store.pool_rows())
        store.write_pool([_row(i) for i in range(100)])
        assert sum(r["served"] for r in store.pool_rows()) == served > 0

    def test_human_decisions_survive_regeneration(self, store):
        store.write_pool([_row(100, status="rejected")])
        ids = {r["left_source"]: r["id"] for r in store.pool_rows()}
        store.review(ids["l100"], "allowed")
        store.review(ids["l1"], "rejected", "not fun")
        store.write_pool([_row(i) for i in range(100)] + [_row(100, status="rejected")])
        by = {r["left_source"]: r for r in store.pool_rows()}
        assert by["l100"]["pool_status"] == "allowed"
        assert (by["l1"]["pool_status"], by["l1"]["rejection_reason"]) == ("rejected", "not fun")

    def test_allowed_rows_are_servable(self, store):
        store.write_pool([_row(100, status="rejected")])
        assert "l100" not in {c.left_source for c in store.candidates()}
        store.review(next(r["id"] for r in store.pool_rows() if r["left_source"] == "l100"), "allowed")
        assert "l100" in {c.left_source for c in store.candidates()}

    def test_prune_drops_only_rows_without_history(self, store):
        fill_forward(store, today=TODAY)
        scheduled = {d.left_source for d in store.schedule(TODAY, TODAY + timedelta(days=60))}
        pruned = store.prune_stale([_row(0)])
        left = {r["left_source"] for r in store.pool_rows()}
        assert left == scheduled | {"l0"}
        assert pruned == 100 - len(left)

    def test_pairs_spelling_finds_every_pair(self, store):
        store.write_pool([_row(200, spelling="word1")])
        assert set(store.pairs_spelling("word1")) == {("l1", "r1"), ("l200", "r200")}


class TestSchedule:
    def test_fill_forward_reaches_the_end_of_next_month(self, store):
        stats = fill_forward(store, today=TODAY)
        assert stats["n_filled"] == (date(2027, 1, 31) - TODAY).days + 1
        assert buffer_days(store, today=TODAY) == stats["n_filled"]

    def test_fill_is_idempotent_and_never_reserves(self, store):
        fill_forward(store, today=TODAY)
        assert fill_forward(store, today=TODAY)["n_filled"] == 0
        ids = [d.pool_id for d in store.schedule(TODAY, date(2027, 1, 31))]
        assert len(ids) == len(set(ids))

    def test_ensure_scheduled_picks_a_missing_day(self, store):
        day = store.daily(TODAY) or ensure_scheduled(store, TODAY)
        assert day is not None and store.daily(TODAY) == day
        assert ensure_scheduled(store, TODAY) == day  # second call reads it

    def test_backfill_fills_the_archive_up_to_yesterday(self, store):
        epoch = TODAY - timedelta(days=10)
        assert backfill_archive(store, epoch, today=TODAY)["n_filled"] == 10
        assert store.daily(TODAY) is None

    def test_pin_override_pins_and_rerolls_the_tail(self, store):
        fill_forward(store, today=TODAY)
        target = TODAY + timedelta(days=5)
        before_today = store.daily(TODAY)
        pin_id = next(r["id"] for r in store.pool_rows() if not r["served"])
        pin_override(store, target, pin_id, today=TODAY)
        pinned = store.daily(target)
        assert (pinned.pool_id, pinned.pinned) == (pin_id, True)
        assert store.daily(TODAY) == before_today  # today untouched
        # The pinned sources are on cooldown for the days after it.
        for k in range(1, 5):
            d = store.daily(target + timedelta(days=k))
            assert pinned.left_source not in (d.left_source, d.right_source)
        assert buffer_days(store, today=TODAY) == (date(2027, 1, 31) - TODAY).days + 1

    def test_overrides_must_be_in_the_future(self, store):
        with pytest.raises(ValueError):
            pin_override(store, TODAY, 1, today=TODAY)

    def test_a_pin_cannot_replace_a_pin(self, store):
        target = TODAY + timedelta(days=3)
        pin_override(store, target, 1, today=TODAY)
        with pytest.raises(ValueError):
            pin_override(store, target, 2, today=TODAY)


class TestSessions:
    def test_create_load_save(self, store):
        assert store.load_session("tok", TODAY) is None
        assert store.create_session("tok", TODAY, {"score": 0}) == {"score": 0}
        assert store.create_session("tok", TODAY, {"score": 99}) == {"score": 0}  # first wins
        store.save_session("tok", TODAY, {"score": 50})
        assert store.load_session("tok", TODAY) == {"score": 50}
        assert store.load_session("tok", TODAY + timedelta(days=1)) is None
