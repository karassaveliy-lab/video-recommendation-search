import argparse
import json
from pathlib import Path
from statistics import mean
from evaluation.metrics import classification, edit_rate

def evaluate(records):
    # JSONL rows contain gold and prediction objects, optionally transcript.
    gold = [r["gold"] for r in records]
    pred = [r["prediction"] for r in records]
    genre_rows = [(g["genre"],p.get("genre","unknown")) for g,p in zip(gold,pred) if g.get("genre")]
    result = {"genre":classification([g for g,_ in genre_rows],[p for _,p in genre_rows])}
    tp = fp = fn = 0
    tv, pace, wer, cer = [], [], [], []
    for g,p in zip(gold,pred):
        a,b = set(g.get("tags",[])),set(p.get("tags",[]))
        tp += len(a&b); fp += len(b-a); fn += len(a-b)
        if g.get("mood") and p.get("mood"):
            tv.append(.5*sum(abs(g["mood"].get(k,0)-p["mood"].get(k,0)) for k in set(g["mood"])|set(p["mood"])))
        if g.get("pace") is not None and p.get("pace") is not None:
            pace.append(abs(g["pace"]-p["pace"]))
        if g.get("transcript"):
            ref, hyp = g["transcript"].casefold(),p.get("transcript","").casefold()
            wer.append(edit_rate(ref.split(),hyp.split()))
            cer.append(edit_rate(ref,hyp))
    result.update(tags_micro_f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,
                  mood_total_variation=mean(tv) if tv else None,pace_mae=mean(pace) if pace else None,
                  wer=mean(wer) if wer else None,cer=mean(cer) if cer else None)
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("jsonl",type=Path)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(json.dumps(evaluate(records),ensure_ascii=False,indent=2))

