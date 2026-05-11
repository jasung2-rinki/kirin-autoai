"""initial schema — 8 tables for cert-expiry-system MVP

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-11

설계서 7장 기준으로 8개 테이블을 손으로 작성한다. (autogenerate 사용 금지)

원칙:
- JSON 컬럼(aliases, required_fields, keywords, extraction_json, corrected_json, rule_value)은
  SQLAlchemy 의 dialect-agnostic ``sa.JSON`` 사용. JSONB 같은 Postgres-only 타입 금지.
- Boolean server_default 는 ``sa.true()`` / ``sa.false()`` 로 SQLite/Postgres 양쪽 호환.
- 모든 외래키/인덱스/유니크/nullable/default 를 명시적으로 선언.
- document_types seed 는 migration 에 넣지 않는다. ``app.seeds.seed_runner`` 가 담당.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ----- companies -----
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("canonical_name", sa.String(length=255), nullable=False),
        sa.Column("business_number", sa.String(length=32), nullable=True),
        sa.Column("aliases", sa.JSON(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_companies_canonical_name", "companies", ["canonical_name"])
    op.create_index("ix_companies_business_number", "companies", ["business_number"])

    # ----- document_types -----
    op.create_table(
        "document_types",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column(
            "is_long_term_certification",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("default_validity_days", sa.Integer(), nullable=True),
        sa.Column("renewal_start_days_before_expiry", sa.Integer(), nullable=True),
        sa.Column("required_fields", sa.JSON(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("code", name="uq_document_types_code"),
    )
    op.create_index("ix_document_types_code", "document_types", ["code"])

    # ----- document_files -----
    op.create_table(
        "document_files",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("original_filename", sa.String(length=512), nullable=False),
        sa.Column("stored_path", sa.String(length=1024), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("uploaded_by", sa.String(length=128), nullable=True),
        sa.Column(
            "upload_status",
            sa.String(length=32),
            nullable=False,
            server_default="uploaded",
        ),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column("ocr_pages", sa.JSON(), nullable=True),
        sa.Column("extraction_json", sa.JSON(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_document_files_file_sha256", "document_files", ["file_sha256"])
    op.create_index("ix_document_files_upload_status", "document_files", ["upload_status"])

    # ----- certification_documents -----
    op.create_table(
        "certification_documents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="RESTRICT", name="fk_cert_doc_company"),
            nullable=False,
        ),
        sa.Column(
            "document_type_id",
            sa.Integer(),
            sa.ForeignKey(
                "document_types.id", ondelete="RESTRICT", name="fk_cert_doc_type"
            ),
            nullable=False,
        ),
        sa.Column(
            "document_file_id",
            sa.Integer(),
            sa.ForeignKey(
                "document_files.id", ondelete="RESTRICT", name="fk_cert_doc_file"
            ),
            nullable=False,
        ),
        sa.Column("document_name", sa.String(length=256), nullable=False),
        sa.Column("company_name_extracted", sa.String(length=255), nullable=True),
        sa.Column("business_number_extracted", sa.String(length=32), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("certificate_number", sa.String(length=128), nullable=True),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("product_item", sa.String(length=256), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "is_latest",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_certification_documents_company_id", "certification_documents", ["company_id"]
    )
    op.create_index(
        "ix_certification_documents_document_type_id",
        "certification_documents",
        ["document_type_id"],
    )
    op.create_index(
        "ix_certification_documents_expiry_date", "certification_documents", ["expiry_date"]
    )
    op.create_index(
        "ix_certification_documents_status", "certification_documents", ["status"]
    )
    op.create_index(
        "ix_certification_documents_is_latest", "certification_documents", ["is_latest"]
    )
    # 최신본 조회 가속: 회사 × 문서종류 × 품목 × is_latest
    op.create_index(
        "ix_cert_doc_latest_lookup",
        "certification_documents",
        ["company_id", "document_type_id", "product_item", "is_latest"],
    )

    # ----- document_review_queue -----
    op.create_table(
        "document_review_queue",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_file_id",
            sa.Integer(),
            sa.ForeignKey(
                "document_files.id", ondelete="CASCADE", name="fk_review_file"
            ),
            nullable=False,
        ),
        sa.Column("extracted_json", sa.JSON(), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("confirmed_by", sa.String(length=128), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("corrected_json", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_review_queue_document_file_id", "document_review_queue", ["document_file_id"]
    )
    op.create_index(
        "ix_review_queue_review_status", "document_review_queue", ["review_status"]
    )

    # ----- expiry_alerts -----
    op.create_table(
        "expiry_alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "certification_document_id",
            sa.Integer(),
            sa.ForeignKey(
                "certification_documents.id",
                ondelete="CASCADE",
                name="fk_alert_cert_doc",
            ),
            nullable=False,
        ),
        sa.Column("alert_type", sa.String(length=16), nullable=False),
        sa.Column("alert_date", sa.Date(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="pending"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_expiry_alerts_certification_document_id",
        "expiry_alerts",
        ["certification_document_id"],
    )
    op.create_index("ix_expiry_alerts_alert_date", "expiry_alerts", ["alert_date"])
    op.create_index("ix_expiry_alerts_status", "expiry_alerts", ["status"])

    # ----- renewal_tasks -----
    op.create_table(
        "renewal_tasks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "certification_document_id",
            sa.Integer(),
            sa.ForeignKey(
                "certification_documents.id",
                ondelete="CASCADE",
                name="fk_renewal_cert_doc",
            ),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="RESTRICT", name="fk_renewal_company"),
            nullable=False,
        ),
        sa.Column(
            "document_type_id",
            sa.Integer(),
            sa.ForeignKey(
                "document_types.id", ondelete="RESTRICT", name="fk_renewal_type"
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="pending"
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "completed_by_document_id",
            sa.Integer(),
            sa.ForeignKey(
                "certification_documents.id",
                ondelete="SET NULL",
                name="fk_renewal_completed_by",
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_renewal_tasks_certification_document_id",
        "renewal_tasks",
        ["certification_document_id"],
    )
    op.create_index("ix_renewal_tasks_company_id", "renewal_tasks", ["company_id"])
    op.create_index("ix_renewal_tasks_status", "renewal_tasks", ["status"])

    # ----- system_rules -----
    op.create_table(
        "system_rules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("rule_key", sa.String(length=128), nullable=False),
        sa.Column("rule_value", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("rule_key", name="uq_system_rules_rule_key"),
    )
    op.create_index("ix_system_rules_rule_key", "system_rules", ["rule_key"])


def downgrade() -> None:
    # FK 의존 역순으로 drop
    op.drop_index("ix_system_rules_rule_key", table_name="system_rules")
    op.drop_table("system_rules")

    op.drop_index("ix_renewal_tasks_status", table_name="renewal_tasks")
    op.drop_index("ix_renewal_tasks_company_id", table_name="renewal_tasks")
    op.drop_index(
        "ix_renewal_tasks_certification_document_id", table_name="renewal_tasks"
    )
    op.drop_table("renewal_tasks")

    op.drop_index("ix_expiry_alerts_status", table_name="expiry_alerts")
    op.drop_index("ix_expiry_alerts_alert_date", table_name="expiry_alerts")
    op.drop_index(
        "ix_expiry_alerts_certification_document_id", table_name="expiry_alerts"
    )
    op.drop_table("expiry_alerts")

    op.drop_index("ix_review_queue_review_status", table_name="document_review_queue")
    op.drop_index("ix_review_queue_document_file_id", table_name="document_review_queue")
    op.drop_table("document_review_queue")

    op.drop_index(
        "ix_cert_doc_latest_lookup", table_name="certification_documents"
    )
    op.drop_index(
        "ix_certification_documents_is_latest", table_name="certification_documents"
    )
    op.drop_index(
        "ix_certification_documents_status", table_name="certification_documents"
    )
    op.drop_index(
        "ix_certification_documents_expiry_date", table_name="certification_documents"
    )
    op.drop_index(
        "ix_certification_documents_document_type_id",
        table_name="certification_documents",
    )
    op.drop_index(
        "ix_certification_documents_company_id", table_name="certification_documents"
    )
    op.drop_table("certification_documents")

    op.drop_index("ix_document_files_upload_status", table_name="document_files")
    op.drop_index("ix_document_files_file_sha256", table_name="document_files")
    op.drop_table("document_files")

    op.drop_index("ix_document_types_code", table_name="document_types")
    op.drop_table("document_types")

    op.drop_index("ix_companies_business_number", table_name="companies")
    op.drop_index("ix_companies_canonical_name", table_name="companies")
    op.drop_table("companies")
