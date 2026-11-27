"""Gestión administrativa (Hito 2, Fase 2B-2).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-26

Cambios (justificación en database/README.md):

1. ``negocio``: índice único PARCIAL ``ux_negocio_admin_activo``: un administrador
   gestiona un único negocio ACTIVO; los negocios dados de baja conservan su
   administrador histórico. Si ya hubiera duplicados, la migración se detiene
   con un mensaje claro en vez de borrar o alterar datos.
2. ``usuario.version_credenciales``: invalida los tokens anteriores al cambiar
   la contraseña, desactivar, reactivar o cambiar el negocio de una cuenta.
   ``usuario.debe_cambiar_clave``: contraseña temporal asignada por un administrador.
3. ``cliente.acceso_portal``: acceso al portal por ficha, independiente de
   ``estado_cliente`` (habilitación para comprar) y de ``usuario.estado``.
   ``cliente.portal_vigente_desde`` y ``negocio.vigente_desde``: al restituir el
   acceso a una ficha o reactivar un negocio, los tokens emitidos antes dejan de
   acceder a ESA ficha o a ESE negocio, sin cerrar las demás sesiones del titular.
   ``cliente.id_usuario_invitado``: invitación a una cuenta de cliente existente,
   que solo se vincula si su titular la acepta.
4. ``condicion_credito.fecha_fin_vigencia`` y trigger de inmutabilidad: una
   condición no se modifica ni se borra; para cambiarla se registra una nueva
   versión y la anterior pasa a HISTORICA con su fin de vigencia.
5. ``producto.detalle``: «descripción completa» del prototipo aprobado.
6. ``auditoria.accion``: nuevas acciones CAMBIO_CLAVE y ACCESO_DENEGADO.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACCIONES_0001 = ("ALTA", "BAJA", "MODIFICACION", "LOGIN", "LOGIN_FALLIDO", "VENTA", "VENTA_RECHAZADA",
                 "PAGO", "PAGO_RECHAZADO", "CORTE")
ACCIONES_0002 = ACCIONES_0001 + ("CAMBIO_CLAVE", "ACCESO_DENEGADO")


def _en(columna: str, valores: tuple[str, ...]) -> str:
    return f"{columna} IN ({', '.join(repr(v) for v in valores)})"


def upgrade() -> None:
    # 1. Un negocio activo por administrador ---------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT id_usuario_admin FROM negocio WHERE estado = 'ACTIVO'
                       GROUP BY id_usuario_admin HAVING count(*) > 1) THEN
                RAISE EXCEPTION 'Hay administradores con más de un negocio ACTIVO; resuélvalo antes de migrar';
            END IF;
        END $$
        """
    )
    op.create_index("ux_negocio_admin_activo", "negocio", ["id_usuario_admin"], unique=True,
                    postgresql_where=sa.text("estado = 'ACTIVO'"))

    # 2. Credenciales ----------------------------------------------------------------
    op.add_column("usuario", sa.Column("version_credenciales", sa.Integer(), server_default="0", nullable=False,
                                       comment="Versión de credenciales; invalida los tokens anteriores"))
    op.add_column("usuario", sa.Column("debe_cambiar_clave", sa.Boolean(), server_default=sa.text("false"),
                                       nullable=False, comment="La contraseña es temporal y debe cambiarse"))
    op.create_check_constraint(op.f("ck_usuario_version_credenciales"), "usuario", "version_credenciales >= 0")

    # 3. Acceso al portal por ficha de cliente ------------------------------------------
    op.add_column("cliente", sa.Column("acceso_portal", sa.String(length=10), server_default="ACTIVO",
                                       nullable=False, comment="Acceso al portal del cliente para esta ficha"))
    op.create_check_constraint(op.f("ck_cliente_acceso_portal"), "cliente", _en("acceso_portal", ("ACTIVO", "INACTIVO")))
    # Filas existentes: vigencia desde una fecha antigua, para no invalidar sesiones al migrar.
    # Filas nuevas: instante exacto; se compara con el reclamo «emi» del token (microsegundos).
    op.add_column("cliente", sa.Column("portal_vigente_desde", sa.DateTime(timezone=True), nullable=True,
                                       comment="Los tokens emitidos antes no acceden a esta ficha"))
    op.execute("UPDATE cliente SET portal_vigente_desde = TIMESTAMPTZ '1970-01-01 00:00:00+00'")
    op.alter_column("cliente", "portal_vigente_desde", nullable=False, server_default=sa.text("now()"))
    op.add_column("cliente", sa.Column("id_usuario_invitado", sa.BigInteger(), nullable=True,
                                       comment="Cuenta invitada a vincularse; se vincula solo si su titular acepta"))
    op.create_foreign_key(op.f("fk_cliente_id_usuario_invitado_usuario"), "cliente", "usuario",
                          ["id_usuario_invitado"], ["id_usuario"])
    op.create_index(op.f("ix_cliente_id_usuario_invitado"), "cliente", ["id_usuario_invitado"], unique=False)
    op.create_unique_constraint(op.f("uq_cliente_id_negocio_id_usuario_invitado"), "cliente",
                                ["id_negocio", "id_usuario_invitado"])
    op.create_check_constraint(op.f("ck_cliente_vinculo_o_invitacion"), "cliente",
                               "id_usuario IS NULL OR id_usuario_invitado IS NULL")
    op.add_column("negocio", sa.Column("vigente_desde", sa.DateTime(timezone=True), nullable=True,
                                       comment="Los tokens emitidos antes no acceden a este negocio"))
    op.execute("UPDATE negocio SET vigente_desde = TIMESTAMPTZ '1970-01-01 00:00:00+00'")
    op.alter_column("negocio", "vigente_desde", nullable=False, server_default=sa.text("now()"))

    # 4. Vigencia e inmutabilidad de las condiciones de crédito ----------------------------
    op.add_column("condicion_credito", sa.Column("fecha_fin_vigencia", sa.DateTime(timezone=True), nullable=True,
                                                 comment="Fin de vigencia (si es HISTORICA)"))
    # Condiciones históricas previas (si las hubiera): su vigencia terminó cuando se registró la
    # versión siguiente del mismo cliente; si no hay ninguna posterior (dato desconocido), se usa su
    # propio registro como cota mínima conocida.
    op.execute(
        """
        UPDATE condicion_credito c SET fecha_fin_vigencia = COALESCE(
            (SELECT min(s.fecha_registro) FROM condicion_credito s
              WHERE s.id_cliente = c.id_cliente AND s.fecha_registro > c.fecha_registro),
            c.fecha_registro)
        WHERE c.estado_condicion = 'HISTORICA' AND c.fecha_fin_vigencia IS NULL
        """
    )
    op.create_check_constraint(op.f("ck_condicion_credito_vigencia_coherente"), "condicion_credito",
                               "(estado_condicion = 'ACTIVA') = (fecha_fin_vigencia IS NULL)")
    op.create_check_constraint(op.f("ck_condicion_credito_fin_posterior"), "condicion_credito",
                               "fecha_fin_vigencia IS NULL OR fecha_fin_vigencia >= fecha_registro")
    op.create_table_comment(
        "condicion_credito", "Condiciones de crédito por cliente; tasas en porcentaje. Inmutables (trigger)",
        existing_comment="Condiciones de crédito por cliente; tasas en porcentaje",
    )
    op.execute(
        """
        CREATE FUNCTION condicion_credito_inmutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
                RAISE EXCEPTION 'Las condiciones de crédito no se eliminan: se conserva su historial'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF OLD.estado_condicion = 'HISTORICA' THEN
                RAISE EXCEPTION 'Una condición de crédito histórica no se modifica ni se reactiva'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            -- Solo se permite cerrar la vigencia (ACTIVA -> HISTORICA con su fecha de fin).
            IF (to_jsonb(NEW) - 'estado_condicion' - 'fecha_fin_vigencia')
               IS DISTINCT FROM (to_jsonb(OLD) - 'estado_condicion' - 'fecha_fin_vigencia') THEN
                RAISE EXCEPTION 'Una condición de crédito no se modifica: registre una nueva versión'
                    USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute("CREATE TRIGGER trg_condicion_inmutable BEFORE UPDATE OR DELETE ON condicion_credito "
               "FOR EACH ROW EXECUTE FUNCTION condicion_credito_inmutable()")
    op.execute("CREATE TRIGGER trg_condicion_sin_truncate BEFORE TRUNCATE ON condicion_credito "
               "FOR EACH STATEMENT EXECUTE FUNCTION condicion_credito_inmutable()")

    # 5. Descripción completa del producto ------------------------------------------------
    op.add_column("producto", sa.Column("detalle", sa.String(length=300), nullable=True,
                                        comment="Descripción completa"))

    # 6. Nuevas acciones de auditoría -------------------------------------------------------
    op.drop_constraint(op.f("ck_auditoria_accion"), "auditoria", type_="check")
    op.create_check_constraint(op.f("ck_auditoria_accion"), "auditoria", _en("accion", ACCIONES_0002))


def downgrade() -> None:
    # La auditoría es inalterable: si ya registró acciones nuevas, no puede volverse al dominio de 0001.
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM auditoria WHERE NOT ({_en('accion', ACCIONES_0001)})) THEN
                RAISE EXCEPTION 'La auditoría contiene acciones de la revisión 0002; no puede revertirse sin perderlas';
            END IF;
        END $$
        """
    )
    op.drop_constraint(op.f("ck_auditoria_accion"), "auditoria", type_="check")
    op.create_check_constraint(op.f("ck_auditoria_accion"), "auditoria", _en("accion", ACCIONES_0001))

    op.drop_column("producto", "detalle")

    op.execute("DROP TRIGGER IF EXISTS trg_condicion_sin_truncate ON condicion_credito")
    op.execute("DROP TRIGGER IF EXISTS trg_condicion_inmutable ON condicion_credito")
    op.execute("DROP FUNCTION IF EXISTS condicion_credito_inmutable()")
    op.create_table_comment(
        "condicion_credito", "Condiciones de crédito por cliente; tasas en porcentaje",
        existing_comment="Condiciones de crédito por cliente; tasas en porcentaje. Inmutables (trigger)",
    )
    op.drop_constraint(op.f("ck_condicion_credito_fin_posterior"), "condicion_credito", type_="check")
    op.drop_constraint(op.f("ck_condicion_credito_vigencia_coherente"), "condicion_credito", type_="check")
    op.drop_column("condicion_credito", "fecha_fin_vigencia")

    op.drop_column("negocio", "vigente_desde")
    op.drop_constraint(op.f("ck_cliente_vinculo_o_invitacion"), "cliente", type_="check")
    op.drop_constraint(op.f("uq_cliente_id_negocio_id_usuario_invitado"), "cliente", type_="unique")
    op.drop_index(op.f("ix_cliente_id_usuario_invitado"), table_name="cliente")
    op.drop_constraint(op.f("fk_cliente_id_usuario_invitado_usuario"), "cliente", type_="foreignkey")
    op.drop_column("cliente", "id_usuario_invitado")
    op.drop_column("cliente", "portal_vigente_desde")
    op.drop_constraint(op.f("ck_cliente_acceso_portal"), "cliente", type_="check")
    op.drop_column("cliente", "acceso_portal")

    op.drop_constraint(op.f("ck_usuario_version_credenciales"), "usuario", type_="check")
    op.drop_column("usuario", "debe_cambiar_clave")
    op.drop_column("usuario", "version_credenciales")

    op.drop_index("ux_negocio_admin_activo", table_name="negocio", postgresql_where=sa.text("estado = 'ACTIVO'"))
