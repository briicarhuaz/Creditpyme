"""Base de DEMOSTRACIÓN para el video del Hito 2 (datos ficticios).

Crea y llena exclusivamente la base ``creditpyme_demo``: nunca toca ``creditpyme`` ni
``creditpyme_pruebas``. Las operaciones se registran a través de la API real (reglas,
cálculos y auditoría del sistema) con un reloj fijo en fechas pasadas, para que al
abrir la demostración hoy existan cuotas pagadas, pendientes y vencidas con mora.
Los montos reproducen casos del Hito 1 (TEA-01, TEA-02, TN-01).

Uso (desde backend/, con PostgreSQL en marcha):
    $env:CREDITPYME_DEMO_CLAVE = '<clave de 10+ caracteres>'   # no se guarda en Git
    .venv\\Scripts\\python.exe ..\\database\\scripts\\sembrar_demo.py [--recrear]

Luego se inicia la API sobre la base de demostración (ver docs/entrega/guion-video.md).
"""

import argparse
import os
import secrets
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend"))

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.cli import crear_admin_plataforma  # noqa: E402
from app.config import Configuracion, url_base_datos  # noqa: E402
from app.db.sesion import crear_motor  # noqa: E402
from app.main import crear_app  # noqa: E402
from app.servicios.reloj import RelojFijo  # noqa: E402
from app.tiempo import a_instante  # noqa: E402

BASE = "creditpyme_demo"
CORREOS = {"plataforma": "plataforma@demo.creditpyme.test", "negocio": "bodega@demo.creditpyme.test",
           "cliente": "maria.quispe@demo.creditpyme.test"}


def comprobar_entorno_local() -> None:
    """Los datos ficticios nunca se cargan en producción ni en un servidor remoto (p. ej. Neon)."""
    if os.environ.get("CREDITPYME_ENTORNO", "desarrollo") == "produccion":
        raise SystemExit("sembrar_demo.py no se ejecuta con CREDITPYME_ENTORNO=produccion.")
    host = make_url(url_base_datos()).host or ""
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit(f"sembrar_demo.py solo trabaja con PostgreSQL local (host actual: {host or 'desconocido'}).")


