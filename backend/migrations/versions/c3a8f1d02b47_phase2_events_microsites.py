"""phase2_events_microsites

Revision ID: c3a8f1d02b47
Revises: 992cdcffd41c
Create Date: 2026-12-21 16:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3a8f1d02b47"
down_revision: str | None = "992cdcffd41c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("events", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "microsite_themes",
        sa.Column("scope", sa.String(length=40), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=True),
        sa.Column("event_id", sa.UUID(), nullable=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("layout", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope", "code"),
    )
    op.create_index(op.f("ix_microsite_themes_code"), "microsite_themes", ["code"], unique=False)
    op.create_index(op.f("ix_microsite_themes_event_id"), "microsite_themes", ["event_id"], unique=False)
    op.create_index(op.f("ix_microsite_themes_organization_id"), "microsite_themes", ["organization_id"], unique=False)
    op.create_index(op.f("ix_microsite_themes_scope"), "microsite_themes", ["scope"], unique=False)

    op.create_table(
        "event_settings",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("registration_open", sa.Boolean(), nullable=False),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("contact_phone", sa.String(length=40), nullable=True),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index(op.f("ix_event_settings_event_id"), "event_settings", ["event_id"], unique=True)
    op.create_index(op.f("ix_event_settings_organization_id"), "event_settings", ["organization_id"], unique=False)

    op.create_table(
        "event_branding",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("theme_id", sa.UUID(), nullable=True),
        sa.Column("primary_color", sa.String(length=20), nullable=False),
        sa.Column("secondary_color", sa.String(length=20), nullable=False),
        sa.Column("accent_color", sa.String(length=20), nullable=False),
        sa.Column("background_color", sa.String(length=20), nullable=False),
        sa.Column("text_color", sa.String(length=20), nullable=False),
        sa.Column("heading_font", sa.String(length=80), nullable=False),
        sa.Column("body_font", sa.String(length=80), nullable=False),
        sa.Column("logo_url", sa.String(length=500), nullable=True),
        sa.Column("banner_url", sa.String(length=500), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=500), nullable=True),
        sa.Column("favicon_url", sa.String(length=500), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["theme_id"], ["microsite_themes.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index(op.f("ix_event_branding_event_id"), "event_branding", ["event_id"], unique=True)
    op.create_index(op.f("ix_event_branding_organization_id"), "event_branding", ["organization_id"], unique=False)

    op.create_table(
        "microsite_pages",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("seo_title", sa.String(length=200), nullable=True),
        sa.Column("seo_description", sa.String(length=320), nullable=True),
        sa.Column("seo_image_url", sa.String(length=500), nullable=True),
        sa.Column("canonical_url", sa.String(length=500), nullable=True),
        sa.Column("robots_index", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "slug"),
    )
    op.create_index(op.f("ix_microsite_pages_event_id"), "microsite_pages", ["event_id"], unique=False)
    op.create_index(op.f("ix_microsite_pages_organization_id"), "microsite_pages", ["organization_id"], unique=False)

    op.create_table(
        "microsite_sections",
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("page_id", sa.UUID(), nullable=False),
        sa.Column("section_type", sa.String(length=40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["page_id"], ["microsite_pages.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_microsite_sections_event_id"), "microsite_sections", ["event_id"], unique=False)
    op.create_index(op.f("ix_microsite_sections_organization_id"), "microsite_sections", ["organization_id"], unique=False)
    op.create_index(op.f("ix_microsite_sections_page_id"), "microsite_sections", ["page_id"], unique=False)
    op.create_index(op.f("ix_microsite_sections_section_type"), "microsite_sections", ["section_type"], unique=False)

    tenant_using = """
        current_setting('app.bypass_rls', true) = 'on'
        OR current_setting('app.is_platform', true) = 'on'
        OR organization_id::text IN (
            SELECT organization_id::text FROM organization_members
            WHERE user_id::text = current_setting('app.user_id', true)
              AND status = 'active'
        )
    """
    for table in ("event_settings", "event_branding", "microsite_pages", "microsite_sections"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_isolation ON {table}
            USING ({tenant_using})
            WITH CHECK ({tenant_using})
            """
        )

    op.execute("ALTER TABLE microsite_themes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE microsite_themes FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY microsite_themes_isolation ON microsite_themes
        USING (
            current_setting('app.bypass_rls', true) = 'on'
            OR current_setting('app.is_platform', true) = 'on'
            OR organization_id IS NULL
            OR organization_id::text IN (
                SELECT organization_id::text FROM organization_members
                WHERE user_id::text = current_setting('app.user_id', true)
                  AND status = 'active'
            )
        )
        WITH CHECK (
            current_setting('app.bypass_rls', true) = 'on'
            OR current_setting('app.is_platform', true) = 'on'
            OR organization_id IS NULL
            OR organization_id::text IN (
                SELECT organization_id::text FROM organization_members
                WHERE user_id::text = current_setting('app.user_id', true)
                  AND status = 'active'
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS microsite_themes_isolation ON microsite_themes")
    for table in ("microsite_sections", "microsite_pages", "event_branding", "event_settings"):
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation ON {table}")
    op.drop_table("microsite_sections")
    op.drop_table("microsite_pages")
    op.drop_table("event_branding")
    op.drop_table("event_settings")
    op.drop_table("microsite_themes")
    op.drop_column("events", "published_at")
