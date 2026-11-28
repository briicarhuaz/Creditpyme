"""Fase 3D: generación periódica de cortes y detalle del listado con la compra de cada ítem."""

import secrets
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.api.esquemas import SalidaEstadoCuenta
from app.config import Configuracion
from app.db.modelos import Cliente, EstadoCuenta, Negocio, Usuario
from app.main import crear_app
from app.servicios import cortes_programados
from app.servicios.reloj import RelojFijo

from ..casos_hito1 import CASOS_PAGO_UNICO
from .api_datos import cliente, negocio, usuario
from .datos import crear_condicion, crear_producto, registrar_venta

pytestmark = pytest.mark.integracion


def _config(motor, tmp_path, intervalo=0):
    return Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                         jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas",
                         dir_medios=tmp_path / "medios", cortes_intervalo_segundos=intervalo)


@pytest.mark.parametrize("valor", [-1, 1, 59, 86401])
def test_intervalo_fuera_de_rango_se_rechaza(motor, tmp_path, valor):
    with pytest.raises(RuntimeError, match="CORTES_INTERVALO"):
        _config(motor, tmp_path, valor)


def test_tarea_desactivada_por_defecto_no_se_ejecuta(motor, tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(cortes_programados, "ejecutar_cortes", lambda *a: llamadas.append(a))
    with TestClient(crear_app(_config(motor, tmp_path))):
        time.sleep(.2)
    assert llamadas == []


def test_tarea_activa_se_ejecuta_al_iniciar_tolera_fallos_y_se_cancela(motor, tmp_path, monkeypatch):
    llamadas = []

    def falla(*args):
        llamadas.append(args)
        raise RuntimeError("fallo simulado de base de datos")
    monkeypatch.setattr(cortes_programados, "ejecutar_cortes", falla)
    app = crear_app(_config(motor, tmp_path, 60))
    with TestClient(app) as http:
        limite = time.monotonic() + 5
        while not llamadas and time.monotonic() < limite:
            time.sleep(.02)
        assert len(llamadas) == 1
        # Un fallo de la tarea no afecta a la API.
        assert http.get("/salud").status_code == 200
    assert len(llamadas) == 1  # el apagado cancela la espera sin otra ejecución


def test_ejecucion_real_genera_el_listado_una_sola_vez_con_compras(motor):
    caso = CASOS_PAGO_UNICO["TEA-02"]
    token = uuid.uuid4().hex[:8]
    with Session(motor) as s, s.begin():
        admin = usuario(s, f"programado.{token}@integracion.test", "NEGOCIO")
        neg = negocio(s, admin, "Bodega Programada " + token, "20" + str(uuid.uuid4().int)[:9])
        ficha = cliente(s, neg, None, str(uuid.uuid4().int)[:8], "Cliente Programado " + token)
        cond = crear_condicion(s, ficha, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"])
        producto = crear_producto(s, neg, "P-" + token, str(caso["monto"]))
        registrar_venta(s, neg, ficha, cond, [(producto, D("1.00"))], "UNICO", caso["compra"])
        ids = (neg.id_negocio, ficha.id_cliente, admin.id_usuario)
    fabrica = sessionmaker(bind=motor, expire_on_commit=False)
    reloj = RelojFijo(datetime(2026, 10, 16, 0, 30, tzinfo=timezone.utc))
    try:
        primero = cortes_programados.ejecutar_cortes(fabrica, reloj)
        segundo = cortes_programados.ejecutar_cortes(fabrica, reloj)
        with Session(motor) as s:
            estados = s.scalars(select(EstadoCuenta).where(EstadoCuenta.id_cliente == ids[1])).all()
            assert len(estados) == 1
            assert estados[0].id_estado_cuenta in primero["generados"]
            assert estados[0].id_estado_cuenta not in segundo["generados"] and segundo["existentes"] >= 1
            assert estados[0].total_pagar == caso["monto_vencimiento"]
            salida = SalidaEstadoCuenta.model_validate(estados[0]).model_dump()
            detalle = salida["detalles"][0]
            assert detalle["id_venta"] == estados[0].detalles[0].obligacion.id_venta
            assert detalle["fecha_compra"] == datetime(2026, 9, 12, 15, 0, tzinfo=timezone.utc)
    finally:
        with Session(motor) as s, s.begin():
            s.execute(update(Negocio).where(Negocio.id_negocio == ids[0]).values(estado="INACTIVO"))
            s.execute(update(Cliente).where(Cliente.id_negocio == ids[0]).values(estado_cliente="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario == ids[2]).values(estado="INACTIVO"))
