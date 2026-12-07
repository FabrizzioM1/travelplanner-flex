"""Named municipal sites: official local seed and optional national SIC snapshot.
No invented venues, prices, opening hours, or photos. Municipality is matched
against the exact state/name in the existing directory, never against proximity.
"""
import hashlib, json, re
from html import unescape
from pathlib import Path
from collections import defaultdict
from municipios_mexico import STATES, canonical_municipality, matches
from municipios_veracruz import norm
from catalogo_mexico import PHOTO_PLACEHOLDER

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / 'lugares_sic_v42.json'
SIC_CREDIT = 'Sistema de Información Cultural / Secretaría de Cultura de México'
VER_CREDIT = 'Gobierno del Estado de Veracruz / Secretaría de Cultura'
# Each tuple: municipality, official page identifier, named site, category,
# suggested activity (not a promise of service), classification tags.
VER_SEED = [
 ('Tlalixcoyan',181,'Parroquia de Tlalixcoyan','Cultura','Conocer la arquitectura del templo y su historia.',['historic','iglesia','fotografía']),
 ('Tlalixcoyan',181,'Casa de Cultura de Tlalixcoyan','Cultura','Consultar exposiciones y actividades culturales disponibles.',['arts_centre','cultura']),
 ('Tlalixcoyan',181,'Palacio Municipal de Tlalixcoyan','Cultura','Observar la arquitectura exterior del edificio histórico.',['historic','fotografía']),
 ('Tlalixcoyan',181,'Iglesia de Cuyucuenda','Cultura','Conocer el patrimonio religioso de la localidad.',['historic','iglesia','fotografía']),
 ('Tlalixcoyan',181,'Monumento a los Mártires de Tuzales','Cultura','Conocer la memoria histórica local y observar el monumento.',['historic','monument','fotografía']),
 ('Tlalixcoyan',181,'Río Blanco','Naturaleza','Observar el paisaje desde un sitio público y seguro; confirmar el acceso.',['river','paisaje','fotografía']),
 ('Ignacio de la Llave',75,'Zona arqueológica El Zapotal','Cultura','Consultar acceso autorizado y conocer el patrimonio arqueológico.',['historic','archaeological_site','historia']),
 ('Tierra Blanca',174,'Laguna María Lizamba','Naturaleza','Contemplar el paisaje lacustre desde accesos autorizados.',['water','laguna','paisaje','fotografía']),
 ('Tierra Blanca',174,'Zona arqueológica Nopiloa','Cultura','Investigar las condiciones de acceso y el patrimonio local.',['historic','archaeological_site','historia']),
 ('Jamapa',90,'Río Jamapa','Naturaleza','Observar el río desde un lugar público y seguro.',['river','paisaje','fotografía']),
 ('Cotaxtla',49,'Río Cotaxtla','Naturaleza','Observar el paisaje fluvial desde accesos permitidos.',['river','paisaje','fotografía']),
 ('Manlio Fabio Altamirano',100,'Cueva de la Tía Chana','Naturaleza','Consultar acceso autorizado y condiciones de seguridad en San Diego.',['cave_entrance','paisaje']),
 ('Camarón de Tejeda',7,'Monumento a los Héroes Caídos','Cultura','Conocer la historia del monumento franco-mexicano.',['historic','monument','fotografía']),
 ('Alpatláhuac',8,'Parroquia de Santa María Magdalena','Cultura','Observar el patrimonio arquitectónico religioso.',['historic','iglesia','fotografía']),
 ('Alpatláhuac',8,'Capilla de la Virgen de Guadalupe','Cultura','Conocer el patrimonio religioso local.',['historic','iglesia']),
 ('Chocamán',62,'Monumento al Insurgente Juan Félix Luna','Cultura','Conocer la memoria histórica del municipio.',['historic','monument']),
 ('Coscomatepec',47,'Iglesia de San Juan Bautista','Cultura','Observar la arquitectura del templo.',['historic','iglesia','fotografía']),
 ('Coscomatepec',47,'Museo Municipal de Coscomatepec','Cultura','Consultar la exposición de patrimonio prehispánico.',['museum','historia']),
 ('Coscomatepec',47,'Capilla de San Diego','Cultura','Conocer la arquitectura religiosa.',['historic','iglesia']),
 ('Tres Valles',207,'Monumento a Miguel Hidalgo','Cultura','Conocer el monumento cívico.',['historic','monument']),
 ('Orizaba',118,'Museo de Arte del Estado','Cultura','Consultar las exposiciones de arte y horarios.',['museum','arte']),
 ('Xalapa',87,'Centro Recreativo Xalapeño','Cultura','Consultar actividades y observar el inmueble histórico.',['arts_centre','historic']),
 ('Poza Rica de Hidalgo',131,'Monumento a Ignacio de la Llave','Cultura','Conocer el monumento cívico.',['historic','monument']),
]

