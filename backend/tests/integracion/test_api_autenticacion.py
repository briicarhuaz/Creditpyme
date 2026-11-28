"""Autenticación: contraseñas Argon2id, inicio de sesión, tokens, cuentas deshabilitadas y auditoría."""

import base64
import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select, text

from app.db.modelos import Auditoria, Cliente, Negocio, Usuario
from app.seguridad import contrasenas
from app.seguridad.tokens import ALGORITMO, decodificar, emitir

from .api_datos import CLAVE, poblar

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def login(entorno_api, email, clave=CLAVE, ip=None):
    return entorno_api.http.post("/auth/login", json={"email": email, "password": clave})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def auditorias(entorno_api, accion=None):
    s = entorno_api.sesion
    s.expire_all()
    q = select(Auditoria).order_by(Auditoria.id_auditoria)
    if accion:
        q = q.where(Auditoria.accion == accion)
    return s.scalars(q).all()


# ---------------- Contraseñas ----------------

def test_contrasena_guardada_como_hash_argon2id(esc):
    h = esc.admin_a.password_hash
    assert h.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert CLAVE not in h
    assert contrasenas.verificar(h, CLAVE) and not contrasenas.verificar(h, CLAVE + "x")
    otro = contrasenas.hashear(CLAVE)
    assert otro != h and contrasenas.verificar(otro, CLAVE)  # sal aleatoria: el mismo texto da hashes distintos


def test_politica_de_contrasena_y_hash_ilegible():
    with pytest.raises(contrasenas.ContrasenaInvalida):
        contrasenas.hashear("corta")
    assert contrasenas.verificar("no-es-un-hash", CLAVE) is False
    assert contrasenas.verificar(None, CLAVE) is False


# ---------------- Inicio de sesión ----------------

@pytest.mark.parametrize("campo, rol", [("plataforma", "PLATAFORMA"), ("admin_a", "NEGOCIO")])
def test_inicio_de_sesion_valido_por_perfil(entorno_api, esc, campo, rol):
    email = getattr(esc, campo).email
    r = login(entorno_api, email)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["token_type"] == "bearer" and cuerpo["rol"] == rol
    reclamos = decodificar(cuerpo["access_token"], entorno_api.config)
    assert reclamos.id_usuario == getattr(esc, campo).id_usuario and reclamos.rol == rol
    # «emitido» tiene microsegundos (reclamo emi); la expiración se cuenta desde «iat» (segundos enteros).
    assert reclamos.expira - reclamos.emitido.replace(microsecond=0) == timedelta(minutes=entorno_api.config.jwt_minutos)
    carga = jwt.decode(cuerpo["access_token"], options={"verify_signature": False})
    assert not {"id_negocio", "negocio", "id_cliente", "password"} & set(carga)  # el contexto no viaja en el token


def test_inicio_de_sesion_de_cliente_y_correo_sin_distinguir_mayusculas(entorno_api, esc):
    r = login(entorno_api, "  CLIENTE1@Correo.PE ")
    assert r.status_code == 200 and r.json()["rol"] == "CLIENTE"


@pytest.mark.parametrize("email, clave", [("admin@santarosa.pe", "Clave-equivocada-1"),
                                          ("nadie@correo.pe", CLAVE)])
def test_credenciales_invalidas_con_el_mismo_mensaje(entorno_api, esc, email, clave):
    r = login(entorno_api, email, clave)
    assert r.status_code == 401
    assert r.json()["error"] == {"codigo": "CREDENCIALES_INVALIDAS", "mensaje": "Correo o contraseña incorrectos.",
                                 "detalles": []}
    assert r.headers["WWW-Authenticate"] == "Bearer"
    assert "access_token" not in r.text


