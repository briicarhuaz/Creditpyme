"""Pruebas pedidas por la auditoría independiente de 2B-2 (B1, B2, B4, B5 y B6)."""

import logging
import secrets
import threading
import time
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.errores import ErrorApi
from app.config import Configuracion
from app.db.modelos import Auditoria, Cliente, CondicionCredito, Negocio, Producto, Usuario
from app.main import crear_app
from app.servicios import catalogo as servicio_catalogo
from app.servicios import condiciones as servicio_condiciones
from app.servicios import cuentas as servicio_cuentas
from app.servicios.auditoria import rechazo_auditado

from .api_datos import CLAVE, _HASH, poblar
from .api_util import TEMPORAL, auditoria, iniciar
from .conftest import cabeza_migraciones, migrar, revertir, vaciar_esquema
from .test_gestion_catalogo_transacciones import JPEG, png_minimo
from .test_gestion_clientes_condiciones import TEA_01

pytestmark = pytest.mark.integracion


# ---------------- B1: migración 0001 -> 0002 con datos existentes ----------------

def _sql(motor, consulta, **params):
    with motor.begin() as c:
        return c.execute(text(consulta), params)


def _datos_en_0001(motor):
    """Datos creados con el esquema 0001 (antes de que existieran las columnas de 0002)."""
    _sql(motor, "INSERT INTO usuario (email, password_hash, rol) VALUES ('m.admin@x.pe', 'h', 'NEGOCIO'), "
                "('m.cli@x.pe', 'h', 'CLIENTE')")
    _sql(motor, "INSERT INTO negocio (id_usuario_admin, nombre_comercial, ruc, rubro, representante, estado) "
                "SELECT id_usuario, 'Vigente', '20100000001', 'x', 'x', 'ACTIVO' FROM usuario WHERE email='m.admin@x.pe' "
                "UNION ALL SELECT id_usuario, 'Histórico', '20100000002', 'x', 'x', 'INACTIVO' "
                "FROM usuario WHERE email='m.admin@x.pe'")
    _sql(motor, "INSERT INTO cliente (id_negocio, id_usuario, nombres, documento_identidad) SELECT n.id_negocio, "
                "u.id_usuario, 'Cliente migrado', '11111111' FROM negocio n, usuario u "
                "WHERE n.ruc='20100000001' AND u.email='m.cli@x.pe'")
    columnas = ("id_cliente, limite_credito, plazo_maximo_meses, tipo_tasa_compensatoria, valor_tasa_compensatoria, "
                "periodo_tasa_compensatoria, tipo_tasa_moratoria, valor_tasa_moratoria, periodo_tasa_moratoria, "
                "dia_corte, dia_pago, estado_condicion, fecha_registro")
    for estado, fecha in (("HISTORICA", "2026-01-10 15:00+00"), ("HISTORICA", "2026-03-01 15:00+00"),
                          ("ACTIVA", "2026-05-20 15:00+00")):
        _sql(motor, f"INSERT INTO condicion_credito ({columnas}) SELECT id_cliente, 1000, 6, 'EFECTIVA', 28.5, 'ANUAL', "
                    f"'EFECTIVA', 1.5, 'MENSUAL', 30, 5, :e, :f FROM cliente WHERE documento_identidad='11111111'",
             e=estado, f=fecha)


