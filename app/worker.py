import logging
import time
from app.storage import transaction, one, execute
from app.ingestion import process
from app.config import settings

def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        job = None
        try:
            if settings.app_mode != "live":
                time.sleep(3)
                continue
            with transaction() as c:
                execute(c, """UPDATE jobs SET status='queued',updated_at=now()
                    WHERE status='running' AND updated_at < now()-interval '30 minutes'""")
                job = one(c, """UPDATE jobs SET status='running',attempts=attempts+1,updated_at=now()
                    WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY created_at
                    FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *""")
            if not job:
                time.sleep(2)
                continue
            process(job)
            with transaction() as c:
                execute(c, "UPDATE jobs SET status='ready',updated_at=now() WHERE id=:id", id=job["id"])
        except Exception as exc:
            logging.error("worker failure type=%s", type(exc).__name__)
            if job:
                with transaction() as c:
                    execute(c, "UPDATE jobs SET status='failed',error_code=:e,updated_at=now() WHERE id=:id",
                            e=type(exc).__name__,id=job["id"])
                    execute(c, "UPDATE videos SET status='failed' WHERE id=:id", id=job["video_id"])
            time.sleep(2)

if __name__ == "__main__":
    main()

