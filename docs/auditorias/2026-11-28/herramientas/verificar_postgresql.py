"""Lectura independiente de los registros ficticios confirmados por los recorridos."""
import json, sys, tempfile
from pathlib import Path
from decimal import Decimal
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
repo=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(repo/'backend'))
from tests.integracion.consistencia import verificar_consistencia
cfg=json.loads((Path(tempfile.gettempdir())/'creditpyme-auditoria-runtime.json').read_text(encoding='utf-8'))
assert '@127.0.0.1:55439/creditpyme_auditoria_pruebas' in cfg['db']
engine=create_engine(cfg['db'])
res={}
with engine.connect() as conn:
    conn.execute(text('SET TRANSACTION READ ONLY'))
    assert conn.scalar(text('select current_database()'))=='creditpyme_auditoria_pruebas'
    for name,query in {
        'tablas':"select tablename from pg_tables where schemaname='public' order by tablename",
        'conteos':"select 'negocio' tabla,count(*) n from negocio union all select 'cliente',count(*) from cliente union all select 'producto',count(*) from producto union all select 'venta',count(*) from venta union all select 'pago',count(*) from pago union all select 'obligacion_pago',count(*) from obligacion_pago union all select 'estado_cuenta',count(*) from estado_cuenta union all select 'auditoria',count(*) from auditoria",
        'auditoria_acciones':"select accion,count(*) n from auditoria group by accion order by accion",
        'resumen_clientes':"select c.id_cliente,c.id_negocio,coalesce(sum(o.amortizacion) filter(where o.estado<>'PAGADA'),0) capital_pendiente,coalesce(sum(o.monto_total) filter(where o.estado<>'PAGADA'),0) deuda_sin_mora from cliente c left join obligacion_pago o on c.id_cliente=o.id_cliente group by c.id_cliente,c.id_negocio order by c.id_cliente",
        'ventas':"select v.id_venta,v.id_negocio,v.id_cliente,v.monto_venta,v.monto_financiado,v.estado,c.moneda from venta v join condicion_credito c on c.id_condicion=v.id_condicion order by v.id_venta",
        'pagos':"select id_pago,id_obligacion,monto_pagado,monto_interes_moratorio,monto_interes_compensatorio,monto_capital,excedente from pago order by id_pago",
        'esquema':"select version_num from alembic_version",
        'rechazo_overflow_sin_efecto':"select count(*) n from venta where clave_idempotencia='audit-overflow'",
    }.items():res[name]=[dict(r) for r in conn.execute(text(query)).mappings()]
with Session(engine) as s:
    s.execute(text('SET TRANSACTION READ ONLY'))
    ids=s.execute(text('select id_negocio,id_cliente from cliente order by id_cliente')).all()
    for negocio,cliente in ids:verificar_consistencia(s,negocio,cliente)
    res['consistencia']={'cuentas_verificadas':len(ids),'resultado':'PASS','operaciones':'solo SELECT; conexión independiente de la API'}
dest=Path(__file__).resolve().parents[1]/'evidencias'/'postgresql-verificacion.json'
dest.write_text(json.dumps(res,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
print(json.dumps({'conteos':res['conteos'],'consistencia':res['consistencia']},ensure_ascii=False))