def test_migracion_0002_sobre_datos_existentes_y_sus_protecciones(motor):
    try:
        vaciar_esquema(motor)
        migrar(motor, "0001")
        _datos_en_0001(motor)
        migrar(motor)  # 0001 -> 0002 con datos
        fila = _sql(motor, "SELECT c.acceso_portal, c.portal_vigente_desde, c.id_usuario_invitado, u.version_credenciales, "
                           "u.debe_cambiar_clave, n.vigente_desde FROM cliente c JOIN usuario u ON u.id_usuario=c.id_usuario "
                           "JOIN negocio n ON n.id_negocio=c.id_negocio").one()
        assert fila[0] == "ACTIVO" and fila[1].year == 1970 and fila[2] is None
        assert (fila[3], fila[4]) == (0, False) and fila[5].year == 1970  # no se invalidan sesiones al migrar
        # C4: el fin de vigencia de cada histórica es el registro de la versión siguiente.
        vigencias = _sql(motor, "SELECT estado_condicion, fecha_registro, fecha_fin_vigencia FROM condicion_credito "
                                "ORDER BY fecha_registro").all()
        assert vigencias[0][2] == vigencias[1][1] and vigencias[1][2] == vigencias[2][1] and vigencias[2][2] is None
        assert _sql(motor, "SELECT count(*) FROM negocio WHERE estado='INACTIVO'").scalar() == 1  # histórico intacto

        # La bajada se bloquea si ya hay auditoría con acciones de 0002 (la auditoría es inalterable).
        _sql(motor, "INSERT INTO auditoria (id_usuario, entidad, accion, detalle) SELECT id_usuario, 'usuario', "
                    "'CAMBIO_CLAVE', '{}'::jsonb FROM usuario LIMIT 1")
        with pytest.raises(Exception, match="no puede revertirse"):
            revertir(motor, "0001")
        # La bajada completa se revierte en una sola transacción: la versión sigue siendo la cabeza.
        assert _sql(motor, "SELECT version_num FROM alembic_version").scalar() == cabeza_migraciones()

        # Con dos negocios ACTIVOS para un mismo administrador, 0002 se detiene sin tocar los datos.
        vaciar_esquema(motor)
        migrar(motor, "0001")
        _datos_en_0001(motor)
        _sql(motor, "UPDATE negocio SET estado='ACTIVO'")
        with pytest.raises(Exception, match="más de un negocio ACTIVO"):
            migrar(motor)
        assert _sql(motor, "SELECT version_num FROM alembic_version").scalar() == "0001"
        assert _sql(motor, "SELECT count(*) FROM negocio WHERE estado='ACTIVO'").scalar() == 2
    finally:
        vaciar_esquema(motor)
        migrar(motor)


# ---------------- B2: concurrencia real (conexiones independientes, commits reales) ----------------

@pytest.fixture
def api_real(motor, tmp_path):
    """API con su propio motor sobre la base de pruebas: cada petición es una transacción real e independiente."""
    app = crear_app(Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                                  jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas", dir_medios=tmp_path))
    with TestClient(app) as http:
        yield http


def _usuario_real(motor, rol="PLATAFORMA") -> tuple[int, str]:
    email = f"conc.{uuid.uuid4().hex[:10]}@creditpyme.pe"
    with Session(motor) as s, s.begin():
        u = Usuario(email=email, password_hash=_HASH, rol=rol)
        s.add(u)
        s.flush()
        return u.id_usuario, email


def _en_paralelo(*tareas):
    resultados = [None] * len(tareas)

    def ejecutar(i, f):
        resultados[i] = f()
    hilos = [threading.Thread(target=ejecutar, args=(i, f)) for i, f in enumerate(tareas)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    return resultados


def test_dos_cambios_de_clave_simultaneos_se_serializan(api_real, motor, monkeypatch):
    id_u, email = _usuario_real(motor)
    tokens = [api_real.post("/auth/login", json={"email": email, "password": CLAVE}).json()["access_token"]
              for _ in range(2)]
    original = servicio_cuentas.contrasenas.hashear

    def hash_lento(clave):  # ensancha la ventana de carrera DENTRO de la sección bloqueada
        time.sleep(0.4)
        return original(clave)
    monkeypatch.setattr(servicio_cuentas.contrasenas, "hashear", hash_lento)
    r1, r2 = _en_paralelo(*(lambda t=t, n=n: api_real.post(
        "/auth/cambiar-clave", headers={"Authorization": f"Bearer {t}"},
        json={"clave_actual": CLAVE, "clave_nueva": n}) for t, n in zip(tokens, ("Nueva-clave-uno-1", "Nueva-clave-dos-2"))))
    estados = sorted([r1.status_code, r2.status_code])
    assert estados == [200, 422], (r1.text, r2.text)      # la segunda ve la contraseña ya cambiada
    with Session(motor) as s:
        assert s.get(Usuario, id_u).version_credenciales == 1   # un solo cambio efectivo, ningún incremento perdido
    ganador = r1 if r1.status_code == 200 else r2
    assert api_real.get("/auth/yo", headers={"Authorization": f"Bearer {ganador.json()['access_token']}"}).status_code == 200


def test_desactivacion_cruzada_no_deja_la_plataforma_sin_administradores(api_real, motor, monkeypatch):
    id_a, email_a = _usuario_real(motor)
    id_b, email_b = _usuario_real(motor)
    with Session(motor) as s, s.begin():  # solo A y B quedan activos (datos de pruebas)
        s.execute(text("UPDATE usuario SET estado='INACTIVO' WHERE rol='PLATAFORMA' AND id_usuario NOT IN (:a, :b)"),
                  {"a": id_a, "b": id_b})
    h_a = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_a, "password": CLAVE}).json()["access_token"]}
    h_b = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_b, "password": CLAVE}).json()["access_token"]}
    original = servicio_cuentas._plataformas_activas

    def recuento_lento(sesion):
        n = original(sesion)
        time.sleep(0.4)
        return n
    monkeypatch.setattr(servicio_cuentas, "_plataformas_activas", recuento_lento)
    r_a, r_b = _en_paralelo(lambda: api_real.post(f"/plataforma/usuarios/{id_b}/desactivar", headers=h_a),
                            lambda: api_real.post(f"/plataforma/usuarios/{id_a}/desactivar", headers=h_b))
    assert sorted([r_a.status_code, r_b.status_code]) == [200, 409], (r_a.text, r_b.text)
    with Session(motor) as s:
        activos = s.scalar(select(func.count()).select_from(Usuario).where(
            Usuario.rol == "PLATAFORMA", Usuario.estado == "ACTIVO"))
    assert activos == 1
    with Session(motor) as s, s.begin():  # deja la base de pruebas con administradores activos
        s.execute(text("UPDATE usuario SET estado='ACTIVO' WHERE rol='PLATAFORMA'"))


