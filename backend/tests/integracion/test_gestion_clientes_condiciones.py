"""Fase 2B-2 (C y D): clientes, acceso al portal y condiciones de crédito con historial."""

from datetime import datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db.modelos import Cliente, CondicionCredito, ObligacionPago, Producto, Usuario, Venta

from .api_datos import CLAVE, poblar
from .api_util import TEMPORAL, activar_cuenta, auditoria, cabecera, iniciar, sin_secretos
from .datos import registrar_venta

pytestmark = pytest.mark.integracion

TEA_01 = {  # condición del caso TEA-01 del Hito 1
    "moneda": "PEN", "limite_credito": "6500.00", "plazo_maximo_meses": 12,
    "tasa_compensatoria": {"tipo": "EFECTIVA", "valor": "28.5", "periodo": "ANUAL"},
    "tasa_moratoria": {"tipo": "EFECTIVA", "valor": "1.5", "periodo": "MENSUAL"},
    "dia_corte": 30, "hora_corte": "23:59", "dia_pago": 5,
}


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


@pytest.fixture
def admin_a(entorno_api, esc):
    return iniciar(entorno_api, esc.admin_a.email)


@pytest.fixture
def admin_b(entorno_api, esc):
    return iniciar(entorno_api, esc.admin_b.email)


def nuevo_cliente(entorno_api, h, documento="70000001", **extra):
    return entorno_api.http.post("/negocio/clientes", headers=h, json={
        "nombres": "Carla Ficticia", "documento_identidad": documento, "telefono": "987654321",
        "email": "carla@correo.pe", **extra})


# ---------------- Clientes ----------------

def test_registrar_consultar_y_modificar_cliente(entorno_api, esc, admin_a):
    http = entorno_api.http
    r = nuevo_cliente(entorno_api, admin_a)
    assert r.status_code == 201
    c = r.json()
    assert (c["id_negocio"], c["estado_cliente"], c["acceso_portal"], c["id_usuario"]) == (
        esc.negocio_a.id_negocio, "ACTIVO", "ACTIVO", None)
    assert http.get(f"/negocio/clientes/{c['id_cliente']}", headers=admin_a).json()["nombres"] == "Carla Ficticia"
    r = http.patch(f"/negocio/clientes/{c['id_cliente']}", headers=admin_a, json={"telefono": "912345678"})
    assert r.json()["telefono"] == "912345678"
    mod = auditoria(entorno_api, entidad="cliente", id_registro=c["id_cliente"])
    assert [m.accion for m in mod] == ["ALTA", "MODIFICACION"]
    assert mod[1].detalle == {"telefono": {"antes": "987654321", "despues": "912345678"}}
    assert http.patch(f"/negocio/clientes/{c['id_cliente']}", headers=admin_a, json={"id_negocio": 99}).status_code == 422


def test_duplicados_por_negocio(entorno_api, esc, admin_a, admin_b):
    assert nuevo_cliente(entorno_api, admin_a).status_code == 201
    r = nuevo_cliente(entorno_api, admin_a)
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "DOCUMENTO_DUPLICADO")
    assert nuevo_cliente(entorno_api, admin_b).status_code == 201   # mismo documento en otro negocio: válido
    r = entorno_api.http.patch(f"/negocio/clientes/{esc.cliente_a2.id_cliente}", headers=admin_a,
                               json={"documento_identidad": "40000001"})  # documento de cliente_a1
    assert r.json()["error"]["codigo"] == "DOCUMENTO_DUPLICADO"


@pytest.mark.parametrize("cuerpo", [{"documento_identidad": "40-000"}, {"telefono": "abc"}, {"email": "x"},
                                    {"nombres": ""}, {"documento_identidad": "1234567890123"}])
def test_validacion_de_datos_del_cliente(entorno_api, esc, admin_a, cuerpo):
    assert nuevo_cliente(entorno_api, admin_a, **cuerpo).status_code == 422


