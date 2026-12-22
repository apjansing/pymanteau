# palmanteau, locally

Type: task (in apjansing/palmanteau)

- **Data:** a PalDB snapshot script (`PALDB_API_KEY`, `X-API-Key`), committed output, never called at serve time. 204 base Pals; the 84 variants are `is_variant`.
- **Pronunciation:** g2p snapshot plus a spot-checked lexicon for invented names.
- **Hints:** elements, work suitability, partner skill, genus, size, rarity, food, the Paldeck entry with the Pal's name redacted. Giveaway check by value uniqueness.
- **Settings:** depth floor 1; quotas sized to 205 depth-2 and 19 depth-3 seams; no difficulty bands to start.
- **Branding:** "palmanteau", a visible "Data from PalDB.gg" link, an unofficial-fan-project disclaimer; no "Palworld" or "Wordle" in the name.
- **Stack:** one backend container on SQLite; `docker compose up` generates the pool, fills the schedule and serves.

## Done when

`docker compose up` on a clean checkout serves a playable puzzle in a browser.

## Built

apjansing/palmanteau (private), `main`.

- **Data:** `scripts/snapshot_paldb.py` covers 288 Pals (204 base), from game build 4556025956. The g2p snapshot carries 63 hand corrections in `lexicon.json`, spot-checked against all 204 base names (*Fuack* rhymes with *quack*; *Hangyu*, *Daedream*, *Incineram*, …).
- **Hints:** element, size, body type, work suitability (kinds only), active (day/night), appetite, rarity, and the Paldeck entry with the name redacted.
  - The partner skill is left out: all 204 are unique, and many contain the Pal's name.
  - Work *levels* are left out because they made 162 of 204 combinations unique.
- **Supply:** 4,129 servable puzzles. By depth: d1 3,909, d2 201, d3 17, d4+ 2.
  - Settings: floor 1, one band, a depth-2 day weekly (~4 years), depth 3 every 8 weeks (~3 years), and the two depth-4+ seams 26 weeks apart.
- **Stack:** one container (`docker compose up`) runs `generate`, then `fill`, then `gunicorn pymanteau.wsgi:app`, on SQLite in a volume.
  - The frontend is pymanteau's, built from the pinned commit's tarball. A test keeps the Dockerfile pin equal to `pyproject.toml`'s.
  - Verified from a fresh clone: it builds, generates, fills 41 days and serves. A full day was played in the browser.
- **Engine changes this forced** (pymanteau#5): `pymanteau.wsgi` and `Branding.source_plural`.
- **Open question:** most depth-1 Pal blends read as two names glued together (`silvanceouffline`, `jetragoneptilius`). Pokémonteau's floor of 2 exists for the same reason. With floor 2, palmanteau has 220 puzzles (~7 months).
