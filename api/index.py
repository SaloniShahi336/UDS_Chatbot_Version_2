"""Vercel entry point for the public demo.

Vercel runs this file as one serverless function and sends every request
here (see vercel.json). It reuses the app's own request handler, so the
demo behaves like `python app.py` on your machine.

The demo is read-only and runs on demo_survey.csv, a made-up dataset.
Keys come only from the Vercel project's environment variables.
"""

import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse

ROOT = Path(__file__).resolve().parents[1]
# Only /tmp is writable on Vercel; chats and settings live there and vanish on restart.
os.environ.setdefault("UDS_DATA_DIR", "/tmp/uds-data")
os.environ.setdefault("DEMO_MODE", "1")
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import Handler  # noqa: E402


def _original_path(raw: str) -> str:
    """vercel.json passes the visitor's path as ?__path=; put it back."""
    parsed = urlparse(raw)
    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    wanted = [value for key, value in pairs if key == "__path"]
    if not wanted:
        return raw
    rest = urlencode([(key, value) for key, value in pairs if key != "__path"])
    path = "/" + wanted[0].lstrip("/")
    return path + ("?" + rest if rest else "")


class handler(Handler):  # noqa: N801  (Vercel looks for this exact name)
    def parse_request(self) -> bool:
        ok = super().parse_request()
        if ok:
            self.path = _original_path(self.path)
        return ok
