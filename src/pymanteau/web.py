"""The HTTP API for a site, as a Flask app factory (``pymanteau[web]``).

    create_app(site)  # -> Flask app; gunicorn "mysite.wsgi:app"

Routes (all JSON under ``/api``):
  GET  /api/site                 branding + hint schema, for the frontend
  GET  /api/daily                today's puzzle shape (no answers)
  GET  /api/puzzle/<n>           archive puzzle #n (never a future one)
  GET  /api/puzzle/random        a random playable puzzle number
  POST /api/daily/session        create or fetch a session: {token?, n?}
  POST /api/daily/reveal         buy a reveal: {token, n?, target, type, key?}
  POST /api/daily/guess          guess the word: {token, n?, guess}
  POST /api/daily/guess/source   guess a source: {token, n?, guess, target}
  GET  /api/daily/art            a session-checked image: ?n&token&target&kind
  GET  /api/names                every answerable display name (autocomplete)
  GET  /api/health

When ``FRONTEND_DIST`` points at a built frontend, the same process serves it.
"""
from __future__ import annotations

import logging
import os
import random
import uuid
from datetime import date

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from pymanteau import economy
from pymanteau.puzzles.schedule import date_for_number, puzzle_number
from pymanteau.scheduler import ensure_scheduled, utc_today
from pymanteau.serving import (
    daily_payload,
    grade_source_guess,
    grade_word,
    hint_costs,
    offered_hints,
    score_letters,
    session_payload,
    source_of,
)
from pymanteau.store import Store