def test_cliente_de_otro_negocio_responde_404_y_se_audita(entorno_api, esc, admin_a):
    http, ajeno = entorno_api.http, esc.cliente_b1.id_cliente
    for metodo, ruta, extra in (("get", f"/negocio/clientes/{ajeno}", {}),
                                ("patch", f"/negocio/clientes/{ajeno}", {"json": {"nombres": "Hackeado"}}),
                                ("post", f"/negocio/clientes/{ajeno}/desactivar", {}),
                                ("get", f"/negocio/clientes/{ajeno}/condiciones", {}),
                                ("post", f"/negocio/clientes/{ajeno}/condiciones", {"json": TEA_01})):
        r = getattr(http, metodo)(ruta, headers=admin_a, **extra)
        assert r.status_code == 404, (metodo, ruta)
    assert http.get("/negocio/clientes/999999999", headers=admin_a).json() == http.get(
        f"/negocio/clientes/{ajeno}", headers=admin_a).json()
    denegados = [a for a in auditoria(entorno_api, accion="ACCESO_DENEGADO") if a.detalle.get("id_registro") == ajeno]
    assert len(denegados) >= 5 and {d.detalle["motivo"] for d in denegados} == {"RECURSO_DE_OTRO_NEGOCIO"}
    s = entorno_api.sesion
    s.expire_all()
    ficha = s.get(Cliente, ajeno)
    assert (ficha.nombres, ficha.estado_cliente) == ("Ana Torres", "ACTIVO")   # nada cambió
    assert s.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == ajeno)).all() == []


def test_desactivar_cliente_conserva_obligaciones_y_permite_consultar(entorno_api, esc, admin_a):
    s, http = entorno_api.sesion, entorno_api.http
    assert http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=admin_a,
                     json=TEA_01).status_code == 201
    cond = s.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == esc.cliente_a1.id_cliente)).one()
    prod = Producto(id_negocio=esc.negocio_a.id_negocio, codigo="ARROZ", descripcion="Arroz", unidad_medida="saco",
                    precio_credito=D("2840.00"))
    s.add(prod)
    s.flush()
    venta, _ = registrar_venta(s, esc.negocio_a, esc.cliente_a1, cond, [(prod, D("1"))], "CUOTAS",
                               datetime(2026, 9, 5, 10, 0), 6)
    s.commit()
    h_cli = iniciar(entorno_api, "cliente1@correo.pe")
    r = http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/desactivar", headers=admin_a)
    assert r.json()["estado_cliente"] == "INACTIVO"
    s.expire_all()
    assert len(s.scalars(select(ObligacionPago).where(ObligacionPago.id_venta == venta.id_venta)).all()) == 6
    assert s.get(Venta, venta.id_venta).estado == "VIGENTE"
    # El cliente sigue consultando (su token no se revoca: solo deja de poder comprar).
    cuentas = http.get("/cliente/cuentas", headers=h_cli).json()
    assert [c["estado_cliente"] for c in cuentas] == ["INACTIVO"]
    assert http.get(f"/cliente/cuentas/{esc.cliente_a1.id_cliente}/condicion", headers=h_cli).status_code == 200
    assert http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/reactivar", headers=admin_a).json()[
        "estado_cliente"] == "ACTIVO"


# ---------------- Portal ----------------

def test_habilitar_portal_con_cuenta_nueva(entorno_api, esc, admin_a):
    http = entorno_api.http
    id_c = nuevo_cliente(entorno_api, admin_a).json()["id_cliente"]
    r = http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_a, json={"email": "carla@correo.pe"})
    assert r.json()["error"]["codigo"] == "CLAVE_REQUERIDA"
    r = http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_a,
                  json={"email": "Carla@Correo.pe", "password": TEMPORAL})
    assert r.status_code == 201 and r.json()["cuenta_creada"] is True and sin_secretos(r.text)
    h = activar_cuenta(entorno_api, "carla@correo.pe")
    assert [c["id_cliente"] for c in http.get("/cliente/cuentas", headers=h).json()] == [id_c]
    assert http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_a,
                     json={"email": "otra@correo.pe", "password": TEMPORAL}).json()["error"]["codigo"] == "PORTAL_YA_HABILITADO"


