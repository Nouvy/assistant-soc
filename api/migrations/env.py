"""Environnement Alembic — URL reprise de `db.database_url()`.

`sqlalchemy.url` du fichier `alembic.ini` reste vide : la variable
`DATABASE_URL` du `.env` racine (ou de l'environnement du conteneur) est la
seule source, comme pour le reste de l'API.
"""

from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Alembic est lancé depuis `api/` : le dossier doit être importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import db  # noqa: E402
from models import Base  # noqa: E402,F401  (peuple les métadonnées)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Une URL posée par l'appelant (tests) est prioritaire ; sinon celle de l'API.
url = config.get_main_option("sqlalchemy.url") or db.database_url()
config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = url
    connectable = engine_from_config(
        configuration, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, compare_type=True
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
