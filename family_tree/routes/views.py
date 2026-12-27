"""Server-rendered HTML views for the Family Tree web interface."""

from __future__ import annotations

from datetime import date

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from sqlalchemy import or_, select

from ..extensions import db
from ..models import (
    RELATIONSHIP_PARENT,
    RELATIONSHIP_PARTNER,
    Member,
    Photo,
    Relationship,
)
from ..services.media_service import MediaValidationError, save_uploaded_image
from ..services.tree_service import (
    RelationshipError,
    add_relationship,
    delete_member_with_media,
    delete_photo_with_media,
    set_member_portrait,
)

views_bp = Blueprint("views", __name__)


def _parse_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    return date.fromisoformat(raw.strip())


def _parse_int(raw: str | None) -> int | None:
    if not raw or not raw.strip():
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


@views_bp.get("/")
def index():
    """Render the interactive family tree canvas."""
    member_count = db.session.query(Member).count()
    return render_template("index.html", member_count=member_count)


@views_bp.get("/members")
def list_members():
    """Render a searchable directory of all family members."""
    query = request.args.get("q", "").strip()
    stmt = select(Member)
    if query:
        like = f"%{query}%"
        stmt = stmt.where(
            or_(
                Member.first_name.ilike(like),
                Member.last_name.ilike(like),
                Member.maiden_name.ilike(like),
                Member.birth_place.ilike(like),
            )
        )
    members = db.session.scalars(stmt.order_by(Member.last_name, Member.first_name)).all()
    return render_template("members/list.html", members=members, query=query)


@views_bp.route("/members/new", methods=["GET", "POST"])
def create_member():
    """Create a new family member with optional portrait and initial relationship."""
    all_members = db.session.scalars(
        select(Member).order_by(Member.last_name, Member.first_name)
    ).all()

    preselect_parent_id = _parse_int(request.args.get("parent_id"))
    preselect_child_id = _parse_int(request.args.get("child_id"))
    preselect_partner_id = _parse_int(request.args.get("partner_id"))

    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        if not first_name or not last_name:
            flash("First name and last name are required.", "error")
            return render_template(
                "members/form.html",
                member=None,
                all_members=all_members,
                preselect_parent_id=preselect_parent_id,
                preselect_child_id=preselect_child_id,
                preselect_partner_id=preselect_partner_id,
            ), 400

        try:
            birth_date = _parse_date(request.form.get("birth_date"))
            death_date = _parse_date(request.form.get("death_date"))
        except ValueError:
            flash("Dates must use YYYY-MM-DD format.", "error")
            return render_template(
                "members/form.html",
                member=None,
                all_members=all_members,
            ), 400

        member = Member(
            first_name=first_name,
            last_name=last_name,
            maiden_name=request.form.get("maiden_name", "").strip() or None,
            birth_date=birth_date,
            death_date=death_date,
            birth_place=request.form.get("birth_place", "").strip() or None,
            bio=request.form.get("bio", "").strip() or None,
        )

        portrait_file = request.files.get("portrait")
        uploaded_filename: str | None = None
        if portrait_file and portrait_file.filename:
            try:
                uploaded_filename = save_uploaded_image(portrait_file)
                member.portrait_filename = uploaded_filename
            except MediaValidationError as exc:
                flash(str(exc), "error")
                return render_template(
                    "members/form.html",
                    member=None,
                    all_members=all_members,
                ), 400

        db.session.add(member)
        db.session.flush()

        if uploaded_filename:
            db.session.add(
                Photo(
                    member_id=member.id,
                    filename=uploaded_filename,
                    caption="Portrait",
                    is_portrait=True,
                )
            )
        db.session.commit()

        # Optional initial relationships selected in the creation form.
        parent_id = _parse_int(request.form.get("parent_id"))
        child_id = _parse_int(request.form.get("child_id"))
        partner_id = _parse_int(request.form.get("partner_id"))

        for rel_args in (
            (parent_id, member.id, RELATIONSHIP_PARENT) if parent_id else None,
            (member.id, child_id, RELATIONSHIP_PARENT) if child_id else None,
            (member.id, partner_id, RELATIONSHIP_PARTNER) if partner_id else None,
        ):
            if rel_args:
                try:
                    add_relationship(*rel_args)
                except RelationshipError as exc:
                    flash(f"Member created, but relationship skipped: {exc}", "warning")

        flash(f"Added {member.full_name} to the family tree.", "success")
        return redirect(url_for("views.member_detail", member_id=member.id))

    return render_template(
        "members/form.html",
        member=None,
        all_members=all_members,
        preselect_parent_id=preselect_parent_id,
        preselect_child_id=preselect_child_id,
        preselect_partner_id=preselect_partner_id,
    )


@views_bp.get("/members/<int:member_id>")
def member_detail(member_id: int):
    """Display a member's full profile, relationships, and photo gallery."""
    member = db.get_or_404(Member, member_id)
    other_members = db.session.scalars(
        select(Member)
        .where(Member.id != member.id)
        .order_by(Member.last_name, Member.first_name)
    ).all()

    parent_rels = [
        rel
        for rel in member.incoming_relationships
        if rel.relationship_type == RELATIONSHIP_PARENT
    ]
    child_rels = [
        rel
        for rel in member.outgoing_relationships
        if rel.relationship_type == RELATIONSHIP_PARENT
    ]
    partner_rels = [
        (rel, rel.to_member if rel.from_member_id == member.id else rel.from_member)
        for rel in (*member.outgoing_relationships, *member.incoming_relationships)
        if rel.relationship_type == RELATIONSHIP_PARTNER
    ]

    return render_template(
        "members/detail.html",
        member=member,
        other_members=other_members,
        parent_rels=parent_rels,
        child_rels=child_rels,
        partner_rels=partner_rels,
    )


