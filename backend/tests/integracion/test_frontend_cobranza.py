"""Fase 3C en navegador real: mora, pago, cuenta corriente, cortes y portal del cliente.

Solo en creditpyme_pruebas, con commits reales. Usa el caso TEA-02 del Hito 1:
compra 12/09/2026 de S/ 1 500.00, vence 05/10/2026 y se paga el 15/10/2026
con 10 días de mora (S/ 7.57) y total exigible S/ 1 528.33.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

import httpx
import pytest
import uvicorn
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import Configuracion
from app.db.modelos import Cliente, EstadoCuenta, MovimientoCuenta, Negocio, Pago, Usuario
from app.main import crear_app
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO
from .api_datos import CLAVE, cliente, negocio, usuario
from .consistencia import verificar_consistencia
from .datos import crear_condicion, crear_producto, registrar_venta
from app.servicios import cortes

pytestmark = pytest.mark.integracion


def _servidor(app):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, timeout_graceful_shutdown=3))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    limite = time.monotonic() + 10
    while not server.started and thread.is_alive() and time.monotonic() < limite:
        time.sleep(.01)
    assert server.started
    return server, thread, sock


def _vender(base, email, id_cliente, id_producto, modalidad="UNICO", n=None):
    with httpx.Client(base_url=base) as http:
        token = http.post("/auth/login", json={"email": email, "password": CLAVE}).json()["access_token"]
        r = http.post("/negocio/ventas", headers={"Authorization": "Bearer " + token, "Idempotency-Key": uuid.uuid4().hex},
                      json={"id_cliente": id_cliente, "items": [{"id_producto": id_producto, "cantidad": "1.00"}],
                            "modalidad": modalidad, "numero_cuotas": n})
        assert r.status_code == 201, r.text
        return r.json()


def test_cobranza_mora_pago_cortes_y_portal_en_navegador(motor, tmp_path):
    assert motor.url.database == "creditpyme_pruebas"
    assert shutil.which("node"), "Las pruebas de navegador necesitan Node y Playwright (ver tests/README.md)"
    token = uuid.uuid4().hex[:8]
    unico, cuotas = CASOS_PAGO_UNICO["TEA-02"], CASOS_CUOTAS["TEA-01"]
    with Session(motor) as s, s.begin():
        admin = usuario(s, f"cobranza.{token}@integracion.test", "NEGOCIO")
        cuenta = usuario(s, f"titular.{token}@integracion.test", "CLIENTE")
        neg = negocio(s, admin, "Bodega Cobranza " + token, "20" + str(uuid.uuid4().int)[:9])
        titular = cliente(s, neg, cuenta, str(uuid.uuid4().int)[:8], "Titular Cobranza " + token)
        vecino = cliente(s, neg, None, str(uuid.uuid4().int)[:8], "Vecino Cobranza " + token)
        crear_condicion(s, titular, limite=unico["limite"], tasa=unico["tasa"], mora=unico["mora"])
        crear_condicion(s, vecino, limite=cuotas["limite"], tasa=cuotas["tasa"], mora=cuotas["mora"])
        p1 = crear_producto(s, neg, "U-" + token, str(unico["monto"]))
        p2 = crear_producto(s, neg, "C-" + token, str(cuotas["monto"]))
        # Segundo negocio: cuota 1 de TEA-01 impaga al corte del 30/11 (25 días de mora).
        admin2 = usuario(s, f"mora.{token}@integracion.test", "NEGOCIO")
        neg2 = negocio(s, admin2, "Bodega Mora " + token, "20" + str(uuid.uuid4().int)[:9])
        moroso = cliente(s, neg2, None, str(uuid.uuid4().int)[:8], "Cliente Moroso " + token)
        cond2 = crear_condicion(s, moroso, limite=cuotas["limite"], tasa=cuotas["tasa"], mora=cuotas["mora"])
        p3 = crear_producto(s, neg2, "M-" + token, str(cuotas["monto"]))
        registrar_venta(s, neg2, moroso, cond2, [(p3, D("1.00"))], "CUOTAS", cuotas["compra"], cuotas["n"])
        cortes.generar(s, datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc), id_negocio=neg2.id_negocio)
        ids = dict(negocio2=neg2.id_negocio, admin2=admin2.email, moroso=moroso.id_cliente, negocio=neg.id_negocio, titular=titular.id_cliente, vecino=vecino.id_cliente,
                   p1=p1.id_producto, p2=p2.id_producto, admin=admin.email, cuenta=cuenta.email,
                   usuarios=[admin.id_usuario, cuenta.id_usuario, admin2.id_usuario])
    config = Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                           jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas", dir_medios=tmp_path / "medios")
    reloj = RelojFijo(a_instante(cuotas["compra"], "America/Lima"))
    app = crear_app(config, reloj=reloj)
    server, thread, sock = _servidor(app)
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    repo = Path(__file__).resolve().parents[3]
    evidencias = Path(os.environ.get("CREDITPYME_EVIDENCIAS_3C", str(tmp_path / "evidencias")))
    evidencias.mkdir(parents=True, exist_ok=True)
    try:
        otra = _vender(base, ids["admin"], ids["vecino"], ids["p2"], "CUOTAS", cuotas["n"])
        reloj.fijar(a_instante(unico["compra"], "America/Lima"))
        venta = _vender(base, ids["admin"], ids["titular"], ids["p1"])
        # 16/10 00:30 UTC sigue siendo 15/10 en Lima: fecha de pago real del caso TEA-02.
        reloj.fijar(datetime(2026, 10, 16, 0, 30, tzinfo=timezone.utc))
        env = dict(os.environ, CREDITPYME_E2E=json.dumps({
            "base": base, "admin": ids["admin"], "admin2": ids["admin2"], "moroso": ids["moroso"], "cliente": ids["cuenta"], "clave": CLAVE,
            "titular": ids["titular"], "vecino": ids["vecino"], "venta": venta["id_venta"], "otra": otra["id_venta"],
            "evidencias": str(evidencias), "descargas": str(tmp_path)}))
        result = subprocess.run([shutil.which("node"), str(repo / "tests" / "frontend-cobranza.cjs")],
                                env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert result.returncode == 0, result.stdout + "\n" + result.stderr
        resumen = json.loads(result.stdout.strip().splitlines()[-1])
        assert resumen["errores_javascript"] == 0 and resumen["pagos"] == 1
        (evidencias / "fallo.png").unlink(missing_ok=True)
        # Conexión independiente: COMMIT reales con los importes del Hito 1.
        with Session(motor) as s:
            pagos = s.scalars(select(Pago).where(Pago.id_cliente == ids["titular"])).all()
            assert len(pagos) == 1
            p = pagos[0]
            assert (p.monto_pagado, p.monto_interes_moratorio, p.monto_interes_compensatorio, p.monto_capital,
                    p.excedente) == (D("1530.00"), unico["mora_esperada"], unico["interes"], unico["monto"], D("1.67"))
            assert p.medio_pago == "TRANSFERENCIA"
            tipos = [m.tipo_movimiento for m in s.scalars(select(MovimientoCuenta).where(
                MovimientoCuenta.id_cliente == ids["titular"]).order_by(MovimientoCuenta.id_movimiento))]
            assert tipos[-2:] == ["INTERES_MORA", "PAGO"]
            estados = s.scalars(select(EstadoCuenta).where(EstadoCuenta.id_cliente == ids["titular"])).all()
            assert len(estados) == 1 and estados[0].total_pagar == unico["monto_vencimiento"]
            assert s.scalar(select(func.count()).select_from(Pago).where(Pago.id_cliente == ids["vecino"])) == 0
            for ficha in (ids["titular"], ids["vecino"]):
                verificar_consistencia(s, ids["negocio"], ficha)
        (evidencias / "resultado.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        assert not thread.is_alive()
        # Se excluyen las cuentas ficticias de cortes posteriores de la suite.
        with Session(motor) as s, s.begin():
            negocios = [ids["negocio"], ids["negocio2"]]
            s.execute(update(Negocio).where(Negocio.id_negocio.in_(negocios)).values(estado="INACTIVO"))
            s.execute(update(Cliente).where(Cliente.id_negocio.in_(negocios)).values(estado_cliente="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario.in_(ids["usuarios"])).values(estado="INACTIVO"))
