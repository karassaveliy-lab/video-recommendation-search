import httpx
from app.config import RANK
from app.profiles import profile_for
from app.rank_client import rank_batch
from app.schemas import Filters
from app.storage import transaction, rows, hard_where
from app.vector_index import index

def recommend(req):
    warnings = []
    with transaction() as c:
        positive, negative, version, prefs, _ = profile_for(c,req.user_id,req.strategy)
        if req.strategy == "popular":
            negative = {}
        else:
            positive = dict(positive)
            if req.session_context.mood:
                positive["mood"] = {req.session_context.mood:1.0}
            if req.session_context.occasion:
                positive["occasion"] = {req.session_context.occasion:1.0}

        filters = Filters.model_validate({**req.filters.model_dump(),
            "excluded_tags":sorted(set(req.filters.excluded_tags + prefs.get("blocked_tags", [])))})
        where, params = hard_where(filters)
        ids = set()
        pool = RANK["candidate_limit"]
        for key in ("semantic","features"):
            if positive.get(key):
                try:
                    ids.update(i for i,_ in index.query(positive[key],key,filters,pool))
                except httpx.HTTPError:
                    warnings.append("vector_index_unavailable")
                    break

        # Both fallback pools use the same mandatory SQL filters.
        orders = ("v.published_at DESC,v.id",
                  "coalesce((v.stats->>'positive')::float,0) DESC,v.id")
        for order in orders:
            ids.update(r["id"] for r in rows(c,
                f"SELECT v.id FROM videos v WHERE {where} ORDER BY {order} LIMIT :n",**params,n=pool))
        if not ids:
            return {"profile_version":version,"strategy":req.strategy,"items":[],"warnings":warnings}
        videos = rows(c,f"SELECT v.* FROM videos v WHERE {where} AND v.id=ANY(:ids)",**params,ids=list(ids))
        history = rows(c, """SELECT video_id,
            greatest(count(*) FILTER (WHERE event_type='impression'),
                     count(*) FILTER (WHERE event_type='view_end')) AS n
            FROM events WHERE user_id=:u AND event_type IN ('impression','view_end')
            AND event_ts > now()-interval '7 days' GROUP BY video_id""",u=req.user_id)
        seen = {r["video_id"]:r["n"] for r in history}
    items = rank_batch(videos,positive,negative,seen,req.limit) if videos else []
    has_preferences = any(positive.get(k) for k in ("semantic","mood","genre","tags","occasion")) or positive.get("pace") is not None
    return {"profile_version":version,"strategy":req.strategy if has_preferences else "popular",
            "items":items,"warnings":warnings}

