"""WSGI entry for production: ``gunicorn pymanteau.wsgi:app`` serves the site
named by ``$PYMANTEAU_SITE`` (``module:attribute``), plus the built frontend
when ``$FRONTEND_DIST`` is set."""
import os

from pymanteau.cli import load_site
from pymanteau.web import create_app

app = create_app(load_site(os.environ["PYMANTEAU_SITE"]))
