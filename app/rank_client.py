from datetime import datetime, timezone
import httpx
from app.config import settings, RANK
from app.storage import dump

def ranker_health():
    with httpx.Client(timeout=3) as client:
        response = client.get(settings.ranker_url.rstrip("/") + "/health")
        response.raise_for_status()

def rank_batch(videos, positive, negative, seen, limit, *, url=None, config=None, now=None):
    # Only the fields required for ranking cross the service boundary.
    candidates = [{"id":v["id"],"title":v["title"],"category":v["category"],
                   "service_id":v.get("service_id"),"published_at":v["published_at"].isoformat(),
                   "analysis":{"tags":v["analysis"].get("tags",[]),
                               "features":v["analysis"].get("features",{})},
                   "semantic":v["semantic"],"stats":v["stats"],"seen":seen.get(v["id"],0)}
                  for v in videos]
    payload = {"videos":candidates,"positive":positive,"negative":negative,
               "config":config or RANK,"limit":limit,"now":(now or datetime.now(timezone.utc)).isoformat()}
    with httpx.Client(timeout=15) as client:
        response = client.post((url or settings.ranker_url).rstrip("/") + "/rank",
                               content=dump(payload).encode("utf-8"),
                               headers={"Content-Type":"application/json"})
        response.raise_for_status()
        return response.json()["items"]