def preparar_base(recrear: bool) -> str:
    comprobar_entorno_local()
    url = make_url(url_base_datos()).set(database=BASE)
    assert url.database == BASE
    admin = make_url(url_base_datos()).set(database="postgres", drivername="postgresql")
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as c:
        existe = c.execute("select 1 from pg_database where datname = %s", (BASE,)).fetchone()
        if existe and not recrear:
            raise SystemExit(f"La base {BASE} ya existe. Use --recrear para reconstruirla (solo esa base).")
        if existe:
            c.execute(f'DROP DATABASE "{BASE}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{BASE}"')
    texto = url.render_as_string(hide_password=False)
    subprocess.run([sys.executable, "-m", "alembic", "-c", str(RAIZ / "backend" / "alembic.ini"),
                    "-x", f"url={texto}", "upgrade", "head"], cwd=RAIZ / "backend", check=True,
                   capture_output=True)
    return texto


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recrear", action="store_true", help=f"Elimina y vuelve a crear solo {BASE}")
    args = parser.parse_args()
    clave = os.environ.get("CREDITPYME_DEMO_CLAVE", "")
    if len(clave) < 10:
        raise SystemExit("Defina CREDITPYME_DEMO_CLAVE (10 o más caracteres) en el entorno.")
    url = preparar_base(args.recrear)
    motor = crear_motor(url=url)
    with Session(motor) as s, s.begin():
        crear_admin_plataforma(s, CORREOS["plataforma"], clave)
    reloj = RelojFijo(a_instante(datetime(2026, 9, 1, 9, 0), "America/Lima"))
    app = crear_app(Configuracion(url_base_datos=url, jwt_secreto=secrets.token_urlsafe(48), entorno="desarrollo"),
                    reloj=reloj)
    temporal = "Temporal-" + secrets.token_urlsafe(9)

    with TestClient(app) as http:
        def ok(r, codigo=200):
            assert r.status_code == codigo, f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text}"
            return r.json() if r.content else None

        def entrar(correo, clave_actual, nueva=None):
            token = ok(http.post("/auth/login", json={"email": correo, "password": clave_actual}))
            if nueva:
                token = ok(http.post("/auth/cambiar-clave", headers={"Authorization": "Bearer " + token["access_token"]},
                                     json={"clave_actual": clave_actual, "clave_nueva": nueva}))
            return {"Authorization": "Bearer " + token["access_token"]}

        def en(fecha):
            reloj.fijar(a_instante(fecha, "America/Lima"))

        hp = entrar(CORREOS["plataforma"], clave)
        ok(http.post("/plataforma/negocios", headers=hp, json={
            "nombre_comercial": "Bodega La Esquina (demo)", "ruc": "20999999991", "rubro": "Bodega y minimarket",
            "representante": "Luis Ramírez (ficticio)", "zona_horaria": "America/Lima",
            "administrador": {"email": CORREOS["negocio"], "password": temporal}}), 201)
        hn = entrar(CORREOS["negocio"], temporal, clave)

        def cliente(nombres, documento, telefono, correo):
            return ok(http.post("/negocio/clientes", headers=hn, json={
                "nombres": nombres, "documento_identidad": documento, "telefono": telefono, "email": correo}), 201)["id_cliente"]

        def condicion(id_cliente, tasa, mora, limite):
            ok(http.post(f"/negocio/clientes/{id_cliente}/condiciones", headers=hn, json={
                "moneda": "PEN", "limite_credito": limite, "plazo_maximo_meses": 12, "tasa_compensatoria": tasa,
                "tasa_moratoria": mora, "dia_corte": 30, "hora_corte": "23:59", "dia_pago": 5}), 201)

        def producto(codigo, descripcion, tipo, unidad, precio, contado, modalidad="AMBAS"):
            return ok(http.post("/negocio/productos", headers=hn, json={
                "codigo": codigo, "tipo": tipo, "descripcion": descripcion, "unidad_medida": unidad,
                "marca": "Genérica", "proveedor": "Distribuidora Andina (ficticia)", "precio_contado": contado,
                "precio_credito": precio, "modalidad_venta": modalidad}), 201)["id_producto"]

        def vender(id_cliente, items, modalidad, n=None):
            return ok(http.post("/negocio/ventas", headers={**hn, "Idempotency-Key": uuid.uuid4().hex}, json={
                "id_cliente": id_cliente, "items": [{"id_producto": p, "cantidad": c} for p, c in items],
                "modalidad": modalidad, "numero_cuotas": n}), 201)

        def pagar(id_cliente, numero, monto, medio="EFECTIVO"):
            obligaciones = ok(http.get(f"/negocio/clientes/{id_cliente}/obligaciones", headers=hn))["obligaciones"]
            o = next(o for o in obligaciones if o["numero_cuota"] == numero)
            return ok(http.post(f"/negocio/obligaciones/{o['id_obligacion']}/pagos", headers=hn,
                                json={"monto_entregado": monto, "medio_pago": medio}), 201)

        tea = lambda v: {"tipo": "EFECTIVA", "valor": v, "periodo": "ANUAL"}
        mora_tem = {"tipo": "EFECTIVA", "valor": "1.5", "periodo": "MENSUAL"}
        maria = cliente("María Quispe (ficticia)", "70000001", "999000001", CORREOS["cliente"])
        jose = cliente("José Huamán (ficticio)", "70000002", "999000002", None)
        rosa = cliente("Rosa Torres (ficticia)", "70000003", "999000003", None)
        cliente("Pedro Salas (ficticio)", "70000004", "999000004", None)  # sin condiciones: no puede comprar
        condicion(maria, tea("28.5"), mora_tem, "6500.00")
        condicion(jose, {"tipo": "NOMINAL", "valor": "24", "periodo": "ANUAL", "capitalizacion": "MENSUAL"},
                  {"tipo": "NOMINAL", "valor": "12", "periodo": "ANUAL", "capitalizacion": "MENSUAL"}, "5000.00")
        condicion(rosa, tea("24"), mora_tem, "5000.00")
        cocina = producto("DEMO-001", "Cocina a gas de 4 hornillas", "PRODUCTO", "Unidad", "2840.00", "2650.00")
        viveres = producto("DEMO-002", "Pedido mensual de víveres por mayor", "PRODUCTO", "Pedido", "1500.00", "1450.00", "UNICO")
        televisor = producto("DEMO-003", "Televisor LED de 43 pulgadas", "PRODUCTO", "Unidad", "2000.00", "1890.00")
        gas = producto("DEMO-004", "Balón de gas de 10 kg", "PRODUCTO", "Unidad", "48.00", "45.00", "UNICO")
        producto("DEMO-005", "Instalación de cocina a domicilio", "SERVICIO", "Servicio", "60.00", "50.00", "UNICO")

        en(datetime(2026, 9, 5, 10, 0)); v1 = vender(maria, [(cocina, "1.00")], "CUOTAS", 6)          # TEA-01
        en(datetime(2026, 9, 10, 10, 0)); v2 = vender(jose, [(televisor, "1.00")], "CUOTAS", 4)       # TN-01
        en(datetime(2026, 9, 12, 10, 0)); v3 = vender(rosa, [(viveres, "1.00")], "UNICO")             # TEA-02
        en(datetime(2026, 11, 3, 16, 0)); pagar(maria, 1, "520.00", "BILLETERA_DIGITAL")               # vuelto 0.33
        en(datetime(2026, 11, 5, 11, 0)); pagar(jose, 1, "533.99", "TRANSFERENCIA")
        en(datetime(2026, 11, 20, 18, 0)); v4 = vender(maria, [(gas, "2.00")], "UNICO")
        ok(http.post(f"/negocio/clientes/{maria}/portal", headers=hn,
                     json={"email": CORREOS["cliente"], "password": temporal}), 201)
        entrar(CORREOS["cliente"], temporal, clave)

    print({"base": BASE, "ventas": [v["id_venta"] for v in (v1, v2, v3, v4)], "cuentas": CORREOS,
           "nota": "Misma contraseña para las tres cuentas: la definida en CREDITPYME_DEMO_CLAVE. "
                   "Los cortes los genera la tarea automática al iniciar la API sobre esta base."})
    motor.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
