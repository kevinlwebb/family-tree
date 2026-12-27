"""WSGI entrypoint for running the application with Flask CLI or Gunicorn."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

from family_tree import create_app  # noqa: E402

app = create_app(os.getenv("FLASK_CONFIG"))

if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", False))
