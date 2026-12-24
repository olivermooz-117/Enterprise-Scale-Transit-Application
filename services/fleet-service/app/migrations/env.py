from alembic import context
from sqlalchemy import create_engine

engine = create_engine(context.config.get_main_option("sqlalchemy.url"))
with engine.connect() as connection:
    # Each service tracks its own history, so they can share a database.
    context.configure(connection=connection, version_table="fleet_alembic_version")
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
