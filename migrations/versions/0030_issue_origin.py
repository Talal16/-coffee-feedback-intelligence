"""Actions can carry where they came from and public evidence links, apart from the owner's own evidence IDs."""
from alembic import op
import sqlalchemy as sa

revision = "0030_issue_origin"
down_revision = "0029_competitors"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("issues") as batch:
        batch.add_column(sa.Column("origin", sa.String(80), nullable=True))
        batch.add_column(sa.Column("evidence_links", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("issues") as batch:
        batch.drop_column("evidence_links")
        batch.drop_column("origin")
