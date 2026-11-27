"""Fase 2B-2 (E): catálogo e imágenes; atomicidad (rollback) de las operaciones con su auditoría."""

import io
import os
import time
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select

from app.db.modelos import Auditoria, Negocio, Producto, Usuario
from app.servicios import catalogo as servicio_catalogo
from app.servicios import negocios as servicio_negocios

from .api_datos import poblar
from .api_util import TEMPORAL, auditoria, iniciar, ultimo_id_auditoria

pytestmark = pytest.mark.integracion


def imagen(formato: str, lado: int = 8, exif: bool = False) -> bytes:
    """Imagen real y decodificable generada con Pillow (B3: nada de cabeceras seguidas de ceros)."""
    salida = io.BytesIO()
    img = Image.new("RGB", (lado, lado), (200, 30, 30))
    opciones = {}
    if exif:
        datos_exif = Image.Exif()
        datos_exif[0x010E] = "metadato-privado"  # ImageDescription
        opciones = {"exif": datos_exif.tobytes()}
    img.save(salida, format=formato, **opciones)
    return salida.getvalue()


def png_minimo() -> bytes:
    return imagen("PNG")


JPEG = imagen("JPEG")
WEBP = imagen("WEBP")
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'

PRODUCTO = {"codigo": "ARR-01", "tipo": "PRODUCTO", "descripcion": "Arroz extra añejo",
            "detalle": "Saco de 50 kg, cosecha 2026", "proveedor": "Molino Ficticio", "marca": "Costeño",
            "unidad_medida": "Saco x 50 kg", "precio_contado": "180.00", "precio_credito": "195.50",
            "modalidad_venta": "AMBAS"}


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


@pytest.fixture
def admin_a(entorno_api, esc):
    return iniciar(entorno_api, esc.admin_a.email)


@pytest.fixture
def admin_b(entorno_api, esc):
    return iniciar(entorno_api, esc.admin_b.email)


def crear(entorno_api, h, **cambios):
    return entorno_api.http.post("/negocio/productos", headers=h, json={**PRODUCTO, **cambios})


# ---------------- Catálogo ----------------

def test_alta_consulta_modificacion_y_baja_logica(entorno_api, esc, admin_a):
    http = entorno_api.http
    r = crear(entorno_api, admin_a)
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["id_negocio"], p["precio_credito"], p["precio_contado"], p["estado"], p["imagen_url"]) == (
        esc.negocio_a.id_negocio, "195.50", "180.00", "ACTIVO", None)
    assert p["detalle"] == "Saco de 50 kg, cosecha 2026"
    url = f"/negocio/productos/{p['id_producto']}"
    r = http.patch(url, headers=admin_a, json={"precio_credito": "199.90", "modalidad_venta": "CUOTAS"})
    assert (r.json()["precio_credito"], r.json()["modalidad_venta"]) == ("199.90", "CUOTAS")
    assert http.post(f"{url}/baja", headers=admin_a).json()["estado"] == "INACTIVO"
    assert http.get(url, headers=admin_a).status_code == 200                       # se conserva
    activos = http.get("/negocio/productos", headers=admin_a, params={"estado": "ACTIVO"}).json()
    assert p["id_producto"] not in [x["id_producto"] for x in activos]
    assert http.post(f"{url}/baja", headers=admin_a).json()["error"]["codigo"] == "ESTADO_SIN_CAMBIO"
    assert http.post(f"{url}/reactivar", headers=admin_a).json()["estado"] == "ACTIVO"
    acciones = [a.accion for a in auditoria(entorno_api, entidad="producto", id_registro=p["id_producto"])]
    assert acciones == ["ALTA", "MODIFICACION", "BAJA", "MODIFICACION"]
    cambio = auditoria(entorno_api, entidad="producto", id_registro=p["id_producto"])[1].detalle
    assert cambio["precio_credito"] == {"antes": "195.50", "despues": "199.90"}


def test_filtros_del_catalogo(entorno_api, esc, admin_a):
    crear(entorno_api, admin_a)
    crear(entorno_api, admin_a, codigo="SRV-01", tipo="SERVICIO", descripcion="Delivery", modalidad_venta="UNICO",
          precio_contado=None)
    http = entorno_api.http
    assert [p["codigo"] for p in http.get("/negocio/productos", headers=admin_a, params={"tipo": "SERVICIO"}).json()] == ["SRV-01"]
    assert [p["codigo"] for p in http.get("/negocio/productos", headers=admin_a, params={"modalidad": "AMBAS"}).json()] == ["ARR-01"]
    assert http.get("/negocio/productos", headers=admin_a, params={"tipo": "OTRO"}).status_code == 422


