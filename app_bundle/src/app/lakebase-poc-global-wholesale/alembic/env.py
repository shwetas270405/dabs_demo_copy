"""
Alembic environment for the Global Wholesale Supply POC.

Connection order:
  1. DATABASE_URL environment variable (Databricks Apps injects the Lakebase
     connection automatically; test runs point it at a scratch database).
  2. sqlalchemy.url from alembic.ini (placeholder / offline use).

Works with both drivers used in this POC:
  - psycopg2 (app container): sslmode=require lives in the URL itself.
  - pg8000 (serverless notebooks, where psycopg2 crashes): SQLAlchemy's
    pg8000 dialect needs an SSL context passed via connect_args instead.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

# Make models.py (one folder up from alembic/) importable.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from models import Base  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = get_url()
    is_pg8000 = url.startswith("postgresql+pg8000")
    engine = create_engine(
        url,
        connect_args={"ssl_context": True} if is_pg8000 else {},
        pool_pre_ping=True,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
