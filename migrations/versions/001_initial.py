from pathlib import Path
from alembic import op

revision = "001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    sql = (Path(__file__).resolve().parents[1] / "schema.sql").read_text(encoding="utf-8")
    for statement in sql.split("\n-- statement\n"):
        if statement.strip():
            op.execute(statement)

def downgrade():
    op.execute("DROP TABLE IF EXISTS attempts, stage_cache, jobs, impressions, events, profiles, users, videos CASCADE")

