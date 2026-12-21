"""Crée les tables du module entretiens (BE-08).

Revision ID: 0002_entretiens
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_entretiens"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "availability_slots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("debut", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=False),
        sa.Column("disponible", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("fin > debut", name="ck_availability_slots_interval"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_availability_slots_user_id", "availability_slots", ["user_id"])
    op.create_index(
        "ix_availability_slots_user_interval",
        "availability_slots",
        ["user_id", "debut", "fin"],
    )

    op.create_table(
        "entretiens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("candidature_id", sa.Integer(), nullable=False),
        sa.Column("offre_id", sa.Integer(), nullable=True),
        sa.Column("offre_version_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("duree_minutes", sa.Integer(), nullable=False),
        sa.Column("modalite", sa.String(length=16), nullable=False),
        sa.Column("lieu_ou_lien", sa.String(length=500), nullable=False),
        sa.Column("debut", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "statut", sa.String(length=32), server_default=sa.text("'PROPOSE'"), nullable=False
        ),
        sa.Column("consignes_candidat", sa.Text(), nullable=True),
        sa.Column("organise_par", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("fin > debut", name="ck_entretiens_interval"),
        sa.CheckConstraint("duree_minutes > 0", name="ck_entretiens_duree_positive"),
        sa.CheckConstraint(
            "type IN ('rh', 'technique', 'manager', 'test', 'mise_en_situation')",
            name="ck_entretiens_type",
        ),
        sa.CheckConstraint("modalite IN ('presentiel', 'visio')", name="ck_entretiens_modalite"),
        sa.CheckConstraint(
            "statut IN ('PROPOSE', 'CONFIRME', 'REPORT_A_TRAITER', "
            "'REPROGRAMME', 'REALISE', 'ANNULE')",
            name="ck_entretiens_statut",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_entretiens_candidature_id", "entretiens", ["candidature_id"])
    op.create_index("ix_entretiens_debut", "entretiens", ["debut"])
    op.create_index("ix_entretiens_debut_statut", "entretiens", ["debut", "statut"])
    op.create_index("ix_entretiens_offre_id", "entretiens", ["offre_id"])
    op.create_index("ix_entretiens_offre_statut", "entretiens", ["offre_id", "statut"])
    op.create_index("ix_entretiens_offre_version_id", "entretiens", ["offre_version_id"])
    op.create_index("ix_entretiens_organise_par", "entretiens", ["organise_par"])
    op.create_index("ix_entretiens_statut", "entretiens", ["statut"])

    op.create_table(
        "proposed_slots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entretien_id", sa.Integer(), nullable=False),
        sa.Column("debut", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "statut", sa.String(length=16), server_default=sa.text("'PROPOSE'"), nullable=False
        ),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("fin > debut", name="ck_proposed_slots_interval"),
        sa.CheckConstraint(
            "statut IN ('PROPOSE', 'ACCEPTE', 'REFUSE', 'EXPIRE')",
            name="ck_proposed_slots_statut",
        ),
        sa.ForeignKeyConstraint(["entretien_id"], ["entretiens.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proposed_slots_entretien_id", "proposed_slots", ["entretien_id"])
    op.create_index(
        "ix_proposed_slots_entretien_statut",
        "proposed_slots",
        ["entretien_id", "statut"],
    )

    op.create_table(
        "evaluation_assignments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entretien_id", sa.Integer(), nullable=False),
        sa.Column("evaluator_id", sa.Integer(), nullable=False),
        sa.Column(
            "critere_ids",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "questions_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'ASSIGNEE'"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ASSIGNEE', 'EN_COURS', 'SOUMISE', 'REVOQUEE')",
            name="ck_evaluation_assignments_status",
        ),
        sa.ForeignKeyConstraint(["entretien_id"], ["entretiens.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_evaluation_assignments_entretien_id",
        "evaluation_assignments",
        ["entretien_id"],
    )
    op.create_index(
        "ix_evaluation_assignments_evaluator_id",
        "evaluation_assignments",
        ["evaluator_id"],
    )
    op.create_index(
        "ix_evaluation_assignments_evaluator_status",
        "evaluation_assignments",
        ["evaluator_id", "status"],
    )

    op.create_table(
        "candidate_slot_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entretien_id", sa.Integer(), nullable=False),
        sa.Column("candidat_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["entretien_id"], ["entretiens.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_candidate_slot_tokens_candidat_id",
        "candidate_slot_tokens",
        ["candidat_id"],
    )
    op.create_index(
        "ix_candidate_slot_tokens_entretien_id",
        "candidate_slot_tokens",
        ["entretien_id"],
    )
    op.create_index(
        "ix_candidate_slot_tokens_token_hash",
        "candidate_slot_tokens",
        ["token_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_candidate_slot_tokens_token_hash", table_name="candidate_slot_tokens")
    op.drop_index("ix_candidate_slot_tokens_entretien_id", table_name="candidate_slot_tokens")
    op.drop_index("ix_candidate_slot_tokens_candidat_id", table_name="candidate_slot_tokens")
    op.drop_table("candidate_slot_tokens")

    op.drop_index(
        "ix_evaluation_assignments_evaluator_status",
        table_name="evaluation_assignments",
    )
    op.drop_index("ix_evaluation_assignments_evaluator_id", table_name="evaluation_assignments")
    op.drop_index("ix_evaluation_assignments_entretien_id", table_name="evaluation_assignments")
    op.drop_table("evaluation_assignments")

    op.drop_index("ix_proposed_slots_entretien_statut", table_name="proposed_slots")
    op.drop_index("ix_proposed_slots_entretien_id", table_name="proposed_slots")
    op.drop_table("proposed_slots")

    op.drop_index("ix_entretiens_statut", table_name="entretiens")
    op.drop_index("ix_entretiens_organise_par", table_name="entretiens")
    op.drop_index("ix_entretiens_offre_version_id", table_name="entretiens")
    op.drop_index("ix_entretiens_offre_statut", table_name="entretiens")
    op.drop_index("ix_entretiens_offre_id", table_name="entretiens")
    op.drop_index("ix_entretiens_debut_statut", table_name="entretiens")
    op.drop_index("ix_entretiens_debut", table_name="entretiens")
    op.drop_index("ix_entretiens_candidature_id", table_name="entretiens")
    op.drop_table("entretiens")

    op.drop_index("ix_availability_slots_user_interval", table_name="availability_slots")
    op.drop_index("ix_availability_slots_user_id", table_name="availability_slots")
    op.drop_table("availability_slots")
