"""détail complet par ticket analysé

Revision ID: 20261127_0002
Revises: 20261127_0001
Create Date: 2026-11-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261127_0002"
down_revision = "20261127_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("triage_results", sa.Column("fichier", sa.String(length=128)))
    op.add_column("triage_results", sa.Column("hote", sa.String(length=128)))
    op.add_column("triage_results", sa.Column("categorie", sa.String(length=128)))
    op.add_column("triage_results", sa.Column("evenement", sa.Text()))
    op.add_column("triage_results", sa.Column("explication", sa.Text()))
    op.add_column(
        "triage_results",
        sa.Column(
            "actions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "triage_results",
        sa.Column(
            "ameliorations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("triage_results", sa.Column("confiance", sa.Float()))
    op.add_column(
        "triage_results",
        sa.Column("duree_ms", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("triage_results", sa.Column("reponse", sa.Text()))
    op.add_column(
        "triage_results",
        sa.Column("ticket", postgresql.JSONB(astext_type=sa.Text())),
    )

    op.create_index("ix_triage_results_severite", "triage_results", ["severite"])
    op.create_index("ix_triage_results_ticket_id", "triage_results", ["ticket_id"])
    op.create_index("ix_triage_results_fichier", "triage_results", ["fichier"])


def downgrade() -> None:
    op.drop_index("ix_triage_results_fichier", table_name="triage_results")
    op.drop_index("ix_triage_results_ticket_id", table_name="triage_results")
    op.drop_index("ix_triage_results_severite", table_name="triage_results")
    for colonne in (
        "ticket",
        "reponse",
        "duree_ms",
        "confiance",
        "ameliorations",
        "actions",
        "explication",
        "evenement",
        "categorie",
        "hote",
        "fichier",
    ):
        op.drop_column("triage_results", colonne)
