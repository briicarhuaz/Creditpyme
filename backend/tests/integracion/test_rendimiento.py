"""RNF-05: consultas habituales en menos de 2 s con la carga de un negocio pequeño.

Servidor Uvicorn real sobre creditpyme_pruebas, HTTP con sesión autenticada. Carga:
60 clientes con condición, 240 ventas (pago único y cuotas) registradas por la API,
pagos y estados de cuenta. Se mide en reposo y durante una generación de cortes
que recupera seis meses de ciclos. Con CREDITPYME_EVIDENCIAS_RENDIMIENTO se guarda
el resultado en JSON.
"""

import json
import os
import secrets
import socket
import statistics
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

import httpx
import pytest
import uvicorn
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.config import Configuracion
from app.db.modelos import Cliente, Negocio, Usuario
from app.main import crear_app
from app.servicios import cortes_programados
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS
from .api_datos import CLAVE, cliente, negocio, usuario
from .datos import crear_condicion, crear_producto

pytestmark = pytest.mark.integracion
CLIENTES, VENTAS_POR_CLIENTE, REPETICIONES, LIMITE = 60, 4, 20, 2.0


def _medir(funcion, n=REPETICIONES):
    tiempos = []
    for _ in range(n):
        t = time.perf_counter()
        funcion()
        tiempos.append(time.perf_counter() - t)
    tiempos.sort()
    return {"n": n, "p50_ms": round(statistics.median(tiempos) * 1000, 1),
            "p95_ms": round(tiempos[max(0, int(round(.95 * n)) - 1)] * 1000, 1),
            "max_ms": round(tiempos[-1] * 1000, 1)}


