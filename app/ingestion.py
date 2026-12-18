import hashlib
import json
import random
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from app.config import settings, MODELS
from app.storage import transaction, execute, one, dump
from app.providers.live import LiveProviders
from app.schemas import Analysis
from app.embeddings import feature_vector
from app.vector_index import index

class BudgetExceeded(RuntimeError):
    pass

def reserve(stage, model, job_id):
    amount = getattr(settings, "cost_" + stage + "_usd")
    if amount <= 0:
        raise BudgetExceeded("configure a positive maximum cost per call")
    with transaction() as c:
        execute(c, "SELECT pg_advisory_xact_lock(847291)")
        daily = one(c, "SELECT coalesce(sum(cost),0) AS n FROM attempts WHERE created_at >= date_trunc('day',now())")["n"]
        job = one(c, "SELECT coalesce(sum(cost),0) AS n FROM attempts WHERE job_id=:id", id=job_id)["n"] if job_id else 0
        if daily + amount > settings.max_daily_api_cost_usd or (job_id and job + amount > settings.max_job_cost_usd):
            raise BudgetExceeded("budget exhausted")
        return one(c, """INSERT INTO attempts(job_id,stage,provider,model,cost)
            VALUES (:job,:stage,:provider,:model,:cost) RETURNING id""", job=job_id,
            stage=stage, provider="groq" if stage=="asr" else "gemini", model=model, cost=amount)["id"]

def call_stage(stage, model, fingerprint, fn, job_id=None):
    raw = dump([stage, model, MODELS["prompt_version"], MODELS["schema_version"], fingerprint])
    key = hashlib.sha256(raw.encode()).hexdigest()
    with transaction() as c:
        cached = one(c, "SELECT result FROM stage_cache WHERE key=:key", key=key)
    if cached:
        return cached["result"]
    for attempt in range(min(settings.max_api_retries, 2) + 1):
        aid = reserve(stage, model, job_id)
        started = time.monotonic()
        try:
            result = fn()
        except Exception as exc:
            code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            with transaction() as c:
                execute(c, "UPDATE attempts SET error_code=:err,duration_ms=:ms WHERE id=:id",
                        err=str(code or type(exc).__name__)[:80], ms=int((time.monotonic()-started)*1000), id=aid)
            if code not in (429, 500, 502, 503, 504) or attempt >= min(settings.max_api_retries, 2):
                raise
            response = getattr(exc, "response", None)
            retry = getattr(response, "headers", {}).get("Retry-After", "")
            delay = float(retry) if str(retry).replace(".","",1).isdigit() else 2**attempt + random.random()
            if delay > 60:
                raise
            time.sleep(delay)
            continue
        with transaction() as c:
            execute(c, "UPDATE attempts SET usage=CAST(:u AS jsonb),duration_ms=:ms WHERE id=:id",
                    u=dump(result.usage), ms=int((time.monotonic()-started)*1000), id=aid)
            execute(c, "INSERT INTO stage_cache(key,result) VALUES (:k,CAST(:v AS jsonb)) ON CONFLICT DO NOTHING",
                    k=key, v=dump(result.value))
        return result.value
    raise RuntimeError("unreachable")

def run(command):
    return subprocess.run(command, check=True, capture_output=True, timeout=180).stdout

def prepare(path, directory):
    info = json.loads(run(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(path)]))
    duration = float(info["format"]["duration"])
    if not 0 < duration <= settings.max_video_seconds:
        raise ValueError("video duration outside limits")
    if not any(s["codec_type"] == "video" for s in info["streams"]):
        raise ValueError("no video stream")
    frames = []
    count = max(1, min(settings.max_frames, int(duration) + 1))
    for i in range(count):
        target = Path(directory) / f"{i}.jpg"
        run(["ffmpeg","-v","error","-ss",str(duration * (i+0.5)/count),"-i",str(path),
             "-frames:v","1","-vf","scale=640:-2:force_original_aspect_ratio=decrease","-y",str(target)])
        if target.exists():
            frames.append(target.read_bytes())
    if not frames:
        raise ValueError("no frames extracted")
    audio = None
    if any(s["codec_type"] == "audio" for s in info["streams"]):
        target = Path(directory) / "audio.wav"
        run(["ffmpeg","-v","error","-i",str(path),"-vn","-ac","1","-ar","16000","-y",str(target)])
        audio = target.read_bytes()
    return int(duration*1000), frames, audio

def process(job):
    from app.storage import save_projection
    with transaction() as c:
        video = one(c, "SELECT * FROM videos WHERE id=:id", id=job["video_id"])
    path = Path(video["local_path"])
    with tempfile.TemporaryDirectory() as tmp:
        duration, frames, audio = prepare(path, tmp)
        frame_dir = Path(settings.media_dir) / "frames" / video["id"]
        frame_dir.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(frames):
            (frame_dir / f"{i}.jpg").write_bytes(frame)
        provider = LiveProviders()
        digest = video["sha256"]
        def stage(name, model, fp, fn):
            with transaction() as c:
                execute(c, "UPDATE jobs SET stage=:s,updated_at=now() WHERE id=:id", s=name,id=job["id"])
            return call_stage(name, model, fp, fn, job["id"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            visual = pool.submit(stage, "vision", settings.vision_model, digest, lambda: provider.describe(frames))
            speech = pool.submit(stage, "asr", settings.asr_model, digest, lambda: provider.transcribe(audio)) if audio else None
            visual = visual.result()
            transcript = speech.result() if speech else ""
        fingerprint = [digest, video["title"], video["category"], visual, transcript]
        data = stage("aggregation", settings.aggregator_model, fingerprint,
            lambda: provider.aggregate(video["title"], video["category"], visual, transcript))
        data["transcript"] = transcript
        analysis = Analysis.model_validate(data)
        semantic_text = " ".join([video["title"], analysis.summary, video["category"], *analysis.tags, *analysis.keywords, transcript[:3000]])
        semantic = stage("embedding", settings.embedding_model, semantic_text, lambda: provider.embed(semantic_text))
        features = feature_vector(analysis.features, video["category"])
        versions = {"taxonomy":1,"analysis":MODELS["schema_version"],"embedding_model":settings.embedding_model,
                    "embedding_dim":settings.embedding_dim,"source":"live"}
        with transaction() as c:
            projection = analysis.model_dump()
            projection["visual_description"] = visual
            projection["frames"] = [{"index":i,"timestamp_ms":int(duration*(i+.5)/len(frames))}
                                    for i in range(len(frames))]
            save_projection(c, video["id"], projection, semantic, features, versions)
            execute(c, "UPDATE videos SET duration_ms=:d WHERE id=:id", d=duration,id=video["id"])
            projected = one(c, "SELECT * FROM videos WHERE id=:id", id=video["id"])
        projected["status"] = "ready"
        index.upsert(projected)
        with transaction() as c:
            execute(c, "UPDATE videos SET status='ready' WHERE id=:id", id=video["id"])

