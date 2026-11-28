"""Imágenes del catálogo en PostgreSQL para alojamientos con disco efímero.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medio_imagen",
        sa.Column("nombre", sa.String(40), primary_key=True),
        sa.Column("contenido", sa.LargeBinary(), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(r"nombre ~ '^[0-9a-f]{32}\.(png|jpg|webp)$'", name=op.f("ck_medio_imagen_nombre")),
        sa.CheckConstraint("bytes > 0 AND bytes <= 2097152", name=op.f("ck_medio_imagen_bytes")),
        sa.CheckConstraint("octet_length(contenido) = bytes", name=op.f("ck_medio_imagen_bytes_cuadran")),
        sa.PrimaryKeyConstraint("nombre", name=op.f("pk_medio_imagen")),
        comment="Imágenes del catálogo guardadas en la base (extensión del Hito 2)",
    )


def downgrade() -> None:
    op.drop_table("medio_imagen")
