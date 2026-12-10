"""Enable PostgreSQL Row Level Security on all public tables for defense-in-depth.

Prevents unauthenticated Supabase Data API (anon/authenticated) access while allowing
the backend database owner role (postgres / reclaim_ai) full operational access.

Revision ID: 0002_enable_rls_defense_in_depth
Revises: 0001_initial_schema
Create Date: 2026-12-10 09:05:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_enable_rls_defense_in_depth"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = (
    "sessions",
    "media",
    "reports",
    "evidence_cache",
    "embeddings",
    "investigations",
    "matches",
    "claims",
    "notifications",
    "audit_events",
    "rate_limits",
)


def upgrade() -> None:
    for table in _TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;")

    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('public.alembic_version') IS NOT NULL THEN
                ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA public FROM authenticated;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;")
