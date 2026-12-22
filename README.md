# pymanteau

An engine for daily name-blending puzzle sites. Give it a list of names (a **corpus**). It splices pairs of names together at a shared sound, grades every blend, and schedules one blend a day. Players then work out the blend and the two names it came from.

- **Pokémonteau** ([pokemonteau.com](https://pokemonteau.com)) blends Pokémon: Eevee + Vaporeon → *Evaporeon*.
- **palmanteau** blends Palworld's Pals: Foxparks + Sparkit → *Foxparkit*.

Vocabulary lives in [CONTEXT.md](CONTEXT.md); decisions in [docs/adr/](docs/adr/).

## Install

```sh
uv add "pymanteau @ git+https://github.com/apjansing/pymanteau"
# building a corpus's phoneme snapshot also needs g2p_en:
uv add "pymanteau[pronounce] @ git+https://github.com/apjansing/pymanteau"
```

## Develop

```sh
uv sync
uv run pytest
```

The frontend is one build for every site; it themes itself from `GET /api/site`.

```sh
pymanteau --site your_site:SITE serve        # API on :5000
cd frontend && npm install && npm run dev    # Vite proxies /api to :5000
```

In production, `npm run build`, point `FRONTEND_DIST` at `frontend/dist`, and run `gunicorn pymanteau.wsgi:app` with `PYMANTEAU_SITE` set; Flask serves the frontend same-origin.

## Status

Being extracted from Pokémonteau. The plan and tickets are in [.scratch/pymanteau/](.scratch/pymanteau/map.md).
