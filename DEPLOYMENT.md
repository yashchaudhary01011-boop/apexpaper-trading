# Cloud Hosting & Google Play Store Deployment Guide

## 1. Recommended Cloud Hosting (Render.com Blueprint — 1-Click)

Why Render / Railway / VPS?
FastAPI uses **persistent WebSockets (`/ws/stream`)**, which require an always-on container (not serverless functions).

1. Push this repository to GitHub (`.gitignore` excludes `.env`, `.db`, `node_modules`, `.venv`).
2. Go to **https://dashboard.render.com** → **New → Blueprint** and select your GitHub repo.
3. Render automatically reads `render.yaml` and provisions:
   - **PostgreSQL** (`apexpaper-db`)
   - **FastAPI Backend** (`https://apexpaper-backend.onrender.com` + `wss://apexpaper-backend.onrender.com/ws/stream`)
   - **Next.js Frontend** (`https://apexpaper-frontend.onrender.com`)
4. **Note on `DATABASE_URL`**: Render's `connectionString` starts with `postgresql://...`. In `backend/app/core/database.py` (or Render Env Vars), ensure `postgresql+asyncpg://...` is used if needed.

---

## 2. Converting to Google Play Store `.aab` (Android App Bundle)

Once hosted on `https://yourdomain.com`:

### Option A: Capacitor (Recommended for Native Feel)
```bash
cd frontend
npm install @capacitor/core @capacitor/cli @capacitor/android
npx cap init "ApexPaper" "com.apexpaper.simulator" --web-dir=out
# Point server.url in capacitor.config.ts to https://your-hosted-frontend-url
npx cap add android
npx cap open android
```
In Android Studio: **Build → Generate Signed Bundle / APK → Android App Bundle (`.aab`)**.

### Option B: PWABuilder / Bubblewrap (TWA)
1. Open **https://www.pwabuilder.com/** and enter your hosted `https://` URL.
2. `frontend/public/manifest.json` is already configured.
3. Download the Android `.aab` package and upload `assetlinks.json` to `/.well-known/assetlinks.json`.

---

## 3. Google Play Store Compliance Checklist (Already Built-In)
- **Privacy Policy URL**: Hosted at `https://your-frontend-url/privacy` (`frontend/src/app/privacy/page.tsx`).
- **In-App Account Deletion**: Built into **Portfolio → Delete Account** (`DELETE /api/auth/me`).
- **Clear Paper Trading Disclaimer**: Displayed on login screen, header (`SIMULATOR` badge), and `/privacy`.
- **Honest Feed Badges**: `LIVE`, `DELAYED`, `DERIVED`, `MARKET CLOSED`, `STALE`, `DISCONNECTED`.
