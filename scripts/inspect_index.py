import argparse
from app.storage import transaction, rows, one
from app.vector_index import index
from app.config import settings

def main():
    parser = argparse.ArgumentParser(description="Read-only index diagnostics on the local stack")
    parser.add_argument("--term",default="Ryzen")
    args = parser.parse_args()
    with transaction() as c:
        plan = rows(c,"""EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
            SELECT id FROM videos WHERE status='ready'
            AND search_document @@ websearch_to_tsquery('simple',:term)""",term=args.term)
        sample = one(c,"SELECT semantic FROM videos WHERE status='ready' LIMIT 1")
    print("\n".join(r["QUERY PLAN"] for r in plan))
    if sample and sample["semantic"]:
        path = f"/collections/{index.collection}/points/query"
        body = {"query":sample["semantic"],"using":"semantic","limit":10}
        approx = index.call("POST",path,body)["points"]
        exact = index.call("POST",path,{**body,"params":{"exact":True}})["points"]
        a,b = {p["id"] for p in approx},{p["id"] for p in exact}
        print("ANN recall@10:",len(a&b)/len(b) if b else None)
        print("Small collections may use exact scanning internally.")

if __name__ == "__main__":
    main()

