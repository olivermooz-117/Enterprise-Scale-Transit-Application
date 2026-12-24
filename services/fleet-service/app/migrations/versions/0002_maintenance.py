"""maintenance tasks"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "maintenance_tasks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "vehicle_id", sa.Integer, sa.ForeignKey("vehicles.id"), nullable=False
        ),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("due_on", sa.Date, nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_maintenance_vehicle", "maintenance_tasks", ["vehicle_id"])
    op.create_index("ix_maintenance_due", "maintenance_tasks", ["due_on"])
