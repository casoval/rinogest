"""Comprobantes de almacén."""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None

def upgrade():
    t = lambda n, tipo, **k: sa.Column(n, tipo, nullable=False, **k)
    op.create_table("nota_almacen",
        t("id", sa.Integer, primary_key=True),
        t("org_id", sa.Integer), t("clase", sa.String(10)), t("numero", sa.Integer), t("motivo", sa.String(20)), t("fecha", sa.Date),
        t("persona", sa.String(100)), t("referencia", sa.String(60)), t("observaciones", sa.String(250)), t("anulacion", sa.String(250)),
        t("creado_por", sa.Integer),
        sa.ForeignKeyConstraint(["org_id"], ["organizacion.id"]), sa.ForeignKeyConstraint(["creado_por"], ["usuario.id"]),
        sa.UniqueConstraint("org_id", "clase", "numero"))
    op.create_index("ix_nota_almacen_org_id", "nota_almacen", ["org_id"])
    op.create_table("nota_almacen_linea",
        t("stock_id", sa.Integer, primary_key=True), t("comprobante_id", sa.Integer),
        sa.ForeignKeyConstraint(["stock_id"], ["movimiento_stock.id"]), sa.ForeignKeyConstraint(["comprobante_id"], ["nota_almacen.id"]))
    op.create_index("ix_nota_almacen_linea_comprobante_id", "nota_almacen_linea", ["comprobante_id"])

def downgrade():
    op.drop_table("nota_almacen_linea")
    op.drop_table("nota_almacen")
