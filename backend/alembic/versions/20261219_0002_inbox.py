"""Persistent invoice inbox and simulated ERP staging receipts."""

import sqlalchemy as sa
from alembic import op

revision = "20261219_0002"
down_revision = "20260401_0001"


def upgrade() -> None:
    op.create_table(
        "upload_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor", sa.String(100), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), index=True, nullable=False),
        sa.Column("payload", sa.LargeBinary),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id")),
        sa.Column("error", sa.String(160)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        if_not_exists=True,
    )
    op.create_table(
        "erp_receipts",
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("erp_receipts")
    op.drop_table("upload_jobs")
