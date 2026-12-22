# SQLite store and schedule operations

Type: task
Status: built 2026-12-22 (branch `store`)

A `Store` over SQLite (stdlib `sqlite3`) holding the pool, the schedule and player sessions. Operations from Pokémonteau's `scheduler.py`: `fill_forward` to the end of next month, `ensure_scheduled` on first request, `pin_override` with tail re-roll, archive backfill. Regeneration upserts on the natural key and keeps served rows and human decisions.

## Done when

A pool written to SQLite fills a month, survives a regeneration, and refuses to rewrite past days.

## Built

- `pymanteau.store.Store` (stdlib `sqlite3`, WAL, one transaction per operation) and `pymanteau.scheduler` (`fill_forward`, `ensure_scheduled`, `backfill_archive`, `pin_override`, `reroll_after`, `buffer_days`). `reroll_after` never clears today or earlier.
- `pymanteau.site.Site` and the `pymanteau --site module:SITE generate|fill|runway|pin|review|serve` command line.

## Two Pokémonteau bugs found while porting

1. **`allowed` rows are never served.** ADR-0016 and the glossary say the selector serves `eligible` + `allowed`, but `scheduler.load_eligible_candidates` filters `pool_status == "eligible"`. pymanteau serves both.
2. **A human `rejected` doesn't survive regeneration.** `pipeline.write_pool` protects only `allowed`; a hand-rejected row that grades eligible flips back. pymanteau records review decisions in a `human_status` column that overrides the grade.

Both are left alone in Pokémonteau until it adopts the store.
