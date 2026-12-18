import json
from contextlib import contextmanager
from sqlalchemy import create_engine, text
from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)

def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)

@contextmanager
def transaction():
    with engine.begin() as conn:
        yield conn

def execute(conn, sql, **params):
    return conn.execute(text(sql), params)

def rows(conn, sql, **params):
    return [dict(r) for r in execute(conn, sql, **params).mappings()]

def one(conn, sql, **params):
    row = execute(conn, sql, **params).mappings().first()
    return dict(row) if row else None

def save_projection(conn, video_id, analysis, semantic, features, versions):
    tags = analysis.get("tags", [])
    category = one(conn, "SELECT category FROM videos WHERE id=:id", id=video_id)["category"]
    terms = sorted(set(str(t).casefold() for t in tags + analysis.get("keywords", []) + [category]))
    title = one(conn, "SELECT title FROM videos WHERE id=:id", id=video_id)["title"]
    doc = " ".join([title, " ".join(tags), " ".join(analysis.get("keywords", [])), analysis.get("summary", ""), analysis.get("transcript", "")])
    execute(conn, """UPDATE videos SET analysis=CAST(:a AS jsonb), semantic=CAST(:s AS jsonb),
        features=CAST(:f AS jsonb), versions=CAST(:v AS jsonb), exact_terms=CAST(:terms AS text[]),
        normalized_name=:name, search_document=
        setweight(to_tsvector('simple', :name), 'A') ||
        setweight(to_tsvector('russian', :keywords), 'B') ||
        setweight(to_tsvector('russian', :doc), 'C')
        WHERE id=:id""", id=video_id, a=dump(analysis), s=dump(semantic), f=dump(features),
        v=dump(versions), terms=terms, name=title.casefold(), keywords=" ".join(tags + analysis.get("keywords", [])), doc=doc)

def hard_where(filters, alias="v"):
    clauses = [f"{alias}.status='ready'"]
    p = {}
    if filters.city:
        clauses.append(f"{alias}.city=:city")
        p["city"] = filters.city
    if filters.category:
        clauses.append(f"{alias}.category=:category")
        p["category"] = filters.category
    if filters.excluded_tags:
        clauses.append(f"NOT ({alias}.exact_terms && CAST(:excluded AS text[]))")
        p["excluded"] = [s.casefold() for s in filters.excluded_tags]
    if filters.location and filters.radius_km is not None:
        clauses.append(f"ST_DWithin({alias}.location, ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography, :meters)")
        p.update(lon=filters.location.lon, lat=filters.location.lat, meters=filters.radius_km * 1000)
    return " AND ".join(clauses), p

