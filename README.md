# Social Engagement Verifier

Event UGC Verification & Leaderboard Platform for social media campaigns.

## Overview
System to automatically verify participant posts and track engagement 
across Twitter/X, Instagram, TikTok, and Facebook for event management.

## Flow
```
User Register → Submit Post URL → Auto Verification → 
Hourly Engagement Collection → Real-time Leaderboard
```

## Tech Stack
- **Temporal** — Durable workflow orchestration
- **FastAPI** — REST API backend
- **PostgreSQL** — Data storage
- **ScrapeCreators API** — Unified social media data (4 platforms, 1 key)
- **Docker** — Infrastructure

## Verification Rules
- ✅ Post from registered account
- ✅ Required hashtag present
- ✅ Required mention present  
- ✅ Posted after event start date

## Engagement Score Formula
```
Score = Likes×1 + Comments×3 + Shares×5 + Saves×2
```

## Quick Start
```bash
# Start infrastructure
docker compose up -d

# Install dependencies
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env

# Run worker (via Docker for stability)
docker run -it --rm \
  --network engagement-platform_default \
  -v $(pwd):/app -w /app \
  python:3.11-slim bash -c \
  "pip install -r requirements.txt -q && python worker.py"

# Run API
uvicorn main:app --host 0.0.0.0 --port 8000
```

## API Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /register | Register event participant |
| POST | /submit-post | Submit social media post URL |
| GET | /submission/{id}/status | Check verification status |
| GET | /leaderboard/{event_id} | Get engagement leaderboard |
| GET | /event/{event_id}/stats | Get event statistics |

## Architecture
```
FastAPI → Temporal Workflow → ScrapeCreators API
                ↓
         PostgreSQL (engagement_db)
                ↓
         Leaderboard (real-time)
```
