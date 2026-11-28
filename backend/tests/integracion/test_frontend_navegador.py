"""Recorrido de navegador con commits reales, solo en creditpyme_pruebas."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path

import pytest
import uvicorn
from PIL import Image
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from app.config import Configuracion
from app.main import crear_app
from app.db.modelos import Cliente, CondicionCredito, Negocio, Pago, Producto, Usuario, Venta

from .api_datos import CLAVE
from .consistencia import verificar_consistencia
from .test_gestion_auditoria_codex import _usuario_real

pytestmark = pytest.mark.integracion


def test_recorrido_completo_escritorio_movil_y_persistencia(motor, tmp_path):
    assert motor.url.database == "creditpyme_pruebas"
    assert shutil.which("node"), "Las pruebas de navegador necesitan Node y Playwright (ver tests/README.md)"
    id_plataforma, email = _usuario_real(motor)
    id_otro, _ = _usuario_real(motor, "NEGOCIO")
    token = uuid.uuid4().hex[:8]
    ruc = "20" + str(uuid.uuid4().int)[0:9]
    with Session(motor) as s, s.begin():
        negocio = Negocio(id_usuario_admin=id_otro, nombre_comercial="Otro negocio " + token,
                          ruc="21" + str(uuid.uuid4().int)[0:9], rubro="Bodega", representante="Prueba")
        s.add(negocio)
        s.flush()
        ficha = Cliente(id_negocio=negocio.id_negocio, nombres="Cliente ajeno", documento_identidad="49999999")
        s.add(ficha)
        s.flush()
        otro_negocio, otro_cliente = negocio.id_negocio, ficha.id_cliente
    imagen = tmp_path / "producto.png"
    Image.new("RGB", (80, 80), "#34d399").save(imagen)
    config = Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                           jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas", dir_medios=tmp_path / "medios")
    app = crear_app(config)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, timeout_graceful_shutdown=3))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    repo = Path(__file__).resolve().parents[3]
    evidencias = Path(os.environ.get("CREDITPYME_EVIDENCIAS", str(tmp_path / "evidencias")))
    evidencias.mkdir(parents=True, exist_ok=True)
    try:
        limite = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < limite:
            time.sleep(.01)
        assert server.started
        env = dict(os.environ, CREDITPYME_E2E=json.dumps({
            "base": f"http://127.0.0.1:{sock.getsockname()[1]}", "plataforma": email,
            "clave": CLAVE, "token": token, "ruc": ruc, "otro_cliente": otro_cliente,
            "imagen": str(imagen), "evidencias": str(evidencias)}))
        result = subprocess.run([shutil.which("node"), str(repo / "tests" / "frontend-e2e.cjs")],
                                env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert result.returncode == 0, result.stdout + "\n" + result.stderr
        resumen = json.loads(result.stdout.strip().splitlines()[-1])
        assert resumen["perfiles"] == 3 and resumen["errores_javascript"] == 0
        (evidencias / "fallo.png").unlink(missing_ok=True)
        # Una conexión independiente confirma que son COMMIT reales, no datos
        # de memoria ni una única transacción compartida por la prueba.
        with Session(motor) as s:
            n = s.scalars(select(Negocio).where(Negocio.ruc == ruc)).one()
            cliente = s.scalars(select(Cliente).where(Cliente.id_negocio == n.id_negocio)).one()
            producto = s.scalars(select(Producto).where(Producto.id_negocio == n.id_negocio, Producto.tipo == "PRODUCTO")).one()
            servicio = s.scalars(select(Producto).where(Producto.id_negocio == n.id_negocio, Producto.tipo == "SERVICIO")).one()
            assert servicio.estado == "INACTIVO" and servicio.precio_credito == 80
            assert producto.precio_credito == 125
            assert producto.imagen_url is not None
            assert s.scalar(select(func.count()).select_from(CondicionCredito).where(
                CondicionCredito.id_cliente == cliente.id_cliente)) == 2
            ventas = s.scalars(select(Venta).where(Venta.id_negocio == n.id_negocio)).all()
            assert len(ventas) == 1
            assert ventas[0].monto_venta == 250 and len(ventas[0].obligaciones) == 6
            pagos = s.scalars(select(Pago).where(Pago.id_cliente == cliente.id_cliente)).all()
            assert len(pagos) == 1 and pagos[0].monto_capital > 0 and pagos[0].excedente == 0
            assert sorted(o.estado for o in ventas[0].obligaciones) == ["PAGADA"] + ["PENDIENTE"] * 5
            verificar_consistencia(s, n.id_negocio, cliente.id_cliente)
        (evidencias / "resultado.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        assert not thread.is_alive()
        # Como en las carreras con commits reales, se conserva la auditoría y
        # se excluyen las cuentas ficticias de cortes posteriores de la suite.
        with Session(motor) as s, s.begin():
            nuevos = list(s.scalars(select(Negocio).where(Negocio.ruc == ruc)))
            ids = [otro_negocio] + [n.id_negocio for n in nuevos]
            s.execute(update(Negocio).where(Negocio.id_negocio.in_(ids)).values(estado="INACTIVO"))
            s.execute(update(Cliente).where(Cliente.id_negocio.in_(ids)).values(estado_cliente="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario.in_([id_plataforma, id_otro])).values(estado="INACTIVO"))
