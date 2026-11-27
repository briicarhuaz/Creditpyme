"""Estados de cuenta y detalles inalterables (T3, Fase 2B-3).

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION estado_cuenta_inalterable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'el estado de cuenta es inalterable'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
    """)
    for tabla in ("estado_cuenta", "estado_cuenta_detalle"):
        op.execute(f"CREATE TRIGGER trg_{tabla}_sin_cambios BEFORE UPDATE OR DELETE ON {tabla} "
                   "FOR EACH ROW EXECUTE FUNCTION estado_cuenta_inalterable()")
        op.execute(f"CREATE TRIGGER trg_{tabla}_sin_truncate BEFORE TRUNCATE ON {tabla} "
                   "FOR EACH STATEMENT EXECUTE FUNCTION estado_cuenta_inalterable()")


def downgrade() -> None:
    for tabla in ("estado_cuenta_detalle", "estado_cuenta"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tabla}_sin_truncate ON {tabla}")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tabla}_sin_cambios ON {tabla}")
    op.execute("DROP FUNCTION IF EXISTS estado_cuenta_inalterable()")
