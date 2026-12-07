"""National INEGI municipal directory and bounded OSM point-of-interest queries."""
import json, re
from urllib.request import Request, urlopen
from municipios_veracruz import MUNICIPIOS, extract_osm, norm

# INEGI codes, OSM ISO 3166-2 codes and reference municipalities (not a full offline directory).
STATES = dict(zip([
'Aguascalientes','Baja California','Baja California Sur','Campeche','Coahuila','Colima','Chiapas','Chihuahua','Ciudad de México','Durango','Guanajuato','Guerrero','Hidalgo','Jalisco','Estado de México','Michoacán','Morelos','Nayarit','Nuevo León','Oaxaca','Puebla','Querétaro','Quintana Roo','San Luis Potosí','Sinaloa','Sonora','Tabasco','Tamaulipas','Tlaxcala','Veracruz','Yucatán','Zacatecas'],zip(range(1,33),
'AGU BCN BCS CAM COA COL CHP CHH CMX DUR GUA GRO HID JAL MEX MIC MOR NAY NLE OAX PUE QUE ROO SLP SIN SON TAB TAM TLA VER YUC ZAC'.split(),
['Aguascalientes','Tijuana','Los Cabos','Campeche','Saltillo','Colima','Tuxtla Gutiérrez','Chihuahua','Cuauhtémoc','Durango','Guanajuato','Acapulco de Juárez','Pachuca de Soto','Guadalajara','Toluca','Morelia','Cuernavaca','Tepic','Monterrey','Oaxaca de Juárez','Puebla','Querétaro','Benito Juárez','San Luis Potosí','Culiacán','Hermosillo','Centro','Victoria','Tlaxcala','Veracruz','Mérida','Zacatecas'])))
# Activity-specific searches only claim a match if OSM tags/name indicate it.
ACTIVITIES = ('Todas','Naturaleza','Cultura','Gastronomía','Hoteles','Pescar','Senderismo','Bucear','Kayak','Acampar','Playas','Compras')
INTEREST_TAGS = {'Pescar':('fishing','pesca'), 'Senderismo':('hiking','sender','trail'), 'Bucear':('diving','buceo','scuba'), 'Kayak':('kayak','canoe'), 'Acampar':('camp_site','camping','campamento'), 'Playas':('beach','playa'), 'Compras':('marketplace','mall','mercado','shopping','supermarket')}

def get_municipalities(state, read_cache, write_cache):
    code,_,reference = STATES[state]
    key=f'v4:inegi:{code:02d}'
    cached=read_cache(key)
    if cached:
        try:
            names=json.loads(cached['payload'])
            if isinstance(names,list) and names: return names,'cache'
        except (ValueError, TypeError): pass
    if state=='Veracruz': return list(MUNICIPIOS),'local'
    try:
        req=Request(f'https://gaia.inegi.org.mx/wscatgeo/v2/mgem/{code:02d}',headers={'Accept':'application/json','User-Agent':'TravelPlannerFlex/4.0'})
        with urlopen(req,timeout=7) as r: result=json.load(r)
        data=result if isinstance(result,list) else result.get('datos',result.get('data',[]))
        if isinstance(data,dict): data=[data]
        names=sorted({str(x['nomgeo']).strip() for x in data if x.get('nomgeo')},key=norm)
        if not names: raise ValueError('Catálogo vacío')
        write_cache(key,names)
        return names,'INEGI'
    except Exception:
        return [reference],'parcial'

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
    filters=['["tourism"~"^(attraction|museum|viewpoint|gallery|zoo|picnic_site|hotel|hostel|guest_house|camp_site)$"]','["natural"~"^(beach|waterfall|peak|cave_entrance|water|spring)$"]','["leisure"~"^(park|garden|nature_reserve|fishing)$"]','["amenity"~"^(restaurant|cafe|fast_food|marketplace|arts_centre)$"]','["historic"]','["sport"~"fishing|scuba_diving|canoe|hiking"]','["shop"~"^(mall|supermarket)$"]']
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
        if not any(t.get(k) for k in ('tourism','natural','leisure','amenity','historic','sport','shop')):continue
        key=(norm(name),round(lat,3),round(lon,3))
        if key in seen:continue
        seen.add(key)
        if t.get('tourism') in ('hotel','hostel','guest_house'):cat='Hoteles'
        elif t.get('amenity') in ('restaurant','cafe','fast_food','marketplace'):cat='Gastronomía'
        elif t.get('historic') or t.get('tourism') in ('museum','gallery') or t.get('amenity')=='arts_centre':cat='Cultura'
        elif t.get('shop'):cat='Compras'
        else:cat='Naturaleza'
        tags=[str(t[k]) for k in ('tourism','natural','leisure','amenity','historic','sport','shop') if t.get(k)]
        result.append(dict(id_lugar=f'osm_{e["type"]}_{e["id"]}',nombre=name,estado=state,municipio=municipality,categoria=cat,actividad=cat,lat=lat,lon=lon,descripcion=t.get('description') or 'Punto registrado en OpenStreetMap. Verifica horarios, servicios y acceso.',etiquetas=tags,tipo_fuente='OpenStreetMap: colaborativo, sin verificación turística',fuente=f'https://www.openstreetmap.org/{e["type"]}/{e["id"]}',informacion={'horario':t.get('opening_hours'),'web':t.get('website'),'telefono':t.get('phone')},cerca=not bool(municipality),distancia_km=None))
    return result,center,bool(boundary)

def matches(item,activity):
    if activity=='Todas':return True
    if activity in INTEREST_TAGS:
        text=norm(' '.join([item['nombre'],*item.get('etiquetas',[])]))
        return any(term in text for term in INTEREST_TAGS[activity])
    return item['categoria']==activity
