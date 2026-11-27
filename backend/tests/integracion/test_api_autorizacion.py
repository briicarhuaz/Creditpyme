"""Autorización por perfil y aislamiento entre negocios y entre clientes."""

import pytest

from .api_datos import CLAVE, poblar

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


@pytest.fixture
def tokens(entorno_api, esc):
    def token(email):
        r = entorno_api.http.post("/auth/login", json={"email": email, "password": CLAVE})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return {
        "PLATAFORMA": token("soporte@creditpyme.pe"),
        "NEGOCIO_A": token("admin@santarosa.pe"),
        "NEGOCIO_B": token("admin@donpepe.pe"),
        "CLIENTE_A1": token("cliente1@correo.pe"),
        "CLIENTE_A2": token("cliente2@correo.pe"),
        "CLIENTE_B1": token("cliente3@correo.pe"),
        "MULTI": token("multi@correo.pe"),
    }


# ---------------- Matriz de permisos por perfil ----------------

MATRIZ = {
    "/plataforma/negocios": {"PLATAFORMA": 200, "NEGOCIO_A": 403, "CLIENTE_A1": 403},
    "/negocio/actual": {"PLATAFORMA": 403, "NEGOCIO_A": 200, "CLIENTE_A1": 403},
    "/negocio/clientes": {"PLATAFORMA": 403, "NEGOCIO_A": 200, "CLIENTE_A1": 403},
    "/cliente/cuentas": {"PLATAFORMA": 403, "NEGOCIO_A": 403, "CLIENTE_A1": 200},
    "/auth/yo": {"PLATAFORMA": 200, "NEGOCIO_A": 200, "CLIENTE_A1": 200},
}


@pytest.mark.parametrize("ruta", list(MATRIZ))
@pytest.mark.parametrize("perfil", ["PLATAFORMA", "NEGOCIO_A", "CLIENTE_A1"])
def test_matriz_de_permisos(entorno_api, tokens, ruta, perfil):
    r = entorno_api.http.get(ruta, headers=tokens[perfil])
    assert r.status_code == MATRIZ[ruta][perfil], (ruta, perfil, r.text)
    if r.status_code == 403:
        assert r.json()["error"]["codigo"] == "PERMISO_DENEGADO"


def test_plataforma_ve_todos_los_negocios(entorno_api, esc, tokens):
    r = entorno_api.http.get("/plataforma/negocios", headers=tokens["PLATAFORMA"])
    ids = {n["id_negocio"] for n in r.json()}
    assert {esc.negocio_a.id_negocio, esc.negocio_b.id_negocio} <= ids


# ---------------- Aislamiento entre negocios ----------------

def test_cada_administrador_ve_solo_su_negocio_y_sus_clientes(entorno_api, esc, tokens):
    http = entorno_api.http
    assert http.get("/negocio/actual", headers=tokens["NEGOCIO_A"]).json()["id_negocio"] == esc.negocio_a.id_negocio
    assert http.get("/negocio/actual", headers=tokens["NEGOCIO_B"]).json()["id_negocio"] == esc.negocio_b.id_negocio
    clientes_a = http.get("/negocio/clientes", headers=tokens["NEGOCIO_A"]).json()
    clientes_b = http.get("/negocio/clientes", headers=tokens["NEGOCIO_B"]).json()
    assert {c["id_negocio"] for c in clientes_a} == {esc.negocio_a.id_negocio}
    assert {c["id_negocio"] for c in clientes_b} == {esc.negocio_b.id_negocio}
    assert not {c["id_cliente"] for c in clientes_a} & {c["id_cliente"] for c in clientes_b}


def test_un_administrador_no_obtiene_clientes_de_otro_negocio(entorno_api, esc, tokens):
    http = entorno_api.http
    propio = http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}", headers=tokens["NEGOCIO_A"])
    ajeno = http.get(f"/negocio/clientes/{esc.cliente_b1.id_cliente}", headers=tokens["NEGOCIO_A"])
    inexistente = http.get("/negocio/clientes/999999999", headers=tokens["NEGOCIO_A"])
    assert propio.status_code == 200 and propio.json()["nombres"] == "Rosa Quispe"
    # Mismo 404 para «de otro negocio» y «no existe»: no se revela que el cliente existe en otro negocio.
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.json() == inexistente.json()