# ---------------- B4: matriz exacta de las rutas que modifican datos ----------------

@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def _rutas(esc):
    neg, cli, b = esc.negocio_b.id_negocio, esc.cliente_a1.id_cliente, esc.admin_b.id_usuario
    plataforma = [
        ("post", "/plataforma/negocios", {"json": {"nombre_comercial": "X", "ruc": "20999000001", "rubro": "x",
                                                   "representante": "x", "administrador": {"email": "z@z.pe", "password": TEMPORAL}}}),
        ("patch", f"/plataforma/negocios/{neg}", {"json": {"rubro": "Cambiado"}}),
        ("post", f"/plataforma/negocios/{neg}/baja", {}),
        ("put", f"/plataforma/negocios/{neg}/administrador", {"json": {"id_usuario_admin": b}}),
        ("post", "/plataforma/usuarios", {"json": {"email": "y@y.pe", "password": TEMPORAL, "rol": "PLATAFORMA"}}),
        ("post", f"/plataforma/usuarios/{b}/desactivar", {}),
        ("post", f"/plataforma/usuarios/{b}/restablecer-clave", {"json": {"password": TEMPORAL}}),
    ]
    negocio = [
        ("post", "/negocio/clientes", {"json": {"nombres": "X", "documento_identidad": "99999999"}}),
        ("patch", f"/negocio/clientes/{cli}", {"json": {"nombres": "Cambiado"}}),
        ("post", f"/negocio/clientes/{cli}/desactivar", {}),
        ("post", f"/negocio/clientes/{cli}/portal/desactivar", {}),
        ("post", f"/negocio/clientes/{cli}/portal/restablecer-clave", {"json": {"password": TEMPORAL}}),
        ("post", f"/negocio/clientes/{cli}/condiciones", {"json": TEA_01}),
        ("post", "/negocio/productos", {"json": {"codigo": "Z", "descripcion": "Z", "unidad_medida": "u",
                                                 "precio_credito": "1.00"}}),
    ]
    cliente = [("post", f"/cliente/invitaciones/{cli}/aceptar", {})]
    return {"PLATAFORMA": plataforma, "NEGOCIO": negocio, "CLIENTE": cliente}


@pytest.mark.parametrize("dueno, intruso", [("PLATAFORMA", "NEGOCIO"), ("PLATAFORMA", "CLIENTE"),
                                            ("NEGOCIO", "PLATAFORMA"), ("NEGOCIO", "CLIENTE"),
                                            ("CLIENTE", "PLATAFORMA"), ("CLIENTE", "NEGOCIO")])
def test_rutas_que_modifican_datos_rechazan_a_otros_perfiles(entorno_api, esc, dueno, intruso):
    emails = {"PLATAFORMA": "soporte@creditpyme.pe", "NEGOCIO": esc.admin_a.email, "CLIENTE": "cliente2@correo.pe"}
    h = iniciar(entorno_api, emails[intruso])
    s = entorno_api.sesion
    foto = lambda: tuple(s.scalar(select(func.count()).select_from(m)) for m in (Negocio, Usuario, Cliente,
                                                                                    CondicionCredito, Producto))
    antes, auditados = foto(), len(auditoria(entorno_api, accion="ACCESO_DENEGADO"))
    rutas = _rutas(esc)[dueno]
    for metodo, ruta, extra in rutas:
        r = getattr(entorno_api.http, metodo)(ruta, headers=h, **extra)
        assert (r.status_code, r.json()["error"]["codigo"]) == (403, "PERMISO_DENEGADO"), (intruso, metodo, ruta, r.text)
    nuevos = auditoria(entorno_api, accion="ACCESO_DENEGADO")[auditados:]
    assert len(nuevos) == len(rutas)                                          # exactamente una por intento
    assert [n.detalle["ruta"] for n in nuevos] == [r for _, r, _ in rutas]
    s.expire_all()
    assert foto() == antes                                                    # nada cambió
    assert s.get(Negocio, esc.negocio_b.id_negocio).estado == "ACTIVO"


# ---------------- B5: atomicidad en los puntos críticos ----------------

def test_falla_al_registrar_la_nueva_condicion_conserva_la_vigente(entorno_api, esc, monkeypatch):
    h = iniciar(entorno_api, esc.admin_a.email)
    url = f"/negocio/clientes/{esc.cliente_a2.id_cliente}/condiciones"
    v1 = entorno_api.http.post(url, headers=h, json=TEA_01).json()
    original = servicio_condiciones.registrar

    def falla_en_alta(sesion, request, actor, accion, *a, **k):
        if accion == "ALTA":
            raise RuntimeError("fallo simulado tras cerrar la versión vigente")
        return original(sesion, request, actor, accion, *a, **k)
    monkeypatch.setattr(servicio_condiciones, "registrar", falla_en_alta)
    r = entorno_api.http.post(url, headers=h, json={**TEA_01, "limite_credito": "9000.00"})
    assert r.status_code == 500
    s = entorno_api.sesion
    s.expire_all()
    condiciones = s.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == esc.cliente_a2.id_cliente)).all()
    assert [(c.id_condicion, c.estado_condicion, c.fecha_fin_vigencia) for c in condiciones] == [
        (v1["id_condicion"], "ACTIVA", None)]                                 # la vigente sigue intacta


def test_falla_al_reemplazar_la_imagen_conserva_la_anterior(entorno_api, esc, monkeypatch):
    h = iniciar(entorno_api, esc.admin_a.email)
    id_p = entorno_api.http.post("/negocio/productos", headers=h, json={
        "codigo": "IMG", "descripcion": "Con imagen", "unidad_medida": "u", "precio_credito": "1.00"}).json()["id_producto"]
    primera = entorno_api.http.put(f"/negocio/productos/{id_p}/imagen", content=png_minimo(),
                                   headers={**h, "Content-Type": "image/png"}).json()["imagen_url"]

    def falla(*a, **k):
        raise RuntimeError("fallo simulado al auditar el reemplazo")
    monkeypatch.setattr(servicio_catalogo, "registrar", falla)
    r = entorno_api.http.put(f"/negocio/productos/{id_p}/imagen", content=JPEG, headers={**h, "Content-Type": "image/jpeg"})
    assert r.status_code == 500
    carpeta = entorno_api.config.dir_medios / "productos"
    assert [f.name for f in carpeta.iterdir()] == [primera.rsplit("/", 1)[1]]   # la nueva se borró, la anterior sigue
    assert entorno_api.http.get(primera).status_code == 200
    entorno_api.sesion.expire_all()
    assert entorno_api.sesion.get(Producto, id_p).imagen_url == primera


def test_rechazo_auditado_descarta_cambios_pendientes(entorno_api, esc):
    s = entorno_api.sesion
    s.get(Cliente, esc.cliente_a1.id_cliente).nombres = "NO DEBE GUARDARSE"
    with pytest.raises(ErrorApi):
        rechazo_auditado(s, None, esc.admin_a.id_usuario, esc.negocio_a.id_negocio, "PRUEBA_B5", {"x": 1},
                         ErrorApi(403, "PERMISO_DENEGADO", "x"))
    s.expire_all()
    assert s.get(Cliente, esc.cliente_a1.id_cliente).nombres == "Rosa Quispe"
    assert s.scalars(select(Auditoria).where(Auditoria.accion == "ACCESO_DENEGADO")).all()[-1].detalle == {
        "motivo": "PRUEBA_B5", "x": 1}


# ---------------- B6: ninguna contraseña en respuestas, auditoría ni logs ----------------

def test_ninguna_contrasena_aparece_en_respuestas_auditoria_ni_logs(entorno_api, esc, caplog):
    caplog.set_level(logging.DEBUG)
    http = entorno_api.http
    senuelos = {k: f"Senuelo-{k}-{uuid.uuid4().hex[:8]}" for k in ("alta", "negocio", "reset", "portal", "nueva", "mala")}
    plat = iniciar(entorno_api, "soporte@creditpyme.pe")
    respuestas = [
        http.post("/plataforma/usuarios", headers=plat, json={"email": "b6@x.pe", "password": senuelos["alta"], "rol": "NEGOCIO"}),
        http.post("/plataforma/negocios", headers=plat, json={"nombre_comercial": "B6", "ruc": "20666000001", "rubro": "x",
                                                               "representante": "x", "administrador": {"email": "b6n@x.pe", "password": senuelos["negocio"]}}),
        http.post(f"/plataforma/usuarios/{esc.admin_b.id_usuario}/restablecer-clave", headers=plat, json={"password": senuelos["reset"]}),
    ]
    h_a = iniciar(entorno_api, esc.admin_a.email)
    id_c = http.post("/negocio/clientes", headers=h_a, json={"nombres": "B6", "documento_identidad": "66666666"}).json()["id_cliente"]
    respuestas.append(http.post(f"/negocio/clientes/{id_c}/portal", headers=h_a, json={"email": "b6c@x.pe", "password": senuelos["portal"]}))
    respuestas.append(http.post("/auth/cambiar-clave", headers=h_a, json={"clave_actual": senuelos["mala"], "clave_nueva": senuelos["nueva"]}))
    respuestas.append(http.post("/auth/cambiar-clave", headers=h_a, json={"clave_actual": CLAVE, "clave_nueva": senuelos["nueva"]}))
    respuestas.append(http.post("/auth/login", json={"email": "b6@x.pe", "password": senuelos["mala"]}))
    assert [r.status_code for r in respuestas] == [201, 201, 200, 201, 422, 200, 401]
    textos = [r.text for r in respuestas] + [str(a.detalle) for a in auditoria(entorno_api)] + [caplog.text]
    for texto in textos:
        for valor in senuelos.values():
            assert valor not in texto
        assert "$argon2" not in texto


# ---------------- Refuerzos tras la prueba de mutación ----------------

def test_desactivacion_cruzada_con_bloqueos_en_orden_inverso_no_se_interbloquea(api_real, motor, monkeypatch):
    """A8: A bloquea A->B y B bloquea B->A. Sin el bloqueo consultivo previo, eso es un interbloqueo
    (PostgreSQL aborta una transacción con error); con él, las operaciones se serializan."""
    id_a, email_a = _usuario_real(motor)
    id_b, email_b = _usuario_real(motor)
    with Session(motor) as s, s.begin():
        s.execute(text("UPDATE usuario SET estado='INACTIVO' WHERE rol='PLATAFORMA' AND id_usuario NOT IN (:a, :b)"),
                  {"a": id_a, "b": id_b})
    h_a = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_a, "password": CLAVE}).json()["access_token"]}
    h_b = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_b, "password": CLAVE}).json()["access_token"]}
    original = servicio_cuentas.bloquear

    def bloquear_lento(sesion, usuario):  # espera DESPUÉS de tomar cada bloqueo de fila: fuerza el cruce
        resultado = original(sesion, usuario)
        time.sleep(0.3)
        return resultado
    monkeypatch.setattr(servicio_cuentas, "bloquear", bloquear_lento)
    try:
        r_a, r_b = _en_paralelo(lambda: api_real.post(f"/plataforma/usuarios/{id_b}/desactivar", headers=h_a),
                                lambda: api_real.post(f"/plataforma/usuarios/{id_a}/desactivar", headers=h_b))
        assert sorted([r_a.status_code, r_b.status_code]) == [200, 409], (r_a.text, r_b.text)
    finally:
        with Session(motor) as s, s.begin():
            s.execute(text("UPDATE usuario SET estado='ACTIVO' WHERE rol='PLATAFORMA'"))


def test_rehash_concurrente_no_restaura_una_contrasena_reemplazada(api_real, motor, monkeypatch):
    """A3: un login lento con hash antiguo verifica la contraseña vieja; mientras, se restablece la contraseña.
    El rehash posterior NO debe volver a guardar la contraseña vieja."""
    from argon2 import PasswordHasher

    from app.api.rutas import autenticacion as rutas_auth
    id_plat, email_plat = _usuario_real(motor)
    id_u, email_u = _usuario_real(motor, rol="NEGOCIO")
    with Session(motor) as s, s.begin():  # hash con parámetros antiguos: el login intentará el rehash
        s.get(Usuario, id_u).password_hash = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(CLAVE)
        s.add(Negocio(id_usuario_admin=id_u, nombre_comercial="Rehash", ruc=f"20{uuid.uuid4().int % 10**9:09d}",
                      rubro="x", representante="x"))
    h_plat = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_plat, "password": CLAVE}).json()["access_token"]}
    original = rutas_auth.contrasenas.verificar

    def verificar_lento(h, c):
        resultado = original(h, c)
        if c == CLAVE and h and "m=8192" in h:
            time.sleep(0.8)   # el login queda entre la verificación y el rehash
        return resultado
    monkeypatch.setattr(rutas_auth.contrasenas, "verificar", verificar_lento)

    def restablecer():
        time.sleep(0.3)
        return api_real.post(f"/plataforma/usuarios/{id_u}/restablecer-clave", headers=h_plat, json={"password": TEMPORAL})
    r_login, r_reset = _en_paralelo(lambda: api_real.post("/auth/login", json={"email": email_u, "password": CLAVE}),
                                    restablecer)
    assert r_reset.status_code == 200, r_reset.text
    # El login concurrente verificó la contraseña vieja, pero ya no es la vigente: no obtiene token.
    assert r_login.status_code == 401, r_login.text
    monkeypatch.setattr(rutas_auth.contrasenas, "verificar", original)
    assert api_real.post("/auth/login", json={"email": email_u, "password": CLAVE}).status_code == 401   # la vieja ya no
    assert api_real.post("/auth/login", json={"email": email_u, "password": TEMPORAL}).status_code == 200