def clean(value):
    return ' '.join(re.sub(r'<[^>]*>', ' ', unescape(str(value or ''))).split())

def state_name(value):
    v=norm(clean(value))
    aliases={'veracruz de ignacio de la llave':'Veracruz','michoacan de ocampo':'Michoacán','coahuila de zaragoza':'Coahuila','mexico':'Estado de México','distrito federal':'Ciudad de México','queretaro de arteaga':'Querétaro'}
    return aliases.get(v) or next((s for s in STATES if norm(s)==v),None)

def point(state, municipality, name, category, tags, source, credit, activity, *, ident=None, lat=None, lon=None, address='', official=True):
    municipality=canonical_municipality(state,municipality)
    if not municipality or not name:return None
    ident=ident or hashlib.sha256(f'{state}|{municipality}|{name}'.encode()).hexdigest()[:20]
    return dict(id_lugar='v42_'+ident,estado=state,ciudad=state,municipio=municipality,nombre=name,categoria=category,actividad=category,
        etiquetas=tags,lat=lat,lon=lon,imagen=PHOTO_PLACEHOLDER,precio_estimado=0,duracion_min=60,interior=int('museum' in tags or 'library' in tags),
        descripcion=activity+' Confirma horarios, acceso y servicios antes de acudir.',credito=credit,licencia='',fuente=source,
        tipo_fuente=credit,cerca=False,informacion={'direccion':address},actividad_sugerida=activity,municipio_documentado=official)

SEED=[]
for m,n,name,cat,activity,tags in VER_SEED:
    x=point('Veracruz',m,name,cat,tags,f'https://www.veracruz.mx/destino.php?Municipio={n}',VER_CREDIT,activity)
    if x:SEED.append(x)

# INEGI's statewide directories are administrative references, not tourist POIs.
# Only specific venue records from SIC are accepted into this index.
TABLES = {'museo':('museum','Consultar exposiciones y horarios del museo.'),
          'centro_cultural':('arts_centre','Consultar actividades y exposiciones del recinto.'),
          'rnbp':('library','Consultar acceso público y actividades de lectura.'),
          'biblioteca':('library','Consultar acceso público y actividades de lectura.'),
          'zona_arqueologica':('archaeological_site','Consultar apertura y condiciones de visita.'),
          'casa_artesania':('craft','Conocer artesanías y consultar actividades disponibles.')}