def test_rnf05_consultas_habituales_en_reposo_y_durante_cortes(motor, tmp_path):
    assert motor.url.database == "creditpyme_pruebas"
    caso = CASOS_CUOTAS["TEA-01"]
    token = uuid.uuid4().hex[:8]
    with Session(motor) as s, s.begin():
        admin = usuario(s, f"rendimiento.{token}@integracion.test", "NEGOCIO")
        cuenta = usuario(s, f"rend.cliente.{token}@integracion.test", "CLIENTE")
        neg = negocio(s, admin, "Bodega Rendimiento " + token, "20" + str(uuid.uuid4().int)[:9])
        fichas = []
        for i in range(CLIENTES):
            f = cliente(s, neg, cuenta if i == 0 else None, str(uuid.uuid4().int)[:8], f"Cliente {i} {token}")
            crear_condicion(s, f, limite="50000.00", tasa=caso["tasa"], mora=caso["mora"])
            fichas.append(f.id_cliente)
        productos = [crear_producto(s, neg, f"R{j}-{token}", precio).id_producto
                     for j, precio in enumerate(("120.00", "350.00", "89.90", "1500.00"))]
        ids = dict(negocio=neg.id_negocio, usuarios=[admin.id_usuario, cuenta.id_usuario],
                   admin=admin.email, cuenta=cuenta.email)
    reloj = RelojFijo(a_instante(datetime(2026, 9, 5, 10, 0), "America/Lima"))
    config = Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                           jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas", dir_medios=tmp_path / "m")
    app = crear_app(config, reloj=reloj)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, timeout_graceful_shutdown=3))
    hilo = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    hilo.start()
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    resultado = {"carga": {"clientes": CLIENTES, "ventas": CLIENTES * VENTAS_POR_CLIENTE}, "limite_s": LIMITE}
    try:
        limite = time.monotonic() + 10
        while not server.started and time.monotonic() < limite:
            time.sleep(.01)
        http = httpx.Client(base_url=base, timeout=30)
        token_admin = http.post("/auth/login", json={"email": ids["admin"], "password": CLAVE}).json()["access_token"]
        h = {"Authorization": "Bearer " + token_admin}
        for i, id_cliente in enumerate(fichas):  # ventas reales por la API
            for k in range(VENTAS_POR_CLIENTE):
                cuotas = k % 2 == 1
                r = http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json={
                    "id_cliente": id_cliente, "items": [{"id_producto": productos[k], "cantidad": "1.00"}],
                    "modalidad": "CUOTAS" if cuotas else "UNICO", "numero_cuotas": 6 if cuotas else None})
                assert r.status_code == 201, r.text
        reloj.fijar(datetime(2026, 10, 3, 15, 0, tzinfo=timezone.utc))
        pendientes = http.get(f"/negocio/clientes/{fichas[1]}/obligaciones", headers=h).json()["obligaciones"]
        uno = fichas[0]
        get = lambda ruta, hh=h: (lambda: _ok(http.get(ruta, headers=hh)))
        token_cliente = http.post("/auth/login", json={"email": ids["cuenta"], "password": CLAVE}).json()["access_token"]
        hc = {"Authorization": "Bearer " + token_cliente}
        consultas = {
            "GET /negocio/clientes/credito (60)": get("/negocio/clientes/credito"),
            "GET ventas de un cliente (pantallas de cobranza)": get(f"/negocio/ventas?id_cliente={fichas[0]}"),
            "GET /salud": get("/salud", {}),
            "GET /auth/yo": get("/auth/yo"),
            "GET /negocio/clientes": get("/negocio/clientes"),
            "GET /negocio/ventas (240)": get("/negocio/ventas"),
            "GET /negocio/productos": get("/negocio/productos"),
            "GET obligaciones del cliente": get(f"/negocio/clientes/{uno}/obligaciones"),
            "GET pagos del cliente": get(f"/negocio/clientes/{uno}/pagos"),
            "GET movimientos del cliente": get(f"/negocio/clientes/{uno}/movimientos"),
            "GET estados de cuenta del cliente": get(f"/negocio/clientes/{uno}/estados-cuenta"),
            "POST /negocio/ventas/simulacion": lambda: _ok(http.post("/negocio/ventas/simulacion", headers=h, json={
                "id_cliente": uno, "items": [{"id_producto": productos[1], "cantidad": "2.00"}],
                "modalidad": "CUOTAS", "numero_cuotas": 6})),
            "GET /cliente/obligaciones": get("/cliente/obligaciones", hc),
            "GET /app/negocio/pagos.html": get("/app/negocio/pagos.html", {}),
        }
        reposo = {k: _medir(f) for k, f in consultas.items()}
        reposo["POST /auth/login (Argon2id)"] = _medir(lambda: _ok(http.post(
            "/auth/login", json={"email": ids["admin"], "password": CLAVE})), 5)
        reposo["POST pago (obligación distinta cada vez)"] = _medir(lambda: _ok(http.post(
            f"/negocio/obligaciones/{pendientes.pop(0)['id_obligacion']}/pagos", headers=h,
            json={"monto_entregado": "99999.00"}), 201), 3)

        # Pantalla «Clientes» actual: lista + crédito agregado, en paralelo como el navegador.
        def pantalla_clientes():
            # Cliente HTTP compartido: el navegador reutiliza conexiones (crear uno cuesta ~180 ms en httpx).
            with ThreadPoolExecutor(2) as ex:
                list(ex.map(lambda r: _ok(http.get(r, headers=h)), ["/negocio/clientes", "/negocio/clientes/credito"]))
        reposo["Pantalla Clientes (2 peticiones)"] = _medir(pantalla_clientes)

        # Referencia: patrón anterior (2 peticiones por cliente); se informa, no se exige.
        def pantalla_clientes_anterior():
            with ThreadPoolExecutor(6) as ex:
                c = http
                lista = _ok(c.get("/negocio/clientes", headers=h)).json()
                rutas = [f"/negocio/clientes/{x['id_cliente']}/{p}" for x in lista for p in ("obligaciones", "condiciones")]
                list(ex.map(lambda r: _ok(c.get(r, headers=h)), rutas))
        resultado["referencia_patron_anterior_clientes"] = _medir(pantalla_clientes_anterior, 5)
        resultado["reposo"] = reposo

        # Durante los cortes: seis meses de ciclos para 60 clientes en una sola ejecución.
        reloj.fijar(datetime(2027, 4, 1, 12, 0, tzinfo=timezone.utc))
        fabrica = sessionmaker(bind=motor, expire_on_commit=False)
        corte = {}

        def correr(clave="primera"):
            t = time.perf_counter()
            corte[clave] = (cortes_programados.ejecutar_cortes(fabrica, reloj), time.perf_counter() - t)
        hilo_corte = threading.Thread(target=correr)
        hilo_corte.start()
        durante = {k: [] for k in ("GET obligaciones del cliente", "GET /negocio/clientes", "GET /auth/yo")}
        while hilo_corte.is_alive():
            for k in durante:
                t = time.perf_counter()
                consultas[k]()
                durante[k].append(time.perf_counter() - t)
        hilo_corte.join()
        # Un pago concurrente con otra ejecución de cortes (sin estados nuevos), cerrojo compartido.
        hilo_corte = threading.Thread(target=correr, args=("segunda",))
        hilo_corte.start()
        # Peor caso: el primer cliente ya bloqueado espera a que termine todo su negocio.
        otra = http.get(f"/negocio/clientes/{fichas[0]}/obligaciones", headers=h).json()["obligaciones"][0]
        time.sleep(.2)
        t = time.perf_counter()
        _ok(http.post(f"/negocio/obligaciones/{otra['id_obligacion']}/pagos", headers=h,
                      json={"monto_entregado": "99999.00"}), 201)
        pago_durante = time.perf_counter() - t
        hilo_corte.join()
        primera, segunda = corte["primera"], corte["segunda"]
        resultado["durante_cortes"] = {
            "estados_generados": len(primera[0]["generados"]), "duracion_corte_s": round(primera[1], 2),
            "negocios_con_fallo": primera[0]["fallidos"],
            "segunda_ejecucion": {"generados": len(segunda[0]["generados"]), "existentes": segunda[0]["existentes"],
                                  "duracion_s": round(segunda[1], 2)},
            "consultas": {k: {"n": len(v), "p50_ms": round(statistics.median(v) * 1000, 1),
                              "max_ms": round(max(v) * 1000, 1)} for k, v in durante.items() if v},
            "pago_peor_caso_durante_ejecucion_sin_novedades_ms": round(pago_durante * 1000, 1)}
        for nombre, m in reposo.items():
            assert m["p95_ms"] < LIMITE * 1000, (nombre, m)
        for nombre, m in resultado["durante_cortes"]["consultas"].items():
            assert m["max_ms"] < LIMITE * 1000, (nombre, m)
        assert pago_durante < LIMITE
        # Seis ciclos por cliente (oct-2026 a mar-2027), sin duplicados en la segunda ejecución.
        assert resultado["durante_cortes"]["estados_generados"] >= CLIENTES * 5
        assert segunda[0]["generados"] == [] and segunda[0]["existentes"] == len(primera[0]["generados"])
        assert primera[0]["fallidos"] == [] == segunda[0]["fallidos"]
        destino = os.environ.get("CREDITPYME_EVIDENCIAS_RENDIMIENTO")
        if destino:
            Path(destino).mkdir(parents=True, exist_ok=True)
            (Path(destino) / "rnf05.json").write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resultado, ensure_ascii=False))
    finally:
        server.should_exit = True
        hilo.join(timeout=10)
        sock.close()
        with Session(motor) as s, s.begin():
            s.execute(update(Negocio).where(Negocio.id_negocio == ids["negocio"]).values(estado="INACTIVO"))
            s.execute(update(Cliente).where(Cliente.id_negocio == ids["negocio"]).values(estado_cliente="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario.in_(ids["usuarios"])).values(estado="INACTIVO"))


def _ok(r, esperado=200):
    assert r.status_code == esperado, r.text
    return r