@views_bp.route("/members/<int:member_id>/edit", methods=["GET", "POST"])
def edit_member(member_id: int):
    """Edit an existing family member's details and portrait."""
    member = db.get_or_404(Member, member_id)

    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        if not first_name or not last_name:
            flash("First name and last name are required.", "error")
            return render_template("members/form.html", member=member, all_members=[]), 400

        try:
            birth_date = _parse_date(request.form.get("birth_date"))
            death_date = _parse_date(request.form.get("death_date"))
        except ValueError:
            flash("Dates must use YYYY-MM-DD format.", "error")
            return render_template("members/form.html", member=member, all_members=[]), 400

        member.first_name = first_name
        member.last_name = last_name
        member.maiden_name = request.form.get("maiden_name", "").strip() or None
        member.birth_date = birth_date
        member.death_date = death_date
        member.birth_place = request.form.get("birth_place", "").strip() or None
        member.bio = request.form.get("bio", "").strip() or None

        portrait_file = request.files.get("portrait")
        if portrait_file and portrait_file.filename:
            try:
                filename = save_uploaded_image(portrait_file)
            except MediaValidationError as exc:
                flash(str(exc), "error")
                return render_template("members/form.html", member=member, all_members=[]), 400

            for existing in member.photos:
                existing.is_portrait = False
            photo = Photo(
                member_id=member.id,
                filename=filename,
                caption="Portrait",
                is_portrait=True,
            )
            db.session.add(photo)
            member.portrait_filename = filename

        db.session.commit()
        flash(f"Updated {member.full_name}.", "success")
        return redirect(url_for("views.member_detail", member_id=member.id))

    return render_template("members/form.html", member=member, all_members=[])


@views_bp.post("/members/<int:member_id>/delete")
def delete_member(member_id: int):
    """Delete a member and all associated relationships and uploaded photos."""
    member = db.get_or_404(Member, member_id)
    name = member.full_name
    delete_member_with_media(member)
    flash(f"Deleted {name} from the family tree.", "success")
    return redirect(url_for("views.list_members"))


@views_bp.post("/members/<int:member_id>/relationships")
def add_member_relationship(member_id: int):
    """Link an existing member as a parent, child, or partner."""
    member = db.get_or_404(Member, member_id)
    other_id = _parse_int(request.form.get("related_member_id"))
    role = request.form.get("role", "").strip()
    notes = request.form.get("notes", "").strip() or None

    if not other_id:
        flash("Please select a family member.", "error")
        return redirect(url_for("views.member_detail", member_id=member.id))

    try:
        if role == "parent":
            add_relationship(other_id, member.id, RELATIONSHIP_PARENT, notes=notes)
        elif role == "child":
            add_relationship(member.id, other_id, RELATIONSHIP_PARENT, notes=notes)
        elif role == "partner":
            add_relationship(member.id, other_id, RELATIONSHIP_PARTNER, notes=notes)
        else:
            raise RelationshipError("Please choose a valid relationship role.")
        flash("Relationship added.", "success")
    except RelationshipError as exc:
        flash(str(exc), "error")

    return redirect(url_for("views.member_detail", member_id=member.id))


@views_bp.post("/relationships/<int:relationship_id>/delete")
def delete_relationship(relationship_id: int):
    """Remove a relationship edge between two members."""
    rel = db.get_or_404(Relationship, relationship_id)
    redirect_member_id = _parse_int(request.form.get("redirect_member_id")) or rel.from_member_id
    db.session.delete(rel)
    db.session.commit()
    flash("Relationship removed.", "success")
    return redirect(url_for("views.member_detail", member_id=redirect_member_id))


@views_bp.post("/members/<int:member_id>/photos")
def upload_photo(member_id: int):
    """Upload a photo to a member's gallery."""
    member = db.get_or_404(Member, member_id)
    photo_file = request.files.get("photo")
    caption = request.form.get("caption", "").strip() or None
    make_portrait = request.form.get("is_portrait") == "on"

    try:
        taken_date = _parse_date(request.form.get("taken_date"))
    except ValueError:
        flash("Photo date must use YYYY-MM-DD format.", "error")
        return redirect(url_for("views.member_detail", member_id=member.id))

    try:
        filename = save_uploaded_image(photo_file)
    except MediaValidationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("views.member_detail", member_id=member.id))

    photo = Photo(
        member_id=member.id,
        filename=filename,
        caption=caption,
        taken_date=taken_date,
        is_portrait=False,
    )
    db.session.add(photo)
    db.session.flush()

    if make_portrait or not member.portrait_filename:
        set_member_portrait(member, photo)
    else:
        db.session.commit()

    flash("Photo uploaded.", "success")
    return redirect(url_for("views.member_detail", member_id=member.id))


@views_bp.post("/photos/<int:photo_id>/portrait")
def make_photo_portrait(photo_id: int):
    """Promote an existing gallery photo to the member's portrait."""
    photo = db.get_or_404(Photo, photo_id)
    set_member_portrait(photo.member, photo)
    flash("Portrait updated.", "success")
    return redirect(url_for("views.member_detail", member_id=photo.member_id))


@views_bp.post("/photos/<int:photo_id>/delete")
def delete_photo(photo_id: int):
    """Delete a gallery photo and its file from disk."""
    photo = db.get_or_404(Photo, photo_id)
    member_id = photo.member_id
    delete_photo_with_media(photo)
    flash("Photo deleted.", "success")
    return redirect(url_for("views.member_detail", member_id=member_id))


@views_bp.get("/uploads/<path:filename>")
def uploaded_file(filename: str):
    """Serve uploaded member images from the instance uploads folder."""
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)
