"""Herramienta de auditoría; no modifica archivos ni bases existentes de la aplicación."""
import os, json, time, zipfile, sys, secrets, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'backend'))
from sqlalchemy import create_engine, text
from alembic import command
from alembic.config import Config

out = Path(os.environ['AUDIT_OUTPUT'])
(out / 'evidencias').mkdir(parents=True, exist_ok=True)
mode = os.environ['AUDIT_MODE']
if mode == 'extract':
    private_sources = Path(tempfile.gettempdir()) / 'creditpyme-auditoria-fuentes-20261128'
    private_sources.mkdir(exist_ok=True)
    root = Path(r'C:\Users\User\Documents\Finanza')
    sources = [root / 'Trabajo Final' / 'CreditPyme_Hito1.docx', root / 'Trabajo Final' / 'CreditPyme_Informe_Final_Hito2.docx', root / '1ASI642_Enunciado del Trabajo Final 2026-20_Tips.docx']
    for source in sources:
        with zipfile.ZipFile(source) as z:
            doc = ET.fromstring(z.read('word/document.xml'))
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            paragraphs = [''.join(p.itertext()) for p in []]
            paragraphs = [''.join(n.text or '' for n in p.findall('.//w:t', ns)) for p in doc.findall('.//w:p', ns)]
            (private_sources / (source.stem + '.txt')).write_text('\n'.join(paragraphs), encoding='utf-8')
    try:
        import pypdf
        pdf = pypdf.PdfReader(root / 'SI642_Enunciado del Trabajo Final 2026-20.pdf')
        (out / 'evidencias' / 'enunciado-oficial.txt').write_text('\n'.join(p.extract_text() or '' for p in pdf.pages), encoding='utf-8')
    except ImportError:
        print('pypdf no disponible en el entorno del proyecto; extracción pendiente con runtime documental')
    engine = create_engine(os.environ['TEST_DATABASE_URL'])
    for attempt in range(30):
        try:
            with engine.connect() as c:
                assert c.scalar(text('select current_database()')) == 'creditpyme_pruebas'
            break
        except Exception:
            time.sleep(.3)
    else:
        raise RuntimeError('La base aislada no inició')
    print('Documentos extraídos; PostgreSQL aislado preparado en 55439.')
elif mode in ('serve', 'resume'):
    # CREATE DATABASE se limita al contenedor nuevo y a un nombre todavía inexistente.
    assert ':55439/' in os.environ['TEST_DATABASE_URL']
    engine = create_engine(os.environ['TEST_DATABASE_URL'], isolation_level='AUTOCOMMIT')
    if mode == 'serve':
        with engine.connect() as c:
            assert not c.scalar(text("select 1 from pg_database where datname='creditpyme_auditoria_pruebas'"))
            c.execute(text('CREATE DATABASE creditpyme_auditoria_pruebas'))
    cfg = Config('alembic.ini')
    command.upgrade(cfg, 'head')
    from app.config import Configuracion
    from app.main import crear_app
    from app.servicios.arranque import crear_admin_inicial
    from app.servicios.reloj import RelojFijo
    from datetime import datetime, timezone
    import uvicorn
    config = Configuracion(url_base_datos=os.environ['DATABASE_URL'], jwt_secreto=secrets.token_urlsafe(48), entorno='pruebas', medios='bd', dir_medios=out / 'temporal-medios')
    import tempfile
    clock_file = Path(tempfile.gettempdir()) / 'creditpyme-auditoria-reloj.txt'
    clock_file.write_text('2026-09-15T15:00:00+00:00',encoding='utf-8')
    class RelojArchivo:
        def ahora(self):
            return datetime.fromisoformat(clock_file.read_text(encoding='utf-8').strip())
    app = crear_app(config, reloj=RelojArchivo())
    # Única cuenta inicial; negocios y clientes se crean desde los flujos auditados.
    ephemeral = Path(tempfile.gettempdir()) / 'creditpyme-auditoria-runtime.json'
    password = json.loads(ephemeral.read_text(encoding='utf-8'))['password'] if mode == 'resume' else secrets.token_urlsafe(24)
    if mode == 'serve':
        crear_admin_inicial(app.state.fabrica_sesiones, 'plataforma@auditoria.test', password)
    # Archivo temporal fuera del repositorio; nunca se incluye entre las evidencias.
    ephemeral.write_text(json.dumps({'base':'http://127.0.0.1:8017','email':'plataforma@auditoria.test','password':password,'db':os.environ['DATABASE_URL']}),encoding='utf-8')
    print('Servidor de auditoría: http://127.0.0.1:8017/app/ ; base nueva y sin negocios.', flush=True)
    uvicorn.run(app, host='127.0.0.1', port=8017, access_log=False, log_level='warning')
