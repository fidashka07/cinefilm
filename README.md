<div align="center">

# CINEFILM

**A social movie platform: discover films, keep a diary, rate and review, follow friends, and measure how closely your taste matches theirs.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-ready-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
[![CI](https://github.com/fidashka07/cinefilm/actions/workflows/ci.yml/badge.svg)](https://github.com/fidashka07/cinefilm/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-391%20passing-brightgreen)

</div>

---

## Links

- GitHub repository: https://github.com/fidashka07/cinefilm
Live application: https://cinefilm-c1ec.onrender.com
Video presentation: https://youtu.be/cDn_h3PB80g

| Segment | Timestamp |
|---|---|
| Introduction | 00:01 |
| PW#1–2 Repository | 01:09 |
| PW#2, PW#5 App and Docker | 03:53 |
| PW#3–4 Tests and blocked pull request | 05:27 |
| Design patterns | 07:41 |
| PW#4, 6, 7 Commit to production | 08:56 |
| PW#8 Failure and rollback | 12:57 |
| Wrap-up | 14:11 |

---

## Pipeline

```mermaid
flowchart LR
    A[Branch] --> B[Pull request] --> C[CI: pytest] --> D[Merge to main]
    D --> E[CD: image to GHCR]
    D --> F[Render auto-deploy]
    F --> G[UptimeRobot monitoring]
    G -->|failure| H[Rollback in Render]
```

---

## Features

| Area | What you can do |
|------|-----------------|
| **Discovery** | Browse movies by category, get a random pick, mood-based and "For You" recommendations |
| **Library** | Watchlist, ratings, reviews, a film diary, and a personal Top 5 |
| **Social** | Follow members, comment (with images and GIFs), like, and send direct messages |
| **Taste Match** | A 0 to 100 compatibility score between two members, built from genres, shared favourites and rating agreement |
| **Notifications** | In-app and email alerts for new followers and for watchlist release reminders |
| **Admin** | Dashboard with data views and badges |
| **Profiles** | Avatars, selectable themes and visual effects |

Movie data comes from the [TMDB API](https://www.themoviedb.org/documentation/api).

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Language / framework | Python 3.12, **Flask 3** (Blueprints, application factory) |
| Database / ORM | **SQLAlchemy 2** via Flask-SQLAlchemy, SQLite (dev) or **PostgreSQL** (prod) |
| Migrations | **Alembic** via Flask-Migrate |
| Authentication | **Flask-Login**, hashed passwords, token-based password reset |
| Forms and security | **Flask-WTF** (validation + CSRF), **Flask-Limiter** (rate limiting) |
| Frontend | Jinja2 templates, modular CSS, vanilla JavaScript |
| External services | TMDB (movies), Cloudinary (images), Brevo (email), GIPHY (GIFs) |
| Testing / quality | **pytest** + pytest-cov, **ruff** |
| DevOps | **Docker**, **GitHub Actions** CI (tests) and CD (image pushed to GHCR) |
| Server | Gunicorn |

---

## Architecture

The app is layered so each part has one job and depends only on the layer below it.

```mermaid
flowchart TD
    B[Browser] --> R[Routes / Blueprints<br/>HTTP, forms, templates]
    R --> S[Services<br/>business logic]
    S --> Repo[Repositories<br/>database queries]
    Repo --> M[(Models + DB)]
    S --> G[Gateways<br/>Storage and Email]
    G --> X1[Cloudinary / local disk]
    G --> X2[Brevo / console]
    S --> T[TMDB client]
```

```
src/
├── __init__.py          # Application Factory: create_app()
├── extensions.py        # db, migrate, login_manager, csrf, limiter
├── config.py            # all settings from environment variables
├── models/              # SQLAlchemy models
├── repositories/        # data access (MovieRepository)
├── services/            # business logic, plus storage/ and email gateways
├── routes/              # Flask Blueprints (auth, movies, profiles, ...)
├── templates/  static/  # Jinja2, CSS, JS
migrations/              # Alembic versions
scripts/                 # cron-style jobs: update movies, send notifications
tests/                   # 391 tests
```

---

## Design patterns

| # | Pattern | Where | Why it is here |
|---|---------|-------|----------------|
| 1 | **Strategy** | `src/services/storage/base.py`, `cloudinary_storage.py`, `local_storage.py` | Image storage is an interface with interchangeable implementations (Cloudinary in production, local disk in development, a fake in tests). |
| 2 | **Factory** | `get_storage()` in `src/services/storage/__init__.py`, `get_email_gateway()` in `email_service.py` | One function reads the config and decides which concrete object to build, so routes never choose a backend. |
| 3 | **Adapter** | `BrevoGateway` in `src/services/email_service.py` | Translates our own `EmailGateway` interface into Brevo's HTTP API. Changing email provider means writing one new adapter. |
| 4 | **Application Factory** | `create_app()` in `src/__init__.py` | Builds the Flask app from a config class, which lets tests create an isolated app with their own settings. |
| 5 | **Repository** | `src/repositories/movie_repository.py` | Keeps SQL and query details out of services and routes. |
| 6 | **Service Layer** | `src/services/*` | Business rules (Taste Match, notifications, random movie) live outside the HTTP layer and can be tested alone. |
| 7 | **Singleton (module-level)** | `src/extensions.py` | One shared `db`, `login_manager`, `csrf` and `limiter` instance, created once and bound to the app later with `init_app`. |
| 8 | **Blueprint / Modular design** | `src/routes/*` | Each feature owns its routes, registered on the app in one place. |
| 9 | **Template inheritance** | `base.html`, `auth/_layout.html` | Shared page structure with per-page blocks. |

**Dependency injection for tests.** The gateways can be replaced from configuration, so no test ever touches a real external service:

```python
app.config["MEDIA_STORAGE"] = FakeStorage()   # no Cloudinary needed
app.config["EMAIL_BACKEND"] = "console"       # emails are logged, not sent
```

---

## Getting started

### 1. Clone and install

```bash
git clone https://github.com/fidashka07/cinefilm.git
cd cinefilm
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

Edit `.env`. At minimum set `SECRET_KEY` and `TMDB_API_KEY`. Useful development switches:

| Variable | Values | Effect |
|----------|--------|--------|
| `STORAGE_BACKEND` | `cloudinary` (default), `local` | Where uploaded images are stored |
| `EMAIL_BACKEND` | `brevo` (default), `console` | Send real emails, or just log them |
| `DATABASE_URL` | SQLite or PostgreSQL URL | Defaults to `sqlite:///cinefilm.db` |

For a setup with no external accounts except TMDB: `STORAGE_BACKEND=local` and `EMAIL_BACKEND=console`.

### 3. Create the database and run

```bash
flask --app run db upgrade
python run.py            # http://localhost:5000
```

### Docker

```bash
docker build -t cinefilm .
docker run --rm -p 5000:5000 --env-file .env cinefilm sh -c "flask --app run db upgrade && python run.py"
docker run --rm cinefilm pytest    # run the tests inside Docker
```

---

## Testing and quality

```bash
pytest                       # run the whole suite
pytest --cov=src             # with coverage
```

The suite covers models, repositories, services, routes, authentication, notifications, messaging, Taste Match and the gateway patterns. External services are always faked.

## CI / CD

- **CI** (`.github/workflows/ci.yml`): installs dependencies and runs `pytest` on every push and pull request to `main`.
- **CD** (`.github/workflows/cd.yml`): on every push to `main`, builds the Docker image and publishes it to GitHub Container Registry.

## Scheduled jobs

| Script | Purpose |
|--------|---------|
| `scripts/update_movies.py` | Refresh movie data from TMDB |
| `scripts/send_notifications.py` | Deliver watchlist release alerts |

---

## Team and contributions

| Name | GitHub | Contribution |
|---|---|---|
| Fidan Mammadli | `fidashka07` | Project setup and Flask app (PW1, PW2); main features: profiles, recommendations, notifications, email, admin badges; database deployment setup; tests (PW3); first CI workflow (PW4) |
| Aziza Cafarova | `aziza078` | Branches and pull requests (PW1); design patterns, mobile layout, security fix (PW2); storage and email tests (PW3); CI update (PW4); Docker (PW5); CD to GHCR (PW6); Render deployment test (PW7) |
| Gulzar Mammadli | `gmammadli` | Branches and pull requests (PW1); route tests (PW3); CI workflow updates (PW4) |
| Nuray Rzali | `NurayRzali` | Branches and pull requests (PW1); CINEFILM Wrapped and CineTwin (PW2) with tests (PW3); Render deployment test (PW7); monitoring and rollback documentation (PW8); PW1–PW8 notes |
| Jansu Najafzade | `najafzadac` | Branches and pull requests (PW1); comments and likes, people search, direct messages, Taste Match, "Not interested" (PW2); tests for these features (PW3) |

## License

Educational project.
