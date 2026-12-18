import numpy as np
from app.config import TAX
from app.schemas import Features

def unit(values, dim=None):
    a = np.asarray(values, dtype=float)
    if a.ndim != 1 or (dim is not None and len(a) != dim) or not np.isfinite(a).all():
        raise ValueError("invalid vector")
    norm = np.linalg.norm(a)
    if norm <= 1e-12:
        raise ValueError("zero vector")
    return (a / norm).tolist()

def feature_vector(features: Features, category: str):
    f = features
    values = [float(f.genre == x) for x in TAX["genres"]]
    values += [(f.mood or {}).get(x, 0) for x in TAX["moods"]]
    values += [f.pace, 1-f.pace] if f.pace is not None else [0,0]
    values += [float(x in f.occasion) for x in TAX["occasions"] if x != "unknown"]
    values += [float(category == x) for x in TAX["categories"]]
    return unit(values)

def cosine(a, b):
    if not a or not b:
        return None
    x, y = np.asarray(a), np.asarray(b)
    if x.shape != y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():
        return None
    norm = np.linalg.norm(x) * np.linalg.norm(y)
    return float(np.clip(np.dot(x,y) / norm, -1, 1)) if norm > 0 else None

