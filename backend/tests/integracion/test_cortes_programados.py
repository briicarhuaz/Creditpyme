"""Fase 3D: generación periódica de cortes y detalle del listado con la compra de cada ítem."""

import logging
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
from app.tiempo import a_hora_local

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


def _sembrar_cuotas(motor, token):
    """Venta TEA-01 en cuotas, sin pagos, en un negocio propio con commits reales."""
    from ..casos_hito1 import CASOS_CUOTAS
    caso = CASOS_CUOTAS["TEA-01"]
    with Session(motor) as s, s.begin():
        admin = usuario(s, f"concurrencia.{token}@integracion.test", "NEGOCIO")
        neg = negocio(s, admin, "Bodega Concurrencia " + token, "20" + str(uuid.uuid4().int)[:9])
        ficha = cliente(s, neg, None, str(uuid.uuid4().int)[:8], "Cliente Concurrencia " + token)
        cond = crear_condicion(s, ficha, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"])
        producto = crear_producto(s, neg, "C-" + token, str(caso["monto"]))
        registrar_venta(s, neg, ficha, cond, [(producto, D("1.00"))], "CUOTAS", caso["compra"], caso["n"])
        return neg.id_negocio, ficha.id_cliente, admin.id_usuario


def _desactivar(motor, ids):
    with Session(motor) as s, s.begin():
        s.execute(update(Negocio).where(Negocio.id_negocio == ids[0]).values(estado="INACTIVO"))
        s.execute(update(Cliente).where(Cliente.id_negocio == ids[0]).values(estado_cliente="INACTIVO"))
        s.execute(update(Usuario).where(Usuario.id_usuario == ids[2]).values(estado="INACTIVO"))


def _fotos(motor, id_cliente):
    with Session(motor) as s:
        return [(e.id_estado_cuenta, e.fecha_corte, e.fecha_pago, e.fecha_generacion, e.total_pagar,
                 [(d.id_obligacion, d.dias_mora, d.interes_moratorio, d.total) for d in e.detalles])
                for e in s.scalars(select(EstadoCuenta).where(EstadoCuenta.id_cliente == id_cliente)
                                   .order_by(EstadoCuenta.fecha_corte))]


def test_ejecuciones_simultaneas_de_varios_procesos_no_duplican(motor):
    """Dos programadores (p. ej. dos workers) ejecutan a la vez: un estado por ciclo y sin errores."""
    import threading
    ids = _sembrar_cuotas(motor, uuid.uuid4().hex[:8])
    reloj = RelojFijo(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc))
    resultados, errores, barrera = [], [], threading.Barrier(3)

    def correr():
        fabrica = sessionmaker(bind=motor, expire_on_commit=False)
        barrera.wait()
        try:
            resultados.append(cortes_programados.ejecutar_cortes(fabrica, reloj))
        except Exception as exc:  # pragma: no cover - la prueba falla si ocurre
            errores.append(exc)
    try:
        hilos = [threading.Thread(target=correr) for _ in range(3)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(30)
        assert errores == [] and len(resultados) == 3
        fotos = _fotos(motor, ids[1])
        assert [a_hora_local(f[1], "America/Lima").date().isoformat() for f in fotos] == ["2026-10-30", "2026-11-30"]
        assert sum(len(r["generados"]) for r in resultados if r["generados"]) >= 2
    finally:
        _desactivar(motor, ids)


def test_reinicio_tardio_recupera_ciclos_sin_alterar_historicos(motor):
    """El servidor estuvo apagado: al volver genera los ciclos atrasados con la mora a la fecha de
    cada corte (no a la de ejecución) y no reescribe los estados anteriores."""
    ids = _sembrar_cuotas(motor, uuid.uuid4().hex[:8])
    fabrica = sessionmaker(bind=motor, expire_on_commit=False)
    try:
        cortes_programados.ejecutar_cortes(fabrica, RelojFijo(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)))
        antes = _fotos(motor, ids[1])
        assert len(antes) == 2
        # 45 días sin ejecuciones (apagado); se reinicia el 15/01/2027.
        cortes_programados.ejecutar_cortes(fabrica, RelojFijo(datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc)))
        despues = _fotos(motor, ids[1])
        assert despues[:2] == antes  # históricos intactos, incluida fecha_generacion
        assert len(despues) == 3
        nuevo = despues[2]
        assert a_hora_local(nuevo[1], "America/Lima").date().isoformat() == "2026-12-30"
        assert nuevo[2].isoformat() == "2027-01-05"
        # Cuota 1 vencida el 05/11: mora al corte del 30/12 (55 días en 30/360), no al 15/01.
        assert nuevo[5][0][1] == 55
    finally:
        _desactivar(motor, ids)


def test_fallo_de_un_negocio_no_revierte_a_los_demas(motor, monkeypatch):
    ids_a = _sembrar_cuotas(motor, uuid.uuid4().hex[:8])
    ids_b = _sembrar_cuotas(motor, uuid.uuid4().hex[:8])
    original = cortes_programados.cortes.generar

    def generar(sesion, referencia, id_negocio=None, **kw):
        if id_negocio == ids_a[0]:
            raise RuntimeError("fallo simulado en un negocio")
        return original(sesion, referencia, id_negocio=id_negocio, **kw)
    monkeypatch.setattr(cortes_programados.cortes, "generar", generar)
    try:
        r = cortes_programados.ejecutar_cortes(sessionmaker(bind=motor, expire_on_commit=False),
                                               RelojFijo(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)))
        assert ids_a[0] in r["fallidos"]
        assert _fotos(motor, ids_a[1]) == [] and len(_fotos(motor, ids_b[1])) == 2
    finally:
        _desactivar(motor, ids_a)
        _desactivar(motor, ids_b)


def test_tarea_activa_registra_su_resumen_en_el_log(motor, tmp_path, monkeypatch, caplog):
    """Regresión: el resumen INFO debe ser visible para comprobar que la tarea corrió."""
    monkeypatch.setattr(cortes_programados, "ejecutar_cortes",
                        lambda *a: {"generados": [1], "existentes": 2, "sin_deuda": 3, "fallidos": []})
    caplog.set_level(logging.INFO, logger="creditpyme.cortes")
    with TestClient(crear_app(_config(motor, tmp_path, 60))):
        limite = time.monotonic() + 5
        while not any("Cortes programados" in r.getMessage() for r in caplog.records) and time.monotonic() < limite:
            time.sleep(.02)
    mensajes = [r.getMessage() for r in caplog.records if r.name == "creditpyme.cortes"]
    assert any("1 nuevos, 2 existentes, 3 sin deuda, 0 negocios con fallo" in m for m in mensajes)
    assert cortes_programados.registro.level == logging.INFO and cortes_programados.registro.handlers
