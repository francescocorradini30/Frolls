"""sheet v2

Revision ID: 101f5f3d8599
Revises: 5598de192914
Create Date: 2026-10-24 11:18:34.175852

"""
from typing import Sequence, Union

from alembic import op
import json

import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '101f5f3d8599'
down_revision: Union[str, Sequence[str], None] = '5598de192914'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Character sheets to version 2 (features text -> notes, new fields with defaults)."""
    from app.rules5e.sheet import Sheet

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, sheet FROM characters WHERE sheet IS NOT NULL"))
    for cid, sheet in rows.fetchall():
        new = Sheet.model_validate(sheet).model_dump()
        conn.execute(
            sa.text("UPDATE characters SET sheet = CAST(:s AS jsonb) WHERE id = :id"),
            {"s": json.dumps(new), "id": cid},
        )


def downgrade() -> None:
    """Version 2 sheets stay as they are (version 1 code ignores the new fields)."""
