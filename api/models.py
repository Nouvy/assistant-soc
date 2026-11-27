"""Schéma de la base — une table par famille de données.

`tickets` et `cves` conservent le JSON d'origine (`donnees`) en plus des colonnes
utiles aux filtres : l'API et le triage renvoient donc exactement le ticket reçu
de `data/`, sans transformation. Les runbooks sont découpés en morceaux, prêts
pour les embeddings de `api/rag/` (colonne `embedding` alimentée plus tard).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Dimension des embeddings du RAG (Gemini text-embedding-004, Ollama nomic-embed-text).
EMBEDDING_DIM = 768


class Base(DeclarativeBase):
    """Métadonnées partagées par Alembic et l'ingestion."""


class Ticket(Base):
    """Un ticket SOC, tel quel dans `data/tickets*.json`.

    La clé est `(fichier, id)` : `tickets-30.json` est un extrait qui réutilise
    les identifiants de `tickets.json`, les deux jeux doivent donc coexister.
    """

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    fichier: Mapped[str] = mapped_column(String(128), primary_key=True)
    source: Mapped[str | None] = mapped_column(String(128))
    categorie: Mapped[str | None] = mapped_column(String(128))
    hote: Mapped[str | None] = mapped_column(String(128))
    evenement: Mapped[str | None] = mapped_column(Text)
    produit: Mapped[str | None] = mapped_column(String(200))
    horodatage: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cve: Mapped[list[str]] = mapped_column(JSONB, default=list)
    donnees: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Cve(Base):
    """Une CVE, telle quelle dans `data/cve.json`.

    Les champs extraits sont indicatifs : le fichier n'existe pas encore, seule
    la forme `id` + JSON est imposée par l'ingestion.
    """

    __tablename__ = "cves"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text)
    severite: Mapped[str | None] = mapped_column(String(32))
    score: Mapped[float | None] = mapped_column(Float)
    produit: Mapped[str | None] = mapped_column(String(200))
    donnees: Mapped[dict[str, Any]] = mapped_column(JSONB)


class RunbookChunk(Base):
    """Un morceau de runbook markdown, avec son embedding (facultatif)."""

    __tablename__ = "runbook_chunks"
    __table_args__ = (
        UniqueConstraint("runbook", "position", name="uq_runbook_chunks_runbook_position"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    runbook: Mapped[str] = mapped_column(String(200))
    titre: Mapped[str | None] = mapped_column(String(300))
    position: Mapped[int] = mapped_column(Integer)
    contenu: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))


class TriageRun(Base):
    """Une passe de triage : le suivi vit en base, pas en mémoire.

    `GET /triage/{id}` relit cette ligne : un redémarrage de l'API ne perd donc
    plus un travail terminé (et les travaux en cours sont marqués interrompus au
    démarrage suivant).
    """

    __tablename__ = "triage_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    provider: Mapped[str] = mapped_column(String(16))
    fichier: Mapped[str] = mapped_column(String(128))
    etat: Mapped[str] = mapped_column(String(16), default="en_cours")
    faits: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    rapport: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    erreur: Mapped[str | None] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    maj_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TriageResult(Base):
    """Le verdict détaillé d'un ticket : classement, justification, axes d'amélioration.

    Le ticket analysé est recopié (`ticket`) : l'historique reste lisible même si
    les fichiers de `data/` changent ou disparaissent.
    """

    __tablename__ = "triage_results"
    __table_args__ = (
        UniqueConstraint("run_id", "ticket_id", name="uq_triage_results_run_ticket"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("triage_runs.id", ondelete="CASCADE"), index=True
    )
    ticket_id: Mapped[str] = mapped_column(String(64))
    severite: Mapped[str] = mapped_column(String(16))
    modele: Mapped[str | None] = mapped_column(String(64))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    erreur: Mapped[str | None] = mapped_column(Text)

    # Détail de l'analyse, repris de la réponse structurée du modèle.
    fichier: Mapped[str | None] = mapped_column(String(128))
    hote: Mapped[str | None] = mapped_column(String(128))
    categorie: Mapped[str | None] = mapped_column(String(128))
    evenement: Mapped[str | None] = mapped_column(Text)
    explication: Mapped[str | None] = mapped_column(Text)
    actions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    ameliorations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    confiance: Mapped[float | None] = mapped_column(Float)
    duree_ms: Mapped[int] = mapped_column(Integer, default=0)
    reponse: Mapped[str | None] = mapped_column(Text)
    ticket: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
