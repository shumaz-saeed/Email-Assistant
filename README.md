# Agentic AI Executive Email Assistant

AI-powered email management system for executives. Uses LangGraph agents to intelligently triage emails, draft contextual responses, and manage calendar scheduling.

## Architecture

```
/backend   — FastAPI (Python 3.10+), SQLAlchemy, LangChain/LangGraph, ChromaDB
/frontend  — Next.js 14 (App Router), TypeScript, Tailwind CSS, Lucide React
```

## Prerequisites

- Python 3.10+
- Node.js 18+
- Google Cloud project with OAuth2 credentials (Gmail + Calendar APIs enabled)
- OpenAI API key

## Setup

### 1. Environment Variables

```bash
cp .env.example .env
# Fill in your credentials
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

The app will be available at `http://localhost:3000`.

## Google OAuth2 Setup

1. Create a project in [Google Cloud Console](https://console.cloud.google.com/)
2. Enable Gmail API and Google Calendar API
3. Configure OAuth consent screen
4. Create OAuth2 credentials (Web application)
5. Add `http://localhost:8000/api/auth/callback` as an authorized redirect URI
6. Add your `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` to `.env`

## API Scopes

- `gmail.readonly` — Read email messages and metadata
- `gmail.modify` — Create drafts and send emails
- `calendar` — Read and create calendar events

## Development

Backend runs on port 8000, frontend on port 3000. CORS is configured to allow cross-origin requests between the two.
