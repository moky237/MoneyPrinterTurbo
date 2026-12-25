"""publicações: sent_at (limites por dia/mês) e maybe_live (envio que pode estar no ar)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25

Escrita à mão: o autogenerate contra o banco antigo (colunas aditivas da sessão 3) também propunha mudar
nulabilidade de colunas existentes, o que não faz parte desta mudança.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("publications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("sent_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("maybe_live", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("publications", schema=None) as batch_op:
        batch_op.drop_column("maybe_live")
        batch_op.drop_column("sent_at")
