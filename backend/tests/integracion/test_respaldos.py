"""Fase de cierre: respaldo pg_dump con verificación, retención y restauración (RNF-07).

Solo sobre creditpyme_pruebas y bases temporales de nombre propio.
"""

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.modelos import TABLAS_EXTENSION, TABLAS_HITO1, Negocio, Usuario

from .api_datos import negocio, usuario
from .conftest import cabeza_migraciones

pytestmark = pytest.mark.integracion
SCRIPTS = Path(__file__).resolve().parents[3] / "database" / "scripts"


def _ps(script, *args):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS / script),
                           *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def _dropdb(nombre):
    subprocess.run(["docker", "exec", "creditpyme-postgres", "sh", "-c",
                    f'dropdb -U "$POSTGRES_USER" --if-exists {nombre}'], capture_output=True, timeout=60)


@pytest.fixture
def herramientas():
    if not (shutil.which("docker") and shutil.which("powershell")):
        if os.environ.get("CREDITPYME_INTEGRACION_OBLIGATORIA") == "1":
            pytest.fail("Las pruebas de respaldo necesitan Docker y PowerShell")
        pytest.skip("Docker o PowerShell no disponibles")


def test_respaldo_verifica_restauracion_aplica_retencion_y_restaura(motor, tmp_path, herramientas):
    assert motor.url.database == "creditpyme_pruebas"
    token = uuid.uuid4().hex[:8]
    with Session(motor) as s, s.begin():  # datos confirmados para que la comparación no sea trivial
        u = usuario(s, f"respaldo.{token}@integracion.test", "NEGOCIO")
        n = negocio(s, u, "Bodega Respaldo " + token, "20" + str(uuid.uuid4().int)[:9])
        ids = (n.id_negocio, u.id_usuario)
    viejo = tmp_path / "creditpyme_creditpyme_pruebas_20200101T000000Z.dump"
    viejo.write_bytes(b"respaldo antiguo")
    ajeno = tmp_path / "notas.txt"
    ajeno.write_text("no es un respaldo")
    hace_30_dias = time.time() - 30 * 86400
    for f in (viejo, ajeno):
        os.utime(f, (hace_30_dias, hace_30_dias))
    destino = "creditpyme_restaurada_" + token
    try:
        registro = tmp_path / "respaldo.log"
        r = _ps("respaldo.ps1", "-BaseDatos", "creditpyme_pruebas", "-Destino", str(tmp_path), "-RetencionDias", "14",
                "-Registro", str(registro))
        assert r.returncode == 0, r.stdout + r.stderr
        res = json.loads(r.stdout.strip().splitlines()[-1])
        # Tablas del modelo + alembic_version (15 desde la migración 0006).
        assert res["verificacion"].startswith(f"ok ({len(TABLAS_HITO1) + len(TABLAS_EXTENSION) + 1} tablas")
        assert res["eliminados"] == 1 and not viejo.exists() and ajeno.exists()
        assert " OK {" in registro.read_text(encoding="utf-8-sig")
        r = _ps("respaldo.ps1", "-BaseDatos", "no_existe_" + token, "-Destino", str(tmp_path), "-Registro", str(registro))
        assert r.returncode != 0 and " ERROR " in registro.read_text(encoding="utf-8-sig")
        archivo = Path(res["archivo"])
        assert archivo.exists() and Path(str(archivo) + ".sha256").read_text().startswith(res["sha256"])

        r = _ps("restaurar.ps1", "-Archivo", str(archivo), "-BaseDestino", destino)
        assert r.returncode == 0, r.stdout + r.stderr
        assert json.loads(r.stdout.strip().splitlines()[-1])["version_esquema"] == cabeza_migraciones()
        # Nunca sobre una base existente (incluida la de desarrollo).
        for base in (destino, "creditpyme"):
            r = _ps("restaurar.ps1", "-Archivo", str(archivo), "-BaseDestino", base)
            assert r.returncode != 0 and "ya existe" in r.stdout + r.stderr
        # Un archivo alterado no se restaura.
        alterado = tmp_path / ("creditpyme_alterado_" + archivo.name)
        datos = bytearray(archivo.read_bytes())
        datos[len(datos) // 2] ^= 0xFF
        alterado.write_bytes(bytes(datos))
        shutil.copy(str(archivo) + ".sha256", str(alterado) + ".sha256")
        r = _ps("restaurar.ps1", "-Archivo", str(alterado), "-BaseDestino", destino + "_x")
        assert r.returncode != 0 and "SHA-256" in r.stdout + r.stderr
    finally:
        _dropdb(destino)
        _dropdb(destino + "_x")
        with Session(motor) as s, s.begin():
            s.execute(update(Negocio).where(Negocio.id_negocio == ids[0]).values(estado="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario == ids[1]).values(estado="INACTIVO"))