@pytest.mark.parametrize("cambio", [{"precio_credito": "0"}, {"precio_credito": "10.005"}, {"precio_contado": "-1"},
                                    {"codigo": ""}, {"descripcion": "x" * 151}, {"detalle": "x" * 301},
                                    {"modalidad_venta": "CONTADO"}, {"unidad_medida": ""}, {"id_negocio": 2}])
def test_validaciones_del_producto(entorno_api, esc, admin_a, cambio):
    assert crear(entorno_api, admin_a, **cambio).status_code == 422


def test_codigo_unico_por_negocio_y_aislamiento(entorno_api, esc, admin_a, admin_b):
    http = entorno_api.http
    inicio = ultimo_id_auditoria(entorno_api)
    id_a = crear(entorno_api, admin_a).json()["id_producto"]
    assert crear(entorno_api, admin_a).json()["error"]["codigo"] == "CODIGO_DUPLICADO"
    id_b = crear(entorno_api, admin_b).json()["id_producto"]         # mismo código en otro negocio: válido
    assert [p["id_producto"] for p in http.get("/negocio/productos", headers=admin_b).json()] == [id_b]
    for metodo, ruta, extra in (("get", f"/negocio/productos/{id_a}", {}),
                                ("patch", f"/negocio/productos/{id_a}", {"json": {"precio_credito": "1.00"}}),
                                ("post", f"/negocio/productos/{id_a}/baja", {}),
                                ("put", f"/negocio/productos/{id_a}/imagen", {"content": png_minimo(),
                                                                              "headers": {"Content-Type": "image/png"}})):
        hdr = {**admin_b, **extra.pop("headers", {})}
        assert getattr(http, metodo)(ruta, headers=hdr, **extra).status_code == 404, ruta
    s = entorno_api.sesion
    s.expire_all()
    p = s.get(Producto, id_a)
    assert (str(p.precio_credito), p.estado, p.imagen_url) == ("195.50", "ACTIVO", None)   # nada cambió
    assert {a.detalle["motivo"] for a in auditoria(entorno_api, accion="ACCESO_DENEGADO")
            if a.id_auditoria > inicio} == {"RECURSO_DE_OTRO_NEGOCIO"}


# ---------------- Imágenes ----------------

def subir(entorno_api, h, id_producto, contenido, tipo):
    return entorno_api.http.put(f"/negocio/productos/{id_producto}/imagen", content=contenido,
                                headers={**h, "Content-Type": tipo})


@pytest.mark.parametrize("contenido, tipo, extension", [(png_minimo(), "image/png", "png"), (JPEG, "image/jpeg", "jpg"),
                                                         (WEBP, "image/webp", "webp")])
def test_subir_y_servir_imagenes_validas(entorno_api, esc, admin_a, contenido, tipo, extension):
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    r = subir(entorno_api, admin_a, id_p, contenido, tipo)
    assert r.status_code == 200, r.text
    url = r.json()["imagen_url"]
    assert url.startswith("/medios/productos/") and url.endswith("." + extension)
    servida = entorno_api.http.get(url)          # pública: el catálogo la muestra sin token
    assert servida.status_code == 200
    assert servida.headers["content-type"] == tipo and servida.headers["x-content-type-options"] == "nosniff"
    with Image.open(io.BytesIO(servida.content)) as leida:   # se sirve una imagen recodificada y decodificable
        assert leida.size == (8, 8) and leida.format == {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}[extension]
    archivo = entorno_api.config.dir_medios / "productos" / url.rsplit("/", 1)[1]
    assert archivo.is_file()
    repositorio = Path(__file__).resolve().parents[3]
    assert repositorio not in archivo.resolve().parents          # las pruebas nunca escriben en el repositorio


