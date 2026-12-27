"""Integration tests for server-rendered HTML views and photo uploads."""

from __future__ import annotations

import io
from pathlib import Path

from family_tree.extensions import db
from family_tree.models import Member, Photo
from tests.conftest import make_test_image


def test_index_and_seed_cli(client, runner):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Your family tree is empty" in res.data

    cli_result = runner.invoke(args=["seed"])
    assert cli_result.exit_code == 0
    assert "Seeded 9 sample family members" in cli_result.output

    res = client.get("/")
    assert res.status_code == 200
    assert b'id="cy"' in res.data


def test_create_edit_upload_photo_and_delete_member(app, client):
    # Create member with portrait
    res = client.post(
        "/members/new",
        data={
            "first_name": "Ada",
            "last_name": "Lovelace",
            "birth_date": "1815-12-10",
            "birth_place": "London",
            "bio": "Mathematician and writer.",
            "portrait": (make_test_image(), "ada.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Ada Lovelace" in res.data

    member = db.session.query(Member).filter_by(first_name="Ada").one()
    assert member.portrait_filename is not None
    portrait_path = Path(app.config["UPLOAD_FOLDER"]) / member.portrait_filename
    assert portrait_path.is_file()

    # Uploaded file is served
    img_res = client.get(f"/uploads/{member.portrait_filename}")
    assert img_res.status_code == 200

    # Edit member
    edit_res = client.post(
        f"/members/{member.id}/edit",
        data={
            "first_name": "Augusta Ada",
            "last_name": "King",
            "maiden_name": "Byron",
        },
        follow_redirects=True,
    )
    assert edit_res.status_code == 200
    assert b"Augusta Ada King" in edit_res.data

    # Upload an extra gallery photo
    photo_res = client.post(
        f"/members/{member.id}/photos",
        data={
            "photo": (make_test_image((20, 40, 80), "JPEG"), "gallery.jpg"),
            "caption": "Family portrait",
            "taken_date": "1840-05-01",
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert photo_res.status_code == 200
    assert b"Family portrait" in photo_res.data
    assert db.session.query(Photo).filter_by(member_id=member.id).count() == 2

    # Reject invalid image file
    bad_res = client.post(
        f"/members/{member.id}/photos",
        data={
            "photo": (io.BytesIO(b"not an image"), "fake.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert bad_res.status_code == 200
    assert b"not a valid image" in bad_res.data

    # Delete member cleans up DB records and files on disk
    del_res = client.post(f"/members/{member.id}/delete", follow_redirects=True)
    assert del_res.status_code == 200
    assert db.session.query(Member).count() == 0
    assert not portrait_path.exists()
