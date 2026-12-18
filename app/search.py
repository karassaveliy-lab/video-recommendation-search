import re
from app.config import settings, RANK
from app.storage import transaction, rows, hard_where
from app.vector_index import index
from app.ingestion import call_stage

def rrf(lex, dense, k=60):
    scores = {}
    for branch in (lex,dense):
        for rank,(vid,_) in enumerate(branch,1):
            scores[vid] = scores.get(vid,0)+1/(k+rank)
    return scores

def query_vector(query):
    if settings.app_mode == "demo":
        from app.demo_data import demo_query_vector
        return demo_query_vector(query)
    from app.providers.live import LiveProviders
    provider = LiveProviders()
    return call_stage("embedding",settings.embedding_model,["query",query.casefold().strip()],
                      lambda: provider.embed(query,query=True))

def search(req):
    where,params = hard_where(req.filters)
    n = RANK["candidate_limit"]
    lex, dense = [], []
    query = req.query.strip()
    tokens = re.findall(r"[\w-]+",query.casefold())
    with transaction() as c:
        if req.mode != "dense":
            found = rows(c,f"""WITH q AS (
                SELECT websearch_to_tsquery('russian',:q) || websearch_to_tsquery('simple',:q) AS ts)
                SELECT v.id,ts_rank_cd(v.search_document,q.ts) AS rank
                FROM videos v CROSS JOIN q WHERE {where}
                AND (v.search_document @@ q.ts OR v.exact_terms && CAST(:tokens AS text[]) OR v.normalized_name % :name)
                ORDER BY (v.exact_terms && CAST(:tokens AS text[])) DESC,
                ts_rank_cd(v.search_document,q.ts) DESC,similarity(v.normalized_name,:name) DESC,v.id LIMIT :n""",
                **params,q=query,tokens=tokens,name=query.casefold(),n=n)
            lex = [(r["id"],float(r["rank"])) for r in found]
    fallback = None
    if req.mode != "lexical":
        try:
            vector = query_vector(query)
            if vector:
                dense = index.query(vector,"semantic",req.filters,n)
            else:
                fallback = "No prepared demo embedding for this query"
        except Exception as exc:
            fallback = "Dense retrieval unavailable: " + type(exc).__name__
    if req.mode == "dense":
        scores = {vid:1/rank for rank,(vid,_) in enumerate(dense,1)}
    elif req.mode == "lexical":
        scores = {vid:1/rank for rank,(vid,_) in enumerate(lex,1)}
    else:
        scores = rrf(lex,dense,RANK["rrf_k"])
    if not scores:
        return {"items":[],"fallback":fallback}
    lr = {vid:i for i,(vid,_) in enumerate(lex,1)}
    dr = {vid:i for i,(vid,_) in enumerate(dense,1)}
    with transaction() as c:
        videos = rows(c,f"SELECT v.id,v.title,v.category,v.exact_terms,v.normalized_name FROM videos v WHERE {where} AND v.id=ANY(:ids)",
                      **params,ids=list(scores))
    result = []
    for v in videos:
        exact = bool(set(tokens) & set(v["exact_terms"])) or query.casefold() == v["normalized_name"]
        result.append({"video_id":v["id"],"title":v["title"],"category":v["category"],
                       "source_ranks":{"lexical":lr.get(v["id"]),"semantic":dr.get(v["id"])},
                       "exact_match":exact,"fusion_score":scores[v["id"]]})
    result.sort(key=lambda v:(-int(v["exact_match"]),-v["fusion_score"],v["video_id"]))
    return {"items":result[:req.limit],"fallback":fallback}

