# 🎬 Remotion Studio & Scheduler Web Dashboard

A modern, fast web dashboard for planning, scheduling, and dispatching automated Remotion video renders to YouTube & Instagram.

---

## Features

- 🎯 **No More GitHub Issues or YAML editing**: Schedule or trigger video renders from a clean, modern web interface.
- 📱 **Format Selection**: Choose between Vertical Shorts (9:16) or Long-form landscape (16:9) with one click.
- ⏰ **Precise Scheduling**: Pick exact date & time slots without waiting for GitHub Actions' unpredictable cron delays.
- 🚀 **Instant Trigger ("Render Now")**: Bypass the schedule and dispatch renders immediately with custom privacy options.
- 📊 **Live Activity Feed**: Monitor real-time GitHub Actions workflow progress, duration, and direct run logs.
- ☁️ **Cloud-Deployable**: Deploy to Render.com or Railway in under 2 minutes, or run locally.

---

## 1. Run Locally

From the root directory:

```powershell
pip install -r dashboard/requirements.txt
python -m dashboard.app
```

Then open your browser at **[http://localhost:8000](http://localhost:8000)**.

The dashboard automatically reads credentials from `my-video-pipeline/.env` (`GITHUB_TOKEN` and `GITHUB_REPOSITORY`).

---

## 2. Deploy to the Cloud (Free on Render.com)

You can host this dashboard on Render's free tier so you can schedule videos from your phone or any computer:

1. Push your changes to GitHub.
2. Go to **[dashboard.render.com](https://dashboard.render.com)** and click **New +** > **Web Service**.
3. Connect your repository: `Krishna-656/remotion-render-engine`.
4. Configure:
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r dashboard/requirements.txt`
   - **Start Command**: `uvicorn dashboard.app:app --host 0.0.0.0 --port $PORT`
5. Add Environment Variables under **Environment**:
   - `GITHUB_TOKEN`: Your GitHub Personal Access Token (with Actions read/write permissions).
   - `GITHUB_REPOSITORY`: `Krishna-656/remotion-render-engine`
   - `WORKFLOW_FILE`: `render-video.yml`
   - `GITHUB_REF`: `main`
6. Click **Deploy Web Service**. Render gives you a public URL (e.g. `https://remotion-studio.onrender.com`).
