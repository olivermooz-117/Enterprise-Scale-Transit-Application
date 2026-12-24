"""vehicles"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    # Databases created by the first release already have this table.
    if sa.inspect(op.get_bind()).has_table("vehicles"):
        return
    op.create_table(
        "vehicles",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("registration", sa.String(16), nullable=False, unique=True),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("capacity > 0", name="ck_vehicle_capacity"),
        sa.CheckConstraint(
            "status IN ('available', 'in_service', 'maintenance', 'retired')",
            name="ck_vehicle_status",
        ),
    )
    op.create_index("ix_vehicles_status", "vehicles", ["status"])
