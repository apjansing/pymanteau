# Storage-free core; SQLite by default

Pokémonteau stored its corpus in a graph database (OrientDB) as an experiment, then retired it (Pokémonteau ADR-0020): generating the pool from committed files reproduced the graph's output exactly. That raised the question of whether the engine needs a database at all.

**The core doesn't.** Pronunciation, splicing, grading, pool generation and day selection are functions of committed files and plain values. Selection needs to be *told* what was served and when; it never owns that history. The core takes and returns dataclasses and imports no database driver.

**A running site keeps a little state:**
- the schedule (one row per day, past rows immutable, pinned overrides);
- player sessions (server-side, so answers and unbought hints never reach the browser; Pokémonteau ADR-0013);
- the pool's serving flags and human review decisions.

**That state sits behind a small store, SQLite by default.** One file, no extra container, plenty for a fan site: the pool is thousands to ~200k rows and the schedule grows by 365 a year. Pokémonteau keeps its Postgres tables and adapts the same core functions to them.

**Rejected: a fully static site.** Pre-generating a year of puzzles as JSON would remove the server, but the answers and every hint would ship to the browser, which ends the hint economy.