def test_invitar_cuenta_existente_requiere_aceptacion_del_titular(entorno_api, esc, admin_b):
    """Auditoría A1: un negocio no puede vincular por sí solo la cuenta de un cliente de otro negocio."""
    http, s = entorno_api.http, entorno_api.sesion
    id_c = nuevo_cliente(entorno_api, admin_b, documento="40000001").json()["id_cliente"]  # Rosa también en B
    r = http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_b,
                  json={"email": "cliente1@correo.pe", "password": TEMPORAL})
    assert r.json()["error"]["codigo"] == "CUENTA_EXISTENTE"   # B no puede fijar la contraseña de la cuenta de A
    r = http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_b, json={"email": "cliente1@correo.pe"})
    assert r.status_code == 201
    assert (r.json()["cuenta_creada"], r.json()["invitacion_pendiente"], r.json()["cliente"]["id_usuario"]) == (
        False, True, None)                                      # invitación, todavía sin vínculo
    h = iniciar(entorno_api, "cliente1@correo.pe", CLAVE)       # su contraseña no cambió
    assert {c["id_negocio"] for c in http.get("/cliente/cuentas", headers=h).json()} == {esc.negocio_a.id_negocio}
    invitaciones = http.get("/cliente/invitaciones", headers=h).json()
    assert [(i["id_cliente"], i["negocio"]) for i in invitaciones] == [(id_c, "Minimarket Don Pepe")]
    # Otro cliente no puede responder una invitación ajena (404 y auditoría).
    h_otro = iniciar(entorno_api, "cliente2@correo.pe")
    assert http.post(f"/cliente/invitaciones/{id_c}/aceptar", headers=h_otro).status_code == 404
    assert auditoria(entorno_api, accion="ACCESO_DENEGADO")[-1].detalle["motivo"] == "INVITACION_AJENA"
    # El titular acepta: la ficha queda vinculada y visible con su sesión actual.
    r = http.post(f"/cliente/invitaciones/{id_c}/aceptar", headers=h)
    assert r.status_code == 200 and r.json()["id_usuario"] == esc.cliente_a1.id_usuario
    assert {c["id_negocio"] for c in http.get("/cliente/cuentas", headers=h).json()} == {
        esc.negocio_a.id_negocio, esc.negocio_b.id_negocio}
    assert http.get("/cliente/invitaciones", headers=h).json() == []
    detalles = [a.detalle.get("portal") for a in auditoria(entorno_api, entidad="cliente", id_registro=id_c)]
    assert detalles[-2:] == ["INVITACION_ENVIADA", "INVITACION_ACEPTADA"]
    # Cuenta compartida: B no puede restablecer su contraseña, y el intento queda auditado.
    r = http.post(f"/negocio/clientes/{id_c}/portal/restablecer-clave", headers=admin_b, json={"password": TEMPORAL})
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "CUENTA_COMPARTIDA")
    assert auditoria(entorno_api, accion="ACCESO_DENEGADO")[-1].detalle["motivo"] == "CUENTA_COMPARTIDA"
    assert http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_b,
                     json={"email": esc.admin_a.email}).json()["error"]["codigo"] == "PORTAL_YA_HABILITADO"


def test_rechazar_y_cancelar_invitaciones(entorno_api, esc, admin_b):
    http, s = entorno_api.http, entorno_api.sesion
    h = iniciar(entorno_api, "cliente1@correo.pe", CLAVE)
    id_1 = nuevo_cliente(entorno_api, admin_b, documento="70000011").json()["id_cliente"]
    http.post(f"/negocio/clientes/{id_1}/portal", headers=admin_b, json={"email": "cliente1@correo.pe"})
    assert http.post(f"/negocio/clientes/{id_1}/portal", headers=admin_b,
                     json={"email": "cliente1@correo.pe"}).json()["error"]["codigo"] == "INVITACION_PENDIENTE"
    r = http.post(f"/cliente/invitaciones/{id_1}/rechazar", headers=h)
    assert r.status_code == 200 and r.json()["id_usuario"] is None and r.json()["invitacion_pendiente"] is False
    # El negocio puede cancelar una invitación pendiente (POST .../portal/desactivar).
    id_2 = nuevo_cliente(entorno_api, admin_b, documento="70000012").json()["id_cliente"]
    http.post(f"/negocio/clientes/{id_2}/portal", headers=admin_b, json={"email": "cliente1@correo.pe"})
    r = http.post(f"/negocio/clientes/{id_2}/portal/desactivar", headers=admin_b)
    assert r.status_code == 200 and r.json()["invitacion_pendiente"] is False
    assert http.get("/cliente/invitaciones", headers=h).json() == []
    assert http.post(f"/cliente/invitaciones/{id_2}/aceptar", headers=h).status_code == 404
    s.expire_all()
    assert s.get(Cliente, id_2).id_usuario is None


