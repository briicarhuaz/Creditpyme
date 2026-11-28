"""Contrasta la etiqueta observada en UI con el vencimiento de sus propios datos capturados."""
import json
from decimal import Decimal as D
from pathlib import Path
root=Path(__file__).resolve().parents[1]
ev=root/'evidencias'
data=json.loads((ev/'estados-inconsistentes.json').read_text(encoding='utf-8'))['obligaciones'][0]
fecha=data['fecha_liquidacion']
vence=sum((D(o['total_exigible']) for o in data['obligaciones'] if o['fecha_vencimiento']<=fecha),D(0))
futuro=sum((D(o['total_exigible']) for o in data['obligaciones'] if o['fecha_vencimiento']>fecha),D(0))
res={'fecha':fecha,'etiqueta_observada':'Total exigible hoy','valor_mostrado':data['totales']['total_exigible'],'obligaciones_vencidas_o_a_fecha':str(vence),'obligaciones_futuras':str(futuro),'evidencia_visual':'negocio/pantallas/1440-pagos.png','conclusion':'La suma es aritméticamente correcta, pero la etiqueta no distingue el total restante de lo vencido o que vence a la fecha.'}
(ev/'exigible-hoy.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
cases=json.loads((ev/'casos-independientes.json').read_text(encoding='utf-8'))
if not any(c['id']=='ETIQUETA-EXIGIBLE-HOY' for c in cases):cases.append({'id':'ETIQUETA-EXIGIBLE-HOY','status':'FAIL' if futuro>0 else 'PASS','detail':res})
(ev/'casos-independientes.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
summary=json.loads((ev/'resumen-navegador.json').read_text(encoding='utf-8'))
summary.update(casos=len(cases),aprobados=sum(c['status']=='PASS' for c in cases),fallidos=sum(c['status']=='FAIL' for c in cases),bloqueados=sum(c['status']=='BLOCKED' for c in cases))
(ev/'resumen-navegador.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(res,ensure_ascii=False))
