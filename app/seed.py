from uuid import uuid5, NAMESPACE_URL
from datetime import datetime, timezone, timedelta
from app.config import settings
from app.demo_data import ROWS, synthetic_vector
from app.schemas import Analysis, Features, Event
from app.embeddings import feature_vector
from app.storage import transaction, execute, one, dump, save_projection
from app.vector_index import index
from app.profiles import register

def main():
    index.ensure()
    if settings.app_mode != "demo":
        with transaction() as c:
            for user in ("demo-food","demo-tech"):
                execute(c,"INSERT INTO users(id) VALUES (:u) ON CONFLICT DO NOTHING",u=user)
        return
    for i,(title,category,genre,mood,pace,occasion,tags,summary) in enumerate(ROWS,1):
        vid = f"demo-{i:03}"
        with transaction() as c:
            if one(c,"SELECT id FROM videos WHERE id=:id",id=vid):
                continue
        f = Features(genre=genre,mood={mood:1},pace=pace,occasion=[occasion])
        a = Analysis(summary=summary,tags=tags,keywords=tags,features=f,language="ru")
        with transaction() as c:
            execute(c,"""INSERT INTO videos(id,title,service_id,category,city,lat,lon,status,published_at)
                VALUES (:id,:title,:service,:cat,'demo-city',:lat,:lon,'queued',:ts)""",
                id=vid,title=title,service=f"service-{i:03}",cat=category,lat=55.75+i*.002,lon=37.61+i*.002,
                ts=datetime.now(timezone.utc)-timedelta(days=i))
            save_projection(c,vid,a.model_dump(),synthetic_vector(category,tags),feature_vector(f,category),
                            {"taxonomy":1,"analysis":"fixture-v1","embedding_model":"synthetic-concepts-v1","source":"synthetic"})
            execute(c,"UPDATE videos SET status='ready' WHERE id=:id",id=vid)
            v = one(c,"SELECT * FROM videos WHERE id=:id",id=vid)
        index.upsert(v)
    # Reconcile points after interrupted seed runs.
    from app.storage import rows
    with transaction() as c:
        videos = rows(c,"SELECT * FROM videos WHERE id LIKE 'demo-%' AND status='ready'")
    for v in videos:
        index.upsert(v)
    for user, interests, liked in [("demo-food",["food","culture"],[1,2,7]),("demo-tech",["technology","education"],[10,11,12])]:
        with transaction() as c:
            execute(c,"INSERT INTO users(id,preferences) VALUES (:u,CAST(:p AS jsonb)) ON CONFLICT DO NOTHING",
                    u=user,p=dump({"interests":interests,"blocked_tags":[]}))
        for i in liked:
            eid = uuid5(NAMESPACE_URL,f"fixture-v1/{user}/{i}")
            register(Event(event_id=eid,user_id=user,video_id=f"demo-{i:03}",event_type="like"))

if __name__ == "__main__":
    main()

