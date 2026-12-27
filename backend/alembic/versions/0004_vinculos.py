"""Bibliotecas de RinoCost vinculadas."""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None

def upgrade():
    t = lambda n, tipo, **k: sa.Column(n, tipo, nullable=False, **k)
    op.create_table("vinculo_biblioteca",
        t("id", sa.Integer, primary_key=True), t("org_id", sa.Integer), t("biblioteca_id", sa.Integer), t("nombre", sa.String(200)),
        sa.ForeignKeyConstraint(["org_id"], ["organizacion.id"]), sa.UniqueConstraint("org_id", "biblioteca_id"))
    op.create_index("ix_vinculo_biblioteca_org_id", "vinculo_biblioteca", ["org_id"])
    op.create_table("vinculo_insumo",
        t("producto_id", sa.Integer, primary_key=True), t("vinculo_id", sa.Integer), t("recurso_id", sa.Integer),
        t("nombre", sa.String(100)), t("unidad", sa.String(20)),
        sa.ForeignKeyConstraint(["producto_id"], ["producto.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vinculo_id"], ["vinculo_biblioteca.id"], ondelete="CASCADE"))
    op.create_index("ix_vinculo_insumo_vinculo_id", "vinculo_insumo", ["vinculo_id"])

    op.create_table("catalogo_insumo",
        t("id", sa.Integer, primary_key=True), t("vinculo_id", sa.Integer), t("recurso_id", sa.Integer),
        t("nombre", sa.String(100)), t("unidad", sa.String(20)), t("tipo", sa.String(20)), t("codigo", sa.String(40)),
        sa.ForeignKeyConstraint(["vinculo_id"], ["vinculo_biblioteca.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("vinculo_id", "recurso_id"))
    op.create_index("ix_catalogo_insumo_vinculo_id", "catalogo_insumo", ["vinculo_id"])

def downgrade():
    op.drop_table("catalogo_insumo")
    op.drop_table("vinculo_insumo")
    op.drop_table("vinculo_biblioteca")
