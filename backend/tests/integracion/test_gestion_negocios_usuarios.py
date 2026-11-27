"""Fase 2B-2 (A y B): administración de negocios, usuarios y credenciales."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.db.modelos import Negocio, Usuario
from app.servicios import negocios as servicio_negocios

from .api_datos import CLAVE, poblar
from .api_util import CLAVE_NUEVA, TEMPORAL, activar_cuenta, auditoria, cabecera, iniciar, sin_secretos

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


@pytest.fixture
def plat(entorno_api, esc):
    return iniciar(entorno_api, "soporte@creditpyme.pe")


def nuevo_negocio(entorno_api, plat, ruc="20777777771", email="admin@nuevo.pe", **extra):
    cuerpo = {"nombre_comercial": "Bodega Nueva", "ruc": ruc, "rubro": "Bodega", "representante": "Ana Ficticia",
              "administrador": {"email": email, "password": TEMPORAL}, **extra}
    return entorno_api.http.post("/plataforma/negocios", headers=plat, json=cuerpo)


# ---------------- Negocios ----------------

def test_afiliar_negocio_con_administrador_nuevo(entorno_api, esc, plat):
    r = nuevo_negocio(entorno_api, plat)
    assert r.status_code == 201, r.text
    n = r.json()
    assert (n["estado"], n["zona_horaria"], n["fecha_baja"]) == ("ACTIVO", "America/Lima", None)
    assert n["fecha_afiliacion"] == datetime.now(ZoneInfo("America/Lima")).date().isoformat()
    admin = entorno_api.sesion.get(Usuario, n["id_usuario_admin"])
    assert (admin.rol, admin.debe_cambiar_clave, admin.password_hash.startswith("$argon2id$")) == ("NEGOCIO", True, True)
    altas = auditoria(entorno_api, accion="ALTA")
    assert {(a.entidad, a.id_registro) for a in altas[-2:]} == {("usuario", admin.id_usuario), ("negocio", n["id_negocio"])}
    assert sin_secretos(r.text) and all(TEMPORAL not in str(a.detalle) for a in altas)
    # El administrador nuevo opera tras cambiar su contraseña temporal.
    h = activar_cuenta(entorno_api, "admin@nuevo.pe")
    assert entorno_api.http.get("/negocio/actual", headers=h).json()["id_negocio"] == n["id_negocio"]


def test_afiliar_con_administrador_existente_sin_negocio(entorno_api, esc, plat):
    r = entorno_api.http.post("/plataforma/usuarios", headers=plat,
                              json={"email": "libre@negocio.pe", "password": TEMPORAL, "rol": "NEGOCIO"})
    assert r.status_code == 201
    id_libre = r.json()["id_usuario"]
    r = nuevo_negocio(entorno_api, plat, administrador=None, id_usuario_admin=id_libre)
    assert r.status_code == 201 and r.json()["id_usuario_admin"] == id_libre


@pytest.mark.parametrize("cuerpo, estado, codigo", [
    ({"ruc": "20111111111"}, 409, "RUC_DUPLICADO"),                       # RUC del negocio A
    ({"ruc": "2011111111"}, 422, "DATOS_INVALIDOS"),                      # 10 dígitos
    ({"ruc": "2011111111X"}, 422, "DATOS_INVALIDOS"),
    ({"zona_horaria": "Lima/Peru"}, 422, "ZONA_HORARIA_INVALIDA"),
    ({"administrador": None}, 422, "ADMINISTRADOR_REQUERIDO"),
    ({"email": "admin@santarosa.pe"}, 409, "EMAIL_DUPLICADO"),
    ({"email": "sin-arroba"}, 422, "EMAIL_INVALIDO"),
])
def test_validaciones_al_afiliar(entorno_api, esc, plat, cuerpo, estado, codigo):
    extra = {k: v for k, v in cuerpo.items() if k not in ("ruc", "email")}
    r = nuevo_negocio(entorno_api, plat, ruc=cuerpo.get("ruc", "20777777771"),
                      email=cuerpo.get("email", "admin@nuevo.pe"), **extra)
    assert (r.status_code, r.json()["error"]["codigo"]) == (estado, codigo), r.text
    s = entorno_api.sesion
    s.expire_all()
    assert s.scalars(select(Negocio).where(Negocio.ruc == "20777777771")).first() is None   # nada a medias
    assert s.scalars(select(Usuario).where(Usuario.email == "admin@nuevo.pe")).first() is None


@pytest.mark.parametrize("campo, estado, codigo", [
    ("admin_a", 409, "ADMINISTRADOR_CON_NEGOCIO_ACTIVO"),
    ("cliente", 422, "ADMINISTRADOR_INVALIDO"),
    ("inactivo", 409, "ADMINISTRADOR_INACTIVO"),
])
def test_administrador_existente_invalido(entorno_api, esc, plat, campo, estado, codigo):
    id_admin = esc.cliente_a1.id_usuario if campo == "cliente" else getattr(esc, campo).id_usuario
    r = nuevo_negocio(entorno_api, plat, administrador=None, id_usuario_admin=id_admin)
    assert (r.status_code, r.json()["error"]["codigo"]) == (estado, codigo)


def test_modificar_negocio_solo_campos_permitidos(entorno_api, esc, plat):
    url = f"/plataforma/negocios/{esc.negocio_a.id_negocio}"
    r = entorno_api.http.patch(url, headers=plat, json={"nombre_comercial": "Santa Rosa SAC", "rubro": "Minimarket"})
    assert r.status_code == 200 and r.json()["nombre_comercial"] == "Santa Rosa SAC"
    ultima = auditoria(entorno_api, accion="MODIFICACION", entidad="negocio")[-1]
    assert ultima.detalle == {"nombre_comercial": {"antes": "Bodega Santa Rosa", "despues": "Santa Rosa SAC"},
                              "rubro": {"antes": "Bodega", "despues": "Minimarket"}}
    for cuerpo in ({"ruc": "20999999999"}, {"estado": "INACTIVO"}, {"id_usuario_admin": 1}):
        assert entorno_api.http.patch(url, headers=plat, json=cuerpo).status_code == 422, cuerpo
    assert entorno_api.http.patch(url, headers=plat, json={"zona_horaria": "Nada/Nada"}).status_code == 422


def test_baja_y_reactivacion_de_negocio(entorno_api, esc, plat):
    http, id_a = entorno_api.http, esc.negocio_a.id_negocio
    h_admin = iniciar(entorno_api, esc.admin_a.email)
    h_cli = iniciar(entorno_api, "cliente1@correo.pe")
    r = http.post(f"/plataforma/negocios/{id_a}/baja", headers=plat)
    assert r.status_code == 200 and r.json()["estado"] == "INACTIVO" and r.json()["fecha_baja"] is not None
    # Acceso cortado al instante, registros conservados.
    assert http.get("/negocio/actual", headers=h_admin).status_code == 401
    assert http.get("/cliente/cuentas", headers=h_cli).status_code == 401
    assert http.post("/auth/login", json={"email": esc.admin_a.email, "password": CLAVE}).status_code == 403
    assert len(http.get("/plataforma/negocios", headers=plat, params={"estado": "INACTIVO"}).json()) >= 2
    assert http.post(f"/plataforma/negocios/{id_a}/baja", headers=plat).json()["error"]["codigo"] == "ESTADO_SIN_CAMBIO"
    # Reactivación: los tokens anteriores a la baja NO reviven (decisión 4).
    r = http.post(f"/plataforma/negocios/{id_a}/reactivar", headers=plat)
    assert r.status_code == 200 and r.json()["fecha_baja"] is None
    # Administrador: su versión de credenciales cambió. Cliente: sus sesiones en OTROS negocios no se cierran
    # (A1), pero este negocio ya no es visible con un token anterior a la reactivación.
    r = http.get("/negocio/actual", headers=h_admin)
    assert (r.status_code, r.json()["error"]["codigo"]) == (401, "SESION_REVOCADA")
    r = http.get("/cliente/cuentas", headers=h_cli)
    assert (r.status_code, r.json()["error"]["codigo"]) == (401, "ACCESO_REVOCADO")
    assert http.get("/cliente/cuentas", headers=iniciar(entorno_api, "cliente1@correo.pe")).status_code == 200
    assert http.get("/negocio/actual", headers=iniciar(entorno_api, esc.admin_a.email)).status_code == 200
    acciones = [a.accion for a in auditoria(entorno_api, entidad="negocio", id_registro=id_a)]
    assert acciones[-2:] == ["BAJA", "MODIFICACION"]


def test_no_se_reactiva_si_el_administrador_ya_tiene_otro_negocio_activo(entorno_api, esc, plat):
    http = entorno_api.http
    inactivo = entorno_api.sesion.scalars(select(Negocio).where(Negocio.nombre_comercial == "Negocio anterior dado de baja")).one()
    r = http.post(f"/plataforma/negocios/{inactivo.id_negocio}/reactivar", headers=plat)
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "ADMINISTRADOR_CON_NEGOCIO_ACTIVO")


def test_cambiar_administrador(entorno_api, esc, plat):
    http = entorno_api.http
    h_viejo = iniciar(entorno_api, esc.admin_a.email)
    id_nuevo = http.post("/plataforma/usuarios", headers=plat, json={
        "email": "relevo@santarosa.pe", "password": TEMPORAL, "rol": "NEGOCIO"}).json()["id_usuario"]
    r = http.put(f"/plataforma/negocios/{esc.negocio_a.id_negocio}/administrador", headers=plat,
                 json={"id_usuario_admin": id_nuevo})
    assert r.status_code == 200 and r.json()["id_usuario_admin"] == id_nuevo
    assert http.get("/negocio/actual", headers=h_viejo).status_code == 401
    h = activar_cuenta(entorno_api, "relevo@santarosa.pe")
    assert http.get("/negocio/actual", headers=h).json()["id_negocio"] == esc.negocio_a.id_negocio
    r = http.put(f"/plataforma/negocios/{esc.negocio_b.id_negocio}/administrador", headers=plat,
                 json={"id_usuario_admin": id_nuevo})
    assert r.json()["error"]["codigo"] == "ADMINISTRADOR_CON_NEGOCIO_ACTIVO"


@pytest.mark.parametrize("email", ["admin@santarosa.pe", "cliente1@correo.pe"])
def test_solo_la_plataforma_administra_negocios_y_queda_auditado(entorno_api, esc, email):
    h = iniciar(entorno_api, email)
    http = entorno_api.http
    antes = len(auditoria(entorno_api, accion="ACCESO_DENEGADO"))
    for metodo, ruta in (("post", "/plataforma/negocios"), ("get", "/plataforma/usuarios"),
                         ("post", f"/plataforma/negocios/{esc.negocio_b.id_negocio}/baja")):
        r = getattr(http, metodo)(ruta, headers=h, **({"json": {}} if metodo == "post" else {}))
        assert r.status_code in (403, 422), (ruta, r.status_code)
    denegados = auditoria(entorno_api, accion="ACCESO_DENEGADO")[antes:]
    assert {d.detalle["motivo"] for d in denegados} == {"PERMISO_INSUFICIENTE"} and len(denegados) >= 2
    assert entorno_api.sesion.get(Negocio, esc.negocio_b.id_negocio).estado == "ACTIVO"


# ---------------- Usuarios y credenciales ----------------

def test_crear_cuentas_y_contrasena_temporal(entorno_api, esc, plat):
    http = entorno_api.http
    r = http.post("/plataforma/usuarios", headers=plat, json={"email": "Otro@CreditPyme.pe", "password": TEMPORAL,
                                                               "rol": "PLATAFORMA"})
    assert r.status_code == 201 and r.json()["email"] == "otro@creditpyme.pe" and r.json()["debe_cambiar_clave"]
    assert sin_secretos(r.text)
    assert http.post("/plataforma/usuarios", headers=plat, json={"email": "otro@creditpyme.pe", "password": TEMPORAL,
                                                                  "rol": "NEGOCIO"}).status_code == 409
    assert http.post("/plataforma/usuarios", headers=plat, json={"email": "c@x.pe", "password": TEMPORAL,
                                                                  "rol": "CLIENTE"}).status_code == 422
    assert http.post("/plataforma/usuarios", headers=plat, json={"email": "d@x.pe", "password": "corta",
                                                                  "rol": "NEGOCIO"}).status_code == 422
    # Con la contraseña temporal solo se consulta /auth/yo y se cambia la contraseña.
    login = http.post("/auth/login", json={"email": "otro@creditpyme.pe", "password": TEMPORAL}).json()
    assert login["debe_cambiar_clave"] is True
    h_temp = cabecera(login["access_token"])
    assert http.get("/auth/yo", headers=h_temp).json()["debe_cambiar_clave"] is True
    r = http.get("/plataforma/negocios", headers=h_temp)
    assert (r.status_code, r.json()["error"]["codigo"]) == (403, "CAMBIO_DE_CLAVE_REQUERIDO")
    h = activar_cuenta(entorno_api, "otro@creditpyme.pe")
    assert http.get("/plataforma/negocios", headers=h).status_code == 200
    assert http.get("/auth/yo", headers=h_temp).json()["error"]["codigo"] == "SESION_REVOCADA"


def test_cambiar_la_contrasena_propia(entorno_api, esc):
    http = entorno_api.http
    h_otro_dispositivo = iniciar(entorno_api, esc.admin_b.email)
    h = iniciar(entorno_api, esc.admin_b.email)
    r = http.post("/auth/cambiar-clave", headers=h, json={"clave_actual": "Equivocada-1234", "clave_nueva": CLAVE_NUEVA})
    assert (r.status_code, r.json()["error"]["codigo"]) == (422, "CLAVE_ACTUAL_INCORRECTA")
    assert auditoria(entorno_api, accion="ACCESO_DENEGADO")[-1].detalle["motivo"] == "CLAVE_ACTUAL_INCORRECTA"
    r = http.post("/auth/cambiar-clave", headers=h, json={"clave_actual": CLAVE, "clave_nueva": CLAVE})
    assert r.json()["error"]["codigo"] == "CLAVE_REPETIDA"
    r = http.post("/auth/cambiar-clave", headers=h, json={"clave_actual": CLAVE, "clave_nueva": CLAVE_NUEVA})
    assert r.status_code == 200
    nuevo = cabecera(r.json()["access_token"])
    # Todas las sesiones anteriores quedan revocadas; la nueva funciona.
    for anterior in (h, h_otro_dispositivo):
        assert http.get("/negocio/actual", headers=anterior).json()["error"]["codigo"] == "SESION_REVOCADA"
    assert http.get("/negocio/actual", headers=nuevo).status_code == 200
    assert http.post("/auth/login", json={"email": esc.admin_b.email, "password": CLAVE}).status_code == 401
    assert iniciar(entorno_api, esc.admin_b.email, CLAVE_NUEVA)
    cambio = auditoria(entorno_api, accion="CAMBIO_CLAVE")[-1]
    assert (cambio.id_usuario, cambio.detalle) == (esc.admin_b.id_usuario, {"origen": "titular"})


def test_desactivar_y_reactivar_cuenta_invalida_tokens(entorno_api, esc, plat):
    http, id_b = entorno_api.http, esc.admin_b.id_usuario
    h_b = iniciar(entorno_api, esc.admin_b.email)
    assert http.post(f"/plataforma/usuarios/{id_b}/desactivar", headers=plat).json()["estado"] == "INACTIVO"
    assert http.get("/negocio/actual", headers=h_b).status_code == 401
    assert http.post("/auth/login", json={"email": esc.admin_b.email, "password": CLAVE}).status_code == 403
    assert http.post(f"/plataforma/usuarios/{id_b}/reactivar", headers=plat).json()["estado"] == "ACTIVO"
    r = http.get("/negocio/actual", headers=h_b)   # el token anterior a la desactivación no revive
    assert (r.status_code, r.json()["error"]["codigo"]) == (401, "SESION_REVOCADA")
    assert http.get("/negocio/actual", headers=iniciar(entorno_api, esc.admin_b.email)).status_code == 200


def test_protecciones_de_las_cuentas_de_plataforma(entorno_api, esc, plat):
    http, propio = entorno_api.http, esc.plataforma.id_usuario
    r = http.post(f"/plataforma/usuarios/{propio}/desactivar", headers=plat)
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "OPERACION_NO_PERMITIDA")
    r = http.post(f"/plataforma/usuarios/{propio}/restablecer-clave", headers=plat, json={"password": TEMPORAL})
    assert r.json()["error"]["codigo"] == "OPERACION_NO_PERMITIDA"
    # Con otro administrador de plataforma activo, el primero sí puede desactivar al segundo, pero no al último.
    id_otro = http.post("/plataforma/usuarios", headers=plat, json={"email": "segundo@creditpyme.pe",
                                                                     "password": TEMPORAL, "rol": "PLATAFORMA"}).json()["id_usuario"]
    h_otro = activar_cuenta(entorno_api, "segundo@creditpyme.pe")
    assert http.post(f"/plataforma/usuarios/{propio}/desactivar", headers=h_otro).status_code == 200
    r = http.post(f"/plataforma/usuarios/{id_otro}/desactivar", headers=h_otro)
    assert r.json()["error"]["codigo"] == "OPERACION_NO_PERMITIDA"  # sería el último (y es él mismo)


def test_restablecer_clave_por_la_plataforma(entorno_api, esc, plat):
    http = entorno_api.http
    h_b = iniciar(entorno_api, esc.admin_b.email)
    r = http.post(f"/plataforma/usuarios/{esc.admin_b.id_usuario}/restablecer-clave", headers=plat,
                  json={"password": TEMPORAL})
    assert r.status_code == 200 and r.json()["debe_cambiar_clave"] is True and sin_secretos(r.text)
    assert http.get("/negocio/actual", headers=h_b).status_code == 401
    assert http.post("/auth/login", json={"email": esc.admin_b.email, "password": CLAVE}).status_code == 401
    activar_cuenta(entorno_api, esc.admin_b.email)


def test_ninguna_respuesta_de_usuarios_expone_secretos(entorno_api, esc, plat):
    http = entorno_api.http
    for r in (http.get("/plataforma/usuarios", headers=plat),
              http.get(f"/plataforma/usuarios/{esc.admin_a.id_usuario}", headers=plat),
              http.get("/auth/yo", headers=plat),
              http.get("/plataforma/negocios", headers=plat)):
        assert r.status_code == 200 and sin_secretos(r.text)
    assert all("password_hash" not in str(a.detalle) and "$argon2" not in str(a.detalle) for a in auditoria(entorno_api))


def test_unicidad_del_negocio_activo_tambien_en_la_base(entorno_api, esc):
    """Aunque el servicio lo valida, la base impide dos negocios activos para un administrador (0002)."""
    from sqlalchemy.exc import IntegrityError
    s = entorno_api.sesion
    with pytest.raises(IntegrityError, match="ux_negocio_admin_activo"):
        with s.begin_nested():
            s.add(Negocio(id_usuario_admin=esc.admin_a.id_usuario, nombre_comercial="Duplicado", ruc="20123123123",
                          rubro="x", representante="x"))
            s.flush()
    assert servicio_negocios.CAMPOS_MODIFICABLES == ("nombre_comercial", "rubro", "representante", "zona_horaria")


def test_nadie_se_desactiva_a_si_mismo_aunque_no_sea_el_ultimo(entorno_api, esc, plat):
    """Aísla la autoprotección de la regla del último administrador: aquí hay dos activos."""
    http = entorno_api.http
    http.post("/plataforma/usuarios", headers=plat, json={"email": "tercero@creditpyme.pe", "password": TEMPORAL,
                                                           "rol": "PLATAFORMA"})
    h_tercero = activar_cuenta(entorno_api, "tercero@creditpyme.pe")
    propio = http.get("/auth/yo", headers=h_tercero).json()["id_usuario"]
    r = http.post(f"/plataforma/usuarios/{propio}/desactivar", headers=h_tercero)
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "OPERACION_NO_PERMITIDA")
    assert "propia cuenta" in r.json()["error"]["mensaje"]
    assert entorno_api.sesion.get(Usuario, propio).estado == "ACTIVO"
