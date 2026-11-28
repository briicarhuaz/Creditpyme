"""Acceso por perfil y resumen de cartera (Hito 2):

- Inicio de sesión por perfil: el perfil elegido se contrasta con el rol real después de validar la
  contraseña; no se publican cuentas de demostración.
- Resumen de cartera del negocio (pantalla de inicio): mismas reglas que el crédito utilizado y la
  liquidación a la fecha local, aislado por negocio.
"""

from datetime import timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db.modelos import ObligacionPago
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS
from .api_datos import CLAVE, poblar
from .api_util import auditoria, iniciar, ultimo_id_auditoria
from .test_pagos import crear_venta

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def login(entorno_api, email, perfil, clave=CLAVE):
    return entorno_api.http.post("/auth/login", json={"email": email, "password": clave, "perfil": perfil})


# ---------------- Acceso por perfil ----------------

def test_no_se_publican_cuentas_de_demostracion(entorno_api, esc):
    assert entorno_api.http.get("/auth/cuentas-revision").status_code == 404


@pytest.mark.parametrize("email,perfil", [("soporte@creditpyme.pe", "PLATAFORMA"), ("admin@santarosa.pe", "NEGOCIO"),
                                          ("cliente1@correo.pe", "CLIENTE")])
def test_perfil_correcto_inicia_sesion(entorno_api, esc, email, perfil):
    r = login(entorno_api, email, perfil)
    assert r.status_code == 200, r.text
    assert r.json()["rol"] == perfil


@pytest.mark.parametrize("email,perfil", [("soporte@creditpyme.pe", "NEGOCIO"), ("admin@santarosa.pe", "CLIENTE"),
                                          ("cliente1@correo.pe", "PLATAFORMA")])
def test_perfil_distinto_no_emite_token_y_se_audita(entorno_api, esc, email, perfil):
    marca = ultimo_id_auditoria(entorno_api)
    r = login(entorno_api, email, perfil)
    assert r.status_code == 403 and r.json()["error"]["codigo"] == "PERFIL_INCORRECTO"
    assert "access_token" not in r.text
    fallos = [a for a in auditoria(entorno_api, accion="LOGIN_FALLIDO") if a.id_auditoria > marca]
    assert [a.detalle["motivo"] for a in fallos] == ["PERFIL_INCORRECTO"]


def test_perfil_con_clave_incorrecta_responde_igual_que_cualquier_error(entorno_api, esc):
    # No revela el perfil de un correo ajeno: sin contraseña correcta, siempre 401 con el mismo mensaje.
    a = login(entorno_api, "admin@santarosa.pe", "CLIENTE", clave="Incorrecta-2026")
    b = login(entorno_api, "no.existe@correo.pe", "CLIENTE", clave="Incorrecta-2026")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_perfil_no_valido_se_rechaza(entorno_api, esc):
    assert login(entorno_api, "admin@santarosa.pe", "ADMIN").status_code == 422


# ---------------- Resumen de cartera ----------------

def test_resumen_de_cartera_coincide_con_las_obligaciones(entorno_api, esc):
    caso = CASOS_CUOTAS["TEA-01"]
    venta, h, obligaciones = crear_venta(entorno_api, esc, caso, modalidad="CUOTAS")
    primera = min(o["fecha_vencimiento"] for o in obligaciones)
    # Un día después del primer vencimiento (hora local del negocio): la cuota 1 está vencida.
    from datetime import date, datetime
    dia = date.fromisoformat(primera) + timedelta(days=1)
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(dia.year, dia.month, dia.day, 12, 0),
                                                       esc.negocio_a.zona_horaria))
    r = entorno_api.http.get("/negocio/resumen", headers=h)
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["fecha"] == dia.isoformat() and datos["ventas_vigentes"] == 1

    s = entorno_api.sesion
    s.expire_all()
    filas = s.scalars(select(ObligacionPago).where(ObligacionPago.id_venta == venta["id_venta"])).all()
    capital = sum((o.amortizacion for o in filas if o.estado != "PAGADA"), D("0"))
    vencidas = [o for o in filas if o.estado != "PAGADA" and o.fecha_vencimiento < dia]
    proximas = [o for o in filas if o.estado != "PAGADA" and dia <= o.fecha_vencimiento <= dia + timedelta(days=30)]
    (cartera,) = datos["carteras"]
    assert D(cartera["capital_por_cobrar"]) == capital == D(venta["credito_utilizado"])
    assert cartera["obligaciones_vencidas"] == len(vencidas) == 1
    assert D(cartera["monto_vencido"]) == sum((o.monto_total for o in vencidas), D("0"))
    assert cartera["cuotas_proximas"] == len(proximas)
    assert D(cartera["monto_proximo"]) == sum((o.monto_total for o in proximas), D("0"))
    assert D(cartera["linea_total"]) - D(cartera["capital_por_cobrar"]) == D(cartera["linea_disponible"])
    assert [p["id_obligacion"] for p in datos["cobros_proximos"]] == [o.id_obligacion for o in
                                                                     sorted(proximas, key=lambda o: o.fecha_vencimiento)][:5]
    assert all(p["cliente"] == esc.cliente_a1.nombres and p["total_cuotas"] == caso["n"] for p in datos["cobros_proximos"])

    # Aislamiento: el negocio B no ve la cartera de A.
    otro = entorno_api.http.get("/negocio/resumen", headers=iniciar(entorno_api, esc.admin_b.email)).json()
    assert otro["ventas_vigentes"] == 0 and otro["cobros_proximos"] == []
    assert all(D(c["capital_por_cobrar"]) == 0 for c in otro["carteras"])


@pytest.mark.parametrize("email", ["soporte@creditpyme.pe", "cliente1@correo.pe"])
def test_resumen_solo_para_el_negocio(entorno_api, esc, email):
    assert entorno_api.http.get("/negocio/resumen", headers=iniciar(entorno_api, email)).status_code == 403
