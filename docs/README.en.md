# 3D Print Taximeter (Web)

A Django + Vue 3 application for 3D-print quoting, order management, material inventory, and business analytics.

Chinese README: [README.md](../README.md)

Current Web version: `WEB-V26.1`

## Tech stack

- Backend: Python 3.12+, Django 6.1.4, Django REST Framework, Django Admin + django-simpleui
- Frontend: Vue 3 + Vite 8 (pnpm 9+)
- Database: SQLite for development, MySQL 8.4+ for deployment

## Project layout

```text
src/backend/   Django apps, settings, templates and static files
src/frontend/  Vue 3 + Vite frontend
deploy/        Dockerfile, Compose files, nginx config and environment template
docs/          Deployment and project documentation
```

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r src/backend/requirements.txt
python src/backend/manage.py migrate
python src/backend/manage.py runserver
```

Build the frontend once before opening `/`:

```powershell
cd src/frontend
pnpm install
pnpm build
```

The development server runs at `http://127.0.0.1:8000/`; Django Admin is at `/admin/`.

- Default admin (development only): `admin` / `admin`. Change the password before deployment.
- Default seeded material: `PLA`, with colors `曜石黑` (obsidian black) and `象牙白` (ivory white).

## Tests

```powershell
python src/backend/manage.py check
cd src/backend
python manage.py test
cd ../frontend
pnpm build
```

## Deployment

See [DEPLOY_NAS.md](DEPLOY_NAS.md) for the fnOS NAS + Docker + MySQL deployment guide. Environment variables are documented in [README.md](../README.md), and the template is [deploy/.env.example](../deploy/.env.example).

> The default `admin / admin` account and SQLite database are intended for local development only.
