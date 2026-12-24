"""stops, routes and trips"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "stops",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("latitude", sa.Float, nullable=False),
        sa.Column("longitude", sa.Float, nullable=False),
    )
    op.create_table(
        "routes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(10), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
    )
    op.create_table(
        "route_stops",
        sa.Column(
            "route_id", sa.Integer, sa.ForeignKey("routes.id"), primary_key=True
        ),
        sa.Column("position", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("stop_id", sa.Integer, sa.ForeignKey("stops.id"), nullable=False),
        sa.Column("offset_minutes", sa.Integer, nullable=False),
    )
    op.create_table(
        "trips",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("route_id", sa.Integer, sa.ForeignKey("routes.id"), nullable=False),
        sa.Column("vehicle_id", sa.Integer, nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_trip_times"),
    )
    op.create_index("ix_trips_vehicle", "trips", ["vehicle_id"])
    if op.get_bind().dialect.name == "postgresql":
        # The database itself refuses to double-book a vehicle.
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute(
            "ALTER TABLE trips ADD CONSTRAINT ex_trip_vehicle_overlap "
            "EXCLUDE USING gist "
            "(vehicle_id WITH =, tstzrange(starts_at, ends_at) WITH &&)"
        )
