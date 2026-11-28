"""Cierre 2B-3: invariantes conjuntos y carreras con transacciones reales.

La ejecución corresponde al coordinador, sobre creditpyme_pruebas.
"""

import threading
import uuid
from datetime import datetime, timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.modelos import (
    Cliente, CondicionCredito, EstadoCuenta, EstadoCuentaDetalle, Negocio,
    ObligacionPago, Pago, Venta,
)
from app.api.dependencias import obtener_reloj
from app.servicios import ventas
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO
from .api_datos import CLAVE, poblar
from .api_util import iniciar
from .consistencia import verificar_consistencia
from .datos import crear_cliente, crear_condicion, crear_producto
from .test_gestion_auditoria_codex import _en_paralelo, _usuario_real, api_real
from .test_gestion_clientes_condiciones import TEA_01

pytestmark = pytest.mark.integracion


def _fijar(http, local):
    http.app.state.reloj = RelojFijo(a_instante(local))


def _cuerpo(id_cliente, id_producto, modalidad="UNICO", numero_cuotas=None, cantidad="1.00"):
    return {"id_cliente": id_cliente, "items": [{"id_producto": id_producto, "cantidad": cantidad}],
            "modalidad": modalidad, "numero_cuotas": numero_cuotas}


def _vender(http, h, cuerpo, clave=None):
    return http.post("/negocio/ventas", headers={**h, "Idempotency-Key": clave or uuid.uuid4().hex}, json=cuerpo)


def _pagar(http, h, id_obligacion, monto):
    return http.post(f"/negocio/obligaciones/{id_obligacion}/pagos", headers=h,
                     json={"monto_entregado": str(monto)})


