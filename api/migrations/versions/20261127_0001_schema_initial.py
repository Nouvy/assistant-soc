"""schéma initial : tickets, CVE, morceaux de runbook, triage persisté

Revision ID: 20261127_0001
Revises:
Create Date: 2026-11-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "20261127_0001"
down_revision = None
branch_labels = None
depends_on = None

EMBEDDING_DIM = 768


def upgrade() -> None:
    # `vector` pour les embeddings du RAG, `pg_trgm` pour la recherche plein
    # texte sur les runbooks. Les deux extensions sont fournies par l'image
    # `pgvector/pgvector:pg17`.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "tickets",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("fichier", sa.String(length=128), nullable=False),
        sa.Column("source", sa.String(length=128), nullable=True),
        sa.Column("categorie", sa.String(length=128), nullable=True),
        sa.Column("hote", sa.String(length=128), nullable=True),
        sa.Column("evenement", sa.Text(), nullable=True),
        sa.Column("produit", sa.String(length=200), nullable=True),
        sa.Column("horodatage", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cve",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "donnees",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("fichier", "id", name="pk_tickets"),
    )
    op.create_index("ix_tickets_fichier", "tickets", ["fichier"])
    op.create_index("ix_tickets_categorie", "tickets", ["categorie"])
    op.create_index("ix_tickets_hote", "tickets", ["hote"])
    op.create_index(
        "ix_tickets_evenement_trgm",
        "tickets",
        ["evenement"],
        postgresql_using="gin",
        postgresql_ops={"evenement": "gin_trgm_ops"},
    )

    op.create_table(
        "cves",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severite", sa.String(length=32), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("produit", sa.String(length=200), nullable=True),
        sa.Column(
            "donnees",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cves"),
    )

    op.create_table(
        "runbook_chunks",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("runbook", sa.String(length=200), nullable=False),
        sa.Column("titre", sa.String(length=300), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("contenu", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_runbook_chunks"),
        sa.UniqueConstraint(
            "runbook", "position", name="uq_runbook_chunks_runbook_position"
        ),
    )
    op.create_index("ix_runbook_chunks_runbook", "runbook_chunks", ["runbook"])
    # Recherche vectorielle (similarité cosinus) et plein texte trigramme.
    op.execute(
        "CREATE INDEX ix_runbook_chunks_embedding ON runbook_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX ix_runbook_chunks_contenu_trgm ON runbook_chunks "
        "USING gin (contenu gin_trgm_ops)"
    )

    op.create_table(
        "triage_runs",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("fichier", sa.String(length=128), nullable=False),
        sa.Column("etat", sa.String(length=16), nullable=False),
        sa.Column("faits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rapport", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("erreur", sa.Text(), nullable=True),
        sa.Column(
            "cree_le",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "maj_le",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_triage_runs"),
    )
    op.create_index("ix_triage_runs_provider", "triage_runs", ["provider"])
    op.create_index("ix_triage_runs_etat", "triage_runs", ["etat"])

    op.create_table(
        "triage_results",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("ticket_id", sa.String(length=64), nullable=False),
        sa.Column("severite", sa.String(length=16), nullable=False),
        sa.Column("modele", sa.String(length=64), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("erreur", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"], ["triage_runs.id"], name="fk_triage_results_run", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_triage_results"),
        sa.UniqueConstraint("run_id", "ticket_id", name="uq_triage_results_run_ticket"),
    )
    op.create_index("ix_triage_results_run_id", "triage_results", ["run_id"])


def downgrade() -> None:
    op.drop_table("triage_results")
    op.drop_table("triage_runs")
    op.drop_table("runbook_chunks")
    op.drop_table("cves")
    op.drop_table("tickets")
