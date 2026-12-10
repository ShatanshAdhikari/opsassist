"""Google Calendar as a tool server kind, owned by one person like Gmail.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_BASE = (
    "(kind = 'mcp_http' AND url IS NOT NULL AND stdio_name IS NULL AND connection_id IS NULL) OR "
    "(kind = 'mcp_stdio' AND stdio_name IS NOT NULL AND url IS NULL AND connection_id IS NULL) OR "
    "(kind = 'github' AND connection_id IS NOT NULL AND url IS NULL AND stdio_name IS NULL) OR "
    "(kind = 'gmail' AND connection_id IS NOT NULL AND url IS NULL AND stdio_name IS NULL "
    "AND owner_user_id IS NOT NULL)"
)
_WITH_CALENDAR = (
    _BASE + " OR (kind = 'google_calendar' AND connection_id IS NOT NULL AND url IS NULL "
    "AND stdio_name IS NULL AND owner_user_id IS NOT NULL)"
)


def upgrade() -> None:
    op.drop_constraint("target_matches_kind", "tool_servers", type_="check")
    op.create_check_constraint("target_matches_kind", "tool_servers", _WITH_CALENDAR)


def downgrade() -> None:
    op.execute("DELETE FROM tool_servers WHERE kind = 'google_calendar'")
    op.execute("DELETE FROM integration_connections WHERE provider = 'google_calendar'")
    op.drop_constraint("target_matches_kind", "tool_servers", type_="check")
    op.create_check_constraint("target_matches_kind", "tool_servers", _BASE)
