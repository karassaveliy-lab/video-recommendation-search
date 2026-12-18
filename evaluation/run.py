import argparse
import json
import random
from datetime import datetime, timezone, timedelta
from pathlib import Path
import numpy as np
import httpx
from app.config import ROOT, RANK
from app.demo_data import ROWS, synthetic_vector
from app.schemas import Features
from app.embeddings import feature_vector, cosine
from app.profiles import aggregate
from app.reference_rank import score
from evaluation.metrics import ranking

# Hand-authored temporal split. Held-out grades are independent of score().
SCENARIOS = [
    {"name":"food-and-dates","history":[1,2,7],"negative":[10],"heldout":{4:3,3:2,16:2,6:1}},
    {"name":"technology","history":[10,11,12],"negative":[1],"heldout":{12:3,11:2,10:1}},
    {"name":"active-travel","history":[5,8,9],"negative":[14],"heldout":{4:3,5:2,8:2,9:1}},
    {"name":"culture","history":[6,7,12],"negative":[10],"heldout":{16:3,7:3,6:2,15:1}},
]

def vid(i):
    return f"demo-{i:03}"

def fixture_videos(now):
    result = {}
    for i,(title,cat,genre,mood,pace,occasion,tags,summary) in enumerate(ROWS,1):
        f = Features(genre=genre,mood={mood:1},pace=pace,occasion=[occasion])
        result[i] = {"id":vid(i),"title":title,"category":cat,
            "analysis":{"features":f.model_dump(),"tags":tags,"summary":summary},
            "semantic":synthetic_vector(cat,tags),"features":feature_vector(f,cat),
            "published_at":now-timedelta(days=i),"stats":{}}
    return result

def recommendations(seed, ranker_url=None):
    now = datetime(2026,1,1,tzinfo=timezone.utc)
    videos = fixture_videos(now)
    rng = random.Random(seed)
    reports = []
    for scenario in SCENARIOS:
        pos = aggregate([(videos[i],1) for i in scenario["history"]])
        neg = aggregate([(videos[i],1) for i in scenario["negative"]])
        truth = {vid(i):g for i,g in scenario["heldout"].items()}
        ids = list(videos)
        random_order = ids.copy()
        rng.shuffle(random_order)
        popularity = sorted(ids,key=lambda i:(-len([s for s in SCENARIOS if i in s["history"]]),i))
        semantic = sorted(ids,key=lambda i:-(cosine(pos.get("semantic"),videos[i]["semantic"]) or 0))
        weighted = sorted(ids,key=lambda i:(-score(videos[i],pos,{},0,now)[0],i))
        negative = sorted(ids,key=lambda i:(-score(videos[i],pos,neg,int(i in scenario["history"]),now)[0],i))
        # Reserve one slot for the least exposed remaining item.
        explored = negative[:9] + [min(negative[9:],key=lambda i:(i in scenario["history"],i))]
        if ranker_url:
            from app.rank_client import rank_batch
            seen = {vid(i):1 for i in scenario["history"]}
            lookup = {vid(i):i for i in ids}
            config = {**RANK,"exploration_fraction":0}
            weighted = [lookup[r["video_id"]] for r in rank_batch(list(videos.values()),pos,{}, {},50,url=ranker_url,config=config,now=now)]
            negative = [lookup[r["video_id"]] for r in rank_batch(list(videos.values()),pos,neg,seen,50,url=ranker_url,config=config,now=now)]
            explored = [lookup[r["video_id"]] for r in rank_batch(list(videos.values()),pos,neg,seen,10,url=ranker_url,now=now)]
        for name,order in [("random",random_order),("popularity",popularity),("semantic",semantic),
                           ("weighted",weighted),("weighted_negative",negative),("exploration",explored)]:
            measures = ranking([vid(i) for i in order],truth,10)
            measures["category_diversity"] = len({videos[i]["category"] for i in order[:10]})/10
            measures["repeat_fraction"] = sum(i in scenario["history"] for i in order[:10])/10
            reports.append({"scenario":scenario["name"],"strategy":name,**measures})
    return reports

def search_report(url):
    fixtures = json.loads((ROOT/"datasets/golden/search_synthetic.json").read_text(encoding="utf-8"))
    report = []
    import time
    with httpx.Client(base_url=url,timeout=90) as client:
        for item in fixtures:
            for mode in ("lexical","dense","hybrid"):
                start = time.perf_counter()
                response = client.post("/search",json={"query":item["query"],"mode":mode,"limit":10})
                response.raise_for_status()
                data = response.json()
                ms = (time.perf_counter()-start)*1000
                ids = [r["video_id"] for r in data["items"]]
                report.append({"query":item["query"],"mode":mode,"latency_ms":ms,
                    "fallback":data.get("fallback"),"exact_hit_at_1":float(bool(data["items"] and data["items"][0]["exact_match"])),
                    **ranking(ids,item["relevance"],10)})
    return report

def main():
    parser = argparse.ArgumentParser(description="Synthetic offline evaluation; optional local API search benchmark")
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--base-url",help="Local demo API URL for actual search evaluation")
    parser.add_argument("--ranker-url",help="Internal .NET ranker URL for production scoring evaluation")
    parser.add_argument("--output",default="reports/evaluation.json")
    args = parser.parse_args()
    data = {"source":"synthetic fixtures; no product-effect claims","seed":args.seed,
            "ranking_config":RANK,"ranker":"dotnet" if args.ranker_url else "python_reference",
            "recommendations":recommendations(args.seed,args.ranker_url)}
    if args.base_url:
        data["search"] = search_report(args.base_url)
        data["search_latency_ms"] = {
            mode:dict(zip(("p50","p95"),map(float,np.percentile(
                [r["latency_ms"] for r in data["search"] if r["mode"]==mode],[50,95]))))
            for mode in ("lexical","dense","hybrid")}
    path = Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    print(path)

if __name__ == "__main__":
    main()

