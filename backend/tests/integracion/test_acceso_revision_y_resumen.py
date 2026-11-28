"""Auditoría visual frente al prototipo aprobado (Hito 2):

- Accesos de revisión del inicio de sesión: solo correos configurados, activos y con el rol anunciado;
  nunca contraseñas. El ingreso sigue exigiendo la clave real.
- Resumen de cartera del negocio (pantalla de inicio): mismas reglas que el crédito utilizado y la
  liquidación a la fecha local, aislado por negocio.
"""

import dataclasses
from datetime import timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.config import leer_cuentas_revision
from app.db.modelos import ObligacionPago
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS
from .api_datos import CLAVE, poblar
from .api_util import iniciar
from .test_pagos import crear_venta

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def configurar(entorno_api, texto):
    entorno_api.app.state.config = dataclasses.replace(entorno_api.config,
                                                       cuentas_revision=leer_cuentas_revision(texto))


# ---------------- Accesos de revisión ----------------

def test_sin_configuracion_no_hay_accesos_de_revision(entorno_api, esc):
    r = entorno_api.http.get("/auth/cuentas-revision")
    assert r.status_code == 200 and r.json() == []


def test_accesos_de_revision_en_orden_del_prototipo_y_sin_claves(entorno_api, esc):
    configurar(entorno_api, "plataforma=soporte@creditpyme.pe, cliente=CLIENTE1@correo.pe,negocio=admin@santarosa.pe")
    r = entorno_api.http.get("/auth/cuentas-revision")
    assert r.status_code == 200
    assert r.json() == [
        {"perfil": "negocio", "email": "admin@santarosa.pe", "descripcion": "Bodega Santa Rosa"},
        {"perfil": "cliente", "email": "cliente1@correo.pe", "descripcion": "Rosa Quispe"},
        {"perfil": "plataforma", "email": "soporte@creditpyme.pe", "descripcion": "Equipo CreditPyme"},
    ]
    assert CLAVE not in r.text and "argon2" not in r.text.lower()
    # El acceso sigue siendo real: el correo publicado no basta.
    assert entorno_api.http.post("/auth/login", json={"email": "admin@santarosa.pe", "password": "x" * 12}).status_code == 401
    assert entorno_api.http.post("/auth/login", json={"email": "admin@santarosa.pe", "password": CLAVE}).status_code == 200


@pytest.mark.parametrize("texto", [
    "negocio=soporte@creditpyme.pe",           # el rol real no coincide con el perfil anunciado
    "negocio=inactivo@santarosa.pe",           # cuenta INACTIVA
    "negocio=admin@cerrado.pe",                # su único negocio está dado de baja
    "cliente=cliente.sinportal@correo.pe",     # acceso al portal retirado
    "cliente=no.existe@correo.pe",             # cuenta inexistente
])
def test_cuentas_no_habilitadas_no_se_anuncian(entorno_api, esc, texto):
    configurar(entorno_api, texto)
    assert entorno_api.http.get("/auth/cuentas-revision").json() == []


@pytest.mark.parametrize("texto", ["admin=a@b.pe", "negocio=a@b.pe,negocio=c@d.pe", "negocio=sin-arroba",
                                   "cliente=a@b.pe=x"])
def test_configuracion_invalida_se_rechaza(texto):
    with pytest.raises(RuntimeError):
        leer_cuentas_revision(texto)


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
