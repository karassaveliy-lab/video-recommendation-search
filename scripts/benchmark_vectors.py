import argparse
import json
import time
from pathlib import Path
from uuid import uuid4
import numpy as np
from app.config import settings, MODELS
from app.vector_index import index

def main():
    parser = argparse.ArgumentParser(description="Isolated synthetic Qdrant benchmark")
    parser.add_argument("--count",type=int,required=True,choices=range(100,100001),metavar="100..100000")
    parser.add_argument("--queries",type=int,default=20)
    parser.add_argument("--seed",type=int,default=42)
    args = parser.parse_args()
    if not 1 <= args.queries <= 1000:
        parser.error("queries must be between 1 and 1000")
    rng = np.random.default_rng(args.seed)
    name = "benchmark_" + uuid4().hex
    path = "/collections/" + name
    index.call("PUT",path,{"vectors":{"size":settings.embedding_dim,"distance":"Cosine"},
        "hnsw_config":{"m":MODELS["hnsw_m"],"ef_construct":MODELS["hnsw_ef_construct"]}})
    try:
        for start in range(0,args.count,128):
            n = min(128,args.count-start)
            batch = rng.normal(size=(n,settings.embedding_dim)).astype("float32")
            batch /= np.linalg.norm(batch,axis=1,keepdims=True)
            index.call("PUT",path+"/points?wait=true",
                       {"points":[{"id":start+i,"vector":v.tolist()} for i,v in enumerate(batch)]})
        deadline = time.monotonic()+120
        info = {}
        while time.monotonic() < deadline:
            info = index.call("GET",path)
            if info.get("indexed_vectors_count",0) >= args.count*.9:
                break
            time.sleep(2)
        recalls, times = [], {"ann":[],"exact":[]}
        for _ in range(args.queries):
            q = rng.normal(size=settings.embedding_dim)
            q = (q/np.linalg.norm(q)).tolist()
            results = {}
            for mode in ("ann","exact"):
                start = time.perf_counter()
                points = index.call("POST",path+"/points/query",
                    {"query":q,"limit":10,"params":{"exact":mode=="exact","hnsw_ef":MODELS["hnsw_ef"]}})["points"]
                times[mode].append((time.perf_counter()-start)*1000)
                results[mode] = {p["id"] for p in points}
            recalls.append(len(results["ann"] & results["exact"])/10)
        report = {"source":"synthetic random vectors","count":args.count,"seed":args.seed,
                  "dimension":settings.embedding_dim,"queries":args.queries,
                  "indexed_vectors":info.get("indexed_vectors_count"),"collection_status":info.get("status"),
                  "recall_at_10":float(np.mean(recalls)),
                  "latency_ms":{k:dict(zip(("p50","p95"),map(float,np.percentile(v,[50,95])))) for k,v in times.items()}}
        out = Path("reports/vector_benchmark.json")
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(out)
    finally:
        index.call("DELETE",path)

if __name__ == "__main__":
    main()

