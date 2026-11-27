"""Accès PostgreSQL — un seul point d'entrée pour la connexion.

La base est le service `db` du `docker-compose.yml` (image
`pgvector/pgvector:pg17`). L'URL vient de `DATABASE_URL` (`.env` racine, ou
environnement du conteneur) ; le défaut vise un Postgres local de développement.
Aucun identifiant n'est écrit en dur dans le code : le mot de passe est généré
par Terraform ou fourni dans `.env`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

# Un seul `.env`, à la racine du dépôt (cf. AGENTS.md).
# api/db.py -> parents[0]=api, [1]=racine.
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)

DATABASE_URL_VAR = "DATABASE_URL"
# Hôte 127.0.0.1 : développement hors Docker. En compose, l'hôte est `db`.
DATABASE_URL_DEFAULT = (
    "postgresql+psycopg://assistant_soc:assistant_soc@127.0.0.1:5432/assistant_soc"
)


def database_url() -> str:
    """URL de la base, jamais affichée telle quelle (elle contient un mot de passe)."""
    return os.getenv(DATABASE_URL_VAR) or DATABASE_URL_DEFAULT


@lru_cache(maxsize=1)
def engine() -> Engine:
    """Moteur SQLAlchemy, créé à la première utilisation.

    `pool_pre_ping` évite de servir une connexion morte après un redémarrage du
    conteneur `db` ; `connect_timeout` borne l'attente quand la base est arrêtée
    (l'API répond alors 503 au lieu de pendre).
    """
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5},
    )


@lru_cache(maxsize=1)
def _fabrique() -> sessionmaker[Session]:
    return sessionmaker(bind=engine(), expire_on_commit=False)


@contextmanager
def session() -> Iterator[Session]:
    """Session courte : commit si tout va bien, rollback sinon, fermeture toujours."""
    with _fabrique()() as ouverture:
        try:
            yield ouverture
            ouverture.commit()
        except Exception:
            ouverture.rollback()
            raise


def oublier_connexion() -> None:
    """Oublie le moteur en cache (tests, changement d'URL à chaud)."""
    if engine.cache_info().currsize:
        engine().dispose()
    engine.cache_clear()
    _fabrique.cache_clear()
