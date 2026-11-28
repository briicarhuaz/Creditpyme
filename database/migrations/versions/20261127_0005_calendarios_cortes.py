"""Estados por calendario original, sin reescribir fotografías anteriores.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

RESTRICCION = "uq_estado_cuenta_id_cliente_fecha_corte"


def upgrade() -> None:
    # Los triggers de inalterabilidad siguen activos. No se actualiza ninguna
    # fotografía existente ni se deduce una moneda que no estaba registrada.
    op.add_column("estado_cuenta", sa.Column("moneda", sa.String(3), nullable=True))
    op.create_check_constraint(op.f("ck_estado_cuenta_moneda"), "estado_cuenta",
                               "moneda IS NULL OR moneda IN ('PEN', 'USD')")
    op.drop_constraint(RESTRICCION, "estado_cuenta", type_="unique")
    op.create_unique_constraint(RESTRICCION, "estado_cuenta",
                                ["id_cliente", "fecha_corte", "fecha_pago", "moneda"],
                                postgresql_nulls_not_distinct=True)


def downgrade() -> None:
    # La UNIQUE anterior hace fallar la bajada si ya hay varios calendarios en
    # un mismo instante. Nunca se borran estados para forzar una reversión.
    op.drop_constraint(RESTRICCION, "estado_cuenta", type_="unique")
    op.create_unique_constraint(RESTRICCION, "estado_cuenta", ["id_cliente", "fecha_corte"])
    op.drop_constraint(op.f("ck_estado_cuenta_moneda"), "estado_cuenta", type_="check")
    op.drop_column("estado_cuenta", "moneda")