def test_cliente_con_solo_invitaciones_puede_entrar_a_aceptarlas(entorno_api, esc, admin_a, admin_b):
    """Cuenta cuya única ficha perdió el acceso: entra solo para ver y aceptar invitaciones."""
    http = entorno_api.http
    http.post(f"/negocio/clientes/{esc.cliente_a2.id_cliente}/portal/desactivar", headers=admin_a)
    assert http.post("/auth/login", json={"email": "cliente2@correo.pe", "password": CLAVE}).status_code == 403
    id_c = nuevo_cliente(entorno_api, admin_b, documento="70000013").json()["id_cliente"]
    http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_b, json={"email": "cliente2@correo.pe"})
    h = iniciar(entorno_api, "cliente2@correo.pe")
    assert http.get("/cliente/cuentas", headers=h).json() == []
    assert http.post(f"/cliente/invitaciones/{id_c}/aceptar", headers=h).status_code == 200
    assert [c["id_cliente"] for c in http.get("/cliente/cuentas", headers=h).json()] == [id_c]


def test_correo_de_cuenta_no_cliente_no_se_vincula(entorno_api, esc, admin_b):
    id_c = nuevo_cliente(entorno_api, admin_b).json()["id_cliente"]
    r = entorno_api.http.post(f"/negocio/clientes/{id_c}/portal", headers=admin_b, json={"email": esc.admin_a.email})
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "EMAIL_DUPLICADO")


def test_retirar_y_restituir_el_acceso_al_portal(entorno_api, esc, admin_a):
    """A1: el negocio A solo afecta a SU ficha; las sesiones del titular en el negocio B continúan."""
    http = entorno_api.http
    h_multi = iniciar(entorno_api, "multi@correo.pe")
    r = http.post(f"/negocio/clientes/{esc.multi_a.id_cliente}/portal/desactivar", headers=admin_a)
    assert r.json()["acceso_portal"] == "INACTIVO"
    # La misma sesión sigue viva, pero ya solo ve la cuenta del negocio B.
    assert [c["id_cliente"] for c in http.get("/cliente/cuentas", headers=h_multi).json()] == [esc.multi_b.id_cliente]
    assert http.get(f"/cliente/cuentas/{esc.multi_a.id_cliente}", headers=h_multi).status_code == 404
    r = http.post(f"/negocio/clientes/{esc.multi_a.id_cliente}/portal/reactivar", headers=admin_a)
    assert r.json()["acceso_portal"] == "ACTIVO"
    # El token anterior a la restitución no vuelve a ver la ficha de A (portal_vigente_desde) ...
    assert [c["id_cliente"] for c in http.get("/cliente/cuentas", headers=h_multi).json()] == [esc.multi_b.id_cliente]
    # ... y un inicio de sesión nuevo sí.
    assert len(http.get("/cliente/cuentas", headers=iniciar(entorno_api, "multi@correo.pe")).json()) == 2
    s = entorno_api.sesion
    s.expire_all()
    assert s.get(Usuario, esc.multi_a.id_usuario).version_credenciales == 0   # sin revocación global


def test_restablecer_clave_de_portal_exclusivo(entorno_api, esc, admin_a):
    http = entorno_api.http
    h_cli = iniciar(entorno_api, "cliente2@correo.pe")
    r = http.post(f"/negocio/clientes/{esc.cliente_a2.id_cliente}/portal/restablecer-clave", headers=admin_a,
                  json={"password": TEMPORAL})
    assert r.status_code == 200
    assert http.get("/cliente/cuentas", headers=h_cli).status_code == 401
    activar_cuenta(entorno_api, "cliente2@correo.pe")
    ultimo = auditoria(entorno_api, accion="CAMBIO_CLAVE")
    assert ultimo[-2].detalle == {"origen": "administrador", "clave_temporal": True}
    assert ultimo[-2].id_negocio == esc.negocio_a.id_negocio