_MIMETYPES = {".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".svg": "image/svg+xml"}


def site_payload(site) -> dict:
    b = site.branding
    return {
        "slug": site.slug,
        "title": b.title,
        "word_label": b.word_label,
        "source_label": b.source_label,
        "source_plural": b.sources,
        "tagline": b.tagline,
        "palette": dict(b.palette),
        "attribution": {"text": b.attribution[0], "url": b.attribution[1]} if b.attribution else None,
        "disclaimer": b.disclaimer,
        "hints": [s.as_dict() for s in site.hints.schema] if site.hints else [],
    }


def create_app(site, store: Store | None = None, *, today=utc_today) -> Flask:
    """A Flask app serving ``site``. ``today`` is injectable for tests."""
    app = Flask(site.slug)
    store = store or Store(site.database)
    schedule_kw = {"settings": site.settings, "profiles": site.profiles}

    def resolve(n=None):
        """``(daily row or None, date, number)`` for puzzle ``n`` (today when
        ``None``), never past today. Today's row is picked on demand if the fill
        didn't run."""
        now = today()
        if n is None:
            target = now
        else:
            try:
                target = date_for_number(int(n), site.epoch)
            except (TypeError, ValueError):
                return None, None, None
            if target > now or target < site.epoch:
                return None, None, None
        row = store.daily(target)
        if row is None and target == now:
            try:
                row = ensure_scheduled(store, now, **schedule_kw)
            except Exception:
                logging.exception("on-demand pick for %s failed", now)
        return row, target, puzzle_number(target, site.epoch)

    def load_session(token, d: date):
        state = store.load_session(token, d) if token else None
        if state is None:
            token = token or uuid.uuid4().hex
            state = store.create_session(token, d, economy.PuzzleSession.new().to_dict())
        return economy.PuzzleSession.from_dict(state), token

    def respond(daily, d, number, session, token, **extra):
        store.save_session(token, d, session.to_dict())
        return jsonify({"token": token, "number": number, **extra, **session_payload(site, daily, session)})

    def body():
        return request.get_json(silent=True) or {}

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    @app.get("/api/site")
    def site_info():
        return jsonify(site_payload(site))

    def serve(n=None):
        daily, _, number = resolve(n)
        if daily is None:
            return jsonify({"error": "Puzzle not found"}), 404
        return jsonify({
            **daily_payload(site, daily),
            "number": number,
            "latest_number": puzzle_number(today(), site.epoch),
        })

    @app.get("/api/daily")
    def get_daily():
        return serve()

    @app.get("/api/puzzle/<int:n>")
    def get_puzzle(n):
        return serve(n)

    @app.get("/api/puzzle/random")
    def random_puzzle():
        return jsonify({"number": random.randint(1, max(1, puzzle_number(today(), site.epoch)))})

    @app.post("/api/daily/session")
    def daily_session():
        data = body()
        daily, d, number = resolve(data.get("n"))
        if daily is None:
            return jsonify({"error": "Puzzle not found"}), 404
        session, token = load_session(data.get("token"), d)
        return respond(daily, d, number, session, token)

    @app.post("/api/daily/reveal")
    def daily_reveal():
        data = body()
        daily, d, number = resolve(data.get("n"))
        if daily is None:
            return jsonify({"error": "Puzzle not found"}), 404
        target, kind, key = data.get("target"), data.get("type"), data.get("key")
        session, token = load_session(data.get("token"), d)
        try:
            if kind == "field":
                if target not in economy.SOURCE_TARGETS or key not in offered_hints(site, daily, target):
                    # Withheld (a giveaway), empty or unknown: never sold, even to
                    # a hand-crafted request.
                    return jsonify({"error": f"reveal {key!r} not available"}), 400
                session.buy_hint(target, key, hint_costs(site)[key])
            elif kind == "structural":
                session.buy_structural_reveal(key)
            elif kind == "answer":
                session.buy_answer_reveal(target)
            else:
                return jsonify({"error": f"unknown reveal type {kind!r}"}), 400
        except economy.SessionError as exc:
            return jsonify({"error": str(exc)}), 409
        return respond(daily, d, number, session, token)

    @app.post("/api/daily/guess")
    def guess_word():
        data = body()
        if data.get("guess") is None:
            return jsonify({"error": "Missing 'guess'"}), 400
        daily, d, number = resolve(data.get("n"))
        if daily is None:
            return jsonify({"error": "Puzzle not found"}), 404
        session, token = load_session(data.get("token"), d)
        correct = grade_word(data["guess"], daily.canonical_spelling)
        try:
            session.lock_in(economy.WORD_TARGET) if correct else session.wrong_guess(economy.WORD_TARGET)
        except economy.SessionError:
            pass  # target already closed
        return respond(
            daily, d, number, session, token,
            correct=correct, feedback=score_letters(data["guess"], daily.canonical_spelling),
        )

    @app.post("/api/daily/guess/source")
    def guess_source():
        data = body()
        if data.get("guess") is None:
            return jsonify({"error": "Missing 'guess'"}), 400
        daily, d, number = resolve(data.get("n"))
        if daily is None:
            return jsonify({"error": "Puzzle not found"}), 404
        session, token = load_session(data.get("token"), d)
        names = {i: e.name for i, e in site.entries.items()}
        matched = grade_source_guess(
            data["guess"], daily.left_source, daily.right_source,
            names=names, alternatives=store.pairs_spelling(daily.canonical_spelling),
        )
        try:
            if matched:
                session.lock_in(matched)
            elif data.get("target") in economy.SOURCE_TARGETS:
                session.wrong_guess(data["target"])
        except economy.SessionError:
            pass
        return respond(daily, d, number, session, token, matched=matched)

    @app.get("/api/daily/art")
    def daily_art():
        """A silhouette once bought, or artwork once that source is closed. Checked
        against the session every time; the URL never names the answer."""
        target, kind = request.args.get("target"), request.args.get("kind")
        if target not in economy.SOURCE_TARGETS or kind not in ("silhouette", "art") or not site.hints:
            abort(400)
        daily, d, _ = resolve(request.args.get("n"))
        if daily is None:
            abort(404)
        state = store.load_session(request.args.get("token") or "", d)
        if state is None:
            abort(403)
        ts = economy.PuzzleSession.from_dict(state).targets[target]
        if not (ts.closed if kind == "art" else kind in ts.revealed):
            abort(403)
        path = site.hints.image(source_of(daily, target), kind)
        if path is None:
            abort(404)
        resp = send_file(path, mimetype=_MIMETYPES.get(path.suffix, "application/octet-stream"), max_age=86400)
        resp.headers["Cache-Control"] = "private, max-age=86400"
        return resp

    @app.get("/api/names")
    def names():
        entries = site.entries
        return jsonify({"names": sorted(entries[i].name if i in entries else i for i in store.source_ids())})

    dist = os.getenv("FRONTEND_DIST")
    if dist and os.path.isdir(dist):

        @app.get("/", defaults={"path": ""})
        @app.get("/<path:path>")
        def spa(path):
            if path.startswith("api/"):
                abort(404)
            if path and os.path.isfile(os.path.join(dist, path)):
                return send_from_directory(dist, path)
            return send_from_directory(dist, "index.html")

    return app
