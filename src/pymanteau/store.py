"""SQLite storage for a site's pool, schedule and player sessions (ADR-0002).

The engine's core never touches storage; this module is the default place a site
keeps the little state it has. One file, stdlib ``sqlite3``, a short-lived
connection per operation (cheap, and safe across Flask's threads).

Tables:
  - ``pool``: every graded candidate, plus its serving flags. Natural key
    ``(left_source, right_source, phonemes)``.
  - ``daily``: one row per scheduled UTC date. Past rows are never rewritten.
  - ``session``: a player's economy state per puzzle date, keyed by an anonymous
    token.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable, Iterator, Optional

from pymanteau.puzzles.levers import Levers
from pymanteau.puzzles.pool import PoolRow
from pymanteau.puzzles.schedule import Candidate, DaySelection

SCHEMA = """
CREATE TABLE IF NOT EXISTS pool (
    id INTEGER PRIMARY KEY,
    left_source TEXT NOT NULL,
    right_source TEXT NOT NULL,
    splice_point TEXT NOT NULL,
    phonemes TEXT NOT NULL,
    canonical_spelling TEXT NOT NULL,
    seam_score REAL NOT NULL,
    obscurity REAL NOT NULL,
    cleverness REAL NOT NULL,
    reveal_economy_tightness REAL NOT NULL,
    overlap_length REAL NOT NULL,
    splice_type TEXT NOT NULL,
    avg_difficulty REAL,
    band INTEGER,
    pool_status TEXT NOT NULL CHECK (pool_status IN ('eligible', 'rejected', 'allowed')),
    rejection_reason TEXT,
    seam_depth INTEGER,
    contribution_balance REAL,
    human_status TEXT CHECK (human_status IN ('allowed', 'rejected')),
    served INTEGER NOT NULL DEFAULT 0,
    served_date TEXT,
    UNIQUE (left_source, right_source, phonemes)
);
CREATE INDEX IF NOT EXISTS ix_pool_spelling ON pool (canonical_spelling);
CREATE TABLE IF NOT EXISTS daily (
    puzzle_date TEXT PRIMARY KEY,
    pool_id INTEGER REFERENCES pool (id),
    left_source TEXT NOT NULL,
    right_source TEXT NOT NULL,
    splice_point TEXT NOT NULL,
    canonical_spelling TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS session (
    token TEXT NOT NULL,
    puzzle_date TEXT NOT NULL,
    state TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (token, puzzle_date)
);
"""

#: Pool columns a regeneration refreshes. ``served`` / ``served_date`` are never
#: touched, and a human review decision (``human_status``) overrides the grade.
_GRADED = (
    "splice_point", "canonical_spelling", "seam_score", "obscurity", "cleverness",
    "reveal_economy_tightness", "overlap_length", "splice_type", "avg_difficulty",
    "band", "pool_status", "rejection_reason", "seam_depth", "contribution_balance",
)
_POOL_COLUMNS = ("left_source", "right_source", "phonemes") + _GRADED

#: Statuses the selector may serve: auto-eligible, or a human-cleared false positive.
SERVABLE = ("eligible", "allowed")


@dataclass(frozen=True)
class Daily:
    """One scheduled day."""

    puzzle_date: date
    pool_id: Optional[int]
    left_source: str
    right_source: str
    splice_point: str
    canonical_spelling: str
    pinned: bool = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    """A site's SQLite database."""

    def __init__(self, path):
        self.path = str(path)
        db = sqlite3.connect(self.path, timeout=30)
        try:
            db.execute("PRAGMA journal_mode = WAL")  # readers don't block the writer
            db.executescript(SCHEMA)
        finally:
            db.close()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """A connection inside one transaction: committed on success, rolled back
        on error. ``BEGIN IMMEDIATE`` takes the write lock up front, which
        serializes concurrent schedule fills."""
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    # --- Pool -------------------------------------------------------------------

    def write_pool(self, rows: Iterable[PoolRow]) -> int:
        """Upsert rows on the natural key; refresh grading, keep serving flags and
        human review decisions. Returns the number of rows written."""
        cols = ", ".join(_POOL_COLUMNS)
        marks = ", ".join("?" for _ in _POOL_COLUMNS)
        sticky = {
            "pool_status": "COALESCE(pool.human_status, excluded.pool_status)",
            "rejection_reason": "CASE WHEN pool.human_status IS NULL THEN excluded.rejection_reason "
            "ELSE pool.rejection_reason END",
        }
        updates = ", ".join(f"{c} = {sticky.get(c, f'excluded.{c}')}" for c in _GRADED)
        sql = (
            f"INSERT INTO pool ({cols}) VALUES ({marks}) "
            f"ON CONFLICT (left_source, right_source, phonemes) DO UPDATE SET {updates}"
        )
        values = [tuple(getattr(r, c) for c in _POOL_COLUMNS) for r in rows]
        with self.connect() as db:
            db.executemany(sql, values)
        return len(values)

    def prune_stale(self, rows: Iterable[PoolRow]) -> int:
        """Delete pool rows this generation no longer produces, so the pool is
        "what's left + what's new". History is kept: a row that was served, is on
        the schedule, carries a human decision, or spells a scheduled word (the
        grader accepts every pair that spells it) survives."""
        fresh = {(r.left_source, r.right_source, r.phonemes) for r in rows}
        with self.connect() as db:
            scheduled_ids = {r[0] for r in db.execute("SELECT pool_id FROM daily WHERE pool_id IS NOT NULL")}
            scheduled_words = {r[0] for r in db.execute("SELECT canonical_spelling FROM daily")}
            stale = [
                (r["id"],)
                for r in db.execute(
                    "SELECT id, left_source, right_source, phonemes, served, human_status, canonical_spelling FROM pool"
                )
                if (r["left_source"], r["right_source"], r["phonemes"]) not in fresh
                and not r["served"]
                and r["human_status"] is None
                and r["id"] not in scheduled_ids
                and r["canonical_spelling"] not in scheduled_words
            ]
            db.executemany("DELETE FROM pool WHERE id = ?", stale)
        return len(stale)

    def review(self, pool_id: int, status: str, reason: Optional[str] = None) -> None:
        """A human review decision: ``allowed`` clears a false positive,
        ``rejected`` blocks a clean-but-undesirable blend. Both stick across
        regenerations (Pokémonteau ADR-0016)."""
        if status not in ("allowed", "rejected"):
            raise ValueError(f"review status must be 'allowed' or 'rejected', not {status!r}")
        with self.connect() as db:
            db.execute(
                "UPDATE pool SET human_status = ?, pool_status = ?, rejection_reason = ? WHERE id = ?",
                (status, status, reason if status == "rejected" else None, pool_id),
            )

    def pool_rows(self, statuses: Optional[Iterable[str]] = None) -> list[sqlite3.Row]:
        """Raw pool rows, optionally filtered by status."""
        with self.connect() as db:
            if statuses is None:
                return db.execute("SELECT * FROM pool ORDER BY id").fetchall()
            statuses = tuple(statuses)
            marks = ", ".join("?" for _ in statuses)
            return db.execute(
                f"SELECT * FROM pool WHERE pool_status IN ({marks}) ORDER BY id", statuses
            ).fetchall()

    def candidates(self) -> list[Candidate]:
        """Every servable pool row as a selection ``Candidate`` (served ones
        included: they still count in the seed population)."""
        return [
            Candidate(
                pool_id=r["id"],
                left_source=r["left_source"],
                right_source=r["right_source"],
                splice_point=r["splice_point"],
                canonical_spelling=r["canonical_spelling"],
                splice_type=r["splice_type"],
                band=r["band"],
                levers=Levers(
                    r["obscurity"], r["cleverness"], r["reveal_economy_tightness"], r["overlap_length"]
                ),
                served=bool(r["served"]),
                seam_depth=r["seam_depth"] or 1,
            )
            for r in self.pool_rows(SERVABLE)
            if r["band"] is not None
        ]

    def source_ids(self) -> list[str]:
        """Every entry that can be an answer: the distinct sources of servable rows."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT left_source FROM pool WHERE pool_status IN ('eligible', 'allowed') "
                "UNION SELECT right_source FROM pool WHERE pool_status IN ('eligible', 'allowed')"
            ).fetchall()
        return sorted(r[0] for r in rows)

    def pairs_spelling(self, spelling: str) -> list[tuple[str, str]]:
        """Every source pair in the pool whose blend spells ``spelling``."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT DISTINCT left_source, right_source FROM pool WHERE canonical_spelling = ?",
                (spelling,),
            ).fetchall()
        return [(r[0], r[1]) for r in rows]

    # --- Schedule -------------------------------------------------------------------

    def daily(self, d: date) -> Optional[Daily]:
        with self.connect() as db:
            r = db.execute("SELECT * FROM daily WHERE puzzle_date = ?", (d.isoformat(),)).fetchone()
        return _daily(r) if r else None

    def schedule(self, start: date, end: date) -> list[Daily]:
        """Scheduled days in ``[start, end]``, in date order."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM daily WHERE puzzle_date BETWEEN ? AND ? ORDER BY puzzle_date",
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return [_daily(r) for r in rows]

    def depths(self, start: date, end: date) -> dict[date, int]:
        """``date -> seam depth`` for scheduled days in range (what the quotas see)."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT d.puzzle_date, p.seam_depth FROM daily d JOIN pool p ON p.id = d.pool_id "
                "WHERE d.puzzle_date BETWEEN ? AND ?",
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return {date.fromisoformat(r[0]): r[1] for r in rows if r[1] is not None}

    def write_selections(self, selections: Iterable[DaySelection], *, pinned: bool = False) -> None:
        """Schedule each selection and mark its candidate served. Inserting a date
        that already has a row raises ``sqlite3.IntegrityError`` (past days are
        immutable; callers clear future rows first)."""
        with self.connect() as db:
            for s in selections:
                c = s.candidate
                db.execute(
                    "INSERT INTO daily (puzzle_date, pool_id, left_source, right_source, splice_point, "
                    "canonical_spelling, pinned) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (s.puzzle_date.isoformat(), c.pool_id, c.left_source, c.right_source,
                     c.splice_point, c.canonical_spelling, int(pinned)),
                )
                db.execute(
                    "UPDATE pool SET served = 1, served_date = ? WHERE id = ?",
                    (s.puzzle_date.isoformat(), c.pool_id),
                )

    def unschedule_after(self, after: date) -> int:
        """Delete every non-pinned row strictly after ``after`` and release its
        candidate. Returns how many dates were cleared."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT puzzle_date, pool_id FROM daily WHERE puzzle_date > ? AND pinned = 0",
                (after.isoformat(),),
            ).fetchall()
            db.executemany(
                "UPDATE pool SET served = 0, served_date = NULL WHERE id = ?",
                [(r["pool_id"],) for r in rows if r["pool_id"] is not None],
            )
            db.execute("DELETE FROM daily WHERE puzzle_date > ? AND pinned = 0", (after.isoformat(),))
        return len(rows)

    def replace_with_pinned(self, d: date, pool_id: int) -> None:
        """Put pool row ``pool_id`` on ``d`` as a pinned override, releasing any
        auto puzzle that held the date. Refuses to replace another pin."""
        with self.connect() as db:
            existing = db.execute("SELECT * FROM daily WHERE puzzle_date = ?", (d.isoformat(),)).fetchone()
            if existing is not None:
                if existing["pinned"]:
                    raise ValueError(f"{d} already has a pinned override")
                if existing["pool_id"] is not None:
                    db.execute(
                        "UPDATE pool SET served = 0, served_date = NULL WHERE id = ?", (existing["pool_id"],)
                    )
                db.execute("DELETE FROM daily WHERE puzzle_date = ?", (d.isoformat(),))
            row = db.execute("SELECT * FROM pool WHERE id = ?", (pool_id,)).fetchone()
            if row is None:
                raise ValueError(f"no pool candidate with id {pool_id}")
            db.execute(
                "INSERT INTO daily (puzzle_date, pool_id, left_source, right_source, splice_point, "
                "canonical_spelling, pinned) VALUES (?, ?, ?, ?, ?, ?, 1)",
                (d.isoformat(), pool_id, row["left_source"], row["right_source"],
                 row["splice_point"], row["canonical_spelling"]),
            )
            db.execute("UPDATE pool SET served = 1, served_date = ? WHERE id = ?", (d.isoformat(), pool_id))

    # --- Sessions ---------------------------------------------------------------------

    def load_session(self, token: str, d: date) -> Optional[dict]:
        with self.connect() as db:
            r = db.execute(
                "SELECT state FROM session WHERE token = ? AND puzzle_date = ?", (token, d.isoformat())
            ).fetchone()
        return json.loads(r[0]) if r else None

    def create_session(self, token: str, d: date, state: dict) -> dict:
        """Insert a session unless one exists (a concurrent request won); return
        whichever state is stored."""
        now = _now()
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO session (token, puzzle_date, state, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (token, d.isoformat(), json.dumps(state), now, now),
            )
            r = db.execute(
                "SELECT state FROM session WHERE token = ? AND puzzle_date = ?", (token, d.isoformat())
            ).fetchone()
        return json.loads(r[0])

    def save_session(self, token: str, d: date, state: dict) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE session SET state = ?, updated_at = ? WHERE token = ? AND puzzle_date = ?",
                (json.dumps(state), _now(), token, d.isoformat()),
            )


def _daily(r: sqlite3.Row) -> Daily:
    return Daily(
        puzzle_date=date.fromisoformat(r["puzzle_date"]),
        pool_id=r["pool_id"],
        left_source=r["left_source"],
        right_source=r["right_source"],
        splice_point=r["splice_point"],
        canonical_spelling=r["canonical_spelling"],
        pinned=bool(r["pinned"]),
    )