@pytest.mark.parametrize("contenido, tipo, estado, codigo", [
    (SVG, "image/svg+xml", 415, "FORMATO_NO_ADMITIDO"),
    (b"GIF89a" + b"\x00" * 20, "image/gif", 415, "FORMATO_NO_ADMITIDO"),
    (b"MZ\x90\x00 ejecutable", "image/png", 415, "FORMATO_NO_ADMITIDO"),      # contenido no es imagen
    (png_minimo(), "image/jpeg", 415, "FORMATO_NO_COINCIDE"),                # declara otro tipo
    (png_minimo()[:40], "image/png", 415, "IMAGEN_INVALIDA"),                 # truncada
    (b"\xff\xd8\xff\xe0" + b"\x00" * 64, "image/jpeg", 415, "IMAGEN_INVALIDA"),   # firma aislada, sin imagen
    (b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 24, "image/webp", 415, "IMAGEN_INVALIDA"),
    (imagen("PNG", lado=4097), "image/png", 422, "IMAGEN_DEMASIADO_GRANDE_EN_PIXELES"),
    (b"", "image/png", 422, "IMAGEN_VACIA"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024), "image/png", 413, "IMAGEN_DEMASIADO_GRANDE"),
])
def test_imagenes_rechazadas(entorno_api, esc, admin_a, contenido, tipo, estado, codigo):
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    r = subir(entorno_api, admin_a, id_p, contenido, tipo)
    assert (r.status_code, r.json()["error"]["codigo"]) == (estado, codigo)
    carpeta = entorno_api.config.dir_medios / "productos"
    assert not carpeta.exists() or list(carpeta.iterdir()) == []           # nada quedó escrito


def test_reemplazar_y_quitar_imagen_borra_el_archivo_anterior(entorno_api, esc, admin_a):
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    carpeta = entorno_api.config.dir_medios / "productos"
    primera = subir(entorno_api, admin_a, id_p, png_minimo(), "image/png").json()["imagen_url"]
    segunda = subir(entorno_api, admin_a, id_p, JPEG, "image/jpeg").json()["imagen_url"]
    assert [f.name for f in carpeta.iterdir()] == [segunda.rsplit("/", 1)[1]]
    assert entorno_api.http.get(primera).status_code == 404
    r = entorno_api.http.delete(f"/negocio/productos/{id_p}/imagen", headers=admin_a)
    assert r.json()["imagen_url"] is None and list(carpeta.iterdir()) == []
    assert entorno_api.http.delete(f"/negocio/productos/{id_p}/imagen", headers=admin_a).json()["error"]["codigo"] == "SIN_IMAGEN"


def test_si_la_transaccion_falla_la_imagen_nueva_no_queda(entorno_api, esc, admin_a, monkeypatch):
    id_p = crear(entorno_api, admin_a).json()["id_producto"]

    def falla(*a, **k):
        raise RuntimeError("fallo simulado al auditar")
    monkeypatch.setattr(servicio_catalogo, "registrar", falla)
    r = subir(entorno_api, admin_a, id_p, png_minimo(), "image/png")
    assert r.status_code == 500
    carpeta = entorno_api.config.dir_medios / "productos"
    assert list(carpeta.iterdir()) == []
    entorno_api.sesion.expire_all()
    assert entorno_api.sesion.get(Producto, id_p).imagen_url is None


@pytest.mark.parametrize("archivo", ["../../.env", "..%2F..%2F.env", "x.svg", "ABCDEF.png", "0" * 32 + ".exe",
                                     "0" * 32 + ".png"])
def test_no_se_sirven_rutas_arbitrarias(entorno_api, archivo):
    assert entorno_api.http.get(f"/medios/productos/{archivo}").status_code == 404


def test_subir_imagen_exige_autenticacion(entorno_api, esc):
    r = entorno_api.http.put("/negocio/productos/1/imagen", content=png_minimo(), headers={"Content-Type": "image/png"})
    assert r.status_code == 401


# ---------------- Atomicidad: operación + auditoría ----------------

