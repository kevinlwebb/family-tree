"""Business logic for family relationships, cycle detection, and graph serialization."""

from __future__ import annotations

from collections import deque
from typing import Any

from sqlalchemy import select

from ..extensions import db
from ..models import (
    RELATIONSHIP_PARENT,
    RELATIONSHIP_PARTNER,
    VALID_RELATIONSHIP_TYPES,
    Member,
    Photo,
    Relationship,
)
from .media_service import delete_uploaded_image


class RelationshipError(ValueError):
    """Raised when a requested relationship violates family tree invariants."""


def _is_ancestor(candidate_ancestor_id: int, member_id: int) -> bool:
    """Return True if ``candidate_ancestor_id`` is an ancestor of ``member_id``."""
    visited: set[int] = set()
    queue: deque[int] = deque([member_id])

    while queue:
        current_id = queue.popleft()
        if current_id in visited:
            continue
        visited.add(current_id)

        parent_ids = db.session.scalars(
            select(Relationship.from_member_id).where(
                Relationship.to_member_id == current_id,
                Relationship.relationship_type == RELATIONSHIP_PARENT,
            )
        ).all()

        for parent_id in parent_ids:
            if parent_id == candidate_ancestor_id:
                return True
            if parent_id not in visited:
                queue.append(parent_id)

    return False


def add_relationship(
    from_member_id: int,
    to_member_id: int,
    relationship_type: str,
    notes: str | None = None,
) -> Relationship:
    """Create a validated relationship between two existing members."""
    if relationship_type not in VALID_RELATIONSHIP_TYPES:
        raise RelationshipError(
            f"Invalid relationship type '{relationship_type}'. "
            f"Expected one of: {', '.join(VALID_RELATIONSHIP_TYPES)}."
        )

    if from_member_id == to_member_id:
        raise RelationshipError("A member cannot be related to themselves.")

    from_member = db.session.get(Member, from_member_id)
    to_member = db.session.get(Member, to_member_id)
    if not from_member or not to_member:
        raise RelationshipError("Both members must exist before creating a relationship.")

    # Canonicalize symmetric partner edges to prevent reversed duplicates.
    if relationship_type == RELATIONSHIP_PARTNER and from_member_id > to_member_id:
        from_member_id, to_member_id = to_member_id, from_member_id

    existing = db.session.scalar(
        select(Relationship).where(
            Relationship.from_member_id == from_member_id,
            Relationship.to_member_id == to_member_id,
            Relationship.relationship_type == relationship_type,
        )
    )
    if existing:
        raise RelationshipError("This relationship already exists.")

    if relationship_type == RELATIONSHIP_PARENT:
        # Prevent ancestry cycles (e.g. A -> B -> A).
        if _is_ancestor(to_member_id, from_member_id):
            raise RelationshipError(
                "Cannot create parent relationship: this would create a circular ancestry."
            )

    rel = Relationship(
        from_member_id=from_member_id,
        to_member_id=to_member_id,
        relationship_type=relationship_type,
        notes=notes.strip() if notes else None,
    )
    db.session.add(rel)
    db.session.commit()
    return rel


def delete_member_with_media(member: Member) -> None:
    """Delete a member, cascade DB relations/photos, and remove files from disk."""
    filenames = {photo.filename for photo in member.photos}
    if member.portrait_filename:
        filenames.add(member.portrait_filename)

    db.session.delete(member)
    db.session.commit()

    for filename in filenames:
        delete_uploaded_image(filename)


def set_member_portrait(member: Member, photo: Photo) -> None:
    """Mark a gallery photo as the member's primary portrait."""
    for existing in member.photos:
        existing.is_portrait = existing.id == photo.id
    member.portrait_filename = photo.filename
    db.session.commit()


def delete_photo_with_media(photo: Photo) -> None:
    """Delete a photo record and its file on disk, updating member portrait if needed."""
    member = photo.member
    filename = photo.filename
    was_portrait = photo.is_portrait or member.portrait_filename == filename

    db.session.delete(photo)
    db.session.flush()

    if was_portrait:
        remaining = [p for p in member.photos if p.id != photo.id]
        if remaining:
            remaining[0].is_portrait = True
            member.portrait_filename = remaining[0].filename
        else:
            member.portrait_filename = None

    db.session.commit()
    delete_uploaded_image(filename)


def build_cytoscape_graph() -> dict[str, Any]:
    """Serialize all members and relationships into Cytoscape.js elements."""
    members = db.session.scalars(select(Member).order_by(Member.birth_date, Member.id)).all()
    relationships = db.session.scalars(select(Relationship)).all()

    nodes = [
        {
            "data": {
                "id": f"m{member.id}",
                "member_id": member.id,
                "label": member.full_name,
                "first_name": member.first_name,
                "last_name": member.last_name,
                "maiden_name": member.maiden_name,
                "lifespan": member.lifespan,
                "initials": member.initials,
                "birth_place": member.birth_place or "",
                "portrait_url": (
                    f"/uploads/{member.portrait_filename}"
                    if member.portrait_filename
                    else "/static/img/default-avatar.svg"
                ),
                "has_portrait": bool(member.portrait_filename),
            }
        }
        for member in members
    ]

    edges = [
        {
            "data": {
                "id": f"r{rel.id}",
                "relationship_id": rel.id,
                "source": f"m{rel.from_member_id}",
                "target": f"m{rel.to_member_id}",
                "relationship_type": rel.relationship_type,
                "notes": rel.notes or "",
            }
        }
        for rel in relationships
    ]

    return {
        "elements": {"nodes": nodes, "edges": edges},
        "stats": {
            "member_count": len(members),
            "relationship_count": len(relationships),
        },
    }
