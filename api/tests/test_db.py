"""Tests de la base réelle — marqués `db`, exclus par défaut.

Ils exigent un PostgreSQL avec `pgvector` et `pg_trgm`, fourni par l'image du
service `db` :

    docker compose up -d db
    TEST_DATABASE_URL=postgresql+psycopg://assistant_soc:...@127.0.0.1:5432/assistant_soc \\
        uv run pytest -m db -v

Sans `TEST_DATABASE_URL`, les tests sont ignorés (pas d'échec).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

import db
import ingest
from ingest import DOSSIER_DONNEES
from models import TriageResult
from repository import tickets as depot_tickets
from repository import triage as depot_triage

pytestmark = pytest.mark.db

URL_TEST = os.getenv("TEST_DATABASE_URL")
RACINE_API = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def base() -> str:
    """Schéma neuf (migrations Alembic) sur la base de test."""
    if not URL_TEST:
        pytest.skip("TEST_DATABASE_URL absente : tests base ignorés")

    os.environ["DATABASE_URL"] = URL_TEST
    db.oublier_connexion()

    with db.engine().begin() as connexion:
        connexion.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connexion.execute(text("CREATE SCHEMA public"))

    configuration = Config(str(RACINE_API / "alembic.ini"))
    configuration.set_main_option("script_location", str(RACINE_API / "migrations"))
    command.upgrade(configuration, "head")
    yield URL_TEST
    db.oublier_connexion()


def test_les_migrations_creent_le_schema_et_les_extensions(base: str) -> None:
    with db.engine().connect() as connexion:
        tables = set(
            connexion.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
        )
        extensions = set(
            connexion.execute(text("SELECT extname FROM pg_extension")).scalars()
        )

    assert {
        "tickets",
        "cves",
        "runbook_chunks",
        "triage_runs",
        "triage_results",
        "alembic_version",
    } <= tables
    assert {"vector", "pg_trgm"} <= extensions


def test_ingestion_idempotente_et_requetes(base: str) -> None:
    with db.session() as ouverte:
        premier = ingest.ingerer_tout(ouverte, DOSSIER_DONNEES)
    with db.session() as ouverte:
        second = ingest.ingerer_tout(ouverte, DOSSIER_DONNEES)

    assert premier["total_tickets"] == second["total_tickets"] > 0
    assert depot_tickets.compter() == premier["total_tickets"]
    assert depot_tickets.compter(fichier="tickets-30.json") == 30
    assert depot_tickets.compter(fichier="tickets.json") == 500
    assert depot_tickets.fichiers()[0]["nom"] == "tickets-30.json"
    assert depot_tickets.defaut() == "tickets.json"

    trois = depot_tickets.lister(limite=3)
    assert len(trois) == 3
    assert trois[0]["id"] == "TKT-0001"
    # Le JSON renvoyé est celui du fichier, pas une reconstruction.
    assert "missing_cve" in trois[0]

    assert depot_tickets.compter(recherche="SRV-FILE01") >= 1
    assert depot_tickets.lister(fichier="tickets.json", recherche="SRV-FILE01")


def test_triage_persiste_et_survit_a_un_redemarrage(base: str) -> None:
    depot_triage.creer("run-termine", provider="ollama", fichier="tickets.json", total=1)
    rapport = {
        "provider": "ollama",
        "model": "phi4-mini",
        "total": 1,
        "analyses": 1,
        "echecs": 0,
        "fichier_source": "tickets.json",
        "details": [
            {
                "id": "TKT-0001",
                "severite": "HIGH",
                "tokens_in": 12,
                "tokens_out": 34,
                "erreur": None,
                "explication": "KB manquante sur un serveur exposé.",
                "actions": ["Isoler l'hôte"],
                "ameliorations": ["Automatiser le patch management"],
                "confiance": 0.72,
                "duree_ms": 1500,
                "modele": "phi4-mini",
                "reponse": '{"severite": "HIGH"}',
            }
        ],
    }
    ticket = {
        "id": "TKT-0001",
        "host": "SRV-FILE01",
        "category": "Mise à jour manquante",
        "event": "KB manquante",
    }
    depot_triage.terminer("run-termine", rapport, tickets={"TKT-0001": ticket})

    relu = depot_triage.lire("run-termine")
    assert relu is not None
    assert relu["etat"] == "termine"
    assert relu["rapport"]["model"] == "phi4-mini"
    with db.session() as ouverte:
        assert ouverte.scalar(select(func.count()).select_from(TriageResult)) == 1

    # Historique et statistiques lisent le détail complet du ticket.
    historique = depot_triage.historique(severite="HIGH")
    assert historique["total"] == 1
    resultat = historique["resultats"][0]
    assert resultat["ticket_id"] == "TKT-0001"
    assert resultat["hote"] == "SRV-FILE01"
    assert resultat["actions"] == ["Isoler l'hôte"]
    assert resultat["ameliorations"] == ["Automatiser le patch management"]
    assert resultat["confiance"] == 0.72
    assert resultat["provider"] == "ollama"
    assert resultat["date"] is not None
    assert historique["resultats"][0]["ticket"]["host"] == "SRV-FILE01"

    filtre = depot_triage.historique(recherche="SRV-FILE01")
    assert filtre["total"] == 1
    assert depot_triage.historique(recherche="SRV-INEXISTANT")["total"] == 0
    assert depot_triage.historique(severite="LOW")["total"] == 0

    stats = depot_triage.statistiques()
    assert stats["total_tickets"] >= 1
    assert stats["par_severite"]["HIGH"] >= 1
    assert stats["par_provider"]["ollama"] >= 1
    assert stats["top_hotes"][0]["hote"] == "SRV-FILE01"
    assert stats["par_jour"]
    assert stats["tokens_in"] >= 12

    # Un travail en cours ne survit pas au redémarrage : il est marqué échec.
    depot_triage.creer("run-en-cours", provider="gemini", fichier="tickets-30.json", total=5)
    assert depot_triage.en_cours("gemini") is True
    assert depot_triage.interrompre("interrompu par un redémarrage de l'API") >= 1
    assert depot_triage.en_cours("gemini") is False
    marque = depot_triage.lire("run-en-cours")
    assert marque is not None
    assert marque["etat"] == "echec"
    assert "redémarrage" in (marque["erreur"] or "")
