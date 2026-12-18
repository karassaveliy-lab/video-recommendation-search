from datetime import datetime, timezone, timedelta
from collections import defaultdict
import numpy as np
from app.config import RANK
from app.storage import transaction, execute, one, rows, dump
from app.embeddings import unit

WEIGHTS = {"impression":0,"like":2,"save":3,"share":3,"follow":3,"service_click":3,
           "comment":0.5,"not_interested":-4,"unlike":0,"unsave":0}

def event_weight(event):
    if event["event_type"] != "view_end":
        return WEIGHTS.get(event["event_type"], 0)
    p = event["properties"]
    ratio = p["active_watch_ms"] / p["duration_ms"]
    if p["active_watch_ms"] < 2000 and ratio < .15:
        return -.5
    return 1.5 if ratio >= .8 else ratio

def aggregate(items):
    blocks = defaultdict(lambda: defaultdict(float))
    sums = {}
    totals = defaultdict(float)
    pace_sum = pace_weight = 0.0
    count = 0
    for v, w in items:
        if w <= 0:
            continue
        count += 1
        a = v["analysis"]
        f = a.get("features", {})
        for tag in set(a.get("tags", []) + [v["category"]]):
            blocks["tags"][tag] += w
        if f.get("genre"):
            blocks["genre"][f["genre"]] += w
        for k, val in (f.get("mood") or {}).items():
            blocks["mood"][k] += w*val
        for k in f.get("occasion", []):
            if k != "unknown":
                blocks["occasion"][k] += w
        if f.get("pace") is not None:
            pace_sum += w*f["pace"]
            pace_weight += w
        for key in ("semantic","features"):
            if v.get(key):
                arr = np.asarray(v[key], dtype=float)
                sums[key] = sums.get(key, np.zeros_like(arr)) + w*arr
                totals[key] += w
    result = {}
    for key, vals in blocks.items():
        total = sum(vals.values())
        result[key] = dict(sorted(((k,v/total) for k,v in vals.items()), key=lambda x:(-x[1],x[0]))[:30]) if total else {}
    if pace_weight:
        result["pace"] = pace_sum / pace_weight
    for key, arr in sums.items():
        if np.linalg.norm(arr) > 0:
            result[key] = unit(arr)
    result["count"] = count
    return result

def rebuild(c, user_id):
    events = rows(c, """SELECT e.*,v.analysis,v.category,v.semantic,v.features FROM events e
        JOIN videos v ON v.id=e.video_id WHERE e.user_id=:u AND e.event_ts >= now() - (:days * interval '1 day')
        ORDER BY e.event_ts,e.id""", u=user_id,days=RANK["profile_window_days"])
    active = {}
    signals = []
    playback = set()
    for e in events:
        kind = e["event_type"]
        key = (e["video_id"], "like" if kind in ("like","unlike") else "save")
        if kind in ("like","save"):
            active[key] = e
        elif kind in ("unlike","unsave"):
            active.pop(key, None)
        elif kind == "view_end":
            pid = e["properties"].get("playback_id")
            if pid and pid in playback:
                continue
            if pid:
                playback.add(pid)
            signals.append(e)
        elif kind != "impression":
            signals.append(e)
    signals += list(active.values())
    now = datetime.now(timezone.utc)
    pos, neg = [], []
    for e in signals:
        w = event_weight(e) * 2 ** (-max(0,(now-e["event_ts"]).total_seconds()) / (86400*RANK["half_life_days"]))
        if w > 0:
            pos.append((e,w))
        elif w < 0:
            neg.append((e,-w))
    data = {"positive":aggregate(pos), "negative":aggregate(neg), "signals":len(pos)+len(neg)}
    execute(c, """INSERT INTO profiles(user_id,version,data) VALUES (:u,1,CAST(:d AS jsonb))
        ON CONFLICT(user_id) DO UPDATE SET version=profiles.version+1,data=excluded.data,updated_at=now()""",
        u=user_id,d=dump(data))

