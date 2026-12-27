"""Custom Flask CLI commands for initializing and seeding the database."""

from __future__ import annotations

from datetime import date

import click
from flask import Flask

from .extensions import db
from .models import RELATIONSHIP_PARENT, RELATIONSHIP_PARTNER, Member
from .services.tree_service import add_relationship


def register_cli(app: Flask) -> None:
    """Attach database management commands to the Flask CLI."""

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create all database tables."""
        db.create_all()
        click.echo("Initialized the database.")

    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Drop and recreate all tables before seeding.")
    def seed_command(reset: bool) -> None:
        """Populate the database with a 3-generation sample family tree."""
        if reset:
            db.drop_all()
            db.create_all()

        if db.session.query(Member).count() > 0:
            click.echo("Database already has members. Pass --reset to overwrite with sample data.")
            return

        # Generation 1 (Grandparents)
        arthur = Member(
            first_name="Arthur",
            last_name="Vance",
            birth_date=date(1942, 4, 15),
            death_date=date(2019, 11, 3),
            birth_place="Portland, Oregon",
            bio="Retired civil engineer who loved woodworking and Pacific Northwest trails.",
        )
        eleanor = Member(
            first_name="Eleanor",
            last_name="Vance",
            maiden_name="Brooks",
            birth_date=date(1945, 9, 22),
            birth_place="Tacoma, Washington",
            bio="Botanist and avid gardener who documented every family gathering.",
        )

        # Generation 2 (Parents & Aunt/Uncle)
        david = Member(
            first_name="David",
            last_name="Vance",
            birth_date=date(1970, 6, 8),
            birth_place="Seattle, Washington",
            bio="Architect and amateur jazz pianist.",
        )
        maya = Member(
            first_name="Maya",
            last_name="Vance",
            maiden_name="Chen",
            birth_date=date(1972, 1, 19),
            birth_place="San Francisco, California",
            bio="Pediatrician and marathon runner.",
        )
        claire = Member(
            first_name="Claire",
            last_name="Vance",
            birth_date=date(1974, 11, 30),
            birth_place="Seattle, Washington",
            bio="Marine biologist living on the Oregon coast.",
        )
        sam = Member(
            first_name="Sam",
            last_name="Patel",
            birth_date=date(1973, 8, 12),
            birth_place="Austin, Texas",
            bio="Documentary filmmaker and coffee roaster.",
        )

        # Generation 3 (Children)
        leo = Member(
            first_name="Leo",
            last_name="Vance",
            birth_date=date(2000, 3, 14),
            birth_place="Seattle, Washington",
            bio="Software engineer building open-source tools.",
        )
        nora = Member(
            first_name="Nora",
            last_name="Vance",
            birth_date=date(2003, 7, 27),
            birth_place="Seattle, Washington",
            bio="Industrial design student and ceramicist.",
        )
        owen = Member(
            first_name="Owen",
            last_name="Patel-Vance",
            birth_date=date(2006, 5, 2),
            birth_place="Astoria, Oregon",
            bio="High school robotics captain and kayaker.",
        )

        members = [arthur, eleanor, david, maya, claire, sam, leo, nora, owen]
        db.session.add_all(members)
        db.session.commit()

        # Partner relationships
        add_relationship(arthur.id, eleanor.id, RELATIONSHIP_PARTNER, notes="Married 1967")
        add_relationship(david.id, maya.id, RELATIONSHIP_PARTNER, notes="Married 1997")
        add_relationship(claire.id, sam.id, RELATIONSHIP_PARTNER, notes="Married 2002")

        # Parent -> Child relationships
        for parent in (arthur, eleanor):
            add_relationship(parent.id, david.id, RELATIONSHIP_PARENT)
            add_relationship(parent.id, claire.id, RELATIONSHIP_PARENT)

        for parent in (david, maya):
            add_relationship(parent.id, leo.id, RELATIONSHIP_PARENT)
            add_relationship(parent.id, nora.id, RELATIONSHIP_PARENT)

        for parent in (claire, sam):
            add_relationship(parent.id, owen.id, RELATIONSHIP_PARENT)

        click.echo(f"Seeded {len(members)} sample family members and their relationships.")
