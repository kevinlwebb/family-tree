"""Integration tests for the JSON REST API."""

from __future__ import annotations

from tests.conftest import make_test_image


def test_api_member_relationship_and_photo_lifecycle(client):
    # Create two members
    r1 = client.post(
        "/api/members",
        json={"first_name": "Grace", "last_name": "Hopper", "birth_date": "1906-12-09"},
    )
    assert r1.status_code == 201
    parent_id = r1.get_json()["id"]

    r2 = client.post(
        "/api/members",
        json={"first_name": "Sample", "last_name": "Descendant"},
    )
    assert r2.status_code == 201
    child_id = r2.get_json()["id"]

    # Link parent -> child
    rel_res = client.post(
        "/api/relationships",
        json={
            "from_member_id": parent_id,
            "to_member_id": child_id,
            "relationship_type": "parent",
        },
    )
    assert rel_res.status_code == 201
    rel_id = rel_res.get_json()["id"]

    # Tree endpoint includes both nodes and the edge
    tree_res = client.get("/api/tree")
    assert tree_res.status_code == 200
    tree = tree_res.get_json()
    assert tree["stats"]["member_count"] == 2
    assert tree["stats"]["relationship_count"] == 1

    # Upload photo via API
    photo_res = client.post(
        f"/api/members/{parent_id}/photos",
        data={
            "photo": (make_test_image(), "grace.png"),
            "caption": "Portrait",
            "is_portrait": "true",
        },
        content_type="multipart/form-data",
    )
    assert photo_res.status_code == 201
    photo_id = photo_res.get_json()["id"]

    # Member detail reflects portrait and children
    detail_res = client.get(f"/api/members/{parent_id}")
    assert detail_res.status_code == 200
    detail = detail_res.get_json()
    assert detail["portrait_url"] is not None
    assert len(detail["children"]) == 1

    # Patch member
    patch_res = client.patch(f"/api/members/{parent_id}", json={"birth_place": "New York City"})
    assert patch_res.status_code == 200
    assert patch_res.get_json()["birth_place"] == "New York City"

    # Delete photo, relationship, and members
    assert client.delete(f"/api/photos/{photo_id}").status_code == 204
    assert client.delete(f"/api/relationships/{rel_id}").status_code == 204
    assert client.delete(f"/api/members/{parent_id}").status_code == 204
    assert client.delete(f"/api/members/{child_id}").status_code == 204
