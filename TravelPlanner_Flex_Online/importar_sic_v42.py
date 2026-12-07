"""Download official public directories and build a local, attributable POI snapshot.
Usage: python importar_sic_v42.py
No database access, no secrets, no pip requirements. Leaves existing snapshots intact
if providers are unavailable, reports coverage and gaps without inventing records.
"""
import csv, io, json, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from catalogo_oficial_v42 import from_sic, SNAPSHOT, SEED, load_snapshot
from municipios_mexico import STATES, MUNICIPAL_CATALOG
from catalogo_municipal_v41 import INDEX
from municipios_destacados_v32 import recomendaciones as veracruz_points
from municipios_recomendados import recomendar

BASE='https://sic.cultura.gob.mx/opendata/d/'

def download(table, code, opener=urlopen, timeout=12):
    """JSON fields inspected in official museum, culture center and RNBP exports."""
    errors=[]
    for ext in ('json','csv'):
        url=BASE+f'{code}_{table}_directorio.{ext}'
        try:
            req=Request(url,headers={'User-Agent':'TravelPlannerFlex/4.2 (academic catalogue; public SIC directories)','Accept':'application/json,text/csv,*/*'})
            with opener(req,timeout=timeout) as r: blob=r.read(16*1024*1024+1)
            if len(blob)>16*1024*1024:raise ValueError('archivo demasiado grande')
            if ext=='json':
                data=json.loads(blob.decode('utf-8-sig'))
            else:
                try:text=blob.decode('utf-8-sig')
                except UnicodeDecodeError:text=blob.decode('cp1252')
                data=list(csv.DictReader(io.StringIO(text)))
            if not isinstance(data,list):raise ValueError('formato inesperado')
            points=[x for rec in data if (x:=from_sic(table,rec)) and (code==0 or STATES[x['estado']][0]==code)]
            if not points:raise ValueError('sin registros municipales compatibles')
            return points
        except (OSError,ValueError,TypeError,KeyError) as e:errors.append(type(e).__name__)
    raise RuntimeError(f'{table}/{code}: {", ".join(errors)}')

def main():
    current={x['id_lugar']:x for x in load_snapshot()}
    jobs=[('museo',0),('centro_cultural',0)]+[('rnbp',code) for code,*_ in STATES.values()]
    def job(args):
        try:return args,download(*args),None
        except Exception as e:return args,[],str(e)
    failures=[];ok=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for args,points,error in pool.map(job,jobs):
            if error:failures.append(error);print('AVISO:',error,flush=True)
            else:
                ok+=1;current.update((x['id_lugar'],x) for x in points);print(f'{args}: {len(points)} fichas',flush=True)
    if current:
        tmp=SNAPSHOT.with_suffix('.tmp');tmp.write_text(json.dumps(sorted(current.values(),key=lambda x:x['id_lugar']),ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(SNAPSHOT)
    covered=set(INDEX)|{(x['estado'],x['municipio']) for x in SEED+list(current.values())}
    covered.update(('Veracruz',m) for m in MUNICIPAL_CATALOG['Veracruz'] if veracruz_points(m,'Todas','Todos') or (m=='Catemaco' and recomendar('Veracruz',m,'Naturaleza','Todas')))
    all_mun={(s,m) for s,ms in MUNICIPAL_CATALOG.items() for m in ms}
    missing=sorted(all_mun-covered)
    report={'fuentes_descargadas':ok,'fuentes_previstas':len(jobs),'fichas_sic':len(current),'municipios_con_ficha':len(all_mun & covered),'municipios_catalogo':len(all_mun),'municipios_sin_ficha':missing,'errores':failures}
    SNAPSHOT.with_name('cobertura_sic_v42.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Cobertura con ficha: {report['municipios_con_ficha']}/{report['municipios_catalogo']}. Pendientes: {len(missing)}. No se inventaron datos.")
    return 0
if __name__=='__main__':sys.exit(main())