@pytest.mark.parametrize("manipulacion", [
    {"params": {"id_negocio": "{b}"}},
    {"headers": {"X-Negocio": "{b}", "X-Id-Negocio": "{b}"}},
])
def test_el_negocio_no_se_toma_del_navegador(entorno_api, esc, tokens, manipulacion):
    """Un parámetro o una cabecera con el negocio B no cambia el contexto del administrador A."""
    b = str(esc.negocio_b.id_negocio)
    params = {k: v.format(b=b) for k, v in manipulacion.get("params", {}).items()}
    headers = {**tokens["NEGOCIO_A"], **{k: v.format(b=b) for k, v in manipulacion.get("headers", {}).items()}}
    http = entorno_api.http
    assert http.get("/negocio/actual", params=params, headers=headers).json()["id_negocio"] == esc.negocio_a.id_negocio
    clientes = http.get("/negocio/clientes", params=params, headers=headers).json()
    assert {c["id_negocio"] for c in clientes} == {esc.negocio_a.id_negocio}
    assert http.get(f"/negocio/clientes/{esc.cliente_b1.id_cliente}", params=params, headers=headers).status_code == 404


def test_reasignar_el_negocio_en_la_base_cambia_el_contexto_sin_nuevo_token(entorno_api, esc, tokens):
    """El contexto se verifica contra la base en cada petición: el token no fija el negocio."""
    from sqlalchemy.exc import IntegrityError

    from app.db.modelos import Negocio, Usuario
    s = entorno_api.sesion
    # Decisión 1 (0002): la base impide que B administre dos negocios activos.
    with pytest.raises(IntegrityError, match="ux_negocio_admin_activo"):
        with s.begin_nested():
            s.get(Negocio, esc.negocio_a.id_negocio).id_usuario_admin = esc.admin_b.id_usuario
            s.flush()
    s.expire_all()
    nuevo = Usuario(email="nuevo.admin@santarosa.pe", password_hash=esc.admin_a.password_hash, rol="NEGOCIO")
    s.add(nuevo)
    s.flush()
    s.get(Negocio, esc.negocio_a.id_negocio).id_usuario_admin = nuevo.id_usuario
    s.commit()
    r = entorno_api.http.get("/negocio/actual", headers=tokens["NEGOCIO_A"])  # A ya no administra ningún negocio
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "ACCESO_REVOCADO"


# ---------------- Aislamiento entre clientes ----------------

def test_cada_cliente_ve_solo_sus_cuentas(entorno_api, esc, tokens):
    http = entorno_api.http
    a1 = http.get("/cliente/cuentas", headers=tokens["CLIENTE_A1"]).json()
    assert [c["id_cliente"] for c in a1] == [esc.cliente_a1.id_cliente]
    assert http.get(f"/cliente/cuentas/{esc.cliente_a1.id_cliente}", headers=tokens["CLIENTE_A1"]).status_code == 200
    # Otro cliente del MISMO negocio y un cliente de OTRO negocio: 404.
    for ajeno in (esc.cliente_a2.id_cliente, esc.cliente_b1.id_cliente):
        r = http.get(f"/cliente/cuentas/{ajeno}", headers=tokens["CLIENTE_A1"])
        assert r.status_code == 404, ajeno


def test_cliente_de_varios_negocios_ve_sus_dos_cuentas_y_nada_mas(entorno_api, esc, tokens):
    http = entorno_api.http
    cuentas = http.get("/cliente/cuentas", headers=tokens["MULTI"]).json()
    assert {c["id_cliente"] for c in cuentas} == {esc.multi_a.id_cliente, esc.multi_b.id_cliente}
    yo = http.get("/auth/yo", headers=tokens["MULTI"]).json()
    assert {c["negocio"] for c in yo["cuentas"]} == {"Bodega Santa Rosa", "Minimarket Don Pepe"}
    assert http.get(f"/cliente/cuentas/{esc.cliente_a1.id_cliente}", headers=tokens["MULTI"]).status_code == 404


def test_un_cliente_no_accede_a_funciones_del_negocio_ni_de_la_plataforma(entorno_api, esc, tokens):
    http = entorno_api.http
    for ruta in ("/negocio/actual", "/negocio/clientes", f"/negocio/clientes/{esc.cliente_a1.id_cliente}",
                 "/plataforma/negocios"):
        assert http.get(ruta, headers=tokens["CLIENTE_A1"]).status_code == 403, ruta


def test_un_administrador_no_usa_rutas_de_cliente(entorno_api, esc, tokens):
    r = entorno_api.http.get(f"/cliente/cuentas/{esc.cliente_a1.id_cliente}", headers=tokens["NEGOCIO_A"])
    assert r.status_code == 403