@pytest.mark.parametrize("campo, motivo", [
    ("inactivo", "CUENTA_INACTIVA"),
    ("admin_negocio_inactivo", "NEGOCIO_INACTIVO"),
    ("cliente_sin_portal", "SIN_CUENTA_ACTIVA"),   # decisión 2: lo que corta el acceso es acceso_portal
])
def test_cuentas_deshabilitadas_no_acceden(entorno_api, esc, campo, motivo):
    u = getattr(esc, campo)
    r = login(entorno_api, u.email)
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == "CUENTA_DESHABILITADA"
    ultimo = auditorias(entorno_api, "LOGIN_FALLIDO")[-1]
    assert (ultimo.id_usuario, ultimo.detalle["motivo"]) == (u.id_usuario, motivo)


def test_cliente_inactivo_para_comprar_sigue_consultando(entorno_api, esc):
    """Decisión 2 de 2B-2: estado_cliente INACTIVO impide comprar, no consultar."""
    r = login(entorno_api, esc.cliente_inactivo.email)
    assert r.status_code == 200
    cuentas = entorno_api.http.get("/cliente/cuentas", headers=bearer(r.json()["access_token"])).json()
    assert [c["estado_cliente"] for c in cuentas] == ["INACTIVO"]


def test_administrador_con_negocio_historico_accede_al_vigente(entorno_api, esc):
    """Decisión 1: el negocio dado de baja no impide administrar el único negocio activo."""
    token = login(entorno_api, esc.admin_historico.email).json()["access_token"]
    assert entorno_api.http.get("/negocio/actual", headers=bearer(token)).json()["nombre_comercial"] == "Negocio vigente"


def test_contrasena_incorrecta_de_cuenta_inactiva_no_revela_su_estado(entorno_api, esc):
    r = login(entorno_api, esc.inactivo.email, "Clave-equivocada-1")
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "CREDENCIALES_INVALIDAS"


# ---------------- Auditoría de accesos ----------------

def test_auditoria_de_accesos_exitosos_y_fallidos(entorno_api, esc):
    antes = len(auditorias(entorno_api))
    assert login(entorno_api, esc.admin_a.email).status_code == 200
    assert login(entorno_api, esc.admin_a.email, "Clave-equivocada-1").status_code == 401
    assert login(entorno_api, "Desconocido@Correo.pe", "Cualquier-clave-1").status_code == 401
    nuevas = auditorias(entorno_api)[antes:]
    assert [a.accion for a in nuevas] == ["LOGIN", "LOGIN_FALLIDO", "LOGIN_FALLIDO"]
    ok, mala, desconocido = nuevas
    assert (ok.id_usuario, ok.id_negocio, ok.entidad, ok.detalle) == (
        esc.admin_a.id_usuario, esc.negocio_a.id_negocio, "usuario", {"rol": "NEGOCIO"})
    assert ok.ip == "testclient" and ok.fecha_hora.tzinfo is not None
    assert (mala.id_usuario, mala.detalle) == (
        esc.admin_a.id_usuario, {"email": "admin@santarosa.pe", "motivo": "CREDENCIALES_INVALIDAS"})
    assert (desconocido.id_usuario, desconocido.detalle["email"]) == (None, "desconocido@correo.pe")
    for a in nuevas:  # nunca se registra la contraseña
        assert CLAVE not in json.dumps(a.detalle) and "Clave-equivocada" not in json.dumps(a.detalle)


def test_un_acceso_fallido_no_modifica_otros_datos(entorno_api, esc):
    s = entorno_api.sesion
    foto = lambda: s.execute(text(
        "SELECT (SELECT md5(string_agg(u::text, ',' ORDER BY id_usuario)) FROM usuario u),"
        "       (SELECT md5(string_agg(n::text, ',' ORDER BY id_negocio)) FROM negocio n),"
        "       (SELECT md5(string_agg(c::text, ',' ORDER BY id_cliente)) FROM cliente c),"
        "       (SELECT count(*) FROM auditoria)")).one()
    antes = foto()
    for _ in range(3):
        assert login(entorno_api, esc.admin_a.email, "Clave-equivocada-1").status_code == 401
    assert login(entorno_api, esc.inactivo.email).status_code == 403
    despues = foto()
    assert despues[:3] == antes[:3]              # usuarios, negocios y clientes intactos
    assert despues[3] == antes[3] + 4            # solo se añadieron los 4 registros de auditoría
    assert login(entorno_api, esc.admin_a.email).status_code == 200  # la cuenta sigue funcionando


