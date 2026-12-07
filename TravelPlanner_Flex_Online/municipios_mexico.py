"""National INEGI municipal directory and bounded OSM point-of-interest queries."""
import json, re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from municipios_veracruz import MUNICIPIOS, extract_osm, norm

# INEGI codes, OSM ISO 3166-2 codes and reference municipalities (not a full offline directory).
STATES = dict(zip([
'Aguascalientes','Baja California','Baja California Sur','Campeche','Coahuila','Colima','Chiapas','Chihuahua','Ciudad de México','Durango','Guanajuato','Guerrero','Hidalgo','Jalisco','Estado de México','Michoacán','Morelos','Nayarit','Nuevo León','Oaxaca','Puebla','Querétaro','Quintana Roo','San Luis Potosí','Sinaloa','Sonora','Tabasco','Tamaulipas','Tlaxcala','Veracruz','Yucatán','Zacatecas'],zip(range(1,33),
'AGU BCN BCS CAM COA COL CHP CHH CMX DUR GUA GRO HID JAL MEX MIC MOR NAY NLE OAX PUE QUE ROO SLP SIN SON TAB TAM TLA VER YUC ZAC'.split(),
['Aguascalientes','Tijuana','Los Cabos','Campeche','Saltillo','Colima','Tuxtla Gutiérrez','Chihuahua','Cuauhtémoc','Durango','Guanajuato','Acapulco de Juárez','Pachuca de Soto','Guadalajara','Toluca','Morelia','Cuernavaca','Tepic','Monterrey','Oaxaca de Juárez','Puebla','Querétaro','Benito Juárez','San Luis Potosí','Culiacán','Hermosillo','Centro','Victoria','Tlaxcala','Veracruz','Mérida','Zacatecas'])))
# Activity-specific searches only claim a match if OSM tags/name indicate it.
ACTIVITIES = ('Todas','Naturaleza','Cultura','Gastronomía','Hoteles','Pescar','Senderismo','Bucear','Kayak','Acampar','Playas','Compras','Museos','Artesanías','Fotografía','Ciclismo')
INTEREST_TAGS = {'Pescar':('fishing','pesca'), 'Senderismo':('hiking','sender','trail'), 'Bucear':('diving','buceo','scuba'), 'Kayak':('kayak','canoe'), 'Acampar':('camp_site','camping','campamento'), 'Playas':('beach','playa'), 'Compras':('marketplace','mall','mercado','shopping','supermarket'), 'Museos':('museum','museo'), 'Artesanías':('craft','artesan'), 'Fotografía':('viewpoint','mirador','paisaje','fotograf'), 'Ciclismo':('cycling','bicycle','ciclismo')}

MUNICIPAL_CATALOG = json.loads(Path(__file__).with_name('municipios_catalogo.json').read_text(encoding='utf-8'))
assert set(MUNICIPAL_CATALOG)==set(STATES)

def get_municipalities(state, read_cache=None, write_cache=None):
    return list(MUNICIPAL_CATALOG[state]), 'local'

_MUNICIPAL_INDEX={state:{norm(name):name for name in names} for state,names in MUNICIPAL_CATALOG.items()}

def canonical_municipality(state, municipality):
    return _MUNICIPAL_INDEX.get(state,{}).get(norm(municipality))

IDEAS = {
    'Cultura': ('Recorrido por el centro de la localidad','plaza principal, patrimonio y espacios culturales'),
    'Gastronomía': ('Descubrir la comida local','mercados, fondas y comida regional'),
    'Naturaleza': ('Paseo y observación del paisaje','parques y espacios públicos accesibles'),
    'Hoteles': ('Buscar hospedaje','hoteles y alojamientos'),
    'Pescar': ('Investigar opciones de pesca','pesca recreativa y permisos'),
    'Senderismo': ('Investigar rutas de senderismo','senderos autorizados y guías'),
    'Bucear': ('Investigar si hay opciones de buceo','centros de buceo y operadores autorizados'),
    'Kayak': ('Investigar si hay opciones de kayak','kayak y operadores autorizados'),
    'Acampar': ('Investigar zonas de campamento','campamentos autorizados'),
    'Playas': ('Consultar si hay playas accesibles','playas'),
    'Compras': ('Explorar comercios y productos locales','mercados y comercios'),
    'Museos': ('Investigar museos y centros culturales','museos y centros culturales'),
    'Artesanías': ('Buscar artesanías y talleres locales','artesanías y talleres'),
    'Fotografía': ('Planear un recorrido fotográfico','paisajes, plazas y espacios públicos'),
    'Ciclismo': ('Investigar rutas para ciclismo','ciclovías y rutas autorizadas'),
}

