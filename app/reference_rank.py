from datetime import datetime, timezone
from app.config import RANK
from app.embeddings import cosine

def overlap(weights, values):
    total = sum(weights.values()) if weights else 0
    return sum(weights.get(x,0) for x in set(values))/total if total else None

def score(video, positive, negative, seen, now=None):
    a = video["analysis"]
    f = a.get("features", {})
    sem = cosine(positive.get("semantic"), video.get("semantic"))
    mood = positive.get("mood")
    vm = f.get("mood")
    pace = positive.get("pace")
    age = max(0,((now or datetime.now(timezone.utc))-video["published_at"]).total_seconds()/86400)
    stats = video["stats"]
    components = {
        "semantic": (1+sem)/2 if sem is not None else None,
        "mood": max(0,1-.5*sum(abs(mood.get(k,0)-vm.get(k,0)) for k in set(mood)|set(vm))) if mood and vm else None,
        "genre": positive["genre"].get(f["genre"],0) if positive.get("genre") and f.get("genre") else None,
        "tags": overlap(positive.get("tags"), a.get("tags",[])+[video["category"]]),
        "pace": 1-abs(pace-f["pace"]) if pace is not None and f.get("pace") is not None else None,
        "occasion": overlap(positive.get("occasion"),f["occasion"]) if f.get("occasion") else None,
        "popularity": (stats.get("positive",0)+1)/(max(stats.get("impressions",0),stats.get("positive",0))+4) if stats else .25,
        "freshness": 2**(-age/30)
    }
    weights = RANK["weights"]
    denom = sum(weights[k] for k,v in components.items() if v is not None)
    base = sum(weights[k]*v for k,v in components.items() if v is not None)/denom if denom else 0
    neg = overlap(negative.get("tags"), a.get("tags",[])+[video["category"]]) or 0
    ns = cosine(negative.get("semantic"),video.get("semantic"))
    if ns is not None and negative.get("count",0) >= 2:
        neg = max(neg, max(0,ns))
    repeat = min(1,seen/3)
    final = max(0,min(1,base-RANK["negative_penalty"]*neg-RANK["repetition_penalty"]*repeat))
    components.update(base=base,negative_affinity=neg,repetition_penalty=repeat)
    return final, components