def register(event):
    with transaction() as c:
        if not one(c, "SELECT id FROM users WHERE id=:u FOR UPDATE", u=event.user_id):
            raise KeyError("user")
        if not one(c, "SELECT id FROM videos WHERE id=:v AND status='ready' FOR UPDATE", v=event.video_id):
            raise KeyError("video")
        inserted = one(c, """INSERT INTO events(id,user_id,video_id,impression_id,session_id,event_type,event_ts,properties)
            VALUES (CAST(:id AS uuid),:u,:v,:i,:s,:t,:ts,CAST(:p AS jsonb))
            ON CONFLICT DO NOTHING RETURNING id""", id=str(event.event_id),u=event.user_id,v=event.video_id,
            i=event.impression_id,s=event.session_id,t=event.event_type,ts=event.event_ts,p=dump(event.properties))
        if inserted:
            rebuild(c,event.user_id)
            execute(c, """WITH latest AS (
                SELECT DISTINCT ON (user_id, CASE WHEN event_type IN ('like','unlike') THEN 'like'
                    WHEN event_type IN ('save','unsave') THEN 'save' ELSE event_type END) event_type
                FROM events WHERE video_id=:v
                    AND event_type IN ('like','unlike','save','unsave','share','follow','service_click')
                ORDER BY user_id, CASE WHEN event_type IN ('like','unlike') THEN 'like'
                    WHEN event_type IN ('save','unsave') THEN 'save' ELSE event_type END, event_ts DESC,id DESC
                ) UPDATE videos SET stats=jsonb_build_object(
                'impressions',(SELECT count(*) FROM events WHERE video_id=:v AND event_type='impression'),
                'positive',(SELECT count(*) FROM latest
                    WHERE event_type IN ('like','save','share','follow','service_click')))
                WHERE id=:v""", v=event.video_id)
        return bool(inserted)

def blend(own, seed, alpha):
    out = {}
    for key in ("tags","genre","mood","occasion"):
        a,b = own.get(key),seed.get(key)
        if a and b:
            out[key] = {k:alpha*a.get(k,0)+(1-alpha)*b.get(k,0) for k in set(a)|set(b)}
        elif a or b:
            out[key] = a or b
    for key in ("semantic","features"):
        a,b = own.get(key),seed.get(key)
        if a and b:
            mixed = alpha*np.asarray(a)+(1-alpha)*np.asarray(b)
            out[key] = unit(mixed) if np.linalg.norm(mixed) > 1e-12 else (a if alpha >= .5 else b)
        elif a or b:
            out[key] = a or b
    a,b = own.get("pace"),seed.get("pace")
    if a is not None and b is not None:
        out["pace"] = alpha*a+(1-alpha)*b
    elif a is not None or b is not None:
        out["pace"] = a if a is not None else b
    return out

def profile_for(c, user_id, strategy):
    user = one(c, "SELECT preferences FROM users WHERE id=:u", u=user_id)
    if not user:
        raise KeyError("user")
    stored = one(c, "SELECT * FROM profiles WHERE user_id=:u", u=user_id)
    if stored and datetime.now(timezone.utc) - stored["updated_at"] > timedelta(days=1):
        one(c, "SELECT id FROM users WHERE id=:u FOR UPDATE", u=user_id)
        rebuild(c,user_id)
        stored = one(c, "SELECT * FROM profiles WHERE user_id=:u", u=user_id)
    stored = stored or {"version":0,"data":{}}
    data = stored["data"]
    own = data.get("positive", {})
    seed = {}
    interests = user["preferences"].get("interests", [])
    if interests and strategy != "popular":
        videos = rows(c, "SELECT * FROM videos WHERE status='ready' AND category=ANY(:cats) ORDER BY id LIMIT 100", cats=interests)
        seed = aggregate([(v,1) for v in videos])
        # Neighbor priors require sufficient observed history.
        neighbors = rows(c, """SELECT p.data FROM profiles p JOIN users u ON u.id=p.user_id
            WHERE p.user_id<>:u AND (p.data->>'signals')::int >= 3
            AND (u.preferences->'interests') ?| CAST(:tags AS text[]) ORDER BY p.user_id LIMIT 100""", u=user_id,tags=interests)
        if neighbors:
            from app.embeddings import cosine
            ranked = sorted(((cosine(seed.get("semantic"), n["data"].get("positive",{}).get("semantic")) or 0,
                              n["data"].get("positive",{})) for n in neighbors), key=lambda x:-x[0])[:5]
            ranked = [(w,p) for w,p in ranked if w > 0 and p.get("semantic")]
            if ranked:
                from app.embeddings import unit
                import numpy as np
                neighbor = {"semantic":unit(sum(w*np.asarray(p["semantic"]) for w,p in ranked))}
                for block in ("tags","genre","mood","occasion"):
                    keys = set().union(*(p.get(block,{}) for _,p in ranked))
                    if keys:
                        neighbor[block] = {k:sum(w*p.get(block,{}).get(k,0) for w,p in ranked)/sum(w for w,_ in ranked) for k in keys}
                seed = blend(neighbor,seed,.5)
    n = data.get("signals",0)
    if strategy == "popular":
        positive = {}
    elif strategy == "onboarding":
        positive = seed or own
    else:
        positive = blend(own,seed,n/(n+RANK["prior_tau"])) if seed else own
    return positive, data.get("negative",{}), stored["version"], user["preferences"], data