def test_rehash_al_iniciar_sesion_si_cambiaron_los_parametros(entorno_api, esc):
    s = entorno_api.sesion
    antiguo = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(CLAVE)
    u = s.get(Usuario, esc.admin_b.id_usuario)
    u.password_hash = antiguo
    s.commit()
    assert login(entorno_api, esc.admin_b.email).status_code == 200
    s.expire_all()
    nuevo = s.get(Usuario, esc.admin_b.id_usuario).password_hash
    assert nuevo != antiguo and nuevo.startswith("$argon2id$v=19$m=65536,t=3,p=4$")


# ---------------- Tokens ----------------

def _token(entorno_api, esc):
    return login(entorno_api, esc.admin_a.email).json()["access_token"]


def test_token_valido_da_acceso(entorno_api, esc):
    r = entorno_api.http.get("/auth/yo", headers=bearer(_token(entorno_api, esc)))
    assert r.status_code == 200
    assert r.json()["negocio"]["id_negocio"] == esc.negocio_a.id_negocio


def _b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def tokens_invalidos(entorno_api, esc) -> dict[str, str]:
    cfg = entorno_api.config
    valido = _token(entorno_api, esc)
    cab, carga, firma = valido.split(".")
    datos = jwt.decode(valido, options={"verify_signature": False})
    base = {**datos, "iat": int(datos["iat"]), "exp": int(datos["exp"])}
    return {
        "basura": "esto-no-es-un-jwt",
        "firma_alterada": f"{cab}.{carga}.{firma[:-2]}{'AA' if not firma.endswith('AA') else 'BB'}",
        "otro_secreto": jwt.encode(base, "otro-secreto-de-al-menos-treinta-y-dos-caracteres", algorithm=ALGORITMO),
        "alg_none": f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(base)}.",
        "carga_alterada": f"{cab}.{_b64({**base, 'sub': str(esc.plataforma.id_usuario), 'rol': 'PLATAFORMA'})}.{firma}",
        "otra_audiencia": jwt.encode({**base, "aud": "otra-api"}, cfg.jwt_secreto, algorithm=ALGORITMO),
        "otro_emisor": jwt.encode({**base, "iss": "otro"}, cfg.jwt_secreto, algorithm=ALGORITMO),
        "sin_exp": jwt.encode({k: v for k, v in base.items() if k != "exp"}, cfg.jwt_secreto, algorithm=ALGORITMO),
        "sin_rol": jwt.encode({k: v for k, v in base.items() if k != "rol"}, cfg.jwt_secreto, algorithm=ALGORITMO),
        "usuario_inexistente": jwt.encode({**base, "sub": "999999999"}, cfg.jwt_secreto, algorithm=ALGORITMO),
        "rol_falso": jwt.encode({**base, "rol": "PLATAFORMA"}, cfg.jwt_secreto, algorithm=ALGORITMO),
    }


@pytest.mark.parametrize("caso", ["basura", "firma_alterada", "otro_secreto", "alg_none", "carga_alterada",
                                  "otra_audiencia", "otro_emisor", "sin_exp", "sin_rol", "usuario_inexistente",
                                  "rol_falso"])
def test_tokens_invalidos_se_rechazan(entorno_api, esc, caso):
    token = tokens_invalidos(entorno_api, esc)[caso]
    r = entorno_api.http.get("/plataforma/negocios", headers=bearer(token))
    assert r.status_code == 401, caso
    assert r.json()["error"]["codigo"] == "TOKEN_INVALIDO"


