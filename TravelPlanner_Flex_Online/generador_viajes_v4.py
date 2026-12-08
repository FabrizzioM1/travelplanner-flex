"""Generador de itinerarios automáticos, editable y compatible con el esquema existente.

Los servicios externos se agregan como sugerencias/cotizaciones pendientes. No se
simulan compras, reservaciones, disponibilidad ni tarifas de proveedores.
"""
from datetime import date
from math import ceil
from municipios_veracruz import haversine, norm

FOOD_TYPES = ('desayuno', 'comida', 'cena')
MEAL_SCHEDULE = (('desayuno', '08:30', 45), ('comida', '14:00', 60), ('cena', '20:00', 60))
ACTIVITY_SCHEDULE = ('10:00', '16:00')


def _tags(item):
    value = item.get('etiquetas') or []
    if isinstance(value, str):
        value = value.split(';')
    return {str(x).strip().lower() for x in value if str(x).strip()}


def _is_food(item):
    tags = _tags(item)
    category = str(item.get('categoria') or '').lower()
    return category in ('gastronomía', 'gastronomia') or bool(tags & {'restaurant', 'cafe', 'fast_food', 'food', 'amenity=restaurant', 'amenity=cafe'})


def _is_hotel(item):
    tags = _tags(item)
    return str(item.get('categoria') or '').lower() == 'hoteles' or bool(tags & {'hotel', 'hostel', 'guest_house', 'lodging'})


def _activity_matches(item, preference):
    if not preference or preference == 'Todas':
        return True
    tags = _tags(item)
    category = norm(str(item.get('categoria') or ''))
    name_tags = norm(' '.join([str(item.get('nombre') or ''), str(item.get('descripcion') or ''), *tags]))
    mapping = {
        'Naturaleza': ('naturaleza',), 'Cultura': ('cultura', 'historia'),
        'Gastronomía': ('gastronomia',), 'Playas': ('playa', 'beach'),
        'Compras': ('compras', 'mercado', 'shopping'), 'Museos': ('museo', 'museum'),
        'Senderismo': ('senderismo', 'hiking', 'trail'), 'Pescar': ('pesca', 'fishing'),
        'Bucear': ('buceo', 'diving', 'scuba'), 'Kayak': ('kayak', 'canoe'),
        'Acampar': ('campamento', 'camping', 'camp_site'), 'Fotografía': ('fotografia', 'mirador', 'viewpoint'),
        'Ciclismo': ('ciclismo', 'cycling', 'bicycle'),
    }
    terms = mapping.get(preference, (norm(preference),))
    return category in tuple(norm(x) for x in terms) or any(term in name_tags for term in terms)


def _google_place_id(item):
    return str((item or {}).get('id') or '').strip()


