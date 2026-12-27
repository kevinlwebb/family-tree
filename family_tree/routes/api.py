"""JSON REST API for the interactive graph and external integrations."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request
from sqlalchemy import or_, select

from ..extensions import db
from ..models import Member, Photo, Relationship
from ..services.media_service import MediaValidationError, save_uploaded_image
from ..services.tree_service import (
    RelationshipError,
    add_relationship,
    build_cytoscape_graph,
    delete_member_with_media,
    delete_photo_with_media,
    set_member_portrait,
)

api_bp = Blueprint("api", __name__)


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


@api_bp.get("/tree")
def get_tree():
    """Return all nodes and edges formatted for Cytoscape.js."""
    return jsonify(build_cytoscape_graph())


@api_bp.get("/members")
def list_members():
    """List all family members, optionally filtered by query string ``q``."""
    q = request.args.get("q", "").strip()
    stmt = select(Member)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Member.first_name.ilike(like),
                Member.last_name.ilike(like),
                Member.maiden_name.ilike(like),
            )
        )
    members = db.session.scalars(stmt.order_by(Member.last_name, Member.first_name)).all()
    return jsonify({"members": [m.to_dict() for m in members]})


@api_bp.post("/members")
def create_member():
    """Create a new member from a JSON payload."""
    payload = request.get_json(silent=True) or {}
    first_name = (payload.get("first_name") or "").strip()
    last_name = (payload.get("last_name") or "").strip()
    if not first_name or not last_name:
        return jsonify({"error": "first_name and last_name are required."}), 400

    try:
        birth_date = _parse_iso_date(payload.get("birth_date"))
        death_date = _parse_iso_date(payload.get("death_date"))
    except ValueError:
        return jsonify({"error": "Dates must use ISO format (YYYY-MM-DD)."}), 400

    member = Member(
        first_name=first_name,
        last_name=last_name,
        maiden_name=(payload.get("maiden_name") or "").strip() or None,
        birth_date=birth_date,
        death_date=death_date,
        birth_place=(payload.get("birth_place") or "").strip() or None,
        bio=(payload.get("bio") or "").strip() or None,
    )
    db.session.add(member)
    db.session.commit()
    return jsonify(member.to_dict(include_relations=True)), 201


@api_bp.get("/members/<int:member_id>")
def get_member(member_id: int):
    """Return full details for a single member, including relatives and photos."""
    member = db.session.get(Member, member_id)
    if not member:
        return jsonify({"error": "Member not found."}), 404
    return jsonify(member.to_dict(include_relations=True))


@api_bp.patch("/members/<int:member_id>")
def update_member(member_id: int):
    """Partially update a member's attributes."""
    member = db.session.get(Member, member_id)
    if not member:
        return jsonify({"error": "Member not found."}), 404

    payload = request.get_json(silent=True) or {}

    if "first_name" in payload:
        first_name = (payload["first_name"] or "").strip()
        if not first_name:
            return jsonify({"error": "first_name cannot be empty."}), 400
        member.first_name = first_name

    if "last_name" in payload:
        last_name = (payload["last_name"] or "").strip()
        if not last_name:
            return jsonify({"error": "last_name cannot be empty."}), 400
        member.last_name = last_name

    for field in ("maiden_name", "birth_place", "bio"):
        if field in payload:
            setattr(member, field, (payload[field] or "").strip() or None)

    try:
        if "birth_date" in payload:
            member.birth_date = _parse_iso_date(payload["birth_date"])
        if "death_date" in payload:
            member.death_date = _parse_iso_date(payload["death_date"])
    except ValueError:
        return jsonify({"error": "Dates must use ISO format (YYYY-MM-DD)."}), 400

    db.session.commit()
    return jsonify(member.to_dict(include_relations=True))


@api_bp.delete("/members/<int:member_id>")
def delete_member(member_id: int):
    """Delete a member and clean up associated relationships and photos."""
    member = db.session.get(Member, member_id)
    if not member:
        return jsonify({"error": "Member not found."}), 404
    delete_member_with_media(member)
    return "", 204


@api_bp.post("/relationships")
def create_relationship():
    """Create a parent or partner relationship edge."""
    payload = request.get_json(silent=True) or {}
    from_id = payload.get("from_member_id")
    to_id = payload.get("to_member_id")
    rel_type = payload.get("relationship_type")
    notes = payload.get("notes")

    if not isinstance(from_id, int) or not isinstance(to_id, int) or not isinstance(rel_type, str):
        return (
            jsonify(
                {
                    "error": (
                        "from_member_id (int), to_member_id (int), and "
                        "relationship_type ('parent' or 'partner') are required."
                    )
                }
            ),
            400,
        )

    try:
        rel = add_relationship(from_id, to_id, rel_type, notes=notes)
    except RelationshipError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(rel.to_dict()), 201


@api_bp.delete("/relationships/<int:relationship_id>")
def delete_relationship(relationship_id: int):
    """Delete an existing relationship edge."""
    rel = db.session.get(Relationship, relationship_id)
    if not rel:
        return jsonify({"error": "Relationship not found."}), 404
    db.session.delete(rel)
    db.session.commit()
    return "", 204


@api_bp.post("/members/<int:member_id>/photos")
def upload_member_photo(member_id: int):
    """Upload a photo for a member via multipart/form-data."""
    member = db.session.get(Member, member_id)
    if not member:
        return jsonify({"error": "Member not found."}), 404

    photo_file = request.files.get("photo")
    caption = request.form.get("caption", "").strip() or None
    is_portrait = request.form.get("is_portrait", "").lower() in {"1", "true", "yes", "on"}

    try:
        taken_date = _parse_iso_date(request.form.get("taken_date"))
    except ValueError:
        return jsonify({"error": "taken_date must use ISO format (YYYY-MM-DD)."}), 400

    try:
        filename = save_uploaded_image(photo_file)
    except MediaValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    photo = Photo(
        member_id=member.id,
        filename=filename,
        caption=caption,
        taken_date=taken_date,
        is_portrait=False,
    )
    db.session.add(photo)
    db.session.flush()

    if is_portrait or not member.portrait_filename:
        set_member_portrait(member, photo)
    else:
        db.session.commit()

    return jsonify(photo.to_dict()), 201


@api_bp.delete("/photos/<int:photo_id>")
def delete_photo(photo_id: int):
    """Delete a photo record and its file on disk."""
    photo = db.session.get(Photo, photo_id)
    if not photo:
        return jsonify({"error": "Photo not found."}), 404
    delete_photo_with_media(photo)
    return "", 204