# ---------------- Condiciones de crédito ----------------

def test_condicion_vigente_e_historial_inmutable(entorno_api, esc, admin_a):
    http, s = entorno_api.http, entorno_api.sesion
    url = f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones"
    assert http.get(f"{url}/vigente", headers=admin_a).status_code == 404
    v1 = http.post(url, headers=admin_a, json=TEA_01)
    assert v1.status_code == 201, v1.text
    c1 = v1.json()
    assert (c1["estado_condicion"], c1["fecha_fin_vigencia"], c1["valor_tasa_compensatoria"], c1["limite_credito"]) == (
        "ACTIVA", None, "28.500000000", "6500.00")
    # Una venta usa la versión 1.
    cond1 = s.get(CondicionCredito, c1["id_condicion"])
    prod = Producto(id_negocio=esc.negocio_a.id_negocio, codigo="P1", descripcion="P", unidad_medida="u",
                    precio_credito=D("2840.00"))
    s.add(prod)
    s.flush()
    venta, _ = registrar_venta(s, esc.negocio_a, esc.cliente_a2, cond1, [(prod, D("1"))], "CUOTAS",
                               datetime(2026, 9, 5, 10, 0), 6)
    s.commit()
    cuotas_antes = [(o.numero_cuota, o.monto_total) for o in venta.obligaciones]
    # Versión 2: otras condiciones. La 1 se cierra, no se modifica.
    v2 = http.post(url, headers=admin_a, json={**TEA_01, "limite_credito": "8000.00", "dia_corte": 20,
                                                "tasa_compensatoria": {"tipo": "NOMINAL", "valor": "24",
                                                                       "periodo": "ANUAL", "capitalizacion": "MENSUAL"}})
    assert v2.status_code == 201
    hist = http.get(url, headers=admin_a).json()
    assert [h["id_condicion"] for h in hist] == [v2.json()["id_condicion"], c1["id_condicion"]]
    assert hist[1]["estado_condicion"] == "HISTORICA" and hist[1]["fecha_fin_vigencia"] is not None
    assert (hist[1]["limite_credito"], hist[1]["dia_corte"], hist[1]["tipo_tasa_compensatoria"]) == (
        "6500.00", 30, "EFECTIVA")  # la versión 1 conserva sus valores
    assert http.get(f"{url}/vigente", headers=admin_a).json()["id_condicion"] == v2.json()["id_condicion"]
    # La venta sigue ligada a la versión 1 y sus cuotas no cambiaron.
    s.expire_all()
    v = s.get(Venta, venta.id_venta)
    assert v.id_condicion == c1["id_condicion"]
    assert [(o.numero_cuota, o.monto_total) for o in v.obligaciones] == cuotas_antes
    alta = auditoria(entorno_api, entidad="condicion_credito")[-1]
    assert alta.detalle["reemplaza_a"] == c1["id_condicion"] and alta.detalle["limite_credito"] == "8000.00"


TASA_E = {"tipo": "EFECTIVA", "valor": "28.5", "periodo": "ANUAL"}


