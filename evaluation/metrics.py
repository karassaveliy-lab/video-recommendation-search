import math

def dcg(grades, k):
    return sum((2**g-1)/math.log2(i+2) for i,g in enumerate(grades[:k]))

def ranking(ids, relevance, k=10):
    ids = list(dict.fromkeys(ids))[:k]
    grades = [relevance.get(i,0) for i in ids]
    ideal = dcg(sorted(relevance.values(),reverse=True),k)
    relevant = {i for i,g in relevance.items() if g > 0}
    hits = sum(i in relevant for i in ids)
    first = next((i+1 for i,g in enumerate(grades) if g > 0),None)
    return {"ndcg":dcg(grades,k)/ideal if ideal else 0,
            "recall":hits/len(relevant) if relevant else 0,
            "precision":hits/k,"hit":float(hits>0),"mrr":1/first if first else 0}

def classification(truth, predicted):
    labels = sorted(set(truth)|set(predicted))
    matrix = {a:{b:0 for b in labels} for a in labels}
    for a,b in zip(truth,predicted,strict=True):
        matrix[a][b] += 1
    f1 = []
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[x][label] for x in labels)-tp
        fn = sum(matrix[label].values())-tp
        f1.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    return {"accuracy":sum(a==b for a,b in zip(truth,predicted))/len(truth) if truth else 0,
            "macro_f1":sum(f1)/len(f1) if f1 else 0,"confusion":matrix}

def edit_rate(reference, hypothesis):
    a,b = list(reference),list(hypothesis)
    prev = list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr = [i]
        for j,y in enumerate(b,1):
            curr.append(min(curr[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev = curr
    return prev[-1]/len(a) if a else None

