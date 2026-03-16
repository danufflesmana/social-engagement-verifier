import os
from dotenv import load_dotenv
load_dotenv()

import asyncpg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from temporalio.client import Client

app = FastAPI(title="Event Engagement Platform")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class RegisterRequest(BaseModel):
    event_id:           int
    full_name:          str
    email:              str
    twitter_username:   str = None
    instagram_username: str = None
    tiktok_username:    str = None
    facebook_username:  str = None

class SubmitPostRequest(BaseModel):
    event_id:       int
    participant_id: int
    platform:       str
    post_url:       str
    username:       str

async def get_db():
    return await asyncpg.connect(os.getenv("PG_DSN"))

@app.get("/")
async def root():
    return {"status": "ok", "app": "Event Engagement Platform"}

@app.post("/register")
async def register(req: RegisterRequest):
    conn = await get_db()
    try:
        row = await conn.fetchrow("""
            INSERT INTO event_platform.participants
                (event_id, full_name, email,
                 twitter_username, instagram_username,
                 tiktok_username, facebook_username)
            VALUES ($1,$2,$3,$4,$5,$6,$7)
            ON CONFLICT (event_id, email)
            DO UPDATE SET full_name = EXCLUDED.full_name
            RETURNING id, full_name, email, registered_at
        """, req.event_id, req.full_name, req.email,
            req.twitter_username, req.instagram_username,
            req.tiktok_username, req.facebook_username)
        return {"success": True, "participant": dict(row)}
    finally:
        await conn.close()

@app.post("/submit-post")
async def submit_post(req: SubmitPostRequest):
    conn = await get_db()
    try:
        event = await conn.fetchrow(
            "SELECT * FROM event_platform.events WHERE id = $1", req.event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event tidak ditemukan")
        row = await conn.fetchrow("""
            INSERT INTO event_platform.submissions
                (event_id, participant_id, platform, post_url, status)
            VALUES ($1,$2,$3,$4,'pending')
            ON CONFLICT (event_id, participant_id, platform)
            DO UPDATE SET post_url = EXCLUDED.post_url, status = 'pending'
            RETURNING id
        """, req.event_id, req.participant_id, req.platform, req.post_url)
        submission_id = row["id"]
        temporal = await Client.connect(os.getenv("TEMPORAL_HOST", "localhost:7233"))
        await temporal.start_workflow(
            "SubmissionVerificationWorkflow",
            {
                "submission_id":       submission_id,
                "platform":            req.platform,
                "post_url":            req.post_url,
                "registered_username": req.username,
                "required_hashtags":   list(event["required_hashtags"] or []),
                "required_mentions":   list(event["required_mentions"] or []),
                "post_start":          event["post_start"].isoformat(),
            },
            task_queue = "engagement-queue",
	    id = f"verify-{submission_id}-new",
        )
        return {"success": True, "submission_id": submission_id, "status": "pending"}
    finally:
        await conn.close()

@app.get("/submission/{submission_id}/status")
async def get_status(submission_id: int):
    conn = await get_db()
    try:
        row = await conn.fetchrow("""
            SELECT s.*, p.full_name, p.email
            FROM event_platform.submissions s
            JOIN event_platform.participants p ON p.id = s.participant_id
            WHERE s.id = $1
        """, submission_id)
        if not row:
            raise HTTPException(status_code=404, detail="Tidak ditemukan")
        return dict(row)
    finally:
        await conn.close()

@app.get("/leaderboard/{event_id}")
async def leaderboard(event_id: int, limit: int = 10):
    conn = await get_db()
    try:
        rows = await conn.fetch("""
            SELECT
                ROW_NUMBER() OVER (
                    ORDER BY es.like_count + es.comment_count*3 + es.share_count*5 DESC
                ) AS rank,
                p.full_name, s.platform, s.post_url,
                s.post_author AS social_username,
                es.like_count, es.comment_count, es.share_count, es.view_count,
                (es.like_count + es.comment_count*3 + es.share_count*5 + es.save_count*2) AS engagement_score,
                es.snapshot_at AS last_updated
            FROM event_platform.submissions s
            JOIN event_platform.participants p ON p.id = s.participant_id
            JOIN LATERAL (
                SELECT * FROM event_platform.engagement_snapshots
                WHERE submission_id = s.id
                ORDER BY snapshot_at DESC LIMIT 1
            ) es ON TRUE
            WHERE s.event_id = $1 AND s.status = 'verified'
            ORDER BY engagement_score DESC
            LIMIT $2
        """, event_id, limit)
        return {"event_id": event_id, "leaderboard": [dict(r) for r in rows]}
    finally:
        await conn.close()

@app.get("/event/{event_id}/stats")
async def stats(event_id: int):
    conn = await get_db()
    try:
        row = await conn.fetchrow("""
            SELECT
                COUNT(*)                                       AS total_participants,
                COUNT(*) FILTER (WHERE s.status = 'verified') AS verified,
                COUNT(*) FILTER (WHERE s.status = 'pending')  AS pending,
                COUNT(*) FILTER (WHERE s.status = 'rejected') AS rejected
            FROM event_platform.participants p
            LEFT JOIN event_platform.submissions s
                ON s.participant_id = p.id AND s.event_id = $1
            WHERE p.event_id = $1
        """, event_id)
        return dict(row)
    finally:
        await conn.close()
