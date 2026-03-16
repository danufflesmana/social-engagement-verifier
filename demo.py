import asyncio
import asyncpg
import os
import random
from datetime import datetime, timezone
from dotenv import load_dotenv
load_dotenv()

async def main():
    conn = await asyncpg.connect(os.getenv("PG_DSN"))
    
    print("=== EVENT ENGAGEMENT PLATFORM DEMO ===\n")
    
    # Stats event
    stats = await conn.fetchrow("""
        SELECT
            COUNT(*) AS total_participants,
            COUNT(*) FILTER (WHERE s.status = 'verified') AS verified,
            COUNT(*) FILTER (WHERE s.status = 'pending') AS pending
        FROM event_platform.participants p
        LEFT JOIN event_platform.submissions s
            ON s.participant_id = p.id AND s.event_id = 1
        WHERE p.event_id = 1
    """)
    print(f"📊 Event Stats:")
    print(f"   Total Peserta : {stats['total_participants']}")
    print(f"   Verified      : {stats['verified']}")
    print(f"   Pending       : {stats['pending']}\n")

    # Simulasi verifikasi submission pending
    pending = await conn.fetch("""
        SELECT s.id, s.platform, s.post_url, p.full_name
        FROM event_platform.submissions s
        JOIN event_platform.participants p ON p.id = s.participant_id
        WHERE s.status = 'pending'
        LIMIT 3
    """)
    
    print(f"🔍 Verifikasi {len(pending)} submission pending:\n")
    for sub in pending:
        print(f"   [{sub['platform'].upper()}] {sub['full_name']}")
        print(f"   URL: {sub['post_url']}")
        await asyncio.sleep(0.5)
        
        # Update ke verified
        await conn.execute("""
            UPDATE event_platform.submissions SET
                status = 'verified',
                post_id = $1,
                post_author = $2,
                has_required_hashtag = true,
                has_required_mention = true,
                posted_after_start = true,
                is_from_registered_account = true,
                verified_at = NOW()
            WHERE id = $3
        """, sub['post_url'].split('/')[-1], 'saridewi', sub['id'])
        
        # Insert engagement snapshot
        now = datetime.now(timezone.utc)
        hour = now.replace(minute=0, second=0, microsecond=0)
        await conn.execute("""
            INSERT INTO event_platform.engagement_snapshots
                (submission_id, like_count, comment_count, share_count,
                 view_count, save_count, snapshot_at, snapshot_hour)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
            ON CONFLICT (submission_id, snapshot_hour) DO UPDATE SET
                like_count = EXCLUDED.like_count
        """,
            sub['id'],
            random.randint(50, 500),
            random.randint(10, 80),
            random.randint(5, 50),
            random.randint(500, 10000),
            random.randint(0, 30),
            now, hour
        )
        print(f"   ✅ VERIFIED\n")

    # Leaderboard
    leaders = await conn.fetch("""
        SELECT
            ROW_NUMBER() OVER (ORDER BY es.like_count + es.comment_count*3 + es.share_count*5 DESC) AS rank,
            p.full_name, s.platform,
            es.like_count, es.comment_count, es.share_count,
            (es.like_count + es.comment_count*3 + es.share_count*5) AS score
        FROM event_platform.submissions s
        JOIN event_platform.participants p ON p.id = s.participant_id
        JOIN LATERAL (
            SELECT * FROM event_platform.engagement_snapshots
            WHERE submission_id = s.id
            ORDER BY snapshot_at DESC LIMIT 1
        ) es ON TRUE
        WHERE s.event_id = 1 AND s.status = 'verified'
        ORDER BY score DESC
        LIMIT 5
    """)

    print("🏆 LEADERBOARD TOP 5:\n")
    for row in leaders:
        print(f"   #{row['rank']} {row['full_name']} [{row['platform'].upper()}]")
        print(f"      Likes: {row['like_count']} | Comments: {row['comment_count']} | Shares: {row['share_count']}")
        print(f"      Score: {row['score']}\n")

    await conn.close()

asyncio.run(main())