def test_falla_de_auditoria_revierte_negocio_y_administrador(entorno_api, esc, monkeypatch):
    plat = iniciar(entorno_api, "soporte@creditpyme.pe")
    original = servicio_negocios.registrar

    def falla_en_negocio(sesion, request, actor, accion, entidad, *a, **k):
        if entidad == "negocio":
            raise RuntimeError("fallo simulado al auditar el negocio")
        return original(sesion, request, actor, accion, entidad, *a, **k)
    monkeypatch.setattr(servicio_negocios, "registrar", falla_en_negocio)
    r = entorno_api.http.post("/plataforma/negocios", headers=plat, json={
        "nombre_comercial": "Atómico", "ruc": "20888888881", "rubro": "x", "representante": "x",
        "administrador": {"email": "atomico@negocio.pe", "password": TEMPORAL}})
    assert r.status_code == 500 and r.json()["error"]["codigo"] == "ERROR_INTERNO"
    s = entorno_api.sesion
    s.expire_all()
    assert s.scalars(select(Negocio).where(Negocio.ruc == "20888888881")).first() is None
    assert s.scalars(select(Usuario).where(Usuario.email == "atomico@negocio.pe")).first() is None   # ni la cuenta
    assert not [a for a in s.scalars(select(Auditoria).where(Auditoria.accion == "ALTA"))
                if (a.detalle or {}).get("email") == "atomico@negocio.pe"]                            # ni su auditoría


def test_un_rechazo_de_negocio_no_deja_cambios_parciales(entorno_api, esc):
    """Cambio de administrador rechazado: ni el negocio ni las versiones de credenciales cambian."""
    plat = iniciar(entorno_api, "soporte@creditpyme.pe")
    s = entorno_api.sesion
    version_antes = s.get(Usuario, esc.admin_a.id_usuario).version_credenciales
    r = entorno_api.http.put(f"/plataforma/negocios/{esc.negocio_a.id_negocio}/administrador", headers=plat,
                             json={"id_usuario_admin": esc.admin_b.id_usuario})   # B ya administra un negocio
    assert r.status_code == 409
    s.expire_all()
    assert s.get(Negocio, esc.negocio_a.id_negocio).id_usuario_admin == esc.admin_a.id_usuario
    assert s.get(Usuario, esc.admin_a.id_usuario).version_credenciales == version_antes


def test_la_imagen_se_recodifica_sin_metadatos_ni_contenido_anadido(entorno_api, esc, admin_a):
    """A5: lo que se guarda es una imagen nueva; desaparecen el EXIF y cualquier carga añadida tras la imagen."""
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    original = imagen("JPEG", exif=True) + b"<script>alert('carga-oculta')</script>"
    r = subir(entorno_api, admin_a, id_p, original, "image/jpeg")
    assert r.status_code == 200
    guardada = entorno_api.http.get(r.json()["imagen_url"]).content
    assert b"carga-oculta" not in guardada and b"metadato-privado" not in guardada
    with Image.open(io.BytesIO(guardada)) as leida:
        assert not leida.getexif()


def test_imagen_deja_de_servirse_si_el_negocio_se_da_de_baja(entorno_api, esc, admin_a):
    """A4: las imágenes son públicas solo mientras su negocio esté activo."""
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    url = subir(entorno_api, admin_a, id_p, png_minimo(), "image/png").json()["imagen_url"]
    assert entorno_api.http.get(url).status_code == 200
    plat = iniciar(entorno_api, "soporte@creditpyme.pe")
    assert entorno_api.http.post(f"/plataforma/negocios/{esc.negocio_a.id_negocio}/baja", headers=plat).status_code == 200
    assert entorno_api.http.get(url).status_code == 404


def test_reconciliacion_elimina_solo_archivos_huerfanos(entorno_api, esc, admin_a):
    """A6: un archivo que ningún producto usa (p. ej. tras una caída) se elimina; los usados se conservan."""
    id_p = crear(entorno_api, admin_a).json()["id_producto"]
    url = subir(entorno_api, admin_a, id_p, png_minimo(), "image/png").json()["imagen_url"]
    carpeta = entorno_api.config.dir_medios / "productos"
    huerfano = carpeta / ("f" * 32 + ".png")
    huerfano.write_bytes(png_minimo())
    reciente = carpeta / ("e" * 32 + ".png")      # p. ej. una subida aún sin confirmar
    reciente.write_bytes(png_minimo())
    hace_dos_horas = time.time() - 7200
    os.utime(huerfano, (hace_dos_horas, hace_dos_horas))
    directorio = entorno_api.config.dir_medios
    assert servicio_catalogo.reconciliar_medios(entorno_api.sesion, directorio, eliminar=False) == [huerfano.name]
    assert huerfano.exists()                                     # en modo simulación no borra
    assert servicio_catalogo.reconciliar_medios(entorno_api.sesion, directorio) == [huerfano.name]
    assert not huerfano.exists() and (carpeta / url.rsplit("/", 1)[1]).exists()
    assert reciente.exists()                                     # el reciente se conserva (puede estar en curso)
