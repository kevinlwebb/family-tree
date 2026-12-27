"""SQLAlchemy 2.x data models for family members, relationships, and photos."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db

RELATIONSHIP_PARENT = "parent"
RELATIONSHIP_PARTNER = "partner"
VALID_RELATIONSHIP_TYPES = (RELATIONSHIP_PARENT, RELATIONSHIP_PARTNER)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Member(db.Model):
    """Represents a single person in the family tree."""

    __tablename__ = "members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    maiden_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    death_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    birth_place: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    portrait_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    photos: Mapped[list[Photo]] = relationship(
        "Photo",
        back_populates="member",
        cascade="all, delete-orphan",
        order_by="Photo.uploaded_at.desc()",
    )

    outgoing_relationships: Mapped[list[Relationship]] = relationship(
        "Relationship",
        foreign_keys="Relationship.from_member_id",
        back_populates="from_member",
        cascade="all, delete-orphan",
    )

    incoming_relationships: Mapped[list[Relationship]] = relationship(
        "Relationship",
        foreign_keys="Relationship.to_member_id",
        back_populates="to_member",
        cascade="all, delete-orphan",
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def display_name(self) -> str:
        if self.maiden_name:
            return f"{self.first_name} {self.last_name} (née {self.maiden_name})"
        return self.full_name

    @property
    def initials(self) -> str:
        first = self.first_name[0].upper() if self.first_name else ""
        last = self.last_name[0].upper() if self.last_name else ""
        return f"{first}{last}" or "?"

    @property
    def lifespan(self) -> str:
        if self.birth_date and self.death_date:
            return f"{self.birth_date.year} – {self.death_date.year}"
        if self.birth_date:
            return f"b. {self.birth_date.year}"
        if self.death_date:
            return f"d. {self.death_date.year}"
        return ""

    @property
    def parents(self) -> list[Member]:
        return [
            rel.from_member
            for rel in self.incoming_relationships
            if rel.relationship_type == RELATIONSHIP_PARENT
        ]

    @property
    def children(self) -> list[Member]:
        return [
            rel.to_member
            for rel in self.outgoing_relationships
            if rel.relationship_type == RELATIONSHIP_PARENT
        ]

    @property
    def partners(self) -> list[Member]:
        result: list[Member] = []
        for rel in self.outgoing_relationships:
            if rel.relationship_type == RELATIONSHIP_PARTNER:
                result.append(rel.to_member)
        for rel in self.incoming_relationships:
            if rel.relationship_type == RELATIONSHIP_PARTNER:
                result.append(rel.from_member)
        return result

    @property
    def siblings(self) -> list[Member]:
        seen: dict[int, Member] = {}
        for parent in self.parents:
            for child in parent.children:
                if child.id != self.id:
                    seen[child.id] = child
        return list(seen.values())

    def to_dict(self, include_relations: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "maiden_name": self.maiden_name,
            "full_name": self.full_name,
            "display_name": self.display_name,
            "initials": self.initials,
            "birth_date": self.birth_date.isoformat() if self.birth_date else None,
            "death_date": self.death_date.isoformat() if self.death_date else None,
            "lifespan": self.lifespan,
            "birth_place": self.birth_place,
            "bio": self.bio,
            "portrait_url": (
                f"/uploads/{self.portrait_filename}" if self.portrait_filename else None
            ),
            "photo_count": len(self.photos),
        }
        if include_relations:
            data["parents"] = [
                {"id": m.id, "full_name": m.full_name, "lifespan": m.lifespan}
                for m in self.parents
            ]
            data["children"] = [
                {"id": m.id, "full_name": m.full_name, "lifespan": m.lifespan}
                for m in self.children
            ]
            data["partners"] = [
                {"id": m.id, "full_name": m.full_name, "lifespan": m.lifespan}
                for m in self.partners
            ]
            data["siblings"] = [
                {"id": m.id, "full_name": m.full_name, "lifespan": m.lifespan}
                for m in self.siblings
            ]
            data["photos"] = [p.to_dict() for p in self.photos]
        return data

    def __repr__(self) -> str:
        return f"<Member {self.id}: {self.full_name}>"


class Relationship(db.Model):
    """Directed or symmetric relationship edge between two family members.

    - ``relationship_type == 'parent'``: ``from_member`` is a parent of ``to_member``.
    - ``relationship_type == 'partner'``: ``from_member`` and ``to_member`` are spouses/partners
      (stored with ``from_member_id < to_member_id`` to prevent duplicates).
    """

    __tablename__ = "relationships"
    __table_args__ = (
        UniqueConstraint(
            "from_member_id",
            "to_member_id",
            "relationship_type",
            name="uq_relationship_edge",
        ),
        CheckConstraint("from_member_id != to_member_id", name="ck_no_self_relationship"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    from_member: Mapped[Member] = relationship(
        "Member", foreign_keys=[from_member_id], back_populates="outgoing_relationships"
    )
    to_member: Mapped[Member] = relationship(
        "Member", foreign_keys=[to_member_id], back_populates="incoming_relationships"
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "from_member_id": self.from_member_id,
            "to_member_id": self.to_member_id,
            "relationship_type": self.relationship_type,
            "notes": self.notes,
        }

    def __repr__(self) -> str:
        return (
            f"<Relationship {self.id}: {self.from_member_id} "
            f"--{self.relationship_type}--> {self.to_member_id}>"
        )


class Photo(db.Model):
    """Photo attached to a family member's gallery."""

    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    caption: Mapped[str | None] = mapped_column(String(300), nullable=True)
    taken_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_portrait: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    member: Mapped[Member] = relationship("Member", back_populates="photos")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "member_id": self.member_id,
            "filename": self.filename,
            "url": f"/uploads/{self.filename}",
            "caption": self.caption,
            "taken_date": self.taken_date.isoformat() if self.taken_date else None,
            "is_portrait": self.is_portrait,
            "uploaded_at": self.uploaded_at.isoformat(),
        }

    def __repr__(self) -> str:
        return f"<Photo {self.id} for Member {self.member_id}: {self.filename}>"