def municipal_ideas(state, municipality, activity):
    label=f'{municipality}, {state}, México'
    categories=('Cultura','Gastronomía','Naturaleza') if activity=='Todas' else (activity,)
    return [dict(id=f'idea-{i}',nombre=f'{IDEAS[cat][0]} · {municipality}',categoria=cat,
                 lugar=label,descripcion='Idea de planificación: busca '+IDEAS[cat][1]+'. Confirma que existan opciones, acceso y horarios; no representa un recinto verificado.',
                 mapa='https://www.google.com/maps/search/?'+urlencode({'api':1,'query':IDEAS[cat][1]+' en '+label})) for i,cat in enumerate(categories)]

def valid_name(name):
    return bool(name and len(name)<=100 and re.fullmatch(r"[\w .,'’()\-]+",name,re.UNICODE) and any(c.isalpha() for c in name))

def poi_query(state, municipality=None, coords=None):
    if municipality:
        if not valid_name(municipality): raise ValueError('Municipio inválido')
        name=re.escape(municipality).replace('\\','\\\\').replace('"','\\"')
        # Match exact names (OSM may use an alternate official name).
        iso=STATES[state][1]
        level='6|7|8' if state=='Ciudad de México' else '6'
        prefix=f'area["ISO3166-2"="MX-{iso}"]["admin_level"="4"]->.estado;relation(area.estado)["boundary"="administrative"]["admin_level"~"^({level})$"]["name"~"^{name}$"]->.mun;.mun out center;.mun map_to_area->.area_mun;'
        scope='area.area_mun'
    else:
        lat,lon=map(float,coords)
        prefix='';scope=f'around:15000,{lat:.5f},{lon:.5f}'
    filters=['["tourism"~"^(attraction|museum|viewpoint|gallery|zoo|picnic_site|hotel|hostel|guest_house|camp_site)$"]','["natural"~"^(beach|waterfall|peak|cave_entrance|water|spring)$"]','["leisure"~"^(park|garden|nature_reserve|fishing)$"]','["amenity"~"^(restaurant|cafe|fast_food|marketplace|arts_centre|place_of_worship|library)$"]','["historic"]','["place"="square"]','["sport"~"fishing|scuba_diving|canoe|hiking|cycling"]','["shop"~"^(mall|supermarket|craft|gift)$"]']
    return '[out:json][timeout:16];'+prefix+'('+''.join(f'nwr({scope})["name"]{f};' for f in filters)+');out center 160;'

def parse_points(raw,state,municipality='',coords=None):
    elements=(raw or {}).get('elements',[])
    boundary=next((e for e in elements if e.get('type')=='relation' and e.get('tags',{}).get('boundary')=='administrative'),None)
    if municipality and not boundary: return [],None,False
    c=(boundary or {}).get('center',{})
    center=(c.get('lat'),c.get('lon')) if boundary else coords
    if center and any(v is None for v in center): center=None
    result=[]; seen=set()
    for e in elements:
        t=e.get('tags') or {}; name=str(t.get('name','')).strip(); pos=e.get('center',e)
        lat,lon=pos.get('lat'),pos.get('lon')
        if not name or lat is None or lon is None or t.get('boundary')=='administrative': continue
        if not any(t.get(k) for k in ('tourism','natural','leisure','amenity','historic','sport','shop','place')):continue
        key=(norm(name),round(lat,3),round(lon,3))
        if key in seen:continue
        seen.add(key)
        if t.get('tourism') in ('hotel','hostel','guest_house'):cat='Hoteles'
        elif t.get('amenity') in ('restaurant','cafe','fast_food','marketplace'):cat='Gastronomía'
        elif t.get('historic') or t.get('tourism') in ('museum','gallery') or t.get('amenity') in ('arts_centre','place_of_worship','library') or t.get('place')=='square':cat='Cultura'
        elif t.get('shop'):cat='Compras'
        else:cat='Naturaleza'
        tags=[str(t[k]) for k in ('tourism','natural','leisure','amenity','historic','sport','shop','place') if t.get(k)]
        result.append(dict(id_lugar=f'osm_{e["type"]}_{e["id"]}',nombre=name,estado=state,municipio=municipality,categoria=cat,actividad=cat,lat=lat,lon=lon,descripcion=t.get('description') or 'Punto registrado en OpenStreetMap. Verifica horarios, servicios y acceso.',etiquetas=tags,tipo_fuente='OpenStreetMap: colaborativo, sin verificación turística',fuente=f'https://www.openstreetmap.org/{e["type"]}/{e["id"]}',informacion={'horario':t.get('opening_hours'),'web':t.get('website'),'telefono':t.get('phone')},cerca=not bool(municipality),distancia_km=None))
    return result,center,bool(boundary)

def matches(item,activity):
    if activity=='Todas':return True
    if activity in INTEREST_TAGS:
        text=norm(' '.join([item['nombre'],*item.get('etiquetas',[])]))
        return any(term in text for term in INTEREST_TAGS[activity])
    return item['categoria']==activity or (activity=='Cultura' and item['categoria'] in ('Historia','Paseo'))
