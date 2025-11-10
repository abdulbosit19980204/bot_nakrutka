# Telegram Dashboard Frontend

Next.js + Tailwind CSS interface for the Telegram Control backend.

## Setup

```bash
cd dashboard_frontend
pnpm install # or npm install / yarn
cp env.example .env.local
pnpm dev
```

By default the app expects the Django API to run on `http://localhost:8000`.

## Features

- Fetches dashboard summary data via React Query
- Modern glassmorphism styling with Tailwind
- Ready for authenticated fetches (`withCredentials` enabled)
- Extend with additional routes/components under `src/app`