def _obligaciones(http, h, id_cliente):
    r = http.get(f"/negocio/clientes/{id_cliente}/obligaciones", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["obligaciones"]


def _obligacion_venta(http, h, id_cliente, id_venta, numero=1):
    # La respuesta de venta muestra el cronograma, pero no los id_obligacion.
    return next(o for o in _obligaciones(http, h, id_cliente)
                if o["id_venta"] == id_venta and o["numero_cuota"] == numero)


def _foto_estados(sesion, id_negocio, id_cliente):
    """Valores de TODAS las columnas; no conserva referencias ORM mutables."""
    sesion.expire_all()
    return tuple(tuple(sesion.execute(select(*modelo.__table__.c).where(
        modelo.id_negocio == id_negocio, modelo.id_cliente == id_cliente,
    ).order_by(*modelo.__table__.primary_key.columns)).all()) for modelo in (EstadoCuenta, EstadoCuentaDetalle))


def test_escenario_integral_hito1_y_estados_inalterables(entorno_api):
    esc = poblar(entorno_api.sesion)
    s, http = entorno_api.sesion, entorno_api.http
    id_negocio, id_cliente = esc.negocio_a.id_negocio, esc.cliente_a1.id_cliente
    cuotas, unico = CASOS_CUOTAS["TEA-01"], CASOS_PAGO_UNICO["TEA-02"]
    p_cuotas = crear_producto(s, esc.negocio_a, "INTEGRAL_CUOTAS", str(cuotas["monto"]))
    p_unico = crear_producto(s, esc.negocio_a, "INTEGRAL_UNICO", str(unico["monto"]))
    id_cuotas, id_unico = p_cuotas.id_producto, p_unico.id_producto
    s.commit()
    h = iniciar(entorno_api, esc.admin_a.email)

    def comprobar():
        verificar_consistencia(s, id_negocio, id_cliente)

    url_condicion = f"/negocio/clientes/{id_cliente}/condiciones"
    r = http.post(url_condicion, headers=h, json=TEA_01)
    assert r.status_code == 201, r.text
    comprobar()
    _fijar(http, cuotas["compra"])
    r = _vender(http, h, _cuerpo(id_cliente, id_cuotas, "CUOTAS", cuotas["n"]))
    assert r.status_code == 201, r.text
    venta_cuotas = r.json()
    assert D(venta_cuotas["monto_financiado"]) == cuotas["capital_gracia"]
    comprobar()
    obligacion_cuotas = _obligacion_venta(http, h, id_cliente, venta_cuotas["id_venta"])

    # La versión TEA-02 tiene otra tasa, conservando la moneda de la deuda.
    r = http.post(url_condicion, headers=h, json={
        **TEA_01, "limite_credito": unico["limite"],
        "tasa_compensatoria": {"tipo": "EFECTIVA", "valor": "24", "periodo": "ANUAL"}})
    assert r.status_code == 201, r.text
    comprobar()
    _fijar(http, unico["compra"])
    r = _vender(http, h, _cuerpo(id_cliente, id_unico))
    assert r.status_code == 201, r.text
    venta_unico = r.json()
    assert D(venta_unico["obligaciones"][0]["monto_total"]) == unico["monto_vencimiento"]
    comprobar()
    obligacion_unico = _obligacion_venta(http, h, id_cliente, venta_unico["id_venta"])

    _fijar(http, datetime(2026, 9, 30, 23, 59))
    r = http.post("/negocio/cortes", headers=h)
    assert r.status_code == 200 and len(r.json()["generados"]) == 1, r.text
    comprobar()
    septiembre = _foto_estados(s, id_negocio, id_cliente)
    assert [fila.id_obligacion for fila in septiembre[1]] == [obligacion_unico["id_obligacion"]]

    _fijar(http, datetime(2026, 10, 15, 12))
    id_obligacion = obligacion_unico["id_obligacion"]
    r = _pagar(http, h, id_obligacion, "1530.00")
    assert r.status_code == 201, r.text
    assert D(r.json()["monto_interes_moratorio"]) == unico["mora_esperada"] == D("7.57")
    assert D(r.json()["total_exigible"]) == unico["total"] == D("1528.33")
    assert D(r.json()["excedente"]) == D("1.67")
    comprobar()
    assert _foto_estados(s, id_negocio, id_cliente) == septiembre

    _fijar(http, datetime(2026, 10, 30, 23, 59))
    r = http.post("/negocio/cortes", headers=h)
    assert r.status_code == 200 and len(r.json()["generados"]) == 1, r.text
    comprobar()
    ambos = _foto_estados(s, id_negocio, id_cliente)
    assert len(ambos[0]) == 2
    assert ambos[0][0] == septiembre[0][0] and ambos[1][0] == septiembre[1][0]
    assert [fila.id_obligacion for fila in ambos[1][1:]] == [obligacion_cuotas["id_obligacion"]]

    # TEA-01 vence desde noviembre: primera cuota con mora y segunda puntual.
    for fecha, numero, con_mora in ((datetime(2026, 11, 15, 12), 1, True),
                                   (datetime(2026, 12, 5, 12), 2, False)):
        _fijar(http, fecha)
        obligacion = next(o for o in _obligaciones(http, h, id_cliente)
                          if o["id_venta"] == venta_cuotas["id_venta"] and o["numero_cuota"] == numero)
        r = _pagar(http, h, obligacion["id_obligacion"], obligacion["total_exigible"])
        assert r.status_code == 201, r.text
        assert (D(r.json()["monto_interes_moratorio"]) > 0) == con_mora
        comprobar()
        assert _foto_estados(s, id_negocio, id_cliente) == ambos

    pendiente = _obligaciones(http, h, id_cliente)[0]
    r = _pagar(http, h, pendiente["id_obligacion"], "1.00")
    assert r.status_code == 409, r.text
    assert r.json()["error"]["codigo"] == "PAGO_RECHAZADO"
    assert "PAGO_PARCIAL" in r.json()["error"]["mensaje"]
    comprobar()
    assert _foto_estados(s, id_negocio, id_cliente) == ambos
    r = _vender(http, h, _cuerpo(id_cliente, id_unico, cantidad="10.00"))
    assert r.status_code == 409, r.text
    assert r.json()["error"]["codigo"] == "VENTA_RECHAZADA"
    assert r.json()["error"]["mensaje"] == "La operación excede el límite de crédito"
    comprobar()
    assert _foto_estados(s, id_negocio, id_cliente) == ambos
    assert len(s.scalars(select(Venta).where(Venta.id_cliente == id_cliente)).all()) == 2
    assert len(s.scalars(select(Pago).where(Pago.id_cliente == id_cliente)).all()) == 3


@pytest.fixture
def cuenta_real(api_real, motor):
    id_usuario, email = _usuario_real(motor, "NEGOCIO")
    caso = CASOS_PAGO_UNICO["TEA-02"]
    with Session(motor) as s, s.begin():
        negocio = Negocio(id_usuario_admin=id_usuario, nombre_comercial="Consistencia 2B-3",
                          ruc=str(uuid.uuid4().int)[:11], rubro="Bodega", representante="Prueba")
        s.add(negocio)
        s.flush()
        cliente = crear_cliente(s, negocio)
        crear_condicion(s, cliente, limite="6500.00", tasa=caso["tasa"], mora=caso["mora"])
        producto = crear_producto(s, negocio, "CONSISTENCIA", str(caso["monto"]))
        ids = (negocio.id_negocio, cliente.id_cliente, producto.id_producto)
    try:
        r = api_real.post("/auth/login", json={"email": email, "password": CLAVE})
        assert r.status_code == 200, r.text
        _fijar(api_real, caso["compra"])
        yield SimpleNamespace(http=api_real, h={"Authorization": "Bearer " + r.json()["access_token"]},
                              id_negocio=ids[0], id_cliente=ids[1], cuerpo=_cuerpo(ids[1], ids[2]))
    finally:
        # Los commits reales sobreviven a la prueba, incluso si falla. Conservamos
        # estados y auditoría inalterables, pero excluimos esta cuenta de cortes
        # posteriores (también los del CLI que recorren todos los negocios).
        with Session(motor) as s, s.begin():
            s.execute(update(Negocio).where(Negocio.id_negocio == ids[0]).values(estado="INACTIVO"))
            s.execute(update(Cliente).where(
                Cliente.id_negocio == ids[0], Cliente.id_cliente == ids[1],
            ).values(estado_cliente="INACTIVO"))


def _comprobar_real(motor, cuenta):
    with Session(motor) as s:
        verificar_consistencia(s, cuenta.id_negocio, cuenta.id_cliente)
        return _foto_estados(s, cuenta.id_negocio, cuenta.id_cliente)


def _competir(monkeypatch, id_cliente, primera, segunda, observar):
    """Fuerza dos órdenes reales sin sustituir SQL, bloqueos ni commits.

    La primera retiene FOR UPDATE hasta que la segunda intenta ese bloqueo.
    Tras el commit de la primera, la segunda espera la fotografía antes de
    continuar. Las sesiones pertenecen a peticiones/conexiones independientes.
    Los eventos tienen límite; las excepciones de los hilos llegan a pytest.
    """
    bloqueada, intentando, confirmada = (threading.Event() for _ in range(3))
    mutex = threading.Lock()
    sesiones = []
    original = Session.refresh

    def refresh(sesion, instancia, *args, **kwargs):
        if not (isinstance(instancia, Cliente) and instancia.id_cliente == id_cliente
                and kwargs.get("with_for_update")):
            return original(sesion, instancia, *args, **kwargs)
        with mutex:
            if sesion in sesiones:
                nueva = False
            else:
                sesiones.append(sesion)
                nueva = True
            es_primera = sesion is sesiones[0]
        if not nueva:
            return original(sesion, instancia, *args, **kwargs)
        if es_primera:
            resultado = original(sesion, instancia, *args, **kwargs)
            bloqueada.set()
            assert intentando.wait(15), "la segunda operación no intentó bloquear al cliente"
        else:
            intentando.set()
            resultado = original(sesion, instancia, *args, **kwargs)
            assert confirmada.wait(15), "no se observó la primera confirmación"
        return resultado

    def ejecutar_primera():
        try:
            respuesta = primera()
            return respuesta, observar()
        finally:
            confirmada.set()

    def ejecutar_segunda():
        assert bloqueada.wait(15), "la primera operación no bloqueó al cliente"
        return segunda()

    def capturar(tarea):
        def ejecutar():
            try:
                return tarea()
            except Exception as exc:
                return exc
        return ejecutar

    with monkeypatch.context() as parche:
        parche.setattr(Session, "refresh", refresh)
        resultados = _en_paralelo(capturar(ejecutar_primera), capturar(ejecutar_segunda))
    for resultado in resultados:
        assert resultado is not None, "operación sin terminar (posible interbloqueo)"
        if isinstance(resultado, Exception):
            raise resultado
    assert len(sesiones) == 2, "se esperaban dos sesiones compitiendo por el cliente"
    (r1, foto), r2 = resultados
    return r1, r2, foto


@pytest.mark.parametrize("primero", ["corte", "pago"])
@pytest.mark.parametrize("desfase_pago", [0, 1])
def test_corte_y_pago_con_ambos_ordenes(cuenta_real, motor, monkeypatch, primero, desfase_pago):
    c = cuenta_real
    creadas = []
    # La segunda obligación conserva deuda elegible si el pago confirma primero.
    for _ in range(2):
        r = _vender(c.http, c.h, c.cuerpo)
        assert r.status_code == 201, r.text
        creadas.append(_obligacion_venta(c.http, c.h, c.id_cliente, r.json()["id_venta"]))
        _comprobar_real(motor, c)
    objetivo, restante = creadas
    _fijar(c.http, datetime(2026, 10, 30, 23, 59))
    instante_corte = a_instante(datetime(2026, 10, 30, 23, 59))

    def reloj_de_operacion(request: Request):
        return RelojFijo(instante_corte + timedelta(microseconds=desfase_pago)
                         if request.url.path.endswith("/pagos") else instante_corte)

    monkeypatch.setitem(c.http.app.dependency_overrides, obtener_reloj, reloj_de_operacion)
    objetivo = _obligacion_venta(c.http, c.h, c.id_cliente, objetivo["id_venta"])
    assert D(objetivo["interes_moratorio"]) > 0
    tareas = {"corte": lambda: c.http.post("/negocio/cortes", headers=c.h),
              "pago": lambda: _pagar(c.http, c.h, objetivo["id_obligacion"], objetivo["total_exigible"])}
    segundo = "pago" if primero == "corte" else "corte"
    r1, r2, fotografia = _competir(monkeypatch, c.id_cliente, tareas[primero], tareas[segundo],
                                  lambda: _comprobar_real(motor, c))
    respuestas = {primero: r1, segundo: r2}
    assert respuestas["corte"].status_code == 200, respuestas["corte"].text
    assert respuestas["pago"].status_code == 201, respuestas["pago"].text
    assert len(respuestas["corte"].json()["generados"]) == 2
    final = _comprobar_real(motor, c)
    assert len(final[0]) == 2
    octubre = next(e for e in final[0] if e.fecha_corte == instante_corte)
    septiembre = next(e for e in final[0] if e.fecha_corte < instante_corte)
    assert octubre.total_moratorio > 0
    assert {fila.id_obligacion for fila in final[1] if fila.id_estado_cuenta == septiembre.id_estado_cuenta} == {
        objetivo["id_obligacion"], restante["id_obligacion"]}
    incluidos = {fila.id_obligacion for fila in final[1] if fila.id_estado_cuenta == octubre.id_estado_cuenta}
    # Un pago posterior al corte se incluye en ambos órdenes de bloqueo. A igual
    # instante, el orden transaccional determina la fotografía ya confirmada.
    assert incluidos == ({objetivo["id_obligacion"], restante["id_obligacion"]} if primero == "corte" or desfase_pago
                         else {restante["id_obligacion"]})
    if primero == "corte":
        assert final == fotografia  # fotografía anterior al pago, todas las columnas
    else:
        assert fotografia == ((), ())
    r = c.http.post("/negocio/cortes", headers=c.h)
    assert r.status_code == 200, r.text
    assert r.json()["generados"] == [] and r.json()["existentes"] == 2
    assert _comprobar_real(motor, c) == final


@pytest.mark.parametrize("primero", ["venta", "pago"])
def test_venta_y_pago_sin_saldos_perdidos(cuenta_real, motor, monkeypatch, primero):
    c = cuenta_real
    r = _vender(c.http, c.h, c.cuerpo)
    assert r.status_code == 201, r.text
    obligacion = _obligacion_venta(c.http, c.h, c.id_cliente, r.json()["id_venta"])
    _comprobar_real(motor, c)
    tareas = {"venta": lambda: _vender(c.http, c.h, c.cuerpo),
              "pago": lambda: _pagar(c.http, c.h, obligacion["id_obligacion"], obligacion["monto_total"])}
    segundo = "pago" if primero == "venta" else "venta"
    r1, r2, _ = _competir(monkeypatch, c.id_cliente, tareas[primero], tareas[segundo],
                          lambda: _comprobar_real(motor, c))
    assert [r1.status_code, r2.status_code] == [201, 201], (r1.text, r2.text)
    _comprobar_real(motor, c)
    with Session(motor) as s:
        assert len(s.scalars(select(Venta).where(Venta.id_cliente == c.id_cliente)).all()) == 2
        assert len(s.scalars(select(Pago).where(Pago.id_cliente == c.id_cliente)).all()) == 1
        assert ventas.credito_utilizado(s, c.id_negocio, c.id_cliente) == CASOS_PAGO_UNICO["TEA-02"]["monto"]


@pytest.mark.parametrize("primero", ["venta", "condicion"])
def test_venta_y_cambio_de_moneda_no_mezclan_deuda(cuenta_real, motor, monkeypatch, primero):
    c = cuenta_real
    _comprobar_real(motor, c)  # comienza sin deuda
    tareas = {"venta": lambda: _vender(c.http, c.h, c.cuerpo),
              "condicion": lambda: c.http.post(f"/negocio/clientes/{c.id_cliente}/condiciones", headers=c.h,
                                                json={**TEA_01, "moneda": "USD"})}
    segundo = "condicion" if primero == "venta" else "venta"
    r1, r2, _ = _competir(monkeypatch, c.id_cliente, tareas[primero], tareas[segundo],
                          lambda: _comprobar_real(motor, c))
    respuestas = {primero: r1, segundo: r2}
    assert respuestas["venta"].status_code == 201, respuestas["venta"].text
    cambio = respuestas["condicion"]
    if primero == "venta":
        assert cambio.status_code == 409, cambio.text
        assert cambio.json()["error"]["codigo"] == "CAMBIO_DE_MONEDA_CON_DEUDA"
    else:
        assert cambio.status_code == 201, cambio.text
    _comprobar_real(motor, c)
    with Session(motor) as s:
        vigente = s.scalars(select(CondicionCredito).where(
            CondicionCredito.id_cliente == c.id_cliente, CondicionCredito.estado_condicion == "ACTIVA")).one()
        assert vigente.moneda == ("PEN" if primero == "venta" else "USD")
        pendientes = s.scalars(select(ObligacionPago).where(
            ObligacionPago.id_negocio == c.id_negocio, ObligacionPago.id_cliente == c.id_cliente,
            ObligacionPago.estado != "PAGADA")).all()
        assert pendientes
        for obligacion in pendientes:
            venta = s.get(Venta, obligacion.id_venta)
            condicion = s.get(CondicionCredito, venta.id_condicion)
            assert condicion.id_cliente == c.id_cliente
            assert condicion.moneda == vigente.moneda
            assert venta.id_condicion == vigente.id_condicion


@pytest.mark.parametrize("intento", range(3))
def test_ventas_con_la_misma_clave_concurrente(cuenta_real, motor, monkeypatch, intento):
    c = cuenta_real
    clave = f"misma-clave-{intento}"
    tarea = lambda: _vender(c.http, c.h, c.cuerpo, clave)
    r1, r2, _ = _competir(monkeypatch, c.id_cliente, tarea, tarea, lambda: _comprobar_real(motor, c))
    assert (r1.status_code, r2.status_code) == (201, 200), (r1.text, r2.text)
    assert r1.json()["id_venta"] == r2.json()["id_venta"]
    assert r1.json()["repetida"] is False and r2.json()["repetida"] is True
    _comprobar_real(motor, c)
    with Session(motor) as s:
        persistidas = s.scalars(select(Venta).where(
            Venta.id_negocio == c.id_negocio, Venta.id_cliente == c.id_cliente)).all()
        assert len(persistidas) == 1
        assert (persistidas[0].id_venta, persistidas[0].clave_idempotencia) == (r1.json()["id_venta"], clave)


@pytest.mark.parametrize("modalidad", ["CUOTAS", "UNICO"])
def test_venta_persiste_la_tasa_devuelta_por_la_funcion(entorno_api, monkeypatch, modalidad):
    esc = poblar(entorno_api.sesion)
    s = entorno_api.sesion
    caso = CASOS_CUOTAS["TEA-01"] if modalidad == "CUOTAS" else CASOS_PAGO_UNICO["TEA-02"]
    crear_condicion(s, esc.cliente_a1, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"])
    producto = crear_producto(s, esc.negocio_a, "TASA_FUNCION", str(caso["monto"]))
    id_producto, id_cliente = producto.id_producto, esc.cliente_a1.id_cliente
    s.commit()
    h = iniciar(entorno_api, esc.admin_a.email)
    _fijar(entorno_api.http, caso["compra"])
    llamadas = []
    centinela = D("1.234567891")

    def convertir(tasa):
        llamadas.append(tasa)
        return centinela

    monkeypatch.setattr(ventas, "tasa_aplicada_porcentual", convertir)
    r = _vender(entorno_api.http, h, _cuerpo(id_cliente, id_producto, modalidad, caso.get("n")))
    assert r.status_code == 201, r.text
    assert len(llamadas) == 1 and isinstance(llamadas[0], D) and llamadas[0] > 0
    assert D(r.json()["tasa_aplicada"]) == centinela
    s.expire_all()
    assert s.get(Venta, r.json()["id_venta"]).tasa_aplicada == centinela
