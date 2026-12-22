# Themed frontend

Type: task

Pokémonteau's React app with every Pokémon-specific string and style moved behind `/api/site`: title, palette, logo text, hint labels, attribution and disclaimer footer. One build serves every site (ADR-0001).

## Done when

The same build plays palmanteau with Palworld branding and hint labels.

## Built

- `frontend/`: Pokémonteau's React 19 + Vite app with every Pokémon string and style behind `GET /api/site`. That covers title, tagline (`document.title`), `word_label`, `source_label` / `source_plural`, palette, attribution link, and disclaimer footer.
- The hint card renders from the site's hint schema. `text` and `list` hints are grouped by `section` in schema order, and `prose` and `image` hints get their own blocks. Rows the server withholds show "—", so the two cards stay aligned.
- Palette keys are CSS custom properties (`accent`, `accent-500/400/300`, `danger`, `mark`), applied to `:root` at load. index.css defaults are Pokémonteau's. Colours that were hard-coded to the Pokémon blue now `color-mix` the accent. The green/amber/grey feedback colours stay fixed on purpose.
- `Branding.source_plural` was added, because "Pokémon" doesn't take an s.
- The API base is same-origin `/api`. In dev, Vite proxies `/api` to `localhost:5000` (`PYMANTEAU_API` overrides).
- Dropped Pokémonteau's Google-Form feedback and Ko-fi links (they're its own) and the Poké Ball mark.
- Checked in a browser against a demo site (the fixture plus hints, a green palette, attribution and a disclaimer). Checks: hint purchase, wrong source guess penalty, source lock-in, word solve, archive navigation, no console errors. The palmanteau check itself happens in ticket 08.
