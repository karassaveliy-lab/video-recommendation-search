from app.storage import transaction, rows
from app.vector_index import index

def main():
    index.ensure()
    with transaction() as c:
        videos = rows(c,"SELECT * FROM videos WHERE semantic IS NOT NULL AND features IS NOT NULL AND status IN ('ready','hidden')")
    for video in videos:
        index.upsert(video)
    print(f"Reconciled {len(videos)} points from PostgreSQL")

if __name__ == "__main__":
    main()

