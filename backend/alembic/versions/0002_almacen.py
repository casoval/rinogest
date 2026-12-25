"""Tipo de producto y vales de almacén."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None

def upgrade():
    op.add_column("producto_info", sa.Column("tipo", sa.String(20), nullable=False, server_default="material"))
    op.create_table("stock_vale",
        sa.Column("stock_id", sa.Integer, sa.ForeignKey("movimiento_stock.id"), primary_key=True),
        sa.Column("persona", sa.String(100), nullable=False),
        sa.Column("documento", sa.String(40), nullable=False))

def downgrade():
    op.drop_table("stock_vale")
    op.drop_column("producto_info", "tipo")
