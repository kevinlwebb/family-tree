"""Shared pytest fixtures for the Family Tree test suite."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from family_tree import create_app
from family_tree.extensions import db as _db


@pytest.fixture()
def app(tmp_path: Path):
    """Create a fresh Flask app with an isolated SQLite DB and upload folder."""
    db_path = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"

    app = create_app(
        "testing",
        test_config={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "UPLOAD_FOLDER": str(upload_dir),
        },
    )

    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture()
def runner(app):
    """Flask CLI test runner."""
    return app.test_cli_runner()


def make_test_image(color: tuple[int, int, int] = (45, 106, 79), fmt: str = "PNG") -> io.BytesIO:
    """Generate a valid in-memory image buffer for upload tests."""
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=color)
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf
