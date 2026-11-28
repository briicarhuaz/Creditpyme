"""Despliegue (Render + Neon + Cloudinary): configuración, imágenes persistentes y cuenta inicial.

Cloudinary se sustituye por un servidor HTTP local que verifica la firma de cada
petición con el mismo secreto: no se usan credenciales ni servicios reales.
"""

import hashlib
import secrets
import threading
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from sqlalchemy import select, update

from app.config import Configuracion, normalizar_url
from app.db.modelos import Auditoria, MedioImagen, Negocio, Producto, Usuario
from app.servicios import almacen_medios
from app.servicios.almacen_medios import AlmacenBaseDatos, AlmacenCloudinary, ErrorAlmacen, firmar
from app.servicios.arranque import crear_admin_inicial

from .api_datos import poblar
from .api_util import iniciar
from .test_gestion_catalogo_transacciones import PRODUCTO, imagen

pytestmark = pytest.mark.integracion
SECRETO = "secreto-de-prueba"


# ---------------- Configuración ----------------

@pytest.mark.parametrize("entrada, salida", [
    ("postgres://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
    ("postgresql://u:p@h.neon.tech/neondb?sslmode=require&channel_binding=require",
     "postgresql+psycopg://u:p@h.neon.tech/neondb?sslmode=require&channel_binding=require"),
    ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
])
def test_url_de_proveedor_se_adapta_a_psycopg(entrada, salida):
    assert normalizar_url(entrada) == salida


def _config(**extra):
    return Configuracion(url_base_datos="postgresql+psycopg://u:p@127.0.0.1:1/x",
                         jwt_secreto=secrets.token_urlsafe(48), **extra)


def test_produccion_nunca_usa_el_disco_efimero_y_oculta_secretos():
    # Sin Cloudinary, producción guarda las imágenes en PostgreSQL; el disco se rechaza.
    assert _config(entorno="produccion").medios == "bd"
    assert _config().medios == "disco"
    with pytest.raises(RuntimeError, match="CREDITPYME_MEDIOS=bd"):
        _config(entorno="produccion", medios="disco")
    with pytest.raises(RuntimeError, match="CREDITPYME_MEDIOS"):
        _config(medios="s3")
    with pytest.raises(RuntimeError, match="cloudinary://"):
        _config(entorno="produccion", cloudinary_url="https://clave:secreto@nube")
    with pytest.raises(RuntimeError, match="juntas"):
        _config(admin_email="admin@ejemplo.test")
    c = _config(entorno="produccion", cloudinary_url="cloudinary://123:" + SECRETO + "@nube",
                admin_email="admin@ejemplo.test", admin_clave_inicial="Clave-Inicial-2026")
    texto = repr(c) + repr(AlmacenCloudinary(c.cloudinary_url))
    assert SECRETO not in texto and "Clave-Inicial-2026" not in texto and c.jwt_secreto not in texto


# ---------------- Cloudinary simulado ----------------

class FalsoCloudinary:
    def __init__(self):
        self.archivos, self.fallar, self.peticiones = {}, False, []
        dueno = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _responder(self, codigo, cuerpo=b"", tipo="application/json"):
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def do_POST(self):
                datos = self.rfile.read(int(self.headers["Content-Length"]))
                limite = self.headers["Content-Type"].split("boundary=")[1].encode()
                campos, archivo = {}, None
                for parte in datos.split(b"--" + limite)[1:-1]:
                    cabecera, _, valor = parte.strip(b"\r\n").partition(b"\r\n\r\n")
                    nombre = cabecera.split(b'name="')[1].split(b'"')[0].decode()
                    if nombre == "file":
                        archivo = valor
                    else:
                        campos[nombre] = valor.decode()
                dueno.peticiones.append((self.path, campos))
                if dueno.fallar:
                    return self._responder(500, b'{"error":{"message":"fallo"}}')
                firmados = {k: v for k, v in campos.items() if k not in ("api_key", "signature")}
                if campos.get("signature") != firmar(firmados, SECRETO) or campos.get("api_key") != "123":
                    return self._responder(401, b'{"error":{"message":"Invalid Signature"}}')
                pid = campos["public_id"]
                if self.path.endswith("/image/upload"):
                    dueno.archivos[pid] = archivo
                    return self._responder(200, ('{"public_id":"%s"}' % pid).encode())
                existia = dueno.archivos.pop(pid, None) is not None
                return self._responder(200, b'{"result":"ok"}' if existia else b'{"result":"not found"}')

            def do_GET(self):
                pid = self.path.split("/image/upload/")[1].rsplit(".", 1)[0]
                if dueno.archivos.get(pid) is None:
                    return self._responder(404)
                self._responder(200, dueno.archivos[pid], "image/png")

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def almacen(self):
        a = AlmacenCloudinary("cloudinary://123:" + SECRETO + "@nube", timeout=5)
        a.API, a.ENTREGA = self.base + "/v1_1", self.base
        return a


@pytest.fixture
def nube():
    f = FalsoCloudinary()
    yield f
    f.servidor.shutdown()


def test_almacen_cloudinary_firma_sube_lee_y_borra(nube):
    a = nube.almacen()
    a.escribir("a" * 32 + ".png", b"bytes-imagen")
    assert nube.archivos == {"creditpyme/productos/" + "a" * 32: b"bytes-imagen"}
    ruta, campos = nube.peticiones[0]
    assert ruta == "/v1_1/nube/image/upload" and campos["overwrite"] == "false" and "timestamp" in campos
    assert a.leer("a" * 32 + ".png") == b"bytes-imagen"
    assert a.leer("b" * 32 + ".png") is None
    a.borrar("a" * 32 + ".png")
    assert nube.archivos == {}
    nube.fallar = True
    with pytest.raises(ErrorAlmacen):
        a.escribir("c" * 32 + ".png", b"x")
    a.borrar("c" * 32 + ".png")  # un fallo al borrar solo se registra


def test_firma_incorrecta_es_rechazada(nube):
    a = nube.almacen()
    a._secreto = "otro"
    with pytest.raises(ErrorAlmacen, match="401"):
        a.escribir("d" * 32 + ".png", b"x")


def test_api_de_imagenes_sobre_cloudinary_persistente_y_regla_a4(entorno_api, nube):
    esc = poblar(entorno_api.sesion)
    entorno_api.app.state.almacen = nube.almacen()
    http, h = entorno_api.http, iniciar(entorno_api, esc.admin_a.email)
    p = http.post("/negocio/productos", headers=h, json=PRODUCTO).json()
    r = http.put(f"/negocio/productos/{p['id_producto']}/imagen", headers={**h, "Content-Type": "image/png"},
                 content=imagen("PNG"))
    assert r.status_code == 200, r.text
    url = r.json()["imagen_url"]
    assert url.startswith("/medios/productos/") and "cloudinary" not in r.text
    assert len(nube.archivos) == 1 and not (entorno_api.config.dir_medios / "productos").exists()
    servida = http.get(url)
    assert servida.status_code == 200 and servida.headers["content-type"] == "image/png"
    assert servida.content == next(iter(nube.archivos.values()))
    # Reemplazo: el archivo anterior se borra en Cloudinary tras confirmar.
    r2 = http.put(f"/negocio/productos/{p['id_producto']}/imagen", headers={**h, "Content-Type": "image/jpeg"},
                  content=imagen("JPEG"))
    assert r2.status_code == 200 and len(nube.archivos) == 1
    assert http.get(url).status_code == 404 and http.get(r2.json()["imagen_url"]).status_code == 200
    # Cloudinary caído: 503 claro y el producto conserva su imagen.
    nube.fallar = True
    r3 = http.put(f"/negocio/productos/{p['id_producto']}/imagen", headers={**h, "Content-Type": "image/png"},
                  content=imagen("PNG"))
    assert r3.status_code == 503 and r3.json()["error"]["codigo"] == "ALMACEN_NO_DISPONIBLE"
    assert http.get(f"/negocio/productos/{p['id_producto']}", headers=h).json()["imagen_url"] == r2.json()["imagen_url"]
    nube.fallar = False
    # Regla A4: con el negocio dado de baja la imagen deja de servirse, sin consultar Cloudinary.
    entorno_api.sesion.execute(update(Negocio).where(Negocio.id_negocio == esc.negocio_a.id_negocio)
                               .values(estado="INACTIVO"))
    entorno_api.sesion.flush()
    antes = len(nube.peticiones)
    assert http.get(r2.json()["imagen_url"]).status_code == 404
    assert http.get("/medios/productos/no-valido.png").status_code == 404
    assert len(nube.peticiones) == antes
    # Quitar la imagen la elimina también del almacenamiento.
    entorno_api.sesion.execute(update(Negocio).where(Negocio.id_negocio == esc.negocio_a.id_negocio)
                               .values(estado="ACTIVO"))
    entorno_api.sesion.flush()
    assert http.delete(f"/negocio/productos/{p['id_producto']}/imagen", headers=h).status_code == 200
    assert nube.archivos == {}


# ---------------- Primera cuenta de plataforma ----------------

def test_cuenta_inicial_solo_sin_plataforma_activa_y_con_cambio_obligatorio(entorno_api, caplog):
    s, fabrica = entorno_api.sesion, entorno_api.app.state.fabrica_sesiones
    s.execute(update(Usuario).where(Usuario.rol == "PLATAFORMA").values(estado="INACTIVO"))
    s.flush()
    clave = "Clave-Inicial-" + secrets.token_hex(4)
    assert crear_admin_inicial(fabrica, "Admin.Inicial@Ejemplo.test", clave) is True
    u = s.scalars(select(Usuario).where(Usuario.email == "admin.inicial@ejemplo.test")).one()
    assert u.rol == "PLATAFORMA" and u.estado == "ACTIVO" and u.debe_cambiar_clave is True
    assert s.scalars(select(Auditoria).where(Auditoria.id_registro == u.id_usuario, Auditoria.accion == "ALTA")).first()
    # Segundo arranque: ya hay una cuenta activa, no se crea otra ni se cambia la clave.
    assert crear_admin_inicial(fabrica, "otra@ejemplo.test", "Otra-Clave-2026") is False
    assert s.scalars(select(Usuario).where(Usuario.email == "otra@ejemplo.test")).first() is None
    assert clave not in caplog.text
    r = entorno_api.http.post("/auth/login", json={"email": "admin.inicial@ejemplo.test", "password": clave})
    assert r.status_code == 200 and r.json()["debe_cambiar_clave"] is True
    token = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert entorno_api.http.get("/plataforma/negocios", headers=token).status_code == 403


def test_imagenes_locales_siguen_igual_sin_cloudinary(entorno_api):
    assert isinstance(entorno_api.app.state.almacen, almacen_medios.AlmacenLocal)


# ---------------- Imágenes en PostgreSQL (producción sin Cloudinary) ----------------

def test_api_de_imagenes_en_postgresql_persistente_y_regla_a4(entorno_api, motor):
    """Imágenes en ``medio_imagen``: sobreviven al disco efímero, se reemplazan y se retiran."""
    esc = poblar(entorno_api.sesion)
    # El almacén usa su propia conexión: comparte la de la prueba para que todo se revierta al final.
    conexion = entorno_api.sesion.connection()

    class MotorDePrueba:
        @contextmanager
        def begin(self):
            with conexion.begin_nested():
                yield conexion

        def connect(self):
            return nullcontext(conexion)

    almacen = AlmacenBaseDatos(MotorDePrueba())
    entorno_api.app.state.almacen = almacen
    http, h = entorno_api.http, iniciar(entorno_api, esc.admin_a.email)
    p = http.post("/negocio/productos", headers=h, json=PRODUCTO).json()
    r = http.put(f"/negocio/productos/{p['id_producto']}/imagen", headers={**h, "Content-Type": "image/png"},
                 content=imagen("PNG"))
    assert r.status_code == 200, r.text
    url = r.json()["imagen_url"]
    nombre = url.rsplit("/", 1)[1]
    guardada = entorno_api.sesion.get(MedioImagen, nombre)
    assert guardada is not None and guardada.bytes == len(guardada.contenido) > 0
    assert not (entorno_api.config.dir_medios / "productos").exists()  # nada en el disco del servidor
    servida = http.get(url)
    assert servida.status_code == 200 and servida.headers["content-type"] == "image/png"
    assert servida.content == guardada.contenido
    # Reemplazo: la imagen anterior se borra de la tabla tras confirmar.
    r2 = http.put(f"/negocio/productos/{p['id_producto']}/imagen", headers={**h, "Content-Type": "image/jpeg"},
                  content=imagen("JPEG"))
    assert r2.status_code == 200
    entorno_api.sesion.expire_all()
    assert entorno_api.sesion.get(MedioImagen, nombre) is None
    assert http.get(url).status_code == 404 and http.get(r2.json()["imagen_url"]).status_code == 200
    # Regla A4: negocio de baja -> la imagen deja de servirse.
    entorno_api.sesion.execute(update(Negocio).where(Negocio.id_negocio == esc.negocio_a.id_negocio)
                               .values(estado="INACTIVO"))
    entorno_api.sesion.flush()
    assert http.get(r2.json()["imagen_url"]).status_code == 404
    entorno_api.sesion.execute(update(Negocio).where(Negocio.id_negocio == esc.negocio_a.id_negocio)
                               .values(estado="ACTIVO"))
    entorno_api.sesion.flush()
    assert http.delete(f"/negocio/productos/{p['id_producto']}/imagen", headers=h).status_code == 200
    entorno_api.sesion.expire_all()
    assert entorno_api.sesion.scalars(select(MedioImagen)).all() == []


def test_restricciones_de_medio_imagen(sesion):
    from sqlalchemy.exc import IntegrityError
    for nombre, contenido, tam in [("../x.png", b"x", 1), ("a" * 32 + ".gif", b"x", 1), ("b" * 32 + ".png", b"xy", 1)]:
        with pytest.raises(IntegrityError), sesion.begin_nested():
            sesion.add(MedioImagen(nombre=nombre, contenido=contenido, bytes=tam))
            sesion.flush()


def test_raiz_redirige_a_la_aplicacion(entorno_api):
    r = entorno_api.http.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/app/"
    assert entorno_api.http.get("/").status_code == 200  # /app/index.html