def test_token_expirado(entorno_api, esc):
    hace_una_hora = datetime.now(timezone.utc) - timedelta(hours=1)
    token, expira = emitir(esc.admin_a.id_usuario, "NEGOCIO", 0, entorno_api.config, ahora=hace_una_hora)
    assert expira < datetime.now(timezone.utc)
    r = entorno_api.http.get("/auth/yo", headers=bearer(token))
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "TOKEN_EXPIRADO"


@pytest.mark.parametrize("cabecera", [None, "", "Bearer", "Basic dXNlcjpwYXNz", "Token abc"])
def test_endpoints_protegidos_sin_token(entorno_api, esc, cabecera):
    headers = {"Authorization": cabecera} if cabecera is not None else {}
    for ruta in ("/auth/yo", "/plataforma/negocios", "/negocio/actual", "/negocio/clientes", "/cliente/cuentas"):
        r = entorno_api.http.get(ruta, headers=headers)
        assert r.status_code == 401, (ruta, cabecera)
        assert r.json()["error"]["codigo"] == "NO_AUTENTICADO"


@pytest.mark.parametrize("desactivar", ["usuario", "negocio", "cliente"])
def test_desactivar_la_cuenta_revoca_tokens_vigentes(entorno_api, esc, desactivar):
    s = entorno_api.sesion
    if desactivar == "cliente":
        email, ruta = "cliente1@correo.pe", "/cliente/cuentas"  # dueño de cliente_a1, su única cuenta
    else:
        email, ruta = esc.admin_a.email, "/negocio/actual"
    token = login(entorno_api, email).json()["access_token"]
    assert entorno_api.http.get(ruta, headers=bearer(token)).status_code == 200
    if desactivar == "usuario":
        s.get(Usuario, esc.admin_a.id_usuario).estado = "INACTIVO"
    elif desactivar == "negocio":
        s.get(Negocio, esc.negocio_a.id_negocio).estado = "INACTIVO"
    else:  # decisión 2: el acceso del cliente lo corta acceso_portal, no estado_cliente
        s.get(Cliente, esc.cliente_a1.id_cliente).acceso_portal = "INACTIVO"
    s.commit()
    r = entorno_api.http.get(ruta, headers=bearer(token))
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "ACCESO_REVOCADO"


def test_cambio_de_perfil_invalida_el_token(entorno_api, esc):
    s = entorno_api.sesion
    token = login(entorno_api, "cliente2@correo.pe").json()["access_token"]
    s.get(Usuario, esc.cliente_a2.id_usuario).rol = "PLATAFORMA"
    s.commit()
    r = entorno_api.http.get("/plataforma/negocios", headers=bearer(token))
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "TOKEN_INVALIDO"


def test_no_existe_autorregistro(entorno_api, esc):
    """Sin token, ninguna ruta que crea cuentas o negocios responde; tampoco existen rutas de registro público."""
    esquema = entorno_api.app.openapi()["paths"]
    publicas = {(ruta, m) for ruta, ops in esquema.items() for m, op in ops.items() if not op.get("security")}
    # /auth/cuentas-revision es de solo lectura: publica correos configurados (nunca claves) y no crea nada.
    assert publicas == {("/salud", "get"), ("/auth/login", "post"), ("/medios/productos/{archivo}", "get"),
                        ("/auth/cuentas-revision", "get")}
    for ruta in ("/auth/registro", "/auth/register", "/usuarios"):
        assert entorno_api.http.post(ruta, json={"email": "nuevo@x.pe", "password": CLAVE, "rol": "PLATAFORMA"}
                                     ).status_code in (404, 405)
    for ruta in ("/plataforma/usuarios", "/plataforma/negocios"):
        assert entorno_api.http.post(ruta, json={"email": "nuevo@x.pe", "password": CLAVE, "rol": "PLATAFORMA"}
                                     ).status_code == 401
    s = entorno_api.sesion
    assert s.scalar(select(func.count()).select_from(Usuario).where(Usuario.email == "nuevo@x.pe")) == 0
