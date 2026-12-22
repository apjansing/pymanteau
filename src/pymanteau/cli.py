"""The ``pymanteau`` command line, for any site.

    pymanteau --site palmanteau.site:SITE generate [--prune] [--dry-run]
    pymanteau --site palmanteau.site:SITE fill [--today YYYY-MM-DD]
    pymanteau --site palmanteau.site:SITE runway
    pymanteau --site palmanteau.site:SITE pin YYYY-MM-DD POOL_ID
    pymanteau --site palmanteau.site:SITE review POOL_ID allowed|rejected [REASON]
    pymanteau --site palmanteau.site:SITE serve [--port 5000]

``--site`` defaults to ``$PYMANTEAU_SITE``.
"""
from __future__ import annotations

import argparse
import collections
import importlib
import json
import logging
import os
import sys
from datetime import date
from types import SimpleNamespace

from pymanteau.puzzles.pool import STRUCTURAL_REASONS, generate_pool, load_blocklist
from pymanteau.puzzles.runway import format_runway, runway
from pymanteau.scheduler import backfill_archive, buffer_days, fill_forward, pin_override, utc_today
from pymanteau.site import Site
from pymanteau.store import Store


def load_site(spec: str) -> Site:
    """Import ``module:attribute`` and return the ``Site`` it names."""
    module, _, attr = spec.partition(":")
    site = getattr(importlib.import_module(module), attr or "SITE")
    if not isinstance(site, Site):
        raise SystemExit(f"{spec} is not a pymanteau Site")
    return site


def generate(site: Site, *, prune: bool = False, dry_run: bool = False) -> dict:
    """Generate the site's pool and (unless ``dry_run``) upsert it into the store."""
    rows = generate_pool(
        site.entries,
        n_bands=site.settings.n_bands,
        blocklist=load_blocklist() + list(site.extra_blocklist),
    )
    stats = {
        "n_entries": len(site.entries),
        "n_rows": len(rows),
        "n_eligible": sum(r.pool_status == "eligible" for r in rows),
        "rejections": dict(collections.Counter(
            r.rejection_reason if r.rejection_reason in STRUCTURAL_REASONS else "content"
            for r in rows if r.pool_status == "rejected"
        )),
    }
    if not dry_run:
        store = Store(site.database)
        store.write_pool(rows)
        if prune:
            stats["n_pruned"] = store.prune_stale(rows)
    return stats


def fill(site: Site, *, today: date | None = None) -> dict:
    """Backfill the archive from the epoch, then fill forward to the horizon."""
    today = today or utc_today()
    store = Store(site.database)
    kw = {"settings": site.settings, "profiles": site.profiles}
    stats = {
        "archive": backfill_archive(store, site.epoch, today=today, **kw) if site.epoch < today else None,
        "forward": fill_forward(store, today=today, **kw),
    }
    stats["buffer_days"] = buffer_days(store, today=today)
    return stats


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="pymanteau")
    parser.add_argument("--site", default=os.getenv("PYMANTEAU_SITE"), help="module:attribute of a Site")
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="generate the pool and write it to the store")
    g.add_argument("--prune", action="store_true", help="drop rows this generation no longer produces")
    g.add_argument("--dry-run", action="store_true", help="report without writing")
    f = sub.add_parser("fill", help="backfill the archive and fill the schedule forward")
    f.add_argument("--today", type=date.fromisoformat)
    sub.add_parser("runway", help="puzzles and years per depth floor")
    p = sub.add_parser("pin", help="pin a pool candidate to a future date")
    p.add_argument("date", type=date.fromisoformat)
    p.add_argument("pool_id", type=int)
    r = sub.add_parser("review", help="record a human allowed/rejected decision")
    r.add_argument("pool_id", type=int)
    r.add_argument("status", choices=("allowed", "rejected"))
    r.add_argument("reason", nargs="?")
    s = sub.add_parser("serve", help="run the development server")
    s.add_argument("--port", type=int, default=5000)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.site:
        parser.error("--site (or $PYMANTEAU_SITE) is required")
    site = load_site(args.site)
    os.makedirs(os.path.dirname(os.path.abspath(site.database)), exist_ok=True)

    if args.command == "generate":
        out = generate(site, prune=args.prune, dry_run=args.dry_run)
    elif args.command == "fill":
        out = fill(site, today=args.today)
    elif args.command == "runway":
        print(format_runway(*runway(SimpleNamespace(**dict(r)) for r in Store(site.database).pool_rows())))
        return
    elif args.command == "pin":
        kw = {"settings": site.settings, "profiles": site.profiles}
        out = pin_override(Store(site.database), args.date, args.pool_id, **kw)
    elif args.command == "review":
        Store(site.database).review(args.pool_id, args.status, args.reason)
        out = {"pool_id": args.pool_id, "status": args.status}
    elif args.command == "serve":
        from pymanteau.web import create_app

        create_app(site).run(host="0.0.0.0", port=args.port, debug=True)
        return
    json.dump(out, sys.stdout, indent=1, default=str)
    print()


if __name__ == "__main__":
    main()