def test_el_uso_de_un_token_revocado_queda_auditado(entorno_api, esc):
    """A7: usar un token anterior a un cambio de contraseña es un evento de seguridad."""
    h_viejo = iniciar(entorno_api, esc.admin_b.email)
    r = entorno_api.http.post("/auth/cambiar-clave", headers=h_viejo,
                              json={"clave_actual": CLAVE, "clave_nueva": "Otra-clave-segura-9"})
    assert r.status_code == 200
    assert entorno_api.http.get("/negocio/actual", headers=h_viejo).json()["error"]["codigo"] == "SESION_REVOCADA"
    ultimo = auditoria(entorno_api, accion="ACCESO_DENEGADO")[-1]
    assert (ultimo.id_usuario, ultimo.detalle["motivo"]) == (esc.admin_b.id_usuario, "TOKEN_REVOCADO")
    assert ultimo.ip == "testclient" and "jti" in ultimo.detalle


@pytest.mark.parametrize("ruta, cuerpo, esperado", [
    ("producto", {"descripcion": None}, 422), ("producto", {"precio_credito": None}, 422),
    ("producto", {"codigo": None}, 422), ("producto", {"marca": None}, 200),          # marca sí admite null
    ("cliente", {"nombres": None}, 422), ("cliente", {"documento_identidad": None}, 422),
    ("cliente", {"telefono": None}, 200),
    ("negocio", {"rubro": None}, 422), ("negocio", {"zona_horaria": None}, 422),
])
def test_null_explicito_en_campos_obligatorios_responde_422(entorno_api, esc, ruta, cuerpo, esperado):
    """A10: un null en un campo obligatorio se rechaza en la entrada (no termina en un error interno)."""
    http = entorno_api.http
    if ruta == "negocio":
        h, url = iniciar(entorno_api, "soporte@creditpyme.pe"), f"/plataforma/negocios/{esc.negocio_a.id_negocio}"
    else:
        h = iniciar(entorno_api, esc.admin_a.email)
        if ruta == "producto":
            id_p = http.post("/negocio/productos", headers=h, json={"codigo": "N1", "descripcion": "N", "unidad_medida": "u",
                                                                    "precio_credito": "1.00", "marca": "M"}).json()["id_producto"]
            url = f"/negocio/productos/{id_p}"
        else:
            url = f"/negocio/clientes/{esc.cliente_a1.id_cliente}"
    r = http.patch(url, headers=h, json=cuerpo)
    assert r.status_code == esperado, r.text
    if esperado == 422:
        assert r.json()["error"]["codigo"] == "DATOS_INVALIDOS"



def test_login_concurrente_sin_rehash_no_obtiene_token_con_la_clave_reemplazada(api_real, motor, monkeypatch):
    """Verificación de 2B-2: aunque no haga falta rehash, un login que verificó la contraseña vieja mientras
    se restablecía no debe recibir un token (ni válido ni con la versión nueva de credenciales)."""
    from app.api.rutas import autenticacion as rutas_auth
    id_plat, email_plat = _usuario_real(motor)
    id_u, email_u = _usuario_real(motor, rol="NEGOCIO")
    with Session(motor) as s, s.begin():
        s.add(Negocio(id_usuario_admin=id_u, nombre_comercial="Sin rehash", ruc=f"20{uuid.uuid4().int % 10**9:09d}",
                      rubro="x", representante="x"))
    h_plat = {"Authorization": "Bearer " + api_real.post("/auth/login", json={"email": email_plat, "password": CLAVE}).json()["access_token"]}
    original = rutas_auth.contrasenas.verificar
    objetivo = {"hash": None}
    with Session(motor) as s:
        objetivo["hash"] = s.get(Usuario, id_u).password_hash

    def verificar_lento(h, c):
        resultado = original(h, c)
        if h == objetivo["hash"] and c == CLAVE:
            time.sleep(0.8)
        return resultado
    monkeypatch.setattr(rutas_auth.contrasenas, "verificar", verificar_lento)

    def restablecer():
        time.sleep(0.3)
        return api_real.post(f"/plataforma/usuarios/{id_u}/restablecer-clave", headers=h_plat, json={"password": TEMPORAL})
    r_login, r_reset = _en_paralelo(lambda: api_real.post("/auth/login", json={"email": email_u, "password": CLAVE}),
                                    restablecer)
    assert r_reset.status_code == 200
    assert r_login.status_code == 401, r_login.text
