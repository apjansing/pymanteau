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