def from_sic(table, rec):
    if table not in TABLES or not isinstance(rec,dict):return None
    try: state=next(s for s,(code,*_) in STATES.items() if code==int(rec.get('estado_id')))
    except (TypeError,ValueError,StopIteration):state=state_name(rec.get('nom_ent'))
    if not state:return None
    mun=canonical_municipality(state,clean(rec.get('nom_mun')))
    name=clean(rec.get(table+'_nombre') or rec.get('nombre') or (rec.get('biblioteca_nombre') if table=='rnbp' else ''))
    ident=rec.get(table+'_id') or (rec.get('biblioteca_id') if table=='rnbp' else None)
    if not mun or not name or not ident or not re.fullmatch(r'\d+',str(ident)):return None
    tag,activity=TABLES[table]
    if tag=='library' and not norm(name).startswith('biblioteca'):
        name='Biblioteca pública '+name
    try:
        lat,lon=float(rec['gmaps_latitud']),float(rec['gmaps_longitud'])
        if not (14<=lat<=33 and -119<=lon<=-86):lat=lon=None
    except (KeyError,ValueError,TypeError):lat=lon=None
    address=', '.join(filter(None,(clean(rec.get(table+'_calle_numero')),clean(rec.get('nom_loc')) if rec.get('nom_loc')!='Total del Municipio' else '')))
    source=f'https://sic.cultura.gob.mx/ficha.php?table={table}&table_id={ident}'
    return point(state,mun,name,'Cultura',[tag],source,SIC_CREDIT,activity,ident=f'sic_{table}_{ident}',lat=lat,lon=lon,address=address)

def load_snapshot():
    try: raw=json.loads(SNAPSHOT.read_text(encoding='utf-8'))
    except (OSError,ValueError):return []
    return [x for x in raw if isinstance(x,dict) and x.get('id_lugar','').startswith('v42_sic_') and canonical_municipality(x.get('estado'),x.get('municipio','')) and x.get('nombre') and x.get('fuente','').startswith('https://sic.cultura.gob.mx/')]

# Small offline subset directly inspected in the Veracruz RNBP directory.
for ident,mun,name,lat,lon in [
 (75920,'Tlalixcoyan','Alfonso Ríos Valencia',18.80206,-96.06115),
 (78361,'Tlalixcoyan','Lic. Jorge Moreno Collado',18.71834,-96.09595),
 (79803,'Tlalixcoyan','De Piedras Negras',18.76955,-96.17183),
 (77355,'Acajete','Margarita Maza Vda. de Juárez',19.58680,-97.01038),
 (76048,'Acatlán','Lic. Jesús Reyes Heroles',19.69817,-96.84341),
 (80763,'Acayucan','De Acayucan',17.95750,-94.91923),
 (76280,'Actopan','Miguel Hidalgo',19.50366,-96.61696),
 (75163,'Tlacotalpan','Juan Malpica Mimendi',18.61286,-95.66216),
 (77371,'Tlacotepec de Mejía','Justino Sarmiento',19.11210,-96.50190),
 (76646,'Tlachichilco','Prof. José Vázquez Guzmán',20.62147,-98.19928),
 (80079,'Tlalnelhuayocan','De Tlalnelhuayocan',19.56671,-96.97564),
 (76447,'Tlapacoyan','Prof. David Ramírez Lavoignet',19.96250,-97.21666),
 (77268,'Tlaquilpa','Tlaquilpa',18.61078,-97.11728),
 (76841,'Tlilapan','Macuilxochitzin',18.80577,-97.09906),
 (76581,'Tomatlán','Ramón Hernández Gasperin',19.03082,-97.00947),
 (77055,'Tonayán','Salvador Díaz Mirón',19.68305,-96.92084),
 (76975,'Totutla','Susano F. García Contreras',19.21030,-96.96074),
 (75401,'Tuxpan','Prof. Ángel Saquí del Ángel',20.95362,-97.40705),
]:
    x=from_sic('rnbp',dict(rnbp_id=ident,rnbp_nombre=name,estado_id=30,nom_mun=mun,gmaps_latitud=lat,gmaps_longitud=lon))
    if x:SEED.append(x)

INDEX=defaultdict(list)
for x in SEED+load_snapshot():INDEX[x['estado'],x['municipio']].append(x)

def official_points(state,municipality,activity='Todas'):
    unique={x['id_lugar']:x for x in INDEX.get((state,canonical_municipality(state,municipality)),[]) if matches(x,activity)}
    return [dict(x) for x in unique.values()]
