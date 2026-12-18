import httpx
from app.config import settings, MODELS

class VectorIndex:
    def __init__(self):
        self.url = settings.qdrant_url.rstrip("/")
        self.collection = MODELS["collection"]

    def call(self, method, path, body=None):
        with httpx.Client(timeout=30) as client:
            response = client.request(method, self.url + path, json=body)
            response.raise_for_status()
            return response.json().get("result")

    def ensure(self):
        path = "/collections/" + self.collection
        with httpx.Client(timeout=30) as client:
            response = client.get(self.url + path)
            if response.status_code == 404:
                self.call("PUT", path, {"vectors": {
                    "semantic": {"size": settings.embedding_dim, "distance": "Cosine"},
                    "features": {"size": MODELS["feature_dim"], "distance": "Cosine"}},
                    "hnsw_config": {"m": MODELS["hnsw_m"], "ef_construct": MODELS["hnsw_ef_construct"]}})
            else:
                response.raise_for_status()
        for field, kind in [("status","keyword"),("category","keyword"),("city","keyword"),("tags","keyword"),("geo","geo")]:
            self.call("PUT", path + "/index?wait=true", {"field_name": field, "field_schema": kind})

    def upsert(self, video):
        import uuid
        point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, video["id"]))
        payload = {"video_id": video["id"], "status": video["status"], "category": video["category"],
                   "city": video["city"] or "", "tags": video["exact_terms"]}
        if video["lat"] is not None and video["lon"] is not None:
            payload["geo"] = {"lat": video["lat"], "lon": video["lon"]}
        self.call("PUT", f"/collections/{self.collection}/points?wait=true", {
            "points": [{"id": point_id, "vector": {"semantic": video["semantic"], "features": video["features"]}, "payload": payload}]})

    def query(self, vector, name, filters, limit):
        must = [{"key": "status", "match": {"value": "ready"}}]
        if filters.city:
            must.append({"key":"city","match":{"value":filters.city}})
        if filters.category:
            must.append({"key":"category","match":{"value":filters.category}})
        if filters.location and filters.radius_km is not None:
            must.append({"key":"geo","geo_radius":{"center":{"lat":filters.location.lat,"lon":filters.location.lon},
                         "radius": filters.radius_km * 1000 + 1000}})
        body = {"query": vector, "using": name, "limit": limit, "with_payload": True,
                "params": {"hnsw_ef": MODELS["hnsw_ef"]}, "filter": {"must": must,
                "must_not": [{"key":"tags","match":{"value":t.casefold()}} for t in filters.excluded_tags]}}
        result = self.call("POST", f"/collections/{self.collection}/points/query", body)
        return [(p["payload"]["video_id"], p["score"]) for p in result["points"]]

index = VectorIndex()

