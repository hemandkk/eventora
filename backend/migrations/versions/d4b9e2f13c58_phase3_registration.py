"""phase3_registration

Revision ID: d4b9e2f13c58
Revises: c3a8f1d02b47
Create Date: 2026-12-21 22:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4b9e2f13c58"
down_revision: str | None = "c3a8f1d02b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "attendees",
    "attendee_profiles",
    "attendee_notes",
    "attendee_consents",
    "attendee_match_candidates",
    "attendee_merges",
    "registration_packages",
    "package_entitlements",
    "registration_forms",
    "form_versions",
    "form_fields",
    "registrations",
    "registration_participants",
    "form_responses",
    "registration_status_history",
    "import_jobs",
    "import_rows",
    "import_templates",
    "external_identities",
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "attendees",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("attendee_code", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("merged_into_attendee_id", sa.UUID(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["merged_into_attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "attendee_code"),
        sa.UniqueConstraint("event_id", "id"),
    )
    op.create_index(op.f("ix_attendees_attendee_code"), "attendees", ["attendee_code"], unique=False)
    op.create_index(op.f("ix_attendees_event_id"), "attendees", ["event_id"], unique=False)
    op.create_index(op.f("ix_attendees_organization_id"), "attendees", ["organization_id"], unique=False)
    op.create_index(op.f("ix_attendees_status"), "attendees", ["status"], unique=False)

    op.create_table(
        "attendee_profiles",
        sa.Column("attendee_id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("email_normalized", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("phone_normalized", sa.String(length=40), nullable=True),
        sa.Column("company", sa.String(length=200), nullable=True),
        sa.Column("designation", sa.String(length=160), nullable=True),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("photo_key", sa.String(length=500), nullable=True),
        sa.Column("custom_attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attendee_id"),
    )
    op.create_index(op.f("ix_attendee_profiles_attendee_id"), "attendee_profiles", ["attendee_id"], unique=False)
    op.create_index(op.f("ix_attendee_profiles_event_id"), "attendee_profiles", ["event_id"], unique=False)
    op.create_index(op.f("ix_attendee_profiles_organization_id"), "attendee_profiles", ["organization_id"], unique=False)
    op.create_index("ix_attendee_profiles_event_email", "attendee_profiles", ["event_id", "email_normalized"])
    op.create_index("ix_attendee_profiles_event_phone", "attendee_profiles", ["event_id", "phone_normalized"])

    op.create_table(
        "attendee_notes",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("attendee_id", sa.UUID(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_attendee_notes_attendee_id"), "attendee_notes", ["attendee_id"], unique=False)
    op.create_index(op.f("ix_attendee_notes_event_id"), "attendee_notes", ["event_id"], unique=False)
    op.create_index(op.f("ix_attendee_notes_organization_id"), "attendee_notes", ["organization_id"], unique=False)

    op.create_table(
        "attendee_consents",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("attendee_id", sa.UUID(), nullable=False),
        sa.Column("consent_type", sa.String(length=40), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=80), nullable=True),
        sa.Column("policy_version", sa.String(length=40), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attendee_id", "consent_type"),
    )
    op.create_index(op.f("ix_attendee_consents_attendee_id"), "attendee_consents", ["attendee_id"], unique=False)
    op.create_index(op.f("ix_attendee_consents_event_id"), "attendee_consents", ["event_id"], unique=False)
    op.create_index(op.f("ix_attendee_consents_organization_id"), "attendee_consents", ["organization_id"], unique=False)

    op.create_table(
        "attendee_match_candidates",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("left_attendee_id", sa.UUID(), nullable=False),
        sa.Column("right_attendee_id", sa.UUID(), nullable=False),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["left_attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["right_attendee_id"], ["attendees.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_attendee_match_candidates_event_id"), "attendee_match_candidates", ["event_id"])
    op.create_index(op.f("ix_attendee_match_candidates_left_attendee_id"), "attendee_match_candidates", ["left_attendee_id"])
    op.create_index(op.f("ix_attendee_match_candidates_organization_id"), "attendee_match_candidates", ["organization_id"])
    op.create_index(op.f("ix_attendee_match_candidates_right_attendee_id"), "attendee_match_candidates", ["right_attendee_id"])
    op.create_index(op.f("ix_attendee_match_candidates_status"), "attendee_match_candidates", ["status"])

    op.create_table(
        "attendee_merges",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("source_attendee_id", sa.UUID(), nullable=False),
        sa.Column("target_attendee_id", sa.UUID(), nullable=False),
        sa.Column("merged_by", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["merged_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["source_attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["target_attendee_id"], ["attendees.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_attendee_merges_event_id"), "attendee_merges", ["event_id"])
    op.create_index(op.f("ix_attendee_merges_organization_id"), "attendee_merges", ["organization_id"])
    op.create_index(op.f("ix_attendee_merges_source_attendee_id"), "attendee_merges", ["source_attendee_id"])
    op.create_index(op.f("ix_attendee_merges_target_attendee_id"), "attendee_merges", ["target_attendee_id"])

    op.create_table(
        "registration_packages",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("package_type", sa.String(length=40), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("sold_count", sa.Integer(), nullable=False),
        sa.Column("sales_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sales_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_per_user", sa.Integer(), nullable=True),
        sa.Column("min_group_size", sa.Integer(), nullable=False),
        sa.Column("max_group_size", sa.Integer(), nullable=False),
        sa.Column("companion_limit", sa.Integer(), nullable=False),
        sa.Column("tax_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("visibility", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("ticket_template_id", sa.UUID(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_registration_packages_event_id"), "registration_packages", ["event_id"])
    op.create_index(op.f("ix_registration_packages_organization_id"), "registration_packages", ["organization_id"])

    op.create_table(
        "package_entitlements",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("package_id", sa.UUID(), nullable=False),
        sa.Column("entitlement_type", sa.String(length=80), nullable=False),
        sa.Column("access_point_id", sa.UUID(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("scan_limit", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["package_id"], ["registration_packages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_package_entitlements_event_id"), "package_entitlements", ["event_id"])
    op.create_index(op.f("ix_package_entitlements_organization_id"), "package_entitlements", ["organization_id"])
    op.create_index(op.f("ix_package_entitlements_package_id"), "package_entitlements", ["package_id"])

    op.create_table(
        "registration_forms",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("current_version_id", sa.UUID(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index(op.f("ix_registration_forms_event_id"), "registration_forms", ["event_id"], unique=True)
    op.create_index(op.f("ix_registration_forms_organization_id"), "registration_forms", ["organization_id"])

    op.create_table(
        "form_versions",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("form_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("schema_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["form_id"], ["registration_forms.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("form_id", "version_number"),
    )
    op.create_index(op.f("ix_form_versions_event_id"), "form_versions", ["event_id"])
    op.create_index(op.f("ix_form_versions_form_id"), "form_versions", ["form_id"])
    op.create_index(op.f("ix_form_versions_organization_id"), "form_versions", ["organization_id"])

    op.create_table(
        "form_fields",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("form_version_id", sa.UUID(), nullable=False),
        sa.Column("field_key", sa.String(length=80), nullable=False),
        sa.Column("field_type", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("validation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.UUID(), nullable=True),
        sa.Column("applies_to", sa.String(length=40), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["form_version_id"], ["form_versions.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["package_id"], ["registration_packages.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("form_version_id", "field_key"),
    )
    op.create_index(op.f("ix_form_fields_event_id"), "form_fields", ["event_id"])
    op.create_index(op.f("ix_form_fields_form_version_id"), "form_fields", ["form_version_id"])
    op.create_index(op.f("ix_form_fields_organization_id"), "form_fields", ["organization_id"])

    op.create_table(
        "registrations",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("registration_code", sa.String(length=40), nullable=False),
        sa.Column("package_id", sa.UUID(), nullable=False),
        sa.Column("primary_attendee_id", sa.UUID(), nullable=False),
        sa.Column("registration_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("payment_status", sa.String(length=40), nullable=False),
        sa.Column("form_version_id", sa.UUID(), nullable=True),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("external_registration_id", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["form_version_id"], ["form_versions.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["package_id"], ["registration_packages.id"]),
        sa.ForeignKeyConstraint(["primary_attendee_id"], ["attendees.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "registration_code"),
    )
    op.create_index(op.f("ix_registrations_event_id"), "registrations", ["event_id"])
    op.create_index(op.f("ix_registrations_organization_id"), "registrations", ["organization_id"])
    op.create_index(op.f("ix_registrations_package_id"), "registrations", ["package_id"])
    op.create_index(op.f("ix_registrations_primary_attendee_id"), "registrations", ["primary_attendee_id"])
    op.create_index(op.f("ix_registrations_registration_code"), "registrations", ["registration_code"])
    op.create_index(op.f("ix_registrations_status"), "registrations", ["status"])
    op.create_index(
        "uq_registrations_event_idempotency",
        "registrations",
        ["event_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "uq_registrations_event_external",
        "registrations",
        ["event_id", "source", "external_registration_id"],
        unique=True,
        postgresql_where=sa.text("external_registration_id IS NOT NULL"),
    )

    op.create_table(
        "registration_participants",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("registration_id", sa.UUID(), nullable=False),
        sa.Column("attendee_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["registration_id"], ["registrations.id"]),
        sa.ForeignKeyConstraint(["event_id", "attendee_id"], ["attendees.event_id", "attendees.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("registration_id", "attendee_id"),
    )
    op.create_index(op.f("ix_registration_participants_attendee_id"), "registration_participants", ["attendee_id"])
    op.create_index(op.f("ix_registration_participants_event_id"), "registration_participants", ["event_id"])
    op.create_index(op.f("ix_registration_participants_organization_id"), "registration_participants", ["organization_id"])
    op.create_index(op.f("ix_registration_participants_registration_id"), "registration_participants", ["registration_id"])

    op.create_table(
        "form_responses",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("registration_id", sa.UUID(), nullable=False),
        sa.Column("participant_id", sa.UUID(), nullable=False),
        sa.Column("form_version_id", sa.UUID(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["form_version_id"], ["form_versions.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["participant_id"], ["registration_participants.id"]),
        sa.ForeignKeyConstraint(["registration_id"], ["registrations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_form_responses_event_id"), "form_responses", ["event_id"])
    op.create_index(op.f("ix_form_responses_form_version_id"), "form_responses", ["form_version_id"])
    op.create_index(op.f("ix_form_responses_organization_id"), "form_responses", ["organization_id"])
    op.create_index(op.f("ix_form_responses_participant_id"), "form_responses", ["participant_id"])
    op.create_index(op.f("ix_form_responses_registration_id"), "form_responses", ["registration_id"])

    op.create_table(
        "registration_status_history",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("registration_id", sa.UUID(), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=False),
        sa.Column("changed_by", sa.UUID(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["registration_id"], ["registrations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_registration_status_history_event_id"), "registration_status_history", ["event_id"])
    op.create_index(op.f("ix_registration_status_history_organization_id"), "registration_status_history", ["organization_id"])
    op.create_index(op.f("ix_registration_status_history_registration_id"), "registration_status_history", ["registration_id"])

    op.create_table(
        "import_jobs",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("file_name", sa.String(length=240), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("imported_by", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("package_id", sa.UUID(), nullable=True),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("success_count", sa.Integer(), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("skip_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["imported_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["package_id"], ["registration_packages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_import_jobs_event_id"), "import_jobs", ["event_id"])
    op.create_index(op.f("ix_import_jobs_organization_id"), "import_jobs", ["organization_id"])
    op.create_index(op.f("ix_import_jobs_status"), "import_jobs", ["status"])
    op.create_index(
        "uq_import_jobs_event_idempotency",
        "import_jobs",
        ["event_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "import_rows",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("import_job_id", sa.UUID(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("error_messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attendee_id", sa.UUID(), nullable=True),
        sa.Column("registration_id", sa.UUID(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["attendee_id"], ["attendees.id"]),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["import_job_id"], ["import_jobs.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["registration_id"], ["registrations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_job_id", "row_number"),
    )
    op.create_index(op.f("ix_import_rows_event_id"), "import_rows", ["event_id"])
    op.create_index(op.f("ix_import_rows_import_job_id"), "import_rows", ["import_job_id"])
    op.create_index(op.f("ix_import_rows_organization_id"), "import_rows", ["organization_id"])

    op.create_table(
        "import_templates",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_import_templates_event_id"), "import_templates", ["event_id"])
    op.create_index(op.f("ix_import_templates_organization_id"), "import_templates", ["organization_id"])

    op.create_table(
        "external_identities",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "source", "entity_type", "external_id"),
    )
    op.create_index(op.f("ix_external_identities_entity_id"), "external_identities", ["entity_id"])
    op.create_index(op.f("ix_external_identities_event_id"), "external_identities", ["event_id"])
    op.create_index(op.f("ix_external_identities_organization_id"), "external_identities", ["organization_id"])

    tenant_using = """
        current_setting('app.bypass_rls', true) = 'on'
        OR current_setting('app.is_platform', true) = 'on'
        OR organization_id::text IN (
            SELECT organization_id::text FROM organization_members
            WHERE user_id::text = current_setting('app.user_id', true)
              AND status = 'active'
        )
    """
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_isolation ON {table}
            USING ({tenant_using})
            WITH CHECK ({tenant_using})
            """
        )


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
    for table in reversed(TENANT_TABLES):
        op.drop_table(table)
