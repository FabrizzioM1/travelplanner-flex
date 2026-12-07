"""Create an editable draft in existing tables. All prices are planning estimates."""
from datetime import date
from math import ceil
from municipios_veracruz import haversine, norm

def generate(db,tid,p,points,center,rows):
    people=int(p.get('num_viajeros',1)); start=p['fecha_inicio']; end=p['fecha_fin']; destination=p['destino']; mun=p.get('municipio',''); label=(mun+', ' if mun else '')+destination
    origin=p['origen']; origin_coords=p['origin_coords']; mode=p.get('medio','autobus')
    names=p.get('integrantes',[])
    for n in names: db.execute('INSERT INTO viajero(id_viaje,nombre) VALUES (?,?)',(tid,n))
    days=rows(db,'SELECT * FROM itinerario WHERE id_viaje=? ORDER BY fecha',(tid,))
    # Prefer nearby POIs. Catalog items with unknown fees are never described as free.
    def distance(x):
        if not center or x.get('lat') is None or x.get('lon') is None:return 1e6
        return haversine(*center,x['lat'],x['lon'])
    points=sorted(points,key=lambda x:(distance(x),x['nombre']))
    unique={}
    for x in points:unique.setdefault(norm(x['nombre']),x)
    points=list(unique.values()); food=[x for x in points if x['categoria']=='Gastronomía' and any(t in ('restaurant','cafe','fast_food') for t in x.get('etiquetas',[]))]; hotels=[x for x in points if x['categoria']=='Hoteles']; attractions=[x for x in points if x['categoria'] not in ('Gastronomía','Hoteles','Compras')]
    # Interleave categories for variety without claiming availability or popularity.
    indoor=[x for x in attractions if x['categoria'] in ('Cultura','Historia')]; outdoor=[x for x in attractions if x not in indoor]; ordered=[]
    while indoor or outdoor:
        if indoor:ordered.append(indoor.pop(0))
        if outdoor:ordered.append(outdoor.pop(0))
    # Round-trip times are placeholders, not scheduled services. No arrival time fabricated.
    km=haversine(*origin_coords,*center) if center else None
    unit=round(max(150,km*1.4)/50)*50 if km is not None else 0
    if mode=='avion' and km is not None:unit=round(max(900,km*2.0)/100)*100
    if mode=='auto' and km is not None:unit=round(max(100,km*2.2)/50)*50
    passenger_count=1 if mode=='auto' else people
    for kind,day,a,b,when in [('boleto_ida',start,origin,label,'07:00'),('boleto_regreso',end,label,origin,'19:00')]:
        c=db.execute('INSERT INTO plan_concepto(id_viaje,fecha,tipo,nombre,hora,precio_unitario,cantidad,personas,nota) VALUES (?,?,?,?,?,?,?,?,?)',(tid,day,kind,('Ida' if kind=='boleto_ida' else 'Regreso')+' · '+a+' → '+b,when,unit,1,passenger_count,'Estimación orientativa; horario propuesto, no boleto comprado. Verifica operador y tarifa.'))
        # The actual transport record is editable; link prevents duplicate budget.
        tr=db.execute('INSERT INTO transporte(id_viaje,tipo,origen,destino,fecha_hora_salida,fecha_hora_llegada,costo,num_reservacion) VALUES (?,?,?,?,?,?,?,?)',(tid,mode,a,b,day+'T'+when,'',unit*passenger_count,''))
        db.execute('INSERT INTO plan_vinculo(id_viaje,id_concepto,tipo,id_registro) VALUES (?,?,?,?)',(tid,c.lastrowid,'transporte',tr.lastrowid))
    if start!=end:
        h=hotels[0] if hotels else None
        nights=(date.fromisoformat(end)-date.fromisoformat(start)).days
        db.execute('INSERT INTO hospedaje(id_viaje,nombre,direccion,fecha_entrada,fecha_salida,costo,num_reservacion,estado) VALUES (?,?,?,?,?,?,?,?)',(tid,h['nombre'] if h else 'Hospedaje por seleccionar · '+label,(f"{h['lat']}, {h['lon']} · {label}" if h else label),start,end,900*ceil(people/2)*nights,'','pendiente'))
    for i,d in enumerate(days):
        day=d['fecha']
        for j,(kind,hour,amount) in enumerate([('desayuno','08:00',100),('comida','14:00',180),('cena','20:00',140)]):
            # Prefer cafes for breakfast and restaurants for other meals.
            pool=[x for x in food if ('cafe' if j==0 else 'restaurant') in x.get('etiquetas',[])] or food
            f=pool[(i*3+j)%len(pool)] if pool else None
            title=kind.capitalize()+' · '+(f['nombre'] if f else 'Restaurante por elegir')
            note='Referencia editable por persona. No es precio ni disponibilidad verificada. '+(f['fuente'] if f else 'Consulta restaurantes en '+label)
            db.execute('UPDATE plan_concepto SET nombre=?,hora=?,precio_unitario=?,nota=? WHERE id_viaje=? AND fecha=? AND tipo=? AND automatico=1',(title,hour,amount,note,tid,day,kind))
        db.execute('INSERT INTO plan_concepto(id_viaje,fecha,tipo,nombre,precio_unitario,cantidad,personas,nota) VALUES (?,?,?,?,?,?,?,?)',(tid,day,'traslado','Traslados locales · '+label,200,1,ceil(people/4),'Referencia por vehículo/día, no cotización.'))
        slots=['16:00'] if i==0 and len(days)>1 else ['10:00'] if i==len(days)-1 else ['10:00','16:00']
        for hour in slots:
            x=ordered.pop(0) if ordered else None
            if x:
                name=x['nombre']; place=name; cat=x['categoria']; pid=x['id_lugar']; cost=float(x.get('precio_estimado') or 0)*people
            else:
                name=('Recorrido cultural por la localidad' if hour=='10:00' else 'Paseo y exploración local')+' · '+label+' (idea por confirmar)';place=label;cat='Cultura' if hour=='10:00' else 'Paseo';pid='';cost=0
            db.execute('INSERT INTO actividad(id_itinerario,nombre,hora_inicio,duracion_min,lugar,costo_estimado,categoria,lugar_id,estado) VALUES (?,?,?,?,?,?,?,?,?)',(d['id_itinerario'],name,hour,90,place,cost,cat,pid,'planeada'))
    return {'lugares':len(attractions),'restaurantes':len(food),'hoteles':len(hotels),'pendientes':not food or (not hotels and start!=end) or len(attractions)<sum(1 if i in (0,len(days)-1) else 2 for i in range(len(days))) or center is None}
