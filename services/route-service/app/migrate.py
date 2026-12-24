from pathlib import Path

from alembic import command
from alembic.config import Config

from .db import DATABASE_URL


def upgrade():
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    config.set_main_option("sqlalchemy.url", DATABASE_URL.replace("%", "%%"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade()
