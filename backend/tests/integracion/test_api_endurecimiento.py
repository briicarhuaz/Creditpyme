"""Correcciones de la auditoría de Codex (2B-1): commit antes de responder, commit real, limitación de intentos,
reclamos anómalos, cobertura completa de permisos, cliente multi-negocio y aislamiento del fallo de acceso."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.errores import ErrorApi
from app.api.rutas import autenticacion as rutas_auth
from app.config import Configuracion
from app.db.modelos import Auditoria, Cliente, Negocio, Usuario
from app.main import crear_app
from app.seguridad import contrasenas
from app.seguridad.tokens import ALGORITMO

from .api_datos import CLAVE, _HASH, poblar

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def login(entorno_api, email, clave=CLAVE):
    return entorno_api.http.post("/auth/login", json={"email": email, "password": clave})


# ---------------- A1: el COMMIT ocurre antes de enviar la respuesta ----------------

def test_si_falla_el_commit_no_se_entrega_el_token(entorno_api, esc, monkeypatch):
    """Con la sesión de alcance «request», la respuesta 200 con el token salía antes del COMMIT."""
    base = entorno_api.app.state.fabrica_sesiones
    inicio = entorno_api.sesion.scalar(select(func.coalesce(func.max(Auditoria.id_auditoria), 0)))

    class SesionQueFalla(Session):
        def commit(self):
            raise RuntimeError("fallo simulado al confirmar")

    entorno_api.app.state.fabrica_sesiones = sessionmaker(class_=SesionQueFalla, **base.kw)
    r = login(entorno_api, esc.admin_a.email)
    assert r.status_code == 500
    assert r.json()["error"]["codigo"] == "ERROR_INTERNO"
    assert "access_token" not in r.text
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"
    entorno_api.app.state.fabrica_sesiones = base
    s = entorno_api.sesion
    s.expire_all()
    assert not s.scalars(select(Auditoria).where(Auditoria.accion == "LOGIN",
                                                Auditoria.id_auditoria > inicio)).all()  # nada quedó confirmado


def test_commit_real_visible_desde_otra_conexion(motor):
    """Sin puntos de guardado: la API confirma de verdad y otra conexión independiente lo ve."""
    import secrets
    email = f"commit.real.{uuid.uuid4().hex[:12]}@creditpyme.pe"
    with Session(motor) as s, s.begin():
        s.add(Usuario(email=email, password_hash=_HASH, rol="PLATAFORMA"))
    app = crear_app(Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                                  jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas"))
    with TestClient(app) as http:
        r = http.post("/auth/login", json={"email": email, "password": CLAVE})
    assert r.status_code == 200
    with motor.connect() as otra:  # conexión nueva, ajena a la API
        fila = otra.execute(text(
            "SELECT a.accion, a.detalle->>'rol' FROM auditoria a JOIN usuario u ON u.id_usuario = a.id_usuario "
            "WHERE u.email = :e ORDER BY a.id_auditoria"), {"e": email}).all()
    assert fila == [("LOGIN", "PLATAFORMA")]


# ---------------- A3: limitación de intentos fallidos ----------------

def test_bloqueo_por_correo_tras_cinco_fallos_sin_verificar_la_contrasena(entorno_api, esc, monkeypatch):
    for _ in range(5):
        assert login(entorno_api, esc.admin_a.email, "Clave-equivocada-1").status_code == 401
    llamadas = []
    original = contrasenas.verificar
    monkeypatch.setattr(rutas_auth.contrasenas, "verificar", lambda *a: llamadas.append(a) or original(*a))
    r = login(entorno_api, esc.admin_a.email)  # contraseña CORRECTA, pero el correo está bloqueado
    assert r.status_code == 429 and r.json()["error"]["codigo"] == "DEMASIADOS_INTENTOS"
    assert 0 < int(r.headers["Retry-After"]) <= 900
    assert llamadas == []  # no se ejecutó Argon2
    ultimo = entorno_api.sesion.scalars(select(Auditoria).order_by(Auditoria.id_auditoria.desc())).first()
    assert (ultimo.accion, ultimo.id_usuario, ultimo.detalle["motivo"]) == (
        "LOGIN_FALLIDO", esc.admin_a.id_usuario, "DEMASIADOS_INTENTOS")
    assert login(entorno_api, esc.admin_b.email).status_code == 200  # otro correo no se ve afectado


def test_el_bloqueo_expira_con_la_ventana_y_un_acceso_correcto_lo_reinicia(entorno_api, esc):
    reloj = SimpleNamespace(t=1000.0)
    lim = entorno_api.app.state.limitador
    lim._reloj = lambda: reloj.t
    for _ in range(4):
        login(entorno_api, esc.admin_a.email, "Clave-equivocada-1")
    assert login(entorno_api, esc.admin_a.email).status_code == 200      # éxito antes del límite: reinicia
    for _ in range(5):
        login(entorno_api, esc.admin_a.email, "Clave-equivocada-1")
    assert login(entorno_api, esc.admin_a.email).status_code == 429
    reloj.t += 901                                                       # pasa la ventana de 15 minutos
    assert login(entorno_api, esc.admin_a.email).status_code == 200


def test_bloqueo_por_ip_al_probar_muchos_correos(entorno_api, esc):
    for i in range(20):
        assert login(entorno_api, f"no.existe.{i}@correo.pe", "Cualquier-clave-1").status_code == 401
    assert login(entorno_api, esc.admin_b.email).status_code == 429     # misma IP: bloqueada


def test_hash_ilegible_se_rechaza_ejecutando_igualmente_argon2(entorno_api, esc, monkeypatch):
    s = entorno_api.sesion
    s.get(Usuario, esc.admin_b.id_usuario).password_hash = "hash-corrupto"
    s.commit()
    senuelos = []
    monkeypatch.setattr(contrasenas, "_verificar_senuelo", lambda c: senuelos.append(c))
    r = login(entorno_api, esc.admin_b.email)
    assert r.status_code == 401 and senuelos == [CLAVE]


# ---------------- A4: reclamos firmados pero anómalos ----------------

def _firmar(entorno_api, esc, **cambios):
    ahora = int(datetime.now(timezone.utc).timestamp())
    carga = {"sub": str(esc.admin_a.id_usuario), "rol": "NEGOCIO", "ver": 0, "iat": ahora, "emi": ahora * 1_000_000, "exp": ahora + 600,
             "iss": entorno_api.config.emisor, "aud": entorno_api.config.audiencia, "jti": uuid.uuid4().hex}
    carga.update(cambios)
    return jwt.encode(carga, entorno_api.config.jwt_secreto, algorithm=ALGORITMO)


@pytest.mark.parametrize("cambios", [
    {"iat": "1700000000"}, {"exp": "9999999999"}, {"iat": True},
    {"sub": "0"}, {"sub": "-5"}, {"sub": str(2**63)}, {"sub": "abc"}, {"sub": 7}, {"sub": "１２"},
    {"jti": ""}, {"jti": 123}, {"rol": ["NEGOCIO"]}, {"ver": "0"}, {"ver": -1}, {"ver": True}, {"ver": 1},
    {"emi": 1}, {"emi": "1700000000000000"},                                    # fuera del segundo de iat / texto
    {"iat": int(datetime.now(timezone.utc).timestamp()) + 3600},                 # emitido en el futuro
    {"exp": int(datetime.now(timezone.utc).timestamp()) - 1},                    # ya expirado
], ids=lambda c: next(iter(c)) + "=" + repr(next(iter(c.values())))[:14])
def test_reclamos_anomalos_dan_401_y_nunca_500(entorno_api, esc, cambios):
    r = entorno_api.http.get("/auth/yo", headers={"Authorization": f"Bearer {_firmar(entorno_api, esc, **cambios)}"})
    assert r.status_code == 401, r.text
    assert r.json()["error"]["codigo"] in ("TOKEN_INVALIDO", "TOKEN_EXPIRADO", "SESION_REVOCADA")


@pytest.mark.parametrize("falta", ["sub", "rol", "ver", "iat", "emi", "exp", "iss", "aud", "jti"])
def test_cada_reclamo_obligatorio_ausente(entorno_api, esc, falta):
    ahora = int(datetime.now(timezone.utc).timestamp())
    carga = {"sub": str(esc.admin_a.id_usuario), "rol": "NEGOCIO", "ver": 0, "iat": ahora, "emi": ahora * 1_000_000, "exp": ahora + 600,
             "iss": entorno_api.config.emisor, "aud": entorno_api.config.audiencia, "jti": "x"}
    carga.pop(falta)
    token = jwt.encode(carga, entorno_api.config.jwt_secreto, algorithm=ALGORITMO)
    assert entorno_api.http.get("/auth/yo", headers={"Authorization": f"Bearer {token}"}).status_code == 401


# ---------------- B3: matriz completa, incluidas las rutas de detalle ----------------

@pytest.fixture
def tokens(entorno_api, esc):
    def t(email):
        return {"Authorization": f"Bearer {login(entorno_api, email).json()['access_token']}"}
    return {"PLATAFORMA": t("soporte@creditpyme.pe"), "NEGOCIO_A": t("admin@santarosa.pe"),
            "CLIENTE_A1": t("cliente1@correo.pe"), "MULTI": t("multi@correo.pe")}


@pytest.mark.parametrize("perfil, esperado_negocio, esperado_cliente", [
    ("PLATAFORMA", 403, 403), ("NEGOCIO_A", 200, 403), ("CLIENTE_A1", 403, 200),
])
def test_rutas_de_detalle_por_perfil(entorno_api, esc, tokens, perfil, esperado_negocio, esperado_cliente):
    http, id_a1 = entorno_api.http, esc.cliente_a1.id_cliente
    assert http.get(f"/negocio/clientes/{id_a1}", headers=tokens[perfil]).status_code == esperado_negocio
    assert http.get(f"/cliente/cuentas/{id_a1}", headers=tokens[perfil]).status_code == esperado_cliente


@pytest.mark.parametrize("ruta", ["/negocio/clientes/{id}", "/cliente/cuentas/{id}"])
@pytest.mark.parametrize("valor", ["abc", "-1", "0", "1.5", "99999999999999999999999"])
def test_identificadores_mal_formados(entorno_api, tokens, ruta, valor):
    perfil = "NEGOCIO_A" if ruta.startswith("/negocio") else "CLIENTE_A1"
    r = entorno_api.http.get(ruta.replace("{id}", valor), headers=tokens[perfil])
    assert r.status_code in (404, 422) and "error" in r.json()


# ---------------- B3/C2: cliente multi-negocio con una cuenta deshabilitada ----------------

@pytest.mark.parametrize("desactivar", ["ficha", "negocio"])
def test_multi_negocio_pierde_solo_la_cuenta_deshabilitada(entorno_api, esc, tokens, desactivar):
    s = entorno_api.sesion
    if desactivar == "ficha":  # decisión 2: el acceso lo retira acceso_portal
        s.get(Cliente, esc.multi_a.id_cliente).acceso_portal = "INACTIVO"
    else:
        s.get(Negocio, esc.negocio_a.id_negocio).estado = "INACTIVO"
    s.commit()
    http = entorno_api.http
    cuentas = http.get("/cliente/cuentas", headers=tokens["MULTI"]).json()
    assert [c["id_cliente"] for c in cuentas] == [esc.multi_b.id_cliente]
    assert http.get(f"/cliente/cuentas/{esc.multi_a.id_cliente}", headers=tokens["MULTI"]).status_code == 404
    assert http.get(f"/cliente/cuentas/{esc.multi_b.id_cliente}", headers=tokens["MULTI"]).status_code == 200


# ---------------- B4: el rechazo descarta cambios pendientes ajenos ----------------

def test_rechazar_acceso_no_confirma_cambios_pendientes(entorno_api, esc):
    s = entorno_api.sesion
    s.get(Negocio, esc.negocio_a.id_negocio).nombre_comercial = "CAMBIO QUE NO DEBE GUARDARSE"
    peticion = SimpleNamespace(client=SimpleNamespace(host="10.0.0.1"))
    with pytest.raises(ErrorApi):
        rutas_auth.rechazar_acceso(s, peticion, esc.admin_a.id_usuario, esc.admin_a.email, "PRUEBA",
                                   ErrorApi(401, "CREDENCIALES_INVALIDAS", "x"))
    s.expire_all()
    assert s.get(Negocio, esc.negocio_a.id_negocio).nombre_comercial == "Bodega Santa Rosa"
    registro = s.scalars(select(Auditoria).where(Auditoria.ip == "10.0.0.1")).one()
    assert registro.detalle == {"email": esc.admin_a.email, "motivo": "PRUEBA"}


# ---------------- A5: error interno con formato y cabeceras uniformes ----------------

def test_error_no_controlado_responde_500_uniforme(entorno_api):
    def ruta_que_falla():
        raise RuntimeError("detalle interno que no debe filtrarse")

    entorno_api.app.add_api_route("/_prueba/falla", ruta_que_falla)
    r = entorno_api.http.get("/_prueba/falla")
    assert r.status_code == 500
    assert r.json() == {"error": {"codigo": "ERROR_INTERNO", "mensaje": "Ocurrió un error interno.", "detalles": []}}
    assert "detalle interno" not in r.text
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"
