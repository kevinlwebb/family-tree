"""Unit tests for SQLAlchemy models, relationships, and cycle validation."""

from __future__ import annotations

from datetime import date

import pytest

from family_tree.extensions import db
from family_tree.models import RELATIONSHIP_PARENT, RELATIONSHIP_PARTNER, Member
from family_tree.services.tree_service import (
    RelationshipError,
    add_relationship,
    build_cytoscape_graph,
)


def _create_member(first: str, last: str, **kwargs) -> Member:
    member = Member(first_name=first, last_name=last, **kwargs)
    db.session.add(member)
    db.session.commit()
    return member


def test_member_properties(app):
    member = _create_member(
        "Eleanor",
        "Vance",
        maiden_name="Brooks",
        birth_date=date(1945, 9, 22),
        death_date=date(2020, 1, 5),
    )
    assert member.full_name == "Eleanor Vance"
    assert member.display_name == "Eleanor Vance (née Brooks)"
    assert member.initials == "EV"
    assert member.lifespan == "1945 – 2020"


def test_parent_partner_and_sibling_relations(app):
    p1 = _create_member("Arthur", "Vance")
    p2 = _create_member("Eleanor", "Vance")
    c1 = _create_member("David", "Vance")
    c2 = _create_member("Claire", "Vance")

    add_relationship(p1.id, p2.id, RELATIONSHIP_PARTNER, notes="Married 1967")
    add_relationship(p1.id, c1.id, RELATIONSHIP_PARENT)
    add_relationship(p2.id, c1.id, RELATIONSHIP_PARENT)
    add_relationship(p1.id, c2.id, RELATIONSHIP_PARENT)

    assert p2 in p1.partners
    assert p1 in p2.partners
    assert set(c1.parents) == {p1, p2}
    assert c2 in c1.siblings
    assert c1 in c2.siblings


def test_partner_edge_is_canonicalized_against_duplicates(app):
    a = _create_member("Alex", "Kim")
    b = _create_member("Jordan", "Lee")

    add_relationship(a.id, b.id, RELATIONSHIP_PARTNER)
    with pytest.raises(RelationshipError, match="already exists"):
        add_relationship(b.id, a.id, RELATIONSHIP_PARTNER)


def test_prevents_self_relationship_and_ancestry_cycles(app):
    grandparent = _create_member("Grand", "Parent")
    parent = _create_member("Mid", "Parent")
    child = _create_member("Young", "Child")

    with pytest.raises(RelationshipError, match="themselves"):
        add_relationship(grandparent.id, grandparent.id, RELATIONSHIP_PARENT)

    add_relationship(grandparent.id, parent.id, RELATIONSHIP_PARENT)
    add_relationship(parent.id, child.id, RELATIONSHIP_PARENT)

    with pytest.raises(RelationshipError, match="circular ancestry"):
        add_relationship(child.id, grandparent.id, RELATIONSHIP_PARENT)


def test_build_cytoscape_graph(app):
    p = _create_member("Arthur", "Vance")
    c = _create_member("David", "Vance")
    add_relationship(p.id, c.id, RELATIONSHIP_PARENT)

    graph = build_cytoscape_graph()
    assert graph["stats"] == {"member_count": 2, "relationship_count": 1}
    assert len(graph["elements"]["nodes"]) == 2
    assert len(graph["elements"]["edges"]) == 1
    assert graph["elements"]["edges"][0]["data"]["relationship_type"] == RELATIONSHIP_PARENT
