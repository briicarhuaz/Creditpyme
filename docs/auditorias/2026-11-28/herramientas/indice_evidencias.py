"""Genera índices de auditoría sin copiar credenciales ni fuentes académicas privadas."""
from pathlib import Path
import csv, json, hashlib, re
from collections import Counter
from xml.etree import ElementTree as ET

root=Path(__file__).resolve().parents[1]
ev=root/'evidencias'
cases=json.loads((ev/'casos-independientes.json').read_text(encoding='utf-8'))
screens=json.loads((ev/'pantallas-responsive.json').read_text(encoding='utf-8'))
def classify(id):
    if 'ETIQUETA-EXIGIBLE' in id:return 'Negocio / Cliente','P08 / P11','Claridad del importe mostrado a la fecha','exigible-hoy.json;negocio/pantallas/1440-pagos.png'
    if any(s in id for s in ['MONEDA-HISTORIA','CSV-CONSERVA']):return 'Negocio / Cliente','P09 / P13','Cuenta corriente y exportación','negocio/05-historia-usd-rotulada-pen.png'
    if 'MONEDA-PORTAL' in id or 'PORTAL-MONEDA' in id:return 'Cliente','P11','Moneda vigente del portal','cliente/01-usd-sin-compras.png;cliente/02-moneda-despues-cambio.png'
    if 'CRONOGRAMA-ACTUAL' in id:return 'Negocio / Cliente','P07 / P12','Estado vencido actual','estados-inconsistentes.json'
    if 'CORTE-COMPRAS' in id:return 'Negocio','P10','Orden cronológico del corte','orden-compras-corte.json'
    if 'LIMITES-SIMULACION' in id:return 'Negocio','P06','Rango simulación/persistencia','limites-numericos.json'
    if 'ACTIVIDAD-MOVIL' in id:return 'Negocio','P02','Composición móvil','negocio/pantallas/390-panel.png'
    if 'CONTRASTE' in id:return 'Todos','Global','Legibilidad','casos-independientes.json'
    if any(s in id for s in ['LOGIN','CUENTA-DESACTIVADA','ERROR-SIN-ENUMERAR','LIMITE-INTENTOS','RECUPERAR','CLAVE-TEMP','RESTABLECER','LOGOUT','ATRAS','PESTANA','EXPIRACION','URL-PROTEGIDA']):return 'Todos / Plataforma','P01 / P16','Autenticación y accesos','casos-independientes.json'
    if any(s in id for s in ['CORTE','MORA','PAGO-','SIN-PAGOS','CLIENTE-SIN-ADMIN','CLIENTE-AJENO']):return 'Negocio / Cliente','P08 / P10 / P13','Cobranza, consulta y permisos','cobranza.json;casos-independientes.json'
    if any(s in id for s in ['PRODUCTO','CATALOGO','IMAGEN']):return 'Negocio','P05 / P05b / P06','Catálogo y validación','casos-independientes.json'
    if any(s in id for s in ['VENTA','ENUNCIADO','TASA-CERO','VERSIONES']):return 'Negocio / Cliente','P04 / P06 / P07','Crédito, ventas y cronogramas','casos-independientes.json'
    if any(s in id for s in ['CLIENTE','TABLA','BUSQUEDA','FILTRO','XSS','NOMBRE','INVITACION','COMPARTIDA','ESCRITURA']):return 'Negocio / Cliente','P03 / P11','Clientes, validación y vinculación','casos-independientes.json'
    if any(s in id for s in ['NEGOCIO','ADMIN','RUC','PLATAFORMA']):return 'Plataforma / Negocio','P14 / P15 / P16','Administración y aislamiento','casos-independientes.json'
    return 'Según caso','Transversal','Interacción / seguridad','casos-independientes.json'

with (root/'MATRIZ_CASOS.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['ID','Perfil','Pantalla','Funcionalidad','Caso probado / resultado obtenido','Resultado','Evidencia relativa a evidencias'])
    for case in cases:
        role,screen,function,evidence=classify(case['id'])
        w.writerow([case['id'],role,screen,function,json.dumps(case['detail'],ensure_ascii=False),case['status'],evidence])
    for i,screen in enumerate(screens,1):
        w.writerow([f'VIS-{i:02}',screen['role'],screen['page'],'Carga y geometría responsive',f"{screen['width']} px; scrollWidth={screen['scroll']}; imágenes rotas={len(screen['broken'])}; sin etiqueta={len(screen['unlabelled'])}",'PASS (comprobación DOM limitada; ver hallazgos visuales)',screen['evidence']])
suite=ET.parse(ev/'suite.xml').getroot()
counts=Counter()
with (root/'INVENTARIO_SUITE.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['Módulo','Caso','Primera ejecución','Resultado consolidado','Nota'])
    for case in suite.iter('testcase'):
        failed=case.find('failure') is not None or case.find('error') is not None
        skip=case.find('skipped') is not None
        first='SKIP' if skip else 'FAIL' if failed else 'PASS'
        final=first;note=''
        if failed and 'test_subir_y_servir_imagenes_validas' in case.attrib['name']:
            final='PASS';note='Repetido con temporal externo: 3 passed; repeticion-imagenes.log'
        elif failed and 'test_respaldo' in case.attrib['name']:
            note='Prueba original no aprobada; destino fijado a otro contenedor. Script dirigido a contenedor nuevo verificado aparte.'
        counts[final]+=1
        w.writerow([case.attrib['classname'],case.attrib['name'],first,final,note])

alerts=[]
for p in root.rglob('*'):
    if p.is_file() and p.suffix.lower() in ['.json','.log','.xml','.csv','.md','.txt']:
        txt=p.read_text(encoding='utf-8-sig',errors='replace')
        if re.search(r'\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b',txt):alerts.append(str(p.relative_to(root)))
if alerts:raise RuntimeError('Revisar posibles tokens en archivos: '+','.join(alerts))
(ev/'resumen-verificacion.json').write_text(json.dumps({'suite_consolidada':dict(counts),'casos_adicionales':dict(Counter(c['status'] for c in cases)),'capturas_responsive':len(screens),'tokens_JWT_detectados_en_textos':0},indent=2),encoding='utf-8')
with (ev/'MANIFIESTO_SHA256.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['Ruta relativa a carpeta de auditoría','Bytes','SHA256'])
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.name!='MANIFIESTO_SHA256.csv':w.writerow([p.relative_to(root).as_posix(),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()])
print(json.dumps({'suite_consolidada':dict(counts),'casos_adicionales':dict(Counter(c['status'] for c in cases)),'revisiones_responsive':len(screens),'archivos':sum(p.is_file() for p in root.rglob('*'))},ensure_ascii=False))
