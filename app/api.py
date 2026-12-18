import hashlib
import json
import logging
import time
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from app.config import settings
from app.storage import transaction, execute, one, dump
from app.schemas import Category, Event, FeedRequest, SearchRequest, Preferences, UserCreate, Location
from app.profiles import register
from app.recommendations import recommend
from app.search import search

app = FastAPI(title="Video Retrieval Lab", version="0.1.0", docs_url=None, redoc_url=None)
log = logging.getLogger("uvicorn.error")

@app.middleware("http")
async def request_id(request: Request, call_next):
    request.state.request_id = str(uuid4())
    started = time.monotonic()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    log.info(json.dumps({"request_id":request.state.request_id,"method":request.method,
                         "route":getattr(request.scope.get("route"),"path","unknown"),
                         "status":response.status_code,"duration_ms":round((time.monotonic()-started)*1000,2)}))
    return response

def error(request, status, code):
    return JSONResponse(status_code=status, content={"error":code,"request_id":getattr(request.state,"request_id","")})

@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(request,exc.status_code,str(exc.detail))

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error(request,422,"invalid_request")

@app.exception_handler(KeyError)
async def missing(request, exc):
    return error(request,404,"not_found")

@app.exception_handler(Exception)
async def unexpected(request, exc):
    log.error("request failed type=%s",type(exc).__name__)
    return error(request,503,"service_unavailable")

@app.get("/health")
def health():
    from app.vector_index import index
    from app.rank_client import ranker_health
    with transaction() as c:
        one(c,"SELECT 1 AS ok")
    index.call("GET",f"/collections/{index.collection}")
    ranker_health()
    return {"status":"ok","mode":settings.app_mode}

@app.post("/users", status_code=201)
def create_user(body: UserCreate):
    with transaction() as c:
        row = one(c,"INSERT INTO users(id) VALUES (:u) ON CONFLICT DO NOTHING RETURNING id",u=body.id)
    if not row:
        raise HTTPException(409,"user_exists")
    return row

@app.put("/users/{user_id}/preferences")
def preferences(user_id: str, body: Preferences):
    data = body.model_dump()
    data["blocked_tags"] = sorted({t.strip().casefold() for t in data["blocked_tags"] if t.strip()})
    with transaction() as c:
        row = one(c,"UPDATE users SET preferences=CAST(:p AS jsonb) WHERE id=:u RETURNING id",p=dump(data),u=user_id)
        if not row:
            raise KeyError("user")
    return data

@app.get("/users/{user_id}/profile")
def profile(user_id: str):
    with transaction() as c:
        user = one(c,"SELECT preferences FROM users WHERE id=:u",u=user_id)
        if not user:
            raise KeyError("user")
        p = one(c,"SELECT version,data FROM profiles WHERE user_id=:u",u=user_id)
    return {"user_id":user_id,"preferences":user["preferences"],"profile":p or {"version":0,"data":{}}}

@app.post("/events")
def event(body: Event):
    from datetime import datetime, timezone, timedelta
    if body.event_ts > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise HTTPException(422,"future_event")
    return {"inserted":register(body)}

@app.post("/recommendations")
def recommendations(body: FeedRequest):
    return {"request_id":str(uuid4()),**recommend(body)}

@app.post("/search")
def search_videos(body: SearchRequest):
    return {"request_id":str(uuid4()),**search(body)}

@app.get("/videos/{video_id}")
def video(video_id: str):
    with transaction() as c:
        row = one(c,"""SELECT id,title,service_id,category,city,lat,lon,status,duration_ms,
            analysis,versions,published_at FROM videos WHERE id=:v""",v=video_id)
    if not row:
        raise KeyError("video")
    return row

@app.get("/media/{video_id}")
def media(video_id: str):
    with transaction() as c:
        row = one(c,"SELECT local_path FROM videos WHERE id=:v AND status='ready'",v=video_id)
    if not row or not row["local_path"] or not Path(row["local_path"]).is_file():
        raise KeyError("media")
    return FileResponse(row["local_path"],media_type="video/mp4")

@app.get("/videos/{video_id}/frames/{number}")
def frame(video_id: str, number: int):
    with transaction() as c:
        row = one(c,"SELECT id FROM videos WHERE id=:v AND status='ready'",v=video_id)
    if not row or not 0 <= number < settings.max_frames:
        raise KeyError("frame")
    root = (Path(settings.media_dir).resolve() / "frames").resolve()
    path = (root / video_id / f"{number}.jpg").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise KeyError("frame")
    return FileResponse(path,media_type="image/jpeg")

@app.post("/videos", status_code=202)
async def upload(file: UploadFile = File(...), title: str = Form(...),
                 category: Category = Form(...), processing_consent: bool = Form(False),
                 city: str = Form(""), lat: float | None = Form(None), lon: float | None = Form(None)):
    if settings.app_mode != "live":
        raise HTTPException(403,"live_mode_required")
    if not processing_consent:
        raise HTTPException(400,"processing_consent_required")
    if not settings.groq_api_key or not settings.gemini_api_key:
        raise HTTPException(503,"provider_keys_required")
    if not title.strip() or len(title) > 200:
        raise HTTPException(422,"invalid_title")
    if (lat is None) != (lon is None):
        raise HTTPException(422,"invalid_location")
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(422,"invalid_location")
    if Path(file.filename or "").suffix.casefold() != ".mp4":
        raise HTTPException(422,"mp4_required")
    vid, jid = str(uuid4()),str(uuid4())
    directory = Path(settings.media_dir).resolve() / "uploads"
    directory.mkdir(parents=True,exist_ok=True)
    path = directory / (vid + ".mp4")
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("wb") as target:
            while chunk := await file.read(1024*1024):
                size += len(chunk)
                if size > settings.max_video_bytes:
                    raise HTTPException(413,"file_too_large")
                digest.update(chunk)
                target.write(chunk)
        if not size:
            raise HTTPException(400,"empty_file")
        with transaction() as c:
            execute(c,"""INSERT INTO videos(id,title,category,city,lat,lon,local_path,sha256)
                VALUES (:id,:title,:cat,:city,:lat,:lon,:path,:sha)""",
                id=vid,title=title.strip(),cat=category,city=city,lat=lat,lon=lon,path=str(path),sha=digest.hexdigest())
            execute(c,"INSERT INTO jobs(id,video_id) VALUES (:id,:v)",id=jid,v=vid)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return {"video_id":vid,"job_id":jid,"status":"queued"}

@app.get("/jobs/{job_id}")
def job(job_id: str):
    with transaction() as c:
        row = one(c,"SELECT * FROM jobs WHERE id=:id",id=job_id)
    if not row:
        raise KeyError("job")
    return row

@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str):
    with transaction() as c:
        row = one(c,"""UPDATE jobs SET status='queued',error_code=NULL,updated_at=now()
            WHERE id=:id AND status='failed' RETURNING video_id""",id=job_id)
        if not row:
            raise HTTPException(409,"job_not_failed")
        execute(c,"UPDATE videos SET status='queued' WHERE id=:id",id=row["video_id"])
    return {"status":"queued"}

@app.post("/videos/{video_id}/hide")
def hide(video_id: str):
    with transaction() as c:
        row = one(c,"UPDATE videos SET status='hidden' WHERE id=:id AND status='ready' RETURNING id",id=video_id)
    if not row:
        raise HTTPException(409,"video_not_ready")
    # PostgreSQL is authoritative. Stale vector hits are rejected by every retrieval path.
    return {"status":"hidden"}

