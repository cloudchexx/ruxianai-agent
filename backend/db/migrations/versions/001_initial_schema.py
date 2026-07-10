"""Create initial schema: all 9 domain tables.

Revision ID: 001
Revises: None
Create Date: 2026-07-09
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── patients ─────────────────────────────────────────────────────────────
    op.create_table(
        "patients",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("patient_code", sa.String(50), unique=True, nullable=False),
        sa.Column("age", sa.Integer(), sa.CheckConstraint("age >= 0 AND age <= 120"), nullable=True),
        sa.Column("gender", sa.String(10), nullable=False, server_default=sa.text("'female'")),
        sa.Column("breast_density", sa.String(10), nullable=True),
        sa.Column("medical_history", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── studies ──────────────────────────────────────────────────────────────
    op.create_table(
        "studies",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("patient_id", postgresql.UUID(), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("study_date", sa.Date(), nullable=False),
        sa.Column("modality", sa.String(10), nullable=False, server_default=sa.text("'MG'")),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'uploaded'")),
        sa.Column("clinical_info", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("stage1_risk", sa.String(20), nullable=True),
        sa.Column("birads_overall", sa.String(3), nullable=True),
        sa.Column("malignancy_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── images ───────────────────────────────────────────────────────────────
    op.create_table(
        "images",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("study_id", postgresql.UUID(), sa.ForeignKey("studies.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "view", sa.String(10),
            sa.CheckConstraint("view IN ('L-CC','R-CC','L-MLO','R-MLO')"),
            nullable=False,
        ),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=True),
        sa.Column("mime_type", sa.String(50), nullable=False, server_default=sa.text("'application/dicom'")),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("pixel_spacing_mm", sa.Float(), nullable=True),
        sa.Column("bits_stored", sa.Integer(), nullable=False, server_default=sa.text("'12'")),
        sa.Column("window_center", sa.Float(), nullable=True),
        sa.Column("window_width", sa.Float(), nullable=True),
        sa.Column("laterality", sa.String(10), nullable=True),
        sa.Column("dicom_tags", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("study_id", "view", name="uq_study_view"),
    )

    # ── diagnoses ────────────────────────────────────────────────────────────
    op.create_table(
        "diagnoses",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("study_id", postgresql.UUID(), sa.ForeignKey("studies.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("model_version", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("stage1_risk", sa.String(20), nullable=True),
        sa.Column("stage1_confidence", sa.Float(), nullable=True),
        sa.Column("stage1_uncertainty", sa.Float(), nullable=True),
        sa.Column("stage1_latency_ms", sa.Integer(), nullable=True),
        sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("malignancy_score", sa.Float(), nullable=True),
        sa.Column("birads_overall", sa.String(3), nullable=True),
        sa.Column("fusion_prob", sa.Float(), nullable=True),
        sa.Column("global_prob", sa.Float(), nullable=True),
        sa.Column("local_prob", sa.Float(), nullable=True),
        sa.Column("cam_prob", sa.Float(), nullable=True),
        sa.Column("stage2_latency_ms", sa.Integer(), nullable=True),
        sa.Column("lesions_json", sa.JSON(), nullable=True),
        sa.Column("contralateral_comparison", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── annotations ──────────────────────────────────────────────────────────
    op.create_table(
        "annotations",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("study_id", postgresql.UUID(), sa.ForeignKey("studies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("diagnosis_id", postgresql.UUID(), sa.ForeignKey("diagnoses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("image_id", postgresql.UUID(), sa.ForeignKey("images.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "created_by", sa.String(20),
            sa.CheckConstraint("created_by IN ('AI','doctor')"),
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(15),
            sa.CheckConstraint("status IN ('proposed','confirmed','rejected','modified')"),
            nullable=False, server_default=sa.text("'proposed'"),
        ),
        sa.Column("parent_id", postgresql.UUID(), sa.ForeignKey("annotations.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "geometry_type", sa.String(10),
            sa.CheckConstraint("geometry_type IN ('bbox','polygon','point')"),
            nullable=False,
        ),
        sa.Column("coordinates", sa.JSON(), nullable=False),
        sa.Column(
            "finding_type", sa.String(30),
            sa.CheckConstraint("finding_type IN ('mass','calcification','asymmetry','architectural_distortion')"),
            nullable=True,
        ),
        sa.Column("birads", sa.String(3), nullable=True),
        sa.Column(
            "suspicion_level", sa.String(10),
            sa.CheckConstraint("suspicion_level IN ('low','moderate','high')"),
            nullable=True,
        ),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("'1'")),
        sa.Column("modified_by", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── conversations ────────────────────────────────────────────────────────
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("study_id", postgresql.UUID(), sa.ForeignKey("studies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", postgresql.UUID(), nullable=False),
        sa.Column(
            "role", sa.String(10),
            sa.CheckConstraint("role IN ('user','agent','system')"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("intent_parsed", sa.JSON(), nullable=True),
        sa.Column("actions_taken", sa.JSON(), nullable=True),
        sa.Column("guardrail_hits", sa.JSON(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── reports ──────────────────────────────────────────────────────────────
    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("study_id", postgresql.UUID(), sa.ForeignKey("studies.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("diagnosis_id", postgresql.UUID(), sa.ForeignKey("diagnoses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("'1'")),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("content_structured", sa.JSON(), nullable=True),
        sa.Column(
            "status", sa.String(15),
            sa.CheckConstraint("status IN ('draft','reviewed','signed')"),
            nullable=False, server_default=sa.text("'draft'"),
        ),
        sa.Column("reviewed_by", sa.String(50), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # ── model_versions ───────────────────────────────────────────────────────
    op.create_table(
        "model_versions",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("model_name", sa.String(50), nullable=False),
        sa.Column("version", sa.String(20), nullable=False),
        sa.Column("checkpoint_path", sa.String(500), nullable=True),
        sa.Column("config_json", sa.JSON(), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("model_name", "version", name="uq_model_version"),
    )

    # ── audit_logs ───────────────────────────────────────────────────────────
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.String(50), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("resource_type", sa.String(30), nullable=False),
        sa.Column("resource_id", postgresql.UUID(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    """Drop all tables in reverse dependency order."""
    op.drop_table("audit_logs")
    op.drop_table("model_versions")
    op.drop_table("reports")
    op.drop_table("conversations")
    op.drop_table("annotations")
    op.drop_table("diagnoses")
    op.drop_table("images")
    op.drop_table("studies")
    op.drop_table("patients")
