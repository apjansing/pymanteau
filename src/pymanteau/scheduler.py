"""Schedule operations over a store (Pokémonteau issue #07 / ADR-0015, ADR-0020).

  - ``fill_forward``: fill every empty date from today to the end of next month.
    Today and the past are never rewritten; pinned overrides are kept.
  - ``ensure_scheduled``: a day's puzzle, picked on the spot if the fill never
    ran, so a missed cron can't take the site dark.
  - ``backfill_archive``: fill the epoch through yesterday, for a playable archive.
  - ``pin_override`` / ``reroll_after``: pin a pool candidate to a future date,
    then re-roll every non-pinned day after it so the cooldown sees the override.

"Today" is the UTC date, so the daily rolls over at 00:00 UTC.
"""
from __future__ import annotations

import logging
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Mapping, Optional

from pymanteau.puzzles.schedule import (
    ScheduleSettings,
    SeedProfile,
    last_of_next_month,
    select_for_dates,
)
from pymanteau.store import Daily, Store


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def fill_range(
    store: Store,
    start: date,
    end: date,
    *,
    settings: ScheduleSettings = ScheduleSettings(),
    profiles: Optional[Mapping[str, SeedProfile]] = None,
) -> dict:
    """Fill every empty date in ``[start, end]``; existing rows only anchor the
    cooldown and quotas. Returns a stats summary."""
    if end < start:
        return {"n_empty_dates": 0, "n_filled": 0, "skipped_dates": []}
    scheduled = {d.puzzle_date for d in store.schedule(start, end)}
    to_fill = [
        start + timedelta(days=i)
        for i in range((end - start).days + 1)
        if start + timedelta(days=i) not in scheduled
    ]
    candidates = store.candidates()
    usage: dict[str, list[date]] = {}
    for d in store.schedule(start - timedelta(days=settings.cooldown_days), end):
        for name in (d.left_source, d.right_source):
            usage.setdefault(name, []).append(d.puzzle_date)
    prior_depths = store.depths(start - timedelta(days=settings.lookback_days), end)

    selections = select_for_dates(
        to_fill, candidates, profiles, settings=settings,
        prior_usage=usage, prior_depths=prior_depths,
    )
    store.write_selections(selections)
    filled = {s.puzzle_date for s in selections}
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "n_empty_dates": len(to_fill),
        "n_filled": len(selections),
        "skipped_dates": [d.isoformat() for d in to_fill if d not in filled],
        "n_candidates": len(candidates),
        "depth_mix": dict(sorted(Counter(s.candidate.seam_depth for s in selections).items())),
        "n_depth_fallback": sum(s.depth_fallback for s in selections),
    }


def fill_forward(store: Store, *, today: Optional[date] = None, **kw) -> dict:
    """Fill from today through the end of next month. Idempotent."""
    today = today or utc_today()
    stats = fill_range(store, today, last_of_next_month(today), **kw)
    stats["today"] = today.isoformat()
    if stats["skipped_dates"]:
        logging.warning("fill_forward: %d date(s) unfilled: %s", len(stats["skipped_dates"]), stats["skipped_dates"])
    return stats


def buffer_days(store: Store, *, today: Optional[date] = None) -> int:
    """Consecutive days from today (inclusive) that already have a puzzle — the
    number an alarm should watch: the site goes dark when it reaches 0."""
    today = today or utc_today()
    scheduled = {d.puzzle_date for d in store.schedule(today, today + timedelta(days=366))}
    days = 0
    while today + timedelta(days=days) in scheduled:
        days += 1
    return days


def ensure_scheduled(store: Store, day: date, **kw) -> Optional[Daily]:
    """``day``'s puzzle, picking it now if the schedule has none. The pool holds
    every puzzle, so a missing day only means the fill didn't run; the first
    request pays a one-day fill. A concurrent request that wins the race makes
    our insert fail on the date key, and we read its row instead."""
    row = store.daily(day)
    if row is not None:
        return row
    logging.warning("no puzzle scheduled for %s; picking one now — is the fill running?", day)
    try:
        fill_range(store, day, day, **kw)
    except sqlite3.IntegrityError:
        pass
    return store.daily(day)


def backfill_archive(store: Store, epoch: date, *, today: Optional[date] = None, **kw) -> dict:
    """Fill the epoch through yesterday so past puzzles are playable."""
    today = today or utc_today()
    return fill_range(store, epoch, today - timedelta(days=1), **kw)


def reroll_after(store: Store, after: date, *, today: Optional[date] = None, **kw) -> dict:
    """Clear every non-pinned day after ``after`` (never today or earlier) and
    fill forward again."""
    today = today or utc_today()
    cleared = store.unschedule_after(max(after, today))
    stats = fill_forward(store, today=today, **kw)
    stats["n_cleared"] = cleared
    return stats


def pin_override(store: Store, on_date: date, pool_id: int, *, today: Optional[date] = None, **kw) -> dict:
    """Pin pool row ``pool_id`` to a future date, then re-roll the days after it
    so its sources feed the cooldown around it."""
    today = today or utc_today()
    if on_date <= today:
        raise ValueError(f"override date {on_date} must be in the future (> {today})")
    store.replace_with_pinned(on_date, pool_id)
    stats = reroll_after(store, on_date, today=today, **kw)
    stats["pinned"] = {"date": on_date.isoformat(), "pool_id": pool_id}
    return stats
