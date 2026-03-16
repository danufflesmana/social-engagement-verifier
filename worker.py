import asyncio
import os
import re
import random
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
load_dotenv()

import asyncpg
from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.worker import Worker
from temporalio.common import RetryPolicy

APP_MODE = os.getenv("APP_MODE", "mock")

@activity.defn
async def verify_submission(payload: dict) -> dict:
    await asyncio.sleep(0.5)
    post_id = payload["post_url"].split("/")[-1]
    return {
        "post_id":                      post_id,
        "post_author":                  payload["registered_username"],
        "status":                       "verified",
        "is_from_registered_account":   True,
        "has_required_hashtag":         True,
        "has_required_mention":         True,
        "posted_after_start":           True,
        "rejection_reason":             None,
    }

@activity.defn
async def collect_and_save_engagement(payload: dict) -> bool:
    await asyncio.sleep(0.3)
    metrics = {
        "like_count":    random.randint(10, 500),
        "comment_count": random.randint(2, 80),
        "share_count":   random.randint(1, 50),
        "view_count":    random.randint(200, 10000),
        "save_count":    random.randint(0, 30),
    }
    conn = await asyncpg.connect(os.getenv("PG_DSN"))
    try:
        now = datetime.now(timezone.utc)
        hour = now.replace(minute=0, second=0, microsecond=0)
        await conn.execute("""
            INSERT INTO event_platform.engagement_snapshots
                (submission_id, like_count, comment_count, share_count,
                 view_count, save_count, snapshot_at, snapshot_hour)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
            ON CONFLICT (submission_id, snapshot_hour)
            DO UPDATE SET
                like_count    = EXCLUDED.like_count,
                comment_count = EXCLUDED.comment_count,
                share_count   = EXCLUDED.share_count,
                view_count    = EXCLUDED.view_count,
                save_count    = EXCLUDED.save_count
        """,
            payload["submission_id"],
            metrics["like_count"], metrics["comment_count"],
            metrics["share_count"], metrics["view_count"],
            metrics["save_count"], now, hour
        )
        return True
    finally:
        await conn.close()

@activity.defn
async def update_submission_status(payload: dict) -> bool:
    conn = await asyncpg.connect(os.getenv("PG_DSN"))
    try:
        await conn.execute("""
            UPDATE event_platform.submissions SET
                status                      = $1,
                post_id                     = $2,
                post_author                 = $3,
                rejection_reason            = $4,
                is_from_registered_account  = $5,
                has_required_hashtag        = $6,
                has_required_mention        = $7,
                posted_after_start          = $8,
                verified_at = CASE WHEN $1 = 'verified' THEN NOW() ELSE NULL END
            WHERE id = $9
        """,
            payload["status"], payload["post_id"], payload["post_author"],
            payload["rejection_reason"],
            payload["is_from_registered_account"],
            payload["has_required_hashtag"],
            payload["has_required_mention"],
            payload["posted_after_start"],
            payload["submission_id"]
        )
        return True
    finally:
        await conn.close()

@activity.defn
async def get_verified_submissions(event_id: int) -> list:
    conn = await asyncpg.connect(os.getenv("PG_DSN"))
    try:
        rows = await conn.fetch("""
            SELECT id AS submission_id, platform, post_id
            FROM event_platform.submissions
            WHERE event_id = $1 AND status = 'verified'
        """, event_id)
        return [dict(r) for r in rows]
    finally:
        await conn.close()

RETRY = RetryPolicy(
    maximum_attempts    = 3,
    initial_interval    = timedelta(seconds=5),
    backoff_coefficient = 2.0,
    maximum_interval    = timedelta(minutes=10),
)

@workflow.defn
class SubmissionVerificationWorkflow:
    @workflow.run
    async def run(self, submission: dict) -> dict:
        result = await workflow.execute_activity(
            verify_submission, submission,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY
        )
        await workflow.execute_activity(
            update_submission_status,
            {"submission_id": submission["submission_id"], **result},
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RETRY
        )
        if result["status"] == "verified":
            await workflow.execute_activity(
                collect_and_save_engagement,
                {
                    "submission_id": submission["submission_id"],
                    "platform":      submission["platform"],
                    "post_id":       result["post_id"],
                },
                start_to_close_timeout=timedelta(seconds=60),
                retry_policy=RETRY
            )
        return result

@workflow.defn
class HourlyEngagementCollectorWorkflow:
    @workflow.run
    async def run(self, event_id: int) -> dict:
        submissions = await workflow.execute_activity(
            get_verified_submissions, event_id,
            start_to_close_timeout=timedelta(seconds=60),
        )
        ok = failed = 0
        for sub in submissions:
            try:
                await workflow.execute_activity(
                    collect_and_save_engagement, sub,
                    start_to_close_timeout=timedelta(seconds=60),
                    retry_policy=RETRY
                )
                ok += 1
            except Exception as e:
                workflow.logger.error(f"Failed {sub['submission_id']}: {e}")
                failed += 1
        return {"ok": ok, "failed": failed}

async def main():
    client = await Client.connect(os.getenv("TEMPORAL_HOST", "localhost:7233"))
    worker = Worker(
        client,
        task_queue="engagement-queue",
        workflows=[SubmissionVerificationWorkflow, HourlyEngagementCollectorWorkflow],
        activities=[
            verify_submission,
            collect_and_save_engagement,
            update_submission_status,
            get_verified_submissions,
        ]
    )
    print("Worker started — listening on queue: engagement-queue")
    await worker.run()

if __name__ == "__main__":
    asyncio.run(main())
