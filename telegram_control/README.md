# Telegram Control Dashboard

Modern Django + Celery backend for orchestrating Telegram export/invite operations across multiple accounts, with a React-ready API and built-in dashboard UI.

## Features

- Manage unlimited Telegram user accounts (api_id/api_hash/phone) and Telethon session files
- Configure source channels, target groups, and transfer jobs (export or invite)
- Celery-based task scheduling with Redis broker, ready for flood-wait handling and resumable jobs
- REST API documented via OpenAPI (`/api/docs/`)
- Real-time friendly dashboard (HTML/JS) plus endpoints designed for a React/Next.js frontend
- Modular architecture prepared for WebSocket updates (Channels)

## Getting Started

1. Create virtual environment & install dependencies:
   ```powershell
   cd telegram_control
   ..\dashboard_env\Scripts\Activate.ps1  # or python -m venv venv && venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `env.example` to `.env` and adjust values.
3. Run database migrations:
   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```
4. Start services:
   ```powershell
   # Terminal 1: Django dev server
   python manage.py runserver

   # Terminal 2: Celery worker
   celery -A telegram_control worker -l info

   # Terminal 3 (optional): Celery beat for scheduled resumes
   celery -A telegram_control beat -l info
   ```

## API Overview

- `POST /api/accounts/` – register Telegram account (api_id/hash/phone)
- `POST /api/transfers/sources/` – configure source channel
- `POST /api/transfers/targets/` – configure target channels
- `POST /api/transfers/jobs/` – create export/invite job (auto-queues Celery task)
- `POST /api/transfers/jobs/{id}/cancel/` – cancel job
- `POST /api/transfers/jobs/{id}/resume/` – resume waiting job
- `GET /api/transfers/jobs/{id}/results/` – fetch per-member invite logs

OpenAPI docs available at `/api/docs/`.

## Frontend Integration

- `dashboard/api/summary/` endpoint feeds the built-in dashboard
- REST endpoints return JSON suitable for React/Next.js clients
- WebSocket routing already scaffolded in `asgi.py`; extend with Channels routes when needed

## Project Structure

```
telegram_control/
├── accounts/    # Telegram account models & API
├── transfers/   # Channel/Job models, Celery tasks, APIs
├── dashboard/   # HTML views & summary API
├── telegram_control/  # Project settings, Celery config, routing
├── templates/   # Dashboard + auth templates
└── static/      # Dashboard styling & scripts
```

## Next Steps

- Implement actual Telethon export/invite logic inside `transfers/tasks.py`
- Add Channels routing for live updates (e.g. progress notifications)
- Build a dedicated React/Next.js frontend consuming the API
- Extend Celery beat schedule for automatic resume/retry windows