def generate(db, tid, p, points, center, rows, options=None, google_restaurants=None, google_hotels=None):
    """Crea un borrador en tablas existentes; opciones faltantes quedan pendientes."""
    options = options or {}
    google_restaurants = list(google_restaurants or [])
    google_hotels = list(google_hotels or [])
    people = int(p.get('num_viajeros', 1))
    start, end = p['fecha_inicio'], p['fecha_fin']
    destination, municipality = p['destino'], p.get('municipio', '')
    label = (municipality + ', ' if municipality else '') + destination
    origin = p['origen']
    origin_coords = p['origin_coords']
    mode = p.get('medio', 'autobus')
    names = p.get('integrantes', [])
    include_transport = options.get('incluir_transporte', True)
    include_hotel = options.get('incluir_hospedaje', True)
    include_meals = options.get('incluir_comidas', True)
    include_activities = options.get('incluir_actividades', True)
    meal_source = options.get('fuente_restaurantes', 'google')
    activity_preference = options.get('preferencia_actividades', 'Todas')

    for name in names:
        db.execute('INSERT INTO viajero(id_viaje,nombre) VALUES (?,?)', (tid, name))

    days = rows(db, 'SELECT * FROM itinerario WHERE id_viaje=? ORDER BY fecha', (tid,))

    def distance(item):
        if not center or item.get('lat') is None or item.get('lon') is None:
            return 1e6
        try:
            return haversine(*center, float(item['lat']), float(item['lon']))
        except (TypeError, ValueError):
            return 1e6

    # Normaliza etiquetas que llegan como texto desde PostgreSQL/SQLite o como lista desde OSM.
    normalized_points = []
    for raw in points or []:
        item = dict(raw)
        item['etiquetas'] = list(_tags(item))
        normalized_points.append(item)
    points = sorted(normalized_points, key=lambda x: (distance(x), str(x.get('nombre') or '')))
    unique = {}
    for item in points:
        unique.setdefault(norm(str(item.get('nombre') or '')), item)
    points = list(unique.values())
    food = [x for x in points if _is_food(x)]
    hotels = [x for x in points if _is_hotel(x)]
    attractions = [x for x in points if not _is_food(x) and not _is_hotel(x)
                   and str(x.get('categoria') or '') not in ('Compras',)]
    attractions = [x for x in attractions if _activity_matches(x, activity_preference)]

    indoor = [x for x in attractions if x.get('categoria') in ('Cultura', 'Historia')]
    outdoor = [x for x in attractions if x not in indoor]
    ordered = []
    while indoor or outdoor:
        if indoor:
            ordered.append(indoor.pop(0))
        if outdoor:
            ordered.append(outdoor.pop(0))

    # Transporte: el precio es una referencia editable, nunca una tarifa cotizada.
    transport_created = 0
    if include_transport:
        km = haversine(*origin_coords, *center) if center else None
        unit = round(max(150, km * 1.4) / 50) * 50 if km is not None else 0
        if mode == 'avion' and km is not None:
            unit = round(max(900, km * 2.0) / 100) * 100
        elif mode == 'auto' and km is not None:
            unit = round(max(100, km * 2.2) / 50) * 50
        passenger_count = 1 if mode == 'auto' else people
        for kind, day, a, b, when in (
            ('boleto_ida', start, origin, label, '07:00'),
            ('boleto_regreso', end, label, origin, '19:00'),
        ):
            note = 'Estimación orientativa para planificar; no es tarifa, horario ni boleto confirmado. Consulta el proveedor.'
            cur = db.execute(
                'INSERT INTO plan_concepto(id_viaje,fecha,tipo,nombre,hora,precio_unitario,cantidad,personas,nota) VALUES (?,?,?,?,?,?,?,?,?)',
                (tid, day, kind, ('Ida' if kind == 'boleto_ida' else 'Regreso') + ' · ' + a + ' → ' + b,
                 when, unit, 1, passenger_count, note))
            tr = db.execute(
                'INSERT INTO transporte(id_viaje,tipo,origen,destino,fecha_hora_salida,fecha_hora_llegada,costo,num_reservacion,proveedor,detalle_tarifa) VALUES (?,?,?,?,?,?,?,?,?,?)',
                (tid, mode, a, b, day + 'T' + when, '', unit * passenger_count, '',
                 'Estimación TravelPlanner Flex', '{"tipo":"estimacion","confirmado":false}'))
            db.execute('INSERT INTO plan_vinculo(id_viaje,id_concepto,tipo,id_registro) VALUES (?,?,?,?)',
                       (tid, cur.lastrowid, 'transporte', tr.lastrowid))
            transport_created += 1

    # Hospedaje: nunca inventa una tarifa. La reserva queda pendiente de cotizar.
    hotel_created = False
    if include_hotel and start != end:
        google_hotel = google_hotels[0] if google_hotels else None
        hotel_place_id = _google_place_id(google_hotel)
        if hotel_place_id:
            hotel_name = 'Hotel sugerido en Google Maps'
            hotel_address = 'Google Place ID:' + hotel_place_id
        else:
            hotel_name = 'Hospedaje por seleccionar · ' + label
            hotel_address = label
        db.execute(
            'INSERT INTO hospedaje(id_viaje,nombre,direccion,fecha_entrada,fecha_salida,costo,num_reservacion,estado,proveedor,detalle_tarifa) VALUES (?,?,?,?,?,?,?,?,?,?)',
            (tid, hotel_name, hotel_address, start, end, 0, '', 'pendiente',
             'Google Maps' if hotel_place_id else '',
             '{"tipo":"sugerencia","disponibilidad":"no_consultada","precio":"pendiente"}'))
        hotel_created = True

    # Comidas: se pueden desactivar; si Google falla, se usa el catálogo sin inventar reservas.
    if not include_meals:
        db.execute("DELETE FROM plan_concepto WHERE id_viaje=? AND tipo IN ('desayuno','comida','cena') AND automatico=1", (tid,))
    else:
        google_pool = [x for x in google_restaurants if _google_place_id(x)]
        cafes = [x for x in google_pool if any(k in norm(str(x.get('tipo') or '')) for k in ('cafe', 'cafeter', 'coffee'))]
        restaurants = [x for x in google_pool if x not in cafes]
        for day_index, day_row in enumerate(days):
            day = day_row['fecha']
            for meal_index, (kind, hour, duration) in enumerate(MEAL_SCHEDULE):
                selected_google = None
                if meal_source == 'google' and google_pool:
                    pool = cafes if meal_index == 0 and cafes else (restaurants if meal_index > 0 and restaurants else google_pool)
                    selected_google = pool[(day_index * 3 + meal_index) % len(pool)]
                if selected_google:
                    place_id = _google_place_id(selected_google)
                    title = kind.capitalize() + ' · Restaurante de Google Maps'
                    note = ('Google Place ID:' + place_id +
                            '. Presupuesto pendiente de definir por el usuario; el rango se consulta en vivo.')
                    amount = 0
                else:
                    pool = [x for x in food if ('cafe' if meal_index == 0 else 'restaurant') in _tags(x)] or food
                    selected = pool[(day_index * 3 + meal_index) % len(pool)] if pool else None
                    title = kind.capitalize() + ' · ' + (selected['nombre'] if selected else 'Restaurante por elegir')
                    note = ('Estimación editable por persona; no es precio verificado ni reservación. ' +
                            str((selected or {}).get('fuente') or ('Consulta restaurantes en ' + label)))
                    amount = (100, 180, 140)[meal_index] if selected else 0
                db.execute(
                    'UPDATE plan_concepto SET nombre=?,hora=?,precio_unitario=?,cantidad=1,personas=?,incluido=0,nota=? WHERE id_viaje=? AND fecha=? AND tipo=? AND automatico=1',
                    (title, hour, amount, people, note[:350], tid, day, kind))

    # Actividades: se generan únicamente si el usuario las solicita.
    activities_created = 0
    if include_activities:
        for day_index, day_row in enumerate(days):
            day = day_row['fecha']
            slots = ['16:00'] if day_index == 0 and len(days) > 1 else ['10:00'] if day_index == len(days) - 1 else list(ACTIVITY_SCHEDULE)
            for hour in slots:
                item = ordered.pop(0) if ordered else None
                if item:
                    name = str(item.get('nombre') or 'Actividad por confirmar')
                    place = name
                    category = str(item.get('categoria') or 'Cultura')
                    place_id = str(item.get('id_lugar') or '')
                    cost = float(item.get('precio_estimado') or 0) * people
                else:
                    fallback_category = activity_preference if activity_preference != 'Todas' else ('Cultura' if hour == '10:00' else 'Paseo')
                    fallback_title = {
                        'Naturaleza': 'Paseo de naturaleza', 'Cultura': 'Recorrido cultural',
                        'Gastronomía': 'Experiencia gastronómica', 'Pescar': 'Actividad de pesca por confirmar',
                        'Senderismo': 'Ruta de senderismo por confirmar', 'Bucear': 'Actividad de buceo por confirmar',
                        'Kayak': 'Actividad de kayak por confirmar', 'Acampar': 'Zona de campamento por confirmar',
                        'Playas': 'Visita a la playa', 'Compras': 'Recorrido de compras',
                        'Museos': 'Visita a museo por confirmar', 'Artesanías': 'Taller de artesanías por confirmar',
                        'Fotografía': 'Recorrido fotográfico', 'Ciclismo': 'Ruta de ciclismo por confirmar',
                    }.get(fallback_category, 'Paseo y exploración local')
                    name = fallback_title + ' · ' + label + ' (idea por confirmar)'
                    place = label
                    category = fallback_category
                    place_id = ''
                    cost = 0
                db.execute(
                    'INSERT INTO actividad(id_itinerario,nombre,hora_inicio,duracion_min,lugar,costo_estimado,categoria,lugar_id,estado) VALUES (?,?,?,?,?,?,?,?,?)',
                    (day_row['id_itinerario'], name, hour, 90, place, cost, category, place_id, 'planeada'))
                activities_created += 1

    return {
        'lugares': len(attractions), 'restaurantes': len(google_pool) if include_meals and meal_source == 'google' else len(food),
        'hoteles': len(hotels), 'hotel_pendiente': hotel_created,
        'transportes': transport_created, 'comidas_incluidas': include_meals,
        'actividades': activities_created, 'actividades_incluidas': include_activities,
        'restaurantes_google': bool(include_meals and meal_source == 'google' and google_pool),
        'preferencia_actividades': activity_preference,
        'pendientes': (include_meals and not (google_pool if meal_source == 'google' else food)) or
                      (include_hotel and start != end) or (include_transport and center is None) or
                      (include_activities and not attractions),
    }
