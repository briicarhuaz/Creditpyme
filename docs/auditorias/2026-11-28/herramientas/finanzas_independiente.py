"""Oráculo Decimal independiente: expectativas sin usar funciones financieras del proyecto."""
import json, random, sys, calendar
from pathlib import Path
from datetime import date, datetime, time
from decimal import Decimal as D, localcontext, ROUND_HALF_UP

repo = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(repo/'backend'))
from app.finanzas.tasas import Tasa, TipoTasa, tasa_efectiva_dias
from app.finanzas.frances import construir_cronograma
from app.finanzas.fechas import determinar_ciclo, dias_comerciales
from app.finanzas.mora import calcular_mora
from app.finanzas.errores import CronogramaInviable

out = Path(__file__).resolve().parents[1] / 'evidencias'
results=[]
def add(id, expected, actual):
    results.append(dict(id=id,resultado='PASS' if expected==actual else 'FAIL',esperado=expected,obtenido=actual))
def q(x):return x.quantize(D('.01'),rounding=ROUND_HALF_UP)
periodos={'DIARIO':1,'QUINCENAL':15,'MENSUAL':30,'BIMESTRAL':60,'TRIMESTRAL':90,'CUATRIMESTRAL':120,'SEMESTRAL':180,'ANUAL':360}
def te(tipo,valor,periodo,dias,cap=None):
    t=D(valor)/100
    if tipo=='EFECTIVA':return (1+t)**(D(dias)/periodos[periodo])-1
    dc=periodos[cap]
    return (1+t*D(dc)/periodos[periodo])**(D(dias)/dc)-1
def rows(p,i,n):
    cuota=q(p/D(n) if not i else p*i/(1-(1+i)**(-n)))
    if cuota<=0:return None
    saldo=p; filas=[]
    for k in range(n):
        interes=q(saldo*i)
        amort=saldo if k==n-1 else q(cuota-interes)
        pago=q(amort+interes) if k==n-1 else cuota
        final=q(saldo-amort)
        if amort<0 or final<0:return None
        filas.append([str(saldo),str(interes),str(amort),str(pago),str(final)])
        saldo=final
    return filas
def days(a,b):
    d1=30 if a.day==31 or (a.month==2 and a.day==calendar.monthrange(a.year,a.month)[1]) else a.day
    d2=30 if (b.month==2 and b.day==calendar.monthrange(b.year,b.month)[1]) or (b.day==31 and d1>=30) else b.day
    return max(0,(b.year-a.year)*360+(b.month-a.month)*30+d2-d1)

with localcontext() as c:
    c.prec=60
    for tipo in ['EFECTIVA','NOMINAL']:
        for periodo in periodos:
            for d in [0,1,11,23,30,59,360,720]:
                cap='MENSUAL' if tipo=='NOMINAL' else None
                valor='24.123456789'
                exp=te(tipo,valor,periodo,d,cap)
                got=tasa_efectiva_dias(Tasa(TipoTasa(tipo),D(valor),periodo,cap),d)
                results.append(dict(id=f'TASA-{tipo}-{periodo}-{d}',resultado='PASS' if abs(exp-got)<=max(D('1e-25'),abs(exp)*D('1e-30')) else 'FAIL',esperado=str(exp),obtenido=str(got)))
    rng=random.Random(20261128)
    casos=[(D('1000.00'),te('EFECTIVA','24','ANUAL',30),3),(D('.01'),D(0),1),(D('.01'),D(0),36),(D('100.00'),D(0),3),(D('9999999999.99'),D('.02'),36)]
    casos += [(q(D(rng.randint(1,100000000))/100),te('EFECTIVA',str(rng.randint(0,8000)/100),'ANUAL',30),rng.randint(1,36)) for _ in range(300)]
    for ix,(p,i,n) in enumerate(casos):
        exp=rows(p,i,n)
        try:
            cr=construir_cronograma(p,i,n)
            got=[[str(f.saldo_inicial),str(f.interes),str(f.amortizacion),str(f.cuota),str(f.saldo_final)] for f in cr.filas]
        except CronogramaInviable:got=None
        add(f'FRANCES-{ix}-P{p}-n{n}',exp,got)
    for yr in [2024,2025,2026,2028,2100,2400]:
        for a,b in [(date(yr,1,31),date(yr,2,calendar.monthrange(yr,2)[1])),(date(yr,2,calendar.monthrange(yr,2)[1]),date(yr,3,31)),(date(yr,9,15),date(yr,9,26)),(date(yr,1,29),date(yr,3,31))]:
            add(f'DIAS-{a}-{b}',days(a,b),dias_comerciales(a,b))
    for sec,exp in [(-1,'2026-09-26'),(0,'2026-09-26'),(1,'2026-10-26')]:
        from datetime import timedelta
        compra=datetime(2026,9,20,18)+timedelta(seconds=sec)
        add(f'CORTE-{sec}',exp,str(determinar_ciclo(compra,20,time(18),26).fecha_pago))
    for val,dm,fecha_v,fecha_p in [('1520.76',10,date(2026,9,26),date(2026,10,6)),('347.74',14,date(2026,10,26),date(2026,11,10)),('.01',1,date(2026,9,26),date(2026,9,27))]:
        exp=q(D(val)*te('EFECTIVA','1.5','MENSUAL',dm))
        add(f'MORA-{val}-{dm}',str(exp),str(calcular_mora(D(val),fecha_v,fecha_p,Tasa(TipoTasa.EFECTIVA,D('1.5'),'MENSUAL')).interes_moratorio))
    sale=json.loads((out/'venta-enunciado.json').read_text(encoding='utf-8'))
    capital=q(D('1000')*(1+te('EFECTIVA','24','ANUAL',11)))
    exp=rows(capital,te('EFECTIVA','24','ANUAL',30),3)
    got=[[o[k] for k in ['saldo_inicial','interes_compensatorio','amortizacion','monto_total','saldo_pendiente']] for o in sale['obligaciones']]
    add('API-ENUNCIADO-CAPITAL',str(capital),sale['monto_financiado'])
    add('API-ENUNCIADO-CRONOGRAMA',exp,got)
    unico=json.loads((out/'venta-unica.json').read_text(encoding='utf-8'))
    add('API-UNICO',str(q(D('1000')*(1+te('EFECTIVA','24','ANUAL',11)))),unico['obligaciones'][0]['monto_total'])
summary={'casos':len(results),'aprobados':sum(r['resultado']=='PASS' for r in results),'fallidos':sum(r['resultado']=='FAIL' for r in results)}
(out/'finanzas-independiente.json').write_text(json.dumps({'resumen':summary,'casos':results},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary))
for r in results:
    if r['resultado']=='FAIL':print(json.dumps(r))
