# SQLite store and schedule operations

Type: task

A `Store` over SQLite (stdlib `sqlite3`) holding the pool, the schedule and player sessions. Operations from Pokémonteau's `scheduler.py`: `fill_forward` to the end of next month, `ensure_scheduled` on first request, `pin_override` with tail re-roll, archive backfill. Regeneration upserts on the natural key and keeps served rows and human decisions.

## Done when

A pool written to SQLite fills a month, survives a regeneration, and refuses to rewrite past days.
