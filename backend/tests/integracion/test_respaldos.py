"""Fase de cierre: respaldo pg_dump con verificación, retención y restauración (RNF-07).

Solo sobre creditpyme_pruebas y bases temporales de nombre propio, y SOLO en el contenedor que sirve la
conexión de pruebas configurada (AUD-09): el contenedor se deduce del puerto publicado de esa conexión
(o de CREDITPYME_PRUEBAS_CONTENEDOR), se exige que sea único y, antes de respaldar, restaurar o limpiar,
se comprueba que contiene la marca que esta prueba acaba de escribir por la conexión configurada.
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


HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}


def _ps(script, contenedor, *args):
    # El contenedor se pasa SIEMPRE: los scripts tienen un valor por omisión que no debe usarse aquí.
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS / script),
                           *args, "-Contenedor", contenedor],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def _dropdb(contenedor, nombre):
    assert nombre.startswith("creditpyme_restaurada_"), nombre  # nunca otra base
    subprocess.run(["docker", "exec", contenedor, "sh", "-c",
                    f'dropdb -U "$POSTGRES_USER" --if-exists {nombre}'], capture_output=True, timeout=60)


def contenedor_de_la_conexion(url) -> str:
    """Contenedor Docker que publica el puerto de la conexión de pruebas; falla si no es único."""
    if url.host not in HOSTS_LOCALES:
        pytest.fail(f"La prueba de respaldos solo se ejecuta contra PostgreSQL local (host {url.host!r})")
    explicito = os.environ.get("CREDITPYME_PRUEBAS_CONTENEDOR")
    if explicito:
        candidatos = [explicito]
    else:
        r = subprocess.run(["docker", "ps", "--filter", f"publish={url.port or 5432}", "--format", "{{.Names}}"],
                           capture_output=True, text=True, timeout=60)
        candidatos = [n for n in r.stdout.split() if n]
    if len(candidatos) != 1:
        pytest.fail(f"No se identificó un único contenedor para el puerto {url.port}: {candidatos}")
    return candidatos[0]


def confirmar_destino(contenedor: str, marca: str) -> None:
    """El contenedor debe contener la marca escrita por la conexión configurada; si no, no se toca nada."""
    sql = f"select count(*) from negocio where nombre_comercial = '{marca}'"
    r = subprocess.run(["docker", "exec", contenedor, "sh", "-c",
                        f'psql -U "$POSTGRES_USER" -d creditpyme_pruebas -At -c "{sql}"'],
                       capture_output=True, text=True, timeout=60)
    if r.stdout.strip() != "1":
        pytest.fail(f"El contenedor {contenedor} no sirve la base de pruebas configurada; no se respalda ni limpia nada")


@pytest.fixture
def herramientas():
    if not (shutil.which("docker") and shutil.which("powershell")):
        if os.environ.get("CREDITPYME_INTEGRACION_OBLIGATORIA") == "1":
            pytest.fail("Las pruebas de respaldo necesitan Docker y PowerShell")
        pytest.skip("Docker o PowerShell no disponibles")


def test_respaldo_verifica_restauracion_aplica_retencion_y_restaura(motor, tmp_path, herramientas):
    assert motor.url.database == "creditpyme_pruebas"
    contenedor = contenedor_de_la_conexion(motor.url)
    token = uuid.uuid4().hex[:8]
    with Session(motor) as s, s.begin():  # datos confirmados para que la comparación no sea trivial
        u = usuario(s, f"respaldo.{token}@integracion.test", "NEGOCIO")
        n = negocio(s, u, "Bodega Respaldo " + token, "20" + str(uuid.uuid4().int)[:9])
        ids = (n.id_negocio, u.id_usuario)
    confirmar_destino(contenedor, "Bodega Respaldo " + token)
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
        r = _ps("respaldo.ps1", contenedor, "-BaseDatos", "creditpyme_pruebas", "-Destino", str(tmp_path), "-RetencionDias", "14",
                "-Registro", str(registro))
        assert r.returncode == 0, r.stdout + r.stderr
        res = json.loads(r.stdout.strip().splitlines()[-1])
        # Tablas del modelo + alembic_version (15 desde la migración 0006).
        assert res["verificacion"].startswith(f"ok ({len(TABLAS_HITO1) + len(TABLAS_EXTENSION) + 1} tablas")
        assert res["eliminados"] == 1 and not viejo.exists() and ajeno.exists()
        assert " OK {" in registro.read_text(encoding="utf-8-sig")
        r = _ps("respaldo.ps1", contenedor, "-BaseDatos", "no_existe_" + token, "-Destino", str(tmp_path), "-Registro", str(registro))
        assert r.returncode != 0 and " ERROR " in registro.read_text(encoding="utf-8-sig")
        archivo = Path(res["archivo"])
        assert archivo.exists() and Path(str(archivo) + ".sha256").read_text().startswith(res["sha256"])

        r = _ps("restaurar.ps1", contenedor, "-Archivo", str(archivo), "-BaseDestino", destino)
        assert r.returncode == 0, r.stdout + r.stderr
        assert json.loads(r.stdout.strip().splitlines()[-1])["version_esquema"] == cabeza_migraciones()
        # Nunca sobre una base existente. Se usa la propia base de pruebas, que existe en el destino verificado:
        # probar con «creditpyme» la crearía si el contenedor aislado no la tiene (AUD-09).
        for base in (destino, "creditpyme_pruebas"):
            r = _ps("restaurar.ps1", contenedor, "-Archivo", str(archivo), "-BaseDestino", base)
            assert r.returncode != 0 and "ya existe" in r.stdout + r.stderr
        # Un archivo alterado no se restaura.
        alterado = tmp_path / ("creditpyme_alterado_" + archivo.name)
        datos = bytearray(archivo.read_bytes())
        datos[len(datos) // 2] ^= 0xFF
        alterado.write_bytes(bytes(datos))
        shutil.copy(str(archivo) + ".sha256", str(alterado) + ".sha256")
        r = _ps("restaurar.ps1", contenedor, "-Archivo", str(alterado), "-BaseDestino", destino + "_x")
        assert r.returncode != 0 and "SHA-256" in r.stdout + r.stderr
    finally:
        _dropdb(contenedor, destino)
        _dropdb(contenedor, destino + "_x")
        with Session(motor) as s, s.begin():
            s.execute(update(Negocio).where(Negocio.id_negocio == ids[0]).values(estado="INACTIVO"))
            s.execute(update(Usuario).where(Usuario.id_usuario == ids[1]).values(estado="INACTIVO"))


def test_resolucion_de_contenedor_no_usa_el_de_desarrollo_por_omision(monkeypatch):
    """AUD-09: con una conexión en otro puerto, el contenedor resuelto es el de ese puerto, nunca el fijo."""
    from sqlalchemy.engine import make_url
    llamadas = []

    def falso_run(cmd, **kw):
        llamadas.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="creditpyme-auditoria-x\n", stderr="")
    monkeypatch.delenv("CREDITPYME_PRUEBAS_CONTENEDOR", raising=False)
    monkeypatch.setattr(subprocess, "run", falso_run)
    url = make_url("postgresql+psycopg://u:p@127.0.0.1:55439/creditpyme_pruebas")
    assert contenedor_de_la_conexion(url) == "creditpyme-auditoria-x"
    assert llamadas == [["docker", "ps", "--filter", "publish=55439", "--format", "{{.Names}}"]]


@pytest.mark.parametrize("salida,host", [("", "127.0.0.1"), ("a\nb\n", "127.0.0.1"), ("a\n", "db.remoto.example")])
def test_sin_contenedor_unico_o_con_host_remoto_la_prueba_falla_sin_actuar(monkeypatch, salida, host):
    from sqlalchemy.engine import make_url
    monkeypatch.delenv("CREDITPYME_PRUEBAS_CONTENEDOR", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=salida, stderr=""))
    with pytest.raises(pytest.fail.Exception):
        contenedor_de_la_conexion(make_url(f"postgresql+psycopg://u:p@{host}:5433/creditpyme_pruebas"))


def test_scripts_reciben_siempre_el_contenedor(monkeypatch):
    capturado = {}
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: capturado.setdefault("cmd", cmd))
    _ps("respaldo.ps1", "contenedor-aislado", "-BaseDatos", "creditpyme_pruebas")
    assert capturado["cmd"][-2:] == ["-Contenedor", "contenedor-aislado"]
    with pytest.raises(AssertionError):
        _dropdb("contenedor-aislado", "creditpyme")