@pytest.mark.parametrize("cambio, codigo", [
    ({"tasa_compensatoria": {"tipo": "NOMINAL", "valor": "24", "periodo": "ANUAL"}}, "DATO_FINANCIERO_INVALIDO"),
    ({"tasa_moratoria": {"tipo": "NOMINAL", "valor": "12", "periodo": "ANUAL"}}, "DATO_FINANCIERO_INVALIDO"),
    ({"tasa_compensatoria": {**TASA_E, "capitalizacion": "MENSUAL"}}, "CAPITALIZACION_NO_APLICA"),
    ({"tasa_compensatoria": {**TASA_E, "valor": "-1"}}, "DATOS_INVALIDOS"),
    ({"tasa_compensatoria": {**TASA_E, "valor": "28.1234567891"}}, "DATOS_INVALIDOS"),   # 10 decimales
    ({"tasa_compensatoria": {**TASA_E, "periodo": "SEMANAL"}}, "DATOS_INVALIDOS"),
    ({"limite_credito": "100.005"}, "DATOS_INVALIDOS"),
    ({"limite_credito": "0"}, "DATOS_INVALIDOS"),
    ({"plazo_maximo_meses": 37}, "DATOS_INVALIDOS"),
    ({"plazo_maximo_meses": 0}, "DATOS_INVALIDOS"),
    ({"dia_corte": 32}, "DATOS_INVALIDOS"),
    ({"dia_pago": 0}, "DATOS_INVALIDOS"),
    ({"hora_corte": "23:59:30"}, "HORA_CORTE_INVALIDA"),
    ({"hora_corte": "25:00"}, "DATOS_INVALIDOS"),
    ({"moneda": "EUR"}, "DATOS_INVALIDOS"),
])
def test_validaciones_de_tasas_y_fechas(entorno_api, esc, admin_a, cambio, codigo):
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones", headers=admin_a,
                              json={**TEA_01, **cambio})
    assert (r.status_code, r.json()["error"]["codigo"]) == (422, codigo), r.text
    s = entorno_api.sesion
    s.expire_all()
    assert s.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == esc.cliente_a2.id_cliente)).all() == []


def test_tasas_nominales_y_cuatrimestral_validas(entorno_api, esc, admin_a):
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones", headers=admin_a, json={
        **TEA_01, "moneda": "USD",
        "tasa_compensatoria": {"tipo": "NOMINAL", "valor": "18", "periodo": "ANUAL", "capitalizacion": "TRIMESTRAL"},
        "tasa_moratoria": {"tipo": "NOMINAL", "valor": "12", "periodo": "CUATRIMESTRAL", "capitalizacion": "MENSUAL"}})
    assert r.status_code == 201
    c = r.json()
    assert (c["moneda"], c["frecuencia_capitalizacion"], c["periodo_tasa_moratoria"]) == ("USD", "TRIMESTRAL", "CUATRIMESTRAL")


def test_cambio_de_moneda_con_deuda_se_bloquea(entorno_api, esc, admin_a):
    """2B-3: la deuda pendiente impide cambiar de moneda, sin cerrar la condición vigente."""
    http, s = entorno_api.http, entorno_api.sesion
    url = f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones"
    c1 = http.post(url, headers=admin_a, json=TEA_01).json()
    prod = Producto(id_negocio=esc.negocio_a.id_negocio, codigo="P2", descripcion="P", unidad_medida="u",
                    precio_credito=D("100.00"))
    s.add(prod)
    s.flush()
    venta, _ = registrar_venta(s, esc.negocio_a, esc.cliente_a2, s.get(CondicionCredito, c1["id_condicion"]),
                               [(prod, D("1"))], "UNICO", datetime(2026, 9, 5, 10, 0))
    s.commit()
    r = http.post(url, headers=admin_a, json={**TEA_01, "moneda": "USD"})
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "CAMBIO_DE_MONEDA_CON_DEUDA")
    hist = http.get(url, headers=admin_a).json()
    assert len(hist) == 1 and hist[0]["estado_condicion"] == "ACTIVA"
    assert hist[0]["fecha_fin_vigencia"] is None and hist[0]["moneda"] == "PEN"
    s.expire_all()
    assert s.get(Venta, venta.id_venta).id_condicion == c1["id_condicion"]   # la venta conserva su versión en PEN
    assert http.post(url, headers=admin_a, json=TEA_01).status_code == 201


def test_el_cliente_ve_su_condicion_y_no_la_de_otro(entorno_api, esc, admin_a):
    http = entorno_api.http
    http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=admin_a, json=TEA_01)
    http.post(f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones", headers=admin_a, json=TEA_01)
    h1 = iniciar(entorno_api, "cliente1@correo.pe")
    assert http.get(f"/cliente/cuentas/{esc.cliente_a1.id_cliente}/condicion", headers=h1).json()[
        "limite_credito"] == "6500.00"
    r = http.get(f"/cliente/cuentas/{esc.cliente_a2.id_cliente}/condicion", headers=h1)
    assert r.status_code == 404
    assert auditoria(entorno_api, accion="ACCESO_DENEGADO")[-1].detalle["motivo"] == "RECURSO_DE_OTRO_CLIENTE"
