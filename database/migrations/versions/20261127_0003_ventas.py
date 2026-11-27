"""Idempotencia de las ventas al crédito.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("venta", sa.Column("clave_idempotencia", sa.String(64), nullable=True))
    op.add_column("venta", sa.Column("huella_solicitud", sa.CHAR(64), nullable=True))
    op.create_unique_constraint(op.f("uq_venta_id_negocio_clave_idempotencia"), "venta",
                                ["id_negocio", "clave_idempotencia"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_venta_id_negocio_clave_idempotencia"), "venta", type_="unique")
    op.drop_column("venta", "huella_solicitud")
    op.drop_column("venta", "clave_idempotencia")
