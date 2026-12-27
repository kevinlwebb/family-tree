# Family Tree — Flask Application Template

A modern, zero-config **Flask** starter template for building an interactive family tree web application. Designed to be cloned or used directly as a GitHub Template repository.

![Interactive Family Tree](docs/screenshot.png)

## Features

- **Interactive Graph Visualization** — Powered by [Cytoscape.js](https://js.cytoscape.org/) + Dagre, supporting multi-parent DAGs, partner/spouse edges, Top-Down & Left-Right layouts, live member search, ancestor/descendant lineage highlighting, a slide-over detail drawer, and PNG export.
- **Full Member CRUD** — Create, search, view, edit, and delete family members with vital dates, maiden name, birthplace, biography, and relationships (parents, children, partners, and inferred siblings).
- **Safe Photo Uploads & Galleries** — Attach multiple photos per member, set a primary profile portrait, and delete photos. Uploads are validated with Pillow, auto-oriented, resized, EXIF-stripped, and stored under `instance/uploads/`.
- **Graph Integrity** — Prevents self-relationships, duplicate symmetric partner edges, and circular ancestry cycles.
- **Zero-Config Database** — Defaults to SQLite (`instance/family_tree.db`) with Flask-SQLAlchemy 2.x and Flask-Migrate (Alembic). Switch to PostgreSQL via `DATABASE_URL` with no code changes.
- **Open / No-Auth Starter** — Ready to run immediately without login friction; structured with Flask Blueprints so adding `Flask-Login` later is straightforward.
- **REST JSON API** — Full JSON endpoints under `/api` for the interactive graph or custom frontends.

## Quick Start

Requires **Python 3.10+**.

```bash
# 1. Clone your repository (or click "Use this template" on GitHub)
git clone https://github.com/kevinlwebb/family-tree.git
cd family-tree

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies (including pytest and ruff for development)
pip install -e ".[dev]"

# 4. (Optional) Seed a 3-generation sample family tree
flask --app wsgi:app seed

# 5. Start the development server
flask --app wsgi:app run --debug
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Project Structure

```text
family-tree/
├── family_tree/
│   ├── __init__.py            # Application factory (create_app)
│   ├── config.py              # Environment-based configuration classes
│   ├── extensions.py          # SQLAlchemy 2.x, Flask-Migrate, CSRFProtect
│   ├── models.py              # Member, Relationship, Photo ORM models
│   ├── cli.py                 # `flask init-db` and `flask seed` commands
│   ├── routes/
│   │   ├── views.py           # Server-rendered HTML views & upload serving
│   │   └── api.py             # JSON REST API (/api/tree, /api/members, ...)
│   ├── services/
│   │   ├── tree_service.py    # Graph serialization, cycle checks, media cleanup
│   │   └── media_service.py   # Pillow image validation, resizing, EXIF stripping
│   ├── templates/             # Jinja2 templates (tree view, directory, profile, forms)
│   └── static/
│       ├── css/main.css       # Themeable stylesheet using CSS custom properties
│       ├── js/tree.js         # Cytoscape.js interactive family tree
│       └── img/default-avatar.svg
├── tests/                     # Pytest suite (models, HTML views, JSON API)
├── .env.example               # Example environment configuration
├── pyproject.toml             # Packaging, dependencies, pytest & ruff config
└── wsgi.py                    # Production WSGI entrypoint
```

## Configuration

Copy `.env.example` to `.env` to customize settings:

| Variable | Default | Description |
| --- | --- | --- |
| `FLASK_CONFIG` | `development` | `development`, `testing`, or `production` |
| `SECRET_KEY` | dev fallback | Required random string in production |
| `DATABASE_URL` | `sqlite:///instance/family_tree.db` | SQLAlchemy URI (e.g., `postgresql+psycopg://...`) |
| `MAX_UPLOAD_MB` | `5` | Maximum uploaded image size in megabytes |

## CLI Commands

```bash
flask --app wsgi:app init-db         # Create database tables
flask --app wsgi:app seed            # Populate a 3-generation sample family
flask --app wsgi:app seed --reset    # Wipe and re-seed sample data
```

## JSON API Overview

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/tree` | Cytoscape.js nodes, edges, and stats |
| `GET` | `/api/members` | List members (supports `?q=` search) |
| `POST` | `/api/members` | Create a member |
| `GET` | `/api/members/<id>` | Member details with relatives & photo gallery |
| `PATCH` | `/api/members/<id>` | Update member fields |
| `DELETE` | `/api/members/<id>` | Delete member, relationships, and photos |
| `POST` | `/api/relationships` | Add a `parent` or `partner` relationship |
| `DELETE` | `/api/relationships/<id>` | Remove a relationship |
| `POST` | `/api/members/<id>/photos` | Upload a photo (`multipart/form-data`) |
| `DELETE` | `/api/photos/<id>` | Delete a photo |

## Customizing the Template

- **Re-theming:** Edit the CSS custom properties (`--accent`, `--partner`, `--bg`, etc.) at the top of `family_tree/static/css/main.css`.
- **Adding Authentication:** Add `Flask-Login` in `family_tree/extensions.py`, create an `auth` Blueprint under `family_tree/routes/`, and decorate write routes with `@login_required`.
- **Schema Migrations:** Run `flask --app wsgi:app db init`, `db migrate`, and `db upgrade` (Flask-Migrate / Alembic is pre-wired).
- **Production Deployment:** Install production extras (`pip install -e ".[prod]"`), set `FLASK_CONFIG=production`, `SECRET_KEY`, and `DATABASE_URL`, then run:
  ```bash
  gunicorn wsgi:app
  ```

## Running Tests & Linting

```bash
pytest
ruff check .
```

## License

MIT — see [LICENSE](LICENSE).
